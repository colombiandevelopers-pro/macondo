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
| `config/state.maco` | Estado global (61 variables, límite 64) y arrays compactos (55 celdas). |
| `config/level_data.maco` | Matriz hardcoded 40×15 y tabla empaquetada de bloques especiales. |
| `config/script_maps.maco` | Mapa de script de escritorio generado (solo `MACONDO_DESKTOP`). |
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
| SNES (`256×224` desde 320×240 virtual) | `assets/*.bmp`, `assets/tiles.png` | `maps/level.json` estático | `.m8t` → BRR | Grilla virtual 320×240 |
| Game Boy (`160×144`) | `assets/gb/*.bmp`, `assets/gb/tiles.png` monocromo | `maps/level_gb.json` | `.m8t` | Grilla virtual 320×240 (20 columnas) |
| Neo Geo Pocket Color (`160×152`) | `assets/*.bmp`, `assets/tiles.png` | `maps/level.json` | `.m8t` | Píxeles nativos 160×152 |

Código específico de plataforma incluido:

- `#if MACONDO_DESKTOP`: `set_mode(256, 240)`, fuente TTF y mapa de script generado.
- `#if MACONDO_SNES`: el mapa Tiled es estático; los bloques usados/rotos se cubren con sprites OAM persistentes.
- `#if !MACONDO_SNES`: los cambios de bloque se aplican con `map_set` (overlay en GB/NGPC, mapa de script en escritorio).
- `#if MACONDO_GB`: arte monocromo y mapa con tileset de Game Boy.
- Audio `.m8t` compartido en `MACONDO_LOW_RESOURCE` (GB/NGPC/SNES) y efectos `.wav` en escritorio.
- Mapeo de entrada: GB/GBC/SNES/NGPC usan botones separados (A = `FIRE` salto, B = `ESC` correr/disparar, Start/Option = `ENTER`); escritorio conserva `ENTER`/`ARRIBA` para correr/disparar.
- Posiciones de HUD y textos centrados propios para cada viewport.

## Compilar y ejecutar

```powershell
python examples/medium/brickbound/make_assets.py

# Escritorio: P-code + ejecutable con recursos embebidos
.\macoc.exe examples/medium/brickbound/main.maco build/exports/brickbound.pcode
python tools/build_port.py windows examples/medium/brickbound/main.maco build/exports/brickbound.pcode build/exports/brickbound.exe

# Consolas
.\macoc.exe --port gb   examples/medium/brickbound/main.maco build/exports/brickbound.gb
.\macoc.exe --port snes examples/medium/brickbound/main.maco build/exports/brickbound.sfc
.\macoc.exe --port ngpc examples/medium/brickbound/main.maco build/exports/brickbound.ngc
```

El P-code resulta en 3891 instrucciones en escritorio, 3087 en SNES y 3088 en
GB/NGPC (límite 4096 en SNES). Los ROMs nativos de SNES (512 KiB), GB (32 KiB)
y NGPC (128 KiB) y el ejecutable de escritorio se generan sin errores; se
verificaron capturas de título y gameplay en emuladores libretro (Gambatte,
Snes9x y Mednafen NGPC), además de una prueba headless de la lógica del
jugador, bloques, power-ups, enemigos, caparazones, bolas de fuego, cámara y
vidas sobre el P-code de escritorio. El juego usa 55 celdas de array (límite 64
en GB/NGPC) y 61 variables globales (límite 64).
