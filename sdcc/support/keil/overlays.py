"""Independent placement, call graph, recursion and interrupt checks."""
from itertools import combinations
from pathlib import Path
import re
import shutil
from check import HERE, compile_objects, dump, expect, run, simulate, symbols

RAM = ["--xram-loc", "0x4100", "--idata-loc", "0x80"]


def layout(cwd):
    text = (cwd / "app.map").read_text()
    rows = {}
    for kind, space, addr, size, group, name, policy in re.findall(
            r"^C51 (frame|slot) +([DIX]) ([0-9a-f]+) ([0-9a-f]+) (\d+) (\S+)(?: (\S+))?$", text, re.M):
        key = (kind, space, name)
        if key in rows:
            raise AssertionError(key)
        rows[key] = (int(addr, 16), int(size, 16), int(group), policy)
    frames = {key[1:]: row for key, row in rows.items() if key[0] == "frame"}
    # DATA and IDATA share physical RAM. Only members of the same
    # group can have overlapping spans.
    for ((a, n), (x, u, g, _)), ((b, m), (y, v, h, _)) in combinations(frames.items(), 2):
        if (a == "X") == (b == "X") and x < y + v and y < x + u:
            expect((a, x, g), (b, y, h), f"conflict between {n} and {m}")
    for space, label in zip("DIX", ("DATA", "IDATA", "XDATA")):
        sizes = {}
        total = 0
        for (s, name), (base, size, group, policy) in frames.items():
            if s != space:
                continue
            sizes[group] = max(sizes.get(group, 0), size)
            total += size
        used = sum(sizes.values())
        if f"C51 {label} frames {total} bytes, allocated {used}, saved {total-used}" not in text:
            raise AssertionError(f"incorrect {label} accounting")
    return frames, rows


def check_ordinary(cwd, cc, sim, flags):
    """Use ordinary SDCC functions and check independence from the data mode."""
    for mode in ([], ["--keil-generic-pointers"], ["--keil-data"]):
        addr = compile_objects(cwd, cc, [*flags, *mode, "--keil-overlays"], ("ordinary",))
        frames, _ = layout(cwd)
        if "--stack-auto" in flags or "--model-medium" in flags:
            expect(frames, {}, "stack and PDATA excluded")
        else:
            space = "D" if "--model-small" in flags else "X"
            left = frames[space, "ordinary:_left"]
            expect(left, frames[space, "ordinary:_right"], "ordinary sibling frames")
            expect(left[3], "shared", "ordinary local storage")
            expect(addr["left_PARM_2"], addr["right_PARM_2"], "ordinary parameters")
        out = simulate(cwd, sim, [f"break {addr['stop']}", "step 40000", "dump /h xram 0x49ff 0x4a00 2"])
        order = "big" if "--keil-data" in mode else "little"
        expect(dump(out, 0x49ff, 2), (0x928a).to_bytes(2, order), "return value and data layout")


def check_recursive(cwd, cc, sim, flags):
    reentrant = "" if "--stack-auto" in flags else "__reentrant"
    (cwd / "depth.c").write_text("""
typedef unsigned char byte;
__xdata __at(0x4240) volatile byte result;
byte recurse(byte depth) %s
{
    volatile byte saved = depth;
    if (!depth) return saved + 1;
    return recurse(depth - 1) + saved;
}
void stop(void) {}
void main(void) { result = recurse(6); stop(); }
""" % reentrant)
    run(cwd, cc, *flags, "-o", "app.ihx", "depth.c")
    expect(layout(cwd)[0], {}, "reentrant calls use the stack")
    stop = symbols(cwd)["stop"]
    out = simulate(cwd, sim, [f"break {stop}", "step 40000", "dump /h xram 0x4240 0x4240 1"])
    expect(dump(out, 0x4240, 1), bytes([1 + sum(range(7))]), "recursive stack locals")


def check_overlays(cwd, cc, sim, flags):
    opts = [*flags, "--keil-overlays"]
    check_recursive(cwd, cc, sim, opts)
    if "--stack-auto" in flags:
        return
    addr = compile_objects(cwd, cc, [*opts, *RAM], ("neighbors", "overlays"))
    frames, rows = layout(cwd)
    for space in "DIX":
        left = frames[space, "overlays:_left"]
        right = frames[space, "neighbors:_right"]
        expect((left[0], left[2]), (right[0], right[2]), f"{space} sibling address and group")
        expect(left[3], "shared", f"{space} group policy")
        for name in ("overlays:_tick", "overlays:_observe"):
            expect(frames[space, name][3], "interrupt", f"{name} asynchronous subtree")
        others = [left] + [frames[space, n] for n in (
            "overlays:_parent", "neighbors:_nested", "overlays:_tick", "overlays:_observe")]
        expect(len(set(f[2] for f in others)), 5, "nested and asynchronous calls stay separate")
    if any("visits" in k[2] for k in rows):
        raise AssertionError("static-duration local in overlay")
    for (space, name), (base, size, group, policy) in frames.items():
        if space == "X":
            reserved = set(range(0x4103, 0x4107)) | set(range(0x410a, 0x4113))
        else:
            reserved = set(range(32)) | {0x22, 0x23, 0x24, 0x26, 0x84, 0x85, 0x86}
            reserved.update(range(addr["_start__stack"], 256))
        expect(set(range(base, base+size)) & reserved, set(), "fixed RAM " + name)
    # In medium, unqualified storage is PDATA, outside the three overlay spaces.
    if "--model-medium" not in flags:
        space = "D" if "--model-small" in flags else "X"
        expect(addr["left_PARM_2"], addr["right_PARM_2"], "shared memory parameters")
        for owner, arg in (("overlays", "left"), ("neighbors", "right")):
            name = arg + "_PARM_2"
            expect(rows["slot", space, owner + ":_" + name][0], addr[name], "relocated parameter")
    # Seed ordinary XDATA and the holes before startup. Interrupt the
    # deepest call by raising TF0 with EA and ET0 set, then return via RETI.
    sp = []
    for interrupt in (False, True):
        commands = ["set mem xram 0x4103 1 2 3 4", "set mem xram 0x410a 9 9 9 9 9 9 9 9 9",
                    f"set mem xram {addr['global']} 122 122 122 122", f"break {addr['stop']}"]
        if interrupt:
            commands += [f"break {addr['sample']}", "step 40000", f"clear {addr['sample']}",
                         f"break {addr['tick']}", "set mem sfr 0xa8 0x82", "set mem sfr 0x88 0x20",
                         "step 500", f"clear {addr['tick']}"]
        out = simulate(cwd, sim, [*commands, "step 40000", "dump /h xram 0x4910 0x491f 16",
                                  "dump /h xram 0x4100 0x411f 32", "dump /h sfr 0x81 0x81 1",
                                  "dump /h sfr 0xd0 0xd0 1"])
        stops = [int(s, 16) for s in re.findall(r"^Stop at 0x(\w+): .*Breakpoint", out, re.M)]
        expect(stops, ([addr["sample"], addr["tick"]] if interrupt else []) + [addr["stop"]],
               "nested call, timer vector and foreground return")
        result = out.rsplit("Stop at ", 1)[1]
        sp.append(dump(result, 0x81, 1))
        expect(dump(result, 0xd0, 1)[0] & 0x18, 0, "return to foreground bank")
        expected = bytes([0x23 ^ 0x4f ^ 0xd3, 2, 0x43 ^ 0x2a ^ 0xd6 ^ 0x16 ^ 0x52,
                          0x64 ^ 0x31 ^ 0x75 ^ 0x2a, 0x32 ^ 0x29 ^ 0xd6 ^ 0x16 ^ 0x50,
                          0x17 ^ 0x29 ^ 0x3b ^ 0x4d, 0xe7 ^ 0x9a, 2, 0x40*interrupt,
                          0x73*interrupt, 0x2b, 0x3a, 1, 0, 0xc5, 0xc7])
        expect(dump(result, 0x4910, 16), expected, "ordinary locals, static visits, ISR and startup")
        mem = dump(result, 0x4100, 32)
        expect(mem[3:7], bytes(range(1, 5)), "fixed XDATA survived startup")
        expect(mem[10:19], bytes([0xe7, 0x9a] + [9]*7), "fixed block and reserved scratch")
    expect(sp[0], sp[1], "interrupt stack balance")


def check_overlay_errors(cwd, cc, sim, stock):
    """Check incomplete call graphs, separate linking, diagnostics and bounds."""
    flags = ["-mmcs51", "--model-large", "--keil-overlays", "--keil-data", "--opt-code-size"]

    def build(name, source, marked=True):
        (cwd / (name + ".c")).write_text(source)
        opts = flags if marked else [f for f in flags if f != "--keil-overlays"]
        run(cwd, cc, *opts, "-c", name + ".c")

    def link(*objects, error=None):
        msg = run(cwd, cc, *flags, "-o", "app.ihx", *objects, reject=bool(error))
        if error and error not in msg:
            raise AssertionError(f"expected {error}\n{msg}")

    build("edges", """
typedef unsigned char byte;
typedef byte (*cb)(void);
volatile byte input;
byte a(void) { volatile byte v = input; return v; }
byte b(void) { volatile byte v = input; return v; }
byte saved(void) { volatile byte v = input; return v; }
byte published(void) { volatile byte v = input; return v; }
byte shared(void) { volatile byte v = input; return v; }
byte orphan(void) { volatile byte v = input; return v; }
cb volatile hook;
cb const __code table[] = {published};
byte dispatch(void) { volatile byte v = input; return v + hook(); }
byte parent(void) { volatile byte v = input; return v + dispatch(); }
byte passthrough(void) { volatile byte v = input; return v + shared(); }
byte other(void) { return shared(); }
byte called_by_stock(void) { volatile byte v = input; return v; }
extern byte outside(void);
byte opaque(void) { volatile byte v = input; return outside() + v; }
void main(void) {
    hook = saved;
    input = a() + b() + saved() + published() + parent() + passthrough() + called_by_stock() + opaque();
}
""")
    build("outside", """
extern unsigned char called_by_stock(void);
unsigned char outside(void) { return called_by_stock(); }
""", marked=False)
    link("edges.rel", "outside.rel")
    frames, _ = layout(cwd)
    policies = {name.split(":_")[1]: row[3] for (_, name), row in frames.items()}
    for name, policy in {"a": "shared", "b": "shared", "saved": "callback", "published": "callback",
                         "shared": "multiple-roots", "dispatch": "opaque-call", "parent": "opaque-call",
                         "called_by_stock": "callback", "opaque": "opaque-call", "orphan": "separate"}.items():
        expect(policies[name], policy, "conservative call graph " + name)
    if stock:
        stock_ld = Path(shutil.which(stock) or stock).absolute().with_name("sdld")
        msg = run(cwd, stock_ld, "-nf", "app.lk", reject=True)
        if "__sdcc_c51_v1" not in msg:
            raise AssertionError(msg)

    # An opaque interrupt could reach any foreground entry.
    build("opaque_isr", """
extern unsigned char (*volatile hook)(void);
void irq(void) __interrupt(1) { hook(); }
""")
    link("edges.rel", "outside.rel", "opaque_isr.rel")
    expect({row[3] for row in layout(cwd)[0].values()}, {"opaque-interrupt"}, "unknown interrupt target")

    # A cycle crossing object boundaries cannot reuse its own static frame.
    build("outer", """
extern unsigned char inner(void);
unsigned char outer(void) { volatile unsigned char v = 2; return inner() + v; }
void main(void) { outer(); }
""")
    build("inner", """
extern unsigned char outer(void);
unsigned char inner(void) { return outer(); }
""")
    link("outer.rel", "inner.rel", error="recursive frame requires reentrant storage")
    build("conflict", """
volatile unsigned char result;
void use(void) { volatile unsigned char x = 3; result = x; }
void irq(void) __interrupt(1) { use(); }
void main(void) { use(); }
""")
    link("conflict.rel", error="interrupt reentry requires reentrant storage")

    # Distinct archives and object order must preserve the same lifetime proof.
    run(cwd, cc, *flags, "-c", HERE / "overlays.c")
    run(cwd, cc, *flags, "-c", HERE / "neighbors.c")
    sdar = Path(shutil.which(cc) or cc).absolute().with_name("sdar")
    run(cwd, sdar, "-rcs", "neighbors.lib", "neighbors.rel")
    for files in [("neighbors.rel", "overlays.rel"), ("overlays.rel", "neighbors.lib")]:
        link(*RAM, *files)
        addr = symbols(cwd)
        expect(addr["left_PARM_2"], addr["right_PARM_2"], "archive parameter sharing")
        out = simulate(cwd, sim, [f"break {addr['stop']}", "step 40000", "dump /h xram 0x4913 0x4913 1"])
        expect(dump(out, 0x4913, 1), b"\x0a", "cross-object call")

    link(*RAM, "--xram-size", "48", "overlays.rel", "neighbors.rel",
         error="XDATA placement outside configured region")
    link("--xram-loc", "0xfff0", "overlays.rel", "neighbors.rel",
         error="XDATA placement outside configured region")
    link(*RAM, "--iram-size", "132", "overlays.rel", "neighbors.rel",
         error="in internal RAM for area ISEG")
    link(*RAM, "--data-loc", "0x7c", "overlays.rel", "neighbors.rel",
         error="in internal RAM for area DSEG")
    # A hole in the first bitmap word must not round the next base up.
    build("aligned", """
__xdata __at(0x4102) volatile unsigned char hole;
__xdata volatile unsigned char block[32];
void main(void) { block[31] = hole; }
""")
    link("--xram-loc", "0x4101", "--xram-size", "34", "aligned.rel")
    expect(symbols(cwd)["block"], 0x4103, "unaligned exact fit")
    link("--xram-loc", "0x4101", "--xram-size", "33", "aligned.rel",
         error="XDATA placement outside configured region")
    damaged = (cwd / "neighbors.rel").read_text()
    for record in ("v1", "overlays"):
        line = f";!C51 {record}\n"
        for replacement in ("", line * 2):
            (cwd / "bad.rel").write_text(damaged.replace(line, replacement))
            link("overlays.rel", "bad.rel", error="Invalid C51 record")
    (cwd / "bad.rel").write_text(re.sub(r"^;!C51 .*\n", "", damaged, flags=re.M))
    link("overlays.rel", "bad.rel", error="Missing C51 marker or records")
    (cwd / "bad.rel").write_text(re.sub(r"^;!C51 slot .*\n", "", damaged, count=1, flags=re.M))
    link("overlays.rel", "bad.rel", error="frame size differs from slot sizes")
    (cwd / "bad.rel").write_text(re.sub(r"^;!C51 node _right .*\n", "", damaged, flags=re.M))
    link("overlays.rel", "bad.rel", error="missing function record")
