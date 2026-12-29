#ifndef ADDRESSES_H
#define ADDRESSES_H

#include <stdint.h>

typedef struct { uint8_t tag, high, low; } Slot;
typedef struct { uint8_t status; Slot packet; } Message;

void load_slot(uint16_t slot);
void hold_slot(void);
void select_packet(void);
void probe_fields(void);

#endif
