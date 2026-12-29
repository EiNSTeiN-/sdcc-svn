#include <stdint.h>

/* Exercise the optional library separately from the compiler's own
   shift operators. These are ordinary SDCC helper entry points. */
extern unsigned long long _rrulonglong(unsigned long long, char);
extern long long _rrslonglong(long long, char);
extern unsigned long long _rlulonglong(unsigned long long, char);

__sfr __at(0xb1) PSBANK;
volatile __xdata __at(0x5000) unsigned long long logical[64];
volatile __xdata __at(0x5200) long long arithmetic[64];
volatile __xdata __at(0x5400) unsigned long long shifted[64];

void stop(void) { for (;;) {} }

void main(void)
{
    for (uint8_t n = 0; n < 64; n++) {
        logical[n] = _rrulonglong(0x91a2b3c4d5e6f708ULL, n);
        arithmetic[n] = _rrslonglong(-0x123456789abcdefLL, n);
        shifted[n] = _rlulonglong(0x0123456789abcdefULL, n);
    }
    stop();
}
