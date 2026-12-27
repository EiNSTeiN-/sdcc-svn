#include "named.h"

volatile __xdata __at(0x46fe) uint8_t bytes[16];
volatile __xdata __at(0x4200) reader dispatch;
volatile __xdata __at(0x4220) uint16_t delta;

uint8_t field(reader_ptr p) __keil { return _keil_read_at(p, 5); }
uint16_t word(reader_ptr p) __keil { return _keil_read_word(p); }
unsigned int word_int(reader_ptr p) __keil { return _keil_read_word(p); }
void write(volatile uint8_t *p, uint16_t n) __keil { _keil_write_word(p, n); }
uint32_t first(xptr p) __keil { return _keil_load_long0(p); }
uint32_t second(xptr p) __keil { return _keil_load_long(p); }
void *adjust(xptr p, uint16_t n) __keil { return _keil_load_plus(p, n); }
void pair(reader_ptr p) __keil { _keil_copy2(&bytes[1], p); }

uint8_t indirect(reader_ptr p, uint16_t n) __keil { return dispatch(p, n); }
uint8_t live(uint8_t x, uint8_t y) __keil
{
    uint8_t sample = fixed(bytes, 0x1372);
    return (x ^ sample) + y;
}

uint8_t indirect_live(uint8_t x, uint8_t y) __keil
{
    uint8_t sample = dispatch(bytes, delta);
    return (x ^ sample) + y;
}

uint16_t compose(uint16_t n) __keil { return rotate(n) + 0x105; }
uint32_t combine(xptr p) __keil { return load0(p) ^ 0xb253a916UL; }
void *snapshot(void *p) __keil { return other(p); }
uint8_t transform(uint8_t x) __keil { return from_acc(x); }
__bit test(uint8_t x) __keil { return status(x); }

/* The third store changes the address in the saved slot. R5 is
   sampled after the flag read, and only on the enabled path. */
reader_ptr volatile __xdata __at(0x4810) saved;
volatile __xdata __at(0x480e) uint8_t record[6];

void conditional(reader_ptr p, register volatile uint8_t value)
    __keil __keil_regs(VOID, R321, R5)
{
    saved = p;
    if (_keil_read_at(p, 2) & 1)
        record[0] = value;
    else
        record[0] = 0;
    record[1] = 0x31;
    record[3] = 0x47;
    _keil_copy2(&record[4], saved);
}

/* The ordinary field expression can keep the same live triple. */
void conditional_field(reader_ptr p, register volatile uint8_t value)
    __keil __keil_regs(VOID, R321, R5)
{
    saved = p;
    if (p[2] & 0x40)
        record[0] = value;
    else
        record[0] = 0;
}

void stop(void) {}
void main(void) { stop(); }
