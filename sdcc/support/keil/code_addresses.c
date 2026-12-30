#include "code_addresses.h"

#ifndef __SDCC_KEIL_CODE_ADDRESSES
#error Build the caller with --keil-code-addresses
#endif

extern const __code uint8_t icons[32];

#ifdef __SDCC_KEIL_GENERIC_POINTERS
#define ICON_ADDRESS(p) ((uint32_t)(p))
#else
#define ICON_ADDRESS(p) (0xff0000UL | (uint16_t)(p))
#endif

const __code uint16_t icon_offsets[] = { (uint16_t)icons, (uint16_t)&icons[31] };
const __code uint32_t icon_table[] = {
    ICON_ADDRESS(&icons[16]), (uint32_t)(uint16_t)&icons[1],
    0x12340000UL + (uint16_t)icons
};
__xdata uint32_t initial_icons[] = {
    0xff0000UL | (uint16_t)&icons[16], (uint32_t)(uint16_t)icons
};

uint32_t first_icon(void)
{
    return ICON_ADDRESS(&icons[0]);
}

uint32_t icon_word(void)
{
    return (uint32_t)(uint16_t)&icons[16];
}

uint32_t icon_at(uint8_t index)
{
    return ICON_ADDRESS(&icons[index]);
}

void send_icons(uint8_t page)
{
    show_icon(ICON_ADDRESS(&icons[16]));
    queue_icon(page, 0xff0000UL | (uint16_t)&icons[31]);
    queue_icon(2, ICON_ADDRESS(&icons[1]));
    queue_icon(3, 0x12340000UL + (uint16_t)&icons[2]);
}

#ifdef __SDCC_STACK_AUTO
extern __xdata uint8_t slots[3];

uint8_t select_icon(uint8_t page, uint32_t offset)
{
    assign_icon((uint16_t)&slots[2], ICON_ADDRESS(&icons[31]));
    offset = next_offset(offset);
    return draw_icon(page, ICON_ADDRESS(&icons[16]), offset);
}
#endif
