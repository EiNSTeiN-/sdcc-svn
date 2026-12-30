#ifndef ADDRESSES_H
#define ADDRESSES_H

#include <stdint.h>

typedef struct { uint8_t tag, high, low; } Slot;
typedef struct { uint8_t status; Slot packet; } Message;

typedef struct {
    uint32_t source;
    uint16_t destination;
    volatile __xdata uint8_t *cursor;
} Transfer;

void prepare_transfer(Transfer __idata *p);
void transfer_words(uint32_t __idata *out);
uint32_t select_transfer(uint16_t destination);
uint32_t add_transfer(uint16_t destination);
uint32_t packet_source(void);
uint32_t packet_word(void);
void accept_source(uint32_t source);
void send_source(void);
uint32_t preserve_source(uint32_t value);
void send_pair(void);
void accept_bytes(uint32_t source, uint8_t length);
void accept_block(uint32_t source, uint8_t length, uint16_t destination);
void send_packet(void);
uint8_t read_length(void);
void acknowledge_length(void);
void send_measured(void);
void send_tagged(void);
uint32_t send_block(uint32_t value);
void accept_event(uint8_t kind, uint32_t source);
void accept_record(uint8_t kind, uint32_t source, uint16_t destination);
void send_event(void);
void accept_slot(uint16_t slot, uint32_t source);
void accept_field(volatile __xdata uint8_t *field, uint32_t source);
void send_slot(void);
uint16_t reserve_slot(void);
void publish_slot(uint16_t slot, uint32_t source);
void accept_descriptor(volatile void __xdata *slot, uint32_t source);
void send_descriptor(void);
void send_member(void);
void send_reserved(void);
void send_flagged(void);
uint32_t send_field(uint32_t value);
uint32_t send_record(uint32_t value);
void accept_copy(uint32_t destination, uint32_t source, uint16_t count);
uint8_t copy_packet(uint8_t status, uint32_t source);
void store_sources(uint32_t __idata *p);
void load_slot(uint16_t slot);
void hold_slot(void);
void select_packet(void);
void probe_fields(void);
uint32_t packet_address(void);
uint32_t queue_address(void);
uint32_t address_with_carry(void);
uint32_t signed_address(void);
uint32_t packet_offset(uint16_t offset);
uint32_t queue_offset(uint16_t offset);

typedef struct { uint32_t pointer; uint8_t carry; } CursorResult;
uint8_t advance_packet(uint8_t tag, uint16_t offset, volatile CursorResult *out);

#endif
