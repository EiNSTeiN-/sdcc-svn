#!/usr/bin/env python3
"""Build independent MCS-51 translation units and check bytes on a simulated 8052."""
import argparse
from pathlib import Path
import re
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
MODES = ("--keil-generic-pointers", "--keil-data")
MODELS = ("large", "large-stack-auto", "small", "small-stack-auto", "medium", "huge")


def run(cwd, *argv, commands=None, reject=False):
    result = subprocess.run(argv, cwd=cwd, input=commands, text=True, timeout=30,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if bool(result.returncode) != reject:
        raise AssertionError(f"{argv} exited {result.returncode}\n{result.stdout[-2000:]}")
    return result.stdout


def expect(actual, expected, what):
    if actual != expected:
        raise AssertionError(f"{what}\nexpected {expected!r}\nobserved {actual!r}")


def symbols(cwd):
    return {name: int(addr, 16) for addr, name in re.findall(
        r"^\s*(?:[A-Z]:\s*)?([0-9A-Fa-f]{8})\s+_(\w+)\b",
        (cwd / "app.map").read_text(), re.M)}


def dump(output, address, size):
    line = re.search(rf"^0x0*{address:x}\s+((?:[0-9a-f]{{2}} +){{{size}}})", output, re.M)
    if not line:
        raise AssertionError(f"Missing dump at {address:04x}\n{output[-900:]}")
    return bytes.fromhex(line[1])


def simulate(cwd, simulator, commands):
    # A long command stream on stdin can interleave the console's input
    # echo with the first memory dump. Read the whole batch from a file.
    (cwd / "steps.cmd").write_text("\n".join(commands) + "\n")
    return run(cwd, simulator, "-t", "C52", "-q", "-b", "-c", "-", "app.ihx",
               commands='exec "steps.cmd"\nquit\n')


def trace(cwd, simulator, addr):
    # Stop before the first call, after startup has initialized XDATA.
    # Capture every read AND write, including an unintended extra access.
    expected = []

    def watch(kind, address, count=1):
        expected.extend((kind, address + i) for i in range(count))

    for src in (0x4100, 0x4103):
        watch("read", src, 3)
        watch("write", 0x4103, 3)
        watch("write", 0x4106, 3)
    watch("write", 0x4402, 2)
    watch("read", 0x4402, 2)
    watch("write", 0x4103, 3)
    watch("read", 0x4120)
    watch("write", 0x4105)
    watch("read", 0x4103, 3)
    watch("read", 0x4121)
    watch("write", 0x4306)
    check_events(cwd, simulator, addr["before"], addr["after"], expected, {0x4302})


def check_events(cwd, simulator, start, stop, expected, guards=(), setup=None, watch='rw', space='xram'):
    commands = list(setup) if setup else [f"break {start}", "run"]
    commands.append(f"break {stop}")
    for location in sorted({a for _, a in expected} | set(guards)):
        commands.extend(f"break {space} {k} {location}" for k in watch)
    commands.append(f"run {start}" if setup else "run")
    output = simulate(cwd, simulator, commands + ["run"] * len(expected))
    events = [(k, int(a, 16)) for k, a in re.findall(
        rf"Event .(read|write)' at {space}\[0x([0-9a-f]+)\]", output)]
    expect(events, expected, "volatile access order")
    if not re.search(rf"Stop at 0x0*{stop:x}: .*Breakpoint", output):
        raise AssertionError(f"Trace did not reach end marker\n{output[-500:]}")


def compile_objects(cwd, cc, flags, files=("access", "objects")):
    for name in files:
        run(cwd, cc, *flags, "-c", HERE / (name + ".c"))
    run(cwd, cc, *flags, "-o", "app.ihx", *(f"{name}.rel" for name in reversed(files)))
    return symbols(cwd)


def check_volatile_members(cwd, cc, simulator, flags):
    """Check the access trace, including dead results and a narrowed word."""
    addr = compile_objects(cwd, cc, [*flags, "--keil-volatile-members"], ("members",))
    start, stop = addr["begin_members"], addr["end_members"]
    check_events(cwd, simulator, start, stop, [("read", 0x46), ("read", 0x98)],
                 {0x45, 0x47, 0x97, 0x99}, space="iram")
    expected = [
        ("read", 0x44ff), ("read", 0x44ff), ("read", 0x4501),
        ("read", 0x4502), ("read", 0x4503), ("write", 0x4600),
        ("read", 0x4506), ("read", 0x4507),
        ("read", 0x4506), ("read", 0x4507), ("read", 0x4597),
        ("read", 0x4592), ("read", 0x4593),
        ("read", 0x4590), ("read", 0x4591), ("read", addr["plain"] + 4),
        ("read", 0x450f), ("write", 0x4601), ("write", 0x4602),
        ("read", addr["plain"] + 7),
        ("write", 0x4500), ("read", 0x4500), ("write", 0x4500),
    ]
    guards = set(range(0x44f8, 0x4518)) | set(range(0x4590, 0x4598))
    guards.update(range(addr["plain"], addr["plain"] + 8))
    check_events(cwd, simulator, start, stop, expected, guards)
    output = simulate(cwd, simulator, [f"break {stop}", "step 50000",
                                       "dump /h xram 0x4500 0x4500 1", "dump /h xram 0x4600 0x4602 3"])
    order = "big" if "--keil-data" in flags else "little"
    expect(dump(output, 0x4500, 1), bytes([0x87]), "volatile compound assignment")
    expect(dump(output, 0x4600, 3), bytes([0xbe]) + (0x4510).to_bytes(2, order),
           "narrowed member and address of nested array element")


def check_objects(cwd, cc, simulator, flags, mode):
    addr = compile_objects(cwd, cc, [*flags, mode])
    order = "big" if mode == "--keil-data" else "little"
    word = lambda n: n.to_bytes(2, order)
    # These bytes are independently specified. A round trip alone can mask
    # two complementary compiler errors.
    expected = {
        0x4100: bytes.fromhex("01 42 fe 01 43 06 01 43 02"),
        0x4402: word(0x6d72),
        0x4600: bytes.fromhex("01 42 fe 00 00 c4") + word(0x3c58) + addr["done"].to_bytes(3 if "--model-huge" in flags else 2, order),
        0x4700: bytes.fromhex("c3 3a 51 9e c3 a7 01 c3 56 84 56 9b 00 01 01 00 "
                              "01 01 00 97 89 ce 01 9e 9e 58 3c 58 58 58 f1 72"),
        0x4900: bytes.fromhex("7e 60 5b"),
        0x4800: (0x89abcef1).to_bytes(4, order) + word(0x6d72) + word(0x42ff),
    }
    table = bytes.fromhex("01 42 fe 00 00 c4 fe 00 c4 ff 60 5a")
    commands = [f"break {addr['stop_here']}", "run"]
    for a, block in expected.items():
        commands.append(f"dump xram {a} {a+len(block)-1} {len(block)}")
    commands.append(f"dump rom {addr['table']} {addr['table']+len(table)-1} {len(table)}")
    output = simulate(cwd, simulator, commands)
    for a, block in expected.items():
        expect(dump(output, a, len(block)), block, f"XDATA {a:04x}")
    expect(dump(output, addr["table"], len(table)), table, "CODE pointer table")
    trace(cwd, simulator, addr)
    if order == "big":
        # The arithmetic carry still propagates from low to high in
        # registers. Both the complete sample and the commit go high first.
        updates = [(kind, 0x4800+i) for kind in ("write", "read", "write") for i in range(4)]
        updates += [("write", 0x4806), ("write", 0x4807)]
        check_events(cwd, simulator, addr["before_update"], addr["after_update"], updates)
        reads = [("read", 0x4606), ("read", 0x4607)] * 5
        check_events(cwd, simulator, addr["before_narrow"], addr["after_narrow"], reads)


def check_runtime(cwd, cc, simulator, flags, mode):
    addr = compile_objects(cwd, cc, [*flags, mode], ("runtime",))
    order = "big" if mode == "--keil-data" else "little"
    n, k, a, b, d = 0x930421fe, 0x12345, 0x83ba, 0x123, 31044

    def packed(width, *values):
        return b"".join((v % (1 << (8*width))).to_bytes(width, order) for v in values)

    expected = {
        0x5800: packed(4, n, n*k, n//k, n%k, n >> 12, n << 9, ~n, -d, a*b),
        0x5900: packed(2, a, a*b, a//b, a%b, -(d//b), -(d%b), 8, 0),
        0x5a00: struct.pack(">4f" if order == "big" else "<4f", 1.25, -4.375, -2.25, -31044.0),
        0x5b00: b"ababcdefg",
    }
    commands = [f"break {addr['stop']}", "step 500000"]
    commands += [f"dump /h xram {a} {a+len(v)-1} {len(v)}" for a, v in expected.items()]
    out = simulate(cwd, simulator, commands)
    if not re.search(rf"Stop at 0x0*{addr['stop']:x}: .*Breakpoint", out):
        raise AssertionError("runtime did not reach stop")
    for a, block in expected.items():
        expect(dump(out, a, len(block)), block, f"runtime result at {a:04x}")


def check_wide_shifts(cwd, cc, sim, flags, mode):
    """Read all eight bytes after each of the 64 defined shift counts."""
    run(cwd, cc, *flags, mode, "-o", "app.ihx", HERE / "wide.c", "-lliblonglong")
    addr = symbols(cwd)
    for name in ("_rrulonglong", "_rrslonglong", "_rlulonglong"):
        if name not in addr:
            raise AssertionError(f"Missing linked helper {name}")
    order = "big" if mode == "--keil-data" else "little"
    base = 0x5000
    out = simulate(cwd, sim, [f"break {addr['stop']}", "step 2000000",
                              f"dump /h xram {base} {base+1535} 32"])
    if f"Stop at 0x{addr['stop']:06x}:" not in out:
        raise AssertionError(out[-900:])
    for i, op in enumerate((lambda n: 0x91a2b3c4d5e6f708 >> n,
                            lambda n: -0x123456789abcdef >> n,
                            lambda n: 0x0123456789abcdef << n)):
        for n in range(0, 64, 4):
            want = b"".join((op(k) & 0xffffffffffffffff).to_bytes(8, order) for k in range(n, n+4))
            expect(dump(out, base+i*512+n*8, 32), want, f"shift table {i} counts {n}..{n+3}")


def check_stack_arguments(cwd, cc, sim, flags, mode=None):
    """Inspect the actual argument bytes before the callee has touched them."""
    if mode:
        flags = [*flags, mode]
    run(cwd, cc, *flags, "-o", "app.ihx", HERE / "arguments.c")
    addr = symbols(cwd)
    out = simulate(cwd, sim, [f"break {addr['publish']}", "step 200000",
                              "dump /h sfr 0x81 0x82 2", "dump /h iram 0 0xff 16",
                              f"break {addr['stop']}", "step 200000",
                              "dump /h xram 0x5300 0x5304 5"])
    for name in ("publish", "stop"):
        if f"Stop at 0x{addr[name]:06x}:" not in out:
            raise AssertionError(out[-900:])
    sp, dpl = dump(out, 0x81, 2)
    iram = b"".join(dump(out, i, 16) for i in range(0, 256, 16))
    before, kind, scalars, pointers, after = dump(out, 0x5300, 5)
    expect(dpl, 0x39, "first argument in DPL")
    expect((kind, scalars, pointers), (0x39, 1, 1), "values in the callee")
    expect(after, before, "caller restored SP")
    # The hardware call pushes the return address above the arguments.
    expected = {
        None: "fe 42 fe 42 00 c3 7a 78 56 34 12",
        "--keil-generic-pointers": "fe 42 01 42 fe c3 7a 78 56 34 12",
        "--keil-data": "42 fe 01 42 fe 7a c3 12 34 56 78",
    }
    arguments = bytes.fromhex(expected[mode])
    expect(sp - before, len(arguments) + 2, "stack depth on entry")
    expect(iram[before + 1:sp - 1], arguments, "stacked arguments")


def check_pointer_stores(cwd, cc, sim, flags):
    """A temporary destination and a stacked byte can borrow both R0 and R1."""
    for space in ("__data", "__idata", "__pdata"):
        run(cwd, cc, *flags, "-DBUFFER_SPACE=" + space, "-o", "app.ihx", HERE / "pointer_store.c")
        stop = symbols(cwd)["stop"]
        out = simulate(cwd, sim, [f"break {stop}", "step 200000", "dump /h xram 0x5300 0x5306 7"])
        if f"Stop at 0x{stop:06x}:" not in out:
            raise AssertionError(out[-900:])
        before, mark, after, stored, total, low, high = dump(out, 0x5300, 7)
        expect(after, before, f"{space} restored SP")
        expect((mark, stored, total), (0x45, 0x45, 0x51), f"{space} live fields after store")
        expect((low, high), (0x2a, 0xa6), f"{space} guard bytes")


def check_indirect_frames(cwd, cc, sim, flags):
    """A store and reload can agree on the wrong address. Check the bus accesses too."""
    run(cwd, cc, *flags, "-o", "app.ihx", HERE / "frame_cells.c")
    addr = symbols(cwd)
    expect((addr["cell"], addr["pair"]), (0xc0, 0xd4), "fixed IDATA placements")
    out = simulate(cwd, sim, [f"break {addr['done']}", "step 30000",
                              "dump /h iram 0xc0 0xc0 1", "dump /h iram 0xd4 0xd5 2",
                              "dump /h xram 0x5c00 0x5c01 2"])
    expect(dump(out, 0x5c00, 2), bytes([0x57, 1]), "stacked byte and word results")
    expect(dump(out, 0xc0, 1), bytes([0x57]), "byte at its declared IDATA address")
    order = "big" if "--keil-data" in flags else "little"
    expect(dump(out, 0xd4, 2), (0x5183).to_bytes(2, order), "word at its declared IDATA address")
    events = [("write", 0xc0), ("read", 0xc0), ("write", 0xd4), ("write", 0xd5),
              ("read", 0xd4), ("read", 0xd5)]
    guards = [*range(0xb8, 0xc0), *range(0xcc, 0xd4)]
    check_events(cwd, sim, addr["before"], addr["done"], events, guards, space="iram")

    if "--model-large" in flags and "--stack-auto" in flags:
        from extended import registers, execute
        for cell in (0, 1):
            opts = [*flags, "--keil-active-bank", "--nostdlib", f"-DCELL={cell}"]
            addr = compile_objects(cwd, cc, opts, ("frame_bank",))
            for bank in range(4):
                initial, setup = registers(bank, addr["stop"], {})
                setup += ["set mem sfr 0x82 0x9b", "set mem iram 0xf6 0x28"]
                expected = bytearray(initial)
                expected[cell] = 0x9b
                out, _ = execute(cwd, sim, setup, addr["capture"], addr["stop"], bank, expected,
                                 ["dump /h iram 0x72 0x73 2", "dump /h iram 0xf6 0xf6 1"])
                expect(dump(out, 0x72, 2), bytes([initial[cell], 0x9b]), "saved byte and parameter")
                expect(dump(out, 0, 32)[cell], 0x9b, "fixed register byte after store")
                expect(dump(out, 0xf6, 1), bytes([0x28]), "untouched upper IDATA")

    if "--model-small" in flags and "--stack-auto" in flags:
        from extended import registers, execute
        addr = compile_objects(cwd, cc, [*flags, "--xstack", "--nostdlib"], ("frame_page",))
        initial, setup = registers(0, addr["stop"], {})
        setup += ["set mem sfr 0xa0 0x12", "set mem sfr 0x82 0x57", "set mem iram 0x35 0x40",
                  "set mem xram 0x12bf 0x3a 0xd6 0x4b"]
        out, _ = execute(cwd, sim, setup, addr["save_byte"], addr["stop"], 0, initial,
                         ["dump /h xram 0x12bf 0x12c1 3", "dump /h xram 0x1240 0x1240 1",
                          "dump /h iram 0x35 0x35 1"])
        expect(dump(out, 0x12bf, 3), bytes.fromhex("3a 57 4b"), "PDATA byte and guards")
        expect(dump(out, 0x1240, 1), bytes([0x57]), "external stack local")
        expect(dump(out, 0x35, 1), bytes([0x40]), "restored external stack pointer")


def check_stable_stack(cwd, cc, sim, flags):
    """Check offsets through real C pointers, including nested and sibling blocks."""
    run(cwd, cc, *flags, "--keil-stable-stack", "-o", "app.ihx", HERE / "stack.c")
    stop = symbols(cwd)["stop"]
    out = simulate(cwd, sim, [f"break {stop}", "step 200000", "dump /h xram 0x5300 0x530f 16"])
    if f"Stop at 0x{stop:06x}:" not in out:
        raise AssertionError(out[-900:])
    data = dump(out, 0x5300, 16)
    expect([p - data[0] for p in data[:6]], [0, 1, 3, 6, 9, 6], "stack block offsets")
    expect(data[6:11], bytes.fromhex("6d 48 47 42 48"), "nested stack data and arguments")
    expect(data[12] - data[11], 1, "second frame offsets")
    expect(data[13], 0xb4, "second frame value")
    expect(data[15], data[14], "SP after both calls")


def check_mixed(cwd, cc):
    flags = ["-mmcs51", "--model-large", "--Werror"]
    run(cwd, cc, *flags, "-c", HERE / "access.c")
    run(cwd, cc, *flags, "--keil-data", "-c", HERE / "objects.c")
    message = run(cwd, cc, *flags, "--keil-data", "objects.rel", "access.rel", reject=True)
    if "Conflicting sdcc options" not in message:
        raise AssertionError(message)


def check_registers(cwd, cc, simulator, flags, mode, helpers=False):
    files = ("registers", "slots", "calls") if helpers else ("registers", "calls")
    options = [*flags, mode]
    if helpers:
        options = [*flags, "--keil-helpers"] + ([mode] if mode == "--keil-data" else [])
    addr = compile_objects(cwd, cc, options, files)
    order = "big" if mode == "--keil-data" else "little"
    code = (cwd / "calls.asm").read_text()
    if not re.search(r"^\s*acall\s+_arm\b", code, re.M):
        raise AssertionError("missing page-local call")
    if "--no-peep" not in flags:
        address = lambda name: addr[name].to_bytes(2, "big")
        page_jump = bytes([0x01 | ((addr["step"] >> 3) & 0xe0), addr["step"] & 255])
        entries = {
            "product": bytes.fromhex("90 46 71 e0 75 f0 ff a4 ff 22"),
            "merge": bytes.fromhex("ef 54 f8 4d ff 22"),
            "from_acc": bytes.fromhex("90 00 0c 12") + address("sample_status") + b"\xff\x22",
            "preset": bytes.fromhex("e4 fb 7d 09 7f 03 02") + address("combine"),
            "start_step": b"\xe4\xff" + page_jump,
            "forwarded": b"\x02" + address("read_at"),
        }
        if helpers:
            entries["flags"] = bytes.fromhex("90 00 05 12") + address("_keil_gptrgetoff") + b"\xff\x22"
            if order == "big":
                entries["read_serial"] = bytes.fromhex("90 00 04 02") + address("_keil_gptrgetlongoff")
                entries["publish_serial"] = (bytes.fromhex("90 00 04 12") + address("_keil_gptrputlongoff")
                                             + bytes.fromhex("90 00 03 74 01 02") + address("_keil_gptrputoff"))
        out = simulate(cwd, simulator, [f"dump /h rom {addr[k]} {addr[k]+len(v)-1} {len(v)}"
                                        for k, v in entries.items()])
        for name, body in entries.items():
            expect(dump(out, addr[name], len(body)), body, "optimized " + name)
    if helpers:
        slots = (cwd / "slots.rel").read_text()
        if not slots.startswith("XH3") or not (cwd / "slots.sym").exists():
            raise AssertionError("missing ASxxxx slot object or symbols")
        needed = {"__keil_gptrload", "__keil_gptrstore", "__keil_gptrgetoff", "__keil_gptrpost",
                  "__keil_gptrputbyte", "__keil_gptrputoff",
                  "__keil_gptrputword" if order == "big" else "__gptrput"}
        if order == "big":
            needed |= {"__keil_gptrgetlong", "__keil_gptrgetlongoff",
                       "__keil_gptrputlong", "__keil_gptrputlongoff"}
        imports = set(re.findall(r"^S (\w+) Ref", slots, re.M))
        expect(imports, needed | {"_arm"}, "slot helper imports")
        if "--no-peep" not in flags:
            expect(addr["snapshot"] - addr["publish"], 28, "page-local publication size")
        calls = (cwd / "registers.rel").read_text()
        for helper in ("__keil_gptrgetword", "__keil_gptrputword"):
            expect(helper in calls, order == "big", helper + " word layout")

    # Enter the compiled function with a synthetic caller-supplied register
    # file and return address. No matching C caller can conceal a wrong ABI.
    checks = []

    def invoke(name, args=None, result=None, *, writes=None, cy=None, product=None, word=0):
        start = addr[name]
        stop = addr["stop"]
        values = bytearray((17 * n + 35) & 255 for n in range(32))
        base = 8 * bank
        for n, v in (args or {}).items():
            values[base+n] = v
        target = addr["read_at"].to_bytes(2, order)
        setup = [
            "set mem iram 0 " + " ".join(map(str, values)),
            f"set mem iram 0x70 {stop & 255} {stop >> 8}",
            "set mem sfr 0x81 0x71",
            f"set mem sfr 0xd0 {0xc2 | (bank << 3)}",
            f"set mem xram 0x4671 {product if product is not None else 3} 0",
            f"set mem xram 0x4680 {target[0]} {target[1]}",
            "set mem xram 0x4684 " + " ".join(map(str, word.to_bytes(2, order))),
            "set mem xram 0x4402 0x46 0x3b 0x14 0xd5",
            "set mem xram 0x4710 0x7e 0x13 0x65 0x79",
            "set mem xram 0x47fe 0x01 0x43 0xff",
            "set mem iram 0x24 0x80 0",
        ]
        if name == "_keil_gptrpost":
            # Exercise wrap in the assembly contract without forming an
            # out-of-bounds C pointer. A:B is the unsigned displacement.
            setup += ["set mem sfr 0x82 0xfe 0x47", f"set mem sfr 0xe0 {word >> 8}",
                      f"set mem sfr 0xf0 {word & 255}", "set mem xram 0x47fe 0x7e 0xff 0xff"]
        commands = [f"run {start} {stop}", "dump /h iram 0 31 32",
                    "dump /h sfr 128 131 4", "dump /h sfr 208 208 1",
                    "dump /h sfr 224 224 1", "dump /h sfr 240 240 1"]
        for a, data in (writes or {}).items():
            commands.append(f"dump /h xram {a} {a+len(data)-1} {len(data)}")
        if name == "publish":
            commands.append("dump /h iram 0x25 0x25 1")
        if helpers and bank == 2 and name in ("publish", "advance_slot", "route", "publish_flags",
                                              "count", "update", "call_reader", "read_serial", "publish_serial"):
            reads = [("read", a) for a in range(0x4710, 0x4713)]
            stores = [("write", a) for a in range(0x47fe, 0x4801)]
            events = {
                "publish": reads + stores + [("read", 0x4713), ("write", 0x4720)],
                "advance_slot": [("read", 0x47fe), ("read", 0x4800), ("write", 0x4800),
                                 ("read", 0x47ff), ("write", 0x47ff)],
                "route": stores + [("read", 0x4403)],
                "publish_flags": [("write", a) for a in range(0x47f0, 0x47f3)] + [("read", 0x4403)],
                "count": [("read", 0x4402), ("read", 0x4403)],
                "update": [("write", 0x4402), ("write", 0x4403)],
                "read_serial": [("read", a) for a in range(0x4402, 0x4406)],
                "publish_serial": [("write", a) for a in (0x4402, 0x4403, 0x4404, 0x4405, 0x4401)],
                "call_reader": [("read", 0x4680), ("read", 0x4681), ("read", 0x4402)],
            }
            check_events(cwd, simulator, start, stop, events[name], setup=setup)
        check = f"{name}, bank {bank}"

        def verify(output):
            observed = dump(output, 0, 32)
            sfr = dump(output, 128, 4)
            psw = dump(output, 208, 1)[0]
            expect(sfr[1], 0x6f, check + " stack")
            expect(psw & 0x18, base, check + " PSW bank")
            expect(observed[:base]+observed[base+8:], values[:base]+values[base+8:],
                   check + " inactive banks")
            for n, v in (result or {}).items():
                expect(observed[base+n], v, check + f" R{n}")
            for a, data in (writes or {}).items():
                expect(dump(output, a, len(data)), data, check + f" XDATA {a:04x}")
            if cy is not None:
                expect(psw >> 7, cy, check + " carry")
            if product is not None:
                high, low = divmod(product * 255, 256)
                values[base+7] = low
                expect(observed, values, check + " registers")
                expect(sfr[2:], bytes.fromhex("71 46"), check + " DPTR")
                expect(dump(output, 224, 1)[0], low, check + " ACC")
                expect(dump(output, 240, 1)[0], high, check + " B")
                expect(psw, 0x42 | base | (4 if high else 0) | (bin(low).count("1") & 1),
                       check + " MUL flags")
            if name == "bridge":
                expect(sfr[2], 0xfd, check + " native DPL")
            if name == "merge" and "--no-peep" not in flags:
                values[base+7] = 0xe5
                expect(observed, values, check + " registers")
                expect(dump(output, 224, 1)[0], 0xe5, check + " ACC")
            if name == "_keil_gptrpost":
                expect(sfr[2:], bytes.fromhex("ff 47"), check + " slot cursor")
                expect(dump(output, 224, 1)[0], (word-1) >> 8, check + " new high byte")
                expect(dump(output, 240, 1)[0], word & 255, check + " offset low byte")
            if name == "publish":
                expect(dump(output, 0x25, 1)[0] & 1, 1, check + " pending bit")
            if name == "read_remaining":
                expected = ((word - 1) >> 8) & 255
                expect(dump(output, 224, 1)[0], expected, check + " subtraction result")
                if order == "big":
                    expect(sfr[2:], bytes.fromhex("85 46"), check + " word cursor")

        checks.append((["reset"] + setup + commands, verify))

    ptr = {3: 1, 2: 0x43, 1: 0xfe}
    hi, lo = (0x46, 0x3b) if order == "big" else (0x3b, 0x46)
    for bank in range(4):
        for n in (0, 1, 2, 127, 255):
            invoke("product", product=n)
        for n in (0, 1, 0x100, 0x8000, 0xffff):
            invoke("read_remaining", result={6: n >> 8, 7: n & 255}, word=n, cy=int(n == 0))
        invoke("count", ptr, {6: hi, 7: lo})
        invoke("direct_reader", result={6: hi, 7: lo})
        invoke("read_known", {6: 0x44, 7: 2}, {6: hi, 7: lo})
        invoke("update", {**ptr, 6: 0x3d, 7: 0x5c}, writes={0x4402: (0x3d5c).to_bytes(2, order)})
        invoke("merge", {7: 0x66, 5: 0x85}, {7: 0xe5})
        invoke("combine", {7: 0x61, 5: 0x52, 3: 3}, {7: 0xb6})
        for a, b in ((0, 0), (0xa5, 0xa5), (1, 0xff), (0xff, 1)):
            invoke("same", {7: a, 5: b}, cy=int(a == b))
        for b in (0x3bc7, 0x3bca, 0x42c7):
            args = {6: 0x3b, 7: 0xc7, 4: b >> 8, 5: b & 255, 2: 0x94, 3: 0x57}
            invoke("select_value", args, {6: 0x94, 7: 0x57} if b == 0x3bc7 else {6: 0x3b, 7: 0xc7})
        invoke("sum_bytes", {3: 1, 2: 0x44, 1: 2, 5: 4}, {7: 0x6a})
        invoke("sum_bytes", {3: 1, 2: 0x44, 1: 2, 5: 0}, {7: 0})
        invoke("wide", {4: 0x31, 5: 0x42, 6: 0x58, 7: 0xf3},
               {4: 0x3b, 5: 0x4d, 6: 0x65, 7: 0})
        invoke("next_byte", ptr, {3: 1, 2: 0x44, 1: 2})
        invoke("relay", ptr, {6: 0x5a, 7: 0x93}, writes={0x4402: (0x5a93).to_bytes(2, order)})
        invoke("call_reader", ptr, {7: 0x46})
        invoke("invoke", result={7: 0xe5})
        invoke("mix", {7: 0xef}, {7: 0xf5})
        invoke("forwarded", {3: 1, 2: 0x44, 1: 2}, {7: 0x46})
        invoke("swapped", {7: 0x85, 5: 0x66}, {7: 0xe5})
        invoke("preset", result={7: 12})
        invoke("start_step", result={7: 5})
        invoke("from_acc", result={7: 0xa9})
        invoke("finish", cy=1, writes={0x4672: bytes([0x57])})
        invoke("call_finish", result={7: 0x23})
        if helpers:
            slot = {6: 0x47, 7: 0xfe}
            old = {3: 1, 2: 0x43, 1: 0xff}
            moved = {0x47fe: bytes.fromhex("01 44 00")}
            opaque = {0x47fe: bytes.fromhex("7e 13 65")}
            invoke("publish", cy=1, writes={**opaque, 0x4720: bytes([0x79])})
            invoke("snapshot", {6: 0x47, 7: 0x10}, {3: 0x7e, 2: 0x13, 1: 0x65}, writes=opaque)
            invoke("snapshot", slot, old, writes={0x47fe: bytes.fromhex("01 43 ff")})
            invoke("route", ptr, {7: 0x3b}, writes={0x47fe: bytes.fromhex("01 43 fe")})
            invoke("advance_slot", result=old, writes=moved, cy=0)
            invoke("advance_at", slot, old, writes=moved, cy=0)
            invoke("read_slot", result=old)
            invoke("read_slot_at", slot, old)
            invoke("save_slot", ptr, writes={0x47fe: bytes.fromhex("01 43 fe")})
            invoke("save_slot_at", {**slot, **ptr}, writes={0x47fe: bytes.fromhex("01 43 fe")})
            invoke("flags", ptr, {7: 0x3b})
            invoke("publish_flags", ptr, {7: 0x3b}, writes={0x47f0: bytes.fromhex("01 43 fe")})
            invoke("set_flags", {**ptr, 5: 0x92}, writes={0x4403: b"\x92"})
            invoke("set_byte", {**ptr, 7: 0x7a}, writes={0x43fe: b"\x7a"})
            invoke("write_word", {**ptr, 4: 0xa5, 5: 0x0e}, writes={0x43fe: (0xa50e).to_bytes(2, order)})
            if order == "big":
                field = {3: 1, 2: 0x44, 1: 2}
                value = {4: 0x46, 5: 0x3b, 6: 0x14, 7: 0xd5}
                new = {4: 0x8c, 5: 0x61, 6: 0xed, 7: 0x39}
                invoke("read_serial", ptr, {**ptr, **value})
                invoke("read_long", field, {**field, **value})
                invoke("publish_serial", {**ptr, **new}, ptr, writes={0x4401: bytes.fromhex("01 8c 61 ed 39")})
                invoke("write_long", {**field, **new}, field, writes={0x4402: bytes.fromhex("8c 61 ed 39")})
            for n in (1, 0x1289):
                invoke("_keil_gptrpost", result={3: 0x7e, 2: 0xff, 1: 0xff, 0: n >> 8},
                       word=n, cy=1, writes={0x47fe: b"\x7e" + (n-1).to_bytes(2, "big")})
    bank = 0
    invoke("bridge")

    # Batch calls to avoid starting a simulator for each independent check.
    output = simulate(cwd, simulator, [cmd for steps, _ in checks for cmd in steps])
    chunks = re.split(rf"(?m)^Stop at 0x0*{addr['stop']:x}: .*Breakpoint", output)[1:]
    if len(chunks) != len(checks):
        raise AssertionError(f"Expected {len(checks)} returns, observed {len(chunks)}\n{output[-800:]}")
    for (_, verify), chunk in zip(checks, chunks):
        verify(chunk)


def check_signatures(cwd, cc):
    invalid = [
        "void f(unsigned char a, ...) __keil;",
        "void f(unsigned char a, char b, int c, char d) __keil;",
        "void f(long n, int m) __keil;",
        "void f(char *a, char *b) __keil;",
        "void f(int a) __keil __using(2);",
        "void f(int a) __keil_params(0x2000);",
        "void f(int a) __keil __keil_params(0xffff);",
        "void f(int a) __keil __keil_params(__xdata, 100, 1, 1);",
        "void f(int a) __keil __keil_params(__xdata, 100, 1, 0);",
        "void f(int a) __keil __keil_params(__xdata, 0xfff0, 1, 17);",
        "void f(int a) __keil __keil_params(__data, 0x7f, 1);",
        "void f(int a) __keil __keil_params(__idata, 0x40, 2);",
        "void f(int a) __keil __keil_params(__data, 0x18, 0);",
        "void f(int a) __keil __keil_params(0x10000UL);",
        "void f(int a) __keil __keil_params(__xdata, 0x2000, 1, __keil_reverse);",
        "void f(int a) __keil __keil_params(__xdata, 0x2000, 0, __keil_nohome);",
        "void f(char a, long b) __keil;",
        "void f(void) __keil __keil_params(0x2000);",
        "void f(void) __keil __keil_bank(1); void f(void) __keil __keil_bank(2) {}",
        "void f(void) __keil __keil_entry(1); void f(void) __keil __keil_entry(2);",
        "void f(void) __keil __keil_entry(1) {}",
        "void f(void) __keil __keil_bank(2) __acall;",
        "void f(void) __keil __keil_entry(0x10000UL);",
        "void f(void) __keil __keil_bank(256);",
        "void f(void) __keil __keil_bank(1, 256);",
        "void f(void) __keil_bank(1);",
        "static void f(void) __keil __keil_entry(3);",
        "void f(void) __acall __banked;",
        "void f(__bit b) __keil;",
        "char f(void) __keil_regs(ACC);",
        "char f(void) __keil __keil_regs(CY);",
        "void f(void) __keil __keil_regs(VOID, ACC);",
        "int f(char) __keil __keil_regs(BA);",
        "void f(char, char *) __keil __keil_regs(VOID, R1, R321);",
        "void f(int, char) __keil __keil_regs(VOID, R21, R2);",
        "void f(int, int) __keil __keil_regs(VOID, R47, R45);",
        "int f(void) __keil __keil_regs(R47) __preserves_regs(r4);",
        "int f(void) __keil __keil_regs(R47) __preserves_regs(R7);",
        "char f(void) __keil __preserves_regs(r4);",
        "char f(char a) __keil __keil_regs(ACC, ACC) __keil_bank(1) "
        "__preserves_regs(r0,r1,r2,r3,r4,r5,r6,r7) { return a; }",
        "void f(int, int, int) __keil __keil_regs(VOID, BR7, R45, R67);",
        "void f(int, char) __keil __keil_regs(VOID, AR7, ACC);",
        "void f(int, char) __keil __keil_regs(VOID, AR7, R7);",
        "int f(void) __keil __keil_regs(AR7) __preserves_regs(r7);",
        "char f(void) __keil __keil_regs(AR7);",
        "void f(int, char) __keil __keil_regs(VOID, AR1, ACC);",
        "void f(int, void *) __keil __keil_regs(VOID, AR1, R321);",
        "int f(void) __keil __keil_regs(AR1) __preserves_regs(r1);",
        "char f(void) __keil __keil_regs(AR1);",
        "int f(void) __keil __keil_regs(R8);",
        "void *f(void) __keil __keil_regs(DPTR);",
        "char __xdata *f(void) __keil __keil_regs(R321);",
        "char f(char) __keil __keil_regs(ACC, R5) __keil_params(0x2000);",
        "char f(char) __keil __keil_regs(ACC, R5) __keil_regs(ACC, R5);",
        "void f(long, long, char) __keil __keil_regs(VOID, R0123, R4567, B);",
        "char f(register volatile char x) __keil __keil_regs(ACC, R1) { return x; }",
        "void f(register volatile int x) __keil __keil_regs(VOID, R45) { x = 2; }",
        "long long f(void) __keil;",
        "int f(void) __carry_zero;",
        "void f(void) __keil __carry_zero;",
    ]
    for src in invalid + ["void f(char *p) __keil;", "char *f(void) __keil;"]:
        (cwd / "bad.c").write_text(src + "\n")
        flags = ["--keil-data"] if src in invalid else []
        msg = run(cwd, cc, "-mmcs51", *flags, "-c", "bad.c", reject=True)
        if "error 272" not in msg:
            raise AssertionError(f"{src}\n{msg}")
    for mismatch, error in (("char f(char x) { return x; }", "error 98"),
                            ("char (*cb)(char) = f;", "error 78")):
        (cwd / "bad.c").write_text("char f(char) __keil;\n" + mismatch + "\n")
        msg = run(cwd, cc, "-mmcs51", "-c", "bad.c", reject=True)
        if error not in msg:
            raise AssertionError(msg)


def check_control(cwd, cc, stock):
    for name in ("access", "objects"):
        src = HERE / (name + ".c")
        for flags in ([], ["--stack-auto", "--fomit-frame-pointer"]):
            objects = []
            for compiler in (stock, cc):
                run(cwd, compiler, "-mmcs51", "--model-large", *flags,
                    "--std-sdcc11", "--opt-code-size", "--Werror", "-c", src)
                objects.append((cwd / (name + ".rel")).read_bytes())
            if objects[0] != objects[1]:
                raise AssertionError(f"default mode changed {name}.rel {flags}")


def main():
    from sections import check_sections
    from stores import check_stores
    from overlays import check_overlays, check_overlay_errors, check_ordinary
    from extended import (check_blocks, check_block_errors, check_indirect_blocks, check_trailing,
                          check_banks, check_bank_errors, check_moves, check_named, check_named_errors,
                          check_groups, check_combined, check_slot_byte, check_queue, check_forward,
                          check_sampled, check_fields, check_shift, check_pass, check_polled, check_indexed,
                          check_constants, check_byte_result, check_preserved, check_reduction,
                          check_active_branches, check_active_integers, check_initializers, check_wrapped_initializers,
                          check_initializer_errors, check_literal_pointers, check_code_addresses,
                          check_xdata_addresses, check_placed_xdata, check_iram_addresses)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="sdcc")
    parser.add_argument("--sim", default="s51")
    parser.add_argument("--stock", help="compare default objects with this reference sdcc")
    parser.add_argument("--models", nargs="+", choices=MODELS, default=MODELS)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="sdcc-c51-") as tmp:
        cwd = Path(tmp)
        for model in args.models:
            for mode in MODES:
                for peep in (True, False):
                    flags = ["-mmcs51", "--model-" + model.split("-")[0]]
                    if model.endswith("-stack-auto"):
                        flags += ["--stack-auto", "--fomit-frame-pointer"]
                    flags += ["--std-sdcc11", "--opt-code-size", "--Werror"]
                    if not peep:
                        flags.append("--no-peep")
                    print(model, mode, "peephole" if peep else "no peephole", flush=True)
                    if mode == MODES[0] and peep:
                        check_ordinary(cwd, args.cc, args.sim, flags)
                    if mode == MODES[0]:
                        check_active_integers(cwd, args.cc, args.sim, flags)
                        check_volatile_members(cwd, args.cc, args.sim, flags)
                        check_iram_addresses(cwd, args.cc, args.sim, flags)
                        check_code_addresses(cwd, args.cc, args.sim, flags)
                        check_xdata_addresses(cwd, args.cc, args.sim, flags)
                        check_placed_xdata(cwd, args.cc, args.sim, flags)
                        check_initializers(cwd, args.cc, args.sim, flags)
                        check_wrapped_initializers(cwd, args.cc, args.sim, flags)
                        check_literal_pointers(cwd, args.cc, args.sim, flags)
                        check_stack_arguments(cwd, args.cc, args.sim, flags)
                        check_pointer_stores(cwd, args.cc, args.sim, flags)
                        check_indirect_frames(cwd, args.cc, args.sim, flags)
                    check_stack_arguments(cwd, args.cc, args.sim, flags, mode)
                    check_pointer_stores(cwd, args.cc, args.sim, [*flags, mode])
                    check_indirect_frames(cwd, args.cc, args.sim, [*flags, mode])
                    check_iram_addresses(cwd, args.cc, args.sim, [*flags, mode])
                    check_code_addresses(cwd, args.cc, args.sim, [*flags, mode])
                    check_xdata_addresses(cwd, args.cc, args.sim, [*flags, mode])
                    check_placed_xdata(cwd, args.cc, args.sim, [*flags, mode])
                    check_volatile_members(cwd, args.cc, args.sim, [*flags, mode])
                    check_objects(cwd, args.cc, args.sim, flags, mode)
                    check_initializers(cwd, args.cc, args.sim, flags, mode)
                    check_wrapped_initializers(cwd, args.cc, args.sim, flags, mode)
                    check_literal_pointers(cwd, args.cc, args.sim, flags, mode)
                    check_constants(cwd, args.cc, args.sim, flags, mode)
                    check_runtime(cwd, args.cc, args.sim, flags, mode)
                    check_wide_shifts(cwd, args.cc, args.sim, flags, mode)
                    check_stable_stack(cwd, args.cc, args.sim, [*flags, mode])
                    if model != "huge":
                        check_registers(cwd, args.cc, args.sim, flags, mode)
                        check_registers(cwd, args.cc, args.sim, flags, mode, helpers=True)
                        move_flags = [*flags, mode]
                        if not peep:
                            move_flags.remove("--opt-code-size")
                            move_flags += ["--nogcse", "--nolabelopt", "--noinvariant",
                                           "--noinduction", "--noloopreverse", "--nolospre"]
                        check_moves(cwd, args.cc, args.sim, move_flags)
                        check_slot_byte(cwd, args.cc, args.sim, [*flags, mode, "--keil-helpers"])
                        check_named(cwd, args.cc, args.sim, [*flags, mode, "--keil-helpers"])
                        if not peep:
                            check_named(cwd, args.cc, args.sim, [*flags, mode])
                        if mode == "--keil-data":
                            extended = [*flags, mode] + (["--keil-helpers"] if peep else [])
                            check_blocks(cwd, args.cc, args.sim, extended)
                            check_trailing(cwd, args.cc, args.sim, extended)
                            check_banks(cwd, args.cc, args.sim, extended)
                            check_overlays(cwd, args.cc, args.sim, extended)
                            check_combined(cwd, args.cc, args.sim, extended)
        check_stable_stack(cwd, args.cc, args.sim, ["-mmcs51", "--model-large", "--stack-auto", "--Werror"])
        check_overlay_errors(cwd, args.cc, args.sim, args.stock)
        check_initializer_errors(cwd, args.cc)
        check_bank_errors(cwd, args.cc, args.stock)
        check_named_errors(cwd, args.cc, args.stock)
        for mode in MODES:
            check_byte_result(cwd, args.cc, args.sim, mode)
        check_groups(cwd, args.cc, args.sim)
        check_queue(cwd, args.cc, args.sim)
        check_preserved(cwd, args.cc, args.sim)
        check_forward(cwd, args.cc, args.sim)
        check_pass(cwd, args.cc, args.sim)
        check_polled(cwd, args.cc, args.sim)
        check_indexed(cwd, args.cc, args.sim)
        check_active_branches(cwd, args.cc, args.sim)
        check_reduction(cwd, args.cc, args.sim)
        check_sampled(cwd, args.cc, args.sim)
        check_fields(cwd, args.cc, args.sim)
        check_shift(cwd, args.cc, args.sim)
        check_stores(cwd, args.cc, args.sim)
        check_sections(cwd, args.cc, args.sim, args.stock)
        check_block_errors(cwd, args.cc, args.stock)
        check_indirect_blocks(cwd, args.cc, args.sim)
        check_mixed(cwd, args.cc)
        check_signatures(cwd, args.cc)
        if args.stock:
            check_control(cwd, args.cc, args.stock)
    print("All object, access-order, register, overlay and mixed-link checks passed.")


if __name__ == "__main__":
    main()
