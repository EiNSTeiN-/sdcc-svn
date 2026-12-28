#include <stdint.h>

typedef uint8_t (*callback)(uint8_t) __keil;
extern volatile __xdata __at(0x5327) callback done;
extern volatile __xdata __at(0x5330) uint8_t log_bytes[16];
extern __sfr __at(0x90) selector;
extern volatile __data __at(0x35) uint8_t marker;
uint8_t outer(uint8_t) __keil __keil_bank(1, 0x42);
uint8_t middle(uint8_t) __keil __keil_bank(1, 0x5b);
uint8_t leaf(uint8_t) __keil __keil_bank(2, 0x83);
uint8_t acc_gate(uint8_t) __keil __keil_regs(ACC, ACC) __preserves_regs(r0) __keil_bank(2, 0x83);
extern uint8_t increment(uint8_t) __keil __keil_entry(0x2345);
