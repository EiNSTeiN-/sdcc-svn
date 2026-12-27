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
    commands = [f"break {addr['before']}", "run", f"break {addr['after']}"]
    for location in sorted({a for _, a in expected} | {0x4302}):
        commands.extend(f"break xram {k} {location}" for k in "rw")
    output = simulate(cwd, simulator, commands + ["run"] * (len(expected) + 1))
    events = [(k, int(a, 16)) for k, a in re.findall(
        r"Event .(read|write)' at xram\[0x([0-9a-f]+)\]", output)]
    expect(events, expected, "volatile access order")
    if not re.search(rf"Stop at 0x0*{addr['after']:x}: .*Breakpoint", output):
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
        0x4700: bytes.fromhex("c3 3a 51 9e c3 a7 01 c3 56 84 56 9b 00 01 01 00 01 01 00 97 89 ce 01 9e 9e"),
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


def check_mixed(cwd, cc):
    flags = ["-mmcs51", "--model-large", "--Werror"]
    run(cwd, cc, *flags, "-c", HERE / "access.c")
    run(cwd, cc, *flags, "--keil-data", "-c", HERE / "objects.c")
    message = run(cwd, cc, *flags, "--keil-data", "objects.rel", "access.rel", reject=True)
    if "Conflicting sdcc options" not in message:
        raise AssertionError(message)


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
        check_mixed(cwd, args.cc)
        if args.stock:
            check_control(cwd, args.cc, args.stock)
    print("All object, access-order and mixed-link checks passed.")


if __name__ == "__main__":
    main()
