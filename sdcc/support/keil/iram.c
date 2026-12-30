#include <stdint.h>

#ifndef __SDCC_KEIL_IRAM_ADDRESSES
#error Missing internal address option
#endif

extern volatile __data __at(0x3e) uint8_t status;
extern volatile __data uint8_t count;
extern volatile __idata uint8_t ring[8];

struct row {
    uint8_t tag, low, high, extra;
};

static volatile __idata __at(0xb8) struct row rows[2];
static volatile __idata uint8_t * volatile __idata __at(0xd4) cursor;

const __code uint16_t fixed_offsets[] = {
    (uint8_t)&rows[0] + 0x101u, (uint16_t)&rows[1] + sizeof(struct row), (uint16_t)&status | 0x300u
};

uint8_t peek(volatile __idata uint8_t *cell);
uint8_t read_at(uint8_t address);
uint16_t inspect(uint8_t kind, uint16_t address);
uint32_t relay(uint32_t value);

const __code uint8_t slots[] = {(uint8_t)&count, (uint8_t)&ring[2]};
const __code uint16_t offsets[] = {(uint8_t)&ring[7], (uint16_t)&count};
const __code uint32_t records[] = {(uint32_t)(uint8_t)&ring[3], (uint32_t)(uint16_t)&count};
__xdata uint32_t initial[] = {(uint32_t)(uint8_t)&count, (uint32_t)(uint8_t)&ring[7]};

uint8_t sample(void)
{
    return peek(&ring[1]);
}

uint8_t read_last(void)
{
    return read_at((uint8_t)&ring[7]);
}

uint16_t advance(void)
{
    ++count;
    return inspect(0x52, (uint8_t)&count);
}

uint32_t first(void)
{
    return (uint32_t)(uint8_t)&status;
}

uint32_t last(void)
{
    return (uint32_t)(uint8_t)&ring[7];
}

uint32_t direct(void)
{
    return (uint32_t)&ring[1];
}

uint32_t pass(void)
{
    return relay((uint32_t)(uint8_t)&ring[4]);
}

uint8_t same(uint32_t value)
{
    return value == (uint32_t)(uint8_t)&ring[3];
}

uint16_t dynamic(uint8_t index)
{
    return (uint8_t)&ring[index];
}

uint32_t after_last(void)
{
    return (uint32_t)(uint8_t)&ring[7] + 1UL;
}

uint32_t before_first(void)
{
    return (uint32_t)(uint16_t)&status - 0x40UL;
}

uint32_t distant(void)
{
    return (uint32_t)(uint8_t)&ring[7] + 0x10001UL;
}

static inline uint8_t field(uint8_t row, uint8_t member)
{
    return (uint8_t)((uint8_t)&rows[0] + row * sizeof(struct row) + member);
}

uint8_t high_address(uint8_t row)
{
    return field(row, 2);
}

uint32_t placed_direct(void)
{
    return (uint32_t)&rows[0];
}

uint8_t through_cursor(volatile __idata uint8_t *address)
{
    cursor = address;
    return (uint8_t)&cursor[0];
}
