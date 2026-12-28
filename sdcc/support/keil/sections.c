/* One translation unit, independently placed functions, no bank switching. */
#include <stdint.h>

static uint8_t adjust(uint8_t n)
{
    return n + 1;
}

uint8_t twice(uint8_t n)
{
    return adjust(adjust(n));
}

uint8_t gate(uint8_t n)
{
    return twice(n);
}

typedef uint8_t (*callback)(uint8_t);
const __code callback targets[] = {adjust, twice};
volatile __xdata __at(0x4210) uint8_t output[4];
void stop(void) {}

void main(void)
{
    output[0] = gate(5);
    output[1] = targets[output[0] & 1](7);
    output[2] = targets[(output[1] + 1) & 1](9);
    output[3] = adjust(0xff);
    stop();
}
