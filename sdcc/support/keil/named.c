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

uint8_t from_acc(uint8_t x) __keil __keil_regs(ACC, ACC)
{
    return x ^ 0x3c;
}

__bit status(uint8_t x) __keil __keil_regs(CY, R5)
{
    return x == 0x57;
}
