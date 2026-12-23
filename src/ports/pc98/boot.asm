; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; NEC PC-98 2HD floppy IPL. The BIOS loads this 1024-byte sector at
; 1FC0:0000 and jumps to it in real mode. It relocates itself to 9000:0000,
; reads PAYLOAD_SECTORS 1024-byte sectors (C0/H0/R2 onwards, 8 sectors per
; track, 2 heads) with disk BIOS INT 1Bh into 0x10000, sets 640x400
; 16-colour analog graphics with INT 18h, masks the PICs, enters flat
; 32-bit protected mode, clears the payload BSS and jumps to 0x10000.
; Assembles with nasm -f bin. GPL-2.0.
BITS 16
ORG 0

%ifndef PAYLOAD_SECTORS
%define PAYLOAD_SECTORS 1
%endif
%ifndef BSS_START
%define BSS_START 0x00010000
%endif
%ifndef BSS_END
%define BSS_END 0x00010000
%endif
%define RELOC_SEG 0x9000
%define RELOC_LIN 0x90000

start:
    jmp short begin
    nop
    db 'MACONDO '            ; OEM name (no file system on this disk)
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
    mov al, [es:0x0584]       ; DA/UA of the boot drive
    mov [daua], al

read_loop:
    cmp word [left], 0
    je read_done
    mov byte [retries], 4
.retry:
    mov ax, [dest_seg]
    mov es, ax
    xor bp, bp
    mov bx, 1024
    mov ch, 3                 ; N = 3 (1024-byte sectors)
    mov cl, [cyl]
    mov dh, [head]
    mov dl, [sec]
    mov al, [daua]
    mov ah, 0x56              ; MFM | SEEK | READ DATA
    int 0x1B
    jnc .ok
    dec byte [retries]
    jnz .retry
    jmp fail
.ok:
    add word [dest_seg], 64   ; 1024 bytes
    dec word [left]
    inc byte [sec]
    cmp byte [sec], 9
    jb read_loop
    mov byte [sec], 1
    inc byte [head]
    cmp byte [head], 2
    jb read_loop
    mov byte [head], 0
    inc byte [cyl]
    jmp read_loop

read_done:
    mov ah, 0x0D              ; text display off
    int 0x18
    mov ah, 0x42              ; graphics mode: 640x400, colour
    mov ch, 0xC0
    int 0x18
    mov al, 0x01              ; analog 16-colour mode
    out 0x6A, al
    mov ah, 0x40              ; graphics display on
    int 0x18

    cli
    mov al, 0xFF              ; mask master and slave PIC
    out 0x02, al
    out 0x0A, al
    lgdt [gdt_desc]
    mov eax, cr0
    or eax, 1
    mov cr0, eax
    jmp dword 0x08:(RELOC_LIN + pm32)

fail:
    jmp fail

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
    dw 0xFFFF, 0x0000         ; 0x08 flat code
    db 0x00, 0x9A, 0xCF, 0x00
    dw 0xFFFF, 0x0000         ; 0x10 flat data
    db 0x00, 0x92, 0xCF, 0x00
gdt_end:
gdt_desc:
    dw gdt_end - gdt - 1
    dd RELOC_LIN + gdt

daua:     db 0x90
cyl:      db 0
head:     db 0
sec:      db 2
retries:  db 0
dest_seg: dw 0x1000
left:     dw PAYLOAD_SECTORS

times 1024 - ($ - $$) db 0
