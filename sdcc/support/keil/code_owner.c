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
    stop();
}
