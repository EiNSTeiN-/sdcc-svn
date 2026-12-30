#ifndef PLACED_H
#define PLACED_H

#include <stdint.h>

typedef struct { uint8_t key, flag; } Entry;

#define ENTRY_ADDRESS 0x5556
#define SETTING_ADDRESS 0x5680

extern volatile __xdata __at(ENTRY_ADDRESS) Entry placed;
extern volatile __xdata __at(SETTING_ADDRESS) uint8_t setting;

void submit(uint8_t index, volatile __xdata Entry *entry);
void record(uint8_t value);
void submit_placed(void);
void submit_movable(void);
void sample_setting(uint8_t mode);

#endif
