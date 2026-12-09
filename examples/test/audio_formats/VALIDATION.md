# Estado de las pruebas de audio

Resultados de esta instalación Windows x64; no son certificación de hardware:

- **20 destinos:** `test_audio_formats.py` compila el mismo script para cada
  uno, comprueba los archivos elegidos por los condicionales y ejecuta la
  secuencia de eventos en una VM de escritorio sin dispositivo de audio.
- **Windows:** se abrió el ejemplo con `macorun`; Raylib informó la carga de
  las dos músicas y los dos efectos OGG/MP3. `test_audio_conversion.py` también
  decodifica ambos formatos con la DLL Raylib incluida. No se realizó una
  medición de calidad ni de salida acústica.
- **PS1:** se generaron CUE/BIN y los cuatro recursos ADPCM con el FFmpeg
  configurado. PCSX-ReARMed con BIOS HLE ejecutó el disco: el indicador cambió
  entre formatos y la salida del núcleo contenía muestras no nulas a 300 y 600
  cuadros. Reproducible, si se dispone del núcleo libretro compatible:
  `python tools/test_ps1_audio_emulator.py --core ruta/pcsx_rearmed_libretro.dll`.
  HLE no equivale a una consola física ni a una prueba de escucha.
- **Dreamcast:** se generó el CDI y se probaron los cuatro recursos convertidos
  con el cargador y mezclador PCM reales compilados para el host, observando
  muestras no nulas para cada uno. Al intentar el CDI en Flycast 2.7 con BIOS
  HLE, la ventana quedó negra; una prueba de control con el ejemplo existente
  `platform8bitcolor` también quedó negra en esa configuración. La reproducción
  dentro de Flycast **no se considera validada**. Hace falta repetirla en un emulador/configuración
  compatible o en hardware físico con el soporte de MIL-CD.
- **GB, NES, GBA y Genesis:** se exportaron las ROM con selección M8T y se
  ejecutaron 600 cuadros, respectivamente, con los núcleos Gambatte, Nestopia,
  mGBA y Genesis Plus GX. Todos produjeron imagen y muestras no nulas. Es
  reproducible con `tools/test_audio_tone_emulator.py --port <destino> --core
  <núcleo-libretro>` y el SDK configurado. No es una prueba de escucha.
- **Linux/macOS:** se comprobó la selección de ramas y el P-code, pero no se
  ejecutaron sus runtimes nativos en este host Windows.

La conversión PS1/Dreamcast no conserva necesariamente calidad ni compresión:
ambos mezclan a mono, PS1 usa ADPCM y Dreamcast PCM. Los MP3/OGG son con pérdida.
