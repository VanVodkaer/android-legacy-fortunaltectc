// SPDX-License-Identifier: Apache-2.0
// QEMU virt / Android 13 lab only. An RGB CPU fast path over the AOSP 2.1 fbdev adapter.
// AOSP handles client composition whenever the complete display cannot be handled.
#include "hwc2onfbadapter/HWC2OnFbAdapter.h"
#include <hardware/fb.h>
#include <hardware/gralloc.h>
#include <hardware/hwcomposer_defs.h>
#include <log/log.h>
#include <sync/sync.h>
#include <sys/stat.h>
#include <cutils/ashmem.h>
#include <cmath>
#include <algorithm>
#include <map>
#include <vector>
#include <type_traits>
#include <cstring>
#include <new>
#include <time.h>
#include <unistd.h>
#include "gralloc_priv.h"
#include "rgba.h"
namespace {
using Id=hwc2_layer_t;
using Screen=hwc2_display_t;
using Base=android::HWC2OnFbAdapter;
using Dev=hwc2_device_t;
using Func=hwc2_function_pointer_t;
struct Layer {
    buffer_handle_t buffer=nullptr;
    int32_t type=HWC2_COMPOSITION_INVALID;
    int32_t blend=HWC2_BLEND_MODE_NONE, transform=0, space=HAL_DATASPACE_UNKNOWN;
    uint32_t z=0;
    float alpha=1.f;
    hwc_frect_t crop{};
    hwc_rect_t frame{};
    bool region=false,regionOK=false;
    std::vector<CtcRect> clips;
    CtcPlace placement{};
    CtcBitmap bitmap{};
};
static CtcRect coords(const hwc_rect_t& r) {return {r.left,r.top,r.right,r.bottom};}
static int64_t microseconds(){
    timespec now{};clock_gettime(CLOCK_MONOTONIC,&now);
    return int64_t(now.tv_sec)*1000000+now.tv_nsec/1000;
}
static bool integer(float v) {
    return std::isfinite(v) && v>=0 && v<=4096 && std::floor(v)==v;
}
static bool matches(buffer_handle_t buffer,CtcBitmap& b,int32_t blend) {
    if(!buffer || private_handle_t::validate(buffer)!=0)return false;
    auto* h=static_cast<const private_handle_t*>(buffer);
    if(h->ctcVersion!=0x43544331 || h->offset || h->flags || h->fd<0 || h->size<=0 ||
       (h->ctcUsage&GRALLOC_USAGE_PROTECTED)!=0) return false;
    if(h->ctcFormat!=HAL_PIXEL_FORMAT_RGBA_8888 &&
       !(h->ctcFormat==HAL_PIXEL_FORMAT_RGBX_8888 && blend==HWC2_BLEND_MODE_NONE))return false;
    b={nullptr,size_t(h->size),h->ctcWidth,h->ctcHeight,h->ctcStride};
    if(!ctc_valid_shape(b))return false;
    struct stat st{};
    if(fstat(h->fd,&st))return false;
    if(S_ISREG(st.st_mode))return st.st_size>=h->size;
    return S_ISCHR(st.st_mode) && ashmem_get_size_region(h->fd)>=h->size;
}
static const char* prepare(Layer& l) {
    if(l.type!=HWC2_COMPOSITION_DEVICE)return "requested-other";
    if(!l.regionOK)return "visibility";
    if(l.transform)return "transform";
    if(l.space!=HAL_DATASPACE_UNKNOWN && l.space!=HAL_DATASPACE_V0_SRGB && l.space!=HAL_DATASPACE_SRGB)return "dataspace";
    if(l.blend!=HWC2_BLEND_MODE_NONE && l.blend!=HWC2_BLEND_MODE_PREMULTIPLIED)return "blend";
    if(!std::isfinite(l.alpha) || l.alpha<0 || l.alpha>1)return "alpha";
    if(!matches(l.buffer,l.bitmap,l.blend))return "buffer";
    auto& c=l.crop;
    if(!integer(c.left)||!integer(c.top)||!integer(c.right)||!integer(c.bottom))return "fraction";
    l.placement={{int(c.left),int(c.top),int(c.right),int(c.bottom)},coords(l.frame),
                 l.blend==HWC2_BLEND_MODE_NONE?CTC_OPAQUE:CTC_PREMULT,uint8_t(l.alpha*255.f+0.5f)};
    return ctc_valid_place(l.bitmap,l.placement)?nullptr:"placement";
}
struct Mapping {
    const gralloc_module_t* g;
    buffer_handle_t h;
    CtcBitmap image;
    bool held=false;
    Mapping(const gralloc_module_t* gr,buffer_handle_t handle,CtcBitmap b,int use):g(gr),h(handle),image(b) {
        void* p=nullptr;
        held=(g->lock(g,h,use,0,0,b.w,b.h,&p)==0);
        image.data=held?static_cast<uint8_t*>(p):nullptr;
    }
    Mapping(const Mapping&)=delete;
    Mapping& operator=(const Mapping&)=delete;
    ~Mapping(){if(held)g->unlock(g,h);}
};
struct Display final : Base {
    framebuffer_device_t* fb;
    const gralloc_module_t* gr;
    alloc_device_t* alloc;
    buffer_handle_t frame;
    CtcBitmap target;
    std::map<Id,Layer> layers;
    Func (*aosp)(Dev*,int32_t);
    bool device=false,identity=true,failed=false;
    unsigned direct=0,fallback=0,changes=0;
    int64_t micros=0;
    Display(framebuffer_device_t* f,const gralloc_module_t* g,alloc_device_t* a,buffer_handle_t buf,CtcBitmap b)
        :Base(f),fb(f),gr(g),alloc(a),frame(buf),target(b),aosp(getFunction){}
    const char* allowed() {
        if(failed || !frame)return "disabled";
        if(!identity)return "matrix";
        if(layers.empty()||layers.size()>32)return "count";
        for(auto& it:layers) {
            const char* why=prepare(it.second);
            if(why)return why;
        }
        return nullptr;
    }
    bool draw() {
        if(allowed())return false;
        std::vector<Layer*> order;
        for(auto& it:layers)order.push_back(&it.second);
        std::sort(order.begin(),order.end(),[](auto* a,auto* b){return a->z<b->z;});
        {
            Mapping dst(gr,frame,target,GRALLOC_USAGE_SW_WRITE_OFTEN);
            if(!dst.image.data || !ctc_black(dst.image))return false;
            for(Layer* l:order) {
                if(l->clips.empty() || l->placement.alpha==0)continue;
                Mapping src(gr,l->buffer,l->bitmap,GRALLOC_USAGE_SW_READ_OFTEN);
                if(!src.image.data)return false;
                for(auto r:l->clips)
                    if(!ctc_over(dst.image,src.image,l->placement,r))return false;
            }
        }
        return fb->post(fb,frame)==0;
    }
};
static Display& d(Dev* dev){return *static_cast<Display*>(dev);}
template<typename P>static P old(Dev* dev,int32_t which){
    return reinterpret_cast<P>(d(dev).aosp(dev,which));
}
static int32_t create(Dev* dev,Screen display,Id* out) {
    int r=old<HWC2_PFN_CREATE_LAYER>(dev,HWC2_FUNCTION_CREATE_LAYER)(dev,display,out);
    if(!r)d(dev).layers.emplace(*out,Layer{});
    return r;
}
static int32_t destroy(Dev* dev,Screen display,Id layer) {
    int r=old<HWC2_PFN_DESTROY_LAYER>(dev,HWC2_FUNCTION_DESTROY_LAYER)(dev,display,layer);
    if(!r)d(dev).layers.erase(layer);
    return r;
}
template<class Set>static int32_t update(Dev* dev,Screen display,Id id,Set action) {
    auto& v=d(dev);
    if(display!=v.getDisplayId())return HWC2_ERROR_BAD_DISPLAY;
    auto it=v.layers.find(id);
    if(it==v.layers.end())return HWC2_ERROR_BAD_LAYER;
    action(it->second);
    v.setState(Base::State::MODIFIED);
    return HWC2_ERROR_NONE;
}
static int32_t buffer(Dev* dev,Screen display,Id id,buffer_handle_t h,int32_t fence) {
    if(fence>=0) {
        const int ok=sync_wait(fence,3000);
        ::close(fence);
        if(ok)return HWC2_ERROR_NO_RESOURCES;
    }
    auto& v=d(dev);
    if(display!=v.getDisplayId())return HWC2_ERROR_BAD_DISPLAY;
    auto it=v.layers.find(id);
    if(it==v.layers.end())return HWC2_ERROR_BAD_LAYER;
    it->second.buffer=h;
    return HWC2_ERROR_NONE;
}
#define SCALAR(name,field,T) static int32_t name(Dev* dev,Screen display,Id layer,T a){ \
    return update(dev,display,layer,[&](Layer& l){l.field=a;}); }
SCALAR(composition,type,int32_t)
SCALAR(transform,transform,int32_t)
SCALAR(blend,blend,int32_t)
SCALAR(dataspace,space,int32_t)
SCALAR(alpha,alpha,float)
SCALAR(zorder,z,uint32_t)
SCALAR(frame,frame,hwc_rect_t)
SCALAR(crop,crop,hwc_frect_t)
#undef SCALAR
static int32_t region(Dev* dev,Screen display,Id id,hwc_region_t r){
    return update(dev,display,id,[&](Layer& l){
        l.clips.clear();l.region=true;l.regionOK=false;
        if(r.numRects>96 || (r.numRects && !r.rects))return;
        for(size_t i=0;i<r.numRects;i++) {
            CtcRect c=coords(r.rects[i]);
            if(!ctc_valid_rect(c))return;
            for(auto a:l.clips)
                if(a.l<c.r && c.l<a.r && a.t<c.b && c.t<a.b)return;
            l.clips.push_back(c);
        }
        l.regionOK=true;
    });
}
static int32_t matrix(Dev* dev,Screen display,const float* m,int32_t hint) {
    auto& v=d(dev);
    if(display!=v.getDisplayId())return HWC2_ERROR_BAD_DISPLAY;
    bool exact=m!=nullptr;
    if(m)for(int i=0;i<16;i++)exact&=(m[i]==((i%5==0)?1.f:0.f));
    v.identity=(hint==HAL_COLOR_TRANSFORM_IDENTITY && (!m||exact)) ||
               (hint==HAL_COLOR_TRANSFORM_ARBITRARY_MATRIX && exact);
    if(++v.changes<=10)
        ALOGI("CTC_MATRIX hint=%d exact=%d units=%d diag=%g,%g,%g,%g",hint,exact,v.identity,
              m?double(m[0]):0.,m?double(m[5]):0.,m?double(m[10]):0.,m?double(m[15]):0.);
    v.setState(Base::State::MODIFIED);
    return v.identity?HWC2_ERROR_NONE:HWC2_ERROR_UNSUPPORTED;
}
static int32_t validate(Dev* dev,Screen display,uint32_t* types,uint32_t* req) {
    auto& v=d(dev);
    if(display!=v.getDisplayId())return HWC2_ERROR_BAD_DISPLAY;
    auto reason=v.allowed();
    v.device=!reason;
    for(auto& it:v.layers)v.markLayerDirty(it.first,reason && it.second.type!=HWC2_COMPOSITION_CLIENT);
    if(reason && (++v.fallback<=5||v.fallback%25==0)){
        ALOGI("CTC_COMPOSE client=%u reason=%s layers=%zu",v.fallback,reason,v.layers.size());
        size_t left=4;
        for(auto& item:v.layers) {
            if(left--==0)break;
            const auto& l=item.second;
            ALOGI("CTC_LAYER type=%d region=%d space=%d blend=%d transform=%d buffer=%d z=%u",
                  l.type,l.regionOK,l.space,l.blend,l.transform,l.buffer!=nullptr,l.z);
        }
    }
    return old<HWC2_PFN_VALIDATE_DISPLAY>(dev,HWC2_FUNCTION_VALIDATE_DISPLAY)(dev,display,types,req);
}
static int32_t accept(Dev* dev,Screen display) {
    auto& v=d(dev);
    int r=old<HWC2_PFN_ACCEPT_DISPLAY_CHANGES>(dev,HWC2_FUNCTION_ACCEPT_DISPLAY_CHANGES)(dev,display);
    if(!r && !v.device)for(auto& it:v.layers)it.second.type=HWC2_COMPOSITION_CLIENT;
    return r;
}
static int32_t present(Dev* dev,Screen display,int32_t* fence) {
    auto& v=d(dev);
    if(display!=v.getDisplayId())return HWC2_ERROR_BAD_DISPLAY;
    if(v.getState()!=Base::State::VALIDATED)return HWC2_ERROR_NOT_VALIDATED;
    if(!v.device)
        return old<HWC2_PFN_PRESENT_DISPLAY>(dev,HWC2_FUNCTION_PRESENT_DISPLAY)(dev,display,fence);
    const int64_t start=microseconds();
    if(!v.draw()) {
        v.failed=true;v.device=false;v.setState(Base::State::MODIFIED);
        ALOGE("CTC_COMPOSE frame unavailable; requesting client composition");
        return HWC2_ERROR_NOT_VALIDATED;
    }
    v.micros+=microseconds()-start;
    if(++v.direct<=4 || v.direct%25==0)
        ALOGI("CTC_COMPOSE cpu=%u fallback=%u layers=%zu us=%lld",v.direct,v.fallback,v.layers.size(),(long long)v.micros);
    *fence=-1;
    return HWC2_ERROR_NONE;
}
static Func lookup(Dev* dev,int32_t id) {
#define FN(key,fn) case HWC2_FUNCTION_##key: { \
        static_assert(std::is_same<decltype(&fn),HWC2_PFN_##key>::value,"HWC2 ABI"); \
        return reinterpret_cast<Func>(&fn); }
    switch(id) {
        FN(CREATE_LAYER,create)
        FN(DESTROY_LAYER,destroy)
        FN(SET_LAYER_COMPOSITION_TYPE,composition)
        FN(SET_LAYER_BUFFER,buffer)
        FN(SET_LAYER_BLEND_MODE,blend)
        FN(SET_LAYER_DATASPACE,dataspace)
        FN(SET_LAYER_PLANE_ALPHA,alpha)
        FN(SET_LAYER_SOURCE_CROP,crop)
        FN(SET_LAYER_DISPLAY_FRAME,frame)
        FN(SET_LAYER_Z_ORDER,zorder)
        FN(SET_LAYER_TRANSFORM,transform)
        FN(SET_LAYER_VISIBLE_REGION,region)
        FN(SET_COLOR_TRANSFORM,matrix)
        FN(VALIDATE_DISPLAY,validate)
        FN(ACCEPT_DISPLAY_CHANGES,accept)
        FN(PRESENT_DISPLAY,present)
        default:return d(dev).aosp(dev,id);
    }
#undef FN
}
static int release(hw_device_t* device){
    auto* v=static_cast<Display*>(reinterpret_cast<Dev*>(device));
    v->close();
    if(v->frame)v->alloc->free(v->alloc,v->frame);
    gralloc_close(v->alloc);
    delete v;
    return 0;
}
} // namespace
// Keep the real framebuffer adapter path and its PresentFenceIsNotReliable flag.
// No independent HWC2 device is advertised. If setup fails the caller still owns fb.
extern "C" hwc2_device_t* ctc_fb_adapter(const hw_module_t* hw,framebuffer_device_t* fb) {
    if(!hw || !fb || !hw->id || std::strcmp(hw->id,GRALLOC_HARDWARE_MODULE_ID))return nullptr;
    auto* gr=reinterpret_cast<const gralloc_module_t*>(hw);
    alloc_device_t* alloc=nullptr;
    if(gralloc_open(hw,&alloc))return nullptr;
    CtcBitmap b{};int stride=0;buffer_handle_t frame=nullptr;
    const int fmt=HAL_PIXEL_FORMAT_RGBA_8888;
    // QEMU virtio-gpu reports BGRA. fb_post copies raw client RGBA bytes.
    // Keep identical bytes for both paths. The lab viewer then swaps R/B once.
    if(fb->width>0 && fb->height>0 && fb->width<=2048 && fb->height<=2048 &&
       fb->format==HAL_PIXEL_FORMAT_BGRA_8888 &&
       !alloc->alloc(alloc,fb->width,fb->height,fmt,GRALLOC_USAGE_SW_WRITE_OFTEN|GRALLOC_USAGE_SW_READ_OFTEN,&frame,&stride)){
        if(!matches(frame,b,HWC2_BLEND_MODE_NONE) || stride!=int(fb->stride) || stride!=b.stride) {
            alloc->free(alloc,frame);frame=nullptr;
        }
    }
    ALOGI("CTC_COMPOSE start width=%u height=%u format=%d stride=%d enabled=%d",fb->width,fb->height,fb->format,stride,frame!=nullptr);
    if(!frame){gralloc_close(alloc);return nullptr;}
    Display* v=new(std::nothrow) Display(fb,gr,alloc,frame,b);
    if(!v){alloc->free(alloc,frame);gralloc_close(alloc);return nullptr;}
    v->common.close=release;
    v->getFunction=lookup;
    return v;
}

