#include <stdint.h>

volatile __xdata __at(0x4580) uint8_t calls;

uint8_t visit(uint8_t n)
{
    ++calls;
    return n;
}

/* Each call saves the loop variable across an ordinary SDCC call.
 * Nine calls fit in a relative branch after active-bank expansion.
 * A tenth call takes both ends of the while loop out of range. */
#define THREE(n) visit(n); visit(n); visit(n)
#define NINE(n)  THREE(n); THREE(n); THREE(n)
#define TEN(n)   NINE(n); visit(n)

uint8_t near_loop(uint8_t n)
{
    while (n) {
        NINE(n);
        --n;
    }
    return n;
}

uint8_t far_loop(uint8_t n)
{
    while (n) {
        TEN(n);
        --n;
    }
    return n;
}

uint8_t far_countdown(uint8_t n)
{
    do {
        TEN(n);
    } while (--n);
    return n;
}

uint8_t named_countdown(uint8_t n) __keil __keil_regs(R7, R7)
{
    do {
        TEN(n);
    } while (--n);
    return n;
}

uint8_t far_carry(uint8_t n)
{
    do {
        TEN(n);
    } while (calls < n);
    return n;
}

uint8_t far_switch(uint8_t n)
{
    switch (n) {
    case 0:
        TEN(n);
        return 0xb0;
    case 1: return 0xb1;
    case 2: return 0xb2;
    case 3: return 0xb3;
    case 4: return 0xb4;
    default: return n;
    }
}

/* Nine calls occupy 117 bytes after register saves are expanded. Five
 * increments of a direct byte take the forward displacement to +127.
 * Incrementing the register n in the second function adds one byte. */
volatile __data __at(0x48) uint8_t pad;
#define LIMIT_BODY(n) NINE(n); ++pad; ++pad; ++pad; ++pad; ++pad
#define LIMIT_PAIR(name, condition)                 \
    uint8_t name ## _127(uint8_t n)                 \
    {                                               \
        if (condition) { LIMIT_BODY(n); }           \
        return n;                                   \
    }                                               \
    uint8_t name ## _128(uint8_t n)                 \
    {                                               \
        if (condition) { LIMIT_BODY(n); ++n; }      \
        return n;                                   \
    }

LIMIT_PAIR(nonzero, n)
LIMIT_PAIR(zero, !n)
LIMIT_PAIR(below, n < 30)
LIMIT_PAIR(above, n >= 30)
LIMIT_PAIR(bit_set, n & 2)
LIMIT_PAIR(bit_clear, !(n & 2))

void stop(void) {}
void main(void) { stop(); }
