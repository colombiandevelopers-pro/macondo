# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Runtime profiles of the native export targets, in one table.

Each profile records the budget that the real exporter configures for the
console (entity slots, script array cells, logical view and camera, AOT
capabilities) plus the hardware sprite limits from ``maco_asset_pipeline``.

The table has three consumers:

* ``macorun --profile-spec`` (desktop VM) simulates the target while testing
  the game on the PC: same entity cap, view size, camera and frame rate.
* ``tools/maco_check.py`` runs the native AOT translator with the same
  capabilities as the exporter, without any console SDK.
* The Macondo IDE reads ``cfg/target_profiles.json`` (written by this module)
  to offer the profile selector.

``tools/test_target_profiles.py`` checks that the numbers still match the
exporters, so a change in one place cannot silently drift from the others.

    python tools/target_profiles.py --json cfg/target_profiles.json
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional

ROOT = Path(__file__).resolve().parent.parent
JSON_PATH = ROOT / 'cfg' / 'target_profiles.json'

# Native AOT capability sets, copied from the exporters that configure them.
SMALL_CAPS = frozenset({'text', 'tilemap', 'audio', 'fade', 'random'})
GBA_CAPS = frozenset({'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'script_map'})
GENESIS_CAPS = frozenset({'text', 'tilemap', 'audio', 'fade', 'random', 'strings', 'script_map'})
SNES_CAPS = frozenset({'text', 'tilemap', 'background', 'fade', 'save', 'audio', 'random', 'strings'})
PS1_CAPS = frozenset({'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background', 'strings', 'script_map'})
JAGUAR_CAPS = frozenset({'text', 'tilemap', 'audio', 'fade', 'random', 'strings'})
CONSOLE_CAPS = frozenset({'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'mode'})
CONSOLE_BG_CAPS = CONSOLE_CAPS | {'background', 'script_map'}
HIGH_RES_CAPS = CONSOLE_BG_CAPS | {'video'}

# Ports whose native runtime implements start_scroll/stop_scroll
# (examples/common/platform_caps.maco, MACO_SCROLL).
SCROLL_PORTS = frozenset({'dreamcast', 'saturn', 'n64', 'neogeo'})
# Ports that can edit a preloaded Tiled map (MACONDO_HAS_MAP_OVERLAY).
MAP_OVERLAY_PORTS = frozenset({'gb', 'nes', 'gbc', 'sms', 'gg', 'sg1000', 'coleco', 'msx', 'c64', 'wswan', 'zx', 'ngpc'})


@dataclass(frozen=True)
class TargetProfile:
    port: str
    label: str
    family: str              # '8-bit', '16-bit', '32-bit', '64-bit'
    entities: int            # MACO_MAX_ENTITIES of the native export
    array_cells: int         # max_array_cells passed to native_aot.generate
    view_w: int              # MACO_VIEW_W (script-space viewport)
    view_h: int              # MACO_VIEW_H
    cam_y: int               # MACO_CAM_Y (vertical crop of the 640x240 world)
    caps: FrozenSet[str]     # native_aot.generate capabilities
    hz: int = 60
    # Rough P-code instructions per frame before the console starts dropping
    # frames. A reference for the warning in macorun, not a measurement: the
    # AOT code is faster than one VM instruction each, so treat it as a ranking.
    ops_per_frame: int = 0
    sprites_per_line: int = 0    # 0 = no practical limit
    sprites_per_frame: int = 0
    hardware_view: Optional[str] = None
    notes: List[str] = field(default_factory=list)

    @property
    def bits(self) -> int:
        """MACONDO_PLATFORM_BITS of the port (platform_preprocessor.h)."""
        return int(self.family.split('-')[0])

    @property
    def scroll(self) -> bool:
        return self.port in SCROLL_PORTS

    @property
    def map_overlay(self) -> bool:
        return self.port in MAP_OVERLAY_PORTS

    @property
    def persistent_save(self) -> bool:
        return 'save' in self.caps

    def runtime_spec(self) -> str:
        """Compact argument for ``macorun --profile-spec``."""
        features = sorted(self.caps | ({'scroll'} if self.scroll else set()) |
                          ({'map_overlay'} if self.map_overlay else set()))
        return ';'.join([
            f'name={self.port}', f'entities={self.entities}', f'arrays={self.array_cells}',
            f'view={self.view_w}x{self.view_h}', f'cam_y={self.cam_y}', f'hz={self.hz}',
            f'spl={self.sprites_per_line}', f'sprites={self.sprites_per_frame}',
            f'ops={self.ops_per_frame}', 'features=' + ','.join(features)])

    def to_json(self) -> Dict:
        data = asdict(self)
        data['caps'] = sorted(self.caps)
        data['bits'] = self.bits
        data['scroll'] = self.scroll
        data['map_overlay'] = self.map_overlay
        data['persistent_save'] = self.persistent_save
        data['runtime_spec'] = self.runtime_spec()
        return data


def _hw(port: str):
    """Sprite limits from the asset pipeline's hardware table (if present)."""
    try:
        sys.path.insert(0, str(ROOT / 'tools'))
        from maco_asset_pipeline import PROFILES as HW
    except Exception:  # pragma: no cover - the pipeline is optional here
        return 0, 0
    profile = HW.get(port)
    if not profile:
        return 0, 0
    per_line = profile.sprites_per_line if profile.sprites_per_line < 128 else 0
    per_frame = profile.sprites_per_frame if profile.sprites_per_frame < 1024 else 0
    return per_line, per_frame


OPS_PER_FRAME = {'8-bit': 3000, '16-bit': 12000, '32-bit': 60000, '64-bit': 0}


def _p(port, label, family, entities, cells, view, cam_y, caps, hardware_view=None, notes=()):
    per_line, per_frame = _hw(port)
    return TargetProfile(port, label, family, entities, cells, view[0], view[1], cam_y,
                         frozenset(caps), ops_per_frame=OPS_PER_FRAME[family],
                         sprites_per_line=per_line,
                         sprites_per_frame=per_frame, hardware_view=hardware_view,
                         notes=list(notes))


_RAM_SAVE = 'save_var/restore_var solo guardan en RAM: se pierden al apagar.'
_NO_STRINGS = 'Sin funciones de cadena: usa textos literales y draw_var.'

PROFILES: Dict[str, TargetProfile] = {p.port: p for p in [
    # 8-bit -----------------------------------------------------------------
    _p('gb', 'Game Boy', '8-bit', 16, 64, (160, 144), 96, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, '4 tonos de gris; 3 colores opacos por tile 8x8.']),
    _p('gbc', 'Game Boy Color', '8-bit', 16, 64, (160, 144), 96, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, '3 colores opacos por tile 8x8.']),
    _p('nes', 'NES', '8-bit', 8, 64, (256, 240), 0, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, '3 colores opacos por sprite 8x8; NTSC.']),
    _p('sms', 'Master System', '8-bit', 16, 64, (256, 192), 48, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS]),
    _p('gg', 'Game Gear', '8-bit', 16, 64, (160, 144), 96, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS]),
    _p('pce', 'PC Engine', '8-bit', 16, 64, (256, 224), 16, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, 'HuCard sin bancos de 32 KiB.']),
    _p('sg1000', 'SG-1000', '8-bit', 8, 64, (256, 192), 48, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, 'TMS9918: 4 sprites por linea.']),
    _p('coleco', 'ColecoVision', '8-bit', 8, 64, (256, 192), 48, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, 'TMS9918: 4 sprites por linea.']),
    _p('msx', 'MSX', '8-bit', 8, 512, (256, 192), 48, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, 'TMS9918: 4 sprites por linea.']),
    _p('ngpc', 'Neo Geo Pocket Color', '8-bit', 16, 64, (160, 152), 88, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS]),
    # 16-bit ----------------------------------------------------------------
    _p('wswan', 'WonderSwan Color', '16-bit', 16, 1024, (224, 144), 96, SMALL_CAPS,
       notes=[_RAM_SAVE, _NO_STRINGS, '2 planos HW y 128 entradas OAM.']),
    _p('genesis', 'Mega Drive / Genesis', '16-bit', 32, 1024, (320, 224), 16, GENESIS_CAPS,
       notes=[_RAM_SAVE, 'Sin draw_background ni start_scroll.']),
    _p('snes', 'Super Nintendo', '16-bit', 32, 4096, (320, 240), 0, SNES_CAPS,
       hardware_view='256x224',
       notes=['Mapas Tiled estaticos: sin map_create/map_generate.', 'Sin start_scroll.']),
    _p('neogeo', 'Neo Geo AES/MVS', '16-bit', 32, 512, (320, 240), 0, CONSOLE_CAPS,
       hardware_view='320x224', notes=['Sin draw_background.']),
    # 32-bit ----------------------------------------------------------------
    _p('gba', 'Game Boy Advance', '32-bit', 32, 4096, (240, 160), 80, GBA_CAPS,
       notes=['Sin draw_background ni start_scroll.']),
    _p('ps1', 'PlayStation', '32-bit', 80, 4096, (320, 240), 0, PS1_CAPS,
       notes=['Sin start_scroll/stop_scroll.']),
    _p('saturn', 'Sega Saturn', '32-bit', 32, 4096, (320, 240), 0, CONSOLE_BG_CAPS),
    _p('jaguar', 'Atari Jaguar', '32-bit', 32, 4096, (320, 240), 0, JAGUAR_CAPS,
       notes=[_RAM_SAVE, 'Sin draw_background ni start_scroll.']),
    _p('msdos', 'MS-DOS', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('wasm', 'WebAssembly', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('gamecube', 'GameCube', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('wii', 'Wii', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('nds', 'Nintendo DS', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('3ds', 'Nintendo 3DS', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('psp', 'PlayStation Portable', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('xbox', 'Xbox', '32-bit', 100, 4096, (320, 240), 0, HIGH_RES_CAPS),
    # 64-bit and later --------------------------------------------------------
    _p('n64', 'Nintendo 64', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('dreamcast', 'Dreamcast', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS,
       hardware_view='640x480 (escalado x2)'),
    _p('ps3', 'PlayStation 3', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('portmaster', 'PortMaster', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('switch', 'Nintendo Switch', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('ps2', 'PlayStation 2', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('android', 'Android', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
    _p('xbox360', 'Xbox 360', '64-bit', 200, 4096, (320, 240), 0, HIGH_RES_CAPS),
]}

FAMILIES = ['8-bit', '16-bit', '32-bit', '64-bit']


def get(port: str) -> TargetProfile:
    try:
        return PROFILES[port]
    except KeyError:
        raise KeyError(f'no runtime profile for port {port!r}; known: {", ".join(PROFILES)}') from None


def document() -> Dict:
    return {
        'generated_by': 'tools/target_profiles.py',
        'families': FAMILIES,
        'profiles': [PROFILES[p].to_json() for p in PROFILES],
    }


def write_json(path: Path = JSON_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--json', type=Path, nargs='?', const=JSON_PATH,
                        help='write the IDE profile table (default cfg/target_profiles.json)')
    parser.add_argument('--spec', metavar='PORT', help='print the macorun --profile-spec of PORT')
    args = parser.parse_args(argv)
    if args.spec:
        print(get(args.spec).runtime_spec())
        return 0
    if args.json:
        write_json(args.json)
        print(f'Wrote {args.json} ({len(PROFILES)} profiles)')
        return 0
    for family in FAMILIES:
        print(family)
        for profile in PROFILES.values():
            if profile.family == family:
                print(f'  {profile.port:10s} {profile.label:24s} ent={profile.entities:<3d} '
                      f'arr={profile.array_cells:<5d} view={profile.view_w}x{profile.view_h} '
                      f'cam_y={profile.cam_y:<3d} spl={profile.sprites_per_line}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
