# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Rewrite GCC SH-2 assembly output into SH-1 (SH7021) compatible assembly.

The Yaul sh2eb-elf toolchain has no SH-1 mode, so GCC emits a few SH-2-only
instructions that the Casio Loopy's SH7021 traps as illegal instructions:

* DT Rn          - rewritten to ADD #-1,Rn + TST Rn,Rn
* MUL.L Rm,Rn    - rewritten with MULU.W 16x16 partial products
* DMULS.L / DMULU.L - rewritten to SH-1 helper calls that compute the full
                   64-bit product with 16x16 partial products; the signed
                   variant applies the two's-complement correction to the
                   high word so MACH:MACL are exact
* BRAF/BSRF      - rewritten to MOV.L literal + JMP @Rn
* BT/S and BF/S  - avoided at compile time with -fno-delayed-branch

``patch_assembly`` validates the result so a future source change cannot
silently regress to SH-2-only instructions.
"""
from __future__ import annotations

import re

_FORBIDDEN = (
    "bt.s", "bf.s", "braf", "bsrf", "dt", "mul.l", "mac.l",
    "dmuls.l", "dmulu.l", "shad", "shld", "tas.b",
)


def _mul_l_expansion(rm: str, rn: str) -> list[str]:
    """Return SH-1 instructions computing the low 32 bits of Rn*Rm into MACL.

    Clobbers r0-r4 (saved on the stack) and sets MACL like MUL.L. The fixed
    logical shifts (SHLL16/SHLR16) do not affect the T bit, so T is preserved.
    """
    if "r15" in (rm, rn):
        raise ValueError("loopy sh1: MUL.L with stack-pointer operand is unsupported")
    return [
        "\tmov.l\tr0,@-r15",
        "\tmov.l\tr1,@-r15",
        "\tmov.l\tr2,@-r15",
        "\tmov.l\tr3,@-r15",
        "\tmov.l\tr4,@-r15",
        *_copy_mul_operands(rm, rn, "r0", "r1"),
        "\textu.w\tr0,r2",       # a_lo
        "\textu.w\tr1,r3",       # b_lo
        "\tmov\tr0,r4",
        "\tshlr16\tr4",          # a_hi
        "\tshlr16\tr1",          # b_hi
        "\tmulu.w\tr4,r3",       # a_hi * b_lo
        "\tsts\tmacl,r4",
        "\tmulu.w\tr2,r1",       # a_lo * b_hi
        "\tsts\tmacl,r0",
        "\tadd\tr4,r0",          # cross terms
        "\tshll16\tr0",
        "\tmulu.w\tr2,r3",       # a_lo * b_lo
        "\tsts\tmacl,r2",
        "\tadd\tr0,r2",
        "\tlds\tr2,macl",
        "\tmov.l\t@r15+,r4",
        "\tmov.l\t@r15+,r3",
        "\tmov.l\t@r15+,r2",
        "\tmov.l\t@r15+,r1",
        "\tmov.l\t@r15+,r0",
    ]


def _copy_mul_operands(rm: str, rn: str, dst_a: str, dst_b: str) -> list[str]:
    """Move multiply operands into dst_a/dst_b without clobbering a source."""
    tmp = "r0"
    if rm in ("r0", "r1") or rn in ("r0", "r1"):
        tmp = "r2"
        if rm in ("r0", "r1", "r2") or rn in ("r0", "r1", "r2"):
            tmp = "r3"
    if rm == rn:
        if rm == dst_a:
            return [f"\tmov\t{dst_a},{dst_b}"]
        if rm == dst_b:
            return [f"\tmov\t{dst_b},{dst_a}"]
        return [f"\tmov\t{rm},{dst_a}", f"\tmov\t{rm},{dst_b}"]
    if rm == dst_a and rn == dst_b:
        return []
    if rm == dst_b and rn == dst_a:
        return [f"\tmov\t{dst_a},{tmp}", f"\tmov\t{dst_b},{dst_a}",
                f"\tmov\t{tmp},{dst_b}"]
    if rm == dst_b:
        return [f"\tmov\t{dst_b},{dst_a}", f"\tmov\t{rn},{dst_b}"]
    if rn == dst_a:
        return [f"\tmov\t{dst_a},{dst_b}", f"\tmov\t{rm},{dst_a}"]
    if rm == dst_a:
        return [f"\tmov\t{rn},{dst_b}"]
    if rn == dst_b:
        return [f"\tmov\t{rm},{dst_a}"]
    return [f"\tmov\t{rm},{dst_a}", f"\tmov\t{rn},{dst_b}"]


def _double_mul_call(rm: str, rn: str, signed: bool, tag: int) -> list[str]:
    """Call the SH-1 DMULS.L/DMULU.L helper without growing the host function.

    The helper receives the operands in r4/r5 and writes the full 64-bit
    product to MACH:MACL. Every register the helper may touch (r0-r7), PR and
    SR (including T) are saved around the call, so the generated code sees the
    same register/flag contract as the original SH-2 instruction.
    """
    if "r15" in (rm, rn):
        raise ValueError("loopy sh1: DMULS.L/DMULU.L with stack-pointer operand is unsupported")
    helper = "__maco_dmuls" if signed else "__maco_dmulu"
    pool = f".Lmaco_dmul_pool_{tag}"
    skip = f".Lmaco_dmul_skip_{tag}"
    out = [f"\tmov.l\tr{n},@-r15" for n in range(8)]
    out.extend(_copy_mul_operands(rm, rn, "r4", "r5"))
    out.extend([
        "\tsts\tpr,r0",
        "\tmov.l\tr0,@-r15",
        "\tstc\tsr,r0",
        "\tmov.l\tr0,@-r15",
        f"\tmov.l\t{pool},r0",
        f"\tbra\t{skip}",
        "\tnop",
        "\t.align\t2",
        f"{pool}:",
        f"\t.long\t{helper}",
        f"{skip}:",
        "\tjsr\t@r0",
        "\tnop",
        "\tmov.l\t@r15+,r0",
        "\tldc\tr0,sr",
        "\tmov.l\t@r15+,r0",
        "\tlds\tr0,pr",
    ])
    out.extend(f"\tmov.l\t@r15+,r{n}" for n in range(7, -1, -1))
    return out


_LABEL = re.compile(r"^\.L\d+:\s*$")
_MOVW_POOL = re.compile(r"^\s*mov\.w\s+(\.L\d+)\s*,\s*(r\d+)\s*$")
_BRAF = re.compile(r"^\s*braf\s+(r\d+)\s*$")
_WORD_REL = re.compile(r"^\s*\.word\s+(.+?)\s*-\s*(\.L\d+)\s*$")
_MOVW_INDIRECT = re.compile(r"^\s*mov\.w\s+@\(")


def patch_assembly(text: str, name: str = "<asm>") -> str:
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    dmul_tag = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        # Long-branch trampoline:
        #   mov.w .Lpool,rN / braf rN / <delay slot> / .Lpool: / .word target-.Lpool
        m = _MOVW_POOL.match(line)
        if m and i + 4 < len(lines):
            braf = _BRAF.match(lines[i + 1])
            if braf is not None:
                # line i    = mov.w .Lpool,rN
                # line i+1  = braf rN
                # line i+2  = delay-slot instruction
                # line i+3  = .Lpool:
                # line i+4  = .word target-.Lpool
                pool_label = lines[i + 3].strip()[:-1]
                word = _WORD_REL.match(lines[i + 4])
                if (braf.group(1) == m.group(2)
                        and _LABEL.match(lines[i + 3].strip())
                        and pool_label == m.group(1)
                        and word is not None and word.group(2) == m.group(1)):
                    out.append(f"\tmov.l\t{m.group(1)},{m.group(2)}")
                    out.append(f"\tjmp\t@{m.group(2)}")
                    out.append(lines[i + 2])
                    out.append("\t.align\t2")
                    out.append(lines[i + 3])
                    out.append(f"\t.long\t{word.group(1)}")
                    i += 5
                    continue
                raise ValueError(
                    f"loopy sh1: unrecognized BRAF pattern in {name} line {i + 1}")
        if _BRAF.match(line):
            if i > 0 and _MOVW_INDIRECT.match(lines[i - 1]):
                raise ValueError(
                    f"loopy sh1: indirect jump table BRAF in {name} line {i + 1}; "
                    "compile with -fno-jump-tables")
            raise ValueError(f"loopy sh1: unrecognized BRAF in {name} line {i + 1}")

        m = re.match(r"^\s*dt\s+(r\d+)\s*$", line)
        if m:
            reg = m.group(1)
            out.append(f"\tadd\t#-1,{reg}")
            out.append(f"\ttst\t{reg},{reg}")
            i += 1
            continue

        m = re.match(r"^\s*mul\.l\s+(r\d+)\s*,\s*(r\d+)\s*$", line)
        if m:
            out.extend(_mul_l_expansion(m.group(1), m.group(2)))
            i += 1
            continue

        m = re.match(r"^\s*(dmuls|dmulu)\.l\s+(r\d+)\s*,\s*(r\d+)\s*$", line)
        if m:
            dmul_tag += 1
            out.extend(_double_mul_call(m.group(2), m.group(3),
                                        m.group(1) == "dmuls", dmul_tag))
            i += 1
            continue

        if stripped and not stripped.startswith((".", "#", "@", "!", "/*")):
            mnemonic = stripped.split()[0]
            if mnemonic in _FORBIDDEN:
                raise ValueError(
                    f"loopy sh1: SH-2-only instruction '{mnemonic}' remains in {name} "
                    f"line {i + 1}")
        out.append(line)
        i += 1
    return "\n".join(out) + "\n"


_BRANCH_LINE = re.compile(r"^\s*(bra|bt|bf)\s+(\.L\d+)\s*$")
_OVERFLOW_ERROR = re.compile(
    r":(\d+): Error: displacement to defined symbol (\.L\w+) overflows \d+-bit field")
_PCREL_ERROR = re.compile(r":(\d+): Error: pcrel too far")
_PCREL_LOAD = re.compile(r"^\s*(mov\.[wl])\s+(\.L\w+)\s*,(r\d+)\s*$")
_SHORT_DATA = re.compile(r"^\s*\.(?:short|word|hword|half)\s+([-+]?(?:0[xX][0-9A-Fa-f]+|\d+))\s*$")
_LONG_DATA = re.compile(r"^\s*\.long\s+(.+?)\s*$")


def overflow_branch_lines(assembler_error: str) -> list[tuple[int, str]]:
    """Extract (1-based line, target) pairs from GNU as branch-overflow errors."""
    found = []
    for match in _OVERFLOW_ERROR.finditer(assembler_error):
        found.append((int(match.group(1)), match.group(2)))
    return found


def pcrel_overflow_lines(assembler_error: str) -> list[int]:
    """Extract 1-based lines with out-of-range PC-relative literal loads."""
    return [int(match.group(1)) for match in _PCREL_ERROR.finditer(assembler_error)]


def expand_overflow_pcrel_loads(lines: list[str], line_numbers: list[int],
                                tag: list[int]) -> None:
    """Move out-of-range 16/32-bit literal loads next to their instruction.

    SH-1 MOV.W @(disp,PC),Rn reaches 510 bytes and MOV.L @(disp,PC),Rn reaches
    1020 bytes, so a literal pool in a very large generated function can drift
    away after SH-1 rewrites. The value is copied into an inline literal
    immediately after the load and execution branches over it.
    """
    labels = {}
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(".L") and stripped.endswith(":"):
            labels.setdefault(stripped[:-1], index)
    # Resolve every target literal BEFORE modifying lines so earlier
    # insertions never shift label indices for later (lower-line) loads.
    plans = []
    for line_no in sorted(set(line_numbers), reverse=True):
        index = line_no - 1
        if not (0 <= index < len(lines)):
            raise ValueError(f"loopy sh1: pcrel error line {line_no} is out of range")
        match = _PCREL_LOAD.match(lines[index])
        if match is None:
            raise ValueError(
                f"loopy sh1: unsupported pcrel overflow at line {line_no}: "
                f"{lines[index]!r}")
        op, label, reg = match.group(1), match.group(2), match.group(3)
        label_index = labels.get(label)
        if label_index is None or label_index + 1 >= len(lines):
            raise ValueError(f"loopy sh1: missing pcrel literal {label} at line {line_no}")
        data_line = lines[label_index + 1]
        if op == "mov.w":
            data_match = _SHORT_DATA.match(data_line)
            directive = ".short"
        else:
            data_match = _LONG_DATA.match(data_line)
            directive = ".long"
        if data_match is None:
            raise ValueError(
                f"loopy sh1: unsupported pcrel literal {label} at line {line_no}: "
                f"{data_line!r}")
        plans.append((index, op, reg, directive, data_match.group(1)))
    for index, op, reg, directive, value in plans:
        tag[0] += 1
        literal = f".Lmac_pcrel_{tag[0]}"
        skip = f".Lmac_pcrel_skip_{tag[0]}"
        replacement = [
            f"\t{op}\t{literal},{reg}",
            f"\tbra\t{skip}",
            "\tnop",
            "\t.align\t2",
            f"{literal}:",
            f"\t{directive}\t{value}",
            f"{skip}:",
        ]
        lines[index:index + 1] = replacement


def expand_overflow_branches(lines: list[str], branches: list[tuple[int, str]],
                             tag: list[int]) -> None:
    """Expand out-of-range BRA/BT/BF into PC-relative literal + JMP trampolines.

    The rewrite runs after GCC code generation because the SH-1 fix-up slightly
    enlarges huge generated functions and a few short branches cross the 8/12-bit
    displacement limits. ``bra`` delay slots are nops under -fno-delayed-branch.
    """
    for line_no, target in sorted(branches, reverse=True):
        index = line_no - 1
        if not (0 <= index < len(lines)):
            raise ValueError(f"loopy sh1: branch error line {line_no} is out of range")
        match = _BRANCH_LINE.match(lines[index])
        if match is None or match.group(2) != target:
            raise ValueError(
                f"loopy sh1: unsupported branch overflow at line {line_no}: "
                f"{lines[index]!r}")
        op = match.group(1)
        tag[0] += 1
        pool = f".Lmac_pool_{tag[0]}"
        skip = f".Lmac_skip_{tag[0]}"
        long_branch = [
            "\tmov.l\tr0,@-r15",
            f"\tmov.l\t{pool},r0",
            "\tjmp\t@r0",
            "\tmov.l\t@r15+,r0",
            "\t.align\t2",
            f"{pool}:",
            f"\t.long\t{target}",
        ]
        if op == "bra":
            replacement = long_branch
            # Drop the original branch delay-slot nop when present.
            if index + 1 < len(lines) and lines[index + 1].strip() == "nop":
                lines[index:index + 2] = replacement
            else:
                lines[index:index + 1] = replacement
        else:
            # bt target -> bf skip; long branch; skip:
            # bf target -> bt skip; long branch; skip:
            inverse = "bf" if op == "bt" else "bt"
            replacement = [f"\t{inverse}\t{skip}", *long_branch, f"{skip}:"]
            lines[index:index + 1] = replacement
