# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert PCM WAV declarations to target-endian ROM sample arrays."""
import os
import struct
import wave
from pathlib import Path

from audio_decode import pcm_source


def _find_atarist_tone(path: Path, source: Path | None = None) -> Path:
    """Locate the .m8t tone score companion for a declared PCM asset."""
    path = Path(path)
    if path.suffix.lower() == '.m8t' and path.is_file():
        return path
    stem = path.stem.lower()

    def match(tones):
        exact = [p for p in tones if p.stem.lower() == stem]
        if exact:
            return exact[0]
        fuzzy = [p for p in tones if p.stem.lower() in stem or stem in p.stem.lower()]
        if fuzzy:
            return fuzzy[0]
        return None

    local = sorted(path.parent.glob('*.m8t'))
    found = match(local)
    if found:
        return found
    assets_dir = None
    for parent in (path.parent, *path.parent.parents):
        if parent.name.lower() == 'assets':
            assets_dir = parent
            break
    if assets_dir is not None and assets_dir.is_dir():
        found = match(sorted(assets_dir.rglob('*.m8t')))
        if found:
            return found
    if source is not None:
        source_dir = Path(source).parent if Path(source).is_file() else Path(source)
        if source_dir.is_dir():
            found = match(sorted(source_dir.rglob('*.m8t')))
            if found:
                return found
    raise ValueError(f'No .m8t tone score available for Atari ST audio asset: {path}')


def _parse_m8t_notes(path: Path, port='atarist'):
    notes = []
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            raise ValueError(f'Invalid .m8t line in {path}: {raw!r}')
        try:
            frequency, frames = int(parts[0]), int(parts[1])
        except ValueError as error:
            raise ValueError(f'Invalid .m8t note in {path}: {raw!r}') from error
        if frames <= 0 or frames > 65535 or frequency < 0 or frequency > 20000:
            raise ValueError(f'Out-of-range .m8t note in {path}: {raw!r}')
        if frequency == 0:
            period = 0
        else:
            # Atari ST YM2149: 2 MHz. PC-88 YM2203 SSG tone clock: 1 MHz.
            clock = 1000000 if port == 'pc88' else 2000000
            period = (clock + 8 * frequency) // (16 * frequency)
            period = max(1, min(4095, period))
        notes.append((period, frames))
    if not notes:
        raise ValueError(f'Empty .m8t tone score: {path}')
    if len(notes) > 4096:
        raise ValueError(f'.m8t tone score too long: {path}')
    return notes


def _compile_atarist_tones(declarations, project, header_path, source=None, port='atarist'):
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        tones.append((ident, kind, tone_path, _parse_m8t_notes(tone_path, port)))
    lines = ['#pragma once', '#include "' + header_include + '"',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint16_t *periods; const uint16_t *frames; } AtariTone;']
    total_bytes = 0
    for index, (_, _, _, notes) in enumerate(tones):
        periods = [n[0] for n in notes]
        frames = [n[1] for n in notes]
        for suffix, values in (('periods', periods), ('frames', frames)):
            lines.append(f'static const uint16_t atari_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 4
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const AtariTone console_tones[] = {']
    for index, (ident, kind, _, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'atari_tone_{index}_periods,atari_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def _parse_m8t_frequencies(path: Path):
    """Read .m8t notes as (frequency_hz, game_frames) pairs for VSU tones."""
    notes = []
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            raise ValueError(f'Invalid .m8t line in {path}: {raw!r}')
        try:
            frequency, frames = int(parts[0]), int(parts[1])
        except ValueError as error:
            raise ValueError(f'Invalid .m8t note in {path}: {raw!r}') from error
        if frames <= 0 or frames > 65535 or frequency < 0 or frequency > 20000:
            raise ValueError(f'Out-of-range .m8t note in {path}: {raw!r}')
        notes.append((frequency, frames))
    if not notes:
        raise ValueError(f'Empty .m8t tone score: {path}')
    if len(notes) > 4096:
        raise ValueError(f'.m8t tone score too long: {path}')
    return notes


def _compile_frequency_tones(declarations, project, header_path, source, type_name, prefix):
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        tones.append((ident, kind, _parse_m8t_frequencies(tone_path)))
    lines = ['#pragma once', '#include "' + header_include + '"',
             f'typedef struct {{ uint16_t id, type, count, loop; '
             f'const uint16_t *freqs; const uint16_t *frames; }} {type_name};']
    total_bytes = 0
    for index, (_, _, notes) in enumerate(tones):
        freqs = [n[0] for n in notes]
        frames = [n[1] for n in notes]
        for suffix, values in (('freqs', freqs), ('frames', frames)):
            lines.append(f'static const uint16_t {prefix}_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 4
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              f'static const {type_name} console_tones[] = {{']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'{prefix}_tone_{index}_freqs,{prefix}_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def _compile_vb_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'VbTone', 'vb')


def _compile_pcfx_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'PcfxTone', 'pcfx')


def _compile_amiga_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'AmigaTone', 'amiga')


def _compile_cdi_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'CdiTone', 'cdi')


def _compile_playdate_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'PdTone', 'pd')


def _compile_ti99_tones(declarations, project, header_path, source=None):
    """Precompute TI-99/4A SN94624 (SN76489) 10-bit tone dividers."""
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        tones.append((ident, kind, _parse_m8t_frequencies(tone_path)))
    lines = ['#pragma once', '#include "' + header_include + '"',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint16_t *dividers; const uint16_t *frames; } Ti99Tone;']
    total_bytes = 0
    # MAME SN94624 input clock is 447443 Hz; tone = clock / (32 * divider).
    for index, (_, _, notes) in enumerate(tones):
        dividers, frames = [], []
        for frequency, frame_count in notes:
            frames.append(frame_count)
            if frequency <= 0:
                dividers.append(0)
                continue
            divider = int(round(447443.0 / (32.0 * frequency)))
            dividers.append(max(1, min(1023, divider)))
        for suffix, values in (('dividers', dividers), ('frames', frames)):
            lines.append(f'static const uint16_t ti99_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 4
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const Ti99Tone console_tones[] = {']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'ti99_tone_{index}_dividers,ti99_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def _compile_coco_tones(declarations, project, header_path, source=None):
    """Precompute CoCo 6-bit DAC square-wave half-period loop counts."""
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        tones.append((ident, kind, _parse_m8t_frequencies(tone_path)))
    lines = ['#pragma once', '#include "' + header_include + '"',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint16_t *periods; const uint16_t *frames; } CocoTone;']
    total_bytes = 0
    # CoCo 3 high speed CPU is 1.79 MHz. One helper delay iteration costs
    # about 12 cycles; subtract the fixed per-half-cycle polling overhead.
    for index, (_, _, notes) in enumerate(tones):
        periods, frames = [], []
        for frequency, frame_count in notes:
            frames.append(frame_count)
            if frequency <= 0:
                periods.append(0)
                continue
            half_cycles = 1789772.0 / (2.0 * frequency)
            count = int(round((half_cycles - 31.0) / 12.0))
            periods.append(max(1, min(65535, count)))
        for suffix, values in (('periods', periods), ('frames', frames)):
            lines.append(f'static const uint16_t coco_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 4
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const CocoTone console_tones[] = {']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'coco_tone_{index}_periods,coco_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def _compile_pokemini_tones(declarations, project, header_path, source=None):
    """Precompute Pokemon Mini Timer 3 (PTM_C) 16-bit preset/pivot pairs."""
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        tones.append((ident, kind, _parse_m8t_frequencies(tone_path)))
    lines = ['#ifndef MACO_POKEMINI_AUDIO_H',
             '#define MACO_POKEMINI_AUDIO_H',
             '#include "' + header_include + '"',
             '#include <stdint.h>',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint16_t *presets, *pivots, *frames; } PokeTone;']
    total_bytes = 0
    # OSC3 (4 MHz) / 32 = 125 kHz timer clock; 16-bit preset = rate/freq - 1.
    # A pivot of half the preset produces a 50% duty square wave.
    timer_rate = 125000.0
    for index, (_, _, notes) in enumerate(tones):
        presets, pivots, frames = [], [], []
        for frequency, frame_count in notes:
            frames.append(frame_count)
            if frequency <= 0:
                presets.append(0)
                pivots.append(0)
                continue
            preset = int(round(timer_rate / float(frequency))) - 1
            preset = max(1, min(65535, preset))
            presets.append(preset)
            pivots.append(max(1, preset // 2))
        for suffix, values in (('presets', presets), ('pivots', pivots),
                               ('frames', frames)):
            lines.append(f'static const uint16_t poke_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 12]) + ','
                         for i in range(0, len(values), 12))
            lines.append('};')
        total_bytes += len(notes) * 6
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const PokeTone console_tones[] = {']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'poke_tone_{index}_presets,poke_tone_{index}_pivots,'
                     f'poke_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL,NULL}', '};', '#endif', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def _compile_astrocade_tones(declarations, project, header_path, source=None):
    """Precompute Bally custom sound chip divisor registers (fixed master)."""
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        tones.append((ident, kind, _parse_m8t_frequencies(tone_path)))
    lines = ['#pragma once', '#include "' + header_include + '"',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint16_t *regs; const uint16_t *frames; } AstroTone;']
    total_bytes = 0
    # Master divider reg0+1 = 16; square wave half-period is
    # (reg0+1)*(tone_reg+1) samples at ASTROCADE_CLOCK/4 = 1789772.625 Hz.
    base = 1789772.625 / (2.0 * 16.0)
    for index, (_, _, notes) in enumerate(tones):
        regs = []
        frames = []
        for frequency, frame_count in notes:
            frames.append(frame_count)
            if frequency <= 0:
                regs.append(0xFFFF)
                continue
            divisor = int(round(base / frequency))
            divisor = max(2, min(256, divisor))
            regs.append(divisor - 1)
        for suffix, values in (('regs', regs), ('frames', frames)):
            lines.append(f'static const uint16_t astro_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 4
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const AstroTone console_tones[] = {']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'astro_tone_{index}_regs,astro_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def _compile_3do_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'Maco3doTone', 'do3')


def _compile_x68000_tones(declarations, project, header_path, source=None):
    import math
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    def kc(freq):
        if freq <= 0:
            return 0
        midi = int(round(69 + 12 * math.log2(freq / 440.0)))
        return max(0, min(0x7F, ((midi // 12) << 4) | (midi % 12)))
    tones = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        tone_path = _find_atarist_tone(Path(path), source)
        notes = _parse_m8t_frequencies(tone_path)
        tones.append((ident, kind, [(kc(f), fr) for f, fr in notes]))
    lines = ['#pragma once', '#include "' + header_include + '"',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint16_t *kcs; const uint16_t *frames; } X68kTone;']
    total_bytes = 0
    for index, (_, _, notes) in enumerate(tones):
        kcs = [n[0] for n in notes]
        frames = [n[1] for n in notes]
        for suffix, values in (('kcs', kcs), ('frames', frames)):
            lines.append(f'static const uint16_t x68_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 4
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const X68kTone console_tones[] = {']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'x68_tone_{index}_kcs,x68_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return [], total_bytes


def compile_audio(declarations, project, port, header_path, source=None, disc=None):
    if port == 'vb':
        return _compile_vb_tones(declarations, project, header_path, source)
    if port == 'pcfx':
        return _compile_pcfx_tones(declarations, project, header_path, source)
    if port == 'amiga':
        return _compile_amiga_tones(declarations, project, header_path, source)
    if port in ('gp32', 'pippin'):
        return _compile_frequency_tones(declarations, project, header_path, source,
                                        'Gp32Tone', 'gp32')
    if port == '3do':
        return _compile_3do_tones(declarations, project, header_path, source)
    if port == 'cdi':
        return _compile_cdi_tones(declarations, project, header_path, source)
    if port == 'playdate':
        return _compile_playdate_tones(declarations, project, header_path, source)
    if port == 'ti99':
        return _compile_ti99_tones(declarations, project, header_path, source)
    if port == 'astrocade':
        return _compile_astrocade_tones(declarations, project, header_path, source)
    if port == 'coco':
        return _compile_coco_tones(declarations, project, header_path, source)
    if port == 'pokemini':
        return _compile_pokemini_tones(declarations, project, header_path, source)
    if port == 'x68000':
        return _compile_x68000_tones(declarations, project, header_path, source)
    if port in ('atarist', 'pc88'):
        return _compile_atarist_tones(declarations, project, header_path, source, port)
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    assets, unsupported = [], []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        if port not in ('n64', 'dreamcast', 'saturn', 'jaguar', 'neogeo', 'msdos', 'portmaster', 'wasm',
                        'gamecube', 'wii', 'nds', '3ds', 'switch', 'ps2', 'psp', 'xbox', 'android',
                        'ngage', 'vita', 'xbox360', 'vb', 'playdate', 'gw_stm32',
                        'neogeocd', 'segacd', 'atarist', 'sega32x', 'fmtowns', 'pc88',
                        'ps3'):
            unsupported.append({'id': ident, 'type': kind, 'path': str(path)})
            continue
        with pcm_source(path, port) as decoded:
            with wave.open(str(decoded), 'rb') as sound:
                channels, width, rate, count = sound.getnchannels(), sound.getsampwidth(), sound.getframerate(), sound.getnframes()
                if sound.getcomptype() != 'NONE' or channels not in (1, 2) or width not in (1, 2) or not 1000 <= rate <= 48000 or not 0 < count <= 2*1024*1024:
                    raise ValueError(f'Unsupported console WAV format or length: {path}')
                raw = sound.readframes(count)
                if len(raw) != count*channels*width:
                    raise ValueError(f'Truncated PCM WAV: {path}')
        values = [(v-128)*256 for v in raw] if width == 1 else list(struct.unpack('<' + str(count*channels) + 'h', raw))
        samples = [sum(values[i:i+channels])//channels for i in range(0, len(values), channels)]
        assets.append({'id': ident, 'type': kind, 'rate': rate, 'samples': samples})
    if port == 'fmtowns':
        # Pack everything into the RF5C68 64 KiB wave RAM as 8-bit
        # sign-magnitude samples. Decimate all assets together until the
        # aligned regions plus end markers fit; alignment is 256 bytes because
        # the RF5C68 start address register selects a 256-byte page.
        prepared = []
        total = 0
        factor = 1
        while factor <= 64:
            prepared = []
            total = 0
            for asset in assets:
                count = max(1, (len(asset['samples']) + factor - 1) // factor)
                offset = (total + 255) & ~255
                marker = offset + count
                if marker >= 65536:
                    total = 65537
                    break
                prepared.append((asset, offset, count, marker))
                total = marker + 1
            if total <= 65536:
                break
            factor += 1
        if total > 65536:
            raise ValueError('FM Towns RF5C68 wave RAM cannot hold the audio assets')
        wave_ram = bytearray([0xFF] * 65536)
        for asset, offset, count, marker in prepared:
            samples = asset['samples']
            for index in range(count):
                value = samples[index * factor] >> 8
                if value >= 0:
                    byte = 0x80 | min(value, 126)
                else:
                    byte = min(-value, 127)
                wave_ram[offset + index] = byte
            # 0xFF is the RF5C68 loop marker.
            wave_ram[marker] = 0xFF
        lines = ['#pragma once', '#include <stdint.h>',
                 'typedef struct { uint16_t id; uint8_t type; uint8_t loop; '
                 'uint16_t start_page; uint16_t loop_start; uint16_t step; } FmtPcm;',
                 f'#define CONSOLE_PCM_COUNT {len(prepared)}',
                 'static const FmtPcm fmtowns_pcm[] = {']
        for asset, offset, count, marker in prepared:
            loop = asset['type'] == 6
            rate = max(1, asset['rate'] // factor)
            step = max(1, min(65535, (rate * 2048 * 384 + 4000000) // 8000000))
            loop_start = offset if loop else marker
            lines.append(f'    {{{asset["id"]},{asset["type"]},{1 if loop else 0},'
                         f'0x{offset >> 8:02x},0x{loop_start:04x},0x{step:04x}}},')
        lines += ['    {0,0,0,0,0,0}', '};',
                  'static const uint8_t fmtowns_wave_ram[65536] = {']
        for start in range(0, 65536, 32):
            lines.append('    ' + ','.join(f'0x{value:02x}' for value in wave_ram[start:start + 32]) + ',')
        lines += ['};', '']
        (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
        return unsupported, 65536
    if port in ('neogeo', 'neogeocd'):
        from neogeo_audio import build
        native=build(assets,project)
        lines=['#pragma once','#include "'+header_include+'"',f'#define CONSOLE_PCM_COUNT {len(native)}',
               'static const ConsolePcm console_pcm[] = {']
        lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{a["count"]},NULL}},' for a in native)
        lines+=['    {0,0,0,0,NULL}','};','']
        (project/'game_console_audio.h').write_text('\n'.join(lines),encoding='utf-8')
        return unsupported,(project/'macondo-v1.bin').stat().st_size
    if sum(len(asset['samples'])*2 for asset in assets) > 1024*1024:
        raise ValueError('Console PCM assets exceed 1 MiB.')
    lines = ['#pragma once', '#include "' + header_include + '"']
    external_audio = bool(disc) if disc is not None else (port == 'dreamcast')
    if external_audio:
        blob = bytearray()
        offsets = []
        for asset in assets:
            offsets.append(len(blob))
            blob.extend(struct.pack('<' + str(len(asset['samples'])) + 'h', *asset['samples']))
        resources = project / 'disc/ASSETS'
        resources.mkdir(parents=True, exist_ok=True)
        (resources / 'AUDIO.BIN').write_bytes(blob)
        lines += ['#include <stdio.h>', '#include <stdlib.h>',
                  '#ifdef MACONDO_NATIVE_PS2',
                  '#include <malloc.h>',
                  'extern int macondo_disc_read_file(const char *path, void *buffer, unsigned size);',
                  '#endif',
                  'static unsigned char *console_disc_audio;',
                  f'#define CONSOLE_PCM_COUNT {len(assets)}', 'static ConsolePcm console_pcm[] = {']
        lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{len(a["samples"])},NULL}},' for a in assets)
        lines += ['    {0,0,0,0,NULL}', '};',
                  '#ifdef MACONDO_NATIVE_PS2',
                  'static int console_disc_audio_init(void) {',
                  f'    size_t size = {len(blob)}u;',
                  '    if (size == 0) return 1;',
                  '    size_t padded = (size + 2047u) & ~2047u;',
                  '    console_disc_audio = (unsigned char *)memalign(64, padded ? padded : 2048u);',
                  '    if (!console_disc_audio) return 0;',
                  '    if (!macondo_disc_read_file("\\\\ASSETS\\\\AUDIO.BIN;1", console_disc_audio, (unsigned)size)) { free(console_disc_audio); console_disc_audio = NULL; return 0; }']
        lines += [f'    console_pcm[{i}].samples = (const int16_t *)(console_disc_audio + {offset}u);' for i, offset in enumerate(offsets)]
        lines += ['    return 1;', '}',
                  '#else',
                  'static int console_disc_audio_init(void) {',
                  '    FILE *file = fopen("/cd/ASSETS/AUDIO.BIN", "rb");',
                  '    if (!file) return 0;',
                  f'    console_disc_audio = malloc({max(1, len(blob))}u);',
                  f'    if (!console_disc_audio || fread(console_disc_audio, 1, {len(blob)}u, file) != {len(blob)}u) {{ fclose(file); free(console_disc_audio); console_disc_audio = NULL; return 0; }}',
                  '    fclose(file);']
        lines += [f'    console_pcm[{i}].samples = (const int16_t *)(console_disc_audio + {offset}u);' for i, offset in enumerate(offsets)]
        lines += ['    return 1;', '}', '#endif', '']
        (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='utf-8')
        return unsupported, len(blob)
    for index, asset in enumerate(assets):
        values = asset['samples']
        lines.append(f'static const int16_t pcm_{index}[] = {{')
        lines.extend('    ' + ','.join(str(v) for v in values[i:i+24]) + ',' for i in range(0, len(values), 24))
        lines.append('};')
    lines += [f'#define CONSOLE_PCM_COUNT {len(assets)}', 'static const ConsolePcm console_pcm[] = {']
    lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{len(a["samples"])},pcm_{i}}},' for i, a in enumerate(assets))
    lines += ['    {0,0,0,0,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='utf-8')
    return unsupported, sum(len(asset['samples'])*2 for asset in assets)
