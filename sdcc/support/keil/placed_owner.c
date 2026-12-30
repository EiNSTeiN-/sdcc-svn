#include "placed.h"

__sfr __at(0xb1) PSBANK;
volatile __xdata __at(ENTRY_ADDRESS) Entry placed;
volatile __xdata __at(SETTING_ADDRESS) uint8_t setting;
volatile __xdata __at(MOVABLE_ADDRESS) Entry movable;
volatile __xdata __at(0x5681) uint8_t alternate;

static volatile __xdata __at(0x5700) uint16_t pointers[2];
static volatile __xdata __at(0x5704) uint8_t samples[4];
static volatile __xdata __at(0x5708) uint8_t count;

void submit(uint8_t index, volatile __xdata Entry *entry)
{
    pointers[index] = (uint16_t)entry;
}

void record(uint8_t value)
{
    samples[count++] = value;
}

void before(void) {}
void done(void) { for (;;) {} }

void main(void)
{
    count = 0;
    alternate = 0x87;
    placed.flag = 0x68;
    setting = 0xff;
    before();
    submit_placed();
    submit_movable();
    sample_setting(1);
    sample_setting(4);
    sample_setting(19);
    sample_setting(0);
    done();
}
