#include "registers.h"

volatile __xdata __at(0x4671) uint8_t status;
volatile __xdata __at(0x4672) uint8_t armed;
volatile __xdata __at(0x4684) uint16_t remaining;

uint16_t read_remaining(void) __keil __carry_zero
{
    return remaining;
}

uint8_t product(void) __keil
{
    uint8_t n = status;
    return (uint8_t)(n * (uint16_t)255);
}

uint16_t count(const volatile frame *p) __keil
{
    return p->count;
}

void update(uint16_t n, volatile frame *p) __keil
{
    p->count = n;
}

uint8_t merge(uint8_t a, uint8_t b) __keil
{
    return (a & 0xf8) | b;
}

uint8_t combine(uint8_t a, uint8_t b, uint8_t c) __keil
{
    return a + b + c;
}

__bit same(uint8_t a, uint8_t b) __keil
{
    return a == b;
}

uint16_t select_value(uint16_t a, uint16_t b, uint16_t fallback) __keil
{
    return a != b ? a : fallback;
}

uint8_t sum_bytes(byte_ptr p, uint8_t n) __keil
{
    uint8_t result = 0;
    while (n--)
        result += *p++;
    return result;
}

uint32_t wide(uint32_t n) __keil
{
    return n + 0x0a0b0c0dUL;
}

byte_ptr next_byte(byte_ptr p) __keil
{
    return p + 4;
}

uint8_t read_at(byte_ptr p) __keil
{
    return *p;
}

uint16_t read_known(const volatile __xdata uint16_t *p) __keil
{
    return *p;
}

void arm(void) __acall
{
    armed = 0x57;
}

uint8_t step(uint8_t n) __keil __acall
{
    return n + 5;
}

void sample_status(uint16_t index)
{
    sampled = (uint8_t)index ^ 0xa5;
}
