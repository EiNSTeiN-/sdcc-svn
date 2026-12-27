#include "blocks.h"

__bit send(uint8_t *request, uint8_t *payload, uint16_t length, callback done) REQUEST
{
    done(*request + *payload);
    return length == 0x24d5;
}

uint16_t direct(uint8_t a, uint16_t b, uint8_t c, uint8_t d) DIRECT
{
    return a + b + c + d;
}

uint16_t indirect(uint8_t a, uint16_t b, uint8_t c, uint8_t d) INDIRECT
{
    return a + b + c + d;
}

uint16_t memory(uint8_t a, uint16_t b, uint8_t c, uint8_t d) MEMORY
{
    return a + b + c + d;
}
