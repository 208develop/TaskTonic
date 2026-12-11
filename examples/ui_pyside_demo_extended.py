# examples/demo_pyside_lab_2.py
from collections import deque
from datetime import datetime
import random

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerRepeat,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst, ttPysideTonic


THEMES = {
    "light": (
        "QMainWindow, QWidget { background: #f4f6f8; color: #1d242b; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #cfd8e3; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #ffffff; border: 1px solid #b8c4d0; border-radius: 4px; "
        "padding: 5px 10px; }"
        "QPushButton:hover { background: #e8eef5; }"
        "QPushButton:checked { background: #2b6cb0; color: #ffffff; border-color: #2b6cb0; }"
        "QPushButton:disabled { color: #9aa5b1; background: #edf1f5; }"
        "QPlainTextEdit { background: #ffffff; border: 1px solid #cfd8e3; border-radius: 4px; }"
    ),
    "dark": (
        "QMainWindow, QWidget { background: #1c2128; color: #e6edf3; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #373e47; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #2d333b; border: 1px solid #444c56; border-radius: 4px; "
        "padding: 5px 10px; color: #e6edf3; }"
        "QPushButton:hover { background: #373e47; }"
        "QPushButton:checked { background: #3182ce; color: #ffffff; border-color: #63b3ed; }"
        "QPushButton:disabled { color: #636e7b; background: #22272e; }"
        "QPlainTextEdit { background: #14181d; border: 1px solid #373e47; border-radius: 4px; }"
    ),
}

GRAPH_PALETTES = {
    "light": {
        "bg": QColor("#ffffff"),
        "border": QColor("#cfd8e3"),
        "grid": QColor("#e2e8f0"),
        "axis_text": QColor("#4a5568"),
        "ok_band": QColor(47, 133, 90, 34),
        "alarm_band": QColor(201, 60, 55, 44),
        "temp_line": QColor("#1a6ed8"),
        "limit_line": QColor("#d97706"),
    },
    "dark": {
        "bg": QColor("#14181d"),
        "border": QColor("#373e47"),
        "grid": QColor("#2a313a"),
        "axis_text": QColor("#9aa5b1"),
        "ok_band": QColor(56, 161, 105, 42),
        "alarm_band": QColor(229, 62, 62, 56),
        "temp_line": QColor("#63b3ed"),
        "limit_line": QColor("#f6ad55"),
    },
}


# =============================================================================
# 1. Background Worker Tonic (Runs on its own Catalyst thread)
# =============================================================================
class SensorSimulator(ttTonic):
    """Simulates a 10 Hz temperature sensor on a dedicated background Catalyst."""

    _tt_flavor = {
        "catalyst": {
            "name": "SensorCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.batch_state_node = self.store.at("batch/state")
        self.current_temp = 24.0

    def ttse__on_start(self):
        self.temp_node.set(self.current_temp)
        ttTimerRepeat(seconds=0.1, name="sample")

    def ttse__on_tmr_sample(self):
        batch_state = self.batch_state_node.get(default="idle")
        if batch_state == "running":
            target = 78.0
            step = 0.65
        elif batch_state == "paused":
            target = 45.0
            step = 0.25
        else:
            target = 24.0
            step = 0.50

        delta = (target - self.current_temp) * 0.08
        noise = random.uniform(-0.35, 0.35)
        self.current_temp = max(18.0, min(95.0, self.current_temp + delta + noise * step))
        self.temp_node.set(round(self.current_temp, 2))


# =============================================================================
# 2. Scrolling Temperature Graph UI Tonic (Custom QPainter + 3 Time Zoom Levels)
# =============================================================================
class _TrendCanvas(QWidget):
    """Thin paintable widget delegating rendering to its bound TemperatureGraphTonic."""

    zoom_step = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._paint_cb = None
        self.setMinimumHeight(155)
        self.setToolTip("Scroll mouse wheel to zoom time axis (15s / 45s / 120s)")

    def set_paint_callback(self, callback):
        self._paint_cb = callback

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_step.emit(1)
        elif delta < 0:
            self.zoom_step.emit(-1)
        event.accept()

    def paintEvent(self, event):
        if self._paint_cb is None:
            return
        painter = QPainter(self)
        try:
            self._paint_cb(painter, event.rect())
        finally:
            painter.end()


class TemperatureGraphTonic(ttPysideTonic):
    """
    Scrolling trend view plotting temperature and alarm-limit history over time.
    Newest values enter on the right and scroll smoothly to the left, with soft
    green/red background bands indicating historical alarm status and 3 zoom levels.
    """

    expected_widgets = {
        "canvas": _TrendCanvas,
        "btn_zoom_15": QPushButton,
        "btn_zoom_45": QPushButton,
        "btn_zoom_120": QPushButton,
    }

    Y_MIN = 15.0
    Y_MAX = 95.0
    MAX_WINDOW_SEC = 120.0

    class View(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 4, 0, 4)
            layout.setSpacing(4)

            header = QHBoxLayout()
            self.lbl_legend = QLabel("Trend: Temp (blue) | Alarm limit (amber)", self)
            self.btn_zoom_15 = QPushButton("15s", self)
            self.btn_zoom_45 = QPushButton("45s", self)
            self.btn_zoom_120 = QPushButton("120s", self)

            for btn in (self.btn_zoom_15, self.btn_zoom_45, self.btn_zoom_120):
                btn.setCheckable(True)
                btn.setFixedWidth(48)

            header.addWidget(self.lbl_legend)
            header.addStretch()
            header.addWidget(self.btn_zoom_15)
            header.addWidget(self.btn_zoom_45)
            header.addWidget(self.btn_zoom_120)

            self.canvas = _TrendCanvas(self)

            layout.addLayout(header)
            layout.addWidget(self.canvas)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.limit_node = self.store.at("sensor/limit")
        self.theme_node = self.store.at("ui/theme")

        # Stores (timestamp, temperature, alarm_limit) tuples covering > 120s at 10 Hz
        self.points = deque(maxlen=2500)
        self.window_sec = 15.0
        self.grid_step_sec = 5.0
        self.now_ts = 0.0
        self.last_temp = None
        self.alarm_limit = 65.0
        self.theme = "light"

    def ttse__on_start(self):
        self.now_ts = self.catalyst.now()
        init_limit = self.limit_node.get()
        if init_limit is not None:
            self.alarm_limit = float(init_limit)

        init_temp = self.temp_node.get()
        if init_temp is not None:
            self.last_temp = float(init_temp)
            self.points.append((self.now_ts, self.last_temp, self.alarm_limit))

        self.view.canvas.set_paint_callback(self._paint_canvas)

        # 20 FPS collector acts as both lock-free sample drainer and smooth scroll clock
        ttStoreCollector(
            self.temp_node,
            name="graph_feed",
            pulse=True,
            mode="periodic",
            interval=0.05,
            maxlen=50,
            drain=True,
            only_if_changed=False,
        )
        ttStoreWatch(self.limit_node, name="graph_limit", trigger_now=True)
        ttStoreWatch(self.theme_node, name="graph_theme", trigger_now=True)

        self.to_state("zoom_15")

    def ttse__on_finishing(self):
        if self.view_alive:
            self.view.canvas.set_paint_callback(None)

    # --- Zoom Level States (15s / 45s / 120s) ---
    def _apply_zoom(self, window_sec: float, grid_step_sec: float, active_btn: QPushButton):
        self.window_sec = window_sec
        self.grid_step_sec = grid_step_sec
        for btn in (
            self.view.btn_zoom_15,
            self.view.btn_zoom_45,
            self.view.btn_zoom_120,
        ):
            btn.setChecked(btn is active_btn)
        self.view.canvas.update()

    def ttse_zoom_15__on_enter(self):
        self._apply_zoom(15.0, 5.0, self.view.btn_zoom_15)

    def ttse_zoom_45__on_enter(self):
        self._apply_zoom(45.0, 15.0, self.view.btn_zoom_45)

    def ttse_zoom_120__on_enter(self):
        self._apply_zoom(120.0, 30.0, self.view.btn_zoom_120)

    def ttqt__btn_zoom_15__clicked(self):
        self.to_state("zoom_15")

    def ttqt__btn_zoom_45__clicked(self):
        self.to_state("zoom_45")

    def ttqt__btn_zoom_120__clicked(self):
        self.to_state("zoom_120")

    def ttqt_zoom_15__canvas__zoom_step(self, direction: int):
        if direction < 0:
            self.to_state("zoom_45")

    def ttqt_zoom_45__canvas__zoom_step(self, direction: int):
        if direction > 0:
            self.to_state("zoom_15")
        elif direction < 0:
            self.to_state("zoom_120")

    def ttqt_zoom_120__canvas__zoom_step(self, direction: int):
        if direction > 0:
            self.to_state("zoom_45")

    # --- Reactive Store Handlers ---
    def ttse__on_store_graph_theme(self, parcel: ttStoreParcel):
        if parcel.val in GRAPH_PALETTES:
            self.theme = parcel.val
            if self.view_alive:
                self.view.canvas.update()

    def ttse__on_store_graph_limit(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return
        new_limit = float(parcel.val)
        now = self.catalyst.now()
        self.now_ts = max(self.now_ts, now)

        # Record a sharp step in the limit trace so slider adjustments stay visible in history
        if self.last_temp is not None and new_limit != self.alarm_limit:
            self.points.append((self.now_ts, self.last_temp, self.alarm_limit))
            self.points.append((self.now_ts, self.last_temp, new_limit))

        self.alarm_limit = new_limit
        if self.view_alive:
            self.view.canvas.update()

    def ttse__on_store_graph_feed(self, parcel: ttStoreParcel):
        prev_now = self.now_ts
        self.now_ts = max(self.now_ts, parcel.timestamp)

        if parcel.count > 0 and parcel.samples:
            valid_samples = [float(v) for v in parcel.samples if v is not None]
            n = len(valid_samples)
            if n == 1:
                self.last_temp = valid_samples[0]
                self.points.append((self.now_ts, self.last_temp, self.alarm_limit))
            elif n > 1:
                span = max(0.0, self.now_ts - prev_now)
                for idx, val in enumerate(valid_samples, start=1):
                    ts = prev_now + (span * idx / n)
                    self.last_temp = val
                    self.points.append((ts, val, self.alarm_limit))

        self._prune_old_points()
        if self.view_alive:
            self.view.canvas.update()

    def _prune_old_points(self):
        # Keep one anchor point before the widest zoom edge so bands/lines reach the left border
        cutoff = self.now_ts - self.MAX_WINDOW_SEC - 2.0
        while len(self.points) > 2 and self.points[1][0] < cutoff:
            self.points.popleft()

    # --- Synchronous QPainter Renderer (Invoked by _TrendCanvas.paintEvent) ---
    def _paint_canvas(self, painter: QPainter, rect):
        palette = GRAPH_PALETTES.get(self.theme, GRAPH_PALETTES["light"])

        w = rect.width()
        h = rect.height()
        plot_left = 40.0
        plot_right = float(w - 10)
        plot_top = 10.0
        plot_bottom = float(h - 22)
        plot_w = plot_right - plot_left
        plot_h = plot_bottom - plot_top

        painter.fillRect(rect, palette["bg"])
        if plot_w <= 10.0 or plot_h <= 10.0:
            return

        t_right = self.now_ts
        t_left = t_right - self.window_sec

        def map_x(ts: float) -> float:
            ratio = (ts - t_left) / self.window_sec
            return plot_left + ratio * plot_w

        def map_y(val: float) -> float:
            clamped = max(self.Y_MIN, min(self.Y_MAX, val))
            ratio = (clamped - self.Y_MIN) / (self.Y_MAX - self.Y_MIN)
            return plot_bottom - ratio * plot_h

        plot_rect = QRectF(plot_left, plot_top, plot_w, plot_h)

        # 1. Alarm status background bands (merged runs for minimal paint calls)
        painter.save()
        painter.setClipRect(plot_rect)
        self._paint_alarm_bands(painter, palette, t_left, t_right, plot_top, plot_h, map_x)
        painter.restore()

        # 2. Grid lines & axis labels
        axis_font = QFont(painter.font())
        axis_font.setPointSize(8)
        painter.setFont(axis_font)

        grid_pen = QPen(palette["grid"], 1.0)
        text_pen = QPen(palette["axis_text"])

        for temp_tick in (30, 50, 70, 90):
            y_pos = map_y(float(temp_tick))
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(plot_left, y_pos), QPointF(plot_right, y_pos))
            painter.setPen(text_pen)
            painter.drawText(
                QRectF(0.0, y_pos - 8.0, plot_left - 5.0, 16.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{temp_tick}C",
            )

        step = self.grid_step_sec
        offset = 0.0
        while offset <= self.window_sec + 0.001:
            x_pos = map_x(t_right - offset)
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(x_pos, plot_top), QPointF(x_pos, plot_bottom))
            painter.setPen(text_pen)
            label = "now" if offset == 0.0 else f"-{int(offset)}s"
            align = Qt.AlignmentFlag.AlignRight if offset == 0.0 else Qt.AlignmentFlag.AlignHCenter
            lbl_x = x_pos - 44.0 if offset == 0.0 else x_pos - 22.0
            painter.drawText(
                QRectF(lbl_x, plot_bottom + 2.0, 44.0, 16.0),
                align | Qt.AlignmentFlag.AlignTop,
                label,
            )
            offset += step

        # 3. Alarm limit line & temperature curve (clipped to plot area)
        painter.save()
        painter.setClipRect(plot_rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._paint_curves(painter, palette, t_left, t_right, map_x, map_y)
        painter.restore()

        # 4. Crisp plot frame border
        painter.setPen(QPen(palette["border"], 1.0))
        painter.drawRect(plot_rect)

    def _paint_alarm_bands(self, painter, palette, t_left, t_right, plot_top, plot_h, map_x):
        if not self.points:
            return

        # Build visible (t_start, t_end, is_alarm) runs and merge adjacent identical states
        runs = []
        pts = self.points
        n = len(pts)

        for idx in range(n):
            ts0, temp0, lim0 = pts[idx]
            ts1 = pts[idx + 1][0] if idx + 1 < n else t_right
            if ts1 <= t_left or ts0 >= t_right:
                continue

            seg_start = max(ts0, t_left)
            seg_end = min(ts1, t_right)
            if seg_end <= seg_start:
                continue

            is_alarm = temp0 >= lim0
            if runs and runs[-1][2] == is_alarm and abs(runs[-1][1] - seg_start) < 1e-6:
                runs[-1][1] = seg_end
            else:
                runs.append([seg_start, seg_end, is_alarm])

        for seg_start, seg_end, is_alarm in runs:
            x0 = map_x(seg_start)
            x1 = map_x(seg_end)
            color = palette["alarm_band"] if is_alarm else palette["ok_band"]
            painter.fillRect(QRectF(x0, plot_top, max(1.0, x1 - x0), plot_h), color)

    def _paint_curves(self, painter, palette, t_left, t_right, map_x, map_y):
        limit_pen = QPen(palette["limit_line"], 1.6, Qt.PenStyle.DashLine)
        temp_pen = QPen(palette["temp_line"], 2.0)

        if not self.points:
            y_lim = map_y(self.alarm_limit)
            painter.setPen(limit_pen)
            painter.drawLine(QPointF(map_x(t_left), y_lim), QPointF(map_x(t_right), y_lim))
            return

        temp_path = QPainterPath()
        limit_path = QPainterPath()
        started = False

        # Find first index at or just before t_left for continuous edge entry
        pts = self.points
        start_idx = 0
        for idx, pt in enumerate(pts):
            if pt[0] >= t_left:
                start_idx = max(0, idx - 1)
                break
        else:
            start_idx = len(pts) - 1

        last_pt = None
        for idx in range(start_idx, len(pts)):
            ts, temp_val, lim_val = pts[idx]
            x = map_x(ts)
            y_t = map_y(temp_val)
            y_l = map_y(lim_val)

            if not started:
                temp_path.moveTo(x, y_t)
                limit_path.moveTo(x, y_l)
                started = True
            else:
                temp_path.lineTo(x, y_t)
                limit_path.lineTo(x, y_l)
            last_pt = (ts, temp_val, lim_val)

        # Extend current values smoothly to the right edge ('now')
        if started and last_pt is not None and last_pt[0] < t_right:
            x_now = map_x(t_right)
            temp_path.lineTo(x_now, map_y(last_pt[1]))
            limit_path.lineTo(x_now, map_y(self.alarm_limit))

        painter.setPen(limit_pen)
        painter.drawPath(limit_path)

        painter.setPen(temp_pen)
        painter.drawPath(temp_path)

        # Highlight newest measurement on the right edge
        if last_pt is not None:
            x_dot = map_x(t_right)
            y_dot = map_y(last_pt[1])
            painter.setBrush(palette["temp_line"])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(x_dot, y_dot), 3.5, 3.5)


# =============================================================================
# 3. Temperature Panel UI Tonic (Hosts live stats, scrolling graph & alarm slider)
# =============================================================================
class TemperaturePanelTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_temp": QLabel,
        "lbl_avg": QLabel,
        "lbl_alarm": QLabel,
        "lbl_limit": QLabel,
        "sld_limit": QSlider,
    }

    class View(QGroupBox):
        def __init__(self, parent=None):
            super().__init__("Live Reactor Telemetry (Background Catalyst)", parent)
            layout = QVBoxLayout(self)

            top_row = QHBoxLayout()
            self.lbl_temp = QLabel("Temp: --.- C", self)
            self.lbl_avg = QLabel("Avg (20): --.- C", self)
            self.lbl_alarm = QLabel("OK", self)
            self.lbl_alarm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_alarm.setFixedWidth(110)

            top_row.addWidget(self.lbl_temp)
            top_row.addWidget(self.lbl_avg)
            top_row.addStretch()
            top_row.addWidget(self.lbl_alarm)

            # Nested child UI Tonic view directly under the temperature row
            self.temp_graph = TemperatureGraphTonic.get_view(self, name="TempGraph")

            limit_row = QHBoxLayout()
            self.lbl_limit = QLabel("Alarm limit: 65 C", self)
            self.sld_limit = QSlider(Qt.Orientation.Horizontal, self)
            self.sld_limit.setRange(35, 90)
            self.sld_limit.setValue(65)

            limit_row.addWidget(self.lbl_limit)
            limit_row.addWidget(self.sld_limit)

            layout.addLayout(top_row)
            layout.addWidget(self.temp_graph)
            layout.addLayout(limit_row)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.limit_node = self.store.at("sensor/limit")
        self.log_node = self.store.at("log/event")
        self.alarm_limit = 65.0
        self.last_temp = 24.0
        self.in_alarm = False

    def ttse__on_start(self):
        self.alarm_limit = float(self.view.sld_limit.value())
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

        # Pull sensor stream at 4 Hz with a 20-sample sliding window for numeric readouts
        ttStoreCollector(
            self.temp_node,
            name="temp_feed",
            pulse=True,
            mode="periodic",
            interval=0.25,
            maxlen=20,
            drain=False,
            only_if_changed=True,
            trigger_now=True,
        )

    def ttqt__sld_limit__valueChanged(self, value: int):
        self.alarm_limit = float(value)
        self.view.lbl_limit.setText(f"Alarm limit: {value} C")
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

    def ttse__on_store_temp_feed(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return

        self.last_temp = float(parcel.val)
        avg_val = parcel.avg(window=20)
        if avg_val is None:
            avg_val = self.last_temp

        self.view.lbl_temp.setText(f"Temp: {self.last_temp:5.1f} C")
        self.view.lbl_avg.setText(f"Avg (20): {avg_val:5.1f} C")
        self._update_alarm_badge()

    def _update_alarm_badge(self):
        is_high = self.last_temp >= self.alarm_limit
        if is_high:
            self.view.lbl_alarm.setText("OVER LIMIT")
            self.view.lbl_alarm.setStyleSheet(
                "background: #c93c37; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 4px 8px;"
            )
            if not self.in_alarm:
                self.in_alarm = True
                self.log_node.set(
                    f"ALARM: Temperature {self.last_temp:.1f} C exceeded "
                    f"limit {self.alarm_limit:.0f} C"
                )
        else:
            self.view.lbl_alarm.setText("NORMAL")
            self.view.lbl_alarm.setStyleSheet(
                "background: #2f855a; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 4px 8px;"
            )
            if self.in_alarm:
                self.in_alarm = False
                self.log_node.set(
                    f"Temperature returned to normal ({self.last_temp:.1f} C)"
                )


# =============================================================================
# 4. Batch Process Panel UI Tonic (State-driven buttons & non-blocking timer)
# =============================================================================
class BatchPanelTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_state": QLabel,
        "progress_bar": QProgressBar,
        "btn_start": QPushButton,
        "btn_pause": QPushButton,
        "btn_stop": QPushButton,
    }

    class View(QGroupBox):
        def __init__(self, parent=None):
            super().__init__("Batch Brewer (State Machine)", parent)
            layout = QVBoxLayout(self)

            self.lbl_state = QLabel("State: IDLE", self)
            self.progress_bar = QProgressBar(self)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)

            btn_row = QHBoxLayout()
            self.btn_start = QPushButton("Start Batch", self)
            self.btn_pause = QPushButton("Pause", self)
            self.btn_stop = QPushButton("Stop", self)

            btn_row.addWidget(self.btn_start)
            btn_row.addWidget(self.btn_pause)
            btn_row.addWidget(self.btn_stop)

            layout.addWidget(self.lbl_state)
            layout.addWidget(self.progress_bar)
            layout.addLayout(btn_row)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.state_node = self.store.at("batch/state")
        self.log_node = self.store.at("log/event")
        self.progress = 0

    def ttse__on_start(self):
        ttTimerRepeat(seconds=0.1, name="tick")
        self.to_state("idle")

    def ttse_idle__on_enter(self):
        self.progress = 0
        self.view.progress_bar.setValue(0)
        self.view.lbl_state.setText("State: IDLE")
        self.view.btn_start.setText("Start Batch")
        self.view.btn_start.setEnabled(True)
        self.view.btn_pause.setEnabled(False)
        self.view.btn_stop.setEnabled(False)
        self.state_node.set("idle")

    def ttqt_idle__btn_start__clicked(self):
        self.log_node.set("Batch started")
        self.to_state("running")

    def ttse_running__on_enter(self):
        self.view.lbl_state.setText("State: RUNNING")
        self.view.btn_start.setEnabled(False)
        self.view.btn_pause.setEnabled(True)
        self.view.btn_stop.setEnabled(True)
        self.state_node.set("running")

    def ttse_running__on_tmr_tick(self):
        self.progress += 2
        if self.progress >= 100:
            self.view.progress_bar.setValue(100)
            self.log_node.set("Batch completed successfully (100%)")
            self.to_state("idle")
            return

        self.view.progress_bar.setValue(self.progress)

    def ttqt_running__btn_pause__clicked(self):
        self.log_node.set(f"Batch paused at {self.progress}%")
        self.to_state("paused")

    def ttqt_running__btn_stop__clicked(self):
        self.log_node.set(f"Batch aborted at {self.progress}%")
        self.to_state("idle")

    def ttse_paused__on_enter(self):
        self.view.lbl_state.setText(f"State: PAUSED ({self.progress}%)")
        self.view.btn_start.setText("Resume")
        self.view.btn_start.setEnabled(True)
        self.view.btn_pause.setEnabled(False)
        self.view.btn_stop.setEnabled(True)
        self.state_node.set("paused")

    def ttqt_paused__btn_start__clicked(self):
        self.log_node.set("Batch resumed")
        self.to_state("running")

    def ttqt_paused__btn_stop__clicked(self):
        self.log_node.set("Paused batch reset to idle")
        self.to_state("idle")


# =============================================================================
# 5. Main Window Tonic (Hosts child views, theme toggle & safe close guard)
# =============================================================================
class MainWindowTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_warning": QLabel,
        "log_box": QPlainTextEdit,
        "btn_theme": QPushButton,
        "btn_quit": QPushButton,
    }

    class View(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("TaskTonic v0.3 - PySide6 Lab Demo 2 (Live Trend)")
            self.resize(580, 660)

            central = QWidget(self)
            layout = QVBoxLayout(central)

            self.lbl_warning = QLabel("", self)
            self.lbl_warning.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_warning.setStyleSheet(
                "background: #b7791f; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 6px;"
            )
            self.lbl_warning.hide()

            self.temp_panel = TemperaturePanelTonic.get_view(central, name="TempPanel")
            self.batch_panel = BatchPanelTonic.get_view(central, name="BatchPanel")

            self.log_box = QPlainTextEdit(self)
            self.log_box.setReadOnly(True)
            self.log_box.setMaximumBlockCount(200)

            footer = QHBoxLayout()
            self.btn_theme = QPushButton("Switch to Dark Theme", self)
            self.btn_quit = QPushButton("Quit", self)
            footer.addWidget(self.btn_theme)
            footer.addStretch()
            footer.addWidget(self.btn_quit)

            layout.addWidget(self.lbl_warning)
            layout.addWidget(self.temp_panel)
            layout.addWidget(self.batch_panel)
            layout.addWidget(self.log_box)
            layout.addLayout(footer)

            self.setCentralWidget(central)
            self.setStyleSheet(THEMES["light"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.theme_node = self.store.at("ui/theme")
        self.theme = "light"
        self._close_timer = None

    def ttse__on_start(self):
        self.theme_node.set(self.theme)
        self.to_state("clean")

        ttStoreWatch(
            self.store.at("batch/state"),
            name="batch_state",
            trigger_now=True,
        )
        ttStoreWatch(
            self.store.at("log/event"),
            name="log_event",
            pulse=True,
        )

        self._tts__present()

    def _tts__present(self):
        self._append_log(
            "Lab UI ready. Start a batch, adjust the alarm slider, "
            "or zoom the trend (15s / 45s / 120s)."
        )
        self.view.show()

    def ttse__on_store_batch_state(self, parcel: ttStoreParcel):
        if parcel.val == "running":
            self.to_state("busy")
        else:
            self.to_state("clean")

    def ttse__on_store_log_event(self, parcel: ttStoreParcel):
        if parcel.val:
            self._append_log(str(parcel.val))

    def ttqt__btn_theme__clicked(self):
        if self.theme == "light":
            self.theme = "dark"
            self.view.btn_theme.setText("Switch to Light Theme")
        else:
            self.theme = "light"
            self.view.btn_theme.setText("Switch to Dark Theme")

        self.view.setUpdatesEnabled(False)
        self.view.setStyleSheet(THEMES[self.theme])
        self.theme_node.set(self.theme)
        self.view.setUpdatesEnabled(True)

    def ttqt__btn_quit__clicked(self):
        self.view.close()

    def ttse_clean__on_enter(self):
        self.view.lbl_warning.hide()

    def ttse_busy__on_enter(self):
        self.view.lbl_warning.hide()

    def ttse_busy__on_close_event(self):
        self._append_log("Close intercepted: batch is running.")
        self.to_state("confirm_close")

    def ttse_confirm_close__on_enter(self):
        self.view.lbl_warning.setText(
            "Batch is still running! Click Close again within 3s to force exit."
        )
        self.view.lbl_warning.show()
        self._close_timer = ttTimerSingleShot(seconds=3.0, name="close_timeout")

    def ttse_confirm_close__on_close_event(self):
        self.finish()

    def ttse_confirm_close__on_tmr_close_timeout(self):
        self.to_state("busy")

    def ttse_confirm_close__on_exit(self):
        if self._close_timer is not None:
            self._close_timer.stop()
            self._close_timer = None

    def _append_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.view.log_box.appendPlainText(f"[{ts}] {message}")


# =============================================================================
# 6. Application Formula
# =============================================================================
class LabDemo2App(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "PYSIDE LAB DEMO 2",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        SensorSimulator(name="SensorSim")
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    LabDemo2App.brew().sparkle()