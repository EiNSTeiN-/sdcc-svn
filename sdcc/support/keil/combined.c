/* The caller, worker and callback execute in different CODE banks.
   Automatic storage follows the selected data model. */
#include <mcs51/keil.h>

typedef const volatile uint8_t *source;
typedef uint8_t (*completion)(uint8_t) __keil __keil_regs(ACC, R7);

__sfr __at(0x90) selector;
volatile __data __at(0x35) uint8_t marker;
volatile __xdata __at(0x42fe) uint8_t slots[4];
volatile __xdata __at(0x4451) uint8_t trace[9];
volatile __xdata __at(0x4639) uint8_t input;
volatile __xdata __at(0x48ff) uint16_t result;

uint8_t left(uint8_t n) __keil
{
    volatile uint8_t local[6];
    local[5] = n;
    return local[5] + 2;
}

uint8_t right(uint8_t n) __keil
{
    volatile uint8_t local[6];
    local[5] = n;
    return local[5] ^ 0x3a;
}

__bit commit(volatile uint16_t __xdata *dest, uint16_t value)
    __keil __keil_regs(CY, DPTR, R67)
{
    *dest = value;
    return 1;
}

uint8_t finish(uint8_t n) __keil __keil_regs(ACC, R7) __keil_bank(3, 0x73)
{
    trace[3] = selector;
    trace[4] = marker;
    return n + 3;
}

uint8_t work(source first, source second, uint16_t word, completion done)
    __keil __keil_params(__xdata, 0x49fc, 1, 12) __keil_bank(2, 0x62)
{
    volatile uint8_t saved[5];
    trace[1] = selector;
    trace[2] = marker;
    saved[4] = *first;
    if (!commit(&result, word))
        return 0;
    saved[1] = done(*second);
    trace[5] = selector;
    trace[6] = marker;
    return saved[1] + saved[4];
}

uint8_t submit(uint8_t n) __keil __keil_bank(1, 0x51)
{
    volatile uint8_t saved[4];
    source previous;

    saved[3] = left(n);
    saved[1] = right(n);
    previous = _keil_gptrmove(&slots[1], &slots[0]);
    trace[0] = work(previous, &input, 0xabcd, finish);
    trace[7] = selector;
    trace[8] = marker;
    return trace[0] ^ saved[3] ^ saved[1];
}

void stop(void) {}
void main(void) { stop(); }
