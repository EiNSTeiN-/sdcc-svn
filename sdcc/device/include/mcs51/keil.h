/* C51 register interfaces for SDCC MCS-51. See KEIL.md for bus effects. */
#ifndef __SDCC_MCS51_KEIL_H
#define __SDCC_MCS51_KEIL_H

#include <stdint.h>

#ifndef __SDCC_KEIL_GENERIC_POINTERS
#error "Use --keil-data or --keil-generic-pointers with <mcs51/keil.h>"
#endif

/* All slots are byte ranges in XDATA. The ranges may overlap. */
void *_keil_gptrmove(volatile void __xdata *dst, const volatile void __xdata *src) __keil;
uint16_t _keil_wordmove(volatile void __xdata *dst, const volatile void __xdata *src) __keil;
uint8_t _keil_descmove(volatile void __xdata *dst, const volatile void __xdata *src) __keil;

#endif
