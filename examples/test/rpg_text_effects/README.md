# RPG de texto: typewriter, strings y matemáticas

Este ejemplo demuestra las funciones añadidas al lenguaje MACO:

- **Matemáticas enteras:** `sin`, `cos`, `atan2`, `min`, `max`, `clamp`,
  `floor`, `ceil`, `abs` y `lerp`.
- **Cadenas:** `len`, `find`, `tonum`, `tostr`, `sub`/`slice`, `split`,
  `format` y `draw_string`.
- **Efecto máquina de escribir:** `sub(linea, 0, caracteres, visible)` revela
  el diálogo carácter a carácter. En consolas se usan prefijos literales
  equivalentes.
- **Combate:** la flecha mágica calcula su dirección con `atan2` y avanza con
  `cos`/`sin`. La barra de vida se interpola con `lerp`; el orbe del título
  flota con `sin`/`cos`.
- **HUD:** `tostr` y `format` generan textos como `SCORE 500` o
  `FLOOR 3100/CEIL 3200` sin concatenación manual.

## Controles

| Acción | Tecla |
|---|---|
| Menú anterior/siguiente | Izquierda / Derecha |
| Avanzar diálogo o confirmar | ENTER |
| Mover al héroe | Flechas |
| Lanzar flecha mágica | FIRE / Espacio |
| Volver al título desde el combate | ESC |

El ejemplo guarda `score` con `save_var`/`restore_var`.

## Cadenas en escritorio y consolas

`len`, `find`, `tonum`, `tostr`, `sub`, `split` y `format` están disponibles en
escritorio y en los puertos AOT de 16/32 bits que definen
`MACONDO_HAS_STRINGS` (PS1, Dreamcast, Saturn, N64, NeoGeo, GBA, Genesis, SNES
y Jaguar). En los puertos 8-bit pequeños la macro vale 0 y el script toma la
rama de prefijos literales, conservando el efecto typewriter.
`draw_string` está disponible en todos los destinos. En AOT, cada variable
`string` mutable reserva un buffer fijo (`MACO_STRING_MAX`, 128 bytes por
defecto) en RAM.

## Consolas soportadas

El ejemplo se exportó correctamente a:

| Familia | Destinos |
|---|---|
| Escritorio | Windows, Linux, macOS (todas las funciones de cadena y matemáticas). |
| 16/32 bits | PS1, Dreamcast, Saturn, N64, NeoGeo AES/MVS, GBA, Genesis, SNES, Jaguar (typewriter real con cadenas y buffers AOT). |
| 8 bits | Game Boy, Game Boy Color, NES, Master System, Game Gear, PC Engine, SG-1000, ColecoVision, MSX, C64, VIC-20, ZX Spectrum, Amstrad CPC, Apple II, BBC Micro, Atari 8-bit, Atari 5200, Atari Lynx, WonderSwan, Atari 7800 y Neo Geo Pocket Color. |

- **Funciones de cadena:** escritorio y AOT de 16/32 bits con
  `MACONDO_HAS_STRINGS`. En los 8-bit pequeños se usa la rama de prefijos
  literales; `draw_string` funciona en todos los destinos nativos.
- **Matemáticas:** funcionan en todos los destinos nativos. En consolas con
  trigonometría, el export AOT inserta las LUT de seno/atan2.
- **Audio:** GBA y Jaguar solo admiten un efecto y una música; el script reutiliza
  el tono de lanzamiento para los demás eventos. Los puertos de recursos bajos
  usan `.m8t`; escritorio/PS1/next-gen usan WAV.
- **Nano (Atari 2600, Vectrex, Intellivision):** este ejemplo completo no cabe
  en el runtime Nano (no implementa `SET_STRING`, las operaciones matemáticas
  nuevas ni el número de entidades/variables usado). El exportador lo rechaza
  con un mensaje explícito; use los ejemplos `examples/other` para esas consolas.

Los recursos incluyen variantes de color completo, `assets/4c` (tres colores
opacos + transparencia para GBC/NGPC) y `assets/gb` (tres tonos Game Boy).

## Recursos

`make_assets.py` genera:

- BMP 16x16 con transparencia magenta y una variante de cuatro tonos para Game
  Boy en `assets/gb/`.
- Un fondo BMP de 320x240 para escritorio/Dreamcast/N64/Saturn.
- Puntuaciones `.m8t` y sus WAV PCM equivalentes.

```powershell
python examples/test/rpg_text_effects/make_assets.py
.\macoc.exe examples/test/rpg_text_effects/main.maco build/rpg.pcode
.\macorun.exe build/rpg.pcode
```

Para una consola con SDK instalado:

```text
.\macoc.exe --port gba examples/test/rpg_text_effects/main.maco build/rpg.gba
```

Cuando el script usa `sin`, `cos` o `atan2`, el export nativo AOT inserta las
tablas LUT trigonométricas en el código generado de la ROM. Si el juego no usa
trigonometría, las tablas no se emiten.
