#include <mcs51/keil.h>

typedef const volatile void *source;
struct message {
    source header, data;
    uint8_t size;
};
volatile __xdata __at(0x59fc) struct message next;

extern void route(uint8_t kind, uint8_t channel, source data, uint8_t size)
    __keil __keil_params(__xdata, 0x5cfa, 3, 14) __keil_entry(0x2650);

void dispatch(void) __keil
{
    uint8_t size = next.size;
    if (size > 4) {
        uint8_t kind = _keil_read_at(next.data, 4);
        uint8_t channel = _keil_read_at(next.header, 3) & 0x3f;
        source data = next.data;
        route(kind, channel, data, size);
    } else {
        uint8_t channel = _keil_read_at(next.header, 3) & 0x3f;
        route(0, channel, 0, next.size);
    }
}

void stop(void) {}
void main(void) { stop(); }
