# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Create a MIL-CD Audio/Data CDI from a KallistiOS ELF and local tools."""
import binascii
import os
from pathlib import Path
import shutil
import struct
import tempfile


def make_ip(template,title='MACONDO GAME'):
    if len(template)!=32768:
        raise ValueError('Dreamcast bootstrap template must be exactly 32768 bytes')
    data=bytearray(template)
    fields=((0,16,'SEGA SEGAKATANA'),(16,16,'SEGA ENTERPRISES'),(32,16,'0000 CD-ROM1/1'),
            (48,8,'JUE'),(56,8,'E000F10'),(64,10,'T-MACO'),(74,6,'V1.000'),(80,16,'20261203'),
            (96,16,'1ST_READ.BIN'),(112,16,'Macondo'),(128,128,title))
    for offset,length,value in fields:
        encoded=value.encode('ascii','replace')[:length]
        if any(c<32 for c in encoded): raise ValueError('Control character in Dreamcast bootstrap field')
        data[offset:offset+length]=encoded.ljust(length,b' ')
    data[32:36]=f'{binascii.crc_hqx(data[64:80],0xffff):04X}'.encode('ascii')
    return bytes(data)


def validate_cdi(path):
    path=Path(path)
    if path.stat().st_size<32768:
        raise ValueError('CDI output is truncated')
    with path.open('rb') as file:
        file.seek(-8,2); version,offset=struct.unpack('<II',file.read(8))
    if version not in (0x80000004,0x80000005,0x80000006) or not 0<offset<path.stat().st_size:
        raise ValueError('CDI output has no supported DiscJuggler footer')
    data=path.read_bytes()
    if b'SEGA SEGAKATANA' not in data or b'CD001' not in data or b'1ST_READ.BIN' not in data:
        raise ValueError('CDI output is missing bootstrap/ISO boot records')
    if b'GRAPHICS.BIN' not in data or b'AUDIO.BIN' not in data:
        raise ValueError('CDI output is missing its external resource files')


def build(config,project,run,title):
    kos=config.directory('kallistios','.toolchain/console-ports/dreamcast','Makefile.rules')
    suffix='.exe' if config.host=='windows' else ''
    objcopy=config.tool('dreamcast_objcopy','.toolchain/console-ports/sh4-toolchain/sh-elf/bin/sh-elf-objcopy'+suffix if config.host=='windows' else 'sh-elf-objcopy')
    tools=config.root/'.toolchain/console-ports/dc-tools'
    tools.mkdir(parents=True,exist_ok=True)
    scramble=tools/('scramble'+suffix)
    if config.value('dreamcast_scramble'):
        scramble=Path(config.tool('dreamcast_scramble','scramble'))
    elif not scramble.is_file():
        cc=config.tool('native_cc','.toolchain/mingw/mingw64/bin/gcc.exe' if config.host=='windows' else 'cc')
        run([cc,'-O2',kos/'utils/scramble/scramble.c','-o',scramble],config.root)
    cdi=config.tool('cdi4dc','.toolchain/console-ports/img4dc/bin/cdi4dc.exe' if config.host=='windows' else 'cdi4dc')
    xorriso=config.tool('xorrisofs','.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe' if config.host=='windows' else 'xorrisofs')
    template=config.path_value('dreamcast_ip_template',str(kos/'utils/makeip/rsrc/templates/ip.tmpl'))
    with tempfile.TemporaryDirectory(prefix='.milcd-',dir=project) as name:
        stage=Path(name)
        resources = project / 'disc'
        if not (resources / 'ASSETS/GRAPHICS.BIN').is_file() or not (resources / 'ASSETS/AUDIO.BIN').is_file():
            raise ValueError('Dreamcast disc resources are missing; rebuild the project first')
        shutil.copytree(resources, stage / 'disc')
        run([objcopy,'-O','binary',project/'macondo.elf',stage/'program.bin'],project)
        run([scramble,stage/'program.bin',stage/'disc/1ST_READ.BIN'],project)
        (stage/'IP.BIN').write_bytes(make_ip(template.read_bytes(),title))
        license_file=kos/'utils/makeip/LICENSE'
        if license_file.is_file(): shutil.copy2(license_file,stage/'disc/BOOTLIC.TXT')
        # Relative paths are intentional: packaged MSYS xorriso can otherwise
        # misinterpret native Windows drive colons as graft-point syntax.
        run([xorriso,'--norock','-l','-C','0,11702','-V','MACONDO','-G','IP.BIN','-o','game.iso','disc'],stage)
        run([cdi,'game.iso','game.cdi'],stage)
        validate_cdi(stage/'game.cdi')
        output=project/'macondo.cdi'
        staged=output.with_suffix('.cdi.partial')
        if staged.exists(): staged.unlink()
        with staged.open('wb') as destination:
            with (stage/'game.cdi').open('rb') as source:
                shutil.copyfileobj(source,destination)
        os.replace(staged,output)
    return output
