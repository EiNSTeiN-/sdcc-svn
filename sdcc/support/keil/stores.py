"""Exercise volatile stores from live DPTR, ACC and register arguments."""
from pathlib import Path
import shutil

from check import HERE, check_events, dump, expect, run, symbols
from extended import execute, image, registers


def check_stores(cwd, cc, sim):
    flags = ["-mmcs51", "--model-large", "--std-sdcc11", "--opt-code-size",
             "--Werror", "--function-sections"]
    for mode, extra, active in [
            ("--keil-data", ["--stack-auto", "--fomit-frame-pointer"], 0x2bee),
            ("--keil-data", ["--no-peep"], 0x46ff),
            ("--keil-generic-pointers", ["--stack-auto"], 0x2bee)]:
        big = mode == "--keil-data"
        args = [*flags, mode, *extra]
        (cwd / "destination.c").write_text(
            f"volatile __xdata __at({active:#x}) unsigned int active;\n"
            "void stop(void) {}\nvoid main(void) { stop(); }\n")
        run(cwd, cc, *args, "-c", HERE / "stores.c")
        run(cwd, cc, *args, "-c", "destination.c")
        suffix = "-Wl-c51-suffix=C51F_publish:C51F_pair"
        pins = ["-Wl-bC51F_pair=0xbb13:0xbb21", suffix,
                "-Wl-c51-suffix=C51F_active_low:C51F_pair"] if big else []
        run(cwd, cc, *args, *pins, "-o", "app.ihx", "destination.rel", "stores.rel")
        addr = symbols(cwd)
        data = image(cwd)
        if big:
            expect((addr["pair"], addr["publish"], addr["active_low"]),
                   (0xbb13, 0xbb17, 0xbb18), "shared entries")
            rows = (cwd / "app.map").read_text().splitlines()
            expect("C51 suffix 00bb17 00000a C51F_publish C51F_pair" in rows, True, "suffix map")
            expect("C51 suffix 00bb18 000009 C51F_active_low C51F_pair" in rows,
                   True, "second suffix map")
            expect("C51 function 00bb17 000000 C51F_publish stores _publish" in rows,
                   True, "shared entry consumes no extra bytes")
        word = bytes.fromhex("ee f0 a3 ef f0" if big else "ef f0 a3 ee f0")
        tail = b"\x90" + active.to_bytes(2, "big") + word
        for name in ("publish", "pair", "publish_low", "pair_low", "active_low", "store_first"):
            pair = name.startswith("pair")
            first = b"" if name == "active_low" else word if pair else b"\xf0"
            last = b"" if name == "store_first" else tail
            low = name.endswith("_low")
            code = first + last + (b"\xef" if low and not big else b"") + b"\x22"
            expect(bytes(data[addr[name]+i] for i in range(len(code))), code, name + " bytes")
            for bank, displacement in enumerate((-1, 0, 1, 4)):
                dest = active + displacement
                initial, setup = registers(bank, addr["stop"], {6: 0x96, 7: 0x3d})
                base = active - 2
                memory = bytearray(range(0x50, 0x59))
                setup += [f"set mem xram {base} " + " ".join(map(str, memory)),
                          f"set mem sfr 0x82 {dest & 255} {dest >> 8}",
                          "set mem sfr 0xe0 0x5a", "set mem sfr 0xf0 0x67"]
                ticks = (0x963d).to_bytes(2, "big" if big else "little")
                writes = [(dest, ticks if pair else b"\x5a")] if first else []
                if last:
                    writes.append((active, ticks))
                events = []
                for start, payload in writes:
                    memory[start-base:start-base+len(payload)] = payload
                    events.extend(("write", start+i) for i in range(len(payload)))
                check_events(cwd, sim, addr[name], addr["stop"], events,
                             range(base, base+len(memory)), setup)
                out, regs = execute(cwd, sim, setup, addr[name], addr["stop"], bank, initial, [
                    f"dump /h xram {base} {base+8} 9", "dump /h sfr 224 224 1", "dump /h sfr 240 240 1"])
                expect(dump(out, base, 9), memory, name + " memory and guards")
                expect(regs, initial[bank*8:bank*8+8], name + " active registers")
                expect(dump(out, 128, 4)[2:], events[-1][1].to_bytes(2, "little"), "final DPTR")
                acc = 0x3d if low else writes[-1][1][-1]
                expect(dump(out, 224, 1)[0], acc, "final accumulator")
                expect(dump(out, 240, 1)[0], 0x67, "B unchanged")
                expect(dump(out, 208, 1)[0], (0xc2 | bank << 3) + (bin(acc).count("1") & 1), "PSW")

        # Reading the destination in the return expression requires two
        # additional observable loads. A register-only return would be wrong.
        initial, setup = registers(2, addr["stop"], {6: 0x96, 7: 0x3d})
        setup += ["set mem sfr 0x82 0xff 0x41"]
        events = [("write", i) for i in (0x41ff, 0x4200, active, active+1)]
        events += [("read", i) for i in (active, active+1)]
        check_events(cwd, sim, addr["readback"], addr["stop"], events, setup=setup)
        out, regs = execute(cwd, sim, setup, addr["readback"], addr["stop"], 2, initial,
                            ["dump /h sfr 224 224 1"])
        expect(regs[4:], initial[20:24], "fallback preserved registers")
        expect(dump(out, 224, 1)[0], 0x3d, "low byte from volatile readback")

    check_suffix(cwd, Path(shutil.which(cc) or cc).absolute().parent)


def check_suffix(cwd, tools):
    """Equal placeholders must not hide different relocation expressions."""
    selection = "-c51-suffix=C51F_inner:C51F_outer"
    base = ["-b", "C51F_outer=0x8420"]
    defs = ["-g", "_left=0x4200", "-g", "_right=0x4200"]

    def assemble(outer, inner):
        (cwd / "suffix.asm").write_text(f"""
.module suffix
.globl __sdcc_c51_v1, _left, _right
;!C51 v1
;!C51 function C51F_outer _outer 0
.area C51F_outer (CODE)
_outer::
    {outer}
    ret
;!C51 function C51F_inner _inner 0
.area C51F_inner (CODE)
_inner::
    {inner}
    ret
;!C51 function C51F_caller _caller 0
.area C51F_caller (CODE)
_caller::
    lcall _inner
    ljmp _outer
.area TABLE (CODE)
    .dw _outer,_inner
""")
        run(cwd, tools / "sdas8051", "-plosgff", "suffix.asm")

    def reject(reason, *options):
        message = run(cwd, tools / "sdld", "-n", *options, *defs, "-i", "bad.ihx",
                      "suffix.rel", reject=True)
        if reason not in message:
            raise AssertionError(message)

    assemble("nop\n    mov dptr,#_left", "mov dptr,#_left")
    pin = ["-b", "C51F_inner=0x8421:0x8425"]
    run(cwd, tools / "sdld", "-n", selection, *base, *pin, *defs,
        "-c51-relax=C51F_caller", "-b", "C51F_caller=0x8410:0x8414",
        "-b", "TABLE=0x8400", "-i", "app.ihx", "suffix.rel")
    data = image(cwd)
    for addr, code in [(0x8400, "84 20 84 21"), (0x8410, "91 21 81 20"), (0x8420, "00 90 42 00 22")]:
        want = bytes.fromhex(code)
        expect(bytes(data[addr+i] for i in range(len(want))), want, "shared calls and pointers")
    expect(len(data), 13, "single emission of shared bytes")
    for option in (selection, "-c51-relax=C51F_outer"):
        reject("debug line addresses cannot be relaxed", "-mwxj", option, *base)
    reject("overlaps", *base, *pin)
    reject("overlaps", selection, *base, "-b", "C51F_caller=0x8422")
    reject("base disagrees", selection, *base, "-b", "C51F_inner=0x8422")
    reject("exceeds its assigned", selection, *base, "-b", "C51F_inner=0x8421:0x8424")
    reject("does not fit", selection, "-b", "C51F_outer=0x8420:0x8424")
    reject("duplicate selection", selection, *base, "-c51-relax=C51F_outer")
    reject("duplicate selection", selection, *base, selection)
    reject("duplicate selection", selection, *base, "-c51-suffix=C51F_caller:C51F_inner")
    reject("expected a shorter", selection, *base, "-c51-suffix=C51F_caller:C51F_outer")
    reject("explicitly placed", selection)
    reject("expected a shorter", "-c51-suffix=C51F_outer:C51F_inner", *pin)
    for outer, inner, error in [
            ("nop\n    mov dptr,#_left", "mov dptr,#_right", "relocations differ"),
            ("nop\n    mov a,#<_left", "mov a,#>_left", "relocations differ"),
            ("nop\n    mov a,#<_left", "mov a,#<(_left+1)", "relocations differ"),
            ("nop\n    movx @dptr,a", "movx a,@dptr", "instructions differ"),
            ("mov a,#0xf0", "movx @dptr,a", "inside an instruction")]:
        assemble(outer, inner)
        reject(error, selection, *base)
