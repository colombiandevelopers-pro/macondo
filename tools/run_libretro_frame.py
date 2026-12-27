#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Minimal headless libretro frontend used by the Wave-1/Wave-2 emulator checks.

It loads a core, runs a fixed number of frames without a window and writes the
last video frame as a PPM. ``--audio-wav`` also records the core's stereo output
so a port's sound can be checked in the same deterministic probe. This is
deliberately small: the project only needs a deterministic "did the ROM boot and
produce pixels/samples?" check, not a general frontend. The core must already be
present; see ``tools/fetch_console_emulators.py`` and the Wave-1 documentation.
"""
import argparse
import ctypes
import ctypes.util
import os
import struct
import sys
import time
import wave
from pathlib import Path

import emulator_paths

RETRO_ENVIRONMENT_SET_CAN_DUPE = 3
RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY = 9
RETRO_ENVIRONMENT_SET_PIXEL_FORMAT = 10
RETRO_ENVIRONMENT_GET_VARIABLE = 15
RETRO_ENVIRONMENT_SET_VARIABLES = 16
RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE = 17
RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME = 18
RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2 = 67
RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL = 68
RETRO_ENVIRONMENT_SET_CORE_OPTIONS_UPDATE_DISPLAY_CALLBACK = 69
RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY = 31
RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY = 30
RETRO_ENVIRONMENT_GET_USERNAME = 38
RETRO_ENVIRONMENT_GET_LANGUAGE = 39
RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE = 50
RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION = 52
RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION = 59
RETRO_ENVIRONMENT_GET_INPUT_MAX_USERS = 61
RETRO_ENVIRONMENT_GET_LOG_INTERFACE = 27
RETRO_ENVIRONMENT_GET_PERF_INTERFACE = 28
RETRO_ENVIRONMENT_GET_LED_INTERFACE = 47
RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL = 8
RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS = 11
RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO = 32
RETRO_ENVIRONMENT_SET_CONTROLLER_INFO = 35
RETRO_ENVIRONMENT_SET_GEOMETRY = 37
RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS = 42
RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE = 48
RETRO_ENVIRONMENT_GET_INPUT_BITMASKS = 51 | 0x10000  # (51 | RETRO_ENVIRONMENT_EXPERIMENTAL)
RETRO_DEVICE_ID_JOYPAD_MASK = 256

PIXEL_0RGB1555 = 0
PIXEL_XRGB8888 = 1
PIXEL_RGB565 = 2
RETRO_DEVICE_JOYPAD = 1
BUTTONS = {'B': 0, 'Y': 1, 'SELECT': 2, 'START': 3, 'UP': 4, 'DOWN': 5,
           'LEFT': 6, 'RIGHT': 7, 'A': 8, 'X': 9, 'L': 10, 'R': 11,
           'L2': 12, 'R2': 13, 'L3': 14, 'R3': 15}
DEFAULT_VALUE = ctypes.c_char_p(b'0')
CORE_VALUES = {
    'atari800_system': '800XL (64K)',
    'atari800_internalbasic': 'disabled',
    'atari800_ntscpal': 'NTSC',
    'atari800_os_xl': 'AltirraOS',
    'atari800_os_5200': 'AltirraOS',
    'atari800_resolution': '336x240',
    'atari800_artifacting_mode': 'none',
    'atari800_pokey_stereo': 'disabled',
    'atari800_opt2': 'none',
    'atari800_mosaic': 'disabled',
    'atari800_axlon': 'disabled',
    'atari800_axlon_shadow': 'disabled',
    'atari800_mapram': 'disabled',
    'atari800_cfg': 'disabled',
    'bluemsx_msxtype': 'MSX',
    'bluemsx_vdp_synctype': '60Hz',
    'bluemsx_ym2413_enable': 'disabled',
    'bluemsx_auto_rewind_cas': 'OFF',
    'lynx_pix_format': '32',
    'lynx_rot_screen': '0',
    'lynx_force_60hz': '0',
    'vecx_use_hw': 'Software',
    'parallel-n64-gfxplugin': 'angrylion',
    'parallel-n64-rspplugin': 'cxd4',
    'parallel-n64-cpucore': 'cached_interpreter',
    # PCEE2 (pcee2_libretro.dll) is the RetroArch core that renders Macondo
    # PS2 ELFs; LRPS2 (pcsx2_libretro.dll) returns black frames for homebrew.
    # The renderer value must match the core option enum exactly: 'Software'
    # is rejected and produces no video frames in the headless probe.
    'pcsx2_renderer': 'Software (SW)',
    'vice_vic20_memory_expansions': '24kB',
    'applewin_machine': 'Apple //e (enhanced)',
    # Hatari: deterministic headless Atari ST validation. Fast floppy keeps
    # boot-sector payload loads from dominating probe time, floppy/OSK sound
    # stays out of captured audio, and RetroPad Fire 2 emits Space (ENTER).
    'hatari_fast_floppy': 'enabled',
    'hatari_floppy_sound': 'disabled',
    'hatari_vkbd': 'disabled',
    'hatari_joystick_jump_fire2': 'disabled',
    # Quasi88: deterministic PC-8801mkIISR-class V2 machine at 8 MHz with an
    # OPNA board; disabling FDC wait keeps bootable .d88 probes fast.
    'q88_basic_mode': 'N88 V2',
    'q88_sub_cpu_mode': '0',
    'q88_cpu_clock': '8',
    'q88_sound_board': 'OPNA',
    'q88_use_fdc_wait': 'disabled',
    'q88_screen_size': 'full',
    'q88_pcg-8100': 'disabled',
    'q88_rumble': 'disabled',
    'q88_save_to_disk_image': 'disabled',
    # PUAE (Amiga): map RetroPad START to the joystick second-fire line
    # (POTGOR bit 14) so the native Amiga runtime can decode START as ENTER;
    # RetroPad B remains the primary fire (PRA bit 7).
    'puae_mapper_start': 'JOYSTICK_2ND_FIRE',
    # RPCS3: use the OpenGL renderer through our hidden WGL context; the
    # Vulkan-without-HW-context software readback path crashes on present.
    'rpcs3_renderer': 'opengl',
}


class RetroGameInfo(ctypes.Structure):
    _fields_ = [('path', ctypes.c_char_p), ('data', ctypes.c_void_p),
                ('size', ctypes.c_size_t), ('meta', ctypes.c_char_p)]


class RetroGameGeometry(ctypes.Structure):
    _fields_ = [('base_width', ctypes.c_uint), ('base_height', ctypes.c_uint),
                ('max_width', ctypes.c_uint), ('max_height', ctypes.c_uint),
                ('aspect_ratio', ctypes.c_float)]


class RetroSystemTiming(ctypes.Structure):
    _fields_ = [('fps', ctypes.c_double), ('sample_rate', ctypes.c_double)]


class RetroSystemAVInfo(ctypes.Structure):
    _fields_ = [('geometry', RetroGameGeometry), ('timing', RetroSystemTiming)]


class RetroVariable(ctypes.Structure):
    _fields_ = [('key', ctypes.c_char_p), ('value', ctypes.c_char_p)]


class RetroCoreOptionValue(ctypes.Structure):
    _fields_ = [('value', ctypes.c_char_p), ('label', ctypes.c_char_p)]


class RetroCoreOptionV2Definition(ctypes.Structure):
    _fields_ = [
        ('key', ctypes.c_char_p),
        ('desc', ctypes.c_char_p),
        ('desc_categorized', ctypes.c_char_p),
        ('info', ctypes.c_char_p),
        ('info_categorized', ctypes.c_char_p),
        ('category_key', ctypes.c_char_p),
        ('default_value', ctypes.c_char_p),
        ('values', RetroCoreOptionValue * 128),
    ]


class RetroCoreOptionsV2(ctypes.Structure):
    _fields_ = [('categories', ctypes.c_void_p),
                ('definitions', ctypes.POINTER(RetroCoreOptionV2Definition))]


class RetroCoreOptionsV2Intl(ctypes.Structure):
    _fields_ = [('us', ctypes.POINTER(RetroCoreOptionsV2)),
                ('local', ctypes.POINTER(RetroCoreOptionsV2))]


def _pixel_format(value, pixel_format):
    if pixel_format == PIXEL_XRGB8888:
        b, g, r = value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF
        return bytes((r, g, b))
    if pixel_format == PIXEL_RGB565:
        r, g, b = (value >> 11) & 0x1F, (value >> 5) & 0x3F, value & 0x1F
        return bytes((r * 255 // 31, g * 255 // 63, b * 255 // 31))
    r, g, b = (value >> 10) & 0x1F, (value >> 5) & 0x1F, value & 0x1F
    return bytes((r * 255 // 31, g * 255 // 31, b * 255 // 31))


def parse_press(specs):
    """Parse ``BUTTON:START-END`` ranges used by the deterministic probes."""
    ranges = []
    for spec in specs:
        try:
            name, span = spec.split(':', 1)
            start, end = span.split('-', 1)
            button = BUTTONS[name.upper()]
            ranges.append((button, int(start), int(end)))
        except (KeyError, ValueError) as error:
            raise ValueError(f'invalid --press value {spec!r}; use BUTTON:START-END') from error
    return ranges


def run(core_path, rom_path, frames, output, system_dir, verbose=False, presses=(),
        ram_dump=None, audio_wav=None, frame_delay_ms=0, wait_first_frame=False,
        save_ram_dump=None, save_ram_load=None, input_bitmasks=False):
    presses = parse_press(presses)
    core_path = str(Path(core_path).resolve())
    rom_path = str(Path(rom_path).resolve())
    system_dir = str(Path(system_dir).resolve())
    lib = ctypes.WinDLL(core_path)
    pixel_format = ctypes.c_int(PIXEL_0RGB1555)
    last = {'data': None, 'width': 0, 'height': 0, 'pitch': 0, 'frame': None, 'hw': False}
    hw_state = {'ctx': None, 'enabled': False, 'reset': None}
    system_bytes = system_dir.encode('utf-8')
    save_bytes = system_dir.encode('utf-8')
    value_cache = {}
    variable_defaults = {}
    runtime_options_pending = [True]

    ENV = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint, ctypes.c_void_p)
    VIDEO = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_size_t)
    AUDIO = ctypes.CFUNCTYPE(None, ctypes.c_int16, ctypes.c_int16)
    AUDIO_BATCH = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t)
    INPUT_POLL = ctypes.CFUNCTYPE(None)
    INPUT_STATE = ctypes.CFUNCTYPE(ctypes.c_int16, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint)
    LOG = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_char_p)

    def _noop_log(level, message):
        if verbose and message:
            try:
                print(f'[core {level}] {message.decode("utf-8", "replace").rstrip()}', file=sys.stderr)
            except Exception:
                pass

    log_cb = LOG(_noop_log)

    def environment(cmd, data):
        if verbose:
            print(f'env {cmd} data={data}', file=sys.stderr)
        if cmd == 14:
            # RETRO_ENVIRONMENT_SET_HW_RENDER: create a hidden Win32 WGL
            # context and advertise its frontend callbacks.  Cores such as
            # RPCS3 use it to draw straight into the OpenGL context instead
            # of their slow/fragile memory-readback present path.
            if os.name != 'nt' or not data:
                return False
            context_type = ctypes.c_uint.from_address(data).value
            if context_type not in (1, 3):  # OPENGL, OPENGL_CORE
                return False
            version_major = ctypes.c_uint.from_address(data + 36).value
            version_minor = ctypes.c_uint.from_address(data + 40).value
            if hw_state['ctx'] is None:
                try:
                    from libretro_wgl import HiddenWGLContext
                    core_profile = context_type == 3
                    if not core_profile:
                        version_major, version_minor = 2, 1
                    hw_state['ctx'] = HiddenWGLContext(
                        1280, 720, version_major, version_minor, core_profile=core_profile)
                except Exception as error:
                    if verbose:
                        print(f'HW_RENDER context creation failed: {error}', file=sys.stderr)
                    return False
            ctx = hw_state['ctx']
            reset_addr = ctypes.c_void_p.from_address(data + 8).value
            if reset_addr:
                hw_state['reset'] = reset_addr
            ctypes.c_size_t.from_address(data + 16).value = ctx.get_framebuffer_pointer()
            ctypes.c_void_p.from_address(data + 24).value = ctx.get_proc_address_pointer()
            hw_state['enabled'] = True
            if verbose:
                print(f'HW_RENDER accepted type={context_type} '
                      f'v{version_major}.{version_minor}', file=sys.stderr)
            return True
        if cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
            pixel_format.value = ctypes.cast(data, ctypes.POINTER(ctypes.c_int))[0]
            return True
        if cmd in (RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY, RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY):
            ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = ctypes.c_char_p(system_bytes)
            return True
        if cmd == RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = ctypes.c_char_p(save_bytes)
            return True
        if cmd == RETRO_ENVIRONMENT_SET_CAN_DUPE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_bool))[0] = True
            return True
        if cmd == RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
            return True
        if cmd == RETRO_ENVIRONMENT_SET_VARIABLES:
            arr = ctypes.cast(data, ctypes.POINTER(RetroVariable))
            i = 0
            while arr[i].key:
                key = arr[i].key.decode('utf-8', 'replace')
                spec = arr[i].value.decode('utf-8', 'replace') if arr[i].value else ''
                # Option specs look like "Description; default|other|...".
                _, _, options = spec.partition(';')
                if options:
                    variable_defaults.setdefault(key, options.split('|')[0].strip())
                if verbose:
                    print(f'  option {arr[i].key!r} = {arr[i].value!r}', file=sys.stderr)
                i += 1
            return True
        if cmd in (RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2,
                   RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL):
            if cmd == RETRO_ENVIRONMENT_SET_CORE_OPTIONS_V2_INTL:
                intl = ctypes.cast(data, ctypes.POINTER(RetroCoreOptionsV2Intl)).contents
                options = intl.us.contents if intl.us else None
            else:
                options = ctypes.cast(data, ctypes.POINTER(RetroCoreOptionsV2)).contents
            if options and options.definitions:
                definitions = options.definitions
                i = 0
                while definitions[i].key:
                    definition = definitions[i]
                    key = definition.key.decode('utf-8', 'replace')
                    default = (definition.default_value.decode('utf-8', 'replace')
                               if definition.default_value else '')
                    if default:
                        variable_defaults.setdefault(key, default)
                    if verbose:
                        allowed = []
                        value = 0
                        while value < 128 and definition.values[value].value:
                            allowed.append(definition.values[value].value.decode('utf-8', 'replace'))
                            value += 1
                        print(f'  option {key!r} default={default!r} values={allowed!r}',
                              file=sys.stderr)
                    i += 1
            return True
        if cmd == RETRO_ENVIRONMENT_SET_CORE_OPTIONS_UPDATE_DISPLAY_CALLBACK:
            return False
        if cmd == RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
            # Let cores that separate boot and runtime options (Hatari) apply
            # CORE_VALUES overrides once on the first frame.
            pending = runtime_options_pending[0]
            runtime_options_pending[0] = False
            ctypes.cast(data, ctypes.POINTER(ctypes.c_bool))[0] = pending
            return True
        if cmd == RETRO_ENVIRONMENT_GET_VARIABLE:
            var = ctypes.cast(data, ctypes.POINTER(RetroVariable)).contents
            key = var.key.decode('utf-8', 'replace') if var.key else ''
            value = CORE_VALUES.get(key) or variable_defaults.get(key) or '0'
            if verbose:
                print(f'  getvar {key!r} -> {value!r}', file=sys.stderr)
            if key not in value_cache:
                value_cache[key] = ctypes.c_char_p(value.encode('utf-8'))
            var.value = value_cache[key]
            return True
        if cmd == RETRO_ENVIRONMENT_GET_LANGUAGE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 0
            return True
        if cmd == RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 0
            return True
        if cmd == RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 0
            return True
        if cmd == RETRO_ENVIRONMENT_GET_INPUT_MAX_USERS:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_uint))[0] = 1
            return True
        if cmd == RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_float))[0] = 60.0
            return True
        if cmd == RETRO_ENVIRONMENT_GET_USERNAME:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_char_p))[0] = ctypes.c_char_p(b'macondo')
            return True
        if cmd == RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.cast(log_cb, ctypes.c_void_p)
            return True
        if cmd == RETRO_ENVIRONMENT_GET_PERF_INTERFACE:
            # No performance counters; report the interface as unavailable.
            return False
        if cmd in (RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL,
                   RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS,
                   RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO,
                   RETRO_ENVIRONMENT_SET_CONTROLLER_INFO,
                   RETRO_ENVIRONMENT_SET_GEOMETRY,
                   RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS):
            return True
        if cmd == RETRO_ENVIRONMENT_GET_LED_INTERFACE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_int))[0] = 0
            return True
        if cmd == RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
            ctypes.cast(data, ctypes.POINTER(ctypes.c_int))[0] = 3
            return True
        if cmd == RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
            # RetroArch answers True; some cores (Beetle PC-FX) only use the
            # correct button order on the bitmask path.
            return bool(input_bitmasks)
        return False

    def video(data, width, height, pitch):
        if hw_state['enabled']:
            # Hardware rendering: the pixels live in the current OpenGL
            # surface; they are read back once at the end of the probe.
            last.update(data=bool(data), width=width, height=height, pitch=0,
                        frame=None, hw=True)
            return
        if data:
            last.update(data=True, width=width, height=height, pitch=pitch,
                        frame=ctypes.string_at(data, pitch * height), hw=False)

    audio_samples = []

    def audio(l, r):
        audio_samples.extend((l, r))

    def audio_batch(data, count):
        audio_samples.extend(data[:count * 2])
        return count

    env_cb = ENV(environment)
    video_cb = VIDEO(video)
    audio_cb = AUDIO(audio)
    audio_batch_cb = AUDIO_BATCH(audio_batch)
    current_frame = [0]

    def input_state(port, device, index, ident):
        # Most cores pass the button in ``index`` and the player in ``id``;
        # mednafen_ngp polls the player in ``index`` and the button in ``id``.
        if port == 0 and device == RETRO_DEVICE_JOYPAD:
            if input_bitmasks and ident == RETRO_DEVICE_ID_JOYPAD_MASK:
                mask = 0
                for wanted, start, end in presses:
                    if start <= current_frame[0] < end:
                        mask |= 1 << wanted
                return mask
            button = ident if index == 0 else index
            for wanted, start, end in presses:
                if button == wanted and start <= current_frame[0] < end:
                    return 1
        return 0

    poll_cb = INPUT_POLL(lambda: None)
    state_cb = INPUT_STATE(input_state)

    lib.retro_set_environment.argtypes = [ENV]
    lib.retro_set_video_refresh.argtypes = [VIDEO]
    lib.retro_set_audio_sample.argtypes = [AUDIO]
    lib.retro_set_audio_sample_batch.argtypes = [AUDIO_BATCH]
    lib.retro_set_input_poll.argtypes = [INPUT_POLL]
    lib.retro_set_input_state.argtypes = [INPUT_STATE]
    if hasattr(lib, 'retro_set_controller_port_device'):
        lib.retro_set_controller_port_device.argtypes = [ctypes.c_uint, ctypes.c_uint]
        lib.retro_set_controller_port_device.restype = None
    lib.retro_init.argtypes = []
    lib.retro_load_game.argtypes = [ctypes.POINTER(RetroGameInfo)]
    lib.retro_load_game.restype = ctypes.c_bool
    lib.retro_get_system_av_info.argtypes = [ctypes.POINTER(RetroSystemAVInfo)]
    lib.retro_run.argtypes = []
    lib.retro_unload_game.argtypes = []
    lib.retro_deinit.argtypes = []
    lib.retro_set_environment(env_cb)
    lib.retro_set_video_refresh(video_cb)
    lib.retro_set_audio_sample(audio_cb)
    lib.retro_set_audio_sample_batch(audio_batch_cb)
    lib.retro_set_input_poll(poll_cb)
    lib.retro_set_input_state(state_cb)
    lib.retro_init()
    rom_bytes = Path(rom_path).read_bytes()
    rom_buffer = ctypes.create_string_buffer(rom_bytes, len(rom_bytes))
    info = RetroGameInfo(rom_path.encode('utf-8'), ctypes.cast(rom_buffer, ctypes.c_void_p),
                         len(rom_bytes), None)
    if not lib.retro_load_game(ctypes.byref(info)):
        lib.retro_deinit()
        raise RuntimeError('libretro core rejected the ROM or requires a missing system file')
    if save_ram_load:
        lib.retro_get_memory_data.restype = ctypes.c_void_p
        lib.retro_get_memory_data.argtypes = [ctypes.c_uint]
        lib.retro_get_memory_size.restype = ctypes.c_size_t
        lib.retro_get_memory_size.argtypes = [ctypes.c_uint]
        pointer = lib.retro_get_memory_data(0)  # RETRO_MEMORY_SAVE_RAM
        size = lib.retro_get_memory_size(0)
        data = Path(save_ram_load).read_bytes()[:size]
        if pointer and data:
            ctypes.memmove(pointer, data, len(data))
        print(f'{save_ram_load}: loaded {len(data)} of {size} bytes of save RAM', file=sys.stderr)
    if hw_state['enabled']:
        hw_state['ctx'].make_current()
        if hw_state['reset']:
            ctypes.CFUNCTYPE(None)(hw_state['reset'])()
        if verbose:
            print('HW_RENDER context_reset called', file=sys.stderr)
    # Some cores (e.g. Beetle PC-FX) leave input_type at NONE until the
    # frontend explicitly binds a joypad to each controller port.
    if hasattr(lib, 'retro_set_controller_port_device'):
        lib.retro_set_controller_port_device(0, RETRO_DEVICE_JOYPAD)
        lib.retro_set_controller_port_device(1, RETRO_DEVICE_JOYPAD)
    av = RetroSystemAVInfo()
    lib.retro_get_system_av_info(ctypes.byref(av))
    if wait_first_frame:
        # Async cores (RPCS3) boot on a worker thread: retro_run() returns
        # before the emulator has produced its first picture, so keep the
        # frontend alive until video arrives and only then start the frame
        # timeline used by --press ranges and captures.
        deadline = time.monotonic() + 30.0
        while last['frame'] is None and not last['hw'] and time.monotonic() < deadline:
            lib.retro_run()
            if last['frame'] is None and not last['hw']:
                time.sleep(0.01)
    for frame in range(frames):
        current_frame[0] = frame
        lib.retro_run()
        if frame_delay_ms > 0:
            time.sleep(frame_delay_ms / 1000.0)
        if verbose and frame % 60 == 0:
            print(f'frame {frame}', file=sys.stderr)
    if last['hw'] and hw_state['ctx'] is not None:
        ctx = hw_state['ctx']
        width = last['width'] or int(av.geometry.base_width) or 1280
        height = last['height'] or int(av.geometry.base_height) or 720
        if verbose:
            print(f'reading {width}x{height} OpenGL frame', file=sys.stderr)
        last['frame'] = ctx.read_bgrx(width, height)
        last['width'] = width
        last['height'] = height
        last['pitch'] = width * 4
        pixel_format.value = PIXEL_XRGB8888
    if ram_dump:
        lib.retro_get_memory_data.restype = ctypes.c_void_p
        lib.retro_get_memory_data.argtypes = [ctypes.c_uint]
        lib.retro_get_memory_size.restype = ctypes.c_size_t
        lib.retro_get_memory_size.argtypes = [ctypes.c_uint]
        pointer = lib.retro_get_memory_data(2)  # RETRO_MEMORY_SYSTEM_RAM
        size = lib.retro_get_memory_size(2)
        data = ctypes.string_at(pointer, size) if pointer and size else b''
        Path(ram_dump).write_bytes(data)
        print(f'{ram_dump}: dumped {len(data)} bytes of system RAM', file=sys.stderr)
    if save_ram_dump:
        lib.retro_get_memory_data.restype = ctypes.c_void_p
        lib.retro_get_memory_data.argtypes = [ctypes.c_uint]
        lib.retro_get_memory_size.restype = ctypes.c_size_t
        lib.retro_get_memory_size.argtypes = [ctypes.c_uint]
        pointer = lib.retro_get_memory_data(0)  # RETRO_MEMORY_SAVE_RAM
        size = lib.retro_get_memory_size(0)
        data = ctypes.string_at(pointer, size) if pointer and size else b''
        Path(save_ram_dump).write_bytes(data)
        print(f'{save_ram_dump}: dumped {len(data)} bytes of save RAM', file=sys.stderr)
    is_rpcs3 = 'rpcs3' in Path(core_path).name.lower()
    if not is_rpcs3:
        lib.retro_unload_game()
        lib.retro_deinit()
    peak = max((abs(sample) for sample in audio_samples), default=0)
    if audio_wav:
        sample_rate = int(round(av.timing.sample_rate)) or 44100
        with wave.open(str(audio_wav), 'wb') as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(sample_rate)
            stream.writeframes(struct.pack(f'<{len(audio_samples)}h', *audio_samples))
    if not last['frame']:
        raise RuntimeError('core produced no video frame')
    width, height, pitch = last['width'], last['height'], last['pitch']
    raw = last['frame']
    fmt = pixel_format.value
    bpp = 4 if fmt == PIXEL_XRGB8888 else 2
    lines = []
    nonblack = 0
    for y in range(height):
        row = raw[y * pitch:y * pitch + width * bpp]
        out = bytearray()
        for x in range(0, len(row), bpp):
            value = struct.unpack_from('<I' if bpp == 4 else '<H', row, x)[0]
            rgb = _pixel_format(value, fmt)
            out += rgb
            if rgb != b'\0\0\0':
                nonblack += 1
        lines.append(bytes(out))
    Path(output).write_bytes(b'P6\n%d %d\n255\n' % (width, height) + b''.join(lines))
    return width, height, nonblack, peak


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core')
    parser.add_argument('rom')
    parser.add_argument('output', type=Path)
    parser.add_argument('--frames', type=int, default=300)
    parser.add_argument('--system-dir', default=str(emulator_paths.system_dir()))
    parser.add_argument('--press', action='append', default=[], metavar='BUTTON:START-END',
                        help='hold a joypad button for a frame range (repeatable)')
    parser.add_argument('--verbose', action='store_true')
    parser.add_argument('--ram-dump', default=None, metavar='PATH',
                        help='write the last 2 KiB of system RAM to PATH')
    parser.add_argument('--save-ram-dump', default=None, metavar='PATH',
                        help='write the core save RAM (RETRO_MEMORY_SAVE_RAM) to PATH')
    parser.add_argument('--save-ram-load', default=None, metavar='PATH',
                        help='copy PATH into the core save RAM right after loading the game')
    parser.add_argument('--audio-wav', default=None, metavar='PATH',
                        help='write captured stereo audio to a WAV file')
    parser.add_argument('--frame-delay-ms', type=int, default=0,
                        help='sleep between retro_run calls (async cores such as rpcs3)')
    parser.add_argument('--wait-first-frame', action='store_true',
                        help='wait for the core to produce its first frame before starting frame 0')
    parser.add_argument('--core-option', action='append', default=[], metavar='KEY=VALUE',
                        help='override a core variable (e.g. bluemsx_msxtype=MSX2 - C-BIOS)')
    parser.add_argument('--input-bitmasks', action='store_true',
                        help='report RETRO_ENVIRONMENT_GET_INPUT_BITMASKS like RetroArch')
    args = parser.parse_args()
    for item in args.core_option:
        key, _, value = item.partition('=')
        CORE_VALUES[key.strip()] = value.strip()
    rom_path = Path(args.rom)
    if ('bluemsx' in Path(args.core).name.lower()
            and rom_path.suffix.lower() in ('.rom', '.mx1')
            and rom_path.is_file() and rom_path.stat().st_size > 32768
            and not any(opt.startswith('bluemsx_cartmapper=') for opt in args.core_option)):
        # blueMSX defaults to the Normal mapper for homebrew not in its database;
        # Macondo MSX ROMs larger than 32 KiB use the ASCII8 MegaROM layout.
        CORE_VALUES['bluemsx_cartmapper'] = 'ascii8'
    w, h, nonblack, peak = run(args.core, args.rom, args.frames, args.output, args.system_dir,
                               args.verbose, args.press, args.ram_dump, args.audio_wav,
                               args.frame_delay_ms, args.wait_first_frame, args.save_ram_dump,
                               args.save_ram_load, args.input_bitmasks)
    print(f'{args.output}: {w}x{h}, non-black pixels {nonblack}')
    if args.audio_wav:
        print(f'{args.audio_wav}: audio peak {peak}')
    if 'rpcs3' in Path(args.core).name.lower():
        # Skip Python/DLL teardown while RPCS3 worker threads are still alive
        # (the core access-violates during unload); frame/WAV are already on disk.
        sys.stdout.flush()
        sys.stderr.flush()
        if os.name == 'nt':
            import ctypes
            kernel32 = ctypes.WinDLL('kernel32')
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            kernel32.TerminateProcess(kernel32.GetCurrentProcess(), 0)
        os._exit(0)


if __name__ == '__main__':
    main()





