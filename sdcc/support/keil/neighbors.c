#include "overlays.h"

static void observe(void)
{
    volatile byte temp = 0xc7;
    report[15] = temp;
    sample();
}

byte nested(byte n)
{
    __data volatile byte d[2];
    __idata volatile byte i[2];
    __xdata volatile byte x[2];
    d[0] = n;
    i[0] = 0x4f;
    x[0] = 0xd3;
    observe();
    return d[0] ^ i[0] ^ x[0];
}

byte right(byte a, byte b)
{
    __data volatile byte d[4];
    __idata volatile byte i[4];
    __xdata volatile byte x[4];
    volatile byte local[4];
    d[0] = a;
    i[0] = b;
    x[0] = 0x75;
    local[0] = 0x2a;
    return d[0] ^ i[0] ^ x[0] ^ local[0];
}

byte fixed(byte a, byte b) __keil __keil_params(__xdata, 0x410a, 1, 9)
{
    return a ^ b;
}
