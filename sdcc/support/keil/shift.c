#include <stdint.h>

static volatile __sfr __at(0xd0) psw;
static volatile __data __at(0x03) uint8_t saved;
static volatile __xdata __at(0x6100) uint8_t exponent;
static volatile __xdata __at(0x6101) uint8_t enabled;
extern volatile __xdata uint32_t capacity;

extern uint32_t lshl(uint32_t value, uint8_t count)
    __keil __keil_regs(R4567, R4567, R0) __keil_entry(0x2573);
extern void lstxdata(volatile uint32_t __xdata *dest, uint32_t value)
    __keil __keil_regs(VOID, DPTR, R4567) __keil_entry(0x25fd);
extern void other(volatile uint32_t __xdata *dest, uint32_t value)
    __keil __keil_regs(VOID, DPTR, R0123) __keil_entry(0x2660);

uint8_t measure(void) __keil __keil_regs(R7)
{
    enabled = exponent >= 17;
    uint8_t supported = enabled;
    if (!(psw & 0x18u))
        saved = supported;
    if (supported) {
        uint8_t count = exponent - 17u;
        lstxdata(&capacity, lshl(0x00020000UL, count));
    }
    return saved;
}

/* A different destination group needs a transfer. A second use
   needs a copy that survives the call. */
void redirect(void) __keil
{
    other(&capacity, lshl(0x12a5c367UL, 0x82));
}

uint32_t reuse(void) __keil
{
    uint32_t value = lshl(0x12a5c367UL, 0x82);
    lstxdata(&capacity, value);
    return value;
}

uint8_t keep(uint8_t tag) __keil
{
    lstxdata(&capacity, lshl(0x12a5c367UL, 0x82));
    return tag;
}
