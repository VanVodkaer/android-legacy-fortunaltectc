"""Match the vendor manifest to the Rev11 panel, preserving all other HALs."""
from xml.etree import ElementTree as ET
from bootimage import sha256,require
PATH="/system/vendor/etc/vintf/manifest.xml"
ORIGINAL="d9e426e7e82f493c4c5a26c3841eae7bb4362c4a5448e0648340dc609100b775"

def panel_manifest(data):
    require(sha256(data)==ORIGINAL,"unknown manifest")
    name="vendor.lineage.livedisplay"
    root=ET.fromstring(data)
    hal,=[h for h in root.findall("hal") if h.findtext("name")==name]
    # No MDNIE, outdoor, CABC, power_reduce or RGB adjustment on this panel.
    # The normal Android display, backlight, sensor and power HALs remain.
    require({i.findtext("name") for i in hal.findall("interface")}==
            {"IAdaptiveBacklight","IDisplayColorCalibration","IDisplayModes",
             "IReadingEnhancement","ISunlightEnhancement"},"LiveDisplay declarations")
    head=data.index(b'    <hal format="hidl">\n        <name>vendor.lineage.livedisplay</name>')
    end=data.index(b"    </hal>\n",head)+len(b"    </hal>\n")
    v=data[:head]+data[end:]
    root.remove(hal)
    require(ET.tostring(root)==ET.tostring(ET.fromstring(v)) and name.encode() not in v,
            "unexpected HAL changes")
    return v
