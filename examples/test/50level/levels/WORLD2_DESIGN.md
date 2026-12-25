# Sir Whiskers: Paw Quest — Diseño del Mundo 2 (`2-1` a `2-10`)

## Mundo 2: Catacumbas y Acueductos de Cristal
Todos los niveles reutilizan `tileset_master.png` combinando `catacomb_wall` (techos con arcos y muros), `earth_fill`, `hazard_wave` (fosos de agua/lava), `cloud_ledge` (puentes estrechos) y `tunnel_tl/tr/bl/br`.
Cada mapa garantiza **suelo firme seguro en el checkpoint central (`col. 19 / x=312`)** y respeta **`MACONDO_MAX_ENTITIES = 8`**.

| Fase | Título | Escala diseño | Clave de diseño | Oleadas (≤ 8) |
|---|---|---|---|---|
| **2-1** | Entrada a las Catacumbas | `13 pant. / 208 col.` | Techos con arcos, cámara de ladrillos e intro de **Escarabajo de Obsidiana** (inmune a orbes) | `1 Cat + 1 Ctrl + ObsidianBeetle + SpinyArmadillo + MouseGrunt + Fish + Milk` |
| **2-2** | Galería de los Ecos | `14 pant. / 224 col.` | Bóveda baja con corredores para patear corazas | `1 Cat + 1 Ctrl + 2 SpinyArmadillo + MouseGrunt + 2 Fish` |
| **2-3** | Acueducto Sumergido I | `14 pant. / 224 col.` | Cuencas con `hazard_wave` y puentes de piedra | `1 Cat + 1 Ctrl + WingedOwl + SpinyArmadillo + ObsidianBeetle + Fish + Milk` |
| **2-4** | Bóveda del Ovillo Verde | `14 pant. / 224 col.` | Cámaras a doble altura con *Ovillo Esmeralda* oculto | `1 Cat + 1 Ctrl + SpinyArmadillo + WingedOwl + MouseGrunt + 2 Fish` |
| **2-5** | Pasaje de las Medusas | `15 pant. / 240 col.` | Saltos técnicos entre pilares con patrullas aéreas | `1 Cat + 1 Ctrl + WingedOwl + ObsidianBeetle + SpinyArmadillo + Fish + Milk` |
| **2-6** | Pozo de Obsidiana | `15 pant. / 240 col.` | Desafío ignífugo: **solo pisotón o coraza pateada** | `1 Cat + 1 Ctrl + 2 ObsidianBeetle + SpinyArmadillo + 2 Fish` |
| **2-7** | Puentes del Eco | `15 pant. / 240 col.` | Plataformas flotantes sobre fosos anchos | `1 Cat + 1 Ctrl + 2 WingedOwl + SpinyArmadillo + Fish + Milk` |
| **2-8** | Cisterna Real | `15 pant. / 240 col.` | Tres torres de campana con ruta subterránea | `1 Cat + 1 Ctrl + SpinyArmadillo + ObsidianBeetle + WingedOwl + 2 Fish` |
| **2-9** | Laberinto de Piedra Gris | `16 pant. / 256 col.` | Corredores estrechos y triple foso | `1 Cat + 1 Ctrl + SpinyArmadillo + ObsidianBeetle + WingedOwl + Fish + Milk` |
| **2-10** | Trono del Acueducto | `16 pant. / 256 col.` | Final de Mundo 2: **El Rey Rata Mecánico** sobre cuenca de agua/lava | `1 Cat + 1 Ctrl + MechaRatKing + SpinyArmadillo + WingedOwl + 2 Fish` |
