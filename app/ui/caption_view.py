"""Bottom-anchored caption rendering used by the Live page and the overlay."""

from __future__ import annotations

import html
import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QTextDocument, QTextOption
from PySide6.QtWidgets import QWidget

from .caption_model import CaptionModel, StudyFeeds


def _marked(text: str, highlighter, color: QColor) -> str:
    """``text`` as HTML, with the spans ``highlighter`` returns marked in ``color``."""
    if not highlighter:
        return html.escape(text)
    ink = "#000000" if color.lightness() > 140 else "#ffffff"  # readable on the mark
    out, pos = [], 0
    for start, end in highlighter(text):
        out += [html.escape(text[pos:start]),
                f'<span style="background-color:{color.name()}; color:{ink};">{html.escape(text[start:end])}</span>']
        pos = end
    out.append(html.escape(text[pos:]))
    return "".join(out)


def build_document(finals: list[str], partial: str, font: QFont, final_color: QColor, partial_color: QColor,
                   width: float, align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft, highlighter=None,
                   highlight_color: QColor | None = None) -> QTextDocument:
    doc = QTextDocument()
    doc.setDefaultFont(font)
    opt = QTextOption()
    opt.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    opt.setAlignment(align)
    doc.setDefaultTextOption(opt)
    doc.setDocumentMargin(0)
    gap = max(2, font.pointSize() // 3)
    color = highlight_color or QColor("#ffc83d")
    parts = [f'<p style="margin:0 0 {gap}px 0; color:{final_color.name()};">{_marked(t, highlighter, color)}</p>'
             for t in finals]
    if partial:
        parts.append(f'<p style="margin:0; color:{partial_color.name()};">{_marked(partial, highlighter, color)}</p>')
    doc.setHtml("".join(parts))
    doc.setTextWidth(width)
    return doc


def _draw_focus_lines(painter, model, rect, font, color):
    """Lay out at reading size once so aging a line never changes its word breaks."""
    face = QFont(font)
    face.setWeight(QFont.Weight.Bold)
    metrics = QFontMetricsF(face)
    levels = ((1., 1.), (.82, .62), (.72, .42), (.65, .25))
    finals, partial = model.last_lines(len(levels))
    if not finals and not partial:
        return
    doc = build_document(finals, partial, face, color, color, rect.width(),
                         highlighter=model.highlighter, highlight_color=model.highlight_color)
    doc.size()  # force layout before inspecting the wrapped lines
    bottom = rect.bottom()
    block = doc.lastBlock()
    age = 0
    while block.isValid():
        layout = block.layout()
        for index in reversed(range(layout.lineCount())):
            line = layout.lineAt(index)
            if age == len(levels):
                return
            scale, opacity = levels[age]
            if not age:
                scale = min(scale, rect.height() / max(1, line.height()))
            top = bottom - scale * line.height()
            if age and top < rect.top():
                return
            y = layout.position().y() + line.y()
            painter.save()
            painter.translate(rect.left(), top)
            painter.scale(scale, scale)
            painter.translate(0, -y)
            painter.setOpacity(opacity)
            doc.drawContents(painter, QRectF(0, y, rect.width(), line.height()))
            painter.restore()
            bottom = top - max(2, metrics.height() * .12)
            age += 1
        block = block.previous()


def _draw_feeds(painter, feeds, rect, font, color):
    if not any(m.finals or m.partial for _, m in feeds.rows):
        return False
    if len(feeds.rows) == 1:
        _draw_focus_lines(painter, feeds.rows[0][1], rect, font, color)
        return True
    height = rect.height() / len(feeds.rows)
    face = QFont(font)
    if QFontMetricsF(face).height() > height - 6:
        face.setPixelSize(max(8, int((height - 6) * .7)))
    label_font = QFont(font)
    label_font.setPixelSize(max(9, min(13, int(height * .6))))
    label_font.setBold(True)
    metrics = QFontMetricsF(label_font)
    gutter = max(metrics.horizontalAdvance(label) for label, _ in feeds.rows) + 18
    rule = QColor(color)
    rule.setAlpha(55)
    for i, (label, model) in enumerate(feeds.rows):
        row = QRectF(rect.left(), rect.top() + i * height, rect.width(), height)
        painter.save()
        if i:
            painter.setPen(rule)
            painter.drawLine(row.topLeft(), row.topRight())
        painter.setClipRect(row)
        painter.setPen(color)
        painter.setFont(label_font)
        painter.drawText(row, Qt.AlignLeft | Qt.AlignVCenter, label)
        body = row.adjusted(gutter, 2, 0, -2)
        _draw_focus_lines(painter, model, body, face, color)
        painter.restore()
    return True


def draw_captions(painter: QPainter, model: CaptionModel | StudyFeeds, rect: QRectF, font: QFont, final_color: QColor,
                  partial_color: QColor) -> bool:
    """Draw as many of the newest lines as fit in ``rect``, anchored to its bottom.

    The cut is at a whole text line, never through one, so a taller window
    simply shows more lines. Returns False when there is nothing to draw.
    """
    if isinstance(model, StudyFeeds):
        return _draw_feeds(painter, model, rect, font, final_color)
    # Every caption takes at least one text line, so this many fill the height,
    # with one more to cut at the top. Laying out more would be wasted work.
    fit = math.ceil(rect.height() / max(1.0, QFontMetricsF(font).height())) + 1
    finals, partial = model.last_lines(max(2, fit))
    if not finals and not partial:
        return False
    doc = build_document(finals, partial, font, final_color, partial_color, rect.width(),
                         highlighter=model.highlighter, highlight_color=model.highlight_color)
    height = doc.size().height()
    # The top of the oldest text line that still fits in full (or of the newest
    # line, if not even that one fits).
    visible_top = height - rect.height()
    first_top = None
    hidden_bottom = 0.0  # bottom of the line above the first one shown
    block = doc.lastBlock()
    while block.isValid():
        text_layout = block.layout()
        y0 = text_layout.position().y()
        for i in reversed(range(text_layout.lineCount())):
            line = text_layout.lineAt(i)
            top = y0 + line.y()
            if top < visible_top and first_top is not None:
                hidden_bottom = top + line.height()
                break
            first_top = top
        else:
            block = block.previous()
            continue
        break
    first_top = first_top or 0.0
    top = rect.bottom() - height  # where the document starts so its end sits at the bottom
    # Text lines overlap by a pixel and anti-aliasing reaches one more, so the
    # visible part starts a pixel below the hidden line's box, on a whole pixel
    # (there's always some empty space above the tallest glyphs). drawContents()
    # replaces the painter's clip with this rectangle.
    cut = math.ceil(top + max(first_top, hidden_bottom)) + (1 if hidden_bottom else 0)
    clip_top = max(rect.top(), cut) - top
    painter.save()
    painter.translate(rect.left(), top)
    doc.drawContents(painter, QRectF(0, clip_top, rect.width(), height - clip_top))
    painter.restore()
    return True


class CaptionView(QWidget):
    """Draws the newest caption lines anchored to the bottom, like Windows Live Captions."""

    def __init__(self, model: CaptionModel | StudyFeeds, parent=None):
        super().__init__(parent)
        self.model = model
        self.font_ = QFont("Microsoft JhengHei UI", 24)
        self.final_color = QColor(32, 32, 32)
        self.partial_color = QColor(128, 128, 128)
        self.placeholder = ""
        self.placeholder_color = QColor(140, 140, 140)
        model.changed.connect(self.update)
        self.setMinimumHeight(120)

    def set_style(self, font: QFont, final_color: QColor, partial_color: QColor) -> None:
        self.font_ = font
        self.final_color = final_color
        self.partial_color = partial_color
        self.update()

    def set_placeholder(self, text: str) -> None:
        self.placeholder = text
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        margin = 20
        rect = self.rect().adjusted(margin, margin, -margin, -margin)
        # The newest lines, anchored to the bottom; as many as the page's height fits.
        if not draw_captions(painter, self.model, QRectF(rect), self.font_, self.final_color, self.partial_color) \
                and self.placeholder:
            painter.setPen(self.placeholder_color)
            f = QFont(self.font_)
            f.setPointSizeF(max(11.0, self.font_.pointSizeF() * 0.6))
            painter.setFont(f)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.placeholder)
