/* The huge model supplies banked calls even for bank zero. */
#ifdef __SDCC_MODEL_HUGE
__sfr __at(0xb1) PSBANK;
#endif

typedef unsigned char byte;
byte left(byte a, byte b)
{
    volatile byte local[4];
    local[0] = a;
    return local[0] ^ b;
}

byte right(byte a, byte b)
{
    volatile byte local[4];
    local[0] = b;
    return local[0] + a;
}

byte combine(byte n)
{
    byte first = left(n, 3);
    return first + right(n, 7);
}

volatile __xdata __at(0x49ff) unsigned int snapshot;
void stop(void) {}
void main(void)
{
    snapshot = 0x9200u | combine(0x42);
    stop();
}
