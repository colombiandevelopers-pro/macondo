# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

# GPL-2.0. Build the prepared P-code using the configured native export driver.
.DEFAULT_GOAL := all
include project.mk
all:
	"$(PYTHON)" "$(ENGINE_ROOT)/tools/build_port.py" --config "$(MACO_CONFIG)" jaguar "$(GAME_SOURCE)" "$(PROJECT_ROOT)/game.pcode" "$(PROJECT_ROOT)/macondo.cof"
.PHONY: all
