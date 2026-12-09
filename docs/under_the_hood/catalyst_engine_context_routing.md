# Under the Hood: Catalyst Engine, Follow-Up Queueing & Context Routing

TaskTonic delivers crisp cooperative concurrency, clean multi-Catalyst isolation, and deterministic virtual-time testing without asking user code for a single lock. This document opens up `ttCatalyst` to show how its engine ticks: single-deque FIFO/follow-up scheduling, the modular `_pump_once()` loop and extension hooks, atomic `DEPLETING` retirement, Clear-Check-Wait synchronization, `_safe_copy()` cross-thread marshaling, `ttContext` isolation, and the actively enforced thread-boundary guards.

---

<div class="tt-tech" markdown="1">

> **From Tonic to Tech**
>
> * **`self._queue` (`collections.deque`):** A *C-Level Atomic MPSC Double-Ended Queue* where regular Sparkles use `append()` (FIFO) and follow-ups use `appendleft()` (LIFO priority).
> * **`_staging_follow_ups` & `_pending_fast_forwards`:** *Per-Sparkle Transaction Buffers* preserving exact order for state transitions / service accounting and deferring virtual clock jumps until current-timestamp work completes.
> * **Modular Loop (`_pump_once` + `_wait_for_work` + `_poll_io`):** *Pluggable Event-Loop Kernel* shared by standard thread Catalysts, GUI Catalysts (Qt/Tkinter), and OS `selectors` Catalysts.
> * **Clear-Check-Wait Pattern:** *Lock-Free Event Synchronization Idiom* preventing lost wake-up signals between producer threads and sleeping Catalysts.
> * **Atomic Depletion Lock Order:** Strict lock hierarchy (`ledger._lock` $\rightarrow$ `_lifecycle_lock` $\rightarrow$ `_drops_lock`) preventing stranded Tonics during `DEPLETING` Catalyst resurrection.

</div>

---

## 1. Atomic Catalyst Registration & Single-Deque Scheduling

### 1.1 Atomic Creation (`ttCatalyst.__new__` & `_init_core`)
`ttCatalyst` carries `_tt_thread_safe = True` and is indexed by name in `ttLedger._catalysts`. Both `ttCatalyst(name=...)` and `ledger.get_or_create_catalyst(...)` allocate and initialize new Catalysts atomically under `ledger._lock`, guaranteeing that concurrent threads requesting the same Catalyst name always receive a single instance and spawn at most one OS worker thread.

### 1.2 FIFO vs. Follow-Ups (`_staging_follow_ups`)
A `ttCatalyst` manages all work orders using a single `collections.deque` (`self._queue`) paired with a per-Sparkle staging buffer (`self._staging_follow_ups`):

1. **Regular Sparkles (`push_fifo`):**
   Calling `target.ttsc__action()` invokes `catalyst.push_fifo(work_order)`, which runs `self._queue.append(work_order)` (back of deque) and calls `self.wake()`. Because `deque.append()` and `deque.popleft()` are atomic in CPython, multiple producer threads push concurrently with zero lock contention.
2. **Immediate Follow-Ups (`push_follow_up`):**
   Used for state transitions (`on_exit` $\rightarrow$ `_ttss__set_layer_state` $\rightarrow$ `on_enter`) and Service client hooks (`ttse__on_service_base_added` / `ttse__on_remove_service_base`). While `self._in_sparkle` is `True` on the Catalyst's own thread, `push_follow_up()` appends steps in chronological order `[Step 1, Step 2, Step 3]` into `self._staging_follow_ups`.
3. **Reversing onto the Front of the Deque:**
   In the `finally` block of `_process_work_order()`, the Catalyst pushes `reversed(self._staging_follow_ups)` via `self._queue.appendleft(follow_up)`:
   * First `Step 3` (`on_enter`), then `Step 2` (`_ttss__set_layer_state`), then `Step 1` (`on_exit`) land at index `0`.
   * The front of `self._queue` is now `[Step 1, Step 2, Step 3, ...older FIFO items...]`. Even nested transitions staged inside `on_exit` insert cleanly ahead of the next step.
4. **Deferred Virtual Clock Jumps (`queue_fast_forward`):**
   In virtual-time testing, `ttDistillerScenario` queues `fast_forward_sec` actions onto `self._pending_fast_forwards`. `_pump_once()` executes a pending fast-forward only once `self._queue` is empty for the current timestamp—ensuring `on_enter` hooks always run at the pre-jump timestamp before the clock advances.

---

## 2. The Modular Loop (`_pump_once`), Clear-Check-Wait & Atomic Depletion

`ttCatalyst._execution_loop()` delegates each iteration to two clean methods so GUI and I/O subclasses can reuse the exact same scheduling semantics:

### 2.1 One Non-Blocking Step (`_pump_once() -> "busy" | "idle" | "yield" | "stop"`)

1. Checks immediate test yield (`_yield_requested`) and clean post-scenario yield (`_scenario_complete_flag` when `_queue` and `_staging_follow_ups` are empty).
2. Checks for `_STOP_SENTINEL` at the head of `_queue`.
3. **Expired Drops First:** Under `_drops_lock`, checks `self.drops[0].trigger_at <= self.now()`. If expired, `_evaluate_drops()` pops each due Drop, invokes `drop.process(current_time)` outside `_drops_lock`, and re-inserts repeating Drops with `bisect.insort`.
4. **Execute Next Sparkle:** Pops one work order from `_queue`, executes `_process_work_order()` inside `ledger.context.execution_scope(...)`, and calls `self._poll_io()` (used by Selector Catalysts to perform a non-blocking `select(0.0)` and prevent I/O starvation under heavy queue load).
5. **Pending Fast-Forwards:** If `_queue` is empty, executes one entry from `_pending_fast_forwards`.
6. **Scenario Drain Notification:** If `is_main` and an active scenario is waiting on a drain-to-completion step, notifies `distiller.on_sparkle_end(self)`.
7. **Atomic Depletion Check (`_try_complete_depletion`):** If draining with zero active Tonics, zero Drops, and empty queues, retires the Catalyst atomically.

### 2.2 The Clear-Check-Wait Pattern (`_wait_for_work`)
To prevent the classic **lost wake-up race** (where a producer thread pushes work and sets `_wake_event` just before the Catalyst calls `_wake_event.clear()`), `_wait_for_work()` clears the event **first** and re-reads every wake condition **afterward**:

```python
# 1. CLEAR the wake event FIRST
self._wake_event.clear()
now = self.now()

# 2. RE-READ lifecycle & Drop deadline AFTER clearing
with self._lifecycle_lock:
    is_sparkling = self._sparkling
    should_deplete = self._draining and not self._active_tonics

with self._drops_lock:
    next_trigger = self.drops[0].trigger_at if self.drops else None

if (
    self._queue
    or self._pending_fast_forwards
    or self._yield_requested
    or not is_sparkling
    or (should_deplete and next_trigger is None)
    or (next_trigger is not None and next_trigger <= now)
    or getattr(self, "_scenario_complete_flag", False)
):
    return

# 3. WAIT safely: any push or add_drop after step 1 re-sets _wake_event immediately
timeout = max(0.0, next_trigger - now) if next_trigger is not None else 60.0
self._wake_event.wait(timeout=timeout)
```

### 2.3 Atomic `DEPLETING` Retirement & Resurrection Safety
When the last Tonic on a `DEPLETING` background Catalyst finishes, another thread might create a brand-new Tonic targeting the same Catalyst name at the exact same microsecond. `_try_complete_depletion()` prevents stranding that Tonic by holding locks in strict canonical order (**`ledger._lock` $\rightarrow$ `_lifecycle_lock` $\rightarrow$ `_drops_lock`**):

* If `_active_tonics`, `drops`, `_queue`, `_pending_fast_forwards`, or `_staging_follow_ups` is non-empty, depletion aborts.
* Otherwise, it sets `_sparkling = False`, `_retired = True`, `_depleted_in_loop = True`, and calls `ledger.unregister_catalyst(self.id, catalyst=self)` while holding `ledger._lock`.
* If a concurrent `ttTonic._core_init()` grabbed the retiring Catalyst just before unregistration, `catalyst.tonic_registered(self)` sees `_retired == True`, returns `False`, and `_core_init()` immediately calls `get_or_create_catalyst()` to spawn a fresh Catalyst thread.

---

## 3. Cross-Thread Argument Marshaling (`_safe_copy`)

Within the same Catalyst, Sparkle calls pass Python object references directly at zero copy cost. Whenever a Sparkle call (`_queue_sparkle`) or Tonic instantiation (`_wrap_subclass_init`) crosses from one Catalyst to another (`ledger.context.get_catalyst() is not target.catalyst`), TaskTonic automatically isolates `args` and `kwargs` through `_safe_copy(obj)`:

| Object Type | Handling in `_safe_copy(obj)` | Rationale |
| :--- | :--- | :--- |
| Primitives (`int`, `float`, `str`, `bool`, `bytes`, `None`) | Returned as-is (zero-copy) | Immutable in Python. |
| Read-only `memoryview` / read-only NumPy arrays (`flags.writeable is False`) | Returned as-is (zero-copy) | Safe high-throughput transfer for DSP/ADC buffers. |
| `ttParcel` subclasses | Calls `obj._tt_safe_copy(_safe_copy)` | Zero-copy when all inner fields are primitive; copies mutable inner dicts/lists/samples safely. |
| `ttTonic` (`_tt_init_lock`) or `_tt_thread_safe = True` (`ttStore`, `StoreNode`, `PickSelection`, `ttCatalyst`) | Returned by reference (zero-copy) | Enables safe cross-thread Tonic handles and lock-protected Store cursors without `deepcopy` errors on internal locks. |
| `dict`, `list`, `tuple`, `set` | Recursively copied element-by-element | Isolates mutable structures while preserving embedded `ttTonic`/`ttStore` references inside them. |
| Other custom Python objects | `copy.deepcopy(obj)` (fallback to `obj` if uncopyable) | Safe default isolation across threads. |

---

## 4. Thread-Local Context & Execution Isolation (`ttContext`)

`ttContext` (stored on `ttLedger().context`) isolates per-thread execution metadata using Python's `contextvars.ContextVar` and a dedicated `threading.local()` for the init-guard:

* **`execution_scope(base_tonic, catalyst, sparkle_name, log_tag)`:** Set by `ttCatalyst._process_work_order()` around every Sparkle. Exposes `get_base()`, `get_catalyst()`, `get_calling_sparkle()`, and `get_active_log_tag()`, restoring tokens automatically in `finally`.
* **`override_caller(caller_name)`:** Thread-local `ContextVar` context manager used by `ttDistillerScenario` during `trigger_sparkle`, `alter_param`, `reply_from_placebo`, and custom `callback` hooks so trace caller labels (`from: Tester`) never leak to concurrent background Catalysts.
* **`init_guard_scope(tonic)` & `assert_not_in_init(action_desc)`:** Thread-local guard active during Pure Python `__init__`, immediately rejecting any TaskTonic operation on the constructing thread without affecting other Catalysts.

---

## 5. Thread-Boundary Protection Matrix

TaskTonic does not merely *recommend* thread discipline—it actively enforces isolation at every sensitive boundary:

| Guarded Operation | Allowed Context | Enforced Behavior When Violated |
| :--- | :--- | :--- |
| **`to_state()` / `to_sub_state()`** | Only inside a Sparkle executing on the Tonic itself (`get_base() is self`). | Raises `RuntimeError: Strict Encapsulation Error`. |
| **Spawning `ttTonic`, `ttDrop`, `to_state()`, `log()`, or Sparkles** | Only outside `__init__` (`ttse__on_start` and subsequent Sparkles). | Raises `RuntimeError: Pure Python __init__ Violation`. |
| **Creating `ttTimer*`, `ttStoreWatch`, `ttStoreCollector`** | Only inside an active Tonic execution scope. | Raises `RuntimeError` (no owning Tonic/Catalyst bound). |
| **Cross-Catalyst Sparkle / `__init__` arguments** | Same Catalyst = zero-copy; different Catalyst or foreign OS thread = isolated. | Automatically runs `_safe_copy()` on mutable containers and `ttParcel` payloads. |
| **`ttDistillerScenario` `@Name` inspection (`check`, `dassert`, `alter_param`)** | Same Catalyst, or target declares `_tt_thread_safe = True` (`ttStore`, `StoreNode`, `PickSelection`). | Aborts scenario and raises `RuntimeError` on illegal cross-Catalyst Tonic access. |
| **Foreign OS thread entry (`paho-mqtt`, `pyserial`, SDKs)** | `tonic.ttsc__...()`, `tonic.ttse__...()`, and `ttStore("name")[path] = val`. | Safe via `_safe_copy()` + atomic MPSC `deque.append()` or `ttStore` `RLock`; direct state/Drop calls are blocked. |

---

## 6. Architectural Performance Insights & Design Rules

Benchmarking Sparkle throughput across Catalysts and log modes highlights four practical CPython/OS rules:

1. **The Single-Thread Supremacy Rule (>3× Throughput):**
   In continuous Sparkle-streaming benchmarks between two Tonics, running both on a **single Catalyst** processes **over 3× as many Sparkles per second** as splitting them across two Catalyst threads. Pure-Python Sparkles on one Catalyst execute via C-speed atomic `deque.popleft()` without OS context switches, wake-up signaling, GIL contention, or `_safe_copy()` overhead. **Never use multiple Catalysts to parallelize pure-Python micro-computations.**
   > *Note on Real Workloads:* Worst-case ping-pong forces a thread switch on every single Sparkle. In real applications, one cross-thread Sparkle usually triggers a local cascade of internal Sparkles on the receiving Catalyst—which run at full single-thread speed.
2. **The I/O Isolation Rule:**
   Use separate Catalysts for **blocking I/O, C-bound libraries (NumPy, OpenCV, SQLite), or UI event-loop isolation**, where Python releases the GIL or the OS waits on sockets/devices. Grouping an entire subsystem under one root Tonic on a dedicated Catalyst keeps all intra-subsystem communication zero-copy and fast.
3. **The `QUIET` Mode Sweet Spot:**
   `FULL` logging emits `SC`, `SS`, `SL`/`FS`, and `SE` traces per Sparkle. `QUIET` mode defers emission into a single `sparkle_packed` block only when something logs or transitions state—roughly doubling throughput over `FULL` while preserving diagnostic context. Use `"OFF"` or `"STEALTH"` (or `tasktonic/distiller = "off"`) for maximum production throughput.
4. **The Terminal Output Bottleneck:**
   Synchronous console formatting and terminal I/O are orders of magnitude slower than Sparkle dispatch. Decoupling `ttScreenPrinter` onto its own `AMBIENT` `DistillerCatalyst` prevents terminal output from stalling application Catalysts, and automated test suites should set `"tasktonic/distiller/output": "none"` unless actively inspecting live logs.

---

## 7. Related Guides & Living Blueprints

* **Architecture Overview:** [Framework Architecture & Class Map](framework_architecture_class_map.md) | [Lifecycle & Initialization](lifecycle_initialization.md) | [Distiller & Scenario Engine](distiller_scenario_engine.md)
* **Core Concepts:** [2. Sparkling Programming](../core_concepts/sparkling_programming.md) | [7. Understanding the ttCatalyst](../core_concepts/understanding_ttcatalyst.md) | [9. Production, Errors & External Threads](../core_concepts/production_errors_external_threads.md)
* **Living Architecture Blueprints:** [05. Reactive ttStore Pipeline (Cross-Catalyst Processor)](traces/05_store_reactive_pipeline.md)