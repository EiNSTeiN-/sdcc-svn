/* Volatility comes from the aggregate or the pointer used to select it. */
#include <stdint.h>
#include <stddef.h>

#ifndef __SDCC_KEIL_VOLATILE_MEMBERS
#error Enable --keil-volatile-members for this fixture
#endif

__sfr __at(0xb1) PSBANK;

struct header {
    uint8_t prefix[7];
    uint8_t flags;
};

struct record {
    struct header header;
    uint8_t bytes[2];
    uint16_t count;
    uint8_t __xdata *slots[2];
};

static volatile __data __at(0x3f) struct header received;
static volatile __idata __at(0x91) struct header indirect;
static volatile __xdata __at(0x44f8) struct record queue[2];
static volatile __xdata __at(0x4590) union {
    struct header header;
    uint8_t raw[8];
    uint8_t __xdata *slots[2];
    volatile uint8_t __xdata *device;
} view;
__xdata struct header plain;
static volatile __xdata __at(0x4600) uint8_t low;
typedef volatile uint8_t __xdata *byte_address;
static __xdata __at(0x4601) byte_address volatile saved;

_Static_assert(sizeof(struct record) == 16, "two-byte slot pointers");
_Static_assert(offsetof(struct header, flags) == 7, "receive status byte");

static void sample(volatile struct header *p)
{
    (void)p->flags;
}

static void qualify(struct header __xdata *p)
{
    (void)p->flags;
    (void)((volatile struct header __xdata *)p)->flags;
}

void begin_members(void) {}
void end_members(void) { for (;;) {} }

void main(void)
{
    uint8_t byte;
    queue[0].count = 0x71be;
    queue[0].slots[1] = &plain.flags;
    view.slots[0] = &plain.prefix[4];
    view.slots[1] = &plain.prefix[5];
    begin_members();

    byte = received.flags;
    (void)byte;
    (void)indirect.flags;
    (void)queue[0].header.flags;
    (void)queue[0].header.flags;
    (void)queue[0].bytes[1];
    low = (uint8_t)queue[0].count;
    (void)queue[0].slots[1];
    /* Reading the pointer is observable. Its target is an ordinary byte. */
    (void)*queue[0].slots[1];
    (void)view.header.flags;
    (void)*view.slots[1];
    (void)*view.device;
    sample(&queue[1].header);

    /* Taking an address does not read the member. Sharing a type with
     * received does not qualify plain. Only the cast in qualify reads it. */
    saved = &queue[1].bytes[0];
    (void)plain.flags;
    qualify(&plain);
    queue[0].bytes[0] = 0xc7;
    queue[0].bytes[0] &= 0xbf;
    end_members();
}
