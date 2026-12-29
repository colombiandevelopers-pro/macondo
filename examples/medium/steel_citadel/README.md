# Steel Citadel

Juego original de defensa de tanques con vista cenital, inspirado en la fórmula
clásica de Battle City (NES, 1985), escrito íntegramente en `.maco` y pensado
para los ports nativos **Game Boy**, **Game Boy Color**, **Neo Geo Pocket
Color**, **Master System**, **Game Gear**, **SG-1000**, **ColecoVision**,
**MSX1**, **WonderSwan Color**, **ZX Spectrum**, **NES**, **Mega Drive /
Genesis**, **Super Nintendo**, **PlayStation Vita** y **escritorio (P-code)**
de Macondo Game Engine.

## Controles

| Acción | Game Boy / GBC | NGPC | SMS / GG / SG-1000 / Coleco / MSX / ZX | WonderSwan | NES | Super Nintendo | PS Vita |
|---|---|---|---|---|---|---|---|
| Mover el tanque | Cruceta (4 direcciones) | Cruceta (4 direcciones) | Cruceta (4 direcciones) | Cruceta (4 direcciones) | Cruceta (4 direcciones) | Cruceta (4 direcciones) | Cruceta (4 direcciones) |
| Disparar | `A` / `B` (`FIRE`) | `A` (`FIRE`) | `A` / `B` (`FIRE`) | `A` / `B` (`FIRE`) | `A` (`FIRE`) | `A` / `B` (`FIRE`) | `Cross` (`FIRE`) |
| Confirmar / empezar | `START` (`ENTER`) | `OPTION` (`ENTER`) | `START` / botón de acción (`ENTER`) | `START` (`ENTER`) | `START` (`ENTER`) | `START` (`ENTER`) | `START` (`ENTER`) |

* El cañón dispara mientras se mantiene pulsado `FIRE`, respetando la recarga
  y el límite de una bala aliada activa.
* En el menú: `PRESS ENTER TO START` → selección de etapa (`LEFT`/`RIGHT`) →
  `ENTER` para jugar.
* En pausa no hay botón dedicado: al perder el águila o la última vida se
  muestra `GAME OVER` de inmediato con el marcador, seguido de `PRESS START`;
  al pulsar `START` (`ENTER`) se vuelve al menú principal.

## Mecánicas

* **Arena 13×13 en SNES, NES, PlayStation Vita y escritorio (208×208 px,
  tamaño NES original):** el tablero lógico empaqueta cuatro celdas de 3 bits
  por entero; el tablero 13×13 usa 43 enteros. SNES/escritorio/Vita los guardan
  en `int grid[64]` (presupuesto máximo de arreglos en 8-bit; SNES y Vita usan
  el resto para su lista de celdas destructibles), mientras que NES declara
  `int grid[43]` para ahorrar RAM en los 2 KiB de la consola. En
  GB/GBC/NGPC/SMS/GG/SG-1000/Coleco/MSX/WonderSwan/ZX se conserva el tablero
  compacto 8×8 (64 celdas, una por entero) por el límite de pantalla y de
  arreglo de 8 bits.
* **Dos etapas de inspiración clásica:** la primera combina columnas de
  ladrillo, acero, hielo, agua y bosque; la segunda añade lagos, placas de
  hielo, bosques y muros de ladrillo con acero. En SNES/escritorio/Vita el
  águila ocupa la celda central inferior y está protegida por cinco ladrillos
  (arriba, izquierda y derecha); en el resto de consolas compactas ocupa dos
  celdas con seis ladrillos.
* **Movimiento en cuadrícula:** cuatro direcciones, sin diagonales, con
  *corner-snapping* suave (alineación automática al carril más cercano,
  redondeando a la celda más próxima también en SNES) y colisión pixel a pixel
  contra el terreno. En SNES la bala sondea la celda bajo el centro del
  proyectil para que el impacto coincida con el dibujo del disparo.
* **Terrenos:**
  * **Ladrillo:** destructible por cualquier disparo; el dibujo muestra
    hiladas alternas con mortero oscuro.
  * **Acero:** bloquea todos los disparos salvo el del jugador en Tier 4.
  * **Agua:** bloquea a los tanques; las balas la sobrevuelan.
  * **Bosque:** deja pasar tanques y balas; oculta visualmente al tanque que
    está dentro.
  * **Hielo:** al soltar la cruceta el tanque conserva inercia y sigue
    deslizándose hasta salir del hielo o chocar.
  * Los cinco terrenos se dibujan con motivos originales de 16×16 (ladrillo,
    placas de acero biseladas, olas, follaje y cristal de hielo) en las tres
    consolas.
* **Base (Águila):** si un disparo —enemigo o aliado— alcanza una celda de la
  base, se activa `GAME OVER` inmediato con el mensaje en pantalla. El
  power-up Pala repara y convierte temporalmente los muros de la base en acero
  (cinco en SNES/escritorio/NES/Vita, seis en el resto).
* **Enemigos:** 20 por nivel, en cuatro variantes: Básico (100 puntos),
  Rápido (200), Tiro Rápido (300) y Blindado (400, 4 impactos y cañón rápido).
  Aparecen por un spawner temporizado en tres/cinco carriles superiores y su
  IA patrulla con prioridad hacia abajo y hacia la columna de la base. El 4.º,
  11.º y 18.º enemigo parpadean como objetivos especiales: su primer impacto
  libera el parpadeo y suelta un power-up; cuando aparece el siguiente objetivo
  parpadeante, el power-up anterior desaparece.
* **Power-ups (6):** Estrella (Tier 1→4: velocidad de proyectil, dos disparos
  simultáneos desde Tier 3 y destrucción de acero en Tier 4), Granada
  (destruye a todos los enemigos activos), Reloj (congela enemigos), Pala
  (acero temporal y reparación de la base), Escudo (invulnerabilidad temporal)
  y Vida extra (icono de tanque). Todos otorgan 500 puntos al recogerlos y
  aparecen en 16 posiciones aleatorias de los bordes libres (columnas 0 y 12
  en SNES/NES/escritorio/Vita; 0 y 7 en las consolas de tablero compacto) con probabilidades clásicas: Estrella
  y Granada 2/8, el resto 1/8. Perder una vida reinicia el Tier a 1.
* **Dos etapas** (`level_1`, `level_2`) con selección de nivel y victoria final
  tras completar ambas. El récord se conserva con
  `save_var(high_score)` / `restore_var(high_score)`.

## Compilación

Genera los recursos originales (sprites 16×16, tiles, mapas Tiled y tonos
`.m8t`) y compila para cada consola:

```powershell
python examples/medium/steel_citadel/make_assets.py

# Escritorio (P-code; los recursos se resuelven junto al .pcode)
.\macoc.exe examples/medium/steel_citadel/main.maco examples/medium/steel_citadel/main.pcode
.\macorun.exe examples/medium/steel_citadel/main.pcode

# Consolas nativas
.\macoc.exe --port gb     examples/medium/steel_citadel/main.maco build/exports/steel_citadel.gb
.\macoc.exe --port gbc    examples/medium/steel_citadel/main.maco build/exports/steel_citadel.gbc
.\macoc.exe --port ngpc   examples/medium/steel_citadel/main.maco build/exports/steel_citadel.ngc
.\macoc.exe --port sms    examples/medium/steel_citadel/main.maco build/exports/steel_citadel.sms
.\macoc.exe --port gg     examples/medium/steel_citadel/main.maco build/exports/steel_citadel.gg
.\macoc.exe --port sg1000 examples/medium/steel_citadel/main.maco build/exports/steel_citadel.sg
.\macoc.exe --port coleco examples/medium/steel_citadel/main.maco build/exports/steel_citadel.col
.\macoc.exe --port msx    examples/medium/steel_citadel/main.maco build/exports/steel_citadel.rom
.\macoc.exe --port wswan  examples/medium/steel_citadel/main.maco build/exports/steel_citadel.ws
.\macoc.exe --port zx     examples/medium/steel_citadel/main.maco build/exports/steel_citadel.tap
.\macoc.exe --port nes    examples/medium/steel_citadel/main.maco build/exports/steel_citadel.nes
.\macoc.exe --port genesis examples/medium/steel_citadel/main.maco build/exports/steel_citadel.bin
.\macoc.exe --port snes   examples/medium/steel_citadel/main.maco build/exports/steel_citadel.sfc
.\macoc.exe --port vita   examples/medium/steel_citadel/main.maco build/exports/steel_citadel.vpk
```

Todas las consolas compactas usan el mismo tablero 8×8 y el runtime de overlay
(`map_set`) en lugar de `rebuild_terrain_entities`, que queda reservado a SNES y
PlayStation Vita:

* **Master System / Game Gear / ZX Spectrum**: runtime de tiles/overlay con
  sprites de 16 colores o 1 bpp reutilizando poses de enemigo para respetar el
  presupuesto de patrones.
* **SG-1000 / ColecoVision / MSX1**: runtime TMS9918 (256×192) con sprites
  monocromos de 16×16 y overlay de mapa.
* **WonderSwan Color**: tiles 4bpp y sprites de 16×16 sobre 224×144.
* **Game Boy Color**: reutiliza los recursos de Game Boy (3 tonos + color por
  paleta) con el runtime GBDK.

Para caber en las 256 piezas de patrón BG+OBJ, SMS/GG/ZX usan una hoja de
terreno de 6 tiles y reutilizan dos poses por variante de enemigo (el runtime
de SMS/GG duplica cada frame espejado en VRAM); en Coleco/SG-1000/MSX el
runtime TMS9918 convierte cada sprite a una silueta monocroma de 16×16.

En NES el tablero y el panel comparten el mapa Tiled de 40×15 celdas (256×240
píxeles visibles) y las celdas destruidas o blindadas por la pala se actualizan
con `map_set` sobre la tabla de parches de overlay. El exportador elige
automáticamente el perfil NROM o, si el código/datos no caben, el perfil MMC3
con bancos de eventos (`steel_citadel.nes` resultante).

En escritorio el tablero 13×13 se dibuja con el mapa de script generado en
`config/script_maps.maco` (reflejo de las celdas del mapa estático SNES sobre
`assets/snes/tiles.png`) y se actualiza con `map_set` al destruir terreno o
usar la pala. La vista usa 256×224 sin escalado: tablero de 208×208 píxeles y
panel lateral de 48 píxeles; los sprites de 16×16 se centran en celdas de
16×16 píxeles.

En PlayStation Vita (320×240, sprites centrados de 16×16) se reutilizan el mapa
estático SNES (`level_*_snes.json` sobre `assets/snes/tiles.png`), los sprites
SNES y el audio WAV del proyecto. Las celdas destructibles que cambian se
superponen con entidades `Terrain` ligeras (como en SNES), con el mismo
presupuesto de 12 entidades de juego dentro del límite de 32 del runtime.

En Mega Drive / Genesis (320×224, `MACO_CAM_Y = 16`) se usa el mismo tablero
empaquetado 13×13 y el panel lateral, con mapas estáticos propios
(`assets/maps/level_*_genesis.json`) que desplazan una fila de 16 píxeles el
diseño SNES para que el recorte superior de la cámara no oculte la primera fila.
Las celdas destructibles se actualizan con entidades `Terrain` ligeras, del
mismo modo que en SNES y Vita.

Los recursos se seleccionan con `#if` por plataforma desde
`config/platform_assets.maco`:

* `assets/gb/*` y `assets/maps/*_gb.json`: sprites 16×16 monocromos de 3 tonos +
  transparencia con siluetas distintas para cada variante de tanque, tiles
  2bpp de 16×16 y audio `.m8t`.
* `assets/ngpc/*` y `assets/maps/*_ngpc.json`: sprites 16×16 a color con máximo 3
  colores opacos + transparencia por tile 8×8, tiles 2bpp de 16×16 y audio
  `.m8t`.
* `assets/snes/*` y `assets/maps/*_snes.json`: paleta compartida, hoja de 13 tiles,
  sprites de superposición de terreno, mapa estático sin escalar
  (`snes_unscaled` con el tablero inicial y el panel de etiquetas) y audio
  `.m8t` convertido a BRR. PlayStation Vita reutiliza estos sprites y mapas,
  pero con el audio WAV del proyecto; Genesis reutiliza los sprites y la hoja
  de tiles con los mapas desplazados `level_*_genesis.json`.
* `assets/nes/*` y `assets/maps/*_nes.json`: sprites 16×16 en cuatro paletas de 3
  colores + transparencia, hoja de 13 tiles (terrenos, panel y etiquetas),
  mapas de 40×15 con el tablero 13×13 y audio `.m8t` convertido a tonos APU.
* `assets/sms/tiles.png` / `assets/gg/tiles.png` y `assets/maps/*_sms.json` /
  `assets/maps/*_gg.json`: hoja compacta de 6 tiles de terreno y mapas 40×15 vacíos
  que se pintan con `map_set`; los sprites y el audio se comparten con
  `assets/snes/` (también usados por SG-1000, ColecoVision, MSX, WonderSwan,
  ZX y el fallback compacto).

## Presupuesto y adaptación por consola

| Consola | Tablero | Entidades simultáneas | Enemigos | Balas | Arreglos | HUD |
|---|---|---|---|---|---|---|
| Game Boy / GBC (`gb`, `gbc`) | 8×8 | 8 | 3 | 2 | `grid[64]` | 1 fila superior compacta |
| NGPC (`ngpc`) | 8×8 | 8 | 3 | 2 | `grid[64]` | 1 fila superior compacta |
| SMS / GG (`sms`, `gg`) | 8×8 | 8 | 3 | 2 | `grid[64]` | 1 fila superior compacta |
| SG-1000 / ColecoCV (`sg1000`, `coleco`) | 8×8 | 8 | 3 | 2 | `grid[64]` | 1 fila superior compacta |
| MSX1 / ZX (`msx`, `zx`) | 8×8 | 8 | 3 | 2 | `grid[64]` | 1 fila superior compacta |
| WonderSwan Color (`wswan`) | 8×8 | 8 | 3 | 2 | `grid[64]` | 1 fila superior compacta |
| NES (`nes`) | 13×13 | 8 | 3 | 2 | `grid[43]` empaquetado | panel lateral derecho clásico |
| Mega Drive / Genesis (`genesis`) | 13×13 | 12 (de 32) | 5 | 4 | `grid[64]` empaquetado | panel lateral derecho clásico |
| SNES (`snes`) | 13×13 | 12 (de 32) | 5 | 4 | `grid[64]` empaquetado | panel lateral derecho clásico |
| PlayStation Vita (`vita`) | 13×13 | 12 (de 32) | 5 | 4 | `grid[64]` empaquetado | panel lateral derecho clásico |
| Escritorio | 13×13 | 12 | 5 | 4 | `grid[64]` empaquetado | panel lateral derecho clásico |

El pool de 8-bit es exactamente `1 Base + 1 Jugador + 3 Enemigos + 2 Balas +
1 Power-Up = 8`. En SNES y PlayStation Vita el pool de gameplay es `1 Base +
1 Jugador + 5 Enemigos + 4 Balas + 1 Power-Up = 12` y las superposiciones de
terreno modificado (hasta 20 celdas destruidas o blindadas por la pala) se
añaden como entidades `Terrain` ligeras sin `ON_UPDATE`, dentro del límite de
32 entidades del runtime.

En las consolas compactas y NES el terreno se dibuja sobre el mapa Tiled
precargado con la tabla de parches de overlay (`map_set`, 64 parches como
máximo). En SNES y PlayStation Vita se usa un mapa Tiled sin escalar
(`snes_unscaled`) de 208×208 px para el tablero 13×13 y un panel lateral de
48 px con etiquetas estáticas apiladas sobre sus valores; solo las celdas
destructibles que cambian (ladrillo/acero destruido o muro blindado por la
pala) reciben un sprite de superposición de 16×16. El HUD de
SNES/escritorio/Vita ocupa el panel lateral derecho (etiquetas en el mapa y
seis valores con `draw_var`) y el del resto de consolas una única fila
superior con `draw_text`/`draw_var`. Los enemigos se reparten en dos fases de actualización
para respetar el presupuesto de CPU de 8/16 bits.

## Estructura

* `main.maco`: punto de entrada, includes, variables globales y `WORLD`
  (guarda/récord, música, fundido y arranque del director `Base`, que ejecuta
  cada frame el menú `PRESS ENTER TO START`, selección de etapa, estados de
  juego, Game Over/Victoria y HUD condicional).
* `config/platform_assets.maco`: constantes, geometría, límites de pool,
  `ASSET` por plataforma y `#if` de `gb`/`gbc`/`ngpc`/`sms`/`gg`/`sg1000`/
  `coleco`/`msx`/`wswan`/`zx`/`nes`/`snes`/`vita`/`desktop`.
* `config/script_maps.maco`: mapa de script 40×15 para escritorio, generado
  por `make_assets.py` a partir del mismo layout de las etapas.
* `gameplay/01_map_logic.maco`: tablero 8×8, destrucción, pala, detección de
  terreno, helpers compartidos, flujo de escenas y entidad `Base` (tipo 0).
* `gameplay/02_player.maco`: entidad `Player`, movimiento, hielo, Tiers 1–4,
  escudo y disparo limitado.
* `gameplay/03_enemy.maco`: entidad `Enemy`, IA en cuadrícula, spawner
  temporizado (en `01_map_logic`), variantes, parpadeo y drop de power-ups.
* `gameplay/04_bullet.maco`: entidad `Bullet`, colisiones y cancelación.
* `gameplay/05_powerup.maco`: entidad `PowerUp` y los seis efectos.
* `make_assets.py`: generador reproducible de todos los recursos originales.
