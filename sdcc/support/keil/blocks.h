#include <stdint.h>

typedef void (*callback)(uint8_t) __keil;
#ifndef REQUEST_BASE
#define REQUEST_BASE 0x52fb
#endif

#define REQUEST __keil __keil_params(REQUEST_BASE)
#define DIRECT __keil __keil_params(__data, 0x40, 2)
#define INDIRECT __keil __keil_params(__idata, 0xa0, 1)
#define MEMORY __keil __keil_params(__xdata, 0x4353, 0)

__bit send(uint8_t *, uint8_t *, uint16_t, callback) REQUEST;
uint16_t direct(uint8_t, uint16_t, uint8_t, uint8_t) DIRECT;
uint16_t indirect(uint8_t, uint16_t, uint8_t, uint8_t) INDIRECT;
uint16_t memory(uint8_t, uint16_t, uint8_t, uint8_t) MEMORY;

#define SCHEDULE __keil __keil_params(__xdata, 0x57fc, 2)
#define REVERSE __keil __keil_params(__xdata, 0x5900, 2, __keil_reverse)
#define NOHOME __keil __keil_params(__xdata, 0x5940, 2, __keil_nohome)
#ifndef SPAN
#define SPAN 10
#endif
#define GUARDED __keil __keil_params(__xdata, 0x5540, 1, SPAN)
__bit push(uint8_t * volatile, uint8_t * volatile) GUARDED;
void schedule(uint8_t *, uint32_t, callback, uint8_t *) SCHEDULE;
uint8_t reverse(uint8_t *, callback, uint8_t, uint8_t) REVERSE;
uint16_t nohome(uint16_t, uint8_t *, uint16_t, callback) NOHOME;
