#include "addresses.h"

extern volatile __xdata Message queue[2];
extern volatile __xdata uint16_t addresses[8];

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
