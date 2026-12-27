#include <mcs51/keil.h>

typedef const volatile uint8_t *reader_ptr;
typedef const volatile uint8_t __xdata *xptr;
#define READ_ABI __keil __keil_regs(ACC, R321, DPTR)
typedef uint8_t (*reader)(reader_ptr, uint16_t) READ_ABI;

extern uint8_t fixed(reader_ptr, uint16_t) READ_ABI __keil_entry(0x2350);
uint8_t at(reader_ptr, uint16_t) READ_ABI;
uint16_t rotate(uint16_t) __keil __keil_regs(BA, AB);
uint32_t load0(xptr) __keil __keil_regs(R0123, DPTR);
void *other(void *) __keil __keil_regs(R540, R321);
uint8_t from_acc(uint8_t) __keil __keil_regs(ACC, ACC);
__bit status(uint8_t) __keil __keil_regs(CY, R5);
