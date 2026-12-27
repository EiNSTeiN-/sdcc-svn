/* Two translation units deliberately share only the C declarations. */
#include <stdint.h>

typedef volatile uint8_t *byte_ptr;
typedef const volatile uint8_t *const_byte_ptr;

typedef struct {
    uint8_t header[4];
    uint16_t count;
    uint8_t payload[8];
} frame;

typedef struct {
    byte_ptr first, second;
    uint16_t size;
    void (*done)(void);
} job;

extern byte_ptr volatile __xdata __at(0x4100) sample;
extern byte_ptr volatile __xdata __at(0x4103) output;
extern volatile __xdata __at(0x4120) uint8_t high_period;
extern volatile __xdata __at(0x4121) uint8_t low_period;

byte_ptr stage(byte_ptr volatile __xdata *src);
uint8_t fetch(const_byte_ptr p);
void store(byte_ptr p, uint8_t v);
byte_ptr advance(byte_ptr p, uint8_t n);
uint8_t nested(byte_ptr volatile *p);
void redirect(byte_ptr hi, byte_ptr lo);
void set_count(uint16_t n, volatile frame *f);
uint16_t get_count(const volatile frame *f);
uint8_t payload(const volatile frame *f, uint8_t i);
uint8_t via_xdata(const volatile __xdata uint8_t *p);
uint8_t is_set(byte_ptr p);
uint8_t equal(byte_ptr p, byte_ptr q);
uint8_t size_low(volatile __xdata job *p);
uint8_t size_high(volatile __xdata job *p);
uint8_t size_snapshot(volatile __xdata job *p);
uint8_t size_any(volatile job *p);
