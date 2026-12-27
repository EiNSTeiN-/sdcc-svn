#include <stdint.h>

typedef volatile uint8_t *byte_ptr;
struct packet { uint8_t header[7]; byte_ptr reply; };
volatile __xdata __at(0x46f8) struct packet stage;

byte_ptr volatile __xdata *begin_reply(void) __keil __keil_regs(DPTR)
{
    *stage.reply = 0xa7;
    return &stage.reply;
}

/* The same store expressed as a call to an existing entry. */
extern void write_byte(byte_ptr p, uint8_t value)
    __keil __keil_regs(VOID, R321, ACC) __keil_entry(0x2350);

byte_ptr volatile __xdata *with_entry(void) __keil __keil_regs(DPTR)
{
    write_byte(stage.reply, 0xa7);
    return &stage.reply;
}

void mark(void) __keil
{
    *stage.reply = 0xa7;
}

uint16_t constant(uint8_t local) __keil __keil_regs(DPTR, R5)
{
    if (local)
        return 0x26e3;
    return 0x28;
}

/* A register result and a constant address share one epilogue. */
byte_ptr volatile __xdata *choose(uint8_t local, byte_ptr volatile __xdata *other)
    __keil __keil_regs(DPTR, R5, R67)
{
    if (local)
        return &stage.reply;
    return other;
}

void stop(void) {}
void main(void) { stop(); }
