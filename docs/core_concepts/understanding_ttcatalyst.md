# The Engine of TaskTonic:</br> Understanding the `ttCatalyst`

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Catalyst](../assets/tasktonic-catalyst.png)

</div>
<div class="tt-split-text" markdown="1">

If a `ttTonic` holds your logic and states, the **`ttCatalyst`** is the brass engine that makes it fizz. It pulls Sparkles off its conveyor belt one by one, watches every time-bound Drop, and executes each bubble atomically—keeping your application crisp and responsive while resting at **0% CPU** the moment work pauses.

Most of the time, you never have to think about the Catalyst at all: your Tonics simply ride along on `MainCatalyst`. Once you combine a snappy UI or I/O loop with heavy C-bound number crunching or blocking hardware calls, understanding how Catalysts isolate workloads lets you split lanes effortlessly without writing a single lock.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **Catalyst (`ttCatalyst`):** A standalone, lock-safe (`_tt_thread_safe = True`) *Event-Loop Scheduler & Thread Runner* powered by a lock-free MPSC (Multi-Producer, Single-Consumer) `collections.deque`.
* **`MainCatalyst`:** The primary *Foreground Event Loop* running on the main OS thread.
* **Worker Catalyst:** A *Dedicated Background Loop* declared via `_tt_flavor["catalyst"]` with automatic cross-boundary data isolation.
* **Shutdown Modes (`ttShutdownMode`):** *Lifecycle Depletion Policies* (`DEPLETING`, `AMBIENT`, `SUSTAINED`) governing when a Catalyst exits.
* **Modular Extension Hooks:** Subclass hooks (`wake`, `_pump_once`, `_wait_for_work`, `_poll_io`, `_on_loop_exit`) for GUI (`PySide6` / `Tkinter`) and OS-level `selectors` I/O loops.

</details>


## 1. How the Catalyst Engine Works

Unlike application actors, `ttCatalyst` is a pure, lightweight execution engine. Every TaskTonic application has at least one Catalyst named **`MainCatalyst`**, which runs on the main Python thread when you call `formula.sparkle()`.

Inside its `_execution_loop()`, a Catalyst repeats a tight, zero-CPU-waste cycle driven by `_pump_once()` and `_wait_for_work()`:

1. **Evaluate Expired Drops:** Checks its sorted list of active `ttDrop`s (timers, Store watchers, and Store collectors). Any Drop whose `trigger_at <= now()` generates its event immediately.
2. **Execute Next Sparkle:** Pops the leftmost work order from its `deque` and runs the Sparkle inside an isolated `ttContext` execution scope, followed by `_poll_io()` if overridden.
3. **Stage Follow-Ups:** If the Sparkle triggered a state transition (`to_state()`) or Service client accounting update, the Catalyst pushes the staged follow-ups (`on_exit`, `_ttss__set_layer_state`, `on_enter`) to the **front** of the deque so they complete before any regular queued work.
4. **Clear-Check-Wait Sleep (`_wait_for_work`):** When the queue is empty, the Catalyst clears `_wake_event`, re-checks the next Drop deadline and depletion flags to prevent lost wake-ups, and sleeps on `_wake_event.wait(timeout)`—consuming **0% CPU** until a Drop expires or a new Sparkle arrives.

---

## 2. Catalyst Shutdown Modes (`ttShutdownMode`)

How does a Catalyst know when its work is done and its loop can exit cleanly? You declare its policy with `ttShutdownMode`:

| Mode | Behavior | Typical Use Case |
| :--- | :--- | :--- |
| **`ttShutdownMode.DEPLETING`** *(Default)* | Atomically drains its remaining queue and Drops, retires itself from `ttLedger`, and exits once all Tonics registered on it have finished. If a new Tonic requests the same Catalyst name right as it depletes, TaskTonic safely boots a fresh Catalyst (zero stranded Tonics). | `MainCatalyst` and task-specific worker Catalysts that should exit automatically when their work finishes. |
| **`ttShutdownMode.AMBIENT`** | Runs as a background companion supporting the application. Stays alive until its parent Catalyst explicitly drains it during application teardown. | Background infrastructure such as `DistillerCatalyst` (which keeps printing traces until the final Tonic finishes). |
| **`ttShutdownMode.SUSTAINED`** | Remains alive indefinitely even with `0` Tonics attached, ready for future Tonics or commands until `stop()` is called explicitly. | Long-lived worker pools or persistent listener engines. |

---

## 3. Giving a Tonic Its Own Catalyst (Heavy Work & Blocking I/O)

By default, when Tonic A creates Tonic B, Tonic B inherits Tonic A's Catalyst. They share the same thread and queue with zero boundary-crossing overhead.

What if one subsystem needs to run a heavy C-bound computation (large NumPy matrix math, OpenCV image processing, compression) or wait on a blocking driver call for 500ms? Running that on `MainCatalyst` would pause every other Tonic on the main loop for half a second.

### The Solution: Declarative Worker Catalysts
In TaskTonic, you never write `threading.Thread` plumbing. Simply declare `"catalyst"` in your worker Tonic's `_tt_flavor`:

1. When the worker Tonic is instantiated, TaskTonic atomically looks up or creates the named `ttCatalyst` in `ttLedger` (`get_or_create_catalyst`).
2. If that Catalyst is not running yet, its background engine starts automatically.
3. All Sparkles on that worker Tonic—and on any child Infusions it creates—execute on that dedicated background Catalyst.

```python
from TaskTonic import ttFormula, ttShutdownMode, ttTonic


class HeavyMathWorker(ttTonic):
    # Spin up (or attach to) a dedicated background Catalyst
    _tt_flavor = {
        "catalyst": {
            "name": "MathWorkerCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def ttsc__crunch_matrix(self, matrix_size: int):
        self.log(
            f"Crunching {matrix_size}x{matrix_size} matrix on "
            f"'{self.catalyst.name}'..."
        )

        # Heavy work runs strictly on MathWorkerCatalyst, never stalling MainCatalyst
        total = sum(i * i for i in range(matrix_size * 1000))

        # Send the result cleanly back to our parent on MainCatalyst
        if self._tt_parent:
            self._tt_parent.ttse__on_math_done(total)

        # Finishing this Tonic automatically depletes and stops MathWorkerCatalyst
        self.finish()


class MainController(ttTonic):
    def ttse__on_start(self):
        self.log("Spawning heavy worker...")
        self.worker = HeavyMathWorker(name="MatrixCruncher")
        self.worker.ttsc__crunch_matrix(500)
        self.log(
            "MainCatalyst stays completely responsive while the worker crunches!"
        )

    def ttse__on_math_done(self, result: int):
        self.log(f"Received result from worker Catalyst: {result}")
        self.finish()


class CruncherApp(ttFormula):
    def creating_starting_tonics(self):
        MainController(name="Controller")


if __name__ == "__main__":
    CruncherApp.brew().sparkle()
```

---

## 4. Trade-Offs: When to Use Multiple Catalysts

**Why add a separate Catalyst:**

* **Responsiveness Isolation:** Keeps `MainCatalyst` (UI, crisp state machines, watchdogs) completely fluid while another Catalyst crunches C-bound libraries (NumPy, OpenCV, SQLite) or handles blocking I/O.

**Why you should NOT give *every* Tonic its own Catalyst:**

* **Cross-Catalyst Safe-Copy Overhead:** Whenever a Tonic on Catalyst A instantiates or calls a Sparkle on a Tonic on Catalyst B, TaskTonic automatically isolates mutable `args` and `kwargs` via `_safe_copy()` (recursively copying `dict`, `list`, `set`, and `tuple` while passing primitives, `ttTonic` handles, and `_tt_thread_safe = True` objects by reference). Copying large mutable dicts across Catalysts is naturally slower than staying on one Catalyst.
* **Zero-Copy Large Datasets (NumPy / `memoryview` / `ttStore`):** `_safe_copy()` skips copying read-only `memoryview` objects and read-only NumPy arrays (`arr.setflags(write=False)`). For high-speed telemetry or large immutable chunks, pass read-only buffers or publish through a named `ttStore("daq")` with a `ttStoreCollector` Drop.
* **The Chunking Alternative (Iterators):** For pure-Python loops that you want to keep *cancellable* mid-flight without spawning another Catalyst, prefer the Chunked Iterator pattern ([2. Sparkling Programming](sparkling_programming.md)).

---

## 5. Custom Catalyst Subclasses (GUI & OS Selector Loops)

Because `ttCatalyst` exposes clean extension points, specialized event loops plug into `_tt_flavor["catalyst"]["type"]` without rewriting scheduling logic:

| Extension Method | Default Behavior | Used By Custom Catalysts |
| :--- | :--- | :--- |
| **`wake()`** | Sets `_wake_event`. | Qt (`postEvent` to `QApplication`), Tkinter, or Selector (`send(b"\x01")` to a wake-up socket pair). |
| **`_pump_once()`** | Runs one non-blocking Drop or Sparkle step (`"busy" \| "idle" \| "yield" \| "stop"`). | GUI Catalysts invoke `_pump_once()` directly inside their native timer or event loop hook. |
| **`_wait_for_work()`** | Clear-Check-Wait sleep on `_wake_event`. | Selector Catalysts replace this with `selector.select(timeout=self._get_next_drop_timeout())`. |
| **`_poll_io()`** | No-op. | Selector Catalysts perform a non-blocking `selector.select(0.0)` between busy Sparkles to prevent I/O starvation. |
| **`_on_loop_exit()`** | No-op. | Releases OS sockets, selectors, or GUI handles once the Catalyst exits permanently. |

---

## 6. Do's, Don'ts & Pitfalls

* **DO group by subsystem:** Assign a dedicated Catalyst to the *root* Tonic of a heavy subsystem or Service. All child Infusions created inside that subsystem inherit its Catalyst automatically and talk to each other with zero copy overhead.
* **DO use `self.catalyst.is_current_thread()`** if you author custom Catalyst adapters or low-level infrastructure that needs to verify thread affinity.
* **DON'T call `catalyst.stop()` manually from inside a Sparkle:** Finish your Tonics via `self.finish()` and let `ttShutdownMode.DEPLETING` (or `ttFormula`) drain the Catalyst cleanly.
* **DON'T split pure-Python micro-computations across multiple Catalysts:** CPython's GIL and OS context switches make rapid cross-Catalyst ping-pong slower than staying on one Catalyst. Reserve extra Catalysts for blocking I/O, C-bound libraries, and UI isolation.

---

## 7. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Catalyst Configuration & Shutdown Modes

| Member / Config | Description |
| :--- | :--- |
| `_tt_flavor = {"catalyst": "WorkerCat"}` | Attaches the Tonic (and its children) to a named Catalyst with default `DEPLETING` mode. |
| `_tt_flavor = {"catalyst": {"name": "...", "shutdown_mode": ..., "type": ...}}` | Full declarative Catalyst configuration (optional custom `ttCatalyst` subclass via `"type"`). |
| `ttShutdownMode.DEPLETING` | Default mode; retires automatically when all attached Tonics and Drops finish. |
| `ttShutdownMode.AMBIENT` | Background companion drained during application teardown. |
| `ttShutdownMode.SUSTAINED` | Stays alive with `0` Tonics until `stop()` is called explicitly. |
| `self.catalyst.name` / `self.catalyst.is_current_thread()` | Inspects the Tonic's active Catalyst name or checks thread affinity. |
| `ttCatalyst.wake()` / `_pump_once()` / `_wait_for_work()` / `_poll_io()` / `_on_loop_exit()` | Modular extension hooks for custom GUI and OS selector Catalysts. |

---

## 8. Next Steps & Living Blueprints

* **Continue Learning:** [8. Logging, Tracing & Testing](logging_tracing_testing.md)
* **Under the Hood:** [Catalyst Engine & Context Routing](../under_the_hood/catalyst_engine_context_routing.md)
* **Living Architecture Blueprints:** [05. Reactive ttStore Pipeline (Cross-Catalyst Processor)](../under_the_hood/traces/05_store_reactive_pipeline.md)