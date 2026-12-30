#ifndef CODE_ADDRESSES_H
#define CODE_ADDRESSES_H

#include <stdint.h>

uint32_t first_icon(void);
uint32_t icon_word(void);
uint32_t icon_at(uint8_t index);
void send_icons(uint8_t page);
void show_icon(uint32_t source);
void queue_icon(uint8_t page, uint32_t source);

#ifdef __SDCC_STACK_AUTO
void assign_icon(uint16_t slot, uint32_t source);
uint32_t next_offset(uint32_t offset);
uint8_t draw_icon(uint8_t page, uint32_t source, uint32_t offset);
uint8_t select_icon(uint8_t page, uint32_t offset);
#endif

#endif
