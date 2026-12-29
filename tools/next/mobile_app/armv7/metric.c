/* ARMv7 implementation. A 64-bit Java value is a pair of 32-bit words. */
#include <jni.h>
#include <stdint.h>
#if !defined(__arm__) || defined(__aarch64__)
#error "This target requires an ARMv7 compiler"
#endif
_Static_assert(sizeof(void*)==4 && sizeof(jlong)==8,"armv7");
JNIEXPORT jint JNICALL Java_org_ctclab_bits_Engine_width(JNIEnv *env, jclass cls) {
    (void)env;(void)cls;
    return sizeof(void*)*8;
}
JNIEXPORT jlong JNICALL Java_org_ctclab_bits_Engine_reverse(JNIEnv *env,jclass cls,jlong num) {
    (void)env;(void)cls;
    uint64_t x=(uint64_t)num;
    uint32_t lo=(uint32_t)x,hi=(uint32_t)(x>>32);
    return (jlong)(((uint64_t)__builtin_bitreverse32(lo)<<32)|__builtin_bitreverse32(hi));
}
JNIEXPORT jint JNICALL Java_org_ctclab_bits_Engine_info(JNIEnv *env,jclass cls,jlong num) {
    (void)env;(void)cls;
    uint64_t x=(uint64_t)num;
    uint32_t lo=(uint32_t)x,hi=(uint32_t)(x>>32);
    unsigned width=hi ? (64-__builtin_clz(hi)) : (lo?(32-__builtin_clz(lo)):0);
    return (jint)((width<<8)|(__builtin_popcount(lo)+__builtin_popcount(hi)));
}

