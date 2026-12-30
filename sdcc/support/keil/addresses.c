#include "addresses.h"

extern volatile __xdata Message queue[2];
extern volatile __xdata uint16_t addresses[8];
extern volatile __xdata uint8_t available;

#ifdef __SDCC_KEIL_XDATA_ADDRESSES
/* Keep the same low word in a CODE table and in the startup copy. */
const __code uint32_t packet_table[] = {
    0x010000UL | (uint16_t)&queue[1].packet,
    (uint16_t)queue | 0xa5d30000UL,
    ((uint32_t)0x126a << 16) + (uint16_t)&queue[1].packet.low,
    (uint32_t)(uint16_t)&queue[1].packet,
    (uint32_t)&queue[1].packet
};
const __code uint16_t packet_words[] = {
    (uint16_t)&queue[1].packet, (uint16_t)queue
};
const __code uint32_t packet_bases[] = {
    (uint32_t)queue, (uint16_t)&queue[1].packet.low
};
__xdata uint32_t startup_packets[] = {
    0x010000UL | (uint16_t)&queue[1].packet,
    (uint32_t)(uint16_t)&queue[1].packet.low
};
#endif

static volatile __xdata uint8_t *volatile __xdata __at(0x5120) cursor;
static volatile __xdata __at(0x5122) uint8_t next;
static volatile __xdata __at(0x5123) uint8_t observed;

void select_packet(void)
{
    uint16_t slot = (uint16_t)&queue[1].packet;
    load_slot(slot);
    hold_slot();
    load_slot(slot);
}

void probe_fields(void)
{
    addresses[2] = (uint16_t)&queue[0];
    addresses[3] = (uint16_t)&queue[0].packet.high;
    next = 1;
    addresses[4] = (uint16_t)&queue[next].packet.low;
    addresses[5] = (uint16_t)&queue[1].packet + 0x1234u;
    cursor = &queue[0].status;
    addresses[6] = (uint16_t)cursor;
    cursor = &queue[1].packet.low;
    addresses[7] = (uint16_t)cursor;
    observed = *cursor;
}

uint32_t packet_address(void)
{
    return ((uint32_t)0x126a << 16) + (uint16_t)&queue[1].packet;
}

uint32_t queue_address(void)
{
    return (uint16_t)&queue[0] | 0xa5d30000UL;
}

uint32_t address_with_carry(void)
{
    return 0x12340001UL + (uint16_t)&queue[1].packet.low;
}

uint32_t signed_address(void)
{
    return 0x65430000UL + (int16_t)&queue[1].packet;
}

void prepare_transfer(Transfer __idata *p)
{
    p->source = 0x00010000UL | (uint16_t)&queue[1].packet;
    p->destination = 0x1260;
    p->cursor = &queue[0].status;
}

void transfer_words(uint32_t __idata *out)
{
    out[0] = 0x81230000UL + (uint16_t)&queue[0].packet;
    out[1] = 0x12340001UL + (uint16_t)&queue[1].packet.low;
}

uint32_t select_transfer(uint16_t destination)
{
    return ((uint32_t)destination << 16) | (uint16_t)&queue[1].packet.low;
}

uint32_t add_transfer(uint16_t destination)
{
    return ((uint32_t)destination << 16) + (uint16_t)&queue[1].packet;
}

uint32_t packet_source(void)
{
    return (uint32_t)&queue[1].packet;
}

uint32_t packet_word(void)
{
    return (uint32_t)(uint16_t)&queue[1].packet;
}

void send_source(void)
{
    accept_source((uint32_t)&queue[1].packet);
}

uint32_t preserve_source(uint32_t value)
{
    accept_source((uint32_t)&queue[1].packet);
    return value;
}

void send_pair(void)
{
    accept_source(0x81230000UL | (uint16_t)&queue[1].packet.low);
}

void send_packet(void)
{
    accept_bytes((uint32_t)&queue[1].packet, sizeof queue[1].packet);
}

uint32_t send_block(uint32_t value)
{
    accept_block(0x010000UL | (uint16_t)&queue[1].packet.low, 1, 0x8123);
    return value;
}

void send_event(void)
{
    accept_event(2, (uint32_t)&queue[1].packet);
}

uint32_t send_record(uint32_t value)
{
    accept_record(3, 0x010000UL | (uint16_t)&queue[1].packet.low, 0x4567);
    return value;
}

uint8_t copy_packet(uint8_t status, uint32_t source)
{
    accept_copy((uint32_t)&queue[1].packet, source, sizeof queue[1].packet);
    return status;
}

void send_slot(void)
{
    accept_slot((uint16_t)&addresses[3], (uint32_t)&queue[1].packet);
}

uint32_t send_field(uint32_t value)
{
    accept_field(&queue[1].packet.low, 0x010000UL | (uint16_t)&addresses[5]);
    return value;
}

void send_descriptor(void)
{
    accept_descriptor(&addresses[0], (uint32_t)&queue[1].packet);
}

void send_member(void)
{
    accept_descriptor(&addresses[3], 0x010000UL | (uint16_t)&queue[1].packet.low);
}

void send_reserved(void)
{
    uint32_t source = (uint32_t)&queue[1].packet;
    uint16_t slot = reserve_slot();
    publish_slot(slot, source);
}

void send_flagged(void)
{
    publish_slot(reserve_slot(), 0x81230000UL | (uint16_t)&queue[1].packet.low);
}

void store_sources(uint32_t __idata *p)
{
    p[0] = (uint32_t)&queue[1].packet;
    p[1] = (uint32_t)(uint16_t)&queue[1].packet.low;
}

void send_measured(void)
{
    uint8_t length = available;
    acknowledge_length();
    accept_bytes((uint32_t)&queue[1].packet, length);
}

void send_tagged(void)
{
    uint8_t length = read_length();
    accept_bytes(0x010000UL | (uint16_t)&queue[1].packet, length);
}

uint32_t packet_offset(uint16_t offset)
{
    uint32_t sum = (uint32_t)offset + (uint16_t)&queue[1].packet.low;
    return sum;
}

uint32_t queue_offset(uint16_t offset)
{
    const uint16_t base = (uint16_t)&queue[0];
    return (uint32_t)base + offset;
}

uint8_t advance_packet(uint8_t tag, uint16_t offset, volatile CursorResult *out)
{
    uint32_t sum = (uint32_t)offset + (uint16_t)&queue[1].packet.low;
    out->pointer = ((uint32_t)tag << 16) | (uint16_t)sum;
    out->carry = (uint8_t)(sum >> 16);
    return (uint8_t)(sum >> 8);
}
