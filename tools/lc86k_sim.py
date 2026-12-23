#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Minimal Sanyo LC86K (Sega VMU) instruction-set simulator for host tests.

It follows the behaviour of MAME's ``lc8670`` core for every instruction the
Macondo VMU runtime uses (cycle counts included) plus the few peripherals the
runtime touches: RAM banks, XRAM (LCD) banking, work RAM (VTRBF), port 3
buttons, Timer 0 (frame timer) and the Timer 1 pulse generator (audio).  There
is no BIOS: the base-timer interrupt and the BIOS calls are not modelled, and
interrupts are never taken.
"""
from __future__ import annotations

ACC, PSW, B, C, TRL, TRH, SP = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06
T0CON, T0PRR, T0L, T0LR, T0H, T0HR = 0x10, 0x11, 0x12, 0x13, 0x14, 0x15
T1CNT, T1LC, T1L, T1HC, T1H = 0x18, 0x1A, 0x1B, 0x1C, 0x1D
XBNK, P1, P3, VSEL, VRMAD1, VRMAD2, VTRBF = 0x25, 0x44, 0x4C, 0x63, 0x64, 0x65, 0x66
CY, AC, OV = 0x80, 0x40, 0x04


class SimError(RuntimeError):
    pass


class LC86K:
    def __init__(self, rom: bytes):
        self.rom = bytearray(rom) + bytearray(0x10000 - len(rom))
        self.ram = [bytearray(256), bytearray(256)]
        self.sfr = bytearray(256)
        self.xram = bytearray(0x60 * 2 + 6)
        self.work = bytearray(512)
        self.pc = 0
        self.cycles = 0
        self.keys = 0xFF                 # port 3, active low
        self.sfr[SP] = 0x7F
        self.sfr[PSW] = 0x02             # RAM bank 1 (game mode)
        self.t0_pre = 0
        self.t0 = [0, 0]
        self.t1 = [0, 0]
        self.t1_reload = 0
        self.t1_compare = 0
        self.tones = []                  # (cycle, T1LR) while the pulse generator runs
        self.sfr_writes = []             # optional trace of SFR writes
        self.trace_sfr = False

    # ----------------------------------------------------------- memory
    def read(self, addr):
        addr &= 0x1FF
        if addr < 0x100:
            return self.ram[(self.sfr[PSW] >> 1) & 1][addr]
        if addr >= 0x180:
            off = addr - 0x180
            bank = self.sfr[XBNK] & 3
            if bank < 2:
                if (off & 0x0F) < 0x0C:
                    return self.xram[bank * 0x60 + (off >> 4) * 12 + (off & 0x0F)]
            elif bank == 2 and off < 6:
                return self.xram[0xC0 + off]
            return 0xFF
        r = addr - 0x100
        if r == T0L:
            return self.t0[0]
        if r == T0H:
            return self.t0[1]
        if r == T1L:
            return self.t1[0]
        if r == P3:
            return self.keys
        if r == VTRBF:
            a = (self.sfr[VRMAD1] | (self.sfr[VRMAD2] << 8)) & 0x1FF
            value = self.work[a]
            if self.sfr[VSEL] & 0x10:
                self._vinc()
            return value
        return self.sfr[r]

    def _vinc(self):
        a = ((self.sfr[VRMAD1] | (self.sfr[VRMAD2] << 8)) + 1) & 0x1FF
        self.sfr[VRMAD1] = a & 0xFF
        self.sfr[VRMAD2] = a >> 8

    def write(self, addr, value):
        addr &= 0x1FF
        value &= 0xFF
        if addr < 0x100:
            self.ram[(self.sfr[PSW] >> 1) & 1][addr] = value
            return
        if addr >= 0x180:
            off = addr - 0x180
            bank = self.sfr[XBNK] & 3
            if bank < 2:
                if (off & 0x0F) < 0x0C:
                    self.xram[bank * 0x60 + (off >> 4) * 12 + (off & 0x0F)] = value
            elif bank == 2 and off < 6:
                self.xram[0xC0 + off] = value
            return
        r = addr - 0x100
        if self.trace_sfr:
            self.sfr_writes.append((self.cycles, r, value))
        if r == T0CON:
            if not value & 0x80:
                self.t0[1] = self.sfr[T0HR]
            if not value & 0x40:
                self.t0[0] = self.sfr[T0LR]
        elif r == T1CNT:
            if (value & 0x10) and not (self.sfr[T1CNT] & 0x10):
                self.t1_compare = self.sfr[T1LC]
            if not value & 0x40:
                self.t1[0] = self.t1_reload
            was = self.sfr[T1CNT] & 0x40
            self.sfr[r] = value
            self._tone_event()
            return
        elif r == T1L:                       # write = reload register
            self.t1_reload = value
            self.sfr[r] = value
            self._tone_event()
            return
        elif r == T1LC:
            if (self.sfr[T1CNT] & 0x10) or not (self.sfr[T1CNT] & 0x40):
                self.t1_compare = value
        elif r == VTRBF:
            a = (self.sfr[VRMAD1] | (self.sfr[VRMAD2] << 8)) & 0x1FF
            self.work[a] = value
            if self.sfr[VSEL] & 0x10:
                self._vinc()
            return
        elif r in (T0L, T0H, P3) or r == 0x5C:
            if r in (T0L, T0H):
                return
        self.sfr[r] = value

    def _tone_event(self):
        running = bool(self.sfr[T1CNT] & 0x40)
        state = self.t1_reload if running else None
        if not self.tones or self.tones[-1][1] != state:
            self.tones.append((self.cycles, state))

    # ------------------------------------------------------------ timers
    def _tick(self, cycles):
        self.cycles += cycles
        for _ in range(cycles):
            pre = self.t0_pre + 1
            if pre & 0x100:
                self.t0_pre = self.sfr[T0PRR]
                con = self.sfr[T0CON]
                if con & 0x40 and not con & 0x20:
                    v = self.t0[0] + 1
                    if v & 0x100:
                        self.t0[0] = self.sfr[T0LR]
                        self.sfr[T0CON] |= 0x02
                    else:
                        self.t0[0] = v
            else:
                self.t0_pre = pre

    # --------------------------------------------------------- execution
    def fetch(self):
        value = self.rom[self.pc]
        self.pc = (self.pc + 1) & 0xFFFF
        return value

    def push(self, value):
        self.sfr[SP] = (self.sfr[SP] + 1) & 0xFF
        self.ram[0][self.sfr[SP]] = value & 0xFF

    def pop(self):
        value = self.ram[0][self.sfr[SP]]
        self.sfr[SP] = (self.sfr[SP] - 1) & 0xFF
        return value

    def _ri(self, op):
        reg = (op & 3) | ((self.sfr[PSW] >> 1) & 0x0C)
        return self.read(reg) | (0x100 if op & 2 else 0)

    def _addr(self, op):
        mode = op & 0x0F
        if mode in (2, 3):
            return ((op & 1) << 8) | self.fetch()
        if 4 <= mode <= 7:
            return self._ri(op)
        raise SimError(f'bad addressing mode {op:02X} at {self.pc - 1:04X}')

    def _data(self, op):
        return self.fetch() if (op & 0x0F) == 1 else self.read(self._addr(op))

    def _flag(self, mask, cond):
        if cond:
            self.sfr[PSW] |= mask
        else:
            self.sfr[PSW] &= ~mask & 0xFF

    @staticmethod
    def _s8(v):
        return v - 256 if v & 0x80 else v

    def step(self):
        start = self.pc
        op = self.fetch()
        hi, lo = op >> 4, op & 0x0F
        a = self.sfr[ACC]
        cyc = 1
        if lo >= 8:
            if hi < 2:                        # CALL a12
                target = ((op & 0x10) << 7) | ((op & 7) << 8) | self.fetch()
                self.push(self.pc & 0xFF)
                self.push(self.pc >> 8)
                self.pc = (self.pc & 0xF000) | target
                cyc = 2
            elif hi < 4:                      # JMP a12
                target = ((op & 0x10) << 7) | ((op & 7) << 8) | self.fetch()
                self.pc = (self.pc & 0xF000) | target
                cyc = 2
            else:
                d9 = ((op & 0x10) << 4) | self.fetch()
                bit = op & 7
                group = hi & 0xE
                if group == 0x4:              # BPC
                    r8 = self.fetch()
                    v = self.read(d9)
                    if v & (1 << bit):
                        self.write(d9, v & ~(1 << bit))
                        self.pc = (self.pc + self._s8(r8)) & 0xFFFF
                    cyc = 2
                elif group == 0x6:            # BP
                    r8 = self.fetch()
                    if self.read(d9) & (1 << bit):
                        self.pc = (self.pc + self._s8(r8)) & 0xFFFF
                    cyc = 2
                elif group == 0x8:            # BN
                    r8 = self.fetch()
                    if not self.read(d9) & (1 << bit):
                        self.pc = (self.pc + self._s8(r8)) & 0xFFFF
                    cyc = 2
                elif group == 0xA:
                    self.write(d9, self.read(d9) ^ (1 << bit))
                elif group == 0xC:
                    self.write(d9, self.read(d9) & ~(1 << bit))
                else:
                    self.write(d9, self.read(d9) | (1 << bit))
            self._tick(cyc)
            return start
        if lo == 0:
            if op == 0x00:
                pass
            elif op == 0x10 or op == 0x20:
                if op == 0x10:
                    r16 = self.fetch() | (self.fetch() << 8)
                    target = (self.pc - 1 + r16) & 0xFFFF
                    cyc = 4
                else:
                    target = (self.fetch() << 8) | self.fetch()
                    cyc = 2
                self.push(self.pc & 0xFF)
                self.push(self.pc >> 8)
                self.pc = target
            elif op == 0x30:                  # MUL
                res = self.sfr[B] * ((a << 8) | self.sfr[C])
                self.sfr[ACC] = (res >> 8) & 0xFF
                self.sfr[B] = (res >> 16) & 0xFF
                self.sfr[C] = res & 0xFF
                self._flag(OV, self.sfr[B] != 0)
                self._flag(CY, False)
                cyc = 7
            elif op == 0x40:                  # DIV
                if self.sfr[B]:
                    v = (a << 8) | self.sfr[C]
                    q, m = divmod(v, self.sfr[B])
                    self.sfr[ACC] = q >> 8
                    self.sfr[C] = q & 0xFF
                    self.sfr[B] = m
                    self._flag(OV, False)
                else:
                    self.sfr[ACC] = 0xFF
                    self._flag(OV, True)
                self._flag(CY, False)
                cyc = 7
            elif op == 0x60 or op == 0x70:
                pass                          # handled below with d9 (0x60/0x61)
            elif op == 0x80 or op == 0x90:
                r8 = self.fetch()
                if (a == 0) == (op == 0x80):
                    self.pc = (self.pc + self._s8(r8)) & 0xFFFF
                cyc = 2
            elif op == 0xA0 or op == 0xB0:
                h = self.pop()
                l = self.pop()
                self.pc = (h << 8) | l
                cyc = 2
            elif op == 0xC0:
                self.sfr[ACC] = ((a & 1) << 7) | (a >> 1)
            elif op == 0xD0:
                cy = 0x80 if self.sfr[PSW] & CY else 0
                self._flag(CY, a & 1)
                self.sfr[ACC] = (a >> 1) | cy
            elif op == 0xE0:
                self.sfr[ACC] = ((a << 1) | (a >> 7)) & 0xFF
            elif op == 0xF0:
                cy = 1 if self.sfr[PSW] & CY else 0
                self._flag(CY, a & 0x80)
                self.sfr[ACC] = ((a << 1) | cy) & 0xFF
            else:
                raise SimError(f'unsupported opcode {op:02X} at {start:04X}')
            if op not in (0x60, 0x70):
                self._tick(cyc)
                return start
        if hi in (6, 7) and lo in (0, 1):     # PUSH / POP d9
            d9 = ((op & 1) << 8) | self.fetch()
            if hi == 6:
                self.push(self.read(d9))
            else:
                self.write(d9, self.pop())
            self._tick(2)
            return start
        if lo == 1:
            if op == 0x01:
                r8 = self.fetch()
                self.pc = (self.pc + self._s8(r8)) & 0xFFFF
                cyc = 2
            elif op == 0x11:
                r16 = self.fetch() | (self.fetch() << 8)
                self.pc = (self.pc - 1 + r16) & 0xFFFF
                cyc = 4
            elif op == 0x21:
                self.pc = (self.fetch() << 8) | self.fetch()
                cyc = 2
            elif op in (0x31, 0x41):
                i8 = self.fetch()
                r8 = self.fetch()
                if (a == i8) == (op == 0x31):
                    self.pc = (self.pc + self._s8(r8)) & 0xFFFF
                self._flag(CY, a < i8)
                cyc = 2
            elif op == 0xC1:
                self.sfr[ACC] = self.rom[(((self.sfr[TRH] << 8) | self.sfr[TRL]) + a) & 0xFFFF]
                cyc = 2
            else:
                self._alu(op, self.fetch())
            self._tick(cyc)
            return start
        # lo 2..7: d9 / @Ri forms
        if hi == 0:
            self.sfr[ACC] = self.read(self._addr(op))
        elif hi == 1:
            self.write(self._addr(op), a)
        elif hi == 2:
            addr = self._addr(op)
            self.write(addr, self.fetch())
            cyc = 2 if lo in (2, 3) else 1
        elif hi in (3, 4):
            if lo in (2, 3):
                data = self.read(self._addr(op))
                r8 = self.fetch()
                cmp_a = a
            else:
                data = self.read(self._ri(op))
                i8 = self.fetch()
                r8 = self.fetch()
                cmp_a, data = data, i8
            taken = (cmp_a == data) == (hi == 3)
            if taken:
                self.pc = (self.pc + self._s8(r8)) & 0xFFFF
            self._flag(CY, cmp_a < data)
            cyc = 2
        elif hi == 5:
            addr = self._addr(op)
            r8 = self.fetch()
            v = (self.read(addr) - 1) & 0xFF
            self.write(addr, v)
            if v:
                self.pc = (self.pc + self._s8(r8)) & 0xFFFF
            cyc = 2
        elif hi == 6:
            addr = self._addr(op)
            self.write(addr, self.read(addr) + 1)
        elif hi == 7:
            addr = self._addr(op)
            self.write(addr, self.read(addr) - 1)
        elif hi == 0xC:
            addr = self._addr(op)
            v = self.read(addr)
            self.write(addr, a)
            self.sfr[ACC] = v
        else:
            self._alu(op, self.read(self._addr(op)))
        self._tick(cyc)
        return start

    def _alu(self, op, data):
        hi = op >> 4
        a = self.sfr[ACC]
        cy = 1 if self.sfr[PSW] & CY else 0
        if hi == 8 or hi == 9:
            c = cy if hi == 9 else 0
            res = a + data + c
            self._flag(CY, res > 0xFF)
            self._flag(AC, (a & 0xF) + (data & 0xF) + c > 0xF)
            self._flag(OV, ((a + c) & data & (data ^ res) & 0x80) if hi == 9 else (a & data & (data ^ res) & 0x80))
            self.sfr[ACC] = res & 0xFF
        elif hi == 0xA or hi == 0xB:
            c = cy if hi == 0xB else 0
            res = a - data - c
            self._flag(CY, res < 0)
            self._flag(AC, (a & 0xF) - (data & 0xF) - c < 0)
            self._flag(OV, (a ^ (data + c)) & (data & res) & 0x80)
            self.sfr[ACC] = res & 0xFF
        elif hi == 0xD:
            self.sfr[ACC] = a | data
        elif hi == 0xE:
            self.sfr[ACC] = a & data
        elif hi == 0xF:
            self.sfr[ACC] = a ^ data
        else:
            raise SimError(f'unsupported ALU opcode {op:02X}')

    # ------------------------------------------------------------ helpers
    def run(self, max_cycles, stop_pc=None):
        limit = self.cycles + max_cycles
        while self.cycles < limit:
            pc = self.pc
            if stop_pc is not None and pc in stop_pc:
                return pc
            self.step()
        return None

    def lcd(self):
        """Return the 48x32 LCD as rows of 0/1 (1 = dark pixel)."""
        rows = []
        for y in range(32):
            bank, row = divmod(y, 16)
            base = bank * 0x60 + (row >> 1) * 12 + (row & 1) * 6
            line = []
            for x in range(48):
                line.append((self.xram[base + (x >> 3)] >> (7 - (x & 7))) & 1)
            rows.append(line)
        return rows
