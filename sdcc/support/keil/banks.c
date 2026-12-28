#include "banks.h"

uint8_t leaf(uint8_t x) __keil __keil_bank(2, 0x83)
{
    log_bytes[4] = selector;
    log_bytes[5] = marker;
    log_bytes[6] = x;
    return x + 13;
}

uint8_t acc_gate(uint8_t x) __keil __keil_regs(ACC, ACC) __preserves_regs(r0) __keil_bank(2, 0x83)
{
    return x ^ 0x2c;
}

uint8_t middle(uint8_t x) __keil __keil_bank(1, 0x5b)
{
    uint8_t result;
    log_bytes[2] = selector;
    log_bytes[3] = marker;
    result = done(x + 5);
    log_bytes[7] = selector;
    log_bytes[8] = marker;
    return result + 8;
}
