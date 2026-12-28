#include <stdint.h>

typedef void (*callback)(void);
extern void remember(callback, callback, callback) __keil __keil_entry(0x2350);
volatile __xdata __at(0x4286) uint8_t ready;

void install(callback a, callback b, callback c) __keil
{
    remember(a, b, c);
    ready = 1;
}

void install_named(callback a, callback b, callback c)
    __keil __keil_regs(VOID, R67, R45, R23)
{
    remember(a, b, c);
    ready = 2;
}

void install_reversed(callback a, callback b, callback c) __keil
{
    remember(c, b, a);
    ready = 3;
}

void install_again(callback a, callback b, callback c) __keil
{
    remember(a, b, c);
    ready = (uint8_t)(uint16_t)a;
}

void stop(void) {}
void main(void) { stop(); }
