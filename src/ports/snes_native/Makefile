# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

ROMNAME := macondo_snes
ROMTITLE := MACONDO SNES NATIVE
ROMSIZE := 09
ROMBANKS := 16
SRC := src
GENERATED_DIR ?= $(abspath ../../../build/exports/snes)
SUPERFX ?= 0

ifeq ($(SUPERFX),1)
FASTROM := 0
CARTRIDGETYPE := 15
SRAMSIZE := 07
else
FASTROM := 1
CARTRIDGETYPE := 00
SRAMSIZE := 01
endif

include $(PVSNESLIB_HOME)/devkitsnes/snes_rules

CFLAGS += -I$(GENERATED_DIR) -I$(abspath ../native)
ifeq ($(SUPERFX),1)
CFLAGS += -DMACO_SNES_SUPERFX=1
endif

src/game.ps: $(GENERATED_DIR)/maco_game.c $(GENERATED_DIR)/maco_config.h ../native/maco_rt.h
src/core.ps: ../native/maco_core.c ../native/maco_rt.h $(GENERATED_DIR)/maco_config.h
src/platform.ps: $(GENERATED_DIR)/game_snes_gfx.h $(GENERATED_DIR)/game_snes_map.h $(GENERATED_DIR)/game_snes_bg.h $(GENERATED_DIR)/game_snes_audio.h $(GENERATED_DIR)/game_snes_level.h $(GENERATED_DIR)/game_snes_spc.h
src/superfx.ps: src/superfx.c src/superfx.h $(GENERATED_DIR)/game_snes_sfx.h
src/background_assets.ps: $(GENERATED_DIR)/game_snes_bg.h $(GENERATED_DIR)/game_snes_bg_data.inc
src/audio_assets.ps: $(GENERATED_DIR)/game_snes_audio.h $(GENERATED_DIR)/game_snes_audio_data.inc
src/level_assets.ps: $(GENERATED_DIR)/game_snes_level.h $(GENERATED_DIR)/game_snes_spc.h $(GENERATED_DIR)/game_snes_level_data.inc
src/sprite_assets.ps: $(GENERATED_DIR)/game_snes_gfx.h

# Large constant tables live in generated includes; constify moves them to ROM.
# BRR audio blobs are emitted directly as wrapped, bank-split .rodata sections
# to avoid constify's single-line .db buffer limit and 32 KiB LoROM bank limit.
src/audio_assets.asm: src/audio_assets.ps $(GENERATED_DIR)/game_snes_audio_data.inc $(GENERATED_DIR)/game_snes_audio_data.asm
	$(OPT) $(OPTFLAGS) -i $< -o $(@:.asm=.asp)
	$(CTF) $(GENERATED_DIR)/game_snes_audio_data.inc $(@:.asm=.asp) $@
	cat $(GENERATED_DIR)/game_snes_audio_data.asm >> $@
	@rm -f $(@:.asm=.asp)

src/background_assets.asm: src/background_assets.ps $(GENERATED_DIR)/game_snes_bg_data.inc
	$(OPT) $(OPTFLAGS) -i $< -o $(@:.asm=.asp)
	$(CTF) $(GENERATED_DIR)/game_snes_bg_data.inc $(@:.asm=.asp) $@
	python3 $(abspath ../../../tools/split_snes_rodata.py) $@ || python $(abspath ../../../tools/split_snes_rodata.py) $@
	@rm -f $(@:.asm=.asp)

src/level_assets.asm: src/level_assets.ps $(GENERATED_DIR)/game_snes_level_data.inc
	$(OPT) $(OPTFLAGS) -i $< -o $(@:.asm=.asp)
	$(CTF) $(GENERATED_DIR)/game_snes_level_data.inc $(@:.asm=.asp) $@
	python3 $(abspath ../../../tools/split_snes_rodata.py) $@ || python $(abspath ../../../tools/split_snes_rodata.py) $@
	@rm -f $(@:.asm=.asp)

src/sprite_assets.asm: src/sprite_assets.ps $(GENERATED_DIR)/game_snes_gfx.h
	$(OPT) $(OPTFLAGS) -i $< -o $(@:.asm=.asp)
	$(CTF) $(GENERATED_DIR)/game_snes_gfx.h $(@:.asm=.asp) $@
	@rm -f $(@:.asm=.asp)

.PHONY: all buildActual clean

all: buildWithSummary

buildActual: $(OBJS) $(ROMNAME).sfc

clean: cleanBuildRes cleanRom cleanGfx cleanAudio cleanLogs
