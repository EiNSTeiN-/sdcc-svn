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

void started(void) {}
void service(void) {}
void finished(void) {}
void notify(uint8_t code) { ready = code; }

void install_handlers(void)
{
    remember(started, service, finished);
}

void install_addresses(void)
{
    remember(&started, &service, &finished);
}

void install_mixed(void)
{
    callback last = finished;
    /* Only transfer the address. The receiver never calls this cast. */
    remember((callback)0x6219, (callback)notify, last);
}

void install_runtime(callback current) __keil
{
    remember(finished, current, started);
}

volatile __xdata __at(0x4288) callback selected;

void install_selected(void)
{
    remember(started, selected, finished);
}

void install_choice(uint8_t which) __keil
{
    callback chosen = finished;
    if (which)
        chosen = started;
    remember(chosen, service, chosen);
}

void stop(void) {}
void main(void) { stop(); }
