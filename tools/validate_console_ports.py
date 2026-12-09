#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Reproducible cross-build and optional software-emulator smoke report.

This does not certify complete ports or physical hardware. SDKs/cores must
already be installed locally; no download or global installation is implicit.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys

import emulator_paths
from build_port import Config
from make_platform_animations import write_bmp


OUTPUTS = {'dreamcast':'platform-dreamcast.elf', 'saturn':'platform-saturn.cue',
           'n64':'platform-n64.z64', 'jaguar':'platform-jaguar.cof', 'neogeo':'macondo.zip'}


def check_smoke(record, kind):
    pattern = r'audio_nonzero=[1-9][0-9]*' if kind == 'audio' else r'nonblack=64000(?: |$)'
    if not any(re.search(pattern, line) for line in record['metrics']):
        message = 'No nonzero PCM audio observed' if kind == 'audio' else 'Jaguar raster probe did not cover the expected 320x200 pixels'
        record.update(returncode=1, error=message)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=Path(__file__).resolve().parent.parent/'maco.config')
    parser.add_argument('--native',action='store_true')
    parser.add_argument('--emulators',action='store_true')
    args = parser.parse_args()
    if not args.native and not args.emulators:
        parser.error('Choose --native and/or --emulators')
    config = Config(args.config)
    root = config.root
    build = root/'build/exports'
    report_dir = build/'console-validation'
    marker = report_dir/'.macondo-validation'
    if report_dir.exists() and any(report_dir.iterdir()) and not marker.is_file():
        raise ValueError(f'Refusing to overwrite an unmanaged report directory: {report_dir}')
    report_dir.mkdir(parents=True,exist_ok=True)
    marker.write_text(str(root)+'\n',encoding='utf-8')
    compiler = root/('macoc.exe' if config.host=='windows' else 'macoc')
    report = {'hardware_tested':False, 'complete_ports':False, 'native_builds':{},'emulator_smoke_checks':{},
              'open_work':['Full gameplay certification','Full physical-hardware validation',
                           'Dreamcast Saturn Neo Geo system-level emulator edge cases']}
    def command(name, argv, timeout=300):
        result = subprocess.run([str(x) for x in argv],cwd=root,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
        text = result.stdout+'\n'+result.stderr
        log = report_dir/(name+'.log')
        log.write_text(text,encoding='utf-8')
        print(f'{name}: exit {result.returncode}',flush=True)
        return {'returncode':result.returncode,'log':str(log.relative_to(root)),
                'warnings':[line for line in text.splitlines() if line.startswith('Warning:')],
                'metrics':[line for line in text.splitlines() if line.startswith('frames=')]}
    if args.native:
        for port, filename in OUTPUTS.items():
            output = build/filename
            record = command('build-'+port,[compiler,'--port',port,root/'examples/platform/platform_game.maco',output])
            if record['returncode']==0 and output.is_file():
                record.update(output=str(output.relative_to(root)),bytes=output.stat().st_size,
                              sha256=hashlib.sha256(output.read_bytes()).hexdigest())
                if port in ('saturn','neogeo'):
                    companion = output.with_suffix('.iso' if port=='saturn' else '.xml')
                    if not companion.is_file():
                        record.update(returncode=1,error=f'Missing output companion: {companion}')
                    else:
                        record['companion']={'output':str(companion.relative_to(root)), 'bytes':companion.stat().st_size,
                                             'sha256':hashlib.sha256(companion.read_bytes()).hexdigest()}
            report['native_builds'][port]=record
    if args.emulators:
        cc = config.tool('native_cc','.toolchain/mingw/mingw64/bin/gcc.exe' if config.host=='windows' else 'cc')
        harness = report_dir/('console_headless.exe' if config.host=='windows' else 'console_headless')
        compile_record = command('compile-headless',[cc,'-O2','-Wall','-Wextra','-std=c99',root/'tools/console_headless.c','-o',harness])
        report['emulator_smoke_checks']['harness']=compile_record
        n64 = emulator_paths.core_path('parallel_n64_libretro')
        jaguar = emulator_paths.core_path('virtualjaguar_libretro')
        for name, core in [('n64-core',n64),('jaguar-core',jaguar)]:
            if not core.is_file():
                report['emulator_smoke_checks'][name]={'returncode':1,'error':f'Missing emulator core: {core}'}
        if compile_record['returncode']==0:
            audio_rom = report_dir/'audio-n64.z64'
            record = command('build-audio-n64',[compiler,'--port','n64',root/'examples/console_audio_smoke/main.maco',audio_rom])
            report['emulator_smoke_checks']['audio-build']=record
            if record['returncode']==0 and n64.is_file():
                frame = report_dir/'n64-audio.ppm'
                audio_record=command('run-audio-n64',[harness,n64,audio_rom,frame,'360'])
                report['emulator_smoke_checks']['n64-audio']=check_smoke(audio_record,'audio')
                if frame.exists():
                    from console_frame import convert
                    convert(frame,frame.with_suffix('.png'))
            probe_image = report_dir/'raster.bmp'
            write_bmp(probe_image,[[(y%32*8,x%32*8,128) for x in range(320)] for y in range(200)])
            probe = report_dir/'raster.maco'
            probe.write_text('ASSET sprite 1 "'+probe_image.relative_to(root).as_posix()+'";\nWORLD {\n    draw_background(1);\n}\n',encoding='utf-8')
            probe_rom = report_dir/'raster.cof'
            record = command('build-raster-jaguar',[compiler,'--port','jaguar',probe,probe_rom])
            report['emulator_smoke_checks']['raster-build']=record
            if record['returncode']==0 and jaguar.is_file():
                frame = report_dir/'jaguar-raster.ppm'
                raster_record=command('run-raster-jaguar',[harness,jaguar,probe_rom,frame,'360'])
                report['emulator_smoke_checks']['jaguar-raster']=check_smoke(raster_record,'raster')
                if frame.exists():
                    from console_frame import convert
                    convert(frame,frame.with_suffix('.png'))
    (report_dir/'report.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(f'Report: {report_dir / "report.json"}')
    records = list(report['native_builds'].values())+list(report['emulator_smoke_checks'].values())
    return 1 if any(record['returncode'] for record in records) else 0


if __name__=='__main__':
    sys.exit(main())
