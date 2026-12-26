; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; NEC PC-98 2HD floppy spillover IPL (used ONLY when the embedded payload
; exceeds the 508 KiB conventional-memory budget). Reads PAYLOAD_SECTORS into
; 0x10000, unlocks A20 + Unreal Mode, streams ASSET_SECTORS (GRAPHICS.BIN +
; TONES.BIN) via INT 1Bh through bounce buffer 0x8000:0000 into extended RAM
; at 0x00100000, writes a little-endian MPA1 table at 0x0009F800, enters flat
; 32-bit protected mode, clears BSS and jumps to 0x10000.
BITS 16
ORG 0

%ifndef PAYLOAD_SECTORS
%define PAYLOAD_SECTORS 1
%endif
%ifndef ASSET_SECTORS
%define ASSET_SECTORS 0
%endif
%ifndef GFX_BYTES
%define GFX_BYTES 0
%endif
%ifndef GFX_READ_BYTES
%define GFX_READ_BYTES 0
%endif
%ifndef TONES_BYTES
%define TONES_BYTES 0
%endif
%ifndef BSS_START
%define BSS_START 0x00010000
%endif
%ifndef BSS_END
%define BSS_END 0x00010000
%endif
%define RELOC_SEG 0x9000
%define RELOC_LIN 0x90000
%define ARENA_LIN 0x00100000
%define BOUNCE_SEG 0x8000

start:
    jmp short begin
    nop
    db 'MACONDO '
begin:
    cli
    cld
    push cs
    pop ds
    mov ax, RELOC_SEG
    mov es, ax
    xor si, si
    xor di, di
    mov cx, 512
    rep movsw
    jmp RELOC_SEG:relocated

relocated:
    mov ax, RELOC_SEG
    mov ds, ax
    mov ss, ax
    mov sp, 0xF000
    sti
    xor ax, ax
    mov es, ax
    mov al, [es:0x0584]       ; DA/UA of boot drive
    mov [daua], al

    ; 1) Read code payload into 0x10000..
    mov word [left], PAYLOAD_SECTORS
    mov word [dest_seg], 0x1000
read_payload:
    cmp word [left], 0
    je payload_done
    call read_one_sector
    add word [dest_seg], 64
    dec word [left]
    jmp read_payload

payload_done:
    ; 2) Enable A20 on PC-98 and enter Unreal Mode (4 GiB ES limit)
    mov word [left], ASSET_SECTORS
    cmp word [left], 0
    je read_done
    xor al, al
    out 0xF2, al
    cli
    push ds
    push es
    lgdt [gdt_desc]
    mov eax, cr0
    or al, 1
    mov cr0, eax
    mov bx, 0x10
    mov ds, bx
    mov es, bx
    and al, 0xFE
    mov cr0, eax
    pop es
    pop ds
    sti

    ; 3) Stream trailing sectors through bounce buffer 0x8000:0000 -> 0x00100000+
    mov word [dest_seg], BOUNCE_SEG
read_assets:
    cmp word [left], 0
    je assets_done
    call read_one_sector
    push ds
    xor ax, ax
    mov es, ax
    mov ax, BOUNCE_SEG
    mov ds, ax
    xor esi, esi
    mov edi, [cs:ext_dst]
    mov ecx, 256
    a32 rep movsd
    pop ds
    add dword [ext_dst], 1024
    dec word [left]
    jmp read_assets

assets_done:
    ; 4) Write little-endian MPA1 table at 0x0009F800 (0x9F80:0000)
    mov ax, 0x9F80
    mov es, ax
    xor di, di
    mov dword [es:di], 0x4D504131     ; 'MPA1'
    mov dword [es:di+4], 0            ; count
    mov dword [es:di+8], ARENA_LIN    ; arena_start
    mov dword [es:di+12], ARENA_LIN + (ASSET_SECTORS * 1024)
    add di, 16
    mov eax, GFX_BYTES
    test eax, eax
    jz .no_gfx
    mov si, gfx_name
    mov ebx, ARENA_LIN
    call write_entry
.no_gfx:
    mov eax, TONES_BYTES
    test eax, eax
    jz read_done
    mov si, tones_name
    mov ebx, ARENA_LIN + GFX_READ_BYTES
    call write_entry

read_done:
    mov ah, 0x0D              ; text display off
    int 0x18
    mov ah, 0x42              ; 640x400 colour
    mov ch, 0xC0
    int 0x18
    mov al, 0x01              ; analog 16-colour
    out 0x6A, al
    mov ah, 0x40              ; graphics display on
    int 0x18

    cli
    mov al, 0xFF
    out 0x02, al
    out 0x0A, al
    lgdt [gdt_desc]
    mov eax, cr0
    or eax, 1
    mov cr0, eax
    jmp dword 0x08:(RELOC_LIN + pm32)

read_one_sector:
    mov byte [retries], 4
.rt:
    mov ax, [dest_seg]
    mov es, ax
    xor bp, bp
    mov bx, 1024
    mov ch, 3
    mov cl, [cyl]
    mov dh, [head]
    mov dl, [sec]
    mov al, [daua]
    mov ah, 0x56
    int 0x1B
    jnc .ok
    dec byte [retries]
    jnz .rt
    jmp fail
.ok:
    inc byte [sec]
    cmp byte [sec], 9
    jb .done
    mov byte [sec], 1
    inc byte [head]
    cmp byte [head], 2
    jb .done
    mov byte [head], 0
    inc byte [cyl]
.done:
    ret
fail:
    jmp fail

; write_entry(si = name, ebx = addr, eax = size, es:di = entry ptr)
write_entry:
    push eax
    push di
    mov cx, 16
.cp:
    lodsb
    stosb
    test al, al
    jz .pad
    loop .cp
    jmp .meta
.pad:
    dec cx
    jcxz .meta
    xor al, al
    rep stosb
.meta:
    pop di
    pop eax
    mov [es:di+16], ebx
    mov [es:di+20], eax
    add di, 24
    inc dword [es:4]
    ret

BITS 32
pm32:
    mov ax, 0x10
    mov ds, ax
    mov es, ax
    mov fs, ax
    mov gs, ax
    mov ss, ax
    mov esp, 0x0009F000
    mov edi, BSS_START
    mov ecx, (BSS_END - BSS_START) / 4
    xor eax, eax
    rep stosd
    mov eax, 0x00010000
    jmp eax

align 8
gdt:
    dq 0
    dw 0xFFFF, 0x0000
    db 0x00, 0x9A, 0xCF, 0x00
    dw 0xFFFF, 0x0000
    db 0x00, 0x92, 0xCF, 0x00
gdt_end:
gdt_desc:
    dw gdt_end - gdt - 1
    dd RELOC_LIN + gdt

gfx_name:   db 'GRAPHICS.BIN', 0
tones_name: db 'TONES.BIN', 0
daua:       db 0x90
cyl:        db 0
head:       db 0
sec:        db 2
retries:    db 0
dest_seg:   dw 0x1000
left:       dw 0
ext_dst:    dd ARENA_LIN

times 1024 - ($ - $$) db 0
