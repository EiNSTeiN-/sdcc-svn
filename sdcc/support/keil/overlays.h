#include <stdint.h>
#ifndef __SDCC_KEIL_OVERLAYS
#error "build both files with --keil-overlays"
#endif

typedef uint8_t byte;
extern __xdata __at(0x4910) volatile byte report[16];
byte left(byte a, byte b);
byte right(byte a, byte b);
byte nested(byte n);
void sample(void);
byte fixed(byte a, byte b) __keil __keil_params(__xdata, 0x410a, 1, 9);
