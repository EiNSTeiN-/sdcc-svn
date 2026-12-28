/* An ordinary XDATA definition in another translation unit supplies active. */
#include <stdint.h>
extern volatile uint16_t __xdata active;

void publish(volatile uint8_t __xdata *dest, uint8_t first, uint16_t ticks)
    __keil __keil_regs(VOID, DPTR, ACC, R67)
{
    *dest = first;
    active = ticks;
}

void pair(volatile uint16_t __xdata *dest, uint16_t ticks)
    __keil __keil_regs(VOID, DPTR, R67)
{
    *dest = ticks;
    active = ticks;
}

uint8_t publish_low(volatile uint8_t __xdata *dest, uint8_t first, uint16_t ticks)
    __keil __keil_regs(ACC, DPTR, ACC, R67) __preserves_regs(r4, r5, r6, r7)
{
    *dest = first;
    active = ticks;
    return (uint8_t)ticks;
}

uint8_t pair_low(volatile uint16_t __xdata *dest, uint16_t ticks)
    __keil __keil_regs(ACC, DPTR, R67) __preserves_regs(r4, r5, r6, r7)
{
    *dest = ticks;
    active = ticks;
    return (uint8_t)ticks;
}

uint8_t active_low(uint16_t ticks)
    __keil __keil_regs(ACC, R67) __preserves_regs(r4, r5, r6, r7)
{
    active = ticks;
    return (uint8_t)ticks;
}

uint8_t readback(volatile uint16_t __xdata *dest, uint16_t ticks)
    __keil __keil_regs(ACC, DPTR, R67) __preserves_regs(r4, r5, r6, r7)
{
    *dest = ticks;
    active = ticks;
    return (uint8_t)active;
}

void store_first(volatile uint8_t __xdata *dest, uint8_t first)
    __keil __keil_regs(VOID, DPTR, ACC)
{
    *dest = first;
}
