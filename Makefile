# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

# Copyright (C) 2021 Colombian Developers
# License: GNU General Public License version 2

CC ?= gcc
CFLAGS ?= -O2 -Wall -Wextra -std=c99
RAYLIB_LIBS ?= -lraylib -lGL -lm -lpthread -ldl -lrt -lX11
PYTHON ?= python3

all: macoc macorun

macoc: src/compiler/main_compiler.c src/compiler/preprocessor.c src/compiler/compiler.c src/compiler/source_diagnostics.h src/compiler/platform_preprocessor.h
	$(CC) $(CFLAGS) $(filter %.c,$^) -o macoc

macorun: src/vm/main_runtime.c src/vm/vm.c src/vm/native_plugin.c src/vm/native_plugin.h src/hal/hal_raylib.c src/hal/m8t_wave.h
	$(CC) $(CFLAGS) -DMACONDO_NATIVE_PLUGINS -DMACONDO_HAS_VIDEO $(filter %.c,$^) -o macorun $(RAYLIB_LIBS)

game: macoc
	./macoc --port linux examples/platform/platform_game.maco game.pcode

platform-gba: macoc
	./macoc --port gba examples/platform8bit/main.maco platform-example.gba

benchmark-example: macoc macorun
	$(PYTHON) tools/make_benchmark_resources.py
	mkdir -p build/exports/benchmark
	./macoc --port linux examples/test/benchmark/main.maco build/exports/benchmark/benchmark

rpg-example: macoc macorun
	$(PYTHON) examples/test/rpg_text_effects/make_assets.py
	mkdir -p build/exports/rpg_text_effects
	./macoc --port linux examples/test/rpg_text_effects/main.maco build/exports/rpg_text_effects/rpg

cavern-example: macoc macorun
	$(PYTHON) examples/hard/procedural_cavern/make_assets.py
	mkdir -p build/exports/procedural_cavern
	./macoc --port linux examples/hard/procedural_cavern/main.maco build/exports/procedural_cavern/cavern

platform-resources:
	$(PYTHON) tools/make_platform_animations.py
	$(PYTHON) tools/make_example_backgrounds.py
	$(PYTHON) tools/pack_rom_resources.py examples/platform/platform_game.maco build/exports/resources gba

run: game macorun
	./macorun game.pcode

gba: macoc
	./macoc --port gba examples/platform/platform_game.maco game-gba.pcode
	@echo "Created GBA P-code: game-gba.pcode"
	@echo "Configure devkitARM, libtonc and gbafix in maco.config to build a GBA ROM."

genesis: macoc
	./macoc --port genesis examples/platform/platform_game.maco game-genesis.pcode
	@echo "Created Genesis P-code: game-genesis.pcode"
	@echo "Configure SGDK and Java in maco.config to build a Genesis ROM."

snes: macoc
	./macoc --port snes examples/platform/platform_game.maco platform-example.sfc

ps1: macoc
	./macoc --port ps1 examples/platform/platform_game.maco platform-example-ps1.cue

# Experimental native VM ports. See src/ports/CONSOLE_PORTS.md for feature limits.
n64: macoc
	./macoc --port n64 examples/platform8bit/main.maco build/exports/platform8bit.z64

dreamcast: macoc
	./macoc --port dreamcast examples/platform/platform_game.maco build/exports/platform-dreamcast.elf

saturn: macoc
	./macoc --port saturn examples/platform8bit/main.maco build/exports/platform8bit-saturn.cue

jaguar: macoc
	./macoc --port jaguar examples/platform8bit/main.maco build/exports/platform8bit.cof

neogeo: macoc
	./macoc --port neogeo examples/platform8bit/main.maco build/exports/platform8bit_neogeo.zip

ngpc: macoc
	./macoc --port ngpc examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.ngc

portmaster: macoc
	./macoc --port portmaster examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit_portmaster.zip

wasm: macoc
	./macoc --port wasm examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.html

ps2: macoc
	./macoc --port ps2 examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.iso

psp: macoc
	./macoc --port psp examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.pbp

xbox: macoc
	./macoc --port xbox examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.xbe

android: macoc
	./macoc --port android examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.apk

gamecube: macoc
	./macoc --port gamecube examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit_gc.dol

wii: macoc
	./macoc --port wii examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit_wii.dol

nds: macoc
	./macoc --port nds examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.nds

3ds: macoc
	./macoc --port 3ds examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.3dsx

switch: macoc
	./macoc --port switch examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.nro

wave2: macoc
	./macoc --port zx examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.tap
	./macoc --port cpc examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit-cpc.dsk
	./macoc --port apple2 examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit-apple2.dsk
	./macoc --port bbc examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.ssd
	./macoc --port vic20 examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit-vic20.prg
	./macoc --port atari7800 examples/beginner/platform8bitcolor/main.maco build/exports/platform8bit.a78

.PHONY: n64 dreamcast saturn jaguar neogeo wave2 ngpc portmaster wasm gamecube wii nds 3ds switch ps2 psp xbox android

clean:
	rm -f macoc macorun divc divrun game.pcode game-gba.pcode game-genesis.pcode
