/* Use separate, volatile operands so each operation reaches the target
   runtime. The small-model multiply also uses a directly addressed union. */
#include <stdint.h>
#include <string.h>

__sfr __at(0xb1) PSBANK;
volatile __xdata uint32_t number = 0x930421feUL, factor = 0x12345UL;
volatile __xdata uint16_t first = 0x83ba, second = 0x123;
volatile __xdata int16_t negative = -31044;
volatile __xdata float fraction = 1.25f, scale = -3.5f;

volatile __xdata __at(0x5800) uint32_t wide[9];
volatile __xdata __at(0x5900) uint16_t narrow[8];
volatile __xdata __at(0x5a00) float fp[4];
__xdata __at(0x5b00) char buffer[16];
const __code char text[] = "abcdefgh";

void stop(void) {}

void main(void)
{
    wide[0] = number;
    wide[1] = number * factor;
    wide[2] = number / factor;
    wide[3] = number % factor;
    wide[4] = number >> 12;
    wide[5] = number << 9;
    wide[6] = ~number;
    wide[7] = (uint32_t)negative;
    wide[8] = (uint32_t)first * second;
    narrow[0] = first;
    narrow[1] = first * second;
    narrow[2] = first / second;
    narrow[3] = first % second;
    narrow[4] = negative / (int16_t)second;
    narrow[5] = negative % (int16_t)second;
    fp[0] = fraction;
    fp[1] = fraction * scale;
    fp[2] = fraction + scale;
    fp[3] = (float)negative;
    memcpy(buffer, text, sizeof(text));
    narrow[6] = strlen(buffer);
    memmove(buffer + 2, buffer, 7);
    narrow[7] = memcmp(buffer + 2, text, 7);
    stop();
}
