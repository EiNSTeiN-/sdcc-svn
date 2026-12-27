# Keil C51 support for the SDCC 8051 compiler

Use the `keil-mcs51` branch. It starts at [SDCC 4.2.0 r13081](https://github.com/mjagdis-imports/sdcc-svn/commit/6efc37c8f), the revision used by the reference toolchain. The changes are opt-in. The compiler still emits ASxxxx XH3 objects.

## Roadmap

| Work | Acceptance test | Status |
| --- | --- | --- |
| Preserve the reference compiler | Compare unmodified-mode object bytes with stock r13081 | Implemented for the two test units with and without automatic stack allocation |
| Move generic pointer encoding into SDCC | Ordinary address expressions, C51 storage, constants, runtime access and comparison | Implemented with `--keil-generic-pointers` |
| Support C51 multi-byte fields | Verify both directions against expected memory bytes, including function pointers | Implemented with `--keil-data` |
| Preserve volatile observations | Check reads and writes independently with simulator event breakpoints | Implemented for snapshots, aliased destinations, word fields and pointer reloads |
| Bind register arguments, results and individual calls | Enter compiled functions directly from the simulator and check cross-unit calls in all four register banks | Implemented for the register subset below |
| Carry a zero indicator alongside a register value | Observe the active pair, carry, flags and byte order | Implemented with `__keil __carry_zero` |
| Generate calls to C51 pointer primitives | Check slot transfers, live pointers and ordered post-add | In progress |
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

### Narrowing a field

```c
uint8_t low(const volatile __xdata frame *p)
{
    return (uint8_t)p->count;
}
```

When the word holds 6d72h, this returns 72h in either mode. In `--keil-data` the load reads 6dh then 72h before the cast selects the low byte. The compiler keeps the full load when narrowing from a high-first memory object. The tests cover a direct field, a pointer to XDATA, a generic pointer, an intermediate word, and the high byte obtained by shifting right eight bits.

## Register interfaces

Put `__keil` on both the prototype and definition of a C51 function. Include the same annotation on a function pointer type used to call it. The annotation works independently of scalar order. A generic pointer crossing this boundary requires one of the two C51 data options.

```c
volatile __xdata __at(0x43fe) frame current;

uint16_t count(const volatile frame *p) __keil { return p->count; }
void update(uint16_t n, volatile frame *p) __keil { p->count = n; }
uint16_t direct_reader(void) __keil { return count(&current); }

uint8_t merge(uint8_t a, uint8_t b) __keil { return (a & 0xf8) | b; }
typedef uint8_t (*reader)(byte_ptr) __keil;
```

For `count(&current)`, the caller supplies 01h, 43h and feh in active R3, R2 and R1. With `--keil-data` the callee adds four with carry, reads XDATA 4402h then 4403h through the generic runtime and returns the two bytes in R6 and R7. `update(0x5a93, &current)` takes 5ah and 93h in R6 and R7, with the same pointer triple as its second argument. `merge` accepts R7 and R5 and returns R7.

| Type | First argument | Second argument | Third argument | [Result](https://www.keil.com/support/man/docs/c51/c51_ap_funcret.asp) |
| --- | --- | --- | --- | --- |
| Byte or one-byte address | R7 | R5 | R3 | R7 |
| Word or two-byte address, high first | R6, R7 | R4, R5 | R2, R3 | R6, R7 |
| Four-byte scalar, high first | R4 through R7 | Unsupported | Unsupported | R4 through R7 |
| Generic pointer, tag first | R3, R2, R1 | R3, R2, R1 | R3, R2, R1 | R3, R2, R1 |
| `__bit` | Unsupported | Unsupported | Unsupported | Carry |

Register slots must be disjoint. Error 272 rejects overlaps, arguments requiring memory slots, variadic functions, banked calls and other unsupported signatures. This subset leaves existing parameter blocks and nonstandard helper interfaces explicit. Treat ACC, B, DPTR, arithmetic flags and the active bank as caller-save. The compiler uses register-relative moves and can save live registers on the internal stack. Inactive banks must remain untouched. Inline assembly, other compilers' libraries, unmarked functions and special interrupts need their own bank checks. Cross-unit calls still require matching prototypes. The linker checks data modes but cannot verify function declarations.

### Byte and word returns

```c
volatile __xdata __at(0x4671) uint8_t status;
volatile __xdata __at(0x4684) uint16_t remaining;

uint8_t product(void) __keil
{
    uint8_t n = status;
    return (uint8_t)(n * (uint16_t)255);
}

uint16_t read_remaining(void) __keil __carry_zero
{
    return remaining;
}
```

With `--model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-data` and the default peephole optimizer the two bodies are 10 and 15 bytes.

```asm
_product:
    mov  dptr,#_status
    movx a,@dptr
    mov  b,#0xff
    mul  ab
    mov  r7,a
    ret

_read_remaining:
    mov  dptr,#_remaining
    movx a,@dptr
    mov  r6,a
    inc  dptr
    movx a,@dptr
    mov  r7,a
    setb c
    subb a,#0
    mov  a,r6
    subb a,#0
    ret
```

The multiply leaves the low product in ACC and R7, the high product in B, carry clear and overflow set for a nonzero high byte. DPTR stays on the sampled byte. `__carry_zero` requests an additional result on an integer return. The epilogue subtracts one bytewise using ACC without changing the returned value. Carry is set exactly when the value was zero. Here ACC holds the high difference and DPTR points to the second byte. Such side effects require separate checks for each expression and build.

### Page-local calls

```c
extern void arm(void) __acall;
__bit finish(void) __keil
{
    arm();
    return 1;
}
```

This emits `ACALL _arm`, `SETB C`, `RET`. Apply `__acall` to a direct target when its address and the PC immediately after the call share the same 2 KiB page. Check both addresses after linking. Other calls keep their usual selection. The annotation is independent of the register and storage conventions.

## Integration limits

The [independent fixtures](sdcc/support/keil/) check actual bytes and the ordered accesses. The snapshot test covers identical and disjoint slots. Another test stores through a pointer that aliases the destination slot's low byte and requires reloading the slot before the next read. Keep explicit handling for partially overlapping typed objects, special hardware register layouts, and sequences whose observable side effects go beyond ordinary C operations. Check the generated code when an interrupt can intervene between bytes. The tests do not certify arbitrary library calls, bank-switch glue, exact instruction counts or whole firmware images.
