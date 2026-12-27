#include "registers.h"

volatile __xdata __at(0x4680) reader selected;
volatile __xdata __at(0x43fe) frame current;

uint16_t direct_reader(void) __keil
{
    return count(&current);
}

uint16_t relay(volatile frame *p) __keil
{
    update(0x5a93, p);
    return count(p);
}

uint8_t call_reader(byte_ptr p) __keil
{
    return selected(next_byte(p));
}

uint8_t invoke(void) __keil
{
    return merge(0x66, 0x85);
}

uint8_t mix(uint8_t n) __keil
{
    return combine(6, n, 0);
}

uint8_t forwarded(byte_ptr p) __keil
{
    return read_at(p);
}

uint8_t swapped(uint8_t a, uint8_t b) __keil
{
    return merge(b, a);
}

uint8_t preset(void) __keil
{
    return combine(3, 9, 0);
}

uint8_t start_step(void) __keil
{
    return step(0);
}

uint8_t from_acc(void) __keil
{
    sample_status(12);
    return sampled;
}

__bit finish(void) __keil
{
    arm();
    return 1;
}

uint8_t call_finish(void) __keil
{
    return finish() ? 0x23 : 0x91;
}

/* Also exercise an ordinary SDCC caller of an explicitly marked callee. */
uint8_t bridge(void)
{
    return product();
}

void stop(void) {}
void main(void) {}
