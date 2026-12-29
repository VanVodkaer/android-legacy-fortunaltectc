/* Read-only guest, one child per test. No phone or physical peripheral required. */
static int haltest(int arch) {
    if(arch!=32)die("expected 32-bit image");
    int f=open("/g/data/local/tmp/ctc-hal",O_WRONLY|O_CREAT|O_EXCL,0755);
    if(f<0)die("create local test binary");
    int in=open("/ctc-hal",O_RDONLY); if(in<0)die("guest binary");
    char bytes[16384]; ssize_t n=0;
    while((n=read(in,bytes,sizeof(bytes)))>0)if(write(f,bytes,n)!=n)die("copy guest binary");
    if(n<0)die("read guest binary");
    close(in);close(f);
    char *entries[]={
        "/vendor/lib/hw/camera.msm8916.so",
        "/vendor/lib/hw/camera.vendor.msm8916.so",
        "/vendor/lib/hw/sensors.msm8916.so",
        "/vendor/lib/hw/sensors.vendor.msm8916.so",
        "/vendor/lib/hw/nfc_nci.msm8916.so",
        "/vendor/lib/hw/gralloc.msm8916.so",
        "/vendor/lib/hw/hwcomposer.msm8916.so",
        "/vendor/lib/hw/audio.primary.msm8916.so",
        "/vendor/lib/libsec-ril.so",
        "/vendor/lib/libsec-ril-dsds.so",
        "/vendor/lib/libmmjpeg_interface.so",
        "/vendor/lib/libqomx_jpegenc.so"
    };
    int count=0;
    for(unsigned i=0;i<sizeof(entries)/sizeof(*entries);i++) {
        char *argv[]={"/data/local/tmp/ctc-hal",entries[i],NULL};
        printf("TEST_LOAD %s\n",entries[i]);
        if(run(argv,arch)==0)count++;
    }
    printf("BIONIC_SUMMARY ok=%d total=%zu\n",count,sizeof(entries)/sizeof(*entries));
    char *ld[]={"/system/bin/linker","--list","/vendor/bin/mm-qcamera-daemon",NULL};
    int failed=run(ld,arch);
    printf("CAMERA_DAEMON_LINKER_LIST failed=%d\n",failed);
    return failed||count!=12;
}

