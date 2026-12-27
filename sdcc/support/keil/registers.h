/* Separate translation units share only these declarations. */
#include "cases.h"

typedef uint8_t (*reader)(byte_ptr) __keil;
uint8_t product(void) __keil;
uint16_t count(const volatile frame *p) __keil;
void update(uint16_t n, volatile frame *p) __keil;
uint8_t merge(uint8_t a, uint8_t b) __keil;
uint8_t read_at(byte_ptr p) __keil;
byte_ptr next_byte(byte_ptr p) __keil;
void arm(void) __acall;
uint8_t step(uint8_t n) __keil __acall;
uint8_t combine(uint8_t a, uint8_t b, uint8_t c) __keil;
void sample_status(uint16_t index);
__sfr __at(0xe0) sampled;
