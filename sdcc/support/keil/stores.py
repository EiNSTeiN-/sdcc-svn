"""Exercise volatile stores from live DPTR, ACC and register arguments."""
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
        run(cwd, cc, *args, "-o", "app.ihx", "destination.rel", "stores.rel")
        addr = symbols(cwd)
        data = image(cwd)
        word = bytes.fromhex("ee f0 a3 ef f0" if big else "ef f0 a3 ee f0")
        tail = b"\x90" + active.to_bytes(2, "big") + word
        for name in ("publish", "pair", "publish_low", "pair_low", "store_first"):
            pair = name.startswith("pair")
            first = word if pair else b"\xf0"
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
                writes = [(dest, ticks if pair else b"\x5a")]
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
