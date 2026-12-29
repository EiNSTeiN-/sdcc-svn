#include <stdint.h>

__sfr __at(0x81) SP;
__sfr __at(0xb1) PSBANK;
volatile __xdata __at(0x5300) uint8_t slots[16];

#define ADDRESS(x) ((uint8_t)(uint16_t)&(x))

/* Take the addresses so the frame layout is observable. */
void save(uint8_t value, uint16_t address) __reentrant
{
    volatile uint8_t sp = value;
    volatile uint16_t pc = address;
    volatile uint8_t bytes[3];

    slots[0] = ADDRESS(sp);
    slots[1] = ADDRESS(pc);
    slots[2] = ADDRESS(bytes[0]);
    bytes[2] = sp + 1;
    {
        volatile uint8_t child[3];
        child[0] = bytes[2];
        slots[3] = ADDRESS(child[0]);
        {
            volatile uint16_t inner = pc;
            slots[4] = ADDRESS(inner);
            slots[6] = inner >> 8;
            slots[7] = child[0];
        }
    }
    {
        volatile uint8_t sibling[5];
        sibling[4] = sp;
        slots[5] = ADDRESS(sibling[0]);
        slots[8] = sibling[4];
    }
    slots[9] = pc;
    slots[10] = bytes[2];
}

/* A second frame must start with a fresh block offset. */
void again(uint8_t value) __reentrant
{
    volatile uint8_t first = value;
    volatile uint16_t next = first;
    slots[11] = ADDRESS(first);
    slots[12] = ADDRESS(next);
    slots[13] = next;
}

void stop(void) { for (;;) {} }

void main(void)
{
    slots[14] = SP;
    save(0x47, 0x6d42);
    again(0xb4);
    slots[15] = SP;
    stop();
}
