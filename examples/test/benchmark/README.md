# Macondo benchmark low-spec

Escena interactiva de carga para comparar la VM del motor en escritorio, PS1, SNES y el port experimental de Genesis específico de este benchmark. La VM inicia 20 sprites de «tiles» reciclados, ocho actores animados y un controlador. Cada nivel añade actores mientras `entities < limit`, donde `limit` es el límite de sprites de la plataforma (ver tabla); en escritorio se repiten 32 oleadas (256 actores) por frame para alcanzar el máximo de 32 767 entidades y más de 30 000 sprites en pocos segundos. Los actores prueban posición `x`/`y`, cambio de `graph`, `flip` horizontal y estado `v0`/`v1`. También se utilizan un fondo BMP, un mapa Tiled, fuente, efecto WAV y música en bucle.

## Ejecutar y compilar

Desde la raíz del proyecto en Windows:

```powershell
.\.toolchain\mingw\mingw64\bin\mingw32-make.exe -f Makefile.windows benchmark-example
.\build\exports\benchmark\benchmark.exe
```

En Linux: `make benchmark-example` y `./build/exports/benchmark/benchmark`. El generador `python tools/make_benchmark_resources.py` crea los dos BMP de la banda; el resto de los recursos se comparte con los ejemplos existentes.

Con las toolchains de consola instaladas se pueden producir las imágenes así:

```text
macoc --port ps1 examples/benchmark/main.maco benchmark.cue
macoc --port snes examples/benchmark/main.maco benchmark.sfc
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build_genesis_benchmark.ps1
```

Las imágenes generadas en este entorno están en `build/exports/benchmark-ps1/macondo_ps1.cue` (junto a `macondo_ps1.bin`), `build/exports/benchmark-snes-port/macondo_snes.sfc` y `build/exports/benchmark-genesis/benchmark.bin`. Para PS1 conserva juntos el `.cue` y el `.bin`. La ruta de Genesis usa un proyecto SGDK separado y ejecuta el P-code del benchmark con la VM; es experimental y su HAL solo soporta los recursos específicos de este ejemplo. La exportación histórica `macoc --port genesis ... archivo.bin` sigue creando el juego de plataformas nativo, no esta ROM. GBA todavía no ejecuta la VM ni este benchmark.

## Controles

- **FIRE** mantenido (espacio/Z, PS1 Cross/Circle, SNES A/B, Genesis A/B/C): agrega ocho actores por oleada y frame hasta `limit` (en escritorio se ejecutan 32 oleadas = 256 actores por frame para llegar a los 32 767 en pocos segundos); al pulsar suena el efecto.
- **ENTER/START**: reinicia entidades, capa y nivel; la música continúa.
- **Arriba**: cicla la capa `layer`: 0 sin mapa → 1 mapa Tiled finito → 2 mapa Tiled **infinito** (`start_scroll(tiled, MAP_BENCH, 2, 0)`) → 3 bitmap **infinito** (`start_scroll(sprite, SPR_BG, 1, 1)`).
- **Abajo**: apaga mapa y scroll (`layer` = 0).
- **Izquierda**: cicla el modo de render de escritorio (`mode`): 0 inmediato, 1 atlas, 2 instanciado. En consolas no tiene efecto (siempre usan su ruta nativa) y `mode` queda en 0.
- **Derecha**: reproduce el efecto de sonido.
- **Alt+Enter** (escritorio): pantalla completa sin bordes; las mismas teclas restauran la ventana.

## Límites por plataforma

| Plataforma | Entidades VM | `limit` (sprites/frame) | Ruta de dibujo nativa |
|---|---|---|---|
| Escritorio | 32767 | 32767 (HAL: 32768) | atlas + lote de raylib o instancing GLSL 330 |
| PS1 | 256 | 256 (HAL: 1024) | `SPRT` + `DR_TPAGE` (24 B) en lugar de `POLY_FT4` (40 B) si no hay escala ni espejo |
| SNES | 64 | 64 (OAM: 128) | cola OAM con rotación cuando hay más de 17 objetos |
| Genesis | 80 | 80 (SAT: 80) | frames precargados en VRAM; rotación cuando hay más de 20 |

## Métricas

- **fps**: cuadros ejecutados por segundo, calculados sobre una ventana de al menos un segundo. En escritorio se usa un reloj de milisegundos; en PS1 y SNES, el contador VBlank y la frecuencia NTSC/PAL; en Genesis, el reloj de SGDK de 300 ticks por segundo. Incluye la espera de sincronización, cargas, lógica, dibujo y medición; no es tiempo de CPU/GPU aislado. Se actualiza tras la primera ventana; `-1` indica reloj no soportado.
- **entities**: número real de entidades activas al muestrear, incluido el controlador invisible.
- **sprites**: llamadas de sprite que la VM envió al HAL durante el frame anterior, después del culling; no equivale a píxeles visibles ni a objetos aceptados por el hardware. No incluye fondo, texto, scroll ni tiles del mapa Tiled.
- **culled**: sprites descartados por el culling de cámara (fuera de 320x240 con 32 px de margen) o por superar el límite del HAL.
- **limit**: `sprite_limit()`, el mínimo entre el límite del HAL y el pool de entidades.
- **mode** / **layer**: modo de render actual y capa de scroll seleccionada.
- **level**: lotes de oleadas agregados (una oleada de 8 actores por frame en consolas; 32 oleadas = 256 actores por frame en escritorio).

Anota FPS y los otros contadores tras estabilizar cada nivel durante varios segundos; repite con el mapa desactivado y activado. El límite de 50/60 Hz y la sincronización vertical impiden interpretar 50/60 FPS como capacidad máxima; un emulador puede no representar fielmente el hardware. No hay métricas de memoria ni tiempos de GPU/CPU individuales.

La banda inferior sigue siendo una **simulación con sprites reciclados**; las capas 2 y 3 son el scroll infinito real de cada plataforma (ver «API de dibujo y scroll»). El mapa Tiled se carga por separado y es finito: PS1 dibuja el mapa convertido, SNES usa la representación de plataformas del port, Genesis emplea el mapa convertido a SGDK y escritorio usa actualmente un mapa procedural. En Genesis se usa el color de fondo del VDP en lugar del BMP, la fuente del sistema y música/efectos sintetizados por PSG en lugar de los WAV; las operaciones no implementadas, como pausas individuales, fades y persistencia, no tienen efecto. Tampoco todos los ports soportan las mismas propiedades: `flip` es horizontal; no se prueban rotación, escala ni transparencia por sprite. SNES tiene límites de OAM y sprites por línea, por lo que algunas llamadas pueden no aparecer aunque el contador de la VM aumente. Consulte los `PORTING.md` para otras limitaciones.


## Resultados medidos

Escritorio (`mingw32-make -f Makefile.windows render-stress` y `bench_render_modes.exe N`; HAL real de raylib, sin límite de 60 Hz, cuatro texturas intercaladas; GPU de este equipo):

| Sprites/frame | Inmediato | Atlas | Instanciado |
|---|---|---|---|
| 10 000 | 5.31 ms (188 fps) | 0.65 ms (1543 fps) | 0.50 ms (2017 fps) |
| 50 000 | 25.58 ms (39 fps) | 2.96 ms (337 fps) | 1.80 ms (557 fps) |

Consolas: las tres ROMs compilan con los cambios (`benchmark-genesis/benchmark.bin`, `benchmark-snes-port/macondo_snes.sfc`, `benchmark-ps1/macondo_ps1.cue`), pero en este entorno no hay emulador, por lo que **no hay FPS medidos en consola**. Las mejoras son estructurales: PS1 ocupa 24 B por sprite en lugar de 40 B y duplica el buffer de paquetes (de ~800 a ~2700 sprites por frame); Genesis ya no hace DMA de tiles al cambiar de frame de animación; SNES y Genesis rotan el orden de OAM/SAT para que los sprites que sobrepasan el límite por scanline parpadeen en lugar de desaparecer. Para comparar, anota `fps`, `sprites` y `culled` por nivel en un emulador con la ROM anterior y la nueva.

## API de dibujo y scroll

- `set_render_mode(RENDER_IMMEDIATE|RENDER_ATLAS|RENDER_INSTANCED)` o con una variable; `get_render_mode(var)`. Por defecto se usa atlas. Si el shader de instancing no compila, el HAL usa el atlas.
- `sprite_limit(var)`, `culled_sprites(var)`.
- `start_scroll(sprite|tiled, id, vel_x, vel_y)` / `stop_scroll()`: capa infinita que se repite al llegar al final. Escritorio: textura con wrap `REPEAT` o tiles visibles en módulo del mapa. PS1: solo las copias o tiles que cubren la pantalla. SNES: bitmap por scroll de hardware de BG1 (mapa de 256x256 que el PPU repite; velocidad en píxeles de SNES) y mapa por OAM en módulo. Genesis: solo mapa Tiled, por streaming de columnas en el plano A de 64 columnas y scroll horizontal del VDP (sin fondos bitmap; vertical ignorado).