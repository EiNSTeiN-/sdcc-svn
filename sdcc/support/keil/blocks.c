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

__bit push(uint8_t * volatile count, uint8_t * volatile element) GUARDED
{
    if (*count >= 8)
        return 0;
    uint8_t n = *element;
    *count = n;
    return 1;
}

void schedule(uint8_t *p, uint32_t ticks, callback done, uint8_t *user) SCHEDULE
{
    done(*p + *user + (uint8_t)(ticks >> 24));
}

uint8_t reverse(uint8_t *p, callback done, uint8_t count, uint8_t mode) REVERSE
{
    done(count + mode);
    return *p;
}

uint16_t nohome(uint16_t offset, uint8_t *p, uint16_t length, callback done) NOHOME
{
    return offset + *p + length + (done == 0);
}
