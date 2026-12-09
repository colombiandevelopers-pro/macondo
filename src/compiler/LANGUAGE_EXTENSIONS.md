# Arreglos, expresiones, bucles y funciones MACO

Estas extensiones están disponibles **solo para escritorio y PS1** y requieren
recompilar tanto `macoc` como el runtime. El compilador rechaza arreglos y
funciones para GBA, Genesis y SNES. Los opcodes se añadieron al final de la
tabla existente: un runtime recompilado sigue entendiendo el P-code anterior;
un runtime anterior no puede ejecutar las instrucciones nuevas. El límite de
código es de 8192 instrucciones en escritorio/PS1 y 4096 en las otras consolas.

```maco
int board[128];
int index=0;
int total=0;

FUNCTION fill() {
    index = 0;
    while (index < 128) {
        board[index] = index & 0x88;
        index += 1;
    }
}

WORLD {
    call(fill);
    total = board[1] + (4 * 3);
}
```

- Solo hay arreglos globales `int nombre[tamano];`, declarados antes de las
  entidades y funciones, sin inicializadores. La suma de tamaños es como
  máximo 4096 celdas de 16 bits. Empiezan en cero; no se pueden persistir con
  `save_var` ni copiar o dibujar con `set_var`/`draw_var`.
- Índices dinámicos y valores son enteros con signo de 16 bits. Una lectura
  fuera de rango devuelve cero; una escritura fuera de rango se ignora.
  Las asignaciones indexadas son `a[expresion] = expresion;`, incluidos
  índices anidados; no se admite `a[i] += valor`.
- En asignaciones enteras, índices, `if` y `while` se permiten paréntesis,
  literales decimales y hexadecimales, variables enteras, propiedades de
  entidad, lectura de arreglos, unarios `-`, `~`, `!`, y binarios `* / % + -
  << >> < <= > >= == != & ^ |`, con precedencia tipo C. Desplazamiento a la
  derecha es lógico; divisiones por cero y desplazamientos fuera de 0..15
  devuelven cero. Operadores `&&` y `||` no están soportados. Si se leen
  variables `float` o `double`, se usan los valores escalados por 100 de la VM,
  no aritmética de punto flotante. Los literales
  iniciales de declaraciones escalares siguen siendo decimales, no
  expresiones; asignar expresiones en un evento.
- `while (expresion) {` necesita llaves y cierre en otra línea. No hay `break`
  ni `continue`. Cada evento tiene un máximo de 40 000 instrucciones; al
  agotarlo **se interrumpe**, no se reanuda automáticamente y los cambios ya
  realizados permanecen. Dividir trabajos largos en varios frames.
- `FUNCTION nombre() { ... }` define una rutina sin parámetros ni variables
  locales; todas las variables usadas se comparten globalmente. Se invoca
  mediante `call(nombre);`. Se permiten llamadas adelantadas y recursivas,
  con 16 retornos como máximo. Al superar ese límite, el evento se interrumpe
  sin revertir cambios. `return;` termina la función o el evento. Para datos
  por nivel de recursión se deben gestionar arreglos/pilas explícitamente.
  No se pueden invocar funciones como parte de una expresión.
- Las asignaciones simples a propiedades de entidad admiten expresiones
  enteras. `draw_sprite(id, x, y)` dibuja un sprite centrado con argumentos
  enteros dinámicos en escritorio y PS1; se admiten hasta 64 envíos de script
  por frame y se comparte el límite de sprites del port con las entidades.
  `seed_random(expresion)` mezcla un valor en el generador de la VM; no es un
  generador criptográfico. Los argumentos de otras funciones integradas
  conservan sus restricciones anteriores.

`tools/test_maco_arrays.maco` y `tools/test_maco_arrays.c` prueban la ruta
compilador → P-code → VM. `tools/test_maco_language.py` comprueba rechazos.

## Matemáticas enteras

Se pueden usar dentro de cualquier expresión entera, en todos los destinos:

```maco
int angle=0;
int speed=0;
int bar=0;
angle = atan2(player_y - y, player_x - x);
speed = clamp(speed + 1, 0, 8);
bar = lerp(bar, hp * 10, 20);
x = x + cos(angle) * speed / 1000;
y = y + sin(angle) * speed / 1000;
```

| Función | Resultado |
|---|---|
| `sin(grados)` / `cos(grados)` | −1000..1000 (seno/coseno por 1000). |
| `atan2(y, x)` | Ángulo en grados, −180..180. |
| `min(a,b)` / `max(a,b)` | Menor/mayor. |
| `clamp(v,min,max)` | Limita `v` al intervalo. |
| `floor(v)` / `ceil(v)` | Redondea valores expresados en centésimas a un entero (x100). |
| `abs(v)` | Valor absoluto. |
| `lerp(a,b,porcentaje)` | Interpolación con porcentaje 0..100. |

Los ángulos son grados enteros; no se usan flotantes ni `libm` en consolas.
En los exports nativos AOT, las tablas LUT de seno y `atan2` se generan dentro
del código de la ROM **solo si el script llama a `sin`, `cos` o `atan2`**. Un
juego sin trigonometría no paga esos bytes ni el código de soporte.

## Cadenas (escritorio y AOT de 16/32 bits)

Las funciones de cadena son sentencias con destino final, como
`benchmark_metrics`:

```maco
string dialog="THE OLD MAGE: HELLO";
string line="";
string field="";
string number="";
int length=0;
int index=0;
int value=0;

len(dialog, length);                     // longitud
find(dialog, "MAGE", index);             // índice o -1
sub(dialog, 0, 12, line);                // también slice(...)
split("POTION|ETHER|RUN", "|", 1, field);
tonum("25", value);                      // 25
tostr(value, number);                    // "25"
format("HP {}/{}", 3, 9, line);          // dos valores
format("SCORE %d", 500, line);           // un valor
```

`draw_string(variable, x, y)` dibuja una variable `string` sin el prefijo
`nombre: ` y está disponible en todos los destinos. `sub`, `slice`, `split`,
`len`, `find`, `tonum`, `tostr` y `format` están disponibles en escritorio y en
los puertos AOT de 16/32 bits que definen `MACONDO_HAS_STRINGS` (PS1,
Dreamcast, Saturn, N64, NeoGeo, GBA, Genesis, SNES y Jaguar). Los puertos
8-bit pequeños y Nano rechazan esas llamadas al compilar; use
`#if MACONDO_HAS_STRINGS` con una rama literal, como hace el ejemplo
`examples/test/rpg_text_effects`.

## Mapas de tiles por script (escritorio, GBA, Genesis, PS1, Dreamcast y N64)

En escritorio el mapa puede llegar a 64x32 celdas de 16x16. En GBA, Genesis,
PS1, Dreamcast y N64 se usa una rejilla fija de 40x15 celdas. La API es la
misma:

```maco
int tile=0;
int solid=0;
int event=0;
int width=0;

map_generate(64, 20, 1234, 2, 1);        // ancho, alto, semilla, suelo, muro
map_enable();
map_width(width);
map_set(3, 4, 5);                        // tile visual
map_set_solid(3, 4, 1);                  // colisión de la celda
map_get(3, 4, tile);
map_event_set(3, 4, 1);                  // evento en la celda
map_event_get(3, 4, event);
map_event_at(hero_x, hero_y, event);     // consulta por píxeles
map_solid_at(hero_x, hero_y + 9, solid);
map_disable();
```

| Función | Efecto |
|---|---|
| `map_create(w,h,fill)` | Crea/reinicia el mapa con un tile de relleno. |
| `map_generate(w,h,seed,suelo,muro)` | Cueva procedural determinista. |
| `map_fill(tile)` | Rellena todos los tiles visuales. |
| `map_set(tx,ty,tile)` / `map_set_solid(tx,ty,flag)` | Cambia visual/colisión. |
| `map_get(tx,ty,var)` | Lee el tile de una celda. |
| `map_width(var)` / `map_height(var)` | Tamaño actual. |
| `map_event_set(tx,ty,id)` / `map_event_get(tx,ty,var)` | Eventos por celda. |
| `map_event_at(px,py,var)` / `map_solid_at(px,py,var)` | Consultas por píxel. |
| `map_enable()` / `map_disable()` / `map_clear_events()` | Activa, oculta o limpia eventos. |

La celda 0 es aire/fondo. El HAL de escritorio dibuja cada tile con una paleta
propia y usa la capa de colisión. GBA recarga solo las columnas de 8 píxeles
afectadas; Genesis actualiza los cuatro tiles VDP de la celda; PS1 copia la
rejilla de 8 bits a su capa de mapa en RAM; Dreamcast y N64 mantienen una copia
escribible de la imagen de mapa pre-renderizada y editar una celda es un solo
blit de 16x16. Estos cinco definen `MACONDO_HAS_SCRIPT_MAPS=1`.

GB y GBC usan `MACONDO_HAS_MAP_OVERLAY=1`: mantienen el mapa Tiled precargado y
una tabla de parches dispersa. `map_set`, `map_set_solid` y `map_event_*`
modifican solo las celdas tocadas; el renderer escribe únicamente las 2x2
entradas de tilemap de esa celda. `map_generate`, `map_create` y `map_fill` se
rechazan allí: exigirían un mundo escribible completo y un redibujado caro.

SNES sigue usando mapas Tiled estáticos y vale 0; su nivel pre-rasterizado en
VRAM necesitaría otro pipeline de nametables. El build detecta si el P-code usa
`map_*`: solo entonces define `MACO_SCRIPT_MAP`/`MACO_MAP_OVERLAY` y reserva la
estructura correspondiente; un script sin edición de tiles conserva el
renderizador actual sin coste extra. Los puertos
que no implementan la API rechazan las funciones al compilar. Los ejemplos
`examples/test/rpg_text_effects` y `examples/hard/procedural_cavern` muestran
las tres áreas con ramas para consolas 8/16 bits.
