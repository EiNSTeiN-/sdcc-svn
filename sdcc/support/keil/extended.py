"""Cross-unit tests for the opt-in C51 assembler, linker and runtime."""
from pathlib import Path
import shutil
from check import HERE, check_events, compile_objects, dump, expect, run, simulate, symbols


def check_blocks(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, flags, ("blocks", "submit"))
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
    regs = dump(out, 0, 32)
    expect(dump(out, 128, 4)[1], 0x6f, "balanced caller stack")
    expect(dump(out, 208, 1)[0] & 0x18, bank << 3, "active PSW bank")
    k = bank * 8
    expect(regs[:k] + regs[k+8:], initial[:k] + initial[k+8:], "inactive registers")
    return out, regs[k:k+8]


BANKS = "0x90,0x30,0x8000,0x1800,0x35,0x80"


def check_banks(cwd, cc, sim, flags):
    addr = compile_objects(cwd, cc, [*flags, "--keil-banks", BANKS], ("banks", "gates"))
    data = image(cwd)
    expect(addr["_c51_body_outer"], 0x18000, "outer body")
    expect(addr["_c51_body_leaf"], 0x28000, "leaf body")
    expect(addr["outer"], 0x1800, "first common gate")
    table = bytes(data[addr["table"]+i] for i in range(4))
    expect(table, addr["leaf"].to_bytes(2, "big") + b"\x23\x45", "CODE callbacks")
    # Decode the chip contents from the linker's HEX. Use distinct physical
    # chips at the same PC. Only writes to the selector switch the decoder.
    chips = [
        "memory create chip page1 32768 8",
        "memory create chip page2 32768 8",
        "memory create banker sfr 0x90 0x30 rom 0x8000 0xffff",
        "memory create bank rom 0x8000 0 rom_chip 0x8000",
        "memory create bank rom 0x8000 1 page1 0",
        "memory create bank rom 0x8000 2 page2 0",
        "memory create bank rom 0x8000 3 rom_chip 0x8000",
        "set mem rom 0x2345 0x0f 0x22",  # existing INC R7 / RET entry
    ]
    for page in (1, 2):
        start = (page << 16) + 0x8000
        content = bytes(data[a] for a in sorted(data) if a >> 16 == page)
        expect(content, bytes(data[start+i] for i in range(len(content))), "contiguous window")
        for i in range(0, len(content), 32):
            chips.append(f"set mem page{page} {i} " + " ".join(map(str, content[i:i+32])))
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
