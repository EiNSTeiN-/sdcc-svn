#include "addresses.h"

__sfr __at(0xb1) PSBANK;
volatile __xdata __at(QUEUE_BASE) Message queue[2];
volatile __xdata __at(0x5100) uint16_t addresses[8];
static volatile __xdata __at(0x5110) uint32_t packed[4];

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
    stop();
}
