# Active Data Store:</br> Store & Notify, Listen & React

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Store](../assets/tasktonic-store.png)

</div>
<div class="tt-split-text" markdown="1">

Parent and child Tonics talk directly through Command and Event Sparkles, but real applications always have distant branches that need to share live data—a sensor driver deep in an I/O tree, an analyzer on a background Catalyst, and a dashboard widget in the UI. Wiring direct references between them quickly turns a clean system into spaghetti.

**`ttStore`** is the active, glowing specimen cabinet of your TaskTonic lab. Its core promise is simple: **Store & Notify** on the writing side, **Listen & React** on the reading side. One Tonic writes a value and walks away; every interested Tonic receives a crisp, structured event automatically.
</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **`ttStore` (`ttStore("name")` / `ttStore()`):** A *Lock-Protected (`RLock`) Flat-Dictionary Tree & Named Singleton (Multiton)* with O(1) path lookups and zero Tonic/Catalyst coupling.
* **`StoreNode` (`.at("path")`):** A cached, persistent *Path Cursor / Scoped Sub-Store View* that stays valid across tree mutations.
* **Hybrid Nodes & Smart Lists (`#` / `.`):** *Composite Value-and-Container Nodes* with auto-incrementing indexed keys sorted in natural numeric order.
* **Referrals (`.refer()`):** *Canonical Path Aliases* resolved transparently across reads, writes, dumps, and reactive subscriptions.
* **`PickSelection` (`.pick()`):** A *Multi-Path & Wildcard Selector* (`*`, `**`, `.`) supporting atomic batch reads, writes, and watches.
* **`ttStoreWatch` & `ttStoreCollector` (`ttDrop`):** *Consumer-Owned Reactive Drops* delivering frozen **`ttStoreParcel`** snapshots on the subscriber's own Catalyst.
* **`ttStoreProcessor` (`ttTonic`):** A *Store-to-Store Actor* computing derived values onto normal Store paths while staying decoupled from hardware or network I/O.

</details>

## Offering


* **Store & Notify / Listen & React:** Producers simply write data without knowing who cares; consumers subscribe to the exact paths they need and react automatically.
* **Dict-Like Path Syntax:** Store structured data with clean slash paths (`"drive/motor#0/rpm"`) instead of nested dictionaries and `setdefault()` gymnastics.
* **From Slow Settings to Stream Speed:** One unified model handles UI toggles that change once a day (`ttStoreWatch`) and high-frequency sensor or log streams firing thousands of times per second (`ttStoreCollector`) without ever flooding a Catalyst.
* **Smart Lists (`#` / `.`):** Append, iterate, and sort dynamic collections naturally without manual index bookkeeping.
* **Focused Slices with `.at()`:** Give each Tonic a live cursor to *only* its own branch of the Store—extending *One Task, One Field of View* to your data.
* **Zero-Duplication Aliases with `.refer()`:** Expose the exact same live data under multiple logical paths (e.g., hardware address *and* room name) without copying a single byte.
* **Instant Datasets with `.pick()`:** Query, batch-update, or watch an entire selection of paths or wildcards in one expression.


## 1. Ten-Second Taste: Store & Notify, Listen & React

Before diving into the features, feel how effortlessly two completely unrelated Tonics coordinate through a shared named store:

```python
from TaskTonic import ttStore, ttStoreParcel, ttStoreWatch, ttTonic


class RoomSensor(ttTonic):
    def __init__(self):
        super().__init__(name="RoomSensor")
        self.room = ttStore("home").at("rooms/living")

    def ttsc__measure(self, temp_c: float):
        # Store & Notify: write the value and move on
        self.room["temp"] = temp_c


class ThermostatDisplay(ttTonic):
    def __init__(self):
        super().__init__(name="ThermostatDisplay")
        self.room = ttStore("home").at("rooms/living")

    def ttse__on_start(self):
        # Listen & React: subscribe only to what this Tonic cares about
        ttStoreWatch(self.room.at("temp"), name="room_temp", trigger_now=True)

    def ttse__on_store_room_temp(self, parcel: ttStoreParcel):
        self.log(f"Display updated: {parcel.val}C (was {parcel.prev}C)")
```

`RoomSensor` never imports or holds a reference to `ThermostatDisplay`, and `ThermostatDisplay` never polls `RoomSensor`. The moment `"rooms/living/temp"` changes, the event bubbles straight into `ttse__on_store_room_temp`.

---

## 2. Structured Data Without Dict Gymnastics

### 2.1 Dict-Like Path Syntax (`[]`, `.get()`, `.set()`, `.update()`)
Both `ttStore` and `StoreNode` use familiar Python dictionary syntax—except keys are hierarchical slash paths. Reading a missing path safely returns `None` instead of raising a `KeyError`.

* **`.set(...)`** writes values and creates any missing intermediate paths along the way.
* **`.update(...)`** writes values **only** to paths that already exist in the Store, silently ignoring unknown paths.

```python
store = ttStore("app")

# 1. Bracket syntax for quick reads and writes
store["machine/metrics/temperature"] = 22.5
current_temp = store["machine/metrics/temperature"]

# 2. .get() with a fallback default value
speed = store.get("machine/metrics/speed", default=60)

# 3. .set() for a single path, a dict, or pair tuples (atomic batch)
store.set("settings/ui/background", "blue")

store.set({
    "settings/ui/font": "Inter",
    "settings/ui/font_size": 12,
})

store.set((
    ("settings/audio/volume", 80),
    ("settings/audio/muted", False),
))

# 4. .update() modifies existing paths only (ignores 'settings/audio/balance')
store.update({
    "settings/audio/volume": 75,
    "settings/audio/balance": 0,
})
```

### 2.2 Focus on Your Slice with `.at()` (`StoreNode`)
Just as a Tonic narrows your focus to one task, **`.at("path")`** narrows a Tonic's view to *its own slice* of the Store.

A `StoreNode` cursor returned by `.at()` is cached by the Store and **stays valid for the entire lifetime of your Tonic**—even as keys and sub-branches are created, updated, or deleted underneath it. Bind your cursor once inside `__init__` and work strictly with short relative paths afterward:

```python
from TaskTonic import ttStore, ttTonic


class DisplayTonic(ttTonic):
    def __init__(self):
        super().__init__(name="Display")
        # Bind a focused cursor once in Pure Python __init__
        self.settings = ttStore("ui").at("settings")

    def ttse__on_start(self):
        self.settings["theme"] = "dark"
        self.settings["opacity"] = 0.95

        opacity_node = self.settings.at("opacity")
        previous = opacity_node.get()
        opacity_node.set(0.9)
        self.log(f"Display opacity changed from {previous} to 0.9")
```

### 2.3 Hybrid Nodes & Smart Lists (`#`, `.`, `.append()`, `.extend()`)
Every path in `ttStore` is a **Hybrid Node**: it can hold its own direct value (addressed via `"."`) *and* contain child paths at the same time.

Dynamic collections use **Smart Lists** with auto-incrementing keys (`#0`, `#1`, or `<prefix>#0`, `<prefix>#1`) sorted in natural numeric order (`lamp#2` always comes before `lamp#10`):

* **Auto-Increment (`#`):** Allocates the next numeric index under the branch.
* **Sticky Index (`.`):** Targets the most recently created `#` index under that cursor.
* **Explicit Methods (`.append()` & `.extend()`):** Create indexed children programmatically and return the new `StoreNode`.

```python
users = ttStore("app").at("users")

# Method A: Sequential creation using '#' and sticky '.'
users.set("#/name", "Alice")
users.set("./role", "Architect")
users.set("./active", True)

# Method B: Atomic batch with a custom prefix and a hybrid direct value
users.set((
    ("emp#", "New Hire"),
    ("./department", "R&D"),
    ("./level", 3),
))

# Method C: Programmatic append() and extend()
lead = users.append(prefix="emp", value={"department": "Core", "level": 5})
lead.set(".", "Tech Lead")

users.extend(
    [
        {"name": "Bob", "role": "Engineer"},
        {"name": "Clara", "role": "QA"},
    ],
    prefix="member",
)
```

**Tree Navigation & Removal on `StoreNode`:**

* **`.path` / `.key` / `.parent` / `.list_root`:** Alias path string, final key segment, parent cursor, and nearest enclosing `#N` list-item ancestor.
* **`.children_keys(prefix=None)` / `.children(prefix=None)`:** Naturally sorted child keys or `StoreNode` cursors.
* **`.remove(subpath=None)` / `.pop(subpath=None, default=None)`:** Atomically deletes (or pops) a node and its descendants, generating a removal event with `val=None`.

### 2.4 Multiple Lookup Paths Without Duplicate Data (`.refer()`)
Hardware drivers naturally think in protocol addresses (`devices/zigbee/lamp#0`), while automations and dashboards think in functional locations (`rooms/kitchen/main_light`). Copying values back and forth invites drift and extra code.

**`.refer()`** creates a canonical alias pointing directly to the underlying branch. Reads, writes, `dict()`/`dumps()`, and reactive watchers all resolve transparently to the exact same live data—with zero duplication—and circular referrals are rejected immediately with a `ValueError`:

```python
store = ttStore("home")
store["devices/zigbee/lamp#0/brightness"] = 0

kitchen_light = store.at("rooms/kitchen/main_light").refer(
    "devices/zigbee/lamp#0"
)
kitchen_light["brightness"] = 85

# Both paths view the exact same live value
assert store["devices/zigbee/lamp#0/brightness"] == 85
assert store["rooms/kitchen/main_light/brightness"] == 85
```

### 2.5 Fast Dataset Queries & Batch Updates (`.pick()`)
When you need a slice of fields across one node or an entire collection, **`.pick(...)`** returns a **`PickSelection`**. It distinguishes single-node picks from dynamic collections automatically and supports:

* **Fixed subpaths:** `node.pick("api/on", "api/brightness")`
* **Hybrid direct value:** `"."` (e.g., `motor.pick(".", "rpm", "temp")`)
* **Wildcards:** `"*"` (direct children) and `"**"` (recursive deep scan, e.g., `store.pick("**/ui/**")`)
* **Prefix filtering:** `lights.pick("api/on", prefix="lamp")`
* **Keyword aliases:** `store.pick(room="sensors/room#0/temp", outside="sensors/outdoor/temp")`

```python
lights = ttStore("home").at("devices/lights")

# Turn every lamp on at 80% brightness in one atomic batch
lights.pick("api").set((
    ("on", True),
    ("brightness", 80),
))

# Pull a snapshot across all lamps with fallback defaults for missing fields
snapshot = lights.pick("api/on", "api/color").get(
    default={"api/color": "white"},
)

# Pull aliased values from arbitrary branches into one dict
summary = ttStore("home").pick(
    room_temp="sensors/room#0/temp",
    outside_temp="sensors/outdoor/temp",
).get(default=0.0)
```

---

## 3. Listen & React: From Slow Settings to Stream Speed

Both **`ttStoreWatch`** and **`ttStoreCollector`** are consumer-owned Drops attached to your Tonic inside `ttse__on_start()` (or any Sparkle). They work on both `StoreNode` and `PickSelection`, obey your Tonic's active state (`ttse_active__on_store_...`), detach automatically when your Tonic calls `finish()`, and support `.pause()`, `.resume()`, `.remove()`, and `.read()`.

**Event Auto-Routing:** Passing `name="rpm_tick"` resolves the target Event Sparkle on the owning Tonic in **most-specific-first** order:

1. `ttse__on_store_rpm_tick`
2. `ttse__on_rpm_tick`
3. `ttse__on_store`

You can also route explicitly with `on_trigger=self.ttse__custom_handler`, and accept `(self)`, `(self, parcel)`, or `(self, parcel=None)` seamlessly.

### 3.1 Slow-Changing Values, Alarms & Events (`ttStoreWatch`)
Use **`ttStoreWatch`** for configuration settings, UI buttons, state flags, threshold alarms, and heartbeat watchdogs. Each axis is independent and composable:

* **`pulse=False` *(default)* vs. `pulse=True`:** By default, writing an identical value is ignored. Set `pulse=True` for button presses or event paths where repeated identical writes must always trigger an event.
* **`filter=...`:** Restricts events to matching values:
  * Exact value: `filter=True`
  * Declarative operator tuple: `filter=(">=", 5.0)`, `filter=("between", 10.0, 20.0)`, `filter=("in", ["ERROR", "FAULT"])`
  * Hysteresis trigger: `filter=RangeTrigger(max_val=95.0, hysteresis=3.0, edge_only=True)`
  * Callable: `filter=lambda val: val > 5.0`
* **`edge_only=True`:** Fires only on the transition from non-matching to matching (prevents repeated alarms on `5.1`, `5.2`, `5.3`).
* **`delta=float`:** Fires numeric updates only when `abs(new_val - last_notified) >= delta`.
* **`recursive=True` & `exclude=[...]`:** Watches an entire subtree while ignoring noisy sub-branches.
* **`ignore_source="id"`:** Skips writes tagged with `with store.source("id"):`.
* **`trigger_now=True`:** Immediately queues an initial `ttStoreParcel` (`reason="init"`) with the current value so UI widgets synchronize cleanly on startup (respecting any active `filter`).
* **`mode="stale"` + `interval=sec`:** Watchdog mode—generates an event if **no** write arrives within `interval` seconds.

```python
from TaskTonic import RangeTrigger, ttStore, ttStoreParcel, ttStoreWatch, ttTonic


class BoilerGuard(ttTonic):
    def __init__(self):
        super().__init__(name="BoilerGuard")
        self.store = ttStore("boiler")

    def ttse__on_start(self):
        # 1. Pulse mode: fires on every write, even identical values
        ttStoreWatch(self.store.at("ui/btn_reset"), name="reset_btn", pulse=True)

        # 2. Subtree watch + initial sync for UI settings
        ttStoreWatch(
            self.store.at("ui/settings"),
            name="ui_settings",
            recursive=True,
            trigger_now=True,
        )

        # 3. Declarative comparison filter + edge_only
        ttStoreWatch(
            self.store.at("sensors/pressure"),
            name="high_pressure",
            filter=(">=", 5.0),
            edge_only=True,
        )

        # 4. RangeTrigger with hysteresis
        ttStoreWatch(
            self.store.at("sensors/temp"),
            name="overheat",
            filter=RangeTrigger(max_val=95.0, hysteresis=3.0, edge_only=True),
        )

        # 5. Stale / watchdog detection on heartbeat
        ttStoreWatch(
            self.store.at("sensors/heartbeat"),
            name="sensor_lost",
            mode="stale",
            interval=3.0,
        )

        # 6. Watching a PickSelection across a dynamic collection
        ttStoreWatch(
            self.store.at("lamps").pick(
                "api/on",
                "api/brightness",
                prefix="lamp",
            ),
            name="lamp_update",
        )

    def ttse__on_store_reset_btn(self):
        self.log("Reset button pressed!")

    def ttse__on_store_ui_settings(self, parcel: ttStoreParcel):
        self.log(
            f"UI setting {parcel.subpath} = {parcel.val} (reason={parcel.reason})"
        )

    def ttse__on_store_high_pressure(self, parcel: ttStoreParcel):
        self.log(f"High pressure alarm: {parcel.val} bar", markers=["ALARM"])

    def ttse__on_store_overheat(self, parcel: ttStoreParcel):
        self.log(f"Boiler overheat: {parcel.val}C")

    def ttse__on_store_sensor_lost(self, parcel: ttStoreParcel):
        self.log(f"No sensor heartbeat for {parcel.dt:.1f}s")

    def ttse__on_store_lamp_update(self, parcel: ttStoreParcel):
        self.log(
            f"Lamp {parcel.path}: on={parcel['api/on']}, "
            f"bri={parcel['api/brightness']}"
        )
```

### 3.2 Stream-Speed Data & Ringbuffers (`ttStoreCollector`)
When an ADC, motor controller, or live log stream pushes thousands of values per second, firing an individual Sparkle per write would drown a UI or analyzer Catalyst. **`ttStoreCollector`** decouples **full-speed ingestion** from **controlled-rate event delivery**:

* **Full-Speed Ingest (O(1)):** Incoming scalars or `pick()` dicts append straight into a ringbuffer (`deque(maxlen=maxlen)`). In `periodic` mode, the writer never even touches the consumer's Catalyst queue.
* **Controlled Delivery:** Your Tonic receives a single frozen `ttStoreParcel` snapshot at the pace it actually needs—with full batch samples, sliding history, and virtual-time compatibility during tests.

| Parameter | Behavior & Ideal Use Case |
| :--- | :--- |
| **`mode="periodic"`** + `interval=sec` | Fixed cadence (`only_if_changed=True` skips idle ticks). Ideal for gauges, oscilloscopes, and PID loops. |
| **`mode="throttle"`** + `interval=sec` | Leading + trailing cooldown: first write fires immediately; rapid bursts coalesce into one trailing batch. |
| **`mode="debounce"`** + `interval=sec` | Fires only after `interval` seconds of silence (no new writes). Ideal for search boxes or settling inputs. |
| **`mode="batch"`** + `batch_size=N` | Fires every `N` new samples (pair with `max_wait=sec` to flush partial batches during quiet periods). |
| **`maxlen=N` *(or `None`)*** | Ringbuffer capacity (`None` for unbounded). Tracks `parcel.dropped` if older unread items were evicted. |
| **`drain=False` *(default)* / `True`** | `False` keeps a sliding window (`history()` stays full for FFTs or pre-trigger fault capture); `True` empties delivered items each time (lossless log streams). |
| **`high_watermark=M`** | Forces an early flush (`reason="watermark"`) when buffered items hit `M`, before `maxlen` overflows. |
| **`filter=...` & `filter_ingest=False`** | By default, raw values enter the ringbuffer at full speed while `filter` gates events—giving you **pre-trigger history** for free. Set `filter_ingest=True` to buffer only matching values. |
| **`.read(drain=False)`** | Synchronously pulls a `ttStoreParcel` snapshot on demand (for example, flushing remaining buffered lines inside `ttse__on_finishing()`). |

```python
from TaskTonic import ttStore, ttStoreCollector, ttStoreParcel, ttTonic


class TelemetryAndLogDashboard(ttTonic):
    def __init__(self):
        super().__init__(name="TelemetryDashboard")
        self.daq = ttStore("daq")
        self.logs = ttStore("logs")

    def ttse__on_start(self):
        motor = self.daq.at("drive/motor#0")

        # 1. Live gauge / scope: 30 FPS periodic pull with a 1024-sample window
        self.scope_col = ttStoreCollector(
            motor.at("rpm"),
            name="scope_frame",
            pulse=True,
            mode="periodic",
            interval=1.0 / 30.0,
            maxlen=1024,
            drain=False,
            only_if_changed=True,
        )

        # 2. Pre-trigger fault recorder: buffers full-speed pick() snapshots,
        #    fires only when temp >= 85.0 with the 25 preceding snapshots intact
        self.fault_col = ttStoreCollector(
            motor.pick("rpm", "current", "temp"),
            name="motor_fault",
            maxlen=25,
            filter=lambda snap: (snap.get("temp") or 0.0) >= 85.0,
            edge_only=True,
        )

        # 3. Lossless UI log stream: keeps identical lines (pulse=True),
        #    coalesces bursts into 100ms UI batches, and drains on delivery
        self.log_col = ttStoreCollector(
            self.logs.at("ip/live_stream"),
            name="log_batch",
            pulse=True,
            mode="throttle",
            interval=0.1,
            maxlen=5000,
            drain=True,
        )

    def ttse__on_store_scope_frame(self, parcel: ttStoreParcel):
        self.log(
            f"RPM={parcel.val} (prev_notify={parcel.prev_notified}, "
            f"delta={parcel.delta_since_notify}, avg={parcel.avg():.1f}, "
            f"new={parcel.count}, dropped={parcel.dropped})"
        )

    def ttse__on_store_motor_fault(self, parcel: ttStoreParcel):
        pre_fault_trace = parcel.history(25)
        self.log(
            f"FAULT at temp={parcel['temp']}C, rpm={parcel['rpm']} "
            f"(captured {len(pre_fault_trace)} snapshots)"
        )

    def ttse__on_store_log_batch(self, parcel: ttStoreParcel):
        if parcel.dropped > 0:
            self.log(
                f"UI buffer dropped {parcel.dropped} lines; "
                f"fetch gap from storage"
            )
        lines = [str(item) for item in parcel.samples]
        self.log(f"Appended {len(lines)} lines to UI in one batch")

    def ttse__on_finishing(self):
        # Drain any remaining buffered entries cleanly before shutdown
        final_batch = self.log_col.read(drain=True)
        if final_batch.count > 0:
            self.log(f"Flushed final {final_batch.count} lines during shutdown")
```

### 3.3 What Arrives in Your Event Handler (`ttStoreParcel`)
Both `ttStoreWatch` and `ttStoreCollector` deliver a frozen, `__slots__`-backed **`ttStoreParcel`** snapshot. Concurrent writes can never mutate a parcel while your Sparkle is inspecting it:

* **Current & Reference Values:**
  * `parcel.val` *(aliases: `parcel.parcel`, `parcel.payload`)*: Latest value (scalar or `pick()` dict) at event time.
  * `parcel.prev` *(alias: `parcel.old`)*: Value immediately preceding `parcel.val`.
  * `parcel.prev_notified`: Value at the **previous** event (`None` on the first event).
  * `parcel.delta_since_notify`: `parcel.val - parcel.prev_notified` for numeric values, else `None`.
* **Batch & Sliding History:**
  * `parcel.samples` (`tuple`): All new values received since the previous event (`(val,)` for single updates).
  * `parcel.count` (`int`): Number of new updates since the previous event.
  * `parcel.dropped` (`int`): Number of items evicted by `maxlen` since the previous event (`0` if lossless).
  * `parcel.history(n=None) -> list`: Frozen list of up to the last `n` values from the ringbuffer up to this event.
  * `parcel.get_back(steps: int)`: Look `steps` updates back (`0` = `val`, `1` = `prev`, `None` if out of range).
* **On-Demand Statistics:**
  * `parcel.avg(window=None)`, `parcel.min(window=None)`, `parcel.max(window=None)`, `parcel.sum(window=None)`: Computed over `parcel.samples` by default, or over the last `window` ringbuffer entries.
* **Timing & Context Metadata:**
  * `parcel.timestamp`, `parcel.prev_notified_at`, `parcel.dt` (`timestamp - prev_notified_at`).
  * `parcel.path`, `parcel.subpath`, `parcel.key`, `parcel.trigger_path`, `parcel.trigger_key`, `parcel.node`, `parcel.list_root`.
  * `parcel.source`: Source tag from `store.source(...)` / `store.group(source_id=...)`.
  * `parcel.reason`: Trigger reason (`"change"`, `"pulse"`, `"periodic"`, `"throttle"`, `"debounce"`, `"batch"`, `"watermark"`, `"stale"`, `"init"`, `"read"`).
* **Container Helpers:** `parcel["key"]` and `"key" in parcel` when `parcel.val` is a dict snapshot; `len(parcel)` and `iter(parcel)` over `parcel.samples`.

---

## 4. Derived Data, Grouping & Feedback Loops

### 4.1 Separating I/O Producers from `ttStoreProcessor`
Keep raw hardware/network I/O cleanly separated from derived calculations:

1. **Producer (`ttTonic`):** Talks to hardware, sockets, or sensors and writes raw values to an input path (`io/adc/ch0`).
2. **Processor (`ttStoreProcessor(ttTonic)`):** Knows nothing about hardware. It listens to Store paths via `ttStoreWatch` or `ttStoreCollector`, computes derived values (power, averages, FFTs, unit conversions), and writes results back via `self.write_store(dst_node, result)`.

`ttStoreProcessor` automatically wraps `self.write_store(...)` in `with store.source(self.name):` to prevent feedback loops, supports `crucial=True`, and can run on any dedicated Catalyst via `_tt_flavor["catalyst"]` or `catalyst=...`.

```python
from TaskTonic import (
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreProcessor,
)


# Pattern A: Stateful or heavy processor (50% overlapping FFT on a DSP Catalyst)
class FftAnalyzerProcessor(ttStoreProcessor):
    _tt_flavor = {
        "catalyst": {
            "name": "DspCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, store_name: str, src_path: str, dst_path: str):
        super().__init__(name="FftAnalyzer")
        store = ttStore(store_name)
        self.src = store.at(src_path)
        self.dst = store.at(dst_path)

    def ttse__on_start(self):
        # Fires every 512 new samples while keeping a 1024-sample sliding window
        ttStoreCollector(
            self.src,
            name="adc_window",
            pulse=True,
            mode="batch",
            batch_size=512,
            maxlen=1024,
            drain=False,
        )

    def ttse__on_store_adc_window(self, parcel: ttStoreParcel):
        window = parcel.history(1024)
        if len(window) < 1024:
            return
        spectrum = self._compute_fft(window)
        self.write_store(self.dst, spectrum)

    def _compute_fft(self, samples):
        return tuple(samples[:16])


# Pattern B: One-liner processor for simple derived paths (inside ttse__on_start)
# Computes drive/motor#0/power whenever voltage or current changes:
#
# motor = ttStore("daq").at("drive/motor#0")
# ttStoreProcessor(
#     source=motor.pick("voltage", "current"),
#     target=motor.at("power"),
#     func=lambda p: round((p["voltage"] or 0.0) * (p["current"] or 0.0), 2),
#     name="PowerProc",
#     crucial=True,
# )
```

### 4.2 Atomic Grouping (`group()`) & Loop Prevention (`source()`)

* **`with store.group(source_id=None, notify=True):`** Coalesces multiple writes inside the block so each matching watcher receives a single combined event on exit. Pass `notify=False` to mutate state silently.
* **`with store.source("ui_slider"):`** Shorthand for `group(source_id="ui_slider")`. Pair with `ignore_source="ui_slider"` on `ttStoreWatch` or `ttStoreCollector` to prevent bidirectional UI feedback loops:

```python
from TaskTonic import ttStore, ttStoreParcel, ttStoreWatch, ttTonic


class VolumeSliderTonic(ttTonic):
    def __init__(self):
        super().__init__(name="VolumeSlider")
        self.store = ttStore("audio")
        self.vol = self.store.at("master_volume")

    def ttse__on_start(self):
        ttStoreWatch(
            self.vol,
            name="external_volume",
            ignore_source="ui_slider",
            trigger_now=True,
        )

    def ttsc__user_moved_slider(self, new_val: int):
        with self.store.source("ui_slider"):
            self.vol.set(new_val)

    def ttse__on_store_external_volume(self, parcel: ttStoreParcel):
        self.log(f"External volume change -> update slider to {parcel.val}")
```

---

## 5. Named Stores vs. Anonymous Stores

Because `ttStore` is a pure, lock-protected Python tree (not a `ttTonic`), you can bind `StoreNode` cursors safely inside Pure Python `__init__` and read or write from any Catalyst at any time:

| Instantiation | Behavior | Typical Use Case |
| :--- | :--- | :--- |
| **`ttStore("sensordata")`** | **Named Singleton (Multiton).** Returns the exact same shared store across all Tonics and Catalysts. | Live application state, telemetry, UI state, log streams (`"sensordata"`, `"ui"`, `"logs"`). |
| **`ttStore()`** | **Anonymous Instance.** Creates a brand-new, isolated store instance. | Static configuration (`self.ledger.formula`), private Tonic state, isolated unit tests. |

Named stores live independently of consumer Tonics—data never disappears when temporary UI widgets finish—and are cleared automatically by `ttLedger._reset_framework()` between test runs.

---

## 6. Do's, Don'ts & Best Practices

* **DO bind `StoreNode` cursors in `__init__`, and create `ttStoreWatch`/`ttStoreCollector` in `ttse__on_start()`:** Reading/binding `self.motor = ttStore("daq").at("drive/motor#0")` is safe in Pure Python `__init__`; active reactive Drops always start in `ttse__on_start()`.
* **DO use `ttStoreCollector` for high-frequency data and lossless log bursts:** Keep `ttStore` holding only the latest entry on a stream path (`logs/live_stream`), and attach a `drain=True` collector on a dedicated `StorageCatalyst` to batch-write to SQLite or disk without blocking UI or I/O Catalysts.
* **DO pass read-only chunks for ultra-high-rate (> 5 kHz) ADC/DMA streams:** Store immutable `bytes` or read-only NumPy arrays (`arr.setflags(write=False)`) so `_safe_copy` transfers blocks across Catalysts with zero copy overhead.
* **DO use `@StoreName[path]` in `ttDistillerScenario`:** Both static `ledger.formula` and any named `ttStore("sensordata")` work directly in `check`, `dassert`, and `alter_param` (e.g., `dassert=("@sensordata[drive/motor#0/power]", 60.0)`).
* **DON'T mutate stored mutable objects in place:** Mutating a `dict` or `list` leaf in place (`my_dict["a"] = 2`) bypasses `ttStore` change detection. Model structured data as Store subpaths (`node["a"] = 2`) or reassign the path.
* **DON'T perform blocking disk or database writes inside `ttStore` or a UI Catalyst:** Fan out to a `StorageCatalyst` Tonic with a `mode="batch", drain=True` collector and flush the tail inside `ttse__on_finishing()` via `col.read(drain=True)`.

---

## 7. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### 7.1 `ttStore`

| Method / Operator | Description |
| :--- | :--- |
| `ttStore(name=None)` | Returns named singleton for `name`, or a new anonymous store when `name is None`. |
| `ttStore.get_instance(name) -> ttStore \| None` | Looks up an existing named store without creating one. |
| `ttStore.get_all_names() -> list[str]` | Returns sorted list of all active named stores. |
| `ttStore.reset_all()` | Clears all named singletons (called automatically by `ttLedger._reset_framework()`). |
| `at(path="") -> StoreNode` | Returns the cached `StoreNode` cursor for `path`. |
| `pick(*subpaths, prefix=None, **aliases) -> PickSelection` | Creates a `PickSelection` rooted at the Store root. |
| `get(path="", default=None) -> Any` | O(1) read of `path` (or root value when empty or `"."`). |
| `set(path_or_data, value=..., notify=True) -> StoreNode` | Writes a value, dict, or `(path, value)` batch from root, creating missing paths. |
| `update(path_or_data, value=..., notify=True) -> StoreNode` | Writes values from root **only** to paths that already exist. |
| `store[path]` / `store[path] = val` / `del store[path]` / `path in store` | Bracket read, write, removal, and existence check (referral-aware). |
| `dict(path="")` / `dump(path="")` / `dumps(path="")` | Subtree dict, naturally sorted `(rel_path, value)` list, and formatted text dump. |
| `group(source_id=None, notify=True)` / `source(source_id)` | Atomic event batching and origin tagging context managers. |

### 7.2 `StoreNode` & `PickSelection`

| Class & Member | Description |
| :--- | :--- |
| `StoreNode.path` / `.key` / `.parent` / `.list_root` | Alias path, final segment, parent cursor, and nearest `#N` list-item ancestor. |
| `StoreNode.at(subpath)` / `.refer(target)` / `.pick(...)` | Relative navigation, canonical path aliasing, and multi-path selection. |
| `StoreNode.get(...)` / `.set(...)` / `.update(...)` | Scoped relative reads and writes (supports `#` and `.` Smart List syntax). |
| `StoreNode.append(prefix=None, value=...)` / `.extend(list, prefix=None)` | Auto-incrementing indexed child creation. |
| `StoreNode.children_keys(prefix=None)` / `.children(prefix=None)` | Naturally sorted child keys and `StoreNode` iterators. |
| `StoreNode.remove(subpath=None)` / `.pop(subpath=None, default=None)` | Atomic removal / pop with `val=None` events. |
| `PickSelection.get(default=...)` / `.set(val, notify=True)` / `.update(val, notify=True)` | Snapshot extraction and batch writes across fixed paths, wildcards (`*`, `**`), and collections. |

### 7.3 `ttStoreWatch`, `ttStoreCollector`, `ttStoreProcessor` & Triggers

| Class / Method | Description |
| :--- | :--- |
| `ttStoreWatch(target, name=None, on_trigger=None, *, pulse=False, delta=None, filter=..., edge_only=False, recursive=False, exclude=None, ignore_source=None, trigger_now=False, mode="immediate", interval=0.0, default=...)` | Consumer-owned `ttDrop` for standard signals, `pulse=True` events, value filters, and `mode="stale"` watchdogs. Accepts `StoreNode` or `PickSelection`. |
| `ttStoreCollector(target, name=None, on_trigger=None, *, mode="periodic", interval=0.0, batch_size=None, max_wait=None, maxlen=100, drain=False, high_watermark=None, only_if_changed=False, pulse=False, delta=None, filter=..., filter_ingest=False, edge_only=False, recursive=False, exclude=None, ignore_source=None, trigger_now=False, default=...)` | Consumer-owned `ttDrop` with ringbuffer and controlled-rate events (`periodic`, `throttle`, `debounce`, `batch`, `immediate`). Accepts `StoreNode` or `PickSelection`. |
| `Drop.pause()` / `.resume()` / `.remove()` / `.read(drain=False)` | Fluent lifecycle control and synchronous on-demand `ttStoreParcel` snapshot pull. |
| `ttStoreProcessor(source=None, target=None, func=None, name=None, catalyst=None, crucial=False, mode="immediate", **drop_kwargs)` | Base `ttTonic` for Store-to-Store transformations (usable as subclass with `self.write_store(dst, val)` or as a one-liner). |
| `ttTrigger` / `RangeTrigger(min_val=None, max_val=None, hysteresis=0.0, edge_only=True)` | Base trigger class (`SKIP` sentinel, `process(parcel)`) and hysteresis guard. |

---

## 8. Next Steps & Living Blueprints

* **Continue Learning:** [7. Understanding the ttCatalyst](understanding_ttcatalyst.md)
* **Under the Hood:** [Framework Architecture & Class Map](../under_the_hood/framework_architecture_class_map.md)
* **Living Architecture Blueprints:** [05. Reactive ttStore Pipeline (Producer -> Processor -> Collector)](../under_the_hood/traces/05_store_reactive_pipeline.md)