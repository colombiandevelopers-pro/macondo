# Batería de validación del motor Macondo

`main.maco` es un único guion con **UX adaptada por resolución** que valida en
**los 35 ports emulables** que el motor renderiza correctamente (píxeles no
negros), anima sprites, procesa física/colisiones/HUD/matemáticas/cadenas
(según capacidades) y emite muestras de audio no nulas.

## Qué valida

| Señal | Cómo se produce | Qué demuestra |
| --- | --- | --- |
| Render + Fondo | Fondo bitmap de 4 bandas (en ports con capa libre) o cielo de tiles + 2 sprites + HUD | El pipeline gráfico genera un frame completo y visible dentro del viewport nativo. |
| Animación y flip | `Player` alterna `SPR_PLAYER` / `SPR_PLAYER2` con `flip` al rebotar | El bucle de juego, el cambio de sprite y el volteo horizontal funcionan. |
| Física y colisión | `Player` y `Orb` rebotan en `PLAY_MIN/MAX_X/Y` y disparan `collision(Player)` (`hits++` + SFX) | Detección de colisiones, contadores y rebote funcionan. |
| Entrada interactiva | `key_down(LEFT/RIGHT/UP/DOWN)` y `key_pressed(FIRE)` | Los ganchos de entrada no rompen el recorrido determinista y responden al jugador. |
| Sonido | `play_music` en `WORLD` + `play_sound` periódico y por colisión | El path de audio (música + SFX) emite muestras no nulas. |
| UX/HUD adaptada | `draw_text` / `draw_var` / `format` + `draw_string` posicionados vía `MACONDO_SCREEN_W` y `MACONDO_SCREEN_H` | El texto y los contadores se ajustan a cada resolución sin salirse de pantalla. |
| Matemáticas | `abs(-5) + clamp(20, 0, 10) + (sin(90) / 100)` bajo `MACONDO_HAS_MATH` | Los built-ins matemáticos enteros compilan y evalúan correctamente. |

## Niveles de UX por resolución

El guion selecciona márgenes de juego, posiciones iniciales y formato del HUD en
tiempo de compilación usando `MACONDO_SCREEN_W` y `MACONDO_SCREEN_H`:

- **Ultra-compacto (alto ≤ 64 / ≤ 96):** Atari 7800 (`160×64`), Atari Lynx (`160×96`).
- **Portátiles / micros estrechos (ancho ≤ 176):** GB/GBC/GG (`160×144`), NGPC (`160×152`), Atari 5200 (`160×128`), Atari 8 / BBC (`160×192`), VIC-20 (`176×176`).
- **Portátiles medios (ancho ≤ 240):** WonderSwan (`224×144`), GBA (`240×160`).
- **Consolas/micros 256–280 px:** NES (`256×240`), SMS/SG-1000/Coleco/MSX/ZX (`256×192`), PCE (`256×224`), Apple II (`280×192`).
- **Resolución completa 320 px:** Escritorio, PS1, Dreamcast, Saturn, N64, Jaguar (`320×240`), Genesis, Neo Geo (`320×224`), SNES (virtual `320×240`), C64, CPC (`320×200`), Vectrex (`320×240` virtual).
- **Nintendo DS:** lienzo lógico `320×240`, escalado a la pantalla `256×192`.
- **Nano especiales:** Atari 2600 (escena de 2 entidades sin texto) e Intellivision (HUD compacto de 20 columnas para BACKTAB).

## Recursos

Todos los recursos son originales y se sintetizan localmente con `make_assets.py`
(sin dependencias externas):

- `assets/player.bmp`, `assets/player2.bmp`, `assets/orb.bmp` — sprites 16×16
  de 3 colores opacos + magenta transparente (compatibles con GB/GBC/NGPC).
- `assets/background.bmp` — tarjeta de prueba 320×240 de 4 bandas con rejilla
  de referencia para ports con capa de fondo bitmap libre.
- `assets/ping.m8t` / `assets/loop.m8t` — partituras de tonos para ports
  `MACONDO_LOW_RESOURCE`.
- `assets/ping.wav` / `assets/loop.wav` — PCM mono 16 kHz para ports PCM.

Regenerar:

```powershell
python examples/test/test_battery/make_assets.py
```

## Batería automatizada

`tools/test_battery.py` compila el guion para cada port, lo ejecuta en su core
libretro (o en `tools/console_hw_headless.c` con WGL/OpenGL FBO para Dreamcast,
MAME standalone para Neo Geo y la VM real para Windows) y valida render y audio:
en Nintendo DS usa NooDS y comprueba además que cambien los píxeles del área de
juego entre dos capturas, para detectar sprites congelados.

```powershell
python tools/test_battery.py --workers 1       # todos los 35 ports (secuencial)
python tools/test_battery.py --ports gba,nes,ps1,dreamcast,vic20,intv,atari7800
python tools/test_battery.py --ports nds       # homebrew NDS + movimiento de sprites
# Neo Geo usa MAME standalone (configurable con MACO_MAME):
$env:MACO_MAME = 'C:/Users/Incheon/Downloads/emulators/neogeo mame0289b_x64/mame.exe'
python tools/test_battery.py --ports neogeo
```

Resultados en `build/exports/battery-validation/report.json` y `report.md`; el
resumen comentado está en `VALIDATION.md`. Es una prueba automatizada de
arranque, render y sonido, **no** una prueba de escucha ni certificación en
hardware físico.
