# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""H32 (256x224) 1024x1024 6-mipmap banked SEGA SSF Mode 7 generator for
Sega Genesis / Mega Drive.

Activated automatically by tools/build_native_genesis.py ONLY when a game's
Mode 7 floor asset is large (>= 768px wide, requiring > 4 MB ROM). Standard
<= 4 MB games keep their flat unbanked SEGA GENESIS cartridge untouched.

Memory map (8 MB SEGA SSF = 16 x 512 KB banks, 0xA130FD switches Slot 6):
  Bank  0       (0x000000..0x07FFFF): Fixed boot, game, SGDK, sky, sprites, LUTs
  Banks 1..3    (0x080000..0x1FFFFF): mip0 (1024x1024 padded, resident!)
  Bank  4       (0x200000..0x27FFFF): mip1 ( 512x512  padded, resident!)
  Bank  5       (0x280000..0x2FFFFF): mip2..mip5 (256..32 padded, resident!)
  Banks 6..15   (0x300000..0x7FFFFF): Precompiled 68000 angle kernels (512 KB/bank)
                                      switched into Slot 6 (0x300000) via 0xA130FD
"""
import math
import struct
import subprocess
from collections import Counter
from pathlib import Path

BANK_SIZE = 512 * 1024
M7_W = 128
M7_H = 72
M7_TILES_W = 32
M7_TILES_H = 9
HORIZON_Y = 76.0
FLOOR_Y = 80.0
PROJ_SCALE = 4800.0
N_ANGLES = 128  # ultra-smooth 2.8-degree heading precision!

# Exact resident base addresses for mip0..mip5 in Slots 1..5 (Banks 1..5)
MIP_BASE_ADDRS = [
    0x080000,  # Bank 1..3 (1.5 MB)
    0x200000,  # Bank 4    (512 KB)
    0x280000,  # Bank 5    (512 KB, packed sequentially)
    0x000000,  # computed dynamically after mip2
    0x000000,  # computed dynamically after mip3
    0x000000,  # computed dynamically after mip4
]

MIP_SPECS = [
    (1024, 1024, 96, 64),  # mip0: stride 1216, 1152 rows -> 1,400,832 B (Banks 1..3)
    ( 512,  512, 80, 64),  # mip1: stride  672,  640 rows ->   430,080 B (Bank 4)
    ( 256,  256, 80, 64),  # mip2: stride  416,  384 rows ->   159,744 B (Bank 5)
    ( 128,  128, 80, 80),  # mip3: stride  288,  288 rows ->    82,944 B (Bank 5)
    (  64,   64, 64, 64),  # mip4: stride  192,  192 rows ->    36,864 B (Bank 5)
    (  32,   32, 48, 48),  # mip5: stride  128,  128 rows ->    16,384 B (Bank 5)
]


def line_screen_y(ly):
    """Exact uniform 2px vertical stretch: 72 lines -> y=80..223 (144 scanlines)."""
    return FLOOR_Y + ly * 2.0 + 0.5


def scanline_params(ly):
    """Perspective match for H32: fwd = 4800 / (sy - 76), step = fwd / 64."""
    dy = max(4.0, line_screen_y(ly) - HORIZON_Y)
    fwd = PROJ_SCALE / dy
    step = fwd / 64.0
    return fwd, step


def _downsample_mode(img, ow, oh):
    ih, iw = len(img), len(img[0])
    if iw == ow and ih == oh:
        return img
    out = [[0] * ow for _ in range(oh)]
    for y in range(oh):
        y0 = (y * ih) // oh
        y1 = max(y0 + 1, ((y + 1) * ih) // oh)
        for x in range(ow):
            x0 = (x * iw) // ow
            x1 = max(x0 + 1, ((x + 1) * iw) // ow)
            cnt = Counter()
            for sy in range(y0, y1):
                srow = img[sy]
                for sx in range(x0, x1):
                    cnt[srow[sx]] += 1
            out[y][x] = cnt.most_common(1)[0][0]
    return out


def _pack_padded(img, pad_x, pad_y):
    h, w = len(img), len(img[0])
    pw = w + 2 * pad_x
    ph = h + 2 * pad_y
    blob = bytearray(pw * ph)
    for py in range(ph):
        src = img[(py - pad_y) % h]
        dst = py * pw
        for px in range(pw):
            idx = src[(px - pad_x) % w] & 0x0F
            blob[dst + px] = (idx << 4) | idx
    row_offsets = [(y + pad_y) * pw + pad_x for y in range(h)]
    return bytes(blob), pw, ph, row_offsets


def _mip0_spans(ly):
    """Return safe span count (2 or 4) for mip0 (1024x1024, stride=1216) so
    max|disp16| stays strictly <= 32,000 across ALL 40 Pass-2 lines (y=144..223)."""
    _, step = scanline_params(ly)
    stride = MIP_SPECS[0][0] + 2 * MIP_SPECS[0][2]
    r2 = 32.5 * step
    if int(math.ceil(r2)) * stride + int(math.ceil(r2)) <= 32000 and r2 <= MIP_SPECS[0][3] - 2:
        return 2
    return 4


def _choose_mip(ly):
    """Two-pass high-sharpness policy:
      - Pass 2 (ly=42..71, screen y=164..223, 30 lines): ALWAYS mip0 (1024x1024)
        using 2 spans near / 4 spans mid-distance so every kart, curb, grid line
        and groove renders at native 1024x1024 sharpness while fitting all 128
        angles (13/bank) strictly inside 8 MB (Banks 0..15, Genesis Plus GX).
      - Pass 1 (ly=0..41, screen y=80..163, 42 lines): sharpest safe mip1..mip5
        across the mid-far horizon."""
    if ly >= 42:
        return 0
    _, step = scanline_params(ly)
    for lvl in range(1, len(MIP_SPECS)):
        w_m, h_m, pad_x, pad_y = MIP_SPECS[lvl]
        if lvl == 1 and step > 1.90:
            continue
        div = float(1 << lvl)
        stride = w_m + 2 * pad_x
        use_halves = (lvl == 5)
        half_samples = 32.5 if use_halves else (M7_W * 0.5 + 1.0)
        r_m = (half_samples * step) / div
        max_disp = int(math.ceil(r_m)) * stride + int(math.ceil(r_m))
        if r_m <= (pad_x - 2) and r_m <= (pad_y - 2) and max_disp <= 32700:
            return lvl
    return 5


def _emit_line_rle(samples):
    """Optimal 68000 Belady 4-register lookahead cache (%d4, %d5, %d1, %d0)."""
    CACHE_REGS = ("%d4", "%d5", "%d1", "%d0")
    n = len(samples)
    next_occ = [n] * n
    last_seen = {}
    for i in range(n - 1, -1, -1):
        d = samples[i][1]
        if d in last_seen:
            next_occ[i] = last_seen[d]
        last_seen[d] = i

    out = []
    disp_to_reg = {}
    reg_to_disp = {}
    reg_next = {}

    for i in range(n):
        dst_reg, disp = samples[i]
        if disp in disp_to_reg:
            r = disp_to_reg[disp]
            out.append(f"\tmove.b\t{r}, ({dst_reg})+")
            reg_next[r] = next_occ[i]
        elif next_occ[i] < n:
            chosen = None
            for r in CACHE_REGS:
                if r not in reg_to_disp:
                    chosen = r
                    break
            if chosen is None:
                chosen = max(CACHE_REGS, key=lambda r: reg_next[r])
                if reg_next[chosen] > next_occ[i]:
                    old_d = reg_to_disp.pop(chosen)
                    disp_to_reg.pop(old_d, None)
                else:
                    out.append(f"\tmove.b\t{disp}(%a0), ({dst_reg})+")
                    continue
            out.append(f"\tmove.b\t{disp}(%a0), {chosen}")
            out.append(f"\tmove.b\t{chosen}, ({dst_reg})+")
            disp_to_reg[disp] = chosen
            reg_to_disp[chosen] = disp
            reg_next[chosen] = next_occ[i]
        else:
            out.append(f"\tmove.b\t{disp}(%a0), ({dst_reg})+")
    return out


SSF_DMA_HINT_ASM = r"""/*
 * m7_ssf_dma.s - H32 transposed VDP DMA (R15 = 0x20, Phase A 4096 B + Phase B 5120 B),
 *                uniform 2px H-Int VSRAM stretcher (72 -> 144 lines, y=80..223),
 *                and SEGA SSF banked kernel trampoline (Slot 6: 0x300000 via 0xA130FD).
 */
    .text
    .align  2

/* void m7_dma_phase_asm(const uint16_t *jobs16) */
    .globl  m7_dma_phase_asm
m7_dma_phase_asm:
    move.l  %a4, -(%sp)
    movea.l 8(%sp), %a0
    lea     0xC00004, %a4
    move.w  #0x8F20, (%a4)          /* R15 = 32-byte column-major auto-inc   */
    move.l  #0x9400977F, (%a4)      /* DMA len_hi=0x00, src_hi=0x7F (WRAM)   */
    .rept 16
    move.l  (%a0)+, (%a4)           /* 0x93XX, 0x95SS                        */
    move.l  (%a0)+, (%a4)           /* 0x96MM, 0x4AAA                        */
    move.w  (%a0)+, -(%sp)          /* Safe Mega Drive DMA RAM-stack trigger */
    move.w  (%sp)+, (%a4)           /* 0x0080 / 0x0081                       */
    .endr
    move.w  #0x8F02, (%a4)          /* restore R15 = 2-byte auto-increment   */
    movea.l (%sp)+, %a4
    rts

/* Uniform 2x H-Int VSRAM stretcher: 72 unique lines -> y=80..223 (144 lines exact!) */
    .globl  m7_hint_asm
m7_hint_asm:
    move.l  %d0, -(%sp)
    move.b  0xC00008, %d0           /* hardware V-counter (0..223 active)    */
    cmpi.b  #79, %d0
    bcc.s   .Lssf_floor
    cmpi.b  #32, %d0
    bcs.s   .Lssf_done
    move.w  #0x8A00, 0xC00004       /* arm R10=0 before horizon line 79      */
    move.l  (%sp)+, %d0
    rte
.Lssf_floor:
    cmpi.b  #223, %d0
    bcc.s   .Lssf_done
    cmpi.b  #222, %d0
    bne.s   .Lssf_no_rst
    move.w  #0x8A26, 0xC00004       /* restore R10=38 to skip sky next frame */
.Lssf_no_rst:
    tst.b   gen_m7_hint_armed
    bne.s   .Lssf_run
    move.b  #1, gen_m7_hint_armed
    move.l  #0x40000010, 0xC00004
    move.w  gen_m7_vs_cur, 0xC00000
    move.l  (%sp)+, %d0
    rte
.Lssf_run:
    /* Every even V-counter (80, 82, .., 222) decrements VSRAM by 1 -> exact 2x! */
    btst    #0, %d0
    bne.s   .Lssf_done
    subq.w  #1, gen_m7_vs_cur
    move.l  #0x40000010, 0xC00004
    move.w  gen_m7_vs_cur, 0xC00000
.Lssf_done:
    move.l  (%sp)+, %d0
    rte

/* void m7_render_frame_asm(uint16_t angle, int16_t cam_x_q4, int16_t cam_y_q4, uint8_t *fb)
 * Switches Slot 6 (0x300000) to the kernel bank holding `angle`, then jumps
 * straight into the precompiled 68000 scanline kernel (which returns via RTS). */
    .globl  m7_render_frame_asm
m7_render_frame_asm:
    movem.l %d2-%d7/%a2-%a6, -(%sp)
    move.w  50(%sp), %d0            /* angle (0..N_ANGLES-1)                 */
    andi.w  #127, %d0
    lea     m7_ssf_angle_bank, %a0
    clr.w   %d1
    move.b  0(%a0, %d0.w), %d1
    move.w  %d1, 0xA130FC           /* Switch SEGA SSF Slot 6 (word write!)  */
    lea     m7_ssf_angle_slot, %a0
    move.b  0(%a0, %d0.w), %d0
    andi.w  #0x00FF, %d0
    lsl.w   #2, %d0
    move.w  54(%sp), %d2            /* cam_x_q4 (0..16383 = 1024 px * 16)    */
    move.w  58(%sp), %d3            /* cam_y_q4 (0..16383 = 1024 px * 16)    */
    movea.l 60(%sp), %a2            /* fb base (9,216 B)                     */
    movea.l #g_mip0_ptrs, %a4
    movea.l #g_mip1_ptrs, %a5
    movea.l #g_mip2_ptrs, %a6
    movea.l #0x300000, %a0
    movea.l 0(%a0, %d0.w), %a0
    jmp     (%a0)
"""


def _emit_add_imm(reg, val):
    """Emit shortest 68000 immediate add (addq/subq save 2 B and 4 cycles)."""
    if val == 0:
        return None
    if 1 <= val <= 8:
        return f"\taddq.w\t#{val}, {reg}"
    if -8 <= val <= -1:
        return f"\tsubq.w\t#{-val}, {reg}"
    return f"\taddi.w\t#{val}, {reg}"


def _emit_angle_asm(a, mip_meta, mip_for_line, line_a1_off, line_job_len):
    ang = a * (2.0 * math.pi / N_ANGLES)
    fx = math.cos(ang)
    fy = math.sin(ang)
    rx = -fy
    ry = fx
    lines = [f"m7_angle_{a}:"]
    insns = 0
    max_abs_disp = 0
    for ly in range(M7_H):
        lvl = mip_for_line[ly]
        m = mip_meta[lvl]
        div = float(1 << lvl)
        w_m, h_m, stride = m["w"], m["h"], m["stride"]
        fwd, step = scanline_params(ly)
        a1_off = line_a1_off[ly]
        a3_off = a1_off + line_job_len[ly]

        n_spans = 1
        if lvl == 0:
            n_spans = _mip0_spans(ly)
        elif lvl == 5:
            r2 = (32.5 * step) / div
            if r2 > (m["pad_x"] - 2) or r2 > (m["pad_y"] - 2) or int(math.ceil(r2)) * stride + int(math.ceil(r2)) > 32700:
                n_spans = 4
            else:
                n_spans = 2

        lines.append("\tlea\t(%a2), %a1" if a1_off == 0 else f"\tlea\t{a1_off}(%a2), %a1")
        lines.append(f"\tlea\t{a3_off}(%a2), %a3")
        span_w = M7_W // n_spans
        for si in range(n_spans):
            x0 = si * span_w
            x1 = x0 + span_w
            xmid = x0 + span_w * 0.5
            ox_c = (xmid - M7_W * 0.5) * step / div
            cx_f = (fwd * fx) / div + ox_c * rx
            cy_f = (fwd * fy) / div + ox_c * ry

            if lvl <= 4:
                # True sub-pixel camera positioning: %d2/%d3 hold Q4 world coords
                # (0..16383), combined with fractional span offset BEFORE shift.
                sh = lvl + 4
                scale = float(1 << sh)
                half = 1 << (sh - 1)
                cx_q = int(round(cx_f * scale)) + half
                cy_q = int(round(cy_f * scale)) + half
                assert abs(cx_q) <= 15000 and abs(cy_q) <= 15000, f"Q4 overflow at ly={ly} lvl={lvl}: {cx_q},{cy_q}"
                lines.append("\tmove.w\t%d2, %d6")
                ins_x = _emit_add_imm("%d6", cx_q)
                if ins_x:
                    lines.append(ins_x)
                lines.append(f"\tasr.w\t#{sh}, %d6")
                lines.append(f"\tandi.w\t#{w_m - 1}, %d6")
                lines.append("\tmove.w\t%d3, %d7")
                ins_y = _emit_add_imm("%d7", cy_q)
                if ins_y:
                    lines.append(ins_y)
                lines.append(f"\tasr.w\t#{sh}, %d7")
                lines.append(f"\tandi.w\t#{h_m - 1}, %d7")
            else:
                cx_off = int(round(cx_f))
                cy_off = int(round(cy_f))
                lines.append("\tmove.w\t%d2, %d6")
                lines.append("\tasr.w\t#4, %d6")
                lines.append(f"\tasr.w\t#{lvl}, %d6")
                ins_x = _emit_add_imm("%d6", cx_off)
                if ins_x:
                    lines.append(ins_x)
                lines.append(f"\tandi.w\t#{w_m - 1}, %d6")
                lines.append("\tmove.w\t%d3, %d7")
                lines.append("\tasr.w\t#4, %d7")
                lines.append(f"\tasr.w\t#{lvl}, %d7")
                ins_y = _emit_add_imm("%d7", cy_off)
                if ins_y:
                    lines.append(ins_y)
                lines.append(f"\tandi.w\t#{h_m - 1}, %d7")
            lines.append("\tlsl.w\t#2, %d7")
            if lvl < 3:
                ptr_reg = ("%a4", "%a5", "%a6")[lvl]
                lines.append(f"\tmovea.l\t0({ptr_reg}, %d7.w), %a0")
            else:
                lines.append(f"\tmovea.l\t#g_mip{lvl}_ptrs, %a0")
                lines.append("\tmovea.l\t0(%a0, %d7.w), %a0")
            lines.append("\tadda.w\t%d6, %a0")

            samples = []
            for xb in range(x0, x1):
                ox = (xb - xmid + 0.5) * step / div
                dx = int(round(ox * rx))
                dy = int(round(ox * ry))
                disp = dy * stride + dx
                if abs(disp) > max_abs_disp:
                    max_abs_disp = abs(disp)
                if abs(dx) > m["pad_x"] or abs(dy) > m["pad_y"] or abs(disp) > 32700:
                    dx = max(-m["pad_x"], min(m["pad_x"], dx))
                    dy = max(-m["pad_y"], min(m["pad_y"], dy))
                    disp = dy * stride + dx
                reg = "%a1" if ((xb >> 1) & 1) == 0 else "%a3"
                samples.append((reg, disp))

            ilines = _emit_line_rle(samples)
            insns += len(ilines)
            lines.extend(ilines)

    lines.append("\tmovem.l\t(%sp)+, %d2-%d7/%a2-%a6")
    lines.append("\trts\n")
    return "\n".join(lines), insns, max_abs_disp


def generate_ssf_bank0_sources(floor_q_1024, project_dir):
    """Prepare 6 padded mipmaps, m7_ssf_dma.s, and mip pointer tables for Bank 0.
    Returns dict saved to gen/ssf_meta.json for the post-link SSF packer."""
    proj = Path(project_dir)
    gen_dir = proj / "gen"
    src_dir = proj / "src"
    gen_dir.mkdir(parents=True, exist_ok=True)
    src_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build 6 padded mipmap blobs and compute resident SSF addresses
    mip_meta = []
    cur_bank5 = 0x280000
    for lvl, (w_m, h_m, pad_x, pad_y) in enumerate(MIP_SPECS):
        img = _downsample_mode(floor_q_1024, w_m, h_m)
        blob, pw, ph, row_offs = _pack_padded(img, pad_x, pad_y)
        (gen_dir / f"ssf_mip{lvl}.bin").write_bytes(blob)
        if lvl == 0:
            base = 0x080000
        elif lvl == 1:
            base = 0x200000
        else:
            base = cur_bank5
            cur_bank5 += len(blob)
        mip_meta.append({
            "w": w_m, "h": h_m, "stride": pw, "ph": ph,
            "pad_x": pad_x, "pad_y": pad_y, "row_offsets": row_offs,
            "size": len(blob), "base": base,
        })
    assert mip_meta[0]["size"] <= 3 * BANK_SIZE, "mip0 exceeds Banks 1..3"
    assert mip_meta[1]["size"] <= BANK_SIZE, "mip1 exceeds Bank 4"
    assert cur_bank5 - 0x280000 <= BANK_SIZE, "mip2..5 exceed Bank 5"

    # 2. Compute exact scanline -> mipmap and transposed DMA offsets
    mip_for_line = [_choose_mip(ly) for ly in range(M7_H)]
    line_a1_off = []
    line_job_len = []
    for ly in range(M7_H):
        if ly < 32:
            phase_base = 0
            job_len = 256  # 4 tile rows * 32 tiles * 2 B = 256 B
            ty_local = ly >> 3
        else:
            phase_base = 4096
            job_len = 320  # 5 tile rows * 32 tiles * 2 B = 320 B
            ty_local = (ly - 32) >> 3
        r = ly & 7
        line_a1_off.append(phase_base + (r * 2) * job_len + ty_local * 64)
        line_job_len.append(job_len)

    # 3. Write m7_dma.s (replaces flat version in SGDK build)
    (src_dir / "m7_dma.s").write_text(SSF_DMA_HINT_ASM, encoding="ascii")
    # Remove flat m7_kernels.s if stale
    stale_k = src_dir / "m7_kernels.s"
    if stale_k.exists():
        stale_k.unlink()

    # 4. Generate static mip0..mip5 pointer tables + exact trig/projection LUTs
    #    (in Bank 0 ROM — 0 WRAM cost!)
    lines = ["/* Auto-generated H32 SEGA SSF Mode 7 fixed ROM pointer tables & LUTs */"]
    for lvl, m in enumerate(mip_meta):
        base = m["base"]
        arr = [base + off for off in m["row_offsets"]]
        lines.append(f"__attribute__((used)) const uint8_t * const g_mip{lvl}_ptrs[{len(arr)}] = {{")
        for i in range(0, len(arr), 8):
            chunk = ", ".join(f"(const uint8_t *)0x{v:06X}u" for v in arr[i:i + 8])
            lines.append(f"    {chunk},")
        lines.append("};")

    # Exact Q8 cos/sin LUT matching _emit_angle_asm (ang = a * 2*pi / N_ANGLES)
    cos_q8 = [int(round(math.cos(a * (2.0 * math.pi / N_ANGLES)) * 256.0)) for a in range(N_ANGLES)]
    sin_q8 = [int(round(math.sin(a * (2.0 * math.pi / N_ANGLES)) * 256.0)) for a in range(N_ANGLES)]
    lines.append(f"__attribute__((used)) const int16_t m7_ssf_cos_q8[{N_ANGLES}] = {{")
    for i in range(0, N_ANGLES, 8):
        lines.append("    " + ", ".join(f"{v:4d}" for v in cos_q8[i:i + 8]) + ",")
    lines.append("};")
    lines.append(f"__attribute__((used)) const int16_t m7_ssf_sin_q8[{N_ANGLES}] = {{")
    for i in range(0, N_ANGLES, 8):
        lines.append("    " + ", ".join(f"{v:4d}" for v in sin_q8[i:i + 8]) + ",")
    lines.append("};")

    # Reciprocal-free projection LUTs for fwd = 0..290 (used for fwd >= 12):
    #   sy = m7_ssf_sy_lut[fwd] = round(76 + 4800 / fwd)
    #   sx = 128 + ((lat * m7_ssf_inv_q15[fwd] + 128) >> 8)
    sy_lut = [0 if f < 12 else int(round(HORIZON_Y + PROJ_SCALE / float(f))) for f in range(291)]
    inv_q8 = [0 if f < 12 else int(round(128.0 * 256.0 / float(f))) for f in range(291)]
    lines.append("__attribute__((used)) const int16_t m7_ssf_sy_lut[291] = {")
    for i in range(0, len(sy_lut), 12):
        lines.append("    " + ", ".join(f"{v:4d}" for v in sy_lut[i:i + 12]) + ",")
    lines.append("};")
    lines.append("__attribute__((used)) const int16_t m7_ssf_inv_q8[291] = {")
    for i in range(0, len(inv_q8), 12):
        lines.append("    " + ", ".join(f"{v:4d}" for v in inv_q8[i:i + 12]) + ",")
    lines.append("};")

    # Note: m7_ssf_angle_bank / m7_ssf_angle_slot are patched right after angle assembly
    # into a fixed 256-byte marker block in Bank 0!
    (src_dir / "m7_ssf_tables.c").write_text(
        "#include <genesis.h>\n" + "\n".join(lines) + "\n", encoding="ascii"
    )

    counts = {k: mip_for_line.count(k) for k in range(6)}
    print(f"[Genesis-SSF] 6 mipmaps ({sum(m['size'] for m in mip_meta):,} B resident in Banks 1..5): "
          f"m0={counts[0]} m1={counts[1]} m2={counts[2]} m3={counts[3]} m4={counts[4]} m5={counts[5]}")
    return {
        "mip_meta": mip_meta,
        "mip_for_line": mip_for_line,
        "line_a1_off": line_a1_off,
        "line_job_len": line_job_len,
    }


def _find_sym(elf_path, nm_exe, name):
    out = subprocess.check_output([str(nm_exe), str(elf_path)], text=True)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] == name:
            return int(parts[0], 16)
    raise RuntimeError(f"Symbol {name} not found in {elf_path}")


def assemble_and_pack_ssf_rom(bank0_bin, bank0_elf, project_dir, ssf_info, sdk_dir, output_rom):
    """Assemble 128 precompiled angles into 512 KB SSF banks (Banks 6..N),
    patch Bank 0 header -> 'SEGA SSF        ' + bank/slot LUTs + checksum,
    and write the final power-of-2 bank-switched ROM."""
    proj = Path(project_dir)
    gen_dir = proj / "gen"
    sdk = Path(sdk_dir)
    as_exe = sdk / "bin" / "as.exe"
    ld_exe = sdk / "bin" / "ld.exe"
    objcopy_exe = sdk / "bin" / "objcopy.exe"
    nm_exe = sdk / "bin" / "nm.exe"
    # Fallback for POSIX tools
    if not as_exe.exists():
        as_exe = sdk / "bin" / "m68k-elf-as"
        ld_exe = sdk / "bin" / "m68k-elf-ld"
        objcopy_exe = sdk / "bin" / "m68k-elf-objcopy"
        nm_exe = sdk / "bin" / "m68k-elf-nm"

    bank0 = bytearray(Path(bank0_bin).read_bytes())
    if len(bank0) > BANK_SIZE:
        raise RuntimeError(f"SEGA SSF Bank 0 overflow: {len(bank0):,} > {BANK_SIZE:,} B")

    # Resolve Bank 0 symbols referenced directly from Slot 6 kernel code
    syms = {}
    for sname in ("g_mip0_ptrs", "g_mip1_ptrs", "g_mip2_ptrs", "g_mip3_ptrs", "g_mip4_ptrs", "g_mip5_ptrs"):
        syms[sname] = _find_sym(bank0_elf, nm_exe, sname)

    def _assemble_bank(bank_idx, angle_list):
        """Assemble a group of angles fixed at 0x300000; return raw bytes."""
        s_path = gen_dir / f"ssf_bank_{bank_idx}.s"
        o_path = gen_dir / f"ssf_bank_{bank_idx}.o"
        e_path = gen_dir / f"ssf_bank_{bank_idx}.elf"
        b_path = gen_dir / f"ssf_bank_{bank_idx}.bin"
        parts = [
            "/* Auto-generated SEGA SSF angle bank (Slot 6 @ 0x300000) */",
            "\t.text",
            "\t.align\t2",
        ]
        for sname, addr in syms.items():
            parts.append(f"\t.equ\t{sname}, 0x{addr:08X}")
        parts.append("\t.globl\t_start\n_start:")
        for a in angle_list:
            parts.append(f"\t.long\tm7_angle_{a}")
        insns_b = 0
        max_d = 0
        for a in angle_list:
            code, ins, md = _emit_angle_asm(
                a, ssf_info["mip_meta"], ssf_info["mip_for_line"],
                ssf_info["line_a1_off"], ssf_info["line_job_len"]
            )
            parts.append(code)
            insns_b += ins
            if md > max_d:
                max_d = md
        s_path.write_text("\n".join(parts) + "\n", encoding="ascii")
        subprocess.check_call([str(as_exe), "-m68000", "--register-prefix-optional", "-o", str(o_path), str(s_path)])
        subprocess.check_call([str(ld_exe), "-Ttext=0x300000", "-nostdlib", "-o", str(e_path), str(o_path)])
        subprocess.check_call([str(objcopy_exe), "-O", "binary", str(e_path), str(b_path)])
        return b_path.read_bytes(), insns_b, max_d

    # First-fit decreasing bin-pack (interleaving large diagonal angles with
    # smaller cardinal angles) into 512 KB banks starting at Bank 6.
    # This packs all 128 Q4 sub-pixel angles strictly inside 10 banks (6..15)!
    angle_sizes = []
    for a in range(N_ANGLES):
        raw1, _, _ = _assemble_bank(99, [a])
        angle_sizes.append((len(raw1), a))
    # Sort descending by size, then place each into the first bank with room (cap 13/bank).
    angle_sizes.sort(key=lambda t: (-t[0], t[1]))
    buckets = [[] for _ in range(10)]
    bucket_est = [0] * 10
    max_slots_per_bank = 13
    # Balanced largest-first packing (always pick the least-filled bank < 13 angles)
    # so every bank stays ~522 KB with generous headroom inside 524,288 B!
    for sz, a in angle_sizes:
        # Subtract 4 B? Each angle probe already included 1x .long pointer (4 B)
        cands = [i for i in range(10) if len(buckets[i]) < max_slots_per_bank and bucket_est[i] + sz <= BANK_SIZE]
        if cands:
            bi = min(cands, key=lambda i: bucket_est[i])
        else:
            bi = min((i for i in range(10) if len(buckets[i]) < max_slots_per_bank),
                     key=lambda i: bucket_est[i])
        buckets[bi].append(a)
        bucket_est[bi] += sz

    angle_bank = [0] * N_ANGLES
    angle_slot = [0] * N_ANGLES
    banks_bytes = []
    total_insns = 0
    max_disp = 0
    for bi, batch in enumerate(buckets):
        if not batch:
            continue
        batch.sort()
        cur_bank = 6 + bi
        raw, ins, md = _assemble_bank(cur_bank, batch)
        if len(raw) > BANK_SIZE:
            raise RuntimeError(f"SEGA SSF Bank {cur_bank} overflow: {len(raw):,} > {BANK_SIZE:,} B")
        for slot_i, a in enumerate(batch):
            angle_bank[a] = cur_bank
            angle_slot[a] = slot_i
        banks_bytes.append(raw)
        total_insns += ins
        if md > max_disp:
            max_disp = md
        print(f"[Genesis-SSF] Bank {cur_bank:2d}: {len(batch):2d} ang ({batch[0]:3d}..{batch[-1]:3d}), "
              f"{len(raw):,} / {BANK_SIZE:,} B")
    # Clean temporary size-probe files
    for ext in (".s", ".o", ".elf", ".bin"):
        tp = gen_dir / f"ssf_bank_99{ext}"
        if tp.exists():
            tp.unlink()

    # Patch m7_ssf_angle_bank[128] and m7_ssf_angle_slot[128] in Bank 0!
    b_off = _find_sym(bank0_elf, nm_exe, "m7_ssf_angle_bank")
    s_off = _find_sym(bank0_elf, nm_exe, "m7_ssf_angle_slot")
    bank0[b_off:b_off + N_ANGLES] = bytes(angle_bank)
    bank0[s_off:s_off + N_ANGLES] = bytes(angle_slot)

    # Assemble full ROM image (power-of-2 size: strictly <= 8 MB / 16 banks
    # so 0xA130FC never wraps >= 16 back to Bank 0 in Genesis Plus GX / SSF).
    total_banks_needed = 6 + len(banks_bytes)
    if total_banks_needed > 16:
        raise RuntimeError(
            f"SEGA SSF ROM needs {total_banks_needed} banks (> 16 / 8 MB limit for Genesis Plus GX)"
        )
    total_banks = 16
    rom = bytearray(b"\xFF" * (total_banks * BANK_SIZE))

    # Bank 0
    rom[0:len(bank0)] = bank0
    # Banks 1..3: mip0
    m0 = (gen_dir / "ssf_mip0.bin").read_bytes()
    rom[0x080000:0x080000 + len(m0)] = m0
    # Bank 4: mip1
    m1 = (gen_dir / "ssf_mip1.bin").read_bytes()
    rom[0x200000:0x200000 + len(m1)] = m1
    # Bank 5: mip2..mip5
    off5 = 0x280000
    for lvl in range(2, 6):
        ml = (gen_dir / f"ssf_mip{lvl}.bin").read_bytes()
        rom[off5:off5 + len(ml)] = ml
        off5 += len(ml)
    # Banks 6..N: angle kernel banks
    for i, raw in enumerate(banks_bytes):
        base = (6 + i) * BANK_SIZE
        rom[base:base + len(raw)] = raw

    # Patch Sega Genesis header -> SEGA SSF + full ROM range + checksum
    rom[0x100:0x110] = b"SEGA SSF        "
    struct.pack_into(">II", rom, 0x1A0, 0x00000000, len(rom) - 1)
    # Standard Mega Drive 16-bit word sum over 0x200..EOF stored at 0x18E
    csum = 0
    for i in range(0x200, len(rom), 2):
        csum = (csum + ((rom[i] << 8) | rom[i + 1])) & 0xFFFF
    struct.pack_into(">H", rom, 0x18E, csum)

    out = Path(output_rom)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(rom)
    print(f"[Genesis-SSF] Packed {out.name}: {len(rom):,} B ({total_banks} x 512 KB banks, "
          f"used={total_banks_needed}/{total_banks}, {N_ANGLES} angles, insns={total_insns:,}, "
          f"max|disp|={max_disp}, checksum=0x{csum:04X})")
    return len(rom)
