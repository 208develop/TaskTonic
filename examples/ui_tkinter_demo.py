# examples/demo_tkinter_lab.py
from datetime import datetime
import random
import tkinter as tk
from tkinter import ttk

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
from TaskTonic.ttCraft.ttTkInter import ttTkinterCatalyst, ttTkinterTonic


THEMES = {
    "light": {
        "bg": "#f4f6f8",
        "fg": "#1d242b",
        "btn_bg": "#ffffff",
        "btn_active": "#e8eef5",
        "btn_disabled_fg": "#9aa5b1",
        "border": "#cfd8e3",
        "log_bg": "#ffffff",
        "log_fg": "#1d242b",
        "trough": "#dde4ec",
    },
    "dark": {
        "bg": "#1c2128",
        "fg": "#e6edf3",
        "btn_bg": "#2d333b",
        "btn_active": "#373e47",
        "btn_disabled_fg": "#636e7b",
        "border": "#373e47",
        "log_bg": "#14181d",
        "log_fg": "#e6edf3",
        "trough": "#2d333b",
    },
}


# =============================================================================
# 1. Background Worker Tonic (100% Identical to the PySide6 Demo)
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
class TemperaturePanelTonic(ttTkinterTonic):
    expected_widgets = {
        "lbl_temp": ttk.Label,
        "lbl_avg": ttk.Label,
        "lbl_alarm": tk.Label,
        "lbl_limit": ttk.Label,
        "sld_limit": tk.Scale,
    }

    class View(ttk.LabelFrame):
        def __init__(self, parent=None):
            super().__init__(
                parent,
                text="Live Reactor Telemetry (Background Catalyst)",
                padding=10,
            )
            top_row = ttk.Frame(self)
            top_row.pack(fill="x", pady=(0, 8))

            self.lbl_temp = ttk.Label(top_row, text="Temp: --.- C")
            self.lbl_temp.pack(side="left", padx=(0, 14))

            self.lbl_avg = ttk.Label(top_row, text="Avg (20): --.- C")
            self.lbl_avg.pack(side="left")

            self.lbl_alarm = tk.Label(
                top_row,
                text="NORMAL",
                width=12,
                font=("TkDefaultFont", 9, "bold"),
                pady=3,
            )
            self.lbl_alarm.pack(side="right")

            limit_row = ttk.Frame(self)
            limit_row.pack(fill="x")

            self.lbl_limit = ttk.Label(limit_row, text="Alarm limit: 65 C", width=18)
            self.lbl_limit.pack(side="left")

            self.sld_limit = tk.Scale(
                limit_row,
                from_=35,
                to=90,
                orient="horizontal",
                showvalue=False,
                highlightthickness=0,
            )
            self.sld_limit.set(65)
            self.sld_limit.pack(side="left", fill="x", expand=True)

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
        self.alarm_limit = float(self.view.sld_limit.get())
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

    def tttk__sld_limit__command(self, value: str):
        limit_int = int(round(float(value)))
        self.alarm_limit = float(limit_int)
        self.view.lbl_limit.configure(text=f"Alarm limit: {limit_int} C")
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

    def ttse__on_store_temp_feed(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return

        self.last_temp = float(parcel.val)
        avg_val = parcel.avg(window=20)
        if avg_val is None:
            avg_val = self.last_temp

        self.view.lbl_temp.configure(text=f"Temp: {self.last_temp:5.1f} C")
        self.view.lbl_avg.configure(text=f"Avg (20): {avg_val:5.1f} C")
        self._update_alarm_badge()

    def _update_alarm_badge(self):
        is_high = self.last_temp >= self.alarm_limit
        if is_high:
            self.view.lbl_alarm.configure(
                text="OVER LIMIT",
                bg="#c93c37",
                fg="#ffffff",
            )
            if not self.in_alarm:
                self.in_alarm = True
                self.log_node.set(
                    f"ALARM: Temperature {self.last_temp:.1f} C exceeded "
                    f"limit {self.alarm_limit:.0f} C"
                )
        else:
            self.view.lbl_alarm.configure(
                text="NORMAL",
                bg="#2f855a",
                fg="#ffffff",
            )
            if self.in_alarm:
                self.in_alarm = False
                self.log_node.set(
                    f"Temperature returned to normal ({self.last_temp:.1f} C)"
                )


# =============================================================================
# 3. Batch Process Panel UI Tonic (State-driven buttons & non-blocking timer)
# =============================================================================
class BatchPanelTonic(ttTkinterTonic):
    expected_widgets = {
        "lbl_state": ttk.Label,
        "progress_bar": ttk.Progressbar,
        "btn_start": ttk.Button,
        "btn_pause": ttk.Button,
        "btn_stop": ttk.Button,
    }

    class View(ttk.LabelFrame):
        def __init__(self, parent=None):
            super().__init__(parent, text="Batch Brewer (State Machine)", padding=10)

            self.lbl_state = ttk.Label(self, text="State: IDLE")
            self.lbl_state.pack(anchor="w", pady=(0, 6))

            self.progress_bar = ttk.Progressbar(
                self,
                orient="horizontal",
                mode="determinate",
                maximum=100,
                value=0,
            )
            self.progress_bar.pack(fill="x", pady=(0, 8))

            btn_row = ttk.Frame(self)
            btn_row.pack(fill="x")

            self.btn_start = ttk.Button(btn_row, text="Start Batch")
            self.btn_pause = ttk.Button(btn_row, text="Pause")
            self.btn_stop = ttk.Button(btn_row, text="Stop")

            self.btn_start.pack(side="left", expand=True, fill="x", padx=(0, 6))
            self.btn_pause.pack(side="left", expand=True, fill="x", padx=(0, 6))
            self.btn_stop.pack(side="left", expand=True, fill="x")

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
        self.view.progress_bar.configure(value=0)
        self.view.lbl_state.configure(text="State: IDLE")
        self.view.btn_start.configure(text="Start Batch", state="normal")
        self.view.btn_pause.configure(state="disabled")
        self.view.btn_stop.configure(state="disabled")
        self.state_node.set("idle")

    def tttk_idle__btn_start__command(self):
        self.log_node.set("Batch started")
        self.to_state("running")

    # --- State: RUNNING ---
    def ttse_running__on_enter(self):
        self.view.lbl_state.configure(text="State: RUNNING")
        self.view.btn_start.configure(state="disabled")
        self.view.btn_pause.configure(state="normal")
        self.view.btn_stop.configure(state="normal")
        self.state_node.set("running")

    def ttse_running__on_tmr_tick(self):
        self.progress += 2
        if self.progress >= 100:
            self.view.progress_bar.configure(value=100)
            self.log_node.set("Batch completed successfully (100%)")
            self.to_state("idle")
            return

        self.view.progress_bar.configure(value=self.progress)

    def tttk_running__btn_pause__command(self):
        self.log_node.set(f"Batch paused at {self.progress}%")
        self.to_state("paused")

    def tttk_running__btn_stop__command(self):
        self.log_node.set(f"Batch aborted at {self.progress}%")
        self.to_state("idle")

    # --- State: PAUSED ---
    def ttse_paused__on_enter(self):
        self.view.lbl_state.configure(text=f"State: PAUSED ({self.progress}%)")
        self.view.btn_start.configure(text="Resume", state="normal")
        self.view.btn_pause.configure(state="disabled")
        self.view.btn_stop.configure(state="normal")
        self.state_node.set("paused")

    def tttk_paused__btn_start__command(self):
        self.log_node.set("Batch resumed")
        self.to_state("running")

    def tttk_paused__btn_stop__command(self):
        self.log_node.set("Paused batch reset to idle")
        self.to_state("idle")


# =============================================================================
# 4. Main Window Tonic (Hosts child views, theme toggle & safe close guard)
# =============================================================================
class MainWindowTonic(ttTkinterTonic):
    expected_widgets = {
        "lbl_warning": tk.Label,
        "log_box": tk.Text,
        "btn_theme": ttk.Button,
        "btn_quit": ttk.Button,
    }

    class View(tk.Toplevel):
        def __init__(self, parent=None):
            super().__init__(parent)
            # Keep hidden during construction so _tts__present() shows the ready UI cleanly
            self.withdraw()
            self.title("TaskTonic v0.3 - Tkinter Lab Demo")
            self.geometry("540x500")
            self.minsize(480, 440)

            self.style = ttk.Style(self)
            self.style.theme_use("clam")

            self.container = ttk.Frame(self, padding=12)
            self.container.pack(fill="both", expand=True)

            self.lbl_warning = tk.Label(
                self.container,
                text="",
                bg="#b7791f",
                fg="#ffffff",
                font=("TkDefaultFont", 9, "bold"),
                pady=6,
            )

            self.temp_panel = TemperaturePanelTonic.get_view(
                self.container,
                name="TempPanel",
            )
            self.temp_panel.pack(fill="x", pady=(0, 10))

            self.batch_panel = BatchPanelTonic.get_view(
                self.container,
                name="BatchPanel",
            )
            self.batch_panel.pack(fill="x", pady=(0, 10))

            self.log_box = tk.Text(
                self.container,
                height=8,
                state="disabled",
                wrap="word",
                relief="solid",
                borderwidth=1,
            )
            self.log_box.pack(fill="both", expand=True, pady=(0, 10))

            footer = ttk.Frame(self.container)
            footer.pack(fill="x")

            self.btn_theme = ttk.Button(footer, text="Switch to Dark Theme")
            self.btn_theme.pack(side="left")

            self.btn_quit = ttk.Button(footer, text="Quit")
            self.btn_quit.pack(side="right")

            self.apply_theme("light")

        def apply_theme(self, theme_name: str):
            pal = THEMES[theme_name]
            self.configure(bg=pal["bg"])

            self.style.configure("TFrame", background=pal["bg"])
            self.style.configure("TLabel", background=pal["bg"], foreground=pal["fg"])
            self.style.configure(
                "TLabelframe",
                background=pal["bg"],
                bordercolor=pal["border"],
            )
            self.style.configure(
                "TLabelframe.Label",
                background=pal["bg"],
                foreground=pal["fg"],
            )
            self.style.configure(
                "TButton",
                background=pal["btn_bg"],
                foreground=pal["fg"],
                bordercolor=pal["border"],
                padding=(10, 5),
            )
            self.style.map(
                "TButton",
                background=[("active", pal["btn_active"])],
                foreground=[("disabled", pal["btn_disabled_fg"])],
            )
            self.style.configure(
                "Horizontal.TProgressbar",
                troughcolor=pal["trough"],
                bordercolor=pal["border"],
                background="#3182ce",
            )

            self.log_box.configure(
                bg=pal["log_bg"],
                fg=pal["log_fg"],
                insertbackground=pal["log_fg"],
                highlightbackground=pal["border"],
            )
            self.temp_panel.sld_limit.configure(
                bg=pal["bg"],
                troughcolor=pal["trough"],
                activebackground=pal["btn_active"],
            )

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
        self.view.deiconify()

    def ttse__on_store_batch_state(self, parcel: ttStoreParcel):
        if parcel.val == "running":
            self.to_state("busy")
        else:
            self.to_state("clean")

    def ttse__on_store_log_event(self, parcel: ttStoreParcel):
        if parcel.val:
            self._append_log(str(parcel.val))

    def tttk__btn_theme__command(self):
        if self.theme == "light":
            self.theme = "dark"
            self.view.btn_theme.configure(text="Switch to Light Theme")
        else:
            self.theme = "light"
            self.view.btn_theme.configure(text="Switch to Dark Theme")

        self.view.apply_theme(self.theme)

    def tttk__btn_quit__command(self):
        # Route Quit button through the same close guard as WM_DELETE_WINDOW
        self.request_close()

    # --- Non-blocking close guard when a batch is active ---
    def ttse_clean__on_enter(self):
        self.view.lbl_warning.pack_forget()

    def ttse_busy__on_enter(self):
        self.view.lbl_warning.pack_forget()

    def ttse_busy__on_close_event(self):
        self._append_log("Close intercepted: batch is running.")
        self.to_state("confirm_close")

    def ttse_confirm_close__on_enter(self):
        self.view.lbl_warning.configure(
            text="Batch is still running! Click Close again within 3s to force exit."
        )
        self.view.lbl_warning.pack(fill="x", before=self.view.temp_panel, pady=(0, 8))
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
        self.view.log_box.configure(state="normal")
        self.view.log_box.insert("end", f"[{ts}] {message}\n")
        self.view.log_box.see("end")
        self.view.log_box.configure(state="disabled")


# =============================================================================
# 5. Application Formula
# =============================================================================
class LabDemoTkApp(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttTkinterCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "TKINTER LAB DEMO",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        SensorSimulator(name="SensorSim")
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    LabDemoTkApp.brew().sparkle()
