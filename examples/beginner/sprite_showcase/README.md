# Sprite Lab — demostración de sprites en Macondo

Escena interactiva para el port de escritorio (raylib) que usa **todas** las
propiedades de sprite que expone la VM de Macondo y las funciones de dibujo
que las rodean.

## Qué se demuestra

La VM solo permite escribir seis propiedades por entidad:

| Propiedad | Uso en el ejemplo |
|---|---|
| `x`, `y` | Movimiento, límites de pantalla, spawn y reposición aleatoria de monedas |
| `graph` | Cambio de cuadro: giro de moneda de 4 cuadros, caminata de 2 cuadros, intercambio gem→star |
| `flip` | Los cuatro valores: `0` normal, `1` espejo horizontal, `2` espejo vertical, `3` ambos |
| `v0` | Dirección/velocidad de patrulla, estado de movimiento y velocidad de partículas |
| `v1` | Reloj de animación y temporizador de estado |

Además se ejercitan:

- `spawn`, `destroy`, `collision`, `random` en propiedades, `play_sound`,
  `play_music`, `draw_background`, `set_tilemap`, `start_scroll`,
  `stop_scroll`, `fade_in`, `set_fade_color`, `set_font`, `set_text_color`,
  `draw_text`, `draw_var`, `save_var` / `restore_var`.
- `draw_sprite(id, x, y)` para dibujar un sprite directamente desde el script
  (solo escritorio y PS1), con culling y límite compartido.
- `set_render_mode` / `get_render_mode` (inmediato, atlas, instanciado).
- `sprite_limit`, `culled_sprites` y `benchmark_metrics`.
- `clear_scene` para reconstruir la escena desde el controlador.

## Controles

- **Flechas**: mover al jugador.
- **Espacio / FIRE**: lanzar chispas (partículas con velocidad aleatoria).
- **Arriba**: ciclar el modo de render de escritorio
  (`0` inmediato, `1` atlas, `2` instanciado).
- **Abajo**: ciclar la capa de fondo:
  `0` fondo, `1` mapa Tiled, `2` scroll Tiled infinito, `3` scroll de bitmap infinito.
- **Enter**: reiniciar la escena (conserva la puntuación máxima).
- **Alt+Enter**: pantalla completa sin bordes.

## Compilar y ejecutar en Windows

```powershell
mingw32-make -f Makefile.windows sprite-showcase
.\build\exports\sprite_showcase\sprite_showcase.exe
```

También se puede compilar el P-code sin empaquetar:

```powershell
.\macoc.exe examples/sprite_showcase/main.maco build/exports/sprite_showcase/demo.pcode
.\macorun.exe build/exports/sprite_showcase/demo.pcode
```

Los BMP de `assets/` se generan con `python tools/make_sprite_showcase_assets.py`.
El resto de recursos se comparte con `examples/platform` y `assets/`.

> El script usa `draw_sprite`, por lo que el compilador lo rechaza para SNES,
> Genesis y GBA. Para esos ports hay que quitar esa llamada y adaptar los
> recursos; el ejemplo está pensado para escritorio (y, con el pipeline de
> recursos de PS1, también para PS1).

## Matriz de compatibilidad por port

Leyenda: **Sí** = implementado y probado por la VM del port; **Parcial** = solo
una parte; **No** = no existe en ese port o el export nativo no ejecuta la VM.

| Capacidad | Escritorio (raylib) | PS1 | SNES | Genesis (benchmark VM) | GBA (export nativo) |
|---|---|---|---|---|---|
| `x`, `y` | Sí | Sí | Sí | Sí | Posiciones fijas del juego de ejemplo |
| `graph` | Sí | Sí | Sí | Sí | Cuadros fijos del juego de ejemplo |
| `flip` horizontal (bit 0) | Sí | Sí | Sí | Sí | Sí (solo horizontal) |
| `flip` vertical (bit 1) | Sí | Sí | No | No | No |
| `v0`, `v1` | Sí | Sí | Sí | Sí | No (no hay VM) |
| Animación por cambio de `graph` | Sí | Sí | Sí | Sí | Cuadros fijos |
| `draw_sprite(id,x,y)` | Sí | Sí | No | No | No |
| Límite de sprites/frame | 4096 entidades (HAL 16384) | 256 (HAL 1024) | 64 (OAM 128; 17/línea) | 80 (SAT 80) | No aplica |
| Culling de cámara | Sí | Sí | Sí | Sí | No |
| Modos inmediato/atlas/instanciado | Sí | No (ruta nativa) | No (OAM) | No (SAT) | No |
| Fondo BMP | Sí | Sí | Sí (máx. 4, 256×224, 16 colores) | No (color de VDP) | No |
| Mapa Tiled | Sí (mapa procedural del ejemplo) | Sí (hasta 6 capas) | Sí (1 capa, 40×15) | Sí (streaming SGDK) | No |
| Scroll infinito de sprite | Sí | Sí | Sí (BG1) | No | No |
| Scroll infinito Tiled | Sí | Sí | Sí (OAM en módulo) | Sí (solo horizontal) | No |
| Fuente TTF/OTF | Sí | Sí (ASCII, rasterizada al compilar) | No (fuente del sistema) | No (fuente del sistema) | No |
| Fade | Sí | Sí (semitransparencia + dither) | Sí (brillo) | No | No |
| Persistencia | `.sav` junto al ejecutable | Memory card (slot 1) | SRAM (12 variables/2 KiB) | No | No |
| Arreglos y `FUNCTION` | Sí | Sí | No | No | No |

### Lo que no existe en la VM

No hay propiedades de sprite para **escala, rotación, tinte, alfa, origen,
z-index, blend mode, recorte por source-rect ni animación por tiempo**. La
animación se hace cambiando `graph`; el único efecto de transformación es
`flip` (horizontal y, en escritorio/PS1, vertical). El `flip` diagonal solo
existe internamente en los tiles Tiled de PS1.

Si se necesitan esas capacidades en escritorio habría que ampliar la VM, el
formato P-code y el HAL; el ejemplo actual no las inventa.

### Notas por port

- **Escritorio**: es el objetivo del ejemplo. Usa `draw_sprite`, los tres
  modos de render y el atlas/instancing de raylib. El mapa Tiled del escritorio
  es una representación procedural del ejemplo, no un cargador Tiled completo.
- **PS1**: ejecuta la VM y soporta `draw_sprite`, flip H/V, mapas Tiled y
  scroll. El ejemplo compila para PS1, pero requiere los recursos convertidos
  por el pipeline de PS1 y no usa los BMP de escritorio directamente.
- **SNES**: ejecuta la VM con límites de OAM. Ignora `draw_sprite`, el flip
  vertical y los modos de render; la fuente es la del sistema.
- **Genesis**: el export nativo histórico es un juego de plataformas fijo, no
  la VM. Solo el benchmark experimental ejecuta P-code y su HAL cubre los
  recursos de ese benchmark; no soporta fondos BMP, fuente TTF ni fades.
- **GBA**: el export nativo dibuja el juego de plataformas con blitting de BMP
  y flip horizontal; no ejecuta la VM ni estas propiedades.
