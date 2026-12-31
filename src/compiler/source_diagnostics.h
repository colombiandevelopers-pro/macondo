/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original-source diagnostics and syntax guards for the line-oriented compiler.
 * Copyright 2021 (c) Colombian Developers. GPL-2.0. */
#ifndef MACO_SOURCE_DIAGNOSTICS_H
#define MACO_SOURCE_DIAGNOSTICS_H
#include <stdarg.h>

#define SOURCE_PATH_CAP 8192
#define SOURCE_LINE_CAP 512
#define SOURCE_BLOCK_LIMIT 64

typedef struct { char file[SOURCE_PATH_CAP]; unsigned line; } SourceLocation;
static SourceLocation source_location;
static char source_excerpt[SOURCE_LINE_CAP];
static bool source_error_reported;

typedef enum { BLOCK_ENTITY, BLOCK_WORLD, BLOCK_FUNCTION, BLOCK_EVENT, BLOCK_IF, BLOCK_ELSE, BLOCK_WHILE } SourceBlockKind;
typedef struct { SourceBlockKind kind; SourceLocation location; } SourceBlock;
static SourceBlock source_blocks[SOURCE_BLOCK_LIMIT];
static int source_block_count;
static bool source_pending_block, source_pending_optional;
static SourceBlockKind source_pending_kind;
static SourceLocation source_pending_location;

static bool compiler_error(const char* format, ...) {
    va_list args;
    fprintf(stderr, "%s:%u: error: ", source_location.file, source_location.line ? source_location.line : 1);
    va_start(args, format); vfprintf(stderr, format, args); va_end(args);
    size_t n = strlen(format);
    if (!n || format[n - 1] != '\n') fputc('\n', stderr);
    source_error_reported = true;
    return false;
}

static bool compiler_failure(void) {
    if (!source_error_reported) compiler_error("Invalid or unsupported syntax: %s\n", source_excerpt);
    return false;
}

static const char* syntax_space(const char* p) {
    while (isspace((unsigned char)*p)) p++;
    return p;
}

static bool syntax_word(const char* p, const char* word) {
    size_t n = strlen(word);
    return !strncmp(p, word, n) && !(isalnum((unsigned char)p[n]) || p[n] == '_');
}

static const char* syntax_identifier(const char* p) {
    if (!(isalpha((unsigned char)*p) || *p == '_')) return NULL;
    do { p++; } while (isalnum((unsigned char)*p) || *p == '_');
    return p;
}

static const char* syntax_quoted_end(const char* p) {
    if (*p != '"') return NULL;
    p++;
    while (*p) {
        if (*p == '\\' && p[1]) p += 2;
        else if (*p++ == '"') return p;
    }
    return NULL;
}

static void source_reset(void) {
    memset(&source_location, 0, sizeof(source_location));
    strcpy(source_location.file, "<input>");
    source_excerpt[0] = '\0'; source_error_reported = false;
    source_block_count = 0; source_pending_block = source_pending_optional = false;
}

/* The preprocessor emits a standard escaped #line marker before every source line. */
static bool source_marker(const char* line) {
    if (strncmp(line, "#line ", 6)) return false;
    char* end;
    unsigned long number = strtoul(line + 6, &end, 10);
    const char* p = syntax_space(end);
    size_t used = 0;
    if (*p++ != '"') return false;
    while (*p && *p != '"') {
        if (*p == '\\' && p[1]) p++;
        if (used + 1 >= sizeof(source_location.file)) return false;
        source_location.file[used++] = *p++;
    }
    if (*p != '"' || !number) return false;
    source_location.file[used] = '\0';
    source_location.line = (unsigned)number - 1;
    return true;
}

static bool syntax_open(const char* tail, SourceBlockKind kind, bool implicit) {
    const char* p = syntax_space(tail);
    if (!*p) {
        source_pending_block = true; source_pending_kind = kind;
        source_pending_optional = implicit; source_pending_location = source_location;
        return true;
    }
    if (*p != '{') return compiler_error("Expected '{'; unexpected text: %s\n", p);
    p = syntax_space(p + 1);
    if (*p == '}' && !*syntax_space(p + 1)) return true;
    if (*p) return compiler_error("Unexpected text after '{': %s\n", p);
    if (source_block_count >= SOURCE_BLOCK_LIMIT) return compiler_error("Block nesting exceeds %d levels.\n", SOURCE_BLOCK_LIMIT);
    source_blocks[source_block_count].kind = kind;
    source_blocks[source_block_count++].location = source_location;
    return true;
}

static bool syntax_event_context(void) {
    if (source_block_count && source_blocks[source_block_count - 1].kind == BLOCK_ENTITY) return true;
    return compiler_error("Event declaration must be inside an ENTITY block.\n");
}

typedef struct { const char* name; int minimum, maximum; } SyntaxBuiltin;
static const SyntaxBuiltin syntax_builtins[] = {
    {"call",1,1},{"native_call",5,5},{"seed_random",1,1},{"draw_sprite",3,3},{"draw_sprite_world",3,3},{"draw_var",3,3},{"set_var",2,2},
    {"save_var",1,1},{"restore_var",1,1},{"load_resource",2,2},{"unload_resource",2,2},
    {"clear_scene",0,0},{"destroy_all_entities",0,0},{"destroy_entities",1,1},{"clear_tilemap",0,0},
    {"clear_background",0,0},{"set_mode",2,2},{"stop_sound_effects",0,0},{"stop_music",0,1},{"stop_sound",1,1},
    {"pause_sound",1,1},{"pause_music",1,1},{"benchmark_metrics",3,3},{"set_render_mode",1,1},
    {"sprite_limit",1,1},{"culled_sprites",1,1},{"get_render_mode",1,1},{"free_entities",1,1},{"start_scroll",4,4},
    {"stop_scroll",0,0},{"set_tilemap",1,1},{"set_font",1,1},{"draw_background",1,2},
    {"set_fade_color",3,3},{"fade_in",1,1},{"fade_out",1,1},
    {"set_text_color",1,1},{"set_position",2,2},{"draw_text",3,3},{"draw_text_score",3,3},
    {"draw_string",3,3},
    {"play_sound",1,1},{"play_music",1,1},{"play_video",1,2},{"pause_video",1,1},{"stop_video",1,1},{"spawn",3,3},{"destroy",0,0},{"add_score",1,1},
    {"len",2,2},{"find",3,3},{"tonum",2,2},{"tostr",2,2},{"sub",4,4},{"slice",4,4},
    {"split",4,4},{"format",3,4},
    {"map_create",3,3},{"map_generate",5,5},{"map_fill",1,1},{"map_set",3,3},
    {"map_set_solid",3,3},{"map_get",3,3},{"map_width",1,1},{"map_height",1,1},
    {"map_event_set",3,3},{"map_event_get",3,3},{"map_event_at",3,3},
    {"map_solid_at",3,3},{"map_enable",0,0},{"map_disable",0,0},{"map_clear_events",0,0},
    {"set_video_mode",1,1},{"set_layer_scroll",3,3},{"set_layer_affine",6,6},
    {"set_hdma_effect",3,3},{"draw_sprite_ex",8,8},{"set_blend",2,2},
    {"set_mosaic",1,1},{"set_window",4,4},{"set_reverb",1,1},{"set_audio_pan",2,2},
    {"platform_physics",1,1},
    {"set_mode7_options",3,3},{"mode7_horizon",1,1},
    {"mode7_project",6,6},{"mode7_unproject",4,4},
    {"frame_delta",1,1},{"mode7_subpx",2,2}
};
static bool syntax_builtin_name(const char* name, size_t length) {
    size_t i;
    for (i = 0; i < sizeof(syntax_builtins) / sizeof(syntax_builtins[0]); ++i)
        if (strlen(syntax_builtins[i].name) == length && !strncmp(name, syntax_builtins[i].name, length)) return true;
    return false;
}

static bool syntax_line(const char* raw) {
    char text[SOURCE_LINE_CAP];
    size_t length = strlen(raw);
    while (length && isspace((unsigned char)raw[length - 1])) length--;
    if (length >= sizeof(text)) return compiler_error("Source line exceeds 511 characters.\n");
    memcpy(text, raw, length); text[length] = '\0';
    const char* p = syntax_space(text);
    if (!*p) return true;
    snprintf(source_excerpt, sizeof(source_excerpt), "%s", p);
    if (source_pending_block) {
        SourceBlockKind kind = source_pending_kind;
        source_pending_block = false;
        if (*p == '{') return syntax_open(p, kind, false);
        if (!source_pending_optional) return compiler_error("Expected '{' after the preceding block declaration.\n");
        /* An unbraced legacy event begins immediately with its first statement. */
    }
    if (*p == '}') {
        if (!source_block_count) return compiler_error("Unexpected closing '}'.\n");
        SourceBlockKind kind = source_blocks[--source_block_count].kind;
        const char* tail = syntax_space(p + 1);
        if (syntax_word(tail, "else")) {
            if (kind != BLOCK_IF) return compiler_error("'else' without a matching 'if'.\n");
            return syntax_open(tail + 4, BLOCK_ELSE, false);
        }
        if (*tail) return compiler_error("Unexpected text after '}': %s\n", tail);
        return true;
    }
    if (*p == '{') return compiler_error("Unexpected opening '{'.\n");
    if (!strcmp(p, "END") || syntax_word(p, "GLOBAL") || syntax_word(p, "LOCAL")) return true;
    if (syntax_word(p, "ENTITY")) {
        if (source_block_count) return compiler_error("ENTITY declarations must be at the top level.\n");
        const char* name = syntax_space(p + 6);
        const char* end = syntax_identifier(name);
        if (!end || (size_t)(end - name) >= 64) return compiler_error("Expected a valid ENTITY name.\n");
        return syntax_open(end, BLOCK_ENTITY, false);
    }
    if (syntax_word(p, "WORLD")) {
        if (source_block_count) return compiler_error("WORLD must be declared at the top level.\n");
        return syntax_open(p + 5, BLOCK_WORLD, false);
    }
    if (syntax_word(p, "ON_CREATE") || syntax_word(p, "ON_UPDATE")) {
        if (!syntax_event_context()) return false;
        return syntax_open(p + 9, BLOCK_EVENT, true); /* Legacy unbraced events remain valid. */
    }

    /* Balance parentheses/brackets, honor quoted literals and reject ignored tails. */
    char delimiters[SOURCE_LINE_CAP]; int depth = 0;
    const char* first_open = NULL;
    const char* outer_close = NULL;
    const char* semicolon = NULL;
    int arguments = 0;
    bool argument_text = false;
    char quote = 0;
    for (const char* q = p; *q; q++) {
        if (quote) {
            if (*q == '\\' && q[1]) q++;
            else if (*q == quote) quote = 0;
            continue;
        }
        if (*q == '"' || *q == '\'') { quote = *q; if (depth == 1) argument_text = true; continue; }
        if (*q == '(' || *q == '[') {
            if (depth == 0 && !first_open && *q == '(') first_open = q;
            if (depth == 1) argument_text = true;
            delimiters[depth++] = *q;
        } else if (*q == ')' || *q == ']') {
            if (!depth || delimiters[depth - 1] != (*q == ')' ? '(' : '[')) return compiler_error("Unmatched '%c'.\n", *q);
            if (depth == 1 && *q == ')' && arguments > 0 && !argument_text)
                return compiler_error("Missing argument before ')'.\n");
            depth--;
            if (!depth && first_open && !outer_close) outer_close = q;
        } else if (*q == ';') {
            if (depth || *syntax_space(q + 1)) return compiler_error("Unexpected text after ';' or unsupported multiple statements on one line.\n");
            semicolon = q;
        } else if (*q == '{' || *q == '}') {
            /* Block tails are validated below, not silently discarded. */
        } else if (strchr("@$`", *q)) return compiler_error("Unexpected character '%c'.\n", *q);
        else if (depth == 1 && *q == ',') {
            if (!argument_text) return compiler_error("Missing argument before ','.\n");
            arguments++; argument_text = false;
        }
        else if (depth == 1 && !isspace((unsigned char)*q)) argument_text = true;
    }
    if (quote) return compiler_error("Unterminated string literal.\n");
    if (depth) return compiler_error("Missing closing '%c'.\n", delimiters[depth - 1] == '(' ? ')' : ']');

    if (syntax_word(p, "if") || syntax_word(p, "while")) {
        bool loop = syntax_word(p, "while");
        const char* start = syntax_space(p + (loop ? 5 : 2));
        if (*start != '(' || first_open != start || !outer_close || outer_close == start + 1)
            return compiler_error("Expected a parenthesized %s condition.\n", loop ? "while" : "if");
        const char* tail = syntax_space(outer_close + 1);
        if (!loop && *tail != '{' && *tail) {
            /* Preserve the original single-line x +=/-= integer movement syntax. */
            if (tail[0] == 'x') {
                const char* op = syntax_space(tail + 1);
                if ((op[0] == '+' || op[0] == '-') && op[1] == '=') {
                    char* end; const char* value = syntax_space(op + 2);
                    strtol(value, &end, 10);
                    if (end != value && *syntax_space(end) == ';' && !*syntax_space(syntax_space(end) + 1)) return true;
                }
            }
            return compiler_error("Expected '{' after the if condition.\n");
        }
        return syntax_open(tail, loop ? BLOCK_WHILE : BLOCK_IF, false);
    }
    if (syntax_word(p, "FUNCTION")) {
        const char* name = syntax_space(p + 8);
        const char* end = syntax_identifier(name);
        if (!end) return compiler_error("Expected a valid FUNCTION name.\n");
        const char* tail = syntax_space(end);
        if (*tail == '(') {
            if (!outer_close) return compiler_error("Invalid FUNCTION signature.\n");
            tail = syntax_space(outer_close + 1);
        }
        if (*tail == ';' && !tail[1]) return true; /* Built-in prototype. */
        return syntax_open(tail, BLOCK_FUNCTION, false);
    }
    if (strchr(p, '{') || strchr(p, '}')) {
        /* Braces inside a quoted string are data, not block delimiters. */
        quote = 0;
        for (const char* q = p; *q; q++) {
            if (quote) { if (*q == '\\' && q[1]) q++; else if (*q == quote) quote = 0; }
            else if (*q == '"' || *q == '\'') quote = *q;
            else if (*q == '{' || *q == '}') return compiler_error("Unexpected '%c' in a statement.\n", *q);
        }
    }
    if (!semicolon) return compiler_error("Expected ';' at the end of the statement.\n");

    if (syntax_word(p, "import")) {
        const char* end = syntax_quoted_end(syntax_space(p + 6));
        if (source_block_count || !end || syntax_space(end) != semicolon)
            return compiler_error("Expected a top-level import \"path\";\n");
        return true;
    }

    if (syntax_word(p, "native_function")) {
        const char* name = syntax_space(p + 15);
        const char* end = syntax_identifier(name);
        if (source_block_count || !end || (size_t)(end - name) >= 32 ||
            syntax_space(end) != first_open || !outer_close || syntax_space(outer_close + 1) != semicolon ||
            syntax_builtin_name(name, (size_t)(end - name)))
            return compiler_error("Expected a top-level native_function alias(index, \"symbol\"); with a non-reserved alias.\n");
        return true;
    }

    /* Validate names before the old declaration parser can truncate/ignore them. */
    static const char* types[] = {"int", "long", "float", "double", "string"};
    for (size_t i = 0; i < sizeof(types) / sizeof(types[0]); i++) {
        if (syntax_word(p, types[i])) {
            const char* name = syntax_space(p + strlen(types[i]));
            const char* end = syntax_identifier(name);
            if (!end || (size_t)(end - name) >= 32) return compiler_error("Expected a valid variable name (at most 31 characters).\n");
            const char* tail = syntax_space(end);
            if (*tail != '=' && *tail != '[' && *tail != ';') return compiler_error("Unexpected text after variable name: %s\n", tail);
            if (*tail == '=') {
                const char* value = syntax_space(tail + 1);
                if (value == semicolon) return compiler_error("Missing declaration initializer.\n");
                if (!strcmp(types[i], "string")) {
                    const char* end = syntax_quoted_end(value);
                    if (!end || syntax_space(end) != semicolon) return compiler_error("Expected a quoted string initializer.\n");
                } else if (strncmp(value, "play_sound(", 11) && strncmp(value, "play_music(", 11)) {
                    char* end;
                    if (!strcmp(types[i], "float") || !strcmp(types[i], "double")) strtod(value, &end);
                    else strtol(value, &end, 10);
                    if (end == value || syntax_space(end) != semicolon) return compiler_error("Expected a numeric literal initializer.\n");
                }
            }
            return true;
        }
    }
    if (syntax_word(p, "ASSET")) {
        char kind[24]; int used = 0;
        if (sscanf(p + 5, " %23s%n", kind, &used) != 1) return compiler_error("Expected an ASSET type.\n");
        if (strcmp(kind, "sprite") && strcmp(kind, "sound") && strcmp(kind, "music") &&
            strcmp(kind, "video") && strcmp(kind, "font") && strcmp(kind, "tile") &&
            strcmp(kind, "tiled")) return compiler_error("Unknown ASSET type: %s\n", kind);
        const char* id_text = syntax_space(p + 5 + used); char* end;
        long id = strtol(id_text, &end, 10);
        if (end == id_text || id < 0 || id > 255) return compiler_error("ASSET ID must be an integer from 0 to 255.\n");
        const char* quoted_end = syntax_quoted_end(syntax_space(end));
        if (!quoted_end || syntax_space(quoted_end) != semicolon) return compiler_error("Expected ASSET type id \"path\";\n");
        return true;
    }
    const char* name_end = syntax_identifier(p);
    if (name_end && syntax_space(name_end) == first_open && first_open) {
        if (!outer_close || syntax_space(outer_close + 1) != semicolon) return compiler_error("Unexpected text after function call.\n");
        int count = argument_text ? arguments + 1 : 0;
        for (size_t i = 0; i < sizeof(syntax_builtins) / sizeof(syntax_builtins[0]); i++) {
            if ((size_t)(name_end - p) == strlen(syntax_builtins[i].name) && !strncmp(p, syntax_builtins[i].name, (size_t)(name_end - p))) {
                if (count < syntax_builtins[i].minimum || count > syntax_builtins[i].maximum)
                    return compiler_error("Wrong number of arguments to %s (got %d).\n", syntax_builtins[i].name, count);
                return true;
            }
        }
        if (syntax_native_alias(p, (size_t)(name_end - p))) {
            if (count != 2) return compiler_error("Native function expects two arguments (got %d).\n", count);
            return true;
        }
        return compiler_error("Unknown function: %.*s\n", (int)(name_end - p), p);
    }
    return true;
}

static bool syntax_finish(void) {
    if (source_pending_block && !source_pending_optional) {
        source_location = source_pending_location;
        return compiler_error("Expected '{' after the final block declaration.\n");
    }
    if (source_block_count) {
        source_location = source_blocks[source_block_count - 1].location;
        return compiler_error("Unclosed block: expected '}' for this opening declaration.\n");
    }
    return true;
}
#endif
