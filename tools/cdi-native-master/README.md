# Native CD-i master (`cdi_master.py`)

Native replacement for the 16-bit DOS `TOOLS/Master/VCDMASTR.EXE` from the
TwBurn CD-i SDK. It writes the CD-i Green Book disc image directly on the host
from the same `build.cd` script used by Macondo, so building and linking CD-i
games no longer requires DOSBox.

## Usage

```sh
python cdi_master.py --root <build-dir> <build-dir>/build.cd
# or, as tools/build_phase4_ports.py invokes it:
cd <build-dir>
python <repo>/tools/cdi-native-master/cdi_master.py build.cd
```

The output image path comes from `volume "<name>" in "<path>"` in the script
(relative to `--root`, default cwd), and can be overridden with `-o`.
`--time "YYYY-MM-DD HH:MM:SS"` or `MACONDO_CDI_TIME` fixes the master timestamp
for reproducible comparison; `SOURCE_DATE_EPOCH` is also accepted.

## What it implements

- `build.cd` subset: `album`, `publisher`, `preparer`, `volume ... in ...`,
  `copyright/abstract/biblio file ... from ...`, `message ... from ...`,
  `application file ... from ...`, and a flat root directory block with
  `owner`/`protection` attributes.
- CD-i volume file structure descriptor (VTOC) at LBA 16, terminator at 17.
- 2250-sector silent message area (when a `message` source is declared),
  matching VCDMASTR's 30-second PCM message reservation.
- Motorola path table at LBA 2268, root directory at LBA 2269, data files from
  LBA 2270 in directory order, volume padded to a whole second (75 sectors).
- CD-i directory records (self/parent, files, auto `PATH_TBL;` entry), OS-9
  binary timestamps (DOS 2-second file mtime granularity), VTOC ASCII date.
- Mode 2 Form 1 sectors with CRC-32/CD-ROM-EDC (ECMA-130) and Reed-Solomon
  P/Q ECC (GF(2^8), polynomial 0x11D); Mode 2 Form 2 zero sectors for pregap,
  reserved and message areas; BCD MSF headers with 2-second pregap offset.
- 150-sector pregap in the `.cdi` image, matching VCDMASTR; the Macondo
  builder strips it to produce the `.bin` + `.cue`.

The implementation is intentionally limited to the flat root volume layout
Macondo produces; nested subdirectories and realtime audio/video tracks are
rejected. It is an independent Python implementation based on the CD-i Green
Book structures (`OS9/CDI/DEFS/CDI.H`) and standard CD-ROM EDC/ECC math.
