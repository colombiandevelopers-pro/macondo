# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate the original chiptune example bank shipped with Macondo.

The bank contains 50 short music loops and 50 short sound effects.  Everything
is written as plain ``.m8t`` tone lists so it can be used by every low-resource
8/16-bit port without extra decoders.  Run from the repository root:

    python tools/m8t/generate_example_assets.py

The generator is deterministic: running it again produces byte-identical files.
"""
from __future__ import annotations

import hashlib
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from m8t_core import (  # noqa: E402
    compress_notes,
    describe_notes,
    fold_frequency,
    format_m8t,
    midi_to_hz,
    total_seconds,
)

MUSIC_DIR = ROOT / "assets" / "music" / "chiptune"
SOUND_DIR = ROOT / "assets" / "sounds" / "chiptune"

SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11],
    "minor": [0, 2, 3, 5, 7, 8, 10],
    "dorian": [0, 2, 3, 5, 7, 9, 10],
    "phrygian": [0, 1, 3, 5, 7, 8, 10],
    "lydian": [0, 2, 4, 6, 7, 9, 11],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10],
    "harmonic_minor": [0, 2, 3, 5, 7, 8, 11],
    "penta_major": [0, 2, 4, 7, 9],
    "penta_minor": [0, 3, 5, 7, 10],
    "blues": [0, 3, 5, 6, 7, 10],
}

# One bar of 16 sixteenth-note units.
RHYTHMS = {
    "steady": [2, 2, 2, 2, 2, 2, 2, 2],
    "straight": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    "bounce": [2, 2, 1, 1, 2, 2, 1, 1, 2, 2],
    "march": [2, 1, 1, 2, 1, 1, 2, 2, 2, 2],
    "swing": [1, 2, 1, 2, 1, 1, 2, 1, 2, 3],
    "long": [4, 2, 2, 4, 2, 2],
    "fanfare": [2, 2, 4, 2, 2, 4],
    "pulse": [1, 1, 2, 2, 1, 1, 2, 2, 1, 1, 2],
    "skip": [1, 1, 2, 1, 1, 2, 1, 1, 2, 2, 2],
    "drag": [6, 2, 4, 4],
    "moto": [2, 2, 2, 1, 1, 2, 2, 2, 1, 1],
    "shuffle": [3, 1, 3, 1, 2, 2, 2, 2],
    "tick": [1, 1, 1, 1, 2, 2, 1, 1, 1, 1, 2, 2],
}

# name, tonic MIDI, scale, chord progression, BPM, rhythm, start degree, seed, rests
MUSIC_SPECS = [
    ("sunken_city_return", 53, "dorian", [0, 5, 3, 4], 78, "drag", 7, 101, True),
    ("nocturne_of_the_clocktower", 55, "harmonic_minor", [0, 3, 6, 4], 92, "tick", 6, 102, False),
    ("crystal_mines", 57, "lydian", [0, 4, 5, 2], 118, "steady", 8, 103, False),
    ("ember_colossus", 50, "phrygian", [0, 1, 6, 4], 164, "moto", 7, 104, False),
    ("mosswalker_trail", 60, "major", [0, 5, 3, 4], 108, "shuffle", 7, 105, False),
    ("chrome_district", 62, "mixolydian", [0, 4, 5, 2], 126, "bounce", 9, 106, False),
    ("last_ferryman", 52, "minor", [0, 3, 5, 1], 84, "long", 6, 107, True),
    ("red_sands_chase", 55, "phrygian", [0, 6, 2, 5], 154, "march", 8, 108, False),
    ("glacier_ghosts", 57, "major", [0, 4, 5, 3], 88, "long", 10, 109, True),
    ("violet_market", 64, "penta_major", [0, 3, 4, 1], 132, "shuffle", 7, 110, False),
    ("witchwood_riddle", 53, "phrygian", [0, 1, 5, 6], 96, "drag", 6, 111, False),
    ("turbo_canyon", 67, "major", [0, 4, 5, 3], 172, "moto", 9, 112, False),
    ("temple_of_silence", 48, "dorian", [0, 5, 2, 3], 76, "drag", 7, 113, True),
    ("orbiting_sentinel", 60, "lydian", [0, 2, 5, 4], 110, "tick", 11, 114, False),
    ("ink_stained_lullaby", 58, "minor", [0, 5, 3, 4], 70, "long", 9, 115, True),
    ("coastal_raid", 55, "dorian", [0, 5, 1, 4], 138, "march", 7, 116, False),
    ("kingdom_without_dawn", 50, "harmonic_minor", [0, 3, 6, 5], 82, "drag", 6, 117, False),
    ("mecha_garden", 62, "lydian", [0, 4, 2, 5], 120, "tick", 8, 118, False),
    ("festival_of_kites", 65, "major", [0, 4, 5, 3], 148, "fanfare", 9, 119, False),
    ("rainy_neon_crosswalk", 57, "dorian", [0, 3, 5, 4], 102, "shuffle", 8, 120, False),
    ("the_iron_witch", 54, "harmonic_minor", [0, 5, 1, 6], 158, "moto", 7, 121, False),
    ("foxglove_forest", 60, "lydian", [0, 3, 4, 1], 114, "bounce", 7, 122, False),
    ("desert_monastery", 53, "phrygian", [0, 1, 5, 3], 90, "long", 7, 123, True),
    ("moonlit_cathedral", 55, "minor", [0, 5, 3, 6], 68, "drag", 6, 124, True),
    ("asteroid_bounty", 58, "mixolydian", [0, 5, 2, 4], 146, "moto", 10, 125, False),
    ("garden_of_gears", 64, "penta_major", [0, 4, 2, 5], 124, "tick", 7, 126, False),
    ("phantom_stage", 57, "minor", [0, 2, 5, 4], 98, "swing", 8, 127, False),
    ("wildflower_checkpoint", 62, "major", [0, 5, 3, 4], 128, "steady", 9, 128, False),
    ("signal_lost_below", 50, "harmonic_minor", [0, 6, 1, 3], 72, "long", 5, 129, True),
    ("samurai_bamboo_dawn", 57, "penta_minor", [0, 3, 5, 2], 104, "march", 8, 130, False),
    ("marshmallow_mayhem", 67, "mixolydian", [0, 4, 5, 2], 176, "swing", 10, 131, False),
    ("cursed_orchestra", 52, "harmonic_minor", [0, 3, 5, 6], 112, "tick", 6, 132, False),
    ("harbor_of_two_moons", 55, "dorian", [0, 5, 3, 4], 94, "long", 7, 133, True),
    ("thunderwheel_arena", 53, "phrygian", [0, 5, 1, 6], 168, "moto", 8, 134, False),
    ("robot_kingdom_parade", 64, "major", [0, 4, 5, 2], 142, "march", 9, 135, False),
    ("undersea_archives", 56, "dorian", [0, 2, 5, 3], 80, "drag", 7, 136, True),
    ("velvet_vampire_vault", 54, "minor", [0, 3, 6, 4], 116, "swing", 6, 137, False),
    ("snowbound_signal", 60, "lydian", [0, 4, 5, 2], 86, "long", 9, 138, True),
    ("pirate_comet", 57, "mixolydian", [0, 5, 1, 4], 136, "bounce", 8, 139, False),
    ("shadow_boxer_round", 52, "minor", [0, 5, 3, 6], 150, "moto", 7, 140, False),
    ("library_of_falling_stars", 58, "lydian", [0, 2, 5, 3], 74, "drag", 9, 141, True),
    ("firefly_canals", 62, "major", [0, 4, 5, 1], 98, "shuffle", 7, 142, False),
    ("the_tiny_dragon", 60, "penta_major", [0, 3, 4, 5], 128, "bounce", 8, 143, False),
    ("eclipse_of_iris", 50, "harmonic_minor", [0, 1, 5, 6], 62, "drag", 6, 144, True),
    ("alpine_airship", 64, "major", [0, 5, 2, 4], 124, "march", 9, 145, False),
    ("labyrinth_of_mercury", 53, "phrygian", [0, 2, 5, 4], 106, "tick", 6, 146, False),
    ("saffron_sprint", 65, "dorian", [0, 4, 5, 3], 160, "moto", 10, 147, False),
    ("final_light_at_dawn", 60, "major", [0, 5, 3, 4], 72, "long", 11, 148, True),
    ("gravity_knights", 55, "harmonic_minor", [0, 6, 3, 5], 144, "moto", 7, 149, False),
    ("pocket_planet_farewell", 57, "lydian", [0, 4, 5, 3], 82, "drag", 9, 150, True),
]

# name, base MIDI, [(semitone offset or None for silence, frames), ...]
SFX_SPECS = [
    ("jump", 72, [(0, 2), (4, 2), (7, 2), (12, 4)]),
    ("double_jump", 76, [(0, 2), (7, 2), (12, 3), (19, 4)]),
    ("land", 48, [(0, 2), (-5, 2), (-12, 3)]),
    ("footstep", 60, [(0, 1), (-2, 1), (0, 1)]),
    ("coin", 84, [(0, 2), (7, 2), (12, 4)]),
    ("gem", 88, [(0, 2), (4, 2), (7, 2), (12, 4)]),
    ("powerup", 72, [(0, 2), (4, 2), (7, 2), (12, 2), (16, 2), (19, 4)]),
    ("health", 76, [(0, 3), (4, 3), (7, 3), (12, 5)]),
    ("damage", 60, [(0, 2), (-2, 2), (-5, 2), (-7, 3)]),
    ("death", 60, [(0, 3), (-3, 3), (-7, 3), (-12, 4), (-17, 5)]),
    ("explosion", 48, [(0, 3), (-5, 3), (-10, 4), (-15, 4), (-20, 5)]),
    ("laser", 84, [(12, 1), (7, 1), (3, 1), (0, 1), (-5, 2)]),
    ("shoot", 72, [(0, 1), (7, 1), (12, 2)]),
    ("sword_swing", 72, [(12, 1), (9, 1), (5, 1), (0, 2)]),
    ("sword_hit", 60, [(0, 1), (-4, 1), (0, 2)]),
    ("shield_block", 65, [(0, 1), (4, 1), (0, 2)]),
    ("magic_cast", 72, [(0, 2), (4, 1), (7, 1), (12, 2), (16, 2), (19, 3)]),
    ("fireball", 60, [(0, 2), (5, 2), (10, 2), (7, 2), (0, 3)]),
    ("ice_spell", 84, [(12, 1), (10, 1), (8, 1), (7, 1), (5, 2)]),
    ("lightning", 90, [(0, 1), (12, 1), (0, 1), (19, 2)]),
    ("heal", 76, [(0, 2), (4, 2), (7, 2), (12, 2), (16, 3)]),
    ("level_up", 72, [(0, 2), (4, 2), (7, 2), (12, 2), (16, 2), (19, 2), (24, 4)]),
    ("checkpoint", 72, [(0, 2), (7, 2), (12, 2), (19, 4)]),
    ("menu_select", 72, [(0, 1), (4, 1)]),
    ("menu_confirm", 76, [(0, 1), (7, 1), (12, 3)]),
    ("menu_back", 72, [(7, 1), (0, 1), (-5, 2)]),
    ("pause", 72, [(0, 2), (7, 2)]),
    ("unpause", 72, [(7, 2), (0, 2)]),
    ("game_start", 60, [(0, 2), (4, 2), (7, 2), (12, 2), (7, 2), (12, 3)]),
    ("game_over_jingle", 60, [(0, 4), (-3, 4), (-7, 4), (-12, 6), (-17, 8)]),
    ("victory_jingle", 60, [(0, 2), (4, 2), (7, 2), (12, 4), (7, 2), (12, 2), (16, 4), (19, 6)]),
    ("item_pickup", 84, [(0, 1), (7, 1), (12, 3)]),
    ("key_pickup", 76, [(0, 1), (5, 1), (12, 1), (17, 3)]),
    ("door_open", 48, [(0, 3), (5, 3), (10, 4), (15, 5)]),
    ("door_close", 60, [(0, 2), (-5, 3), (-10, 4)]),
    ("switch", 72, [(0, 1), (12, 1), (0, 2)]),
    ("button", 72, [(0, 1), (7, 2)]),
    ("lever", 60, [(0, 2), (4, 2), (7, 3)]),
    ("elevator", 48, [(0, 4), (4, 4), (7, 4), (12, 4)]),
    ("spring", 60, [(0, 1), (7, 1), (12, 2), (19, 3)]),
    ("bounce", 72, [(0, 1), (12, 1), (7, 1), (12, 3)]),
    ("splash", 60, [(0, 1), (-5, 1), (-2, 1), (0, 1), (-7, 2)]),
    ("bubble", 84, [(0, 1), (7, 1), (12, 1), (19, 2)]),
    ("wind", 60, [(0, 3), (2, 3), (4, 3), (2, 3), (0, 4)]),
    ("thunder", 48, [(0, 2), (-12, 2), (-7, 2), (-17, 4), (-24, 6)]),
    ("alarm", 76, [(0, 2), (7, 2), (0, 2), (7, 2), (0, 2), (7, 3)]),
    ("clock_tick", 84, [(0, 2), (None, 3), (0, 2)]),
    ("countdown", 72, [(0, 2), (None, 2), (0, 2), (None, 2), (0, 2), (None, 2), (12, 5)]),
    ("boss_roar", 48, [(0, 4), (-5, 4), (-12, 6), (-7, 4), (-15, 6)]),
    ("enemy_hit", 60, [(0, 1), (-2, 1), (-5, 2)]),
]


def _music_scales() -> None:
    for name, _, scale, *_ in MUSIC_SPECS:
        if scale not in SCALES:
            raise ValueError(f"unknown scale {scale!r} for {name}")


def compose_music(spec) -> list[tuple[int, int]]:
    name, tonic, scale_name, progression, bpm, rhythm_name, start, seed, rests = spec
    scale = SCALES[scale_name]
    rhythm = RHYTHMS[rhythm_name]
    rng = random.Random(seed)
    unit = max(3, round(900 / bpm))

    # Convert the rhythm into event start times measured in sixteenth notes.
    events: list[tuple[int, int]] = []
    position = 0
    for units in rhythm:
        events.append((position, units))
        position += units

    # Strong events land on the beat grid; the final event closes the phrase.
    strong = [index for index, (start_time, _) in enumerate(events) if start_time % 4 == 0]
    if strong[-1] != len(events) - 1:
        strong.append(len(events) - 1)

    contours = (
        ((0, 1), (2, 1), (1, 1), (2, 1)),
        ((2, 1), (1, 1), (0, 1), (1, 1)),
        ((0, 1), (2, 1), (4, 0), (2, 1)),
        ((4, 0), (2, 1), (1, 1), (0, 1)),
        ((0, 2), (1, 1), (2, 1), (1, 1)),
        ((2, 1), (0, 1), (1, 1), (2, 1)),
    )
    contour = contours[seed % len(contours)]
    chord_intervals = (0, 2, 4, 7, 9)

    phrases: list[list[int]] = []
    for bar in range(3):
        chord = progression[bar % len(progression)]
        degrees: list[int | None] = [None] * len(events)
        for order, index in enumerate(strong):
            tone, octave = contour[order % len(contour)]
            degree = chord + chord_intervals[tone] + 7 * octave
            if order % 3 == 2:
                degree += 7
            degrees[index] = max(0, min(17, degree))

        # Connect the chord tones with stepwise passing notes.
        previous = degrees[strong[0]] or start
        for index in range(len(events)):
            if degrees[index] is not None:
                previous = degrees[index]
                continue
            following = next(
                (degrees[item] for item in strong if item > index and degrees[item] is not None),
                previous,
            )
            candidates = [previous - 2, previous - 1, previous + 1, previous + 2]
            candidates = [value for value in candidates if 0 <= value <= 17]
            if not candidates:
                candidates = [max(0, min(17, previous))]

            def score(value: int) -> float:
                return abs(value - following) + rng.random() * 0.8 + (0.3 if value == previous else 0)

            previous = min(candidates, key=score)
            degrees[index] = previous
        phrases.append([value if value is not None else start for value in degrees])

    # Reuse the opening phrase as the closing phrase with a small variation.
    phrases[2] = list(phrases[0])
    for index in range(0, len(phrases[2]), 3):
        if rng.random() < 0.5:
            step = 1 if rng.random() < 0.5 else -1
            phrases[2][index] = min(17, max(0, phrases[2][index] + step))

    notes: list[tuple[int, int]] = []
    for bar, degrees in enumerate(phrases):
        for index, (degree, units) in enumerate(zip(degrees, rhythm)):
            duration = max(1, min(255, units * unit))
            if rests and bar == 1 and index == len(rhythm) - 1:
                notes.append((0, duration))
                continue
            midi = tonic + scale[degree % len(scale)] + 12 * (degree // len(scale))
            while midi < 48:
                midi += 12
            while midi > 95:
                midi -= 12
            notes.append((fold_frequency(midi_to_hz(midi)), duration))
    return compress_notes(notes)


def build_sfx(spec) -> list[tuple[int, int]]:
    name, base, steps = spec
    notes: list[tuple[int, int]] = []
    for offset, frames in steps:
        if offset is None:
            notes.append((0, frames))
        else:
            notes.append((fold_frequency(midi_to_hz(base + offset)), frames))
    return compress_notes(notes)


def write_bank() -> None:
    _music_scales()
    MUSIC_DIR.mkdir(parents=True, exist_ok=True)
    SOUND_DIR.mkdir(parents=True, exist_ok=True)
    seen: dict[str, str] = {}
    durations: list[float] = []
    for spec in MUSIC_SPECS:
        name = spec[0]
        notes = compose_music(spec)
        header = (
            f"{name}: original Macondo chiptune loop\n"
            f"{spec[2]} scale, {spec[4]} BPM, {describe_notes(notes)}\n"
            "Generated by tools/m8t/generate_example_assets.py; free to use in Macondo projects."
        )
        text = format_m8t(notes, header=header)
        digest = hashlib.sha256(text.encode("ascii")).hexdigest()
        if digest in seen:
            raise ValueError(f"duplicate music: {name} matches {seen[digest]}")
        seen[digest] = name
        path = MUSIC_DIR / f"{name}.m8t"
        path.write_text(text, encoding="ascii", newline="\n")
        durations.append(total_seconds(notes))
    for spec in SFX_SPECS:
        name = spec[0]
        notes = build_sfx(spec)
        header = (
            f"{name}: original Macondo chiptune sound effect\n"
            f"{describe_notes(notes)}\n"
            "Generated by tools/m8t/generate_example_assets.py; free to use in Macondo projects."
        )
        text = format_m8t(notes, header=header)
        digest = hashlib.sha256(text.encode("ascii")).hexdigest()
        if digest in seen:
            raise ValueError(f"duplicate sound: {name} matches {seen[digest]}")
        seen[digest] = name
        path = SOUND_DIR / f"{name}.m8t"
        path.write_text(text, encoding="ascii", newline="\n")
    print(f"music: {len(MUSIC_SPECS)} files, {min(durations):.2f}..{max(durations):.2f}s")
    print(f"sounds: {len(SFX_SPECS)} files")
    print(f"output: {MUSIC_DIR}")
    print(f"output: {SOUND_DIR}")


if __name__ == "__main__":
    write_bank()
