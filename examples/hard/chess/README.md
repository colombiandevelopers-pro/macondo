# Ajedrez Macondo

Juego de ajedrez escrito en módulos `.maco`, con partidas humano contra humano,
humano contra CPU, CPU contra CPU y campeonato nacional de ocho participantes
por eliminación. Hay diez perfiles de rivales, retratos con expresiones,
fondos, clasificados y frases de victoria. Los cruces del campeonato que no
incluyen al jugador se **simulan aleatoriamente**; no son partidas de motor.

## Controles

- Menú: arriba/abajo cambia el modo; izquierda cambia el color; derecha cambia
  la profundidad de CPU entre 1 y 4; START/ENTER continúa.
- Campeonato: izquierda/derecha elige un rival; fuego/espacio cambia su
  expresión; START/ENTER confirma. Cada perfil usa su profundidad predefinida.
- Tablero: las flechas mueven el cursor. Fuego/espacio selecciona la pieza,
  después el destino y finalmente confirma. Verde indica jugada válida; rojo,
  inválida. Al apuntar a otra pieza propia se cambia la selección. START/ENTER
  abandona al menú. Se muestra `PENSANDO` durante el turno de CPU y
  `REVISANDO` al comprobar el final de una partida.
- Tras una partida del campeonato, START muestra los clasificados y START
  avanza por las rondas restantes hasta la pantalla final, incluso si el
  jugador ha sido eliminado. Una partida en tablas se vuelve a jugar.

## Motor y límites

La CPU usa tablero 0x88, tablas posicionales, negamax con poda alfa-beta y
búsqueda de quietud de hasta cuatro niveles adicionales. La búsqueda se reparte
entre frames y el tablero visible permanece estable mientras piensa. Las
profundidades altas pueden tardar **mucho**: en una prueba de escritorio, la
posición inicial a profundidad 4 necesitó unos 2600 frames; en PS1 puede ser
más lento. START permite abandonar la partida. No se garantiza ningún Elo.
Las tablas posicionales y la pila están en memoria de la VM, por lo que esta
versión no reproduce el presupuesto de 170 bytes propuesto para NES/GB.

Se validan jaque, mate, ahogado, enroque y captura al paso. La promoción es
automática a dama, como en el código original. Se detectan tres repeticiones
comparando la posición completa, incluidos turno, derechos de enroque y captura
al paso legal. También se reconocen los casos comunes de material insuficiente
(reyes solos, un único alfil/caballo o solo alfiles de un mismo color); otras
posiciones muertas poco comunes no se analizan. Las tablas por 50 jugadas y
repetición se aplican automáticamente, sin exigir reclamación. El límite de
quietud puede afectar la evaluación de posiciones tácticas extremas.

Las exportaciones nativas AOT de PS1 y Dreamcast se compilan con sus SDK; las
pruebas host verifican reglas y búsqueda. En nullDC se ven el menú y el tablero
inicial de ajedrez, y `platform8bitcolor` llega al juego con HUD y terreno. La
partida completa de ajedrez no se ha validado en hardware; PS1 tampoco se ha
probado en DuckStation ni en una consola física. Ambos ports siguen siendo
experimentales.

## Compilar

Desde la raíz del proyecto, en Windows:

```powershell
python tools/chess/build_desktop.py
.\build\chess-prototype.exe
```

El script reconstruye el compilador y la VM en `build`, sin reemplazar los
binarios originales de la raíz, empaqueta los recursos y copia `raylib.dll`
junto al ejecutable. Para PS1, después de construir el compilador de escritorio:

```powershell
.\build\macoc-expanded.exe --port ps1 examples\hard\chess\main.maco build\chess-prototype-ps1.cue
```

Distribuir juntos el `.cue` y su `.bin`. Los generadores y el motor C de
referencia para las pruebas están en `tools/chess`, fuera del directorio del
juego; no se enlazan al juego. Los scripts de ese directorio regeneran los
recursos, perfiles, trabajadores y tablas posicionales. Los identificadores de
sprites están en `constants.maco`; las piezas, retratos y citas usan rangos
contiguos, por lo que cambiar sus valores requiere conservar esa distribución.

## Pruebas

```powershell
.\build\macoc-expanded.exe tools\test_chess_rules.maco build\test-chess-rules.pcode
.\build\macoc-expanded.exe tools\test_chess_status.maco build\test-chess-status.pcode
.\build\macoc-expanded.exe tools\test_chess_draws.maco build\test-chess-draws.pcode
.\build\macoc-expanded.exe tools\test_chess_search.maco build\test-chess-search.pcode
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_rules.c tools\chess\chess.c src\vm\vm.c -o build\test-chess-rules.exe
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_status.c tools\chess\chess.c src\vm\vm.c -o build\test-chess-status.exe
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_draws.c src\vm\vm.c -o build\test-chess-draws.exe
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_search.c tools\chess\chess.c src\vm\vm.c -o build\test-chess-search.exe
.\build\test-chess-rules.exe .\build\test-chess-rules.pcode
.\build\test-chess-status.exe .\build\test-chess-status.pcode
.\build\test-chess-draws.exe .\build\test-chess-draws.pcode
.\build\test-chess-search.exe .\build\test-chess-search.pcode
```

Para ejercitar el P-code de PS1 en el host, sin emular gráficos ni hardware:

```powershell
.\build\macoc-expanded.exe --port ps1 examples\hard\chess\main.maco build\chess-ps1-test.pcode
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_PS1 -DMACONDO_TEST_EVENT_BUDGET -include stdio.h tools\test_maco_arrays.c src\vm\vm.c -o build\test-chess-ps1vm.exe
.\build\test-chess-ps1vm.exe .\build\chess-ps1-test.pcode chess
.\build\test-chess-ps1vm.exe .\build\chess-ps1-test.pcode cpu-depth2
.\build\test-chess-ps1vm.exe .\build\chess-ps1-test.pcode tournament
```

Las pruebas comparan movimientos MACO con el motor C de referencia en once
posiciones, cubren finales, repeticiones, tácticas y restauración del tablero.
También se ejercitan los modos de partida y el cuadro del campeonato con
`tools/test_maco_arrays.c`. No sustituyen una prueba de juego integral. La
extensión de lenguaje está documentada en `src/compiler/LANGUAGE_EXTENSIONS.md`.
