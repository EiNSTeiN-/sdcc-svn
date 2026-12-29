#include <stdint.h>

static volatile __sfr __at(0xc8) status_port;
static volatile __sfr __at(0xeb) data_port;
static volatile __sfr __at(0xd9) flags_port;

static inline uint8_t wait_idle(void)
{
    uint8_t status;
    do {
        status = status_port;
    } while (status & 4);
    return status;
}

static inline uint16_t read_pair(void)
{
    uint8_t status = wait_idle();
    uint8_t data = data_port;
    return ((uint16_t)status << 8) | data;
}

uint16_t receive(void) __keil __keil_regs(AR7)
{
    return read_pair();
}

uint16_t receive_dptr(void) __keil __keil_regs(DPTR)
{
    return read_pair();
}

/* A different port, bit and loop polarity. */
uint16_t ready_pair(void) __keil __keil_regs(R67)
{
    uint8_t flags;
    do {
        flags = flags_port;
    } while (!(flags & 0x20));
    uint8_t data = data_port;
    return ((uint16_t)flags << 8) | data;
}

/* Keep the intervening write and the second volatile sample. */
static volatile __data __at(0x44) uint8_t seen;
uint16_t resample(void) __keil __keil_regs(AR7)
{
    uint8_t status = wait_idle();
    seen = status;
    uint8_t data = data_port;
    return ((uint16_t)status_port << 8) | data;
}

uint16_t other_shift(void) __keil __keil_regs(AR7)
{
    uint8_t status = wait_idle();
    uint8_t data = data_port;
    return ((uint16_t)status << 7) | data;
}

void stop(void) {}
void main(void) { stop(); }
