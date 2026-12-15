"""
Splash animation — Scheme C "Minimal Stroke" via QPainter.

Pure QPainter implementation (no QWebEngineView needed):
  • Modern thick-rounded geometric "Q" drawn as a stroke (stroke-dash progress)
  • "uill" wordmark letters fade in with a staggered delay
  • underline sweep under the wordmark
  • thin progress bar at the bottom (faux "loading" feedback)
  • brief glow pulse after the Q finishes drawing
  • short fade-out at the end

Total duration ≈ 2.3 s. Click anywhere to skip.
Timeline is self-contained — each animation track (Q draw, glow,
letters, underline, progress bar, fade) is driven directly from
elapsed time in paintEvent, so everything stays in sync.
"""

import math
import time

from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPointF, QRectF
from PyQt6.QtGui import (
    QPainter, QPen, QColor, QPainterPath, QBrush,
    QFont, QGuiApplication, QLinearGradient,
)
from PyQt6.QtWidgets import QWidget


# ---------------------------------------------------------------------------
# Brand color shared with app
# ---------------------------------------------------------------------------
BRAND = QColor(223, 111, 42)       # #DF6F2A
BRAND_GLOW = QColor(223, 111, 42)  # same color, alpha adjusted per frame
MUTED_TEXT = QColor(153, 153, 153)
BG_DARK = QColor(18, 18, 26, 0)    # fully transparent (WA_TranslucentBackground)


# ---------------------------------------------------------------------------
# Timeline constants (all in ms)
# ---------------------------------------------------------------------------
# 0 ms -> Q starts drawing
DRAW_Q_MS       = 1100   # 1.1 s: Q stroke duration
GLOW_PULSE_MS   = 200    # starts at end of draw, short glow pulse

# Letters fade-in (staggered)
LETTER_START_MS   = 900  # first letter (u) begins fade
LETTER_STAGGER_MS = 150  # each next letter offset
LETTER_FADE_MS    = 420  # single letter fade length

# Underline sweep under "uill"
UNDERLINE_START_MS = 1200
UNDERLINE_MS       = 420

# Progress bar fill (0 → 1)
BAR_FILL_MS = 1800

# When to start fading out (after everything else is done)
HOLD_UNTIL_MS = 1900
FADE_MS       = 300

TOTAL_DURATION = HOLD_UNTIL_MS + FADE_MS + 150  # safety margin

LETTERS = ("u", "i", "l", "l")


class SplashWindow(QWidget):
    """Transparent frameless splash window for Scheme C animation."""

    finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(480, 360)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        screen = QGuiApplication.primaryScreen().geometry()
        self.move(
            (screen.width() - self.width()) // 2,
            (screen.height() - self.height()) // 2,
        )

        # Build the modern geometric Q (thick-rounded, circle + tail)
        # Designed in a 100x100 path-coordinate system.
        self._q_path = self._build_modern_q_path()
        self._q_path_length = self._q_path.length()

        # Animation state (updated per tick)
        self._start_time = 0
        self._elapsed    = 0
        self._opacity    = 1.0
        self._stopped    = False

        # 60 fps timer
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self._on_tick)

    # ------------------------------------------------------------------
    # Path builders
    # ------------------------------------------------------------------
    @staticmethod
    def _build_modern_q_path() -> QPainterPath:
        """Geometric modern Q with rounded corners.

        Circle centered at (50, 46) radius 32,
        plus a diagonal tail from bottom-right down-right.
        """
        path = QPainterPath()
        cx, cy, r = 50.0, 46.0, 32.0

        # Top (12 o'clock)
        x0, y0 = cx, cy - r

        # Top-right quadrant
        path.moveTo(x0, y0)
        path.cubicTo(cx + r * 0.55, cy - r,
                     cx + r,        cy - r * 0.55,
                     cx + r,        cy)
        # Bottom-right quadrant
        path.cubicTo(cx + r,        cy + r * 0.55,
                     cx + r * 0.55, cy + r,
                     cx,            cy + r)
        # Bottom-left quadrant
        path.cubicTo(cx - r * 0.55, cy + r,
                     cx - r,        cy + r * 0.55,
                     cx - r,        cy)
        # Top-left quadrant (back to start)
        path.cubicTo(cx - r,        cy - r * 0.55,
                     cx - r * 0.55, cy - r,
                     cx,            cy - r)
        path.closeSubpath()

        # Diagonal tail (from inside the circle's lower-right to outside)
        tail_start_x = cx + r * 0.42
        tail_start_y = cy + r * 0.62
        tail_end_x   = cx + r * 1.12
        tail_end_y   = cy + r * 1.32

        # Use a short line + a tiny curve at the end for "sweep" feel
        path.moveTo(tail_start_x, tail_start_y)
        path.cubicTo(tail_start_x + 4, tail_start_y + 6,
                     tail_end_x   - 4, tail_end_y   - 2,
                     tail_end_x,       tail_end_y)
        return path

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self):
        self._start_time = self._current_ms()
        self._anim_timer.start()

    @staticmethod
    def _current_ms() -> int:
        return int(time.time() * 1000)

    def _on_tick(self):
        if self._stopped:
            return
        self._elapsed = self._current_ms() - self._start_time

        # Compute fade (global opacity)
        if self._elapsed <= HOLD_UNTIL_MS:
            self._opacity = 1.0
        elif self._elapsed <= HOLD_UNTIL_MS + FADE_MS:
            t = (self._elapsed - HOLD_UNTIL_MS) / FADE_MS
            self._opacity = max(0.0, 1.0 - self._ease_out(t))
        else:
            self._opacity = 0.0
            self._stopped = True
            self._anim_timer.stop()
            self._on_finish()
            return

        self.update()

    # ------------------------------------------------------------------
    # Timeline helpers — compute each track from elapsed
    # ------------------------------------------------------------------
    def _q_progress(self) -> float:
        """0→1 progress of Q stroke draw."""
        if self._elapsed >= DRAW_Q_MS:
            return 1.0
        t = self._elapsed / DRAW_Q_MS
        # strong ease-out (start fast, slow near the end) for modern feel
        return self._ease_out_cubic(t)

    def _glow_pulse(self) -> float:
        """0→1→0 glow intensity (single sine pulse)."""
        if self._elapsed < DRAW_Q_MS:
            return 0.0
        if self._elapsed >= DRAW_Q_MS + GLOW_PULSE_MS:
            return 0.0
        t = (self._elapsed - DRAW_Q_MS) / GLOW_PULSE_MS
        return math.sin(t * math.pi)

    def _letter_alpha(self, index: int) -> float:
        """Alpha of the nth letter (u/i/l/l). Staggered start."""
        start = LETTER_START_MS + index * LETTER_STAGGER_MS
        if self._elapsed < start:
            return 0.0
        t = (self._elapsed - start) / LETTER_FADE_MS
        if t >= 1.0:
            return 1.0
        return self._ease_out(t)

    def _underline_progress(self) -> float:
        """0→1 progress of the underline sweep."""
        if self._elapsed < UNDERLINE_START_MS:
            return 0.0
        t = (self._elapsed - UNDERLINE_START_MS) / UNDERLINE_MS
        if t >= 1.0:
            return 1.0
        return self._ease_out_cubic(t)

    def _bar_progress(self) -> float:
        """0→1 progress of the bottom loading bar."""
        if self._elapsed >= BAR_FILL_MS:
            return 1.0
        t = self._elapsed / BAR_FILL_MS
        return self._ease_in_out(t)

    # ------------------------------------------------------------------
    # Easing
    # ------------------------------------------------------------------
    @staticmethod
    def _ease_out(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return 1 - (1 - t) * (1 - t)

    @staticmethod
    def _ease_out_cubic(t: float) -> float:
        t = max(0.0, min(1.0, t))
        return 1 - math.pow(1 - t, 3)

    @staticmethod
    def _ease_in_out(t: float) -> float:
        t = max(0.0, min(1.0, t))
        if t < 0.5:
            return 4 * t * t * t
        return 1 - math.pow(-2 * t + 2, 3) / 2

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setOpacity(self._opacity)
        # transparent background fill
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))

        # ---- Layout constants (widget coords) ----
        w, h = self.width(), self.height()

        # Q + uill combined group: we want the whole group centered in widget.
        # Draw the Q at a known scale, then append the wordmark after the tail.
        q_scale = 2.55                 # bigger & bolder
        # Offset chosen so group (Q + 6-px gap + "uill" wordmark) is centered
        offset_x = 36                  # left padding of group within widget
        offset_y = (h - 100 * q_scale) // 2 - 4

        # Compute letter positions for widget-level drawText after we restore
        # from the Q scale transform.
        q_right_world_x = offset_x + 100 * q_scale   # right edge of 100-unit box

        # Small visual overlap so Q tail and letters look connected
        wordmark_gap = -q_scale * 6    # negative = slight overlap over tail
        uill_x_left = q_right_world_x + wordmark_gap

        # Baseline so letters sit roughly at the vertical middle of Q
        wordmark_font_size = 36
        baseline_y = offset_y + 58 * q_scale  # ~center of Q (Q cy is 46)
        letter_spacing = 4

        # ---- Draw the Q (with progress) ----
        painter.save()
        painter.translate(offset_x, offset_y)
        painter.scale(q_scale, q_scale)

        glow = self._glow_pulse()
        base_pen_width = 6.0 / q_scale
        extra_pen = (glow * 2.2) / q_scale

        if glow > 0:
            # ---- Glow layer (outer, soft) ----
            glow_rgb = BRAND_GLOW
            glow_alpha = max(0, min(1.0, glow * 0.55))
            glow_pen = QPen(QColor(glow_rgb.red(), glow_rgb.green(), glow_rgb.blue(),
                                   int(255 * glow_alpha)))
            glow_pen.setWidthF(base_pen_width + extra_pen + 6.0 / q_scale)
            glow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            glow_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(glow_pen)
            self._draw_path_progress(painter, self._q_progress())

        # Main stroke
        pen = QPen(BRAND)
        pen.setWidthF(base_pen_width + extra_pen)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        self._draw_path_progress(painter, self._q_progress())

        painter.restore()

        # ---- Draw "uill" letters (staggered fade) ----
        font = QFont()
        font.setFamilies(["Segoe UI", "Inter", "PingFang SC",
                          "Microsoft YaHei UI", "system-ui"])
        font.setPixelSize(wordmark_font_size)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()

        cursor_x = uill_x_left
        for i, ch in enumerate(LETTERS):
            alpha = self._letter_alpha(i)
            if alpha <= 0.002:
                cursor_x += fm.horizontalAdvance(ch) + letter_spacing
                continue
            col = QColor(BRAND.red(), BRAND.green(), BRAND.blue(), int(255 * alpha))
            painter.setPen(col)
            # vertical anchor: drawText with QRectF + AlignVCenter so baseline_y works
            ch_w = fm.horizontalAdvance(ch)
            box = QRectF(cursor_x, baseline_y - wordmark_font_size * 0.6,
                         ch_w, wordmark_font_size * 1.2)
            painter.drawText(box, Qt.AlignmentFlag.AlignLeft
                             | Qt.AlignmentFlag.AlignVCenter, ch)
            cursor_x += ch_w + letter_spacing

        # Total wordmark width (for underline sizing)
        wordmark_total_w = cursor_x - uill_x_left - letter_spacing

        # ---- Underline sweep under "uill" ----
        up = self._underline_progress()
        if up > 0:
            under_start_x = uill_x_left - 4
            under_end_x   = uill_x_left + wordmark_total_w + 4
            under_full    = under_end_x - under_start_x
            under_len     = under_full * up
            under_y       = baseline_y + 16

            # subtle thicker part + sharp trail
            pen_under = QPen(BRAND)
            pen_under.setWidthF(3.0)
            pen_under.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen_under)
            painter.drawLine(
                int(under_start_x), int(under_y),
                int(under_start_x + under_len), int(under_y),
            )

        # ---- Progress bar at bottom of widget ----
        bar_w = 240
        bar_x = (w - bar_w) // 2
        bar_y = h - 48
        bar_h = 3

        # Background track (very subtle)
        track_alpha = 90
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, track_alpha)))
        self._draw_rounded_rect(painter, bar_x, bar_y, bar_w, bar_h, 1.5)

        # Filled part
        bp = self._bar_progress()
        fill_w = max(0.0, bar_w * bp)
        if fill_w > 0:
            painter.setBrush(QBrush(BRAND))
            self._draw_rounded_rect(painter, bar_x, bar_y, fill_w, bar_h, 1.5)

        painter.end()

    # ------------------------------------------------------------------
    # Drawing helpers
    # ------------------------------------------------------------------
    def _draw_path_progress(self, painter: QPainter, progress: float):
        """Draw the Q path up to `progress` (0..1) of its total length."""
        if progress <= 0:
            return
        if progress >= 1.0:
            painter.drawPath(self._q_path)
            return
        total = self._q_path_length
        draw_len = progress * total
        step = max(1.0, total / 80.0)   # higher resolution for smooth curves

        partial = QPainterPath()
        current = 0.0
        first = True
        while current < draw_len:
            pct = self._q_path.percentAtLength(current)
            pt = self._q_path.pointAtPercent(pct)
            if first:
                partial.moveTo(pt)
                first = False
            else:
                partial.lineTo(pt)
            current += step
        # final point exactly at draw_len
        pct_end = self._q_path.percentAtLength(draw_len)
        partial.lineTo(self._q_path.pointAtPercent(pct_end))
        painter.drawPath(partial)

    @staticmethod
    def _draw_rounded_rect(painter: QPainter, x, y, w, h, r):
        p = QPainterPath()
        p.addRoundedRect(QRectF(x, y, w, h), r, r)
        painter.drawPath(p)

    # ------------------------------------------------------------------
    # Interaction
    # ------------------------------------------------------------------
    def mousePressEvent(self, event):
        # Click anywhere to skip (graceful fade-out then close)
        if self._stopped:
            return
        self._stopped = True
        self._anim_timer.stop()
        self._on_finish()

    def _on_finish(self):
        self.finished.emit()
        self.close()
