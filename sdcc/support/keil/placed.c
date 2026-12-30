#include "placed.h"

extern volatile __xdata Entry movable;
extern volatile __xdata uint8_t alternate;

void submit_placed(void)
{
    submit(0, &placed);
}

void submit_movable(void)
{
    submit(1, &movable);
}

void sample_setting(uint8_t mode)
{
    uint8_t value;

    if (mode == 1)
        value = alternate;
    else if (mode == 4)
        value = placed.flag;
    else if (mode == 19)
        value = setting;
    else
        value = 0;

    record(value);
}
