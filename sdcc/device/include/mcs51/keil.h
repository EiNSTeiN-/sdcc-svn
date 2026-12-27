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

/* These interfaces can also describe fixed entries with __keil_entry.
   Register groups are written from most to least significant byte. */
uint8_t _keil_read_at(const volatile void *p, uint16_t offset) __keil __keil_regs(ACC, R321, DPTR);
uint16_t _keil_read_word(const volatile void *p) __keil __keil_regs(BA, R321);
void _keil_write_word(volatile void *p, uint16_t value) __keil __keil_regs(VOID, R321, AB);
void *_keil_load_plus(const volatile void __xdata *slot, uint16_t offset) __keil __keil_regs(R321, DPTR, BR7);
uint32_t _keil_load_long0(const volatile void __xdata *p) __keil __keil_regs(R0123, DPTR);
uint32_t _keil_load_long(const volatile void __xdata *p) __keil __keil_regs(R4567, DPTR);
void _keil_copy2(volatile void *dst, const volatile void *src) __keil __keil_regs(VOID, R540, R321);

#endif
