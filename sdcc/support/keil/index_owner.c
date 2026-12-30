#include <stdint.h>

__sfr __at(0xb1) PSBANK;
__sfr __at(0x81) SP;
__sfr __at(0xd0) PSW;
#ifndef BANK
#define BANK 0
#endif

void blend(int16_t first);
volatile __xdata __at(0x5900) int16_t limit;
volatile __xdata __at(0x5910) uint8_t trace[64];
volatile __xdata __at(0x5950) uint8_t count;

uint32_t plane_base(uint8_t plane)
{
    return plane == 0 ? 0x120001UL : plane == 1 ? 0x34fffeUL : 0x567ffeUL;
}

static void record(uint16_t address)
{
    trace[count++] = (uint8_t)(address >> 8);
    trace[count++] = (uint8_t)address;
}

uint8_t sample(uint8_t page, uint16_t address)
{
    record(address);
    return (uint8_t)(page + address + (address >> 8));
}

void paint(uint8_t page, uint16_t address, uint8_t colour)
{
    record(address);
    trace[count++] = colour + page;
    /* Change the bound after four pixels so the next comparison must reload it. */
    if (count == 28)
        limit = 2;
}

volatile __xdata __at(0x5951) uint8_t bank;
volatile __xdata __at(0x5952) uint8_t top;

void before(void) {}
void done(void) {}

void main(void)
{
    SP = 0x68;
    PSW = BANK;
    count = 0;
    before();
    /* Three empty rows, a shortened row and both ends of the signed range. */
    limit = INT16_MIN;
    blend(0);
    limit = -1;
    blend(0);
    limit = 0;
    blend(0);
    limit = 3;
    blend(-2);
    limit = INT16_MIN + 1;
    blend(INT16_MIN);
    limit = INT16_MAX;
    blend(INT16_MAX - 1);
    bank = PSW & 0x18;
    top = SP;
    done();
}
