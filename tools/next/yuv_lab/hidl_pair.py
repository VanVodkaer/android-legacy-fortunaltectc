"""Install two strictly matched Android 12L libraries in the private ctcvirt64 image."""
import hashlib,xml.etree.ElementTree as ET
pairs={'lib':('c3b3f0d8e73b4e83a764b66ae135bfde76453541933af6d43499c915ab6d83f7',
              'b338bfa17aa9685b6f52e31ca86a031a539e79a05df174c9ee6927da868b799b'),
       'lib64':('e47a7309d24fdb57ca04aa1c9d4461304b3dd4e012478b93c718483e1cc36839',
                '03607747c63ee3bdfafca98c5ab41198c6e1c5ac8f4127755adb13135b710d17')}
def verify(ok,reason):
    if not ok:raise ValueError(reason)
def manifests(device,framework):
    dv=ET.fromstring(device)
    fw=ET.fromstring(framework)
    verify(dv.attrib['type']=='device' and fw.attrib['type']=='framework','type')
    specs=[(dv,'graphics.mapper','passthrough','2.0','IMapper','default'),
           (dv,'graphics.allocator','hwbinder','2.0','IAllocator','default'),
           (dv,'graphics.composer','hwbinder','2.1','IComposer','default'),
           (fw,'media.c2','hwbinder','1.2','IComponentStore','software')]
    for root,name,transport,version,interface,instance in specs:
        hal,=[entry for entry in root.findall('hal') if entry.findtext('name')=='android.hardware.'+name]
        verify(hal.findtext('transport')==transport and hal.findtext('version')==version,name)
        if transport=='passthrough':verify(hal.find('transport').get('arch')=='32+64',name)
        verify(any(i.findtext('name')==interface and i.findtext('instance')==instance for i in hal.findall('interface')),interface)
def update(d,root):
    manifests(d.read('/system/vendor/etc/vintf/manifest.xml'),d.read('/system/etc/vintf/manifest/manifest_media_c2_software.xml'))
    targets={}
    for sub,(before,after) in pairs.items():
        f='/system/'+sub+'/libhidlbase.so'
        data=(root/sub/'libhidlbase.so').read_bytes()
        verify(hashlib.sha256(d.read(f)).hexdigest()==before and hashlib.sha256(data).hexdigest()==after,f)
        targets[f]=data
    for f,data in targets.items():
        d.replace(f,data)
        verify(data==d.read(f),f)
