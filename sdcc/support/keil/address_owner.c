#include "addresses.h"

__sfr __at(0xb1) PSBANK;
volatile __xdata __at(QUEUE_BASE) Message queue[2];
volatile __xdata __at(0x5100) uint16_t addresses[8];
static volatile __xdata __at(0x5110) uint32_t packed[4];
static volatile __xdata __at(0x5124) uint32_t selected[2];
static volatile __xdata __at(0x5130) uint32_t sources[4];
static volatile __xdata __at(0x5140) uint32_t preserved[2];
static volatile __xdata __at(0x5150) uint32_t sent[3];
static volatile __xdata __at(0x515c) uint8_t lengths[2];
static volatile __xdata __at(0x515e) uint16_t target;
static __idata __at(0xb0) uint32_t stored[2];
static __idata __at(0xa0) Transfer transfer;
static __idata __at(0xa8) uint32_t words[2];

void accept_source(uint32_t source)
{
    sources[3] = source;
}

void accept_bytes(uint32_t source, uint8_t length)
{
    sent[0] = source;
    lengths[0] = length;
}

void accept_block(uint32_t source, uint8_t length, uint16_t destination)
{
    sent[1] = source;
    lengths[1] = length;
    target = destination;
}

void load_slot(uint16_t slot)
{
    addresses[0] = slot;
}

void hold_slot(void)
{
    addresses[1] = addresses[0];
    addresses[0] = 0;
}

void stop(void)
{
    for (;;) {}
}

void main(void)
{
    queue[1].packet.low = 0xa5;
    select_packet();
    probe_fields();
    packed[0] = packet_address();
    packed[1] = queue_address();
    packed[2] = address_with_carry();
    packed[3] = signed_address();
    prepare_transfer(&transfer);
    transfer_words(words);
    selected[0] = select_transfer(0x81fe);
    selected[1] = add_transfer(0xffff);
    sources[0] = packet_source();
    sources[1] = packet_word();
    preserved[0] = preserve_source(0x4387fe19UL);
    preserved[1] = sources[3];
    send_source();
    sources[2] = sources[3];
    send_pair();
    send_packet();
    sent[2] = send_block(0x9876fedcUL);
    store_sources(stored);
    stop();
}
