#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create a six-file, hash-pinned overlay. Never edit the source tree or a phone."""
import argparse
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEVICE = Path("hardware/interfaces/camera/device/1.0/default")
WRAPPER = Path("device/samsung/msm8916-common/camera")
PINNED = {
    DEVICE / "CameraDevice.cpp": "3f962e2008b058563effa0cd5d4a7624c663db2dab7bcbb858a36d6c8b0660dd",
    DEVICE / "CameraDevice_1_0.h": "4819e17a5944cfe3bbb40d6c1499741bc9b746a80dc3abbc2ce2686bcf67f91a",
    WRAPPER / "CameraWrapper.cpp": "658bebaeb14ae604ba175860758512a33b0c46b6f7329858290c722101868b64",
}


def edit(text, old, new):
    if text.count(old) != 1:
        raise ValueError("source drift: " + old[:55])
    return text.replace(old, new)


def header(text):
    text = edit(text, "#include <unordered_map>", '#include <unordered_map>\n#include "CtcFrame.h"')
    text = edit(text, "        CameraMemory handle;", """        CameraMemory handle;
        ctc_hd::Slot ctc;
        alignas(void*) uint8_t ctcPayload[2 * sizeof(void*)] = {};""")
    text = edit(text, "bool mMetadataMode = false;", "std::atomic<bool> mMetadataMode{false};")
    text = edit(text, "native_handle_t* mHidlHandle;", "native_handle_t* mHidlHandle = nullptr;")
    return edit(text, "void*            mHidlHeapMemData;", "void*            mHidlHeapMemData = nullptr;")


def provider(text):
    text = edit(text, "HandleImporter CameraDevice::sHandleImporter;",
                'HandleImporter CameraDevice::sHandleImporter;\n\n#include "CtcLegacy.h"')
    text = edit(text, "    mem->incStrong(mem);", """    mem->incStrong(mem);
    if (!mem->mHidlHandle || !mem->mHidlHeapMemData) {
        mem->decStrong(mem);
        return nullptr;
    }
    if (fd == -1 && num_bufs == 1 && buf_size == sizeof(VideoNativeHandleMetadata) &&
            ctcCamera(object->mDevice)) {
        mem->ctc.local = true;
        mem->handle.data = mem->ctcPayload;
    }""")
    text = edit(text, "        CameraFrameMetadata hidlMetadata;", """        if (mem->ctc.local) {
            Mutex::Autolock guard(object->mMemoryMapLock);
            if (mem->ctc.video) return;
            memcpy(mem->mHidlHeapMemData, mem->ctcPayload, mem->mBufSize);
        }
        CameraFrameMetadata hidlMetadata;""")
    anchor = "    native_handle_t* handle = nullptr;\n    if (object->mMetadataMode)"
    text = edit(text, anchor, """    if (msg_type == CAMERA_MSG_VIDEO_FRAME && ctcCamera(object->mDevice) &&
            (object->mMetadataMode || mem->ctc.local)) {
        if (mem->ctc.local && object->mMetadataMode &&
                ctcSubmit(object->mMemoryMap, object->mMemoryMapLock, mem,
                          object->mDeviceCallback, msg_type, timestamp)) return;

        // A malformed metadata frame must never enter the shared-YUV fallback.
        // Keep the vendor allocation until the original handle has returned.
        {
            Mutex::Autolock guard(object->mMemoryMapLock);
            auto it = object->mMemoryMap.find(mem->handle.mId);
            if (mem->ctc.producer || it == object->mMemoryMap.end() ||
                    it->second != mem.get()) return;
        }
        auto* dev = object->mDevice;
        if (dev && dev->ops->release_recording_frame) {
            const auto* original = static_cast<const uint8_t*>(mem->handle.data);
            dev->ops->release_recording_frame(dev, original + index * mem->mBufSize);
        }
        return;
    }
""" + anchor)
    text = edit(text, "if (s == OK && enable) {\n            mMetadataMode = true;",
                "if (s == OK) {\n            mMetadataMode = enable;")
    text = edit(text, "        mDevice->ops->stop_recording(mDevice);", """        mDevice->ops->stop_recording(mDevice);
        Mutex::Autolock guard(mMemoryMapLock);
        for (auto& entry : mMemoryMap) {
            if (entry.second) entry.second->ctc.stop();
        }""")
    text = edit(text, "        CameraHeapMemory* camMemory;", "        sp<CameraHeapMemory> camMemory;")
    anchor = "        void *data = ((uint8_t *) camMemory->mHidlHeapMemData)"
    text = edit(text, anchor, """        if (camMemory->ctc.local) {
            auto original = ctcReturn(mMemoryMap, mMemoryMapLock, camMemory, handle);
            if (original != nullptr) {
                mDevice->ops->release_recording_frame(mDevice, original->handle.data);
            } else {
                ALOGW("CtcHD unmatched frame return");
            }
            return;
        }
""" + anchor)
    text = edit(text, "        outStr = temp;", """        // Report the live, matched pair, not just the files visible on disk.
        if (temp && ctcCamera(mDevice) && strstr(temp, "ctc-wrapper-generation=hd1")) {
            outStr = std::string(temp) + ";ctc-recording-bridge=hd1";
        } else if (temp) {
            outStr = temp;
        }""")
    return edit(text, "        int rc = mDevice->common.close(&mDevice->common);",
                "        int rc = mDevice->common.close(&mDevice->common);\n        mMetadataMode = false;")


def wrapper(text):
    inc = "#include <camera/CameraParameters.h>"
    text = edit(text, inc, inc + '\n#include "CtcModes.h"')
    prefix = "    params.set(android::CameraParameters::KEY_SUPPORTED_PREVIEW_SIZES, "
    listing = """    using P = android::CameraParameters;
    const auto preview = ctc_hd::previewList(id, params.get(P::KEY_SUPPORTED_PREVIEW_SIZES),
                                             params.get(P::KEY_SUPPORTED_VIDEO_SIZES), WRITE);
    params.set(P::KEY_SUPPORTED_PREVIEW_SIZES, preview.c_str());"""
    text = edit(text, prefix + '"640x360,640x480,352x288,320x240,176x144");',
                listing.replace("WRITE", "false") + """
    params.remove("ctc-recording-bridge");
    params.set("ctc-wrapper-generation", "hd1");
    // The CTC blob's 120200 upper bound is an HFR value, not a normal mode.
    const char* fps = params.get(P::KEY_SUPPORTED_PREVIEW_FPS_RANGE);
    if (id == 0 && fps && !strcmp(fps, "(7500,120200)")) {
        params.set(P::KEY_SUPPORTED_PREVIEW_FPS_RANGE, "(7500,30000)");
    }""")
    text = edit(text, prefix + '"640x360,640x480,528x432,352x288,320x240,176x144");\n'
                '    params.set(android::CameraParameters::KEY_PREVIEW_FPS_RANGE, "7500,30000");',
                listing.replace("WRITE", "true") + """
    params.remove("ctc-wrapper-generation");
    params.remove("ctc-recording-bridge");
    if (!ctc_hd::explicitVideoRate(id, params.get(P::KEY_RECORDING_HINT),
                                   params.get(P::KEY_PREVIEW_SIZE),
                                   params.get(P::KEY_PREVIEW_FPS_RANGE))) {
        params.set(P::KEY_PREVIEW_FPS_RANGE, "7500,30000");
    }""")
    # Callbacks are global in this particular HAL. Two opens must not silently
    # swap the memory owner. Keep the vendor's single-camera restriction.
    text = edit(text, "    if (name != NULL) {", """    if (!device || !name) return -EINVAL;
    if (fixed_set_params) return -EBUSY;
    if (name != NULL) {""")
    text = edit(text, "        if (cameraid > num_cameras) {",
                "        if (cameraid < 0 || cameraid >= num_cameras) {")
    text = edit(text, "    free(wrapper_dev);\ndone:", """    free(wrapper_dev);
    free(fixed_set_params);
    fixed_set_params = NULL;
done:""")
    text = edit(text, "fail:\n    if (camera_device) {", """fail:
    free(fixed_set_params);
    fixed_set_params = NULL;
    if (camera_device) {
        if (vendorOpened && camera_device->vendor) {
            camera_device->vendor->common.close(&camera_device->vendor->common);
        }""")
    text = edit(text, "    int num_cameras = 0;", "    int num_cameras = 0;\n    bool vendorOpened = false;")
    return edit(text, "        camera_ops = (camera_device_ops_t*)malloc(",
                "        vendorOpened = true;\n        camera_ops = (camera_device_ops_t*)malloc(")


def changes(tree):
    files = {}
    for name, digest in PINNED.items():
        raw = (tree / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("wrong base: " + str(name))
        transform = {".h": header, ".cpp": provider}[name.suffix] if name.parent == DEVICE else wrapper
        files[name] = transform(raw.decode()).encode()
    for name in (DEVICE / "CtcFrame.h", DEVICE / "CtcLegacy.h", WRAPPER / "CtcModes.h"):
        files[name] = (HERE / name.name).read_bytes().replace(b"\r\n", b"\n")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path)
    parser.add_argument("overlay", type=Path)
    args = parser.parse_args()
    tree, overlay = args.tree.resolve(), args.overlay.resolve()
    if tree == overlay or tree in overlay.parents or overlay in tree.parents:
        parser.error("use an isolated overlay outside the Android source")
    blobs = changes(tree)
    for name, blob in blobs.items():
        out = overlay / name
        if out.resolve() != out or (out.exists() and out.read_bytes() != blob):
            parser.error("refusing to replace: " + str(name))
    for name, blob in blobs.items():
        out = overlay / name
        out.parent.mkdir(parents=True, exist_ok=True)
        if not out.exists():
            with out.open("xb") as handle:
                handle.write(blob)
        print(hashlib.sha256(blob).hexdigest(), name.as_posix())


if __name__ == "__main__":
    main()
