#include "code_addresses.h"

__sfr __at(0xb1) PSBANK;

/* A program-memory resource supplied separately from the application. */
const __code __at(ICON_BASE) uint8_t icons[32];

static volatile __xdata __at(0x5b00) uint32_t results[7];
static volatile __xdata __at(0x5b1c) uint8_t page_number;

void show_icon(uint32_t source)
{
    results[3] = source;
}

void queue_icon(uint8_t page, uint32_t source)
{
    if (page == 2)
        results[5] = source;
    else if (page == 3)
        results[6] = source;
    else {
        results[4] = source;
        page_number = page;
    }
}

#ifdef __SDCC_STACK_AUTO
__xdata __at(0x53ff) uint8_t slots[3];
static volatile __xdata __at(0x5b20) uint16_t destination;
static volatile __xdata __at(0x5b22) uint32_t submitted[3];
static volatile __xdata __at(0x5b2e) uint8_t received_page;
static volatile __xdata __at(0x5b2f) uint8_t status;

void assign_icon(uint16_t slot, uint32_t source)
{
    destination = slot;
    submitted[0] = source;
}

uint32_t next_offset(uint32_t offset)
{
    return offset + 0x01020304UL;
}

uint8_t draw_icon(uint8_t page, uint32_t source, uint32_t offset)
{
    submitted[1] = source;
    submitted[2] = offset;
    received_page = page;
    return page + 1;
}
#endif

void stop(void)
{
    for (;;) {}
}

void main(void)
{
    results[0] = first_icon();
    results[1] = icon_word();
    results[2] = icon_at(17);
    send_icons(0x65);
#ifdef __SDCC_STACK_AUTO
    status = select_icon(0x47, 0x12345678UL);
#endif
    stop();
}
