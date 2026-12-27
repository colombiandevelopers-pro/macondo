# Siege of Avalon (`examples/hard/siege_of_avalon`)

Juego original de defensa por carriles estilo **Plants vs. Zombies (Android)** ambientado en la **Edad Media / Fantasía Oscura**, escrito íntegramente en **Macondo `.maco`** y compilado de forma nativa AOT (sin VM ni P-code en ROM) para **Escritorio**, **Super Nintendo (`snes`)**, **Game Boy (`gb`)**, **Neo Geo Pocket Color (`ngpc`)**, **NES (`nes`)**, **Neo Geo (`neogeo`)**, **Nintendo 64 (`n64`)**, **Sega Dreamcast (`dreamcast`)**, **GameCube (`gamecube`)**, **Wii (`wii`)** y **Casio Loopy (`loopy`)**.

## Bucle de juego (clon PvZ)

- **Banco de semillas (fila 7 del mapa):** contador de oro + 4 paquetes de defensores + pala. El paquete seleccionado se resalta y muestra su coste; tras plantar entra en **recarga** (tile de arena/reloj en GB/NES/NGPC, sprite de trama en SNES/Escritorio/Wii y puertos con framebuffer) y no se puede volver a usar hasta que termine.
- **Mano / cursor:** se mueve entre la fila de paquetes y las celdas del césped (`5×8`). `A`/`ESPACIO` equivale a **tocar** (tap de Android):
  1. Si hay una moneda de oro bajo la mano, la recoge.
  2. Sobre un paquete, lo selecciona.
  3. Sobre una celda vacía del césped, planta el defensor seleccionado si hay oro y la recarga está lista.
  4. Con la **pala** seleccionada, retira un defensor de la celda.
- **Economía de oro (sol de PvZ):**
  - Caen monedas del cielo periódicamente; también las producen los **Escuderos**.
  - Se recogen tocándolas con la mano (`A`) o rápidamente con `B` (botón `X` en Escritorio).
  - Los invasores derrotados también sueltan oro y puntos.
- **Hordas por oleadas:** cada nivel tiene oleadas normales y una **oleada gigante** marcada con el aviso `HUGE WAVE!`. Los invasores avanzan por su carril, se detienen a atacar al primer defensor que encuentran y, si llegan a la puerta, activan la **segadora de césped** de ese carril (una sola vez por carril); si el carril ya no tiene segadora, es **GAME OVER**.
- **3 niveles progresivos:** Bosque Fronterizo (12 invasores, 2 oleadas), Puente de Piedra (15 invasores, 2 oleadas) y Puertas de Avalon (18 invasores, 3 oleadas). El progreso se guarda con `save_var(unlocked_stage)` / `restore_var(unlocked_stage)`.

## Controles

| Acción | Escritorio | Game Boy (`gb`) / NES (`nes`) | NGPC (`ngpc`) | SNES (`snes`) | GameCube / Wii |
| --- | --- | --- | --- | --- | --- |
| Mover mano / cursor | Flechas (`WASD` también) | Cruceta | Cruceta | Cruceta | Cruceta / Stick |
| Tocar / Seleccionar paquete / Plantar / Recoger oro / Confirmar | `ESPACIO` o `Z` | `A` | `A` | `A` | `A` (o `Z`) |
| Recoger todo el oro del campo (atajo) | `X` | `B` | `B` | `B` | `B` |
| Confirmar en menús / alternativa | `ENTER` | `Start` | `Option` | `Start` | `Start` |

> La mano comienza sobre el paquete del **Escudero** en el banco de semillas: pulsa `A` para seleccionarlo, baja con la cruceta hasta el césped y pulsa `A` para plantarlo.

## Defensores (paquetes de semillas)

| Paquete | Coste | Vida | Recarga | Función |
| --- | --- | --- | --- | --- |
| **Escudero** | 50 | 6 | 260 f | Genera monedas de +25 oro (equivale al girasol). |
| **Ballestero Real** | 100 | 6 | 220 f | Dispara virotes (2 daño) si hay enemigos a su derecha en el carril. |
| **Caballero Templario** | 50 | 24 | 420 f | Muro blindado; en SNES/Escritorio/Wii muestra sprite dañado con ≤12 HP. |
| **Mago de Fuego** | 150 | 5 | 320 f | Lanza bolas de fuego (4 daño) que ralentizan/queman al impactar. |
| **Pala** | — | — | — | Retira un defensor de la celda seleccionada. |

## Invasores

| Invasor | Vida | Ritmo | Daño | Especial |
| --- | --- | --- | --- | --- |
| **Elfo Explorador** | 6 | 7 f/px | 1 | Infantería básica. |
| **Elfo Lancero** | 8 | 5 f/px | 1 | Carga rápida. |
| **Bruja Oscura** | 10 | 6 f/px | 2 | Salta una vez sobre el primer defensor que encuentra. |
| **Ogro de Asedio** | 22 | 10 f/px | 5 | Tanque lento que aplasta defensas. |

## Recursos ÚNICOS para todas las plataformas

Todos los destinos declaran **exactamente los mismos `ASSET`** (sin rutas por plataforma):

- **Sprites compartidos (`assets/shared/*.png`):** 20 sprites `16×16` (cursor, 4 defensores + templario dañado, 4 invasores con 2 frames, virote, bola de fuego, moneda, segadora, marco de selección y trama de recarga). Cada sprite usa ≤3 colores opacos y todo el conjunto ≤15 colores, por lo que el **mismo PNG** funciona en GB/NES/NGPC (2bpp/4 colores), SNES (paleta OBJ de 15 colores), Escritorio, Neo Geo, N64, Dreamcast y Wii.
- **Fondo/tileset compartido (`assets/shared/stage_tiles.png`):** una sola tira de 28 tiles `16×16` (448×16 px) con ≤3 colores por cuadrante `8×8`, ≤15 colores totales y 15 paletas de fondo NGPC (límite 16). GB y NES comparten el mismo tileset con sus paletas de hardware.
- **Mapas Tiled compartidos:** `assets/maps/map_stage_a.json` y `assets/maps/map_stage_b.json` (40×15, `assets/maps/stage_tiles.tsj`), usados tal cual por GB, NGPC, NES y SNES. **Escritorio** carga el mismo `assets/shared/stage_tiles.png` y construye en tiempo de ejecución el mismo mapa mediante `config/maps_data.maco` (espejo exacto generado desde los JSON Tiled), por lo que Escritorio usa los **mismos recursos de SNES** (sprites, tileset, mapas y audio). Los puertos con framebuffer (Neo Geo, N64, Dreamcast, GameCube/Wii) rasterizan esos mismos mapas Tiled y sprites compartidos.
- **Audio compartido (`assets/audio/`):** las mismas 10 pistas (`summon`, `bolt`, `hit`, `curse`, `gold`, `select`, `mower`, `clear`, `gameover` y `siege_theme`) viven como `.m8t` para GB/NES/NGPC/SNES/Escritorio; `make_assets.py` renderiza además sus companion WAV PCM mono 16-bit/16 kHz en `assets/audio/wav/` a partir de las **mismas notas** para todos los puertos PCM (Neo Geo, N64, Dreamcast, Saturn, GameCube, Wii, NDS, 3DS, Switch, PS2, PSP, Xbox, Android, MS-DOS/PortMaster/WASM), seleccionados con `#if !MACONDO_SOUND_M8T`.

### Ajuste de coordenadas por plataforma

El fondo SNES se renderiza 1:1 sin escalar (`snes_unscaled`) para compartir exactamente los mapas Tiled de 16 px; los sprites/texto SNES usan el escalado 4/5 × 14/15 del runtime, así que el script deriva el espacio de celdas con `BOARD_X0`, `CELL_W`, `LANE_Y0`, `LANE_STEP` y `SPR_OFF` por plataforma, manteniendo las entidades alineadas con las mismas celdas del mapa en todas las plataformas. El layout compacto se activa automáticamente con `MACO_UI_COMPACT` (`examples/common/responsive_ui.maco`) para cualquier vista más estrecha que 320 px o más baja que 240 px, como **Casio Loopy** (256×224), Genesis (320×224) o PC Engine; el HUD usa entonces la rejilla de 8×8 px. Los sprites dibujados por script usan `draw_sprite_world()` para que el runtime aplique automáticamente el recorte vertical `MACO_CAM_Y` y el scroll del mapa Tiled sin constantes manuales por consola.

## Presupuestos de hardware

- **Entidades simultáneas:**
  - `gb` / `nes` / `ngpc`: `1 PlayerCursor + 4 InvaderEntity + 2 ArrowEntity + 1 GoldDrop = 8` exactas. Defensores, paquetes, recarga, pala y segadoras se dibujan con `map_set()` (0 entidades, 0 sprites extra).
  - `snes` / Escritorio / Neo Geo / N64 / Dreamcast / GameCube / Wii: `1 + 12 + 8 + 2 = 23` (≤32 en SNES y puertos AOT de 32 entidades; ≤64 en GameCube/Wii). Los defensores/segadoras/overlays usan `draw_sprite()` con los mismos sprites compartidos.
  - `PlatformGuard` reserva el blueprint 0 (física de plataformas del motor) sin llegar a instanciarse.
- **Arreglos estáticos:**
  - `gb` / `nes` / `ngpc`: `unit_data[40]` empaquetado (tipo 3b + vida 5b + temporizador 7b) + `card_cd[4]` + `lane_front_x[5]` + `lane_hit_x[5]` + `lane_hit_dmg[5]` = **59 celdas** (≤64).
  - `snes` / Escritorio / N64 / Dreamcast / GameCube / Wii: `unit_type[40]`, `unit_hp[40]`, `unit_timer[40]` + los mismos arreglos auxiliares = **139 celdas** (≤4096). Neo Geo usa las mismas matrices sin empaquetar = **139 celdas** (≤512).
  - Parches de overlay GB/NES/NGPC: 40 celdas de césped + 4 paquetes + 1 pala + 5 segadoras = **50 celdas** (≤64).
- **NES:** export MMC3 **code-banked** (64 KiB PRG + 8 KiB PRG-RAM), con la tabla de parches y el resto de BSS en PRG-RAM (`$6000-$7FFF`) para dejar la RAM interna de 2 KiB libre para datos y pila; se omiten los bitmaps de sólidos no usados por el runtime de overlay. Las 4 paletas de fondo y las 4 de sprites se eligen globalmente y cada tile/frame mapea sus colores de forma inyectiva, evitando que iconos y sprites se fundan con el fondo por colisiones de paleta.
- **P-code nativo:** 2952 instrucciones SNES/Neo Geo/N64/Dreamcast/Wii, 3008 NES, 3013 GB/NGPC (≤4096) y 6413 Escritorio (≤8192).

## Estructura

- `main.maco` — variables globales, arreglos, includes y `WORLD`.
- `config/platform_assets.maco` — constantes, presupuestos, layout por plataforma y declaraciones `ASSET` compartidas.
- `config/maps_data.maco` — mapas por script para Escritorio (generado desde los JSON Tiled compartidos).
- `data/waves_data.maco` — oleadas compactas de los 3 niveles.
- `gameplay/01_castle_grid.maco` — cuadrícula 5×8, paquetes, recarga, pala, economía, oleadas, vidas y reinicio de nivel.
- `gameplay/02_player_cursor.maco` — `PlatformGuard`, `PlayerCursor`, entrada, HUD dinámico y menús (sin `draw_text` dentro de `FUNCTION`).
- `gameplay/03_invaders.maco` — `InvaderEntity` (IA, salto de bruja, ataque, segadoras, game over).
- `gameplay/04_projectiles_and_gold.maco` — `ArrowEntity` y `GoldDrop` (caída, recogida por tap o atajo).
- `make_assets.py` — generador Python estándar de arte compartido, tileset, mapas Tiled, espejo de Escritorio, audio `.m8t`/WAV y validación de paletas/límites.

## Compilación y pruebas

```powershell
# Regenerar arte compartido, mapas Tiled, mapas de Escritorio y audio
python examples/hard/siege_of_avalon/make_assets.py

# Escritorio (P-code + runtime)
.\macoc.exe examples/hard/siege_of_avalon/main.maco examples/hard/siege_of_avalon/main.pcode
.\macorun.exe examples/hard/siege_of_avalon/main.pcode

# Super Nintendo
.\macoc.exe --port snes examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon.sfc

# Game Boy
.\macoc.exe --port gb examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon.gb

# Neo Geo Pocket Color
.\macoc.exe --port ngpc examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon.ngc

# NES (MMC3 code-banked + PRG-RAM)
.\macoc.exe --port nes examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon.nes

# Neo Geo (ZIP + XML de software-list)
.\macoc.exe --port neogeo examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon_neogeo.zip

# Nintendo 64 (libdragon)
.\macoc.exe --port n64 examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon.z64

# Sega Dreamcast (CDI autoarrancable)
.\macoc.exe --port dreamcast examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon.cdi

# Wii (DOL nativo devkitPPC/libogc)
.\macoc.exe --port wii examples/hard/siege_of_avalon/main.maco build/exports/siege_of_avalon_wii.dol
```

> Si aparece `Refusing to overwrite an unmanaged console project: build/exports/neogeo-native` (o `n64-native` / `dreamcast-native`), borra esa carpeta de build parcial: son proyectos generados en `build/exports/` que quedaron sin `port.json` tras un intento fallido anterior. Tras regenerar los WAV, los tres destinos compilan y enlazan correctamente.

Validado con núcleos libretro sin ventana (`tools/run_libretro_frame.py`): **Gambatte (GB)**, **snes9x (SNES)**, **Mednafen NGPC** y **FCEUMM (NES)**, además de `macorun.exe` en **Escritorio**, comprobando título, selección de nivel, HUD, siembra con recarga, recogida de oro por tap y atajo, disparo/muerte de invasores, pala, activación de segadoras, game over y reinicio. También se compilan y enlazan correctamente los exports nativos de **Neo Geo** (`ZIP` + `XML` + `.neo`), **N64** (`.z64`) y **Dreamcast** (`.cdi`); N64 y Dreamcast arrancan y muestran el título en `parallel_n64` y `flycast` respectivamente. **NES** arranca y muestra título/selección/introducción, permite plantar al Escudero (con recarga visible en el banco de semillas) y reproduce audio en FCEUMM; **Wii** arranca y muestra la pantalla de título en Dolphin (`Dolphin 2609b`).

**NES (verificación ampliada):** en capturas FCEUMM se confirmó que el paquete seleccionado se resalta con su tile `TILE_CARD_*_SEL` y el cursor parpadea en OAM (slot 0), que los cuatro defensores (Escudero, Ballesterero, Templario y Mago) se ven mediante overlays de tile, que exploradores, lanceros, brujas y el Ogro de Asedio se renderizan como sprites OAM con sus paletas correctas, igual que virotes, bolas de fuego (`SPR_FIREBALL`) y monedas, que aparece el aviso `HUGE WAVE!`, que las segadoras cambian de tile listo a gastado al activarse y que `GAME OVER` permite reiniciar con `A`. También pasan `tools/test_nes_mmc3_code_mesen.py` y `tools/test_nes_visual_mesen.py`.
