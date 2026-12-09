# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

# GPL-2.0. Build P/S/M/V/C chips and a MAME software-list XML from prepared P-code.
.DEFAULT_GOAL := all
include project.mk
all:
	"$(PYTHON)" "$(ENGINE_ROOT)/tools/build_port.py" --config "$(MACO_CONFIG)" neogeo "$(GAME_SOURCE)" "$(PROJECT_ROOT)/game.pcode" "$(PROJECT_ROOT)/macondo.zip"
.PHONY: all
