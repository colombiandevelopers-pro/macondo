# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Lightweight stateful syntax highlighting for scripts and project data."""
import re
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


def style(color, bold=False):
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(color))
    if bold:
        fmt.setFontWeight(QFont.Weight.Bold)
    return fmt


class SyntaxHighlighter(QSyntaxHighlighter):
    KEYWORDS = "if else while for return break continue switch case default do const static extern typedef struct union enum class public private protected virtual namespace using template typename new delete void bool char short int long float double unsigned signed string auto sizeof true false null nullptr ENTITY WORLD ASSET FUNCTION EVENT ON START UPDATE COLLISION KEY DOWN UP sprite sound music font tile tiled".split()

    def __init__(self, document, suffix=".maco"):
        super().__init__(document)
        self.suffix = suffix.lower()
        self.formats = {"keyword": style("#c4a7e7", True), "string": style("#a6d9a8"),
                        "comment": style("#738399"), "number": style("#edba80"),
                        "function": style("#82c7ee"), "preprocessor": style("#ef9baf"),
                        "tag": style("#82c7ee"), "attribute": style("#edba80")}
        self.rules = [(re.compile(r"\b(?:" + "|".join(self.KEYWORDS) + r")\b"), "keyword"),
                      (re.compile(r"\b(?:0[xX][\da-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)[uUlLfF]*\b"), "number"),
                      (re.compile(r"\b[A-Za-z_]\w*(?=\s*\()"), "function"),
                      (re.compile(r"^\s*#\s*\w+"), "preprocessor"),
                      (re.compile(r"\b(?:MACONDO_[A-Z0-9_]+|current_platform|[a-z0-9]+_os)\b"), "preprocessor")]

    def paint(self, text, start, length, kind):
        # Qt positions count UTF-16 code units, not Python code points.
        pos = len(text[:start].encode("utf-16-le")) // 2
        size = len(text[start:start + length].encode("utf-16-le")) // 2
        self.setFormat(pos, size, self.formats[kind])

    def highlightBlock(self, text):
        self.setCurrentBlockState(0)
        if self.suffix in {".xml", ".tmx", ".tsx"}:
            self.highlight_xml(text)
            return
        if self.suffix in {".json", ".tmj", ".tsj"}:
            for match in re.finditer(r'"(?:\\.|[^"\\])*"|\b(?:true|false|null)\b|-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?', text):
                value = match.group()
                kind = "string" if value.startswith('"') else ("keyword" if value in {"true", "false", "null"} else "number")
                if value.startswith('"') and re.match(r"\s*:", text[match.end():]):
                    kind = "attribute"
                self.paint(text, match.start(), len(value), kind)
            return
        for pattern, kind in self.rules:
            for match in pattern.finditer(text):
                self.paint(text, match.start(), len(match.group()), kind)
        # Lexical tokens are painted last so strings/comments cannot highlight keywords.
        i = 0
        in_comment = self.previousBlockState() == 1
        while i < len(text):
            if in_comment or text.startswith("/*", i):
                end = text.find("*/", i if in_comment else i + 2)
                if end < 0:
                    self.paint(text, i, len(text) - i, "comment")
                    self.setCurrentBlockState(1)
                    break
                self.paint(text, i, end + 2 - i, "comment")
                i, in_comment = end + 2, False
            elif text.startswith("//", i):
                self.paint(text, i, len(text) - i, "comment")
                break
            elif text[i] in "\"'":
                quote, start = text[i], i
                i += 1
                while i < len(text):
                    if text[i] == "\\":
                        i += 2
                    elif text[i] == quote:
                        i += 1
                        break
                    else:
                        i += 1
                self.paint(text, start, i - start, "string")
            else:
                i += 1
        if in_comment and not text:
            self.setCurrentBlockState(1)

    def highlight_xml(self, text):
        for match in re.finditer(r"</?[\w:.-]+|/?>|<\?.*?\?>", text):
            self.paint(text, match.start(), len(match.group()), "tag")
        for match in re.finditer(r"[\w:.-]+(?=\s*=)", text):
            self.paint(text, match.start(), len(match.group()), "attribute")
        for match in re.finditer(r'"[^"\n]*"|\x27[^\x27\n]*\x27', text):
            self.paint(text, match.start(), len(match.group()), "string")
        offset = 0
        active = self.previousBlockState() == 1
        while active or "<!--" in text[offset:]:
            start = offset if active else text.find("<!--", offset)
            end = text.find("-->", start if active else start + 4)
            if end < 0:
                self.paint(text, start, len(text) - start, "comment")
                self.setCurrentBlockState(1)
                return
            self.paint(text, start, end + 3 - start, "comment")
            offset, active = end + 3, False
