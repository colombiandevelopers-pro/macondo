# Solaris GP — Genesis SEGA SSF Mode 7

Circuito Grand Prix 1024×1024 con 6 mipmaps residentes y 128 kernels de línea de barrido en 68000 (modo H32 256×224).

## Compatibilidad (Mapper SEGA SSF)

La ROM de Genesis se empaqueta a **8 MB (16 bancos × 512 KB)** usando la cabecera `SEGA SSF`:
- **Banco 0 (`0x000000`)**: código del juego, runtime, tablas de punteros y LUTs de proyección/trigonometría.
- **Bancos 1..3 (`0x080000..0x1FFFFF`)**: `mip0` (1024×1024 con padding).
- **Banco 4 (`0x200000..0x27FFFF`)**: `mip1` (512×512 con padding).
- **Banco 5 (`0x280000..0x2FFFFF`)**: `mip2..mip5` (256×256..32×32).
- **Bancos 6..15 (`0x300000..0x7FFFFF`)**: 128 kernels 68000 precompilados (Slot 6 vía `0xA130FC`).

> **Nota de compatibilidad:** Funciona en **Genesis Plus GX** (RetroArch / standalone) y en **Mega EverDrive Pro** (y flashcarts compatibles con el mapper SSF). No funciona en cartuchos estándar de 4 MB ni en emuladores que ignoren el registro `0xA130FC`.
> Además, `save_var` / `restore_var` quedan deshabilitados en modo SSF porque la SRAM estándar de Mega Drive se mapea en `$200000`, donde reside `mip1` (Banco 4).

## Controles (Genesis)

- `START` / `A`: Iniciar / reiniciar carrera
- `UP` / `B` / `C`: Acelerar
- `DOWN`: Frenar / reversa
- `LEFT` / `RIGHT`: Girar
- `A`: Turbo manual

## Compilar

```powershell
.\macoc.exe --port genesis examples\hard\solaris_gp\main.maco build\exports\solaris_gp.pcode
python tools\build_port.py genesis examples\hard\solaris_gp\main.maco build\exports\solaris_gp.pcode build\exports\solaris_gp-genesis.bin
```
