#include <stdint.h>

/* The imported byte producer may clobber R4. Each caller samples once. */
extern uint8_t sample(void) __keil __keil_regs(R7) __keil_entry(0x2374);

uint8_t fold(void) __keil __keil_regs(R7)
{
    uint8_t x = sample();
    return (x ^ (x >> 4) ^ (x >> 5) ^ (x >> 7)) & 3u;
}

uint8_t remainder(void) __keil __keil_regs(B)
{
    enum { choices = 160 };
    uint8_t x = sample();
    return x % choices;
}

uint8_t quotient(uint8_t x) __keil __keil_regs(ACC, R2)
{
    return x / 13;
}

uint8_t reordered(uint8_t x) __keil __keil_regs(R3, R7) __preserves_regs(r7)
{
    return x ^ (x >> 6) ^ (x >> 2);
}

uint8_t protected_sample(void) __keil __keil_regs(B) __preserves_regs(r4)
{
    return sample() % 160;
}

uint16_t word_offset(uint8_t x) __keil __keil_regs(DPTR, R7)
{
    return 0x1234u + x % 251;
}

/* These still need the 16-bit SDCC helper convention. */
uint16_t wide_mod(uint16_t x) __keil __keil_regs(DPTR, R67)
{
    return x % 257u;
}

int16_t signed_div(int16_t x) __keil __keil_regs(DPTR, R67)
{
    return x / 13;
}

int16_t signed_mod(int16_t x) __keil __keil_regs(DPTR, R67)
{
    return x % 13;
}

void stop(void) {}
void main(void) { stop(); }
