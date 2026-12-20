# Brickbound

Juego original de plataformas 2D estilo NES (1985) para **Macondo Engine**.
Incluye físicas deterministas propias en punto fijo, bloques `?`, ladrillos
rompibles con 4 partículas, estados `PEQUEÑO` / `GRANDE` / `FUEGO`, bolas de
fuego rebotantes, Goombas, Koopas con caparazón propulsable, cámara con scroll
solo hacia la derecha y un nivel de prueba hardcoded de 40×15 tiles.

Ver [GAMEPLAY.md](GAMEPLAY.md) para controles, reglas y detalles de física.

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `main.maco` | Recursos condicionales por plataforma, `Runtime` (actor tipo 0) y `WORLD`. |
| `config/constants.maco` | IDs de assets, geometría de pantalla/cámara, constantes de física y texto. |
| `config/state.maco` | Estado global (63 variables; 64 con `awake_mask` en NES, límite 64) y arrays compactos (64 celdas). |
| `config/level_data.maco` | Matriz hardcoded 40×15 y tabla empaquetada de bloques especiales. |
| `config/script_maps.maco` | Mapa de script generado (escritorio y puertos con `MACONDO_HAS_SCRIPT_MAPS`, como MS-DOS). |
| `modules/physics.maco` | AABB en punto fijo 1/16 px, resolución X y luego Y, sondas de tiles. |
| `modules/level.maco` | `reset_level`, bloques `?`, ladrillos, partículas y overlays. |
| `modules/player.maco` | Aceleración/fricción/derrape, salto variable, inercia aérea, power-ups, bolas de fuego, daño y vidas. |
| `modules/enemies.maco` | Goombas, Koopas, caparazones, colisiones enemigo/enemigo y pisotones. |
| `modules/render.maco` | Sprites rectangulares placeholder, overlays de bloques y render de escena. |
| `make_assets.py` | Genera todos los sprites, tiles, mapas Tiled, audio original y archivos de nivel. |

## Recursos condicionales por plataforma

| Destino | Sprites / tiles | Mapa | Audio | Texto / HUD |
|---|---|---|---|---|
| Escritorio (`256×240`) | `assets/*.bmp`, `assets/tiles.png` | Mapa de script 40×15 | `.wav` + fuente `default.ttf` | Píxeles reales |
| NES (`256×240`) | `assets/*.bmp`, `assets/tiles.png` | `assets/maps/level.json` estático | `.m8t` | Píxeles NES con HUD fijo |
| SNES (`256×224` desde 320×240 virtual) | `assets/*.bmp`, `assets/tiles.png` | `assets/maps/level.json` estático | `.m8t` → BRR | Grilla virtual 320×240 |
| Game Boy (`160×144`) | `assets/gb/*.bmp`, `assets/gb/tiles.png` monocromo | `assets/maps/level_gb.json` | `.m8t` | Grilla virtual 320×240 (20 columnas) |
| Game Boy Advance (`240×160`) | `assets/*.bmp`, `assets/tiles.png` | `assets/maps/level.json` estático + overlay de bloques usados/rotos | `.m8t` | Ventana inferior (`CAM_Y=80`) en grilla 30×20 de 8×8 |
| PlayStation (`320×240`) | `assets/*.bmp`, `assets/tiles.png` vía Tiled | `assets/maps/level.json` + mapa de script | `.wav` → SPU ADPCM | Píxeles nativos 320×240 con fuente SDK 8×8 |
| Neo Geo Pocket Color (`160×152`) | `assets/*.bmp`, `assets/tiles.png` | `assets/maps/level.json` | `.m8t` | Píxeles nativos 160×152 |

Código específico de plataforma incluido:

- `#if MACONDO_DESKTOP`: `set_mode(256, 240)`, fuente TTF y mapa de script generado.
- `#if MACONDO_HAS_SCRIPT_MAPS && !MACONDO_GBA && !MACONDO_GENESIS`: mapa de script generado (`build_map_1`/`build_map_2`) y cambios de bloque con `map_set`. En puertos nativos con mapas de script (MS-DOS, PS1, Dreamcast, Saturn, N64, etc.) se selecciona primero el mapa Tiled precargado con `set_tilemap` para que `map_create`/`map_set` actualicen la imagen de nivel activa. GBA y Genesis usan el mapa Tiled estático con sprites overlay como SNES porque el límite de 4096 instrucciones no admite los dos mapas generados.
- `#if MACONDO_SNES`: el mapa Tiled es estático; los bloques usados/rotos se cubren con sprites OAM persistentes.
- `#if MACONDO_NES`: mapa Tiled estático con tilesets por nivel, bloques usados/rotos como sprites OAM persistentes, HUD fijo en las dos primeras filas y scroll por split de sprite 0; enemigos y render se filtran con `awake_mask`.
- `#if MACONDO_HAS_MAP_OVERLAY`: los cambios de bloque se aplican con `map_set` sobre el mapa Tiled precargado (GB/NGPC).
- `#if MACONDO_PS1`: HUD y textos centrados para 320×240 con la fuente 8×8 del SDK. `tools/make_ps1_graphics_header.py` genera `ps1_script_tiles` para traducir los GID del mapa de script a slots de sprite del tileset, y `src/hal/hal_ps1.c` mantiene residentes todos los tiles del tileset para dibujar bloques usados/rotos que no aparecían en el mapa Tiled inicial.
- `#if MACONDO_GBA`: ventana de 240×160 sobre la parte inferior del mundo 320×240 (`CAM_Y=80`, cámara centrada en 120 px, `MAX_SCROLL=336`), mapa Tiled estático con sprites overlay para bloques usados/rotos, HUD/textos en la grilla 30×20 de 8×8 y controles A = salto (`FIRE`), B = correr/disparar (`ESC`).
- `#if MACONDO_GB`: arte monocromo y mapa con tileset de Game Boy.
- Audio `.m8t` compartido en `MACONDO_LOW_RESOURCE` (GBA/GB/NGPC/SNES/NES) y efectos `.wav` en escritorio/PS1.
- Mapeo de entrada: GBA/GB/GBC/SNES/NGPC/NES usan botones separados (A = `FIRE` salto, B = `ESC` correr/disparar, Start/Option = `ENTER`); escritorio y PS1 conservan `ENTER`/`ARRIBA`/Start para correr/disparar.
- Posiciones de HUD y textos centrados propios para cada viewport.

## Compilar y ejecutar

```powershell
python examples/medium/brickbound/make_assets.py

# Escritorio: P-code + ejecutable con recursos embebidos
.\macoc.exe examples/medium/brickbound/main.maco build/exports/brickbound.pcode
python tools/build_port.py windows examples/medium/brickbound/main.maco build/exports/brickbound.pcode build/exports/brickbound.exe

# Consolas
.\macoc.exe --port nes  examples/medium/brickbound/main.maco build/exports/brickbound.nes
.\macoc.exe --port gb   examples/medium/brickbound/main.maco build/exports/brickbound.gb
.\macoc.exe --port snes examples/medium/brickbound/main.maco build/exports/brickbound.sfc
.\macoc.exe --port ngpc examples/medium/brickbound/main.maco build/exports/brickbound.ngc
```

El P-code resulta en 5504 instrucciones en escritorio, 3823 en GB, 3826 en
SNES, 3823 en NGPC y 4051 en NES (límite 4096 en NES/SNES). Los ROMs nativos de
NES (128 KiB de PRG MMC3), SNES (512 KiB), GB (256 KiB) y NGPC (128 KiB) y el
ejecutable de escritorio se generan sin errores; se verificaron capturas de
título y gameplay en emuladores libretro (FCEUmm, Gambatte, Snes9x y Mednafen
NGPC), además de una prueba headless de la lógica del jugador, bloques,
power-ups, enemigos, caparazones, bolas de fuego, cámara y vidas sobre el
P-code de escritorio. En NES el perfilado tick a tick mantiene todos los ticks
en 1-2 frames (sin ticks de 3 frames) a 30 FPS. El juego usa 64 celdas de array
(límite 64 en GB/NGPC/NES) y 63 variables globales (64 en NES con
`awake_mask`, límite 64).
