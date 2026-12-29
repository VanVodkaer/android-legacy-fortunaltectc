// Query only the phone's public WPD device metadata, never open its storage.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <objbase.h>
#include <PortableDeviceApi.h>
#include <PortableDevice.h>
#include <wrl/client.h>
#include <cstdio>
#include <cwchar>
#include <string>
#include <vector>

using Microsoft::WRL::ComPtr;
#define CHECK_HR(x) do { const HRESULT status=(x); if (FAILED(status)) { \
    std::fprintf(stderr,"WPD call at line %d returned %08lx\n",__LINE__,(unsigned long)status);return 2;} } while(0)

static int query(){
    ComPtr<IPortableDeviceManager> manager;
    CHECK_HR(CoCreateInstance(CLSID_PortableDeviceManager,nullptr,CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(&manager)));
    DWORD n=0;
    CHECK_HR(manager->RefreshDeviceList());
    CHECK_HR(manager->GetDevices(nullptr,&n));
    if(!n || n>128) {
        std::printf("WPD metadata unavailable (object count %lu)\n",n);
        return 3;
    }
    std::vector<PWSTR> ids(n,nullptr);
    CHECK_HR(manager->GetDevices(ids.data(),&n));
    std::wstring selected;
    unsigned count=0;
    for(auto s:ids) {
        if(!s) continue;
        std::wstring id(s);
        if(id.size()>0 && id.size()<8192) {
            CharUpperBuffW(id.data(),(DWORD)id.size());
            if(id.find(L"VID_04E8&PID_6860")!=std::wstring::npos &&
               id.find(L"MS_COMP_MTP")!=std::wstring::npos) {
                selected=s;
                ++count;
            }
        }
        CoTaskMemFree(s);
    }
    std::printf("Matching Samsung MTP devices: %u\n",count);
    if(count!=1) return 4;
    ComPtr<IPortableDeviceValues> client;
    CHECK_HR(CoCreateInstance(CLSID_PortableDeviceValues,nullptr,CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(&client)));
    CHECK_HR(client->SetStringValue(WPD_CLIENT_NAME,L"SM-G5309W version check"));
    CHECK_HR(client->SetUnsignedIntegerValue(WPD_CLIENT_MAJOR_VERSION,1));
    CHECK_HR(client->SetUnsignedIntegerValue(WPD_CLIENT_MINOR_VERSION,0));
    CHECK_HR(client->SetUnsignedIntegerValue(WPD_CLIENT_REVISION,0));
    CHECK_HR(client->SetUnsignedIntegerValue(WPD_CLIENT_DESIRED_ACCESS,GENERIC_READ));
    ComPtr<IPortableDevice> phone;
    CHECK_HR(CoCreateInstance(CLSID_PortableDeviceFTM,nullptr,CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(&phone)));
    CHECK_HR(phone->Open(selected.c_str(),client.Get()));
    ComPtr<IPortableDeviceContent> objects;
    CHECK_HR(phone->Content(&objects));
    ComPtr<IPortableDeviceProperties> properties;
    CHECK_HR(objects->Properties(&properties));
    ComPtr<IPortableDeviceKeyCollection> keys;
    CHECK_HR(CoCreateInstance(CLSID_PortableDeviceKeyCollection,nullptr,CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(&keys)));
    const struct {const PROPERTYKEY *key;const char *label;} ask[]={
        {&WPD_DEVICE_MANUFACTURER,"Manufacturer"},
        {&WPD_DEVICE_MODEL,"Model"},
        {&WPD_DEVICE_FIRMWARE_VERSION,"Firmware"},
        {&WPD_DEVICE_PROTOCOL,"Protocol"}
    };
    for(auto& field:ask) CHECK_HR(keys->Add(*field.key));
    ComPtr<IPortableDeviceValues> values;
    CHECK_HR(properties->GetValues(WPD_DEVICE_OBJECT_ID,keys.Get(),&values));
    for(auto& field:ask) {
        PWSTR text=nullptr;
        if(SUCCEEDED(values->GetStringValue(*field.key,&text)) && text) {
            std::printf("%s: %.150ls\n",field.label,text);
            CoTaskMemFree(text);
        }
    }
    phone->Close();
    return 0;
}
int main(){
    CHECK_HR(CoInitializeEx(nullptr,COINIT_MULTITHREADED));
    int status=query();
    CoUninitialize();
    return status;
}
