# Chipmunk Lab: dos DLL y cinco pruebas de física (Windows x64)

Este ejemplo muestra cómo extender Maco con **dos bibliotecas independientes**:

| Índice | Biblioteca | Responsabilidad |
|---|---|---|
| 0 | `chipmunk_game.dll` | El adaptador de `chipmunk_game.c` crea y actualiza un espacio Chipmunk2D. |
| 1 | `menu_helpers.dll` | `menu_helpers.c` calcula el desplazamiento del menú y convierte teclas a un eje. No depende de Chipmunk. |

`main.maco` declara la interfaz y reúne los módulos de `modules/`. El controlador
recoge las teclas y avanza la simulación; las entidades consultan y representan
sus propios cuerpos. El estado físico pertenece exclusivamente a la DLL 0.
Este proyecto es un banco de pruebas, no un binding exhaustivo de Chipmunk2D.

## Ejecutar y controles

Desde la raíz del proyecto, después de reconstruir el compilador y runtime:

```powershell
.\.toolchain\mingw\mingw64\bin\mingw32-make.exe -f Makefile.windows all PYTHON=python
.\macoc.exe --port windows examples/hard/chipmunk_game/main.maco examples/hard/chipmunk_game/main.pcode
.\macorun.exe examples/hard/chipmunk_game/main.pcode
```

En el **menú**, izquierda/derecha seleccionan una prueba y Enter la abre. En una
prueba: izquierda/derecha mueven el cuerpo azul; arriba aplica un impulso;
abajo reconstruye la escena; espacio vuelve al menú. Esc cierra el programa.
También funcionan A/D/W/S y Z como alternativas de Raylib. La simulación usa
un paso fijo de 1/60 s por cuadro; el runtime de escritorio apunta a 60 FPS.

## Escenas

1. **Rebote:** ocho círculos dinámicos con distintas masas y elasticidades,
   gravedad, paredes estáticas y contactos entre cuerpos.
2. **Pila:** círculos y ocho cajas con masas, fricción y contactos. Empuje la pila
   con el cuerpo azul o aplique un impulso.
3. **Articulaciones:** cinco cuerpos unidos por una articulación de pivote,
   tres de pasador y un resorte amortiguado. Los puntos blancos muestran las
   posiciones interpoladas entre los anclajes reales de las restricciones.
4. **Sensor y consultas:** los círculos atraviesan el sensor verde; `sensors`
   cuenta entradas sin respuesta física. `point_hit` y `ray_hit` muestran si la
   consulta puntual cerca de (160,145) y el segmento horizontal en y=145
   encuentran una forma. `contacts` incluye también contactos normales.
5. **Filtros y cuerpo cinemático:** dos círculos superpuestos comparten un
   grupo de exclusión: `filtered` debe permanecer en 0 aunque interactúen con
   otras formas. La plataforma verde es un cuerpo cinemático que se mueve y
   colisiona con los cuerpos dinámicos; `ray_hit` muestra la consulta espacial.

Los sprites representan aproximadamente cada forma. Maco dibuja las cajas
**sin rotación** aunque Chipmunk sí simule su ángulo. El suelo y las paredes
son segmentos estáticos; la línea dibujada es una guía, no geometría física.
Las estadísticas cambian al interactuar; abajo reinicia cuerpos y contadores.

## Organización de los scripts y entidades

`main.maco` contiene importaciones, alias nativos, variables, recursos y la
estructura del controlador. Sus `#include` incorporan los siguientes scripts:

| Archivo en `modules/` | Función |
|---|---|
| `menu.maco` | Selección y entrada a la prueba elegida. |
| `bounce.maco`, `stack.maco`, `joints.maco`, `sensors.maco`, `filters.maco` | Inicialización visual y lógica de cada opción del menú. |
| `scene_common.maco` | Teclas, apertura/reinicio del espacio físico y un solo paso Chipmunk por cuadro. |
| `spawn_bodies.maco` | Fragmento compartido que crea una entidad por cuerpo al entrar o reiniciar. |
| `entities.maco` | Declaraciones `PhysicsBody`, `JointDot` y `SensorGraphic`. |
| `return_menu.maco` | Destruye las entidades visuales y libera la escena antes de volver al menú. |

Estos archivos son fragmentos incluidos en el evento del controlador, salvo
`entities.maco`, que declara entidades al nivel superior. En cada escena, un
bucle se usa **solo al iniciar o reiniciar** para crear las entidades con
`spawn`; no hay un bucle de `draw_sprite` por cuadro. `PhysicsBody.ON_CREATE`
copia el índice de Chipmunk a su `v0`, selecciona `graph` y obtiene la posición
inicial. Después cada instancia actualiza sus propias `x` e `y` en `ON_UPDATE`.
La VM dibuja su sprite normalmente. Los puntos de las articulaciones también
son entidades: guardan índice de articulación en `v0` y punto en `v1`.

El controlador se crea primero y permanece activo durante las escenas; por eso
avanza Chipmunk antes de que las entidades lean sus posiciones en cada cuadro.
Al reiniciar o salir se destruyen primero las entidades visuales, evitando que
conserven índices del espacio físico anterior. La simulación, las formas y
restricciones siguen implementadas en `chipmunk_game.c`; los módulos `.maco`
organizan la lógica, entrada, entidades e interfaz de cada prueba.

## Cómo se declaran y usan funciones exportadas

Fragmentos de `main.maco` y sus módulos:

```c
import "chipmunk_game.dll"; // índice 0
import "menu_helpers.dll";  // índice 1
native_function physics_step(0, "lab_step");
native_function physics_x(0, "lab_x");
native_function menu_wrap(1, "menu_wrap");
// En el evento del controlador:
physics_step(direction, impulse);       // llamada como sentencia
selection = menu_wrap(selection, 1);   // llamada a la segunda DLL
// En PhysicsBody.ON_UPDATE:
x = physics_x(v0, 0);                 // posición del cuerpo de esta entidad
```

Un alias es un nombre Maco único y el segundo nombre es el **símbolo exportado
realmente por la DLL**. El índice corresponde al orden de los `import` activos.
Se admiten hasta 16 bibliotecas y 64 alias, todos sujetos al límite compartido de
96 entradas de recursos. Declare importaciones y alias al nivel superior antes de
`FUNCTION`, `ENTITY` y `WORLD`; proteja importaciones específicas con `#if` al
compilar para otros destinos. Las rutas usan `/` y son relativas al P-code o,
en un ejecutable exportado, al ejecutable. El empaquetador **no** copia ni
incrusta DLL: distribuya ambas y sus dependencias por separado.

Cada símbolo del adaptador tiene exactamente esta firma C, definida en
`src/vm/native_plugin.h`:

```c
MACONDO_PLUGIN_EXPORT int16_t lab_x(void *state, int16_t body, int16_t unused);
```

El runtime resuelve los símbolos una sola vez al iniciar y guarda punteros a
las funciones. `state` lo entrega el runtime desde `create()` de esa DLL;
Maco solo pasa dos argumentos enteros con signo de 16 bits y recibe otro entero
con signo de 16 bits. Las funciones corren sincrónicamente en el hilo de la VM.
La máquina no puede validar la firma real de un símbolo: **no se pueden enlazar
funciones arbitrarias de Chipmunk directamente**. El adaptador traduce esta
firma a `cpSpace*`, `cpBody*`, valores flotantes y otras llamadas nativas.
La API anterior `native_call(index, operation, a, b, destination)` continúa
funcionando mediante el dispatcher v1 de cada DLL.

### Contrato del adaptador de física

| Alias / símbolo | Argumentos Maco | Resultado / efecto |
|---|---|---|
| `physics_open` / `lab_open` | escena 0–5, reservado | 0 libera la escena; 1–5 crean una nueva; devuelve 1 al crearla. |
| `physics_step` / `lab_step` | dirección -1/0/1, impulso 0/1 | Avanza Chipmunk 1/60 s, procesa el cuerpo azul y las consultas. |
| `physics_count` / `lab_count` | 0, 0 | Número de cuerpos dibujables de la escena. |
| `physics_sprite`, `physics_x`, `physics_y` | índice del cuerpo, 0 | ID de sprite o coordenada superior izquierda; -1 si el índice no es válido. |
| `physics_metric` / `lab_metric` | selector, 0 | 0 contactos, 1 sensores, 2 consulta puntual, 3 consulta de segmento, 4 contactos prohibidos del grupo filtrado, 5 articulaciones. |
| `physics_link_x`, `physics_link_y` | índice de articulación, punto 0–4 | Coordenada de un punto entre sus anclajes para dibujar la guía. |
| `menu_wrap` | selección, cambio | Selección circular de 1 a 5, en DLL 1. |
| `menu_axis` | izquierda, derecha | -1, 0 o 1, en DLL 1. |

El manejador de contactos solo actualiza contadores durante `cpSpaceStep` y no
modifica el espacio mientras Chipmunk está bloqueado. La limpieza libera primero
las restricciones, luego formas, cuerpos y espacio; cambiar de prueba no deja
referencias activas. La API nativa de Chipmunk es mucho más amplia: esta muestra
cubre sus conceptos principales, no todos sus tipos de forma/constraints ni su
API completa.

## Reconstrucción y licencias

Las DLL incluidas son Windows x86-64 y dependen solo de bibliotecas de sistema.
Para reconstruirlas, obtenga Chipmunk2D desde
<https://codeberg.org/slembcke/Chipmunk2D>, revisión
`5b45034a8761518800e03dd79f33c3aad0bf7fee`, y ejecute:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File examples/hard/chipmunk_game/build.ps1 -ChipmunkSource C:/ruta/Chipmunk2D
python examples/hard/chipmunk_game/make_assets.py
python -m unittest discover -s tools -p 'test_native_plugin.py'
```

El script acepta `-Gcc` para otro MinGW compatible. La DLL de física enlaza el
código de Chipmunk2D; su licencia MIT está en `CHIPMUNK_LICENSE.txt`. El código
del ejemplo es GPL-2.0. Las DLL son código nativo con todos los permisos del
proceso: cargue únicamente bibliotecas confiables. La guía completa del ABI y
sus restricciones está en `documentation/macondo.html#native-plugins`.
