# Echoes of Alder — gameplay

**Genre:** top-down village-and-cave action adventure (NES Zelda-style).
**New name:** Echoes of Alder. No copyrighted names, characters, maps or art are
used.

## Objective

Explore the village, enter the elder's house, find the sword, descend into the
relic cave, collect the Root relic and open the Ember chest with the cave key,
then return to the village. Bringing both relics back ends the quest.

## Controls

| Action | Keyboard | Consoles |
|---|---|---|
| Move | Arrow keys | D-pad |
| Swing sword / talk | Z or Space | A / Fire / 1 |
| Enter a door | Up arrow in front of the door | D-pad Up |
| Start / retry | Enter | Start |

The hero moves in four directions with a two-frame walk cycle. Movement tests
the tile/solid boundary and stops at walls, houses, the cave mouth, the pond and
furniture. The sword is directional: the hit point follows the facing direction,
so enemies must be in front of the swing.

## HUD

The top band is a Zelda-style status bar:

- a small two-room minimap with a marker for the current screen;
- the key icon and key count;
- a sword icon once the sword has been found;
- `LIFE` and three heart icons (empty hearts after damage).

On 160-pixel handhelds the HUD uses a compact text layout (`LIFE 3`, key count).

## Quest structure

### The village

The village is one 16-column play screen with two destinations:

- **Elder's house:** talk to the elder and take the sword from the pedestal.
- **Relic cave:** two cave chambers behind one rock face.

The village also contains a pond, a sign, a well, flowers and the tree border.
The HUD starts with three hearts.

### The house

The elder stands beside a table and a chest, and a healer rests against the
wall. Talking to the healer restores all hearts. The sword item is on the floor
next to the elder. Leaving through the left-wall door returns to the village.

### The relic cave

The cave contains one slime, the cave key, the Root relic and the locked Ember
chest. Walking into the chest with no key shows `IT IS LOCKED.`; with a key it
opens and awards the Ember relic. Leaving through the left-wall door returns to
the village.

Collect both relics and return to the village to trigger the ending.

## Rules

- Start with **3 hearts**.
- Touching an enemy without an active sword swing costs one heart and grants a
  short invulnerability window.
- Pressing A/FIRE with the sword swings for a few frames. Enemies touched while
  the sword is active are defeated.
- Items: key (opens the Ember chest), sword (enables attacks), Root relic and
  Ember relic. The elder's house and the cave are the only interiors.
- Losing all hearts shows a game-over screen; Start returns to the village with
  full hearts while keeping collected relics.

## Tilemaps and collision

- **Consoles:** `village.json`/`village_gb.json` and
  `interior.json`/`interior_gb.json` are 40×15 Tiled maps. Each play screen is
  16 columns wide at a 320-pixel stride, so the village occupies columns 0–15
  and the cave interior screen starts at column 20.
- **Desktop:** `make_assets.py` emits `config/script_maps.maco` with the same
  cells, and the desktop HAL draws those cells from `assets/alder_tiles.png`.
  Collision uses the compact rectangle checks shared with the SNES target.
- **NES:** the read-only `map_solid_at` query enters the map bank and restores
  the event bank afterwards, so movement keeps working from banked event code.
- **SNES:** the hand-written SNES core does not expose the solid query, so the
  same compact rectangle collision function is used.

The interior map contains two screens: the house (columns 0–15) and the cave
(columns 20–35). The camera snaps to the screen; narrow displays follow the hero
inside the 16-column play area.

## Enemies

- **Slime** guards the cave and chases the hero horizontally.
- **Bat** patrols the cave and tracks the hero in both axes.
- Contact without a sword hit costs a heart; the sword point defeats them.
- Enemies wait while a dialogue line is on screen.

## UX scaling

The HUD and dialogue lines are short enough for the 20-column text grid of
160×144 consoles. Short handheld screens place the prompt and dialogue rows
from `VIEW_H` so they stay inside the visible text grid; the playfield rows 7–14
are visible in every port's camera window, with rows 0–2 as the HUD band and
rows 3–6 as the upper scenery.

The NES code-banked profile keeps the single-frame hero sprite: its fixed R6
window and CHR budget are already full. Neo Geo Pocket Color uses the Game Boy
Color three-colour-plus-transparency sprite set and the 160-pixel camera.

## Modules

| Module | Responsibility |
|---|---|
| `config/constants.maco` | asset IDs, screen metrics, doors, HUD layout |
| `config/script_maps.maco` | generated desktop script-map builders |
| `flow/scenes.maco` | portable collision, title, village/room transitions |
| `entities/slots.maco` | camera anchor and reserved type 1/2 slots |
| `entities/player.maco` | four-way movement, doors, directional sword |
| `entities/npcs.maco` | elder and healer dialogue |
| `entities/enemies.maco` | chase, sword hit and contact damage |
| `entities/items.maco` | key, sword, Root relic, Ember chest |
| `entities/controller.maco` | HUD, dialogue, progress and victory |

## Original resources

Every sprite, tile, map, script map, `.m8t` score and `.wav` companion is
generated by `make_assets.py` in this folder and is original work. The desktop
font is the engine's bundled `assets/fonts/default.ttf`; no third-party sprite,
tile or audio sample is included.
