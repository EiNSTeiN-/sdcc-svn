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
static volatile __xdata __at(0x5160) uint32_t events[3];
static volatile __xdata __at(0x516c) uint8_t kinds[2];
static volatile __xdata __at(0x516e) uint16_t record_target;
static volatile __xdata __at(0x5170) uint32_t copied[2];
static volatile __xdata __at(0x5178) uint16_t copy_length;
static volatile __xdata __at(0x517a) uint8_t copy_status;
static volatile __xdata __at(0x5180) uint16_t slots[2];
static volatile __xdata __at(0x5184) uint32_t arguments[3];
static volatile __xdata __at(0x5190) uint16_t published_slot;
static volatile __xdata __at(0x5192) uint32_t published_source;
static volatile __xdata __at(0x5196) uint32_t first_source;
static volatile __xdata __at(0x51a0) uint32_t offsets[4];
static volatile __xdata __at(0x51b0) CursorResult advanced;
static volatile __xdata __at(0x51b5) uint8_t wrapped_high;
static volatile __xdata __at(0x51c0) uint32_t measured_sources[2];
static volatile __xdata __at(0x51c8) uint8_t measured_lengths[2];
volatile __xdata __at(0x51ca) uint8_t available;
static volatile __xdata __at(0x51d0) uint16_t descriptor_slots[2];
static volatile __xdata __at(0x51d4) uint32_t descriptor_sources[2];
static __idata __at(0xb0) uint32_t stored[2];
static __idata __at(0xa0) Transfer transfer;
static __idata __at(0xa8) uint32_t words[2];

void accept_source(uint32_t source)
{
    sources[3] = source;
}

uint8_t read_length(void)
{
    return available;
}

void acknowledge_length(void)
{
    available = 0xe2;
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

void accept_event(uint8_t kind, uint32_t source)
{
    events[0] = source;
    kinds[0] = kind;
}

void accept_record(uint8_t kind, uint32_t source, uint16_t destination)
{
    events[1] = source;
    kinds[1] = kind;
    record_target = destination;
}

void accept_copy(uint32_t destination, uint32_t source, uint16_t count)
{
    copied[0] = destination;
    copied[1] = source;
    copy_length = count;
}

void accept_slot(uint16_t slot, uint32_t source)
{
    slots[0] = slot;
    arguments[0] = source;
}

void accept_field(volatile __xdata uint8_t *field, uint32_t source)
{
    slots[1] = (uint16_t)field;
    arguments[1] = source;
}

void accept_descriptor(volatile void __xdata *slot, uint32_t source)
{
    uint8_t index = slot == &addresses[0] ? 0 : 1;
    descriptor_slots[index] = (uint16_t)slot;
    descriptor_sources[index] = source;
}

uint16_t reserve_slot(void)
{
    return addresses[5];
}

void publish_slot(uint16_t slot, uint32_t source)
{
    published_slot = slot;
    published_source = source;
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
    available = 0x97;
    send_measured();
    measured_sources[0] = sent[0];
    measured_lengths[0] = lengths[0];
    send_tagged();
    measured_sources[1] = sent[0];
    measured_lengths[1] = lengths[0];
    send_packet();
    sent[2] = send_block(0x9876fedcUL);
    send_event();
    events[2] = send_record(0xa9f1be07UL);
    copy_status = copy_packet(0x96, 0x12c3fe42UL);
    send_slot();
    arguments[2] = send_field(0x884411efUL);
    send_descriptor();
    send_member();
    send_reserved();
    first_source = published_source;
    send_flagged();
    store_sources(stored);
    offsets[0] = packet_offset(0);
    offsets[1] = packet_offset(1);
    offsets[2] = queue_offset(0x0104);
    offsets[3] = queue_offset(0xffff);
    wrapped_high = advance_packet(0x82, 0x1234, &advanced);
    stop();
}
