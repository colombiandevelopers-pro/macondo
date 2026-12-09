# Prueba de formatos de audio

`main.maco` demuestra `#if MACONDO_SOUND_OGG`, `MACONDO_SOUND_MP3`,
`MACONDO_SOUND_WAV` y `MACONDO_SOUND_M8T`. Las macros describen formatos de
**origen aceptados para exportar**, no necesariamente decodificadores nativos.

| Destino | Archivos seleccionados | Reproducción |
|---|---|---|
| Windows/Linux/macOS | música y efectos OGG y MP3 | Raylib, si fue compilado con los códecs correspondientes. |
| PS1 | música y efectos OGG y MP3 | FFmpeg los decodifica al exportar; el empaquetador genera ADPCM mono para SPU. |
| Dreamcast | música y efectos OGG y MP3 | FFmpeg los decodifica al exportar; el empaquetador genera PCM mono de 16 bits. |
| SNES, Saturn, N64, Neo Geo | WAV PCM | El port utiliza o convierte el WAV a su formato propio. |
| GBA, Genesis, Jaguar y los ports de 8 bits | M8T | Secuencias de tonos adaptadas al port. |

En los destinos OGG/MP3, el juego alterna la música y el efecto entre los dos
formatos cada dos segundos. Espacio reproduce el efecto OGG; Enter, el MP3. En
los demás destinos reproduce la música seleccionada y el efecto con espacio y
periódicamente. Los archivos son tonos originales sintetizados con
`generate_assets.py`; los cuatro formatos se incluyen en `assets/`.

## Ejecutar y exportar desde Windows

```powershell
.\macoc.exe --port windows examples/test/audio_formats/main.maco examples/test/audio_formats/main.pcode
.\macorun.exe examples/test/audio_formats/main.pcode
.\macoc.exe --port ps1 examples/test/audio_formats/main.maco build/exports/audio_formats/audio-ps1.cue
.\macoc.exe --port dreamcast examples/test/audio_formats/main.maco build/exports/audio_formats/audio-dreamcast.cdi
```

PS1 genera `.cue` y `.bin`; distribuya ambos. Dreamcast requiere un lector o
emulador que acepte el CDI MIL-CD. El `.elf` no incluye los archivos del disco.
La exportación PS1/Dreamcast requiere el SDK correspondiente. Los sonidos son
pequeños para cumplir los presupuestos actuales de memoria y no son streaming.

Para OGG/MP3 en PS1/Dreamcast, el host necesita FFmpeg. `maco.config` ya apunta
al ejecutable de Windows x64 en `.toolchain/common/ffmpeg/windows-x64/`. En
Linux/macOS configure `ffmpeg` en la sección del host o instálelo en PATH.
`MACONDO_FFMPEG`, si está definido, tiene prioridad sobre la configuración;
los proyectos que solo usan WAV/M8T no necesitan FFmpeg. Para regenerar los
archivos de este ejemplo, con FFmpeg y sus codificadores Vorbis/MP3 instalados:

```powershell
python examples/test/audio_formats/generate_assets.py
python -m unittest discover -s tools -p 'test_audio_formats.py'
python -m unittest discover -s tools -p 'test_audio_conversion.py'
```

Los codificadores agregan metadatos/retardo y sus archivos no tienen por qué
ser idénticos entre versiones. La mezcla a mono, el remuestreo y la conversión
ADPCM pueden cambiar la calidad; Dreamcast no conserva la compresión OGG/MP3.
Conserve los WAV originales como masters. La construcción y las pruebas de
emulador no sustituyen una prueba de escucha ni validan hardware físico. Los
resultados y limitaciones observados están en `VALIDATION.md`.
