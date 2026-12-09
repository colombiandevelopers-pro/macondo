# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Text editor with line numbers, indentation and an image resource viewer."""
from pathlib import Path
import re

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImageReader, QPainter, QPalette, QPixmap, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton,
                               QScrollArea, QSizePolicy, QSpinBox, QTextEdit, QVBoxLayout, QWidget)

from .core import TextFile, decode_text
from .highlight import SyntaxHighlighter


class LineNumbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, settings, path=None, content=None):
        super().__init__()
        self.path = Path(path).resolve() if path else None
        if self.path and self.path.stat().st_size > 16 * 1024 * 1024:
            raise ValueError("This file exceeds the 16 MiB editor limit.")
        self.disk_bytes = self.path.read_bytes() if self.path else None
        self.file_info = decode_text(self.disk_bytes) if self.disk_bytes is not None else (content or TextFile(""))
        self.setPlainText(self.file_info.text)
        self.document().setModified(False)
        self.gutter = LineNumbers(self)
        self.blockCountChanged.connect(self.update_gutter_width)
        self.updateRequest.connect(self.update_gutter)
        self.cursorPositionChanged.connect(self.highlight_line)
        self.highlighter = SyntaxHighlighter(self.document(), self.path.suffix if self.path else ".maco")
        self.apply_settings(settings)
        self.update_gutter_width()
        self.highlight_line()

    def apply_settings(self, settings):
        font = QFont("Consolas", int(settings["font_size"]))
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.setFont(font)
        self.indent_size = int(settings["tab_width"])
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * self.indent_size)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if settings["word_wrap"] else QPlainTextEdit.LineWrapMode.NoWrap)
        self.update_gutter_width()

    def gutter_width(self):
        return 16 + self.fontMetrics().horizontalAdvance("9") * max(2, len(str(self.blockCount())))

    def update_gutter_width(self, *_):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def update_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_gutter_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.gutter.setGeometry(QRect(rect.left(), rect.top(), self.gutter_width(), rect.height()))

    def paint_gutter(self, event):
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), QColor("#171d27"))
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        while block.isValid() and top <= event.rect().bottom():
            height = round(self.blockBoundingRect(block).height())
            if block.isVisible() and top + height >= event.rect().top():
                painter.setPen(QColor("#a6b8d0") if block.blockNumber() == self.textCursor().blockNumber() else QColor("#63738b"))
                painter.drawText(0, top, self.gutter.width() - 8, self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
            top += height
            block = block.next()

    def highlight_line(self):
        selection = QTextEdit.ExtraSelection()
        selection.format.setBackground(QColor("#222c3b"))
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])
        self.gutter.update()

    def goto(self, line, column=1):
        block = self.document().findBlockByNumber(max(0, line - 1))
        if not block.isValid():
            block = self.document().lastBlock()
        cursor = QTextCursor(block)
        prefix = block.text()[:max(0, column - 1)]
        cursor.setPosition(block.position() + len(prefix.encode("utf-16-le")) // 2)
        self.setTextCursor(cursor)
        self.centerCursor()
        self.setFocus()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.indent_selection(event.key() == Qt.Key.Key_Backtab or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            cursor = self.textCursor()
            before = cursor.block().text()[:cursor.positionInBlock()]
            indent = re.match(r"[ \t]*", before).group()
            if before.rstrip().endswith("{"):
                indent += " " * self.indent_size
            cursor.beginEditBlock()
            cursor.insertText("\n" + indent)
            cursor.endEditBlock()
            return
        super().keyPressEvent(event)

    def indent_selection(self, unindent=False):
        cursor = self.textCursor()
        if not cursor.hasSelection() and not unindent:
            cursor.insertText(" " * (self.indent_size - cursor.positionInBlock() % self.indent_size))
            return
        start = self.document().findBlock(cursor.selectionStart())
        end_pos = cursor.selectionEnd()
        end = self.document().findBlock(end_pos)
        if cursor.hasSelection() and end.position() == end_pos:
            end = end.previous()
        cursor.beginEditBlock()
        block = start
        while block.isValid() and block.blockNumber() <= end.blockNumber():
            edit = QTextCursor(block)
            if unindent:
                text = block.text()
                count = 1 if text.startswith("\t") else min(self.indent_size, len(text) - len(text.lstrip(" ")))
                edit.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, count)
                edit.removeSelectedText()
            else:
                edit.insertText(" " * self.indent_size)
            block = block.next()
        cursor.endEditBlock()


class ImageViewer(QWidget):
    def __init__(self, path):
        super().__init__()
        self.path = Path(path).resolve()
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and size.width() * size.height() > 64_000_000:
            raise ValueError("This image exceeds the 64 megapixel viewer limit.")
        image = reader.read()
        if image.isNull():
            raise ValueError(reader.errorString())
        self.pixmap = QPixmap.fromImage(image)
        self.label = QLabel()
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.label)
        self.zoom = QSpinBox()
        # Do not let a large source image expand into a multi-gigabyte pixmap.
        maximum_zoom = max(100, min(1600, int((64_000_000 / (image.width() * image.height())) ** 0.5 * 100)))
        self.zoom.setRange(10, maximum_zoom)
        self.zoom.setToolTip("Maximum zoom is limited for large images to protect memory.")
        self.zoom.setSuffix(" %")
        self.zoom.setValue(100)
        self.fit = QCheckBox("Fit to window")
        actual = QPushButton("Actual size")
        actual.clicked.connect(self.actual_size)
        self.zoom.valueChanged.connect(self.render)
        self.fit.toggled.connect(self.render)
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel(f"{image.width()} × {image.height()} px"))
        toolbar.addStretch()
        toolbar.addWidget(self.fit)
        toolbar.addWidget(self.zoom)
        toolbar.addWidget(actual)
        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(self.scroll)
        self.render()

    def actual_size(self):
        self.fit.setChecked(False)
        self.zoom.setValue(100)
        self.render()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fit.isChecked():
            self.render()

    def render(self, *_):
        self.zoom.setEnabled(not self.fit.isChecked())
        if self.fit.isChecked():
            size = self.pixmap.size().scaled(self.scroll.viewport().size() - QSize(8, 8), Qt.AspectRatioMode.KeepAspectRatio)
        else:
            size = self.pixmap.size() * (self.zoom.value() / 100)
        if size.width() < 1 or size.height() < 1:
            return
        self.label.setPixmap(self.pixmap.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation))
        self.label.resize(size)
