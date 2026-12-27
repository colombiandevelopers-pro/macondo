# Resolución automática, HUD responsivo y sprites de mundo

Este documento explica cómo Macondo evita que un juego se vea bien en una
consola y mal en otra cuando cambia el tamaño de pantalla, el recorte vertical
del mapa Tiled o el espacio libre para el HUD. El caso que originó estos
cambios fue **Siege of Avalon en Casio Loopy** (`256×224`, mapa `640×240`
recortado 16 px arriba), pero los mecanismos son genéricos para todos los
puertos.

## 1. Qué se detecta en tiempo de compilación

El compilador genera estas macros para cada `--port` desde la misma tabla de
presupuestos que usan los exporters nativos:

| Macro | Significado |
| --- | --- |
| `MACONDO_SCREEN_W` / `MACONDO_SCREEN_H` | Vista lógica en píxeles de script (`MACO_VIEW_W/H`). |
| `MACONDO_CAM_Y` | Recorte vertical del mundo de 640×240 (`MACO_CAM_Y`). |
| `MACONDO_MAX_ENTITIES` | Cupo de entidades del export nativo. |
| `MACONDO_ARRAY_BUDGET` | Cupo de celdas de arreglos del export nativo. |

`platform_budgets` en `src/compiler/platform_preprocessor.h` se mantiene
sincronizado con los valores que escriben los exporters. En particular Loopy
quedó registrado como `{52, 32, 1024, 16}` (32 entidades, 1024 celdas,
`CAM_Y = 16`), de modo que `MACONDO_CAM_Y` ya no vale 0 en Loopy.

### Auditoría de resoluciones de los 99 puertos

`platform_screen_w/h` ahora tiene una entrada alineada con `platform_names`
(con `_Static_assert` en el propio header) y se auditó contra los
`MACO_VIEW_W/H` que escriben los exporters y `tools/target_profiles.py`. Se
corrigieron nueve puertos que tenían el valor físico de pantalla o un valor
obsoleto en lugar de su viewport de script:

| Puerto | Antes | Ahora | Motivo |
| --- | --- | --- | --- |
| `neogeo` | 320×224 | 320×240 | El exporter y `target_profiles` usan view 320×240 (el hardware muestra 320×224). |
| `neogeocd` | 320×224 | 320×240 | `_build_neogeocd_cue` escribe `MACO_VIEW_H 240`. |
| `pcfx` | 320×240 | 256×240 | `build_pcfx_cue` y el backend usan 256×240. |
| `pc88` | 320×200 | 640×200 | `_pc88_compile_variant` y el backend usan 640×200. |
| `vb` | 384×224 | 320×224 | El view de script es 320×224, centrado en el framebuffer VIP de 384×224. |
| `playdate` | 400×240 | 320×240 | `_build_playdate_pdx` usa 320×240 y el backend lo centra en el LCD 400×240. |
| `x68000` | 320×240 | 320×200 | `_build_x68000_payload` centra un view 320×200 en el modo de 512×512. |
| `archimedes` | 320×256 | 320×200 | `build_level4` y `ARC_W/H` usan un view 320×200 dentro de MODE 9 (320×256). |
| `gamecom` | 200×160 | 320×240 | El runtime Nano usa espacio de script 320×240 y lo escala al LCD 200×160. |

Casos especiales que se mantienen deliberadamente:

- `lynx` sigue en 160×96 porque es exactamente el `MACO_VIEW_W/H` que escribe
  `build_port.py` (el framebuffer físico es 160×102).
- `snes` usa 320×240 como vista virtual por defecto; los niveles marcados con
  `MACONDO_SNES_FULL_WIDTH` pueden configurar 256×224 al exportar.
- Los puertos Nano (`vectrex`, `intv`, `atari2600`, `vsmile`, `gamecom`)
  trabajan en 320×240 y escalan a su salida física.
- `odyssey2` conserva 160×200 y `channelf` 128×64, el espacio que espera su
  backend directo.

Las tablas de `documentation/macondo.html` y de los READMEs pueden citar la
resolución física del hardware (por ejemplo 320×224 en Neo Geo o 400×240 en
Playdate); para maquetar scripts hay que usar siempre `MACONDO_SCREEN_W/H` o
las macros `MACO_UI_*`, nunca el tamaño del LCD.

## 2. Helpers responsivos compartidos

`examples/common/responsive_ui.maco` se incluye automáticamente desde
`examples/common/platform_caps.maco` y expone todas las declaraciones generales
de UX/HUD, derivadas de `MACONDO_SCREEN_W/H/CAM_Y`. Son macros object-like
válidas en `#if` y en expresiones de script.

### Viewport y clasificación

| Macro | Valor / uso |
| --- | --- |
| `MACO_UI_W`, `MACO_UI_H` | Vista lógica (`MACONDO_SCREEN_W/H`). |
| `MACO_UI_HALF_W`, `MACO_UI_HALF_H` | Mitad de la vista. |
| `MACO_UI_CAM_Y`, `MACO_UI_WORLD_CAM_Y` | Recorte vertical del mundo (`MACONDO_CAM_Y`). |
| `MACO_UI_LANDSCAPE`, `MACO_UI_PORTRAIT` | Orientación lógica. |
| `MACO_UI_NARROW` | `W < 320`. |
| `MACO_UI_SHORT` | `H < 240`. |
| `MACO_UI_COMPACT` | `W < 320` o `H < 240`. Activa HUD/márgenes compactos. |
| `MACO_UI_TINY` | `W <= 176` o `H <= 152` (handhelds pequeños). |
| `MACO_UI_ROOMY` | `W >= 320` y `H >= 240`. |

### Rejilla de texto

| Macro | Valor / uso |
| --- | --- |
| `MACO_UI_CHAR_W`, `MACO_UI_CHAR_H` | Celda de texto (8×8; SNES usa 10×8 por su escala 4/5). |
| `MACO_UI_COLS`, `MACO_UI_ROWS` | Columnas/filas de texto de la vista (SNES 32×28). |
| `MACO_UI_LINE_H` | Alto de línea (= `MACO_UI_CHAR_H`). |
| `MACO_UI_CENTER_COL`, `MACO_UI_RIGHT_COL` | Columnas de referencia. |

### Área segura y anclajes

| Macro | Valor / uso |
| --- | --- |
| `MACO_UI_MARGIN_X/Y`, `MACO_UI_MARGIN` | Margen (4 px compacto, 8 px normal). |
| `MACO_UI_SAFE_X/Y` | Origen del área segura. |
| `MACO_UI_SAFE_W/H` | Tamaño del área segura. |
| `MACO_UI_SAFE_RIGHT/BOTTOM` | Borde derecho/inferior seguro. |
| `MACO_UI_CENTER_X/Y` | Centro de la pantalla. |
| `MACO_UI_RIGHT_X`, `MACO_UI_BOTTOM_Y` | Anclas derecha/inferior. |

### HUD y filas de texto

| Macro | Valor / uso |
| --- | --- |
| `MACO_UI_HUD_ROWS` | 2 filas compacto, 3 normal. |
| `MACO_UI_HUD_STEP` | 8 px compacto, 16 px normal. |
| `MACO_UI_HUD_X`, `MACO_UI_HUD_Y0` | Origen del HUD (`0, 0`). |
| `MACO_UI_HUD_Y1`, `MACO_UI_HUD_Y2` | Filas 1 y 2 del HUD. |
| `MACO_UI_HUD_H`, `MACO_UI_HUD_BOTTOM` | Altura/fondo de la banda HUD. |
| `MACO_UI_HUD_CENTER_X`, `MACO_UI_HUD_RIGHT_X` | Anclas del HUD. |
| `MACO_UI_ROW0`..`MACO_UI_ROW4` | Filas genéricas de texto. |

### Contenido, títulos y prompts

| Macro | Valor / uso |
| --- | --- |
| `MACO_UI_CONTENT_X/Y` | Origen del contenido (y = 16 compacto / 40 normal). |
| `MACO_UI_CONTENT_W/H` | Tamaño del contenido. |
| `MACO_UI_CONTENT_CENTER_X/Y` | Centro del contenido. |
| `MACO_UI_CONTENT_RIGHT/BOTTOM` | Bordes del contenido. |
| `MACO_UI_PLAY_Y` | Inicio del playfield (= `MACO_UI_CONTENT_Y`). |
| `MACO_UI_TITLE_Y` | Fila del título. |
| `MACO_UI_SUBTITLE_Y` | Fila del subtítulo. |
| `MACO_UI_MENU_Y`, `MACO_UI_MENU_STEP` | Inicio y paso de menú. |
| `MACO_UI_STATUS_Y` | Fila de estado. |
| `MACO_UI_PROMPT_Y`, `MACO_UI_HINT_Y` | Fila inferior para prompts/ayuda. |
| `MACO_UI_TILE`, `MACO_UI_SPRITE`, `MACO_UI_HALF_TILE` | Tamaños de celda/sprite (16/16/8). |

Ejemplo de uso:

```maco
#if MACO_UI_COMPACT
    // HUD 8x8, márgenes de 4 px, menos entidades
#else
    // HUD 320x240 normal
#endif

draw_text("SIEGE OF AVALON", MACO_UI_CONTENT_X, MACO_UI_TITLE_Y);
draw_var(gold, MACO_UI_HUD_X, MACO_UI_HUD_Y0);
draw_text("PRESS A", MACO_UI_CONTENT_X, MACO_UI_PROMPT_Y);
```

`#if` admite ahora aritmética (`+ - * / %`) además de comparaciones y lógica,
así que expresiones como `#if MACO_UI_COLS >= 32` o `#if MACO_UI_HUD_STEP == 8`
funcionan directamente. Los valores compactos/normales se eligen con `#if`
interno (sin ternarios) para que todas las macros sean válidas en `#if`.

Las consolas que escalan coordenadas de forma especial siguen necesitando su
ajuste explícito (por ejemplo SNES con sprites a 4/5 × 14/15, o GB/NGPC con
overlay de tiles), pero la detección de vista estrecha/corta y el HUD compacto
son automáticos.

## 3. `draw_sprite` vs `draw_sprite_world`

Había dos convenciones mezcladas:

- Las **entidades** usan coordenadas de mundo y el runtime resta `scroll_x` y
  `MACO_CAM_Y` al dibujarlas sobre el mapa Tiled.
- `draw_sprite(id, x, y)` es de **pantalla** (HUD, menús, overlays sin cámara).
- Cuando un script usaba `draw_sprite()` para actores colocados sobre celdas
  del mapa (defensores, cursor, segadoras de Siege of Avalon), nadie restaba
  el recorte de cámara y quedaban desplazados en Loopy/Genesis/PCE.

Se añadió la instrucción `draw_sprite_world(id, x, y)` para dibujar sprites en
**coordenadas de mundo**:

```maco
draw_sprite_world(SPR_SQUIRE, cell_x, cell_y); // se alinea con el mapa Tiled
draw_sprite(SPR_CURSOR, hud_x, hud_y);         // coordenada de pantalla
```

Comportamiento:

- En el **VM de escritorio** (`OP_DRAW_SPRITE_WORLD`) el sprite se encola y al
  renderizar se le resta `scroll_x` y `cam_y` del perfil activo solo cuando hay
  un mapa Tiled activo.
- En el **AOT nativo** (`maco_draw_sprite_world`) se activa la característica
  `MACO_ENABLE_WORLD_SPRITES` únicamente si el juego usa la instrucción. En ese
  caso los sprites de script se encolan en orden y se vuelcan en `render_frame`
  después de calcular la cámara, restando `scroll_x` y `MACO_CAM_Y` cuando el
  tilemap está activo. La cola reserva 64 entradas (32 en puertos `LOW_RESOURCE`)
  y no consume RAM en juegos que no usan `draw_sprite_world`.
- El resto de puertos nativos que comparten `maco_core.c` lo heredan sin cambios
  por plataforma; el backend recibe ya las coordenadas finales de pantalla.

Regla práctica:

- Actores/objetos colocados sobre un mapa Tiled → `draw_sprite_world()`.
- HUD, texto, cursores de menú o sprites fuera del mapa → `draw_sprite()`.

## 4. Migración de un ejemplo

1. Incluir `examples/common/platform_caps.maco` (ya incluye
   `responsive_ui.maco`) antes de la configuración del juego.
2. Derivar el modo compacto con `MACO_UI_COMPACT` en lugar de enumerar consolas
   por nombre.
3. Cambiar los `draw_sprite()` que dibujan actores sobre el mapa por
   `draw_sprite_world()` y eliminar restas manuales de `MACO_CAM_Y`.
4. Mantener únicamente las ramas específicas cuando realmente cambia la escala
   de sprites/texto o el método de render (SNES, GB/NES con overlay, etc.).
5. Añadir o ejecutar las pruebas de `tools/test_responsive_ui.py`.

### Ejemplo aplicado: Siege of Avalon

- `config/platform_assets.maco` define
  `SOA_COMPACT (... || MACO_UI_COMPACT)` y el bloque compacto cubre
  automáticamente cualquier vista estrecha/corta (Loopy, Genesis, PCE, 8-bit,
  GBA). Loopy ya no tiene una rama exclusiva ni `SPR_Y_CROP`.
- `gameplay/01_castle_grid.maco` y `gameplay/02_player_cursor.maco` usan
  `draw_sprite_world()` para defensores, segadoras, marcos de selección y
  cursor.
- `examples/hard/siege_of_avalon/README.md` documenta el ajuste.

## 5. Pruebas

`tools/test_platform_resolutions.py` comprueba que:

- Las tablas `platform_names`, `platform_screen_w/h` y `platform_bits` tienen
  exactamente 99 entradas alineadas y sin duplicados.
- Cada valor coincide con la tabla auditada y con `tools/target_profiles.py`.
- Al preprocesar con `macoc --port <puerto>` los 99 puertos exponen el
  `MACONDO_SCREEN_W/H` esperado y `MACO_UI_W/H` coincide con él.

`tools/test_responsive_ui.py` comprueba:

- Que `MACO_UI_W/H/CAM_Y/COMPACT` cambian correctamente para Windows, Loopy,
  GB y Genesis al preprocesar.
- Que `draw_sprite_world()` genera `DRAW_SPRITE_WORLD` y el AOT emite
  `maco_draw_sprite_world(...)` con `MACO_ENABLE_WORLD_SPRITES`.
- En un host C real, que el núcleo AOT resta `scroll_x` y `MACO_CAM_Y` a los
  sprites de mundo y deja intactos los de pantalla, conservando el orden.
- Lo mismo en el VM de escritorio con perfil `256×224`, `cam_y=16`.
- Que Siege of Avalon usa `MACO_UI_COMPACT` y `draw_sprite_world()` sin ramas
  manuales para Loopy.

Además se verificó el cartucho `.bin` de Loopy en MAME con el BIOS `casloopy.zip`:
cursor, marco de selección, segadoras y defensor plantado quedan alineados con
las celdas del mapa, y el HUD compacto cabe en 256×224.

## 6. Límites

- La resolución automática decide modo compacto, columnas/filas y bandas de
  HUD; no puede diseñar por sí sola un HUD artístico para cada juego.
- Los puertos con escalado virtual de sprites/texto (SNES) o con overlays de
  tiles (GB/NES/NGPC) conservan sus reglas propias.
- `draw_sprite_world()` cubre sprites de script; las variantes avanzadas
  (`draw_sprite_ex`) mantienen su semántica actual.
- Si un juego encola más sprites de script que la capacidad de la cola, los
  excedentes se dibujan de inmediato con el recorte vertical de cámara; para
  escenas con más de 64 overlays de mundo conviene dividir el dibujo o aumentar
  el cupo mediante revisión del runtime.
