"""Check placement-dependent call/jump relaxation on unchanged XH3 objects."""
from check import dump, expect, run, simulate, symbols
from extended import image


def check_c_relax(cwd, cc, sim, args, order, local):
    for adjust, size in [(0xb391, 4), (0x99d4, 6)]:
        end = 0xb3f9 + size
        run(cwd, cc, *args, "-Wl-c51-relax=C51F_twice", f"-Wl-b{local}={adjust:#x}",
            f"-Wl-bC51F_twice=0xb3f9:{end:#x}", "-Wl-bC51F_gate=0xb3f6:0xb3f9",
            "-o", "app.ihx", "sections.rel")
        data = image(cwd)
        expect(bytes(data[0xb3f6+i] for i in range(3)), bytes.fromhex("02 b3 f9"), "fixed gate")
        expect(bytes(data[i] for i in range(0xb3f9, end)),
               bytes.fromhex("71 91 61 91" if size == 4 else "12 99 d4 02 99 d4"), "selected body")
        entries = symbols(cwd)
        expect(bytes(data[entries["targets"]+i] for i in range(4)),
               adjust.to_bytes(2, order) + (0xb3f9).to_bytes(2, order), "function pointers")
        rows = (cwd / "app.map").read_text().splitlines()
        expect(f"C51 size C51F_twice 00b3f9 6 {size} {end:06x} fits" in rows, True, "map")
        result = simulate(cwd, sim, [f"break {entries['stop']}", "step 30000",
                                     "dump /h xram 0x4210 0x4213 4"])
        expect(dump(result, 0x4210, 4), bytes([7, 9, 10, 0]), "relaxed callbacks and local calls")


def check_relax(cwd, tools):
    ld = tools / "sdld"
    selection = "-c51-relax=C51F_body"
    header = """
.module body
.globl __sdcc_c51_v1, _near, _far
;!C51 v1
;!C51 function C51F_body _body 0
.area C51F_body (CODE)
_body::
"""

    def assemble(source):
        (cwd / "body.asm").write_text(header + source + "\n")
        run(cwd, tools / "sdas8051", "-plosgff", "body.asm")

    def reject(reason, *options):
        message = run(cwd, ld, "-n", selection, *options, "body.rel", reject=True)
        if reason not in message:
            raise AssertionError(message)

    # Two byte selections, an unrelated word relocation and immediate
    # opcode values. Both kinds of relative branch span shortened code
    # in both directions. One LJMP has an interior area addend.
    assemble("""
    mov dptr,#_near
    mov a,#0x12
    mov r3,#<_near
    mov r4,#>_near
again:
    jz finish
    cjne a,#0x02,finish
    lcall _near
    djnz r5,again
    djnz 0x20,again
    ljmp finish
    lcall _far
finish:
    ljmp _near
""")
    defs = ["-g", "_near=0xd462", "-g", "_far=0x1111"]
    pin = "C51F_body=0xd610"
    run(cwd, ld, "-n", selection, "-b", pin + ":0xd62c", *defs, "-i", "app.ihx", "body.rel")
    data = image(cwd)
    expected = bytes.fromhex("90 d4 62 74 12 7b 62 7c d4 60 0f b4 02 0c 91 62 dd f7 "
                             "d5 20 f4 c1 2a 12 11 11 81 62")
    expect(bytes(data[i] for i in range(0xd610, 0xd62c)), expected, "branches, data and immediates")
    expect(0xd62c in data, False, "no trailing byte")
    short = ["-b", pin + ":0xd62b", *defs]
    reject("does not fit", *short, "-i", "bad.ihx")
    reject("output files", "-c51-measure", *short, "-i", "estimate.ihx")
    reject("duplicate selection", selection)
    reject("explicitly placed", *defs)
    reject("numeric -g", "-b", pin, "-g", "_near=0x100+1")
    report = run(cwd, ld, "-n", selection, "-c51-measure", *short, "body.rel")
    for row in ("C51 size C51F_body 00d610 31 28 00d62b over",
                "00d626 00d625 AJMP 00d62a C51F_body same-page",
                "00d629 00d627 LCALL 001111 _far page-or-bank"):
        expect(row in report, True, row)
    expect((cwd / "estimate.ihx").exists(), False, "no measurement image")

    # A preceding contraction changes the second site's post-instruction PC.
    assemble("    lcall _near\n    ljmp _far")
    for site in range(0xd7f9, 0xd802):
        for near, far in [(0xd012, 0xd134), (0xd012, 0xd934), (0xd812, 0xd934)]:
            run(cwd, ld, "-n", selection, "-b", f"C51F_body={site:#x}",
                "-g", f"_near={near:#x}", "-g", f"_far={far:#x}", "-i", "app.ihx", "body.rel")
            code = bytearray()
            for target, op in [(near, 0x12), (far, 2)]:
                if (site + len(code) + 2) // 2048 == target // 2048:
                    code.extend([op - 1 | ((target >> 3) & 0xe0), target & 255])
                else:
                    code.extend([op, target >> 8, target & 255])
            data = image(cwd)
            expect(bytes(data[site+i] for i in range(len(code))), bytes(code), "final PC page")
            expect(site + len(code) in data, False, "contracted end")

    # A forward local target can move onto the previous page because the
    # transfer itself shrinks. One byte later it must be widened again.
    assemble("    ljmp finish\n    nop\nfinish:\n    ret")
    for start, expected in [(0xd7fc, "e1 ff 00 22"), (0xd7fd, "02 d8 01 00 22")]:
        run(cwd, ld, "-n", selection, "-b", f"C51F_body={start:#x}", *defs, "-i", "app.ihx", "body.rel")
        data = image(cwd)
        code = bytes.fromhex(expected)
        expect(bytes(data[start+i] for i in range(len(code))), code, "local page crossing")

    for body, reason in [
            ("    acall _near", "long direct transfers"),
            ("    jmp @a+dptr", "computed jump"),
            ("    movc a,@a+pc", "PC-relative table"),
            ("    .db 0x80,0xff", "local instruction"),
            ("    .db 0x12", "truncated instruction"),
            ("    nop\n_alias::\n    ret", "exported symbol"),
            ("    lcall _near\n.area OTHER (CODE)\n    .dw _body+3", "interior address"),
            ("    lcall _near\n    mov dptr,#_body+3", "interior address")]:
        assemble(body)
        reject(reason, "-b", pin, *defs)
