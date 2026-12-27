#include "named.h"

uint8_t at(reader_ptr p, uint16_t offset) READ_ABI
{
    return p[offset];
}

uint16_t rotate(uint16_t word) __keil __keil_regs(BA, AB)
{
    return word;
}

uint32_t load0(xptr p) __keil __keil_regs(R0123, DPTR)
{
    return *(const volatile uint32_t __xdata *)p;
}

void *other(void *p) __keil __keil_regs(R540, R321)
{
    return p;
}

/* A DPTR destination and a register value need no staging. */
void store_byte(volatile uint8_t __xdata *dest, uint8_t value)
    __keil __keil_regs(VOID, DPTR, R5)
{
    *dest = value;
}

__bit store_word(volatile uint16_t __xdata *dest, uint16_t value)
    __keil __keil_regs(CY, DPTR, R67)
{
    *dest = value;
    return 1;
}

__bit store_long(uint32_t value, volatile uint32_t __xdata *dest)
    __keil __keil_regs(CY, R4567, DPTR)
{
    *dest = value;
    return 0;
}

uint8_t from_acc(uint8_t x) __keil __keil_regs(ACC, ACC)
{
    return x ^ 0x3c;
}

__bit status(uint8_t x) __keil __keil_regs(CY, R5)
{
    return x == 0x57;
}
