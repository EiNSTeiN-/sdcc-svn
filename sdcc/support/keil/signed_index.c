#include <stdint.h>

extern volatile __xdata int16_t limit;
uint32_t plane_base(uint8_t plane);
uint8_t sample(uint8_t page, uint16_t address);
void paint(uint8_t page, uint16_t address, uint8_t colour);

void blend(int16_t first)
{
    for (int16_t x = first; x < limit; ++x) {
        uint32_t base = plane_base(0);
        uint8_t a = sample(base >> 16, (uint16_t)base + x);
        base = plane_base(1);
        uint8_t b = sample(base >> 16, (uint16_t)base + x);
        b += a;
        base = plane_base(2);
        paint(base >> 16, (uint16_t)base + x, b);
    }
}
