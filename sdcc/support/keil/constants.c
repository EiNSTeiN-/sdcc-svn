#include <stdint.h>

typedef struct { uint8_t a, b; } Pair;
typedef const uint8_t *generic;
typedef const uint8_t __xdata *xptr;
typedef const uint8_t __pdata *pageptr;

extern __xdata uint8_t bytes[4];
extern __pdata uint8_t window[4];
extern __pdata Pair fields;
extern __code uint8_t lookup[4];
extern __data uint8_t direct;
extern __idata uint8_t internal;

/* Resolve these in another translation unit. A PDATA relocation
   supplies one byte of the linked address, even on a nonzero page. */
generic const __code locations[] = {
    &bytes[1], &window[1], &fields.b, &lookup[1], &direct, &internal,
    (pageptr)0xc2, (xptr)0, 0
};
const uint32_t __code numbers[] = {
    (uint32_t)&bytes[1], (uint32_t)&window[1], (uint32_t)&fields.b,
    (uint32_t)&lookup[1], (uint32_t)&direct, (uint32_t)&internal,
    (uint32_t)(pageptr)0xc2, (uint32_t)(xptr)0, (uint32_t)(generic)0,
    (uint32_t)bytes, (uint32_t)window, (uint32_t)lookup,
    (uint16_t)&bytes[1], (uint16_t)&window[1], (uint16_t)&lookup[1]
};
uint32_t __xdata startup[] = { (uint32_t)&bytes[1], (uint32_t)&fields.b };
const uint16_t __code words[] = { (uint16_t)&bytes[1], (uint16_t)&window[1] };

static volatile __xdata __at(0x4400) uint32_t seen[10];
static generic volatile __xdata __at(0x4430) pointers[6];
static volatile __xdata __at(0x4440) uint16_t input;
static volatile __xdata __at(0x4442) uint8_t result;
__sfr __at(0xa0) page;
extern generic echo(generic p);

/* Returning and passing this address must not restore its linker
   page. A local dereference still fits in MOVX A,@R0 or MOVX A,@R1. */
generic paged_address(void)
{
    return &window[1];
}

uint8_t paged_byte(void)
{
    generic p = &window[1];
    return *p;
}

void stop(void) { for (;;) {} }

void main(void)
{
    uint32_t wide = 0x563445c2UL;
    uint16_t word = 0x45c2;
    int16_t negative = -1;
    xptr x = (xptr)wide;
    pageptr p = (pageptr)word;
    input = word;
    seen[0] = (uint32_t)(xptr)0x45c2;
    seen[1] = (uint32_t)x;
    seen[2] = (uint32_t)(xptr)input;
    seen[3] = (uint32_t)(pageptr)0xc2;
    seen[4] = (uint32_t)p;
    seen[5] = (uint32_t)(pageptr)input;
    seen[6] = (uint32_t)(xptr)negative;
    seen[7] = (uint32_t)(pageptr)negative;
    seen[8] = (uint16_t)p;
    seen[9] = (uint32_t)&fields.b;
    pointers[0] = (pageptr)0xc2;
    pointers[1] = p;
    pointers[2] = &window[1];
    pointers[3] = x;
    pointers[4] = paged_address();
    pointers[5] = echo(&window[1]);
    page = 0x12;
    result = paged_byte();
    stop();
}
