#include "overlays.h"

__data __at(0x22) volatile byte direct[3];
__idata __at(0x84) volatile byte internal[3];
__xdata __at(0x4103) volatile byte external[4];
__xdata __at(0x4910) volatile byte report[16];
__bit __at(0x31) armed;
__xdata volatile byte global[4];
__xdata volatile byte initialized = 0xc5;

/* Same private name as the other module, but a different lifetime. */
static void observe(void) __using(2)
{
    __data volatile byte d[2];
    __idata volatile byte i[2];
    __xdata volatile byte x[2];
    d[0] = 0x51;
    i[0] = 0x63;
    x[0] = 0x72;
    report[8] = d[0] ^ i[0] ^ x[0];
}

void tick(void) __interrupt(1) __using(2)
{
    __data volatile byte d[3];
    __idata volatile byte i[3];
    __xdata volatile byte x[3];
    d[0] = 0xa5;
    i[0] = 0x39;
    x[0] = 0xef;
    observe();
    report[9] = d[0] ^ i[0] ^ x[0];
}

void sample(void) { report[7]++; }

byte left(byte a, byte b)
{
    __data volatile byte d[4];
    __idata volatile byte i[4];
    __xdata volatile byte x[4];
    volatile byte local[4];
    static volatile byte visits;
    d[0] = a;
    i[0] = b;
    x[0] = 0xd6;
    local[0] = 0x16;
    ++visits;
    report[0] = nested(0x23);
    report[1] = visits;
    return d[0] ^ (i[0] + 1) ^ x[0] ^ local[0] ^ (b << 1);
}

static void parent(void)
{
    __data volatile byte d[7];
    __idata volatile byte i[7];
    __xdata volatile byte x[7];
    volatile byte local[7];
    d[0] = 0x17;
    i[0] = 0x29;
    x[0] = 0x3b;
    local[0] = 0x4d;
    report[2] = left(0x43, 0x29);
    report[3] = right(0x64, 0x31);
    report[4] = left(0x32, 0x28);
    report[5] = d[0] ^ i[0] ^ x[0] ^ local[0];
}

void stop(void) {}

void main(void)
{
    direct[0] = 0x2b;
    internal[0] = 0x3a;
    armed = 1;
    report[7] = report[8] = report[9] = 0;
    parent();
    report[6] = fixed(0xe7, 0x9a);
    report[10] = direct[0];
    report[11] = internal[0];
    report[12] = armed;
    report[13] = global[3];
    report[14] = initialized;
    stop();
}
