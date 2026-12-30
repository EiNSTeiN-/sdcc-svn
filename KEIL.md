# Keil C51 support for the SDCC 8051 compiler

Use the `keil-mcs51` branch. It starts at [SDCC 4.2.0 r13081](https://github.com/mjagdis-imports/sdcc-svn/commit/6efc37c8f), the revision used by the reference toolchain. The ABI and placement features are opt-in. All layouts support [anonymous structure initializers](#initializing-an-anonymous-structure-in-a-union). The MCS-51 code generator [keeps fixed cells at their declared addresses](#fixed-cells-in-functions-with-stack-frames) and [restores borrowed pointers](#preserving-live-pointers-across-an-indirect-store) in all data layouts. The linker also corrects the [page check for short transfers](#page-local-calls) in ordinary links. The compiler still emits ASxxxx XH3 objects.

## Roadmap

| Work | Acceptance test | Status |
| --- | --- | --- |
| Preserve the reference compiler | Compare unmodified-mode object bytes with stock r13081 | Implemented for the two test units with and without automatic stack allocation |
| Move generic pointer encoding into SDCC | Ordinary address expressions, C51 storage, constants, runtime access and comparison | Implemented with `--keil-generic-pointers` |
| Support C51 multi-byte fields | Verify both directions against expected memory bytes, including function pointers | Implemented with `--keil-data` |
| Preserve volatile observations | Check reads and writes independently with simulator event breakpoints | Implemented for snapshots, aliased destinations, word fields, pointer reloads and [volatile aggregate members](#reading-members-of-volatile-objects) |
| Bind register arguments, results and individual calls | Enter compiled functions directly from the simulator and check cross-unit calls in all four register banks | Implemented for the register subset below |
| Carry a zero indicator alongside a register value | Observe the active pair, carry, flags and byte order | Implemented with `__keil __carry_zero` |
| Generate calls to C51 pointer primitives | Check slot transfers, live pointers and ordered post-add | Implemented with `--keil-helpers` |
| Keep short register-only functions compact | Check an accumulator read, a mask and merge, [callback arguments](#passing-callbacks-by-name), tail calls, [forwarding before further work](#forwarding-arguments-before-further-work) and [a byte alongside a tagged pointer](#forwarding-acc-with-a-tagged-pointer) | Implemented for the expressions below |
| Link a consistent runtime | Compare arithmetic, floats and memory operations against independent expectations | Covered by the runtime fixture in all six builds |
| Place whole functions independently | Relink public and local calls, callbacks and bank bodies at different addresses | Implemented with [`--function-sections`](#independent-function-areas) and ASlink bases |
| Keep placed data addresses symbolic | Move definitions without rebuilding callers, including packed calls and initializers | Implemented for [DATA and IDATA](#symbolic-data-and-idata-addresses), [XDATA](#symbolic-xdata-word-addresses) and [CODE objects](#symbolic-code-object-addresses) |
| Qualify each firmware build | Check its layout, addresses, calling convention, linked size and observations | Per consumer |

### TODOs

Checked items have executable tests in this branch. Unchecked items remain open. Keep target-specific details in declarations, runtime libraries and linker configuration so callers can use ordinary C. The examples below describe the intended results. The [register interfaces](#register-interfaces) and [integration limits](#integration-limits) describe current support.

- [x] **1. [Support fixed-address parameter blocks](#fixed-parameter-blocks).** Describe a function's register arguments, memory space, block address and field offsets once. Use that description to generate both the caller's stores and the callee's entry code. Diagnose conflicting layouts across translation units.

  **Verified** in the [separate caller](sdcc/support/keil/submit.c) and [callee](sdcc/support/keil/blocks.c). The caller can write `send(&request, payload, length, done)` without staging arguments by hand. In a ten-byte XDATA test block, the caller stores the second generic pointer at offset 3, a high-first length at 6 and a two-byte CODE callback at 8. The first pointer arrives in R3:R2:R1, the callee saves it at offset 0 and the caller reads the result from carry.

- [x] **2. [Link calls and callbacks across code banks](#code-entries-and-banks).** Describe the target's flash window, bank selector and common CODE region. Let the linker bind an existing bank-switch routine or emit one for a function. Resolve direct calls and stored function pointers through the appropriate entry.

  **Verified** with [two banked callees](sdcc/support/keil/banks.c) and a [separate caller](sdcc/support/keil/gates.c). A callback crosses the flash window by its two-byte common address. The simulator checks nested calls, including different logical markers on the same physical bank, restoration in reverse order and the returned value in every PSW bank.

- [x] **3. [Copy partially overlapping generic pointer slots safely](#overlapping-slots).** Define a byte-based operation for slots that can overlap. Read the selector and both address bytes before the first write. Reuse the [slot helpers](#copying-and-returning-a-slot) where they preserve that order. Avoid relying on direct assignment between partially overlapping typed objects.

  **Verified** with [byte-range moves](sdcc/support/keil/moves.c) in both data modes. The simulator observes three reads followed by three writes for identical, disjoint and partially overlapping slots, including shifts of one and two bytes in both directions. It checks the snapshot, guards, destination, registers and flags in optimized builds and with the optimizer passes listed in `check.py` disabled.

- [x] **4. [Extend Keil runtime and register conventions](#named-register-groups).** Describe additional helper interfaces, including inputs, results, clobbered registers, flags and observable memory accesses. Teach the compiler to select a matching library routine or fixed CODE entry from a typed C expression.

  **Verified** with [separate definitions](sdcc/support/keil/named.c), [callers](sdcc/support/keil/adapters.c), [queue entries](sdcc/support/keil/queue.c), [polled status and data](#returning-a-polled-status-and-byte), [indexed XDATA addresses](#returning-an-indexed-xdata-address), [byte arithmetic](#computing-a-byte-result-in-the-active-register-bank), [integer helpers](#using-sdcc-helpers-from-a-nonzero-register-bank), a callback, a bank gate and an independent fixed entry that overwrites all eight active registers. The tests cover ACC and B:A results, both long result groups, the two pointer triples, split word registers, live values across calls, preservation of selected registers and the inactive banks.

- [x] **5. [Allocate memory overlays for locals and parameters](#memory-overlays).** Use the call graph to share DATA, IDATA or XDATA storage between functions whose lifetimes cannot overlap. Reserve fixed objects and account for interrupts, indirect calls, recursion and reentrancy. Keep storage separate wherever safe reuse cannot be established.

  **Verified** in [overlays.c](sdcc/support/keil/overlays.c) and [neighbors.c](sdcc/support/keil/neighbors.c) with `--keil-overlays`. Two sibling calls share their locals and second parameters. A real timer interrupt fires during a nested call in the simulator. The tests check the result after return, fixed RAM, stack balance, startup writes, recursion, archive extraction, indirect calls and region overflow.

- [ ] **6. Place and link a complete firmware image.** Combine startup code, vectors, bank entries, runtime routines, application code and data in a reproducible link. Check placement, bank capacity, page-local calls and agreement on calling conventions across object files. Report unresolved imports, collisions and overflows.

  [Independent function areas](#independent-function-areas) let an external placement tool supply addresses and size limits directly to ASlink. [Link-time relaxation](#link-time-relaxation) can shorten calls and jumps in selected areas. Automatic packing and complete image ownership remain open.

  **Done when** a clean build produces a bootable test image and a map accounting for every required region without patching functions into an existing image. Boot it in a simulator and compare initialization, interrupts, cross-bank callbacks and ordered memory accesses against independent expectations. Repeat the layout and behavior checks for each target firmware.

## Building and testing

Run these commands from the repository root. Use an installed SDCC 4.2.0 r13081 prefix with `bin` and `share/sdcc`, the matching `s51` simulator, Python 3, GNU Make, GCC/G++, Boost headers, Flex, Bison, M4 and awk. Use a new destination. The build reuses the reference preprocessor, archive tools, headers and stock libraries. It builds the MCS-51 compiler, assembler, linker and both sets of compatibility libraries. Keep the installed tools together.

```sh
stock=/usr
prefix="$HOME/opt/sdcc-c51"
python3 sdcc/support/keil/build.py "$prefix" --stock "$stock" --jobs 4
python3 sdcc/support/keil/check.py --cc "$prefix/bin/sdcc" --stock "$stock/bin/sdcc"
```

`build.py` runs the checks before installing the tools. `check.py` can also run independently. Supply `--sim /path/to/s51` if needed. The tests use a simulated 8052 with 256 bytes of internal memory. They run both modes with and without peephole optimization for small, medium, large, huge, small stack-auto and large stack-auto. Huge tests remain in code bank zero.

Build both the compiler and libraries after a compiler change. A runtime compiled with an older byte-order implementation can link successfully and still give incorrect arithmetic results. The [runtime fixture](sdcc/support/keil/runtime.c) exercises signed and unsigned integer operations, shifts, floating-point arithmetic and conversion, CODE-to-XDATA `memcpy`, overlapping `memmove`, `memcmp` and `strlen`. For instance, `(uint32_t)first * second` with `first = 0x83ba` and `second = 0x0123` produces 0095bc6eh. The high-first layout stores `00 95 bc 6e`, even when the library uses a directly addressed DATA union to form the partial products.

### 64-bit shifts

```c
unsigned long long drop_bytes(unsigned long long n, unsigned char bits)
{
    return n >> bits;
}
```

Use the C operators for counts from 0 through 63. For a variable count the MCS-51 backend rotates the eight register or temporary bytes through carry in a loop. An unsigned right shift clears carry before the high byte. A signed right shift copies the sign bit into carry. Left shifts run in the opposite direction. The operator works in both C51 data layouts.

The optional `liblonglong.lib` entry points `_rrulonglong`, `_rrslonglong` and `_rlulonglong` use the same operators in C51 mode. This avoids assuming a byte order when accessing overlapping words. They use SDCC's ordinary runtime convention. [The direct-call fixture](sdcc/support/keil/wide.c) links with `-lliblonglong` and checks every output byte for all 64 counts. For example, shifting `0x91a2b3c4d5e6f708ULL` right by 16 gives `0x000091a2b3c4d5e6ULL`. The high-first layout stores `00 00 91 a2 b3 c4 d5 e6`.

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

### Initializing an anonymous structure in a union

Use a pointer when the destination has a C declaration. Some table entries have a literal selector and address bytes instead. An anonymous structure lets the same descriptor represent either kind of entry.

```c
#include <stdint.h>

typedef union {
    struct { uint8_t tag, high, low; };
    volatile uint8_t *pointer;
} Descriptor;

volatile __xdata __at(0x45c2) uint8_t payload;
const __code Descriptor table[] = {
    { 2, 0x12, 0x31 },
    { .high = 0x56, .low = 0x78 },
    { .pointer = &payload }
};
```

The first two rows emit `02 12 31` and `00 56 78` in every layout. Each byte field occupies its declared position. The third row emits `.byte #0x01, (_payload >> 8), _payload` with `--keil-generic-pointers` or `--keil-data`. That resolves to `01 45 c2`. The default layout emits `c2 45 00`. Each descriptor occupies three bytes.

SDCC now initializes the anonymous structure as a single union member. It also accepts `{ { 2, 0x12, 0x31 } }` and groups nested designators such as `.address.high` and `.address.low` before zeroing omitted fields. Initializing a fourth field or mixing members of different alternatives still produces a diagnostic. The [descriptor fixture](sdcc/support/keil/initializers.c) checks CODE tables, initialized XDATA and DATA, and automatic variables across all six models.

#### Anonymous unions inside structures

An enclosing structure can expose the bytes and the pointer by name. Keep the union when the type also has a structure tag or other fields.

```c
#include <stdint.h>

typedef struct {
    union {
        struct { uint8_t tag, high, low; };
        volatile uint8_t *pointer;
    };
} Handle;

typedef struct {
    Handle handle;
    uint8_t size[2];
    uint8_t footer[5];
} Update;

volatile __xdata __at(0x45c2) uint8_t payload;
const __code Update updates[] = {
    { { 2, 0x12, 0x34 }, { 1, 2 }, { 3, 4, 5, 6, 7 } },
    { { .pointer = &payload }, { 8, 9 }, { 10, 11, 12, 13, 14 } },
    { .handle.low = 0x78, .handle.high = 0x56, .footer[4] = 0x9a }
};
```

With `--keil-generic-pointers` or `--keil-data`, the linked CODE bytes are

```text
02 12 34 01 02 03 04 05 06 07
01 45 c2 08 09 0a 0b 0c 0d 0e
00 56 78 00 00 00 00 00 00 9a
```

The default SDCC layout puts `c2 45 00` in the second row's pointer. Each row occupies ten bytes in every layout. The compiler emits the selected three-byte union member once, then starts `size` at offset 3. A positional initializer after the union continues with the next field of the enclosing structure. Designators can also select individual fields in a row or skip whole array elements.

Earlier compilers could emit three extra zeros after each handle while reporting the correct `sizeof(Update)`. When checking such a table, verify the assembled extent and linked bytes. The [wrapped initializer fixture](sdcc/support/keil/wrapped.c) checks both, plus initialized XDATA, DATA, and automatic objects across all six memory models.

### Pointers to string literals

Use the string expression directly when a descriptor accepts a pointer to untyped data.

```c
typedef const void *Ref;
const __code Ref names[] = { "GE", "next" + 1, &"last"[2], 0 };
__xdata Ref initial = "ready";
```

The compiler keeps the string in CODE and emits a relocation for its address. For example, if the linker places `"next"` at `0x42ff`, the second entry points to `"ext"` at `0x4300`. The generic pointer is `ff 43 00` with either Keil layout and `00 43 80` by default. The null entry is `00 00 00` in all three layouts. The initialized XDATA variable also receives a pointer to CODE.

The [string pointer fixture](sdcc/support/keil/literals.c) checks the tag, follows each linked address and reads the string at that location. It covers generic and CODE-specific pointers, casts, a union member, and offsets into 8-, 16- and 32-bit strings.

### Arguments on the internal stack

The [stack argument example](sdcc/support/keil/arguments.c) uses SDCC's ordinary register and stack convention. Both pointer parameters receive the same address expression.

```c
volatile __xdata __at(0x42fe) uint8_t field;

void publish(uint8_t kind, uint32_t counter, uint16_t count,
             volatile uint8_t *generic, volatile uint8_t __xdata *specific)
    __reentrant __nonbanked;

void send(void)
{
    publish(0x39, 0x12345678UL, 0x7ac3, &field, &field);
}
```

The caller puts `39` in DPL. It pushes the remaining arguments from right to left, then calls `publish`. Read the table from left to right in order of increasing internal RAM address, starting one byte above the caller's initial SP.

| Mode | `specific` | `generic` | `count` | `counter` |
| --- | --- | --- | --- | --- |
| Default | `fe 42` | `fe 42 00` | `c3 7a` | `78 56 34 12` |
| `--keil-generic-pointers` | `fe 42` | `01 42 fe` | `c3 7a` | `78 56 34 12` |
| `--keil-data` | `42 fe` | `01 42 fe` | `7a c3` | `12 34 56 78` |

At callee entry the return address occupies the top two bytes. Before the prologue, `SP - 2` holds the last byte of `counter`. A hand-written bridge that passes a packed address as a `uint32_t` must follow the `counter` column. For example, a packed XDATA address of `0x000142feUL` requires pushes of `fe 42 01 00` in pointer-only mode and `00 01 42 fe` in full data mode. Select the latter with `__SDCC_KEIL_DATA`. Both modes define `__SDCC_KEIL_GENERIC_POINTERS`.

This example uses a direct call with the internal stack. A [fixed parameter block](#fixed-parameter-blocks) or an explicit [register assignment](#named-register-groups) has its own argument locations.

### Passing addresses to a packed interface

For a function taking a generic pointer, pass `&bytes[0]` directly. Some existing interfaces take a 32-bit integer that contains the C51 selector and address. Under either C51 pointer option, cast the memory-specific pointer directly to `uint32_t` at that boundary.

```c
extern void consume(const volatile uint8_t *);
extern void consume_packed(uint32_t);

void forward(void)
{
    consume(&bytes[0]);
    consume_packed((uint32_t)&bytes[0]);
}

const uint32_t __code offsets[] = { (uint32_t)bytes, (uint32_t)&bytes[1] };
```

For the ordinary SDCC argument convention, the first call receives B = 01h and DPTR = 42feh. The second receives the same three bytes and A = 00h. The first table entry is the integer `0x000142feUL`. In `--keil-data` the assembler emits `.byte #0x00, #0x01, (_bytes >> 8), _bytes`. In `--keil-generic-pointers` that integer occupies `fe 42 01 00`. A generic pointer object occupies `01 42 fe` in both modes.

An explicit `(uint16_t)&bytes[0]` keeps only the address. If an existing helper returns a word known to designate XDATA, `(uint32_t)(volatile uint8_t __xdata *)word` restores the selector. An address of zero in XDATA gives `0x00010000UL`. Pass integer zero for a packed null. Keep the original selector on a pointer whose memory space varies at runtime.

[The conversion tests](sdcc/support/keil/constants.c) cover literals, propagated values, runtime inputs, separate definitions, CODE records and XDATA initializers. A PDATA address uses the low byte of its symbol on the selected page. For a PDATA member at offset c2h the generic bytes are `fe 00 c2`, even when the linked symbol has a nonzero page byte. Returning `&window[1]` from a generic-pointer function with `window` linked at 12c1h loads DPL with c2h, DPH with zero and B with feh. A local read through the same known pointer can use `MOV R0,#(_window + 1)` and `MOVX A,@R0` with the page already selected. CODE addresses carry ffh. These rules apply to object pointers. Preserve the declared width and calling convention of callbacks.

A single cast works for a named object address, array name or element address in a C51 static initializer. See [static XDATA address initializers](#static-xdata-address-initializers) for unsigned address words, explicit upper words and ordinary pointer layouts.

### Symbolic DATA and IDATA addresses

Use `__data` for directly addressed internal RAM and `__idata` for indirectly addressed internal RAM. A typed parameter such as `volatile __idata uint8_t *cell` accepts `&ring[1]` directly. For the ordinary SDCC calling convention the caller passes the byte address in DPL. The callee reads the byte using `MOV A,@R0` or `MOV A,@R1`. A direct address from 80h through ffh selects an SFR, so preserve the indirect type for upper internal RAM. Bytes below 20h also serve as the four register banks. An absolute DATA declaration at 05h always denotes that physical byte, even when another bank is active.

Some interfaces take an address as an unsigned integer. Compile the caller with `--keil-iram-addresses` to use a known placement during arithmetic or keep the object name and a constant offset available for relocation. This defines `__SDCC_KEIL_IRAM_ADDRESSES`. The option works with either pointer layout and either byte order. A separately compiled owner can use the same ABI with the option off.

```c
extern volatile __data __at(0x3e) uint8_t status;
extern volatile __data uint8_t count;
extern volatile __idata uint8_t ring[8];

uint8_t peek(volatile __idata uint8_t *cell);
uint8_t read_at(uint8_t address);
uint16_t inspect(uint8_t kind, uint16_t address);

uint8_t sample(void) { return peek(&ring[1]); }
uint8_t read_last(void) { return read_at((uint8_t)&ring[7]); }

uint16_t advance(void)
{
    ++count;
    return inspect(0x52, (uint8_t)&count);
}

uint32_t first(void) { return (uint32_t)(uint8_t)&status; }
uint32_t last(void)  { return (uint32_t)(uint8_t)&ring[7]; }

const __code uint32_t records[] = {
    (uint32_t)(uint8_t)&ring[3], (uint32_t)(uint16_t)&count
};
```

Compile the [caller](sdcc/support/keil/iram.c) with `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-active-bank --keil-data --keil-iram-addresses`. The two byte arguments and the two 32-bit returns use these instructions.

```asm
_sample:
    mov  dpl,#(_ring + 0x0001)
    ljmp _peek
_read_last:
    mov  dpl,#(_ring + 0x0007)
    ljmp _read_at
_first:
    mov  dptr,#(0x3e&0x00ff)
    clr  a
    mov  b,a
    ret
_last:
    mov  dpl,#(_ring + 0x0007)
    clr  a
    mov  dph,a
    mov  b,a
    ret
```

The placed address in `first` fits a single DPTR load. The address in `last` uses a byte relocation and clears DPH. In `advance`, `INC _count` performs the volatile update. The caller pushes zero and then `#_count` for the second parameter, loads DPL with 52h and calls `inspect`. Taking the address adds no read of the object.

The [owner](sdcc/support/keil/iram_owner.c) places `count` at 48h and `ring` at 91h in one link. The CODE table contains `00 00 00 94 00 00 00 48`. Relinking the same caller with `count` at 55h and `ring` at f8h yields `00 00 00 fb 00 00 00 55`. The same expressions work in XDATA startup initializers. The tests also check that adding one to the widened address of the last element produces 100h in the second link.

If the declaration gives an absolute address, SDCC can evaluate an explicit unsigned byte or word cast before it combines constants. This also works for the address of an array element with a constant index inside the array. Here the field offset and the start of the array share an immediate operand.

```c
struct row {
    uint8_t tag, low, high, extra;
};

static volatile __idata __at(0xb8) struct row rows[2];

static inline uint8_t field(uint8_t row, uint8_t member)
{
    return (uint8_t)((uint8_t)&rows[0] + row * sizeof(struct row) + member);
}

uint8_t high_address(uint8_t row)
{
    return field(row, 2);
}
```

With the same flags, `high_address` takes eleven bytes.

```asm
_high_address:
    mov  a,dpl
    add  a,dpl
    add  a,acc
    add  a,#0xba
    mov  dpl,a
    ret
```

The first two additions multiply the row index by four. The last adds b8h plus two. Row one gives beh. The final cast wraps the integer result at 256. The calculation never indexes the array with a runtime value or reads its contents. The [tests](sdcc/support/keil/iram.c) also use `(uint16_t)&rows[1] + sizeof(struct row)` in a CODE initializer. The result is 00c0h.

Use an explicit unsigned byte or word cast before widening when an interface takes just the address. A direct `(uint32_t)&ring[1]` in executable code retains the pointer selector, 40h in the ordinary SDCC layout and 00h under the C51 pointer options. The relocation applies to DATA and IDATA objects at fixed offsets. Loaded pointers, automatic stack storage, runtime subscripts, signed conversions, PDATA and SFRs keep their usual handling.

### Symbolic CODE object addresses

Use a CODE pointer for an interface that accepts one. A typed call such as `draw(&icons[16])` already carries the 16-bit address. Some interfaces store a packed integer or accept one as an argument. Compile those callers with `--keil-code-addresses` to keep the address of a CODE object available to the linker through unsigned integer casts. The option defines `__SDCC_KEIL_CODE_ADDRESSES` and works independently of `--keil-xdata-addresses`.

An [owner](sdcc/support/keil/code_owner.c) can name a resource supplied by a separate image.

```c
const __code __at(0x31fc) uint8_t icons[32];
```

With no initializer, SDCC emits `_icons = 0x31fc`. This contributes no bytes to the image. The link layout must still preserve the bytes supplied by the resource. If the image already provides the bytes, a declaration such as `const __code __at(0x31fc) uint8_t first_marker;` can name the starting address without claiming an array length. Pass `&first_marker`. Check the image layout for the target before using an address shared with executable code. Put the placement in one translation unit and declare the object without `__at` in the [caller](sdcc/support/keil/code_addresses.c).

```c
extern const __code uint8_t icons[32];
void show_icon(uint32_t source);

uint32_t first_icon(void)
{
    return (uint32_t)&icons[0];
}

void display_second(void)
{
    show_icon((uint32_t)&icons[16]);
}
```

With `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-data --keil-code-addresses`, `first_icon` takes eight bytes.

```asm
mov   dptr,#_icons
mov   b,#0xff
clr   a
ret
```

The call passes DPTR = 320ch, B = ffh and A = 00h. Both `--keil-data` and `--keil-generic-pointers` give a direct wide cast the C51 CODE selector. If the caller uses the ordinary SDCC pointer convention and the receiver requires a C51 selector in an integer, write `0xff0000UL | (uint16_t)&icons[16]`. A cast through `uint16_t` discards any selector before widening.

```c
const __code uint32_t entries[] = {
    0xff0000UL | (uint16_t)&icons[16],
    (uint32_t)(uint16_t)&icons[1]
};
```

The two entries in `--keil-data` order are `00 ff 32 0c` and `00 00 31 fd`. In little-endian order they are `0c 32 ff 00` and `fd 31 00 00`. A constant high word may be added or ORed with an address word when its low 16 bits are zero. A loaded pointer or a variable subscript requires runtime evaluation. A CODE address alone cannot select a bank. Use [bank entry declarations](#code-entries-and-banks) for banked functions.

For a non-reentrant function that takes the packed integer as its second argument, SDCC can fill the four bytes of a non-volatile parameter slot in increasing address order. For example, `queue_icon(page, 0xff0000UL | (uint16_t)&icons[31])` in the large model with `--keil-data` stores `00 ff 32 1b` with three increments of DPTR. With an internal stack, the two address bytes remain independent relocations. If a known literal has two consecutive equal bytes, it can occasionally save a load that a relocatable address needs.

The [tests](sdcc/support/keil/extended.py) link the same caller with the table at 31fch and ffe0h. They check the program image for unwanted resource bytes, inspect CODE initializers and simulate XDATA startup, return values and both argument positions.

#### A packed address between two other arguments

For an interface that takes an unsigned 32-bit address, write the call with the object reference in its natural argument position. The [stack example](sdcc/support/keil/code_addresses.c) uses the same code with two placements of `icons`. Here is its C51 form.

```c
extern __xdata uint8_t slots[3];
extern const __code uint8_t icons[32];

uint8_t select_icon(uint8_t page, uint32_t offset)
{
    assign_icon((uint16_t)&slots[2], (uint32_t)&icons[31]);
    offset = next_offset(offset);
    return draw_icon(page, (uint32_t)&icons[16], offset);
}
```

Add `--keil-xdata-addresses` to the large-model stack command above. With `slots` at 53ffh and `icons` at 31fch, `assign_icon` receives DPTR = 5401h and the stack bytes `00 ff 32 1b`. The last call pushes the adjusted offset first. Here are its two pushes of 32-bit arguments and the register argument load.

```asm
push  ar6
push  ar5
push  ar4
push  ar3
clr   a
push  acc
dec   a
push  acc
mov   a,#((_icons + 0x0010) >> 8)
push  acc
mov   a,#(_icons + 0x0010)
push  acc
mov   dpl,r7
lcall _draw_icon
```

The middle argument occupies `00 ff 32 0c` on the stack. Its address stays symbolic until the push, so the adjusted offset can stay in registers. This version of `select_icon` uses 118 bytes. With only the CODE address option and the same C51 layout, the first call can keep the XDATA word in a register pair or DPTR. The large-model example then uses 120 bytes.

This optimization applies to direct SDCC calls on the internal stack. It accepts a byte in the first argument, a single-use packed constant address and a computed unsigned long whose last use is its push. The two pushes must be adjacent. The relevant address option selects CODE or XDATA. Other argument shapes still use ordinary allocation. The [receiving code](sdcc/support/keil/code_owner.c) records the slot, both addresses, the adjusted offset, the page and the return value independently.

### Symbolic XDATA word addresses

For a function that accepts an XDATA pointer, keep the type and pass the address directly. This already works with ordinary SDCC.

```c
extern volatile __xdata Message queue[2];
void inspect(const volatile __xdata Slot *slot);

void inspect_request(void)
{
    inspect(&queue[1].packet);
}
```

Some existing interfaces take a 16-bit address in an integer parameter. Use `--keil-xdata-addresses` when compiling a caller that needs this form. The [caller](sdcc/support/keil/addresses.c) knows the [record layout](sdcc/support/keil/addresses.h) and leaves placement to the [owner](sdcc/support/keil/address_owner.c).

```c
/* In the owner's translation unit */
volatile __xdata __at(0x42fc) Message queue[2];

/* In the caller's translation unit */
extern volatile __xdata Message queue[2];
void load_slot(uint16_t slot);
void hold_slot(void);

void select_packet(void)
{
    uint16_t slot = (uint16_t)&queue[1].packet;
    load_slot(slot);
    hold_slot();
    load_slot(slot);
}
```

Each message has a status byte and a three-byte packet. The second packet starts five bytes into the array. With `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-xdata-addresses`, the compiler emits the following instructions.

```asm
mov   dptr,#(_queue + 0x0005)
lcall _load_slot
lcall _hold_slot
mov   dptr,#(_queue + 0x0005)
ljmp  _load_slot
```

The linker sets both DPTR operands to `0x4301`. Relinking the same caller with the array at `0xfff8` gives `0xfffd`. No packet byte is read to form the address. The simulator checks both placements, a runtime subscript, unsigned wraparound, repeated volatile pointer accesses and the final read through that pointer.

This option lets the register allocator recreate a known XDATA symbol plus a constant offset at each use after conversion to an unsigned 16-bit word. It requires a temporary with one definition whose own address has not been taken. Stack addresses, runtime pointer loads and conversions through other address spaces retain the usual code generation. The option leaves the calling convention, pointer tags, data order and libraries unchanged. It can be enabled for a single translation unit in any of the three layouts. Recheck code placement when adopting it.

#### Static XDATA address initializers

With `--keil-xdata-addresses`, a CODE table or an XDATA startup initializer can refer to an object defined in another translation unit. The compiler defines `__SDCC_KEIL_XDATA_ADDRESSES` as 1. Use `__SDCC_KEIL_GENERIC_POINTERS` separately to test the pointer layout.

```c
extern volatile __xdata Message queue[2];

const __code uint16_t packet_words[] = {
    (uint16_t)&queue[1].packet, (uint16_t)queue
};
const __code uint32_t packet_table[] = {
    (uint32_t)&queue[1].packet,
    (uint16_t)&queue[1].packet,
    0x010000UL | (uint16_t)&queue[1].packet
};
__xdata uint32_t startup_packets[] = {
    0x010000UL | (uint16_t)&queue[1].packet,
    (uint32_t)(uint16_t)&queue[1].packet.low
};
```

With the owner at `0x42fc`, the first packet word is `0x4301`. The direct 32-bit cast uses the selected pointer layout. The explicit 16-bit cast discards the selector before widening, including when the destination supplies the widening implicitly. The final table entry supplies a fixed upper word for interfaces that always expect a C51 XDATA selector.

| Flags in addition to `--keil-xdata-addresses` | Direct cast | Word cast | Explicit upper word |
| --- | --- | --- | --- |
| None | `01 43 00 00` | `01 43 00 00` | `01 43 01 00` |
| `--keil-generic-pointers` | `01 43 01 00` | `01 43 00 00` | `01 43 01 00` |
| `--keil-data` | `00 01 43 01` | `00 00 43 01` | `00 01 43 01` |

The assembler emits two address relocations per entry. In the ordinary layout the last entry has the following form, with equivalent parentheses on the field offset.

```asm
.byte (_queue + 5), ((_queue + 5) >> 8), #0x01, #0x00
```

Link the [owner](sdcc/support/keil/address_owner.c) into every image that uses the table, including standalone test programs. Moving it to `0xfff8` relocates the packet to `0xfffd` and its low byte field to `0xffff`. The [test](sdcc/support/keil/extended.py) checks CODE bytes and the startup copy in XDATA at both placements.

Use a named XDATA object, an array name, a fixed subscript or a member with a known offset. A 32-bit unsigned expression may combine the unsigned 16-bit address with a constant upper word using `|` or `+` in either order. The constant must have all sixteen low bits clear. Loaded pointers, runtime indices, signed extension, masking the address and carrying into the high word require runtime code.

#### Passing a packed XDATA address as an integer

For a pointer parameter, pass `&queue[1].packet` directly. For an existing **unsigned 32-bit integer** interface, use the cast that describes the value the callee expects. With `--keil-xdata-addresses` the [caller](sdcc/support/keil/addresses.c) can keep the address symbolic through the cast.

```c
void accept_source(uint32_t source);

void send_source(void)
{
    accept_source((uint32_t)&queue[1].packet);
}

uint32_t packet_word(void)
{
    return (uint32_t)(uint16_t)&queue[1].packet;
}
```

With the same large stack-auto flags and `--keil-generic-pointers` or `--keil-data`, the first function takes ten bytes. The ordinary SDCC parameter registers are DPTR for the address, B for the selector and A for the high byte.

```asm
mov   dptr,#(_queue + 0x0005)
mov   b,#0x01
clr   a
ljmp  _accept_source
```

A direct return of the same integer ends with `ret` in place of `ljmp` and takes eight bytes. For `queue` linked at `0x42fc`, the packed value is `0x00014301UL`. Casting through `uint16_t` first deliberately drops the selector, so `packet_word` returns `0x00004301UL`. With the ordinary SDCC pointer layout both casts give `0x00004301UL`. The optimization flag alone leaves the pointer layout unchanged.

The [IDATA store test](sdcc/support/keil/addresses.c) also writes the two forms directly through an internal RAM pointer. In a unit that already uses C51 generic pointers, `p->source = (uint32_t)&queue[1].packet;` supplies the same four bytes as the explicit selector in the [transfer example](#storing-a-packed-address-in-idata). With ordinary SDCC pointers, retain an explicit upper word when the integer format requires it. Only enable a C51 pointer layout on a compatible object and library boundary.

A live value can also cross the call. The [preservation test](sdcc/support/keil/addresses.c) uses the same symbolic argument while the incoming integer is still needed.

```c
uint32_t preserve_source(uint32_t value)
{
    accept_source((uint32_t)&queue[1].packet);
    return value;
}
```

The compiler chooses the direct argument load after register allocation. It can load DPTR, B and A as above and keep the saves and restores required for `value`. The simulator checks both the received address and the full 32-bit return.

#### Passing an address with a constant length

An interface that takes an integer address and a byte count can use the object for both arguments.

```c
void accept_bytes(uint32_t source, uint8_t length);

void send_packet(void)
{
    accept_bytes((uint32_t)&queue[1].packet, sizeof queue[1].packet);
}
```

With the large stack-auto flags above and `--keil-generic-pointers`, the [caller](sdcc/support/keil/addresses.c) first pushes a length of three as a single byte. The linker resolves the address when it sees the [definition of `queue`](sdcc/support/keil/address_owner.c).

```asm
mov   a,#0x03
push  acc
mov   dptr,#(_queue + 0x0005)
mov   b,#0x01
clr   a
lcall _accept_bytes
dec   sp
ret
```

The caller takes 17 bytes. With `queue` at `0x42fc`, the callee receives `0x00014301UL` in A, B and DPTR and finds the length at `SP - 2` on entry. With ordinary SDCC pointers, use `0x010000UL | (uint16_t)&queue[1].packet` for the same integer format. The [`send_block` test](sdcc/support/keil/addresses.c) uses an explicit selector, pushes two constant arguments and preserves a live value across the call.

The short form needs a known XDATA symbol and a single-use unsigned long. An ordinary return or IDATA store must use it immediately. A direct call can also push literals or forward nonvolatile parameters from the incoming stack before loading the address into registers. The compiler keeps the argument pushes in order. The same rules apply to a constant high word over a zero-extended address. Loaded pointers, signed extensions and intervening memory-space conversions retain their existing handling.

#### Passing an address with a measured length

The final push can also take an unsigned byte from R0 through R7. The [example](sdcc/support/keil/addresses.c) reads the length before acknowledging it. The acknowledgment changes the source byte. The call must use the original measurement.

```c
extern volatile __xdata uint8_t available;

void send_measured(void)
{
    uint8_t length = available;
    acknowledge_length();
    accept_bytes((uint32_t)&queue[1].packet, length);
}
```

With `--model-large --stack-auto --fomit-frame-pointer --opt-code-size --keil-active-bank --keil-generic-pointers --keil-xdata-addresses`, SDCC emits the following instructions.

```asm
mov   dptr,#_available
movx  a,@dptr
mov   r7,a
xch   a,r7
push  acc
xch   a,r7
lcall _acknowledge_length
mov   dptr,#(_queue + 0x0005)
mov   b,#0x01
clr   a
lcall _accept_bytes
dec   sp
ret
```

The 25-byte caller reads `available` once. The push preserves the byte across `acknowledge_length` and supplies the second argument. The first argument goes directly into DPTR, B and A. With `--no-peep`, the saved byte is restored and pushed again before the same address load. Both paths also support `0x010000UL | (uint16_t)&queue[1].packet` when the interface requires an explicit high word.

SDCC checks the register assignment after allocation. The byte must be a temporary with one definition in one bank register. Its last use must be the final push before an ordinary direct call. The temporary may hold a value already read from volatile storage. The new case leaves external stacks, indirect calls, special register conventions and spilled lengths on their existing paths. The [simulator tests](sdcc/support/keil/extended.py) check both argument values at two link addresses. They observe a length of `0x97` before acknowledgment and `0xe2` on the next read.

#### Passing a packed address on the internal stack

The same `--keil-xdata-addresses` option works when a direct call takes a packed address in a later argument. The [event caller](sdcc/support/keil/addresses.c) passes a byte in DPL and a four-byte integer on the stack.

```c
void accept_event(uint8_t kind, uint32_t source);

void send_event(void)
{
    accept_event(2, (uint32_t)&queue[1].packet);
}
```

With the large stack-auto flags above and `--keil-generic-pointers`, the compiler pushes the two relocated address bytes, the selector and the high zero directly through A.

```asm
mov   a,#(_queue + 0x0005)
push  acc
mov   a,#((_queue + 0x0005) >> 8)
push  acc
mov   a,#0x01
push  acc
clr   a
push  acc
mov   dpl,#0x02
lcall _accept_event
mov   a,sp
add   a,#0xfc
mov   sp,a
ret
```

For the same `queue` at `0x42fc`, both C51 layouts pass `0x00014301UL`. The parameter is an integer, so its push order follows the integer layout.

| Flags added to the large stack-auto build | Bytes pushed in order | Caller bytes |
| --- | --- | ---: |
| `--keil-generic-pointers` | `01 43 01 00` | 28 |
| `--keil-data` | `00 01 43 01` | 27 |

The [record caller](sdcc/support/keil/addresses.c) uses an explicit upper word and a third argument. With ordinary SDCC pointers, the explicit upper word is still required for this format. Both bytes of the address remain relocatable.

The first argument can also be a packed address when the caller forwards another parameter from its own stack frame.

```c
uint8_t copy_packet(uint8_t status, uint32_t source)
{
    accept_copy((uint32_t)&queue[1].packet, source, sizeof queue[1].packet);
    return status;
}
```

Here SDCC saves `status`, pushes the two-byte count and the four bytes of `source`, then loads the destination in DPTR, B and A. The [two-unit tests](sdcc/support/keil/address_owner.c) check the values and the returned status. The compiler recognizes an optional fixed first address followed by consecutive internal stack pushes and an ordinary direct call with its first argument in registers. It stops at a volatile read, a register-sourced variable argument or other intervening code. External stack pushes, indirect calls and `__keil` register calls keep their usual handling.

#### Passing two symbolic XDATA arguments

A call can pass one fixed XDATA address in DPTR and another as part of a packed integer on the internal stack. Keep the two [object definitions](sdcc/support/keil/address_owner.c) separate from the [caller](sdcc/support/keil/addresses.c).

```c
extern volatile __xdata uint16_t addresses[8];
extern volatile __xdata Message queue[2];
void accept_slot(uint16_t slot, uint32_t source);

void send_slot(void)
{
    accept_slot((uint16_t)&addresses[3], (uint32_t)&queue[1].packet);
}
```

With `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-xdata-addresses --keil-generic-pointers`, the compiler emits this 28-byte function.

```asm
mov   a,#(_queue + 0x0005)
push  acc
mov   a,#((_queue + 0x0005) >> 8)
push  acc
mov   a,#0x01
push  acc
clr   a
push  acc
mov   dptr,#(_addresses + 0x0006)
lcall _accept_slot
mov   a,sp
add   a,#0xfc
mov   sp,a
ret
```

For `addresses` at `0x5100` and `queue` at `0x42fc`, DPTR receives `0x5106` and the stack receives `01 43 01 00`. With `--keil-data` the order is `00 01 43 01` and the caller takes 27 bytes. Adding `--keil-active-bank` preserves those sizes because the pushes use only ACC.

When the interface takes an XDATA pointer, pass `&queue[1].packet.low` directly. The [second example](sdcc/support/keil/addresses.c) also keeps the packed source explicit for an integer interface that requires a fixed upper word.

```c
void accept_field(volatile __xdata uint8_t *field, uint32_t source);

uint32_t send_field(uint32_t value)
{
    accept_field(&queue[1].packet.low, 0x010000UL | (uint16_t)&addresses[5]);
    return value;
}
```

Here DPTR receives `0x4303`, the packed argument is `0x0001510aUL` and the caller preserves `value` across the call. The compiler follows a single-use address of a named object through constant offsets and an optional unsigned word cast. A runtime index or a pointer read from memory still requires evaluation.

#### Passing a typed slot to a void XDATA parameter

An interface that accepts any XDATA object can declare its destination as `volatile void __xdata *`. The [caller](sdcc/support/keil/addresses.c) can pass the address of a typed object directly.

```c
void accept_descriptor(volatile void __xdata *slot, uint32_t source);

void send_descriptor(void)
{
    accept_descriptor(&addresses[0], (uint32_t)&queue[1].packet);
}
```

With `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-active-bank --keil-data --keil-xdata-addresses`, the caller takes 27 bytes.

```asm
clr   a
push  acc
inc   a
push  acc
mov   a,#((_queue + 0x0005) >> 8)
push  acc
mov   a,#(_queue + 0x0005)
push  acc
mov   dptr,#_addresses
lcall _accept_descriptor
mov   a,sp
add   a,#0xfc
mov   sp,a
ret
```

At the placements above, the four pushes carry `00 01 43 01` and DPTR receives `0x5100`. With `--keil-generic-pointers` in place of `--keil-data`, the pushes carry `01 43 01 00` and the caller takes 28 bytes. The [second call](sdcc/support/keil/addresses.c) uses `&addresses[3]` and a source with an explicit high word. The [tests](sdcc/support/keil/extended.py) link both calls with the queue at two different addresses and check the arguments at the receiver.

The conversion from a typed XDATA pointer to a void XDATA pointer preserves the address. SDCC can still push the other argument directly when the destination is a single-use constant address. A conversion to a different address space, a pointer fetched from memory or an index computed at runtime falls outside this case.

#### Keeping an XDATA address across a call

A [caller](sdcc/support/keil/addresses.c) can name the packet before another function chooses its destination. The [owner](sdcc/support/keil/address_owner.c) supplies the placement, `reserve_slot` and `publish_slot`.

```c
extern volatile __xdata Message queue[2];
uint16_t reserve_slot(void);
void publish_slot(uint16_t slot, uint32_t source);

void send_reserved(void)
{
    uint32_t source = (uint32_t)&queue[1].packet;
    uint16_t slot = reserve_slot();
    publish_slot(slot, source);
}
```

With `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-xdata-addresses --keil-generic-pointers --keil-active-bank` this function takes 28 bytes. The slot stays in DPTR while the compiler pushes the packet address through A.

```asm
lcall _reserve_slot
mov   a,#(_queue + 0x0005)
push  acc
mov   a,#((_queue + 0x0005) >> 8)
push  acc
mov   a,#0x01
push  acc
clr   a
push  acc
lcall _publish_slot
mov   a,sp
add   a,#0xfc
mov   sp,a
ret
```

With `queue` at `0x42fc`, the pushes carry `01 43 01 00`. Substituting `--keil-data` for `--keil-generic-pointers` gives `00 01 43 01` and a 27-byte function. Moving the owner to `0xfff8` changes the address word to `0xfffd` without recompiling the caller.

SDCC chooses the registers first, then omits the constant address from the registers saved across `reserve_slot`. This applies to a single use on the internal stack of a direct call within the same basic block. Calls, volatile accesses and other arguments retain their order. Indirect calls, inline assembly and calls using the Keil register convention between the definition and push prevent this optimization.

The same forwarding works in the small model and with nested calls. The second [caller](sdcc/support/keil/addresses.c) supplies its own upper word.

```c
void send_flagged(void)
{
    publish_slot(reserve_slot(), 0x81230000UL | (uint16_t)&queue[1].packet.low);
}
```

With `-mmcs51 --model-small --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-xdata-addresses --keil-generic-pointers`, the two calls are separated by four immediate loads and pushes through A.

```asm
lcall _reserve_slot
mov   a,#(_queue + 0x0007)
push  acc
mov   a,#((_queue + 0x0007) >> 8)
push  acc
mov   a,#0x23
push  acc
mov   a,#0x81
push  acc
lcall _publish_slot
```

At base `0x42fc` the source bytes are `03 43 23 81`. The complete function uses 29 bytes including stack cleanup and return. Forwarding the word this way requires a single intervening packed argument. A named unsigned word may introduce one copy. Both the call result and the copy must have only one use. If another operation needs the word or the return value occupies A, the compiler keeps the usual register allocation.

#### Passing a placed XDATA address on the stack

When a symbol has a fixed hardware or firmware address, put its placement in a [shared declaration](sdcc/support/keil/placed.h). Include the header in the [owner](sdcc/support/keil/placed_owner.c) as well as the [caller](sdcc/support/keil/placed.c).

```c
/* placed.h */
typedef struct { uint8_t key, flag; } Entry;
#define ENTRY_ADDRESS 0x5556
#define SETTING_ADDRESS 0x5680
extern volatile __xdata __at(ENTRY_ADDRESS) Entry placed;
extern volatile __xdata __at(SETTING_ADDRESS) uint8_t setting;
void submit(uint8_t index, volatile __xdata Entry *entry);

/* placed_owner.c */
volatile __xdata __at(ENTRY_ADDRESS) Entry placed;
volatile __xdata __at(SETTING_ADDRESS) uint8_t setting;

/* placed.c */
void submit_placed(void)
{
    submit(0, &placed);
}
```

With the large stack-auto flags above, `--keil-xdata-addresses` and peephole optimization enabled, the second argument goes on the internal stack. Its low byte is `0x56` and its high byte is `0x55`. The compiler can derive the second byte in one instruction.

```asm
mov   a,#_placed
push  acc
dec   a
push  acc
mov   dpl,#0x00
lcall _submit
dec   sp
dec   sp
ret
```

With `--keil-data`, the high byte goes first. The compiler emits `mov a,#(_placed >> 8)` and uses `inc a` between the pushes. Equal bytes share the first load. Increment and decrement wrap at eight bits. Other byte pairs keep separate loads. Taking the address performs no XDATA read.

The caller still imports `_placed`. **The short sequence relocates only the first byte.** Every declaration and the definition must agree on the address. Recompile each caller when the address changes. Including the declaration in the owner lets SDCC diagnose a missing or conflicting placement there. For a symbol that can move at link time, use `extern volatile __xdata Entry movable;` in the caller and put `__at(...)` only on the definition. The test relinks that same caller at two different object addresses and checks both bytes.

#### Reading a placed XDATA byte

In the same [caller](sdcc/support/keil/placed.c), one branch of `sample_setting` selects the volatile byte for a common call.

```c
else if (mode == 19)
    value = setting;
```

The load writes its result directly into the register that carries `value` to the call.

```asm
mov   dptr,#_setting
movx  a,@dptr
mov   r6,a
sjmp  00109$
```

This removes a single-use register copy. The read still occurs exactly once on the selected path. Spills, address-taken temporaries and volatile destinations retain their separate operations. Both placement optimizations require an explicit `extern __xdata __at(...)` declaration and are disabled by `--no-peep`.

#### Returning two addresses in a 32-bit value

Some interfaces return a storage address in the high word and an XDATA address in the low word. With the same option and ordinary SDCC return convention, the [packet example](sdcc/support/keil/addresses.c) keeps both addresses visible in C.

```c
uint32_t packet_address(void)
{
    return ((uint32_t)0x126a << 16) + (uint16_t)&queue[1].packet;
}
```

The unsigned cast keeps only the two address bytes. The storage address is independent of the memory-space selector. Since the two words have no bits in common, either `+` or `|` can put them together. For the large stack-auto build above, SDCC emits nine bytes.

```asm
mov   dptr,#(_queue + 0x0005)
mov   b,#0x6a
mov   a,#0x12
ret
```

The linker applies one 16-bit relocation. Placing `queue` at `0x42fc` gives `90 43 01 75 f0 6a 74 12 22` and returns `0x126a4301`. Moving it to `0xfff8` changes only DPTR and returns `0x126afffd`.

The short sequence requires a direct unsigned 32-bit return, a known XDATA address widened from an unsigned 16-bit word and a constant with its low 16 bits clear. Each intermediate 32-bit value must have a single use. A nonzero low part can carry into the high word. For example, the [link and simulator checks](sdcc/support/keil/extended.py) add `0x12340001UL` to the address of the last byte at `0xffff` and require `0x12350000`. Signed extension, runtime addresses and `__keil` register returns keep their usual lowering.

#### Storing a packed address in IDATA

A caller can build a transfer record on its internal stack. The [record](sdcc/support/keil/addresses.h) has a four-byte source, a two-byte destination and a two-byte XDATA cursor. The [preparation routine](sdcc/support/keil/addresses.c) uses the same `--keil-xdata-addresses` option and the same external `queue` as the examples above.

```c
typedef struct {
    uint32_t source;
    uint16_t destination;
    volatile __xdata uint8_t *cursor;
} Transfer;

void prepare_transfer(Transfer __idata *p)
{
    p->source = 0x00010000UL | (uint16_t)&queue[1].packet;
    p->destination = 0x1260;
    p->cursor = &queue[0].status;
}
```

Here the integer interface expects the XDATA selector in bits 16 through 23. The explicit constant supplies that selector even in an ordinary SDCC translation unit. A C51 generic pointer parameter takes `&queue[1].packet` directly with the pointer modes described above.

In the large stack-auto build, the first field goes straight to internal RAM through R1. The linker fills the two address bytes. The selector and the unused top byte are immediate constants.

```asm
mov  r1,dpl
mov  @r1,#(_queue + 0x0005)
inc  r1
mov  @r1,#((_queue + 0x0005) >> 8)
inc  r1
mov  @r1,#0x01
inc  r1
mov  @r1,#0x00
```

The cursor at offset six also uses two immediate stores. Computing `&queue[0].status` emits no instructions, so the destination computed in A can pass directly to the indirect register. With `queue` at `0x42fc`, the complete record holds `01 43 01 00 60 12 fc 42` in ordinary and pointer-only layouts. With `--keil-data` it holds `00 01 43 01 12 60 42 fc`. Changing the placement updates both addresses without reading from the array.

#### Combining a runtime high word with a linked address

```c
uint32_t select_transfer(uint16_t destination)
{
    return ((uint32_t)destination << 16) | (uint16_t)&queue[1].packet.low;
}
```

For this [example](sdcc/support/keil/addresses.c) the shift leaves the bottom two registers zero. The compiler can use the address bytes as immediate operands and keep the high word in registers. The large stack-auto build finishes the expression as follows.

```asm
orl  ar6,#(_queue + 0x0007)
orl  ar7,#((_queue + 0x0007) >> 8)
mov  dpl,r6
mov  dph,r7
mov  b,r5
mov  a,r4
ret
```

With `destination = 0x81fe`, the [simulator checks](sdcc/support/keil/extended.py) return `0x81fe4303` at base `0x42fc` and `0x81feffff` at base `0xfff8`. The register allocation can vary with the surrounding code. Each byte of the high word survives the operation.

Both examples accept `+` or `|` when the compiler can prove the two unsigned words occupy disjoint bits. The fast paths require single-use temporaries and a known XDATA symbol, optionally with a constant field offset. The IDATA store requires a constant upper word and an immediate four-byte store. The runtime case requires an unsigned 32-bit shift left by 16. A low part that can carry, a signed extension, a loaded pointer or a volatile intermediate uses the ordinary operations.

#### Adding a runtime offset to an XDATA address

Use ordinary pointer arithmetic when the result is a pointer. A caller that also needs the carry out of the address can widen the addition. With `--keil-xdata-addresses`, the [following function](sdcc/support/keil/addresses.c) keeps the member address as a linker operand.

```c
uint32_t packet_offset(uint16_t offset)
{
    uint32_t sum = (uint32_t)offset + (uint16_t)&queue[1].packet.low;
    return sum;
}
```

Casting the pointer to `uint16_t` selects just its address. Casting the offset to `uint32_t` **before** addition preserves carry past `0xffff`. A direct cast from the pointer to `uint32_t` would also include the memory selector in the Keil pointer modes.

In the large stack-auto build, R6 and R7 hold the incoming offset and R5 and R4 start at zero. The addition and return compile to the following instructions.

```asm
mov  a,#(_queue + 0x0007)
add  a,r6
mov  r6,a
mov  a,#((_queue + 0x0007) >> 8)
addc a,r7
mov  r7,a
clr  a
addc a,r5
mov  r5,a
clr  a
addc a,r4
mov  dpl,r6
mov  dph,r7
mov  b,r5
ret
```

The linker supplies both address bytes. The final two `addc` instructions propagate carry through the high word. The same optimization works with the operands reversed and with a named `const uint16_t` base. It requires a fixed XDATA symbol, optionally with a constant displacement, and single-use unsigned temporaries. An adjacent copy into a local stack slot can receive the sum directly.

The [cursor example](sdcc/support/keil/addresses.c) keeps the caller's tag and reports overflow separately.

```c
uint8_t advance_packet(uint8_t tag, uint16_t offset, volatile CursorResult *out)
{
    uint32_t sum = (uint32_t)offset + (uint16_t)&queue[1].packet.low;
    out->pointer = ((uint32_t)tag << 16) | (uint16_t)sum;
    out->carry = (uint8_t)(sum >> 16);
    return (uint8_t)(sum >> 8);
}
```

With `tag = 0x82` and `offset = 0x1234`, the [simulator tests](sdcc/support/keil/extended.py) relink the same caller twice.

| `queue` | Member | Full sum | `out->pointer` | `out->carry` | Return |
| --- | --- | --- | --- | --- | --- |
| `0x42fc` | `0x4303` | `0x00005537` | `0x825537` | 0 | `0x55` |
| `0xfff8` | `0xffff` | `0x00011233` | `0x821233` | 1 | `0x12` |

#### Signed loop indices for packed addresses

Use a signed loop variable when the stopping test is signed. In this [row blending example](sdcc/support/keil/signed_index.c), each plane supplies a page number and a 16-bit address. Adding `x` to the low word wraps at 65536. It leaves the page number alone.

```c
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
```

Compile with `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size --keil-data --keil-active-bank --keil-xdata-addresses`. The [test owner](sdcc/support/keil/index_owner.c) declares the limit in volatile XDATA. SDCC reads both bytes on each iteration and compares signed values by flipping the high sign bits before subtraction. The first address addition uses the same two bytes of `x` from the stack. R7:R6 holds the low word of `base`.

```asm
mov   r0,sp
dec   r0
dec   r0
mov   a,@r0
add   a,r6
mov   r6,a
inc   r0
mov   a,@r0
addc  a,r7
mov   r7,a
```

For example, `x = -2` and `base = 0x120001UL` pass page `0x12` and address `0xffff` to `sample`. The frame reserves four bytes with `add a,#0x04`. This version of `blend` takes 240 code bytes. The previous allocator reserved 15 bytes and emitted 371 code bytes with those flags.

The allocator can drop a shared conversion to `uint16_t` when a private signed stack index stays live across the additions. It checks that every use of the copy is an unsigned word addition in the same loop block, the index stays unchanged through the last use, and a packed temporary would compete for registers across calls. A volatile index, a use in an unsigned comparison or a sum that needs its high word keeps the normal conversion. The [simulator checks](sdcc/support/keil/extended.py) include empty rows, both signed endpoints, wrapping addresses and a limit that changes during a call.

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

### Observable access order

```c
volatile __xdata __at(0x4800) uint32_t total;
volatile __xdata uint8_t *volatile __xdata __at(0x4806) specific;

void advance(void)
{
    total = 0x89abcdefUL;
    total += 0x0102;
    specific = &bytes[1];
}
```

In `--keil-data`, the simulator observes the following XDATA transactions. The addition samples the whole value before doing the arithmetic. Carry propagates from low to high in registers. The completed value is then written in increasing address order.

| Operation | Address order | Bytes |
| --- | --- | --- |
| Initialize | 4800 through 4803 | 89 ab cd ef |
| Read for the addition | 4800 through 4803 | 89 ab cd ef |
| Store the sum | 4800 through 4803 | 89 ab ce f1 |
| Assign the specific pointer | 4806 and 4807 | 42 ff |

This policy applies to compiler-generated multi-byte volatile scalar samples and assignments in the selected high-first layout. Generic pointers follow that layout in both modes. The pointer-only option keeps ordinary SDCC behavior for other scalar types. Bitfields, peripheral SFRs, library calls and the optional slot post-update below have separate access rules. A multi-byte access can still be interrupted.

### Reading members of volatile objects

Use `--keil-volatile-members` on the MCS-51 translation unit that reads the member. The flag defines `__SDCC_KEIL_VOLATILE_MEMBERS=1` and works independently of pointer encoding, byte order and the calling convention. It changes which memory accesses are emitted. It leaves the object layout and ABI alone.

```c
#include <stdint.h>

struct header { uint8_t prefix[7], flags; };
struct timer { uint8_t action, handle; };
static volatile __data __at(0x3f) struct header received;
static volatile __xdata __at(0x3ecd) struct timer pending;

void sample(void)
{
    uint8_t byte = received.flags;
    (void)byte;
    (void)pending.handle;
}
```

With `-mmcs51 --model-large --stack-auto --opt-code-size --keil-volatile-members` the two statements that sample memory generate these instructions. The local byte needs no storage.

```asm
_sample:
    mov  a,(_received + 0x0007)   ; e5 46
    mov  dptr,#(_pending + 0x0001) ; 90 3e ce
    movx a,@dptr                  ; e0
    ret                           ; 22
```

The first read samples DATA 46h. The second samples XDATA 3eceh. Both results can be discarded. Without this option, the reference-compatible build of this example emits just `ret`. Enabling the option can grow code or restore reads of a device register, so check the access trace as well as the final values.

For `object.member` and `p->member`, a volatile struct or union qualifies the selected member. This applies through nested aggregates and array elements. With `volatile struct header *p`, each evaluation of `p->flags` samples the byte. With `struct header *volatile p`, volatility belongs to the pointer. Similarly, an array of pointers inside a volatile struct has volatile pointer slots. The pointed-to bytes keep their declared qualifiers. Computing `&received.flags` alone never samples the byte.

SDCC already treats fixed-address objects and overlapping union fields as volatile internally. This option can therefore also change code for an `__at` object or a nested union field without an explicit qualifier. For a pointer in a union, the compiler applies its aliasing precaution to the pointer slot itself. Reading through that slot with a discarded result still samples a volatile target.

The [member tests](sdcc/support/keil/members.c) check read and write breakpoints in DATA, IDATA and XDATA, including repeated evaluations, a discarded pointer, an explicit qualifying cast and a compound assignment. Narrowing a volatile word to a byte still samples both bytes in address order. Volatile access does not make the word atomic.

### Returning a volatile DATA field

```c
typedef union {
    uint16_t word;
    struct { uint8_t high, low; } bytes;
} Sample;

static volatile __data __at(0x68) Sample sample;

uint16_t read_word(void)        { return sample.word; }
uint16_t read_c51(void) __keil  { return sample.word; }
```

With `--keil-data` both functions read 68h once, then 69h once. The function declaration selects the result registers. The same sequences work with `--no-peep`.

```asm
_read_word:
    mov dph,0x68    ; 85 68 83
    mov dpl,0x69    ; 85 69 82
    ret             ; 22
_read_c51:
    mov r6,0x68     ; ae 68
    mov r7,0x69     ; af 69
    ret             ; 22
```

The compiler keeps a complete sample for arithmetic, comparisons and casts, even when the qualifier comes from the enclosing object. For example, `(uint8_t)sample.word` observes both bytes while `sample.bytes.low` names just one. A second evaluation of `sample.word` takes a new sample. This applies to constant array indices and structure offsets too. A generic pointer field is sampled as tag, high byte, low byte in either C51 data mode.

For a direct byte update with the accumulator as the mask, the optimized form can preserve A.

```c
static volatile __sfr __at(0xe0) mask;
void combine(void) { sample.bytes.low |= mask; }
```

With `--keil-data` this emits `orl 0x69,a` and `ret` (`42 69 22`). The corresponding AND and XOR use `anl direct,a` and `xrl direct,a`. The read and store must name the identical DATA byte and the assignment result must be unused. A different destination, a live expression result or `--no-peep` keeps the general sequence. The [field tests](sdcc/support/keil/fields.c) check both return conventions, the active register bank, narrowing, repeated evaluation, carry across a byte, and accumulator masks.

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
| Four-byte scalar, high first | R4 through R7 | R4 through R7 after a generic pointer | Unsupported | R4 through R7 |
| Generic pointer, tag first | R3, R2, R1 | R3, R2, R1 | R3, R2, R1 | R3, R2, R1 |
| `__bit` | Unsupported | Unsupported | Unsupported | Carry |

Register slots must be disjoint. With plain `__keil`, error 272 rejects overlapping registers, memory arguments, variadic functions, SDCC `__banked` calls and other unsupported signatures. Treat ACC, B, DPTR, arithmetic flags and the active bank as caller-save. The compiler uses register-relative moves and can save live registers on the internal stack. Inactive banks must remain untouched. Inline assembly, other compilers' libraries, unmarked functions and special interrupts need their own bank checks. Cross-unit calls still require matching prototypes. The linker checks data modes and the extended interfaces below. Ordinary prototypes still require a shared header.

### Returning a byte in the active bank

For a byte result in the default C51 register, plain `__keil` is enough. Put the prototype in a shared header and include it in both translation units.

```c
/* modes.h */
#include <stdint.h>
uint8_t mode_count(void) __keil;

/* modes.c */
#include "modes.h"
uint8_t mode_count(void) __keil { return 3; }

/* slots.c */
#include "modes.h"
uint8_t slot_count(void) __keil { return mode_count() + 1; }
```

In both C51 layouts the large-model build with `--stack-auto --fomit-frame-pointer --opt-code-size --function-sections` fits `mode_count` in three bytes.

```asm
mov r7,#0x03    ; 7f 03
ret             ; 22
```

PSW selects which R7 receives the byte. In banks 0 through 3 the addresses are 07h, 0fh, 17h and 1fh. This literal return preserves DPTR. The caller reads the active R7 after the call and returns 4. Without `__keil`, the ordinary SDCC byte return uses DPL.

Writing `__keil __keil_regs(R7)` on both sides produces the same instructions and adds an explicit register map to the object interface. If only one side uses the map, the linker reports `Missing C51 interface for _mode_count`. Keep the declarations consistent and rebuild both objects. The [register tests](sdcc/support/keil/extended.py) link both matching pairs, reject both mixed pairs and exercise the leaf and caller in all four banks.

### Fixed parameter blocks

Use `--keil-data` and put the block declaration in a shared header. The short form selects XDATA and one register argument. The full form `__keil_params(__xdata, 0x52fb, 1)` is equivalent. It also accepts `__data` or `__idata` and a register prefix length from zero to three. The normal C51 register restrictions apply within the prefix. Every argument has a slot, including the ones that arrive in registers. Offsets are the sum of preceding argument sizes, with no padding.

```c
typedef void (*callback)(uint8_t) __keil;
__bit send(uint8_t *request, uint8_t *payload, uint16_t length, callback done)
    __keil __keil_params(0x52fb);

__xdata __at(0x4732) uint8_t request;
__xdata __at(0x41ab) uint8_t payload;
extern void completed(uint8_t status) __keil;

__bit submit(void)
{
    return send(&request, &payload, 0x24d5, completed);
}
```

| Location | Bytes in increasing address order | Written by |
| --- | --- | --- |
| 52fbh | 01 47 32 | Callee from R3, R2, R1 |
| 52feh | 01 41 ab | Caller |
| 5301h | 24 d5 | Caller |
| 5303h | High and low bytes of `completed` | Caller |

The caller finishes the stores before `LCALL _send`. The callee starts with `MOV DPTR,#0x52fb`, `MOV A,R3`, `MOVX @DPTR,A` and advances DPTR for R2 and R1. The result is in carry. The same declaration works on a function pointer. `--stack-auto` still places locals on the stack. The argument block has a single instance, so concurrent calls, interrupts and recursion must never reuse it while live. Internal blocks must start at 20h or above, beyond all four register banks.

To reserve trailing callee scratch, supply the total block size in bytes. For example, `__bit push(void *, void *) __keil __keil_params(__xdata, 0x5540, 1, 10);` reserves ten bytes. The callee saves the first pointer at offsets 0 to 2 and the caller writes the second at 3 to 5. Neither step writes offsets 6 to 9. All declarations must agree on the size, which must contain the packed arguments.

An optional final keyword specifies what the callee does with the register prefix. It follows the register count or the explicit block size. The caller still places each remaining argument at its declared offset.

```c
typedef void (*callback)(uint8_t) __keil;
void schedule(uint8_t *, uint32_t, callback, uint8_t *)
    __keil __keil_params(__xdata, 0x57fc, 2);
uint8_t reverse(uint8_t *, callback, uint8_t, uint8_t)
    __keil __keil_params(__xdata, 0x5900, 2, __keil_reverse);
uint16_t nohome(uint16_t, uint8_t *, uint16_t, callback)
    __keil __keil_params(__xdata, 0x5940, 2, __keil_nohome);
```

* `schedule(&request, 0x9a876543UL, completed, &payload)` passes the pointer in R3:R2:R1 and ticks in R4 through R7. The callee stores all seven bytes from 57fch through 5802h. The caller has already written the callback at offset 7 and the pointer at offset 9.
* `__keil_reverse` stores the last register argument first. Here the callee writes R4 and R5 at offsets 3 and 4, resets DPTR to 5900h, then writes R3, R2 and R1 at offsets 0 through 2. Each individual field stays high first.
* `__keil_nohome` leaves the reserved prefix untouched. The callee receives the first word and pointer as ordinary register values. The caller writes only the length at offset 5 and callback at offset 7.

The [dispatch test](sdcc/support/keil/trailing.c) passes a final byte in memory after two register bytes and a generic pointer. Its shared declaration is

```c
typedef const volatile void *source;
extern void route(uint8_t kind, uint8_t channel, source data, uint8_t size)
    __keil __keil_params(__xdata, 0x5cfa, 3, 14) __keil_entry(0x2650);
```

In `route(kind, channel, data, size)`, `kind` and `channel` occupy R7 and R5. The pointer takes R3:R2:R1, leaving R6 free for a previously sampled `size`. With `--keil-data --keil-helpers --opt-code-size`, the optimized long branch ends with

```asm
    mov   dptr,#(_next + 3)
    lcall __keil_gptrload
    mov   dptr,#0x5cff
    mov   a,r6
    movx  @dptr,a
    ljmp  _route
```

In the short branch, `route(0, channel, 0, next.size)` clears R3:R2:R1 before rereading the volatile length, stores the byte, then clears ACC and R7. The simulator changes both fields between reads and checks that each branch uses the intended value. The direct sequence needs an addressable XDATA source, a final one-byte slot and no other values live across the call. R6 in this example is temporary. Only the declared prefix and outgoing memory arguments belong to the interface.

The assembler keeps versioned `;!C51` records after the XH3 symbol table. The linker reserves the block and compares the address, space, register prefix and argument layout across C modules. A missing or conflicting declaration fails the link. A stock linker reports an undefined `__sdcc_c51_v1`. Assembly imports need separate checks. These records describe the binary interface and do not replace C type checking.

For a callback supplied at runtime, put the layout on the pointer type. The compiler reserves the full block at an indirect call even if no function in the link names the target.

```c
typedef uint8_t (*dispatch)(uint8_t, uint8_t)
    __keil __keil_params(__xdata, 0x4000, 1, 10);
dispatch volatile __xdata __at(0x4567) active;
uint8_t invoke(void) { return active(7, 9); }
```

The caller writes 9 to 4001h, loads the CODE address from 4567h and 4568h, and passes 7 in R7. The linker cannot check the signature of an externally supplied target. Its code must honor the declared layout.

The [indirect call test](sdcc/support/keil/extended.py) supplies the callback in the simulator. It checks that the callback and a live array never share a byte. These are the addresses in the large model with and without overlays.

| Storage | Start option | Parameter declaration | First array byte |
| --- | --- | --- | --- |
| XDATA | `--xram-loc 0x4000` | `__keil_params(0x4000)` for two byte arguments | 4002h |
| XDATA | `--xram-loc 0x4000` | `__keil_params(__xdata, 0x4000, 1, 10)` | 400ah |
| DATA | `--data-loc 0x30` | `__keil_params(__data, 0x30, 1, 10)` | 3ah |
| IDATA | `--idata-loc 0x80` | `__keil_params(__idata, 0x80, 1, 10)` | 8ah |

When the address is known at compile time, prefer a named [CODE entry](#code-entries-and-banks). If an existing typed function pointer folds to a constant, SDCC can emit a direct `LCALL`. It still uses the function type's block and result registers. The test checks both R7 and ACC results.

### Sampling a volatile parameter block

An external caller may supply a separate value in an unused register. The [poll example](sdcc/support/keil/sampled.c) samples a token in active R4 before other expressions can reuse that register. It also reads fixed DATA address 06h when the selected register bank is nonzero.

```c
static volatile __sfr __at(0xd0) psw;
static volatile __data __at(0x06) uint8_t fixed_high;
extern void proceed(uint8_t token) __keil __keil_regs(VOID, R4) __keil_entry(0x2680);
void poll(volatile uint16_t address, volatile uint8_t available, uint8_t *context)
    __keil __keil_params(__xdata, 0x55fe, 3);
```

The callee writes R6, R7, R5, R3, R2 and R1 to 55feh through 5603h, in that order. An ordinary C call supplies these six bytes. The separate token depends on the external caller. The declaration alone gives no guarantee that arbitrary expressions will leave R4 untouched.

Inside `poll`, the expression `*(volatile uint8_t __idata *)(uint8_t)(bank + 4)` uses `bank = psw & 0x18`. The optimized large-model build reads the token with `MOV A,@R1` and saves it in R6. It reads the staged address high byte first. Bank zero uses that sampled high byte. Other banks select `MOV R3,06h` for the high byte and retain the sampled low byte. Each evaluation of `available` reads 5600h. The first can return early. The second follows a volatile payload read. On success the optimized code ends with `MOV A,R6`, `MOV R4,A`, `LJMP _proceed`.

The simulator changes the address after the sixth store and changes the length after the payload read. It checks both outcomes in all four PSW banks with peephole optimization enabled and disabled.

### Named register groups

Use `__keil_regs(result, first, second, third)` when a helper has its own register convention. Omit groups for arguments that are absent. The layout applies to declarations, definitions and function pointer types. For example, the same C call can reach a library routine or a bound CODE entry.

```c
#include <mcs51/keil.h>
typedef const volatile uint8_t *reader_ptr;
extern uint8_t fixed(reader_ptr, uint16_t)
    __keil __keil_regs(ACC, R321, DPTR) __keil_entry(0x2350);

uint8_t field(reader_ptr p) __keil { return _keil_read_at(p, 5); }
uint8_t bound(reader_ptr p) __keil { return fixed(p, 5); }
uint16_t word(reader_ptr p) __keil { return _keil_read_word(p); }
void write(volatile uint8_t *p, uint16_t n) __keil { _keil_write_word(p, n); }
```

The compiler can forward `p` in the active R3:R2:R1 triple. The optimized large-model bodies with `--keil-data --opt-code-size` use the following transfers. For `bound` the call is to 2350h. Its caller must supply matching code at that address.

```asm
_field:
    mov  dptr,#0x0005
    lcall __keil_read_at
    mov  r7,a
    ret

_word:
    lcall __keil_read_word
    mov  r7,a
    mov  r6,b
    ret

_write:
    mov  a,r4
    mov  b,r5
    ljmp __keil_write_word
```

The MCS-51 port represents both `unsigned short` and `unsigned int` as 16-bit words. Returning the `uint16_t` helper result from either wrapper uses the same four-byte sequence after `LCALL`, `ff ae f0 22`. Conversions that change the value still use the normal conversion code.

| Width | Groups in most-significant-byte-first order |
| --- | --- |
| Result only | `VOID` for `void` and `CY` for `__bit` |
| One | `R0` through `R7`, `ACC` (also `A`), `B`, `DPL`, `DPH` |
| Two | `AB`, `BA`, `AR1` (ACC:R1), `AR7` (ACC:R7), `BR7`, `DPTR` (DPH:DPL), `R01`, `R21`, `R23`, `R45`, `R47`, `R67` |
| Three | `R321` or `R540` for a generic pointer, selector first |
| Four | `R0123` or `R4567` |

Inputs occupy up to eight bytes across at most three disjoint groups. Results can reuse inputs. The compiler diagnoses width and register conflicts and the linker compares named layouts across C modules. Use `__keil_regs` with `__keil`. It can accompany `__keil_entry` or `__keil_bank`. It cannot accompany `__keil_params`, `__carry_zero`, naked functions or inline definitions. As for other calls, the compiler treats active registers and working SFRs as caller-save. A bank gate saves an ACC input in a free active register while selecting the bank.

A `register volatile` byte parameter bound to R2 through R7 designates the active register itself. The allocator keeps it out of local register allocation. The following function reads R5 only after the offset helper returns and only if the flag is set.

```c
uint8_t selected(reader_ptr p, register volatile uint8_t value)
    __keil __keil_regs(R7, R321, R5)
{
    if (_keil_read_at(p, 2) & 1)
        return value;
    return 0;
}
```

This special form has no address. Each use observes the register at that point, including changes made by intervening calls. Use an ordinary parameter to retain the entry value. The [conditional test](sdcc/support/keil/adapters.c) also writes through an alias of the saved pointer and reloads all three bytes before copying.

### Active registers and fixed DATA bytes

An 8051 instruction can address the same byte in two ways when PSW selects register bank zero. In other banks the distinction matters. Declare a fixed DATA cell with `__at` and an active input with its register convention.

```c
static volatile __data __at(0x05) uint8_t saved_second;
static volatile __data __at(0x06) uint8_t ready;
static volatile __data __at(0x07) uint8_t saved_first;

__bit matches_saved(register volatile uint8_t first, register volatile uint8_t second)
    __keil __keil_regs(CY, R7, R5)
{
    return ready && first == saved_first && second == saved_second;
}
```

The first test reads DATA 06h with `MOV A,_ready`. When it is nonzero, `MOV A,R7` reads the active register and `CJNE A,_saved_first,...` compares it with DATA 07h. If equal, the next comparison uses R5 and DATA 05h. In bank two the active bytes are 17h and 15h. In bank zero the two pairs alias. The [register tests](sdcc/support/keil/extended.py) check the gate, both mismatches, a match and the inactive banks. A routine that temporarily overwrites an active register must account for the alias before reading its fixed cell.

### Computing a byte result in the active register bank

Use ordinary unsigned byte arithmetic with a [named register interface](#named-register-groups). For example, the following two functions call the same provider. Each one samples it once.

```c
extern uint8_t sample(void) __keil __keil_regs(R7) __keil_entry(0x2374);

uint8_t fold(void) __keil __keil_regs(R7)
{
    uint8_t x = sample();
    return (x ^ (x >> 4) ^ (x >> 5) ^ (x >> 7)) & 3u;
}

uint8_t remainder(void) __keil __keil_regs(B)
{
    enum { choices = 160 };
    uint8_t x = sample();
    return x % choices;
}
```

With peepholes enabled, [reduction.c](sdcc/support/keil/reduction.c) gives these two entries. The first occupies 20 bytes. The second occupies nine, or eight if the [linker shortens the call](#link-time-relaxation) on the same 2 KiB page.

```asm
_fold:
    lcall _sample
    mov   a,r7
    rr    a
    rr    a
    anl   a,#0x3f
    xrl   a,r7
    clr   c
    rrc   a
    xrl   a,r7
    swap  a
    anl   a,#0x0f
    xrl   a,r7
    anl   a,#0x03
    mov   r7,a
    ret

_remainder:
    lcall _sample
    mov   a,r7
    mov   b,#0xa0
    div   ab
    ret
```

Logical right shifts distribute over XOR. The compiler starts with the largest shift and uses the differences between successive counts. Here it shifts by two, one and four bits, XORing the original R7 after each shift. The mask leaves the bottom two bits. This needs no DPL temporary or fixed DATA cell. The compact form requires a single unsigned byte in an active register, supplied as an argument or by a direct named call. A volatile access, a second sample or a preservation requirement the callee cannot satisfy keeps the ordinary code path.

C promotes the operands of `x % choices` to `int`. Since `x` is an unsigned byte and the positive constant fits in a byte, the MCS-51 can use DIV AB directly. ACC receives the quotient and B receives the remainder. For an ACC result, `uint8_t quotient(uint8_t x) __keil __keil_regs(ACC, R2) { return x / 13; }` gives `MOV A,R2`, `MOV B,#0Dh`, `DIV AB`, `RET`. A subsequent word addition still receives the full promoted value. Signed dividends, zero divisors and divisors larger than 255 are outside this optimization.

### Using SDCC helpers from a nonzero register bank

`--keil-active-bank` selects bank-relative register accesses for ordinary MCS-51 functions while retaining SDCC argument and return locations. For example, a function declared `unsigned int plain(unsigned int x)` still receives and returns its word in DPTR. A save of active R5 can use `XCH A,R5`, `PUSH ACC`, `XCH A,R5`. A fixed cell such as `__data __at(5) volatile uint8_t saved;` still names DATA05. This option alone leaves pointer encoding and byte order unchanged.

Pass `--keil-active-bank` at both compilation and link time. The driver selects 16-bit integer helpers that can run in any of the four PSW banks. The [arithmetic fixture](sdcc/support/keil/bank_arithmetic.c) tests unsigned and signed division and remainder, plus multiplication.

```c
volatile __xdata __at(0x47fe) unsigned int factor;

unsigned int remainder(unsigned int n) __nonbanked
{
    return n % factor;
}
```

With `-mmcs51 --model-large --stack-auto --opt-code-size --keil-active-bank`, the caller saves `n` from DPTR in R6 and R7, reads both bytes of `factor` with MOVX and pushes them from the active R4 and R5 via ACC. It restores DPTR, executes `LCALL __moduint`, removes the two argument bytes and returns the remainder in DPTR. With `n = 30` and `factor = 10`, all four banks return zero and leave inactive registers intact. Here `__nonbanked` requests a direct CODE return even in the huge model. The PSW register bank is independent of the CODE bank.

| Link options for large stack-auto | Selected integer archive under `share/sdcc/lib` |
| --- | --- |
| Default | `large-stack-auto/libint.lib` |
| `--keil-active-bank` | `large-stack-auto/libint-active.lib` |
| `--keil-generic-pointers` or `--keil-helpers`, with or without `--keil-active-bank` | `keil-gp-large-stack-auto/libint.lib` |
| `--keil-data`, with or without `--keil-active-bank` | `keil-large-stack-auto/libint.lib` |

For a direct `sdld` link, select the archive in the matching model directory explicitly. For example, ordinary SDCC layout with `--keil-active-bank` uses `-l libint-active.lib` alongside the stock startup and pointer routines. Both C51 layouts already build their own `libint.lib` with bank-relative register accesses. This selection covers the 16-bit integer helpers. Wider arithmetic, floating point and other library calls need separate checks before use from a nonzero bank.

The option covers generated register accesses in the selected unit. A callee compiled separately needs the same treatment if it assumes a fixed register bank. Explicit bank selection, interrupt handlers, naked bodies, inline assembly, bank-switching services and fixed DATA references retain their own contracts. Reserve the occupied register banks when placing ordinary DATA. For example, an 8052 test using all four banks can link with `--data-loc 0x30` and a separate stack. Check the map for `_bp` when using a frame pointer. A placement at `0x08` aliases R0 in bank one. This does not protect the active bank from clobbers permitted by the calling convention or make static parameter blocks reentrant.

#### Branches across active register saves

Ordinary loops and conditionals can span calls that preserve live registers. Use the same C in all four register banks.

```c
extern void visit(uint8_t n);

void drain(uint8_t n)
{
    while (n) {
        visit(n);
        --n;
    }
}
```

With `--keil-active-bank`, saving R7 across the call can take four bytes (`XCH A,R7`, `PUSH ACC`, `XCH A,R7`). Restoring it takes four more. The optimizer counts these sequences before choosing a relative branch. The same calculation applies to `__keil` entries. It covers forward skips, loop back edges and short jump tables.

An 8051 relative jump measures from the end of the instruction. Its signed displacement must fit between −128 and +127 bytes. After removing unused moves and saves, the compiler checks forward skips again. For an `if (n)` with the test value in ACC, a 127-byte body can use `JZ done` (`60 7F`). A 128-byte body uses `JNZ body` followed by `LJMP done` (`70 03 02` and the target address). Both sequences skip the body on zero. No C padding or manual jump is needed.

The [branch tests](sdcc/support/keil/branch.c) exercise both sides of that boundary for zero, carry and bit tests. They check return values, call counts, stack balance and inactive register banks using all three data layouts. The size calculation applies to compiler-generated instructions. Handwritten inline assembly remains responsible for its own branch spans.

SDCC loads the extra branch rules when it first compiles an active-bank function. This keeps the default stack allocation order unchanged in ordinary translation units. With `--no-peep --peep-file user.peep` only the supplied rules run. For repeatable stack offsets across compiler installation paths, use [`--keil-stable-stack`](#reproducible-internal-stack-slots).

### Returning an indexed XDATA address

Use `AR1` for a word or memory-specific pointer with its high byte in ACC and low byte in active R1. The same group works for an input. A generic result in `R321` includes the selector. Declare the result type and register layout on the prototype and definition, including any callback type.

```c
#include <stdint.h>
typedef struct { uint8_t bytes[235]; } Record;
extern volatile __xdata Record records[4];

/* The caller has checked i < 4. */
volatile Record *at_index(uint8_t i) __keil __keil_regs(R321, ACC)
{
    return &records[i];
}

/* The device supplies a byte index that can exceed the array bounds. */
volatile Record __xdata *at_byte(uint8_t i) __keil __keil_regs(AR1, ACC)
{
    return (volatile Record __xdata *)((uint16_t)records + (uint16_t)i * sizeof(Record));
}

volatile Record __xdata *at_dptr(uint8_t i)
    __keil __keil_regs(DPTR, ACC) __preserves_regs(r6, r7)
{
    return (volatile Record __xdata *)((uint16_t)records + (uint16_t)i * sizeof(Record));
}

volatile Record *convert(uint8_t i) __keil __keil_regs(R321, ACC)
{
    return at_byte(i);
}
```

Define `volatile __xdata __at(0x41fe) Record records[4];` in the storage owner. The [indexed address test](sdcc/support/keil/indexed.c) links the helpers with that [separate owner and caller](sdcc/support/keil/extended.py). Keep the integer calculation where the device can supply an out-of-range index. It wraps modulo 65536 without forming an out-of-bounds C array subscript. The resulting address still needs to be valid before a dereference.

With `-mmcs51 --model-large --stack-auto --std-sdcc11 --opt-code-size --keil-data --fomit-frame-pointer --function-sections`, `at_byte` and `at_index` share this calculation. The linker supplies the low and high bytes of `_records`. The index arrives in ACC. No record bytes are read.

```asm
    mov  b,#0xeb
    mul  ab
    add  a,#_records
    mov  r1,a
    mov  a,#(_records >> 8)
    addc a,b
```

| Function | Remaining instructions | Total bytes |
| --- | --- | --- |
| `at_byte` | `ret` | 12 |
| `at_index` | `mov r2,a`, `mov r3,#0x01`, `ret` | 15 |
| `convert` | Entire body is `lcall _at_byte`, `mov r2,a`, `mov r3,#0x01`, `ret` | 7 |

For `at_dptr`, SDCC replaces `mov r1,a` above with `mov dpl,a` and finishes with `mov dph,a`, `ret`. The 15-byte lookup leaves the address ready for `movx a,@dptr`. It uses only ACC, B, DPTR and flags. The caller can keep two samples in active R6 and R7 across the call, even outside register bank zero.

An ordinary local can hold the offset. With short records both factors can be bytes, which promote to `int` in C.

```c
typedef struct { uint8_t bytes[23]; } Packet;
extern volatile __xdata Packet packets[4];

volatile Packet __xdata *at_offset(uint8_t i)
    __keil __keil_regs(DPTR, ACC) __preserves_regs(r6, r7)
{
    uint16_t offset = i * (uint8_t)sizeof(Packet);
    return (volatile Packet __xdata *)((uint16_t)packets + offset);
}
```

For `packets` at 52fbh, this emits `75 f0 17 a4 24 fb f5 82 74 52 35 f0 f5 83 22`. Writing the product directly in the address expression gives the same bytes. At index 255, `MUL AB` produces 16e9h, and `ADD` and `ADDC` produce 69e4h in DPTR. Declaring `offset` as `uint8_t` discards the high byte and produces 53e4h. The compiler respects that truncation.

For a signed 16-bit product the compact form requires a stride of at most 128 so that even `255 * stride` fits. For larger records retain the unsigned widening in `at_dptr`. It handles strides through 255 without signed overflow.

For index 1 the low-byte addition carries. The resulting address is 42e9h and the generic result is `01 42 e9`. A direct same-page [short call](#link-time-relaxation) saves one more byte in `convert`. If an existing entry returns `uint16_t` in `AR1`, write `return (volatile Record __xdata *)as_word(i);` in a generic-pointer caller. The intermediate type selects XDATA. A CODE conversion selects a different tag.

Both C51 pointer modes support this conversion. For an existing 32-bit packed interface, `return (uint32_t)(volatile Record __xdata *)address;` produces `0x000142e9UL` from 42e9h and `0x00010000UL` from a runtime XDATA address of zero. A generic null return remains `return 0;`. Keep a separate implementation for builds without `__SDCC_KEIL_GENERIC_POINTERS` when an external consumer expects C51 tags. Changing a function's return type from `uint32_t` to a pointer requires checking every caller, declaration and fixed entry.

The short bodies require an unsigned byte in ACC, a fixed XDATA symbol, a byte-sized constant multiplier and a direct return. An explicit unsigned widening before multiplication still allows `MUL AB` to produce the entire word in named entries, including with `--no-peep`. That option disables the compact register transfers. A volatile store remains observable. The tests link with `--data-loc 0x30` to keep compiler DATA allocations above the four register banks. Signed indices and larger multipliers can call the general SDCC `__mulint` library. Its large stack-auto C implementation uses fixed bank-zero scratch registers. The tests exercise those two cases in bank zero.

### Returning a polled status and byte

Use `AR7` for a 16-bit value with the high byte in ACC and the low byte in the active R7. The same group works for an input. For example, an SPI reader can return the status that ended the wait together with the data it read.

```c
#include <stdint.h>

static volatile __sfr __at(0xc8) status_port;
static volatile __sfr __at(0xeb) data_port;

uint16_t receive(void) __keil __keil_regs(AR7)
{
    uint8_t status;
    do {
        status = status_port;
    } while (status & 4);
    uint8_t data = data_port;
    return ((uint16_t)status << 8) | data;
}
```

With `-mmcs51 --model-large --stack-auto --std-sdcc11 --opt-code-size --keil-data --fomit-frame-pointer --function-sections` the reader occupies eight bytes.

```asm
_receive:
    mov   a,_status_port    ; e5 c8
    jb    acc.2,_receive    ; 20 e2 fb
    mov   r7,_data_port     ; af eb
    ret                     ; 22
```

For status samples `95 91` followed by data `36`, the caller receives `0x9136`. The loop tests the saved sample in ACC. The final instruction before `RET` reads the data once and leaves ACC unchanged. This sequence leaves R0 through R6, B, DPTR and the register bank selection intact. Declare any preservation required by a caller explicitly with [`__preserves_regs`](#preserving-active-registers-across-queue-calls).

The [test reader](sdcc/support/keil/polled.c) also works through two inline helpers. Put the named layout on the standalone function and repeat it on each prototype. With `--function-sections`, SDCC also emits separate private bodies for `static inline` definitions. Use the single function above to link just the eight-byte area. For an existing external entry, declare `extern uint16_t receive(void) __keil __keil_regs(AR7) __keil_entry(0x37d0);` and use `uint16_t sample = receive();` in the caller. The compiler can use the two bytes directly or transfer them to the caller’s result registers.

| Declaration on the reader | Instructions after the status test | Bytes including loop and return |
| --- | --- | --- |
| `__keil __keil_regs(AR7)` | `MOV R7,_data_port`, `RET` | 8 |
| `__keil __keil_regs(R67)` | `MOV R7,_data_port`, `MOV R6,A`, `RET` | 9 |
| `__keil __keil_regs(DPTR)` | `MOV DPL,_data_port`, `MOV DPH,A`, `RET` | 11 |

The short form requires a frameless function with a named word result, a loop testing one bit of a directly addressed byte SFR, one following byte SFR read and the unsigned shift by eight and OR. A wait for a set bit uses `JNB`. A second sample, an intervening store, a different shift or `--no-peep` keeps the general code. [Simulator tests](sdcc/support/keil/extended.py) change both SFRs after each read and check the result, read order and inactive registers in all four banks.

`__keil` selects bank-relative register operations. Plain `__keil` returns a word in R6:R7. Choose `__keil __keil_regs(DPTR)` when a standalone entry needs the result in DPH:DPL. The data layout options alone leave ordinary SDCC functions free to address their statically selected bank through direct operands such as `ar5`. Review each emitted caller that inlines the expression.

### Passing a register result directly to another call

Two library routines can share a register group. In the [long shift example](sdcc/support/keil/shift.c), the shift takes the count in active R0 and the value in R4 through R7. The store takes its destination in DPTR and the shifted value in those same four registers.

```c
extern volatile __xdata uint32_t capacity;
extern uint32_t lshl(uint32_t value, uint8_t count)
    __keil __keil_regs(R4567, R4567, R0) __keil_entry(0x2573);
extern void lstxdata(volatile uint32_t __xdata *dest, uint32_t value)
    __keil __keil_regs(VOID, DPTR, R4567) __keil_entry(0x25fd);

uint8_t measure(void) __keil __keil_regs(R7)
{
    enabled = exponent >= 17;
    uint8_t supported = enabled;
    if (!(psw & 0x18u))
        saved = supported;
    if (supported) {
        uint8_t count = exponent - 17u;
        lstxdata(&capacity, lshl(0x00020000UL, count));
    }
    return saved;
}
```

Here `enabled` and `exponent` are volatile XDATA bytes, `psw` is SFR d0h and `saved` is volatile DATA 03h. A second exponent sample of 16 gives a count of 255. Keep the byte argument when calling a routine that interprets all eight bits. A C shift of a 32-bit value by 32 or more has undefined behavior.

The optimized large-model build emits the following sequence after the second sample. The test links `capacity` at 61feh in a separate object. Supply both CODE entries in the target image.

```asm
    add  a,#0xef
    mov  r0,a
    mov  r4,#0x00
    mov  r5,#0x02
    mov  r6,#0x00
    mov  r7,#0x00
    lcall _lshl
    mov  dptr,#_capacity
    lcall _lstxdata
    mov  r7,_saved
    ret
```

The last five instructions occupy 12 bytes. Forwarding saves 20 bytes of copies and exchanges here. Loading a named two-byte address into DPTR together saves three more bytes. The compiler keeps this optimization off under `--no-peep`.

The result must have a single use in the next direct `void` call, with exactly the same named group of active registers. Other arguments must be immediate values such as a constant address. No unrelated registers can be live across either call. The [simulator tests](sdcc/support/keil/extended.py) also exercise a different destination group, a second use and a live caller value.

In bank zero, active R3 aliases the saved byte. Both imported routines must leave it intact. Four individual C field assignments can introduce a temporary in R3 before the return. A fixed DATA declaration alone does not reserve an active register. The test checks the return in each PSW bank and changes the exponent between samples.

### Preserving active registers across queue calls

The [queue example](sdcc/support/keil/queue.c) has two ways to handle a high length byte in active R4. For a byte result, the callee can preserve R4 explicitly. For a word result, the C expression supplies both bytes. The caller can then use the high byte as an ordinary part of the result.

```c
#include <stdint.h>
typedef volatile uint8_t *byte_ptr;

uint8_t reserve(byte_ptr source, uint16_t length)
    __keil __keil_regs(R7, R321, R45) __preserves_regs(r4);

uint8_t seven(byte_ptr source) __keil __keil_regs(R7, R321)
{
    return reserve(source, 7);
}

uint16_t submit(uint8_t tag, uint16_t address, uint16_t length)
    __keil __keil_regs(R47, R3, R21, R45);

uint16_t submit_seven(uint8_t tag, uint16_t address)
    __keil __keil_regs(R47, R3, R21)
{
    return submit(tag, address, 7);
}
```

With `--keil-data` a caller can write `reserve(&buffer[0], size)`. For an XDATA buffer at 46feh and size 9a13h this passes `01 46 fe` in R3, R2, R1 and `9a 13` in R4, R5. An existing signature with separate tag and address takes the same bytes through `R3, R21`. Either representation can use either result convention. A word returned as `(length & 0xff00u) | remaining` with `remaining == 0x12` gives R4 = 9ah and R7 = 12h. A byte callee with `__preserves_regs(r4)` restores the entry value of R4 even if another function changed it. Put that attribute on the general entry. The short entry intentionally sets R4 to zero.

Compile the fixture with the matching compiler, assembler and linker. The simulator in `check.py` supplies the external lookup at 2350h.

```sh
"$prefix/bin/sdcc" -mmcs51 --model-large --keil-data --stack-auto \
    --fomit-frame-pointer --data-loc 0x30 --opt-code-size \
    -o queue.ihx sdcc/support/keil/queue.c
```

Both short entries leave R3 through R1 in place. A wrapper with one immediate return and the same named result can forward it without moving the high byte through R6. For `submit_seven` the optimized bytes are `7c 00 7d 07 02` followed by the two-byte address of `submit`.

```asm
    mov  r4,#0x00
    mov  r5,#0x07
    ljmp _submit
```

Mark every compiled function that must follow the caller's PSW, including the record lookup. In `reserve` the ordinary local `probe` survives the first call to `view`. The compiler can spill active R7 through ACC and the internal stack. The exchanges preserve ACC and carry. The second call saves the sampled length in the same way.

```asm
    xch  a,r7
    push acc
    xch  a,r7
    lcall _view
    mov  r5,dpl
    mov  r6,dph
    xch  a,r7
    pop  acc
    xch  a,r7
```

Use `__preserves_regs` with an explicit `__keil __keil_regs(...)` signature. List active R0 through R7 in either case. A saved register can carry an input. Overlap with a result is an error. Each actual save costs one internal stack byte in addition to live spills and return addresses. When saves are needed, the compiler saves the registers before moving SFR inputs and restores them in reverse order after publishing the result. A bank gate with an ACC input also needs a free, unpreserved register. The linker checks that caller and callee declarations agree. Imported CODE must honor its own declaration.

A direct C51 call can omit the caller's save of a live R2 through R7 if the named callee preserves it and argument setup leaves it intact. For example, `return lookup(sample + 1) ^ sample;` can keep `sample` in R7 when `lookup` takes ACC and preserves R7. Passing the incremented value in R7 itself still requires saving the original. The optimization requires all inputs in registers or literals, with a register result or none. SDCC keeps the conservative saves for R0 and R1, indirect calls, bank gates and `--no-peep`.

Keep literal DATA accesses explicit. In `step`, `fixed_count` is volatile DATA 07h and the separate count follows active R7. In a nonzero bank the fixed byte can stay nonzero as R7 decreases. Only bank zero aliases the two. The same rule applies to a literal save of DATA 03h, 02h and 01h while reloading an active generic pointer. Preserve any bank-dependent choice of destination in the C logic or call the original helper with its declared ABI. A register annotation alone cannot infer that choice.

### Returning a byte with the incoming high byte

The [preservation tests](sdcc/support/keil/preserved.c) show how one worker can serve callers with different return conventions. The worker takes the same pointer and length and returns a byte in DPL. Its contract allows it to overwrite R4.

```c
typedef volatile uint8_t *byte_ptr;
extern uint8_t worker(byte_ptr, uint16_t)
    __keil __keil_regs(DPL, R321, R45) __keil_entry(0x2300);

uint8_t send_byte(byte_ptr p, uint16_t length)
    __keil __keil_regs(R7, R321, R45) __preserves_regs(r4)
{
    return worker(p, length);
}

uint16_t send_word(byte_ptr p, uint16_t length)
    __keil __keil_regs(R47, R321, R45)
{
    return (length & 0xff00u) | worker(p, length);
}
```

With the queue flags above, each function takes 14 bytes. Both use one internal stack byte for the high byte of `length`, plus the return address of the call.

```asm
    xch  a,r4
    push acc
    xch  a,r4
    lcall _worker
    mov  r7,dpl
    xch  a,r4
    pop  acc
    xch  a,r4
    ret
```

If the worker returns in R7, both bodies shrink to 12 bytes. If it also preserves R4, either wrapper can become a three-byte `ljmp`. For example, replacing `worker(p, length)` in `send_word` with `send_byte(p, length)` emits `ljmp _send_byte`. The caller still sees the original high byte and the new low byte.

This forwarding requires a frameless function, unchanged arguments in the same named groups and a direct call. The callee must honor every preservation promise made by the wrapper. Combining a word requires the exact high-byte mask, an unsigned word input with its high byte already in the correct register, and an unsigned byte result. An adjusted length, another mask, a bank gate, `--debug` or `--no-peep` takes the general path.

### Saving a pointer before testing a flag

With `--keil-data --keil-helpers --opt-code-size`, a direct assignment to a volatile XDATA slot followed by a single-bit test can use the incoming R3:R2:R1 throughout.

```c
reader_ptr volatile __xdata __at(0x4810) saved;
volatile __xdata __at(0x480e) uint8_t record[6];

void conditional_field(reader_ptr p, register volatile uint8_t value)
    __keil __keil_regs(VOID, R321, R5)
{
    saved = p;
    if (p[2] & 0x40)
        record[0] = value;
    else
        record[0] = 0;
}
```

The optimized entry starts with

```asm
    mov   dptr,#_saved
    lcall __keil_gptrstore
    mov   dptr,#0x0002
    lcall __keil_gptrgetoff
    jnb   acc.6,disabled
    mov   dptr,#_record
    mov   a,r5
    movx  @dptr,a
```

The address of `saved` goes in DPTR. The store preserves the incoming triple for the indexed read. Writing `_keil_read_at(p, 2)` selects `__keil_read_at`, an alias of `__keil_gptrgetoff` in the supplied runtime. An existing CODE image can bind the store to PSTXDATA and either offset read to CLDOPTR when those routines have the documented effects.

The distinction matters when `p[2]` names an IDATA byte occupied by active R4, R6 or R7. Staging the pointer in those registers would overwrite the flag before reading it. The [test](sdcc/support/keil/adapters.c) exercises both branches in every PSW bank, including with `--no-peep`. A later use of `saved` after writing `record[3]` must read the slot again because the store changed its high address byte. A direct call such as `_keil_copy2(&record[4], saved)` can load that slot with `__keil_gptrload` (PLDXDATA) straight into R3:R2:R1.

This forwarding requires a directly addressable slot and either an immediate, single-use byte test with a constant offset and one-bit mask or a direct call taking the triple with only constant additional arguments. Check other expressions separately if IDATA aliases the active register bank.

### Typed runtime calls

The [header](sdcc/device/include/mcs51/keil.h) and [runtime](sdcc/device/lib/mcs51/keil_named.asm) work with either C51 layout. These explicit calls do not require `--keil-helpers`. The following are effects at the library return, before a C caller moves the result. Registers omitted from the effects are preserved. Parity follows ACC. Only the two additions change the arithmetic flags. The word and long transfers always use high-first byte order.

| Call | Input groups | Return and observable effects |
| --- | --- | --- |
| `_keil_read_at(p, offset)` | R321, DPTR | Reads a byte at `p + offset` into ACC. B holds the selector, DPTR the effective address. Flags follow the high-byte addition |
| `_keil_read_word(p)` | R321 | Reads two bytes in order into B:A. DPTR points to the second byte. The older internal `__keil_gptrgetword` still returns A:B |
| `_keil_write_word(p, value)` | R321, AB | Writes high then low. ACC holds low, B the selector, DPTR the second address |
| `_keil_load_plus(slot, offset)` | DPTR, BR7 | Reads an XDATA triple, adds B:R7 to its 16-bit address and returns R321 with selector intact. ACC holds the new high byte, DPTR the last slot address. Flags follow the high-byte addition |
| `_keil_load_long0(p)`, `_keil_load_long(p)` | DPTR | Read four XDATA bytes into R0123 and R4567 respectively. DPTR advances three and ACC holds the low byte |
| `_keil_copy2(dst, src)` | R540, R321 | Reads and writes the first byte before reading and writing the second. Both triples and R6:R7 survive. DPTR holds the last destination address, B its selector, ACC the last byte |

For example, `_keil_copy2(&bytes[1], &bytes[0])` on `a9 db 48` leaves `a9 a9 a9` because the second read observes the first write. For a snapshot of the original two bytes use [`_keil_wordmove`](#overlapping-slots).

### Storing through DPTR

A function that only stores an incoming integer through an XDATA pointer can use the incoming registers directly. Give the destination the DPTR group and the value an active register group of matching width. For example, this [word store](sdcc/support/keil/named.c) reports completion in carry.

```c
__bit store_word(volatile uint16_t __xdata *dest, uint16_t value)
    __keil __keil_regs(CY, DPTR, R67)
{
    *dest = value;
    return 1;
}
```

With `--keil-data` this takes seven bytes, `ee f0 a3 ef f0 d3 22`. It works with or without `--keil-helpers`.

```asm
_store_word:
    mov   a,r6
    movx  @dptr,a
    inc   dptr
    mov   a,r7
    movx  @dptr,a
    setb  c
    ret
```

For `value == 0x42b6` and a destination at 46ffh, this writes 42h at 46ffh followed by b6h at 4700h. DPTR ends at 4700h, ACC holds b6h, parity reflects ACC and carry is set. All eight active registers, B and the remaining PSW bits survive. The standalone `--keil-generic-pointers` mode retains little-endian integers and writes R7 first.

The direct sequence accepts a byte, word or four-byte integer from a matching active register group. The first byte can also come from ACC. The two inputs may be declared in either order. The compiler checks for a frame-free leaf with no intervening operations.

### Two ordered XDATA stores

The pointer write can be followed by an assignment to a named XDATA integer. Both values must be unmodified arguments of the destination widths. Use an ordinary external declaration and supply the address in one definition, for example `volatile __xdata __at(0x2bee) uint16_t active;`.

```c
extern volatile uint16_t __xdata active;

uint8_t publish(volatile uint8_t __xdata *dest, uint8_t first, uint16_t ticks)
    __keil __keil_regs(ACC, DPTR, ACC, R67) __preserves_regs(r4, r5, r6, r7)
{
    *dest = first;
    active = ticks;
    return (uint8_t)ticks;
}

void pair(volatile uint16_t __xdata *dest, uint16_t ticks)
    __keil __keil_regs(VOID, DPTR, R67)
{
    *dest = ticks;
    active = ticks;
}
```

With `--keil-data`, `publish` takes ten bytes. `pair` starts with four more bytes. The first instruction common to the two routines writes the incoming ACC in `publish` or the low byte already in ACC in `pair`.

```asm
; pair starts with ee f0 a3 ef
    mov   a,r6
    movx  @dptr,a
    inc   dptr
    mov   a,r7
; both end in f0 90 2b ee ee f0 a3 ef f0 22
    movx  @dptr,a
    mov   dptr,#_active
    mov   a,r6
    movx  @dptr,a
    inc   dptr
    mov   a,r7
    movx  @dptr,a
    ret
```

The writes through `dest` finish first, even if the destinations overlap. DPTR ends at 2befh and ACC holds the low byte. All active Rn registers survive, so the compiler can honor the declared preservation without saving them. Declare an ACC result and return the truncated input when the caller needs that byte. The equivalent `void` form produces the same stores. A constant `__bit` return also works. With little-endian integers an explicit low-byte result needs a final reload from its register. A return of `(uint8_t)active` still reads the volatile object. The [tests](sdcc/support/keil/stores.py) check the [C examples](sdcc/support/keil/stores.c), all four register banks, overlapping writes and the readback path. Callers use the declared interface.

An entry that only assigns the named XDATA object needs no incoming pointer. With the same definition of `active`, the following leaf starts at `mov dptr,#_active` and takes nine bytes, `90 2b ee ee f0 a3 ef f0 22`. Only 2beeh and 2befh are written. The incoming values of DPTR and ACC are immaterial.

```c
uint8_t active_low(uint16_t ticks)
    __keil __keil_regs(ACC, R67) __preserves_regs(r4, r5, r6, r7)
{
    active = ticks;
    return (uint8_t)ticks;
}
```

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

### CODE entries and banks

Use `__keil_entry` on an external declaration to import an existing common routine or switch entry. Use `__keil_bank` on a compiled definition and its declarations to request a new common entry. Placement belongs to the function name. A callback type carries the calling convention.

```c
typedef uint8_t (*callback)(uint8_t) __keil;
extern uint8_t increment(uint8_t) __keil __keil_entry(0x2345);
uint8_t leaf(uint8_t n) __keil __keil_bank(2, 0x83) { return n + 13; }
volatile __xdata callback done;

uint8_t call_leaf(uint8_t n) __keil __keil_bank(1, 0x42)
{
    done = leaf;
    return increment(done(n));
}
```

The linker resolves `_increment` to 2345h. It emits no code there. Supply the existing implementation separately. For `leaf` the assembler puts the public `_leaf` in `C51GATES` and the implementation `__c51_body_leaf` in `C51B2`. Both `LCALL _leaf` and the high-first CODE pointer written to `done` use the common entry. This also works in a constant callback table. Link the objects using, for example,

```sh
sdcc -mmcs51 --model-large --keil-data --keil-banks 0x90,0x30,0x8000,0x1800,0x35,0x80 -o app.ihx gates.rel banks.rel
```

The first four numbers are the selector SFR, contiguous bank mask, window start and first common gate address. The optional pair specifies a DATA byte holding the logical marker and a write strobe ORed into selector writes. Use `__keil_bank(2)` and omit that pair on a simple latch. The window runs through ffffh. With this configuration, the first byte of bank 2 has linear Intel HEX address 028000h and executes at 8000h. The resolved gate for the first function in that bank is equivalent to

```asm
_leaf:
    push 0x35
    mov  a,0x90
    orl  a,#0x80
    push acc
    anl  a,#0xcf
    orl  a,#0x20
    mov  0x90,a
    mov  0x35,#0x83
    lcall 0x8000
    pop  0x90
    pop  0x35
    ret
```

Each gate uses ACC on entry. It preserves argument registers, B, DPTR and carry. The return sequence preserves the result including ACC and flags. A nested gate saves the selector, including unrelated page bits, and the optional marker on the internal stack. Allow three extra stack bytes per active gate beyond the original call, or four with a marker. Both selector writes assert the strobe. Use a readable latch and a strobe appropriate to the device. Switching and updating a marker are separate instructions. An interrupt that depends on both needs target-specific protection.

The linker checks for inconsistent declarations, impossible selectors, overflow, gate collisions and fixed entries inside linked CODE. An import reserves only an entry point. The owner must account for the full extent of existing routines. This scheme uses two-byte function pointers in small, medium and large models. The processor or simulator must map the linear pages into the configured window. The [tests](sdcc/support/keil/extended.py) use separate ROM chips in `s51` and exercise both indirect and direct calls.

### Independent function areas

Compile with `-mmcs51 --function-sections` to give every emitted function body its own relocatable CODE area. This works with ordinary SDCC C and with C51 declarations. No annotation is required on a movable function. Stock r13081's `--codeseg` selects a segment for the translation unit. In a three-function test with successive `#pragma codeseg` directives, stock MCS-51 put all three functions in the final segment.

The [example](sdcc/support/keil/sections.c) contains a file-local function, a caller, a public jump and a table of callbacks.

```c
static uint8_t adjust(uint8_t n) { return n + 1; }
uint8_t twice(uint8_t n) { return adjust(adjust(n)); }
uint8_t gate(uint8_t n) { return twice(n); }
typedef uint8_t (*callback)(uint8_t);
const __code callback targets[] = {adjust, twice};
```

Use the matching compiler, assembler and linker. Start in the repository root and put the outputs in a separate directory.

```sh
src="$PWD/sdcc/support/keil"
mkdir -p section-test
cd section-test
set -- -mmcs51 --model-large --stack-auto --std-sdcc11 --opt-code-size --keil-data
"$prefix/bin/sdcc" "$@" --function-sections -c "$src/sections.c"
"$prefix/bin/sdcc" "$@" -Wl-bC51L_sections.adjust=0x99d4:0x99da \
    -Wl-bC51F_twice=0xb4ed:0xb4f3 -Wl-bC51F_gate=0xb3f6:0xb3f9 \
    -o app.ihx sections.rel
grep '^C51 function' app.map
```

The linker reads `-b AREA=start` as an exact function address. An optional `:end` supplies an exclusive upper bound. The first function above may use bytes 99d4h through 99d9h. The end is a size check. Unused bytes in a larger interval remain available. Pin every required location explicitly and verify the complete map against the image owners. Ordinary unpinned functions follow the CODE counter. A pin does not advance that counter. A collision, a second base for the same function, a body outside its bank or a function exceeding its limit fails the link. Functions that fit are emitted at their requested addresses.

The map lists the linear address and length in hex, followed by area, module and assembly label. It preserves the full name even for an internal function.

```text
C51 function 0099d4 000006 C51L_sections.adjust sections _adjust
C51 function 00b4ed 000006 C51F_twice sections _twice
C51 function 00b3f6 000003 C51F_gate sections _gate
```

The ASlink map prints up to 32 characters of a symbol name, including the leading underscore, even with `-w`. For an ordinary link with long imports, use `sdld` with `-mwxj`. Check the complete `DEF _name 0xADDRESS` records in the additional NoICE `.noi` file and the `C51 function` records in the map. Require one definition with the full name and expected address. Two distinct symbols can share the same printed prefix.

With `-c51-suffix` or `-c51-relax`, use `-mwx`. The linker rejects `-j` and `-y` because it cannot update debug line addresses after code moves. A check using the map alone must reject any imported name that exceeds the column width. A separate ordinary link can check a long name at its own placement, but cannot verify the final placement of the shared or shortened code.

`C51F_name` identifies a public definition. `C51L_module.name` identifies a static definition using SDCC's sanitized source filename stem. Choose distinct stems for modules that contain equally named local functions. ASlink compares area names without regard to case. Ambiguous areas fail the link. The assembler records a reference to a local target using its area index. The C symbol stays private. The object also carries a `;!C51 function` record with area, label and window number (zero for ordinary CODE, bank plus one for a switched body). ASlink provides the usual `s_` and `l_` symbols for the area start and length.

With these bases the local call, tail jump and fixed three-byte gate contain the following bytes.

```asm
; b4ed   12 99 d4
    lcall _adjust
; b4f0   02 99 d4
    ljmp  _adjust
; b3f6   02 b4 ed
    ljmp  _twice
```

The callback table contains `99 d4 b4 ed` with `--keil-data` and `d4 99 ed b4` with ordinary scalar order. Moving either function updates both the instructions and the table. The [tests](sdcc/support/keil/sections.py) link this object twice, exercise both layouts in the simulator and reject a two-byte slot for the three-byte gate.

For functions already executing in a selected bank, supply the 16-bit CPU addresses in that window. An external image builder owns the translation to physical flash offsets. For an explicit `__keil_bank(2)` definition, keep the public switching gate in `C51GATES` and place the body at a linear address such as `-Wl-bC51F_leaf=0x2b4ed:0x2b53e` with the [bank configuration](#code-entries-and-banks). The gate calls CPU address b4edh. The bank test executes two bodies at that same CPU address on different chips and checks the nested return.

Function areas alone preserve complete functions and the chosen transfer widths. Constants, startup code and switch gates keep their existing areas. Factoring repeated tails, splitting functions into pieces and selecting gaps still require separate work.

### Link-time relaxation

Keep the ordinary C call `return adjust(adjust(n));` from [sections.c](sdcc/support/keil/sections.c). Link the same object with both functions on the same page. Select only `twice` for relaxation. The public gate still occupies three bytes.

```sh
"$prefix/bin/sdcc" "$@" -Wl-bC51L_sections.adjust=0xb391:0xb397 \
    -Wl-bC51F_gate=0xb3f6:0xb3f9 -Wl-bC51F_twice=0xb3f9:0xb3fd \
    -Wl-c51-relax=C51F_twice -o app.ihx sections.rel
grep -E '^C51 (size|transfer)' app.map
```

```asm
; b3f6  02 b3 f9   gate
    ljmp  _twice
; b3f9  71 91      twice
    acall _adjust
; b3fb  61 91
    ajmp  _adjust
```

The two long instructions originally occupied six bytes. At 99d4h `adjust` would be out of range, so the same four-byte limit would fail. Give the function six bytes at that placement. The [simulator tests](sdcc/support/keil/relax.py) check both placements, callback tables in both byte orders and the gate.

Repeat `-c51-relax=AREA` in an ASlink command file for each body allowed to shrink. Give each selected function an explicit `-b` base. Leave fixed-width entry jumps and other externally addressed code out of that list. ASlink examines word relocations on `LCALL` and `LJMP` before allocating CODE. It uses the PC after the prospective two-byte instruction, including earlier contractions, and checks the bank. It recalculates local branch displacements and local long targets. Calls to unplaced areas and literal instruction operands stay long. An absolute address supplied with `-g` must be numeric. The caller is responsible for selecting the correct bank for an external CPU address. Relaxation never inserts a bank switch.

Use XH3 input and contiguous, instruction-only functions with a single public entry or a private label. Use ordinary long transfers in the selected inputs. Existing short absolute transfers, computed jumps, PC-relative tables, nonlocal relative branches, exported interior labels and external references into a selected body are unsupported. Keep inline data, fixed interior addresses and hand-counted instruction offsets out of selected functions. Debug output is unsupported and the linker suppresses relocated listings (`-u`) because the original byte columns no longer match. Use the map and linked bytes.

To measure a candidate layout that may overflow, use `sdld -nf candidate.lk` with `-c51-measure`, the same selections, bases and imports, then the input object and `-e`. Omit image, map, memory summary and listing options. This prints estimates on standard output and stops before allocation. It cannot prove that areas are disjoint or that the link is valid. A real link checks the contracted sizes, exclusive limits and collisions as usual.

```text
C51 size C51F_twice 00b3f9 6 4 00b3fd fits
C51 transfer C51F_twice 00b3f9 00b3f9 ACALL 00b391 C51L_sections.adjust same-page
C51 transfer C51F_twice 00b3fc 00b3fb AJMP 00b391 C51L_sections.adjust same-page
```

Both the estimate and a normal link map give the hexadecimal base, decimal original and final lengths, hexadecimal exclusive limit (zero when absent), and fit for each selection. Each transfer row gives the old and new sites, final instruction, destination, symbol or area, and reason. An unresolved placement is shown as `------`. The ordinary `C51 function` rows in a real map contain the allocated lengths.

### Shared suffix entries

Two public C definitions can have different argument lists and still end with the same instructions. For the [two ordered stores](#two-ordered-xdata-stores), the entire body of `publish` matches the last ten bytes of `pair`. Give the linker permission to share exactly that suffix. In a link of the [store fixture](sdcc/support/keil/stores.c) with a definition of `active` at 2beeh, use the following options.

```sh
-Wl-bC51F_pair=0xbb13:0xbb21 -Wl-c51-suffix=C51F_publish:C51F_pair \
    -Wl-c51-suffix=C51F_active_low:C51F_pair
```

The syntax is `-c51-suffix=ENTRY:OWNER` in an ASlink command file. Compile all the definitions with `--function-sections`. Pin the owner and leave each entry unpinned, or give the entry the exact matching base and sufficient space. The linker derives bb17h from the end of the fourteen-byte owner and the ten-byte suffix. The optional second selection gives the nine-byte `active_low` entry at bb18h. Every entry keeps its own symbol and calling convention. Calls and callback tables refer to their normal C names.

```text
C51 suffix 00bb18 000009 C51F_active_low C51F_pair
C51 suffix 00bb17 00000a C51F_publish C51F_pair
C51 function 00bb17 000000 C51F_publish stores _publish
C51 function 00bb13 00000e C51F_pair stores _pair
C51 function 00bb18 000000 C51F_active_low stores _active_low
```

Each suffix row gives the start and shared length in hexadecimal. The ordinary area lengths of the suffixes, including `l_C51F_publish`, are zero because only the owner allocates and emits bytes. The linker checks each entry against the full owner. It requires a proper suffix in the same CODE window starting on an instruction boundary, with matching instructions and relocation expressions. Even references to different symbols currently assigned the same address fail the check. List each entry once against its final owner. A suffix cannot own another suffix. All these definitions keep their original widths and cannot also be selected for relaxation. The [input restrictions](#link-time-relaxation) apply to all definitions. Other callers can still use relaxation. Without the suffix option the normal overlap check rejects overlapping placements.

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

ASlink checks explicit `ACALL` and `AJMP` relocations against the 16-bit PC after the two-byte instruction. At d7fdh the page starts at d000h. At d7feh and d7ffh it starts at d800h. At fffeh the PC wraps to 0000h. A direct transfer between different physical windows is invalid even when both CPU addresses share a page. The check applies to MCS-51 links with or without function areas. A failed short transfer reports a page relocation error. Use a long transfer when the target may be outside that page.

### Accumulator reads, byte expressions and tail calls

```c
__sfr __at(0xe0) sampled;
extern void sample_status(uint16_t index);

uint8_t from_acc(void) __keil
{
    sample_status(12);
    return sampled;
}

extern uint8_t step(uint8_t n) __keil __acall;
uint8_t start_step(void) __keil { return step(0); }
```

The direct byte SFR at e0h is the accumulator. Its name is immaterial. The compiler uses the one-byte register encoding for that read. Only use this interface if the callee guarantees a byte in ACC. When reading a field through a generic pointer, prefer the typed form in the next section.

```asm
_from_acc:
    mov  dptr,#0x000c
    lcall _sample_status
    mov  r7,a
    ret

_merge:
    mov  a,r7
    anl  a,#0xf8
    orl  a,r5
    mov  r7,a
    ret

_start_step:
    clr  a
    mov  r7,a
    ajmp _step
```

With optimization, `merge` above uses ACC and the two incoming byte registers, leaving R6 intact. The compiler can accumulate a single-use chain of byte additions, ANDs, ORs and XORs. A direct tail call with matching C51 results can pass the result straight to the caller. `__acall` allows `AJMP` in that position with the same page check. For a long tail call, `return combine(3, 9, 0);` loads zero into R3 via ACC, 9 into R5 and 3 into R7, then jumps with `LJMP`. Live arguments move before the literal loads.

```c
extern uint8_t read_at(byte_ptr p) __keil;
uint8_t forwarded(byte_ptr p) __keil { return read_at(p); }
uint8_t swapped(uint8_t a, uint8_t b) __keil { return merge(b, a); }
```

For matching direct calls the optimizer forwards the incoming register values without allocating a second copy. `forwarded` consists of just `LJMP _read_at`, preserving the original triple. `swapped` can use `MOV A,R5`, `XCH A,R7` and `MOV R5,A` before the jump. The exchange works in every PSW bank.

```c
__bit same(uint8_t a, uint8_t b) __keil { return a == b; }
```

Byte equality can use `XRL A,Rn` and `JNZ` after placing the other operand in ACC. The register operand follows PSW. A direct `CJNE A,direct` comparison against a fixed DATA register cell would break this property in other banks. `same` sets carry on equality and clears it on inequality. The regression suite checks both outcomes and compares two words that differ in just their high or low byte.

### Passing callbacks by name

Pass a near function directly or use `&function`. Both forms identify a two-byte CODE address. The linker fills in the high and low bytes of each address, and the caller loads them into the active register bank.

```c
typedef void (*callback)(void);
extern void started(void);
extern void service(void);
extern void finished(void);
extern void remember(callback, callback, callback) __keil __keil_entry(0x2350);

void install_handlers(void)
{
    remember(started, service, finished);
}
```

With `--model-large --stack-auto --fomit-frame-pointer --opt-code-size --keil-data`, the [example](sdcc/support/keil/forward.c) takes 15 bytes. The [test](sdcc/support/keil/extended.py) links the callbacks at 715bh, 829ch and 93adh respectively.

```asm
    mov  r2,#0x93
    mov  r3,#0xad
    mov  r4,#0x82
    mov  r5,#0x9c
    mov  r6,#0x71
    mov  r7,#0x5b
    ljmp _remember
```

The first parameter occupies R6:R7, the second R4:R5 and the third R2:R3. The caller needs no stack space for these arguments. If a sibling argument already uses one of those registers, the compiler moves it before loading the constant addresses. A single-use local copy or a same-width function pointer cast can retain the symbolic address. A cast does not adapt a callback's calling convention.

The simulator checks the three words on entry in all four PSW banks, including a callback selected at run time and one read through a volatile XDATA slot. `--no-peep` keeps the original argument sequence.

### Forwarding arguments before further work

When a C51 function passes its incoming arguments straight to a second C51 function, it can leave them in the active register bank and continue after the call. For example, these three near CODE addresses arrive in R6:R7, R4:R5 and R2:R3.

```c
typedef void (*callback)(void);
extern void remember(callback, callback, callback) __keil __keil_entry(0x2350);
volatile __xdata __at(0x4286) uint8_t ready;

void install(callback a, callback b, callback c) __keil
{
    remember(a, b, c);
    ready = 1;
}
```

With `--model-large --stack-auto --fomit-frame-pointer --opt-code-size --keil-data`, the linked body takes ten bytes. A separately placed C function can supply the address of `remember` through ordinary relocation instead of `__keil_entry`.

```asm
    lcall _remember    ; 12 23 50
    mov   dptr,#_ready ; 90 42 86
    mov   a,#1         ; 74 01
    movx  @dptr,a      ; f0
    ret                ; 22
```

The optimizer skips both sets of byte swaps, saving 18 bytes for these three words. This also works with matching named register groups. The first direct call must take each incoming value in its original registers, return `void`, and have no live registers across it. Each argument must be used only for this call. If the caller uses `a` again, the compiler keeps the required copy. Register permutations, stack parameters and `--no-peep` use the usual argument handling for continuing calls. The [test](sdcc/support/keil/forward.c) runs in each PSW bank with a callee that overwrites all eight active registers.

### Forwarding ACC with a tagged pointer

The [byte writer](sdcc/support/keil/pass.c) receives a generic pointer in R3:R2:R1 and a byte in ACC. The existing store routine takes both in the same registers. Declare the XDATA slot once and return its address by name. The caller gets the slot address in DPTR even if the store changed the pointer held there.

```c
#include <stdint.h>
typedef volatile uint8_t *byte_ptr;
typedef byte_ptr volatile __xdata *slot_ptr;
__xdata __at(0x0a67) byte_ptr volatile output;

extern void put_byte(byte_ptr p, uint8_t value)
    __keil __keil_regs(VOID, R321, ACC) __keil_entry(0x203a);

slot_ptr writer(byte_ptr p, uint8_t value) __keil __keil_regs(DPTR, R321, ACC)
{
    put_byte(p, value);
    return &output;
}

slot_ptr zero(byte_ptr p) __keil __keil_regs(DPTR, R321)
{
    put_byte(p, 0);
    return &output;
}
```

With `-mmcs51 --model-large --stack-auto --std-sdcc11 --keil-data --opt-code-size --fomit-frame-pointer --function-sections`, the two functions take seven and eight bytes independently. To [share the suffix](#shared-suffix-entries), pass `-Wl-bC51F_zero=0x57b4:0x57bc -Wl-c51-suffix=C51F_writer:C51F_zero` at link time. The existing routine at 203ah must be present in common CODE. Only the eight bytes below occupy the selected interval.

```asm
_zero:                         ; 57b4
    clr   a                    ; e4
_writer:                       ; 57b5
    lcall _put_byte            ; 12 20 3a
    mov   dptr,#_output        ; 90 0a 67
    ret                        ; 22
```

The compiler checks the original register assignments before it saves ACC, B or DPTR. It can leave these inputs in place for the direct call above when there is no stack frame or critical prologue. A separate byte literal in ACC is allowed. Zero uses `CLR A` and a nonzero byte uses `MOV A,#n`. The store may overwrite all argument registers. A live argument, a changed register assignment or a frame that needs ACC still gets the normal input handling. Explicit `__preserves_regs` saves and restores remain in effect. When testing all register banks with a frame pointer, keep `_bp` outside the banks, for example with `--data-loc 0x30`.

## C51 register helpers for typed pointers

Add `--keil-helpers` to select short calls to the register primitives in [keil_slots.asm](sdcc/device/lib/mcs51/keil_slots.asm). This option defines `__SDCC_KEIL_HELPERS` and implies `--keil-generic-pointers`. Combine it with `--keil-data` for high-first words. It selects the same libraries and object layout marker as the corresponding data option. The compiler selects the calls inside `__keil` functions. Ordinary SDCC code generation handles expressions outside the matched forms.

### Copying and returning a slot

```c
typedef struct {
    byte_ptr mapping;
    uint8_t count;
} settings;

volatile __xdata __at(0x4710) settings incoming;
byte_ptr volatile __xdata __at(0x47fe) mapping;
volatile __xdata __at(0x4720) uint8_t published;
volatile __sbit __at(0x27) request;
volatile __sbit __at(0x28) pending;

__bit publish(void) __keil
{
    mapping = incoming.mapping;
    published = incoming.count;
    pending = request;
    arm();
    return 1;
}

byte_ptr snapshot(byte_ptr volatile __xdata *src) __keil
{
    byte_ptr p = *src;
    mapping = p;
    return p;
}
```

The optimized `publish` takes 28 bytes with the page-local declaration of `arm` shown earlier. The first two calls use the full address range. The count is read only after the pointer store finishes.

```asm
    mov  dptr,#_incoming
    lcall __keil_gptrload
    mov  dptr,#_mapping
    lcall __keil_gptrstore
    mov  dptr,#(_incoming + 3)
    movx a,@dptr
    mov  dptr,#_published
    movx @dptr,a
    mov  c,_request
    mov  _pending,c
    acall _arm
    setb c
    ret
```

`snapshot` starts with `MOV DPL,R7` and `MOV DPH,R6` for the two-byte slot address. The loader returns the three-byte snapshot in R3, R2 and R1. The store preserves it for the return. A getter can also use `return mapping;` or `return *src;` and a setter can use `mapping = p;` or `*dst = p;`.

### Writing through a slot and returning its address

The [byte store example](sdcc/support/keil/slotbyte.c) uses two different pointer types. `stage.reply` is a three-byte generic pointer. `&stage.reply` is the two-byte XDATA address of that pointer. The caller can use the address to reload the slot after the write.

```c
typedef volatile uint8_t *byte_ptr;
struct packet { uint8_t header[7]; byte_ptr reply; };
volatile __xdata __at(0x46f8) struct packet stage;

byte_ptr volatile __xdata *begin_reply(void) __keil __keil_regs(DPTR)
{
    *stage.reply = 0xa7;
    return &stage.reply;
}
```

With `--keil-helpers` and size optimization the function takes 15 bytes.

```asm
    mov   dptr,#(_stage + 7)
    lcall __keil_gptrload
    mov   a,#0xa7
    lcall __keil_gptrputbyte
    mov   dptr,#(_stage + 7)
    ret
```

The loader reads 46ffh, 4700h and 4701h once each before the store. If the initial bytes are `01 47 00`, the write changes the slot to `01 a7 00`. R3:R2:R1 still hold the original pointer. DPTR returns 46ffh and R6:R7 survive. To use a particular writer, declare it with `__keil __keil_regs(VOID, R321, ACC) __keil_entry(0x2350)` and call `write_byte(stage.reply, 0xa7)` as in `with_entry`.

The compiler selects this pair of helpers for a single-use pointer loaded from a directly addressable XDATA slot, followed by a literal byte store and either the function exit or a constant return. The optimized `void` function `mark` ends in `LJMP __keil_gptrputbyte` and takes 11 bytes. DPTR then holds the destination address. An immediate DPTR result needs only one load when all return paths supply constants or fixed addresses. A function like `choose` with a live pointer on another path keeps the common register transfer.

### Overlapping slots

For ranges that may partially overlap, use the declarations in [`<mcs51/keil.h>`](sdcc/device/include/mcs51/keil.h). They take byte ranges in XDATA, destination first, and work with either data mode. They do not require `--keil-helpers`. The [implementations](sdcc/device/lib/mcs51/keil_moves.asm) read every source byte before the first store, including when the addresses are identical.

```c
#include <mcs51/keil.h>
volatile __xdata uint8_t window[12];

void *shift_slot(void) __keil
{
    return _keil_gptrmove(&window[3], &window[2]);
}
```

For `window[2..5]` initially `01 43 fe 00`, the final bytes are `01 01 43 fe` and the result is the original pointer to XDATA 43feh. The selector travels unchanged, even if unknown. Neither address is followed as a generic pointer. The caller passes the destination in R6:R7 and the source in R4:R5. The library executes

```asm
__keil_gptrmove:
    mov  dpl,r5
    mov  dph,r4
    lcall __keil_gptrload
    mov  dpl,r7
    mov  dph,r6
    ljmp __keil_gptrstore
```

| Call | Reads, then writes | C result and registers at the library return |
| --- | --- | --- |
| `_keil_gptrmove(dst, src)` | Three bytes to three bytes | Original generic pointer in R3:R2:R1 |
| `_keil_wordmove(dst, src)` | Two high-first bytes to two bytes | Original word in R6:R7, R2:R1 also hold the word |
| `_keil_descmove(dst, src)` | Length followed by three pointer bytes, writes only the pointer | Length in R7 and R0, pointer in R3:R2:R1 |

All three leave DPTR on the final destination byte and ACC holding that byte. B and the arithmetic flags survive. Parity follows ACC. Subsequent C instructions can change those registers. These operations preserve volatile access order and allow overlap within the specified ranges. They provide no interrupt exclusion.

### Reading a field through the incoming pointer

```c
typedef struct {
    uint8_t prefix[3];
    struct { uint8_t reserved[2], flags; } header;
} packet;

typedef volatile packet *packet_ptr;
packet_ptr volatile __xdata visible;

uint8_t flags(packet_ptr p) __keil
{
    return p->header.flags;
}

uint8_t publish_flags(packet_ptr p) __keil
{
    visible = p;
    return p->header.flags & 0x7f;
}
```

The two constant offsets become a single displacement of five. `flags` takes eight bytes. `publish_flags` uses the pointer still in the incoming registers. Reading `visible->header.flags` instead would request another volatile slot read.

```asm
_flags:
    mov  dptr,#0x0005
    lcall __keil_gptrgetoff
    mov  r7,a
    ret

_publish_flags:
    mov  dptr,#_visible
    lcall __keil_gptrstore
    mov  dptr,#0x0005
    lcall __keil_gptrgetoff
    anl  a,#0x7f
    mov  r7,a
    ret
```

A byte read `return *p;` with no displacement calls `__keil_gptrgetbyte`. A store `*p = value;` loads ACC from the value argument and can tail-jump to `__keil_gptrputbyte`. Setters can take their pointer first or second.

With both `--keil-data` and `--keil-helpers`, the earlier `count` and `update` use the following common address calculation followed by their respective access. Crossing a low-byte boundary changes R2 and leaves the selector in R3 intact.

```asm
    mov  a,#4
    add  a,r1
    mov  r1,a
    clr  a
    addc a,r2
    mov  r2,a

    ; count
    lcall __keil_gptrgetword
    mov  r6,a
    mov  r7,b
    ret

    ; update
    mov  a,r6
    mov  b,r7
    ljmp __keil_gptrputword
```

### Four-byte fields and ordered publication

With `--keil-data --keil-helpers`, the following declarations describe a value at offset four and a flag at offset three. Put the four-byte argument first so it occupies R4 through R7 and leaves R3, R2 and R1 for the pointer.

```c
typedef struct {
    uint8_t header[2];
    struct {
        uint8_t type, ready;
        uint32_t serial;
    } item;
} event_record;

uint32_t read_serial(const volatile event_record *p) __keil
{
    return p->item.serial;
}

void publish_serial(uint32_t n, volatile event_record *p) __keil
{
    p->item.serial = n;
    p->item.ready = 1;
}
```

The getter uses the C51 return registers directly. The setter keeps the base pointer available across both writes. Its optimized body takes 14 bytes, including the final jump.

```asm
_read_serial:
    mov  dptr,#4
    ljmp __keil_gptrgetlongoff

_publish_serial:
    mov  dptr,#4
    lcall __keil_gptrputlongoff
    mov  dptr,#3
    mov  a,#1
    ljmp __keil_gptrputoff
```

For a base at XDATA 43feh and a serial of 8c61ed39h, the test observes writes of `8c 61 ed 39` at 4402h through 4405h, followed by `01` at 4401h. The compiler folds a shared subobject address into each displacement. It can select this sequence when the body consists solely of field stores through the same received pointer, with up to one incoming byte or four-byte integer followed by constant byte stores. The library reads and writes the four bytes in address order. The no-offset forms `return *p;` and `*p = n;` use `__keil_gptrgetlong` and `__keil_gptrputlong`.

### Post-update and helper contracts

```c
byte_ptr advance_slot(void) __keil { return mapping++; }
byte_ptr advance_at(byte_ptr volatile __xdata *src) __keil { return (*src)++; }
```

`advance_slot` emits `MOV DPTR,#_mapping`, `MOV B,#1`, `CLR A` and `LJMP __keil_gptrpost`. The helper reads the selector and the old low byte, writes the new low byte, then reads and updates the high byte. It returns the original pointer. A raw helper test adds 0001h to the address in `7e ff ff` and gets `7e 00 00` in memory, the old triple in registers and carry set. This test exercises 16-bit machine wrap directly. Keep C pointer arithmetic within the permitted array bounds.

The ASxxxx symbols below are exact. The installed libraries supply implementations. A fixed-address link may bind individual imports to existing CODE entries with matching contracts. Check the target's register effects and bus transactions before substituting a helper. R1 through R3 refer to the active register bank.

| Import | Inputs | Outputs and effects of the supplied implementation |
| --- | --- | --- |
| `__keil_gptrload` | DPTR points to XDATA slot | R3, R2, R1 receive selector, high and low. ACC holds low. DPTR advances two |
| `__keil_gptrstore` | DPTR points to XDATA slot, R3, R2, R1 supply value | Writes in slot order, preserves triple, ACC holds low. DPTR advances two |
| `__keil_gptrgetoff` | R3, R2, R1 and unsigned byte displacement in DPTR | ACC receives byte. DPTR holds effective address, B holds selector, arithmetic flags change |
| `__keil_gptrputoff` | R3, R2, R1, displacement in DPTR, byte in ACC | ACC holds byte. DPTR holds effective address, B holds selector, arithmetic flags change |
| `__keil_gptrgetlong` / `__keil_gptrgetlongoff` | R3, R2, R1, displacement in DPTR for the offset form | R4 through R7 receive the value high first. DPTR points to the fourth byte, ACC holds low, B holds selector |
| `__keil_gptrputlong` / `__keil_gptrputlongoff` | R3, R2, R1, high through low in R4 through R7, displacement in DPTR for the offset form | Four bytes written in order. DPTR points to the fourth byte, ACC holds low, B holds selector |
| `__keil_gptrgetbyte` / `__keil_gptrputbyte` | R3, R2, R1 and ACC for a store | ACC holds byte, DPTR holds address and B holds selector |
| `__keil_gptrgetword` | R3, R2, R1 | ACC receives high and B low. DPTR advances to second byte |
| `__keil_gptrputword` | R3, R2, R1 and high in ACC, low in B | High then low written. ACC holds low, B holds selector, DPTR points to second byte |
| `__keil_gptrpost` | DPTR points to XDATA slot, byte delta high in ACC and low in B | Old triple in R3, R2, R1, delta high in R0, new high in ACC, DPTR on high, B unchanged, flags from final addition |

The supplied field primitives leave the triple intact. Offset primitives change arithmetic flags. A preceding field calculation can change R2 and R1. The post-update is the explicit exception to increasing-address slot writes. Disable `--keil-helpers` when that sequence is unsuitable for the target.

## Memory overlays

Use `--keil-overlays` when compiling the application and its interrupt handlers. It defines `__SDCC_KEIL_OVERLAYS`, replaces SDCC's local OSEG pass with link-time allocation and works independently of the pointer layout. The compiler collects automatic variables and ordinary memory parameters into one frame per function and memory space. A frame is the storage that must remain live during one invocation. A caller can keep its locals across nested calls. Two functions called in sequence can reuse storage.

```c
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
```

[Ordinary locals](sdcc/support/keil/ordinary.c) need no annotations. The examples use `volatile` to force observable loads and stores. Register-only locals need no RAM. The memory model controls the default space. Explicit `__data`, `__idata` and `__xdata` locals can participate in the same link. Static locals, globals, absolute objects, PDATA, bits, stack variables and `__keil_params` blocks keep their own placement.

### Reproducing the map

Build the complete fixture from the repository root in an empty output directory. It also includes a nested call, a timer ISR, private functions with the same name, a static counter, a fixed block with scratch bytes and an initialized global.

```sh
src="$PWD/sdcc/support/keil"
mkdir -p overlay-test
cd overlay-test
set -- -mmcs51 --model-large --std-sdcc11 --keil-data --opt-code-size --keil-overlays
"$prefix/bin/sdcc" "$@" -c "$src/overlays.c"
"$prefix/bin/sdcc" "$@" -c "$src/neighbors.c"
"$prefix/bin/sdcc" "$@" --xram-loc 0x4100 --idata-loc 0x80 -o app.ihx overlays.rel neighbors.rel
grep '^C51 ' app.map
```

The `frame` rows list space, base and length in hex, group number in decimal, module and function, then the allocation decision. The `slot` rows locate individual variables. With the command above the map includes

```text
C51 frame X 4118 000e 1 overlays:_parent separate
C51 frame X 4126 000a 2 overlays:_left shared
C51 frame X 4126 000a 2 neighbors:_right shared
C51 frame X 4130 0003 9 overlays:_tick interrupt
C51 frame X 4133 0003 10 neighbors:_nested separate
C51 DATA frames 22 bytes, allocated 18, saved 4
C51 IDATA frames 22 bytes, allocated 18, saved 4
C51 XDATA frames 43 bytes, allocated 33, saved 10
```

Both references to `_left_PARM_2` and `_right_PARM_2` resolve to `MOV DPTR,#0x4126` (`90 41 26`). Both `local[0]` accesses use `MOV DPTR,#0x412c` (`90 41 2c`) followed by a `MOVX` load or store. The two functions also share four bytes at DATA 2eh and four at IDATA 80h. The total for these frames drops from 87 bytes to 69. Addresses and group numbers depend on the linked units, sizes and order.

### How the linker decides

* The assembler keeps the optimized call graph, function scope, callback references and frame sizes in the object. The linker includes extracted archive members and checks that each frame matches its slots. Within each space the linker considers larger frames first. Every member of a group must have the same known foreground root. No member may call any other member, even transitively.
* Interrupt handlers and their callees, callback targets and their callees, reentrant subtrees, and functions with ambiguous roots get separate storage. An indirect call, inline assembly or unknown callee prevents sharing for the caller and its ancestors. An interrupt with such a path disables sharing throughout the link. Calls from unmarked objects make the referenced entry a possible callback.
* A known recursive path through a fixed frame or a known interrupt reentry into it fails the link. Use `__reentrant` or `--stack-auto` for recursive locals and check the stack budget. A fixed parameter block still has a single instance. Supplying a second simultaneous call to that block is unsafe even with stack locals.
* The linker reserves the four active register banks, the configured bank marker, absolute RAM declarations, internal bytes containing fixed bits and fixed argument blocks. DATA and IDATA share a physical allocation map. XSEG and XISEG each need a contiguous range so startup clearing and initialization skip the reserved holes. If a range does not fit, the link fails.

Include all interrupt paths and fixed allocations in the link. Check external assembly, absolute calls, callbacks constructed from numeric addresses and concurrent entry points separately. They can hide calls or RAM use from the graph. The [simulator checks](sdcc/support/keil/overlays.py) exercise the linked examples and failure cases.

### Register banks and stack frames

The frame pointer is a DATA object even when locals use the stack. In the small model with `--stack-auto` and a frame pointer, the [combined example](sdcc/support/keil/combined.c) places `_bp` at 08h by default. That is also R0 of register bank 1. An IDATA store starting at 05h can overwrite it on its fourth byte. In this example `--keil-overlays` reserves 00h through 1fh and moves `_bp` to 20h. To keep ordinary DATA outside the bit-addressable area as well, use `--data-loc 0x30`. Check the map for `_bp`, absolute objects and the stack before exercising register aliases.

### Fixed cells in functions with stack frames

A named IDATA or PDATA object keeps its own address while a function allocates locals or pushes arguments. This applies in all MCS-51 builds, including `--stack-auto --fomit-frame-pointer`. The correction is independent of `--keil-iram-addresses`, which controls conversions to integer addresses.

```c
volatile __idata __at(0xc0) uint8_t cell;

uint8_t save_byte(uint8_t value)
{
    volatile uint8_t held = value;
    cell = held;
    return cell;
}
```

With `-mmcs51 --model-large --stack-auto --fomit-frame-pointer --std-sdcc11 --opt-code-size` the [byte and word test](sdcc/support/keil/frame_cells.c) emits this code for the byte.

```asm
_save_byte:
    inc  sp
    mov  r7,dpl
    mov  r0,sp
    mov  @r0,ar7
    mov  r0,sp
    mov  r1,#_cell
    mov  a,@r0
    mov  @r1,a
    mov  r0,#_cell
    mov  dpl,@r0
    dec  sp
    ret
```

R0 first addresses the local through SP. The store uses R1 at c0h and the final read uses R0 at c0h. Older builds could subtract the one-byte frame size from both symbol loads, so the function returned the expected value while writing bfh. The tests watch actual accesses and check a word in a four-byte frame too. With `--xstack`, the [paged test](sdcc/support/keil/frame_page.c) keeps the stack local at 1240h and accesses the PDATA object at 12c0h using `MOVX`.

The [register-byte test](sdcc/support/keil/frame_bank.c) copies a fixed byte through an eleven-byte frame. For a one-byte object at a physical R0 or R1 location in any register bank, directly addressing that byte avoids loading its own address into it. For instance, with `-DCELL=1`, `MOV @R0,_cell` saves the original byte at 01h. With `-DCELL=0`, the compiler chooses R1 for the stack destination when both pointer registers are free. The object keeps its declared pointer type. This does not reserve a register for the duration of a function. Keep bank selection and the lifetime of overlapping register values explicit.

### Preserving live pointers across an indirect store

A byte local can stay on the internal stack while a second pointer selects its destination. In the [store test](sdcc/support/keil/pointer_store.c), both `state.buffer` and `state.mark` remain live after the assignment.

```c
sample(&value, &state);
state.buffer[2] = value;
state.buffer[3] += state.buffer[2];
advance(&state.mark);
```

For an IDATA buffer, one large-model build with `--stack-auto --fomit-frame-pointer --opt-code-size --keil-data --no-peep` computes the destination in ACC and emits the following instructions. The offset of `value` depends on frame layout.

```asm
push ar0
mov  r0,acc
push ar1
mov  r1,sp
dec  r1
dec  r1
mov  a,@r1
mov  @r0,a
pop  ar1
pop  ar0
```

R0 holds the destination and R1 reads the stack byte. The compiler releases the source first so each register receives its own saved pointer. PDATA uses `MOVX @R0,A` for the store. The simulator checks the returned mark (45h), destination bytes (45h and 51h), the two guard bytes and SP.

This correction applies to DATA, IDATA and PDATA stores in ordinary MCS-51 builds and both C51 layouts. It also applies with `--keil-stable-stack`. Earlier compilers can exchange live pointers when both registers are borrowed. Rebuild affected objects and check their linked callers before adopting them. A matching section size alone cannot identify the correct restore order.

### Reproducible internal stack slots

Add `--keil-stable-stack` when compiling MCS-51 units whose internal stack layout must be repeatable across installation paths. It works with `--stack-auto` or an individual `__reentrant` function and is independent of pointer encoding. The default allocator visits symbols in host pointer order. A different compiler installation path can change that order, the length of the instructions addressing the frame and the locations of following functions.

Even an edit inside an inactive `#ifdef` in a shared header can change the preprocessor's line markers and the default stack order. In one measured build, `sp` moved from `_bp + 1` to `_bp + 3`, `pc` moved from `_bp + 2` to `_bp + 1` and the generated code grew by seven bytes. Compiling both revisions with `--keil-stable-stack` produced byte-identical objects.

To investigate a change in layout, run `sdcc -E` with the original build flags on both revisions. If the active C lines match, compare the `Allocated to stack` comments in the assembly and the assembled objects, including objects of equal size. Rebuild both revisions with `--keil-stable-stack` as a control.

With this option each lexical block numbers its surviving locals and spills in the order the compiler adds them to its stack segment. Allocation still removes register-only values. The parent block precedes nested blocks, and siblings still share space. Ordinary C declarations suffice.

```c
void save(uint8_t value, uint16_t address) __reentrant
{
    volatile uint8_t sp = value;
    volatile uint16_t pc = address;
    volatile uint8_t bytes[3];
    /* Use the saved values and temporary buffer. */
}
```

In the [complete example](sdcc/support/keil/stack.c) compiled with `-mmcs51 --model-large --stack-auto --std-sdcc11 --opt-code-size --keil-data --keil-stable-stack`, the address argument starts at `_bp - 4`. The locals start at `_bp + 1`, `_bp + 2` and `_bp + 4`. The first store uses `MOV R0,_bp`, `INC R0`, `MOV @R0,AR7`. The three-byte child and five-byte sibling both start at `_bp + 7`. The child's inner word starts at `_bp + 10`. The prologue reserves eleven bytes with `ADD A,#0x0b`. The simulator checks the addresses, live values and stack pointer after both calls.

The option leaves stack arguments, external stack allocation and [linker overlays](#memory-overlays) alone. It makes no fixed-offset promise across source or optimization changes. Keep previously measured recipes on their original settings until you have checked sizes, placement and behavior with the new option.

## Combining all five features

The [combined test](sdcc/support/keil/combined.c) exercises the complete call sequence in three CODE banks. Run `check.py` to execute it on the simulated 8052. To inspect the large-model assembly and map separately, start in the repository root with `prefix` set as in [Building and testing](#building-and-testing).

```sh
src="$PWD/sdcc/support/keil"
mkdir -p combined-test
cd combined-test
"$prefix/bin/sdcc" -mmcs51 --model-large --std-sdcc11 --opt-code-size \
    --keil-data --keil-helpers --keil-overlays --xram-loc 0x49fb \
    --keil-banks 0x90,0x30,0x8000,0x1800,0x35,0x80 \
    -o combined.ihx "$src/combined.c"
grep '^C51 ' combined.map
```

The simulator enters `submit` in bank 1 with a return address on the stack. Its two sequential calls to `left` and `right` share six bytes at 4a08h. The caller keeps its own array at 4a13h. The central expressions are

```c
previous = _keil_gptrmove(&slots[1], &slots[0]);
trace[0] = work(previous, &input, 0xabcd, finish);
```

1. At 42feh, the overlapping move changes `01 46 15 ee` to `01 01 46 15`. The original pointer to XDATA 4615h reaches `work` in R3:R2:R1.
2. The caller and bank 2 callee together fill the fixed block at 49fch with `01 46 15 01 46 39 ab cd 18 00`. The final word is the common entry for `finish`. The last two reserved bytes remain untouched.
3. The direct word store writes `ab cd` at 48ffh and 4900h and sets carry. The callback enters bank 3 and returns `59h + 3` in ACC. Adding the saved byte 42h yields 9eh in R7. The test checks the selector and marker in banks 2, 3, 2 and 1, then checks the original caller's bank and the result computed from the two surviving locals.

## Integration limits

The [independent fixtures](sdcc/support/keil/) check actual bytes and the ordered accesses. The snapshot test covers identical and disjoint slots. Another test stores through a pointer that aliases the destination slot's low byte and requires reloading the slot before the next read. Use [byte-range moves](#overlapping-slots) for overlapping slots. Keep explicit handling for special hardware register layouts and sequences whose observable side effects go beyond ordinary C operations. Check the generated code when an interrupt can intervene between bytes. The tests do not certify arbitrary library calls, device-specific bank-switch hardware, exact instruction counts or whole firmware images.
