# Caverna procedural: Terraria Lite retro

Ejemplo avanzado que convierte la caverna procedural en un **clon ligero de
Terraria** adaptado a escritorio y consolas retro mediante condicionales `#if`
de Macondo. Incluye **4 biomas**, generación procedural con vetas de mineral y
túneles subterráneos, **minería direccional**, **construcción de bloques**,
**mejora de pico**, **combate contra Slimes y Murciélagos**, y guardado de
récord (`hi_score`).

## Biomas (por profundidad / nivel)

| Bioma | Superficie / subsuelo | Minerales y rasgos | Enemigos |
|---|---|---|---|
| **FOREST** | Césped y tierra | Árboles de madera/hojas, cobre, oro, antorchas | Slime verde, Murciélago |
| **TUNDRA** | Nieve y hielo | Agujas de cristal, hielo, oro | Slime, Murciélago |
| **DESERT** | Arena y ladrillo | Pilares en ruinas, antorchas, oro | Slime ígneo, Murciélago |
| **INFERNO** | Ceniza y roca infernal | Braseros, piedra infernal (hellstone), oro | Slime ígneo, Murciélago |

Cada nivel termina en un **portal** (`T_PORTAL`) en el extremo derecho que
avanza al siguiente bioma, cura `+1 HP` y genera un nuevo mundo determinista.

## Enemigos

| Enemigo | Comportamiento | Dónde aparece |
|---|---|---|
| **Slime** | Camina por el motor (entidad tipo 1). Variante ígnea en DESERT/INFERNO; +1 HP en TUNDRA. | Todos los biomas; 2 a 3 por mundo (+1 en escritorio) |
| **Murciélago** | Persigue dentro de 120 px, baja en picada a la altura del héroe y vuelve a su altitud base si el héroe se aleja. | Consolas con más de 8 entidades |
| **Fantasma** | Lento, atraviesa paredes y es intangible unos 13 frames cada segundo aprox., así que hay que acertar el golpe. | DESERT/INFERNO, con sprites extendidos |

Los enemigos derrotados suman puntos y mineral, y a veces sueltan una moneda.
Cada golpe de pico empuja al enemigo fuera del alcance (26 px al frente del
héroe), así que un golpe aplica un solo impacto. El HP de los enemigos sube con
el nivel y se limita a 6.

## Peligros y progresión

- **INFERNO:** pararse sobre piedra infernal quema (1 HP, con frames de
  invencibilidad). Cavar hacia abajo te mete en esa capa.
- **Piedra infernal** requiere el pico de cobre (`pick_tier >= 2`).
- **Roca madre:** la fila inferior del mapa no se puede picar, así que no se
  puede caer fuera del mundo.
- **Bolsas de aire** subterráneas generadas por hash, además del túnel con
  antorchas en escritorio.

## Mecánicas y optimizaciones retro

- **Tileset de 16 tiles 16×16** (`assets/cave_tiles.png`): césped, tierra,
  ladrillo, cristal, piedra, cobre, oro, nieve, hielo, arena, ceniza,
  hellstone, madera, hojas, antorcha y portal. Variantes `assets/gb/` (≤3
  tonos opacos) y `assets/4c/` (≤3 colores opacos + transparencia para GBC/NGPC).
- **Caché de dureza de una sola celda** (`mine_tx`, `mine_ty`, `mine_hits`):
  ocupa solo **6 bytes de RAM** en lugar de un array por cada celda del mapa.
- **Progresión de pico automática**: `WOOD` → `COPPER` (5 de mineral) →
  `GOLD` (12 de mineral, rompe cualquier bloque de un golpe y cura `+1 HP`).
- **Construcción**: minar bloques comunes otorga `blocks` (madera/tierra) para
  colocar bloques de madera (`T_WOOD`) y cruzar fosos o escalar.
- **Combate justo**: `atk_timer` activa el golpe del pico con retroceso,
  los enemigos tienen HP propio, el héroe dispone de *frames* de invencibilidad
  (`invuln`) con parpadeo y los murciélagos solo persiguen dentro de rango
  (`abs(dx) < 120`).
- **Aritmética entera 16-bit**: sin flotantes ni heap; desplazamientos
  (`>> 4`, `<< 4`) y máscaras (`& 3`, `& 7`, `& 15`), además de `sin()` por
  LUT entero para el vuelo de los murciélagos y `clamp()` para la cámara.
- **Presupuesto de entidades y parches**: respeta `MACO_TIGHT_ENTITIES`
  (`<= 8` entidades en 8 bits omitiendo murciélagos y fantasmas). Cada
  aparición de enemigos, monedas y drops consulta `free_entities()` y se omite
  si no quedan ranuras. Las ediciones en consolas con overlay se limitan con
  `PATCH_LIMIT` (52 de 64 celdas parcheadas).
- **Mundo generado por frames** (`game_state 3`, pantalla `GENERATING WORLD`):
  `gen_step()` decora `GEN_COLS` columnas por frame (8 en escritorio, 4 en
  consola) y al final crea portal, refugio y enemigos. Generar todo en un frame
  costaba ~28 000 instrucciones en 40×15 y ~60 000 en 64×20. La VM de
  escritorio corta los eventos de más de 40 000, así que el héroe y los
  enemigos nunca aparecían. Ahora el pico es ~4 300 por frame, por debajo de la
  referencia de Genesis (~12 000).
- **Física nativa opcional (`platform_physics(1)`)**: la VM de escritorio usa
  la misma física que el núcleo nativo (`maco_core.c`): paredes sólidas a
  `x ± 6`, techo con cancelación de velocidad, salto y suelo comprobados a
  `x ± 4`. El resto de ejemplos conservan la física anterior de la VM; los
  exports nativos ya usan esta física e ignoran la instrucción.
- **Fosos con fondo**: `map_generate()` deja los fosos vacíos hasta el borde
  (80 px o más, y el salto alcanza ~55 px). Se rellenan desde la fila 11 con
  material del bioma, así que miden como máximo 48 px y tienen roca madre.
- **Menos lecturas de mapa por frame**: los eventos se consultan solo cuando el
  héroe cambia de celda, la celda apuntada se lee solo si hay acción (o se
  dibuja la mira en escritorio/PS1) y el peligro del INFERNO se revisa cada 16
  frames. Un bloque a medio picar se restaura a los 45 frames sin picar.
- **Hash de mundo sin diagonales**: `cell_hash()` mezcla `cx` y `cy` con un
  producto y un XOR final, por lo que vetas y bolsas no forman líneas rectas.
- **Mapas de respaldo alternados**: en consolas con overlay, `cave_a` y
  `cave_b` se alternan por nivel y ambas llevan evento de moneda, emboscada y
  portal.
- **Orden de entidades**: el compilador numera las entidades por primera
  mención. `Hero` debe mencionarse primero y `Slime` después, porque el motor
  usa el tipo 0 como héroe y el tipo 1 como enemigo caminante.
- **Resolución de HUD adaptable**: versión ultracompacta para pantallas
  `<= 176 px` (GB, GBC, GG, NGPC) y completa con corazones/mira/pico por
  `draw_sprite` en escritorio y PS1.

## Controles

| Acción | Teclado (escritorio) | Botón virtual Macondo |
|---|---|---|
| Mover / apuntar | Flechas / WASD | `LEFT` / `RIGHT` / `UP` / `DOWN` |
| Saltar | Espacio / Z | `BUTTON_A` (PS3: Cruz; Xbox: A/Y) |
| Minar / atacar con pico | X | `BUTTON_B` (PS3: Círculo/Cuadrado; Xbox: B/LB; WASM: X) |
| Excavar rápido hacia abajo | Abajo / S | `BUTTON_DOWN` |
| Colocar bloque de madera | C / Tab / Shift der. | `BUTTON_SELECT` (PS3: Select/Triángulo; Xbox: X/Back; WASM: C/Tab) |
| Iniciar / reiniciar | Enter | `BUTTON_START` |

## Condicionales de plataforma

- **Escritorio (`MACONDO_DESKTOP`):** mapa `64×20` en memoria, tileset completo
  de 16 tiles, túnel subterráneo con antorchas y oro, 12 sprites (incluyendo
  mira, pico y corazones vía `draw_sprite`), y 5 sonidos WAV (`coin`, `dig`,
  `hit`, `level`, `theme`).
- **Mapas por script (`MACO_SCRIPT_MAP`: GBA, Genesis, PS1, Dreamcast, N64,
  PS3, Xbox 360, WebAssembly y el resto de ports nativos de 32/64 bits):**
  mapa `40×15` procedural con los 4 biomas, minerales, antorchas, portal,
  minería, construcción, sprites extendidos (murciélagos y fantasmas),
  mira/pico/corazones con `draw_sprite` y combate.
- **Overlay sobre Tiled (`MACO_MAP_OVERLAY`: GB, GBC, NES, SMS, GG, NGPC, MSX,
  SG-1000, ColecoVision, C64, WonderSwan, ZX):** `cave_a.json`/`cave_b.json`
  con edición dispersa controlada por `patches_used`.
- **Tiled estático (SNES, PCE, Atari, CPC, Saturn, NeoGeo, Jaguar):** ciclos de
  bioma, combate con pico, monedas/mineral, invencibilidad y HUD compacto.
- **WebAssembly:** el HTML exportado embebe `wasm.mac` en base64 para que
  funcione también abierto directamente con `file://`; además del teclado
  (`X`: minar, `C`/`Tab`: construir, `Espacio`/`Z`: saltar, `Enter`: iniciar)
  acepta mando (`B`/`LB`: minar, `Y`/`Back`: construir).
- **Audio reducido:** GBA, Genesis, Sega 32X, Jaguar, SG-1000, ColecoVision y
  MSX comparten un único efecto `.m8t`; el resto de consolas de bajos recursos
  usa `.m8t` individuales.
- **Nano / Direct-ASM (Atari 2600, Vectrex, Intellivision, etc.):** usa
  `examples/common/fallback_scene.maco`.

## Recursos y compilación

```powershell
python examples/hard/procedural_cavern/make_assets.py
.\macoc.exe examples/hard/procedural_cavern/main.maco examples/hard/procedural_cavern/main.pcode
.\macorun.exe examples/hard/procedural_cavern/main.pcode
```

Para consolas:

```powershell
.\macoc.exe --port gba examples/hard/procedural_cavern/main.maco build/cavern.gba
python tools/test_example_portability.py -v
```
