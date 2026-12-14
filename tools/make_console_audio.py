# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert PCM WAV declarations to target-endian ROM sample arrays."""
import os
import struct
import wave
from pathlib import Path

from audio_decode import pcm_source


def compile_audio(declarations, project, port, header_path):
    try:
        header_include = os.path.relpath(header_path, project).replace('\\', '/')
    except ValueError:
        header_include = Path(header_path).as_posix()
    assets, unsupported = [], []
    for ident, kind, path in declarations:
        if kind not in (2, 6):
            continue
        if port not in ('n64', 'dreamcast', 'saturn', 'jaguar', 'neogeo', 'msdos', 'portmaster', 'wasm',
                        'gamecube', 'wii', 'nds', '3ds', 'switch', 'ps2', 'psp', 'xbox', 'android'):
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
    if port=='neogeo':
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
    if port == 'dreamcast':
        blob = bytearray()
        offsets = []
        for asset in assets:
            offsets.append(len(blob))
            blob.extend(struct.pack('<' + str(len(asset['samples'])) + 'h', *asset['samples']))
        resources = project / 'disc/ASSETS'
        resources.mkdir(parents=True, exist_ok=True)
        (resources / 'AUDIO.BIN').write_bytes(blob)
        lines += ['#include <stdio.h>', '#include <stdlib.h>',
                  'static unsigned char *console_disc_audio;',
                  f'#define CONSOLE_PCM_COUNT {len(assets)}', 'static ConsolePcm console_pcm[] = {']
        lines.extend(f'    {{{a["id"]},{a["type"]},{a["rate"]},{len(a["samples"])},NULL}},' for a in assets)
        lines += ['    {0,0,0,0,NULL}', '};',
                  'static int console_disc_audio_init(void) {',
                  '    FILE *file = fopen("/cd/ASSETS/AUDIO.BIN", "rb");',
                  '    if (!file) return 0;',
                  f'    console_disc_audio = malloc({max(1, len(blob))}u);',
                  f'    if (!console_disc_audio || fread(console_disc_audio, 1, {len(blob)}u, file) != {len(blob)}u) {{ fclose(file); free(console_disc_audio); console_disc_audio = NULL; return 0; }}',
                  '    fclose(file);']
        lines += [f'    console_pcm[{i}].samples = (const int16_t *)(console_disc_audio + {offset}u);' for i, offset in enumerate(offsets)]
        lines += ['    return 1;', '}', '']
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
