#include <stdint.h>

static volatile __sfr __at(0xd0) psw;
static volatile __data __at(0x06) uint8_t fixed_high;
extern void proceed(uint8_t token) __keil __keil_regs(VOID, R4) __keil_entry(0x2680);

/* The incoming word, byte and generic pointer leave R4 available.
   The external caller also supplies a token in the active bank's R4. */
void poll(volatile uint16_t address, volatile uint8_t available, uint8_t *context)
    __keil __keil_params(__xdata, 0x55fe, 3)
{
    (void)context;
    uint8_t bank = psw & 0x18;
    uint8_t token = *(volatile uint8_t __idata *)(uint8_t)(bank + 4);
    uint16_t sampled = address;
    uint8_t high = sampled >> 8;
    if (bank)
        high = fixed_high;
    if (!available)
        return;
    uint16_t source = ((uint16_t)high << 8) | (uint8_t)sampled;
    uint8_t required = *(const volatile uint8_t __xdata *)source;
    if (available < required)
        return;
    proceed(token);
}

void stop(void) {}
void main(void) { stop(); }
