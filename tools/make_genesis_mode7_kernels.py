# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate precompiled 68000 Mode 7 scanline kernels, 4-level toroidally
padded mipmaps (512x512..64x64), and transposed VDP DMA / H-Int VSRAM
assembly for Macondo's Sega Genesis port.

All dimensions are power-of-2 so wrapping compiles to a single 4-cycle
`andi.w #MASK` instruction with zero branches, zero per-pixel math, and zero
CPU Chunky-to-Planar conversion (VDP R15 = 0x20 split 2-phase DMA).
"""
import math
from collections import Counter
from pathlib import Path

N_ANGLES = 64
M7_W = 160
M7_H = 64

# Exact perspective match with examples/hard/maco_kart/gameplay/02_camera.maco:
#   HORIZON_Y = 84, floor_y = 88..223 (136 scanlines)
#   56 lines x 2px (y=88..199) + 8 lines x 3px (y=200..223) = 136 scanlines
#   sy = 84 + 4200 / depth  =>  depth = 4200 / (sy - 84)
#   sx = 160 + (side * 160) / depth  =>  step = depth / 80 = 52.5 / (sy - 84)
HORIZON_Y = 84.0
FLOOR_Y = 88.0

# Padded mipmap geometry: (w, h, pad_x, pad_y)
MIP_SPECS = [
    (512, 512, 64, 40),   # mip0: stride 640,  592 rows -> 378,880 B
    (256, 256, 80, 64),   # mip1: stride 416,  384 rows -> 159,744 B
    (128, 128, 88, 88),   # mip2: stride 304,  304 rows ->  92,416 B
    ( 64,  64, 72, 72),   # mip3: stride 208,  208 rows ->  43,264 B (2 halves for disp16!)
]


def line_screen_y(ly):
    """Exact screen Y for source row ly in 0..63 (56x2px + 8x3px = y 88..223)."""
    if ly < 56:
        return FLOOR_Y + ly * 2.0 + 0.5
    return FLOOR_Y + 112.0 + (ly - 56) * 3.0 + 1.0


def scanline_params(ly):
    """Return (fwd_texels, step_texels_per_sample) matching Macondo's projection."""
    dy = max(4.0, line_screen_y(ly) - HORIZON_Y)
    fwd = 4200.0 / dy
    step = fwd / 80.0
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
            blob[dst + px] = (idx << 4) | idx  # pre-doubled 0xCC chunky byte
    row_offsets = [(y + pad_y) * pw + pad_x for y in range(h)]
    return bytes(blob), pw, ph, row_offsets


def _choose_mip(ly):
    """Pick sharpest safe mipmap level (0..3) balancing crisp road detail and
    minimal scanline-split overhead on 68000 (keeps mip0 on the sharpest near
    band so %d4 RLE stays unbroken across mid/far lines!)."""
    _, step = scanline_params(ly)
    for lvl, (w_m, h_m, pad_x, pad_y) in enumerate(MIP_SPECS):
        # Use mip0 only on the closest road (step <= 0.48, ~12 crisp lines!)
        if lvl == 0 and step > 0.48:
            continue
        div = float(1 << lvl)
        stride = w_m + 2 * pad_x
        use_halves = (lvl == 0 or lvl == 3)
        half_samples = 40.5 if use_halves else (M7_W * 0.5 + 1.0)
        r_m = (half_samples * step) / div
        max_disp = int(math.ceil(r_m)) * stride + int(math.ceil(r_m))
        if r_m <= (pad_x - 2) and r_m <= (pad_y - 2) and max_disp <= 32700:
            return lvl
    return 3


def _emit_line_rle(samples):
    """Emit optimal 68000 instructions using Belady's 4-register lookahead
    cache (%d4, %d5, %d1, %d0) across each span. Strictly lossless, zero
    address-error risk (byte reads only), strictly faster and smaller ROM."""
    CACHE_REGS = ("%d4", "%d5", "%d1", "%d0")
    n = len(samples)
    # Precompute next occurrence index of each disp for optimal eviction
    next_occ = [n] * n
    last_seen = {}
    for i in range(n - 1, -1, -1):
        d = samples[i][1]
        if d in last_seen:
            next_occ[i] = last_seen[d]
        last_seen[d] = i

    out = []
    disp_to_reg = {}  # disp -> reg
    reg_to_disp = {}  # reg -> disp
    reg_next = {}     # reg -> next use index

    for i in range(n):
        dst_reg, disp = samples[i]
        if disp in disp_to_reg:
            r = disp_to_reg[disp]
            out.append(f"\tmove.b\t{r}, ({dst_reg})+")
            reg_next[r] = next_occ[i]
        elif next_occ[i] < n:
            # Worth caching: appears again later in this span!
            chosen = None
            for r in CACHE_REGS:
                if r not in reg_to_disp:
                    chosen = r
                    break
            if chosen is None:
                # Evict the cached register whose next use is farthest away
                chosen = max(CACHE_REGS, key=lambda r: reg_next[r])
                if reg_next[chosen] > next_occ[i]:
                    old_d = reg_to_disp.pop(chosen)
                    disp_to_reg.pop(old_d, None)
                else:
                    # Existing cached values are all needed sooner than disp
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


DMA_HINT_ASM = r"""/*
 * m7_dma.s - Transposed VDP DMA (R15 = 0x20) + raw zero-overhead 68000 H-Int
 *            VSRAM stretcher (64 lines -> 136).
 *
 * Generated by tools/make_genesis_mode7_kernels.py for Macondo Genesis Mode 7.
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
    move.l  (%a0)+, (%a4)           /* 0x93A0, 0x95SS                        */
    move.l  (%a0)+, (%a4)           /* 0x96MM, 0x4AAA                        */
    move.w  (%a0)+, -(%sp)          /* Safe Mega Drive DMA RAM-stack trigger */
    move.w  (%sp)+, (%a4)           /* 0x0080 / 0x0081                       */
    .endr
    move.w  #0x8F02, (%a4)          /* restore R15 = 2-byte auto-increment   */
    movea.l (%sp)+, %a4
    rts

/* Raw 68000 H-Int: 56x2px (y=88..199) + 8x3px (y=200..223) = 64 unique lines
 * covering all 136 floor scanlines without gaps or blocky 4x/5x bands! */
    .globl  m7_hint_asm
m7_hint_asm:
    move.l  %d0, -(%sp)
    move.b  0xC00008, %d0           /* hardware V-counter (0..223 active)    */
    cmpi.b  #87, %d0
    bcc.s   .Lm7_floor
    cmpi.b  #35, %d0
    bcs     .Lm7_done
    move.w  #0x8A00, 0xC00004       /* arm R10=0 before horizon line 87      */
    move.l  (%sp)+, %d0
    rte
.Lm7_floor:
    cmpi.b  #223, %d0
    bcc     .Lm7_done
    cmpi.b  #222, %d0
    bne.s   .Lm7_no_rst
    move.w  #0x8A2A, 0xC00004       /* restore R10=42 to skip sky next frame */
.Lm7_no_rst:
    tst.b   gen_m7_hint_armed
    bne.s   .Lm7_run
    move.b  #1, gen_m7_hint_armed
    move.l  #0x40000010, 0xC00004
    move.w  gen_m7_vs_cur, 0xC00000
    move.l  (%sp)+, %d0
    rte
.Lm7_run:
    cmpi.b  #194, %d0
    bcc.s   .Lm7_3x
    /* 2x bands (y=88..193): decrement VSRAM on even V-counter (88,90..192)  */
    btst    #0, %d0
    bne.s   .Lm7_done
    subq.w  #1, gen_m7_vs_cur
    move.l  #0x40000010, 0xC00004
    move.w  gen_m7_vs_cur, 0xC00000
    move.l  (%sp)+, %d0
    rte
.Lm7_3x:
    /* 3x bands (y=200..223): repeat each row 2 extra times (sub = 0,1,2)    */
    move.b  gen_m7_sub, %d0
    addq.b  #1, %d0
    cmpi.b  #3, %d0
    bcs.s   .Lm7_3x_rep
    clr.b   gen_m7_sub
    move.l  (%sp)+, %d0
    rte
.Lm7_3x_rep:
    move.b  %d0, gen_m7_sub
    subq.w  #1, gen_m7_vs_cur
    move.l  #0x40000010, 0xC00004
    move.w  gen_m7_vs_cur, 0xC00000
.Lm7_done:
    move.l  (%sp)+, %d0
    rte
"""


def generate_compiled_mode7(floor_q_512, project_dir, n_angles=N_ANGLES):
    """Write project/gen/m7_mip0..3.bin, project/src/m7_dma.s, and
    project/src/m7_kernels.s. Returns dict of mip row_offsets for maco_assets.h."""
    proj = Path(project_dir)
    gen_dir = proj / "gen"
    src_dir = proj / "src"
    gen_dir.mkdir(parents=True, exist_ok=True)
    src_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build & save 4 padded mipmap blobs
    mip_meta = []
    for lvl, (w_m, h_m, pad_x, pad_y) in enumerate(MIP_SPECS):
        img = _downsample_mode(floor_q_512, w_m, h_m)
        blob, pw, ph, row_offs = _pack_padded(img, pad_x, pad_y)
        (gen_dir / f"m7_mip{lvl}.bin").write_bytes(blob)
        mip_meta.append({
            "w": w_m, "h": h_m, "stride": pw, "ph": ph,
            "pad_x": pad_x, "pad_y": pad_y, "row_offsets": row_offs,
            "size": len(blob),
        })

    # 2. Assign sharpest safe mipmap per scanline
    mip_for_line = [_choose_mip(ly) for ly in range(M7_H)]
    line_a1_off = []
    for ly in range(M7_H):
        phase = ly >> 5
        ty_local = (ly >> 3) & 3
        r = ly & 7
        line_a1_off.append(phase * 5120 + (r * 2) * 320 + ty_local * 80)

    # 3. Write m7_dma.s
    (src_dir / "m7_dma.s").write_text(DMA_HINT_ASM, encoding="ascii")

    # 4. Write m7_kernels.s (64 compiled angles, zero-branch pow2 wrap!)
    # Use relative path from project root (where gcc runs under SGDK makefile.gen)
    asm_path = src_dir / "m7_kernels.s"
    max_abs_disp = 0
    total_insns = 0
    with asm_path.open("w", encoding="ascii") as out:
        out.write("/* Auto-generated Macondo Genesis compiled 68k Mode 7 kernels */\n")
        out.write("\t.text\n\t.align\t2\n\n")
        out.write("\t.globl\tm7_angle_table\nm7_angle_table:\n")
        for a in range(N_ANGLES):
            idx = (a * n_angles) // N_ANGLES
            out.write(f"\t.long\tm7_angle_{idx}\n")
        out.write("\n\t.section\t.rodata\n\t.align\t2\n")
        for lvl in range(4):
            out.write(f"\t.globl\tmip{lvl}_data\nmip{lvl}_data:\n")
            out.write(f'\t.incbin\t"gen/m7_mip{lvl}.bin"\n')
        out.write("\t.text\n\t.align\t2\n\n")

        out.write("\t.globl\tm7_render_frame_asm\nm7_render_frame_asm:\n")
        out.write("\tmovem.l\t%d2-%d7/%a2-%a6, -(%sp)\n")
        out.write("\tmove.w\t50(%sp), %d0\n")       # angle (0..63)
        out.write("\tandi.w\t#63, %d0\n")
        out.write("\tlsl.w\t#2, %d0\n")
        out.write("\tmove.w\t54(%sp), %d2\n")       # cam_x (0..511)
        out.write("\tmove.w\t58(%sp), %d3\n")       # cam_y (0..511)
        out.write("\tmovea.l\t60(%sp), %a2\n")      # fb base (10,240 B)
        out.write("\tmovea.l\t#g_mip0_ptrs, %a4\n")
        out.write("\tmovea.l\t#g_mip1_ptrs, %a5\n")
        out.write("\tmovea.l\t#g_mip2_ptrs, %a6\n")
        out.write("\tlea\tm7_angle_table, %a0\n")
        out.write("\tmovea.l\t0(%a0, %d0.w), %a0\n")
        out.write("\tjmp\t(%a0)\n\n")

        for a in range(n_angles):
            ang = a * (2.0 * math.pi / n_angles)
            fx = math.cos(ang)
            fy = math.sin(ang)
            rx = -fy
            ry = fx
            out.write(f"m7_angle_{a}:\n")
            for ly in range(M7_H):
                lvl = mip_for_line[ly]
                m = mip_meta[lvl]
                div = float(1 << lvl)
                w_m, h_m, stride = m["w"], m["h"], m["stride"]
                fwd, step = scanline_params(ly)
                a1_off = line_a1_off[ly]
                a3_off = a1_off + 320

                # Determine safe span count so |disp16| <= 32700 & inside pads
                n_spans = 1
                if lvl == 0:
                    n_spans = 2
                elif lvl == 3:
                    # Extreme horizon line: use 4 quarters if 2 halves exceed pad/disp16
                    r2 = (40.5 * step) / div
                    if r2 > (m["pad_x"] - 2) or r2 > (m["pad_y"] - 2) or int(math.ceil(r2)) * stride + int(math.ceil(r2)) > 32700:
                        n_spans = 4
                    else:
                        n_spans = 2

                out.write(f"\tlea\t{a1_off}(%a2), %a1\n")
                out.write(f"\tlea\t{a3_off}(%a2), %a3\n")
                span_w = M7_W // n_spans
                for si in range(n_spans):
                    x0 = si * span_w
                    x1 = x0 + span_w
                    xmid = x0 + span_w * 0.5
                    ox_c = (xmid - M7_W * 0.5) * step / div
                    cx_off = int(round((fwd * fx) / div + ox_c * rx))
                    cy_off = int(round((fwd * fy) / div + ox_c * ry))

                    # Zero-branch power-of-2 wrap (4 cycles each!)
                    out.write(f"\tmove.w\t%d2, %d6\n")
                    if lvl > 0:
                        out.write(f"\tasr.w\t#{lvl}, %d6\n")
                    if cx_off != 0:
                        out.write(f"\taddi.w\t#{cx_off}, %d6\n")
                    out.write(f"\tandi.w\t#{w_m - 1}, %d6\n")
                    out.write(f"\tmove.w\t%d3, %d7\n")
                    if lvl > 0:
                        out.write(f"\tasr.w\t#{lvl}, %d7\n")
                    if cy_off != 0:
                        out.write(f"\taddi.w\t#{cy_off}, %d7\n")
                    out.write(f"\tandi.w\t#{h_m - 1}, %d7\n")
                    out.write(f"\tlsl.w\t#2, %d7\n")
                    if lvl < 3:
                        ptr_reg = ("%a4", "%a5", "%a6")[lvl]
                        out.write(f"\tmovea.l\t0({ptr_reg}, %d7.w), %a0\n")
                    else:
                        out.write(f"\tmovea.l\t#g_mip3_ptrs, %a0\n")
                        out.write(f"\tmovea.l\t0(%a0, %d7.w), %a0\n")
                    out.write(f"\tadda.w\t%d6, %a0\n")

                    samples = []
                    for xb in range(x0, x1):
                        ox = (xb - xmid + 0.5) * step / div
                        dx = int(round(ox * rx))
                        dy = int(round(ox * ry))
                        disp = dy * stride + dx
                        if abs(disp) > max_abs_disp:
                            max_abs_disp = abs(disp)
                        if abs(dx) > m["pad_x"] or abs(dy) > m["pad_y"] or abs(disp) > 32700:
                            # Clamp safely only on extreme horizon row (ly=0..1)
                            dx = max(-m["pad_x"], min(m["pad_x"], dx))
                            dy = max(-m["pad_y"], min(m["pad_y"], dy))
                            disp = dy * stride + dx
                        reg = "%a1" if ((xb >> 1) & 1) == 0 else "%a3"
                        samples.append((reg, disp))

                    ilines = _emit_line_rle(samples)
                    total_insns += len(ilines)
                    for l in ilines:
                        out.write(l + "\n")

            out.write("\tmovem.l\t(%sp)+, %d2-%d7/%a2-%a6\n")
            out.write("\trts\n\n")

    total_tex = sum(m["size"] for m in mip_meta)
    mip_counts = {k: mip_for_line.count(k) for k in range(4)}
    print(f"[Genesis-Mode7] 4 mipmaps ({total_tex:,} B): mip0={mip_counts[0]} mip1={mip_counts[1]} "
          f"mip2={mip_counts[2]} mip3={mip_counts[3]} lines | insns={total_insns:,} | max|disp|={max_abs_disp}")
    return mip_meta
