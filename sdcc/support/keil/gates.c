#include "banks.h"

volatile __xdata __at(0x5327) callback done;
volatile __xdata __at(0x5330) uint8_t log_bytes[16];
__sfr __at(0x90) selector;
volatile __data __at(0x35) uint8_t marker;
const __code callback table[] = { leaf, increment };

uint8_t outer(uint8_t x) __keil __keil_bank(1, 0x42)
{
    uint8_t result;
    log_bytes[0] = selector;
    log_bytes[1] = marker;
    result = middle(x);
    log_bytes[9] = selector;
    log_bytes[10] = marker;
    return result;
}

uint8_t exercise(uint8_t x) __keil
{
    uint8_t result;
    done = leaf;
    result = outer(x);
    log_bytes[11] = selector;
    log_bytes[12] = marker;
    log_bytes[13] = result;
    done = increment;
    return increment(done(result));
}

uint8_t gated(uint8_t x) __keil { return acc_gate(x); }
void stop(void) {}
void main(void) { stop(); }
