/* 只构建 arm64-v8a。位计数、二进制反转都在本机指令中完成。 */
#include <jni.h>
#include <stdint.h>
_Static_assert(sizeof(void*) == 8 && sizeof(long) == 8 && sizeof(jlong) == 8, "lp64");
#ifndef __aarch64__
#error "provide an AArch64 compiler"
#endif
JNIEXPORT jint JNICALL Java_org_ctclab_bits_Engine_width(JNIEnv *env, jclass cls) {
    (void)env;(void)cls;
    return (int)(8*sizeof(void*));
}
JNIEXPORT jlong JNICALL Java_org_ctclab_bits_Engine_reverse(JNIEnv *env, jclass cls, jlong value) {
    (void)env;(void)cls;
    return (jlong)__builtin_bitreverse64((uint64_t)value);
}
JNIEXPORT jint JNICALL Java_org_ctclab_bits_Engine_info(JNIEnv *env, jclass cls, jlong value) {
    (void)env;(void)cls;
    uint64_t v = (uint64_t)value;
    unsigned used = v ? 64u - (unsigned)__builtin_clzll(v) : 0u;
    return (jint)((used<<8) | (unsigned)__builtin_popcountll(v));
}
