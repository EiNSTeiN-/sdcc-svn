#include "blocks.h"

typedef uint16_t (*dispatch_t)(uint8_t, uint16_t, uint8_t, uint8_t) DIRECT;
dispatch_t volatile __xdata dispatch;
__xdata __at(0x4732) uint8_t request;
__xdata __at(0x41ab) uint8_t payload;
volatile __xdata __at(0x5550) uint8_t status;
volatile __xdata __at(0x5551) uint8_t accepted;
volatile __xdata __at(0x6101) uint8_t src;
volatile __xdata __at(0x6321) uint16_t n;
volatile __xdata __at(0x6010) uint16_t result[4];

void completed(uint8_t v) __keil { status = v; }
void before(void) {}
void after(void) {}
void stop(void) {}

void main(void)
{
    request = 7;
    payload = 13;
    before();
    accepted = send(&request, &payload, 0x24d5, completed);
    after();
    src = 0x13;
    n = 0x7890;
    result[0] = direct(src, n, 0x1f, 0x23);
    result[1] = indirect(src, n, 0x1f, 0x23);
    result[2] = memory(src, n, 0x1f, 0x23);
    dispatch = direct;
    result[3] = dispatch(src, n, 0x1f, 0x23);
    stop();
}
