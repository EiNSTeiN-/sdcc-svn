#include <stdint.h>

__sfr __at(0xb1) PSBANK;
volatile __data __at(0x3e) uint8_t status;
volatile __data __at(COUNT) uint8_t count;
volatile __idata __at(RING) uint8_t ring[8];
volatile __xdata __at(0x5a00) uint8_t result[19];

uint8_t sample(void);
uint8_t read_last(void);
uint16_t advance(void);
uint32_t first(void);
uint32_t last(void);
uint32_t direct(void);
uint32_t pass(void);
uint8_t same(uint32_t value);
uint16_t dynamic(uint8_t index);
uint32_t after_last(void);
uint32_t before_first(void);
uint32_t distant(void);
uint8_t high_address(uint8_t row);
uint32_t placed_direct(void);
uint8_t through_cursor(volatile __idata uint8_t *address);

uint8_t peek(volatile __idata uint8_t *cell)
{
    return *cell;
}

uint8_t read_at(uint8_t address)
{
    return *(volatile __idata uint8_t *)address;
}

uint16_t inspect(uint8_t kind, uint16_t address)
{
    return kind == 0x52 && address == COUNT ? count : 0xffff;
}

uint32_t relay(uint32_t value)
{
    return value;
}

void before(void) {}
void done(void) {}

void main(void)
{
    count = 7;
    ring[1] = 0xab;
    ring[7] = 0x15;
    before();
    result[0] = sample();
    result[1] = read_last();
    result[2] = advance() == 8;
    result[3] = first() == 0x3eUL;
    result[4] = last() == RING + 7UL;
#ifdef __SDCC_KEIL_GENERIC_POINTERS
    result[5] = direct() == RING + 1UL;
#else
    result[5] = direct() == 0x400000UL + RING + 1UL;
#endif
    result[6] = pass() == RING + 4UL;
    result[7] = same(RING + 3UL);
    result[8] = same(0x100UL + RING + 3UL);
    result[9] = same(0x10000UL + RING + 3UL);
    result[10] = same(0x1000000UL + RING + 3UL);
    result[11] = dynamic(5) == RING + 5u;
    result[12] = after_last() == RING + 8UL;
    result[13] = before_first() == 0xfffffffeUL;
    result[14] = distant() == RING + 0x10008UL;
    result[15] = high_address(1);
    result[16] = high_address(18);
#ifdef __SDCC_KEIL_GENERIC_POINTERS
    result[17] = placed_direct() == 0xb8UL;
#else
    result[17] = placed_direct() == 0x4000b8UL;
#endif
    result[18] = through_cursor(&ring[3]);
    done();
}
