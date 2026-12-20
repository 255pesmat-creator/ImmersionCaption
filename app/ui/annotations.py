"""Optional text above spans of source captions. Scripts and settings come from packs."""
from collections import OrderedDict

from PySide6.QtCore import QSizeF, QPointF
from PySide6.QtGui import QFont, QFontInfo, QFontMetricsF, QPyTextObject, QTextCursor, QTextFormat

from ..config import cfg
from ..immersion.languages import MODULES, resolve
from .async_utils import run_async


def options(module):
    saved = cfg.get(cfg.annotations)
    result = {}
    for field, spec in module.caption_readings.items():
        if field == "title":
            continue
        _, default, *args = spec
        value = saved.get(f"{module.code}.{field}", default)
        if type(value) is not type(default):
            value = default
        if type(default) is int:
            value = min(args[1], max(args[0], value))
        elif isinstance(default, str) and value not in args[0]:
            value = default
        result[field] = value
    return result


def projected(line, spans):
    """Map original spans through substitutions, omitting replaced source words."""
    replacements = tuple(zip(getattr(line, "spans", ()), getattr(line, "picks", ())))
    for start, end, label in spans:
        shift = 0
        for (_, displayed_end), pick in replacements:
            if pick.token.end <= start:
                shift = displayed_end - pick.token.end
            elif pick.token.start < end:
                break
        else:
            yield start + shift, end + shift, label


class AnnotationCache:
    """Only analyze visible lines. Coalesce revisions while the worker is busy."""
    def __init__(self, workspace):
        self.owner = workspace
        self.cache = OrderedDict()
        self.jobs = {}
        self.busy = False

    def begin(self):
        self.jobs.clear()
        self.enabled = {}
        for module in MODULES.values():
            if getattr(module, "caption_readings", None):
                values = options(module)
                if values["enabled"] or values.get("variant"):
                    self.enabled[module.code] = values

    def spans(self, line, feed):
        if not self.enabled:
            return ()
        text = getattr(line, "source", "") or line
        language = getattr(text, "language", None) or self.owner.page.profile
        module = resolve(language, text)
        if not module or module.code not in self.enabled:
            return ()
        values = self.enabled[module.code]
        variant = values.get("variant", False)
        ruby = values["enabled"] and feed in module.caption_readings["feeds"][2][values["feeds"]]
        if not ruby and not variant:
            return ()
        script = module.caption_variant.script if variant else values["script"]
        key = module.code, str(text), script, variant
        if key not in self.cache:
            self.jobs[key] = module
            return ()
        self.cache.move_to_end(key)
        spans, substitutions = self.cache[key]
        if not ruby:
            spans = ()
        if hasattr(module, "annotated_words"):
            hidden = cfg.get(cfg.exclusions).get(module.code, {})
            spans = ((a, b, label) for a, b, label, keys in spans
                     if not any(hidden.get(k, 0) & 2 for k in keys))
        rows = [(a, b, label, values["size"], values["opacity"])
                for a, b, label in projected(line, spans)]
        # Scale zero paints a substitute in place, with no extra reading row.
        rows.extend((a, b, label, 0, 100) for a, b, label in projected(line, substitutions))
        return sorted(rows)

    def submit(self):
        if self.busy or not self.jobs:
            return
        jobs, self.jobs = self.jobs, {}
        self.busy = True

        def calculate():
            return {key: (getattr(module, "annotated_words", module.annotate)(key[1], key[2]),
                          module.caption_variant.spans(key[1]) if key[3] else ())
                    for key, module in jobs.items()}

        def done(results):
            self.busy = False
            self.cache.update(results)
            while len(self.cache) > 64:
                self.cache.popitem(last=False)
            self.owner.draw()

        run_async(calculate, done, self.owner, lambda _: done(dict.fromkeys(jobs, ((), ()))))


OBJECT = int(QTextFormat.UserObject) + 1
BASE = int(QTextFormat.UserProperty)
LABEL, SCALE, OPACITY = BASE + 1, BASE + 2, BASE + 3


def paint_emphasis(painter, font, value, x, baseline, width):
    """Enlarge the glyphs within their existing advance, without reflowing the line."""
    if width <= 0 or not value:
        return
    face = QFont(font)
    px = max(1, QFontInfo(font).pixelSize())
    face.setPixelSize(px + max(1, round(px * .06)))
    face.setWeight(QFont.Bold)
    advance = QFontMetricsF(face).horizontalAdvance(value)
    if not advance:
        return
    painter.save()
    painter.setFont(face)
    painter.translate(x + width / 2, baseline)
    painter.scale(min(1., width / advance), 1.)
    painter.drawText(QPointF(-advance / 2, 0), value)
    painter.restore()


class ReadingObject(QPyTextObject):
    """One inline object per annotated run, so a line wrap keeps the pair together."""
    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        browser.document().documentLayout().registerHandler(OBJECT, self)
        self.offsets = {}

    def metrics(self, fmt):
        font = fmt.toCharFormat().font()
        small = QFont(font)
        small.setWeight(QFont.Normal)
        small.setPixelSize(max(8, round(QFontInfo(font).pixelSize() * fmt.property(SCALE) / 100)))
        base = QFontMetricsF(font)
        top = QFontMetricsF(small)
        return font, small, base, top

    def intrinsicSize(self, doc, pos, fmt):
        _, _, base, top = self.metrics(fmt)
        if not fmt.property(SCALE):
            return QSizeF(base.horizontalAdvance(fmt.property(LABEL)), base.ascent())
        width = max(base.horizontalAdvance(fmt.property(BASE)), top.horizontalAdvance(fmt.property(LABEL))+2)
        return QSizeF(width, top.height() + base.ascent())

    def drawObject(self, painter, rect, doc, pos, fmt):
        font, small, base, top = self.metrics(fmt)
        painter.save()
        painter.setPen(fmt.foreground().color())
        layers = [(BASE, font, base, rect.bottom())]
        if fmt.property(SCALE):
            layers.append((LABEL, small, top, rect.top()+top.ascent()))
        for key, face, metrics, y in layers:
            if key == LABEL:
                painter.setOpacity(fmt.property(OPACITY)/100)
            painter.setFont(face)
            value = fmt.property(key if fmt.property(SCALE) else LABEL)
            if key == BASE and any(a <= pos < b for a, b, _ in self.browser.emphasis):
                paint_emphasis(painter, face, value, rect.left(), y, rect.width())
            else:
                painter.drawText(QPointF(rect.center().x()-metrics.horizontalAdvance(value)/2, y), value)
        painter.restore()

    def apply(self, rows):
        self.offsets.clear()
        doc = self.browser.document()
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        for row, spans in reversed(list(enumerate(rows))):
            if not spans:
                continue
            block = doc.findBlockByNumber(row)
            text = block.text()
            offsets = self.offsets[row] = []
            shift = 0
            for a, b, *_ in spans:
                offsets.append((a-shift, b-a-1))
                shift += b-a-1
            for a, b, label, scale, opacity in reversed(spans):
                start = block.position() + len(text[:a].encode("utf-16-le"))//2
                end = start + len(text[a:b].encode("utf-16-le"))//2
                if end <= start:
                    continue
                cursor.setPosition(start)
                cursor.setPosition(end, QTextCursor.KeepAnchor)
                fmt = cursor.charFormat()
                fmt.setObjectType(OBJECT)
                for key, value in ((BASE, text[a:b]), (LABEL, label), (SCALE, scale), (OPACITY, opacity)):
                    fmt.setProperty(key, value)
                cursor.insertText("\ufffc", fmt)
        cursor.endEditBlock()
