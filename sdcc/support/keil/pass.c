#include <stdint.h>

typedef volatile uint8_t *byte_ptr;
typedef byte_ptr volatile __xdata *slot_ptr;
__xdata __at(0x0a67) byte_ptr volatile output;

extern void put_byte(byte_ptr p, uint8_t value)
    __keil __keil_regs(VOID, R321, ACC) __keil_entry(0x203a);

slot_ptr writer(byte_ptr p, uint8_t value) __keil __keil_regs(DPTR, R321, ACC)
{
    put_byte(p, value);
    return &output;
}

slot_ptr zero(byte_ptr p) __keil __keil_regs(DPTR, R321)
{
    put_byte(p, 0);
    return &output;
}

slot_ptr constant(byte_ptr p) __keil __keil_regs(DPTR, R321)
{
    put_byte(p, 0xa7);
    return &output;
}

/* This caller has a different pointer triple. */
slot_ptr moved(byte_ptr p, uint8_t value) __keil __keil_regs(DPTR, R540, ACC)
{
    put_byte(p, value);
    return &output;
}

/* A live input must survive a call that overwrites every active register. */
uint8_t again(byte_ptr p, uint8_t value) __keil __keil_regs(ACC, R321, ACC)
{
    put_byte(p, value);
    return value;
}

slot_ptr saved(byte_ptr p, uint8_t value)
    __keil __keil_regs(DPTR, R321, ACC) __preserves_regs(r0, r7)
{
    put_byte(p, value);
    return &output;
}

/* Allocating the frame can overwrite A before the first statement. */
slot_ptr framed(byte_ptr p, uint8_t value) __keil __keil_regs(DPTR, R321, ACC)
{
    volatile uint8_t scratch[7];
    put_byte(p, value);
    scratch[6] = 0x27;
    return &output;
}

extern void write_at(volatile __xdata uint8_t *p, uint8_t tag, uint8_t value)
    __keil __keil_regs(VOID, DPTR, B, ACC) __keil_entry(0x2123);

slot_ptr special(volatile __xdata uint8_t *p, uint8_t tag, uint8_t value)
    __keil __keil_regs(DPTR, DPTR, B, ACC)
{
    write_at(p, tag, value);
    return &output;
}

void stop(void) {}
void main(void) { stop(); }
