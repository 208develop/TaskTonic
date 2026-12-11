# PySide6 UI: The TaskTonic Way

<div class="tt-split-text" markdown="1">

Building responsive desktop interfaces in PySide6 normally pushes you into a tangle of `QThread`, `moveToThread()`, custom `Signal` plumbing, and boolean state flags. TaskTonic keeps your GUI crisp by separating **Qt layout and pixels** from **TaskTonic state and concurrency**:

* **The Engine (`ttPysideCatalyst`):** PySide6's native event loop drives `MainCatalyst` with coalesced wake-ups and bounded per-frame slices—keeping windows fluid while Tonics run.
* **The View (`class View` & `get_view()`):** Pure Qt widgets build synchronously in one pass (avoiding startup flicker) and validate fail-fast against your Tonic's contract.
* **The Signals (`ttqt__`):** Qt signals wire declaratively to state-aware Sparkles—replacing manual `.connect()` boilerplate and `if self.is_busy:` flag soup.
* **The Lifecycles:** Automatic supervision trees, `ttStoreCollector` telemetry streams, dual-tree teardown safety, and headless virtual-time testing in `ttDistiller`.

</div>

<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **`ttPysideCatalyst` (via `ttUiCatalyst`):** A *GUI-Driven Event-Loop Adapter* using coalesced thread-safe `QEvent` wake-ups, bounded per-frame execution slices (`max_slice_ms`, `max_sparkles_per_slice`), a single-shot `QTimer` for Drops, and a re-entrant `QEventLoop`.
* **`ttPysideTonic`:** A *Composition-Based UI Actor / Controller* (pure Python `ttTonic`, without Shiboken metaclass inheritance) paired with an embedded `View` class (`self.view`) and fail-fast contract validation (`validate_view()`).
* **`get_view()` Blueprints & Hydration:** *Declarative View-Tree Construction* that builds the Qt layout synchronously and hydrates child Tonics inside the parent's execution scope so `ttLedger` mirrors the UI hierarchy automatically.
* **`ttqt__` Signal Routing:** *Introspection-Driven Slot Binding* mapping Qt signals directly onto state-aware Catalyst Sparkles (`ttqt_<state>__<widget>__<signal>` or `ttqt_<state>__<signal>`).
* **Dual-Tree Teardown:** *Bidirectional Lifecycle Synchronization* via an internal `QEvent.Close` filter, Qt `destroyed` tracking, and automatic child-widget detachment prior to C++ `deleteLater()`.

</details>

## 1. The Mindset Shift: Standard PySide6 vs. TaskTonic

Using PySide6 with TaskTonic clicks quickly once you adopt one central architectural shift: **keep layout, styling, and pixels synchronous in Qt—and move behavior, state, timing, and concurrency into Tonics.**

| Concern | Traditional PySide6 | PySide6 the TaskTonic Way (v0.3) |
| :--- | :--- | :--- |
| **Background work & I/O** | `QThread`, worker `QObject`, `moveToThread()`, manual `Signal` marshaling. | Spawn a worker `ttTonic` on a background Catalyst (or `ttStoreProcessor`) and exchange data via Sparkles or `ttStore`. |
| **Timers & delays** | `QTimer` instances manually started, stopped, and cleaned up per state. | `ttTimerSingleShot` / `ttTimerRepeat` Drops that obey virtual time (`fast_forward_sec`) and clean up automatically on `finish()`. |
| **UI state & button guards** | Boolean flags (`self.is_busy`, `self.is_dirty`) checked in every slot with `if/else`. | Built-in 1D/2D/multi-layer state machine with late-bound `ttqt_<state>__...` routing and `on_enter` / `on_exit` hooks. |
| **Signal/slot wiring** | Imperative `self.btn.clicked.connect(self._on_click)` boilerplate everywhere. | Declarative method naming (`def ttqt_idle__btn_start__clicked(self):`) verified fail-fast at startup. |
| **Widget vs. Logic** | Logic mixed directly into `QMainWindow` / `QWidget` subclasses (multiple inheritance). | **Composition:** pure Qt `View` owns widgets/layouts/painting; pure Python `ttPysideTonic` owns state and lifecycle (`self.view`). |
| **High-speed data feeds** | Manual rate-limiting timers or sluggish UIs from rapid `Signal.emit()` bursts. | `ttStoreCollector` ingests at full speed into a ringbuffer and delivers frozen `ttStoreParcel` frames at 4–60 FPS. |
| **Window closing & shutdown** | `closeEvent` overrides + risk of orphaned threads or `Internal C++ object already deleted`. | Automatic `closeEvent` → `ttse__on_close_event()`, `crucial=True` teardown cascade, and dual-tree safety. |
| **Automated testing** | Slow `qtbot.wait(...)` real-time sleeps and hard-to-mock widget trees. | Headless `ttDistillerScenario` in virtual time (`real_time=False`) with `ttPlacebo` substitution of child UI panels. |

### Why Composition (`self.view`) Instead of Multiple Inheritance?

In TaskTonic v0.3, `ttPysideTonic` is a **pure Python `ttTonic`** that *holds* a Qt widget on `self.view`, rather than inheriting from both `ttTonic` and `QWidget`. That single choice avoids four classic PySide pain points:

1. **No Metaclass or Namespace Collisions:** No Shiboken metaclass conflicts, and none of `QWidget`'s methods (`close`, `update`, `children`, `thread`, `destroy`) collide with your Tonic API.
2. **Thread-Safe Creation from Anywhere:** Because `__init__` is Pure Python and `self.view` is created or adopted inside `_ttss__startup_routine()` on `MainCatalyst`, even a Tonic on a background Catalyst can safely instantiate a dialog or notification Tonic.
3. **One Base Class for Every Widget Type:** `ttPysideTonic` works identically for `QMainWindow`, `QDialog`, `QFrame`, `QPushButton`, custom `paintEvent` canvases, and Qt Designer `.ui` files.
4. **Clean Mocking & Safe Teardown:** `ttPlacebo` can substitute any child UI Tonic in unit tests without breaking the parent's Qt layout, and if a C++ widget is deleted externally, the Python Tonic remains intact long enough to run its cleanup hooks cleanly.

---

## 2. How the Integration Works

The PySide6 integration lives in `TaskTonic.ttCraft.ttPySide` (built on the toolkit-agnostic `TaskTonic.ttCraft.ttUiCatalyst` shared with Tkinter) and consists of four cooperating pieces.

### 2.1 The Qt Catalyst: `ttPysideCatalyst`

A normal `ttCatalyst` runs its own blocking `while` loop, whereas PySide6 needs the main OS thread inside Qt's native event loop to paint windows and process mouse/keyboard input.

Declaring `ttPysideCatalyst` as your Formula's `MainCatalyst` bridges both worlds cleanly:

* **Coalesced Thread-Safe Wake-Ups:** Any Catalyst pushing a Sparkle onto `MainCatalyst` calls `wake()`. Rather than flooding Qt with one `QEvent` per Sparkle, `ttUiCatalyst` posts **at most one** coalesced wake event to an internal `_QtWakeBridge(QObject)`.
* **Bounded Per-Frame Slices:** When Qt delivers that event, `_pump_ui_slice()` runs Sparkles and expired Drops via `_pump_once()` until the queue is empty **or** the frame budget is reached (default: `8.0 ms` or `64` Sparkles per slice). If more work remains, it yields one turn back to Qt so painting and resizing stay smooth.
* **Idle Drop Scheduling:** When the queue goes idle, a Clear-Check-Schedule barrier arms a single-shot `QTimer` for the exact deadline of the next `ttDrop` (timer, `ttStoreWatch`, or `ttStoreCollector`).
* **TaskTonic Controls Shutdown:** `ttPysideCatalyst` sets `qt_app.setQuitOnLastWindowClosed(False)` and drives execution via a re-entrant `QEventLoop`. Shutdown happens strictly when `MainCatalyst` depletes (`_pump_once() == "stop"`), allowing `on_exit`, `on_finishing`, and `on_finished` Sparkles to complete before exit—and allowing `ttDistillerScenario` to yield and resume cleanly during tests.

Configure `ttPysideCatalyst` in your `ttFormula`:

```python
from TaskTonic import ttFormula, ttShutdownMode
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst


class MyUiFormula(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "MY PYSIDE APP",
            "tasktonic/ui/max_slice_ms": 8.0,
            "tasktonic/ui/max_sparkles_per_slice": 64,
        }
```

### 2.2 The UI Tonic: `ttPysideTonic`, `View`, and `get_view()`

Every UI component is a `ttPysideTonic` subclass with a nested `class View(...)` (or an external widget class assigned to `View`):

* **Root windows** are instantiated directly in `creating_starting_tonics()` (e.g., `MainWindowTonic(name="MainWin", crucial=True)`). When no `view=` argument is passed, `_ttss__startup_routine()` instantiates `self.View(None)` automatically on the UI thread.
* **Child UI panels and controls** are placed inside their parent's `View.__init__()` using **`ChildTonic.get_view(parent, ...)`**.
  * `get_view()` builds the Qt widget synchronously, validates it immediately (`validate_view()`), attaches a lightweight Tonic blueprint to the widget, and **returns the Qt widget directly** so you can add it straight to a `QLayout`, `QTabWidget`, or `QSplitter`.
  * Keyword arguments matching `View.__init__` route automatically to the `View`; framework arguments (`name`, `crucial`, `catalyst`, `payload`, `owns_view`) and Tonic constructor arguments route to the Tonic.
* **Fail-Fast View Contracts (`validate_view`):** Declare optional `expected_view_type = QAbstractButton` and/or `expected_widgets = {"lbl_status": QLabel}` on your Tonic. Every `get_view()` call (and startup) verifies those types plus every `ttqt__` widget and signal—failing immediately with a clear error if a widget or signal is missing.

### 2.3 Declarative Signal Binding: `ttqt__`

`ttPysideTonic` registers `"ttqt"` in `_tt_custom_prefixes`. Inside `_ttss__startup_routine()`, TaskTonic scans all declared `ttqt__` interfaces and connects each Qt signal to the Catalyst queue automatically:

| Pattern | Binds To | Example |
| :--- | :--- | :--- |
| **`ttqt__<widget>__<signal>`** | Child widget `self.view.<widget>` (or `self.view.ui.<widget>`, or `findChild`) | `def ttqt__btn_quit__clicked(self):` |
| **`ttqt_<state>__<widget>__<signal>`** | Same child widget, active **only** in `<state>` (supports 2D & layers) | `def ttqt_idle__btn_start__clicked(self):` |
| **`ttqt__<signal>`** | Directly on `self.view` itself (ideal for custom button/slider/canvas Tonics) | `def ttqt__clicked(self):` |
| **`ttqt_<state>__<signal>`** | Directly on `self.view`, active **only** in `<state>` | `def ttqt_ready__clicked(self):` |

Signal arguments emitted by Qt (such as `value: int` from `QSlider.valueChanged` or `text: str` from `QLineEdit.textChanged`) are forwarded directly to your Sparkle—and FastCall arity lets you omit unused parameters (e.g., `QPushButton.clicked(checked: bool)` works cleanly with `def ttqt__btn__clicked(self):`).

### 2.4 Automatic UI-Tree Hydration & Supervision

When `MainWindowTonic` starts up on `MainCatalyst`, its `_ttss__startup_routine()` walks the Qt child tree (`self.view.children()`), skipping pure Qt layout containers (`centralWidget`, `QGroupBox`, `QTabWidget`) until it encounters widgets prepared with `get_view()`.

For each blueprint found on the next level, `MainWindowTonic` instantiates that child Tonic inside its own execution scope and stops descending that branch—leaving the child Tonic to hydrate its own subtree when its turn arrives.

The result: **your `ttLedger` supervision tree mirrors your visual UI hierarchy automatically**, with no manual parent wiring:

```text
- 01[HelloPySideFormula] <HelloPySideFormula>
 |  - 02[MainWin] <MainWindowTonic> [CRUCIAL]
 |  |  - 03[TogglePanel] <ToggleGreetingTonic>
```

Inside any parent Sparkle (`ttse__on_start()` or later), retrieve a hydrated child Tonic from its widget via **`self.tonic_of(self.view.toggle_panel)`**.

---

## 3. Hello World: The State-Driven Toggle Button (v0.3)

This runnable example upgrades the classic state-driven toggle window to TaskTonic v0.3. Notice the Pure Python `__init__`, nested `View` classes, `get_view()`, late-bound `ttqt_<state>__` signal routing, and flicker-free `_tts__present()`:

```python
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from TaskTonic import ttFormula, ttShutdownMode
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst, ttPysideTonic


class ToggleGreetingTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_text": QLabel,
        "btn_toggle": QPushButton,
    }

    class View(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            layout = QVBoxLayout(self)

            self.lbl_text = QLabel("--", self)
            self.lbl_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_text.setStyleSheet(
                "font-size: 20px; padding: 25px; background: #222; color: #fff;"
            )
            layout.addWidget(self.lbl_text)

            self.btn_toggle = QPushButton("Toggle Greeting", self)
            self.btn_toggle.setStyleSheet("font-size: 16px; padding: 10px;")
            layout.addWidget(self.btn_toggle)

    def ttse__on_start(self):
        self.to_state("world")

    # --- STATE: WORLD ---
    def ttse_world__on_enter(self):
        self.view.lbl_text.setText("Hello World")

    def ttqt_world__btn_toggle__clicked(self):
        self.to_state("tasktonic")

    # --- STATE: TASKTONIC ---
    def ttse_tasktonic__on_enter(self):
        self.view.lbl_text.setText("Hello TaskTonic")

    def ttqt_tasktonic__btn_toggle__clicked(self):
        self.to_state("world")


class MainWindowTonic(ttPysideTonic):
    class View(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("TaskTonic v0.3 PySide6 Hello World")
            self.resize(400, 200)

            self.toggle_panel = ToggleGreetingTonic.get_view(
                self,
                name="TogglePanel",
            )
            self.setCentralWidget(self.toggle_panel)

    def ttse__on_start(self):
        # Queue show() at the back of the FIFO queue so TogglePanel finishes
        # its initial on_enter ("Hello World") before the window appears.
        self._tts__present()

    def _tts__present(self):
        self.view.show()


class HelloPySideFormula(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "HELLO PYSIDE",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        # crucial=True: closing MainWin cleanly finishes the Formula and exits
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    HelloPySideFormula.brew().sparkle()
```

### Behind the Scenes: How This Executes

1. **Bootstrap (`brew().sparkle()`):** `ttFormula._bootstrap_environment()` initializes `ttTime`, `ttLedger`, and `ttPysideCatalyst` (which ensures `QApplication` exists before any widget is built).
2. **Synchronous View Construction:** `MainWindowTonic._ttss__startup_routine()` constructs `MainWindowTonic.View(None)`, which synchronously creates `ToggleGreetingTonic.View` via `get_view()` and sets it as the central widget—all while the window is still hidden.
3. **Hydration & Signal Binding:** `MainWindowTonic` attaches its close/destroy hooks, discovers the `TogglePanel` blueprint inside its widget tree, and instantiates `ToggleGreetingTonic` with `MainWin` as its Ledger base. `TogglePanel` binds `btn_toggle.clicked` automatically and enters state `"world"`, setting the label to `"Hello World"`.
4. **Flicker-Free Presentation:** Only after `TogglePanel` has entered `"world"` does `MainWin._tts__present()` pop from the FIFO queue and call `self.view.show()`. The user sees `"Hello World"` on the very first painted frame—not `"--"`.
5. **Late State Binding:** Clicking the button posts a Sparkle on `MainCatalyst`. At execution time, TaskTonic inspects the active state (`"world"` → `ttqt_world__btn_toggle__clicked`), transitions to `"tasktonic"`, and routes the next click to `ttqt_tasktonic__btn_toggle__clicked`—with no `if/else` state flags.
6. **Clean Exit:** Clicking the window close button (`X`) is intercepted by the event filter, routed to `ttse__on_close_event()` → `self.finish()`, which cascades teardown to `TogglePanel` and (because `MainWin` is `crucial=True`) finishes `HelloPySideFormula` and exits the Qt event loop cleanly.

---

## 4. Real-World Patterns

### 4.1 Flicker-Free Themes & Initial Data Sync

* **Initial Theme:** Apply your initial QSS stylesheet inside `MainWindowTonic.View.__init__()` (or on `QApplication.instance()`) before showing the window.
* **Initial Store Data:** Combine `ttStoreWatch(..., trigger_now=True)` in `ttse__on_start()` with `self._tts__present()` at the end of `ttse__on_start()` so initial values populate before the window becomes visible.
* **Atomic Live Theme Switches:** When switching themes at runtime, wrap `setStyleSheet()` with `setUpdatesEnabled(False)` / `setUpdatesEnabled(True)` so Qt repaints the window in a single frame:

```python
def ttqt__btn_theme__clicked(self):
    self.theme = "dark" if self.theme == "light" else "light"
    self.view.setUpdatesEnabled(False)
    self.view.setStyleSheet(THEMES[self.theme])
    self.view.setUpdatesEnabled(True)
```

### 4.2 Background Catalysts & High-Speed Telemetry (`ttStoreCollector`)

Avoid pushing thousands of raw sensor updates per second straight into UI Sparkles. Keep producers on their own background Catalyst writing to a named `ttStore`, and attach a **`ttStoreCollector`** inside your UI Tonic to pull frozen `ttStoreParcel` frames at a steady UI refresh rate (e.g., 4–30 FPS):

```python
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from TaskTonic import (
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttTimerRepeat,
    ttTonic,
)
from TaskTonic.ttCraft.ttPySide import ttPysideTonic


class SensorWorker(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "SensorCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.temp_node = ttStore("lab").at("sensor/temp")
        self.value = 20.0

    def ttse__on_start(self):
        ttTimerRepeat(seconds=0.01, name="sample")  # 100 Hz background stream

    def ttse__on_tmr_sample(self):
        self.value += 0.05
        self.temp_node.set(round(self.value, 2))


class TelemetryPanelTonic(ttPysideTonic):
    class View(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            layout = QVBoxLayout(self)
            self.lbl_temp = QLabel("Temp: --", self)
            layout.addWidget(self.lbl_temp)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.temp_node = ttStore("lab").at("sensor/temp")

    def ttse__on_start(self):
        # Decouples 100 Hz background writes into smooth 10 Hz UI frames
        ttStoreCollector(
            self.temp_node,
            name="temp_feed",
            pulse=True,
            mode="periodic",
            interval=0.1,
            maxlen=50,
            drain=False,
            only_if_changed=True,
        )

    def ttse__on_store_temp_feed(self, parcel: ttStoreParcel):
        avg_val = parcel.avg(window=20)
        self.view.lbl_temp.setText(f"Temp: {parcel.val:.1f} C (avg {avg_val:.1f} C)")
```

### 4.3 Custom Painting, Scrolling & High-Speed Canvases

In interactive tools such as a visual log viewer, timeline, or oscilloscope, the **Tonic** owns the live data buffer, scroll offset, zoom level, and selection—while the **View** provides the synchronous `QPainter` hook required by Qt's `paintEvent`:

1. Incoming data (`ttStoreCollector`) and scroll/zoom signals (`ttqt__scrolled`) update state inside Sparkles and call `self.view.update()`. Qt coalesces multiple `update()` calls into a single repaint per display refresh.
2. During `paintEvent`, the View invokes a plain (non-Sparkle) render method on the Tonic. Because Qt processes `paintEvent` on the UI thread *between* `_pump_ui_slice()` turns, your Tonic is not mid-Sparkle—so reading `self.rows` and `self.scroll_y` requires no locks.

```python
from PySide6.QtCore import Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from TaskTonic.ttCraft.ttPySide import ttPysideTonic


class LogCanvasTonic(ttPysideTonic):
    class View(QWidget):
        scrolled = Signal(int)

        def __init__(self, parent=None):
            super().__init__(parent)
            self._paint_cb = None

        def set_paint_callback(self, callback):
            self._paint_cb = callback

        def wheelEvent(self, event):
            self.scrolled.emit(event.angleDelta().y())
            event.accept()

        def paintEvent(self, event):
            if self._paint_cb is None:
                return
            painter = QPainter(self)
            try:
                self._paint_cb(painter, event.rect())
            finally:
                painter.end()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.rows = []
        self.scroll_y = 0

    def ttse__on_start(self):
        self.view.set_paint_callback(self._paint_canvas)

    def ttqt__scrolled(self, delta: int):
        self.scroll_y = max(0, self.scroll_y - delta)
        self.view.update()

    def ttsc__append_rows(self, new_rows: list):
        self.rows.extend(new_rows)
        self.view.update()

    def _paint_canvas(self, painter: QPainter, rect):
        """Plain synchronous Python method invoked during Qt paintEvent."""
        y = 16 - self.scroll_y
        for line in self.rows:
            if y > rect.bottom():
                break
            if y >= rect.top() - 16:
                painter.drawText(8, y, line)
            y += 16
```

### 4.4 Dynamic Runtime Widgets (`activate_view`)

When a new device card, tab, or row needs to be added at runtime inside a Sparkle, create it with `get_view(..., owns_view=True)`, insert it into the layout, and activate it immediately with **`self.activate_view(widget)`** (which registers `self` as its Ledger base):

```python
def ttsc__add_device_card(self, device_id: str):
    card_widget = DeviceCardTonic.get_view(
        self.view.cards_container,
        name=f"Card_{device_id}",
        owns_view=True,
    )
    self.view.cards_layout.addWidget(card_widget)
    card_tonic = self.activate_view(card_widget)
    self.cards[device_id] = card_tonic
```

### 4.5 Alternative Views & Qt Designer (`.ui`)

Because `validate_view()` checks widget types, required child names, and `ttqt__` signals fail-fast, you can reuse the exact same Tonic with an alternative widget class or a widget loaded from Qt Designer via the `view=` parameter:

```python
# Swap in an alternative View class (validated immediately against expected_widgets & ttqt__)
self.job_panel = JobPanelTonic.get_view(
    central,
    view=CompactJobPanelView,
    name="JobPanel",
)

# Or adopt an existing widget loaded from a Qt Designer .ui file
self.job_panel = JobPanelTonic.get_view(
    view=loaded_ui.grp_job_panel,
    name="JobPanel",
)
```

---

## 5. Safe Dual-Tree Teardown & Close Guards

A GUI application has **two** trees that can initiate destruction: the **TaskTonic Ledger tree** and the **Qt C++ QObject tree**. `ttPysideTonic` keeps both trees synchronized to avoid `Internal C++ object already deleted` errors:

1. **User Clicks Window Close (`X`) or `self.view.close()`:**
   * While `self.life_cycle.is_in_use()` is `True`, the internal event filter calls `event.ignore()` and queues **`ttse__on_close_event()`**.
   * By default, `ttse__on_close_event()` calls `self.finish()`. Override it—even per state—to guard unsaved changes or active jobs without blocking the event loop:

```python
def ttse_dirty__on_close_event(self):
    self.view.lbl_warning.setText("Unsaved changes! Click Close again to discard.")
    self.view.lbl_warning.show()
    self.to_state("confirm_close")

def ttse_confirm_close__on_close_event(self):
    self.finish()
```

2. **Teardown Initiated by TaskTonic (`parent.finish()`):**
   * When a parent UI Tonic finishes, its `_ttss__complete_finish()` runs before its children's queued `ttsc__finish()` Sparkles.
   * Before calling `self.view.deleteLater()`, the parent hides itself and **detaches** every still-active child `ttPysideTonic` widget (`child.setParent(None)` and transfers `_owns_view = True`). Each child Tonic therefore keeps a valid C++ view during its own `ttse__on_exit()` and `ttse__on_finishing()` hooks, and deletes its own widget cleanly when it finishes.
3. **External Qt Destruction (e.g., a pure `QTabWidget` or `QDialog` deletes a widget):**
   * `ttPysideTonic` listens to `self.view.destroyed`. If the C++ object disappears while the Tonic is still active, it marks `self.view_alive` as `False`, disconnects signals immediately, and queues `ttsc__finish` as a priority follow-up Sparkle so timers and Store watchers clean up right away.

---

## 6. Headless & Virtual-Time UI Testing (`ttDistiller`)

Because `ttPysideCatalyst` integrates directly with `ttCatalyst._pump_once()` and `ttTime`, you can run real PySide6 widgets in `pytest` **completely headless** (`QT_QPA_PLATFORM=offscreen`), jump across seconds or minutes instantly with `fast_forward_sec`, inspect 0-argument Qt getters directly (`view.text()`, `view.isEnabled()`, `view.value()`), and mock child UI panels with `ttPlacebo`:

```python
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from TaskTonic import ttFormula, ttShutdownMode
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst


class ToggleTestFormula(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        MainWindowTonic(name="MainWin", crucial=True)


def test_toggle_greeting_headless():
    app = ToggleTestFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Toggle Greeting UI Test")
            .add_step("Enters world -> Click Toggle")
                .expect(tonic="TogglePanel", on_state="world")
                .on_match(
                    dassert=("view.lbl_text.text()", "Hello World"),
                    callback=lambda ctx: ctx.view.btn_toggle.click(),
                )
                .end_step()
            .add_step("Switches to tasktonic -> Close Window")
                .expect(tonic="TogglePanel", on_state="tasktonic")
                .on_match(
                    dassert=("view.lbl_text.text()", "Hello TaskTonic"),
                    callback=lambda ctx: ctx.get_tonic("MainWin").view.close(),
                )
                .end_step()
            .add_step("Graceful Dual-Tree Teardown")
                .expect(tonic="TogglePanel", on_sparkle="ttse__on_finished")
                .and_expect(tonic="MainWin", on_sparkle="ttse__on_finished")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)
```

---

## 7. Do's, Don'ts & Pitfalls

### DO's

* **DO pass `crucial=True` on your primary window Tonic:** Instantiating `MainWindowTonic(name="MainWin", crucial=True)` in `creating_starting_tonics()` ensures that closing the main window automatically finishes the `ttFormula`, tears down background Catalysts, and exits the application cleanly.
* **DO keep `View` synchronous and `ttPysideTonic` Pure Python:** Put widget construction, layouts, initial stylesheets, `resizeEvent`, and `paintEvent` delegation inside `class View(...)`. Put child Tonics, timers, `ttStoreWatch`/`ttStoreCollector`, and state transitions inside `ttse__on_start()`.
* **DO use `self._tts__present()` to show your main window:** Calling `self.view.show()` from a follow-up FIFO Sparkle ensures hydrated child panels and `trigger_now=True` Store watches have set their initial state before the first frame appears.
* **DO use `ttStoreCollector` for background-to-UI streams:** Decouple fast worker Catalysts from the UI with `mode="periodic"` or `mode="throttle"` so the UI stays responsive during bursts.
* **DO declare `expected_widgets` / `expected_view_type` on reusable panels:** Catch broken layouts, renamed widgets, or mismatched alternative views fail-fast inside `get_view()`.
* **DO guard cleanup logic with `if self.view_alive:`** inside `ttse__on_finishing()` or `ttse__on_finished()` if a widget can be destroyed externally by Qt.

### DON'Ts

* **DON'T instantiate `ttPysideTonic` subclasses directly inside `View.__init__()`:** Always use `ChildTonic.get_view(parent, ...)` inside `View.__init__()` so hydration sets the right Ledger `base` once the parent Tonic starts.
* **DON'T touch `self.view` or any Qt widget from a background Catalyst:** Qt widgets belong strictly to the main UI thread. Communicate from background Catalysts to UI Tonics via Sparkles (`ui_tonic.ttsc__...()`) or a named `ttStore`.
* **DON'T call `app.exec()` manually or run blocking `QDialog.exec()` loops inside a Sparkle:** `formula.sparkle()` owns the Qt event loop via `ttPysideCatalyst`. Blocking a Sparkle with `time.sleep()` or a modal `.exec()` stalls timers and incoming Sparkles; prefer non-blocking dialogs (`show()` / `open()` + `ttqt__...__accepted` / `rejected`).
* **DON'T run heavy CPU loops or blocking I/O in a `ttPysideTonic`:** Offload heavy C-bound work or blocking sockets/serial ports to a dedicated background Catalyst, or chunk pure-Python work with the Chunked Iterator pattern.
* **DON'T attach two different Tonics to the same Qt widget:** `get_view()` raises a `RuntimeError` if a widget already carries a blueprint or bound Tonic.

---

## 8. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### `ttPysideCatalyst` Formula Configuration

| Key in `creating_formula()` | Default | Purpose |
| :--- | :--- | :--- |
| `"tasktonic/ui/max_slice_ms"` | `8.0` | Maximum milliseconds pumped per Qt event turn before yielding to the painter. |
| `"tasktonic/ui/max_sparkles_per_slice"` | `64` | Maximum Sparkles executed per Qt event turn before yielding. |
| `"tasktonic/ui/app_args"` | `sys.argv` | Optional argument list passed when creating `QApplication`. |

### `ttPysideTonic` Members & Hooks

| Member | Kind | Description |
| :--- | :--- | :--- |
| `View` | Class attr | Default `QWidget`/`QMainWindow` subclass constructed by `get_view()` or startup. |
| `expected_view_type` | Class attr | Optional Qt base class (or tuple of classes) enforced by `validate_view()`. |
| `expected_widgets` | Class attr | Optional `dict[name, type]` or iterable of required child widget names checked by `validate_view()`. |
| `get_view(parent=None, *, view=None, view_kwargs=None, **kwargs)` | Classmethod | Builds (or adopts) a view, validates it fail-fast, attaches the hydration blueprint, and returns the Qt widget. |
| `validate_view(widget)` | Classmethod | Validates `expected_view_type`, `expected_widgets`, and all `ttqt__` bindings (overridable). |
| `self.view` | Attribute | The bound PySide6 widget instance (`None` until `_ttss__startup_routine()` if created without `view=`). |
| `self.view_alive` | Property | `True` while `self.view` exists and its C++ `QObject` is still valid (`shiboken6.isValid`). |
| `self.tonic_of(widget)` | Staticmethod | Returns the hydrated `ttTonic` (or `ttPlacebo`) bound to `widget`, or `None`. |
| `self.activate_view(widget)` | Method | Activates a `get_view()` widget dynamically inside a Sparkle with `self` as its Ledger base. |
| `ttse__on_close_event(self)` | Hook | Triggered when Qt attempts to close `self.view`; defaults to `self.finish()`. Supports state prefixes (`ttse_dirty__on_close_event`). |
| `ttqt_[state]__[widget]__<signal>` | Sparkle | Declaratively connects `<signal>` on `self.view.<widget>` (or `self.view` when `<widget>` is omitted) to the Catalyst queue. |

---

## 9. Next Steps

* **Core Concepts:** [6. Active Data Store](../core_concepts/active_data_store.md) | [7. Understanding the ttCatalyst](../core_concepts/understanding_ttcatalyst.md) | [8. Logging, Tracing & Testing](../core_concepts/logging_tracing_testing.md)
* **Runnable Demo:** `examples/demo_pyside_lab.py` (background Catalyst telemetry, `ttStoreCollector`, state-driven batch controls, live themes, and non-blocking close guard)