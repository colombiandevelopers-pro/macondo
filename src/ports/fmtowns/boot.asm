; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; FM Towns IPL4 CD loader. GPL-2.0.
; The FM Towns boot ROM loads the first four 2048-byte sectors at 0xB0000
; and enters in 16-bit real mode at 0xB000:0004. This stub switches to flat
; 32-bit protected mode, streams PAYLOAD.BIN from the CD-ROM controller
; through PIO into extended RAM at 0x100000, zeroes BSS and jumps to the
; flat-linked native runtime.
BITS 16
ORG 0

%ifndef MSF0
%define MSF0 0x00
%endif
%ifndef MSF1
%define MSF1 0x02
%endif
%ifndef MSF2
%define MSF2 0x00
%endif
%ifndef MSF3
%define MSF3 0x00
%endif
%ifndef MSF4
%define MSF4 0x02
%endif
%ifndef MSF5
%define MSF5 0x00
%endif
%ifndef PAYLOAD_SECTORS
%define PAYLOAD_SECTORS 1
%endif
%ifndef BSS_START
%define BSS_START 0x00100000
%endif
%ifndef BSS_END
%define BSS_END 0x00100000
%endif
%ifndef PAYLOAD_ENTRY
%define PAYLOAD_ENTRY 0x00100000
%endif

    db 'IPL4'
    cli
    push cs
    pop ds
    lgdt [gdt_desc]
    mov eax, cr0
    or eax, 1
    mov cr0, eax
    jmp 0x08:pm_loader

BITS 32
pm_loader:
    mov ax, 0x10
    mov ds, ax
    mov es, ax
    mov fs, ax
    mov gs, ax
    mov ss, ax
    mov esp, 0x001FC000

    ; Wait for the CD-ROM controller to accept a command.
.wait_dry:
    mov dx, 0x04C0
    in al, dx
    test al, 1
    jz .wait_dry

    ; Eight parameter bytes: start MSF, end MSF, unused, unused.
    mov dx, 0x04C4
    mov al, MSF0
    out dx, al
    mov al, MSF1
    out dx, al
    mov al, MSF2
    out dx, al
    mov al, MSF3
    out dx, al
    mov al, MSF4
    out dx, al
    mov al, MSF5
    out dx, al
    xor al, al
    out dx, al
    out dx, al

    ; Mode 1 read with status packets (0x22).
    mov dx, 0x04C2
    mov al, 0x22
    out dx, al

    mov edi, 0x00100000
    mov ebp, PAYLOAD_SECTORS

.sector:
.wait_packet:
    mov dx, 0x04C0
    in al, dx
    test al, 2
    jz .wait_packet
    mov dx, 0x04C2
    in al, dx
    mov bl, al
    in al, dx
    in al, dx
    in al, dx
    mov dx, 0x04C0
    mov al, 0x80
    out dx, al
    cmp bl, 0x22
    jne .wait_packet

    ; CPU transfer of the 2048 user bytes.
    mov dx, 0x04C6
    mov al, 0x08
    out dx, al
    mov ecx, 2048
    mov dx, 0x04C4
.read_sector:
    in al, dx
    stosb
    dec ecx
    jnz .read_sector
    dec ebp
    jnz .sector

    ; BSS is not part of the flat binary; clear it before entering C.
    mov edi, BSS_START
    mov ecx, (BSS_END - BSS_START) / 4
    xor eax, eax
    rep stosd

    jmp 0x18:PAYLOAD_ENTRY

gdt:
    dq 0
gdt_boot_code:
    dw 0xFFFF, 0x0000
    db 0x0B, 0x9A, 0xCF, 0x00
gdt_flat_data:
    dw 0xFFFF, 0x0000
    db 0x00, 0x92, 0xCF, 0x00
gdt_flat_code:
    dw 0xFFFF, 0x0000
    db 0x00, 0x9A, 0xCF, 0x00
gdt_end:
gdt_desc:
    dw gdt_end - gdt - 1
    dd 0x000B0000 + gdt
