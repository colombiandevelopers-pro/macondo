; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Atari 2600 Nano definitions (6507).
; The 2600 has 128 bytes of RAM at $80-$FF; the stack grows down from $FF.

; Nano runtime state
R0       = $80          ; r0..r7, 2 bytes each
P0       = $90          ; p0..p5 for 2 entities, 2 bytes each
ACTIVE   = $A8
TYPE     = $AA
GEN      = $AC
V0       = $AE          ; v0..v3, 2 bytes each
PC       = $B6
S        = $B8
KEYS     = $B9
PRESS    = $BA
RND      = $BB
POOL     = $BD
DEPTH    = $BE
AA       = $C0
BB       = $C1
CC       = $C2
IMM      = $C3
TMP      = $C5
TMP2     = $C7
PTR      = $C9
PTR2     = $CB
SX0      = $CD
SY0      = $CE
SX1      = $CF
SY1      = $D0
OPCODE   = $D1
LOOPI    = $D2
PREV     = $D3
SAVE_S   = $D4
SAVE_PC  = $D6
SND      = $D8

; TIA / RIOT registers
VSYNC    = $00
VBLANK   = $01
WSYNC    = $02
NUSIZ0   = $04
NUSIZ1   = $05
COLUP0   = $06
COLUP1   = $07
COLUPF   = $08
COLUBK   = $09
CTRLPF   = $0A
PF0      = $0D
PF1      = $0E
PF2      = $0F
AUDC0    = $15
AUDF0    = $17
AUDV0    = $19
INPT4    = $000C
SWCHA    = $0280
SWCHB    = $0282
TIM64T   = $0296
TIMINT   = $0285

; Opcodes (same numbering as src/vm/bytecode.h)
OP_NOP          = 0
OP_LOADI        = 1
OP_MOV          = 2
OP_ADD          = 3
OP_SUB          = 4
OP_ADDI         = 5
OP_SUBI         = 6
OP_GET_PROP     = 7
OP_SET_PROP     = 8
OP_KEY_DOWN     = 9
OP_KEY_PRESSED  = 10
OP_CMP_LT       = 11
OP_CMP_GT       = 12
OP_CMP_EQ       = 13
OP_JMP          = 14
OP_JMP_FALSE    = 15
OP_SPAWN        = 16
OP_DESTROY      = 17
OP_COLLISION    = 18
OP_PLAY_SOUND   = 20
OP_DRAW_TEXT    = 23
OP_SET_POSITION = 25
OP_LOAD_VAR     = 28
OP_STORE_VAR    = 29
OP_DRAW_VAR     = 30
OP_MOVE_LEFT    = 31
OP_MOVE_RIGHT   = 32
OP_MOVE_BY_V0   = 33
OP_RET          = 34
OP_PLAY_MUSIC   = 35
OP_RANDOM_PROP  = 44
OP_DESTROY_ENTITIES = 46
OP_DESTROY_ALL  = 47
OP_CLEAR_SCENE  = 48
OP_MUL          = 70
OP_DIV          = 71
OP_MOD          = 72
OP_CMP_NE       = 78
OP_CMP_LE       = 79
OP_CMP_GE       = 80
OP_DRAW_SPRITE  = 82
OP_RANDOM_SEED  = 83
