# Keil C51 compatibility for SDCC on the 8051

The `keil-mcs51` branch starts at SDCC 4.2.0, SVN r13081 (Git `6efc37c8f`). This is the upstream revision used for the reference compiler. The branch keeps the existing MCS-51 default and adds opt-in behavior for programs that exchange objects with C51.

## Roadmap and acceptance tests

This first revision records the plan. Treat the examples as targets until the implementation and simulator results are recorded below.

1. Rebuild the reference compiler. Capture the bytes produced by ordinary pointer assignments, constants and calls. Keep an unmodified compiler as a control.
2. Teach the compiler to represent generic pointers in C51 order. Cover direct assignment, struct fields, arrays, static initializers, pointer arithmetic and both directions of conversion. Preserve memory-specific pointers and test cross-translation-unit calls.
3. Provide matching runtime reads, writes and comparisons. Use distinct compiler and library paths so objects with different representations cannot silently mix.
4. Address other binary interfaces demonstrated by consumers, including high-byte-first fields and register arguments and returns. Separate supported cases from cases that still need an adapter.
5. Verify generated code and bytes with an 8051 simulator. Publish build commands, precise limits and migration examples here. Request a representative integration check before switching an existing build.

## Intended source and observable behavior

```c
#include <stdint.h>

volatile __xdata __at(0x3616) uint8_t ref;
volatile uint8_t * volatile __xdata slot;

void publish(void)
{
    slot = &ref;
}

uint8_t read_item(const volatile uint8_t *p)
{
    return *p;
}
```

A C51 reader expects `01 36 16` at increasing addresses in `slot`. The first byte identifies XDATA. The caller can write `read_item(&ref)`. The compiler and runtime are responsible for selecting the correct memory access. A parameter declared `const volatile __xdata uint8_t *p` can use the two-byte address directly and read with `MOVX`.

The [C51 pointer conversion rules](https://www.keil.com/support/man/docs/c51/c51_le_ptrconversions.asp) and [SDCC manual](https://sdcc.sourceforge.net/doc/sdccman.pdf) describe the two conventions. A correct stored pointer alone does not establish calling convention compatibility.
