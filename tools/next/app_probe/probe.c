/* No imports. JNI jlong and jint have identical widths in both ARM ABIs. */
__attribute__((visibility("default")))
long long Java_org_ctclab_probe_ProbeActivity_compute(void *env,void *klass,int n){
    (void)env; (void)klass;
    if(n<0 || n>2048) return -1;
    volatile unsigned result = 0;
    for (int i=0;i<n;i++) result+=(unsigned)i;
    return ((long long)(sizeof(void*)*8)<<32) | result;
}

