#include <stdint.h>

__sfr __at(0x81) SP;
__sfr __at(0xb1) PSBANK;
volatile __xdata __at(0x42fe) uint8_t field;
volatile __xdata __at(0x5300) uint8_t observed[5];

/* Stop at entry to inspect the caller's bytes before the prologue. */
void publish(uint8_t kind, uint32_t counter, uint16_t count,
             volatile uint8_t *generic, volatile uint8_t __xdata *specific)
    __reentrant __nonbanked
{
    observed[1] = kind;
    observed[2] = (counter == 0x12345678UL && count == 0x7ac3);
    observed[3] = generic == &field && specific == &field;
}

void stop(void) { for (;;) {} }

void main(void)
{
    observed[0] = SP;
    publish(0x39, 0x12345678UL, 0x7ac3, &field, &field);
    observed[4] = SP;
    stop();
}
