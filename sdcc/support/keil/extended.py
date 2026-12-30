"""Cross-unit tests for the opt-in C51 assembler, linker and runtime."""
from pathlib import Path
import re
import shutil
from check import HERE, check_events, compile_objects, dump, expect, run, simulate, symbols


def check_blocks(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, flags, ("blocks", "submit"))
    expect((cwd / "submit.rel").read_text().splitlines().count(";!C51 reserve I 64 5"),
           1, "one reservation for direct and indirect calls to the same block")
    base = 0x52fb
    block = bytes.fromhex("01 47 32 01 41 ab 24 d5") + addr["completed"].to_bytes(2, "big")
    # Inspect the registers and slots before a single callee instruction.
    out = simulate(cwd, sim, [f"break {addr['send']}", "step 30000",
                              "dump /h iram 1 3 3", "dump /h xram 0x52fe 0x5304 7"])
    expect(dump(out, 1, 3), block[0:3][::-1], "R1:R2:R3 on entry")
    expect(dump(out, base+3, 7), block[3:], "caller stores")
    # The caller writes exactly seven bytes, then the callee saves the triple.
    check_events(cwd, sim, addr["before"], addr["send"],
                 [("write", base+i) for i in range(3, 10)], range(base, base+3))
    check_events(cwd, sim, addr["send"], addr["after"],
                 [("write", base+i) for i in range(3)] + [("read", base+i) for i in range(3)])
    # The same prefix width can require a different order, or no stores.
    for name, start, suffix, homes in [("schedule", 0x57fc, range(7, 12), range(7)),
                                       ("reverse", 0x5900, range(5, 7), (3, 4, 0, 1, 2)),
                                       ("nohome", 0x5940, range(5, 9), ())]:
        check_events(cwd, sim, addr["mixed"], addr[name],
                     [("write", start+i) for i in suffix], [start+i for i in homes])
        if homes:
            check_events(cwd, sim, addr[name], addr["stop"],
                         [("write", start+i) for i in homes], watch="w")
    check_events(cwd, sim, addr["mixed"], addr["stop"], [], range(0x5940, 0x5945))
    out = simulate(cwd, sim, [f"break {addr['stop']}", "step 30000",
                              "dump /h xram 0x52fb 0x5304 10", "dump /h xram 0x5550 0x5551 2",
                              "dump /h xram 0x6010 0x6017 8", "dump /h xram 0x4353 0x4357 5",
                              "dump /h xram 0x57fc 0x5807 12", "dump /h xram 0x5900 0x5906 7",
                              "dump /h xram 0x5945 0x5948 4", "dump /h xram 0x6020 0x6025 6",
                              "dump /h xram 0x6030 0x6031 2",
                              "dump /h iram 0x40 0x44 5", "dump /h iram 0xa0 0xa4 5"])
    cb = addr["completed"].to_bytes(2, "big")
    for entry, end, room in [("room", "full", True), ("full", "stop", False)]:
        accesses = [("write", 0x5540+i) for i in (3, 4, 5, 0, 1, 2)]
        accesses += [("read", 0x5540+i) for i in range(3)] + [("read", 0x4732)]
        if room:
            accesses += [("read", 0x5540+i) for i in range(3, 6)] + [("read", 0x41ab)]
            accesses += [("read", 0x5540+i) for i in range(3)] + [("write", 0x4732)]
        check_events(cwd, sim, addr[entry], addr[end], accesses, [*range(0x5540, 0x554a), 0x41ab])
    expect(dump(out, 0x6030, 2), bytes([1, 0]), "accepted and rejected carry results")
    expect(dump(out, 0x57fc, 12), bytes.fromhex("01 47 32 9a 87 65 43") + cb + bytes.fromhex("01 41 ab"),
           "generic pointer plus four-byte ticks and memory arguments")
    expect(dump(out, 0x5900, 7), bytes.fromhex("01 47 32") + cb + bytes([3, 12]), "reverse homes")
    expect(dump(out, 0x5945, 4), bytes.fromhex("27 15 00 00"), "reserved register prefix")
    expect(dump(out, 0x6020, 6), bytes.fromhex("ae 07 0f 5b 35 14"), "mixed call results")
    expect(dump(out, base, 10), block, "complete ten-byte block")
    expect(dump(out, 0x5550, 2), bytes([15, 1]), "final callback and carry")
    expect(dump(out, 0x6010, 8), bytes.fromhex("78 e5") * 4, "mixed and indirect calls")
    for address in (0x40, 0xa0, 0x4353):
        expect(dump(out, address, 5), bytes.fromhex("13 78 90 1f 23"), f"block {address:04x}")

    for bank in range(4):
        initial, setup = registers(bank, addr["stop"], {3: 1, 2: 0x47, 1: 0x32,
                                                         4: 0x9a, 5: 0x87, 6: 0x65, 7: 0x43})
        setup += ["set mem xram 0x4732 7", "set mem xram 0x41ab 13",
                  "set mem xram 0x5803 " + " ".join(map(str, cb)) + " 1 65 171"]
        out, _ = execute(cwd, sim, setup, addr["schedule"], addr["stop"], bank, initial,
                         ["dump /h xram 0x57fc 0x5802 7", "dump /h xram 0x5550 0x5550 1"])
        expect(dump(out, 0x57fc, 7), bytes.fromhex("01 47 32 9a 87 65 43"), "seven active registers")
        expect(dump(out, 0x5550, 1)[0], 174, "active callback")


def check_trailing(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, flags, ("trailing",))
    base, slot = 0x59fc, 0x5cff
    header = [base, base+1, base+2, 0x4801]
    data = [base+3, base+4, base+5]
    for bank in range(4):
        for long in (False, True):
            n = 0xa3 if long else 4
            initial, setup = registers(bank, addr["stop"], {})
            setup += [f"set mem xram {base} 1 0x47 0xfe 1 0x4a 0xff {n}",
                      "set mem xram 0x4801 0xfd", "set mem xram 0x4b03 0xb7"]
            reads = [base+6] + (data + [0x4b03] if long else []) + header
            reads += data if long else [base+6]
            expected = [("read", a) for a in reads] + [("write", slot)]
            check_events(cwd, sim, addr["dispatch"], addr["route"], expected,
                         [*range(slot-6, slot+10), *range(base, base+7), 0x4b03], setup)
            # Change the pointer and size before the last access. A long
            # message uses the new pointer and original size. A short one
            # uses the new size and must leave the data slot unread.
            out = simulate(cwd, sim, [*setup, f"break {addr['route']}", "break xram r 0x4801",
                                      f"pc {addr['dispatch']}", "step 5000",
                                      f"set mem xram {base+3} 1 0x49 0xb5 0xe2", "step 5000",
                                      "dump /h iram 0 31 32", "dump /h sfr 224 224 1",
                                      "dump /h sfr 128 131 4", f"dump /h xram {slot} {slot} 1"])
            stop = f"Stop at 0x{addr['route']:06x}:"
            if stop not in out or "xram[0x4801]" not in out:
                raise AssertionError(out[-1200:])
            out = out.rsplit(stop, 1)[1]
            regs = dump(out, 0, 32)
            k = bank*8
            expect(regs[:k]+regs[k+8:], initial[:k]+initial[k+8:], "inactive register banks")
            active = regs[k:k+8]
            expect((active[7], active[5], active[1:4]),
                   (0xb7 if long else 0, 0x3d, b"\xb5\x49\x01" if long else bytes(3)), "live prefix")
            expect(dump(out, slot, 1)[0], n if long else 0xe2, "outgoing byte")
            if "--keil-helpers" in flags and "--no-peep" not in flags:
                if long:
                    expect(active[6], n, "held length")
                expect(dump(out, 224, 1)[0], n if long else 0, "ACC at tail call")
                expect(dump(out, 128, 4)[1:], b"\x71\xff\x5c", "tail call SP and final DPTR")


def check_block_errors(cwd, cc, stock):
    flags = ["-mmcs51", "--model-large", "--keil-data"]
    run(cwd, cc, *flags, "-c", HERE / "blocks.c")
    run(cwd, cc, *flags, "-DREQUEST_BASE=0x52fc", "-c", HERE / "submit.c")
    message = run(cwd, cc, *flags, "-o", "app.ihx", "submit.rel", "blocks.rel", reject=True)
    if "Conflicting C51 interface for _send" not in message:
        raise AssertionError(message)
    if stock:
        message = run(cwd, Path(shutil.which(stock) or stock).absolute().with_name("sdld"), "-nf", "app.lk", reject=True)
        if "__sdcc_c51_v1" not in message:
            raise AssertionError(message)
    run(cwd, cc, *flags, "-DSPAN=9", "-c", HERE / "submit.c")
    message = run(cwd, cc, *flags, "-o", "app.ihx", "submit.rel", "blocks.rel", reject=True)
    if "Conflicting C51 interface for _push" not in message:
        raise AssertionError(message)
    # A static function with a low block must keep ordinary globals clear of it.
    (cwd / "reserved.c").write_text("""
static unsigned sum(unsigned char a, unsigned b) __keil __keil_params(5) { return a+b; }
volatile __xdata char scratch[15];
void main(void) { scratch[1] = sum(1, 2); }
""")
    run(cwd, cc, *flags, "-o", "app.ihx", "reserved.c")
    expect(symbols(cwd)["scratch"], 8, "reserved block at XDATA 5..7")
    source = (cwd / "reserved.c").read_text()
    for suffix in ("10", "10, __keil_nohome"):
        (cwd / "reserved.c").write_text(source.replace("params(5)", f"params(__xdata, 5, 1, {suffix})"))
        run(cwd, cc, *flags, "-o", "app.ihx", "reserved.c")
        expect(symbols(cwd)["scratch"], 15, "argument block including private callee scratch")


def check_indirect_blocks(cwd, cc, sim):
    """Reserve a callback's block even when the target is outside the link."""
    flags = ["-mmcs51", "--model-large", "--keil-data", "--xram-loc", "0x4000",
             "--data-loc", "0x30", "--idata-loc", "0x80"]
    # Each independently supplied routine saves R7 at the block base,
    # then reads the next byte into ACC. All end in ADD A,R7 / MOV R7,A / RET.
    for space, base, size, body in (
            ("xdata", 0x4000, 2, "90 40 00 ef f0 a3 e0"),
            ("xdata", 0x4000, 10, "90 40 00 ef f0 a3 e0"),
            ("data", 0x30, 10, "8f 30 e5 31"),
            ("idata", 0x80, 10, "78 80 ef f6 08 e6")):
        params = "0x4000" if size == 2 else f"__{space}, {base}, 1, {size}"
        memory = "xram" if space == "xdata" else "iram"
        code = " ".join(str(b) for b in bytes.fromhex(body + " 2f ff 22"))
        (cwd / "indirect.c").write_text("""
typedef unsigned char byte;
typedef byte (*dispatch)(byte, byte) __keil __keil_params(%s);
dispatch volatile __xdata __at(0x4567) active;
volatile __%s byte storage[16];
void stop(void) {}
void main(void)
{
    storage[1] = 19;
    storage[2] = active(7, 9);
    stop();
}
""" % (params, space))
        for options in ([], ["--keil-overlays", "--stack-auto", "--no-peep"]):
            run(cwd, cc, *flags, *options, "-o", "app.ihx", "indirect.c")
            addr = symbols(cwd)
            expect(addr["storage"], base + size, f"external callback reservation in {space}")
            commands = [f"set mem rom 0x2345 {code}", "set mem xram 0x4567 0x23 0x45"]
            # Startup clears all IRAM. Seed its guard bytes once main starts.
            if memory == "iram":
                commands += [f"break {addr['main']}", "step 40000", f"clear {addr['main']}"]
            commands += [f"set mem {memory} {base + 2} 1 2 3 4 5 6 7 8",
                         f"break {addr['stop']}", "step 40000",
                         f"dump /h {memory} {base} {base + size + 2} {size + 3}"]
            out = simulate(cwd, sim, commands)
            expect(dump(out, base, size + 3),
                   bytes([7, 9, *range(1, size - 1), 0, 19, 16]),
                   "callback arguments, scratch, startup and live global")

    # A constant pointer becomes a direct CALL. The function type still
    # supplies the block and the return register, even with no caller stores.
    (cwd / "constant.c").write_text("""
typedef unsigned char byte;
typedef byte (*step)(byte) __keil __keil_params(__xdata, 0x4000, 1, 10);
typedef byte (*mask)(byte) __keil __keil_regs(ACC, R7);
volatile __xdata byte storage[16];
void stop(void) {}
void main(void)
{
    storage[1] = ((step)0x2345)(15);
    storage[2] = ((mask)0x2367)(storage[1]);
    stop();
}
""")
    for options in ([], ["--keil-overlays", "--stack-auto", "--no-peep"]):
        run(cwd, cc, *flags, *options, "-o", "app.ihx", "constant.c")
        addr = symbols(cwd)
        expect(addr["storage"], 0x400a, "constant callback reservation")
        out = simulate(cwd, sim, [
            "set mem rom 0x2345 0x90 0x40 0x00 0xef 0xf0 0x0f 0x22",
            "set mem rom 0x2367 0xef 0x64 0x55 0x22",
            f"break {addr['stop']}", "step 40000", "dump /h xram 0x4000 0x400c 13"])
        mem = dump(out, 0x4000, 13)
        expect((mem[0], mem[11], mem[12]), (15, 16, 0x45), "constant callback results in R7 and ACC")


def image(cwd):
    """Decode linear addresses independently of the linker's map."""
    data = {}
    upper = 0
    for line in (cwd / "app.ihx").read_text().splitlines():
        record = bytes.fromhex(line[1:])
        expect(sum(record) & 255, 0, "Intel HEX checksum")
        expect(len(record), 5 + record[0], "Intel HEX byte count")
        if record[3] == 4:
            upper = int.from_bytes(record[4:6], "big") << 16
        elif record[3] == 0:
            start = upper + int.from_bytes(record[1:3], "big")
            for i, byte in enumerate(record[4:-1], start):
                if i in data:
                    raise AssertionError(f"overlapping HEX records at {i:06x}")
                data[i] = byte
        elif record[3] == 1:
            return data
        else:
            raise AssertionError(line)
    raise AssertionError("no HEX end record")


def registers(bank, stop, args):
    regs = bytearray((17 * n + 35) & 255 for n in range(32))
    for n, v in args.items():
        regs[bank * 8 + n] = v
    return regs, [
        "set mem iram 0 " + " ".join(map(str, regs)),
        f"set mem iram 0x70 {stop & 255} {stop >> 8}",
        "set mem sfr 0x81 0x71",
        f"set mem sfr 0xd0 {0xc2 | bank << 3}",
    ]


def execute(cwd, sim, setup, start, stop, bank, initial, extra=()):
    out = simulate(cwd, sim, [*setup, f"break {stop}", f"pc {start}", "step 10000",
                              "dump /h iram 0 31 32", "dump /h sfr 128 131 4",
                              "dump /h sfr 208 208 1", *extra])
    if f"Stop at 0x{stop:06x}:" not in out:
        raise AssertionError(f"return from {start:04x} to {stop:04x}\n{out[-1000:]}")
    # "set mem" also prints a dump. Match only observations made at
    # the return breakpoint, even for a preloaded eight-byte row.
    out = out.rsplit(f"Stop at 0x{stop:06x}:", 1)[1]
    regs = dump(out, 0, 32)
    expect(dump(out, 128, 4)[1], 0x6f, "balanced caller stack")
    expect(dump(out, 208, 1)[0] & 0x18, bank << 3, "active PSW bank")
    k = bank * 8
    expect(regs[:k] + regs[k+8:], initial[:k] + initial[k+8:], "inactive registers")
    return out, regs[k:k+8]


BANKS = "0x90,0x30,0x8000,0x1800,0x35,0x80"


def bank_chips(data, *, sparse=False):
    # Decode the chip contents from the linker's HEX. Use distinct physical
    # chips at the same PC. Only writes to the selector switch the decoder.
    chips = [
        "memory create chip page1 32768 8",
        "memory create chip page2 32768 8",
        "memory create chip page3 32768 8",
        "memory create banker sfr 0x90 0x30 rom 0x8000 0xffff",
        "memory create bank rom 0x8000 0 rom_chip 0x8000",
        "memory create bank rom 0x8000 1 page1 0",
        "memory create bank rom 0x8000 2 page2 0",
        "memory create bank rom 0x8000 3 page3 0",
    ]
    for page in (1, 2, 3):
        start = (page << 16) + 0x8000
        if sparse:
            # Write only occupied blocks of the selected chip. No rebasing
            # of scattered routines to the beginning of a window.
            for base in sorted({a & ~31 for a in data if a >> 16 == page}):
                if base < start:
                    raise AssertionError(f"code below bank window at {base:06x}")
                values = (data.get(a, 255) for a in range(base, base+32))
                chips.append(f"set mem page{page} {base-start} " + " ".join(map(str, values)))
            continue
        content = bytes(data[a] for a in sorted(data) if a >> 16 == page)
        expect(content, bytes(data[start+i] for i in range(len(content))), "contiguous window")
        for i in range(0, len(content), 32):
            chips.append(f"set mem page{page} {i} " + " ".join(map(str, content[i:i+32])))
    return chips


def check_banks(cwd, cc, sim, flags, *, scatter=False):
    pc = 0xb4ed if scatter else 0x8000
    if scatter:
        flags = [*flags, "--function-sections", "-Wl-bC51F_outer=0x1b4ed:0x1b53e",
                 "-Wl-bC51F_leaf=0x2b4ed:0x2b53e"]
    addr = compile_objects(cwd, cc, [*flags, "--keil-banks", BANKS], ("banks", "gates"))
    data = image(cwd)
    expect(addr["_c51_body_outer"], 0x10000 + pc, "outer body")
    expect(addr["_c51_body_leaf"], 0x20000 + pc, "leaf body")
    expect(addr["outer"], 0x1800, "first common gate")
    table = bytes(data[addr["table"]+i] for i in range(4))
    expect(table, addr["leaf"].to_bytes(2, "big") + b"\x23\x45", "CODE callbacks")
    chips = bank_chips(data, sparse=scatter)
    chips.append("set mem rom 0x2345 0x0f 0x22")  # existing INC R7 / RET entry
    for bank in range(4):
        x = (5 - 7*bank) & 255
        page = 1 + bank
        latch = 0x80 | ((3 - bank) << 4) | page
        old = 0x64 + bank
        initial, setup = registers(bank, addr["stop"], {7: x})
        setup += [f"set mem sfr 0x90 {latch}", f"set mem iram 0x35 {old}"]
        out, regs = execute(cwd, sim, chips + setup, addr["exercise"], addr["stop"], bank, initial, [
            "dump /h xram 0x5330 0x533d 14", "dump /h xram 0x5327 0x5328 2",
            "dump /h iram 0x35 0x35 1", "dump /h sfr 0x90 0x90 1"])
        first, second = 0x90 | page, 0xa0 | page
        expect(dump(out, 0x5330, 14), bytes([
            first, 0x42, first, 0x5b, second, 0x83, (x+5) & 255, first, 0x5b,
            first, 0x42, latch, old, (x+26) & 255]), "nested physical and logical banks")
        expect(dump(out, 0x5327, 2), b"\x23\x45", "fixed callback address")
        expect(dump(out, 0x35, 1)[0], old, "restored marker")
        expect(dump(out, 0x90, 1)[0], latch, "restored selector")
        expect(regs[7], (x+28) & 255, "nested return and two bound calls")
        out, regs = execute(cwd, sim, chips + setup, addr["gated"], addr["stop"], bank, initial,
                            ["dump /h iram 0x35 0x35 1", "dump /h sfr 0x90 0x90 1"])
        expect((regs[7], dump(out, 0x35, 1)[0], dump(out, 0x90, 1)[0]),
               (x ^ 0x2c, old, latch), "ACC argument and result across a gate")
        out, regs = execute(cwd, sim, chips + setup + [f"set mem sfr 0xe0 {x}"],
                            addr["acc_gate"], addr["stop"], bank, initial, ["dump /h sfr 224 224 1"])
        expect((regs[0], dump(out, 224, 1)[0]), (initial[bank*8], x ^ 0x2c),
               "gate scratch respects preserved R0 before the function body")


def check_combined(cwd, cc, sim, flags):
    """Follow one publication through three banks and two nested returns."""
    from overlays import layout
    opts = [*flags, "--keil-overlays", "--keil-banks", BANKS, "--xram-loc", "0x49fb"]
    # Exercise the frame pointer as well as the omitted-frame builds.
    frame_pointer = "--stack-auto" in flags and "--no-peep" in flags
    if frame_pointer and "--fomit-frame-pointer" in opts:
        opts.remove("--fomit-frame-pointer")
    addr = compile_objects(cwd, cc, opts, ("combined",))
    if frame_pointer and addr["bp"] < 0x20:
        raise AssertionError("frame pointer overlaps a register bank")
    frames, _ = layout(cwd)
    if "--stack-auto" not in flags and "--model-medium" not in flags:
        space = "X" if "--model-large" in flags else "D"
        left = frames[space, "combined:_left"]
        expect(left, frames[space, "combined:_right"], "combined sibling overlay")
        expect(left[3], "shared", "combined sharing policy")
        groups = {frames[space, "combined:_" + name][2] for name in ("left", "submit", "work")}
        expect(len(groups), 3, "independent nested frames")
    chips = bank_chips(image(cwd))
    for bank in range(4):
        n = (0xff - bank * 0x47) & 255
        page = bank + 1
        old = 0x80 | ((3 - bank) << 4) | page
        initial, setup = registers(bank, addr["stop"], {7: n})
        setup += [f"set mem sfr 0x90 {old}", "set mem iram 0x35 0x84",
                  "set mem xram 0x42fe 1 0x46 0x15 0xee", "set mem xram 0x4615 0x42",
                  "set mem xram 0x4639 0x59", "set mem xram 0x4a06 0x5a 0x86"]
        out, regs = execute(cwd, sim, chips + setup, addr["submit"], addr["stop"], bank, initial, [
            "dump /h xram 0x42fe 0x4301 4", "dump /h xram 0x4451 0x4459 9",
            "dump /h xram 0x48ff 0x4900 2", "dump /h xram 0x49fc 0x4a07 12",
            "dump /h iram 0x35 0x35 1", "dump /h sfr 0x90 0x90 1"])
        expect(dump(out, 0x42fe, 4), bytes.fromhex("01 01 46 15"), "overlapping snapshot")
        expect(dump(out, 0x48ff, 2), bytes.fromhex("ab cd"), "word via DPTR and R6:R7")
        block = bytes.fromhex("01 46 15 01 46 39 ab cd") + addr["finish"].to_bytes(2, "big")
        expect(dump(out, 0x49fc, 12), block + bytes.fromhex("5a 86"), "block, callback and scratch")
        expect(dump(out, 0x4451, 9), bytes([0x9e, 0xa0 | page, 0x62, 0xb0 | page, 0x73,
                                           0xa0 | page, 0x62, 0x90 | page, 0x51]), "nested callback")
        expect((dump(out, 0x90, 1)[0], dump(out, 0x35, 1)[0]), (old, 0x84), "caller bank")
        expect(regs[7], 0x9e ^ ((n+2) & 255) ^ (n ^ 0x3a), "locals across nested calls")


def check_bank_errors(cwd, cc, stock):
    flags = ["-mmcs51", "--model-large", "--keil-data"]
    for unit in ("gates", "banks"):
        run(cwd, cc, *flags, "-c", HERE / (unit + ".c"))
    for config, error in [
        (None, "supply --keil-banks"),
        ("0x90,0x30,0x8000,0x1800", "requires a logical bank marker"),
        (BANKS.replace("0x30", "0x11"), "contiguous bits"),
        (BANKS.replace("0x30", "0x10"), "does not fit selector"),
        (BANKS.replace("0x90", "0x81"), "invalid SFR"),
        (BANKS.replace("0x8000", "0xffff"), "overflow"),
        (BANKS.replace("0x1800", "0x7fff"), "overflow"),
        (BANKS.replace("0x1800", "1"), "overlaps another CODE section"),
        (BANKS.replace("0x8000", "0x2000"), "fixed entry must be in common CODE"),
        (BANKS.replace("0x1800", "0x2344"), "overlaps a fixed entry"),
        (BANKS, "conflicting area base"),
    ]:
        options = ["--keil-banks", config] if config else []
        if config == BANKS:
            options.append("-Wl-bC51GATES=0x1900")
        msg = run(cwd, cc, *flags, *options, "-o", "app.ihx", "gates.rel", "banks.rel", reject=True)
        if error not in msg:
            raise AssertionError(f"{config}: {msg}")

    # A CODE initializer is the sole reference to each imported function.
    header = """
typedef unsigned char (*cb)(unsigned char) __keil;
extern unsigned char ext(unsigned char) __keil __keil_entry(0x4567);
"""
    (cwd / "table.c").write_text(header + """
const __code cb lut[] = { ext };
unsigned char plain(unsigned char n) __keil __keil_bank(0) { return n+1; }
void main(void) {}
""")
    opts = [*flags, "--keil-banks", "0xff,0xc0,0x8000,0x1000"]
    run(cwd, cc, *opts, "-c", "table.c")
    run(cwd, cc, *opts, "-o", "app.ihx", "table.rel")
    addr = symbols(cwd)
    data = image(cwd)
    expect(bytes(data[addr["lut"]+i] for i in (0, 1)), b"\x45\x67", "table-only reference")
    expect(addr["_c51_body_plain"], 0x8000, "physical page zero")
    expect(bytes(data[0x1000+i] for i in range(18)),
           bytes.fromhex("e5 ff 44 00 c0 e0 54 3f 44 00 f5 ff 12 80 00 d0 ff 22"), "untagged gate")
    for decl, error in [(header.replace("0x4567", "0x4678"), "Conflicting C51 binding"),
                        (header.replace(" __keil_entry(0x4567)", ""), "Missing C51 interface")]:
        (cwd / "other.c").write_text(decl + "const __code cb other = ext;\n")
        run(cwd, cc, *opts, "-c", "other.c")
        msg = run(cwd, cc, *opts, "-o", "app.ihx", "table.rel", "other.rel", reject=True)
        if error not in msg:
            raise AssertionError(msg)


def check_moves(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, flags, ("moves",))
    # Unaligned ranges cross a page boundary. The marker 7e is opaque.
    for wrapper, helper, size, skip in [
        ("move_pointer", "_keil_gptrmove", 3, 0),
        ("move_word", "_keil_wordmove", 2, 0),
        ("move_descriptor", "_keil_descmove", 3, 1),
    ]:
        for test, shift in enumerate((-6, -2, -1, 0, 1, 2, 5)):
            bank = test % 4
            base, i = 0x45f7, 7
            j = i + shift
            src, dst = base+i-skip, base+j
            initial, setup = registers(bank, addr["stop"], {6: dst >> 8, 7: dst & 255,
                                                              4: src >> 8, 5: src & 255})
            memory = bytearray((0x53 + k*37) & 255 for k in range(18))
            memory[i-1:i+3] = bytes([0x73, (1, 0, 0xfe, 0xff, 0x7e, 1, 0)[test], 0xa5, 0x69])
            saved = memory[i:i+size]
            setup += [f"set mem xram {base} " + " ".join(map(str, memory)),
                      "set mem sfr 0xf0 0x5c"]
            memory[j:j+size] = saved
            expected = [("read", src+k) for k in range(size + skip)]
            expected += [("write", dst+k) for k in range(size)]
            check_events(cwd, sim, addr[wrapper], addr["stop"], expected,
                         range(base, base+len(memory)), setup)
            for entry in (wrapper, helper):
                out, regs = execute(cwd, sim, setup, addr[entry], addr["stop"], bank, initial,
                                    [f"dump /h xram {base} {base+17} 18",
                                     "dump /h sfr 224 224 1", "dump /h sfr 240 240 1"])
                expect(dump(out, base, 18), memory, f"{entry} bytes at displacement {shift}")
                if skip:
                    expect(regs[7], 0x73, "length captured before pointer")
                if size == 2:
                    expect(regs[6:8], saved, "word snapshot")
                elif not skip or entry == helper:
                    expect(regs[1:4][::-1], saved, "pointer snapshot")
                if entry == helper:
                    expect(dump(out, 128, 4)[2:], (dst+size-1).to_bytes(2, "little"), "final DPTR")
                    expect(dump(out, 224, 1)[0], saved[-1], "ACC low byte")
                    expect(dump(out, 240, 1)[0], 0x5c, "B preserved")
                    parity = bin(saved[-1]).count("1") & 1
                    expect(dump(out, 208, 1)[0], (0xc2 | bank << 3) + parity, "PSW and parity")


def check_slot_byte(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, flags, ("slotbyte",))
    data = image(cwd)
    base = 0x46ff
    load = addr["_keil_gptrload"].to_bytes(2, "big")
    put = addr["_keil_gptrputbyte"]
    expect(addr["write_byte"], 0x2350, "typed byte writer import")
    for name, writer in (("begin_reply", put), ("with_entry", addr["write_byte"]), ("mark", put)):
        tail = name == "mark"
        if "--no-peep" not in flags:
            want = (bytes.fromhex("90 46 ff 12") + load + bytes([0x74, 0xa7, 2 if tail else 0x12]) +
                    writer.to_bytes(2, "big") + (b"" if tail else bytes.fromhex("90 46 ff 22")))
            expect(bytes(data[addr[name]+i] for i in range(len(want))), want, name + " store sequence")
        for bank in range(4):
            # Write over the tag, high byte, low byte or the next byte.
            # The import jumps to the library implementation for this test.
            dest = base + bank
            memory = bytearray([0xcd, 1, dest >> 8, dest & 255, 0x5b, 0x6c])
            initial, setup = registers(bank, addr["stop"], {})
            setup += ["set mem xram 0x46fe " + " ".join(map(str, memory)),
                      f"set mem rom 0x2350 2 {put >> 8} {put & 255}"]
            check_events(cwd, sim, addr[name], addr["stop"],
                         [("read", base+i) for i in range(3)] + [("write", dest)],
                         range(base-1, base+5), setup)
            out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                ["dump /h xram 0x46fe 0x4703 6", "dump /h sfr 224 224 1"])
            saved = initial[8*bank:8*bank+8]
            saved[1:4] = memory[1:4][::-1]
            memory[1+bank] = 0xa7
            expect(regs, saved, name + " active triple and untouched registers")
            expect(dump(out, base-1, 6), memory, name + " slot and guards")
            expect(dump(out, 224, 1)[0], 0xa7, name + " stored byte in ACC")
            expect(dump(out, 128, 4)[2:], (dest if tail else base).to_bytes(2, "little"), name + " DPTR")
    for bank in range(4):
        for local in (0, 1):
            initial, setup = registers(bank, addr["stop"], {5: local, 6: 0x57, 7: 0x13})
            out, _ = execute(cwd, sim, setup, addr["constant"], addr["stop"], bank, initial)
            expect(dump(out, 128, 4)[2:], (0x26e3 if local else 0x28).to_bytes(2, "little"),
                   "DPTR return with two immediate paths")
            out, _ = execute(cwd, sim, setup, addr["choose"], addr["stop"], bank, initial)
            expect(dump(out, 128, 4)[2:], (base if local else 0x5713).to_bytes(2, "little"),
                   "DPTR return with mixed paths")


def check_named(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, flags, ("named", "adapters"))
    base = 0x46fe
    contents = bytes.fromhex("a9 db 48 d2 7c 56 39 51")
    order = "big" if "--keil-data" in flags else "little"
    scalar = int.from_bytes(contents[:4], order)
    pointer = {3: 1, 2: 0x46, 1: 0xfe}
    xptr = {6: 0x46, 7: 0xfe}
    # An independent import combines DPTR and the triple in ACC. It
    # overwrites *all* active registers, B and DPTR after using them.
    fixed = bytes.fromhex("e5 82 65 83 69 6a 6b") + bytes(
        b for i in range(8) for b in (0x78+i, 0xb8+i)) + bytes.fromhex("75 f0 52 90 71 89 22")
    fixed_value = 0x72 ^ 0x13 ^ 0xfe ^ 0x46 ^ 1
    data = image(cwd)
    if "--no-peep" not in flags:
        for name, prefix, target, suffix in [
            ("field", "90 00 05 12", "_keil_read_at", "ff 22"),
            ("word", "12", "_keil_read_word", "ff ae f0 22"),
            ("word_int", "12", "_keil_read_word", "ff ae f0 22"),
            ("write", "ec 8d f0 02", "_keil_write_word", ""),
            ("pair", "7d 01 7c 46 78 ff 02", "_keil_copy2", ""),
        ]:
            want = bytes.fromhex(prefix) + addr[target].to_bytes(2, "big") + bytes.fromhex(suffix)
            expect(bytes(data[addr[name]+i] for i in range(len(want))), want, name + " direct sequence")

    for bank in range(4):
        def setup_word(location, value):
            return f"set mem xram {location} " + " ".join(map(str, value.to_bytes(2, order)))

        def call(name, args, extra=(), events=None, source=contents):
            initial, setup = registers(bank, addr["stop"], args)
            setup += [f"set mem xram {base} " + " ".join(map(str, source)),
                      setup_word(0x4220, 0x1372), "set mem sfr 0xf0 0xc6",
                      "set mem sfr 0x82 0xfe 0x46",
                      "set mem rom 0x2350 " + " ".join(map(str, fixed)), *extra]
            if events is not None:
                check_events(cwd, sim, addr[name], addr["stop"], events, range(base-1, base+9), setup)
            out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial, [
                "dump /h xram 0x46fe 0x4705 8", "dump /h sfr 224 224 1", "dump /h sfr 240 240 1"])
            return (regs, dump(out, 224, 1)[0], dump(out, 240, 1)[0],
                    int.from_bytes(dump(out, 128, 4)[2:], "little"),
                    dump(out, 208, 1)[0], dump(out, base, 8))

        for name, args, carry in [
            ("store_byte", {5: 0x51}, None),
            ("store_word", {6: 0x42, 7: 0xb6}, 1),
            ("store_long", {4: 0x37, 5: 0x28, 6: 0x40, 7: 0x1d}, 0),
        ]:
            size = len(args)
            source = int.from_bytes(bytes(args.values()), "big").to_bytes(size, order)
            initial = registers(bank, addr["stop"], args)[0]
            flags_in = (0x42 if carry else 0xc2) | bank << 3
            regs, acc, b, dptr, psw, mem = call(name, args, [f"set mem sfr 0xd0 {flags_in}"],
                                                [("write", base+i) for i in range(size)])
            expect(regs, initial[bank*8:bank*8+8], name + " preserves inputs and scratch")
            expect(mem, source + contents[size:], name + " byte order and guards")
            expect((acc, b, dptr), (source[-1], 0xc6, base+size-1), name + " final SFRs")
            expected = (flags_in if carry is None else flags_in ^ 0x80) | (bin(acc).count("1") & 1)
            expect(psw, expected, name + " PSW")
            if name == "store_word":
                encoded = "ee f0 a3 ef f0 d3 22" if order == "big" else "ef f0 a3 ee f0 d3 22"
                expect(bytes(data[addr[name]+i] for i in range(7)), bytes.fromhex(encoded),
                       "direct word store and carry")

        read = [("read", base+i) for i in range(6)]
        regs, acc, b, dptr, _, _ = call("field", pointer, events=[read[5]])
        expect(regs[7], contents[5], "byte returned in ACC")
        regs, acc, b, dptr, _, _ = call("_keil_read_at", pointer, ["set mem sfr 0x82 5 0"])
        expect((regs[1:4], acc, b, dptr), (b"\xfe\x46\x01", 0x56, 1, base+5), "live triple and offset")
        for wrapper in ("word", "word_int"):
            expect(call(wrapper, pointer, events=read[:2])[0][6:8], contents[:2], "caller of B:A getter")
        regs, acc, b, dptr, psw, _ = call("_keil_read_word", pointer)
        expect((b, acc, dptr, psw & 0xc4), (0xa9, 0xdb, base+1, 0xc0), "native word result")
        regs, acc, b, dptr, _, mem = call("write", {**pointer, 4: 0x7c, 5: 0xe5},
                                         events=[("write", base), ("write", base+1)])
        expect(mem, b"\x7c\xe5" + contents[2:], "A:B word store")
        for name in ("first", "second"):
            expect(call(name, xptr, events=read[:4])[0][4:8], contents[:4], name + " long result")
        for name, offset in (("_keil_load_long0", 0), ("_keil_load_long", 4), ("load0", 0)):
            regs, acc, b, dptr, psw, _ = call(name, {})
            # A typed C load follows scalar order. Both hardware
            # transfer helpers always take the first byte as the MSB.
            expected = scalar.to_bytes(4, "big") if name == "load0" else contents[:4]
            expect(regs[offset:offset+4], expected, name)
            if name != "load0":
                expect((acc, b, dptr, psw & 0xc4), (0xd2, 0xc6, base+3, 0xc0), "long reader state")
        expect(call("adjust", {**xptr, 4: 0x24, 5: 0xc7}, events=read[:3])[0][1:4][::-1],
               b"\xa9\x00\x0f", "B:R7 addition with address wrap")
        regs, acc, b, dptr, psw, _ = call("_keil_load_plus", {7: 0xc7}, ["set mem sfr 0xf0 0x24"])
        expect((acc, b, dptr, psw >> 7), (0, 0x24, base+2, 1), "slot result and carry")
        events = [("read", base), ("write", base+1), ("read", base+1), ("write", base+2)]
        regs, _, _, _, _, mem = call("pair", pointer, events=events)
        expect(mem, contents[:1]*3 + contents[3:], "forward copy observes first store")
        if "--no-peep" not in flags:
            expect(regs[6:], registers(bank, addr["stop"], pointer)[0][bank*8+6:bank*8+8],
                   "R6 and R7 preserved by direct pair")
        expect(call("compose", {6: 0x38, 7: 0xe2})[0][6:8], bytes.fromhex("39 e7"), "AB to BA")
        expect(call("combine", xptr)[0][4:8], (scalar ^ 0xb253a916).to_bytes(4, "big"), "live R0123 result")
        expect(call("snapshot", pointer)[0][1:4], b"\xfe\x46\x01", "R540 result")
        expect(call("transform", {7: 0x65})[0][7], 0x59, "ACC input and output")
        for x in (0x57, 0x17):
            expect(call("test", {7: x})[4] >> 7, int(x == 0x57), "named bit return")
        for enabled in (0, 1):
            initial, setup = registers(bank, addr["stop"], {**pointer, 5: 0x12})
            setup += [f"set mem xram 0x4700 {enabled}", "set mem xram 0x47fe 0x6d 0xf3"]
            events = ([("write", 0x4810+i) for i in range(3)] + [("read", 0x4700)] +
                      [("write", a) for a in (0x480e, 0x480f, 0x4811)] +
                      [("read", 0x4810+i) for i in range(3)] +
                      [("read", 0x47fe), ("write", 0x4812), ("read", 0x47ff), ("write", 0x4813)])
            check_events(cwd, sim, addr["conditional"], addr["stop"], events, (base, base+1), setup)
            # Watch the active register separately. A disabled path must
            # skip the read entirely, even when its value would be ignored.
            first = simulate(cwd, sim, [*setup, "break regs r 5", "break xram w 0x480e",
                                        f"pc {addr['conditional']}", "step 10000"])
            expected = "read' at regs[0x5]" if enabled else "write' at xram[0x480e]"
            if expected not in first:
                raise AssertionError(first[-700:])
            # Change active R5 after entry. An eager copy would see 0x12.
            out = simulate(cwd, sim, [*setup, f"break {addr['_keil_read_at']}", f"break {addr['stop']}",
                                      f"run {addr['conditional']}", f"set mem iram {bank*8+5} 0x9b",
                                      "step 10000", "dump /h xram 0x480e 0x4813 6",
                                      "dump /h iram 0 31 32", "dump /h sfr 0x81 0x81 1"])
            marker = f"Stop at 0x{addr['stop']:06x}:"
            if marker not in out or f"Stop at 0x{addr['_keil_read_at']:06x}:" not in out:
                raise AssertionError(out[-1000:])
            result = out.rsplit(marker, 1)[1]
            expect(dump(result, 0x480e, 6), bytes([enabled*0x9b, 0x31, 1, 0x47, 0x6d, 0xf3]),
                   "conditional active R5 and aliased pointer reload")
            regs = dump(result, 0, 32)
            k = bank*8
            expect(regs[:k]+regs[k+8:], initial[:k]+initial[k+8:], "conditional inactive banks")
            expect(dump(result, 0x81, 1)[0], 0x6f, "conditional stack")
        if "--keil-helpers" in flags:
            # The IDATA source can alias an active register. Even a
            # temporary move through R4, R6 or R7 before the flag read
            # would change the selected branch. Check the actual value
            # seen by the callee as well as the register file on entry.
            for name, bit in (("conditional", 0), ("conditional_field", 6)):
                prefix = (bytes.fromhex("90 48 10 12") + addr["_keil_gptrstore"].to_bytes(2, "big") +
                          bytes.fromhex("90 00 02 12") + addr["_keil_read_at"].to_bytes(2, "big") +
                          bytes([0x20 if "--no-peep" in flags else 0x30, 0xe0 + bit]))
                expect(bytes(data[addr[name]+i] for i in range(len(prefix))), prefix,
                       "publication, offset read and bit test")
                for r in (4, 6, 7):
                    for flag in (0, 1):
                        k = bank*8
                        initial, setup = registers(bank, addr["stop"],
                                                   {1: k+r-2, 2: 1, 3: 0, 5: 0xa7, r: 0x28 | (flag << bit)})
                        at = addr["_keil_read_at"]
                        out = simulate(cwd, sim, [*setup, f"break {at}", f"break {addr['stop']}",
                                                  f"pc {addr[name]}", "step 5000",
                                                  "dump /h iram 0 31 32", "step 5000",
                                                  "dump /h xram 0x480e 0x480e 1", "dump /h iram 0 31 32"])
                        before, sep, after = out.partition(f"Stop at 0x{addr['stop']:06x}:")
                        if not sep or f"Stop at 0x{at:06x}:" not in before:
                            raise AssertionError(out[-900:])
                        before = before.rsplit(f"Stop at 0x{at:06x}:", 1)[1]
                        expect(dump(before, 0, 32), initial, "live triple and untouched IDATA")
                        expect(dump(after, 0x480e, 1)[0], 0xa7 * flag, "flag from active R%d" % r)
                        expect(dump(after, 0, 32)[k+6:k+8], initial[k+6:k+8], "slot reload preserves pair")
        where = addr["at"]
        expect(call("indirect", {**pointer, 4: 0, 5: 5},
                    [setup_word(0x4200, where)])[0][7], contents[5],
               "indirect named C interface")
        for name in ("live", "indirect_live"):
            regs = call(name, {7: 0x82, 5: 0x57}, [setup_word(0x4200, 0x2350)])[0]
            expect(regs[7], ((0x82 ^ fixed_value) + 0x57) & 255, name + " saved registers")


def check_byte_result(cwd, cc, sim, mode):
    """The default byte result and an explicit R7 map share code but have different link records."""
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--fomit-frame-pointer",
             "--std-sdcc11", "--opt-code-size", "--Werror", "--function-sections", mode]
    linker = Path(shutil.which(cc) or cc).absolute().with_name("sdld")
    for kind, suffix in (("plain", ""), ("mapped", " __keil_regs(R7)")):
        signature = "uint8_t mode_count(void) __keil" + suffix
        (cwd / "modes.h").write_text("#include <stdint.h>\n" + signature + ";\n")
        (cwd / "modes.c").write_text('#include "modes.h"\n' + signature + " { return 3; }\n")
        (cwd / "slots.c").write_text('#include "modes.h"\n'
                                     'uint8_t slot_count(void) __keil { return mode_count() + 1; }\n')
        for unit in ("modes", "slots"):
            run(cwd, cc, *flags, "-c", unit + ".c", "-o", f"{unit}_{kind}.rel")
    for leaf in ("plain", "mapped"):
        for caller in ("plain", "mapped"):
            msg = run(cwd, linker, "-n", "-i", "-b", "C51F_mode_count=0x8407:0x840a",
                      "-b", "C51F_slot_count=0x4240:0x4260", "app.ihx",
                      f"slots_{caller}.rel", f"modes_{leaf}.rel", "-e", reject=leaf != caller)
            if leaf != caller:
                if "Missing C51 interface for _mode_count" not in msg:
                    raise AssertionError(msg)
                continue
            data = image(cwd)
            expect(bytes(data[i] for i in range(0x8407, 0x840a)), b"\x7f\x03\x22", "MOV R7,#3 and RET")
            for bank in range(4):
                initial, setup = registers(bank, 0x1a55, {})
                setup.append("set mem sfr 0x82 0xab 0xcd")
                out, regs = execute(cwd, sim, setup, 0x8407, 0x1a55, bank, initial)
                expect(regs[:7], initial[bank*8:bank*8+7], "unchanged active R0 through R6")
                expect(regs[7], 3, "byte result in active R7")
                expect(dump(out, 128, 4)[2:], b"\xab\xcd", "literal return leaves DPTR intact")
                _, regs = execute(cwd, sim, setup, 0x4240, 0x1a55, bank, initial)
                expect(regs[7], 4, "caller consumes the byte in active R7")


def check_named_errors(cwd, cc, stock):
    flags = ["-mmcs51", "--model-large", "--keil-data"]
    run(cwd, cc, *flags, "-c", HERE / "named.c")
    for abi, error in [("__keil_regs(AB, AB)", "Conflicting"), ("__keil_regs(BA, BA)", "Conflicting"),
                       ("", "Missing")]:
        (cwd / "other.c").write_text(f"""
extern unsigned rotate(unsigned) __keil {abi};
volatile unsigned result;
void main(void) {{ result = rotate(0x1234); }}
""")
        run(cwd, cc, *flags, "-c", "other.c")
        msg = run(cwd, cc, *flags, "-o", "app.ihx", "other.rel", "named.rel", reject=True)
        if f"{error} C51 interface for _rotate" not in msg:
            raise AssertionError(msg)


def check_sampled(cwd, cc, sim):
    """Keep a fixed DATA sample distinct from active R6 and reload volatile parameters."""
    slot = 0x55fe
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--fomit-frame-pointer",
             "--std-sdcc11", "--keil-data", "--opt-code-size", "--function-sections", "--Werror"]
    for extra in ([], ["--no-peep"]):
        addr = compile_objects(cwd, cc, [*flags, *extra], ("sampled",))
        for bank in range(4):
            start, stop = addr["poll"], addr["stop"]
            token = 0xa1 + bank
            for size in (0, 9, 10):
                initial, setup = registers(bank, stop, {1: 0x37, 2: 0x49, 3: 1, 4: token,
                                                        5: size, 6: 0x61, 7: 0x25})
                if bank:
                    initial[6] = 0x5d
                    setup.append("set mem iram 6 0x5d")
                # The independent callee records active R4, then returns.
                high = 0x5d if bank else 0x61
                data = high*256 + 0x25
                setup += ["set mem rom 0x2680 0x8c 0x40 0x22", "set mem iram 0x40 0x77",
                          f"set mem xram {data} 10"]
                reads = [slot, slot+1, slot+2] + ([data, slot+2] if size else [])
                events = [("write", slot+i) for i in range(6)] + [("read", a) for a in reads]
                check_events(cwd, sim, start, stop, events, [slot-1, slot+6, 0x6125, 0x5d25], setup)
                out, _ = execute(cwd, sim, setup, start, stop, bank, initial,
                                 ["dump /h xram 0x55fe 0x5603 6", "dump /h iram 0x40 0x40 1"])
                expect(dump(out, slot, 6), bytes([0x61, 0x25, size, 1, 0x49, 0x37]), "argument block")
                expect(dump(out, 0x40, 1)[0], token if size == 10 else 0x77, "active token")

                # Replace the address after all six stores. After reading
                # the new address, change the length to reverse the decision.
                if not size:
                    continue
                changed = (0x5d if bank else 0x42)*256 + 0xe6
                later = 9 if size == 10 else 10
                out = simulate(cwd, sim, [*setup, f"break {stop}", "break xram w 0x5603",
                                          f"break xram r {changed}", f"set mem xram {changed} 10",
                                          f"pc {start}", "step 5000", "set mem xram 0x55fe 0x42 0xe6",
                                          "step 5000", f"set mem xram 0x5600 {later}", "step 5000",
                                          "dump /h iram 0x40 0x40 1"])
                marker = f"Stop at 0x{stop:06x}:"
                if marker not in out or "xram[0x5603]" not in out or f"xram[0x{changed:x}]" not in out:
                    raise AssertionError(out[-1200:])
                expect(dump(out.rsplit(marker, 1)[1], 0x40, 1)[0],
                       token if later == 10 else 0x77, "decision uses second length")


def check_fields(cwd, cc, sim):
    """Check actual DATA transactions independently of scalar return values."""
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--std-sdcc11", "--Werror"]
    for extra in (["--no-peep"], ["--function-sections", "--fomit-frame-pointer"]):
        for mode in ("--keil-data", "--keil-generic-pointers"):
            addr = compile_objects(cwd, cc, [*flags, mode, *extra], ("fields",))
            data = image(cwd)
            cases = [("read_pointer", 0x57, 3)]
            if mode == "--keil-data":
                for name, code in [("read_word", "85 68 83 85 69 82 22"), ("read_c51", "ae 68 af 69 22")]:
                    want = bytes.fromhex(code)
                    expect(bytes(data[addr[name]+i] for i in range(len(want))), want, name)
                for name, opcode, pair in [("combine", "42 69", "c7 7b"), ("clear_bits", "52 68", "02 53"),
                                           ("toggle", "62 69", "c7 79"), ("combine_result", "", "c7 7b"),
                                           ("copy_bits", "", "c7 ef")]:
                    initial, setup = registers(0, addr["stop"], {})
                    setup += ["set mem iram 0x68 0xc7 0x53", "set mem sfr 0xe0 0x2a"]
                    out, _ = execute(cwd, sim, setup, addr[name], addr["stop"], 0, initial,
                                     ["dump /h iram 0x68 0x69 2", "dump /h sfr 224 224 1"])
                    expect(dump(out, 0x68, 2), bytes.fromhex(pair), name)
                    if name == "combine_result":
                        expect(dump(out, 128, 4)[2], 0x7b, "live assignment expression")
                    if opcode and "--no-peep" not in extra:
                        expect(bytes(data[addr[name]+i] for i in range(3)), bytes.fromhex(opcode+" 22"), name)
                        expect(dump(out, 224, 1)[0], 0x2a, name+" preserves mask")
                cases += [("read_word", 0x68, 2), ("read_c51", 0x68, 2), ("read_single", 0x6a, 2),
                          ("read_member", 0x60, 2), ("read_element", 0x64, 2), ("read_wide", 0x53, 4),
                          ("read_low", 0x51, 2), ("read_high", 0x51, 2), ("read_twice", 0x51, 2),
                          ("increment", 0x51, 2)]
            for name, start, count in cases:
                reads = [("read", start+i) for i in range(count)]
                events = reads * (2 if name == "read_twice" else 1)
                if name == "increment":
                    events += [("write", start+i) for i in range(count)]
                for bank in (range(4) if name == "read_c51" else [0]):
                    initial, setup = registers(bank, addr["stop"], {})
                    setup += ["set mem iram 0x50 0x33 0x8a 0xff 0x92 0x15 0x4d 0xc2 1 0xab 0x34",
                              "set mem iram 0x60 0x67 0x89 0x01 0x23 0x45 0x67",
                              "set mem iram 0x68 0xc7 0x53 0x8e 0x30"]
                    check_events(cwd, sim, addr[name], addr["stop"], events, (start-1, start+count),
                                 setup, space="iram")
                    out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                        ["dump /h sfr 224 224 1", "dump /h sfr 240 240 1",
                                         "dump /h iram 0x51 0x52 2"])
                    result = dump(out, 128, 4)[2:] + dump(out, 240, 1) + dump(out, 224, 1)
                    if name == "read_c51":
                        expect(regs[6:], bytes.fromhex("c7 53"), name)
                    elif name == "increment":
                        expect(dump(out, 0x51, 2), bytes.fromhex("8b 00"), name)
                    else:
                        want = bytes.fromhex({"read_word": "53 c7", "read_single": "30 8e",
                                              "read_member": "89 67", "read_element": "67 45",
                                              "read_wide": "c2 4d 15 92", "read_pointer": "34 ab 01",
                                              "read_low": "ff", "read_high": "8a", "read_twice": "00 00"}[name])
                        expect(result[:len(want)], want, name)


def check_shift(cwd, cc, sim):
    """Forward an active long result to a second independent CODE entry."""
    # Capture the count and input. Return a distinct byte in every register
    # so reversing the order or keeping the input cannot pass this test.
    result = bytes.fromhex("93 51 a6 7c")
    producer = [0x88, 0x40]
    for i, byte in enumerate(result):
        producer.extend([0x8c+i, 0x41+i, 0x7c+i, byte])
    producer.append(0x22)
    helpers = ["set mem rom 0x2573 " + " ".join(map(str, producer))]
    for pc, first in ((0x25fd, 4), (0x2660, 0)):
        # Store via DPTR, then overwrite R4..R7 to expose a missing save.
        store = []
        for i in range(4):
            store.extend([0xe8+first+i, 0xf0, 0xa3, 0x7c+i, 0xd0+i])
        helpers.append(f"set mem rom {pc} " + " ".join(map(str, store + [0x22])))
    (cwd / "sink.c").write_text(
        "volatile __xdata __at(0x61fe) unsigned long capacity;\n"
        "void stop(void) {}\nvoid main(void) { stop(); }\n")
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--fomit-frame-pointer",
             "--std-sdcc11", "--opt-code-size", "--function-sections", "--Werror"]
    reads = [("read", 0x6100), ("write", 0x6101), ("read", 0x6101)]
    stores = [("write", 0x61fe+i) for i in range(4)]
    dumps = ["dump /h iram 0x40 0x44 5", "dump /h xram 0x61fd 0x6202 6"]
    for mode in ("--keil-data", "--keil-generic-pointers"):
        for extra in ([], ["--no-peep"]):
            args = [*flags, mode, *extra]
            run(cwd, cc, *args, "-c", HERE / "shift.c")
            run(cwd, cc, *args, "-o", "app.ihx", "sink.c", "shift.rel")
            addr, data = symbols(cwd), image(cwd)
            start, stop = addr["measure"], addr["stop"]
            code = bytes(data[i] for i in range(start, addr["redirect"]))
            direct = bytes.fromhex("12 25 73 90 61 fe 12 25 fd af 03 22")
            expect(code.endswith(direct), not extra, "long call, destination, store and fixed result")
            for bank in range(4):
                initial, setup = registers(bank, stop, {7: 0x5c})
                setup += [*helpers, "set mem iram 0x40 0 0 0 0 0",
                          "set mem xram 0x61fd 0x32 0 0 0 0 0x75"]
                for sample in (16, 17, 255):
                    enabled = sample >= 17
                    steps = [*setup, f"set mem xram 0x6100 {sample}"]
                    events = reads + ([("read", 0x6100)] + stores if enabled else [])
                    check_events(cwd, sim, start, stop, events, range(0x61fd, 0x6203), steps)
                    out, regs = execute(cwd, sim, steps, start, stop, bank, initial, dumps)
                    expect(regs[7], initial[3] if bank else int(enabled), "DATA03 to active R7")
                    expect(dump(out, 0x40, 5), bytes([sample-17, 0, 2, 0, 0]) if enabled else bytes(5),
                           "shift count and active long input")
                    expect(dump(out, 0x61fd, 6), b"\x32" + (result if enabled else bytes(4)) + b"\x75",
                           "stored long and adjacent bytes")
                # The second sample wraps to a count of 255. A five-bit mask
                # or reusing the first sample would pass the wrong byte.
                out = simulate(cwd, sim, [*setup, "set mem xram 0x6100 17", f"break {stop}",
                                          "break xram r 0x6101", f"pc {start}", "step 1000",
                                          "set mem xram 0x6100 16", "step 1000", *dumps])
                marker = f"Stop at 0x{stop:06x}:"
                if marker not in out or "xram[0x6101]" not in out:
                    raise AssertionError(out[-800:])
                expect(dump(out.rsplit(marker, 1)[1], 0x40, 5), bytes.fromhex("ff 00 02 00 00"),
                       "changed exponent")
                for name in ("redirect", "reuse", "keep"):
                    out, regs = execute(cwd, sim, setup, addr[name], stop, bank, initial, dumps)
                    expect(dump(out, 0x40, 5), bytes.fromhex("82 12 a5 c3 67"), name + " input")
                    expect(dump(out, 0x61fd, 6), b"\x32" + result + b"\x75", name + " store")
                    if name == "reuse":
                        expect(regs[4:], result, "second use of result")
                    if name == "keep":
                        expect(regs[7], 0x5c, "live register across both calls")


def check_forward(cwd, cc, sim):
    """Check incoming callback words, symbolic addresses and runtime pointers."""
    # Independent callee records the three incoming words in XDATA,
    # destroys every active Rn, and returns to the caller's next statement.
    order = (6, 7, 4, 5, 2, 3)
    record = [0x90, 0x42, 0x80]
    for i in order:
        record.extend([0xe8+i, 0xf0, 0xa3])
    for i in range(8):
        record.extend([0x78+i, 0xc0+i])
    record.append(0x22)
    words = bytes.fromhex("7a 61 b2 e7 c4 35")
    flags = ["-mmcs51", "--model-large", "--std-sdcc11", "--opt-code-size",
             "--function-sections", "--Werror"]
    pins = ["-Wl-bC51F_started=0x715b", "-Wl-bC51F_service=0x829c",
            "-Wl-bC51F_finished=0x93ad", "-Wl-bC51F_notify=0xa4be"]
    for mode in ("--keil-data", "--keil-generic-pointers"):
        for extra in ([], ["--stack-auto", "--fomit-frame-pointer"], ["--stack-auto", "--no-peep"]):
            addr = compile_objects(cwd, cc, [*flags, mode, *extra, *pins], ("forward",))
            data = image(cwd)
            for name, expected, last in (("install", words, 1), ("install_named", words, 2),
                                         ("install_reversed", words[4:]+words[2:4]+words[:2], 3),
                                         ("install_again", words, words[1])):
                if "--no-peep" not in extra and name in ("install", "install_named"):
                    want = bytes.fromhex("12 23 50 90 42 86 74") + bytes([last, 0xf0, 0x22])
                    expect(bytes(data[addr[name]+i] for i in range(len(want))), want, name + " body")
                for bank in range(4):
                    initial, setup = registers(bank, addr["stop"], dict(zip(order, words)))
                    setup += ["set mem rom 0x2350 " + " ".join(map(str, record))]
                    out, _ = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                     ["dump /h xram 0x4280 0x4286 7"])
                    expect(dump(out, 0x4280, 7), expected + bytes([last]), name + " arguments and continuation")

            # The callee records but never invokes the supplied callbacks.
            # Include a live register input, both branches of a shared source,
            # and a pointer object in memory alongside the symbolic addresses.
            handlers = bytes.fromhex("71 5b 82 9c 93 ad")
            samples = [
                ("install_handlers", {}, handlers),
                ("install_addresses", {}, handlers),
                ("install_mixed", {}, bytes.fromhex("62 19 a4 be 93 ad")),
                ("install_runtime", {6: 0x8e, 7: 0x74}, bytes.fromhex("93 ad 8e 74 71 5b")),
                ("install_selected", {}, bytes.fromhex("71 5b c7 83 93 ad")),
                ("install_choice", {7: 0}, bytes.fromhex("93 ad 82 9c 93 ad")),
                ("install_choice", {7: 1}, bytes.fromhex("71 5b 82 9c 71 5b")),
            ]
            for name, args, expected in samples:
                if "--no-peep" not in extra and name in ("install_handlers", "install_addresses", "install_mixed"):
                    # Six MOV Rn,#byte instructions and a tail jump.
                    want = bytes(b for i in (4, 5, 2, 3, 0, 1) for b in (0x78 + order[i], expected[i]))
                    want += bytes.fromhex("02 23 50")
                    expect(bytes(data[addr[name]+i] for i in range(len(want))), want, name + " body")
                for bank in range(4):
                    initial, setup = registers(bank, addr["stop"], args)
                    setup.append("set mem rom 0x2350 " + " ".join(map(str, record)))
                    pointer = "0xc7 0x83" if mode == "--keil-data" else "0x83 0xc7"
                    setup.append("set mem xram 0x4288 " + pointer)
                    if name == "install_selected" and bank == 3:
                        check_events(cwd, sim, addr[name], 0x2350,
                                     [("read", 0x4288), ("read", 0x4289)], setup=setup)
                    out, _ = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                     ["dump /h xram 0x4280 0x4285 6"])
                    expect(dump(out, 0x4280, 6), expected, name + " callback addresses")


def check_initializers(cwd, cc, sim, flags, mode=None):
    """Check promoted members in CODE, initialized RAM and automatic variables."""
    addr = compile_objects(cwd, cc, [*flags, *([mode] if mode else [])], ("initializers",))
    data = image(cwd)
    pointer = "01 45 c2" if mode else "c2 45 00"
    word = "12 34 56 78" if mode == "--keil-data" else "78 56 34 12"
    for name, text in (
        ("rows", "a1 02 12 31 b1 a2 01 23 45 b2 a3 ff 56 78 b3 "
                 "a4 00 ab 00 b4 a5 fe 21 43 b5 a6 " + pointer + " b6 "
                 "a7 00 51 23 b7 a8 00 89 ab b8"),
        ("alternatives", "11 22 00 00 00 44 55 00 28 66 00 00 " + word),
    ):
        block = bytes.fromhex(text)
        expect(bytes(data[addr[name]+i] for i in range(len(block))), block, name + " in CODE")
    base = addr["startup"]
    out = simulate(cwd, sim, ["set mem xram 0x45c2 0x67", f"break {addr['stop']}", "step 50000",
                              f"dump /h xram {base} {base+5} 6", "dump /h xram 0x4900 0x4916 23"])
    expect(dump(out, base, 6), bytes.fromhex("01 43 21 00 00 99"), "initialized descriptors")
    expect(dump(out, 0x4900, 23), bytes.fromhex("02 32 10 01 67 cd fe 00 67 00 ab 00 "
                                              "a7 00 67 23 b7 00 00 00 00 89 67"),
           "DATA and local descriptors")


def check_wrapped_initializers(cwd, cc, sim, flags, mode=None):
    """An anonymous union is one subobject even when its first view spans three bytes."""
    addr = compile_objects(cwd, cc, [*flags, *([mode] if mode else [])], ("wrapped",))
    # Trailing padding can leave every field offset correct while extending the table.
    areas = dict(re.findall(r"^A (CONST|XINIT|XISEG) size (\w+)", (cwd / "wrapped.rel").read_text(), re.M))
    expect({k: int(v, 16) for k, v in areas.items()}, {"CONST": 88, "XINIT": 9, "XISEG": 9},
           "wrapped initializer sizes")
    data = image(cwd)
    pointer = "01 45 c2" if mode else "c2 45 00"
    pair = "21 22" if mode == "--keil-data" else "22 21"
    for name, text in (
        ("updates", "02 12 34 01 02 03 04 05 06 07 " + pointer + " 08 09 0a 0b 0c 0d 0e "
                    "00 56 78 00 00 00 00 00 00 9a"),
        ("sparse", "00 00 00 09 00 00 01 " + pair),
        ("outer", "01 02 03 04 05 06 07 00 00 00 08 09 0a 0b"),
        ("packets", "01 02 03 04 05 00 06 07 08 09 0a 0c 0b 0d 00 11 12 13 0f 10 0e "
                    "00 " + pair + " 23 24 00 25 1a 00 00 00 00 00 1b"),
    ):
        block = bytes.fromhex(text)
        expect(bytes(data[addr[name]+i] for i in range(len(block))), block, name + " in CODE")
    base = addr["saved"]
    out = simulate(cwd, sim, ["set mem xram 0x45c2 0x67", f"break {addr['stop']}", "step 50000",
                              f"dump /h xram {base} {base+8} 9", "dump /h xram 0x4900 0x4915 22"])
    expect(dump(out, base, 9), bytes.fromhex("01 23 45 00 67 00 " + pointer), "wrapped XDATA")
    expect(dump(out, 0x4900, 22), bytes.fromhex("02 34 56 01 67 ab 00 00 67 67 21 22 23 25 24 67 "
                                              + pointer + " 67 " + pair),
           "wrapped DATA and automatic fields")


def check_initializer_errors(cwd, cc):
    """A promoted struct still has a bound and counts as one union alternative."""
    source = cwd / "badinit.c"
    for decl, error in (
        ("Descriptor x = { 1, 2, 3, 4 };", 68),
        ("Descriptor x = { { 1, 2, 3, 4 } };", 68),
        ("Descriptor x = { { 1, 2, 3 }, 4 };", 68),
        ("Descriptor x = { .missing = 1 };", 26),
        ("Descriptor x = { { .missing = 1 } };", 26),
        ("Descriptor x = { { .low = 3, 4 } };", 68),
        ("Descriptor x[2] = { [1].high = 2, [1].missing = 1 };", 26),
        ("struct { Descriptor addr; U tail; } x = { .addr = { 1, 2, 3 }, 4, 5 };", 68),
        ("Descriptor x = { .tag = 1, .tag = 2 };", 203),
        ("Descriptor x = { .tag = 1, .bytes = { 2, 3, 4 } };", 147),
        ("union { U a, b; } x = { 1, 2 };", 147),
        ("Handle x = { 1, 2, 3, 4 };", 68),
        ("Handle x = { .tag = 1, .ptr = 0 };", 147),
        ("Handle x = { .tag = 1, .tag = 2 };", 203),
        ("Handle x = { .missing = 1 };", 26),
        ("struct { U h; union { struct { U a, b; }; U *p; }; U t; } x = { 1, 2, 3, 4, 5 };", 68),
    ):
        for context in ("const __code %s", "void f(void) { volatile %s (void)x; }"):
            source.write_text("typedef unsigned char U;\n"
                              "typedef union { struct { U tag, high, low; }; U bytes[3]; } Descriptor;\n"
                              "typedef struct { union { struct { U tag, high, low; }; U *ptr; }; } Handle;\n"
                              + context % decl + "\n")
            out = run(cwd, cc, "-mmcs51", "--std-sdcc11", "--Werror", "-c", source.name, reject=True)
            if f"error {error}:" not in out:
                raise AssertionError(f"{context % decl} expected error {error}\n{out}")

    for space in ("__xdata", "__idata"):
        source.write_text(f'const void {space} *const __code wrong = "text";\n')
        out = run(cwd, cc, "-mmcs51", "--std-sdcc11", "--Werror", "-c", source.name, reject=True)
        if "error 47:" not in out:
            raise AssertionError(f"string assigned to {space} pointer\n{out}")


def check_literal_pointers(cwd, cc, sim, flags, mode=None):
    """Resolve each pointer from its stored bytes and check the contents in CODE."""
    addr = compile_objects(cwd, cc, [*flags, *([mode] if mode else [])], ("literals",))
    data = image(cwd)
    endian = "big" if mode == "--keil-data" else "little"
    start = addr["boot"]
    out = simulate(cwd, sim, [f"break {addr['stop']}", "step 50000",
                              f"dump /h xram {start} {start+11} 12", "dump /h xram 0x4950 0x4952 3"])
    expect(dump(out, 0x4950, 3), b"leb", "dereferenced string addresses")

    def contents(name, strings, size=3):
        block = (dump(out, start, 12) if name == "boot" else
                 bytes(data[addr[name]+i] for i in range(size * len(strings))))
        order = "big" if size == 3 and mode else endian
        for i, item in enumerate(strings):
            label = f"{name}[{i}]"
            ptr = int.from_bytes(block[i*size:(i+1)*size], order)
            if item is None:
                expect(ptr, 0, label + " null pointer")
                continue
            text, width = item
            if size == 3:
                expect(ptr >> 16, 0xff if mode else 0x80, label + " CODE tag")
            expected = b"".join(ord(c).to_bytes(width, endian) for c in text + "\0")
            actual = bytes(data[(ptr & 0xffff)+j] for j in range(len(expected)))
            expect(actual, expected, label + " string bytes")

    contents("strings", [("GE", 1), ("wide", 4), ("pair", 2), ("far", 4), ("cast", 1),
                         ("ext", 1), ("st", 1), ("alf", 2), ("rd", 4), None])
    contents("specific", [("name", 1), ("hello", 4), ("also", 1), None], 2)
    contents("entry", [("table", 1)])
    contents("boot", [("global", 1), ("start", 4), ("hint", 1), None])


def check_constants(cwd, cc, sim, flags, mode):
    """Check the selector and address bytes independently of C round trips."""
    (cwd / "locations.c").write_text("""
#include <stdint.h>
typedef struct { uint8_t a, b; } Pair;
__sfr __at(0xb1) PSBANK;
__xdata __at(0x45c1) uint8_t bytes[4];
__pdata __at(0x12c1) uint8_t window[4];
__pdata __at(0x12d0) Pair fields;
__code __at(0x6afe) uint8_t lookup[4] = {1, 2, 3, 4};
__data __at(0x61) uint8_t direct;
__idata __at(0xb4) uint8_t internal;
const uint8_t *echo(const uint8_t *p) { return p; }
""")
    run(cwd, cc, *flags, mode, "-c", HERE / "constants.c")
    run(cwd, cc, *flags, mode, "-c", "locations.c")
    run(cwd, cc, *flags, mode, "-o", "app.ihx", "locations.rel", "constants.rel")
    addr, data = symbols(cwd), image(cwd)
    order = "big" if mode == "--keil-data" else "little"
    values = [0x0145c2, 0xfe00c2, 0xfe00d1, 0xff6aff, 0x61, 0xb4, 0xfe00c2, 0x010000, 0]

    def packed(items, size=4, endian=order):
        return b"".join(n.to_bytes(size, endian) for n in items)

    for name, block in (("locations", packed(values, 3, "big")),
                        ("numbers", packed(values + [0x0145c1, 0xfe00c1, 0xff6afe, 0x45c2, 0xc2, 0x6aff])),
                        ("words", packed([0x45c2, 0xc2], 2))):
        expect(bytes(data[addr[name]+i] for i in range(len(block))), block, name + " in CODE")
    checks = {addr["startup"]: packed([values[0], values[2]]),
              0x4400: packed([values[0]]*3 + [values[1]]*3 + [0x01ffff, 0xfe00ff, 0xc2, values[2]]),
              0x4430: packed([values[1]]*3 + [values[0]] + [values[1]]*2, 3, "big"),
              0x4442: b"\xa5"}
    code = (cwd / "constants.asm").read_text().split("_paged_byte:", 1)[1].split("_stop:", 1)[0]
    if "__gptrget" in code or not re.search(r"movx\s+a,@r[01]", code):
        raise AssertionError("lost direct PDATA access\n" + code)
    out = simulate(cwd, sim, ["set mem xram 0x12c2 0xa5", f"break {addr['stop']}", "step 50000"] +
                   [f"dump /h xram {a} {a+len(b)-1} {len(b)}" for a, b in checks.items()])
    if f"Stop at 0x{addr['stop']:06x}:" not in out:
        raise AssertionError(out[-800:])
    for a, block in checks.items():
        expect(dump(out, a, len(block)), block, f"pointer conversions at {a:04x}")

    # A mutable pointer's value is not a link-time address.
    (cwd / "variable.c").write_text("""
extern unsigned char __xdata *ptr;
const unsigned long __code bad[] = { (unsigned long)ptr };
""")
    msg = run(cwd, cc, *flags, mode, "-c", "variable.c", reject=True)
    if "Initializer element is not a constant expression" not in msg:
        raise AssertionError(msg)


def check_active_integers(cwd, cc, sim, flags):
    """An ordinary C caller can enter the five word helpers with any PSW bank."""
    base = [*flags, "--data-loc", "0x30"]
    stop = 0x7cfe
    cases = [("remainder", 30, 10, 0), ("quotient", 52629, 263, 200),
             ("remainder", 52629, 263, 29), ("product", 0xb3cd, 0x2103, 0xb3cd * 0x2103),
             ("signed_quotient", -12345, -263, 46), ("signed_remainder", -12345, 263, -247)]
    for mode in ([], ["--keil-generic-pointers"], ["--keil-data"]):
        opts = [*base, *mode, "--keil-active-bank"]
        addr = compile_objects(cwd, cc, opts, ("bank_arithmetic",))
        library = "libint" if mode else "libint-active"
        expect(re.findall(r"^-l (libint\S*)$", (cwd / "app.lk").read_text(), re.M),
               [library], "selected integer library")
        order = "big" if "--keil-data" in mode else "little"
        for name, n, factor, expected in cases:
            first, second = (factor & 0xffff).to_bytes(2, order)
            for bank in range(4):
                initial, setup = registers(bank, stop, {})
                # Entering directly skips startup's PDATA page selection in medium.
                setup += ["set mem sfr 0xa0 0", f"set mem sfr 0x82 {n & 255} {(n >> 8) & 255}",
                          f"set mem xram 0x47fe {first} {second}"]
                out, _ = execute(cwd, sim, setup, addr[name], stop, bank, initial)
                expect(int.from_bytes(dump(out, 128, 4)[2:], "little"), expected & 0xffff,
                       f"{name}({n}, {factor}) in bank {bank} with {opts}")
    # The helper switch implies the C51 pointer layout even without a
    # separate --keil-generic-pointers flag.
    for extra in ([], ["--keil-active-bank", "--keil-helpers"]):
        compile_objects(cwd, cc, [*base, *extra], ("bank_arithmetic",))
        expect(re.findall(r"^-l (libint\S*)$", (cwd / "app.lk").read_text(), re.M),
               ["libint"], f"unchanged integer library with {extra}")


def check_active_branches(cwd, cc, sim):
    """Measure branches across register saves and execute both sides of the range limit."""
    base = ["-mmcs51", "--model-large", "--stack-auto", "--std-sdcc11", "--opt-code-size",
            "--Werror", "--data-loc", "0x30"]
    flags = [*base, "--keil-active-bank"]
    cases = [(name, n, 0, n * width) for name, width in (("near_loop", 9), ("far_loop", 10))
             for n in (0, 1, 3)]
    cases += [(name, n, 0, 10 * n) for name in ("far_countdown", "named_countdown") for n in (1, 3)]
    cases += [("far_carry", n, n, count) for n, count in ((1, 10), (10, 10), (11, 20), (21, 30))]
    cases += [("far_switch", n, 0xb0 + n if n < 5 else n, 10 if n == 0 else 0)
              for n in (0, 1, 2, 3, 4, 5, 255)]
    # Name, skip opcode, argument that executes the body, argument that skips it.
    limits = [("nonzero", 0x60, 1, 0), ("zero", 0x70, 0, 1),
              ("below", 0x50, 29, 30), ("above", 0x40, 30, 29),
              ("bit_set", 0x30, 2, 1), ("bit_clear", 0x20, 1, 2)]
    for stem, _, take, skip in limits:
        for span in (127, 128):
            name = f"{stem}_{span}"
            cases += [(name, take, take + span - 127, 9), (name, skip, skip, 0)]
    for mode in ([], ["--keil-generic-pointers"], ["--keil-data"]):
        for extra in ([], ["--no-peep"]):
            args = [*flags, *mode, *extra]
            run(cwd, cc, *args, "-c", HERE / "branch.c")
            run(cwd, cc, *args, "-o", "app.ihx", "branch.rel")
            addr = symbols(cwd)
            if not extra:
                asm = (cwd / "branch.asm").read_text()
                near = asm.split("_near_loop:", 1)[1].split("_far_loop:", 1)[0]
                # A blanket maximum for every arN would lose these two short transfers.
                expect(re.findall(r"^\s*(jz|sjmp|ljmp)\s+", near, re.M), ["jz", "sjmp"],
                       "near loop uses short jumps")
                code = image(cwd)
                for stem, opcode, _, _ in limits:
                    bit = [0xe1] if opcode in (0x20, 0x30) else []
                    for span, transfer in ((127, [opcode, *bit, 0x7f]),
                                           (128, [opcode ^ 0x10, *bit, 3, 2])):
                        name = f"{stem}_{span}"
                        prefix = bytes(code[addr[name] + i] for i in range(12))
                        if bytes(transfer) not in prefix:
                            raise AssertionError(f"{name} branch encoding: {prefix.hex()}")
                        body = asm.split(f"_{name}:", 1)[1].split(";-----", 1)[0]
                        instructions = re.sub(r";[^\n]*", "", body)
                        for label in re.findall(r"^(\d+\$):", instructions, re.M):
                            if instructions.count(label) == 1:
                                raise AssertionError(f"{name} left unused skip label {label}")
            for bank in range(4):
                for name, n, result, visits in cases:
                    named = name == "named_countdown"
                    initial, setup = registers(bank, addr["stop"], {7: n} if named else {})
                    setup += [f"set mem sfr 0x82 {0xaf if named else n}", "set mem xram 0x4580 0"]
                    out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                        ["dump /h xram 0x4580 0x4580 1"])
                    value = regs[7] if named else dump(out, 128, 4)[2]
                    expect((value, dump(out, 0x4580, 1)[0]), (result, visits),
                           f"{name}({n}) in bank {bank} with {mode} {extra}")

    # --peep-file enables the matching engine even with --no-peep. Only
    # the user's rule should run in that case. Exercise a small forward
    # skip before, inside and after the first named entry in the module.
    (cwd / "custom.c").write_text(
        "volatile unsigned char hits;\n"
        "unsigned char before(unsigned char n) { if (n) ++hits; return n; }\n"
        "unsigned char named(unsigned char n) __keil __keil_regs(R7, R7)\n"
        "{ if (n) ++hits; return n; }\n"
        "unsigned char after(unsigned char n) { if (n) ++hits; return n; }\n")
    (cwd / "user.peep").write_text("replace {\n\tnop\n\tnop\n} by {\n\tnop\n}\n")
    for bank_flags in ([], ["--keil-active-bank"]):
        for extra in ([], ["--no-peep"], ["--no-peep", "--peep-file", "user.peep"]):
            run(cwd, cc, *base, *bank_flags, *extra, "-c", "custom.c")
            asm = (cwd / "custom.asm").read_text().split("_before:", 1)[1]
            jumps = re.findall(r"^\s*(jz|jnz|ljmp)\s+", asm, re.M)
            expect(jumps, (["jnz", "ljmp"] if extra else ["jz"]) * 3,
                   f"custom peepholes {bank_flags} {extra}")


def check_reduction(cwd, cc, sim):
    """Check a single imported sample, live inputs and both sizes of arithmetic."""
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--fomit-frame-pointer",
             "--std-sdcc11", "--opt-code-size", "--data-loc", "0x30", "--Werror"]
    (cwd / "plain.c").write_text(
        "static volatile __data __at(5) unsigned char fixed;\n"
        "unsigned char fixed_read(void) { return fixed; }\n"
        "unsigned int plain(unsigned int x) { return (x % 257u) + (x >> 3); }\n")
    for mode in ("--keil-data", "--keil-generic-pointers"):
        for extra in ([], ["--no-peep"]):
            args = [*flags, mode, *extra]
            run(cwd, cc, *args, "--keil-active-bank", "-c", "plain.c")
            run(cwd, cc, *args, "-c", HERE / "reduction.c")
            run(cwd, cc, *args, "-o", "app.ihx", "reduction.rel", "plain.rel")
            addr, data = symbols(cwd), image(cwd)
            if not extra:
                def code(first, last):
                    return bytes(data[i] for i in range(addr[first], addr[last]))
                expect(len(code("fold", "remainder")), 20, "fold the sampled byte in ACC")
                expect(code("remainder", "quotient"), bytes.fromhex("12 23 74 ef 75 f0 a0 84 22"),
                       "single call and DIV AB with a B result")
                expect(code("quotient", "reordered"), bytes.fromhex("ea 75 f0 0d 84 22"),
                       "unsigned quotient in ACC")
            for bank in range(4):
                for x in (0, 7, 159, 160, 255):
                    initial, setup = registers(bank, addr["stop"], {2: x, 7: x})
                    setup += [f"set mem iram 0x40 0 {x}",
                              "set mem rom 0x2374 0xaf 0x41 0x05 0x40 0x7c 0xba 0x22"]
                    dumps = ["dump /h iram 0x40 0x40 1", "dump /h sfr 224 224 1", "dump /h sfr 240 240 1"]
                    for name in ("fold", "remainder", "quotient", "reordered", "protected_sample", "word_offset"):
                        out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial, dumps)
                        reads = int(name in ("fold", "remainder", "protected_sample"))
                        expect(dump(out, 0x40, 1)[0], reads, "number of calls to sample")
                        if name == "fold":
                            expect(regs[7], (x ^ (x >> 4) ^ (x >> 5) ^ (x >> 7)) & 3, name)
                        elif name == "quotient":
                            expect(dump(out, 224, 1)[0], x // 13, name)
                        elif name == "reordered":
                            expect((regs[3], regs[7]), (x ^ (x >> 6) ^ (x >> 2), x), name)
                        elif name == "word_offset":
                            expect(int.from_bytes(dump(out, 128, 4)[2:], "little"), 0x1234 + x % 251, name)
                        else:
                            expect(dump(out, 240, 1)[0], x % 160, name)
                            if name == "protected_sample":
                                expect(regs[4], initial[8*bank+4], "R4 across a clobbering call")
                initial, setup = registers(bank, addr["stop"], {5: 0xee})
                out, _ = execute(cwd, sim, setup, addr["fixed_read"], addr["stop"], bank, initial)
                expect(dump(out, 128, 4)[2], initial[5], "fixed DATA05 with --keil-active-bank")
                for x in (1, 0x1234, 0x8011, 0xffef):
                    initial, setup = registers(bank, addr["stop"], {6: x >> 8, 7: x & 255})
                    signed = x if x < 0x8000 else x - 65536
                    quotient = int(signed / 13)
                    for name, want in (("signed_div", quotient), ("signed_mod", signed - 13 * quotient),
                                       ("wide_mod", x % 257), ("plain", x % 257 + (x >> 3))):
                        args_in = [f"set mem sfr 0x82 {x & 255} {x >> 8}"] if name == "plain" else []
                        out, _ = execute(cwd, sim, [*setup, *args_in], addr[name], addr["stop"], bank, initial)
                        expect(int.from_bytes(dump(out, 128, 4)[2:], "little"), want & 65535, name)


def check_indexed(cwd, cc, sim):
    """Return a relocated XDATA address, with and without its generic tag."""
    packet_views = ("at_packet", "at_offset", "at_truncated")
    dptr_views = ("at_dptr", *packet_views)
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--std-sdcc11", "--opt-code-size",
             "--fomit-frame-pointer", "--function-sections", "--data-loc", "0x30", "--Werror"]
    client = """
#include <stdint.h>
typedef struct { uint8_t bytes[235]; } Record;
typedef struct { uint8_t bytes[23]; } Packet;
volatile __xdata __at(0x41fe) Record records[4];
volatile __xdata __at(0x52fb) Packet packets[4];
__xdata __at(0xff01) uint8_t anchor;
extern volatile Record __xdata *at_byte(uint8_t) __keil __keil_regs(AR1, ACC);
extern uint16_t as_word(uint8_t) __keil __keil_regs(AR1, ACC);

volatile Record *convert(uint8_t i) __keil __keil_regs(R321, ACC)
{
    return at_byte(i);
}

uint8_t *promote(uint8_t i) __keil __keil_regs(R321, ACC)
{
    return (uint8_t __xdata *)as_word(i);
}

const uint8_t *in_code(uint8_t i) __keil __keil_regs(R321, ACC)
{
    return (const uint8_t __code *)as_word(i);
}

uint32_t packed(uint16_t address)
{
    return (uint32_t)(volatile Record __xdata *)address;
}
"""
    (cwd / "client.c").write_text(client)
    for mode in ("--keil-data", "--keil-generic-pointers"):
        for extra in ([], ["--no-peep"]):
            options = [*flags, mode, *extra]
            run(cwd, cc, *options, "-c", HERE / "indexed.c")
            run(cwd, cc, *options, "-c", "client.c")
            run(cwd, cc, *options, "-o", "app.ihx", "indexed.rel", "client.rel")
            addr, data = symbols(cwd), image(cwd)
            if not extra:
                prefix = bytes.fromhex("75 f0 eb a4 24 fe f9 74 41 35 f0")
                tagged = prefix + bytes.fromhex("fa 7b 01 22")
                bodies = {"at_index": tagged, "as_pointer": tagged, "at_byte": prefix + b"\x22",
                          "at_dptr": bytes.fromhex("75 f0 eb a4 24 fe f5 82 74 41 35 f0 f5 83 22"),
                          "as_word": bytes.fromhex("75 f0 ff a4 24 01 f9 74 ff 35 f0 22"),
                          "wrap": bytes.fromhex("75 f0 ff a4 24 01 f8 74 ff 35 f0 fc 7d 01 22")}
                for name in ("at_packet", "at_offset"):
                    bodies[name] = bytes.fromhex("75 f0 17 a4 24 fb f5 82 74 52 35 f0 f5 83 22")
                for caller, target in (("convert", "at_byte"), ("promote", "as_word")):
                    bodies[caller] = b"\x12" + addr[target].to_bytes(2, "big") + bytes.fromhex("fa 7b 01 22")
                for name, code in bodies.items():
                    expect(bytes(data[addr[name]+i] for i in range(len(code))), code, name + " instructions")

            # Ordinary SDCC callers can still use a four-byte result.
            for address in (0, 0x42e9, 0xffff):
                initial, setup = registers(0, addr["stop"], {})
                setup.append(f"set mem sfr 0x82 {address & 255} {address >> 8}")
                out, _ = execute(cwd, sim, setup, addr["packed"], addr["stop"], 0, initial,
                                 ["dump /h sfr 224 224 1", "dump /h sfr 240 240 1"])
                expect(dump(out, 224, 1) + dump(out, 240, 1) + dump(out, 128, 4)[2:][::-1],
                       b"\x00\x01" + address.to_bytes(2, "big"), "packed XDATA return")

            for bank in range(4):
                # Include an address of zero with its XDATA tag, unsigned
                # products above 32767, and valid subscripts only for at_index.
                i = (0, 1, 140, 255)[bank]
                for name in ("at_index", "as_pointer", "at_byte", *dptr_views, "as_word", "wrap", "convert",
                             "promote", "in_code", "sample", "wide", "negative"):
                    # General support-library multiplication uses bank zero.
                    if name in ("wide", "negative") and bank:
                        continue
                    n = 255 if name in ("wide", "negative") else bank if name == "at_index" else i
                    initial, setup = registers(bank, addr["stop"], {})
                    setup += [f"set mem sfr 0xe0 {n}", "set mem iram 0x45 0x55", "set mem sfr 0x82 0x81 0x45"]
                    out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                        ["dump /h sfr 224 224 1", "dump /h iram 69 69 1"])
                    expect(dump(out, 69, 1)[0], n if name == "sample" else 0x55, name + " volatile byte")
                    if name in packet_views:
                        word = 0x52fb + (23*n & 255 if name == "at_truncated" else 23*n)
                    elif name in ("at_byte", "at_dptr", "at_index", "as_pointer", "convert"):
                        word = (0x41fe + 235*n) & 0xffff
                    else:
                        stride = {"wide": 257, "negative": 13, "sample": 19}.get(name, 255)
                        word = (0xff01 + stride*(-1 if name == "negative" else n)) & 0xffff
                    if name in dptr_views:
                        loc = ()
                        expect(dump(out, 128, 4)[2:], word.to_bytes(2, "little"), "indexed DPTR")
                        expect(regs[6:], initial[bank*8+6:bank*8+8], "lookup preserves live samples")
                    elif name in ("at_byte", "as_word", "sample", "wide", "negative"):
                        loc = (1,)
                        expect(dump(out, 224, 1)[0] << 8 | regs[1], word, name + " A:R1")
                    else:
                        loc = (5, 4, 0) if name == "wrap" else (3, 2, 1)
                        expect(bytes(regs[j] for j in loc),
                               (b"\xff" if name == "in_code" else b"\x01") + word.to_bytes(2, "big"),
                               name + " generic pointer")
                    if not extra and name in bodies:
                        if name not in dptr_views:
                            expect(dump(out, 128, 4)[2:], b"\x81\x45", name + " DPTR")
                        for j in set(range(8)) - set(loc):
                            expect(regs[j], initial[bank*8+j], name + f" R{j} survives")

    # A:R7 has the same width as A:R1. Reject mismatched prototypes at link time.
    (cwd / "client.c").write_text(client.replace("at_byte(uint8_t) __keil __keil_regs(AR1",
                                                  "at_byte(uint8_t) __keil __keil_regs(AR7"))
    run(cwd, cc, *flags, "--keil-data", "-c", HERE / "indexed.c")
    run(cwd, cc, *flags, "--keil-data", "-c", "client.c")
    msg = run(cwd, cc, *flags, "--keil-data", "-o", "app.ihx", "indexed.rel", "client.rel", reject=True)
    if "Conflicting C51 interface for _at_byte" not in msg:
        raise AssertionError(msg)


def check_polled(cwd, cc, sim):
    """Poll volatile bits, then return the actual last sample and one data read."""
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--std-sdcc11", "--opt-code-size",
             "--fomit-frame-pointer", "--function-sections", "--data-loc", "0x30", "--Werror"]
    client = """
extern unsigned receive(void) __keil __keil_regs(AR7);
unsigned client(void) __keil __keil_regs(DPTR) { return receive() ^ 0x6901u; }
"""
    (cwd / "client.c").write_text(client)
    for options in (["--keil-data"], ["--keil-generic-pointers"], ["--keil-data", "--no-peep"]):
        run(cwd, cc, *flags, *options, "-c", HERE / "polled.c")
        run(cwd, cc, *flags, *options, "-c", "client.c")
        run(cwd, cc, *flags, *options, "-o", "app.ihx", "polled.rel", "client.rel")
        addr = symbols(cwd)
        stop = addr["stop"]
        if "--no-peep" not in options:
            data = image(cwd)
            for name, body in (("receive", "e5 c8 20 e2 fb af eb 22"),
                               ("receive_dptr", "e5 c8 20 e2 fb 85 eb 82 f5 83 22"),
                               ("ready_pair", "e5 d9 30 e5 fb af eb fe 22")):
                code = bytes.fromhex(body)
                expect(bytes(data[addr[name]+i] for i in range(len(code))), code, name)

        for bank in range(4):
            k = bank * 8
            for name in ("receive", "receive_dptr", "ready_pair", "resample", "other_shift", "client"):
                initial, setup = registers(bank, stop, {5: 0x66})
                port, samples = (0xd9, [0, 1, 0xa1]) if name == "ready_pair" else (0xc8, [4, 0x95, 0x91])
                # Change the inputs immediately after each read. In particular, the status
                # after the loop is distinct from the sample that allowed the loop to exit.
                setup += ["set mem sfr 0x82 0x81 0x45", "set mem sfr 0xeb 0x36",
                          f"break sfr r {port}", "break sfr r 0xeb", f"break {stop}", f"pc {addr[name]}"]
                for sample in samples:
                    setup += [f"set mem sfr {port} {sample}", "step 500"]
                setup += [f"set mem sfr {port} 0x53", "step 500", "set mem sfr 0xeb 0x47", "step 500"]
                reads = [port] * len(samples) + [0xeb]
                if name == "resample":
                    setup.append("step 500")
                    reads.append(port)
                out = simulate(cwd, sim, [*setup, "dump /h iram 0 31 32", "dump /h iram 68 68 1",
                                          "dump /h sfr 128 131 4", "dump /h sfr 208 208 1",
                                          "dump /h sfr 224 224 1"])
                events = re.findall(r"Event .read' at sfr\[0x([0-9a-f]+)\]", out)
                expect([int(a, 16) for a in events], reads, name + " SFR reads")
                marker = f"Stop at 0x{stop:06x}:"
                if marker not in out:
                    raise AssertionError(out[-900:])
                out = out.rsplit(marker, 1)[1]
                regs = dump(out, 0, 32)
                sp, lo, hi = dump(out, 128, 4)[1:]
                expect((sp, dump(out, 208, 1)[0] & 0x18), (0x6f, k), name + " stack and PSW")
                expect(regs[:k] + regs[k+8:], initial[:k] + initial[k+8:], name + " inactive banks")
                if name in ("receive_dptr", "client"):
                    value = hi << 8 | lo
                elif name == "ready_pair":
                    value = regs[k+6] << 8 | regs[k+7]
                else:
                    value = dump(out, 224, 1)[0] << 8 | regs[k+7]
                expected = {"resample": 0x5336, "other_shift": (0x91 << 7) | 0x36, "client": 0x9136 ^ 0x6901}
                expect(value, expected.get(name, samples[-1] << 8 | 0x36), name + " result")
                if name == "resample":
                    expect(dump(out, 68, 1), b"\x91", "intervening store")
                if name == "receive" and "--no-peep" not in options:
                    expect(regs[k:k+7], initial[k:k+7], "R0 through R6 survive")
                    expect((hi, lo), (0x45, 0x81), "DPTR survives")

    (cwd / "client.c").write_text(client.replace("(AR7)", "(BR7)"))
    run(cwd, cc, *flags, "--keil-data", "-c", "client.c")
    msg = run(cwd, cc, *flags, "--keil-data", "-o", "app.ihx", "polled.rel", "client.rel", reject=True)
    if "Conflicting C51 interface for _receive" not in msg:
        raise AssertionError(msg)


def check_pass(cwd, cc, sim):
    """Forward the incoming tagged pointer and ACC through a direct call."""
    # Record A, R3, R2 and R1 in XDATA before destroying all active Rn,
    # A, B and DPTR. Drive the caller from the simulator in each bank.
    record = bytes.fromhex("90 42 80 f0 a3 eb f0 a3 ea f0 a3 e9 f0")
    record += bytes(b for i in range(8) for b in (0x78+i, 0xc0+i))
    record += bytes.fromhex("74 d9 75 f0 3c 90 71 4b 22")
    # All four register banks are live. Keep the frame pointer outside them.
    flags = ["-mmcs51", "--model-large", "--std-sdcc11", "--opt-code-size",
             "--function-sections", "--data-loc", "0x30", "--Werror"]
    body = bytes.fromhex("12 20 3a 90 0a 67 22")
    share = ["-Wl-bC51F_zero=0x57b4:0x57bc", "-Wl-c51-suffix=C51F_writer:C51F_zero"]
    for mode in ("--keil-data", "--keil-generic-pointers"):
        for extra in ([], ["--stack-auto", "--fomit-frame-pointer"], ["--stack-auto", "--no-peep"]):
            shared = "--fomit-frame-pointer" in extra
            options = [*flags, mode, *extra, *(share if shared else [])]
            addr = compile_objects(cwd, cc, options, ("pass",))
            if shared:
                expect((addr["zero"], addr["writer"]), (0x57b4, 0x57b5), "shared byte writer")
            if "--no-peep" not in extra:
                data = image(cwd)
                expect(bytes(data[addr["special"]+i] for i in range(7)),
                       bytes.fromhex("12 21 23 90 0a 67 22"), "SFR arguments in place")
                for name, prefix in (("writer", b""), ("zero", b"\xe4"), ("constant", b"\x74\xa7")):
                    code = prefix + body
                    expect(bytes(data[addr[name]+i] for i in range(len(code))), code, name + " body")
            for bank in range(4):
                for name in ("writer", "zero", "constant", "moved", "again", "saved", "framed"):
                    inputs = (5, 4, 0) if name == "moved" else (3, 2, 1)
                    pointer = bytes([(1, 0, 0xfe, 0xff)[bank], 0x47, 0x32])
                    initial, setup = registers(bank, addr["stop"], dict(zip(inputs, pointer)))
                    setup += ["set mem sfr 0xe0 0x69", "set mem rom 0x203a " + " ".join(map(str, record))]
                    out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                        ["dump /h xram 0x4280 0x4283 4", "dump /h sfr 224 224 1"])
                    value = {"zero": 0, "constant": 0xa7}.get(name, 0x69)
                    expect(dump(out, 0x4280, 4), bytes([value]) + pointer, name + " forwarded inputs")
                    if name == "again":
                        expect(dump(out, 224, 1), b"\x69", "live byte across call")
                    else:
                        expect(dump(out, 128, 4)[2:], b"\x67\x0a", name + " slot in DPTR")
                    if name == "saved":
                        expect((regs[0], regs[7]), (initial[bank*8], initial[bank*8+7]), "preserved R0 and R7")

                # Snapshot A, B, DPH and DPL in DATA before overwriting DPTR.
                capture = bytes.fromhex("f5 40 85 f0 41 85 83 42 85 82 43 90 31 52 22")
                initial, setup = registers(bank, addr["stop"], {})
                setup += ["set mem sfr 0x82 0x32 0x47", "set mem sfr 0xf0 0x86", "set mem sfr 0xe0 0x69",
                          "set mem rom 0x2123 " + " ".join(map(str, capture))]
                out, _ = execute(cwd, sim, setup, addr["special"], addr["stop"], bank, initial,
                                 ["dump /h iram 0x40 0x43 4"])
                expect(dump(out, 0x40, 4), bytes.fromhex("69 86 47 32"), "forward ACC, B and DPTR")
                expect(dump(out, 128, 4)[2:], b"\x67\x0a", "slot after DPTR input")


def check_queue(cwd, cc, sim):
    """Enter both queue conventions without a matching compiler-generated caller."""
    # Return 0x5100 + R7 in DPTR and destroy all eight active registers.
    view = bytes.fromhex("8f 82 75 83 51") + bytes(
        b for i in range(8) for b in (0x78+i, 0xc0+i)) + bytes.fromhex("74 d9 22")
    flags = ["-mmcs51", "--model-large", "--keil-data", "--data-loc", "0x30",
             "--opt-code-size", "--Werror"]
    for extra in ([], ["--stack-auto", "--fomit-frame-pointer"], ["--stack-auto", "--no-peep"]):
        addr = compile_objects(cwd, cc, [*flags, *extra], ("queue",))
        data = image(cwd)
        if "--no-peep" not in extra:
            for name, target in (("seven", "reserve"), ("submit_seven", "submit")):
                want = bytes.fromhex("7c 00 7d 07 02") + addr[target].to_bytes(2, "big")
                expect(bytes(data[addr[name]+i] for i in range(len(want))), want, name + " tail jump")
        for bank in range(4):
            def enter(name, args, busy=0, fixed=0):
                initial, setup = registers(bank, addr["stop"], args)
                if bank:
                    initial[7] = fixed
                    setup.append(f"set mem iram 7 {fixed}")
                setup += ["set mem rom 0x2350 " + " ".join(map(str, view)),
                          "set mem xram 0x4205 0x32", "set mem xram 0x4210 0xde",
                          f"set mem xram 0x5132 {busy} 0x89", "set mem sfr 0xe0 0x32"]
                out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                    ["dump /h xram 0x4200 0x4205 6", "dump /h xram 0x4210 0x4210 1",
                                     "dump /h xram 0x5132 0x5133 2", "dump /h sfr 224 224 1"])
                return out, regs, initial[bank*8:bank*8+8]

            args = {1: 0x32, 2: 0x46, 3: 1, 4: 0x9a, 5: 0x13}
            for name, high, low in (("reserve", 0x9a, 0x13), ("seven", 0, 7)):
                for busy in (0, 1):
                    out, regs, _ = enter(name, args, busy)
                    expect(dump(out, 0x4200, 6), bytes([1, 0x46, 0x32, high, low, 0x32]), "queue input")
                    expect(dump(out, 0x5132, 2), bytes([busy, 0x89 if busy else low]), "held length")
                    expect((regs[4], regs[7]), (high, 0x32 if busy else low-1), "saved R4 and active R7")
            for name, tag, result in (("submit", 1, 0x9a12), ("submit_seven", 1, 6),
                                      ("conditional", 0, 0x93af), ("conditional", 1, 0x5a71)):
                out, regs, _ = enter(name, {**args, 3: tag})
                expect(regs[4]*256 + regs[7], result, "split R4:R7 result")
                expect(dump(out, 0x4210, 1)[0], tag if tag else 0xde, "R3 tag")
                expect(dump(out, 0x5132, 2), bytes([0x46 if tag else 0, 0x89]), "R2:R1 address")
            for fixed in (0, 1, 7, 255):
                out, regs, _ = enter("step", {7: 0x13}, fixed=fixed)
                expect(dump(out, 0x4210, 1)[0], 0x13 if fixed or not bank else 0xde, "fixed DATA07")
                expect(regs[7], 0x12, "active count")
            out, regs, initial = enter("read_saved", {}, busy=0x59)
            expect(dump(out, 224, 1)[0], 0x59, "ACC input and result")
            expect([regs[i] for i in (0, 4, 7)], [initial[i] for i in (0, 4, 7)], "preserved registers")

    # Keep the preservation contract in the object interface even when
    # the callee and caller otherwise agree about every register.
    (cwd / "client.c").write_text("""
extern unsigned char reserve(volatile unsigned char *, unsigned int)
    __keil __keil_regs(R7, R321, R45);
unsigned char send(void) __keil { return reserve(0, 7); }
""")
    run(cwd, cc, *flags, "--stack-auto", "-c", "client.c")
    msg = run(cwd, cc, *flags, "--stack-auto", "-o", "app.ihx", "queue.rel", "client.rel", reject=True)
    if "Conflicting C51 interface for _reserve" not in msg:
        raise AssertionError(msg)


def check_preserved(cwd, cc, sim):
    """Distinguish a preserved input from a live caller value in the same register."""
    # Snapshot R3:R2:R1 and R4:R5, return the low byte in DPL and clobber all active Rn.
    worker = bytes.fromhex("8b 40 8a 41 89 42 8c 43 8d 44 8d 82") + bytes(
        b for i in range(8) for b in (0x78+i, 0xb0+i)) + b"\x22"
    clobber = worker[:-1] + bytes.fromhex("af 82 22")  # return the same byte in R7
    flags = ["-mmcs51", "--model-large", "--stack-auto", "--fomit-frame-pointer",
             "--std-sdcc11", "--data-loc", "0x30", "--opt-code-size", "--Werror"]
    for mode in ("--keil-data", "--keil-generic-pointers"):
        for extra in ([], ["--no-peep"]):
            addr = compile_objects(cwd, cc, [*flags, mode, *extra], ("preserved",))
            data = image(cwd)
            if not extra:
                saved = bytes.fromhex("cc c0 e0 cc 12 23 00 af 82 cc d0 e0 cc 22")
                saved_r7 = bytes.fromhex("cc c0 e0 cc 12 23 20 cc d0 e0 cc 22")
                jump = b"\x02" + addr["send_byte"].to_bytes(2, "big")
                for name, code in (("send_byte", saved), ("send_word", saved),
                                   ("keep_high", saved_r7), ("rebuild_word", saved_r7),
                                   ("forward_byte", jump), ("forward_word", jump)):
                    expect(bytes(data[addr[name]+i] for i in range(len(code))), code, name + " wrapper")
                save_r7 = bytes.fromhex("cf c0 e0 cf")
                restore_r7 = bytes.fromhex("cf d0 e0 cf")
                for name, end, need_save in (("live", "overlap", False), ("overlap", "stop", True)):
                    code = bytes(data[i] for i in range(addr[name], addr[end]))
                    expect((save_r7 in code, restore_r7 in code), (need_save, need_save), name + " R7")
            for bank in range(4):
                for name in ("send_byte", "forward_byte", "send_word", "forward_word",
                             "keep_high", "rebuild_word", "next_word", "masked"):
                    initial, setup = registers(bank, addr["stop"], {1: 0x32, 2: 0x46, 3: 1, 4: 0x9a, 5: 0xff})
                    setup.append("set mem rom 0x2300 " + " ".join(map(str, worker)))
                    setup.append("set mem rom 0x2320 " + " ".join(map(str, clobber)))
                    out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial,
                                        ["dump /h iram 0x40 0x44 5"])
                    length = 0x9b00 if name == "next_word" else 0x9aff
                    expect(dump(out, 0x40, 5), bytes.fromhex("01 46 32") + length.to_bytes(2, "big"),
                           name + " worker inputs")
                    expect((regs[4], regs[7]), (0x90 if name == "masked" else 0x9a, length & 255),
                           name + " active R4:R7")
                for name in ("live", "overlap"):
                    initial, setup = registers(bank, addr["stop"], {7: 0x5f})
                    setup += ["set mem rom 0x2340 0xf5 0x82 0x22", "set mem rom 0x2350 0x8f 0x82 0x22"]
                    _, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial)
                    expect(regs[7], 0x60 ^ 0x5f, name + " original sample")


def check_groups(cwd, cc, sim):
    """Enter a compiled C definition directly with each supported register group."""
    single = {f"R{i}": [i] for i in range(8)}
    single.update({"ACC": ["a"], "B": ["b"], "DPL": ["l"], "DPH": ["h"]})
    double = {"AB": ["a", "b"], "BA": ["b", "a"], "DPTR": ["h", "l"], "BR7": ["b", 7],
              "AR1": ["a", 1], "AR7": ["a", 7],
              "R01": [0, 1], "R21": [2, 1], "R23": [2, 3], "R45": [4, 5],
              "R47": [4, 7], "R67": [6, 7]}
    groups = {**single, **double, "R0123": [0, 1, 2, 3], "R4567": [4, 5, 6, 7]}
    lines = ["""#include <stdint.h>
static volatile __data __at(0x05) uint8_t saved_second;
static volatile __data __at(0x06) uint8_t ready;
static volatile __data __at(0x07) uint8_t saved_first;

__bit matches_saved(register volatile uint8_t first, register volatile uint8_t second)
    __keil __keil_regs(CY, R7, R5)
{
    return ready && first == saved_first && second == saved_second;
}
"""]
    for name, loc in groups.items():
        ctype = f"uint{len(loc)*8}_t"
        mask = int.from_bytes(bytes([0xad, 0x69, 0xfc, 0x13])[:len(loc)], "big")
        lines.append(f"{ctype} echo_{name}({ctype} n) __keil __keil_regs({name}, {name}) "
                     f"{{ return n ^ {hex(mask)}UL; }}")
    lines.extend(["void stop(void) {}", "void main(void) { stop(); }"])
    (cwd / "groups.c").write_text("\n".join(lines) + "\n")
    for flags in ([], ["--stack-auto", "--fomit-frame-pointer", "--no-peep"]):
        run(cwd, cc, "-mmcs51", "--model-large", "--keil-data", *flags, "-o", "app.ihx", "groups.c")
        addr = symbols(cwd)
        for bank in range(4):
            # A direct DATA operand always reads the bank-zero cell.
            # Rn follows PSW. Only in bank zero do these addresses alias.
            for ready, first, second in [(0, 0x21, 0x63), (1, 0x21, 0x63),
                                         (1, 0x24, 0x63), (1, 0x21, 0x68)]:
                initial, setup = registers(bank, addr["stop"], {5: second, 6: 1-ready, 7: first})
                initial[6] = ready
                if bank:
                    initial[5], initial[7] = 0x63, 0x21
                setup.append("set mem iram 5 " + " ".join(map(str, initial[5:8])))
                out, _ = execute(cwd, sim, setup, addr["matches_saved"], addr["stop"], bank, initial)
                expected = ready and first == initial[7] and second == initial[5]
                expect(dump(out, 208, 1)[0] >> 7, int(expected), f"fixed DATA in bank {bank}")
            for name, loc in groups.items():
                incoming = [0x51 ^ bank, 0xf7, 0x3d, 0x22]
                args = {k: v for k, v in zip(loc, incoming) if isinstance(k, int)}
                initial, setup = registers(bank, addr["stop"], args)
                sfr = {"a": 0xe0, "b": 0xf0, "l": 0x82, "h": 0x83}
                setup += [f"set mem sfr {sfr[k]} {v}" for k, v in zip(loc, incoming) if k in sfr]
                out, regs = execute(cwd, sim, setup, addr["echo_" + name], addr["stop"], bank, initial,
                                    ["dump /h sfr 224 224 1", "dump /h sfr 240 240 1"])
                result = dict(enumerate(regs))
                result.update(a=dump(out, 224, 1)[0], b=dump(out, 240, 1)[0],
                              l=dump(out, 128, 4)[2], h=dump(out, 128, 4)[3])
                expect([result[k] for k in loc],
                       [x ^ y for x, y in zip(incoming, (0xad, 0x69, 0xfc, 0x13))][:len(loc)],
                       f"register group {name} in bank {bank}")


def check_xdata_addresses(cwd, cc, sim, flags):
    # Relink one caller with two ordinary owners. Cross a page in one
    # build and exercise the very last XDATA byte in the other.
    if "--model-large" in flags and "--stack-auto" in flags and "--no-peep" not in flags:
        # No relocation can read a pointer, evaluate a runtime index, or
        # account for a carry from the address into a constant high word.
        bad = cwd / "bad_address.c"
        bad.write_text("""#include <stdint.h>
extern __xdata uint8_t bytes[8];
extern __xdata uint8_t *cursor;
extern volatile uint8_t index;
const uint32_t __code loaded = 0x10000UL | (uint16_t)&cursor[1];
const uint32_t __code indexed = 0x10000UL | (uint16_t)&bytes[index];
const uint32_t __code overlap = 0x10001UL | (uint16_t)&bytes[1];
const uint32_t __code carry = 0x10001UL + (uint16_t)&bytes[1];
const uint32_t __code signed_word = 0x10000UL | (int16_t)&bytes[1];
""")
        msg = run(cwd, cc, *flags, "--keil-xdata-addresses", "-c", bad.name, reject=True)
        expect(msg.count("error 2:"), 5, "reject non-constant and overlapping packed initializers")
    run(cwd, cc, *flags, "--keil-xdata-addresses", "-c", HERE / "addresses.c")
    if "--model-large" in flags and "--stack-auto" in flags and "--no-peep" not in flags:
        asm = (cwd / "addresses.asm").read_text().split("_select_packet:")[1].split("_probe_fields:")[0]
        expect(asm.count("mov\tdptr,#(_queue + 0x0005)"), 2, "reload slot address after call")
    if "--model-large" in flags and "--stack-auto" in flags:
        # A memory-only test also passes if the address spills to the stack.
        # Check the symbolic operands before either definition is available.
        asm = (cwd / "addresses.asm").read_text().split("_prepare_transfer:")[1]
        stores, tail = asm.split("_transfer_words:")
        words, rest = tail.split("_select_transfer:")
        expect(len(re.findall(r"mov\s+@r[01],#.*_queue.*0x0001", words)), 2,
               "store a constant high word plus a linked address")
        expect(len(re.findall(r"mov\s+@r[01],#.*_queue", stores)), 4,
               "store the packed address and pointer directly through IDATA")
        rest, tail = rest.split("_packet_source:")
        direct = tail.split("_store_sources:")[1]
        direct, offsets = direct.split("_packet_offset:")
        direct = direct.split("_send_measured:")[0]
        packet, offsets = offsets.split("_queue_offset:")
        queue, cursor = offsets.split("_advance_packet:")
        for body in (packet, queue, cursor.split(".area")[0]):
            expect(len(re.findall(r"(?:mov|add|addc)\s+a,#.*_queue", body)), 2,
                   "add the relocated word without spilling a widened address")
        expect(len(re.findall(r"mov\s+@r[01],#.*_queue", direct)), 4,
               "store a tagged pointer and a plain word directly through IDATA")
        for code in rest.split("_add_transfer:"):
            expect(len(re.findall(r"orl\s+ar[0-7],#.*_queue", code)), 2,
                   "merge only the relocated low word with the runtime high word")
    order = "big" if "--keil-data" in flags else "little"
    tag = int(any(mode in flags for mode in ("--keil-generic-pointers", "--keil-data", "--keil-helpers")))
    for base in (0x42fc, 0xfff8):
        run(cwd, cc, *flags, f"-DQUEUE_BASE={base}", "-c", HERE / "address_owner.c")
        run(cwd, cc, *flags, "-o", "app.ihx", "address_owner.rel", "addresses.rel")
        addr = symbols(cwd)
        expect(addr["queue"], base, "XDATA owner placement")
        code = image(cwd)
        table = (0x10000 | (base + 5), 0xa5d30000 | base, 0x126a0000 + base + 7,
                 base + 5, (tag << 16) | (base + 5))
        expect(bytes(code[addr["packet_table"] + i] for i in range(20)),
               b"".join(x.to_bytes(4, order) for x in table),
               "relocated CODE words with explicit high words, zero extension and pointer tags")
        expect(bytes(code[addr["packet_words"] + i] for i in range(4)),
               (base + 5).to_bytes(2, order) + base.to_bytes(2, order),
               "word table starting with a member address")
        expect(bytes(code[addr["packet_bases"] + i] for i in range(8)),
               ((tag << 16) | base).to_bytes(4, order) + (base + 7).to_bytes(4, order),
               "an array name converts directly and an explicit word cast drops the selector")
        if "--model-large" in flags and "--stack-auto" in flags:
            for name, low, high in (("packet_address", base + 5, 0x126a), ("queue_address", base, 0xa5d3)):
                start = addr[name]
                expect(bytes(code[start + i] for i in range(9)),
                       bytes([0x90, low >> 8, low & 255, 0x75, 0xf0, high & 255, 0x74, high >> 8, 0x22]),
                       f"{name} returns the relocated word in DPTR and constants in B and A")
            for name in ("packet_source", "packet_word", "send_source", "send_pair"):
                low = base + (7 if name == "send_pair" else 5)
                start = addr[name]
                expect(bytes(code[start + i] for i in range(3)), bytes([0x90, low >> 8, low & 255]),
                       name + " loads the linked word into DPTR")
            # A constant length goes onto the stack before the address is
            # materialized. Check the instruction order as well as the result.
            prefix = bytes.fromhex("74 03 c0 e0 90") + (base + 5).to_bytes(2, "big")
            expect(bytes(code[addr["send_packet"] + i] for i in range(len(prefix))), prefix,
                   "push sizeof packet, then load its relocated address")
            block = bytes(code[i] for i in range(addr["send_block"], addr["send_event"]))
            prefix = bytes.fromhex("74 01 c0 e0 90") + (base + 7).to_bytes(2, "big")
            expect(block.count(prefix), 1, "load the packed address after both stack parameters")
            for name, end, offset in (("send_event", "send_record", 5), ("send_record", "copy_packet", 7)):
                body = bytes(code[i] for i in range(addr[name], addr[end]))
                pushes = b"".join(bytes([0x74, part, 0xc0, 0xe0])
                                  for part in (base + offset).to_bytes(2, order))
                expect(body.count(pushes), 1, name + " pushes both address bytes directly through A")
            copy = bytes(code[i] for i in range(addr["copy_packet"], addr["send_slot"]))
            expect(copy.count(b"\x90" + (base + 5).to_bytes(2, "big")), 1,
                   "load the address into DPTR when forwarding an incoming stack parameter")
            for name, end, offset in (("send_slot", "send_field", base + 5),
                                      ("send_field", "send_descriptor", 0x510a),
                                      ("send_descriptor", "send_member", base + 5),
                                      ("send_member", "send_reserved", base + 7)):
                body = bytes(code[i] for i in range(addr[name], addr[end]))
                pushes = b"".join(bytes([0x74, part, 0xc0, 0xe0]) for part in offset.to_bytes(2, order))
                expect(body.count(pushes), 1, name + " pushes a linked address before a symbolic argument")
            if tag and "--no-peep" not in flags:
                prefix = b"\x90" + (base + 5).to_bytes(2, "big") + bytes.fromhex("75 f0 01 e4")
                jump = b"\x02" + addr["accept_source"].to_bytes(2, "big")
                for name, tail in (("packet_source", b"\x22"), ("send_source", jump)):
                    expect(bytes(code[addr[name] + i] for i in range(len(prefix + tail))), prefix + tail,
                           name + " uses the same DPTR, B and A for a packed argument and return")
        if "--stack-auto" in flags:
            # Both callees can take a register byte on the stack. The
            # second example includes an explicit XDATA selector.
            for name, end in (("send_measured", "send_tagged"), ("send_tagged", "packet_offset")):
                body = bytes(code[i] for i in range(addr[name], addr[end]))
                load = b"\x90" + (base + 5).to_bytes(2, "big")
                call = b"\x12" + addr["accept_bytes"].to_bytes(2, "big")
                expect(body.count(load), 1, name + " loads the relocated address into DPTR")
                expect(body.count(call), 1, name + " passes a measured byte")
                if tag or name == "send_tagged":
                    clear = b"\x74\x00" if "--no-peep" in flags else b"\xe4"
                    expect(body.count(load + b"\x75\xf0\x01" + clear + call), 1,
                           name + " loads the final argument registers together")
            # A named word and a nested call both leave the slot in DPTR.
            source = 0x81230000 | (base + 7)
            pushes = b"".join(bytes([0x74, part, 0xc0, 0xe0]) for part in source.to_bytes(4, order))
            before = b"\x12" + addr["reserve_slot"].to_bytes(2, "big")
            after = b"\x12" + addr["publish_slot"].to_bytes(2, "big")
            body = bytes(code[i] for i in range(addr["send_flagged"], addr["store_sources"]))
            expect(body[:22], before + pushes + after, "retain DPTR across the four immediate pushes")
            body = bytes(code[i] for i in range(addr["send_reserved"], addr["send_flagged"]))
            expect(body[:3], before, "reserve the slot before loading the address")
            # Zero and one can use CLR and INC. Four loads and four pushes
            # take at most 16 bytes, with no round trip via Rn or the stack.
            args = body[3:22].partition(after)
            expect(args[1], after, "forward the named word in DPTR")
            expect(args[0].count(b"\xc0\xe0"), 4, "push all four bytes through A")
            low = b"".join(bytes([0x74, part, 0xc0, 0xe0]) for part in (base + 5).to_bytes(2, order))
            expect(args[0].count(low), 1, "push the relocated low word after reserve_slot")
        startup = addr["startup_packets"]
        out = simulate(cwd, sim, [f"break {addr['stop']}", "step 50000",
                                  f"dump /h xram {startup} {startup + 7} 8",
                                  "dump /h xram 0x5100 0x510f 16", "dump /h xram 0x5110 0x511f 16",
                                  "dump /h xram 0x5120 0x5123 4", "dump /h xram 0x5124 0x512b 8",
                                  "dump /h iram 0xa0 0xa7 8", "dump /h iram 0xa8 0xaf 8",
                                  "dump /h xram 0x5130 0x513f 16", "dump /h xram 0x5140 0x5147 8",
                                  "dump /h xram 0x5150 0x515f 16",
                                  "dump /h xram 0x5160 0x516f 16",
                                  "dump /h xram 0x5170 0x517a 11",
                                  "dump /h xram 0x5180 0x518f 16",
                                  "dump /h xram 0x5190 0x5199 10",
                                  "dump /h xram 0x51a0 0x51af 16",
                                  "dump /h xram 0x51b0 0x51b5 6",
                                  "dump /h xram 0x51c0 0x51ca 11",
                                  "dump /h xram 0x51d0 0x51db 12",
                                  "dump /h iram 0xb0 0xb7 8"])
        expected = b"".join(((base + i) & 0xffff).to_bytes(2, order)
                            for i in (5, 5, 0, 2, 7, 5 + 0x1234, 0, 7))
        expect(dump(out, startup, 8), table[0].to_bytes(4, order) + (base + 7).to_bytes(4, order),
               "XDATA initialization follows the same two relocations")
        expect(dump(out, 0x5100, 16), expected, "XDATA address words")
        signed = base + 5 if base + 5 < 0x8000 else base + 5 - 0x10000
        packed = (0x126a0000 + base + 5, 0xa5d30000 | base, 0x12340001 + base + 7, 0x65430000 + signed)
        expect(dump(out, 0x5110, 16), b"".join(x.to_bytes(4, order) for x in packed),
               "packed addresses, carry from the low word and sign extension")
        expect(dump(out, 0x5120, 4), (base + 7).to_bytes(2, order) + b"\x01\xa5", "volatile cursor")
        expect(dump(out, 0xa0, 8), (0x10000 | (base + 5)).to_bytes(4, order) +
               (0x1260).to_bytes(2, order) + base.to_bytes(2, order), "IDATA transfer fields")
        expect(dump(out, 0xa8, 8), (0x81230000 + base + 1).to_bytes(4, order) +
               (0x12340001 + base + 7).to_bytes(4, order), "IDATA with and without carry")
        expect(dump(out, 0x5124, 8), (0x81fe0000 | (base + 7)).to_bytes(4, order) +
               (0xffff0000 + base + 5).to_bytes(4, order), "runtime high word and linked low word")
        source = (tag << 16) | (base + 5)
        expect(dump(out, 0x5140, 8), (0x4387fe19).to_bytes(4, order) + source.to_bytes(4, order),
               "preserve the incoming value across the direct argument call")
        sent = (source, 0x10000 | (base + 7), 0x9876fedc)
        expect(dump(out, 0x5150, 16), b"".join(x.to_bytes(4, order) for x in sent) +
               b"\x03\x01" + (0x8123).to_bytes(2, order),
               "two packed addresses, live return value, lengths and destination")
        events = (source, 0x10000 | (base + 7), 0xa9f1be07)
        expect(dump(out, 0x5160, 16), b"".join(x.to_bytes(4, order) for x in events) +
               b"\x02\x03" + (0x4567).to_bytes(2, order),
               "packed stack parameters, live return value, event kinds and destination")
        expect(dump(out, 0x5170, 11), source.to_bytes(4, order) + (0x12c3fe42).to_bytes(4, order) +
               (3).to_bytes(2, order) + b"\x96", "packed destination, forwarded source, length and live status")
        expect(dump(out, 0x5180, 16), (0x5106).to_bytes(2, order) + (base + 7).to_bytes(2, order) +
               b"".join(x.to_bytes(4, order) for x in (source, 0x1510a, 0x884411ef)),
               "two independent address arguments and a live value across the call")
        expect(dump(out, 0x5190, 10), ((base + 5 + 0x1234) & 0xffff).to_bytes(2, order) +
               (0x81230000 | (base + 7)).to_bytes(4, order) + source.to_bytes(4, order),
               "returned slot and two relocated sources survive the intervening calls")
        sums = (base + 7, base + 8, base + 0x0104, base + 0xffff)
        expect(dump(out, 0x51a0, 16), b"".join(x.to_bytes(4, order) for x in sums),
               "widen the address without a selector and preserve carries in both operand orders")
        total = base + 7 + 0x1234
        expect(dump(out, 0x51b0, 6), (0x820000 | (total & 0xffff)).to_bytes(4, order) +
               bytes([total >> 16, (total >> 8) & 255]), "carry stays separate from the caller's tag")
        expect(dump(out, 0x51c0, 11), source.to_bytes(4, order) +
               (0x10000 | (base + 5)).to_bytes(4, order) + b"\x97\xe2\xe2",
               "pass each sampled length once even when the next call changes the source byte")
        expect(dump(out, 0x51d0, 12), (0x5100).to_bytes(2, order) + (0x5106).to_bytes(2, order) +
               source.to_bytes(4, order) + (0x10000 | (base + 7)).to_bytes(4, order),
               "typed slots passed as void XDATA pointers alongside two relocated stack arguments")
        values = (source, base + 5, source, 0x81230000 | (base + 7))
        expect(dump(out, 0x5130, 16), b"".join(x.to_bytes(4, order) for x in values),
               "selector, explicit truncation, direct argument and constant high word")
        expect(dump(out, 0xb0, 8), source.to_bytes(4, order) + (base + 7).to_bytes(4, order),
               "direct cast and explicit truncation in IDATA")
        # Only the final dereference may touch the packet itself.
        cursor = [(op, 0x5120 + offset) for op in ("write", "read") for offset in (0, 1)]
        check_events(cwd, sim, addr["select_packet"], addr["stop"],
                     [("write", 0x5122), ("read", 0x5122)] + cursor * 2 +
                     [("read", 0x5120), ("read", 0x5121), ("read", base + 7)] +
                     [("write", 0x51ca), ("read", 0x51ca)] * 2,
                     range(base, base + 7))

    if "--stack-auto" in flags:
        check_signed_index(cwd, cc, sim, flags)


def check_signed_index(cwd, cc, sim, flags):
    """The signed comparison needs the index. Its low word also works for each address."""
    opts = [*flags, "--keil-active-bank", "--keil-xdata-addresses"]
    bank = 0x10 if "--no-peep" in flags else 0x08
    run(cwd, cc, *opts, f"-DBANK={bank}", "-c", HERE / "index_owner.c")
    run(cwd, cc, *opts, "-c", HERE / "signed_index.c")
    run(cwd, cc, *opts, "-o", "app.ihx", "index_owner.rel", "signed_index.rel")
    addr = symbols(cwd)
    code = image(cwd)
    # With an omitted frame pointer the prologue directly allocates four bytes.
    entry = bytes(code[addr["blend"] + i] for i in range(6))
    expect(entry, bytes.fromhex("e5 81 24 04 f5 81"), "signed loop index frame")
    out = simulate(cwd, sim, [f"break {addr['done']}", "step 150000",
                              "dump /h xram 0x5910 0x5939 42", "dump /h xram 0x5950 0x5952 3"])
    expect(dump(out, 0x5950, 3), bytes([42, bank, 0x68]), "count, active bank and stack balance")
    expected = bytearray()
    for index in (-2, -1, 0, 1, -32768, 32766):
        for base in (1, 0xfffe, 0x7ffe):
            expected.extend(((base + index) & 0xffff).to_bytes(2, "big"))
        expected.append((sum(expected[-6:-2]) + 0x12 + 0x34 + 0x56) & 0xff)
    expect(dump(out, 0x5910, 42), expected, "wrapped addresses and page arguments")
    # The fourth paint shortens the row. The loop must sample the limit again.
    write = [("write", 0x5900), ("write", 0x5901)]
    read = [("read", 0x5900), ("read", 0x5901)]
    check_events(cwd, sim, addr["before"], addr["done"],
                 (write + read) * 3 + write + read * 4 + write + read + (write + read * 2) * 2)


def check_placed_xdata(cwd, cc, sim, flags):
    """A placed extern can use its declaration. Relink the ordinary extern twice."""
    run(cwd, cc, *flags, "--keil-xdata-addresses", "-c", HERE / "placed.c")
    obj = (cwd / "placed.rel").read_text()
    for name in ("placed", "movable", "setting"):
        expect(obj.count(f"S _{name} Ref"), 1, f"retain external owner of {name}")
    big = "--keil-data" in flags
    order = "big" if big else "little"
    compact = "--model-large" in flags and "--stack-auto" in flags and "--no-peep" not in flags
    for base in (0x2324, 0x7ffe):
        run(cwd, cc, *flags, f"-DMOVABLE_ADDRESS={base}", "-c", HERE / "placed_owner.c")
        run(cwd, cc, *flags, "-o", "app.ihx", "placed_owner.rel", "placed.rel")
        addr = symbols(cwd)
        expect([addr[k] for k in ("placed", "setting", "movable")], [0x5556, 0x5680, base], "owner map")
        if compact:
            code = image(cwd)
            # Check both argument bytes independently of the receiving C code.
            first = (0x5556).to_bytes(2, order)[0]
            entry = [0x74, first, 0xc0, 0xe0, 0x04 if big else 0x14, 0xc0, 0xe0]
            expect([code[addr["submit_placed"] + i] for i in range(len(entry))], entry, "fixed pointer push")
            first, second = base.to_bytes(2, order)
            entry = [0x74, first, 0xc0, 0xe0, 0x74, second, 0xc0, 0xe0]
            expect([code[addr["submit_movable"] + i] for i in range(len(entry))], entry, "relocated pointer push")
            # sample_setting is the last function in placed.c.
            size = int(re.search(r"^A CSEG size (\w+)", obj, re.M)[1], 16)
            end = addr["submit_placed"] + size
            body = bytes(code[p] for p in range(addr["sample_setting"], end))
            pos = body.index(bytes.fromhex("90 56 80 e0")) + 4
            expect(body[pos] & 0xf8, 0xf8, "copy the volatile byte from A to one register")
            expect(body[pos + 1], 0x80, "jump to the common call without another register copy")
        out = simulate(cwd, sim, [f"break {addr['done']}", "step 30000", "dump /h xram 0x5700 0x5708 9"])
        expect(dump(out, 0x5700, 9), (0x5556).to_bytes(2, order) + base.to_bytes(2, order)
               + bytes.fromhex("87 68 ff 00 04"), "placed argument, movable argument and samples")
        check_events(cwd, sim, addr["before"], addr["done"],
                     [("read", 0x5681), ("read", 0x5557), ("read", 0x5680)], [0x5556, base, base + 1])


def check_code_addresses(cwd, cc, sim, flags):
    # Use one caller for two externally supplied resources. The owner
    # must contribute only a symbol, never bytes at its absolute address.
    opts = [*flags, "--keil-code-addresses"]
    stack = "--model-large" in flags and "--stack-auto" in flags
    if stack and "--no-peep" not in flags:
        bad = cwd / "bad_code.c"
        bad.write_text("""#include <stdint.h>
extern const __code uint8_t icons[32];
extern const __code uint8_t *cursor;
extern volatile uint8_t index;
extern __xdata uint8_t queue[32];
void callback(void);
const uint32_t __code loaded = 0xff0000UL | (uint16_t)&cursor[1];
const uint32_t __code indexed = 0xff0000UL | (uint16_t)&icons[index];
const uint32_t __code overlap = 0xff0001UL | (uint16_t)&icons[1];
const uint32_t __code carry = 0xff0001UL + (uint16_t)&icons[1];
const uint32_t __code signed_word = 0xff0000UL | (int16_t)&icons[1];
const uint32_t __code other = 0xff0000UL | (uint16_t)&queue[1];
const uint32_t __code routine = 0xff0000UL | (uint16_t)&callback;
""")
        msg = run(cwd, cc, *opts, "-c", bad.name, reject=True)
        rejected = 6 if "--keil-xdata-addresses" in flags else 7
        expect(msg.count("error 2:"), rejected, "reject unsupported CODE relocations and keep XDATA separate")

    run(cwd, cc, *opts, "-c", HERE / "code_addresses.c")
    if "--model-large" in flags and "--stack-auto" not in flags:
        body = (cwd / "code_addresses.asm").read_text().split("_send_icons:")[1].split(".area")[0]
        expect(len(re.findall(r"mov\s+a,#.*_icons.*0x001f", body)), 2,
               "store both address bytes directly in the second parameter slot")
        expect("__decdptr" in body, False, "fill the non-volatile parameter slot in address order")
    if "--stack-auto" in flags:
        body = (cwd / "code_addresses.asm").read_text().split("_select_icon:")[1].split(".area")[0]
        for offset in ("0x001f", "0x0010"):
            expect(len(re.findall(r"mov\s+a,#.*_icons.*" + offset, body)), 2,
                   "push both address bytes directly alongside a word or a computed long")
    order = "big" if "--keil-data" in flags else "little"

    def words(*values):
        return b"".join(value.to_bytes(4, order) for value in values)

    for base in (0x31fc, 0xffe0):
        run(cwd, cc, *flags, f"-DICON_BASE={base}", "-c", HERE / "code_owner.c")
        run(cwd, cc, *flags, "-o", "app.ihx", "code_owner.rel", "code_addresses.rel")
        addr = symbols(cwd)
        code = image(cwd)
        expect(addr["icons"], base, "CODE owner placement")
        expect(set(code).intersection(range(base, base + 32)), set(), "no CODE resource bytes emitted")
        tagged = 0xff0000 | base
        expect(bytes(code[addr["icon_offsets"] + i] for i in range(4)),
               base.to_bytes(2, order) + (base + 31).to_bytes(2, order), "CODE address words")
        expect(bytes(code[addr["icon_table"] + i] for i in range(12)),
               words(tagged + 16, base + 1, 0x12340000 | base), "packed and zero-extended CODE words")
        if stack:
            load = b"\x90" + base.to_bytes(2, "big") + b"\x75\xf0\xff"
            expect(bytes(code[addr["first_icon"] + i] for i in range(len(load))), load,
                   "load the CODE address and selector directly into DPTR and B")
        start = addr["initial_icons"]
        commands = [f"break {addr['stop']}", "step 50000", f"dump /h xram {start} {start + 7} 8",
                    "dump /h xram 0x5b00 0x5b0f 16", "dump /h xram 0x5b10 0x5b1c 13"]
        if "--stack-auto" in flags:
            commands.append("dump /h xram 0x5b20 0x5b2f 16")
        out = simulate(cwd, sim, commands)
        expect(dump(out, start, 8), words(tagged + 16, base), "CODE addresses in startup data")
        expect(dump(out, 0x5b00, 16), words(tagged, base + 16, tagged + 17, tagged + 16),
               "return values, variable index and register argument")
        expect(dump(out, 0x5b10, 13), words(tagged + 31, tagged + 1, 0x12340000 + base + 2) + b"\x65",
               "second arguments with explicit or implicit selectors and a custom high word")
        if "--stack-auto" in flags:
            expected = (0x5401).to_bytes(2, order) + words(tagged + 31, tagged + 16, 0x1336597c)
            expect(dump(out, 0x5b20, 16), expected + b"\x47\x48",
                   "XDATA slot, CODE arguments, adjusted offset, page and return byte")


def check_iram_addresses(cwd, cc, sim, flags):
    """Relink a caller twice. The owner uses the same ABI without the address option."""
    opts = list(flags)
    if "--stack-auto" in flags:
        opts.append("--keil-active-bank")
    if "--model-large" in flags and "--stack-auto" in flags and "--no-peep" not in flags:
        bad = cwd / "bad_iram.c"
        bad.write_text("""#include <stdint.h>
extern volatile __idata uint8_t cells[8];
extern volatile __idata uint8_t *cursor;
extern volatile __idata uint8_t * volatile __idata __at(0xd4) fixed_cursor;
extern volatile uint8_t index;
extern volatile __pdata uint8_t page[4];
const __code uint32_t loaded = (uint32_t)(uint8_t)&cursor[1];
const __code uint16_t indirect = (uint8_t)&fixed_cursor[0] + 2u;
const __code uint32_t dynamic = (uint32_t)(uint8_t)&cells[index];
const __code uint32_t read_cell = (uint32_t)(uint8_t)cells[2];
const __code uint32_t signed_byte = (uint32_t)(int8_t)&cells[3];
const __code uint32_t paged = (uint32_t)(uint8_t)&page[1];
""")
        msg = run(cwd, cc, *opts, "--keil-iram-addresses", "-c", bad.name, reject=True)
        expect(msg.count("error 2:"), 6, "reject nonconstant and unsupported IRAM initializers")
    run(cwd, cc, *opts, "--keil-iram-addresses", "-c", HERE / "iram.c")
    obj = (cwd / "iram.rel").read_text()
    for name in ("ring", "count"):
        expect(obj.count(f"S _{name} Ref"), 1, f"external owner of {name}")
    order = "big" if "--keil-data" in flags else "little"
    for count, ring in ((0x48, 0x91), (0x55, 0xf8)):
        run(cwd, cc, *opts, f"-DCOUNT={count}", f"-DRING={ring}", "-c", HERE / "iram_owner.c")
        run(cwd, cc, *opts, "-o", "app.ihx", "iram_owner.rel", "iram.rel")
        addr = symbols(cwd)
        expect([addr[k] for k in ("count", "ring", "status")], [count, ring, 0x3e], "IRAM owners")
        code = image(cwd)

        def at(name, size):
            return bytes(code[addr[name] + i] for i in range(size))

        expect(at("fixed_offsets", 6), b"".join(x.to_bytes(2, order) for x in (0x1b9, 0xc0, 0x33e)),
               "placed array stride, integer addition and high bits")
        expect(at("slots", 2), bytes([count, ring + 2]), "DATA and IDATA address bytes")
        expect(at("offsets", 4), (ring + 7).to_bytes(2, order) + count.to_bytes(2, order),
               "zero-extended address words")
        expect(at("records", 8), (ring + 3).to_bytes(4, order) + count.to_bytes(4, order),
               "zero-extended address records")
        if "--model-large" in flags and "--stack-auto" in flags:
            expect(at("read_last", 3), bytes([0x75, 0x82, ring + 7]), "single-byte call argument")
            if "--no-peep" in flags:
                expect(at("first", 12), bytes.fromhex("75 82 3e 75 83 00 75 f0 00 74 00 22"),
                       "placed DATA address with explicit zero extension")
            else:
                expect(at("first", 7), bytes.fromhex("90 00 3e e4 f5 f0 22"), "placed DATA address")
                expect(at("high_address", 11), bytes.fromhex("e5 82 25 82 25 e0 24 ba f5 82 22"),
                       "scale row and add base plus field in one instruction")
            expect(at("last", 8), bytes([0x75, 0x82, ring + 7, 0xe4, 0xf5, 0x83, 0xf5, 0xf0]),
                   "IDATA byte relocation and zero extension")
        start = addr["initial"]
        out = simulate(cwd, sim, [f"break {addr['done']}", "step 60000",
                                  f"dump /h xram {start} {start + 7} 8", "dump /h xram 0x5a00 0x5a12 19"])
        expect(dump(out, start, 8), count.to_bytes(4, order) + (ring + 7).to_bytes(4, order),
               "IRAM startup relocations")
        expect(dump(out, 0x5a00, 19),
               bytes.fromhex("ab 15 01 01 01 01 01 01 00 00 00 01 01 01 01 be 02 01") + bytes([ring + 3]),
               "typed pointer, byte, word, wide cast, register passing, comparisons, index and carry")
        # A direct INC can trigger both watchpoints on the same instruction.
        # Trace reads and writes separately so neither hides the other.
        guards = [0x3e, *range(ring, ring + 8), *range(0xb8, 0xc0)]
        reads = [("read", ring + 1), ("read", ring + 7), ("read", count), ("read", count), ("read", 0xd4)]
        check_events(cwd, sim, addr["before"], addr["done"], reads, guards, watch="r", space="iram")
        check_events(cwd, sim, addr["before"], addr["done"], [("write", count), ("write", 0xd4)],
                     guards, watch="w", space="iram")
