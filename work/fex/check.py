"""Apple silicon. Usage: python3 check.py FEX_SOURCE FMT_INCLUDE"""
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
if platform.system() != "Darwin" or platform.machine() != "arm64" or len(sys.argv) != 3:
    sys.exit(__doc__)
src, fmt = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
target = Path("FEXCore/Source/Interface/Core/JIT/BranchOps.cpp")


def extract(source, dest):
    op = source.read_text().split("DEF_OP(ValidateCode) {")[1].split("DEF_OP(")[0]
    body = op.split("// Changes to TMP1")[1].split("  sub(")[0]
    if body.count("crc32") != 4:
        sys.exit("Unexpected ValidateCode implementation")
    dest.write_text(body)


with tempfile.TemporaryDirectory(prefix="fex-crc-") as tmp:
    root = Path(tmp)
    (root / target).parent.mkdir(parents=True)
    shutil.copyfile(src / target, root / target)
    extract(root / target, root / "base.inc")
    subprocess.run(["git", "apply", "--no-index", here / "arm64-crc-loads.patch"], cwd=root, check=True)
    extract(root / target, root / "trial.inc")
    subprocess.run(["git", "apply", "--no-index", here / "crc-difference.patch"], cwd=root, check=True)
    op = (root / target).read_text().split("DEF_OP(ValidateCode) {")[1].split("\n}")[0]
    (root / "difference.inc").write_text(op[op.index("  sub("):] + "\n")
    # The emitter includes Linux allocation helpers unused by this test.
    (root / "malloc.h").write_text("#include <malloc/malloc.h>\n")
    subprocess.run(["clang++", "-std=c++20", "-O2", "-I", src / "CodeEmitter",
                    "-I", src / "FEXCore/include", "-I", src / "FEXHeaderUtils", "-I", fmt,
                    "-I", root, "-DMADV_HUGEPAGE=MADV_NORMAL", "-DMADV_NOHUGEPAGE=MADV_NORMAL",
                    here / "emit.cpp", "-o", "emit"], cwd=root, check=True)
    asm = subprocess.check_output([root / "emit"], text=True)
    ops = dict(re.findall(r"^_(\w+):\nmov x4,x0\n((?:\.long .+\n)+)ret", asm, re.M))
    if len(ops) != 2 * 64:
        sys.exit("Missing emitted variants")
    # Zero bytes give CRC 0. Time 135 checks per loop without a call for each one.
    for copies in (1, 128):
        with (root / "crc.s").open("w") as out:
            out.write(asm)
            for width in (9, 15):
                for tag in ("old", "new"):
                    name = f"_{tag}_b{width}"
                    print(f".p2align 7\n.globl {name}\n{name}:\nmov x4,x0\nmov w5,w1\n"
                          f"1:\n.rept {copies}", file=out)
                    lengths = list(range(1, width + 1)) * (135 // width)
                    for n in lengths:
                        out.write(ops[tag + str(n)])
                        print(f"cbnz w0,2f\nadd x4,x4,#{n}", file=out)
                    print(f"sub x4,x4,#{sum(lengths)}\n.endr\nsubs w5,w5,#1\nb.ne 1b\n"
                          "mov w0,#0\nret\n2:\nmov w0,#1\nret", file=out)
        subprocess.run(["clang", "-O2", "-Wall", "-Wextra", "-Werror", f"-DCOPIES={copies}",
                        here / "check.c", "crc.s", "-o", "check"], cwd=root, check=True)
        print(f"{135 * copies} checks per loop", flush=True)
        subprocess.run([root / "check"], check=True)
