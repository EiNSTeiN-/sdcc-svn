#include "registers.h"

#ifndef __SDCC_KEIL_HELPERS
#error This fixture requires the C51 slot primitives.
#endif

typedef struct {
    byte_ptr mapping;
    uint8_t count;
} settings;

volatile __xdata __at(0x4710) settings incoming;
byte_ptr volatile __xdata __at(0x47fe) mapping;
volatile __xdata __at(0x4720) uint8_t published;
volatile __sbit __at(0x27) request;
volatile __sbit __at(0x28) pending;

__bit publish(void) __keil
{
    mapping = incoming.mapping;
    published = incoming.count;
    pending = request;
    arm();
    return 1;
}

byte_ptr snapshot(byte_ptr volatile __xdata *src) __keil
{
    byte_ptr p = *src;
    mapping = p;
    return p;
}

uint8_t route(byte_ptr p) __keil
{
    mapping = p;
    return p[5] & 0x7f;
}

byte_ptr advance_slot(void) __keil
{
    return mapping++;
}

byte_ptr advance_at(byte_ptr volatile __xdata *src) __keil
{
    return (*src)++;
}

byte_ptr read_slot(void) __keil
{
    return mapping;
}

void save_slot(byte_ptr p) __keil
{
    mapping = p;
}

byte_ptr read_slot_at(byte_ptr volatile __xdata *src) __keil
{
    return *src;
}

void save_slot_at(byte_ptr volatile __xdata *dst, byte_ptr p) __keil
{
    *dst = p;
}

typedef struct {
    uint8_t prefix[3];
    struct { uint8_t reserved[2], flags; } header;
} packet;

typedef volatile packet *packet_ptr;
packet_ptr volatile __xdata __at(0x47f0) visible;

uint8_t publish_flags(packet_ptr p) __keil
{
    visible = p;
    return p->header.flags & 0x7f;
}

uint8_t flags(packet_ptr p) __keil
{
    return p->header.flags;
}

void set_flags(packet_ptr p, uint8_t value) __keil
{
    p->header.flags = value;
}

void set_byte(uint8_t value, byte_ptr p) __keil
{
    *p = value;
}

void write_word(volatile uint16_t *p, uint16_t n) __keil
{
    *p = n;
}

#ifdef __SDCC_KEIL_DATA
typedef struct {
    uint8_t header[2];
    struct {
        uint8_t type, ready;
        uint32_t serial;
    } item;
} event_record;

uint32_t read_serial(const volatile event_record *p) __keil
{
    return p->item.serial;
}

void publish_serial(uint32_t n, volatile event_record *p) __keil
{
    p->item.serial = n;
    p->item.ready = 1;
}

uint32_t read_long(const volatile uint32_t *p) __keil
{
    return *p;
}

void write_long(uint32_t n, volatile uint32_t *p) __keil
{
    *p = n;
}
#endif
