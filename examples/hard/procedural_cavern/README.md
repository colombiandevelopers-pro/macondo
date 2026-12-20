# Caverna procedural: mapas de tiles por script

Ejemplo avanzado de la API de mapas de tiles. En escritorio el juego crea un
mapa de 64x20 celdas de 16x16 en memoria, lo dibuja con el HAL y consulta su
colisión. Los puertos 8/16 bits usan dos mapas Tiled equivalentes y la física
de plataformas compartida.

## Funciones demostradas

| Función | Uso en el juego |
|---|---|
| `map_generate(w, h, seed, suelo, muro)` | Cueva procedural determinista por nivel. |
| `map_enable()` / `map_disable()` | Activa el mapa generado. |
| `map_width(var)` / `map_height(var)` | HUD y límites de cámara. |
| `map_get(tx, ty, var)` | Consulta el tile antes de modificarlo. |
| `map_set(tx, ty, tile)` | Marca monedas recogidas con un tile distinto. |
| `map_set_solid(tx, ty, flag)` | Excavar con ABAJO elimina la colisión. |
| `map_event_get(tx, ty, var)` | Detecta monedas, enemigos y la puerta. |
| `map_event_set(tx, ty, id)` | Coloca un evento de moneda junto al inicio. |
| `map_event_at(px, py, var)` | Consulta eventos usando píxeles del mundo. |
| `map_solid_at(px, py, var)` | Comprueba si el héroe está sobre suelo sólido. |

Los eventos se consumen una sola vez: al tocar la celda se crea la entidad
correspondiente y se borra el evento. La puerta del extremo derecho genera un
nuevo nivel con otra semilla.

## Controles

| Acción | Tecla |
|---|---|
| Mover | Flechas |
| Saltar | FIRE / Espacio |
| Excavar la celda inferior | Abajo |
| Reiniciar tras perder | ENTER |

El HUD muestra monedas, vida, nivel y, en escritorio, tamaño del mapa y estado
del suelo.

## Condicionales de plataforma

- **Escritorio:** `map_generate`, consultas y mutaciones de celdas, cámara de
  64 columnas y colores de tile del HAL.
- **Consolas 8/16 bits:** `assets/maps/cave_a.json`/`assets/maps/cave_b.json` horneados con sus
  tilesets; el ciclo de nivel del motor alterna entre ambos mapas. Los sprites
  tienen variante Game Boy en `assets/gb/`.
- Audio `.m8t` en puertos de recursos bajos y WAV PCM en escritorio/PS1.

## Consolas soportadas

El ejemplo se exportó correctamente a:

| Familia | Destinos |
|---|---|
| Escritorio | Windows, Linux, macOS: `map_generate`, consultas, mutaciones y eventos en memoria. |
| 16/32 bits | PS1, Dreamcast, Saturn, N64, NeoGeo AES/MVS, GBA, Genesis, SNES, Jaguar. Mapas por script en PS1, GBA, Genesis, Dreamcast y N64; SNES/Saturn/NeoGeo/Jaguar usan Tiled. |
| 8 bits | Game Boy, Game Boy Color, NES, Master System, Game Gear, PC Engine, SG-1000, ColecoVision, MSX, C64, VIC-20, ZX Spectrum, Amstrad CPC, Apple II, BBC Micro, Atari 8-bit, Atari 5200, Atari Lynx, WonderSwan, Atari 7800 y Neo Geo Pocket Color. GB/GBC usan overlay de celdas sobre Tiled; el resto usa Tiled estático. |

- **Mapas por script:** escritorio, GBA, Genesis, PS1, Dreamcast y N64. En
  escritorio la rejilla es 64×20; en las consolas es 40×15 con RAM propia. GBA
  recarga solo las columnas sucias, Genesis actualiza los tiles VDP de la
  celda, PS1 copia la rejilla a su mapa en RAM y Dreamcast/N64 hacen un único
  blit de 16×16 sobre una copia escribible de la imagen de mapa.
- **GB/GBC (overlay):** usan `assets/maps/cave_a.json` como mapa base y una tabla de
  parches. `map_set`, `map_set_solid` y los eventos editan solo las celdas
  tocadas; el renderer escribe las 2×2 entradas de tilemap de esa celda.
  `map_generate` no está disponible en GB/GBC. SNES sigue usando el mapa Tiled
  estático. Si se llama a una función no soportada sin protección, el
  compilador falla al exportar indicando la limitación.
- **Selección automática:** el build inspecciona el P-code. Si el script usa
  `map_*`, define `MACO_SCRIPT_MAP 1` (GBA/Genesis/PS1/Dreamcast/N64) o
  `MACO_MAP_OVERLAY 1` (GB/GBC); si no, conserva el renderer Tiled actual sin
  reservar RAM extra. El RPG `rpg_text_effects` compila con ambas macros a 0;
  este juego activa la que corresponda a cada puerto.
- **Recursos reducidos:** Game Boy usa `assets/gb`, y GBC/NGPC usan `assets/4c`
  (tres colores opacos + transparencia). Los demás destinos usan el set de
  color completo.
- **Audio:** GBA y Jaguar solo admiten un efecto y una música; el script
  reutiliza el tono de moneda. Los puertos de recursos bajos usan `.m8t`;
  escritorio/PS1/next-gen usan WAV.
- **Nano (Atari 2600, Vectrex, Intellivision):** el runtime Nano no admite este
  número de variables/entidades ni todas las operaciones del ejemplo. El
  exportador lo rechaza con un mensaje explícito; use los ejemplos `examples/other`.

## Recursos y compilación

```powershell
python examples/hard/procedural_cavern/make_assets.py
.\macoc.exe examples/hard/procedural_cavern/main.maco build/cavern.pcode
.\macorun.exe build/cavern.pcode
```

Para consolas:

```text
.\macoc.exe --port gba examples/hard/procedural_cavern/main.maco build/cavern.gba
```

El script usa `#if MACONDO_DESKTOP` alrededor de la API de mapas; en el resto de
destinos el compilador rechaza esas llamadas con un mensaje explícito si se
usan sin protección.
