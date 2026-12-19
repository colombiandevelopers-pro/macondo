# Brickbound — jugabilidad y física

## Objetivo

Llegar a la bandera de meta en la columna 35, recogiendo monedas, rompiendo
ladrillos, obteniendo mejoras y eliminando o esquivando enemigos. Tienes 3
vidas y 300 unidades de tiempo (bajan una cada 24 ticks: ≈0.4 s a 60 FPS y
≈0.8 s en NES a 30 FPS).

## Controles

| Acción | Escritorio | NES | SNES | Game Boy | NGPC |
|---|---|---|---|---|---|
| Mover | Flechas / A,D | Cruceta | Cruceta | Cruceta | Cruceta |
| Saltar (A) | Espacio o Z | A (`FIRE`) | A (`FIRE`) | A (`FIRE`) | A (`FIRE`) |
| Correr / Bola de fuego (B) | Enter o Flecha arriba | B (`ESC`) | B (`ESC`) | B (`ESC`) | B (`ESC`) |
| Empezar / reiniciar | Enter | Start | Start | Start | Option (`ENTER`) |

Nota de plataforma: en GB, GBC, NES, SNES y NGPC los botones A y B son
independientes (`FIRE` = A, `ESC` = B, `ENTER` = Start/Option). En escritorio
se mantiene el mapeo histórico (`ENTER` o `ARRIBA` para correr/disparar).
En NES el HUD fijo ocupa las dos primeras filas y el juego se actualiza a 30
FPS estables (cada tick ocupa como máximo 2 frames).

## Física del jugador

- **Punto fijo 1/16 px** (`FP = 16`) para posiciones, velocidades y gravedad:
  determinista en todas las plataformas.
- **Horizontal en suelo:** aceleración caminando `2/16 px/f²` hasta `24/16 =
  1.5 px/f`; corriendo `3/16 px/f²` hasta `40/16 = 2.5 px/f`.
- **Fricción:** al soltar la dirección en el suelo se pierde `2/16 px/f²`;
  al invertir la marcha se aplica derrape con `4/16 px/f²` antes de girar.
- **Aire:** control reducido (`1/16` caminando, `2/16` corriendo) y sin
  fricción horizontal; se conserva el impulso del salto.
- **Salto variable:** velocidad inicial `-68/16 = -4.25 px/f`. Mientras se
  mantiene A la gravedad es `2/16 px/f²`; si se suelta o se está cayendo la
  gravedad es `5/16 px/f²` (velocidad máxima de caída `64/16 = 4 px/f`). En
  pruebas: salto corto ≈ 29 px, salto mantenido ≈ 70 px.
- **Cámara:** sigue al jugador solo hacia la derecha (`camera_x` nunca
  disminuye) y el jugador queda limitado al borde izquierdo de la pantalla y al
  final del nivel (`x = 576 px`).

## Estados de poder

| Estado | Hitbox | Render | Notas |
|---|---|---|---|
| `PEQUEÑO` | 16×16 | 1 rectángulo azul | Estado inicial. |
| `GRANDE` | 16×32 | 2 rectángulos azules (16×16 cada uno) | Se obtiene tocando un Hongo. |
| `FUEGO` | 16×32 | 2 rectángulos naranjas | Se obtiene tocando una Flor; dispara hasta 2 bolas de fuego simultáneas. |

- Los bloques `?` de poder sueltan un Hongo si el jugador es pequeño o una
  Flor si ya es grande.
- Las bolas de fuego tienen hitbox 8×8, rebotan en el suelo (`-44/16 px/f`) y
  desaparecen al chocar con paredes o salir de pantalla.
- Al recibir daño en estado `GRANDE` o `FUEGO` se vuelve a `PEQUEÑO` con
  120 frames (2 segundos a 60 FPS) de invulnerabilidad y parpadeo.
- En estado `PEQUEÑO` el daño cuesta una vida; caer a un pozo también cuesta
  una vida y reinicia la posición/estado del nivel.

## Colisiones y bloques

- AABB resuelto **primero en X y después en Y** mediante `actor_move_x` y
  `actor_move_y`, con ajuste exacto al borde del tile (sin atravesar paredes).
- Tiles sólidos: suelo (`#`), tuberías (`|`), ladrillos (`B`) y bloques `?`
  (también sólidos una vez usados).
- **Bloque `?`:** al golpearlo desde abajo se convierte en bloque vacío sólido,
  suelta una moneda (con animación emergente) o un power-up, y rebota
  ligeramente.
- **Ladrillo:** con el jugador pequeño solo rebota; con `GRANDE` o `FUEGO` se
  rompe y genera **4 partículas** de escombros con física propia.
- En GB/NGPC/escritorio los cambios de bloque se dibujan con `map_set`; en SNES
  y NES se cubren con sprites overlay OAM porque su BG Tiled es estático.

## Enemigos

- **Goomba:** camina en línea recta, cae por los bordes (sin detectar
  plataformas), invierte dirección al chocar con paredes u otros enemigos y
  muere aplastado al caerle el jugador encima (con rebote y +100 puntos).
- **Koopa:** al ser pisada se convierte en caparazón quieto; si el jugador
  vuelve a tocarlo (pisándolo o desde un lado) sale disparado a `4 px/f`,
  elimina enemigos a su paso y rebota en paredes. Si se pisa un caparazón en
  movimiento, se detiene.
- Un caparazón en movimiento daña al jugador si lo toca de lado; saltar sobre
  él lo detiene y rebota al jugador.
- Las bolas de fuego eliminan enemigos activos al tocarlos.

## Nivel de prueba hardcoded (40×15)

Leyenda: `.` cielo, `#` suelo, `B` ladrillo, `C` bloque `?` moneda, `!` bloque
`?` power-up, `|` tubería, `F` bandera.

```text
........................................
........................................
........................................
........................................
........................................
........................................
........................................
........................................
........................................
.....C..B!BB...........!..BBCB.B........
...................................F....
..............||................||.F....
..............||................||.F....
####################..##################
####################..##################
```

Incluye:

- 4 bloques `?` (2 monedas, 2 power-ups) y 7 ladrillos rompibles.
- 2 tuberías de 2×2 tiles y un pozo de 2 tiles en las columnas 20-21.
- 4 enemigos: Goomba sobre la primera tubería (cae por el borde), Goomba antes
  del pozo, Koopa tras el pozo y Goomba junto a los ladrillos finales.
- Bandera de meta en la columna 35 (zona jugable de 576 px de ancho).

## Ciclo de juego

Título (`PRESS START`) → juego → `STAGE CLEAR` o `GAME OVER` → `PRESS START`
vuelve al título. Puntuación: +10 moneda vía bloque, +50 ladrillo roto, +100
enemigo, +200 bloque `?`, +1000 power-up/meta.
