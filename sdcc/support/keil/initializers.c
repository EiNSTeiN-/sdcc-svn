/* A three-byte descriptor can provide both named bytes and a pointer view. */
#include <stdint.h>

typedef union {
    struct { uint8_t tag, high, low; };
    uint8_t bytes[3];
    volatile uint8_t *pointer;
} Descriptor;

typedef struct {
    uint8_t before;
    Descriptor address;
    uint8_t after;
} Row;

__sfr __at(0xb1) PSBANK;
volatile __xdata __at(0x45c2) uint8_t payload;
const __code Row rows[] = {
    { 0xa1, { 2, 0x12, 0x31 }, 0xb1 },
    { 0xa2, { { 1, 0x23, 0x45 } }, 0xb2 },
    { 0xa3, { .low = 0x78, .tag = 0xff, .high = 0x56 }, 0xb3 },
    { 0xa4, { .high = 0xab }, 0xb4 },
    { 0xa5, { .bytes = { 0xfe, 0x21, 0x43 } }, 0xb5 },
    { 0xa6, { .pointer = &payload }, 0xb6 },
    { .before = 0xa7, .address.high = 0x51, .address.low = 0x23, .after = 0xb7 },
    { 0xa8, { .high = 0x89, 0xab }, 0xb8 }
};

/* Neither an alternative at the same offset nor a wider member extends
   the selected structure. Unused bytes at the end are zero in CODE. */
const __code union {
    uint32_t word;
    union { struct { uint8_t x, y; }; uint16_t pair; };
    struct { uint8_t a, b, c; };
    struct { unsigned : 3; unsigned level : 5; uint8_t tail; };
} alternatives[] = {
    { .x = 0x11, .y = 0x22 },
    { .b = 0x44, .c = 0x55 },
    { .level = 5, .tail = 0x66 },
    { .word = 0x12345678UL }
};

__xdata Descriptor startup[] = { { 1, 0x43, 0x21 }, { .low = 0x99 } };
__data Descriptor direct = { .high = 0x32, .tag = 2, .low = 0x10 };
__data Descriptor short_init = { .high = 0xab };
volatile __xdata __at(0x4900) uint8_t seen[23];

void stop(void) { for (;;) {} }

void main(void)
{
    volatile Descriptor local = { 1, payload, 0xcd };
    volatile Descriptor partial = { .low = payload, .tag = 0xfe };
    volatile Row nested = { .address.high = payload, .after = 0xb7,
                            .before = 0xa7, .address.low = 0x23 };
    volatile Descriptor array[2] = { [1].high = 0x89, [1].low = payload };

    seen[0] = direct.tag;
    seen[1] = direct.high;
    seen[2] = direct.low;
    seen[3] = local.tag;
    seen[4] = local.high;
    seen[5] = local.low;
    seen[6] = partial.tag;
    seen[7] = partial.high;
    seen[8] = partial.low;
    seen[9] = short_init.tag;
    seen[10] = short_init.high;
    seen[11] = short_init.low;
    seen[12] = nested.before;
    seen[13] = nested.address.tag;
    seen[14] = nested.address.high;
    seen[15] = nested.address.low;
    seen[16] = nested.after;
    seen[17] = array[0].tag;
    seen[18] = array[0].high;
    seen[19] = array[0].low;
    seen[20] = array[1].tag;
    seen[21] = array[1].high;
    seen[22] = array[1].low;
    stop();
}
