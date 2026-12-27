"""Cross-unit tests for the opt-in C51 assembler, linker and runtime."""
from pathlib import Path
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
    out = simulate(cwd, sim, [f"break {addr['stop']}", "step 30000",
                              "dump /h xram 0x52fb 0x5304 10", "dump /h xram 0x5550 0x5551 2",
                              "dump /h xram 0x6010 0x6017 8", "dump /h xram 0x4353 0x4357 5",
                              "dump /h iram 0x40 0x44 5", "dump /h iram 0xa0 0xa4 5"])
    expect(dump(out, base, 10), block, "complete ten-byte block")
    expect(dump(out, 0x5550, 2), bytes([20, 1]), "callback and carry")
    expect(dump(out, 0x6010, 8), bytes.fromhex("78 e5") * 4, "mixed and indirect calls")
    for address in (0x40, 0xa0, 0x4353):
        expect(dump(out, address, 5), bytes.fromhex("13 78 90 1f 23"), f"block {address:04x}")


def check_block_errors(cwd, cc, stock):
    flags = ["-mmcs51", "--model-large", "--keil-data"]
    run(cwd, cc, *flags, "-c", HERE / "blocks.c")
    run(cwd, cc, *flags, "-DREQUEST_BASE=0x52fc", "-c", HERE / "submit.c")
    message = run(cwd, cc, *flags, "-o", "app.ihx", "submit.rel", "blocks.rel", reject=True)
    if "Conflicting C51 interface for _send" not in message:
        raise AssertionError(message)
    if stock:
        message = run(cwd, Path(stock).with_name("sdld"), "-nf", "app.lk", reject=True)
        if "__sdcc_c51_v1" not in message:
            raise AssertionError(message)
    # A static function with a low block must keep ordinary globals clear of it.
    (cwd / "reserved.c").write_text("""
static unsigned sum(unsigned char a, unsigned b) __keil __keil_params(5) { return a+b; }
volatile __xdata char scratch[15];
void main(void) { scratch[1] = sum(1, 2); }
""")
    run(cwd, cc, *flags, "-o", "app.ihx", "reserved.c")
    expect(symbols(cwd)["scratch"], 8, "reserved block at XDATA 5..7")
