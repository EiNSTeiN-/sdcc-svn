/* A record can expose an anonymous union without becoming a union
 * itself. Neither extra views nor omitted fields change its stride. */
#include <stdint.h>
#include <stddef.h>

typedef struct {
    union {
        struct { uint8_t tag, high, low; };
        struct { uint8_t kind; uint16_t address; } parts;
        volatile uint8_t *pointer;
    };
} Handle;

typedef struct {
    Handle handle;
    uint8_t size[2];
    uint8_t footer[5];
} Update;

_Static_assert(sizeof(Update) == 10 && offsetof(Update, size) == 3, "record layout");

__sfr __at(0xb1) PSBANK;
volatile __xdata __at(0x45c2) uint8_t payload;
const __code Update updates[] = {
    { { 2, 0x12, 0x34 }, { 1, 2 }, { 3, 4, 5, 6, 7 } },
    { { .pointer = &payload }, { 8, 9 }, { 10, 11, 12, 13, 14 } },
    { .handle.low = 0x78, .handle.high = 0x56, .footer[4] = 0x9a }
};

const __code Handle sparse[3] = { [1].tag = 9, [2].parts.kind = 1, [2].parts.address = 0x2122 };

typedef struct {
    uint8_t before;
    union { struct { uint8_t a, b; }; uint16_t pair; };
    uint8_t middle;
    union { uint8_t x; struct { uint8_t y, z; }; };
    uint8_t after;
} Packet;

const __code Packet packets[] = {
    { 1, 2, 3, 4, 5, 6 },
    { 7, { { 8, 9 } }, 10, { .z = 11, .y = 12 }, 13 },
    { .after = 14, .y = 15, 16, .a = 17, 18, 19 },
    { .pair = 0x2122, .middle = 0x23, .x = 0x24, .after = 0x25 },
    { .before = 26, .after = 27 }
};

/* Promotion through two anonymous levels must still reach the suffix. */
const __code struct {
    uint8_t first;
    struct {
        uint8_t prefix;
        union { struct { uint8_t a, b, c; }; uint8_t bytes[3]; };
        uint8_t suffix;
    };
    uint8_t last;
} outer[] = { { 1, 2, 3, 4, 5, 6, 7 }, { .b = 8, .c = 9, 10, 11 } };

__xdata Handle saved[] = { { 1, 0x23, 0x45 }, { .high = 0x67 }, { .pointer = &payload } };
__data Handle direct_handle = { 2, 0x34, 0x56 };
volatile __xdata __at(0x4900) uint8_t seen[22];

void stop(void) { for (;;) {} }

void main(void)
{
    volatile Handle local = { 1, payload, 0xab };
    volatile Handle partial = { .low = payload };
    volatile Packet p = { .before = payload, .a = 0x21, 0x22, 0x23,
                          .z = 0x24, .y = 0x25, .after = payload };
    volatile Handle ref = { .pointer = &payload };
    volatile Handle named = { .parts.kind = payload, .parts.address = 0x2122 };

    seen[0] = direct_handle.tag;
    seen[1] = direct_handle.high;
    seen[2] = direct_handle.low;
    seen[3] = local.tag;
    seen[4] = local.high;
    seen[5] = local.low;
    seen[6] = partial.tag;
    seen[7] = partial.high;
    seen[8] = partial.low;
    seen[9] = p.before;
    seen[10] = p.a;
    seen[11] = p.b;
    seen[12] = p.middle;
    seen[13] = p.y;
    seen[14] = p.z;
    seen[15] = p.after;
    seen[16] = ref.tag;
    seen[17] = ref.high;
    seen[18] = ref.low;
    seen[19] = named.tag;
    seen[20] = named.high;
    seen[21] = named.low;
    stop();
}
