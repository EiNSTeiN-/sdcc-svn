#include "cases.h"

uint8_t size_low(volatile __xdata job *p) { return (uint8_t)p->size; }
uint8_t size_high(volatile __xdata job *p) { return (uint8_t)(p->size >> 8); }
uint8_t size_snapshot(volatile __xdata job *p)
{
    uint16_t n = p->size;
    return (uint8_t)n;
}
uint8_t size_any(volatile job *p) { return (uint8_t)p->size; }

byte_ptr stage(byte_ptr volatile __xdata *src)
{
    byte_ptr p = *src;
    output = p;
    return p;
}

uint8_t fetch(const_byte_ptr p) { return *p; }
void store(byte_ptr p, uint8_t v) { *p = v; }
byte_ptr advance(byte_ptr p, uint8_t n) { return p + n; }
uint8_t nested(byte_ptr volatile *p) { return **p; }
uint8_t via_xdata(const volatile __xdata uint8_t *p) { return *p; }
uint8_t is_set(byte_ptr p) { return p != 0; }
uint8_t equal(byte_ptr p, byte_ptr q) { return p == q; }

void redirect(byte_ptr hi, byte_ptr lo)
{
    output = lo;
    uint8_t h = high_period;
    *hi = h;
    byte_ptr dest = output;
    uint8_t l = low_period;
    *dest = l;
}

void set_count(uint16_t n, volatile frame *f) { f->count = n; }
uint16_t get_count(const volatile frame *f) { return f->count; }
uint8_t payload(const volatile frame *f, uint8_t i) { return f->payload[i]; }
