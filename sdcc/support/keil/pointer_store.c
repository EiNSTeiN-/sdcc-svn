#include <stdint.h>

#ifndef BUFFER_SPACE
#define BUFFER_SPACE __idata
#endif

typedef volatile uint8_t BUFFER_SPACE *Buffer;
typedef struct {
    Buffer buffer;
    volatile uint8_t mark;
} State;

__sfr __at(0x81) SP;
__sfr __at(0xb1) PSBANK;
volatile BUFFER_SPACE __at(0x60) uint8_t bytes[4];
/* If the pointers are interchanged, mark (44h) becomes the buffer base. */
volatile BUFFER_SPACE __at(0x44) uint8_t guard[4];
volatile __xdata __at(0x5300) uint8_t observed[7];

void advance(volatile uint8_t __idata *p) __nonbanked
{
    ++*p;
}

void sample(volatile uint8_t __idata *p, State __idata *state) __nonbanked
{
    *p = state->mark + 1;
}

uint8_t copy_one(Buffer dest) __reentrant __nonbanked
{
    State state;
    volatile uint8_t value;

    state.buffer = dest;
    state.mark = 0x43;
    advance(&state.mark);
    state.buffer[3] = 12;
    sample(&value, &state);
    /* Keep both field addresses live across a store from a stack slot. */
    state.buffer[2] = value;
    state.buffer[3] += state.buffer[2];
    advance(&state.mark);
    return state.mark;
}

void stop(void) { for (;;) {} }

void main(void)
{
    guard[2] = 0x2a;
    guard[3] = 0xa6;
    observed[0] = SP;
    observed[1] = copy_one(bytes);
    observed[2] = SP;
    observed[3] = bytes[2];
    observed[4] = bytes[3];
    observed[5] = guard[2];
    observed[6] = guard[3];
    stop();
}
