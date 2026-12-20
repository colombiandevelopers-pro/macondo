# Star Dodge — GB / NES

Juego mínimo para los ports nativos experimentales de Macondo. Mueve la nave
con la cruceta y esquiva los tres enemigos. Los corazones muestran las tres
vidas; después de perder, pulsa **A/FIRE** para reiniciar. Cada impacto activa
un periodo breve de invulnerabilidad.

Los identificadores de recursos están en `constants.maco`. El fondo repite un
tile de estrellas y se desplaza por hardware en escritorio/PS1/Dreamcast.
En los ports nativos pequeños, las estrellas son una entidad explícita. La melodía y
el efecto de impacto utilizan tonos generados por las consolas. Sus recursos
fuente son `assets/music.m8t` y `assets/hit.m8t`. El script ahora selecciona esos tonos con
`#if MACONDO_LOW_RESOURCE`; en escritorio/PS1/Dreamcast selecciona sus
compañeros PCM `assets/music.wav` y `assets/hit.wav`, sin empaquetar la otra rama. Esto no
empaqueta recursos de la otra rama. Los ports nativos ahora usan las variantes
16×16 de `assets/16`; los BMP originales de 8×8 se conservan para escritorio.

Los cuatro BMP y los WAV son regenerables con
`python examples/beginner/native_8bit_game/make_assets.py`; solo el audio se puede
regenerar con `python tools/make_port_audio.py`. Consulte
`documentation/PLATFORM_CONDITIONALS.md`.

```powershell
.\macoc.exe --port gb examples/beginner/native_8bit_game/main.maco build/exports/native-game.gb
.\macoc.exe --port nes examples/beginner/native_8bit_game/main.maco build/exports/native-game.nes
python tools/test_native_8bit_game.py --mesen "C:/Users/Incheon/Downloads/emulators/mesen/Mesen.exe"
```

La prueba de Mesen comprueba controles, enemigos, sprites, scroll, impactos,
vidas, reinicio, escrituras de audio y ritmo de actualización. La latencia que
muestra es la observada desde el inicio del frame hasta el final de la lógica,
no es una medición de CPU pura ni un límite para todos los juegos. Los ports y
su formato de audio están descritos en `documentation/NATIVE_8BIT.md`.
