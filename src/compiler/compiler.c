/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#include "../vm/bytecode.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <stdbool.h>
static bool syntax_native_alias(const char* name, size_t length);
#include "source_diagnostics.h"

typedef struct {
    char name[64];
    uint8_t id;
} EntitySymbol;

static VariableEntry compiler_variables[MAX_VARIABLES];
static uint16_t compiler_variable_count = 0;
static uint16_t compiler_array_cells = 0;
static bool compiler_code_overflow = false;
static bool compiler_text_overflow = false;
#define MAX_SCRIPT_FUNCTIONS 128
#define MAX_SCRIPT_CALLS 1024
typedef struct { char name[32]; uint16_t ip; bool defined; } ScriptFunction;
typedef struct { uint16_t ip; uint8_t function; SourceLocation location; } ScriptCall;
static ScriptFunction script_functions[MAX_SCRIPT_FUNCTIONS];
static ScriptCall script_calls[MAX_SCRIPT_CALLS];
static int script_function_count, script_call_count;

typedef struct { char name[32]; } NativeAlias;
static NativeAlias native_aliases[MAX_NATIVE_SYMBOLS];
static uint8_t native_alias_count;
static int native_alias_id(const char* name, size_t length) {
    for (uint8_t i = 0; i < native_alias_count; ++i)
        if (strlen(native_aliases[i].name) == length && !strncmp(native_aliases[i].name, name, length)) return i;
    return -1;
}
static bool syntax_native_alias(const char* name, size_t length) {
    return native_alias_id(name, length) >= 0;
}
static bool reserved_native_alias(const char* name, size_t length) {
    static const char* const words[] = {"if", "while", "else", "return", "break", "continue",
        "random", "key_down", "key_pressed", "resource_loaded", "import", "native_function",
        "int", "long", "float", "double", "string", "FUNCTION", "WORLD", "ENTITY",
        "sin", "cos", "atan2", "min", "max", "clamp", "floor", "ceil", "abs", "lerp",
        "len", "find", "tonum", "tostr", "sub", "slice", "split", "format", "draw_string"};
    if (syntax_builtin_name(name, length)) return true;
    for (size_t i = 0; i < sizeof(words) / sizeof(words[0]); ++i)
        if (strlen(words[i]) == length && !strncmp(name, words[i], length)) return true;
    return false;
}

static int script_function_id(const char* name) {
    int i; size_t n=strlen(name);
    if (!n || n>=sizeof(script_functions[0].name) ||
        !(isalpha((unsigned char)name[0]) || name[0]=='_')) return -1;
    for (i=1;name[i];i++) if (!(isalnum((unsigned char)name[i]) || name[i]=='_')) return -1;
    for (i=0;i<script_function_count;i++) if (!strcmp(script_functions[i].name,name)) return i;
    if (script_function_count>=MAX_SCRIPT_FUNCTIONS) return -1;
    strcpy(script_functions[script_function_count].name,name);
    return script_function_count++;
}

static int find_variable(const char* name) {
    for (uint16_t i = 0; i < compiler_variable_count; i++) {
        if (strcmp(compiler_variables[i].name, name) == 0) return (int)i;
    }
    return -1;
}

static int add_variable(uint8_t scope, uint8_t type, const char* name, const char* initializer) {
    int existing = find_variable(name);
    if (existing >= 0) return existing;
    if (compiler_variable_count >= MAX_VARIABLES) return -1;

    VariableEntry* var = &compiler_variables[compiler_variable_count];
    memset(var, 0, sizeof(*var));
    var->id = compiler_variable_count;
    var->scope = scope;
    var->type = type;
    strncpy(var->name, name, sizeof(var->name) - 1);

    if (type == VAR_INT) var->value.integer = initializer ? atoi(initializer) : 0;
    if (type == VAR_LONG) var->value.long_integer = initializer ? atol(initializer) : 0;
    if (type == VAR_FLOAT) var->value.floating = initializer ? (float)atof(initializer) : 0.0f;
    if (type == VAR_DOUBLE) var->value.double_value = initializer ? atof(initializer) : 0.0;
    if (type == VAR_STRING && initializer) {
        strncpy(var->value.string, initializer, sizeof(var->value.string) - 1);
    }
    return (int)compiler_variable_count++;
}

static EntitySymbol ent_table[MAX_TYPES];
static uint8_t ent_count = 0;
static SourceLocation destroy_ref_locations[MAX_TYPES];

static AssetEntry sound_table[MAX_SOUNDS];
static uint8_t sound_count = 0;
static AssetEntry music_table[MAX_SOUNDS];
static uint8_t music_count = 0;
static AssetEntry video_table[MAX_SOUNDS];
static uint8_t video_count = 0;

static uint16_t add_text(PCodeHeader* header, const char* text) {
    uint16_t i;
    for (i=0; i<header->text_count; i++)
        if (strcmp(header->texts[i].text, text)==0) return i;
    if (header->text_count >= MAX_TEXT_ENTRIES) { compiler_text_overflow=true; return 0; }
    uint16_t id = header->text_count++;
    TextEntry* entry = &header->texts[id];
    entry->id = id;
    strncpy(entry->text, text, MAX_TEXT_LENGTH - 1);
    entry->text[MAX_TEXT_LENGTH - 1] = '\0';
    return id;
}

static bool is_declared_sound(uint8_t id) {
    for (uint8_t i = 0; i < sound_count; i++) {
        if (sound_table[i].id == id && sound_table[i].type == ASSET_SOUND) return true;
    }
    return compiler_failure();
}

static bool is_declared_music(uint8_t id) {
    for (uint8_t i = 0; i < music_count; i++) {
        if (music_table[i].id == id && music_table[i].type == ASSET_MUSIC) return true;
    }
    return compiler_failure();
}

static bool is_declared_video(uint8_t id) {
    for (uint8_t i = 0; i < video_count; i++) {
        if (video_table[i].id == id && video_table[i].type == ASSET_VIDEO) return true;
    }
    return compiler_failure();
}

static uint8_t get_or_add_entity(const char* name) {
    for (uint8_t i = 0; i < ent_count; i++) {
        if (strcmp(ent_table[i].name, name) == 0) return ent_table[i].id;
    }
    if (ent_count < MAX_TYPES) {
        strncpy(ent_table[ent_count].name, name, 63);
        ent_table[ent_count].name[63] = '\0';
        ent_table[ent_count].id = ent_count;
        return ent_table[ent_count++].id;
    }
    return 0;
}

static int parse_prop(const char* name) {
    if (strcmp(name, "x") == 0) return 0;
    if (strcmp(name, "y") == 0) return 1;
    if (strcmp(name, "graph") == 0) return 2;
    if (strcmp(name, "flip") == 0) return 3;
    if (strcmp(name, "v0") == 0) return 4;
    if (strcmp(name, "v1") == 0) return 5;
    return -1;
}

static uint8_t parse_asset_type(const char* kind) {
    if (!strcmp(kind, "sprite")) return ASSET_SPRITE;
    if (!strcmp(kind, "sound")) return ASSET_SOUND;
    if (!strcmp(kind, "music")) return ASSET_MUSIC;
    if (!strcmp(kind, "video")) return ASSET_VIDEO;
    if (!strcmp(kind, "font")) return ASSET_FONT;
    if (!strcmp(kind, "tile")) return ASSET_TILE;
    if (!strcmp(kind, "tiled")) return ASSET_TILED;
    return 0;
}

static int parse_key(const char* name) {
    char key[32];
    size_t i = 0;
    while (*name && isspace((unsigned char)*name)) name++;
    while (*name && i + 1 < sizeof(key) && !isspace((unsigned char)*name)) key[i++] = *name++;
    key[i] = '\0';

    /* Numeric button ID (0..47 covers P1..P4 with stride 12). */
    if (key[0] != '\0' && isdigit((unsigned char)key[0])) {
        char* end = NULL;
        long val = strtol(key, &end, 10);
        if (end && *end == '\0' && val >= 0 && val < 48) return (int)val;
    }

    /* Optional _P2 / _P3 / _P4 suffix for multi-player ports. */
    int player = 0;
    if (i > 3 && key[i - 3] == '_' && key[i - 2] == 'P' &&
        key[i - 1] >= '2' && key[i - 1] <= '4') {
        player = key[i - 1] - '1';
        key[i - 3] = '\0';
    }
    int base = -1;
    if (strcmp(key, "LEFT") == 0 || strcmp(key, "BUTTON_LEFT") == 0) base = 0;
    else if (strcmp(key, "RIGHT") == 0 || strcmp(key, "BUTTON_RIGHT") == 0) base = 1;
    else if (strcmp(key, "UP") == 0 || strcmp(key, "BUTTON_UP") == 0) base = 2;
    else if (strcmp(key, "DOWN") == 0 || strcmp(key, "BUTTON_DOWN") == 0) base = 3;
    else if (strcmp(key, "FIRE") == 0 || strcmp(key, "SPACE") == 0 || strcmp(key, "BUTTON_A") == 0) base = 4;
    else if (strcmp(key, "ESC") == 0 || strcmp(key, "BUTTON_B") == 0) base = 5;
    else if (strcmp(key, "ENTER") == 0 || strcmp(key, "BUTTON_START") == 0) base = 6;
    else if (strcmp(key, "SELECT") == 0 || strcmp(key, "BUTTON_SELECT") == 0) base = 7;
    else if (strcmp(key, "X") == 0 || strcmp(key, "BUTTON_X") == 0) base = 8;
    else if (strcmp(key, "Y") == 0 || strcmp(key, "BUTTON_Y") == 0) base = 9;
    else if (strcmp(key, "L") == 0 || strcmp(key, "BUTTON_L") == 0) base = 10;
    else if (strcmp(key, "R") == 0 || strcmp(key, "BUTTON_R") == 0) base = 11;
    if (base < 0) return 0;
    return base + player * 12;
}

static void emit(uint32_t* code, uint16_t* len, uint32_t inst) {
    if (*len < MAX_CODE_SIZE) {
        code[(*len)++] = inst;
    } else {
        compiler_code_overflow = true;
    }
}

static void trim(char* s) {
    char* p = s;
    while (isspace((unsigned char)*p)) p++;
    memmove(s, p, strlen(p) + 1);
    size_t l = strlen(s);
    while (l > 0 && (isspace((unsigned char)s[l - 1]) || s[l - 1] == ';')) {
        s[--l] = '\0';
    }
}

/* spawn(..., x + 4, y - 14) should be as valid as x+4 / y-14. */
static void compact_spaces(char* s) {
    char* out = s;
    for (const char* p = s; *p; ++p) {
        if (!isspace((unsigned char)*p)) *out++ = *p;
    }
    *out = '\0';
}

/* Integer expression compiler. Values and registers are signed 16-bit. */
typedef struct {
    const char* p;
    uint32_t* code;
    uint16_t* len;
    bool error;
} IntExpr;

static void expr_space(IntExpr* e) { while (isspace((unsigned char)*e->p)) e->p++; }
static void expr_parse(IntExpr* e, int reg, int min_prec);

/* Integer math builtins shared by every target. Angles are degrees and
   trigonometric results are scaled by 1000 (see src/vm/vm.c). */
static int math_function_id(const char* name, size_t length) {
    static const struct { const char* name; uint8_t id; uint8_t arity; } functions[] = {
        {"sin", MATH_SIN, 1}, {"cos", MATH_COS, 1}, {"atan2", MATH_ATAN2, 2},
        {"min", MATH_MIN, 2}, {"max", MATH_MAX, 2}, {"clamp", MATH_CLAMP, 3},
        {"floor", MATH_FLOOR, 1}, {"ceil", MATH_CEIL, 1}, {"abs", MATH_ABS, 1},
        {"lerp", MATH_LERP, 3}
    };
    for (size_t i = 0; i < sizeof(functions) / sizeof(functions[0]); ++i)
        if (strlen(functions[i].name) == length && !strncmp(functions[i].name, name, length))
            return functions[i].id;
    return -1;
}
static int math_function_arity(int id) {
    switch (id) {
        case MATH_SIN: case MATH_COS: case MATH_FLOOR: case MATH_CEIL: case MATH_ABS: return 1;
        case MATH_MIN: case MATH_MAX: case MATH_ATAN2: return 2;
        default: return 3;
    }
}

static int expr_operator(const char* p, int* length, uint8_t* op) {
    struct Operator { const char* text; int prec; uint8_t opcode; };
    static const struct Operator ops[] = {
        {"==",4,OP_CMP_EQ},{"!=",4,OP_CMP_NE},{"<=",5,OP_CMP_LE},{">=",5,OP_CMP_GE},
        {"<<",6,OP_SHL},{">>",6,OP_SHR},
        {"|",1,OP_BIT_OR},{"^",2,OP_BIT_XOR},{"&",3,OP_BIT_AND},
        {"<",5,OP_CMP_LT},{">",5,OP_CMP_GT},{"+",7,OP_ADD},{"-",7,OP_SUB},
        {"*",8,OP_MUL},{"/",8,OP_DIV},{"%",8,OP_MOD}
    };
    size_t i;
    if ((p[0]=='&' && p[1]=='&') || (p[0]=='|' && p[1]=='|')) return 0;
    for (i=0;i<sizeof(ops)/sizeof(ops[0]);i++) {
        size_t n=strlen(ops[i].text);
        if (strncmp(p,ops[i].text,n)==0) { *length=(int)n; *op=ops[i].opcode; return ops[i].prec; }
    }
    return 0;
}
static void expr_primary(IntExpr* e, int reg) {
    char name[32]; size_t n=0; int id, prop;
    expr_space(e);
    if (reg >= NUM_REGS) { e->error=true; return; }
    if (*e->p=='-' || *e->p=='~' || *e->p=='!') {
        char unary=*e->p++;
        if (reg+1 >= NUM_REGS) { e->error=true; return; }
        expr_primary(e,reg);
        emit(e->code,e->len,ENCODE_AI(OP_LOADI,reg+1,unary=='~' ? -1 : 0));
        emit(e->code,e->len,ENCODE_ABC(unary=='-' ? OP_SUB : unary=='~' ? OP_BIT_XOR : OP_CMP_EQ,
                                         reg,unary=='-' ? reg+1 : reg,unary=='-' ? reg : reg+1));
        return;
    }
    if (*e->p=='(') {
        e->p++; expr_parse(e,reg,1); expr_space(e);
        if (*e->p!=')') { e->error=true; return; }
        e->p++; return;
    }
    if (isdigit((unsigned char)*e->p)) {
        char* end; long value=strtol(e->p,&end,0);
        if (end==e->p || value<0 || value>65535) { e->error=true; return; }
        emit(e->code,e->len,ENCODE_AI(OP_LOADI,reg,(uint16_t)value)); e->p=end; return;
    }
    if (!(isalpha((unsigned char)*e->p) || *e->p=='_')) { e->error=true; return; }
    while (isalnum((unsigned char)*e->p) || *e->p=='_') {
        if (n+1>=sizeof(name)) { e->error=true; return; }
        name[n++]=*e->p++;
    }
    name[n]='\0'; id=find_variable(name); expr_space(e);
    if (*e->p == '(') {
        int math = math_function_id(name, n);
        if (math >= 0) {
            int arity = math_function_arity(math);
            int argument;
            if (reg + arity >= NUM_REGS) { e->error = true; return; }
            e->p++;
            for (argument = 0; argument < arity; argument++) {
                if (argument) {
                    expr_space(e);
                    if (*e->p != ',') { e->error = true; return; }
                    e->p++;
                }
                expr_parse(e, reg + 1 + argument, 1);
                if (e->error) return;
            }
            expr_space(e);
            if (*e->p != ')') { e->error = true; return; }
            e->p++;
            emit(e->code, e->len, ENCODE_ABC(OP_MATH, reg, (uint8_t)math, reg + 1));
            return;
        }
        int alias = native_alias_id(name, n);
        if (alias < 0 || reg + 2 >= NUM_REGS) { e->error = true; return; }
        e->p++;
        expr_parse(e, reg + 1, 1); expr_space(e);
        if (e->error || *e->p != ',') { e->error = true; return; }
        e->p++;
        expr_parse(e, reg + 2, 1); expr_space(e);
        if (e->error || *e->p != ')') { e->error = true; return; }
        e->p++;
        emit(e->code, e->len, ENCODE_ABC(OP_NATIVE_SYMBOL, reg, alias, reg + 1));
        return;
    }
    if (*e->p=='[') {
        if (id<0 || compiler_variables[id].type!=VAR_INT_ARRAY) { e->error=true; return; }
        e->p++; expr_parse(e,reg,1); expr_space(e);
        if (*e->p!=']') { e->error=true; return; }
        e->p++; emit(e->code,e->len,ENCODE_ABC(OP_ARRAY_LOAD,reg,id,reg)); return;
    }
    if (id>=0 && (compiler_variables[id].type==VAR_INT || compiler_variables[id].type==VAR_LONG ||
                  compiler_variables[id].type==VAR_FLOAT || compiler_variables[id].type==VAR_DOUBLE))
        emit(e->code,e->len,ENCODE_ABC(OP_LOAD_VAR,reg,id,0));
    else if (id<0 && (prop=parse_prop(name))>=0)
        emit(e->code,e->len,ENCODE_ABC(OP_GET_PROP,reg,prop,0));
    else e->error=true;
}
static void expr_parse(IntExpr* e, int reg, int min_prec) {
    expr_primary(e,reg);
    while (!e->error) {
        int len=0, prec; uint8_t op=0;
        expr_space(e); prec=expr_operator(e->p,&len,&op);
        if (prec<min_prec) return;
        if (reg+1>=NUM_REGS) { e->error=true; return; }
        e->p+=len; expr_parse(e,reg+1,prec+1);
        if (!e->error) emit(e->code,e->len,ENCODE_ABC(op,reg,reg,reg+1));
    }
}
static bool compile_int_expr(const char* text, int reg, uint32_t* code, uint16_t* len) {
    IntExpr e={text,code,len,false};
    expr_parse(&e,reg,1); expr_space(&e);
    if (e.error || *e.p) {
        compiler_error("invalid integer expression: %s\n",text);
        return compiler_failure();
    }
    return true;
}

/* Compile-time integer evaluator for static WORLD HUD positions.  The
   preprocessor expands responsive macros into arithmetic expressions, so
   atoi() would silently place every HUD item at (0, 0). */
typedef struct {
    const char* p;
    bool error;
} ConstExpr;

static long long const_expr_parse(ConstExpr* e, int min_prec);
static void const_expr_space(ConstExpr* e) { while (isspace((unsigned char)*e->p)) e->p++; }

static long long const_expr_primary(ConstExpr* e) {
    long long value;
    const_expr_space(e);
    if (*e->p == '+' || *e->p == '-' || *e->p == '~' || *e->p == '!') {
        char unary = *e->p++;
        value = const_expr_primary(e);
        if (e->error) return 0;
        if (unary == '-') return -value;
        if (unary == '!') return !value;
        if (unary == '~') return ~value;
        return value;
    }
    if (*e->p == '(') {
        e->p++;
        value = const_expr_parse(e, 1);
        const_expr_space(e);
        if (*e->p != ')') { e->error = true; return 0; }
        e->p++;
        return value;
    }
    if (isdigit((unsigned char)*e->p)) {
        char* end;
        value = (long long)strtol(e->p, &end, 0);
        if (end == e->p) { e->error = true; return 0; }
        e->p = end;
        return value;
    }
    e->error = true;
    return 0;
}

static long long const_expr_parse(ConstExpr* e, int min_prec) {
    long long lhs = const_expr_primary(e);
    while (!e->error) {
        int len = 0, prec;
        uint8_t op = 0;
        const_expr_space(e);
        prec = expr_operator(e->p, &len, &op);
        if (prec < min_prec) break;
        e->p += len;
        long long rhs = const_expr_parse(e, prec + 1);
        if (e->error) break;
        switch (op) {
            case OP_ADD: lhs += rhs; break;
            case OP_SUB: lhs -= rhs; break;
            case OP_MUL: lhs *= rhs; break;
            case OP_DIV:
                if (!rhs) { e->error = true; return 0; }
                lhs /= rhs;
                break;
            case OP_MOD:
                if (!rhs) { e->error = true; return 0; }
                lhs %= rhs;
                break;
            case OP_SHL:
            case OP_SHR:
                if (rhs < 0 || rhs > 31) { e->error = true; return 0; }
                lhs = op == OP_SHL ? (lhs << rhs) : (lhs >> rhs);
                break;
            case OP_BIT_AND: lhs &= rhs; break;
            case OP_BIT_OR: lhs |= rhs; break;
            case OP_BIT_XOR: lhs ^= rhs; break;
            case OP_CMP_EQ: lhs = lhs == rhs; break;
            case OP_CMP_NE: lhs = lhs != rhs; break;
            case OP_CMP_LT: lhs = lhs < rhs; break;
            case OP_CMP_GT: lhs = lhs > rhs; break;
            case OP_CMP_LE: lhs = lhs <= rhs; break;
            case OP_CMP_GE: lhs = lhs >= rhs; break;
            default: e->error = true; return 0;
        }
    }
    return lhs;
}

static bool eval_const_int(const char* text, int16_t* out) {
    ConstExpr e = {text, false};
    long long value = const_expr_parse(&e, 1);
    const_expr_space(&e);
    if (e.error || *e.p) return false;
    *out = (int16_t)value;
    return true;
}

static char* array_closing_bracket(char* open) {
    int nesting=0;
    char* p;
    if (!open) return NULL;
    for (p=open; *p; p++) {
        if (*p=='[') nesting++;
        else if (*p==']' && --nesting==0) return p;
    }
    return NULL;
}

/* Split a call argument list at the next top-level comma.  Parentheses and
   brackets are respected so spawn(Player, (VIEW_W - 16) / 2, clamp(y, 0, 9))
   keeps its nested commas.  Returns the first part and stores the rest. */
static char* split_argument(char* args, char** rest) {
    int nesting = 0;
    char* p;
    *rest = NULL;
    for (p = args; *p; p++) {
        if (*p == '(' || *p == '[') nesting++;
        else if (*p == ')' || *p == ']') nesting--;
        else if (*p == ',' && nesting == 0) {
            *p = '\0';
            *rest = p + 1;
            return args;
        }
    }
    return args;
}

/* Return 0 when this is not a play call, -1 for an invalid call, or its opcode. */
static int compile_play_handle(const char* call, int variable, uint32_t* code, uint16_t* len) {
    bool sound;
    const char* args;
    char* end;
    long id;
    if (strncmp(call, "play_sound(", 11) == 0) sound = true;
    else if (strncmp(call, "play_music(", 11) == 0) sound = false;
    else return 0;
    args = call + 11;
    id = strtol(args, &end, 10);
    while (isspace((unsigned char)*end)) end++;
    if (variable < 0 || (compiler_variables[variable].type != VAR_INT &&
                         compiler_variables[variable].type != VAR_LONG)) {
        compiler_error("audio playback destination must be a declared int or long variable\n");
        return -1;
    }
    if (end == args || *end != ')' || end[1] != '\0' || id < 0 || id > 255 ||
        (sound ? (id != 1 && id != 2 && !is_declared_sound((uint8_t)id))
               : !is_declared_music((uint8_t)id))) {
        compiler_error("invalid or undeclared %s asset in %s\n", sound ? "sound" : "music", call);
        return -1;
    }
    emit(code, len, ENCODE_ABC(sound ? OP_PLAY_SOUND_HANDLE : OP_PLAY_MUSIC_HANDLE, variable, id, 0));
    return 1;
}

#define EXTENDED_MAX_ARGS 6
#define EXTENDED_ARG_SIZE 192

/* Split name(a, b, c); into top-level arguments. Quoted text and nested
   parentheses/brackets are preserved, so numeric expressions may nest. */
static int split_top_arguments(const char* line, char args[][EXTENDED_ARG_SIZE], int maximum) {
    const char* open = strchr(line, '(');
    const char* p;
    const char* start;
    int count = 0, nesting = 0;
    char quote = 0;
    if (!open) return -1;
    p = start = open + 1;
    for (;;) {
        char ch = *p;
        if (!ch) return -1;
        if (quote) {
            if (ch == '\\' && p[1]) p++;
            else if (ch == quote) quote = 0;
        } else if (ch == '"' || ch == '\'') {
            quote = ch;
        } else if (ch == '(' || ch == '[') {
            nesting++;
        } else if (ch == ')' || ch == ']') {
            if (ch == ')' && nesting == 0) {
                size_t length;
                const char* tail;
                if (count >= maximum) return -1;
                length = (size_t)(p - start);
                if (!length || length >= EXTENDED_ARG_SIZE) return -1;
                memcpy(args[count], start, length); args[count][length] = '\0';
                trim(args[count]);
                tail = p + 1;
                while (isspace((unsigned char)*tail)) tail++;
                if (*tail && !(*tail == ';' && !*syntax_space(tail + 1))) return -1;
                return count + 1;
            }
            if (--nesting < 0) return -1;
        } else if (ch == ',' && nesting == 0) {
            size_t length = (size_t)(p - start);
            if (count >= maximum || !length || length >= EXTENDED_ARG_SIZE) return -1;
            memcpy(args[count], start, length); args[count][length] = '\0';
            trim(args[count]);
            count++;
            start = p + 1;
        }
        p++;
    }
}

/* A source string is encoded as text-id | 0x80 or as a string variable id. */
static int string_source_token(PCodeHeader* header, const char* argument, uint8_t* token) {
    char value[EXTENDED_ARG_SIZE];
    strncpy(value, argument, sizeof(value) - 1); value[sizeof(value) - 1] = '\0';
    trim(value);
    if (value[0] == '"') {
        char* close = strrchr(value + 1, '"');
        char text[MAX_TEXT_LENGTH] = {0};
        size_t length;
        uint16_t text_id;
        if (!close || close[1]) return 0;
        length = (size_t)(close - value - 1);
        if (length >= sizeof(text)) length = sizeof(text) - 1;
        memcpy(text, value + 1, length);
        text_id = add_text(header, text);
        if (text_id >= 0x80) return 0;
        *token = (uint8_t)(0x80 | text_id);
        return 1;
    }
    {
        int variable = find_variable(value);
        if (variable < 0 || variable >= 0x80 ||
            compiler_variables[variable].type != VAR_STRING) return 0;
        *token = (uint8_t)variable;
        return 1;
    }
}

static int string_destination(const char* argument) {
    char name[32];
    int variable;
    strncpy(name, argument, sizeof(name) - 1); name[sizeof(name) - 1] = '\0';
    trim(name);
    variable = find_variable(name);
    if (variable < 0 || variable >= 0x80 ||
        compiler_variables[variable].type != VAR_STRING) return -1;
    return variable;
}

static int integer_destination(const char* argument) {
    char name[32];
    int variable;
    strncpy(name, argument, sizeof(name) - 1); name[sizeof(name) - 1] = '\0';
    trim(name);
    variable = find_variable(name);
    if (variable < 0 || (compiler_variables[variable].type != VAR_INT &&
                         compiler_variables[variable].type != VAR_LONG)) return -1;
    return variable;
}

static bool extended_port(uint8_t port) {
    return port == PCODE_PORT_WINDOWS || port == PCODE_PORT_LINUX || port == PCODE_PORT_MACOS;
}

/* Desktop plus the 16/32-bit native AOT ports whose runtime allocates writable
   string buffers. Small 8-bit and Nano targets keep the literal fallback. */
static bool string_port(uint8_t port) {
    return port <= PCODE_PORT_NEOGEO || port >= PCODE_PORT_MSDOS;
}

/* Desktop plus the native AOT renderers with a writable scripted map layer. */
static bool overlay_map_port(uint8_t port) {
    return port == PCODE_PORT_GB || port == PCODE_PORT_GBC ||
           port == PCODE_PORT_SMS || port == PCODE_PORT_GG ||
           port == PCODE_PORT_NES || port == PCODE_PORT_NGPC ||
           port == PCODE_PORT_MSX || port == PCODE_PORT_SG1000 ||
           port == PCODE_PORT_COLECO || port == PCODE_PORT_C64 ||
           port == PCODE_PORT_WSWAN || port == PCODE_PORT_ZX;
}

static bool map_port(uint8_t port) {
    return extended_port(port) || port == PCODE_PORT_GBA || port == PCODE_PORT_GENESIS ||
           port == PCODE_PORT_PS1 || port == PCODE_PORT_DREAMCAST ||
           port == PCODE_PORT_SATURN || port == PCODE_PORT_N64 ||
           port >= PCODE_PORT_MSDOS ||
           overlay_map_port(port);
}

/* Read-only Tiled solid queries are implemented by the shared native runtime on
   every AOT target (including SNES, which links maco_core.c and plat_solid). */
static bool solid_query_port(uint8_t port) {
    return port <= PCODE_PORT_NGPC || port >= PCODE_PORT_MSDOS;
}

static bool compile_string_statement(const char* line, PCodeHeader* header,
                                     uint32_t* code, uint16_t* len) {
    char args[EXTENDED_MAX_ARGS][EXTENDED_ARG_SIZE];
    int count = split_top_arguments(line, args, EXTENDED_MAX_ARGS);
    uint8_t source, second;
    int destination;
    if (strncmp(line, "len(", 4) == 0) {
        if (count != 2 || !string_source_token(header, args[0], &source) ||
            (destination = integer_destination(args[1])) < 0) {
            return compiler_error("len(source_string, int_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_STRING_LEN, (uint8_t)destination, source, 0));
        return true;
    }
    if (strncmp(line, "find(", 5) == 0) {
        if (count != 3 || !string_source_token(header, args[0], &source) ||
            !string_source_token(header, args[1], &second) ||
            (destination = integer_destination(args[2])) < 0) {
            return compiler_error("find(source_string, needle, int_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_STRING_FIND, (uint8_t)destination, source, second));
        return true;
    }
    if (strncmp(line, "tonum(", 6) == 0) {
        if (count != 2 || !string_source_token(header, args[0], &source) ||
            (destination = integer_destination(args[1])) < 0) {
            return compiler_error("tonum(source_string, int_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_STRING_TONUM, (uint8_t)destination, source, 0));
        return true;
    }
    if (strncmp(line, "tostr(", 6) == 0) {
        if (count != 2 || (destination = string_destination(args[1])) < 0 ||
            !compile_int_expr(args[0], 1, code, len)) {
            return compiler_error("tostr(integer_expression, string_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_STRING_TOSTR, (uint8_t)destination, 0, 1));
        return true;
    }
    if (strncmp(line, "sub(", 4) == 0 || strncmp(line, "slice(", 6) == 0) {
        if (count != 4 || !string_source_token(header, args[0], &source) ||
            (destination = string_destination(args[3])) < 0 ||
            !compile_int_expr(args[1], 1, code, len) ||
            !compile_int_expr(args[2], 2, code, len)) {
            return compiler_error("sub(source_string, start, count, string_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_STRING_SUB, (uint8_t)destination, source, 1));
        return true;
    }
    if (strncmp(line, "split(", 6) == 0) {
        if (count != 4 || !string_source_token(header, args[0], &source) ||
            !string_source_token(header, args[1], &second) ||
            (destination = string_destination(args[3])) < 0 ||
            !compile_int_expr(args[2], 1, code, len)) {
            return compiler_error("split(source_string, separator, index, string_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_STRING_SPLIT, (uint8_t)destination, source, second));
        return true;
    }
    if (strncmp(line, "format(", 7) == 0) {
        uint8_t two = 0;
        if ((count != 3 && count != 4) || !string_source_token(header, args[0], &source) ||
            (destination = string_destination(args[count - 1])) < 0 ||
            !compile_int_expr(args[1], 1, code, len)) {
            return compiler_error("format(template, value[, value2], string_variable)\n");
        }
        if (count == 4) {
            two = 0x80;
            if (!compile_int_expr(args[2], 2, code, len)) return false;
        }
        emit(code, len, ENCODE_ABC(OP_STRING_FORMAT, (uint8_t)(destination | two), source, 1));
        return true;
    }
    return compiler_error("unknown string function: %s\n", line);
}

static bool compile_hw_statement(const char* line, uint32_t* code, uint16_t* len) {
    char args[8][EXTENDED_ARG_SIZE];
    int count = split_top_arguments(line, args, 8);
    if (strncmp(line, "set_video_mode(", 15) == 0) {
        if (count != 1 || !compile_int_expr(args[0], 1, code, len))
            return compiler_error("set_video_mode(mode)\n");
        emit(code, len, ENCODE_ABC(OP_SET_VIDEO_MODE, 1, 0, 0));
        return true;
    }
    if (strncmp(line, "set_layer_scroll(", 17) == 0) {
        if (count != 3 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len) ||
            !compile_int_expr(args[2], 3, code, len))
            return compiler_error("set_layer_scroll(layer, scroll_x, scroll_y)\n");
        emit(code, len, ENCODE_ABC(OP_SET_LAYER_SCROLL, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "set_layer_affine(", 17) == 0) {
        if (count != 6)
            return compiler_error("set_layer_affine(layer, scale_x, scale_y, angle, pivot_x, pivot_y)\n");
        for (int i = 0; i < 6; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_SET_LAYER_AFFINE, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "set_hdma_effect(", 16) == 0) {
        if (count != 3 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len) ||
            !compile_int_expr(args[2], 3, code, len))
            return compiler_error("set_hdma_effect(effect_type, param1, param2)\n");
        emit(code, len, ENCODE_ABC(OP_SET_HDMA_EFFECT, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "draw_sprite_ex(", 15) == 0) {
        if (count != 8)
            return compiler_error("draw_sprite_ex(sprite_id, x, y, flip, scale_x, scale_y, angle, alpha)\n");
        for (int i = 0; i < 8; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_DRAW_SPRITE_EX, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "set_blend(", 10) == 0) {
        if (count != 2 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len))
            return compiler_error("set_blend(mode, alpha)\n");
        emit(code, len, ENCODE_ABC(OP_SET_BLEND, 1, 2, 0));
        return true;
    }
    if (strncmp(line, "set_mosaic(", 11) == 0) {
        if (count != 1 || !compile_int_expr(args[0], 1, code, len))
            return compiler_error("set_mosaic(level)\n");
        emit(code, len, ENCODE_ABC(OP_SET_MOSAIC, 1, 0, 0));
        return true;
    }
    if (strncmp(line, "set_window(", 11) == 0) {
        if (count != 4)
            return compiler_error("set_window(x1, y1, x2, y2)\n");
        for (int i = 0; i < 4; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_SET_WINDOW, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "set_reverb(", 11) == 0) {
        if (count != 1 || !compile_int_expr(args[0], 1, code, len))
            return compiler_error("set_reverb(depth)\n");
        emit(code, len, ENCODE_ABC(OP_SET_REVERB, 1, 0, 0));
        return true;
    }
    if (strncmp(line, "set_audio_pan(", 14) == 0) {
        if (count != 2 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len))
            return compiler_error("set_audio_pan(handle, pan)\n");
        emit(code, len, ENCODE_ABC(OP_SET_AUDIO_PAN, 1, 2, 0));
        return true;
    }
    if (strncmp(line, "platform_physics(", 17) == 0) {
        if (count != 1 || !compile_int_expr(args[0], 1, code, len))
            return compiler_error("platform_physics(mode)\n");
        emit(code, len, ENCODE_ABC(OP_PLATFORM_PHYSICS, 1, 0, 0));
        return true;
    }
    if (strncmp(line, "set_mode7_options(", 18) == 0) {
        if (count != 3 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len) ||
            !compile_int_expr(args[2], 3, code, len))
            return compiler_error("set_mode7_options(oob_mode, fog_strength, fog_rows)\n");
        emit(code, len, ENCODE_ABC(OP_MODE7_OPTIONS, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "mode7_horizon(", 14) == 0) {
        int dst = (count == 1) ? integer_destination(args[0]) : -1;
        if (dst < 0)
            return compiler_error("mode7_horizon(int_variable)\n");
        emit(code, len, ENCODE_ABC(OP_MODE7_HORIZON, (uint8_t)dst, 0, 0));
        return true;
    }
    if (strncmp(line, "frame_delta(", 12) == 0) {
        int dst = (count == 1) ? integer_destination(args[0]) : -1;
        if (dst < 0)
            return compiler_error("frame_delta(int_variable)\n");
        emit(code, len, ENCODE_ABC(OP_FRAME_DELTA, (uint8_t)dst, 0, 0));
        return true;
    }
    if (strncmp(line, "mode7_subpx(", 12) == 0) {
        if (count != 2 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len))
            return compiler_error("mode7_subpx(fx_q4, fy_q4)\n");
        emit(code, len, ENCODE_ABC(OP_MODE7_SUBPX, 1, 2, 0));
        return true;
    }
    if (strncmp(line, "mode7_project(", 14) == 0) {
        int d_sx, d_sy, d_depth, d_vis;
        if (count != 6 ||
            !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len) ||
            (d_sx = integer_destination(args[2])) < 0 ||
            (d_sy = integer_destination(args[3])) < 0 ||
            (d_depth = integer_destination(args[4])) < 0 ||
            (d_vis = integer_destination(args[5])) < 0)
            return compiler_error("mode7_project(wx, wy, sx_var, sy_var, depth_var, vis_var)\n");
        emit(code, len, ENCODE_ABC(OP_MODE7_PROJECT, 1, 2, 0));
        emit(code, len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)d_sx, 3, 0));
        emit(code, len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)d_sy, 4, 0));
        emit(code, len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)d_depth, 5, 0));
        emit(code, len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)d_vis, 6, 0));
        return true;
    }
    if (strncmp(line, "mode7_unproject(", 16) == 0) {
        int d_wx, d_wy;
        if (count != 4 ||
            !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len) ||
            (d_wx = integer_destination(args[2])) < 0 ||
            (d_wy = integer_destination(args[3])) < 0)
            return compiler_error("mode7_unproject(sx, sy, wx_var, wy_var)\n");
        emit(code, len, ENCODE_ABC(OP_MODE7_UNPROJECT, 1, 2, 0));
        emit(code, len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)d_wx, 3, 0));
        emit(code, len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)d_wy, 4, 0));
        return true;
    }
    return compiler_error("unknown hardware capability function: %s\n", line);
}

static bool compile_map_statement(const char* line, uint8_t port, uint32_t* code, uint16_t* len) {
    char args[EXTENDED_MAX_ARGS][EXTENDED_ARG_SIZE];
    int count = split_top_arguments(line, args, EXTENDED_MAX_ARGS);
    int destination;
    if (overlay_map_port(port) &&
        (strncmp(line, "map_create(", 11) == 0 ||
         strncmp(line, "map_generate(", 13) == 0 ||
         strncmp(line, "map_fill(", 9) == 0)) {
        return compiler_error("this console can edit a preloaded Tiled map with map_set/events, but not generate a full map\n");
    }
    if (strncmp(line, "map_create(", 11) == 0) {
        if (count != 3 || !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len) ||
            !compile_int_expr(args[2], 3, code, len)) {
            return compiler_error("map_create(width, height, fill_tile)\n");
        }
        emit(code, len, ENCODE_ABC(OP_MAP_CREATE, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "map_generate(", 13) == 0) {
        if (count != 5) return compiler_error("map_generate(width, height, seed, floor_tile, wall_tile)\n");
        for (int i = 0; i < 5; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_MAP_GENERATE, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "map_fill(", 9) == 0) {
        if (count != 1 || !compile_int_expr(args[0], 1, code, len))
            return compiler_error("map_fill(tile)\n");
        emit(code, len, ENCODE_ABC(OP_MAP_FILL, 1, 0, 0));
        return true;
    }
    if (strncmp(line, "map_set_solid(", 14) == 0) {
        if (count != 3) return compiler_error("map_set_solid(tile_x, tile_y, solid)\n");
        for (int i = 0; i < 3; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_MAP_SET_SOLID, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "map_set(", 8) == 0) {
        if (count != 3) return compiler_error("map_set(tile_x, tile_y, tile)\n");
        for (int i = 0; i < 3; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_MAP_SET, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "map_get(", 8) == 0) {
        if (count != 3 || (destination = integer_destination(args[2])) < 0 ||
            !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len)) {
            return compiler_error("map_get(tile_x, tile_y, int_variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_MAP_GET, (uint8_t)destination, 1, 2));
        return true;
    }
    if (strncmp(line, "map_width(", 10) == 0 || strncmp(line, "map_height(", 11) == 0) {
        uint8_t kind = line[4] == 'w' ? 0 : 1;
        if (count != 1 || (destination = integer_destination(args[0])) < 0)
            return compiler_error("map_width(variable) / map_height(variable)\n");
        emit(code, len, ENCODE_ABC(OP_MAP_INFO, (uint8_t)destination, kind, 0));
        return true;
    }
    if (strncmp(line, "map_event_set(", 14) == 0) {
        if (count != 3) return compiler_error("map_event_set(tile_x, tile_y, event_id)\n");
        for (int i = 0; i < 3; i++)
            if (!compile_int_expr(args[i], 1 + i, code, len)) return false;
        emit(code, len, ENCODE_ABC(OP_MAP_EVENT_SET, 1, 2, 3));
        return true;
    }
    if (strncmp(line, "map_event_get(", 14) == 0 || strncmp(line, "map_event_at(", 13) == 0) {
        uint8_t op = line[10] == 'g' ? OP_MAP_EVENT_GET : OP_MAP_EVENT_AT;
        if (count != 3 || (destination = integer_destination(args[2])) < 0 ||
            !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len)) {
            return compiler_error("map_event_get(tile_x, tile_y, variable) / map_event_at(px, py, variable)\n");
        }
        emit(code, len, ENCODE_ABC(op, (uint8_t)destination, 1, 2));
        return true;
    }
    if (strncmp(line, "map_solid_at(", 13) == 0) {
        if (count != 3 || (destination = integer_destination(args[2])) < 0 ||
            !compile_int_expr(args[0], 1, code, len) ||
            !compile_int_expr(args[1], 2, code, len)) {
            return compiler_error("map_solid_at(pixel_x, pixel_y, variable)\n");
        }
        emit(code, len, ENCODE_ABC(OP_MAP_SOLID_AT, (uint8_t)destination, 1, 2));
        return true;
    }
    if (strcmp(line, "map_enable()") == 0) {
        emit(code, len, ENCODE_ABC(OP_MAP_ENABLE, 0, 0, 0));
        return true;
    }
    if (strcmp(line, "map_disable()") == 0) {
        emit(code, len, ENCODE_ABC(OP_MAP_DISABLE, 0, 0, 0));
        return true;
    }
    if (strcmp(line, "map_clear_events()") == 0) {
        emit(code, len, ENCODE_ABC(OP_MAP_CLEAR_EVENTS, 0, 0, 0));
        return true;
    }
    return compiler_error("unknown tilemap function: %s\n", line);
}

bool compile_preprocessed(FILE* in, const char* out_pcode, uint8_t port) {
    memset(compiler_variables, 0, sizeof(compiler_variables));
    compiler_variable_count = 0;
    compiler_array_cells = 0;
    compiler_code_overflow = false;
    compiler_text_overflow = false;
    memset(script_functions, 0, sizeof(script_functions));
    script_function_count = script_call_count = 0;
    native_alias_count = 0;
    memset(native_aliases, 0, sizeof(native_aliases));
    ent_count = 0;
    sound_count = 0;
    music_count = 0;

    PCodeHeader header;
    memset(&header, 0, sizeof(header));
    header.magic = PCODE_MAGIC;
    header.port = port;
    header.entry_ip = 0xFFFF;
    for (int i = 0; i < MAX_TYPES; i++) {
        header.blueprints[i].on_create_ip = 0xFFFF;
        header.blueprints[i].on_update_ip = 0xFFFF;
    }

    uint32_t code[MAX_CODE_SIZE];
    uint16_t code_len = 0;

    int current_ent = -1;
    uint8_t native_library_count = 0;
    bool in_function = false;
    uint16_t destroy_type_refs = 0;
    int jmp_patch_stack[32];
    int loop_start_stack[32]; /* -1 for if/else, otherwise the while condition */
    int jmp_sp = 0;

    source_reset();
    char line[SOURCE_PATH_CAP * 2 + SOURCE_LINE_CAP];
    while (fgets(line, sizeof(line), in)) {
        if (source_marker(line)) continue;
        source_location.line++;
        source_error_reported = false;
        if (!syntax_line(line)) return compiler_failure();
        trim(line);
        if (line[0] == '\0' || line[0] == '{' || strcmp(line, "END") == 0) continue;

        if (strncmp(line, "import", 6) == 0 && isspace((unsigned char)line[6])) {
            char* start = strchr(line + 6, '"');
            char* end = start ? strrchr(start + 1, '"') : NULL;
            size_t length = end ? (size_t)(end - start - 1) : 0;
            if (port > PCODE_PORT_MACOS || ent_count || script_function_count || in_function || header.entry_ip != 0xFFFF ||
                !length || length >= MAX_RESOURCE_PATH || native_library_count >= MAX_NATIVE_LIBRARIES ||
                header.asset_count >= MAX_ASSETS || memchr(start + 1, '\\', length)) {
                compiler_error("invalid import: desktop only, before entities/WORLD, up to 16 nonempty paths (use /)\n");
                return compiler_failure();
            }
            AssetEntry* asset = &header.assets[header.asset_count++];
            asset->id = native_library_count++;
            asset->type = ASSET_NATIVE_LIBRARY;
            memcpy(asset->path, start + 1, length);
            asset->path[length] = '\0';
            continue;
        }

        if (strncmp(line, "native_function", 15) == 0 && isspace((unsigned char)line[15])) {
            const char* name = syntax_space(line + 15);
            const char* name_end = syntax_identifier(name);
            const char* p = name_end ? syntax_space(name_end) : name;
            char* end;
            long library;
            const char* symbol;
            size_t name_length = name_end ? (size_t)(name_end - name) : 0, symbol_length;
            if (!name_end || *p++ != '(' || port > PCODE_PORT_MACOS || ent_count || script_function_count ||
                in_function || header.entry_ip != 0xFFFF || native_alias_count >= MAX_NATIVE_SYMBOLS ||
                header.asset_count >= MAX_ASSETS || native_alias_id(name, name_length) >= 0 ||
                reserved_native_alias(name, name_length)) {
                compiler_error("invalid or duplicate native_function alias\n"); return compiler_failure();
            }
            library = strtol(p, &end, 10);
            if (end == p || library < 0 || library >= native_library_count) {
                compiler_error("native_function requires an existing import index\n"); return compiler_failure();
            }
            p = syntax_space(end);
            if (*p++ != ',') { compiler_error("native_function expects index and quoted symbol\n"); return compiler_failure(); }
            p = syntax_space(p);
            if (*p++ != '"') { compiler_error("native_function expects a quoted symbol\n"); return compiler_failure(); }
            symbol = p;
            p = syntax_identifier(p);
            if (!p || *p != '"') { compiler_error("native symbol must be a C identifier\n"); return compiler_failure(); }
            symbol_length = (size_t)(p - symbol);
            p = syntax_space(p + 1);
            if (*p != ')' || *syntax_space(p + 1) || symbol_length > MAX_RESOURCE_PATH - 5) {
                compiler_error("invalid native_function declaration\n"); return compiler_failure();
            }
            AssetEntry* asset = &header.assets[header.asset_count++];
            asset->id = native_alias_count;
            asset->type = ASSET_NATIVE_SYMBOL;
            snprintf(asset->path, sizeof(asset->path), "%ld:%.*s", library, (int)symbol_length, symbol);
            memcpy(native_aliases[native_alias_count].name, name, name_length);
            native_aliases[native_alias_count].name[name_length] = '\0';
            native_alias_count++;
            continue;
        }

        const char* alias_end = syntax_identifier(line);
        if (alias_end && *syntax_space(alias_end) == '(' &&
            native_alias_id(line, (size_t)(alias_end - line)) >= 0) {
            if (!compile_int_expr(line, 1, code, &code_len)) return compiler_failure();
            continue;
        }

        if (strncmp(line, "int ", 4) == 0 && strchr(line + 4, '[') &&
            (!strchr(line + 4, '=') || strchr(line + 4, '[') < strchr(line + 4, '='))) {
            char name[32], *open=strchr(line+4,'['), *end;
            long length; size_t n=(size_t)(open-(line+4)); int id;
            uint16_t max_cells = (port >= PCODE_PORT_GB && port < PCODE_PORT_MSDOS) ? 64 : MACONDO_ARRAY_CELLS;
            if (n==0 || n>=sizeof(name) || current_ent>=0 || header.entry_ip!=0xFFFF || (port > PCODE_PORT_NGPC && port < PCODE_PORT_MSDOS)) {
                compiler_error("this console does not support script arrays\n"); return compiler_failure();
            }
            memcpy(name,line+4,n); name[n]='\0'; trim(name);
            if (!(isalpha((unsigned char)name[0]) || name[0]=='_')) return compiler_failure();
            for (n=1;name[n];n++) if (!(isalnum((unsigned char)name[n]) || name[n]=='_')) return compiler_failure();
            length=strtol(open+1,&end,10);
            if (end==open+1 || *end!=']' || end[1]!='\0' || length<=0 || length>max_cells ||
                compiler_array_cells+length>max_cells || find_variable(name)>=0) {
                compiler_error("invalid array declaration or array budget exceeded: %s\n",line); return compiler_failure();
            }
            id=add_variable(VAR_GLOBAL,VAR_INT_ARRAY,name,NULL);
            if (id<0) { compiler_error("too many variables\n"); return compiler_failure(); }
            compiler_variables[id].value.integer=(int32_t)(((uint32_t)length<<16)|compiler_array_cells);
            compiler_array_cells+=(uint16_t)length;
            continue;
        }

        if (strncmp(line, "int ", 4) == 0 || strncmp(line, "long ", 5) == 0 ||
            strncmp(line, "float ", 6) == 0 || strncmp(line, "double ", 7) == 0 ||
            strncmp(line, "string ", 7) == 0) {

            if (in_function) {
                compiler_error("script functions have no local declarations; use globals\n"); return compiler_failure();
            }
            uint8_t scope = (current_ent >= 0) ? VAR_LOCAL : VAR_GLOBAL;
            char type_name[16] = {0}; char name[32] = {0}; char initializer[128] = {0};
            char* first = strchr(line, ' ');
            if (!first) continue;

            size_t type_len = (size_t)(first - line);
            if (type_len >= sizeof(type_name)) type_len = sizeof(type_name) - 1;
            memcpy(type_name, line, type_len); type_name[type_len] = '\0';
            char* value_part = first + 1;
            char* eq = strchr(value_part, '=');
            if (eq) {
                size_t name_len = (size_t)(eq - value_part);
                while (name_len > 0 && isspace((unsigned char)value_part[name_len - 1])) name_len--;
                if (name_len >= sizeof(name)) name_len = sizeof(name) - 1;
                memcpy(name, value_part, name_len); name[name_len] = '\0';
                char* init = eq + 1;
                while (*init && isspace((unsigned char)*init)) init++;
                char* quote1 = strchr(init, '"');
                if (quote1) {
                    char* quote2 = strchr(quote1 + 1, '"');
                    if (quote2) {
                        size_t len = (size_t)(quote2 - quote1 - 1);
                        if (len >= sizeof(initializer)) len = sizeof(initializer) - 1;
                        memcpy(initializer, quote1 + 1, len); initializer[len] = '\0';
                    }
                } else {
                    strncpy(initializer, init, sizeof(initializer) - 1);
                }
            } else {
                char* semi = strchr(value_part, ';');
                if (semi) *semi = '\0';
                strncpy(name, value_part, sizeof(name) - 1);
            }

            uint8_t type = strcmp(type_name, "int") == 0 ? VAR_INT :
                           strcmp(type_name, "long") == 0 ? VAR_LONG :
                           strcmp(type_name, "float") == 0 ? VAR_FLOAT :
                           strcmp(type_name, "double") == 0 ? VAR_DOUBLE : VAR_STRING;
            trim(initializer);
            bool audio_initializer = strncmp(initializer, "play_sound(", 11) == 0 ||
                                     strncmp(initializer, "play_music(", 11) == 0;
            if ((type == VAR_INT || type == VAR_LONG) && initializer[0] && !audio_initializer) {
                char* end;
                strtol(initializer, &end, 10);
                if (end == initializer || *end) {
                    compiler_error("declaration initializer must be an integer literal: %s\n", initializer);
                    return compiler_failure();
                }
            }
            int variable = add_variable(scope, type, name, audio_initializer ? NULL :
                                        (initializer[0] ? initializer : NULL));
            if (variable < 0) {
                compiler_error("too many variables (maximum %d)\n", MAX_VARIABLES); return compiler_failure();
            }
            if (audio_initializer) {
                if ((current_ent < 0 && header.entry_ip == 0xFFFF) ||
                    (current_ent >= 0 && header.blueprints[current_ent].on_create_ip == 0xFFFF &&
                     header.blueprints[current_ent].on_update_ip == 0xFFFF)) {
                    compiler_error("audio playback initializer requires an event or WORLD\n");
                    return compiler_failure();
                }
                if (compile_play_handle(initializer, variable, code, &code_len) < 0) return compiler_failure();
            }
            continue;
        }

        if (line[0] == '}') {
            if (compiler_code_overflow) { compiler_error("P-code limit exceeded\n"); return compiler_failure(); }
            char* after = line + 1;
            while (isspace((unsigned char)*after)) after++;
            if (strncmp(after, "else", 4) == 0 && (after[4] == '{' || isspace((unsigned char)after[4]))) {
                char* body = after + 4;
                while (isspace((unsigned char)*body)) body++;
                if (strcmp(body, "{") != 0) {
                    compiler_error("expected '} else {' on one line\n");
                    return compiler_failure();
                }
                if (jmp_sp == 0 || loop_start_stack[jmp_sp - 1] >= 0 || DEC_OP(code[jmp_patch_stack[jmp_sp - 1]]) != OP_JMP_FALSE) {
                    compiler_error("else without matching if\n");
                    return compiler_failure();
                }
                int patch_idx = jmp_patch_stack[jmp_sp - 1];
                int end_idx = code_len;
                emit(code, &code_len, ENCODE_AI(OP_JMP, 0, 0));
                code[patch_idx] = ENCODE_AI(OP_JMP_FALSE, DEC_A(code[patch_idx]), code_len);
                jmp_patch_stack[jmp_sp - 1] = end_idx;
            } else if (jmp_sp > 0) {
                int patch_idx = jmp_patch_stack[--jmp_sp];
                if (loop_start_stack[jmp_sp] >= 0)
                    emit(code, &code_len, ENCODE_AI(OP_JMP, 0, loop_start_stack[jmp_sp]));
                uint8_t op = DEC_OP(code[patch_idx]);
                uint8_t a  = DEC_A(code[patch_idx]);
                code[patch_idx] = ENCODE_AI(op, a, code_len);
            } else {
                emit(code, &code_len, ENCODE_ABC(OP_RET, 0, 0, 0));
                in_function = false;
            }
            continue;
        }

        if (strncmp(line, "GLOBAL ", 7) == 0 || strncmp(line, "LOCAL ", 6) == 0) {
            continue;
        } else if (strncmp(line, "FUNCTION ", 9) == 0) {
            char* brace=strchr(line+9,'{');
            if (brace) {
                char name[32]; size_t n=(size_t)(brace-(line+9)); int id;
                if (brace[1] || !n || n>=sizeof(name) || in_function || jmp_sp || current_ent>=0 || header.entry_ip!=0xFFFF) {
                    compiler_error("invalid FUNCTION definition (use a top-level, parameterless function before entities/WORLD)\n"); return compiler_failure();
                }
                memcpy(name,line+9,n); name[n]='\0'; trim(name);
                n=strlen(name);
                if (n>=2 && name[n-2]=='(' && name[n-1]==')') name[n-2]='\0';
                trim(name); id=script_function_id(name);
                if (id<0 || script_functions[id].defined) {
                    compiler_error("invalid or duplicate FUNCTION: %s\n",name); return compiler_failure();
                }
                script_functions[id].ip=code_len; script_functions[id].defined=true; in_function=true;
            }
            continue;
        } else if (strncmp(line, "native_call(", 12) == 0) {
            char *end; long library, operation; char name[32]; size_t n = 0;
            const char* p = line + 12;
            library = strtol(p, &end, 10); p = end;
            while (isspace((unsigned char)*p)) p++;
            if (end == line + 12 || *p++ != ',' || library < 0 || library >= native_library_count) {
                compiler_error("native_call requires an imported library index\n"); return compiler_failure();
            }
            const char* op_start = p;
            operation = strtol(p, &end, 10); p = end;
            while (isspace((unsigned char)*p)) p++;
            if (end == op_start || *p++ != ',' || operation < 0 || operation > 255) {
                compiler_error("native_call operation must be an integer from 0 to 255\n"); return compiler_failure();
            }
            IntExpr first = {p, code, &code_len, false};
            expr_parse(&first, 1, 1); expr_space(&first);
            if (first.error || *first.p != ',') { compiler_error("invalid first native_call argument\n"); return compiler_failure(); }
            IntExpr second = {first.p + 1, code, &code_len, false};
            expr_parse(&second, 2, 1); expr_space(&second);
            if (second.error || *second.p != ',') { compiler_error("invalid second native_call argument\n"); return compiler_failure(); }
            p = second.p + 1;
            while (isspace((unsigned char)*p)) p++;
            while (isalnum((unsigned char)*p) || *p == '_') {
                if (n + 1 >= sizeof(name)) { compiler_error("invalid native_call destination\n"); return compiler_failure(); }
                name[n++] = *p++;
            }
            name[n] = '\0';
            while (isspace((unsigned char)*p)) p++;
            int variable = find_variable(name);
            if (*p != ')' || p[1] || variable < 0 ||
                (compiler_variables[variable].type != VAR_INT && compiler_variables[variable].type != VAR_LONG)) {
                compiler_error("native_call destination must be a declared int or long variable\n"); return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(OP_NATIVE_CALL, library, operation, 1));
            emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, variable, 1, 0));
        } else if (strncmp(line, "call(", 5) == 0) {
            char name[32], *end=strchr(line+5,')'); size_t n; int id;
            if (!end || end[1]) {
                compiler_error("invalid call or unsupported port\n"); return compiler_failure();
            }
            n=(size_t)(end-(line+5)); if (!n || n>=sizeof(name) || script_call_count>=MAX_SCRIPT_CALLS) return compiler_failure();
            memcpy(name,line+5,n); name[n]='\0'; trim(name); id=script_function_id(name);
            if (id<0) { compiler_error("invalid function name\n"); return compiler_failure(); }
            script_calls[script_call_count].ip=code_len;
            script_calls[script_call_count].location=source_location;
            script_calls[script_call_count++].function=(uint8_t)id;
            emit(code,&code_len,ENCODE_AI(OP_CALL,0,0));
        } else if (strcmp(line, "return") == 0) {
            emit(code,&code_len,ENCODE_ABC(OP_RET,0,0,0));
        } else if (strcmp(line, "break") == 0 || strcmp(line, "continue") == 0) {
            compiler_error("%s is not supported\n",line); return compiler_failure();
        } else if (strncmp(line, "INCREMENT_GLOBAL ", 18) == 0) {
            char name[32] = {0}; char amount[32] = {0};
            sscanf(line + 18, "%31s %31s", name, amount);
            if (strcmp(name, "score") == 0) {
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, atoi(amount)));
                emit(code, &code_len, ENCODE_ABC(OP_INCREMENT_SCORE, 1, 0, 0));
            }
        } else if (strncmp(line, "DRAW_GLOBAL ", 13) == 0) {
            char name[32] = {0}, prefix[64] = {0}; int x = 0, y = 0;
            char* quote = strchr(line, '"');
            if (quote) {
                char* end = strchr(quote + 1, '"');
                if (end) {
                    size_t n = (size_t)(end - quote - 1);
                    if (n >= sizeof(prefix)) n = sizeof(prefix) - 1;
                    memcpy(prefix, quote + 1, n);
                    prefix[n] = '\0';
                    char* comma = strchr(end + 1, ',');
                    if (comma) {
                        x = atoi(comma + 1);
                        char* comma2 = strchr(comma + 1, ',');
                        if (comma2) y = atoi(comma2 + 1);
                    }
                }
            } else {
                sscanf(line + 13, "%31s %63s %d %d", name, prefix, &x, &y);
            }
            if (strncmp(line + 13, "score", 5) == 0) {
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, x));
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, y));
                emit(code, &code_len, ENCODE_ABC(OP_DRAW_SCORE_TEXT, 0, 1, 2));
            }
        } else if (strncmp(line, "ASSET ", 6) == 0) {
            char type_name[32] = {0};
            int asset_id = 0;
            char path[MAX_RESOURCE_PATH] = {0};
            char* quote = strchr(line, '"');
            if (sscanf(line + 6, "%31s %d", type_name, &asset_id) == 2 && quote) {
                char* end = strrchr(quote + 1, '"');
                if (end) {
                    size_t path_len = (size_t)(end - quote - 1);
                    if (path_len >= sizeof(path)) path_len = sizeof(path) - 1;
                    memcpy(path, quote + 1, path_len);
                    path[path_len] = '\0';

                    if (header.asset_count < MAX_ASSETS) {
                        AssetEntry* asset = &header.assets[header.asset_count++];
                        asset->id = (uint8_t)asset_id;
                        if (strcmp(type_name, "sprite") == 0) {
                            asset->type = ASSET_SPRITE;
                        } else if (strcmp(type_name, "sound") == 0) {
                            asset->type = ASSET_SOUND;
                        } else if (strcmp(type_name, "tile") == 0) {
                            asset->type = ASSET_TILE;
                        } else if (strcmp(type_name, "tiled") == 0) {
                            asset->type = ASSET_TILED;
                        } else if (strcmp(type_name, "music") == 0) {
                            asset->type = ASSET_MUSIC;
                        } else if (strcmp(type_name, "video") == 0) {
                            asset->type = ASSET_VIDEO;
                        } else if (strcmp(type_name, "font") == 0) {
                            asset->type = ASSET_FONT;
                        } else {
                            asset->type = 0;
                        }
                        {
                            size_t path_len = strlen(path);
                            if (path_len >= MAX_RESOURCE_PATH) path_len = MAX_RESOURCE_PATH - 1;
                            memcpy(asset->path, path, path_len);
                            asset->path[path_len] = '\0';
                        }

                        if (asset->type == ASSET_SOUND && sound_count < MAX_SOUNDS) {
                            sound_table[sound_count++] = *asset;
                        }
                        if (asset->type == ASSET_MUSIC && music_count < MAX_SOUNDS) {
                            music_table[music_count++] = *asset;
                        }
                        if (asset->type == ASSET_VIDEO && video_count < MAX_SOUNDS) {
                            video_table[video_count++] = *asset;
                        }
                    }
                }
            }
        } else if (strncmp(line, "ENTITY ", 7) == 0) {
            if (in_function) { compiler_error("unclosed FUNCTION\n"); return compiler_failure(); }
            char name[64] = {0};
            sscanf(line + 7, "%63s", name);
            char* brace = strchr(name, '{');
            if (brace) *brace = '\0';
            current_ent = get_or_add_entity(name);
            header.blueprints[current_ent].defined = 1;
        } else if (strncmp(line, "ON_CREATE", 9) == 0 && current_ent >= 0) {
            header.blueprints[current_ent].on_create_ip = code_len;
        } else if (strncmp(line, "ON_UPDATE", 9) == 0 && current_ent >= 0) {
            EntityBlueprint* blueprint = &header.blueprints[current_ent];
            if (blueprint->on_create_ip != 0xFFFF && blueprint->on_update_ip == 0xFFFF) {
                emit(code, &code_len, ENCODE_ABC(OP_RET, 0, 0, 0));
            }
            blueprint->on_update_ip = code_len;
        } else if (strncmp(line, "WORLD", 5) == 0) {
            if (in_function) { compiler_error("unclosed FUNCTION\n"); return compiler_failure(); }
            current_ent = -1;
            header.entry_ip = code_len;
        } else if (strncmp(line, "seed_random(", 12) == 0) {
            char* args=line+12; char* close=strrchr(args,')');
            if (!close || close[1]) { compiler_error("invalid seed_random\n"); return compiler_failure(); }
            *close='\0';
            if (!compile_int_expr(args,1,code,&code_len)) return compiler_failure();
            emit(code,&code_len,ENCODE_ABC(OP_RANDOM_SEED,1,0,0));
        } else if (strncmp(line, "draw_sprite(", 12) == 0 ||
                   strncmp(line, "draw_sprite_world(", 18) == 0) {
            bool world_sprite = strncmp(line, "draw_sprite_world(", 18) == 0;
            const char* open = strchr(line, '(');
            char* p=(char*)open+1; char* start=p; char args[3][160]; int part=0, nesting=0;
            if (port > PCODE_PORT_NGPC && port != PCODE_PORT_VECTREX && port < PCODE_PORT_MSDOS) {
                compiler_error(world_sprite ? "this console does not support draw_sprite_world\n"
                                            : "this console does not support draw_sprite\n");
                return compiler_failure();
            }
            for (;;) {
                char ch=*p;
                if (!ch) { compiler_error(world_sprite ? "invalid draw_sprite_world\n" : "invalid draw_sprite\n"); return compiler_failure(); }
                if ((ch==',' && nesting==0) || (ch==')' && nesting==0)) {
                    size_t n=(size_t)(p-start);
                    if (part>=3 || n==0 || n>=sizeof(args[0])) return compiler_failure();
                    memcpy(args[part],start,n); args[part++][n]='\0';
                    if (ch==')') { if (p[1] || part!=3) return compiler_failure(); break; }
                    start=p+1;
                } else if (ch=='(' || ch=='[') nesting++;
                else if (ch==')' || ch==']') { if (--nesting<0) return compiler_failure(); }
                p++;
            }
            if (!compile_int_expr(args[0],1,code,&code_len) || !compile_int_expr(args[1],2,code,&code_len) ||
                !compile_int_expr(args[2],3,code,&code_len)) return compiler_failure();
            emit(code,&code_len,ENCODE_ABC(world_sprite ? OP_DRAW_SPRITE_WORLD : OP_DRAW_SPRITE,1,2,3));
        } else if (strncmp(line, "draw_var(", 9) == 0) {
            char name[32] = {0}, x_expr[128] = {0}, y_expr[128] = {0};
            char* first = strchr(line, '(');
            char* comma1 = first ? strchr(first + 1, ',') : NULL;
            char* comma2 = comma1 ? strchr(comma1 + 1, ',') : NULL;
            char* close = comma2 ? strrchr(comma2 + 1, ')') : NULL;
            if (first && comma1 && comma2 && close) {
                size_t name_len = (size_t)(comma1 - first - 1);
                size_t x_len = (size_t)(comma2 - comma1 - 1);
                size_t y_len = (size_t)(close - comma2 - 1);
                if (name_len >= sizeof(name)) name_len = sizeof(name) - 1;
                if (x_len >= sizeof(x_expr)) x_len = sizeof(x_expr) - 1;
                if (y_len >= sizeof(y_expr)) y_len = sizeof(y_expr) - 1;
                memcpy(name, first + 1, name_len); name[name_len] = '\0'; trim(name);
                memcpy(x_expr, comma1 + 1, x_len); x_expr[x_len] = '\0';
                memcpy(y_expr, comma2 + 1, y_len); y_expr[y_len] = '\0';
                int var_id = find_variable(name);
                if (var_id >= 0) {
                    if (compiler_variables[var_id].type == VAR_INT_ARRAY) {
                        compiler_error("draw_var does not accept arrays\n"); return compiler_failure();
                    }
                    if (current_ent < 0 && !in_function && header.hud_count < MAX_HUD_ENTRIES) {
                        int16_t hud_x, hud_y;
                        if (!eval_const_int(x_expr, &hud_x) || !eval_const_int(y_expr, &hud_y)) {
                            compiler_error("draw_var coordinates must be constant integer expressions\n");
                            return compiler_failure();
                        }
                        HudEntry* hud = &header.hud[header.hud_count++];
                        hud->kind = HUD_DRAW_VAR;
                        hud->id = (uint8_t)var_id;
                        hud->x = hud_x;
                        hud->y = hud_y;
                    } else {
                        if (!compile_int_expr(x_expr, 1, code, &code_len) ||
                            !compile_int_expr(y_expr, 2, code, &code_len)) return compiler_failure();
                        emit(code, &code_len, ENCODE_ABC(OP_DRAW_VAR, (uint8_t)var_id, 1, 2));
                    }
                } else {
                    compiler_error("variable '%s' is not declared\n", name);
                    return compiler_failure();
                }
            }
        } else if (strncmp(line, "set_var(", 8) == 0) {
            char name[32] = {0}; char value[128] = {0};
            char* first = strchr(line, '(');
            char* comma = first ? strchr(first + 1, ',') : NULL;
            char* close = comma ? strchr(comma + 1, ')') : NULL;
            if (first && comma && close) {
                size_t name_len = (size_t)(comma - first - 1);
                if (name_len >= sizeof(name)) name_len = sizeof(name) - 1;
                memcpy(name, first + 1, name_len); name[name_len] = '\0';
                size_t value_len = (size_t)(close - comma - 1);
                if (value_len >= sizeof(value)) value_len = sizeof(value) - 1;
                memcpy(value, comma + 1, value_len); value[value_len] = '\0';
                trim(value);
                int var_id = find_variable(name);
                if (var_id >= 0) {
                    int source_id = find_variable(value);
                    if (compiler_variables[var_id].type == VAR_INT_ARRAY ||
                        (source_id >= 0 && compiler_variables[source_id].type == VAR_INT_ARRAY)) {
                        compiler_error("set_var does not accept arrays\n"); return compiler_failure();
                    }
                    if (compiler_variables[var_id].type == VAR_STRING && strchr(value, '"')) {
                        char* quote = strchr(value, '"');
                        char* end_quote = strrchr(quote + 1, '"');
                        if (end_quote) {
                            char text[MAX_TEXT_LENGTH] = {0};
                            size_t text_len = (size_t)(end_quote - quote - 1);
                            if (text_len >= sizeof(text)) text_len = sizeof(text) - 1;
                            memcpy(text, quote + 1, text_len);
                            uint16_t text_id = add_text(&header, text);
                            emit(code, &code_len, ENCODE_ABC(OP_SET_STRING, (uint8_t)var_id,
                                                              (uint8_t)text_id, 0));
                        }
                    } else if (source_id >= 0) {
                        emit(code, &code_len, ENCODE_ABC(OP_COPY_VAR, (uint8_t)var_id,
                                                          (uint8_t)source_id, 0));
                    } else if (compiler_variables[var_id].type == VAR_INT ||
                        compiler_variables[var_id].type == VAR_LONG) {
                        emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, atoi(value)));
                    } else if (compiler_variables[var_id].type == VAR_FLOAT) {
                        emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, (int)(atof(value) * 100.0f)));
                    } else if (compiler_variables[var_id].type == VAR_DOUBLE) {
                        emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, (int)(atof(value) * 100.0)));
                    }
                    if (compiler_variables[var_id].type != VAR_STRING && source_id < 0)
                        emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)var_id, 1, 0));
                } else {
                    compiler_error("variable '%s' is not declared\n", name);
                    return compiler_failure();
                }
            }
        } else if (strncmp(line, "draw_string(", 12) == 0) {
            char args[EXTENDED_MAX_ARGS][EXTENDED_ARG_SIZE];
            int count = split_top_arguments(line, args, EXTENDED_MAX_ARGS);
            int variable;
            if (count != 3) {
                compiler_error("draw_string(string_variable, x, y)\n");
                return compiler_failure();
            }
            variable = string_destination(args[0]);
            if (variable < 0) {
                compiler_error("draw_string requires a declared string variable: %s\n", args[0]);
                return compiler_failure();
            }
            if (current_ent < 0 && !in_function && header.hud_count < MAX_HUD_ENTRIES) {
                int16_t hud_x, hud_y;
                if (!eval_const_int(args[1], &hud_x) || !eval_const_int(args[2], &hud_y)) {
                    compiler_error("draw_string coordinates must be constant integer expressions\n");
                    return compiler_failure();
                }
                HudEntry* hud = &header.hud[header.hud_count++];
                hud->kind = HUD_DRAW_STRING;
                hud->id = (uint8_t)variable;
                hud->x = hud_x;
                hud->y = hud_y;
            } else {
                if (!compile_int_expr(args[1], 1, code, &code_len) ||
                    !compile_int_expr(args[2], 2, code, &code_len)) return compiler_failure();
                emit(code, &code_len, ENCODE_ABC(OP_DRAW_STRING, (uint8_t)variable, 1, 2));
            }
        } else if (strncmp(line, "len(", 4) == 0 || strncmp(line, "find(", 5) == 0 ||
                   strncmp(line, "tonum(", 6) == 0 || strncmp(line, "tostr(", 6) == 0 ||
                   strncmp(line, "sub(", 4) == 0 || strncmp(line, "slice(", 6) == 0 ||
                   strncmp(line, "split(", 6) == 0 || strncmp(line, "format(", 7) == 0) {
            if (!string_port(port)) {
                compiler_error("this console does not support script string functions; use #if MACONDO_HAS_STRINGS or a literal fallback\n");
                return compiler_failure();
            }
            if (!compile_string_statement(line, &header, code, &code_len)) return compiler_failure();
        } else if (strncmp(line, "set_video_mode(", 15) == 0 ||
                   strncmp(line, "set_layer_scroll(", 17) == 0 ||
                   strncmp(line, "set_layer_affine(", 17) == 0 ||
                   strncmp(line, "set_hdma_effect(", 16) == 0 ||
                   strncmp(line, "draw_sprite_ex(", 15) == 0 ||
                   strncmp(line, "set_blend(", 10) == 0 ||
                   strncmp(line, "set_mosaic(", 11) == 0 ||
                   strncmp(line, "set_window(", 11) == 0 ||
                   strncmp(line, "set_reverb(", 11) == 0 ||
                   strncmp(line, "set_audio_pan(", 14) == 0 ||
                   strncmp(line, "platform_physics(", 17) == 0 ||
                   strncmp(line, "set_mode7_options(", 18) == 0 ||
                   strncmp(line, "mode7_horizon(", 14) == 0 ||
                   strncmp(line, "mode7_project(", 14) == 0 ||
                   strncmp(line, "mode7_unproject(", 16) == 0 ||
                   strncmp(line, "frame_delta(", 12) == 0 ||
                   strncmp(line, "mode7_subpx(", 12) == 0) {
            if (!compile_hw_statement(line, code, &code_len)) return compiler_failure();
        } else if (strncmp(line, "map_", 4) == 0 && strchr(line, '(')) {
            bool solid_query = strncmp(line, "map_solid_at(", 13) == 0;
            if (!map_port(port) && !(solid_query && solid_query_port(port))) {
                compiler_error("this console does not support scripted tilemaps; guard with #if MACONDO_HAS_SCRIPT_MAPS\n");
                return compiler_failure();
            }
            if (!compile_map_statement(line, port, code, &code_len)) return compiler_failure();
        } else if (strncmp(line, "save_var(", 9) == 0 || strncmp(line, "restore_var(", 12) == 0) {
            bool save = strncmp(line, "save_var(", 9) == 0;
            char name[32] = {0};
            char* open = strchr(line, '(');
            char* close = open ? strchr(open + 1, ')') : NULL;
            if (open && close) {
                size_t len = (size_t)(close - open - 1);
                if (len >= sizeof(name)) len = sizeof(name) - 1;
                memcpy(name, open + 1, len);
                trim(name);
                int variable = find_variable(name);
                if (variable < 0 || compiler_variables[variable].scope != VAR_GLOBAL ||
                    compiler_variables[variable].type == VAR_INT_ARRAY) {
                    compiler_error("%s requires a declared global scalar variable: %s\n",
                           save ? "save_var" : "restore_var", name);
                    return compiler_failure();
                }
                emit(code, &code_len, ENCODE_ABC(save ? OP_SAVE_VAR : OP_RESTORE_VAR,
                                                  (uint8_t)variable, 0, 0));
            }
        } else if (strncmp(line, "load_resource(", 14) == 0 || strncmp(line, "unload_resource(", 16) == 0) {
            bool load = strncmp(line, "load_resource(", 14) == 0;
            const char* args = strchr(line, '(') + 1;
            char kind[24] = {0}, tail = 0;
            int id = -1;
            uint8_t type = 0;
            bool found = false;
            if (sscanf(args, " %23[^,], %d %c", kind, &id, &tail) != 3 || tail != ')') {
                compiler_error("expected %s_resource(type, id)\n", load ? "load" : "unload");
                return compiler_failure();
            }
            trim(kind);
            type = parse_asset_type(kind);
            for (uint16_t i = 0; i < header.asset_count; i++)
                if (header.assets[i].type == type && header.assets[i].id == id) found = true;
            if (!type || id < 0 || id > 255 || !found) {
                compiler_error("resource %s %d is not declared\n", kind, id);
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(load ? OP_LOAD_RESOURCE : OP_UNLOAD_RESOURCE, id, type, 0));
        } else if (strcmp(line, "clear_scene()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_CLEAR_SCENE, 0, 0, 0));
        } else if (strcmp(line, "destroy_all_entities()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_DESTROY_ALL, 0, 0, 0));
        } else if (strncmp(line, "destroy_entities(", 17) == 0) {
            char name[64] = {0};
            if (sscanf(line + 17, "%63[^)]", name) != 1 || !strchr(line + 17, ')')) {
                compiler_error("destroy_entities requires an entity type\n");
                return compiler_failure();
            }
            trim(name);
            if (!*name) return compiler_failure();
            uint8_t target = get_or_add_entity(name);
            if (strcmp(ent_table[target].name, name) != 0) {
                compiler_error("too many entity types for destroy_entities(%s)\n", name);
                return compiler_failure();
            }
            destroy_type_refs |= (uint16_t)(1u << target);
            destroy_ref_locations[target] = source_location;
            emit(code, &code_len, ENCODE_ABC(OP_DESTROY_ENTITIES, target, 0, 0));
        } else if (strcmp(line, "clear_tilemap()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_CLEAR_TILEMAP, 0, 0, 0));
        } else if (strcmp(line, "clear_background()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_CLEAR_BACKGROUND, 0, 0, 0));
        } else if (strcmp(line, "stop_sound_effects()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_STOP_SOUND_EFFECTS, 0, 0, 0));
        } else if (strcmp(line, "stop_music()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_STOP_MUSIC, 0, 0, 0));
        } else if (strncmp(line, "stop_sound(", 11) == 0 ||
                   strncmp(line, "pause_sound(", 12) == 0 ||
                   strncmp(line, "stop_music(", 11) == 0 ||
                   strncmp(line, "pause_music(", 12) == 0) {
            char name[32] = {0};
            const char* open = strchr(line, '(');
            const char* close = strchr(open + 1, ')');
            size_t length = close ? (size_t)(close - open - 1) : 0;
            if (!close || close[1] || !length || length >= sizeof(name)) {
                compiler_error("audio control requires one playback variable\n");
                return compiler_failure();
            }
            memcpy(name, open + 1, length);
            trim(name);
            int variable = find_variable(name);
            if (variable < 0 || (compiler_variables[variable].type != VAR_INT &&
                                 compiler_variables[variable].type != VAR_LONG)) {
                compiler_error("audio control requires a declared int or long variable: %s\n", name);
                return compiler_failure();
            }
            uint8_t op = strncmp(line, "stop_sound(", 11) == 0 ? OP_STOP_SOUND_HANDLE :
                         strncmp(line, "pause_sound(", 12) == 0 ? OP_PAUSE_SOUND_HANDLE :
                         strncmp(line, "stop_music(", 11) == 0 ? OP_STOP_MUSIC_HANDLE : OP_PAUSE_MUSIC_HANDLE;
            emit(code, &code_len, ENCODE_ABC(op, variable, 0, 0));
        } else if (strncmp(line, "benchmark_metrics(", 18) == 0) {
            char names[3][32] = {{0}};
            char tail = 0;
            int variables[3];
            if (sscanf(line + 18, " %31[^,], %31[^,], %31[^)] ) %c",
                       names[0], names[1], names[2], &tail) != 3 || !strchr(line + 18, ')')) {
                compiler_error("expected benchmark_metrics(fps, entities, sprites)\n");
                return compiler_failure();
            }
            for (int i = 0; i < 3; i++) {
                trim(names[i]);
                variables[i] = find_variable(names[i]);
                if (variables[i] < 0 || (compiler_variables[variables[i]].type != VAR_INT &&
                                          compiler_variables[variables[i]].type != VAR_LONG)) {
                    compiler_error("benchmark metric requires a declared int or long: %s\n", names[i]);
                    return compiler_failure();
                }
            }
            if (variables[0] == variables[1] || variables[0] == variables[2] || variables[1] == variables[2]) {
                compiler_error("benchmark metric variables must be distinct\n");
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(OP_BENCHMARK_METRICS, variables[0], variables[1], variables[2]));
        } else if (strncmp(line, "set_mode(", 9) == 0) {
            int width = 0, height = 0;
            if (sscanf(line + 9, "%d , %d", &width, &height) != 2 || !strchr(line + 9, ')')) {
                compiler_error("expected set_mode(width, height); widths and heights must be integers\n");
                return compiler_failure();
            }
            if (width < 1 || width > 4096 || height < 1 || height > 4096) {
                compiler_error("set_mode dimensions must be in 1..4096 pixels\n");
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, width));
            emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, height));
            emit(code, &code_len, ENCODE_ABC(OP_SET_MODE, 1, 2, 0));
        } else if (strncmp(line, "set_render_mode(", 16) == 0) {
            char arg[32] = {0};
            if (sscanf(line + 16, " %31[^)]", arg) != 1 || !strchr(line + 16, ')')) {
                compiler_error("expected set_render_mode(mode)\n");
                return compiler_failure();
            }
            trim(arg);
            int variable = find_variable(arg);
            if (variable >= 0) {
                emit(code, &code_len, ENCODE_ABC(OP_LOAD_VAR, 1, (uint8_t)variable, 0));
            } else {
                int mode = !strcmp(arg, "RENDER_IMMEDIATE") ? 0 : !strcmp(arg, "RENDER_ATLAS") ? 1 :
                           !strcmp(arg, "RENDER_INSTANCED") ? 2 : atoi(arg);
                if (mode < 0 || mode > 2) {
                    compiler_error("render mode must be 0..2 or RENDER_IMMEDIATE/ATLAS/INSTANCED\n");
                    return compiler_failure();
                }
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, mode));
            }
            emit(code, &code_len, ENCODE_ABC(OP_SET_RENDER_MODE, 1, 0, 0));
        } else if (strncmp(line, "sprite_limit(", 13) == 0 || strncmp(line, "culled_sprites(", 15) == 0 ||
                   strncmp(line, "get_render_mode(", 16) == 0 || strncmp(line, "free_entities(", 14) == 0) {
            uint8_t kind = line[0] == 's' ? RENDER_INFO_SPRITE_LIMIT :
                           line[0] == 'c' ? RENDER_INFO_CULLED :
                           line[0] == 'f' ? RENDER_INFO_FREE_ENTITIES : RENDER_INFO_MODE;
            char name[32] = {0};
            const char* open = strchr(line, '(');
            if (sscanf(open + 1, " %31[^)]", name) != 1 || !strchr(open, ')')) {
                compiler_error("render info requires one int variable\n");
                return compiler_failure();
            }
            trim(name);
            int variable = find_variable(name);
            if (variable < 0 || (compiler_variables[variable].type != VAR_INT &&
                                 compiler_variables[variable].type != VAR_LONG)) {
                compiler_error("render info requires a declared int or long: %s\n", name);
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(OP_RENDER_INFO, (uint8_t)variable, kind, 0));
        } else if (strncmp(line, "start_scroll(", 13) == 0) {
            char kind[24] = {0};
            int id = -1, speed_x = 0, speed_y = 0;
            uint8_t type;
            bool found = false;
            if (sscanf(line + 13, " %23[^,], %d , %d , %d", kind, &id, &speed_x, &speed_y) != 4 ||
                !strchr(line + 13, ')')) {
                compiler_error("expected start_scroll(sprite|tiled, id, speed_x, speed_y)\n");
                return compiler_failure();
            }
            trim(kind);
            type = parse_asset_type(kind);
            for (uint16_t i = 0; i < header.asset_count; i++)
                if (header.assets[i].type == type && header.assets[i].id == id) found = true;
            if ((type != ASSET_SPRITE && type != ASSET_TILED) || !found ||
                speed_x < -64 || speed_x > 64 || speed_y < -64 || speed_y > 64) {
                compiler_error("start_scroll needs a declared sprite/tiled asset and speeds in -64..64\n");
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, speed_x));
            emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, speed_y));
            emit(code, &code_len, ENCODE_ABC(OP_START_SCROLL, type, (uint8_t)id, 1));
        } else if (strcmp(line, "stop_scroll()") == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_STOP_SCROLL, 0, 0, 0));
        } else if (strncmp(line, "set_tilemap(", 12) == 0) {
            char* end;
            long id = strtol(line + 12, &end, 10);
            while (isspace((unsigned char)*end)) end++;
            bool found = false;
            for (uint16_t i = 0; i < header.asset_count; i++)
                if (header.assets[i].type == ASSET_TILED && header.assets[i].id == id) found = true;
            if (end == line + 12 || *end != ')' || id < 0 || id > 255 || !found) {
                compiler_error("set_tilemap requires a declared Tiled asset ID\n");
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(OP_SET_TILEMAP, (uint8_t)id, 0, 0));
        } else if (strncmp(line, "set_font(", 9) == 0) {
            emit(code, &code_len, ENCODE_AI(OP_SET_FONT, (uint8_t)atoi(line + 9), 0));
        } else if (strncmp(line, "draw_background(", 16) == 0) {
            /* draw_background(id) keeps the legacy single layer.
               draw_background(id, layer) selects a parallax depth layer. */
            const char* comma = strchr(line + 16, ',');
            if (comma) {
                int id = 0, layer = 0;
                if (sscanf(line + 16, " %d , %d", &id, &layer) != 2 ||
                    id < 0 || id > 255 || layer < 0 || layer >= 4) {
                    compiler_error("draw_background layer must be 0..3\n");
                    return compiler_failure();
                }
                emit(code, &code_len, ENCODE_ABC(OP_DRAW_BACKGROUND_LAYER, (uint8_t)id, (uint8_t)layer, 0));
            } else {
                emit(code, &code_len, ENCODE_AI(OP_DRAW_BACKGROUND, (uint8_t)atoi(line + 16), 0));
            }
        } else if (strncmp(line, "set_fade_color(", 15) == 0) {
            int r = 0, g = 0, b = 0;
            if (sscanf(line + 15, "%d , %d , %d", &r, &g, &b) == 3) {
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, r));
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, g));
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 3, b));
                emit(code, &code_len, ENCODE_ABC(OP_SET_FADE_COLOR, 1, 2, 3));
            }
        } else if (strncmp(line, "fade_in(", 8) == 0) {
            emit(code, &code_len, ENCODE_AI(OP_FADE_IN, 0, atoi(line + 8)));
        } else if (strncmp(line, "fade_out(", 9) == 0) {
            emit(code, &code_len, ENCODE_AI(OP_FADE_OUT, 0, atoi(line + 9)));
        } else if (strncmp(line, "set_text_color(", 15) == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_SET_TEXT_COLOR, (uint8_t)atoi(line + 15), 0, 0));
        } else if (strncmp(line, "set_position(", 13) == 0) {
            char args[128];
            sscanf(line + 13, "%127[^)]", args);
            char xs[64], ys[64];
            if (sscanf(args, "%63[^,],%63s", xs, ys) == 2) {
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, atoi(xs)));
                emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, atoi(ys)));
                emit(code, &code_len, ENCODE_ABC(OP_SET_POSITION, 0, 1, 2));
            }
        } else if (strncmp(line, "draw_text(", 10) == 0) {
            char* quote1 = strchr(line, '"');
            char* quote2 = quote1 ? strchr(quote1 + 1, '"') : NULL;
            char* comma1 = quote2 ? strchr(quote2 + 1, ',') : NULL;
            char* comma2 = comma1 ? strchr(comma1 + 1, ',') : NULL;
            char* close = comma2 ? strrchr(comma2 + 1, ')') : NULL;
            if (quote1 && quote2 && comma1 && comma2 && close) {
                char text[MAX_TEXT_LENGTH] = {0}, x_expr[128] = {0}, y_expr[128] = {0};
                size_t len = (size_t)(quote2 - quote1 - 1);
                size_t x_len = (size_t)(comma2 - comma1 - 1);
                size_t y_len = (size_t)(close - comma2 - 1);
                if (len >= sizeof(text)) len = sizeof(text) - 1;
                if (x_len >= sizeof(x_expr)) x_len = sizeof(x_expr) - 1;
                if (y_len >= sizeof(y_expr)) y_len = sizeof(y_expr) - 1;
                memcpy(text, quote1 + 1, len);
                memcpy(x_expr, comma1 + 1, x_len); x_expr[x_len] = '\0';
                memcpy(y_expr, comma2 + 1, y_len); y_expr[y_len] = '\0';
                uint16_t text_id = add_text(&header, text);
                if (current_ent < 0 && !in_function && header.hud_count < MAX_HUD_ENTRIES) {
                    int16_t hud_x, hud_y;
                    if (!eval_const_int(x_expr, &hud_x) || !eval_const_int(y_expr, &hud_y)) {
                        compiler_error("draw_text coordinates must be constant integer expressions\n");
                        return compiler_failure();
                    }
                    HudEntry* hud = &header.hud[header.hud_count++];
                    hud->kind = HUD_DRAW_TEXT;
                    hud->id = (uint8_t)text_id;
                    hud->x = hud_x;
                    hud->y = hud_y;
                } else {
                    if (!compile_int_expr(x_expr, 1, code, &code_len) ||
                        !compile_int_expr(y_expr, 2, code, &code_len)) return compiler_failure();
                    emit(code, &code_len, ENCODE_ABC(OP_DRAW_TEXT, (uint8_t)text_id, 1, 2));
                }
            }
        } else if (strncmp(line, "draw_text_score(", 16) == 0) {
            continue;
        } else if (strncmp(line, "play_sound(", 11) == 0) {
            int snd_id = atoi(line + 11);
            if (strstr(line + 11, "SFX_LASER") != NULL) snd_id = 1;
            if (strstr(line + 11, "SFX_EXPLOSION") != NULL) snd_id = 2;
            if (snd_id != 1 && snd_id != 2 && !is_declared_sound((uint8_t)snd_id)) {
                compiler_error("play_sound(%d) requires ASSET sound %d \"path\";\n",
                       snd_id, snd_id);
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(OP_PLAY_SOUND, (uint8_t)snd_id, 0, 0));
        } else if (strncmp(line, "play_music(", 11) == 0) {
            int music_id = atoi(line + 11);
            if (!is_declared_music((uint8_t)music_id)) {
                compiler_error("play_music(%d) requires ASSET music %d \"path\";\n",
                       music_id, music_id);
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(OP_PLAY_MUSIC, (uint8_t)music_id, 0, 0));
        } else if (strncmp(line, "play_video(", 11) == 0 ||
                   strncmp(line, "pause_video(", 12) == 0 ||
                   strncmp(line, "stop_video(", 11) == 0) {
            const char* call = line;
            const char* args = strchr(line, '(') + 1;
            int video_id = atoi(args);
            int loop_flag = 0;
            uint8_t video_op = strncmp(call, "play_video(", 11) == 0 ? OP_PLAY_VIDEO :
                              strncmp(call, "pause_video(", 12) == 0 ? OP_PAUSE_VIDEO : OP_STOP_VIDEO;
            if (video_op == OP_PLAY_VIDEO) {
                const char* comma = strchr(args, ',');
                if (comma) loop_flag = atoi(comma + 1) ? 1 : 0;
            }
            if ((video_op != OP_STOP_VIDEO || video_id != 0) &&
                (video_id < 1 || video_id > 63 || !is_declared_video((uint8_t)video_id))) {
                compiler_error("video playback requires ASSET video %d \"path\"; (ID 1..63)\n", video_id);
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_ABC(video_op, (uint8_t)video_id, (uint8_t)loop_flag, 0));
        } else if (strncmp(line, "spawn(", 6) == 0) {
            char ename[64];
            char argx[64], argy[64];
            char args[192];
            char* close;
            char* rest;
            char* third;
            {
                size_t args_len = strlen(line + 6);
                if (args_len >= sizeof(args)) args_len = sizeof(args) - 1;
                memcpy(args, line + 6, args_len);
                args[args_len] = '\0';
            }
            close = strrchr(args, ')');
            if (!close) {
                compiler_error("spawn requires spawn(Entity, x, y)\n");
                return compiler_failure();
            }
            *close = '\0';
            snprintf(ename, sizeof(ename), "%s", split_argument(args, &rest));
            if (!rest) {
                compiler_error("spawn requires spawn(Entity, x, y)\n");
                return compiler_failure();
            }
            snprintf(argx, sizeof(argx), "%s", split_argument(rest, &third));
            if (!third) {
                compiler_error("spawn requires spawn(Entity, x, y)\n");
                return compiler_failure();
            }
            snprintf(argy, sizeof(argy), "%s", third);
            trim(ename); trim(argx); trim(argy);
            compact_spaces(argx); compact_spaces(argy);
            uint8_t tid = get_or_add_entity(ename);
            /* Spawn positions accept the same integer expressions as any
               other statement (globals, arithmetic and entity properties). */
            if (!compile_int_expr(argx, 1, code, &code_len)) return compiler_failure();
            if (!compile_int_expr(argy, 2, code, &code_len)) return compiler_failure();
            emit(code, &code_len, ENCODE_ABC(OP_SPAWN, tid, 1, 2));
        } else if (strncmp(line, "destroy()", 9) == 0) {
            emit(code, &code_len, ENCODE_ABC(OP_DESTROY, 0, 0, 0));
        } else if (strncmp(line, "add_score(", 10) == 0) {
            int pts = atoi(line + 10);
            if (pts < 0 || pts > 32767) {
                compiler_error("add_score must use an integer between 0 and 32767\n");
                return compiler_failure();
            }
            emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, pts));
            emit(code, &code_len, ENCODE_ABC(OP_INCREMENT_SCORE, 1, 0, 0));
        } else if (strncmp(line, "while (", 7) == 0 || strncmp(line, "while(", 6) == 0) {
            char* cond=strchr(line,'(')+1; char* close=strrchr(cond,')');
            uint16_t start=code_len;
            if (!close || jmp_sp>=32) { compiler_error("invalid while or nesting too deep\n"); return compiler_failure(); }
            *close='\0'; trim(close+1);
            if (strcmp(close+1,"{")!=0 || !compile_int_expr(cond,0,code,&code_len)) return compiler_failure();
            jmp_patch_stack[jmp_sp]=code_len;
            loop_start_stack[jmp_sp++]=start;
            emit(code,&code_len,ENCODE_AI(OP_JMP_FALSE,0,0));
        } else if (strncmp(line, "if (", 4) == 0 || strncmp(line, "if(", 3) == 0) {
            bool direct_movement = false;
            char* cond = strchr(line, '(') + 1;
            char* close = strrchr(cond, ')');
            if (close) *close = '\0';
            trim(cond);

            if (strncmp(cond, "key_down(", 9) == 0) {
                char kname[32];
                sscanf(cond + 9, "%31[^)]", kname);
                char* action = close ? close + 1 : NULL;
                if (action) {
                    while (*action && isspace((unsigned char)*action)) action++;
                    if (strncmp(action, "x -=", 4) == 0) {
                        int val = atoi(action + 4);
                        emit(code, &code_len, ENCODE_ABC(OP_MOVE_LEFT, 0, parse_key(kname), (uint8_t)val));
                        direct_movement = true;
                    } else if (strncmp(action, "x +=", 4) == 0) {
                        int val = atoi(action + 4);
                        emit(code, &code_len, ENCODE_ABC(OP_MOVE_RIGHT, 0, parse_key(kname), (uint8_t)val));
                        direct_movement = true;
                    } else {
                        emit(code, &code_len, ENCODE_ABC(OP_KEY_DOWN, 0, parse_key(kname), 0));
                    }
                } else {
                    emit(code, &code_len, ENCODE_ABC(OP_KEY_DOWN, 0, parse_key(kname), 0));
                }
            } else if (strncmp(cond, "key_pressed(", 12) == 0) {
                char kname[32];
                sscanf(cond + 12, "%31[^)]", kname);
                emit(code, &code_len, ENCODE_ABC(OP_KEY_PRESSED, 0, parse_key(kname), 0));
            } else if (strncmp(cond, "resource_loaded(", 16) == 0) {
                char kind[24] = {0};
                int id = -1;
                uint8_t type;
                bool found = false;
                if (sscanf(cond + 16, " %23[^,], %d", kind, &id) != 2) {
                    compiler_error("expected resource_loaded(type, id)\n");
                    return compiler_failure();
                }
                trim(kind);
                type = parse_asset_type(kind);
                for (uint16_t i = 0; i < header.asset_count; i++)
                    if (header.assets[i].type == type && header.assets[i].id == id) found = true;
                if (!type || id < 0 || id > 255 || !found) {
                    compiler_error("resource %s %d is not declared\n", kind, id);
                    return compiler_failure();
                }
                emit(code, &code_len, ENCODE_ABC(OP_RESOURCE_READY, 0, type, id));
            } else if (strncmp(cond, "collision(", 10) == 0) {
                char ename[64];
                sscanf(cond + 10, "%63[^)]", ename);
                uint8_t tid = get_or_add_entity(ename);
                emit(code, &code_len, ENCODE_ABC(OP_COLLISION, 0, tid, 0));
            } else {
                if (!compile_int_expr(cond, 0, code, &code_len)) return compiler_failure();
            }
            if (direct_movement) continue;
            char* action = close ? close + 1 : NULL;
            if (action) {
                while (*action && isspace((unsigned char)*action)) action++;
                if (*action == '{') action++;
                while (*action && isspace((unsigned char)*action)) action++;

                if (strncmp(action, "x -=", 4) == 0) {
                    int val = atoi(action + 4);
                    emit(code, &code_len, ENCODE_ABC(OP_GET_PROP, 1, 0, 0));
                    emit(code, &code_len, ENCODE_ABC(OP_SUBI, 1, 1, (uint8_t)val));
                    emit(code, &code_len, ENCODE_ABC(OP_SET_PROP, 0, 1, 0));
                } else if (strncmp(action, "x +=", 4) == 0) {
                    int val = atoi(action + 4);
                    emit(code, &code_len, ENCODE_ABC(OP_GET_PROP, 1, 0, 0));
                    emit(code, &code_len, ENCODE_ABC(OP_ADDI, 1, 1, (uint8_t)val));
                    emit(code, &code_len, ENCODE_ABC(OP_SET_PROP, 0, 1, 0));
                } else {
                    if (jmp_sp >= 32) { compiler_error("conditional nesting too deep\n"); return compiler_failure(); }
                    jmp_patch_stack[jmp_sp] = code_len;
                    loop_start_stack[jmp_sp++] = -1;
                    emit(code, &code_len, ENCODE_AI(OP_JMP_FALSE, 0, 0));
                }
            }
        } else {
            /* Indexed assignment: array[integer-expression] = integer-expression. */
            char* array_open=strchr(line,'[');
            char* array_close=array_closing_bracket(array_open);
            char* array_equal=array_close ? strchr(array_close+1,'=') : NULL;
            if (array_open && array_close && array_equal) {
                char name[32], index_text[256], tail[32]; size_t n; int id;
                n=(size_t)(array_open-line);
                if (!n || n>=sizeof(name)) return compiler_failure();
                memcpy(name,line,n); name[n]='\0'; trim(name);
                id=find_variable(name);
                n=(size_t)(array_close-array_open-1);
                if (id<0 || compiler_variables[id].type!=VAR_INT_ARRAY || n>=sizeof(index_text)) {
                    compiler_error("invalid array assignment: %s\n",line); return compiler_failure();
                }
                memcpy(index_text,array_open+1,n); index_text[n]='\0';
                n=(size_t)(array_equal-array_close-1);
                if (n>=sizeof(tail)) return compiler_failure();
                memcpy(tail,array_close+1,n); tail[n]='\0'; trim(tail);
                if (*tail || !compile_int_expr(index_text,1,code,&code_len) ||
                    !compile_int_expr(array_equal+1,2,code,&code_len)) return compiler_failure();
                emit(code,&code_len,ENCODE_ABC(OP_ARRAY_STORE,id,1,2));
                continue;
            }
            /* Simple variable assignments: score += 100 or score = score + 100. */
            char var_lhs[32];
            char* plus_equal = strstr(line, "+=");
            char* minus_equal = strstr(line, "-=");
            char* equals = strchr(line, '=');

            if (plus_equal || minus_equal) {
                char* compound = plus_equal ? plus_equal : minus_equal;
                size_t lhs_len = (size_t)(compound - line);
                while (lhs_len > 0 && isspace((unsigned char)line[lhs_len - 1])) lhs_len--;
                if (lhs_len >= sizeof(var_lhs)) lhs_len = sizeof(var_lhs) - 1;
                memcpy(var_lhs, line, lhs_len); var_lhs[lhs_len] = '\0';
                int var_id = find_variable(var_lhs);
                if (var_id >= 0 && (compiler_variables[var_id].type == VAR_INT || compiler_variables[var_id].type == VAR_LONG)) {
                    emit(code, &code_len, ENCODE_ABC(OP_LOAD_VAR, 1, (uint8_t)var_id, 0));
                    if (!compile_int_expr(compound + 2, 2, code, &code_len)) return compiler_failure();
                    emit(code, &code_len, ENCODE_ABC(plus_equal ? OP_ADD : OP_SUB, 1, 1, 2));
                    emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)var_id, 1, 0));
                    continue;
                }
                if (var_id >= 0 && (compiler_variables[var_id].type == VAR_FLOAT || compiler_variables[var_id].type == VAR_DOUBLE)) {
                    emit(code, &code_len, ENCODE_ABC(OP_LOAD_VAR, 1, (uint8_t)var_id, 0));
                    emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, atoi(compound + 2)));
                    emit(code, &code_len, ENCODE_ABC(plus_equal ? OP_ADD : OP_SUB, 1, 1, 2));
                    emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)var_id, 1, 0));
                    continue;
                }
            } else if (equals) {
                char lhs_local[32] = {0}; char rhs_local[128] = {0};
                size_t lhs_len = (size_t)(equals - line);
                while (lhs_len > 0 && isspace((unsigned char)line[lhs_len - 1])) lhs_len--;
                if (lhs_len >= sizeof(lhs_local)) lhs_len = sizeof(lhs_local) - 1;
                memcpy(lhs_local, line, lhs_len); lhs_local[lhs_len] = '\0';
                strncpy(rhs_local, equals + 1, sizeof(rhs_local) - 1); trim(rhs_local);

                int var_id = find_variable(lhs_local);
                int audio_call = compile_play_handle(rhs_local, var_id, code, &code_len);
                if (audio_call < 0) return compiler_failure();
                if (audio_call > 0) continue;
                if (var_id >= 0) {
                    if (compiler_variables[var_id].type == VAR_INT || compiler_variables[var_id].type == VAR_LONG) {
                        if (!compile_int_expr(rhs_local, 1, code, &code_len)) return compiler_failure();
                        emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, var_id, 1, 0));
                        continue;
                    }
                    if (compiler_variables[var_id].type == VAR_STRING) {
                        char* quote = strchr(rhs_local, '"');
                        char* end_quote = quote ? strrchr(quote + 1, '"') : NULL;
                        if (quote && end_quote) {
                            char text[MAX_TEXT_LENGTH] = {0};
                            size_t text_len = (size_t)(end_quote - quote - 1);
                            if (text_len >= sizeof(text)) text_len = sizeof(text) - 1;
                            memcpy(text, quote + 1, text_len);
                            uint16_t text_id = add_text(&header, text);
                            emit(code, &code_len, ENCODE_ABC(OP_SET_STRING, (uint8_t)var_id,
                                                              (uint8_t)text_id, 0));
                            continue;
                        }
                        if (find_variable(rhs_local) >= 0) {
                            emit(code, &code_len, ENCODE_ABC(OP_COPY_VAR, (uint8_t)var_id,
                                (uint8_t)find_variable(rhs_local), 0));
                            continue;
                        }
                        compiler_error("string variable '%s' expects a string literal or string variable\n", lhs_local);
                        return compiler_failure();
                    }
                    if (compiler_variables[var_id].type == VAR_INT_ARRAY) {
                        compiler_error("assign an array element, not the array itself\n"); return compiler_failure();
                    }
                    char rhs_name[32] = {0}; char op_str_local[8] = {0}; int amount = 0;
                    if (sscanf(rhs_local, "%31s %7s %d", rhs_name, op_str_local, &amount) == 3 &&
                        strcmp(rhs_name, lhs_local) == 0) {
                        emit(code, &code_len, ENCODE_ABC(OP_LOAD_VAR, 1, (uint8_t)var_id, 0));
                        emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, amount));
                        if (strcmp(op_str_local, "+") == 0) emit(code, &code_len, ENCODE_ABC(OP_ADD, 1, 1, 2));
                        else if (strcmp(op_str_local, "-") == 0) emit(code, &code_len, ENCODE_ABC(OP_SUB, 1, 1, 2));
                        emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)var_id, 1, 0));
                    } else if (find_variable(rhs_local) >= 0) {
                        emit(code, &code_len, ENCODE_ABC(OP_COPY_VAR, (uint8_t)var_id,
                            (uint8_t)find_variable(rhs_local), 0));
                    } else {
                        emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, atoi(rhs_local)));
                        emit(code, &code_len, ENCODE_ABC(OP_STORE_VAR, (uint8_t)var_id, 1, 0));
                    }
                    continue;
                }
            }

            /* Property assignments: prop = value, prop += value, prop -= value. */
            if (equals) {
                char lhs[32] = {0}, rhs[128] = {0}, args[64] = {0};
                size_t lhs_len = (size_t)(equals - line);
                if (lhs_len >= sizeof(lhs)) lhs_len = sizeof(lhs) - 1;
                memcpy(lhs, line, lhs_len);
                strncpy(rhs, equals + 1, sizeof(rhs) - 1);
                trim(lhs); trim(rhs);
                int prop = parse_prop(lhs), minimum = 0, maximum = 0;
                if (prop >= 0 && strncmp(rhs, "random(", 7) == 0 &&
                    sscanf(rhs + 7, "%63[^)]", args) == 1 &&
                    sscanf(args, "%d , %d", &minimum, &maximum) == 2) {
                    emit(code, &code_len, ENCODE_AI(OP_LOADI, 1, minimum));
                    emit(code, &code_len, ENCODE_AI(OP_LOADI, 2, maximum));
                    emit(code, &code_len, ENCODE_ABC(OP_RANDOM_PROP, (uint8_t)prop, 1, 2));
                    continue;
                }
                if (prop >= 0 && !plus_equal && !minus_equal) {
                    if (!compile_int_expr(rhs, 1, code, &code_len)) return compiler_failure();
                    emit(code, &code_len, ENCODE_ABC(OP_SET_PROP, (uint8_t)prop, 1, 0));
                    continue;
                }
            }

            if (plus_equal || minus_equal) {
                char* compound = plus_equal ? plus_equal : minus_equal;
                size_t lhs_len = (size_t)(compound - line);
                while (lhs_len > 0 && isspace((unsigned char)line[lhs_len - 1])) lhs_len--;
                if (lhs_len >= sizeof(var_lhs)) lhs_len = sizeof(var_lhs) - 1;
                memcpy(var_lhs, line, lhs_len); var_lhs[lhs_len] = '\0';
                int prop = parse_prop(var_lhs);
                if (prop >= 0) {
                    char rhs_expr[128] = {0};
                    char* endptr = NULL;
                    strncpy(rhs_expr, compound + 2, sizeof(rhs_expr) - 1);
                    trim(rhs_expr);
                    long literal = strtol(rhs_expr, &endptr, 10);
                    emit(code, &code_len, ENCODE_ABC(OP_GET_PROP, 1, (uint8_t)prop, 0));
                    if (endptr != rhs_expr && *endptr == '\0' && literal >= 0 && literal <= 255) {
                        emit(code, &code_len, ENCODE_ABC(plus_equal ? OP_ADDI : OP_SUBI, 1, 1, (uint8_t)literal));
                    } else {
                        if (!compile_int_expr(rhs_expr, 2, code, &code_len)) return compiler_failure();
                        emit(code, &code_len, ENCODE_ABC(plus_equal ? OP_ADD : OP_SUB, 1, 1, 2));
                    }
                    emit(code, &code_len, ENCODE_ABC(OP_SET_PROP, (uint8_t)prop, 1, 0));
                    continue;
                }
                return compiler_error("Unknown assignment target: %s\n", var_lhs);
            }
            return compiler_error("Unrecognized statement: %s\n", line);
        }
    }

    if (!syntax_finish()) return compiler_failure();
    if ((port == PCODE_PORT_GBA || port == PCODE_PORT_GENESIS || port == PCODE_PORT_SNES) && code_len > 8192) {
        compiler_error("this console supports at most 8192 instructions\n"); return compiler_failure();
    }
    if (compiler_code_overflow || compiler_text_overflow || jmp_sp != 0 || in_function) {
        compiler_error("P-code/text limit exceeded or unclosed conditional/loop/function\n");
        return compiler_failure();
    }
    for (int i=0; i<script_call_count; i++) {
        ScriptCall* call=&script_calls[i];
        ScriptFunction* function=&script_functions[call->function];
        if (!function->defined) {
            source_location = call->location;
            compiler_error("undefined function %s\n",function->name); return compiler_failure();
        }
        code[call->ip]=ENCODE_AI(OP_CALL,0,function->ip);
    }
    for (uint8_t i = 0; i < ent_count; i++) {
        if ((destroy_type_refs & (uint16_t)(1u << i)) && !header.blueprints[i].defined) {
            source_location = destroy_ref_locations[i];
            compiler_error("destroy_entities references undeclared entity '%s'\n", ent_table[i].name);
            return compiler_failure();
        }
    }
    header.variable_count = compiler_variable_count;
    if (compiler_variable_count > 0) {
        memcpy(header.variables, compiler_variables, compiler_variable_count * sizeof(VariableEntry));
    }

    header.code_len = code_len;
    FILE* out = fopen(out_pcode, "wb");
    if (!out) return compiler_failure();
    fwrite(&header, sizeof(PCodeHeader), 1, out);
    fwrite(code, sizeof(uint32_t), code_len, out);
    fclose(out);

    printf("[Compiler] Successfully compiled: %s (%d bytecode instructions)\n", out_pcode, code_len);
    return true;
}
