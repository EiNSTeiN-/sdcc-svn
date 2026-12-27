#include <mcs51/keil.h>

typedef volatile uint8_t __xdata *slot;
typedef const volatile uint8_t __xdata *input;

void *move_pointer(slot dst, input src) __keil
{
    return _keil_gptrmove(dst, src);
}

uint16_t move_word(slot dst, input src) __keil
{
    return _keil_wordmove(dst, src);
}

uint8_t move_descriptor(slot dst, input src) __keil
{
    return _keil_descmove(dst, src);
}

void stop(void) {}
void main(void) { stop(); }
