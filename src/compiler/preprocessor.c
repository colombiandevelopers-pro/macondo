/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Copyright 2021 (c) Colombian Developers. GPL-2.0. */
#if !defined(_WIN32)
#define _XOPEN_SOURCE 700
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>

#define MAX_DEFINES 2048
#define MAX_LINE 512
#define PATH_CAP 8192

typedef struct { char name[64]; char value[MAX_LINE]; } Macro;
static Macro macros[MAX_DEFINES];
static int macro_count;
static int selected_port = -1;
/* #warning diagnostics. With --strict every warning stops the build, so a
   project cannot silently ship a reduced build (e.g. the portable fallback
   scene) on a console. */
static bool strict_warnings;
static unsigned warning_total;

void preprocessor_set_strict(bool strict) { strict_warnings = strict; }
unsigned preprocessor_warning_count(void) { return warning_total; }

static bool error_at(const char* file, unsigned line, const char* format, ...) {
    va_list args;
    fprintf(stderr, "%s:%u: error: ", file, line);
    va_start(args, format); vfprintf(stderr, format, args); va_end(args);
    fputc('\n', stderr);
    return false;
}

static const char* skip_space(const char* p) {
    while (isspace((unsigned char)*p)) p++;
    return p;
}

static bool word(const char* p, const char* name) {
    size_t n = strlen(name);
    for (size_t i = 0; i < n; i++) if (tolower((unsigned char)p[i]) != name[i]) return false;
    return !(isalnum((unsigned char)p[n]) || p[n] == '_');
}

/* Strip comments without treating URL/string contents as source comments. */
static bool strip_comments(char* line, bool* in_comment, const char* file, unsigned number) {
    char* out = line;
    const char* p = line;
    char quote = 0;
    while (*p) {
        if (*in_comment) {
            if (p[0] == '*' && p[1] == '/') { *in_comment = false; p += 2; }
            else p++;
        } else if (quote) {
            char ch = *p++; *out++ = ch;
            if (ch == '\\' && *p) *out++ = *p++;
            else if (ch == quote) quote = 0;
        } else if (p[0] == '/' && p[1] == '/') {
            break;
        } else if (p[0] == '/' && p[1] == '*') {
            *in_comment = true; p += 2; *out++ = ' ';
        } else {
            if (*p == '"' || *p == '\'') quote = *p;
            *out++ = *p++;
        }
    }
    *out = '\0';
    if (quote) return error_at(file, number, "Unterminated string literal.");
    return true;
}

static bool append_text(char* out, size_t* used, const char* text, size_t count) {
    if (*used + count >= MAX_LINE) return false;
    memcpy(out + *used, text, count); *used += count; out[*used] = '\0';
    return true;
}

/* Expand object-like macros as tokens, never inside quoted strings. */
static bool expand(const char* source, char* out, size_t* used, int depth) {
    if (depth > 32) return false;
    const char* p = source;
    while (*p) {
        const char* start = p;
        if (*p == '"' || *p == '\'') {
            char quote = *p++;
            while (*p) {
                if (*p == '\\' && p[1]) p += 2;
                else if (*p++ == quote) break;
            }
        } else if (isalpha((unsigned char)*p) || *p == '_') {
            p++;
            while (isalnum((unsigned char)*p) || *p == '_') p++;
            bool replaced = false;
            for (int i = 0; i < macro_count; i++) {
                if (strlen(macros[i].name) == (size_t)(p - start) && !strncmp(start, macros[i].name, (size_t)(p - start))) {
                    if (!expand(macros[i].value, out, used, depth + 1)) return false;
                    replaced = true; break;
                }
            }
            if (replaced) continue;
        } else p++;
        if (!append_text(out, used, start, (size_t)(p - start))) return false;
    }
    return true;
}

static void source_marker(FILE* out, const char* file, unsigned line) {
    fprintf(out, "#line %u \"", line);
    for (const char* p = file; *p; p++) {
        if (*p == '\\' || *p == '"') fputc('\\', out);
        fputc(*p, out);
    }
    fputs("\"\n", out);
}

#include "platform_preprocessor.h"

bool preprocess_file(const char* filepath, FILE* out, int depth) {
    if (depth == 0) {
        macro_count = 0; memset(macros, 0, sizeof(macros));
        warning_total = 0;
        if (selected_port >= 0) platform_macros((uint8_t)selected_port);
    }
    if (depth > 16) return error_at(filepath, 1, "Too many nested #include directives.");
    char normalized[PATH_CAP];
#ifdef _WIN32
    if (!_fullpath(normalized, filepath, sizeof(normalized)))
#else
    if (!realpath(filepath, normalized))
#endif
    {
        if (strlen(filepath) >= sizeof(normalized)) return error_at(filepath, 1, "Source path is too long.");
        strcpy(normalized, filepath);
    }
    FILE* file = fopen(normalized, "r");
    if (!file) return error_at(normalized, 1, "Cannot open source file.");
    const char* slash = strrchr(normalized, '/');
    const char* backslash = strrchr(normalized, '\\');
    if (!slash || (backslash && backslash > slash)) slash = backslash;
    size_t directory_length = slash ? (size_t)(slash - normalized + 1) : 0;
    char line[MAX_LINE + 2];
    unsigned number = 0, comment_line = 0;
    bool in_comment = false, ok = true, active = true;
    struct { bool parent, taken, seen_else; unsigned line; } conditions[64];
    unsigned condition_count = 0;
    while (fgets(line, sizeof(line), file)) {
        number++;
        size_t length = strlen(line);
        if (length && line[length - 1] == '\n') line[--length] = '\0';
        if (length && line[length - 1] == '\r') line[--length] = '\0';
        if (length >= MAX_LINE) { ok = error_at(normalized, number, "Source line exceeds 511 characters."); break; }
        char* start = line;
        if (number == 1 && length >= 3 && !memcmp(start, "\xef\xbb\xbf", 3)) start += 3;
        bool was_comment = in_comment;
        if (!strip_comments(start, &in_comment, normalized, number)) { ok = false; break; }
        if (!was_comment && in_comment) comment_line = number;
        const char* p = skip_space(start);
        if (*p == '#') {
            p = skip_space(p + 1);
            bool is_if = word(p, "if"), is_ifdef = word(p, "ifdef"), is_ifndef = word(p, "ifndef");
            if (is_if || is_ifdef || is_ifndef) {
                if (condition_count == 64) { ok = error_at(normalized, number, "Too many nested conditionals."); break; }
                bool value = false;
                const char* expression = skip_space(p + (is_if ? 2 : is_ifdef ? 5 : 6));
                if (is_if) {
                    if (active && !if_value(expression, &value)) { ok = error_at(normalized, number, "Invalid #if integer expression."); break; }
                } else {
                    IfExpr e = {expression, true, 0}; char name[64];
                    if (!expr_name(&e, name) || *skip_space(e.p)) { ok = error_at(normalized, number, "Expected one macro name after #ifdef/#ifndef."); break; }
                    value = macro_index(name) >= 0;
                    if (is_ifndef) value = !value;
                }
                conditions[condition_count].parent = active;
                conditions[condition_count].taken = active && value;
                conditions[condition_count].seen_else = false;
                conditions[condition_count++].line = number;
                active = active && value;
                continue;
            } else if (word(p, "elif")) {
                if (!condition_count || conditions[condition_count-1].seen_else) { ok = error_at(normalized, number, "Unexpected #elif."); break; }
                unsigned i = condition_count-1; bool value = false;
                if (conditions[i].parent && !conditions[i].taken && !if_value(skip_space(p+4), &value)) { ok = error_at(normalized, number, "Invalid #elif integer expression."); break; }
                active = conditions[i].parent && !conditions[i].taken && value;
                conditions[i].taken |= active;
                continue;
            } else if (word(p, "else")) {
                if (!condition_count || conditions[condition_count-1].seen_else || *skip_space(p+4)) { ok = error_at(normalized, number, "Unexpected or malformed #else."); break; }
                unsigned i = condition_count-1;
                active = conditions[i].parent && !conditions[i].taken;
                conditions[i].taken = true; conditions[i].seen_else = true;
                continue;
            } else if (word(p, "endif")) {
                if (!condition_count || *skip_space(p+5)) { ok = error_at(normalized, number, "Unexpected or malformed #endif."); break; }
                active = conditions[--condition_count].parent;
                continue;
            }
            if (!active) continue;
            if (word(p, "include")) {
                p = skip_space(p + 7);
                const char* end = *p == '"' ? strchr(p + 1, '"') : NULL;
                if (!end || end == p + 1 || *skip_space(end + 1)) {
                    ok = error_at(normalized, number, "Expected #include \"relative/path.maco\"."); break;
                }
                char included[PATH_CAP];
                size_t n = (size_t)(end - p - 1);
                bool absolute = p[1] == '/' || p[1] == '\\' || (isalpha((unsigned char)p[1]) && p[2] == ':');
                size_t prefix = absolute ? 0 : directory_length;
                if (prefix + n >= sizeof(included)) { ok = error_at(normalized, number, "Include path is too long."); break; }
                memcpy(included, normalized, prefix);
                memcpy(included + prefix, p + 1, n); included[prefix + n] = '\0';
                if (!preprocess_file(included, out, depth + 1)) {
                    fprintf(stderr, "%s:%u: note: included from here.\n", normalized, number);
                    ok = false; break;
                }
            } else if (word(p, "define")) {
                p = skip_space(p + 6);
                const char* name = p;
                if (!(isalpha((unsigned char)*p) || *p == '_')) { ok = error_at(normalized, number, "Expected a macro name."); break; }
                while (isalnum((unsigned char)*p) || *p == '_') p++;
                size_t n = (size_t)(p - name);
                if (n >= sizeof(macros[0].name) || !isspace((unsigned char)*p) || !*skip_space(p)) {
                    ok = error_at(normalized, number, "Expected #define NAME value (object-like macros only)."); break;
                }
                int id = 0;
                while (id < macro_count && (strlen(macros[id].name) != n || strncmp(macros[id].name, name, n))) id++;
                if (id == MAX_DEFINES) { ok = error_at(normalized, number, "Too many macro definitions."); break; }
                if (id == macro_count) macro_count++;
                memcpy(macros[id].name, name, n); macros[id].name[n] = '\0';
                snprintf(macros[id].value, sizeof(macros[id].value), "%s", skip_space(p));
            } else if (word(p, "warning") || word(p, "error")) {
                bool is_error = word(p, "error");
                const char* text = skip_space(p + (is_error ? 5 : 7));
                char message[MAX_LINE];
                size_t n = strlen(text);
                /* Accept #warning "text" and #warning text. */
                if (n >= 2 && text[0] == '"' && text[n - 1] == '"') { text++; n -= 2; }
                if (n >= sizeof(message)) n = sizeof(message) - 1;
                memcpy(message, text, n); message[n] = '\0';
                if (is_error || strict_warnings) {
                    ok = error_at(normalized, number, "%s%s", message,
                                  is_error ? "" : " (--strict convierte las advertencias en errores)");
                    break;
                }
                fprintf(stderr, "%s:%u: warning: %s\n", normalized, number, message);
                warning_total++;
            } else { ok = error_at(normalized, number, "Unknown preprocessor directive."); break; }
        } else if (active) {
            char expanded[MAX_LINE] = ""; size_t used = 0;
            if (!expand(p, expanded, &used, 0)) { ok = error_at(normalized, number, "Macro expansion is recursive or exceeds 511 characters."); break; }
            source_marker(out, normalized, number);
            fputs(expanded, out); fputc('\n', out);
        }
    }
    if (ok && condition_count) ok = error_at(normalized, conditions[condition_count-1].line, "Unterminated #if/#ifdef/#ifndef (expected #endif).");
    if (ok && in_comment) ok = error_at(normalized, comment_line, "Unterminated block comment.");
    if (ok && (ferror(file) || ferror(out))) ok = error_at(normalized, number ? number : 1, "I/O error while preprocessing source.");
    fclose(file);
    return ok;
}

bool preprocess_for_port(const char* filepath, FILE* out, uint8_t port) {
    int previous = selected_port;
    selected_port = port;
    bool ok = preprocess_file(filepath, out, 0);
    selected_port = previous;
    return ok;
}

