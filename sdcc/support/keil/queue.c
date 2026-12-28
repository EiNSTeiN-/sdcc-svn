#include <stdint.h>

typedef volatile uint8_t *byte_ptr;
struct request {
    byte_ptr source;
    uint8_t high, low, index;
};
volatile __xdata __at(0x4200) struct request pending;
volatile __xdata __at(0x4210) uint8_t seen;
static volatile __data __at(0x07) uint8_t fixed_count;

/* The test supplies a record lookup that clobbers every active Rn.
   Both the original index and a later length sample must survive. */
extern volatile uint8_t __xdata *view(uint8_t index)
    __keil __keil_regs(DPTR, R7) __keil_entry(0x2350);

uint8_t reserve(byte_ptr source, uint16_t length)
    __keil __keil_regs(R7, R321, R45) __preserves_regs(r4)
{
    pending.source = source;
    pending.high = length >> 8;
    pending.low = length;
    uint8_t probe = pending.index;
    if (*view(probe))
        return probe;
    uint8_t sample = pending.low;
    *view(probe + 1) = sample;
    return sample - 1;
}

uint8_t seven(byte_ptr source) __keil __keil_regs(R7, R321)
{
    return reserve(source, 7);
}

uint16_t submit(uint8_t tag, uint16_t address, uint16_t length)
    __keil __keil_regs(R47, R3, R21, R45)
{
    seen = tag;
    *view((uint8_t)address) = address >> 8;
    return (length & 0xff00u) | (uint8_t)(length - 1);
}

uint16_t submit_seven(uint8_t tag, uint16_t address)
    __keil __keil_regs(R47, R3, R21)
{
    return submit(tag, address, 7);
}

/* Only the second path receives a completed R4:R7 result. */
uint16_t conditional(uint8_t tag, uint16_t address)
    __keil __keil_regs(R47, R3, R21)
{
    if (!tag)
        return 0x93af;
    return submit(tag, address, 0x5a72);
}

/* In bank zero the two operands alias. Elsewhere the fixed byte can
   suppress the transfer independently of the count in active R7. */
uint8_t step(register volatile uint8_t count)
    __keil __keil_regs(R7, R7)
{
    if (fixed_count)
        seen = count;
    return count - 1;
}

/* Capture the incoming ACC before using R0 for it. Restore all three
   declared registers even though the external call changed them. */
uint8_t read_saved(uint8_t index)
    __keil __keil_regs(ACC, ACC) __preserves_regs(R0, r4, R7)
{
    return *view(index);
}

void stop(void) {}
void main(void) { stop(); }
