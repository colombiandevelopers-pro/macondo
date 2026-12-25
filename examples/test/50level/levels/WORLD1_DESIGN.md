# Sir Whiskers: Paw Quest — Diseño Completo del Mundo 1 (`1-1` a `1-10`)

## Mundo 1: Praderas de Bigote Real
Cada nivel tiene su diseño arquitectónico completo a escala clásica (**12 a 16 pantallas / 192 a 256 columnas**), reutilizando el atlas maestro `tileset_master.png` y respetando estrictamente **`MACONDO_MAX_ENTITIES = 8`** (1 Sir Whiskers + 1 Controller + máx. 6 enemigos/ítems/orbe activos simultáneamente).

> **Nota técnica Macondo:** Los exportadores nativos actuales de Macondo validan mapas Tiled de **`40×15` metatiles (`640×240 px`)**. Por ello, los archivos `levels/world1/level_01.json`..`level_10.json` generados por `tools/generate_world1.py` representan el **segmento jugable compilable** de cada fase, listo para correr en **NES, GB, NGPC y SNES** con las filas críticas en la franja segura (`6..14`).

---

### `1-1`: Sendero del Cascabel (`13 pantallas / 208 columnas`)
- **Inicio:** Pradera abierta con bloque `!` de *Poción de Leche Real* y primer *Ratón Soldado*.
- **Desarrollo:** Fila clásica de ladrillos y bloques `!` multi-moneda; 2 *Túneles de Piedra* escalonados.
- **Checkpoint:** Al centro del prado tras el segundo túnel (`col. 104`).
- **Clímax:** Trío de *Ratones Soldado* + *Erizo Acorazado* antes de la escalera real.
- **Secreto:** Bloque invisible con *Ovillo Esmeralda (1-UP)* antes del primer abismo.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 2 MouseGrunt + 1 SpinyArmadillo + 1 GoldenFish + 1 RoyalMilk` (7/8, 1 slot libre para *Orbe Solar*).

### `1-2`: Túneles de la Campana (`14 pantallas / 224 columnas`)
- **Inicio:** Entrada entre dos *Torres de Campana* con *Peces de Oro* en arco.
- **Desarrollo:** Tres túneles de piedra sucesivos; el segundo lleva a una sub-cámara secreta de 18 *Peces de Oro*.
- **Checkpoint:** Plataforma elevada con ladrillos rompibles (`col. 112`).
- **Clímax:** Pasillo de *Erizos Acorazados* pateables sobre el primer foso corto.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 2 SpinyArmadillo + 1 MouseGrunt + 2 GoldenFish` (7/8).

### `1-3`: Colinas de Bigote Real (`13 pantallas / 208 columnas`)
- **Inicio:** Terrazas elevadas de ladrillo con ruta baja segura y ruta alta con *Gema Solar*.
- **Desarrollo:** Saltos sobre *cloud_ledge* entre fosos gemelos con *Búho Centinela*.
- **Checkpoint:** Meseta central entre ambos abismos (`col. 100`).
- **Clímax:** Descenso rápido por colinas escalonadas hacia el *Estandarte*.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 1 WingedOwl + 2 MouseGrunt + 2 GoldenFish` (7/8).

### `1-4`: Arroyo del Pez Dorado (`14 pantallas / 224 columnas`)
- **Inicio:** Puente corto sobre arroyo (`hazard_wave`) con bloque `!` elevado.
- **Desarrollo:** Tres abismos consecutivos cruzados por plataformas estrechas y *Peces de Oro*.
- **Checkpoint:** Isla firme con *Poción de Leche Real* (`col. 112`).
- **Clímax:** Salto técnico final sobre corriente hacia el túnel de salida.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 1 WingedOwl + 1 SpinyArmadillo + 1 MouseGrunt + 1 RoyalMilk + 1 GoldenFish` (8/8).

### `1-5`: Bodega de la Leche Real (`15 pantallas / 240 columnas`)
- **Inicio:** Escalera de ladrillo que sube a la galería superior de bloques `!`.
- **Desarrollo:** Dos cámaras semi-cubiertas con bloques rompibles (recompensan estado Caballero/Solar).
- **Checkpoint:** Cámara media tras el primer túnel de salida (`col. 120`).
- **Clímax:** Corredor de *Erizos Acorazados* ideal para cadena de combos con coraza.
- **Secreto:** Bloque multi-moneda oculto sobre la bóveda del segundo cuarto.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 2 SpinyArmadillo + 1 MouseGrunt + 1 RoyalMilk + 1 GoldenFish` (7/8).

### `1-6`: Puente de los Búhos (`14 pantallas / 224 columnas`)
- **Inicio:** Dos fosos anchos con puentes flotantes de nubes.
- **Desarrollo:** Oleadas escalonadas de *Búhos Centinela* que pierden alas al pisarlos.
- **Checkpoint:** Islote de ladrillo central con bloque `!` de moneda (`col. 108`).
- **Clímax:** Tramo aéreo de saltos en carrera hacia la escalera real.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 2 WingedOwl + 1 SpinyArmadillo + 2 GoldenFish` (7/8).

### `1-7`: Muralla de las Corazas (`15 pantallas / 240 columnas`)
- **Inicio:** Pirámide simétrica ascendente/descendente de bloques reales.
- **Desarrollo:** Pasillos diseñados para patear *Erizos Acorazados* y despejar *Ratones Soldado*.
- **Checkpoint:** Al pie del túnel central (`col. 120`).
- **Clímax:** Doble pirámide sobre foso antes del *Estandarte*.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 2 SpinyArmadillo + 1 MouseGrunt + 1 RoyalMilk + 1 GoldenFish` (7/8).

### `1-8`: Torre de los Cuervos (`15 pantallas / 240 columnas`)
- **Inicio:** Zona de cobertura baja con *Túneles de Piedra* altos.
- **Desarrollo:** Oleadas aéreas rápidas y terrazas estrechas con recompensa de *Peces de Oro*.
- **Checkpoint:** Plataforma de nubes central (`col. 118`).
- **Clímax:** Escalera de resistencia con *Erizo* + *Búho* en custodia.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 2 WingedOwl + 1 SpinyArmadillo + 2 GoldenFish` (7/8).

### `1-9`: Bastión de los Túneles (`16 pantallas / 256 columnas`)
- **Inicio:** Cuatro *Torres de Campana* alternando alturas 2 y 3.
- **Desarrollo:** Combinación de fosos, túneles elevados y bloques `!` de alto valor.
- **Checkpoint:** Tras la tercera torre (`col. 128`).
- **Clímax:** Escalera real de 4 niveles custodiada hacia la fortaleza.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 1 SpinyArmadillo + 1 WingedOwl + 1 MouseGrunt + 1 RoyalMilk + 1 GoldenFish` (8/8).

### `1-10`: Castillo del Rey Rata Mecánico (`16 pantallas / 256 columnas`)
- **Inicio:** Muros de `catacomb_wall` y fosos de lava (`hazard_wave`).
- **Desarrollo:** Puentes estrechos sobre lava con *Erizos Acorazados* y *Búhos Centinela*.
- **Checkpoint:** Antesala del trono (`col. 128`) con *Poción de Leche Real*.
- **Clímax:** Puente sobre lava con **El Rey Rata Mecánico** (`3 HP` / derrota por pisotón u *Orbes Solares*) y el *Estandarte* tras la escalera final.
- **Oleadas (≤ 8):** `1 Cat + 1 Ctrl + 1 MechaRatKing + 1 SpinyArmadillo + 1 WingedOwl + 2 GoldenFish` (7/8, 1 slot libre para *Orbe Solar*).
