# Sir Whiskers: Paw Quest — 50 niveles estilo Super Mario Bros.

Plataformas original (personajes y música propios) que se juega como
*Super Mario Bros.* (1985). Un único código `.maco` para **NES**, **SNES**,
**Game Boy** y **Neo Geo Pocket Color**, con 50 niveles (5 mundos × 10)
jugados en orden: 1-1 → 1-2 → … → 1-10 → 2-1 … → 5-10.

## Jugabilidad (referencia SMB1)

| Elemento | Implementación |
|---|---|
| Movimiento | Punto fijo 1/32 px. Caminar 1,56 px/f, correr (B) 2,56 px/f, aceleración 0,03/0,06 px/f², fricción, derrape al invertir, sin fricción en el aire, la carrera se mantiene 10 frames al soltar B. |
| Salto | 4 px/f (5 px/f a carrera completa); gravedad ligera mientras A está pulsado y fuerte al soltarlo (salto variable), caída máxima 4 px/f. |
| Cámara | Solo avanza a la derecha; el gato no puede salir por el borde izquierdo. |
| Bloques `?` | Dan moneda o power-up (Leche Real si eres pequeño, Gema Solar si eres grande) y quedan usados. |
| Ladrillos | El gato pequeño los golpea (rebote); el grande los rompe con 4 escombros. Un golpe desde abajo derriba al enemigo que esté encima. |
| Estados | Pequeño → Grande (2 tiles de alto) → Fuego (bolas que rebotan, máx. 2). Un golpe te devuelve a pequeño con 2 s de invulnerabilidad. |
| Enemigos | Ratón (goomba, se aplasta), Armadillo (koopa → caparazón que se patea y derriba enemigos), Escarabajo (inmune al fuego), Búho (saltarín) y el Rey Mecha-Rata (jefe de x-10, 5 bolas de fuego). Aparecen cuando su columna entra por el borde derecho, caminan, caen por los bordes y giran contra paredes y entre ellos. |
| Puntos | Pisotones en cadena 100-200-400-500-800-1000-2000 y vida extra; 100 monedas = vida. |
| Meta | Mástil con bandera (bono por altura), caminata al castillo y conversión del tiempo restante en puntos; en los castillos (x-5, x-10) la meta es la puerta. |
| Flujo | Título → tarjeta `WORLD 1-1` con vidas → nivel → siguiente nivel. Caer a un pozo, tocar un enemigo siendo pequeño o agotar el tiempo (400; 300 en castillos) cuesta una vida. START pausa. |

## Contenido de los niveles

`tools/generate_levels.py` construye los 50 mapas por temas (campo,
catacumbas, copas de árboles, castillo con lava) con dificultad creciente por
mundo. Las filas 0-2 de cada mapa llevan baldosas invisibles que el script lee
con `map_solid_at()` como un código de 3 bits por columna (enemigo o contenido
del bloque `?`), lo que funciona igual en las cuatro consolas.

**Límite de longitud por nivel (3 tiers de ancho, `SW_MAP_TIER`):**
`tools/generate_levels.py` genera tres conjuntos de 50 mapas (15 filas de alto,
16 px por celda):

| Tier | Carpeta | Ancho (columnas) | Tamaño 50 mapas | Consola / port |
|---|---|---|---|---|
| `0` | `levels/` | `40` (640 px) | 30.000 B (29,3 KiB) | NES (ventana fija MMC3), PCE, Amiga, Atari ST, CD32 y ports de 64 KiB / bitmap (`SW_LITE_MAPS`). |
| `1` | `levels_mid/` | `96–120` (1.536–1.920 px) | 81.120 B (79,2 KiB) | **Saturn**, **NGPC**, **NGP**, **GB**, **GBC**, **Mega Duck**, **SMS**, **GG** y **WonderSwan** (50 niveles completos). |
| `2` | `levels_wide/` | `180–250` (2.880–4.000 px) | 161.580 B (157,8 KiB) | Escritorio (`windows`/`linux`/`macos`), **SNES**, **GBA**, **Genesis**, **PC-FX**, **3DO**, **GameCube**, **Wii**, **3DS**, **Switch**, **PS2**, **PSP**, **Xbox**, **NDS**, **N64** y **Dreamcast** (11–16 pantallas, largo SMB1). |

**SNES con niveles completos (metatiles 16×16 + colisión 1-bit):** en SNES
(`tools/make_snes_native_level.py`, `tools/make_snes_map_header.py` y
`src/ports/snes_native/src/platform.c`) los 50 mapas de `levels_wide/` se
guardan como índices de metatile de **1 byte por celda** en orden columna-mayor
(`macondo_snes_metatiles[]` + `macondo_snes_level_maps[]`, 165.292 B en lugar
de >1,2 MB preexpandido, e incluso 62 KiB menos que los antiguos mapas de 40
columnas), y la colisión se empaqueta a **1 bit por celda** (20.475 B). El
anillo BG1 de 64 columnas en `platform.c` usa índices de 16 bits para soportar
scroll hasta 4.000 px sin desbordamiento.

Como los valores del script son de 16 bits y las posiciones van en 1/32 px
(máximo 1023 px), en los Tiers 1 y 2 (`SW_WIDE = SW_MAP_TIER > 0`) las
posiciones son relativas a la columna `org_t`, que avanza 16 columnas cada vez
que la cámara pasa de 256 px (`rebase_world` en `modules/level.maco`).
El límite de 255 columnas viene del motor (las claves de celda y el overlay
de escritorio usan 8 bits por columna), por eso no se llega a 270.

**Ladrillos rotos:** en escritorio un ladrillo roto se borra del mapa con
`map_set` (el mismo overlay que usan GB/NES/NGPC). Solo la SNES, que no
edita el mapa, lo tapa con un sprite.

## Otros ports de Macondo

El mismo `main.maco` compila para el resto de ports con dos ajustes por
capacidad, ambos en tiempo de preprocesado:

- **Niveles de sprites** (`tools/generate_asset_lists.py` →
  `config/sprite_ids.maco` y `config/assets.maco`). Las consolas con pocos
  patrones reutilizan el fotograma más cercano para los que faltan:
  - GB: 32 sprites (el gato de fuego usa los gráficos del gato grande).
  - GBC, Mega Duck y TMS9918 (SG-1000, ColecoVision, MSX/MSX2): 30 sprites.
  - SMS, Game Gear y C64/C128/MEGA65: 15 sprites (sin animación de caminar ni
    versión mirando a la izquierda).
- **`SW_LITE_MAPS`** (en `main.maco`). Los ports que convierten cada mapa en
  un mapa de bits de 640×240 (MS-DOS, N64, Neo Geo, CD32, GP32, Archimedes,
  PC-98, Super A'Can) y los de 64 KiB sin bancos (CPC, ZX, Atari, Lynx,
  Plus/4, Oric, C64, Supervision, TMS9918, PCE, BBC, VIC-20, Apple II, X16,
  Dragon, Thomson) no caben con 50 mapas. En ellos se juegan igualmente las
  50 etapas en orden, pero los mundos 2-5 repiten los diez trazados del
  mundo 1.
- Channel F, Odyssey 2 y los ports *nano* compilan la escena portable
  `common/fallback_scene.maco`, no el juego.

## Estructura

| Archivo | Contenido |
|---|---|
| `main.maco` | Recursos por plataforma, entidad `Runtime` (actor de cámara), estados y HUD. |
| `config/constants.maco` | IDs, geometría y texto por consola, constantes de física. |
| `config/state.maco` | Variables globales (≤64) y arrays (64 celdas). |
| `config/levels_data.maco` | Selección del mapa de cada nivel. |
| `modules/physics.maco` | Colisión AABB contra el mapa. |
| `modules/level.maco` | Inicio de nivel, aparición de enemigos, bloques y escombros. |
| `modules/player.maco` | Movimiento, salto, daño, muerte, bandera y castillo. |
| `modules/enemies.maco` | IA y contactos de enemigos. |
| `modules/items.maco` | Power-ups, bolas de fuego, escombros. |
| `modules/render.maco` | Dibujo con `draw_sprite`. |
| `tools/generate_assets.py` | Tiles, sprites (color y GB) y audio `.m8t`. |
| `tools/generate_levels.py` | Los 50 mapas Tiled de consola (`levels/`, 40×15) y los de escritorio (`levels_wide/`, 180–250×15). |

## Compilar

```powershell
python examples/test/50level/tools/generate_assets.py
python examples/test/50level/tools/generate_levels.py
.\macoc.exe --port nes  examples/test/50level/main.maco build/sir_whiskers.nes
.\macoc.exe --port snes examples/test/50level/main.maco build/sir_whiskers.sfc
.\macoc.exe --port gb   examples/test/50level/main.maco build/sir_whiskers.gb
.\macoc.exe --port ngpc examples/test/50level/main.maco build/sir_whiskers.ngc
```

Controles: cruceta, A = saltar, B = correr / bola de fuego, START = empezar / pausa.
