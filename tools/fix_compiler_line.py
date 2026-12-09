# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

from pathlib import Path
p=Path('src/compiler/compiler.c')
s=p.read_text(encoding='utf-8')
s=s.replace('strcmp(prop_op, "-\x1f=")','strcmp(prop_op, "-= ")')
s=s.replace('strcmp(prop_op, "-= ")','strcmp(prop_op, "-=")')
p.write_text(s,encoding='utf-8',newline='')
