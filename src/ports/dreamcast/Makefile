# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

# GPL-2.0. Run in an initialized KallistiOS environment (source environ.sh).
.DEFAULT_GOAL := all
ifeq ($(strip $(KOS_BASE)),)
$(error Set KOS_BASE and source the KallistiOS environment)
endif
include $(KOS_BASE)/Makefile.rules
KOS_CFLAGS += -O2 -std=gnu99 -I. -I../../native -I../../common -DMACONDO_CONSOLE_PCM -DMACONDO_EXPERIMENTAL_CONSOLE
KOS_CFLAGS += -DMACONDO_CONSOLE_SAVE -DMACONDO_NATIVE_AOT -DMACONDO_DREAMCAST_EXTERNAL_MAPS -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_DISABLE_FILE_PCODE -DMACONDO_TARGET_PORT=7
OBJECTS := main.o core.o game.o plat.o backend.o raster.o audio.o text.o save.o storage.o
all: macondo.elf
%.o: src/%.c game_console_assets.h game_console_audio.h
	$(KOS_CC) $(KOS_CFLAGS) -c $< -o $@
macondo.elf: $(OBJECTS)
	$(KOS_CC) $(KOS_CFLAGS) $(KOS_LDFLAGS) -o $@ $^ $(KOS_LIBS)
.PHONY: all
