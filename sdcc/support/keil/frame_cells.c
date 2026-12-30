#include <stdint.h>

__sfr __at(0xb1) PSBANK;
volatile __idata __at(0xc0) uint8_t cell;
volatile __idata __at(0xd4) uint16_t pair;
volatile __xdata __at(0x5c00) uint8_t result[2];

uint8_t save_byte(uint8_t value)
{
    volatile uint8_t held = value;
    cell = held;
    return cell;
}

uint16_t save_word(uint16_t value)
{
    volatile uint16_t saved[2];
    saved[0] = value;
    saved[1] = value ^ 0x3333u;
    pair = saved[0];
    return pair == saved[0] ? saved[1] : 0;
}

void before(void) {}
void done(void) {}

void main(void)
{
    before();
    result[0] = save_byte(0x57);
    result[1] = save_word(0x5183) == 0x62b0;
    done();
}
