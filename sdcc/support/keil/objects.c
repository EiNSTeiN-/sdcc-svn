#include "cases.h"

__sfr __at(0xb1) PSBANK;
__sfr __at(0xa0) page;
volatile __xdata __at(0x42fe) uint8_t bytes[16];
volatile __idata __at(0xc4) uint8_t internal;
volatile __pdata __at(0xc4) uint8_t paged;
const __code __at(0x605a) uint8_t rom_byte = 0x9e;
byte_ptr volatile __xdata __at(0x4100) sample;
byte_ptr volatile __xdata __at(0x4103) output;
byte_ptr volatile __xdata __at(0x4106) result;
volatile __xdata __at(0x4120) uint8_t high_period;
volatile __xdata __at(0x4121) uint8_t low_period;
volatile __xdata __at(0x43fe) frame packet;
volatile __xdata __at(0x4600) job queued;
volatile __xdata __at(0x4700) uint8_t facts[32];
byte_ptr volatile __xdata __at(0x4900) imported;

const_byte_ptr const __code table[] = { bytes, &internal, &paged, &rom_byte };
byte_ptr __xdata initialized = bytes + 5;
uint16_t __xdata initialized_word = 0x29a7;
volatile __xdata __at(0x4800) uint32_t total;
volatile __xdata __at(0x4804) uint16_t word;
volatile __xdata uint8_t * volatile __xdata __at(0x4806) specific;

void before(void) {}
void after(void) {}
void before_narrow(void) {}
void after_narrow(void) {}
void before_update(void) {}
void after_update(void) {}
void done(void) { facts[19] = 0x97; }
void stop_here(void) { for (;;) {} }

void main(void)
{
    page = 0;
    bytes[0] = 0x7b;
    bytes[4] = 0x56;
    bytes[5] = 0xa7;
    bytes[8] = 0x39;
    high_period = 0x06;
    low_period = 0x84;
    store(&internal, 0x3a);
    store(&paged, 0x51);
    store(bytes, 0xc3);
    for (uint8_t i = 0; i != 4; ++i)
        facts[i] = fetch(table[i]);
    facts[4] = via_xdata(bytes);
    facts[5] = fetch(initialized);
    facts[6] = initialized_word == 0x29a7;
    sample = bytes;
    before();
    result = stage(&sample);
    result = stage(&output);
    set_count(0x6d72, &packet);
    word = get_count(&packet);
    redirect((byte_ptr)&output + (sizeof(byte_ptr) - 1), bytes + 4);
    after();
    facts[7] = nested(&sample);
    facts[8] = bytes[4];
    facts[9] = bytes[8];
    result = advance(bytes, 4);
    facts[10] = *result;
    packet.payload[3] = 0x9b;
    facts[11] = payload(&packet, 3);
    facts[12] = is_set(0);
    facts[13] = is_set(bytes);
    facts[14] = equal(bytes, bytes);
    facts[15] = equal(&paged, &internal);
    facts[16] = word == 0x6d72;
    facts[17] = is_set((volatile __xdata uint8_t *)0);
    facts[18] = equal((volatile __xdata uint8_t *)0, 0);
    queued.first = bytes;
    queued.second = &internal;
    queued.size = 0x3c57;
    queued.done = done;
    queued.done();
    before_update();
    total = 0x89abcdefUL;
    total += 0x102;
    specific = bytes + 1;
    after_update();
    facts[20] = (uint8_t)(total >> 24);
    facts[21] = (uint8_t)(total >> 8);
    facts[22] = ++queued.size == 0x3c58;

    before_narrow();
    facts[25] = size_low(&queued);
    facts[26] = size_high(&queued);
    facts[27] = size_snapshot(&queued);
    facts[28] = (uint8_t)queued.size;
    facts[29] = size_any(&queued);
    after_narrow();
    facts[30] = (uint8_t)total;
    facts[31] = (uint8_t)word;

    /* Simulate an opaque pointer received from another binary. */
    volatile uint8_t __xdata *raw = (volatile uint8_t __xdata *)&imported;
    raw[0] = 0x7e;
    raw[1] = 0x60;
    raw[2] = 0x5a;
    facts[23] = fetch(imported);
    store(imported, 0);
    facts[24] = fetch(imported);
    imported = advance(imported, 1);
    stop_here();
}
