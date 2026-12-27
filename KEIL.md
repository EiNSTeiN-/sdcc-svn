# Keil C51 support for the SDCC 8051 compiler

Use the `keil-mcs51` branch. It starts at [SDCC 4.2.0 r13081](https://github.com/mjagdis-imports/sdcc-svn/commit/6efc37c8f), the revision used by the reference toolchain. The changes are opt-in. The compiler still emits ASxxxx XH3 objects.

## Roadmap

| Work | Acceptance test | Status |
| --- | --- | --- |
| Preserve the reference compiler | Compare unmodified-mode object bytes with stock r13081 | Implemented for the two test units with and without automatic stack allocation |
| Move generic pointer encoding into SDCC | Ordinary address expressions, C51 storage, constants, runtime access and comparison | Implemented with `--keil-generic-pointers` |
| Support C51 multi-byte fields | Verify both directions against expected memory bytes, including function pointers | Implemented with `--keil-data` |
| Preserve volatile observations | Check reads and writes independently with simulator event breakpoints | Implemented for snapshots, aliased destinations, word fields and pointer reloads |
| Bind register arguments, results and individual calls | Compare two translation units and independent assembly callers in all four register banks | In progress |
| Qualify each firmware build | Check its layout, addresses, calling convention, linked size and observations | Per consumer |

## Building and testing

Run these commands from the repository root. Use an installed SDCC 4.2.0 r13081 prefix with `bin` and `share/sdcc`, the matching `s51` simulator, Python 3, GNU Make, GCC/G++, Boost headers, Flex, Bison, M4 and awk. Use a new destination. The build reuses the reference preprocessor, assembler, linker, archive tools, headers and stock libraries. It compiles a separate MCS-51 compiler and both sets of compatibility libraries.

```sh
stock=/usr
prefix="$HOME/opt/sdcc-c51"
python3 sdcc/support/keil/build.py "$prefix" --stock "$stock" --jobs 4
python3 sdcc/support/keil/check.py --cc "$prefix/bin/sdcc" --stock "$stock/bin/sdcc"
```

`build.py` runs the checks before installing the tools. `check.py` can also run independently. Supply `--sim /path/to/s51` if needed. The tests use a simulated 8052 with 256 bytes of internal memory. They run both modes with and without peephole optimization for small, medium, large, huge, small stack-auto and large stack-auto. Huge tests remain in code bank zero.

### Choosing the data layout

Pass the selected option at compilation and link time for every participating C file. Clear any old `SDCC_HOME`, `SDCC_LIB` or `SDCC_INCLUDE` environment overrides when testing a new installation.

| Option | Generic pointer bytes in memory | Other data | Library directory for large |
| --- | --- | --- | --- |
| Default | Low, high, SDCC tag | SDCC order | `large` |
| `--keil-generic-pointers` | C51 tag, high, low | SDCC order | `keil-gp-large` |
| `--keil-data` | C51 tag, high, low | High byte first for multi-byte scalar objects and memory-specific pointers | `keil-large` |

Use the pointer-only option when existing code still assembles words from bytes. The broader option includes the pointer option. Both define `__SDCC_KEIL_GENERIC_POINTERS`. The broader option also defines `__SDCC_KEIL_DATA`. The object metadata records the mode so the stock linker diagnoses conflicting C objects. Assembly and objects that omit `.optsdcc` require a separate interface check.

```sh
"$prefix/bin/sdcc" -mmcs51 --model-large --keil-data -c example.c
"$prefix/bin/sdcc" -mmcs51 --model-large --keil-data -o example.ihx example.rel
```

## Ordinary C pointers

```c
#include <stdint.h>

volatile __xdata __at(0x42fe) uint8_t bytes[16];
typedef volatile uint8_t *byte_ptr;
byte_ptr volatile __xdata output;

void publish(void)
{
    output = &bytes[0];
}

byte_ptr stage(byte_ptr volatile __xdata *src)
{
    byte_ptr p = *src;
    output = p;
    return p;
}
```

The slot address in `stage` is a two-byte XDATA pointer. Its target holds a three-byte generic pointer. The compiler emits the following essential sequence for `publish` with the large model. The assembler resolves the symbol and its high byte.

```asm
mov  dptr,#_output
mov  a,#0x01
movx @dptr,a
mov  a,#(_bytes >> 8)
inc  dptr
movx @dptr,a
mov  a,#_bytes
inc  dptr
movx @dptr,a
```

The bytes at consecutive addresses are `01 42 fe`. A constant generic pointer in a CODE table emits `.byte #0x01, (_bytes >> 8), _bytes`. Adding four within this array produces `01 43 02`. Pointers to XDATA address zero keep tag 01 and compare unequal to the all-zero generic null pointer.

| Target | C51 tag | Read | Write |
| --- | --- | --- | --- |
| DATA or IDATA | 00 | `MOV A,@R0` | `MOV @R0,A` |
| XDATA | 01 | `MOVX A,@DPTR` | `MOVX @DPTR,A` |
| PDATA | fe | `MOVX A,@R0` on the current page | `MOVX @R0,A` |
| CODE | ff | `MOVC A,@A+DPTR` | Ignored by the generic runtime |

The runtime preserves opaque selector bytes during copies. An unrecognized tag reads the current CODE space and ignores writes. The C51 and SDCC tag assignments are described in the [C51 pointer conversions manual](https://www.keil.com/support/man/docs/c51/c51_le_ptrconversions.asp) and [SDCC manual](https://sdcc.sourceforge.net/doc/sdccman.pdf#page=69).

```c
uint8_t read_known(const volatile __xdata uint8_t *p) { return *p; }
uint8_t read_any(const volatile uint8_t *p) { return *p; }
void write_any(volatile uint8_t *p, uint8_t v) { *p = v; }
```

All three functions can take `&bytes[0]`. The known-space load uses `MOVX` directly. The generic load calls `__gptrget` with the address in DPTR and the selector in B. The byte is returned in A. The matching store calls `__gptrput` with the byte in A. The runtime preserves B, DPTR, active R0 and carry. Comparison uses `___gptr_cmp` and includes the selector. These are SDCC internal helper interfaces. The data flags alone retain SDCC's function argument and return convention.

## Word fields and callbacks

```c
typedef struct {
    uint8_t header[4];
    uint16_t count;
    uint8_t payload[8];
} frame;

uint16_t count(const volatile frame *p) { return p->count; }
void update(uint16_t n, volatile frame *p) { p->count = n; }
uint8_t item(const volatile frame *p, uint8_t i) { return p->payload[i]; }
```

With `--keil-data`, a frame at XDATA 43fe places `count` at 4402. Assigning 6d72h stores 6d then 72. The generic getter reads the two bytes in that order, incrementing DPTR between calls. The pointer-only mode retains 72 then 6d. A normal nonbanked callback occupies two bytes with no memory selector. The test record has two generic pointers at offsets 0 and 3, a word at 6 and a callback at 8.

## Integration limits

The [independent fixtures](sdcc/support/keil/) check actual bytes and the ordered accesses. The snapshot test covers identical and disjoint slots. Another test stores through a pointer that aliases the destination slot's low byte and requires reloading the slot before the next read. Keep explicit handling for partially overlapping typed objects, special hardware register layouts, and sequences whose observable side effects go beyond ordinary C operations. Check the generated code when an interrupt can intervene between bytes. The tests do not certify arbitrary library calls, bank-switch glue, exact instruction counts or whole firmware images.
