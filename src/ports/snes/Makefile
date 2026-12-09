# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

ROMNAME := macondo_snes
ROMTITLE := MACONDO SNES PORT
ROMSIZE := 0C
ROMBANKS := 128
SRAMSIZE := 01
SRC := src
GENERATED_DIR ?= $(abspath ../../../build/exports/snes)

include $(PVSNESLIB_HOME)/devkitsnes/snes_rules

CFLAGS += -I$(GENERATED_DIR) -DMACONDO_PVS -DMACONDO_DISABLE_FILE_PCODE

# The small wrapper C files include shared sources; track them as prerequisites.
src/main.ps:
src/background_assets.ps: $(GENERATED_DIR)/game_snes_bg.h $(GENERATED_DIR)/game_snes_bg_data.inc
src/audio_assets.ps: $(GENERATED_DIR)/game_snes_audio.h $(GENERATED_DIR)/game_snes_audio_data.inc

# The constant definitions are in generated includes, not the wrapper C files.
# Give constify those definitions so large audio/background assets live in ROM.
src/audio_assets.asm: src/audio_assets.ps $(GENERATED_DIR)/game_snes_audio_data.inc
	$(OPT) $(OPTFLAGS) -i $< -o $(@:.asm=.asp)
	$(CTF) $(GENERATED_DIR)/game_snes_audio_data.inc $(@:.asm=.asp) $@
	@rm $(@:.asm=.asp)

src/background_assets.asm: src/background_assets.ps $(GENERATED_DIR)/game_snes_bg_data.inc
	$(OPT) $(OPTFLAGS) -i $< -o $(@:.asm=.asp)
	$(CTF) $(GENERATED_DIR)/game_snes_bg_data.inc $(@:.asm=.asp) $@
	@rm $(@:.asm=.asp)

src/hal_snes.ps: ../../../src/hal/hal_snes.c $(GENERATED_DIR)/game_snes_gfx.h $(GENERATED_DIR)/game_snes_map.h $(GENERATED_DIR)/game_snes_bg.h $(GENERATED_DIR)/game_snes_audio.h
.PHONY: all buildActual clean

all: buildWithSummary

buildActual: $(OBJS) $(ROMNAME).sfc

clean: cleanBuildRes cleanRom cleanGfx cleanAudio cleanLogs
