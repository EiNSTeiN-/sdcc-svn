#include <stdint.h>

typedef struct { uint8_t bytes[235]; } Record;
typedef struct { uint8_t bytes[23]; } Packet;
extern volatile __xdata Record records[4];
extern volatile __xdata Packet packets[4];
extern __xdata uint8_t anchor;
static volatile __data __at(0x45) uint8_t observed;

/* A validated index is also a normal array subscript. */
volatile Record *at_index(uint8_t i) __keil __keil_regs(R321, ACC)
{
    return &records[i];
}

/* A device index can range beyond the four declared records. Compute
   in unsigned words and convert back only after the arithmetic. */
volatile Record __xdata *at_byte(uint8_t i) __keil __keil_regs(AR1, ACC)
{
    return (volatile Record __xdata *)((uint16_t)records + (uint16_t)i * sizeof(Record));
}

volatile Record __xdata *at_dptr(uint8_t i)
    __keil __keil_regs(DPTR, ACC) __preserves_regs(r6, r7)
{
    return (volatile Record __xdata *)((uint16_t)records + (uint16_t)i * sizeof(Record));
}

/* The byte operands promote to int. All 256 products fit in a signed
   word. A local offset can precede the address calculation. */
volatile Packet __xdata *at_packet(uint8_t i)
    __keil __keil_regs(DPTR, ACC) __preserves_regs(r6, r7)
{
    return (volatile Packet __xdata *)((uint16_t)packets + i * (uint8_t)sizeof(Packet));
}

volatile Packet __xdata *at_offset(uint8_t i)
    __keil __keil_regs(DPTR, ACC) __preserves_regs(r6, r7)
{
    uint16_t offset = i * (uint8_t)sizeof(Packet);
    return (volatile Packet __xdata *)((uint16_t)packets + offset);
}

/* This narrowing is observable when i exceeds 11. */
volatile Packet __xdata *at_truncated(uint8_t i)
    __keil __keil_regs(DPTR, ACC) __preserves_regs(r6, r7)
{
    uint8_t offset = i * (uint8_t)sizeof(Packet);
    return (volatile Packet __xdata *)((uint16_t)packets + offset);
}

volatile Record *as_pointer(uint8_t i) __keil __keil_regs(R321, ACC)
{
    uint16_t address = (uint16_t)records + (uint16_t)i * sizeof(Record);
    return (volatile Record __xdata *)address;
}

uint16_t as_word(uint8_t i) __keil __keil_regs(AR1, ACC)
{
    return (uint16_t)&anchor + (uint16_t)i * 255u;
}

uint8_t *wrap(uint8_t i) __keil __keil_regs(R540, ACC)
{
    return (uint8_t __xdata *)((uint16_t)&anchor + (uint16_t)i * 255u);
}

uint16_t sample(uint8_t i) __keil __keil_regs(AR1, ACC)
{
    observed = i;
    return (uint16_t)&anchor + (uint16_t)i * 19u;
}

/* Neither of these multiplications is an unsigned byte product. */
uint16_t wide(uint8_t i) __keil __keil_regs(AR1, ACC)
{
    return (uint16_t)&anchor + (uint16_t)i * 257u;
}

uint16_t negative(int8_t i) __keil __keil_regs(AR1, ACC)
{
    return (uint16_t)&anchor + (uint16_t)i * 13u;
}

void stop(void) {}
void main(void) { stop(); }
