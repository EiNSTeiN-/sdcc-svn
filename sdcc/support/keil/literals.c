/* String addresses in generic and CODE-specific pointer initializers. */
#include <stdint.h>

typedef const void *Ref;
typedef const void __code *CodeRef;

__sfr __at(0xb1) PSBANK;
const __code Ref strings[] = {
    "GE", L"wide", u"pair", U"far", (Ref)"cast",
    "next" + 1, &"last"[2], u"half" + 1, &L"word"[2], 0
};
const __code CodeRef specific[] = { "name", L"hello", (CodeRef)"also", 0 };
const __code union {
    struct { uint8_t tag, high, low; };
    Ref pointer;
} entry = { .pointer = "table" };

__xdata Ref boot[] = { "global", L"start", (Ref)"hint", 0 };
volatile __xdata __at(0x4950) uint8_t seen[3];

void stop(void) { for (;;) {} }

void main(void)
{
    seen[0] = ((const char *)boot[0])[1];
    seen[1] = ((const char *)strings[5])[0];
    seen[2] = ((const char *)entry.pointer)[2];
    stop();
}
