#include <stdint.h>

static volatile __idata __at(CELL) uint8_t cell;

void capture(uint8_t value)
{
    volatile uint8_t work[11];
    work[0] = cell;
    work[1] = value;
    cell = work[1];
}

void stop(void) {}
