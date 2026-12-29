/* SPDX-License-Identifier: Apache-2.0
 * Opaque virtual display only. Pixel bytes are R,G,B,A, row stride is in pixels.
 * No formats, protected content, scaling or transforms are inferred from data. */
#ifndef CTC_VIRT_RGBA_H
#define CTC_VIRT_RGBA_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif
enum CtcBlend { CTC_OPAQUE=0, CTC_PREMULT=1 };
struct CtcRect { int32_t l,t,r,b; };
struct CtcBitmap { uint8_t *data; size_t bytes; int32_t w,h,stride; };
struct CtcPlace { struct CtcRect crop,frame; int32_t blend; uint8_t alpha; };
bool ctc_valid_shape(struct CtcBitmap);
bool ctc_valid_rect(struct CtcRect);
bool ctc_valid_place(struct CtcBitmap,struct CtcPlace);
bool ctc_black(struct CtcBitmap);
bool ctc_over(struct CtcBitmap,struct CtcBitmap,struct CtcPlace,struct CtcRect);
#ifdef __cplusplus
}
#endif
#endif
