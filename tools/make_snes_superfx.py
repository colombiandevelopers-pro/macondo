#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Pure-Python SuperFX 2 (GSU-2) RISC assembler for Macondo's SNES port.

Assembles compact GSU-2 machine code routines (executed from the GSU's 512-byte
instruction cache at 21.47 MHz) and emits ``game_snes_sfx.h``.

Entry points (byte offsets inside ``macondo_snes_gsu_code``, 16-byte aligned):
  - ``MACO_GSU_ENTRY_CLEAR``   : clear words starting at $70:R3
  - ``MACO_GSU_ENTRY_VLINE``   : draw a vertical column using hardware PLOT
  - ``MACO_GSU_ENTRY_RECT``    : draw a filled rectangle using hardware PLOT
  - ``MACO_GSU_ENTRY_RAYCAST`` : full 32-column 2.5D DDA/march raycaster that
                                 writes a 32x24 SNES BG1 tilemap ($70:0400) and
                                 zbuf[32] ($70:0A00) directly in GSU RAM.
"""
import argparse
from pathlib import Path

# Shared GSU RAM layout ($70:xxxx)
GSU_MAP_ADDR      = 0x0200  # 256 B: map_grid[16*16] (u8: 0=open, 1..6=wall)
GSU_PX_ADDR       = 0x0300  # u16: player X in 8.8 tile coords (256 = 1 tile)
GSU_PY_ADDR       = 0x0302  # u16: player Y in 8.8 tile coords
GSU_ANG_ADDR      = 0x0304  # u16: player angle (0..255 = 0..360 deg)
GSU_COL_ADDR      = 0x0306  # u16: scratch current column
GSU_DX_ADDR       = 0x0308  # s16: scratch ray dx
GSU_DY_ADDR       = 0x030A  # s16: scratch ray dy
GSU_RX_ADDR       = 0x030C  # u16: scratch ray x
GSU_RY_ADDR       = 0x030E  # u16: scratch ray y
GSU_TILEMAP_ADDR  = 0x0400  # 1536 B: 32x24 BG1 tilemap (u16 words, row-major)
GSU_ZBUF_ADDR     = 0x0A00  # 64 B: zbuf[32] (u16 perp dist, ~100/tile)
GSU_SIN_ADDR      = 0x0B00  # 256 B: sin256[256] (s8, -32..+32 => 1/8 tile/step)
GSU_RAY_OFF_ADDR  = 0x0C00  # 32 B: ray angle offsets (s8, -24..+23)
GSU_RAY_COS_ADDR  = 0x0C20  # 32 B: fisheye cos factors (u8, 0..255)
GSU_HALFPX_ADDR   = 0x0D00  # 128 B: half_px[128] (u8, 2..96)
GSU_WALLATTR_ADDR = 0x0D80  # 16 B: wall_attr[8] (u16 palette|base tile)


class Gsu2Asm:
    """Exact encoder for the Nintendo SuperFX 2 (GSU-2) ISA."""

    def __init__(self):
        self.buf = bytearray()
        self.labels = {}
        self.fixups = []

    def pc(self):
        return len(self.buf)

    def align16(self):
        while len(self.buf) & 15:
            self.nop()

    def label(self, name):
        self.labels[name] = len(self.buf)

    def emit(self, *b):
        for v in b:
            self.buf.append(v & 0xFF)

    # Core control & prefix opcodes
    def stop(self):   self.emit(0x00)
    def nop(self):    self.emit(0x01)
    def cache(self):  self.emit(0x02)
    def lsr(self):    self.emit(0x03)
    def rol(self):    self.emit(0x04)
    def to(self, r):    self.emit(0x10 | (r & 0x0F))
    def with_(self, r): self.emit(0x20 | (r & 0x0F))
    def from_(self, r): self.emit(0xB0 | (r & 0x0F))
    def alt1(self):   self.emit(0x3D)
    def alt2(self):   self.emit(0x3E)
    def alt3(self):   self.emit(0x3F)
    def loop(self):   self.emit(0x3C)

    # Immediate & ALU
    def ibt(self, r, imm8):
        self.emit(0xA0 | (r & 0x0F), imm8 & 0xFF)

    def iwt(self, r, imm16):
        self.emit(0xF0 | (r & 0x0F), imm16 & 0xFF, (imm16 >> 8) & 0xFF)

    def lm(self, r, addr):
        self.alt1()
        self.emit(0xF0 | (r & 0x0F), addr & 0xFF, (addr >> 8) & 0xFF)

    def sm(self, addr, r):
        self.alt2()
        self.emit(0xF0 | (r & 0x0F), addr & 0xFF, (addr >> 8) & 0xFF)

    def inc(self, r):  self.emit(0xD0 | (r & 0x0F))
    def dec(self, r):  self.emit(0xE0 | (r & 0x0F))
    def add(self, r):  self.emit(0x50 | (r & 0x0F))
    def addi(self, n): self.alt2(); self.emit(0x50 | (n & 0x0F))
    def sub(self, r):  self.emit(0x60 | (r & 0x0F))
    def subi(self, n): self.alt2(); self.emit(0x60 | (n & 0x0F))
    def cmp(self, r):  self.alt3(); self.emit(0x60 | (r & 0x0F))
    def and_(self, r): self.emit(0x70 | (r & 0x0F))
    def andi(self, n): self.alt2(); self.emit(0x70 | (n & 0x0F))
    def or_(self, r):  self.emit(0xC0 | (r & 0x0F))
    def xor_(self, r): self.alt1(); self.emit(0xC0 | (r & 0x0F))
    def mult(self, r): self.emit(0x80 | (r & 0x0F))
    def umult(self, r): self.alt1(); self.emit(0x80 | (r & 0x0F))
    def sex(self):   self.emit(0x95)
    def div2(self):  self.emit(0x96)
    def asr(self):   self.emit(0x97)
    def lob(self):   self.emit(0x9E)
    def hib(self):   self.emit(0xC0)
    def swap(self):  self.emit(0x4D)
    def not_(self):  self.emit(0x4F)

    def move(self, dst, src):
        # Official SuperFX 2 MOVE Rd, Rs == WITH Rs; TO Rd (B=1 triggers move)
        self.with_(src)
        self.to(dst)

    # Memory & pixel plot (r must be 0..11)
    def stw(self, r): assert 0 <= r <= 11; self.emit(0x30 | r)
    def stb(self, r): assert 0 <= r <= 11; self.alt1(); self.emit(0x30 | r)
    def ldw(self, r): assert 0 <= r <= 11; self.emit(0x40 | r)
    def ldb(self, r): assert 0 <= r <= 11; self.alt1(); self.emit(0x40 | r)
    def color(self):  self.emit(0x4E)
    def plot(self):   self.emit(0x4C)

    # Branches (signed 8-bit relative to byte AFTER the 2-byte instruction)
    def _br(self, op, target):
        self.emit(op, 0x00)
        self.fixups.append((len(self.buf) - 1, target))

    def bra(self, target): self._br(0x05, target)
    def bge(self, target): self._br(0x06, target)
    def blt(self, target): self._br(0x07, target)
    def bne(self, target): self._br(0x08, target)
    def beq(self, target): self._br(0x09, target)
    def bcc(self, target): self._br(0x0C, target)
    def bcs(self, target): self._br(0x0D, target)

    def finalize(self):
        for pos, target in self.fixups:
            rel = self.labels[target] - (pos + 1)
            if rel < -128 or rel > 127:
                raise ValueError(f"GSU branch out of range ({rel}) to {target}")
            self.buf[pos] = rel & 0xFF
        return bytes(self.buf)


def build_gsu_driver():
    a = Gsu2Asm()

    # ------------------------------------------------------------------
    # Entry 0: CLEAR
    #   In: R0 = fill word, R3 = dest addr ($70:xxxx), R12 = word count >= 1
    # ------------------------------------------------------------------
    a.label("clear")
    a.cache()
    a.move(13, 15)
    a.label("clear_loop")
    a.with_(0)
    a.stw(3)
    a.inc(3)
    a.inc(3)
    a.loop()
    a.nop()
    a.stop()
    a.nop()

    # ------------------------------------------------------------------
    # Entry 1: VLINE
    #   In: R0 = color, R1 = x, R2 = y, R12 = height >= 1
    # ------------------------------------------------------------------
    a.align16()
    a.label("vline")
    a.cache()
    a.color()
    a.move(13, 15)
    a.label("vline_loop")
    a.plot()
    a.dec(1)
    a.inc(2)
    a.loop()
    a.nop()
    a.stop()
    a.nop()

    # ------------------------------------------------------------------
    # Entry 2: FILL_RECT
    #   In: R0 = color, R1 = x0, R2 = y0, R3 = w, R4 = h
    # ------------------------------------------------------------------
    a.align16()
    a.label("rect")
    a.cache()
    a.color()
    a.move(5, 1)
    a.label("rect_row")
    a.move(1, 5)
    a.move(12, 3)
    a.move(13, 15)
    a.label("rect_col")
    a.plot()
    a.loop()
    a.nop()
    a.inc(2)
    a.dec(4)
    a.bne("rect_row")
    a.nop()
    a.stop()
    a.nop()

    # ------------------------------------------------------------------
    # Entry 3: RAYCAST (21.47 MHz full 32-column raycaster -> BG1 32x24 map)
    #   Reads:  map_grid ($0200), px ($0300), py ($0302), ang256 ($0304),
    #           sin256 ($0B00), ray_off ($0C00), ray_cos ($0C20),
    #           half_px ($0D00), wall_attr ($0D80)
    #   Writes: tilemap ($0400, 32x24 u16), zbuf ($0A00, 32 u16)
    #   Must stay < 512 bytes from "raycast" label to fit GSU instruction cache!
    # ------------------------------------------------------------------
    a.align16()
    a.label("raycast")
    a.cache()
    a.ibt(1, 0)                  # R1 = col (0..31)
    a.sm(GSU_COL_ADDR, 1)

    a.label("rc_col")
    # Compute ray angle a256 = (p_ang + ray_off[col]) & 0xFF
    a.iwt(2, GSU_RAY_OFF_ADDR)
    a.with_(2)
    a.add(1)                     # R2 = &ray_off[col]
    a.to(3)
    a.ldb(2)                     # R3 = (u8)ray_off[col]
    a.with_(3)
    a.sex()                      # R3 = (s16)ray_off[col]
    a.lm(4, GSU_ANG_ADDR)        # R4 = p_ang (0..255)
    a.with_(4)
    a.add(3)                     # R4 = ray_ang
    a.with_(4)
    a.lob()                      # R4 &= 0xFF

    # dy = (s8)sin256[ray_ang]; dx = (s8)sin256[(ray_ang + 64) & 0xFF]
    a.iwt(2, GSU_SIN_ADDR)
    a.with_(2)
    a.add(4)
    a.to(5)
    a.ldb(2)                     # R5 = dy (unsigned byte)
    a.with_(5)
    a.sex()                      # R5 = dy (signed -32..32)
    a.sm(GSU_DY_ADDR, 5)

    a.iwt(6, 64)
    a.with_(4)
    a.add(6)
    a.with_(4)
    a.lob()                      # R4 = (ray_ang + 64) & 0xFF
    a.iwt(2, GSU_SIN_ADDR)
    a.with_(2)
    a.add(4)
    a.to(6)
    a.ldb(2)                     # R6 = dx (unsigned byte)
    a.with_(6)
    a.sex()                      # R6 = dx (signed -32..32)
    a.sm(GSU_DX_ADDR, 6)

    # Start ray at (px, py)
    a.lm(7, GSU_PX_ADDR)         # R7 = rx
    a.lm(8, GSU_PY_ADDR)         # R8 = ry
    a.ibt(9, 0)                  # R9 = step count
    a.ibt(10, 0)                 # R10 = wall_type (0 = miss)
    a.ibt(12, 64)                # R12 = max steps (64 * 1/8 = 8 tiles)
    a.iwt(11, GSU_MAP_ADDR)      # R11 = map base

    a.label("rc_march")
    a.with_(7)
    a.add(6)                     # rx += dx
    a.with_(8)
    a.add(5)                     # ry += dy
    a.inc(9)                     # step++

    # idx = ((ry >> 8) & 15) * 16 + ((rx >> 8) & 15)
    a.from_(8)
    a.to(2)
    a.hib()                      # R2 = ry >> 8
    a.with_(2)
    a.andi(15)
    a.with_(2)
    a.add(2)                     # *2
    a.with_(2)
    a.add(2)                     # *4
    a.with_(2)
    a.add(2)                     # *8
    a.with_(2)
    a.add(2)                     # *16
    a.from_(7)
    a.to(3)
    a.hib()                      # R3 = rx >> 8
    a.with_(3)
    a.andi(15)
    a.with_(2)
    a.add(3)                     # R2 = idx
    a.with_(2)
    a.add(11)                    # R2 = &map_grid[idx]
    a.to(10)
    a.ldb(2)                     # R10 = map_grid[idx]
    a.with_(10)
    a.andi(15)                   # set Z flag from R10
    a.bne("rc_hit")
    a.nop()
    a.dec(12)
    a.bne("rc_march")
    a.nop()
    a.ibt(10, 1)                 # fallback wall if max steps reached

    a.label("rc_hit")
    # Save hit (rx, ry) and do 1 binary refinement step (1/16 tile precision!)
    a.sm(GSU_RX_ADDR, 7)
    a.sm(GSU_RY_ADDR, 8)
    # step_fine = step << 1
    a.with_(9)
    a.add(9)                     # R9 = step * 2
    # Half-step backtrack: rx2 = rx - (dx>>1), ry2 = ry - (dy>>1)
    a.from_(6)
    a.to(3)
    a.asr()
    a.with_(7)
    a.sub(3)
    a.from_(5)
    a.to(3)
    a.asr()
    a.with_(8)
    a.sub(3)
    # Check cell at half-step
    a.from_(8)
    a.to(2)
    a.hib()
    a.with_(2)
    a.andi(15)
    a.with_(2)
    a.add(2)
    a.with_(2)
    a.add(2)
    a.with_(2)
    a.add(2)
    a.with_(2)
    a.add(2)
    a.from_(7)
    a.to(3)
    a.hib()
    a.with_(3)
    a.andi(15)
    a.with_(2)
    a.add(3)
    a.with_(2)
    a.add(11)
    a.ldb(2)                     # R0 = cell at half-step
    a.andi(15)                   # set Z flag from R0
    a.beq("rc_no_back")
    a.nop()
    a.dec(9)                     # closer hit!
    a.bra("rc_dist")
    a.nop()
    a.label("rc_no_back")
    a.lm(7, GSU_RX_ADDR)         # keep original hit for shading
    a.lm(8, GSU_RY_ADDR)

    a.label("rc_dist")
    # Fisheye correction: perp = (step_fine * ray_cos[col]) >> 8
    a.iwt(2, GSU_RAY_COS_ADDR)
    a.with_(2)
    a.add(1)
    a.to(3)
    a.ldb(2)                     # R3 = ray_cos[col] (u8)
    a.with_(9)
    a.umult(3)                   # R9 = step_fine * cos (u16)
    a.with_(9)
    a.hib()                      # R9 = perp (in 1/16 tile units, ~0..127)
    a.from_(9)
    a.bne("rc_perp_ok")
    a.nop()
    a.ibt(9, 1)
    a.label("rc_perp_ok")
    a.iwt(3, 127)
    a.with_(9)
    a.cmp(3)
    a.blt("rc_perp_clamped")
    a.nop()
    a.ibt(9, 127)
    a.label("rc_perp_clamped")

    # Store zbuf[col] = perp * 6 (~100 units per tile)
    a.from_(9)
    a.to(2)
    a.add(9)                     # R2 = perp * 2
    a.from_(2)
    a.to(3)
    a.add(2)                     # R3 = perp * 4
    a.with_(3)
    a.add(2)                     # R3 = perp * 6
    a.iwt(2, GSU_ZBUF_ADDR)
    a.with_(2)
    a.add(1)
    a.with_(2)
    a.add(1)                     # &zbuf[col]
    a.with_(3)
    a.stw(2)

    # Shade side: compare |((rx & 0xFF) - 128)| vs |((ry & 0xFF) - 128)|
    a.iwt(4, 128)
    a.from_(7)
    a.to(2)
    a.lob()
    a.with_(2)
    a.sub(4)
    a.from_(2)
    a.bge("rc_ax")
    a.nop()
    a.with_(2)
    a.not_()
    a.inc(2)
    a.label("rc_ax")
    a.from_(8)
    a.to(3)
    a.lob()
    a.with_(3)
    a.sub(4)
    a.from_(3)
    a.bge("rc_ay")
    a.nop()
    a.with_(3)
    a.not_()
    a.inc(3)
    a.label("rc_ay")
    a.ibt(5, 0)                  # R5 = shade tile offset (0 = bright, 4 = dark)
    a.with_(2)
    a.cmp(3)
    a.blt("rc_bright")
    a.nop()
    a.ibt(5, 4)                  # E/W wall => darker shade!
    a.label("rc_bright")

    # Wall attribute = wall_attr[wall_type & 7] | shade
    a.with_(10)
    a.andi(7)
    a.with_(10)
    a.add(10)                    # *2
    a.iwt(2, GSU_WALLATTR_ADDR)
    a.with_(2)
    a.add(10)
    a.to(6)
    a.ldw(2)                     # R6 = wall_attr (palette<<10 | base_tile)
    a.with_(6)
    a.add(5)                     # R6 = body tile (shaded)

    # half_px = half_px_lut[perp]
    a.iwt(2, GSU_HALFPX_ADDR)
    a.with_(2)
    a.add(9)
    a.to(4)
    a.ldb(2)                     # R4 = half_px (2..96)

    # top_row = (96 - half_px) >> 3  (0..11)
    # bot_row = (95 + half_px) >> 3  (12..23)
    a.iwt(7, 96)
    a.with_(7)
    a.sub(4)
    a.with_(7)
    a.lsr()
    a.with_(7)
    a.lsr()
    a.with_(7)
    a.lsr()                      # R7 = top_row (0..11)

    a.iwt(8, 95)
    a.with_(8)
    a.add(4)
    a.with_(8)
    a.lsr()
    a.with_(8)
    a.lsr()
    a.with_(8)
    a.lsr()                      # R8 = bot_row (12..23)

    # Fill 24 rows of column R1 in tilemap ($0400 + col*2, stride +64)
    a.iwt(2, GSU_TILEMAP_ADDR)
    a.with_(2)
    a.add(1)
    a.with_(2)
    a.add(1)                     # R2 = &tilemap[0][col]
    a.ibt(9, 0)                  # R9 = row (0..23)
    a.iwt(11, 64)                # R11 = row stride in bytes
    a.ibt(12, 24)                # R12 = 24 rows

    a.label("rc_row")
    a.with_(9)
    a.cmp(7)
    a.blt("rc_ceil")
    a.nop()
    a.with_(8)
    a.cmp(9)
    a.blt("rc_floor")
    a.nop()
    # Wall tile (top trim / body / bottom trim)
    a.move(3, 6)
    a.with_(9)
    a.cmp(7)
    a.bne("rc_not_top")
    a.nop()
    a.inc(3)                     # top trim tile (+1)
    a.bra("rc_store")
    a.nop()
    a.label("rc_not_top")
    a.with_(9)
    a.cmp(8)
    a.bne("rc_store")
    a.nop()
    a.inc(3)
    a.inc(3)                     # bottom trim tile (+2)
    a.bra("rc_store")
    a.nop()

    a.label("rc_ceil")
    # Ceiling band tile: palette 6 (0x1800) + (row >> 2) => tiles 0..2
    a.iwt(3, 0x1800)
    a.from_(9)
    a.to(4)
    a.lsr()
    a.with_(4)
    a.lsr()
    a.with_(3)
    a.add(4)
    a.bra("rc_store")
    a.nop()

    a.label("rc_floor")
    # Perspective checkered floor: palette 6 (0x1800) + 3 + band + ((row^col)&1)
    a.iwt(3, 0x1803)
    a.from_(9)
    a.to(4)
    a.xor_(1)
    a.with_(4)
    a.andi(1)
    a.with_(3)
    a.add(4)
    a.iwt(4, 18)
    a.with_(9)
    a.cmp(4)
    a.blt("rc_store")
    a.nop()
    a.inc(3)
    a.inc(3)                     # brighter near floor checker pair (5..6)

    a.label("rc_store")
    a.with_(3)
    a.stw(2)
    a.with_(2)
    a.add(11)                    # next row (+64 bytes)
    a.inc(9)                     # row++
    a.dec(12)
    a.bne("rc_row")
    a.nop()

    # Next column
    a.inc(1)
    a.iwt(3, 32)
    a.with_(1)
    a.cmp(3)
    a.bge("rc_done")
    a.nop()
    a.iwt(15, a.labels["rc_col"])
    a.nop()

    a.label("rc_done")
    a.stop()
    a.nop()

    rc_size = len(a.buf) - a.labels["raycast"]
    if rc_size > 512:
        raise ValueError(f"GSU-2 raycast routine ({rc_size} bytes) exceeds 512-byte cache!")

    code = a.finalize()
    return code, {
        "MACO_GSU_ENTRY_CLEAR": a.labels["clear"],
        "MACO_GSU_ENTRY_VLINE": a.labels["vline"],
        "MACO_GSU_ENTRY_RECT": a.labels["rect"],
        "MACO_GSU_ENTRY_RAYCAST": a.labels["raycast"],
        "MACO_GSU_RAYCAST_SIZE": rc_size,
    }


def write_header(out_path: Path):
    code, entries = build_gsu_driver()
    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "/* Auto-generated by tools/make_snes_superfx.py (SuperFX 2 / GSU-2) */",
        f"#define MACO_GSU_CODE_SIZE {len(code)}",
    ]
    for k, v in entries.items():
        lines.append(f"#define {k} {v}")
    lines.append("")
    hex_bytes = ", ".join(f"0x{b:02X}" for b in code)
    lines.append(f"static const uint8_t macondo_snes_gsu_code[{len(code)}] = {{{hex_bytes}}};")
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="ascii")
    print(f"SuperFX 2 (GSU-2): assembled {len(code)} bytes (raycast={entries['MACO_GSU_RAYCAST_SIZE']} B) into {out_path}")


def main():
    p = argparse.ArgumentParser(description="Generate game_snes_sfx.h (GSU-2 SuperFX 2 driver).")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_header(args.output)


if __name__ == "__main__":
    main()
