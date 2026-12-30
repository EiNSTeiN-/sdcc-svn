#include <stdint.h>

/* Supply the external stack pointer for a freestanding test. */
__data __at(0x35) uint8_t spx;
volatile __pdata __at(0x12c0) uint8_t cell;

uint8_t save_byte(uint8_t value)
{
    volatile uint8_t held = value;
    cell = held;
    return cell;
}

void stop(void) { }
