# Mars Lab: Sector 01

Shooter en primera persona 2.5D de ciencia ficción original para **Macondo Game Engine**, creado desde cero con arte pixel-art procedural, texturas de paredes, suelo y techo con perspectiva, decoraciones, 3 tipos de enemigos, bonuses coleccionables, puerta bloqueada con tarjeta dorada, ascensor de salida, efectos de sonido y música ambiente pausada (y pausable).

## Controles (por defecto en escritorio según `maco.config`)
- `UP` / `W` — Avanzar
- `DOWN` / `S` — Retroceder
- `LEFT` / `A` — Girar a la izquierda
- `RIGHT` / `D` — Girar a la derecha
- `Q` / `E` — Desplazamiento lateral (strafe)
- `SPACE` / `Z` — Disparar blaster de plasma
- `X` / `TAB` / `RSHIFT` — Pausar / reanudar la música ambiente
- `ENTER` — Iniciar / reintentar el sector

## Estructura del proyecto
- `main.maco` — Punto de entrada, estado global, entidad `GameController` y `WORLD`
- `config/constants.maco` — Constantes del mapa, estados, tipos de entidad y parámetros de movimiento/combate
- `config/platform_assets.maco` — IDs y declaraciones `ASSET` (sprites, SFX y música)
- `data/level_data.maco` — Construcción del mapa, spawn de entidades y `reset_game()`
- `gameplay/01_player.maco` — Controles multiplataforma (`BUTTON_*`), timers, movimiento, strafe, disparo, LOS y toggle de música
- `gameplay/02_entities_ai.maco` — IA de enemigos y pickups coleccionables
- `gameplay/03_raycaster.maco` — Raycaster DDA 2.5D y renderizado de sprites billboard
- `gameplay/04_hud_and_screens.maco` — Arma, efectos de pantalla, radar, HUD y pantallas de título/fin

## Cómo regenerar assets y compilar
```powershell
python examples\hard\mars_lab\make_assets.py
.\macoc.exe --port windows examples\hard\mars_lab\main.maco examples\hard\mars_lab\main.pcode
.\macorun.exe examples\hard\mars_lab\main.pcode
```
