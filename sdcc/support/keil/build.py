#!/usr/bin/env python3
"""Build an isolated MCS-51 compiler and matching libraries from this tree."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[2]
MODELS = ("large", "large-stack-auto", "small", "small-stack-auto", "medium", "huge")
TOOLS = ("sdcpp", "sdar", "sdnm", "sdranlib", "packihx", "makebin")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix", type=Path, help="new directory for the tested toolchain")
    parser.add_argument("--stock", type=Path, required=True,
                        help="installed SDCC 4.2.0 prefix containing bin and share/sdcc")
    parser.add_argument("--sim", default="s51")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    prefix = args.prefix.absolute()
    if prefix.exists() or prefix.is_symlink() or args.jobs < 1:
        parser.error("choose a new installation path and a positive job count")
    stock = args.stock.resolve()
    version = subprocess.check_output([stock / "bin/sdcc", "-v"], text=True)
    if not re.search(r"\b4\.2\.0 #13081\b", version) or "mcs51" not in version:
        parser.error(f"expected the 4.2.0 r13081 MCS-51 baseline, found {version!r}")

    env = os.environ.copy()
    for name in ("SDCC_HOME", "SDCC_INCLUDE", "SDCC_LIB", "MAKEFLAGS", "MFLAGS"):
        env.pop(name, None)
    env.setdefault("CXXFLAGS", "-O2 -g0 -std=c++14")
    env.setdefault("CFLAGS", "-O2 -g0")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sdcc-c51-", dir=prefix.parent) as work:
        build = Path(work)
        target = build / "install"
        bindir = target / "bin"
        share = target / "share/sdcc"
        bindir.mkdir(parents=True)
        env["TMPDIR"] = work
        env["PATH"] = str(bindir) + os.pathsep + env["PATH"]

        def run(*argv):
            subprocess.run(argv, env=env, cwd=build, check=True)

        configure = SOURCE / "configure"
        help_text = subprocess.check_output([configure, "--help"], text=True)
        ports = [p for p in re.findall(r"^  (--disable-\S+-port)\s", help_text, re.M) if p != "--disable-mcs51-port"]
        run(configure, "--prefix=" + str(prefix), "--disable-ucsim", "--disable-sdcdb",
            "--disable-non-free", "--disable-sdbinutils", "--disable-sdcpp", *ports)
        # The Git import leaves the SVN keyword in ChangeLog unexpanded.
        with (build / "src/version.h").open("w") as output:
            subprocess.run(["awk", "-f", SOURCE / "src/version.awk"], input="Revision 13081\n",
                           stdout=output, text=True, check=True)
        make = ["make", "-j" + str(args.jobs), "SDCC_SUB_VERSION=c51"]
        run(*make, "-C", "src")
        run(*make, "-C", "sdas/as8051", "all")
        run(*make, "-C", "sdas/linksrc", "sdcc-ld8051")
        for name in TOOLS:
            shutil.copy2(stock / "bin" / name, bindir / name)
            (build / "bin" / name).symlink_to(bindir / name)
        for name in ("sdcc", "sdas8051", "sdld"):
            shutil.copy2(build / "bin" / name, bindir / name)
        shutil.copytree(stock / "share/sdcc/include", share / "include")
        shutil.copy2(SOURCE / "device/include/mcs51/keil.h", share / "include/mcs51/keil.h")
        run(*make, "-C", "device/lib", "keil-mcs51", "KEIL_MODELS=" + " ".join(MODELS))
        for model in MODELS:
            shutil.copytree(stock / "share/sdcc/lib" / model, share / "lib" / model)
            shutil.copy2(build / "device/lib/build" / ("keil-active-" + model) / "libint.lib",
                         share / "lib" / model / "libint-active.lib")
            for flavor in ("keil-", "keil-gp-"):
                name = flavor + model
                shutil.copytree(build / "device/lib/build" / name, share / "lib" / name)
        run(bindir / "sdcc", "-v")
        run(sys.executable, "-B", SOURCE / "support/keil/check.py", "--cc", bindir / "sdcc",
            "--sim", args.sim, "--stock", stock / "bin/sdcc")
        target.rename(prefix)
    print(f"Installed {prefix / 'bin/sdcc'}")


if __name__ == "__main__":
    main()
