#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise native Jaguar bit-expansion fades, unaligned blits and flip clipping."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

import emulator_paths
from build_port import Config
from build_console_ports import prepare, build_m68k
from make_platform_animations import write_bmp


def run_probes(config):
    root=config.root
    folder=root/'build/exports/console-validation/jaguar-hardware'
    marker=folder/'.macondo-probes'
    if folder.exists() and any(folder.iterdir()) and not marker.exists():
        raise ValueError(f'Unmanaged probe directory: {folder}')
    folder.mkdir(parents=True,exist_ok=True); marker.write_text(str(root))
    source=folder/'white.maco'; bitmap=folder/'white.bmp'; pcode=folder/'white.pcode'
    write_bmp(bitmap,[[(255,255,255)]*320 for _ in range(200)])
    source.write_text('ASSET sprite 1 "'+bitmap.relative_to(root).as_posix()+'";\nWORLD {\n draw_background(1);\n}\n')
    compiler=root/('macoc.exe' if config.host=='windows' else 'macoc')
    result=subprocess.run([str(compiler),'--port','jaguar',str(source),str(pcode)],cwd=root,capture_output=True,text=True)
    if result.returncode: raise ValueError(result.stdout+result.stderr)
    core=emulator_paths.core_path('virtualjaguar_libretro.dll')
    harness=root/'build/console_headless.exe'
    if not core.is_file(): raise ValueError(f'Missing Virtual Jaguar core: {core}. Install it in RetroArch or set retroarch_cores in maco.config.')
    cc=config.tool('native_cc','.toolchain/mingw/mingw64/bin/gcc.exe')
    subprocess.run([cc,'-O2','-Wall','-Wextra','-std=c99',str(root/'tools/console_headless.c'),'-o',str(harness)],check=True,cwd=root)
    report={}
    for mode,expected in [(0,32000),(1,8000),(2,117)]:
        project=folder/f'mode-{mode}.project'
        prepare(config,'jaguar',source,pcode,project)
        (project/'src/main.c').write_text(f'#define JAG_VIDEO_PROBE_MODE {mode}\n#include "'+(root/'tools/console_jaguar_video_probe.c').as_posix()+'"\n')
        logfile=folder/f'mode-{mode}-build.log'
        def native_run(argv,cwd,env=None):
            result=subprocess.run([str(x) for x in argv],cwd=cwd,env=env,capture_output=True,text=True)
            with logfile.open('a',encoding='utf-8') as log:
                log.write('+ '+subprocess.list2cmdline([str(x) for x in argv])+'\n'+result.stdout+result.stderr+'\n')
            if result.returncode: raise ValueError(f'Probe build failed; see {logfile}')
        logfile.write_text('',encoding='utf-8')
        image=build_m68k(config,'jaguar',project,native_run)
        frame=folder/f'mode-{mode}.ppm'
        result=subprocess.run([str(harness),str(core),str(image),str(frame),'360'],cwd=root,capture_output=True,text=True)
        (folder/f'mode-{mode}.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        match=re.search(r'nonblack=(\d+)',result.stdout)
        actual=int(match.group(1)) if match else -1
        report[str(mode)]={'returncode':0 if result.returncode==0 and actual==expected else 1,
                           'expected_pixels':expected,'actual_pixels':actual,'frames':360}
        if frame.exists():
            from console_frame import convert
            convert(frame,frame.with_suffix('.png'))
        print(f'Jaguar probe {mode}: {actual}/{expected}',flush=True)
    (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=Path(__file__).resolve().parent.parent/'maco.config')
    args=parser.parse_args()
    result=run_probes(Config(args.config))
    sys.exit(1 if any(item['returncode'] for item in result.values()) else 0)
