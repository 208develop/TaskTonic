# Design Process: From Demo 1 to Demo 2 (Real-Time Scrolling Trend Graph)

This document describes how `examples/ui_pyside_demo.py` (Demo 1) was extended into `examples/ui_pyside_demo_extended.py` (Demo 2) with a real-time left-scrolling trend view, historical alarm bands, and three time-zoom levels—covering the starting baseline, what was reused vs. modified, the options considered, technical trade-offs, and the final solutions.

---

## 1. Starting Point: Existing Temperature Setup, Reuse & Changes

Before adding the scrolling trend graph, `examples/ui_pyside_demo.py` already had a decoupled temperature pipeline built around `ttStore("lab")`. Keeping that separation intact meant most of the existing application could be carried over directly.

### What Was Already in Place (Temperature in `ui_pyside_demo.py`)

* **`SensorSimulator` (`SensorCatalyst`):** A background Tonic running at 10 Hz, calculating reactor temperature from `batch/state` and publishing readings to `ttStore("lab").at("sensor/temp")`.
* **`TemperaturePanelTonic` (`MainCatalyst`):** A UI Tonic consuming `sensor/temp` at 4 Hz via a 20-sample `ttStoreCollector` to display the live temperature (`lbl_temp`), rolling average (`lbl_avg`), and `NORMAL` / `OVER LIMIT` badge (`lbl_alarm`), while logging alarm transitions to `log/event`.
* **Alarm Limit Slider (`sld_limit`):** Already located in `TemperaturePanelTonic`, publishing every slider change (`35–90 C`) to `ttStore("lab").at("sensor/limit")`.

### What Was Reused Unchanged

* **`SensorSimulator`:** Kept completely untouched; the background producer does not know or care that a second UI consumer is now plotting its stream.
* **`BatchPanelTonic`:** Kept completely untouched.
* **Existing `ttStore("lab")` Paths:** Both `sensor/temp` and `sensor/limit` were already published in Demo 1, so the new trend view could subscribe directly to existing data without altering any producer logic.
* **`TemperaturePanelTonic` Logic:** The 4 Hz numeric readout collector, 20-sample average calculation, alarm badge styling, event logging, and slider handler all remained intact.
* **Dependencies & Core UI Layer:** Still pure `PySide6` + `TaskTonic` (`ttPysideCatalyst` / `ttPysideTonic`), with no external charting libraries added.

### What Had to Be Modified or Added

* **New `TemperatureGraphTonic` + `_TrendCanvas`:** Built as a self-contained child UI Tonic owning the 20 FPS scroll clock, `(timestamp, temp, limit)` ringbuffer, `QPainter` rendering, historical alarm bands, and 3 zoom states (`15s`, `45s`, `120s`).
* **`TemperaturePanelTonic.View` (Minimal Layout Update):** Added `TemperatureGraphTonic.get_view(self, name="TempGraph")` and inserted it into the vertical layout directly between the temperature row and the alarm-limit slider.
* **`MainWindowTonic` & Themes:** Published the active theme name to `ttStore("lab").at("ui/theme")` so the custom `QPainter` canvas follows Light/Dark switches, added `:checked` QSS styling for the zoom buttons, and increased the initial window size to `580×660`.

---

## 2. Objectives & Functional Extensions

Demo 1 demonstrated the core `ttPySide` integration: a background Catalyst (`SensorSimulator` at 10 Hz), a 4 Hz `ttStoreCollector` for numeric labels, a state-driven `BatchPanel`, live theme switching, and a non-blocking close guard.

Demo 2 adds four functional requirements:

1. Place a graph view directly below the temperature row plotting both the **temperature** and the **alarm-slider threshold**.
2. Feed the newest readings in on the **right side** while the time window scrolls smoothly **to the left**.
3. Render a subtle **green/red background tint** reflecting the alarm status across time.
4. Introduce **three time-zoom levels** (`15s`, `45s`, `120s`) to inspect both the rapid heating of a single batch and the broader trend across multiple cycles.

---

## 3. Architectural Decisions & Trade-Offs

### Decision 1: Extending `TemperaturePanelTonic` vs. a Dedicated `TemperatureGraphTonic`

* **Option A — Place everything inside `TemperaturePanelTonic`:**
  Add the canvas widget directly to `TemperaturePanelTonic.View` and handle rendering, sample history, and zoom states alongside the numeric labels and slider.
  * *Drawback:* `TemperaturePanelTonic` takes on two separate responsibilities and two different refresh rates (4 Hz for readable numeric text vs. 20 FPS for smooth scrolling). Its state machine also becomes tied up with zoom states.
* **Option B (Chosen) — A separate child UI Tonic `TemperatureGraphTonic` via `get_view()`:**
  `TemperaturePanelTonic.View` simply embeds `TemperatureGraphTonic.get_view(self, name="TempGraph")` beneath the temperature row.
  * *Benefit:* Follows TaskTonic's core principle of *One Task, One Field of View*. `TempGraph` owns its ringbuffer, 20 FPS collector, zoom state machine, and `QPainter` rendering logic. `ttPysideTonic._hydrate_children()` automatically attaches `TempGraph` beneath `TempPanel` in `ttLedger`, requiring no changes to `SensorSimulator` or `BatchPanelTonic`:

```text
LabDemo2App
 ├── SensorSim (SensorCatalyst - 10 Hz)
 └── MainWin [CRUCIAL] (MainCatalyst - PySide6)
      ├── TempPanel (4 Hz numeric labels & slider)
      │    └── TempGraph (20 FPS scrolling canvas & zoom states)
      └── BatchPanel (state machine for batch process)
```

---

### Decision 2: Rendering Engine — `QtCharts` / `pyqtgraph` / `QGraphicsView` vs. Custom `QPainter`

* **Option A — External plotting library (`PySide6.QtCharts` or `pyqtgraph`):**
  Quick to put a basic line chart on screen, but introduces extra dependencies, makes per-interval alarm background bands awkward, and hides the underlying TaskTonic rendering pattern behind library-specific APIs.
* **Option B — `QGraphicsView` / `QGraphicsScene`:**
  Well suited for thousands of individually interactive items with click/drag behavior, but for a continuously shifting time series it adds overhead moving or recreating scene items every frame.
* **Option C (Chosen) — Thin `_TrendCanvas(QWidget)` + synchronous `QPainter` callback on the Tonic:**
  `_TrendCanvas` contains only ~25 lines of Qt code (`wheelEvent` → `zoom_step` signal, and `paintEvent` → call to `self._paint_cb(painter, rect)`). All data and drawing logic live in `TemperatureGraphTonic._paint_canvas()`.
  * *Why this stays thread-safe and flicker-free:* Qt invokes `paintEvent` on the UI thread *between* `_pump_ui_slice()` turns of `ttPysideCatalyst`. Because the Tonic is not mid-Sparkle during painting, `self.points`, `self.window_sec`, and `self.alarm_limit` can be read without locks, and Qt coalesces multiple `update()` calls within one refresh into a single repaint.

---

### Decision 3: Data Flow & Scroll Clock — `ttStoreWatch` + `ttTimerRepeat` vs. Single `ttStoreCollector`

The sensor produces data at **10 Hz** (every 100 ms), whereas **20 FPS** (every 50 ms) produces noticeably smoother leftward scrolling.

* **Option A — `ttStoreWatch` on `sensor/temp` + separate `ttTimerRepeat(seconds=0.05)`:**
  Workable, but requires two Drops on `TempGraph`: one for incoming readings and one to advance the time axis. During bursts from the background Catalyst, `ttStoreWatch` could also push individual Sparkles per sample.
* **Option B (Chosen) — One `ttStoreCollector` with `mode="periodic"`, `interval=0.05`, `drain=True`, `only_if_changed=False`:**
  Combining `only_if_changed=False` with `drain=True` lets a single Drop serve two roles at once:
  1. **Lock-free sample drainer:** Incoming readings from `SensorCatalyst` accumulate in the collector's ringbuffer without waking the UI queue on every write.
  2. **20 FPS scroll clock:** Even on intermediate 50 ms ticks with no new reading (`parcel.count == 0`), the collector still fires with the updated `parcel.timestamp`, keeping the time axis scrolling smoothly.
  * *Burst handling:* If multiple readings arrive within a single 50 ms window (`len(parcel.samples) > 1`), their timestamps are linearly distributed across `(prev_now, parcel.timestamp]` so points do not stack on the same X pixel.
  * *Immediate slider feedback:* For `sensor/limit`, a direct `ttStoreWatch` (`mode="immediate"`) is used instead so dragging the slider triggers an immediate `update()` without waiting up to 50 ms.

---

### Decision 4: Pixel-Based Scrolling vs. Time-Based X-Axis & Zoom Levels

* **Option A — Fixed pixel step per sample (index-based):**
  Easy to draw (`x = width - idx * dx`), but breaks down once **time-based zoom levels** are introduced or when the sensor cadence varies. Historical slider changes also drift out of sync with wall time.
* **Option B (Chosen) — Time-based X-axis with a `(timestamp, temp, limit)` ringbuffer:**
  Each sample is stored as a `(ts, temp, alarm_limit)` tuple in `self.points = deque(maxlen=2500)`—large enough to hold over 120 seconds at 10 Hz plus slider step entries.
  * The X coordinate maps directly from the active zoom window $W$:
    $$x(t) = x_{\text{left}} + \frac{t - (t_{\text{now}} - W)}{W} \cdot \text{width}$$
  * **Zoom levels (`15s` / `45s` / `120s`):** A single demo batch lasts 5 seconds (50 ticks of 0.1 s), with heating and cooling spanning roughly 15–25 seconds. As a result, `15s` gives a close-up of a single cycle, `45s` frames 2 to 3 cycles, and `120s` shows the longer-term trend.
  * **Zoom as a TaskTonic State Machine:** The three zoom levels are modeled as states (`zoom_15`, `zoom_45`, `zoom_120`). Each `on_enter` hook sets `self.window_sec`, `self.grid_step_sec`, and button `checked` states. Mouse-wheel events (`ttqt_<state>__canvas__zoom_step`) transition directly to the adjacent zoom level per state without `if/elif` index tracking.
  * **Pruning anchor (`_prune_old_points`):** Points older than `now - 120s - 2s` are trimmed from the left of the `deque`, keeping one anchor point just past the left edge so the curve and background band stay continuous all the way to the left border.

---

### Decision 5: Alarm Background & Scrolling Slider Threshold

* **Option A — Tint the entire canvas with the current alarm state:**
  Simple (a single `fillRect`), but you lose visibility into *when* and *how long* the system was in alarm as soon as the temperature drops back down.
* **Option B (Chosen) — Historical green/red alarm bands with run-length merging + scrolling threshold steps:**
  1. Because every stored `(ts, temp, limit)` tuple captures the alarm limit active at that moment, the canvas knows whether `temp >= limit` held for every historical interval.
  2. When the user moves the slider, `ttse__on_store_graph_limit` appends two points at `now_ts` (`old limit` → `new limit`), drawing a crisp rectangular step on the dashed amber line that scrolls leftward over time.
  3. **Paint optimization:** Rather than issuing up to 1,200 separate background rectangles at `120s` zoom, `_paint_alarm_bands()` merges adjacent intervals sharing the same `is_alarm` state (*run-length merging*), typically reducing background drawing to 1–5 `fillRect` calls per frame.

---

### Decision 6: Live Theme Synchronization to `QPainter`

In Demo 1, calling `self.view.setStyleSheet(THEMES[self.theme])` on `MainWindowTonic` was sufficient because standard Qt widgets inherit QSS styles automatically. A custom `QPainter` canvas, however, draws with explicit `QColor` values.

* **Solution:** `MainWindowTonic` publishes the active theme to `ttStore("lab").at("ui/theme")`. `TemperatureGraphTonic` subscribes via `ttStoreWatch(..., trigger_now=True)` and selects the matching `GRAPH_PALETTES[self.theme]` (light or dark, including tuned alpha values for the green/red alarm bands)—keeping `MainWin` and `TempGraph` decoupled without direct widget references.

---

### Decision 7: Safe Teardown of the `paintEvent` Callback

When the window closes, Qt schedules widget deletion via `deleteLater()` while the Tonic completes its shutdown lifecycle. To prevent a trailing `paintEvent` from invoking a finishing Tonic, `TemperatureGraphTonic.ttse__on_finishing()` explicitly detaches the callback via `if self.view_alive: self.view.canvas.set_paint_callback(None)`.

---

## 4. Summary of Changes vs. Demo 1

| Component | Demo 1 (`ui_pyside_demo.py`) | Demo 2 (`ui_pyside_demo_extended.py`) |
| :--- | :--- | :--- |
| **`SensorSimulator`** | 10 Hz writes to `sensor/temp` | Unchanged |
| **`BatchPanelTonic`** | State-driven batch progress | Unchanged |
| **`TemperaturePanelTonic`** | Temp readout row + alarm slider | Inserts `TemperatureGraphTonic.get_view(self, name="TempGraph")` between the temp row and slider |
| **`TemperatureGraphTonic`** | — | New: 20 FPS `ttStoreCollector`, `(ts, temp, limit)` ringbuffer, `QPainter` trend + alarm bands, 3 zoom states (`15s`/`45s`/`120s`) via buttons and mouse wheel |
| **`MainWindowTonic`** | Local QSS theme on `MainWin` | Publishes `ui/theme` to `ttStore("lab")`, styles `:checked` buttons, and resizes initial window to `580×660` |
| **Dependencies** | `PySide6` + `TaskTonic` only | Unchanged (no extra plotting libraries required) |