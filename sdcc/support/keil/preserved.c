#include <stdint.h>

typedef volatile uint8_t *byte_ptr;

/* The worker receives a pointer in R3:R2:R1 and a word in R4:R5.
   It returns a byte in DPL and can overwrite every active register. */
extern uint8_t worker(byte_ptr, uint16_t)
    __keil __keil_regs(DPL, R321, R45) __keil_entry(0x2300);

uint8_t send_byte(byte_ptr p, uint16_t length)
    __keil __keil_regs(R7, R321, R45) __preserves_regs(r4)
{
    return worker(p, length);
}

uint8_t forward_byte(byte_ptr p, uint16_t length)
    __keil __keil_regs(R7, R321, R45) __preserves_regs(r4)
{
    return send_byte(p, length);
}

uint16_t send_word(byte_ptr p, uint16_t length)
    __keil __keil_regs(R47, R321, R45)
{
    return (length & 0xff00u) | worker(p, length);
}

uint16_t forward_word(byte_ptr p, uint16_t length)
    __keil __keil_regs(R47, R321, R45)
{
    return (length & 0xff00u) | send_byte(p, length);
}

/* Matching arguments and result alone do not guarantee R4 survives. */
extern uint8_t clobber(byte_ptr, uint16_t)
    __keil __keil_regs(R7, R321, R45) __keil_entry(0x2320);

uint8_t keep_high(byte_ptr p, uint16_t length)
    __keil __keil_regs(R7, R321, R45) __preserves_regs(r4)
{
    return clobber(p, length);
}

uint16_t rebuild_word(byte_ptr p, uint16_t length)
    __keil __keil_regs(R47, R321, R45)
{
    return (length & 0xff00u) | clobber(p, length);
}

/* Changing the argument or the mask requires real work in the caller. */
uint16_t next_word(byte_ptr p, uint16_t length)
    __keil __keil_regs(R47, R321, R45)
{
    return (length & 0xff00u) | send_byte(p, length + 1);
}

uint16_t masked(byte_ptr p, uint16_t length)
    __keil __keil_regs(R47, R321, R45)
{
    return (length & 0xf000u) | worker(p, length);
}

/* Both lookups preserve R7 on entry. Only the second call has to
   overwrite the caller's R7 to pass its argument. */
extern uint8_t by_acc(uint8_t)
    __keil __keil_regs(DPL, ACC) __preserves_regs(r7) __keil_entry(0x2340);
extern uint8_t by_r7(uint8_t)
    __keil __keil_regs(DPL, R7) __preserves_regs(r7) __keil_entry(0x2350);

uint8_t live(uint8_t sample) __keil __keil_regs(R7, R7)
{
    return by_acc(sample + 1) ^ sample;
}

uint8_t overlap(uint8_t sample) __keil __keil_regs(R7, R7)
{
    return by_r7(sample + 1) ^ sample;
}

void stop(void) {}
void main(void) { stop(); }
