/* A fixed DATA field must still be sampled as a complete volatile object. */
#include <stdint.h>

typedef union {
    uint16_t word;
    struct { uint8_t high, low; } bytes;
} Sample;

static volatile __data __at(0x68) Sample sample;
static volatile __data __at(0x6a) uint16_t single;
static volatile __data __at(0x50) struct {
    uint8_t pad;
    uint16_t word;
    uint32_t wide;
    uint8_t *pointer;
} record;
static __data __at(0x60) struct { volatile uint16_t word; } member;
static volatile __data __at(0x62) uint16_t samples[2];
static volatile __sfr __at(0xe0) mask;

uint16_t read_word(void) { return sample.word; }
uint16_t read_c51(void) __keil { return sample.word; }
uint16_t read_single(void) { return single; }
uint16_t read_member(void) { return member.word; }
uint16_t read_element(void) { return samples[1]; }
uint32_t read_wide(void) { return record.wide; }
uint8_t *read_pointer(void) { return record.pointer; }
uint8_t read_low(void) { return (uint8_t)record.word; }
uint8_t read_high(void) { return (uint8_t)(record.word >> 8); }
uint16_t read_twice(void) { return record.word ^ record.word; }
void increment(void) { ++record.word; }

void combine(void) { sample.bytes.low |= mask; }
void clear_bits(void) { sample.bytes.high &= mask; }
void toggle(void) { sample.bytes.low ^= mask; }
uint8_t combine_result(void) { return sample.bytes.low |= mask; }
void copy_bits(void) { sample.bytes.low = sample.bytes.high | mask; }

void stop(void) {}
void main(void) { stop(); }
