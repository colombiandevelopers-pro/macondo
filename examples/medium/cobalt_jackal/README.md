# Cobalt Jackal

Vertical slice original de **run & gun 2D** (inspirado en el estilo Contra de
NES) para Macondo Engine, con resolución de diseño **256x240 escalable**, paso
fijo de **60 FPS** y foco en precisión de controles y colisiones.

El vertical slice está **completo**: controlador del jugador, sistema modular
de armas, cámara con scroll hacia adelante, tilemap con sólidos / plataformas
unidireccionales / pinchos / vacío, dos arquetipos de enemigos, recogidas de
armas, vidas, HUD, pantallas de fin de misión y audio condicional. Todos los
recursos son rectángulos y tiles geométricos originales generados por
`make_assets.py` (arte y sonido propios, sin recursos de terceros).

## Controles

| Acción | Escritorio | GB / GBC / NGPC | SNES |
|---|---|---|---|
| Mover | Flechas / WASD | Cruceta | Cruceta |
| Saltar (altura variable) | Espacio / Z | A | A |
| Disparar / apuntar (8 direcciones) | X | B | B |
| Agacharse (hitbox a la mitad) | Abajo | Abajo | Abajo |
| Bajar de plataforma unidireccional | Abajo + Saltar | Abajo + A | Abajo + A |
| Reiniciar tras GAME OVER / MISSION CLEAR | Salto o Enter | A u Option/Start | A o Start |

`FIRE` de Macondo es el botón de salto (A en consolas, Espacio/Z en
escritorio), `ESC` es el botón de disparo/apuntado (B en consolas, X en
escritorio) y `ENTER` también reinicia. En escritorio, Esc cierra la ventana
(no dispara). El apuntado en 8 direcciones se calcula mientras se mantiene
pulsado el botón de disparo:

| Entrada manteniendo Disparo | Dirección resultante |
|---|---|
| Arriba | Arriba |
| Arriba + Izquierda / Derecha | Diagonal superior izquierda / derecha |
| Izquierda / Derecha (o sin dirección) | Horizontal según el facing |
| Abajo en el aire | Abajo |
| Abajo + Izquierda / Derecha en el aire | Diagonal inferior izquierda / derecha |
| Abajo en el suelo | Agachado (disparo rasante horizontal) |

Mantener Disparo dispara en ráfaga según el arma equipada. El rectángulo
amarillo de puntería se dibuja en escritorio y SNES; en GB/NGPC se omiten para
reservar todos los sprites de la consola a balas, jugador y enemigos.

## Física del jugador (60 Hz, enteros)

| Parámetro | Valor | Efecto |
|---|---|---|
| `PLAYER_SPEED` | 2 px/frame | Aceleración instantánea, sin inercia al soltar |
| `PLAYER_GRAVITY` | 1 px/frame² | Gravedad fija |
| `PLAYER_JUMP_VEL` | -7 px/frame | Impulso inicial de salto |
| `PLAYER_JUMP_HOLD` | 5 frames | Gravedad suspendida mientras sube y se mantiene Salto |
| `PLAYER_MAX_FALL` | 7 px/frame | Velocidad terminal (< 16 px: no atraviesa tiles) |
| Salto tocando (tap) | 28 px de altura | No alcanza escalones/plataformas de 32 px |
| Salto mantenido | 56 px de altura | Alcanza los escalones de 32 px y la plataforma F |
| Hitbox de pie | 10 x 16 px | Cuerpo completo |
| Hitbox agachado | 10 x 8 px | Exactamente la mitad de alto; bloquea movimiento horizontal |
| Hitbox en el aire (bola) | 8 x 8 px | Se reduce durante todo el salto/caída |

Cada frame el AABB del jugador (`pbox_l/t/r/b`) se reconstruye desde el ancla
de pies (`player_x`, `player_y`) y la postura; el rectángulo dibujado usa el
mismo centro y tamaño que el AABB.

### Colisiones

- **Sólidos:** `map_solid_at()` sobre el Tilemap (suelo y muros con propiedad
  `solid`). El barrido horizontal y el vertical ajustan el AABB al borde del
  tile sin penetración ni deslizamiento. El borde izquierdo de la cámara actúa
  como muro (`camera_x + 8`).
- **Plataformas unidireccionales:** tabla `oneway[6]` propiedad del script.
  Solo son sólidas al cruzar su borde superior desde arriba
  (`prev <= top && new >= top`), por lo que se salta a través desde abajo.
  `Abajo + Salto` empuja los pies 2 px por debajo del borde actual y permite
  bajar; las plataformas inferiores siguen atrapando normalmente.
- **Pinchos:** tabla `hazard[2]` con rectángulos de una fila de tiles; la
  superposición con el AABB del jugador es mortal.
- **Vacío:** caer por debajo de `PLAYER_KILL_Y = 236` (huecos del suelo) es
  mortal; el jugador reaparece en la columna segura más cercana dentro de la
  vista actual (sin pinchos ni sólidos encima).

## Armas (pool de 16 proyectiles)

El pool `proj_x[16] / proj_y[16] / proj_meta[16]` es compartido por balas del
jugador y enemigas. `proj_meta` empaqueta activo, dueño, tipo (2 bits),
perforante y velocidad `vx`/`vy` en complemento a dos de 4 bits con signo.

| Arma | Comportamiento | Velocidad | Cadencia | Notas |
|---|---|---|---|---|
| Rifle (`R`, inicial) | Bala rápida en línea recta en la dirección de apuntado | 5 px/frame | 6 frames | 1 impacto, se consume al chocar |
| Spread Gun (`S`) | 5 balas en abanico con ángulos fijos alrededor del apuntado | componentes fijos ±4/5 | 12 frames | Abanico base `(4,-2) (4,-1) (5,0) (4,1) (4,2)` y su variante diagonal `(5,2) (4,3) (4,4) (3,4) (2,5)`, rotados 90/180/270° según el octante |
| Láser (`L`) | Proyectil alargado de alta velocidad que **atraviesa** enemigos | 7 px/frame | 10 frames | Bit `PROJ_PIERCE`; daña a cada enemigo una vez por `TURRET_HIT_CD` (10 frames) y no se consume |
| Bala enemiga | Bala roja hacia el jugador | 2 px/frame | — | Comparte el pool; se limpia al morir el jugador |

- Si el pool está lleno (16 balas activas) los disparos nuevos se descartan;
  el Spread intenta colocar sus 5 balas y coloca las que quepan.
- `MAX_DRAWN_BULLETS` limita cuántas balas se dibujan por frame según el
  presupuesto de sprites de cada consola (el pool lógico sigue siendo de 16):
  GB/GBC **8**, NGPC **3**, SNES/escritorio **16**.
- Las balas se dibujan en espacio de pantalla con `draw_sprite()` restando
  `camera_x` y `CAM_Y` (96 en GB, 88 en NGPC, 0 en SNES/escritorio).
- Las recogidas **S** (`x=128, y=126`, sobre la plataforma B) y **L**
  (`x=344, y=190`, tras los pinchos H0) cambian el arma; al recibir un golpe
  se pierde el arma y se vuelve al rifle.

## Cámara y nivel

- **Cámara:** solo avanza hacia la derecha. El jugador puede adelantarse hasta
  `CAMERA_PUSH = VIEW_W * 13 / 20` (208 px en 320, 104 px en 160); al superar
  esa línea la cámara lo sigue manteniendo esa distancia. Nunca retrocede
  (`camera_x` solo crece hasta `CAMERA_MAX = 640 - VIEW_W`) y el jugador queda
  limitado a `camera_x + 8` por la izquierda.
- **Sincronización con el motor:** `CameraAnchor` es la entidad tipo 0;
  escribe `x = camera_x + VIEW_W / 2`, de modo que el scroll calculado por el
  motor (`anchor.x - 160` en 320/SNES y escritorio, `anchor.x - 80` en GB/NGPC)
  coincide exactamente con `camera_x`.
- **Tilemap 40x15 (640x240 px):** el nivel cabe en la vista de GB (filas
  6..14). Leyenda: `#` suelo sólido, `W` muro/bloque sólido, `=` plataforma
  unidireccional, `^` pinchos (mortal), `.` vacío.

```text
fila  6  W......................................W
fila  7  W..====................................W
fila  8  W......................................W
fila  9  W.....====........====.................W
fila 10  W......................................W
fila 11  W.========..====.......................W
fila 12  W...............WW..^.........^........W
fila 13  #############..##########..#############
fila 14  #############..##########..#############
```

- Huecos (vacío mortal): columnas 13-14 y 25-26 (32 px cada uno).
- Escalera inicial: suelo (208) -> D (176) -> B (144) -> C (112); puente E
  sobre el primer hueco (`x=192..256`, top 176); bloque sólido en columnas
  16-17 (top 192) para saltar a la plataforma F (columnas 18-21, top 144)
  sobre los pinchos H0 (columna 20). Pinchos H1 en la columna 30.
- Meta: alcanzar `GOAL_X = 600` en el suelo -> `MISSION CLEAR`.
- Posiciones fijas: jugador `(64, 208)`, torreta 0 `(168, 202)`, torreta 1
  `(520, 202)`, recogida S `(128, 126)`, recogida L `(344, 190)`.

## Enemigos (FSM)

| Arquetipo | FSM / comportamiento | HP | Recompensa |
|---|---|---|---|
| **Soldado corredor** (`Runner`) | `RUN` (vy=0 con apoyo) / `JUMP` (vy<0 tras saltar) / `FALL` (gravedad hasta aterrizar). Aparece en un borde de la pantalla (director), corre en línea recta a 2 px/frame, salta al detectar que no hay apoyo 8 px delante (borde de plataforma o hueco) y también si un muro bloquea el barrido horizontal. Aterriza en sólidos y plataformas unidireccionales. El contacto con el jugador lo daña. | 1 | +100 |
| **Torreta fija** (`Turret`) | Sin desplazamiento. Cada frame calcula el octante más cercano a la posición actual del jugador (`aim_octant`, 8 direcciones sin `atan2`) y muestra el sprite `SPR_TURRET_0 + octante`. Dispara una bala enemiga cada `TURRET_FIRE_INTERVAL = 75` frames mientras está en pantalla; el temporizador inicial es 40. `TURRET_HIT_CD = 10` evita que un láser le quite varios puntos en frames consecutivos. | 3 | +200 |

- El director (`CameraAnchor`) genera un corredor como máximo cada 150 frames
  (retardo inicial 70) si hay menos de `RUNNER_LIMIT` vivos (3 en
  SNES/escritorio, 2 en GB/GBC, 1 en NGPC), alternando borde derecho e
  izquierdo; cerca del final del mundo usa el borde izquierdo para no aparecer
  dentro del muro. Los corredores y torretas se eliminan al quedar lejos por
  detrás de la cámara.
- **Vidas:** 3 al inicio; un golpe (bala, contacto o pinchos) o caer a un
  hueco resta una vida, devuelve el arma al rifle y da 90 frames de
  invulnerabilidad con parpadeo y borrado de balas enemigas. Con 0 vidas:
  `GAME OVER`.
- **HUD:** `LV`/`PT`/`WP` en 160 px (vidas, puntos, arma) o
  `LIVES`/`SCORE`/`WEAPON` en 320 px. `GAME OVER` / `MISSION CLEAR` y
  `PRESS FIRE` se dibujan centrados; `FIRE` o `ENTER` reinician la misión
  (limpia la escena, recrea el mapa, pools y actores).

## Compilación

```powershell
python examples/medium/cobalt_jackal/make_assets.py

# Escritorio (P-code)
.\macoc.exe examples/medium/cobalt_jackal/main.maco build/exports/cobalt_jackal.pcode
.\macorun.exe build/exports/cobalt_jackal.pcode

# Consolas
.\macoc.exe --port gb   examples/medium/cobalt_jackal/main.maco build/exports/cobalt_jackal.gb
.\macoc.exe --port ngpc examples/medium/cobalt_jackal/main.maco build/exports/cobalt_jackal.ngc
.\macoc.exe --port snes examples/medium/cobalt_jackal/main.maco build/exports/cobalt_jackal.sfc
```

Los cuatro destinos compilan con el `macoc.exe` del repositorio: P-code de
escritorio **4073 instrucciones** (límite 8192); P-code de consola **3116**
(GB/NGPC) y **3210** (SNES), por debajo del límite SNES de 4096.

## Selección de recursos y código por plataforma

| Destino | Sprites | Tiles / Mapa | Sólidos | Audio | Viewport lógico |
|---|---|---|---|---|---|
| GB / GBC / NGPC | `assets/gb/*.bmp` (3 tonos) | `assets/gb/tiles.png`, `assets/maps/level_gb.json` | `map_solid_at` sobre Tiled | `.m8t` (`theme.m8t`, efecto compartido `sfx.m8t`) | 160x144 / 160x152, `CAM_Y` 96 / 88 |
| SNES | `assets/*.bmp` (color) | `assets/snes_tiles.png`, `assets/maps/level_snes.json` | `map_solid_at` sobre Tiled | `.m8t` convertido a BRR | 320x240, `CAM_Y` 0 |
| Escritorio | `assets/*.bmp` (color) | `assets/tiles.png` + `config/script_maps.maco` | `map_solid_at` sobre mapa de script | WAV (`theme.wav`, `shot/hit/hurt/power/clear.wav`) | 320x240, `CAM_Y` 0 |

- **Otros puertos verificados:** GBA (240x160, `CAM_Y` 80, sprites color,
  `level.json`, `.m8t`), Genesis (320x224, `CAM_Y` 16, color, `.m8t`), PS1
  (320x240, color, WAV), PC Engine (256x224, `CAM_Y` 16, color, `.m8t`), SMS
  (256x192, `CAM_Y` 48, sprites/tiles `gb`, `.m8t`), GG (160x144, `CAM_Y` 96,
  `gb`, `.m8t`) y GBC (160x144, `CAM_Y` 96, `gb`, `.m8t`). Los viewports y
  `CAM_Y` de `config/constants.maco` coinciden con los del motor para que
  cámara, HUD y balas queden alineados también en estos destinos.
- `main.maco` elige recursos con `#if MACONDO_GB || MACONDO_GBC || MACONDO_NES || MACONDO_NGPC || MACONDO_GG || MACONDO_SMS`,
  `#elif MACONDO_SNES`, `#if MACONDO_LOW_RESOURCE` para audio y
  `#if MACONDO_DESKTOP` para el mapa de script.
- `flow/mission.maco` usa `build_level_map` (escritorio) o `set_tilemap(MAP_LEVEL)`
  (consolas) según la plataforma.
- `entities/reserved_types.maco` registra primero `CameraAnchor` (tipo 0),
  `SlotEnemy` (tipo 1) y `SlotItem` (tipo 2) y nunca instancia los dos
  últimos: la física heredada de plataformas solo actúa sobre `CameraAnchor`
  (que reescribe `x/y` cada frame) y el avance automático de enemigos / el
  actualizador de monedas del motor quedan desactivados. El resto de actores
  son entidades normales (tipos 3+).
- **Límite de 8 entidades en GB/NGPC:** `CameraAnchor` + jugador + 2 torretas +
  2 recogidas = 6; los corredores se limitan a 2 (GB/GBC) o 1 (NGPC) para no
  superar nunca 8. En SNES/escritorio el límite es 32 y `RUNNER_LIMIT` es 3.
- **Límite de sprites:** en NGPC hay 8 sprites de 16x16 como máximo; por eso
  `MAX_DRAWN_BULLETS = 3` y el retículo de puntería no se dibuja en GB/NGPC.
- **Botones de salto y disparo separados:** se estandarizó la entrada en los
  puertos para que `FIRE` = A (salto), `ESC` = B (disparo/apuntado) y
  `ENTER` = Start (reinicio):
  - GB/GBC/SMS/GG (`src/ports/native/plat_gbdk.c`): antes `FIRE` = A|B y
    `ESC` = Start.
  - SNES (`src/ports/snes_native/src/platform.c`, `hal_snes.c`): antes
    `FIRE` = A|B y `ESC` = Start.
  - GBA (`plat_gba.c`, `hal_gba.c`): antes `FIRE` = A|B y `ESC` = Select;
    ahora A = salto, B (o Select) = disparo, Start = reinicio.
  - Genesis (`plat_genesis.c`, `hal_genesis.c`): A = salto, B/C = disparo,
    Start = reinicio.
  - PC Engine (`plat_pce.c`): I = salto, II = disparo, Run/Select = reinicio.
  - PS1 (`hal_ps1.c`), PS2 y PSP: Cross = salto, Circle/Square = disparo,
    Start = reinicio (en PS1 `ESC` estaba sin mapear: `return 0`).
  - 3DS / NDS / Switch: A = salto (X ya no salta), B = disparo,
    Start = reinicio. Android: A = salto, B = disparo, Start = reinicio.
  - Escritorio (`hal_raylib.c`, `main_runtime.c`, `macorun.exe` recompilado):
    **X** = disparo/apuntado, Espacio/Z = salto, Enter = reinicio, **Esc** =
    cerrar la ventana (el bucle del runtime ya no consume `HAL_KEY_ESC` para
    salir, así que X no cierra el juego); se añadió X también a los backends
    de teclado MS-DOS, PortMaster, WASM y Xbox.
  - NGPC ya usaba A / B / Option separados.
  `examples/medium/brickbound` se adaptó al mismo mapeo (B = correr/disparar
  en GB/GBC/SNES/NGPC).
- Macondo exige que todos los `FUNCTION` se compilen antes del primer `ENTITY`
  y como máximo admite 32 funciones y 128 llamadas `call(...)`: el juego usa
  32 definiciones (31 en consola; `build_level_map` solo existe en escritorio)
  y 49 llamadas de consola. Cualquier función nueva debe fusionarse o
  eliminarse antes de añadirla.

## Presupuesto de variables y memoria

Macondo no tiene `struct`/`class` y admite como máximo 64 variables globales y
64 celdas de arreglo en GB/GBC/NGPC. El juego usa exactamente **64 variables**
y **64 celdas**:

| Tabla | Celdas | Registro |
|---|---:|---|
| `ent_state[8]` | 8 | Registro lógico de entidad empaquetado (kind, FSM, facing, aim, grounded, one-way, variante) |
| `proj_x[16]` | 16 | Pool de proyectiles: X mundial |
| `proj_y[16]` | 16 | Pool de proyectiles: Y mundial |
| `proj_meta[16]` | 16 | Pool: activo, dueño, tipo (2 bits), pierce, `vx` (4 bits), `vy` (4 bits) |
| `oneway[6]` | 6 | Plataformas: `col | width<<6 | row<<12` |
| `hazard[2]` | 2 | Pinchos: `col | width<<6 | row<<12` |
| **Total** | **64** | |

- **29 variables persistentes:** estado de partida (11), jugador (14,
  incluyendo `fire_cd`) y AABB del jugador `pbox_*` (4).
- **29 registros de trabajo `s0..s28`** reutilizados por cadenas de llamada
  que no se solapan (documentado en `config/game_state.maco` y en cada
  módulo): argumentos/resultados de colisión (`s0..s4`), bucles y armas
  (`s5..s13`), auxiliares del jugador / estado de Runner y Pickup en su
  `ON_UPDATE` (`s14..s19`), retículo, parámetros de spawn, director y estado
  de Turret en su `ON_UPDATE` (`s20..s26`), extras de armas (`s27`, `s28`).
- Los estados por entidad de Runner, Turret y Pickup viven en las propiedades
  del motor (`x`, `y`, `graph`, `flip`, `v0`, `v1`): por ejemplo Runner guarda
  `v0 = vx`, `v1 = vy`; Turret empaqueta `v0 = timer | (hit_cd << 8)` y
  `v1 = hp`; Pickup guarda `v0 = kind`, `v1 = y base`.

## Módulos

| Archivo | Responsabilidad |
|---|---|
| `main.maco` | Recursos condicionales, orden de includes, `WORLD` (una sola llamada a `mission_start`) |
| `config/constants.maco` | IDs de assets/audio, viewport, geometría, física, armas, enemigos, mensajes |
| `config/game_state.maco` | 29 variables persistentes + 29 registros scratch documentados |
| `config/data_structures.maco` | Tablas de entidades, AABB, pool de 16 proyectiles, plataformas y pinchos |
| `config/level_data.maco` | Generado: inicializa `oneway[6]` y `hazard[2]` |
| `config/script_maps.maco` | Generado: mapa de script solo para escritorio |
| `entities/reserved_types.maco` | Registra los tipos 0/1/2 (`CameraAnchor`, slots dummy) |
| `entities/player.maco` | Física, FSM, apuntado, daño/vidas, reaparición segura, render de HUD/fin de misión |
| `world/collision.maco` | Barridos AABB del jugador, aterrizaje unidireccional, pinchos, sonda de apoyo |
| `entities/weapons.maco` | Vectores de apuntado, abanico Spread, spawn en pool, disparo, actualización, escaneo de impactos y dibujo |
| `entities/enemy_runner.maco` | Lógica y FSM del soldado corredor |
| `entities/enemy_turret.maco` | Lógica y FSM de la torreta de 8 ángulos |
| `flow/mission.maco` | `mission_setup`, `mission_spawn_actors`, `mission_start` |
| `entities/slots.maco` | Blueprints dummy que reservan los tipos 1/2 |
| `entities/actors.maco` | `ENTITY CameraAnchor` (cámara + director + reinicio), `Player`, `Runner`, `Turret`, `Pickup` |
| `make_assets.py` | Genera todos los recursos originales (sprites, tiles, mapas, tablas y audio `.m8t`/WAV) |

## Verificación realizada

- Compilación correcta a P-code de escritorio, GB (`.gb`), NGPC (`.ngc`) y
  SNES (`.sfc`), sin errores de exportación AOT. Tras estandarizar la entrada
  y los viewports también compilan GBA (`.gba`), Genesis (`.bin`), PS1
  (`.cue`), PC Engine (`.pce`), SMS (`.sms`), GG (`.gg`) y GBC (`.gbc`).
- Prueba headless sobre el P-code de escritorio simulando entrada a 60 Hz,
  con VM nueva por bloque:
  - **Física:** settle inicial y AABB, movimiento instantáneo sin inercia,
    salto tap 28 px / mantenido 56 px, hitbox en bola 8x8, agachado 10x8 sin
    desplazamiento, 8 direcciones de apuntado (suelo/aire/agachado), escalera
    D->B->C con salto a través de plataformas, `Abajo + Salto` (144->176) y
    caída al hueco.
  - **Cámara:** avance solo hacia adelante, tope máximo, anclaje del motor
    (`anchor.x = camera_x + 160` en escritorio), bloqueo izquierdo
    `player_x = camera_x + 8` y no retroceso al caminar a la izquierda.
  - **Armas:** bala de rifle (vx=5, cadencia 6, 3 impactos matan torreta,
    +200), Spread de 5 balas con abanico fijo a la derecha y hacia arriba,
    tope del pool en 16 activas, Láser (vx=7, perforante: daña la torreta una
    vez y sigue volando para matar a un corredor situado detrás).
  - **Recogidas/vidas:** S -> Spread, L -> Láser, pinchos restan vida y
    devuelven el rifle, hueco resta vida, reaparición segura sin pinchos,
    `GAME OVER` con 0 vidas, reinicio con `FIRE`, `MISSION CLEAR` en x=600 y
    reinicio con `ENTER`.
  - **Enemigos:** corredor generado en el borde (x=328), avance recto, salto
    detectado al llegar al borde del hueco, muerte con rifle (+100,
    `runners_alive` a 0), daño por contacto; torreta con orientación correcta
    hacia izquierda/derecha/arriba (sprites 27/23/29), disparo de bala enemiga
    y daño al jugador desprotegido.
