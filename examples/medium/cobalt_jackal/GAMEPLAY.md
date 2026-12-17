# Cobalt Jackal - gameplay

**Género:** run & gun 2D (estilo Contra de NES).
**Nombre original:** Cobalt Jackal. Sin nombres, personajes, mapas, arte ni
audio con copyright; todos los recursos (rectángulos, tiles, mapas, `.m8t` y
WAV) son originales y los genera `make_assets.py`.

## Objetivo

Atraviesa el sector de 640 px de ancho, cruza los huecos, supera los pinchos,
destruye o esquiva las dos torretas y los soldados corredores, recoge las
armas **S** y **L** y llega a `x = 600` para completar la misión
(`MISSION CLEAR`). Tienes 3 vidas; cada golpe o caída al vacío resta una y
devuelve el arma al rifle.

## Controles

| Acción | Escritorio | GB / GBC / NGPC | SNES |
|---|---|---|---|
| Mover | Flechas / WASD | Cruceta | Cruceta |
| Saltar (altura variable) | Espacio / Z | A | A |
| Disparar / apuntar | X | B | B |
| Agacharse (disparo rasante) | Abajo | Abajo | Abajo |
| Bajar de plataforma unidireccional | Abajo + Saltar | Abajo + A | Abajo + A |
| Reiniciar en fin de misión | Salto o Enter | A / Option | A / Start |

- Mantener **Disparo** activa el fuego automático según el arma.
- El apuntado en 8 direcciones solo cambia mientras se mantiene Disparo:
  Arriba, Arriba+Izquierda/Derecha, Izquierda/Derecha (o sin dirección),
  Abajo en el aire, Abajo+Izquierda/Derecha en el aire. En el suelo, Abajo es
  agacharse y el disparo sale rasante en horizontal.
- El rectángulo amarillo de puntería se muestra en escritorio y SNES.

## Reglas de movimiento y colisiones

- Soltar Izquierda/Derecha detiene al personaje en el mismo frame.
- Salto variable: toque corto 28 px, mantenido 56 px. Los escalones y
  plataformas están a 32 px, así que un toque no basta.
- En el aire el AABB pasa a 8x8 (bola) y se mantiene hasta aterrizar.
- Agachado: AABB 10x8 (mitad de 10x16), sin caminar; al soltar Abajo se pone
  de pie si hay hueco libre encima.
- Plataformas unidireccionales: se cruzan desde abajo y se aterriza solo al
  cruzar el borde superior desde arriba. Abajo + Salto empuja los pies 2 px
  bajo el borde actual y permite bajar; si hay otra plataforma debajo, se
  aterriza en ella.
- Sólidos: barrido AABB con ajuste al borde del tile. El borde izquierdo de la
  cámara es un muro; la cámara nunca retrocede.
- Pinchos (columnas 20 y 30, fila 12): muerte al superponerse.
- Huecos (columnas 13-14 y 25-26): caer por debajo de y=236 es muerte.
- Al morir: -1 vida, arma -> rifle, 90 frames de invulnerabilidad con parpadeo,
  borrado de balas enemigas y reaparición en la columna segura más cercana
  dentro de la vista (sin pinchos ni sólidos encima). Con 0 vidas: GAME OVER.

## Armas

| Arma | HUD | Disparo | Cadencia |
|---|---|---|---|
| Rifle | `R` | 1 bala recta, 5 px/frame, se consume al impactar | 6 frames |
| Spread Gun | `S` | 5 balas en abanico fijo alrededor del apuntado | 12 frames |
| Láser | `L` | 1 proyectil alargado, 7 px/frame, perforante (no se consume al impactar) | 10 frames |

- Recogida **S** en `(128, 126)` sobre la plataforma B; recogida **L** en
  `(344, 190)` tras los pinchos H0. Cada una suma 50 puntos.
- El pool de proyectiles es de **16 balas** compartidas entre jugador y
  enemigos; si está lleno, los disparos nuevos se descartan.
- El Láser daña a cada enemigo como máximo una vez cada 10 frames
  (`TURRET_HIT_CD`), por lo que puede atravesar una torreta (1 punto por pase)
  y seguir hasta un corredor situado detrás.
- Al recibir daño se pierde el arma y se vuelve al rifle.

## Nivel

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

`#` suelo sólido, `W` muro/bloque sólido, `=` plataforma unidireccional
(unidad = 1 tile de 16 px), `^` pinchos, `.` vacío.

- **Inicio:** jugador en `(64, 208)`. Escalera A-D-B-C a la izquierda y
  recogida S sobre B.
- **Primer hueco:** columnas 13-14 (`x=208..239`), con puente unidireccional E
  encima (`x=192..256`, top 176).
- **Zona media:** bloque sólido en columnas 16-17 (top 192), pinchos H0 en la
  columna 20 (`x=320..336`), plataforma F en columnas 18-21 (top 144) que se
  alcanza saltando desde el bloque, y recogida L tras los pinchos.
- **Segundo hueco:** columnas 25-26 (`x=400..431`).
- **Zona final:** pinchos H1 en la columna 30 (`x=480..496`), torreta 1 en
  `x=520`, meta en `x=600`, muro derecho en la columna 39.

## Enemigos

- **Soldado corredor:** aparece en un borde de la pantalla (borde derecho o
  izquierdo alternos, justo fuera de la vista), corre en línea recta a
  2 px/frame hacia el lado opuesto y salta al llegar a un borde sin apoyo
  8 px delante (hueco o borde de plataforma) o al chocar con un muro. Aterriza
  en suelo y plataformas unidireccionales. 1 impacto; +100 puntos. El contacto
  con el jugador hace daño.
- **Torreta fija:** no se mueve; cada frame apunta al centro del AABB actual
  del jugador en uno de 8 ángulos (el sprite de la torreta cambia de orientación)
  y dispara una bala roja cada 75 frames mientras está en pantalla. 3
  impactos; +200 puntos. El contacto con su cuerpo también hace daño.
- El director limita los corredores simultáneos a 3 (SNES/escritorio), 2
  (GB/GBC) o 1 (NGPC) y los elimina cuando quedan muy atrás de la cámara; las
  torretas también se eliminan cuando la cámara las deja atrás.

## Adaptación por plataforma

- **GB / GBC / NGPC:** sprites de 3 tonos + transparencia, tileset
  `assets/gb`, mapa `level_gb.json`, audio `.m8t` (un efecto compartido y un
  tema), viewport 160x144 / 160x152, `CAM_Y` 96 / 88; HUD compacto
  `LV / PT / WP`; se dibujan como máximo 8 balas (GB/GBC) o 3 (NGPC) por frame
  y no se dibuja el retículo; corredores máx. 2 / 1.
- **SNES:** sprites a color, tileset plano de 4 tiles `assets/snes_tiles.png`,
  mapa `level_snes.json`, audio `.m8t` convertido a BRR, HUD ancho
  `LIVES / SCORE / WEAPON`, hasta 16 balas dibujadas y retículo visible.
- **Escritorio:** sprites a color, tileset `assets/tiles.png`, mapa de script
  generado en `config/script_maps.maco`, audio WAV, mismas reglas que SNES.
- **Entrada:** en todos los destinos A/Espacio salta (`FIRE`), B (en
  escritorio **X**) dispara y apunta (`ESC`) y Start/Enter reinicia (`ENTER`).
  Se separaron A y B en GB/GBC/SMS/GG, SNES, GBA, Genesis, PC Engine, PS1,
  PS2/PSP, 3DS, NDS, Switch y Android; en escritorio **X** dispara y **Esc**
  cierra la ventana (el runtime ya no sale al pulsar la acción `ESC`); en PS1
  se corrigió `ESC`, que no estaba mapeado.
- La lógica y la física son idénticas en todos los destinos; `CameraAnchor`
  (tipo 0) mantiene el scroll del motor sincronizado con `camera_x` y
  `Player`/`Runner`/`Turret`/`Pickup` son entidades script-driven.

## Recursos y límites de Macondo

- 64 celdas de arreglo: `ent_state[8]`, `proj_x[16]`, `proj_y[16]`,
  `proj_meta[16]`, `oneway[6]`, `hazard[2]`.
- 64 variables globales: 29 persistentes + 29 registros scratch reutilizables
  + 6 arreglos.
- 32 funciones script como máximo (31 en consola) y 49 llamadas `call(...)`;
  todas las funciones se definen antes del primer `ENTITY`.
- 8 entidades activas como máximo en GB/NGPC: `CameraAnchor` + jugador +
  2 torretas + 2 recogidas + corredores (2 en GB/GBC, 1 en NGPC).
