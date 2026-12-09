# TaskTonic API Reference

This document provides a concise technical reference for all core classes, declarative `_tt_flavor` schemas, naming conventions, standardized `ttParcel` payloads, and public methods in TaskTonic v0.3.

---

## 1. Declarative Configuration (`_tt_flavor` & Class Flags)

Every `ttTonic` subclass can define a class-level `_tt_flavor` dictionary. Dictionaries are inherited and merged across the MRO (subclass keys override base class keys) and validated at class creation time (`__init_subclass__`).

```python
class MyTonic(ttTonic):
    _tt_thread_safe = False                   # True on lock-protected services/payloads
    _tt_custom_prefixes = ("scoop",)          # Optional custom UI/binder Sparkle prefixes

    _tt_flavor = {
        "name": "CustomDefaultName",          # str: Default instance name
        "scope": "SERVICE",                   # str: 'SINGLETON' or 'SERVICE'
        "log_mode": "QUIET",                  # str: 'OFF', 'QUIET', 'FULL', or 'STEALTH'
        "force_stealth": False,               # bool: Contagious stealth across creation tree
        "shutdown_mode": ttShutdownMode.DEPLETING,
        "catalyst": {                         # str (catalyst name) OR dict:
            "name": "WorkerCatalyst",         # str: Catalyst identifier in Ledger
            "type": ttCatalyst,               # type: Catalyst class to instantiate
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }
```

* **`_tt_thread_safe = True` (Class Attribute):** Marks a class (such as `ttStore`, `StoreNode`, `PickSelection`, `ttParcel`, `ttCatalyst`, or a custom thread-safe Service) as safe for concurrent access. This serves two purposes:
  1. Bypasses `copy.deepcopy()` inside `_safe_copy()` when passing instances across Catalyst boundaries. *(Note: `ttParcel` subclasses still invoke `_tt_safe_copy()` to isolate mutable inner payloads).*
  2. Permits cross-catalyst `@TonicName` reads/writes during `ttDistillerScenario` `check`, `dassert`, and `alter_param`.
* **`_tt_custom_prefixes` (Class Tuple):** Defaults to `("scoop",)`. Subclasses (such as PySide6 or Tkinter adapters) can extend this tuple (e.g., `("scoop", "ttqt")`). Custom prefixes may contain multiple `__` separators (e.g., `ttqt_IDLE__btn_start__clicked`), whereas core prefixes strictly allow exactly one `__`.

> **Legacy V0.2 Flags Removed:** Class attributes such as `_tt_is_service`, `_tt_base_liquid`, `_tt_force_name`, `_tt_auto_finish_without_infusions`, `_tt_non_critical_infusion`, `_tt_force_log_mode`, and `_tt_force_stealth_logging` raise a `TaskTonicSyntaxError` at import time.

---

## 2. Sparkle Prefixes, State Syntax & Tightened Zombie Shield

Method names starting with a recognized prefix and containing `__` are automatically wrapped as asynchronous Sparkles:

| Prefix | Role | Executed During `FINISHING`? | Executed During `FINISHED`? |
| :--- | :--- | :--- | :--- |
| **`ttsc__`** | Public Command Sparkle | No (dropped) | No |
| **`ttse__`** | Event / Callback Sparkle | **Only `ttse__on_exit`, `ttse__on_finishing`, `ttse__on_finished`** | **Only `ttse__on_finished`** |
| **`tts__` / `_tts__`** | Internal / Private Sparkle | No (dropped) | No |
| **`_ttss__`** | Internal Framework System Sparkle | **Only `_ttss__set_layer_state`, `_ttss__complete_finish`** | No |
| **`scoop__`** *(or custom)* | Custom UI / External Binder Prefix | No (dropped) | No |

**State-Specific Routing Syntax:**

* **Layer 0, Primary State:** `<prefix>_<primary>__<action>` (e.g., `ttsc_idle__start`)
* **Layer 0, 2D State (`Primary.Secondary`):** `<prefix>_<primary>_<secondary>__<action>` (e.g., `ttsc_active_heating__abort`)
* **Layer `N` (`N > 0`), Primary State:** `<prefix>_<N>_<primary>__<action>` (e.g., `ttse_1_blinking__on_enter`)
* **Layer `N` (`N > 0`), 2D State:** `<prefix>_<N>_<primary>_<secondary>__<action>` (e.g., `_tts_1_led_on__toggle`)

**FastCall Parcel Arity Modes:**
Sparkle methods automatically adapt to single-parcel events (`ttTimerParcel`, `ttStoreParcel`, `ttServiceParcel`, `ttInfusionParcel`, `ttStartParcel`, `ttStateParcel`):

* `(self)`: Extra parcel argument is discarded (and lazy parcels like `ttStartParcel`/`ttStateParcel` are not even allocated).
* `(self, parcel)`: Receives the parcel (or `None` if called empty).
* `(self, parcel=default)`: Uses `default` if called empty.
* `(self, a, b, ...)` / `(*args, **kwargs)`: Standard multi-argument dispatch.

---

## 3. Core Classes

### 3.1 `ttTonic`
Unified base class for all application components (combines `ttTonicSparkleMixin`, `ttTonicStateMixin`, and `ttTonicLifecycleMixin`).

**Pure Python `__init__` Contract:**

* `__init__(self, name=None, catalyst=None, crucial=False, payload=None)`: Captures framework options (`name`, `catalyst`, `crucial`, `payload`) for post-init registration.
* During `__init__`, `init_guard_scope` blocks instantiating child Tonics/Singletons/Services, creating `ttDrop`s/timers/watchers, invoking Sparkles, `to_state()`, `to_sub_state()`, `log()`, `mark_crucial()`, and `tt_direct()` (raising `RuntimeError: Pure Python __init__ Violation`).
* Pure Python setup and thread-safe `ttStore("name")` / `StoreNode` cursor creation (`.at(...)`) are allowed in `__init__`.
* If an exception occurs inside `__init__`, the Tonic is never registered in `ttLedger` and any pending Singleton/Service slot is rolled back cleanly.
* Constructor arguments passed to a Tonic bound to a *different* Catalyst are automatically isolated via `_safe_copy()`.

**Attributes & Properties:**

* `self.id` (`int`): Unique ID assigned by `ttLedger`.
* `self.name` (`str`): Instance name.
* `self.life_cycle` (`ttLC`): Current lifecycle phase (`ttLC.LIQUID=0`, `ttLC.SPARKLING=1`, `ttLC.FINISHING=2`, `ttLC.FINISHED=3`). Helpers: `.is_liquid()`, `.is_sparkling()`, `.is_in_use()`, `.is_finishing()`, `.is_finished()`.
* `self.catalyst` (`ttCatalyst`): The execution engine bound to this Tonic.
* `self.ledger` (`ttLedger`): Reference to the central singleton registry.
* `self.distiller` (`ttDistiller | _NullDistiller`): Reference to the active Distiller.
* `self._tt_parent` (`ttTonic | None`): The topology base Tonic that created this instance.

**Core & Lifecycle Methods:**

* `mark_crucial(infusion: ttTonic) -> ttTonic`: Marks a child infusion as crucial (if the child already finished before this call, immediately calls `self.ttsc__finish()`). Prefer passing `crucial=True` at child instantiation for atomic race-free registration.
* `finish()` / `ttsc__finish()`: Initiates atomic teardown (marks `FINISHING` in `ttLedger`, evicts `SINGLETON`/`SERVICE` lookup entries, exits states, activates tightened Zombie Shield, removes Drops, unregisters from Ledger, cascades `ttsc__finish()` to child infusions, crucial base, and orphaned services).
* `log(message=None, markers: list = None, probes: dict = None)`: Emits a log trace unless `_resolved_log_mode` is `'STEALTH'` or `'OFF'`.
* `tt_direct(sparkle_name: str, *args, **kwargs)`: Synchronously executes the generic method of `sparkle_name` on the current stack frame.
* `tt_test_alter(param_name: str, new_value: Any)`: Testing hook to safely mutate an attribute under an execution scope and emit a `test_alter` system trace.

**State Machine Methods:**

* `get_state(layer: int = 0) -> tuple[Any, Any]`: Returns the current `(primary, secondary)` tuple for `layer` (defaults to `(None, None)`).
* `to_state(state: str | tuple[str, str] | None, layer: int = 0, payload: Any = None)`: Stages a transition on `layer` to a primary state (`'idle'`), a 2D state (`('active', 'heating')`), or `None`, with an optional `payload` delivered in `ttStateParcel`. Committed at the end of the current Sparkle via `_ttss__set_layer_state`.
* `to_sub_state(sub_state: str | None, layer: int = 0, payload: Any = None)`: Stages a transition to `(current_primary, sub_state)` on `layer`.

**Standard Overridable Hooks (`ttse__`):**

* `ttse__on_start(self)` / `ttse__on_start(self, parcel: ttStartParcel)`: Queued automatically after outermost `__init__` succeeds.
* `ttse__on_enter(self)` / `ttse_<state>__on_enter(self, parcel: ttStateParcel)`: Queued upon entering a state.
* `ttse__on_exit(self)` / `ttse_<state>__on_exit(self, parcel: ttStateParcel)`: Queued upon exiting a state.
* `ttse__on_finishing(self)`: Queued when teardown begins (after state `on_exit` hooks).
* `ttse__on_finished(self)`: Queued at the very end of `_ttss__complete_finish()`.
* `ttse__on_service_base_added(self, parcel: ttServiceParcel)`: Queued on a `SERVICE` Tonic (strictly on the Service's Catalyst) whenever a client connects.
* `ttse__on_remove_service_base(self, parcel: ttServiceParcel)`: Queued on a `SERVICE` Tonic whenever a bound client finishes.
* `ttse__on_infusion_finished(self, parcel: ttInfusionParcel)`: Queued on a parent Tonic when a **non-crucial** child infusion finishes (only dispatched if overridden).

---

### 3.2 `ttFormula(ttTonic)`
Application and test entry point.

* `MyFormula.brew(*args, **kwargs) -> ttFormula`: Official bootstrapper. Runs `_bootstrap_environment(kwargs)` (initializing `ttTime`, `ttLedger`, `ledger.formula`, `MainCatalyst`, and `GlobalDistiller` / `_NullDistiller`) before instantiating the Formula.
* `__init__(name=None, **kwargs)`: Automatically calls `_bootstrap_environment` in `__new__` if not already brewed. Accepts runtime overrides `distiller="off" | "logging" | "testing"` (or `bool`) and `real_time=bool`.
* `creating_formula() -> dict | tuple | None`: Override to return initial key-value pairs for `self.ledger.formula`.
* `creating_starting_tonics()`: Override to instantiate initial root Tonics (executed during `_ttss__startup_routine()`).
* `sparkle() -> ttFormula`: Production/logging run. Starts all Catalysts, unfreezes time, drains `MainCatalyst` to completion, logs final Ledger dump (if distiller active), and shuts down root Tonics.
* `distilling(real_time: bool = None, boot: bool = False) -> ttDistiller`: Configures virtual/real time, enables trace buffering, optionally boots startup Sparkles (`boot=True`), and returns `self.distiller`.
* `finish_distilling(timeout_sec: float = 2.0, reset_framework: bool = False)`: Gracefully drains and shuts down the application after testing, optionally resetting `ttLedger` and `ttTime`.
* `dlog(message, markers=None, probes=None, is_note=False)`: Emits a tester log (`DL` or `DN`) via the Distiller.
* `reset_framework()`: Stops all Catalysts and resets `ttLedger` (including named `ttStore`s and Tonic caches) and `ttTime`.

---

### 3.3 `ttCatalyst` & `ttShutdownMode`
Standalone lock-free MPSC execution engine (`_tt_thread_safe = True`) with modular extension hooks for GUI (`Qt`/`Tkinter`) and I/O (`selectors`) subclasses.

* `ttShutdownMode`: Enum with values `DEPLETING` (`0`), `AMBIENT` (`1`), `SUSTAINED` (`2`).
* `ttCatalyst(name="MainCatalyst", shutdown_mode=ttShutdownMode.DEPLETING, is_main=False)`: Atomically returns existing Catalyst if `name` is already registered in `ttLedger`, or creates and registers a new one under `ledger._lock`.
* **Runtime & Queue Methods:**
  * `now() -> float` / `is_current_thread() -> bool` / `wake()`
  * `push_fifo(work_order)` / `push_follow_up(work_order)` / `queue_fast_forward(ff_callable)`
  * `add_drop(drop: ttDrop)` / `remove_drop(drop: ttDrop)`
  * `register_ambient(child_catalyst)` / `tonic_registered(tonic) -> bool` / `tonic_unregistered(tonic)`
  * `start()` / `stop()` / `request_stop()` / `request_yield()` / `drain_to_completion()`
* **Subclass Extension Hooks:**
  * `wake()`: Signal OS/GUI event loop.
  * `_pump_once() -> str`: Executes one non-blocking step (`"busy" | "idle" | "yield" | "stop"`).
  * `_wait_for_work()`: Clear-Check-Wait sleep hook.
  * `_get_next_drop_timeout(default_timeout=60.0) -> float`
  * `_poll_io()`: Non-blocking I/O poll hook invoked between queued Sparkles.
  * `_on_loop_exit()`: Cleanup hook called on permanent loop exit (not on test yield).

---

### 3.4 `ttLedger`, `ttContext` & `ttTime`

**`ttLedger` (Thread-Safe Singleton):**

* `ledger.formula` (`ttStore`): Anonymous, thread-safe hierarchical configuration Store.
* `register_tonic(tonic, base=None, crucial=False, initial_client=None) -> int`
* `mark_finishing(tonic)` / `try_mark_service_finishing_if_orphaned(tonic) -> bool`
* `unregister_tonic(tonic_id) -> (success, child_ids, base_id, was_crucial, affected_services, orphaned_services)`
* `get_and_bind_service(service_name, client_id=None)` / `bind_service_client(service_id, client_id) -> bool` / `is_service_orphaned(service_id) -> bool`
* `mark_crucial(tonic_id: int) -> bool`
* `register_substitution(target_cls, replacement_cls, forced_name=None)` / `get_substitution(target_cls)` / `clear_substitutions()`
* Lookups & Snapshots: `get_tonic_by_name(name)`, `get_tonic_by_id(tid)`, `get_singleton(name)`, `get_service(name)`, `get_catalyst(name)`, `get_or_create_catalyst(...)`, `get_all_catalysts()`, `get_all_tonics()`, `get_root_tonic_ids()`.
* `sdump() -> str`: ASCII tree representation of active Tonics, lifecycles, crucial flags, Singletons, and Services.

**`ttTime`:**

* `initialize(real_time: bool = True, virtual_epoch: float = None)` / `reset()`
* `set_virtual_epoch(epoch_timestamp: float)` / `wall_offset() -> float`: Anchors wall-clock calendar time for scheduled timers (`TaskTonic.ttCraft`) in virtual-time tests.
* `now() -> float` / `freeze()` / `unfreeze()` / `fast_forward(seconds: float)`

---

### 3.5 Standardized Event Parcels (`TaskTonic.ttParcel`)

All core TaskTonic events deliver lightweight, `__slots__`-backed `ttParcel` subclasses (`_tt_thread_safe = True`) that isolate mutable inner payloads automatically across Catalyst boundaries via `_tt_safe_copy()`:

| Class | Delivered To | Key Attributes & Methods |
| :--- | :--- | :--- |
| **`ttParcel`** | Base class for custom parcels | Safe-by-default `_tt_safe_copy(copy_fn)` across Catalyst boundaries. |
| **`ttTimerParcel`** | `ttse__on_tmr_<name>` / `ttse__on_<name>` / `ttse__on_timer` | `.name`, `.payload` (aliases `.val`, `.parcel`), `.trigger_at`, dict helpers (`get`, `[]`, `in`). |
| **`ttStoreParcel`** | `ttStoreWatch` & `ttStoreCollector` handlers | `.val` (aliases `.parcel`, `.payload`), `.prev` (`.old`), `.prev_notified`, `.delta_since_notify`, `.samples`, `.count`, `.dropped`, `.history(n=None)`, `.get_back(steps)`, `.avg(window=None)`, `.min()`, `.max()`, `.sum()`, `.with_val(new_val)`, `.timestamp`, `.prev_notified_at`, `.dt`, `.path`, `.subpath`, `.key`, `.trigger_path`, `.trigger_key`, `.node`, `.list_root`, `.source`, `.reason`, dict/sequence helpers (`get`, `[]`, `in`, `iter`, `len`). |
| **`ttServiceParcel`** | `ttse__on_service_base_added`, `ttse__on_remove_service_base` | `.client`, `.args`, `.kwargs`, `.client_count`, `.is_new_client`, `.is_first`, `.is_last`, dict helpers on `.kwargs` (`get`, `[]`, `in`). |
| **`ttInfusionParcel`** | `ttse__on_infusion_finished` | `.infusion`, `.name`, `.id`. |
| **`ttStartParcel`** | `ttse__on_start(self, parcel)` *(lazy)* | `.args`, `.kwargs`, `.payload` (alias `.val`), dict helpers on `.kwargs`. |
| **`ttStateParcel`** | `on_exit(self, parcel)` / `on_enter(self, parcel)` *(lazy)* | `.old_state`, `.new_state`, `.old_primary`, `.old_sub`, `.new_primary`, `.new_sub`, `.layer`, `.payload` (alias `.val`). |

---

### 3.6 `ttDrop` & Timers (`ttTimer*` & `TaskTonic.ttCraft`)

**`ttDrop(name=None, on_trigger=None, payload=None)`:**

* Base class for Catalyst-linked helpers. Must be instantiated inside a `ttTonic` Sparkle (blocked in `__init__`).
* `remove()` / `process(reference_time: float) -> float` / `reload(reference_time: float)`

**Relative Timers (`TaskTonic`: `ttTimerSingleShot`, `ttTimerRepeat`, `ttTimerPausing`):**

* `__init__(seconds=0.0, minutes=0.0, hours=0.0, days=0.0, name=None, on_trigger=None, payload=None)` (`ttTimerPausing` adds `start_paused=False`).
* Auto-routing order (most specific first): `ttse__on_tmr_<name>` $\rightarrow$ `ttse__on_<name>` $\rightarrow$ `ttse__on_timer`.
* Fluent controls: `.start()`, `.stop()`, `.restart()`, `.change_timer(...)`, plus `.pause()` / `.resume()` on `ttTimerPausing`.

**Scheduled Calendar Timers (`TaskTonic.ttCraft`):**

* `ttTimerEveryYear`, `ttTimerEveryMonth`, `ttTimerEveryWeek`, `ttTimerEveryDay`, `ttTimerEveryHour`, `ttTimerEveryMinute`, plus `stime(ts)` formatting helper.
* Support wall-clock rollover, DST transitions, negative indices (`day=-1`, `in_week=-1`), ISO week numbers, and virtual-time testing via `ttTime.set_virtual_epoch()`.

---

### 3.7 Data Store, Reactive Drops & Processors (`ttStore`, `ttStoreDrops`, `ttStoreProcessor`)

**`ttStore` (`TaskTonic.ttStore`):**
Pure Python, zero-dependency, `RLock`-protected flat-dictionary tree (`_tt_thread_safe = True`).

* `ttStore(name=None)`: Returns a shared **named singleton (Multiton)** when `name` is provided (e.g., `ttStore("sensordata")`), or a fresh **anonymous instance** when `name is None` (used for `self.ledger.formula`).
* Class methods: `ttStore.get_instance(name)`, `ttStore.get_all_names()`, `ttStore.reset_all()`.
* Data API: `at(path="") -> StoreNode`, `pick(*subpaths, prefix=None, **aliases) -> PickSelection`, `get(path="", default=None)`, `set(path_or_data, value=..., notify=True)`, `update(path_or_data, value=..., notify=True)`, `store[path]`, `store[path] = val`, `del store[path]`, `path in store`, `dict(path="")`, `dump(path="")`, `dumps(path="")`.
* Context managers: `group(source_id=None, notify=True)` (atomic event batching) and `source(source_id)` (origin tagging for `ignore_source`).

**`StoreNode` (Cached Structural Cursor & Scoped Sub-Store):**

* Properties: `.path`, `.key`, `.parent`, `.list_root`.
* Navigation & Smart Lists: `at(subpath)`, `refer(target_path)`, `pick(...)`, `append(prefix=None, value=...)`, `extend(data_list, prefix=None)`, `children_keys(prefix=None)`, `children(prefix=None)`.
* Data & Mutations: `get(subpath="", default=None)`, `set(...)`, `update(...)`, `remove(subpath=None)`, `pop(subpath=None, default=None)`, `dict()`, `dump()`, `dumps()`, `node[sub]`, `node[sub] = val`, `del node[sub]`, `iter(node)`, `group(...)`, `source(...)`.

**`PickSelection` (Multi-Path & Collection Selector):**

* Supports fixed subpaths, hybrid direct value `"."`, wildcards (`"*"`, `"**"`), `prefix=...`, and keyword aliases.
* `get(default=...) -> dict[str, Any]`, `set(value, notify=True) -> StoreNode`, `update(value, notify=True) -> StoreNode`.

**Consumer-Owned Reactive Drops (`TaskTonic`: `ttStoreWatch`, `ttStoreCollector`, `ttTrigger`, `RangeTrigger`):**

* Auto-routing order (most specific first): `ttse__on_store_<name>` $\rightarrow$ `ttse__on_<name>` $\rightarrow$ `ttse__on_store`.
* Shared fluent controls on both Drops: `.pause()`, `.resume()`, `.remove()`, `.read(drain=False) -> ttStoreParcel`.
* **`ttStoreWatch(target, name=None, on_trigger=None, *, pulse=False, delta=None, filter=..., edge_only=False, recursive=False, exclude=None, ignore_source=None, trigger_now=False, mode="immediate", interval=0.0, default=...)`**:
  Handles standard signals, `pulse=True` events, declarative/callable/`ttTrigger` value filters, and `mode="stale"` watchdogs.
* **`ttStoreCollector(target, name=None, on_trigger=None, *, mode="periodic", interval=0.0, batch_size=None, max_wait=None, maxlen=100, drain=False, high_watermark=None, only_if_changed=False, pulse=False, delta=None, filter=..., filter_ingest=False, edge_only=False, recursive=False, exclude=None, ignore_source=None, trigger_now=False, default=...)`**:
  Ingests bursts into a thread-safe ringbuffer on writer threads and notifies the consumer Tonic on its own Catalyst (`periodic`, `throttle`, `debounce`, `batch`, `immediate`).
* **`ttTrigger` & `RangeTrigger(min_val=None, max_val=None, hysteresis=0.0, edge_only=True)`**: Custom filter/transformer base (`SKIP` sentinel, `process(parcel)`) and thread-safe hysteresis guard.

**`ttStoreProcessor(ttTonic)` (`TaskTonic.ttStoreProcessor`):**

* `__init__(source=None, target=None, func=None, name=None, catalyst=None, crucial=False, mode="immediate", **drop_kwargs)`
* Usable as a one-liner (`ttStoreProcessor(source=..., target=..., func=...)`) or subclassed with custom `ttStoreWatch`/`ttStoreCollector` Drops and `self.write_store(target_node, value, notify=True)` (automatically tags writes with `self.name` to prevent self-loops).

---

### 3.8 Testing (`ttDistiller`, `ttPlacebo`, `ttDistillerScenario`, `ttDistillerTrace`, `ttDistillerTraceDoc`)

**`ttDistiller` Test Methods:**

* `substitute(target_cls: type, with_tonic: type = ttPlacebo, name: str = None) -> ttDistiller`: Transparently replaces `target_cls` with `with_tonic` at allocation time (`ttTonic.__new__`).
* `enable_test_buffer()` / `get_test_buffer_len()` / `get_test_trace(index)` / `slice_test_buffer(start, end)`
* `create_scenario(name: str) -> ttDistillerScenario`
* `get_full_trace(scenario_name="Full Application Trace") -> ttDistillerTrace`
* `create_doc(title="Test Report") -> ttDistillerTraceDoc`
* `dlog(message, markers=None, probes=None, is_note=False)`

**`ttPlacebo(ttTonic)` Methods & Attributes:**

* `init_args` (`tuple`) & `init_kwargs` (`dict`): Captured constructor arguments passed by the TUT.
* `recorded_calls` (`list[tuple[str, tuple, dict]]`): Chronological list of intercepted `(sparkle_name, args, kwargs)` (internal framework lifecycle hooks run from `ttTonic` without executing `original_cls` production code).
* `reply_to_base(sparkle_name: str, *args, **kwargs)`: Immediately queues a callback Sparkle onto `self._tt_parent`.
* `auto_reply(on_sparkle, reply_sparkle, reply_args=(), reply_kwargs=None, delay_sec=0.0) -> ttPlacebo`: Configures automatic replies (optionally delayed via `ttTimerSingleShot`).

**`ttDistillerScenario`, `ttDistillerScenarioStep` & `ttMatchContext`:**

* `scenario.add_step(name: str, timeout_sec: float = None) -> ttDistillerScenarioStep`
* `scenario.add_trigger(name: str, once: bool = False, max_triggers: int = None) -> ttDistillerScenarioStep`
* `step.expect(...)` / `step.and_expect(...)` / `step.or_expect(...)`:
  Parameters: `tonic`, `on_state`, `on_log_marker`, `on_sparkle`, `on_probe`, `on_time`, `on_step_duration`, `on_sparkle_duration`, `on_test`, `check`, `layer=0`.
* `step.on_match(...)`:
  Parameters: `trigger_sparkle`, `reply_from_placebo`, `alter_param` (2-tuple `(path_expr, val)` or list), `dlog`, `fast_forward_sec`, `call_func`, `callback`, `dassert`, `abort=False`, `yield_to_test=False`.
* Late-bound `path_expr` syntax (shared by `check`, `dassert`, `alter_param`): optional `@TonicName` or `@StoreName` prefix + `.attr` + `[key]` indexing (cross-catalyst access guarded by `_tt_thread_safe`).
* `ttMatchContext` (`ctx`): `.tonic`, `.distiller`, `.ledger`, `.step`, `.trace`, `.dlog`, `.get_tonic(name)`, `.dassert(condition, message)`, plus attribute proxy to `.tonic`.
* `scenario.execute(timeout_sec=5.0, step_timeout_sec=None, main_catalyst=None, raise_on_assert=True) -> ttDistillerTrace`

**`ttDistillerTrace`:**

* `trace.result(step_name=None) -> bool`, `trace.get_trigger_count(name) -> int`, `trace.get_step_statuses(only_steps=False)`
* Slicing & combining: `for_step(name)`, `between_steps(start, end)`, `for_tonics(*names)`, `between_time(start_sec, end_sec)`, `trace_a + trace_b`
* Extraction & verification: `get_probes()`, `get_probe_values()`, `get_states()`, `get_state_values()`, `get_sparkles(tonic_name=None, fmt="flat"|"tonic"|"full")`, `get_logs()`, `has_sequence(expected_sequence, tonic_name=None, strict=False)`
* Quick exports: `create_doc(title=None) -> ttDistillerTraceDoc`, `to_screen_log(colored=False, font_size=8)`, `to_mermaid_sequence(...)`, `to_mermaid_states(tonic_name, layers=None, layer=None, separate_layers=False, label_mode="count", max_numbers=6)`, `to_mermaid_state_sequence(tonic_name, layers=None, separate_layers=False, numbered=False)`, `to_mermaid_state_timeline(tonic_name, layers=None, fallback_to_sequence=False, numbered=False)`, `to_mermaid_timeline(probe_name, tonic_name=None)`

**`ttDistillerTraceDoc`:**

* Construction & trace switching: `ttDistillerTraceDoc(trace=None, title=None)`, `use_trace(trace)` (all `add_*` methods return `self` and accept an optional `trace=None` override).
* Content & tables: `add_header(text, level=2)`, `add_text(text)`, `add_list(items, ordered=False)`, `add_step_summary_table(title=..., trace=None)`, `add_probe_table(*probe_names, tonic_name=None, title=..., trace=None)`, `add_screen_log(title=..., colored=True, font_size=8, trace=None)`.
* `add_sequence_diagram(title=..., tonics=None, tonic_order=None, include_states=True, include_logs=True, include_probes=False, include_steps=True, include_system_sparkles=False, trace=None)`: Sparkle & State `sequenceDiagram` with `Step Matched` banners placed after the triggering event. `tonic_order` fixes left-to-right participant order (falling back to `tonics`, then order of appearance).
* `add_state_diagram(tonic_name, layers=None, layer=None, separate_layers=False, title=None, label_mode="count", max_numbers=6, trace=None)`: Deduplicated `stateDiagram-v2` with nested composite sub-state blocks (`label_mode`: `"count" | "numbered" | "plain"`), Variant A/B composite exits, `[state].sparkle` cross-layer triggers, and side-by-side `Layer N` blocks when multiple layers are active.
* `add_state_sequence(tonic_name, layers=None, separate_layers=False, numbered=False, title=None, trace=None)`: Chronological state `sequenceDiagram` with `@timestamp (+delta)`, translucent sub-state highlight blocks (with implicit primary collapse on exit), and translucent multi-layer boxes.
* `add_state_timeline(tonic_name, layers=None, title=None, fallback_to_sequence=False, numbered=False, trace=None)`: Non-overlapping Mermaid `gantt` timeline aligned across layers, with dynamic `leftPadding`, sequential visual slices for zero-duration cascades, nested sub-state bars, and `< LAYER N >` headers when multiple layers or a non-zero layer are rendered.
* `add_probe_chart(probe_name, tonic_name=None, title=None, trace=None)`: Mermaid `xychart-beta` line chart for numeric probes.
* Output: `render() -> str`, `save(file_path) -> str` (UTF-8, `\n` newlines).
* Standalone class formatters: `format_screen_log(...)`, `format_mermaid_sequence(...)`, `format_mermaid_states(...)`, `format_mermaid_state_sequence(...)`, `format_mermaid_state_timeline(...)`, `format_mermaid_timeline(...)`.porting: `create_doc(title=None) -> ttDistillerTraceDoc`, `to_screen_log(colored=False)`, `to_mermaid_sequence(...)`, `to_mermaid_states(tonic_name, layer=0)`, `to_mermaid_timeline(probe_name, tonic_name=None)`