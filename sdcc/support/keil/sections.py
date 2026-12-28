"""Exercise separate MCS-51 CODE areas and explicit 11-bit transfers."""
from pathlib import Path
import re
import shutil

from check import HERE, dump, expect, run, simulate, symbols
from extended import BANKS, check_banks, image
from overlays import check_overlays
from relax import check_c_relax, check_relax


def check_pages(cwd, tools):
    # Use the same .rel for both sides of the page edge. The two transfers
    # also exercise the offset correction after an earlier J11 relocation.
    (cwd / "pages.asm").write_text("""
.module pages
.area SITE (CODE)
    acall _first
    ajmp _second
.area FIRST (CODE)
_first::
    ret
.area SECOND (CODE)
_second::
    ret
""")
    run(cwd, tools / "sdas8051", "-plosgff", "pages.asm")
    for site in (0xd7fc, 0xd7fd, 0xd7fe, 0xd7ff, 0xd800, 0xfffc):
        first = ((site + 2) & 0xf800) | 0x245
        second = ((site + 4) & 0xf800) | 0x378
        for a, b in [(first, second), (first ^ 0x800, second), (first, second ^ 0x800)]:
            bad = (a, b) != (first, second)
            message = run(cwd, tools / "sdld", "-n", "-i", "-b", f"SITE={site:#x}",
                          "-b", f"FIRST={a:#x}", "-b", f"SECOND={b:#x}",
                          "app.ihx", "pages.rel", reject=bad)
            if bad:
                if "2K Page relocation error" not in message:
                    raise AssertionError(message)
                continue
            data = image(cwd)
            for origin, opcode, target in [(site, 0x11, a), (site + 2, 1, b)]:
                expect(data[origin] & 31, opcode, "short transfer opcode")
                decoded = ((origin + 2) & 0xf800) | ((data[origin] & 0xe0) << 3) | data[origin+1]
                expect(decoded, target, "page from PC following ACALL or AJMP")

    # At the top of the last physical bank the PC wraps into common
    # CODE. Matching CPU addresses in distinct windows remain invalid.
    (cwd / "edge.asm").write_text("""
.module edge
.globl __sdcc_c51_v1
;!C51 v1
;!C51 bank 255 0
;!C51 bank 1 0
;!C51 function C51F_edge _edge 256
.area C51F_edge (CODE)
_edge::
    ajmp _landing
;!C51 function C51F_landing _landing 0
.area C51F_landing (CODE)
_landing::
    ret
""")
    run(cwd, tools / "sdas8051", "-plosgff", "edge.asm")
    config = "-i app.ihx\n-c51-banks 0x90,0xff,0x8000,0x1800\n"
    (cwd / "edge.lk").write_text(config + "-b C51F_edge=0xfffffe:0x1000000\n"
                                "-b C51F_landing=0x345\nedge.rel\n-e\n")
    run(cwd, tools / "sdld", "-nf", "edge.lk")
    data = image(cwd)
    expect((data[0xfffffe], data[0xffffff], data[0x345]), (0x61, 0x45, 0x22), "bank wrap")
    edge = (cwd / "edge.rel").read_text()
    (cwd / "cross.rel").write_text(edge.replace("C51F_landing _landing 0", "C51F_landing _landing 2"))
    (cwd / "edge.lk").write_text(config + "-b C51F_edge=0xffd7fe\n"
                                "-b C51F_landing=0x1d800\ncross.rel\n-e\n")
    message = run(cwd, tools / "sdld", "-nf", "edge.lk", reject=True)
    if "2K Page relocation error" not in message:
        raise AssertionError(message)


def check_sections(cwd, cc, sim, stock):
    tools = Path(shutil.which(cc) or cc).absolute().parent
    flags = ["-mmcs51", "--model-large", "--std-sdcc11", "--opt-code-size", "--Werror"]
    local = "C51L_sections.adjust"
    for order, mode in [("little", []), ("big", ["--keil-data"])]:
        args = [*flags, "--stack-auto", *mode]
        run(cwd, cc, *args, "--function-sections", "-c", HERE / "sections.c")
        rel = (cwd / "sections.rel").read_text()
        areas = re.findall(r"^A (\S+) size", rel, re.M)
        expect(len([a for a in areas if a.startswith(("C51L_", "C51F_"))]), 5, "whole functions")
        expect("S _adjust " in rel, False, "internal linkage")
        idx, caller = areas.index(local), areas.index("C51F_twice")
        record = f"R 00 00 {caller >> 8:02X} {caller & 255:02X}"
        ref = f"{idx >> 8:02X} {idx & 255:02X}"
        expect(f"{record} 00 04 {ref} 00 07 {ref}" in rel, True, "two area relocations to adjust")
        # Keep one three-byte gate and relink the same object at two pairs
        # of addresses. Even the page-local pair keeps full-width transfers.
        for adjust, twice in [(0x99d4, 0xb4ed), (0xb391, 0xb3f9)]:
            pins = [f"-Wl-b{local}={adjust:#x}:{adjust+6:#x}",
                    f"-Wl-bC51F_twice={twice:#x}:{twice+6:#x}", "-Wl-bC51F_gate=0xb3f6:0xb3f9"]
            run(cwd, cc, *args, *pins, "-o", "app.ihx", "sections.rel")
            entries = symbols(cwd)
            data = image(cwd)
            rows = (cwd / "app.map").read_text().splitlines()
            expect(f"C51 function {adjust:06x} 000006 {local} sections _adjust" in rows,
                   True, "private symbol on the map")
            expect((entries["twice"], entries["gate"]), (twice, 0xb3f6), "public entries")
            expect(bytes(data[0xb3f6+i] for i in range(3)), b"\x02" + twice.to_bytes(2, "big"),
                   "fixed jump width")
            operand = adjust.to_bytes(2, "big")
            expect(bytes(data[twice+i] for i in range(6)), b"\x12" + operand + b"\x02" + operand,
                   "relocated call and tail jump to local")
            expect(bytes(data[entries["targets"]+i] for i in range(4)),
                   adjust.to_bytes(2, order) + twice.to_bytes(2, order), "constant callbacks")
            result = simulate(cwd, sim, [f"break {entries['stop']}", "step 30000",
                                         "dump /h xram 0x4210 0x4213 4"])
            expect(dump(result, 0x4210, 4), bytes([7, 9, 10, 0]), "moved callbacks and local calls")

        check_c_relax(cwd, cc, sim, args, order, local)

    for bases, reason in [
        (["C51F_twice=0xb4ed:0xb4f2"], "does not fit"),
        (["C51F_gate=0xb3f6:0xb3f8"], "does not fit"),
        (["C51F_twice=0xffff"], "does not fit"),
        (["C51F_gate=0x10000"], "outside its CODE window"),
        (["C51F_gate=0xb400:0xb400"], "invalid exclusive end"),
        (["C51F_gate=0xb400:"], "invalid exclusive end"),
        (["C51F_gate=0xb400:0xb410x"], "invalid base or exclusive end"),
        (["C51F_gate=0x9900", "C51F_gate=0x9950"], "duplicate base"),
        (["C51F_gate=0xb402", "C51F_twice=0xb400"], "overlaps"),
        ([f"{local}=0xb400", "C51F_gate=0xb3fe"], "overlaps"),
        (["C51F_gate=0xb400", "CONST=0xb401"], "overlaps"),
    ]:
        message = run(cwd, cc, *args, *("-Wl-b"+s for s in bases), "-o", "bad.ihx",
                      "sections.rel", reject=True)
        if reason not in message:
            raise AssertionError(f"{bases} {message}")
    if stock:
        stock_ld = Path(shutil.which(stock) or stock).absolute().with_name("sdld")
        message = run(cwd, stock_ld, "-n", "-i", "unmarked.ihx", "sections.rel", reject=True)
        if "__sdcc_c51_v1" not in message:
            raise AssertionError(message)

    # The module name is the sanitized filename stem. Fail closed if
    # different files would silently concatenate two private routines.
    for suffix in ("one", "two"):
        (cwd / "same.c").write_text("static void local(void) {}\n"
                                   f"void {suffix}(void) {{ local(); }}\n")
        run(cwd, cc, *args, "--function-sections", "-c", "same.c", "-o", suffix + ".rel")
    message = run(cwd, tools / "sdld", "-n", "-i", "dup.ihx",
                  "one.rel", "two.rel", reject=True)
    if "C51L_same.local: duplicate area" not in message:
        raise AssertionError(message)

    check_pages(cwd, tools)
    check_relax(cwd, tools)
    check_banks(cwd, cc, sim, [*flags, "--keil-data"], scatter=True)
    for pin, reason in [("leaf=0x1b4ed", "outside its CODE window"),
                        ("outer=0x1fffe", "does not fit"),
                        ("leaf=0x2b4ed:0x30001", "outside its CODE window"),
                        ("stop=0x2345", "overlaps a fixed entry")]:
        message = run(cwd, cc, *flags, "--keil-data", "--keil-banks", BANKS,
                      "-Wl-bC51F_" + pin, "-o", "bad.ihx", "gates.rel", "banks.rel", reject=True)
        if reason not in message:
            raise AssertionError(f"{pin} {message}")
    # The two files also have private functions with the same spelling.
    check_overlays(cwd, cc, sim, [*flags, "--keil-data", "--function-sections"])
    rows = (cwd / "app.map").read_text()
    for module in ("overlays", "neighbors"):
        expect(f"C51L_{module}.observe {module} _observe" in rows, True, "file-local identity")
