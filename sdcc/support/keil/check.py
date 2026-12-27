#!/usr/bin/env python3
"""Build independent MCS-51 translation units and check bytes on a simulated 8052."""
import argparse
from pathlib import Path
import re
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
    return run(cwd, simulator, "-t", "C52", "-q", "-b", "-c", "-", "app.ihx",
               commands="\n".join([*commands, "quit", ""]))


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


def check_events(cwd, simulator, start, stop, expected, guards=()):
    commands = [f"break {start}", "run", f"break {stop}"]
    for location in sorted({a for _, a in expected} | set(guards)):
        commands.extend(f"break xram {k} {location}" for k in "rw")
    output = simulate(cwd, simulator, commands + ["run"] * (len(expected) + 1))
    events = [(k, int(a, 16)) for k, a in re.findall(
        r"Event .(read|write)' at xram\[0x([0-9a-f]+)\]", output)]
    expect(events, expected, "volatile access order")
    if not re.search(rf"Stop at 0x0*{stop:x}: .*Breakpoint", output):
        raise AssertionError(f"Trace did not reach end marker\n{output[-500:]}")


def compile_objects(cwd, cc, flags, files=("access", "objects")):
    for name in files:
        run(cwd, cc, *flags, "-c", HERE / (name + ".c"))
    run(cwd, cc, *flags, "-o", "app.ihx", *(f"{name}.rel" for name in reversed(files)))
    return symbols(cwd)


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
        reads = [("read", 0x4606), ("read", 0x4607)] * 5
        check_events(cwd, simulator, addr["before_narrow"], addr["after_narrow"], reads)


def check_mixed(cwd, cc):
    flags = ["-mmcs51", "--model-large", "--Werror"]
    run(cwd, cc, *flags, "-c", HERE / "access.c")
    run(cwd, cc, *flags, "--keil-data", "-c", HERE / "objects.c")
    message = run(cwd, cc, *flags, "--keil-data", "objects.rel", "access.rel", reject=True)
    if "Conflicting sdcc options" not in message:
        raise AssertionError(message)


def check_registers(cwd, cc, simulator, flags, mode):
    addr = compile_objects(cwd, cc, [*flags, mode], ("registers", "calls"))
    order = "big" if mode == "--keil-data" else "little"
    code = (cwd / "calls.asm").read_text()
    if not re.search(r"^\s*acall\s+_arm\b", code, re.M):
        raise AssertionError("missing page-local call")
    if "--no-peep" not in flags:
        start = addr["product"]
        out = simulate(cwd, simulator, [f"dump /h rom {start} {start+9} 10"])
        expect(dump(out, start, 10), bytes.fromhex("90 46 71 e0 75 f0 ff a4 ff 22"),
               "optimized active-bank multiply")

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
            "set mem xram 0x4402 0x46 0x3b",
        ]
        commands = [f"run {start} {stop}", "dump /h iram 0 31 32",
                    "dump /h sfr 128 131 4", "dump /h sfr 208 208 1",
                    "dump /h sfr 224 224 1", "dump /h sfr 240 240 1"]
        for a, data in (writes or {}).items():
            commands.append(f"dump /h xram {a} {a+len(data)-1} {len(data)}")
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
        invoke("wide", {4: 0x31, 5: 0x42, 6: 0x58, 7: 0xf3},
               {4: 0x3b, 5: 0x4d, 6: 0x65, 7: 0})
        invoke("next_byte", ptr, {3: 1, 2: 0x44, 1: 2})
        invoke("relay", ptr, {6: 0x5a, 7: 0x93}, writes={0x4402: (0x5a93).to_bytes(2, order)})
        invoke("call_reader", ptr, {7: 0x46})
        invoke("invoke", result={7: 0xe5})
        invoke("finish", cy=1, writes={0x4672: bytes([0x57])})
        invoke("call_finish", result={7: 0x23})
    bank = 0
    invoke("bridge")

    # Batch calls to avoid starting a simulator for each independent check.
    # An exec file also prevents console input echo splitting a memory dump.
    script = cwd / "registers.cmd"
    script.write_text("\n".join(cmd for steps, _ in checks for cmd in steps) + "\n")
    output = simulate(cwd, simulator, ['exec "registers.cmd"'])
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
        "void f(void) __acall __banked;",
        "void f(__bit b) __keil;",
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
                    check_objects(cwd, args.cc, args.sim, flags, mode)
                    if model != "huge":
                        check_registers(cwd, args.cc, args.sim, flags, mode)
        check_mixed(cwd, args.cc)
        check_signatures(cwd, args.cc)
        if args.stock:
            check_control(cwd, args.cc, args.stock)
    print("All object, access-order, register and mixed-link checks passed.")


if __name__ == "__main__":
    main()
