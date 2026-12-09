# Sparkling Programming:</br> Thinking in Atomic Steps

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![Sparkling Programming](../assets/tasktonic-sparkling.png)

</div>
<div class="tt-split-text" markdown="1">

Most Python developers are trained to think in **call trees**: function `A` calls `B`, which calls `C`, which blocks waiting for `D` to return. When multiple workflows need to run side by side, that model breaks down—pushing you into viral `async/await` chains or a maze of threads and `threading.Lock` guards.

**Sparkling Programming flips that model on its head.**

Instead of deep blocking call trees, you break every task into small, indivisible actions (**Sparkles**) that together accomplish big things. Each Sparkle runs safely inside its own protected environment, places the next step on the queue if needed, and immediately yields the floor. One step at a time, your code reads like a crisp plan—and the whole application fizzes to life.

</div>
</div>

<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **Sparkle Execution:** *Run-to-Completion (RTC) Actor Message Processing* queued on a FIFO Catalyst deque.
* **Single-Catalyst Concurrency:** *Cooperative Interleaving* across all Tonics sharing one event loop—zero locks, zero OS thread-switch overhead.
* **Automatic Thread-Boundary Isolation:** *Single-Threaded Confinement* per Catalyst + *Smart Copy (`_safe_copy`)* exclusively across Catalyst thread boundaries.
* **Chunked Iterator Pattern:** *Cooperative Trampolining* via FIFO self-requeueing.
* **Tonic Layering & OOP Inheritance:** *Zero-Overhead Supervision Trees* (`Base` $\rightarrow$ `Infusion`) + direct synchronous `super()` calls inside overridden Sparkles.

</details>



## 1. The Essence: Step by Step, Never Deep Call Trees

Every TaskTonic application follows four simple ideas:

1. **Small Steps Build Big Behavior:** A Tonic never tries to complete a long workflow in one monolithic function. It performs one short, focused step, hands off the next step to the queue (or to a timer, Store, or child Infusion), and returns immediately.
2. **Method Names Read Like a Plan:** Because Sparkle prefixes and state names live right in the method name (`ttsc_idle__start_job`, `_tts_processing__process_chunk`, `ttse_active__on_tmr_timeout`), reading a Tonic class top-to-bottom tells you *what* triggers each step and *when* it is allowed to run.
3. **Indivisible & Protected:** While a Sparkle executes, it cannot be interrupted mid-method by another Sparkle or an external thread. Inside a Sparkle, `self` is completely protected—no `threading.Lock` required.
4. **Time-Agnostic Delegation:** Because Tonics communicate via queued Sparkles rather than blocking return values, **the execution time of a sub-task or Infusion does not affect the parent's code at all**. Whether a child replies in one microsecond or one full day later, the parent Tonic looks identical: it sends a command, stays responsive for every other event, and reacts when the result event bubbles back up.

---

## 2. How Concurrency Happens Without Threads (And Why It Is Faster)

If every Sparkle runs sequentially to completion, how do dozens of tasks run "at the same time"?

Through the **Catalyst** (`ttCatalyst`). Instead of building deep call stacks inside one task, every Tonic drops tiny Sparkles onto the Catalyst's FIFO queue. The Catalyst picks them off one by one at C-speed—interleaving a short step from `SensorA`, then a step from `DisplayUI`, then a step from `NetworkClient`, then the next step from `SensorA`.

```mermaid
sequenceDiagram
    participant Q as MainCatalyst (Single Thread FIFO Queue)
    participant A as Tonic A (Sensor)
    participant B as Tonic B (Display)

    Q->>A: 1. ttse__on_tmr_poll() [0.2ms]
    Note over A: Reads sample, queues B.ttsc__render()
    Q->>B: 2. ttsc__render() [0.4ms]
    Note over B: Updates view, returns immediately
    Q->>A: 3. _tts__analyze_window() [0.3ms]
    Note over A: Computes average, finishes cleanly
```

To the user—and to every device or socket talking to your app—all Tonics appear to run simultaneously, yet **zero OS threads** were spawned.

### Myth-Buster: More Threads Are Not Automatically Faster
A common reflex in Python is to assume *"putting tasks on separate threads makes them faster."* In practice, the opposite is often true.

In continuous Sparkle-streaming benchmarks between two Tonics, running both Tonics on the **same Catalyst** processes **over 3× as many Sparkles per second** as splitting them across two separate Catalyst threads. Crossing thread boundaries pays a heavy tax in OS context switches, wake-up signaling, and cross-thread data isolation. Staying on a single Catalyst is not a limitation—it is TaskTonic's high-speed default.

---

## 3. When You *Do* Want Another Catalyst — and What TaskTonic Guarantees

Because one Catalyst handles cooperative concurrency effortlessly, you only reach for an extra Catalyst thread in **two specific situations**:

1. **A Protected Lane for Different Timing or Heavy Work:** A group of tasks with its own timing rhythm, blocking I/O (serial ports, synchronous SDKs, disk writes), or heavy C-bound crunching (NumPy, OpenCV) that must never delay the rest of the app.
2. **Shared Resources With Their Own Event Loop:** Integrating a dedicated framework loop such as a desktop GUI (`PySide6` / `Tkinter`) or an OS-level `selectors` I/O loop.

Whenever you do split across Catalysts (by declaring `"catalyst"` in `_tt_flavor`), the framework handles the boundary invisibly through **five core guarantees**:

* **Identical Usage Inside or Across Threads:** Calling `worker.ttsc__process(data)` looks and behaves the exact same way whether `worker` shares your Catalyst or runs on a background thread.
* **Thread-Safe Framework Core:** `ttLedger`, `ttCatalyst` queues, `ttTime`, and `ttStore` are thread-safe by design so you never manage locks yourself.
* **Fast Move to the Tonic's Own Thread:** Right after creation (`ttLC.LIQUID`), a Tonic completes its Pure Python `__init__` and immediately hands activation over to its own Catalyst. Once `ttLC.SPARKLING` begins (`ttse__on_start` and every Sparkle thereafter), **everything** executes strictly on that Tonic's own Catalyst thread.
* **Smart Copy Across Threads, Zero-Copy Within a Thread:** Within the same Catalyst, Python references pass directly at full speed. Only when a Sparkle call or `__init__` crosses from Catalyst A to Catalyst B does TaskTonic automatically run `_safe_copy()`:
  * Mutable containers (`dict`, `list`, `set`, `tuple`) are recursively copied so threads never share mutable state.
  * Standardized **`ttParcel`** envelopes isolate mutable inner payloads via `_tt_safe_copy()` with zero overhead for primitive-only fields.
  * Immutable primitives (`int`, `float`, `str`, `bool`, `bytes`, `None`), read-only `memoryview` / read-only NumPy arrays (`flags.writeable == False`), `ttTonic` references, and `_tt_thread_safe = True` infrastructure (`ttStore`, `StoreNode`, `PickSelection`, `ttCatalyst`) cross thread boundaries **zero-copy**.
* **Actively Guarded Boundaries:** Operations that would break actor isolation are actively blocked from outside the Tonic or thread—for example, calling `other_tonic.to_state(...)` raises `RuntimeError: Strict Encapsulation Error`, and calling framework operations inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`.

---

## 4. Choosing the Right Sparkling Pattern

| Scenario | Recommended Pattern |
| :--- | :--- |
| **Waiting for delays, timeouts, or schedules** | Use a `ttTimerSingleShot` or `ttTimerRepeat` Drop (never `time.sleep()`). |
| **Processing 100,000+ pure-Python items on `MainCatalyst`** | Use the **Chunked Iterator Pattern** (Section 5.2) so UI events, cancels, and timers slip in between chunks. |
| **Breaking down a growing Tonic cleanly** | Delegate to child Tonics (**Infusions**) on the same Catalyst (Section 5.3). |
| **Running hardware or a helper *only* during one mode** | Spawn a **State-Scoped Infusion** in `on_enter` and call `.finish()` in `on_exit` (Section 5.4). |
| **Heavy C-bound math (NumPy/OpenCV) or blocking I/O** | Assign the subsystem's root Tonic its own Catalyst via `_tt_flavor["catalyst"]` ([7. Understanding the ttCatalyst](understanding_ttcatalyst.md)). |
| **Sharing live data between distant branches** | Use a named `ttStore("name")` with `ttStoreWatch` / `ttStoreCollector` Drops ([6. Active Data Store](active_data_store.md)). |

---

## 5. Sparkling Patterns in Action

### 5.1 Fluid UIs Without Blocking or Thread Plumbing
Waiting two seconds in a GUI normally drags you into worker threads and signal marshaling. With Sparkles and timer Drops, the UI loop stays completely fluid in twenty lines of code:

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class DownloadWidget(ttTonic):
    def __init__(self):
        super().__init__(name="DownloadWidget")
        self.status_text = "Ready"

    def ttsc__on_start_clicked(self):
        self.log("Button clicked. Starting non-blocking download...")
        self.status_text = "Downloading..."
        ttTimerSingleShot(seconds=2.0, name="download_done")

    def ttse__on_tmr_download_done(self, parcel: ttTimerParcel):
        self.log("Download complete!")
        self.status_text = "Done!"
```

### 5.2 The Chunked Iterator (Cooperative Big Data Processing)
What if you need to iterate over a million items on `MainCatalyst`? Putting the entire loop in one Sparkle would stall the Catalyst for seconds.

**The Sparkling Solution:** Wrap the dataset in a Python iterator (`iter()`), process a crisp batch (e.g., 5,000 items) per Sparkle, and re-queue the next chunk at the back of the FIFO deque (`self._tts__process_chunk()`). Any timer, UI click, or `ttsc__cancel_job()` that arrived in the meantime executes cleanly between batches:

```python
from TaskTonic import ttTonic


class BigDataProcessor(ttTonic):
    def __init__(self):
        super().__init__(name="BigDataProcessor")
        self.data_iterator = None
        self.chunk_size = 5000
        self.processed_count = 0

    def ttse__on_start(self):
        self.to_state("idle")

    def ttsc_idle__start_job(self, dataset):
        self.log(f"Starting chunked job for {len(dataset)} items.")
        self.data_iterator = iter(dataset)
        self.processed_count = 0
        self.to_state("processing")
        self._tts__process_chunk()

    def ttsc_processing__cancel_job(self):
        self.log("Job cancelled by user between chunks!")
        self.data_iterator = None
        self.to_state("idle")

    def _tts_processing__process_chunk(self):
        """Processes one fast batch, then re-queues itself at the back of the FIFO deque."""
        try:
            for _ in range(self.chunk_size):
                item = next(self.data_iterator)
                self._do_fast_calculation(item)
                self.processed_count += 1

            self._tts__process_chunk()

        except StopIteration:
            self.log(f"Finished all {self.processed_count} items smoothly!")
            self.to_state("done")

    def _do_fast_calculation(self, item):
        _ = item * item
```

Notice how cleanly cancellation works: `ttsc__cancel_job()` runs between two chunks and switches state from `"processing"` to `"idle"`. When the already-queued `_tts__process_chunk` bubble surfaces next, `_tts_idle__process_chunk` does not exist, so the bubble pops harmlessly.

### 5.3 Tonic Layering (Infusions) & Object-Oriented Inheritance
Think **Tonic $\rightarrow$ short Sparkles**, and just as naturally **Tonic $\rightarrow$ Infusions** to delegate sub-tasks.

Because child Infusions inherit their parent's Catalyst by default, splitting a large Tonic into focused Infusions adds **zero thread overhead**—it simply organizes sub-tasks into clean, reusable, independently testable OOP components:

* **Automatic Supervision:** Instantiating a child inside `ttse__on_start()` (or any Sparkle) links `Base` $\rightarrow$ `Infusion` in `ttLedger` without passing `parent=self`. Finishing the parent finishes every child automatically.
* **Crucial Fate-Sharing (`crucial=True`):** Pass `crucial=True` at instantiation (`NetworkDownloader(crucial=True)`) or call `self.mark_crucial(child)` so that if a vital child finishes, teardown cascades upward to the parent as well.
* **Non-Crucial Completion (`ttse__on_infusion_finished`):** When a non-crucial child finishes, the parent stays alive and receives a `ttInfusionParcel` (`parcel.infusion`, `parcel.name`, `parcel.id`).
* **Direct `super()` Inside Overridden Sparkles:** Tonics are regular Python classes. When a subclass overrides a Sparkle and calls `super().ttsc__do(...)`, TaskTonic executes the parent's implementation as a **direct synchronous function call** on the same stack—*without* pushing an extra item onto the queue—keeping the entire overridden Sparkle one atomic bubble.

```python
from TaskTonic import ttInfusionParcel, ttTonic


class BaseDownloader(ttTonic):
    def ttsc__fetch_payload(self, url: str):
        self.log(f"Fetching update package from {url}...")
        if self._tt_parent:
            self._tt_parent.ttse__on_download_complete(
                {"version": "1.0.0", "ok": True}
            )


class AuthenticatedDownloader(BaseDownloader):
    def ttsc__fetch_payload(self, url: str):
        self.log("Attaching auth headers...")
        # Runs BaseDownloader.ttsc__fetch_payload synchronously (no extra queue hop!)
        super().ttsc__fetch_payload(url)


class OptionalTelemetry(ttTonic):
    def ttse__on_start(self):
        self.log("Sent startup ping.")
        self.finish()


class UpdateManager(ttTonic):
    def ttse__on_start(self):
        # Crucial child: linked atomically at instantiation
        self.downloader = AuthenticatedDownloader(
            name="UpdaterNet",
            crucial=True,
        )
        # Non-crucial child: finishing triggers ttse__on_infusion_finished on parent
        self.telemetry = OptionalTelemetry(name="TelemetryPing")
        self.to_state("idle")

    def ttse__on_infusion_finished(self, parcel: ttInfusionParcel):
        self.log(f"Non-crucial child '{parcel.name}' completed cleanly.")

    def ttsc_idle__run_update(self):
        self.to_state("downloading")
        # Whether this reply takes 1 microsecond or 1 day, UpdateManager looks identical
        self.downloader.ttsc__fetch_payload("[https://api.example.com/pkg](https://api.example.com/pkg)")

    def ttse_downloading__on_download_complete(self, payload: dict):
        self.log(f"Package {payload['version']} received. Applying update...")
        self.to_state("completed")
        # Finishing the parent automatically finishes 'UpdaterNet' too
        self.finish()
```

### 5.4 State-Scoped Infusions & Hardware (`on_enter` / `on_exit`)
Combining **Infusions** with **state hooks** is one of the cleanest patterns in Sparkling Programming. Inside `ttse_<state>__on_enter`, you can energize hardware or spin up a dedicated helper Infusion that should exist *only* while that state is active—and tear it down cleanly in `ttse_<state>__on_exit`:

```python
from TaskTonic import ttTimerRepeat, ttTonic


class LiveSensorPoller(ttTonic):
    def ttse__on_start(self):
        ttTimerRepeat(seconds=0.5, name="sample")

    def ttse__on_tmr_sample(self):
        if self._tt_parent:
            self._tt_parent.ttse__on_sample_ready(42.0)


class MachineController(ttTonic):
    def __init__(self):
        super().__init__(name="Machine")
        self.poller = None

    def ttse__on_start(self):
        self.to_state("standby")

    def ttsc_standby__start_run(self):
        self.to_state("running")

    def ttse_running__on_enter(self):
        self.log("Enabling motor relay & starting state-scoped poller")
        self.poller = LiveSensorPoller(name="RunPoller")

    def ttse_running__on_sample_ready(self, value: float):
        self.log(f"Live sample: {value}")

    def ttsc_running__stop_run(self):
        self.to_state("standby")

    def ttse_running__on_exit(self):
        # Always stop state-scoped Infusions and hardware in on_exit!
        self.log("Disabling motor relay & stopping state-scoped poller")
        if self.poller is not None:
            self.poller.finish()
            self.poller = None
```

> **Remember the Pair:** Whenever `on_enter` starts a state-scoped Infusion or switches hardware on, always pair it with `.finish()` (and hardware shutoff) inside `on_exit` so nothing keeps running after the Tonic leaves that state.

---

## 6. Do's, Don'ts & Pitfalls

* **DO think in flat steps, not deep call stacks:** Keep each Sparkle short (target under ~50ms). If a Sparkle exceeds `tasktonic/distiller/slow_sparkle_sec` (default `0.3s`), `ttScreenPrinter` highlights its duration in bright red (`[in 0.342s!!]`) so bottlenecks stand out immediately.
* **DO stay on one Catalyst by default:** Only introduce a dedicated Catalyst thread for independent timing/blocking I/O, heavy C-bound libraries, or GUI/selector event loops.
* **DO respect the Pure Python `__init__` contract:** Keep `__init__` strictly for plain Python attributes and `ttStore("name")` cursors. Put child Infusions, timers, Store Drops, `to_state()`, and `self.log()` in `ttse__on_start()`.
* **DO pair `on_enter` allocations with `on_exit` cleanup:** Any Infusion or hardware output activated in `ttse_<state>__on_enter` should be finished or released in `ttse_<state>__on_exit`.
* **DON'T mutate another Tonic's attributes or state directly:** Never write `other_tonic.counter = 5` or `other_tonic.to_state("active")` externally (`Strict Encapsulation Error`). Communicate through `other_tonic.ttsc__...()` or a shared `ttStore("name")`.
* **DON'T expect return values from Sparkles:** `res = self.ttsc__compute()` only queues a bubble, so `res` is always `None`. For a synchronous helper inside the *same* Tonic, use a plain Python method without a Sparkle prefix (e.g., `def _calculate_checksum(self):`).

---

## 7. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Sparkle Prefixes & OOP Dispatch

| Prefix / Construct | Role | Behavior |
| :--- | :--- | :--- |
| **`ttsc__`** | Public Command Sparkle | Queued FIFO; exactly one `__` (`ttsc__act` or `ttsc_<state>__act`). |
| **`ttse__`** | Event & Hook Sparkle | Queued FIFO/priority; exactly one `__` (`ttse__on_start`, `ttse_<state>__on_enter`). |
| **`tts__` / `_tts__`** | Internal Cooperative Step | Queued FIFO; ideal for step-by-step plans and chunked iterators. |
| **`_ttss__`** | Framework System Sparkle | Reserved for TaskTonic internals. |
| **Custom (`_tt_custom_prefixes`)** | Domain / GUI Binding (e.g., `ttqt__`, `scoop__`) | Multiple `__` segments allowed (`ttqt_IDLE__btn_ok__clicked`). |
| **`super().ttsc__...()`** | Subclass Sparkle Override | Direct synchronous call on the current stack (no extra queue hop). |

### Supervision & Thread-Boundary Guarantees

| Member / Mechanism | Behavior |
| :--- | :--- |
| `self._tt_parent` | Reference to the creating Base Tonic (`None` for root Tonics, Singletons, and Services). |
| `ChildTonic(..., crucial=True)` / `self.mark_crucial(child)` | Links parent fate to child; finishing the child cascades upward to the parent. |
| `ttse__on_infusion_finished(self, parcel: ttInfusionParcel)` | Parent event triggered when a *non-crucial* child finishes (`parcel.infusion`, `parcel.name`, `parcel.id`). |
| `_safe_copy()` boundary | Zero-copy within the same Catalyst; across Catalysts, recursively copies mutable containers while passing primitives, `ttTonic`, read-only `memoryview`/NumPy buffers, and `_tt_thread_safe = True` objects zero-copy. |

---

## 8. Next Steps & Living Blueprints

* **Continue Learning:** [3. Timers & Drops](timers_without_waiting.md)
* **Under the Hood:** [Catalyst Engine & Context Routing](../under_the_hood/catalyst_engine_context_routing.md)
* **Living Architecture Blueprints:**
  * [01. Single Tonic Lifecycle & Zombie Shield](../under_the_hood/traces/01_tonic_lifecycle.md)
  * [02. Supervision Tree (Crucial vs. Non-Crucial)](../under_the_hood/traces/02_supervision_tree.md)