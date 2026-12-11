# examples/demo_pyside_lab.py
from datetime import datetime
import random

from PySide6.QtCore import Qt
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
        "padding: 6px 12px; }"
        "QPushButton:hover { background: #e8eef5; }"
        "QPushButton:disabled { color: #9aa5b1; background: #edf1f5; }"
        "QPlainTextEdit { background: #ffffff; border: 1px solid #cfd8e3; border-radius: 4px; }"
    ),
    "dark": (
        "QMainWindow, QWidget { background: #1c2128; color: #e6edf3; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #373e47; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #2d333b; border: 1px solid #444c56; border-radius: 4px; "
        "padding: 6px 12px; color: #e6edf3; }"
        "QPushButton:hover { background: #373e47; }"
        "QPushButton:disabled { color: #636e7b; background: #22272e; }"
        "QPlainTextEdit { background: #14181d; border: 1px solid #373e47; border-radius: 4px; }"
    ),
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
# 2. Temperature Panel UI Tonic (Throttled telemetry via ttStoreCollector)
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

            limit_row = QHBoxLayout()
            self.lbl_limit = QLabel("Alarm limit: 65 C", self)
            self.sld_limit = QSlider(Qt.Orientation.Horizontal, self)
            self.sld_limit.setRange(35, 90)
            self.sld_limit.setValue(65)

            limit_row.addWidget(self.lbl_limit)
            limit_row.addWidget(self.sld_limit)

            layout.addLayout(top_row)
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

        # Pull sensor stream at 4 Hz with a 20-sample sliding window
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
# 3. Batch Process Panel UI Tonic (State-driven buttons & non-blocking timer)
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

    # --- State: IDLE ---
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

    # --- State: RUNNING ---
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

    # --- State: PAUSED ---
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
# 4. Main Window Tonic (Hosts child views, theme toggle & safe close guard)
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
            self.setWindowTitle("TaskTonic v0.3 - PySide6 Lab Demo")
            self.resize(520, 480)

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
        self.theme = "light"
        self._close_timer = None

    def ttse__on_start(self):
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

        # FIFO: runs after child panels completed startup and initial sync
        self._tts__present()

    def _tts__present(self):
        self._append_log("Lab UI ready. Start a batch to watch the reactor heat up.")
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
        self.view.setUpdatesEnabled(True)

    def ttqt__btn_quit__clicked(self):
        # Route Quit button through the same close guard as the window 'X'
        self.view.close()

    # --- Non-blocking close guard when a batch is active ---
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
# 5. Application Formula
# =============================================================================
class LabDemoApp(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "PYSIDE LAB DEMO",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        SensorSimulator(name="SensorSim")
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    LabDemoApp.brew().sparkle()