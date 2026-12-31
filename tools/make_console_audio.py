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


def _compile_atarist_tones(declarations, project, header_path, source=None, port='atarist', disc=False, endian='>'):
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
    if disc:
        lines += ['extern void *macondo_asset_alloc(unsigned size);',
                  'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                  'static unsigned char *console_disc_tones;']
        blob = bytearray()
        offsets = []
        for _, _, _, notes in tones:
            periods = [n[0] for n in notes]
            frames = [n[1] for n in notes]
            blob.extend(bytes((-len(blob)) % 2))
            p_off = len(blob)
            blob.extend(struct.pack(endian + str(len(periods)) + 'H', *periods))
            f_off = len(blob)
            blob.extend(struct.pack(endian + str(len(frames)) + 'H', *frames))
            offsets.append((p_off, f_off))
        total_bytes = len(blob)
        cd_dir = project / 'cd'
        cd_dir.mkdir(parents=True, exist_ok=True)
        (cd_dir / 'TONES.BIN').write_bytes(blob)
        lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
                  'static AtariTone console_tones[] = {']
        for index, (ident, kind, _, notes) in enumerate(tones):
            loop = 1 if kind == 6 else 0
            lines.append(f'    {{{ident},{kind},{len(notes)},{loop},NULL,NULL}},')
        lines += ['    {0,0,0,0,NULL,NULL}', '};', '',
                  'static int console_disc_tones_init(void) {',
                  f'    unsigned size = {total_bytes}u;',
                  '    if (size == 0u) return 1;',
                  '    console_disc_tones = (unsigned char *)macondo_asset_alloc(size);',
                  '    if (!console_disc_tones) return 0;',
                  '    if (!macondo_asset_read_file("TONES.BIN", console_disc_tones, size)) { console_disc_tones = NULL; return 0; }']
        for index, (p_off, f_off) in enumerate(offsets):
            lines.append(f'    console_tones[{index}].periods = (const uint16_t *)(console_disc_tones + {p_off}u);')
            lines.append(f'    console_tones[{index}].frames = (const uint16_t *)(console_disc_tones + {f_off}u);')
        lines += ['    return 1;', '}', '']
        (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
        return [], total_bytes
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


def _wav_to_frequency_notes(path: Path, frame_hz: int = 50, max_notes: int = 512):
    """Best-effort dominant-frequency tone extraction from a PCM WAV file."""
    with wave.open(str(path), 'rb') as wav:
        rate = wav.getframerate()
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        nframes = wav.getnframes()
        raw = wav.readframes(nframes)
    if width == 2:
        samples = struct.unpack('<' + 'h' * (len(raw) // 2), raw)[::channels]
        silence = 250.0
    elif width == 1:
        samples = [((b - 128) * 256) for b in raw[::channels]]
        silence = 250.0
    else:
        return [(0, 1)]
    step = max(1, rate // frame_hz)
    notes = []
    for start in range(0, len(samples), step):
        chunk = samples[start:start + step]
        if len(chunk) < 2:
            break
        mean = sum(chunk) / len(chunk)
        rms = (sum((s - mean) ** 2 for s in chunk) / len(chunk)) ** 0.5
        if rms < silence:
            freq = 0
        else:
            crossings = sum(1 for a, b in zip(chunk, chunk[1:]) if (a - mean) < 0 <= (b - mean))
            freq = int(round(crossings * rate / len(chunk)))
            freq = max(60, min(4000, freq))
        if notes and notes[-1][0] == freq and notes[-1][1] < 255:
            notes[-1] = (freq, notes[-1][1] + 1)
        else:
            notes.append((freq, 1))
            if len(notes) >= max_notes:
                break
    return notes or [(0, 1)]


def _compile_frequency_tones(declarations, project, header_path, source, type_name, prefix,
                             disc=False, endian='<', wav_fallback=False):
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    tones = []
    unsupported = []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        p = Path(path)
        try:
            tone_path = _find_atarist_tone(p, source)
            tones.append((ident, kind, _parse_m8t_frequencies(tone_path)))
        except ValueError:
            if (prefix == 'amiga' or wav_fallback) and p.suffix.lower() == '.wav' and p.is_file():
                try:
                    tones.append((ident, kind, _wav_to_frequency_notes(p)))
                except (wave.Error, EOFError, OSError, struct.error):
                    unsupported.append(str(p))
            else:
                raise
    if disc:
        blob = bytearray()
        offsets = []
        for _, _, notes in tones:
            freqs = [n[0] for n in notes]
            frames = [n[1] for n in notes]
            blob.extend(bytes((-len(blob)) % 4))
            f_off = len(blob)
            blob.extend(struct.pack(endian + str(len(freqs)) + 'H', *freqs))
            blob.extend(bytes((-len(blob)) % 4))
            fr_off = len(blob)
            blob.extend(struct.pack(endian + str(len(frames)) + 'H', *frames))
            offsets.append((f_off, fr_off))
        cd_dir = project / 'cd'
        cd_dir.mkdir(parents=True, exist_ok=True)
        (cd_dir / 'TONES.BIN').write_bytes(blob)
        lines = ['#pragma once', '#include "' + header_include + '"',
                 'extern void *macondo_asset_alloc(unsigned size);',
                 'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                 f'typedef struct {{ uint16_t id, type, count, loop; '
                 f'const uint16_t *freqs; const uint16_t *frames; }} {type_name};',
                 'static unsigned char *console_disc_tones;',
                 f'#define CONSOLE_TONE_COUNT {len(tones)}',
                 f'static {type_name} console_tones[] = {{']
        for ident, kind, notes in tones:
            loop = 1 if kind == 6 else 0
            lines.append(f'    {{{ident},{kind},{len(notes)},{loop},NULL,NULL}},')
        lines += ['    {0,0,0,0,NULL,NULL}', '};',
                  'static int console_disc_tones_init(void) {',
                  f'    unsigned size = {len(blob)}u;',
                  '    if (size == 0u) return 1;',
                  '    console_disc_tones = (unsigned char *)macondo_asset_alloc(size);',
                  '    if (!console_disc_tones) return 0;',
                  '    if (!macondo_asset_read_file("TONES.BIN", console_disc_tones, size)) { console_disc_tones = NULL; return 0; }']
        for index, (f_off, fr_off) in enumerate(offsets):
            lines.append(f'    console_tones[{index}].freqs = (const uint16_t *)(console_disc_tones + {f_off}u);')
            lines.append(f'    console_tones[{index}].frames = (const uint16_t *)(console_disc_tones + {fr_off}u);')
        lines += ['    return 1;', '}', '']
        (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
        return unsupported, len(blob)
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
    return unsupported, total_bytes


def _compile_vb_tones(declarations, project, header_path, source=None):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'VbTone', 'vb')


def _compile_pcfx_tones(declarations, project, header_path, source=None, disc=False):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'PcfxTone', 'pcfx', disc=disc, endian='<')


def _compile_amiga_tones(declarations, project, header_path, source=None, disc=False, endian='>'):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'AmigaTone', 'amiga', disc=disc, endian=endian)


def _compile_cdi_tones(declarations, project, header_path, source=None, disc=False):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'CdiTone', 'cdi', disc=disc, endian='>')


def _compile_playdate_tones(declarations, project, header_path, source=None, disc=False):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'PdTone', 'pd', disc=disc, endian='<')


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


def _compile_3do_tones(declarations, project, header_path, source=None, disc=False):
    return _compile_frequency_tones(declarations, project, header_path, source,
                                    'Maco3doTone', 'do3', disc=disc, endian='>')


def _compile_x68000_tones(declarations, project, header_path, source=None, disc=False):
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
    if disc:
        lines += ['extern void *macondo_asset_alloc(unsigned size);',
                  'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                  'static unsigned char *console_disc_tones;']
        blob = bytearray()
        offsets = []
        for _, _, notes in tones:
            kcs = [n[0] for n in notes]
            frames = [n[1] for n in notes]
            blob.extend(bytes((-len(blob)) % 2))
            k_off = len(blob)
            blob.extend(struct.pack('>' + str(len(kcs)) + 'H', *kcs))
            f_off = len(blob)
            blob.extend(struct.pack('>' + str(len(frames)) + 'H', *frames))
            offsets.append((k_off, f_off))
        total_bytes = len(blob)
        cd_dir = project / 'cd'
        cd_dir.mkdir(parents=True, exist_ok=True)
        (cd_dir / 'TONES.BIN').write_bytes(blob)
        lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
                  'static X68kTone console_tones[] = {']
        for index, (ident, kind, notes) in enumerate(tones):
            loop = 1 if kind == 6 else 0
            lines.append(f'    {{{ident},{kind},{len(notes)},{loop},NULL,NULL}},')
        lines += ['    {0,0,0,0,NULL,NULL}', '};', '',
                  'static int console_disc_tones_init(void) {',
                  f'    unsigned size = {total_bytes}u;',
                  '    if (size == 0u) return 1;',
                  '    console_disc_tones = (unsigned char *)macondo_asset_alloc(size);',
                  '    if (!console_disc_tones) return 0;',
                  '    if (!macondo_asset_read_file("TONES.BIN", console_disc_tones, size)) { console_disc_tones = NULL; return 0; }']
        for index, (k_off, f_off) in enumerate(offsets):
            lines.append(f'    console_tones[{index}].kcs = (const uint16_t *)(console_disc_tones + {k_off}u);')
            lines.append(f'    console_tones[{index}].frames = (const uint16_t *)(console_disc_tones + {f_off}u);')
        lines += ['    return 1;', '}', '']
        (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
        return [], total_bytes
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


def _compile_loopy_tones(declarations, project, header_path, source=None):
    """Precompute uPD937 MIDI notes for the Casio Loopy tone-score assets."""
    import math
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()

    def midi_note(frequency):
        if frequency <= 0:
            return 0  # rest in .m8t scores
        note = int(round(69 + 12 * math.log2(frequency / 440.0)))
        return max(1, min(127, note))

    tones, unsupported = [], []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        try:
            tone_path = _find_atarist_tone(Path(path), source)
        except ValueError:
            unsupported.append({'id': ident, 'type': kind, 'path': str(path)})
            continue
        notes = [(midi_note(freq), frames)
                 for freq, frames in _parse_m8t_frequencies(tone_path)]
        tones.append((ident, kind, notes))
    lines = ['#pragma once', '#include "' + header_include + '"',
             'typedef struct { uint16_t id, type, count, loop; '
             'const uint8_t *notes; const uint16_t *frames; } LoopyTone;']
    total_bytes = 0
    for index, (_, _, notes) in enumerate(tones):
        note_values = [n[0] for n in notes]
        frames = [n[1] for n in notes]
        for suffix, ctype, values in (('notes', 'uint8_t', note_values),
                                      ('frames', 'uint16_t', frames)):
            lines.append(f'static const {ctype} loopy_tone_{index}_{suffix}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
        total_bytes += len(notes) * 3
    lines += [f'#define CONSOLE_TONE_COUNT {len(tones)}',
              'static const LoopyTone console_tones[] = {']
    for index, (ident, kind, notes) in enumerate(tones):
        loop = 1 if kind == 6 else 0
        lines.append(f'    {{{ident},{kind},{len(notes)},{loop},'
                     f'loopy_tone_{index}_notes,loopy_tone_{index}_frames}},')
    lines += ['    {0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
    return unsupported, total_bytes


def compile_audio(declarations, project, port, header_path, source=None, disc=None, endian='>'):
    if port == 'vb':
        return _compile_vb_tones(declarations, project, header_path, source)
    if port == 'pcfx':
        return _compile_pcfx_tones(declarations, project, header_path, source, disc=bool(disc))
    if port == 'amiga':
        return _compile_amiga_tones(declarations, project, header_path, source, disc=bool(disc), endian=endian)
    if port == 'cd32':
        return _compile_amiga_tones(declarations, project, header_path, source, disc=bool(disc))
    if port == 'pippin':
        return _compile_frequency_tones(declarations, project, header_path, source,
                                        'Gp32Tone', 'gp32', disc=bool(disc), endian='>',
                                        wav_fallback=True)
    if port == 'gp32':
        return _compile_frequency_tones(declarations, project, header_path, source,
                                        'Gp32Tone', 'gp32', disc=bool(disc))
    if port == '3do':
        return _compile_3do_tones(declarations, project, header_path, source, disc=bool(disc))
    if port == 'cdi':
        return _compile_cdi_tones(declarations, project, header_path, source, disc=bool(disc))
    if port == 'playdate':
        return _compile_playdate_tones(declarations, project, header_path, source, disc=bool(disc))
    if port == 'ti99':
        return _compile_ti99_tones(declarations, project, header_path, source)
    if port == 'astrocade':
        return _compile_astrocade_tones(declarations, project, header_path, source)
    if port == 'coco':
        return _compile_coco_tones(declarations, project, header_path, source)
    if port == 'loopy':
        return _compile_loopy_tones(declarations, project, header_path, source)
    if port == 'pokemini':
        return _compile_pokemini_tones(declarations, project, header_path, source)
    if port == 'x68000':
        return _compile_x68000_tones(declarations, project, header_path, source, disc=bool(disc))
    if port in ('atarist', 'pc88'):
        return _compile_atarist_tones(declarations, project, header_path, source, port,
                                      disc=bool(disc), endian='<' if port == 'pc88' else '>')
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
        lines += ['    {0,0,0,0,0,0}', '};', '']
        if disc:
            cd_dir = project / 'cd'
            cd_dir.mkdir(parents=True, exist_ok=True)
            (cd_dir / 'AUDIO.BIN').write_bytes(wave_ram)
            (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='ascii')
            return unsupported, 65536
        lines[-1] = 'static const uint8_t fmtowns_wave_ram[65536] = {'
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
    external_audio = bool(disc) if disc is not None else (port in ('dreamcast', 'saturn'))
    if external_audio:
        hosted_io_ports = (
            'android', 'portmaster', 'xbox', 'psp',
            'switch', '3ds', 'vita', 'nds', 'ps3',
            'gamecube', 'wii', 'xbox360', 'msdos', 'wasm',
        )
        endian = '>' if port in ('ps3', 'gamecube', 'wii', 'xbox360', 'saturn') else '<'
        blob = bytearray()
        offsets = []
        for asset in assets:
            offsets.append(len(blob))
            blob.extend(struct.pack(endian + str(len(asset['samples'])) + 'h', *asset['samples']))
        if port == 'saturn':
            resources = project / 'cd' / 'ASSETS'
        elif port == 'ngage':
            resources = project / 'cd'
        elif port == 'nds':
            resources = project / 'nitrofiles' / 'ASSETS'
        else:
            resources = project / 'disc' / 'ASSETS'
        resources.mkdir(parents=True, exist_ok=True)
        (resources / 'AUDIO.BIN').write_bytes(blob)
        def audio_bindings():
            return [f'    console_pcm[{i}].samples = (const int16_t *)(console_disc_audio + {offset}u);' for i, offset in enumerate(offsets)]
        if port == 'ngage':
            lines += ['extern void *macondo_asset_alloc(unsigned size);',
                      'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                      'static unsigned char *console_disc_audio;',
                      f'#define CONSOLE_PCM_COUNT {len(assets)}', 'static ConsolePcm console_pcm[] = {']
            lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{len(a["samples"])},NULL}},' for a in assets)
            lines += ['    {0,0,0,0,NULL}', '};',
                      'static int console_disc_audio_init(void) {',
                      f'    unsigned size = {len(blob)}u;',
                      '    if (size == 0u) return 1;',
                      '    console_disc_audio = (unsigned char *)macondo_asset_alloc(size);',
                      '    if (!console_disc_audio) return 0;',
                      '    if (!macondo_asset_read_file("AUDIO.BIN", console_disc_audio, size)) { console_disc_audio = NULL; return 0; }']
            lines += audio_bindings()
            lines += ['    return 1;', '}', '']
            (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='utf-8')
            return unsupported, len(blob)
        if port in hosted_io_ports:
            lines += ['#include <stdio.h>', '#include <stdlib.h>',
                      'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                      'static unsigned char *console_disc_audio;',
                      f'#define CONSOLE_PCM_COUNT {len(assets)}', 'static ConsolePcm console_pcm[] = {']
            lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{len(a["samples"])},NULL}},' for a in assets)
            lines += ['    {0,0,0,0,NULL}', '};',
                      'static int console_disc_audio_init(void) {',
                      f'    size_t size = {len(blob)}u;',
                      '    if (size == 0u) return 1;',
                      '    console_disc_audio = (unsigned char *)malloc(size);',
                      '    if (!console_disc_audio) return 0;',
                      '    if (!macondo_asset_read_file("ASSETS/AUDIO.BIN", console_disc_audio, (unsigned)size)) { free(console_disc_audio); console_disc_audio = NULL; return 0; }']
            lines += audio_bindings()
            lines += ['    return 1;', '}', '']
            (project / 'game_console_audio.h').write_text('\n'.join(lines), encoding='utf-8')
            return unsupported, len(blob)
        lines += ['#include <stdio.h>', '#include <stdlib.h>',
                  '#ifdef MACONDO_NATIVE_PS2',
                  '#include <malloc.h>',
                  'extern int macondo_disc_read_file(const char *path, void *buffer, unsigned size);',
                  '#endif',
                  'static unsigned char *console_disc_audio;',
                  f'#define CONSOLE_PCM_COUNT {len(assets)}', 'static ConsolePcm console_pcm[] = {']
        lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{len(a["samples"])},NULL}},' for a in assets)
        lines += ['    {0,0,0,0,NULL}', '};']
        lines += ['#ifdef MACONDO_NATIVE_PS2',
                  'static int console_disc_audio_init(void) {',
                  f'    size_t size = {len(blob)}u;',
                  '    if (size == 0) return 1;',
                  '    size_t padded = (size + 2047u) & ~2047u;',
                  '    console_disc_audio = (unsigned char *)memalign(64, padded ? padded : 2048u);',
                  '    if (!console_disc_audio) return 0;',
                  '    if (!macondo_disc_read_file("\\\\ASSETS\\\\AUDIO.BIN;1", console_disc_audio, (unsigned)size)) { free(console_disc_audio); console_disc_audio = NULL; return 0; }']
        lines += audio_bindings()
        lines += ['    return 1;', '}',
                  '#elif defined(MACONDO_NATIVE_SATURN) || MACONDO_TARGET_PORT == 8',
                  'extern unsigned macondo_saturn_file_size(const char *name);',
                  'extern int macondo_saturn_read_range(const char *name, unsigned offset, void *buffer, unsigned size);',
                  'static int console_disc_audio_init(void) {',
                  f'    size_t size = {len(blob)}u;',
                  '    if (size == 0) return 1;',
                  f'    console_disc_audio = (unsigned char *)malloc({max(1, len(blob))}u);',
                  '    if (!console_disc_audio) return 0;',
                  f'    if (macondo_saturn_file_size("ASSETS/AUDIO.BIN") < size || !macondo_saturn_read_range("ASSETS/AUDIO.BIN", 0, console_disc_audio, (unsigned)size)) {{ free(console_disc_audio); console_disc_audio = NULL; return 0; }}']
        lines += audio_bindings()
        lines += ['    return 1;', '}',
                  '#else',
                  'static int console_disc_audio_init(void) {',
                  '    FILE *file = fopen("/cd/ASSETS/AUDIO.BIN", "rb");',
                  '    if (!file) return 0;',
                  f'    console_disc_audio = malloc({max(1, len(blob))}u);',
                  f'    if (!console_disc_audio || fread(console_disc_audio, 1, {len(blob)}u, file) != {len(blob)}u) {{ fclose(file); free(console_disc_audio); console_disc_audio = NULL; return 0; }}',
                  '    fclose(file);']
        lines += audio_bindings()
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
