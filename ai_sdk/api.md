# TaskTonic Unified API & Documentation Reference

## `File: docs/api_reference.md`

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

---

# Additional User Documentation & Guides

## `File: docs/ai_integration.md`

# AI Integration (Cursor, Cline, ChatGPT & Claude)

We use AI daily to write code, and we know many of you do too. However, because Large Language Models are heavily trained on traditional Python concurrency patterns (like `asyncio`, `await`, and `time.sleep()`), they need a little context to understand TaskTonic's unique "Sparkling" event-driven model.

To make this as seamless as possible, we provide a live, pre-compiled AI SDK. Feeding this context to your AI ensures it writes perfect, non-blocking TaskTonic code right out of the gate.

---

## 1. Using AI IDEs (Cursor, Roo-Code, Continue)

To ensure your AI assistant follows TaskTonic's strict formatting and architectural rules automatically within your editor, create a `.clinerules` (for Cline/Roo-Code) or `.cursorrules` (for Cursor) file in the root of your new project. If you use Continue.dev, add this to your `config.json` system prompt.

Copy and paste the following snippet:

```text
# Project Rules
You are building an application using the TaskTonic concurrency framework.

## Framework Knowledge Base
Whenever you need to understand TaskTonic routing, Sparkles, or need implementation examples, 
you MUST fetch and read the raw markdown context from the official TaskTonic AI SDK:
* Core Rules: [https://tasktonic.dev/ai_sdk/rules.md](https://tasktonic.dev/ai_sdk/rules.md)
* API & Architecture: [https://tasktonic.dev/ai_sdk/api.md](https://tasktonic.dev/ai_sdk/api.md)
* Code Examples: [https://tasktonic.dev/ai_sdk/examples.md](https://tasktonic.dev/ai_sdk/examples.md)
* Practical Tests: [https://tasktonic.dev/ai_sdk/tests.md](https://tasktonic.dev/ai_sdk/tests.md)

## Core Directives
* All generated code, variables, and comments MUST be in English.
* Never place execution statements on the same line after an 'if' colon.
* Maximum line length is strictly 120 characters.
```

---

## 2. Using Web-Based AI (ChatGPT, Claude, Gemini)

If you use a web-based AI, you must explicitly provide the framework rules to prevent it from reverting to standard Python concurrency patterns.

### Claude (Anthropic)
Claude excels at coding when using the **Projects** feature.

1. Create a new Project in Claude.
2. In the "Custom Instructions" for the project, paste the text snippet from the IDE section above.
3. Download the four `.md` files from `https://tasktonic.dev/ai_sdk/` and upload them to the Project Knowledge base. Claude will now natively understand TaskTonic.

### ChatGPT (OpenAI)
ChatGPT can browse the web to fetch documentation dynamically.

1. Create a **Custom GPT** or use the **Custom Instructions** setting.
2. Paste the text snippet from the IDE section above. 
3. When asking complex questions, explicitly tell ChatGPT: *"Please read the TaskTonic examples from the URLs in my instructions before generating the code."*

### Gemini (Google)

1. Create a **Gem** (if you have Advanced) or start a new chat.
2. Provide the URLs to the SDK and ask Gemini to analyze them first, or copy-paste the contents of `rules.md` and `api.md` as your first prompt to establish the base knowledge.

---

## What is in the AI SDK?

The `https://tasktonic.dev/ai_sdk/` directory contains raw, unstyled Markdown files. They are not meant for human reading, but are highly optimized (low token count) for Large Language Models.

* **`rules.md`**: The absolute "Constitution" of TaskTonic. It explicitly forbids the AI from using `time.sleep()`, `asyncio`, or thread locks, and forces it to use the FIFO Catalyst queue and `ttTimer` components.
* **`api.md`**: A bundled version of the core component documentation (`ttTonic`, `ttStore`, `ttCatalyst`).
* **`examples.md`**: Real-world examples (like HTTP servers, PySide UIs, and UDP connections) so the AI can mimic the exact syntax.
* **`tests.md`**: The framework's test suite, which provides the AI with flawless, working edge-cases and Distiller contract configurations.

---

## `File: docs/index.md`



![TaskTonic - Refreshing Python Concurrency](assets/logos/tasktonic-logo-light.svg#only-light){ width="520" }
![TaskTonic - Refreshing Python Concurrency](assets/logos/tasktonic-logo-dark.svg#only-dark){ width="520" }

---

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Concept](assets/tasktonic-impression.png)

</div>
<div class="tt-split-text" markdown="1">

**A fresh perspective on Python concurrency.**

*Give your concurrent Python apps structure, state, and deterministic testing - without wrestling threads or viral async/await.*

TaskTonic is an event-driven actor framework for stateful applications such as hardware controllers, home automation hubs, desktop GUIs, network services, and simulations. Instead of tangling your logic in locks or `await` chains, you brew isolated, focused tasks (**Tonics**) that communicate through clean, queued methods (**Sparkles**).

**It takes a small mindset shift—but once it clicks, concurrency starts to fizz.**

</div>
</div>

---

## What Makes TaskTonic Different

### 1. Crystal-Clear Structure — Narrow Your Focus

* **One Task, One Field of View:** Every **Tonic** (`ttTonic`) is a self-contained agent responsible for one clear job. Instead of holding an entire concurrent system in your head at once, you zoom in on a single Tonic and let the framework orchestrate the rest.
* **Big Tonics Need Infusions (Smart Task Administration):** Nobody wants a task to grow into a monolith that becomes hard to read, maintain, and test. When a Tonic starts doing too much, break it up and delegate work to child Tonics (**Infusions**). TaskTonic makes this effortless—no passing `parent=self`, no communication boilerplate, and no zombie tasks left behind. The central `ttLedger` tracks every dependency automatically: finishing a parent winds down its children and timers cleanly, `crucial=True` links fates upward, and `"scope": "SERVICE"` shuts down shared resources the moment their last client leaves.
* **Clean, Object-Oriented Communication:** Tonics talk to each other through normal Python method calls with a clear, self-documenting Sparkle syntax: `ttsc__` for commands, `ttse__` for events, and `tts__` for internal steps. No stringly-typed message buses, no mystery callbacks.
* **True Separation Without Thread Wrestling:** Tasks run concurrently without manual locks or `async/await` coloring infecting your call stack. Each Sparkle runs atomically to completion on its **Catalyst** (`ttCatalyst`)—and whenever blocking I/O or heavy C-bound work needs its own background OS thread, you simply declare a Catalyst in `_tt_flavor` and TaskTonic isolates the boundary automatically.
* **Decoupled Reactive Data (`ttStore`):** Need distant branches of your app to share live state? Pour it into a named `ttStore("sensordata")`, attach consumer-owned `ttStoreWatch` or high-speed ringbuffer `ttStoreCollector` Drops, and offload transformations to `ttStoreProcessor` actors.
### 2. First-Class State Awareness

* **Built-In 1D, 2D & Parallel State Machines:** Every Tonic knows what mode it is in out of the box. Simply name your methods after their state (`ttsc_idle__start`, `ttse_active_heating__on_enter`) and TaskTonic routes calls and cascades `on_exit` / `on_enter` hooks automatically—eliminating `if self.is_connected and not self.is_busy:` flag soup.
* **Late State Binding & Strict Boundaries:** Sparkles resolve their state handler at *execution time*, not when they were queued. State stays strictly private to the Tonic, `__init__` stays Pure Python, and once a Tonic starts `FINISHING`, the **Zombie Shield** drops stale commands and late callbacks before they can cause teardown races.

### 3. Deterministic Testing & Living Documentation (`ttDistiller`)

* **Test Hours of Time in Milliseconds:** Freeze virtual time (`real_time=False`) and jump straight across watchdogs, timeouts, or full calendar schedules with `fast_forward_sec`—zero `time.sleep()`, zero flaky CI runs.
* **Zero-Touch Dependency Swapping (`ttPlacebo`):** Replace real sockets, serial ports, or databases at allocation time with `distiller.substitute(RealClass, name="Mock")` without adding a single `if testing:` hack to production code.
* **A Test Suite That Writes Your Docs:** Every `ttDistillerTrace` can distill itself straight into Markdown—complete with formatted execution logs, step summaries, probe charts, and Mermaid state and sequence diagrams verified against real runtime behavior.

---

## Why TaskTonic Exists

TaskTonic grew out of embedded systems engineering—building real-time software on 8-bit microcontrollers with only a few kilobytes of RAM. On bare metal, concurrency meant one crisp, deterministic loop stepping through cooperative state machines while interrupts handled time-critical I/O. Complex systems stayed surprisingly readable because every step was short, explicit, and state-driven.

In modern Python, developers are usually pushed toward two uncomfortable extremes:

* **`asyncio`:** Great for raw I/O throughput, but `async/await` colors your entire codebase, every `await` is a subtle re-entrancy trap, and you still end up hand-building state machines, supervision trees, and shutdown choreography.
* **Raw OS threads:** Quick to spin up, painful to maintain—shared mutable state, subtle deadlocks, zombie background threads, and timing-sensitive tests quickly take over.

TaskTonic brings the discipline and calm of cooperative state machines to Python—while keeping true background Catalysts ready whenever real blocking I/O or heavy C-bound work calls for them.

---

## When to Pour a TaskTonic (and When Not To)

| Great Fit | Better Served Elsewhere |
| :--- | :--- |
| IoT gateways, home automation, and hardware/serial controllers | Short linear scripts or one-off CLI batch jobs |
| Desktop GUIs (PySide6 / Tkinter) needing responsive background work | High-concurrency web APIs already built on FastAPI / Starlette |
| Stateful protocol handlers, TCP/UDP/HTTP/WebSocket services | Pure-Python CPU parallelization across cores (use `multiprocessing`) |
| Multi-component simulations that must be deterministically tested | Simple stateless CRUD microservices |

---

## Quickstart

Install via pip:

```bash
pip install tasktonic
```

Scaffold a runnable starter file (`hellotasktonic.py`) in your current directory:

```bash
python -m TaskTonic
```

---

## Code First: Brew a Stateful App — and Distill Its Test in Milliseconds

Below is a complete TaskTonic v0.3 application. Notice the **Pure Python `__init__`**, non-blocking `ttTimerRepeat`, state-bound timer routing (`ttse_<state>__on_tmr_step`), and zero manual thread or lock code:

```python
from TaskTonic import ttFormula, ttTimerParcel, ttTimerRepeat, ttTonic


class HelloWorld(ttTonic):
    def __init__(self, interval=1.5):
        super().__init__(name="HelloWorld")
        self.interval = interval

    def ttse__on_start(self):
        ttTimerRepeat(seconds=self.interval, name="step")
        self.to_state("hello")

    def ttse_hello__on_enter(self):
        self.log("Hello world")

    def ttse_hello__on_tmr_step(self, parcel: ttTimerParcel):
        self.to_state("welcome")

    def ttse_welcome__on_enter(self):
        self.log("Welcome to TaskTonic")

    def ttse_welcome__on_tmr_step(self, parcel: ttTimerParcel):
        self.to_state("ending")

    def ttse_ending__on_tmr_step(self, parcel: ttTimerParcel):
        self.finish()

    def ttse__on_finished(self):
        self.log("Goodbye!")


class HelloWorldApp(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "HELLO WORLD",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        HelloWorld(interval=1.5)


if __name__ == "__main__":
    HelloWorldApp.brew().sparkle()
```

Now run that exact **4.5-second** workflow in **a few milliseconds** with `pytest`, and distill a complete Markdown report straight from the execution trace—without changing a single line of `HelloWorld`:

```python
def test_hello_world_in_virtual_time():
    app = HelloWorldApp.brew(distiller="testing", real_time=False)
    try:
        scenario = (
            app.distiller.create_scenario("HelloWorld Lifecycle")
            .add_step("Enter hello -> jump 1.5s")
                .expect(tonic="HelloWorld", on_state="hello")
                .on_match(fast_forward_sec=1.5)
                .end_step()
            .add_step("Enter welcome -> jump 1.5s")
                .expect(tonic="HelloWorld", on_state="welcome")
                .on_match(fast_forward_sec=1.5)
                .end_step()
            .add_step("Enter ending -> jump 1.5s")
                .expect(tonic="HelloWorld", on_state="ending")
                .on_match(fast_forward_sec=1.5)
                .end_step()
            .add_step("Graceful finish")
                .expect(tonic="HelloWorld", on_sparkle="ttse__on_finished")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=1.0)
        assert trace.result() is True
        assert trace.get_state_values("HelloWorld") == ["hello", "welcome", "ending", "None"]

        doc = (
            trace.create_doc("HelloWorld Test Report")
            .add_step_summary_table()
            .add_screen_log(title="Execution Log")
            .add_state_diagram("HelloWorld")
            .add_sequence_diagram(tonics=["HelloWorldApp", "HelloWorld"])
        )
        doc.save("hello_world_report.md")
    finally:
        app.finish_distilling(reset_framework=True)
```

---

## Generated Test Report Output (`hello_world_report.md`)

Running the test above automatically produces a structured report containing the virtual-time execution log, the state transition diagram, and the full actor sequence diagram:

### Execution Log (`QUIET` packed trace)
```text
============================================================
=== Scenario Started: 'HELLO WORLD' at 00:00:00.000 ===
============================================================
FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])
FL [00:00:00.000-----] 02 - HelloWorldApp (CREATED: HelloWorldApp <C: MainCatalyst>)
FL [00:00:00.000-----] 03 - HelloWorld (CREATED: HelloWorld <C: MainCatalyst>)
SP [00:00:00.000-0004] 03 - HelloWorld.ttse__on_start()
FS [00:00:00.000-0004] 03 - HelloWorld -> COMMIT PENDING........ {'transitions': {0: ('hello', None)}}
SE [00:00:00.000-0004] 03 - HelloWorld.ttse__on_start [in 0.000s]
FS [00:00:00.000-----] 03 - HelloWorld -> TO STATE [hello]
DN [00:00:00.000-----] ?? - Tester - Step 'Enter hello -> jump 1.5s' matched on [tonic='HelloWorld', on_state='hello']
SP [00:00:00.000-0005] 03 - HelloWorld[hello].ttse__on_enter()
SL [00:00:00.000-0005] 03 - Hello world
SE [00:00:00.000-0005] 03 - HelloWorld[hello].ttse__on_enter [in 0.000s]
DN [00:00:01.500-----] ?? - Tester - Action: Fast-forwarded time by 1.5s
SP [00:00:01.500-0006] 03 - HelloWorld[hello].ttse__on_tmr_step()
FS [00:00:01.500-0006] 03 - HelloWorld -> COMMIT PENDING........ {'transitions': {0: ('welcome', None)}}
SE [00:00:01.500-0006] 03 - HelloWorld[hello].ttse__on_tmr_step [in 0.000s]
FS [00:00:01.500-----] 03 - HelloWorld -> TO STATE [welcome]
DN [00:00:01.500-----] ?? - Tester - Step 'Enter welcome -> jump 1.5s' matched on [tonic='HelloWorld', on_state='welcome']
SP [00:00:01.500-0007] 03 - HelloWorld[welcome].ttse__on_enter()
SL [00:00:01.500-0007] 03 - Welcome to TaskTonic
SE [00:00:01.500-0007] 03 - HelloWorld[welcome].ttse__on_enter [in 0.000s]
DN [00:00:03.000-----] ?? - Tester - Action: Fast-forwarded time by 1.5s
SP [00:00:03.000-0008] 03 - HelloWorld[welcome].ttse__on_tmr_step()
FS [00:00:03.000-0008] 03 - HelloWorld -> COMMIT PENDING........ {'transitions': {0: ('ending', None)}}
SE [00:00:03.000-0008] 03 - HelloWorld[welcome].ttse__on_tmr_step [in 0.000s]
FS [00:00:03.000-----] 03 - HelloWorld -> TO STATE [ending]
DN [00:00:03.000-----] ?? - Tester - Step 'Enter ending -> jump 1.5s' matched on [tonic='HelloWorld', on_state='ending']
DN [00:00:04.500-----] ?? - Tester - Action: Fast-forwarded time by 1.5s
SP [00:00:04.500-0010] 03 - HelloWorld[ending].ttsc__finish()
FS [00:00:04.500-0010] 03 - HelloWorld -> COMMIT PENDING........ {'transitions': {0: (None, None)}}
SE [00:00:04.500-0010] 03 - HelloWorld[ending].ttsc__finish [in 0.000s]
FS [00:00:04.500-----] 03 - HelloWorld -> TO STATE [None]
FL [00:00:04.500-----] 03 - HelloWorld (DESTROYED)
SP [00:00:04.500-0013] 03 - HelloWorld.ttse__on_finished()
SL [00:00:04.500-0013] 03 - Goodbye!
SE [00:00:04.500-0013] 03 - HelloWorld.ttse__on_finished [in 0.000s]
DN [00:00:04.500-----] ?? - Tester - Step 'Graceful finish' matched on [tonic='HelloWorld', on_sparkle='ttse__on_finished']
```

### State Machine Flow: `HelloWorld` (Layer 0)
```mermaid
stateDiagram-v2
    [*] --> hello: ttse__on_start
    hello --> welcome: ttse__on_tmr_step
    welcome --> ending: ttse__on_tmr_step
    ending --> [*]: ttsc__finish
```

### Sparkle & State Sequence Diagram
```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant HelloWorldApp
    participant HelloWorld
    HelloWorldApp->>HelloWorld: ttse__on_start()
    Note over HelloWorld: STATE [hello]
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Enter hello -> jump 1.5s
    end
    HelloWorld->>HelloWorld: ttse__on_enter()
    Note right of HelloWorld: Hello world
    HelloWorld->>HelloWorld: ttse__on_tmr_step()
    Note over HelloWorld: STATE [welcome]
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Enter welcome -> jump 1.5s
    end
    HelloWorld->>HelloWorld: ttse__on_enter()
    Note right of HelloWorld: Welcome to TaskTonic
    HelloWorld->>HelloWorld: ttse__on_tmr_step()
    Note over HelloWorld: STATE [ending]
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Enter ending -> jump 1.5s
    end
    HelloWorld->>HelloWorld: ttsc__finish()
    Note over HelloWorld: STATE [None]
    HelloWorld->>HelloWorld: ttse__on_finished()
    Note right of HelloWorld: Goodbye!
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Graceful finish
    end
```

---

## Where to Go Next

* **Quickstart & Cheat Sheet:** Jump into [Quickstart](quickstart.md) for the five-rule mental model and a quick `ttParcel` reference.
* **Core Concepts:** Explore Tonics, Sparkles, Timers, State Machines, Services, Reactive `ttStore`, `ttCatalyst`, and `ttDistiller`.
* **API Reference:** Keep the top-level [API Reference](api_reference.md) bookmarked for daily signatures and `_tt_flavor` options.
* **AI-Assisted Coding:** Feed the live AI SDK (`https://tasktonic.dev/ai_sdk/`) to Cursor, Windsurf, Cline, Claude, or Gemini so your assistant writes native TaskTonic v0.3 code out of the box.
* **Source & Examples:** [**Explore the GitHub repository ↗**](https://github.tasktonic.dev)

#

---

## `File: docs/kladblok.md`

hoi

```mermaid
%%{init: {'gantt': {'leftPadding': 268}}}%%
gantt
    title State Timeline - DeviceClient (Layer 0)
    dateFormat HH:mm:ss.SSS
    axisFormat %M:%S
    tickInterval 2second
    section ttse__on_start @0.003s
    connecting :active, 00:00:00.003, 120ms
    section _tts__attempt_connect @0.003s
    reconnecting (2.0s) :active, 00:00:00.003, 2000ms
    section ttse__on_tmr_retry_connect @2.003s
    connecting :active, 00:00:02.003, 120ms
    section _tts__attempt_connect @2.003s
    reconnecting (4.0s) :active, 00:00:02.003, 4000ms
    section ttse__on_tmr_retry_connect @6.004s
    connecting :active, 00:00:06.004, 120ms
    section _tts__attempt_connect @6.004s
    connected (1ms) :active, 00:00:06.004, 120ms
    section ↳ ttse__on_enter @6.004s
    ↳ .transmitting (1ms) :done, 00:00:06.004, 120ms
    section ttsc__disconnect @6.005s
    disconnected :active, 00:00:06.005, 120ms
```


```python
for x in xen:
    do(x)
    # snap je?
```

```mermaid
stateDiagram-v2
    state "Layer 0" as L0 {
        state "connecting" as L0_connecting
        state "reconnecting" as L0_reconnecting
        state "connected" as L0_connected {
            state ".flushing" as L0_connected_flushing
            state ".transmitting" as L0_connected_transmitting
            [*] --> L0_connected_flushing: ttse__on_enter
            L0_connected_flushing --> L0_connected_transmitting: _tts__flush
        }
        state "disconnected" as L0_disconnected

        [*] --> L0_connecting: ttse__on_start
        L0_connecting --> L0_reconnecting: _tts__attempt_connect (2x)
        L0_reconnecting --> L0_connecting: ttse__on_tmr_retry_connect (2x)
        L0_connecting --> L0_connected: _tts__attempt_connect
        L0_connected --> L0_disconnected: ttsc__disconnect
        L0_disconnected --> [*]: ttsc__finish
    }

    state "Layer 1" as L1 {
        state "normal" as L1_normal
        state "diagnostics" as L1_diagnostics {
            state ".sampling" as L1_diagnostics_sampling
            state ".uploading" as L1_diagnostics_uploading
            [*] --> L1_diagnostics_sampling: ttse__on_enter
            L1_diagnostics_sampling --> L1_diagnostics_uploading: _tts__upload
        }

        [*] --> L1_normal: ttse__on_start
        L1_normal --> L1_diagnostics: ttsc__start_diag
        L1_diagnostics --> L1_normal: ttsc__stop_diag
        L1_normal --> [*]: ttsc__finish
    }
```

```mermaid
stateDiagram-v2
    state DeviceClient {
        state "Layer 0" as L0 {
            state "connecting" as L0_connecting
            state "connected" as L0_connected {
                state ".flushing" as L0_connected_flushing
                state ".transmitting" as L0_connected_transmitting
                [*] --> L0_connected_flushing: ttse__on_enter
                L0_connected_flushing --> L0_connected_transmitting: _tts__flush
            }
            state "disconnected" as L0_disconnected

            [*] --> L0_connecting: ttse__on_start
            L0_connecting --> L0_connected: _tts__attempt_connect
            L0_connected --> L0_disconnected: ttsc__disconnect
            L0_disconnected --> [*]: ttsc__finish
        }
        --
        state "Layer 1" as L1 {
            state "normal" as L1_normal
            state "diagnostics" as L1_diagnostics {
                state ".sampling" as L1_diagnostics_sampling
                state ".uploading" as L1_diagnostics_uploading
                [*] --> L1_diagnostics_sampling: ttse__on_enter
                L1_diagnostics_sampling --> L1_diagnostics_uploading: _tts__upload
            }

            [*] --> L1_normal: ttse__on_start
            L1_normal --> L1_diagnostics: ttsc__start_diag
            L1_diagnostics --> L1_normal: ttsc__stop_diag
            L1_normal --> [*]: ttsc__finish
        }
    }
```

```mermaid
stateDiagram-v2
    state "Layer 0" as L0 {
        state "idle" as L0_idle
        state "connected" as L0_connected {
            state ".flushing" as L0_connected_flushing
            state ".transmitting" as L0_connected_transmitting
            [*] --> L0_connected_flushing: ttse__on_enter
            L0_connected_flushing --> L0_connected_transmitting: _tts__flush
        }
        state "reconnecting" as L0_reconnecting

        [*] --> L0_idle: ttse__on_start
        L0_idle --> L0_connected: ttsc__connect
        L0_connected_flushing --> L0_reconnecting: _tts__flush
        L0_connected --> L0_idle: ttsc__disconnect
        L0_reconnecting --> L0_connected: ttse__on_tmr_retry
        L0_idle --> [*]: ttsc__finish
    }

    state "Layer 1" as L1 {
        state "idle" as L1_idle
        state "(none)" as L1_none
        state "muted" as L1_muted

        [*] --> L1_idle: ttse__on_start
        L1_idle --> L1_muted: ttsc__mute
        L1_muted --> L1_none: ttsc__clear_layer
        L1_none --> L1_muted: ttsc__mute
        L1_muted --> [*]: ttsc__finish
    }
```

```mermaid
stateDiagram-v2
    state "Layer 0" as L0 {
        state "a" as L0_a
        state "b" as L0_b
        state "c" as L0_c

        [*] --> L0_a: ttse__on_start
        L0_a --> L0_b: ttsc__to_b
        L0_b --> L0_c: ttsc__to_c
        L0_c --> [*]: ttsc__finish
    }

    state "Layer 1" as L1 {
        state "aa" as L1_aa
        state "bb" as L1_bb

        [*] --> L1_aa: ttse_b__on_enter
        L1_aa --> L1_bb: _tts__step
        L1_bb --> [*]: ttse_b__on_exit
    }
```

```mermaid
sequenceDiagram
    box rgb(235,245,245) Layer 0
        participant L0__start as [*]
        participant L0_a as [a]
        participant L0_b as [b]
        participant L0_c as [c]
    end
    box rgb(245,240,252) Layer 1
        participant L1__start as [*]
        participant L1_aa as [aa]
        participant L1_bb as [bb]
    end

    L0__start-->>L0_a: ttse__on_start @0.000s
    L0_a-->>L0_b: ttsc__to_b @1.000s (+1.0s)
    L1__start-->>L1_aa: ttse_b__on_enter @1.000s
    L1_aa-->>L1_bb: _tts__step @2.500s (+1.5s)
    L1_bb-->>L1__start: ttse_b__on_exit @4.000s (+1.5s)
    L0_b-->>L0_c: ttsc__to_c @4.000s (+3.0s)
    L0_c-->>L0__start: ttsc__finish @5.000s (+1.0s)
```

```mermaid
%%{init: {'gantt': {'leftPadding': 230}}}%%
gantt
    title State Timeline - ExampleTonic
    dateFormat HH:mm:ss.SSS
    axisFormat %M:%S
    tickInterval 1second

    section [L0] ttse__on_start @0.000s
    a :active, 00:00:00.000, 1000ms
    section [L0] ttsc__to_b @1.000s
    b :active, 00:00:01.000, 3000ms
    section [L0] ttsc__to_c @4.000s
    c :active, 00:00:04.000, 1000ms
    section [L1] ttse_b__on_enter @1.000s
    aa :active, 00:00:01.000, 1500ms
    section [L1] _tts__step @2.500s
    bb :active, 00:00:02.500, 1500ms
```

```mermaid

```

```mermaid

```

```mermaid

```

```mermaid

```


---

## `File: docs/quickstart.md`

# Quickstart: Tasting the Tonic

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![Tasting TaskTonic](assets/tasktonic-tasting.png)

</div>
<div class="tt-split-text" markdown="1">

Pull up a stool at the lab bar, pour your first Tonic, and let the framework do the heavy lifting. Once your Tonics are brewed, the Catalyst quietly orchestrates the queues, timers, state transitions, and cleanup behind the scenes—so you can sit back, keep your code calm, and enjoy the fizz.

If you have seen the Hello World app on the home page and want to start building right away, this page gives you the installation commands, the **five core rules** of TaskTonic, and a compact cheat sheet of every built-in `ttParcel` event payload.

</div>
</div>

---

## 1. Install & Scaffold

Install TaskTonic from PyPI:

```bash
pip install tasktonic
```

Generate a runnable starter script (`hellotasktonic.py`) in your working directory:

```bash
python -m TaskTonic
python hellotasktonic.py
```

---

## 2. The Five-Rule Mental Model

1. **Pure Python `__init__`:** Only assign plain attributes, call `super().__init__(...)`, and optionally bind thread-safe `ttStore("name").at(...)` cursors inside `__init__`. All framework actions—spawning children, creating timers or Store Drops, setting state, and calling Sparkles—belong in **`ttse__on_start()`**.
2. **FIFO Run-to-Completion Sparkles:** Calling `target.ttsc__do_work(arg)` never runs immediately—it pushes a work order onto the target Tonic's Catalyst deque and returns `None`. Every Sparkle runs atomically to completion on its Catalyst thread, so user Tonics never need `threading.Lock` or `async/await`.
3. **Never Block a Catalyst:** Never call `time.sleep()` or spin-wait inside a Sparkle. Schedule delays with `ttTimerSingleShot` / `ttTimerRepeat`, split long CPU loops with cooperative internal Sparkles (`self._tts__next_chunk()`), or offload blocking I/O / C-bound work to a dedicated background Catalyst via `_tt_flavor["catalyst"]`.
4. **Private State & Late Binding:** Transition state exclusively from inside the Tonic with `self.to_state(...)` / `self.to_sub_state(...)`. State handlers (`ttsc_active__stop`, `ttse_active_heating__on_enter`) are resolved at *execution time*, not when the Sparkle was queued.
5. **Supervision & Reactive Data:** Child Tonics inherit their parent's Catalyst and tear down automatically with their parent (set `crucial=True` to cascade upward too). Share state across unrelated branches via named **`ttStore("name")`** instances, **`ttStoreWatch`** / **`ttStoreCollector`** Drops, and **`ttStoreProcessor`** actors.

---

## 3. Standardized `ttParcel` Payloads at a Glance

Framework hooks deliver frozen, `__slots__`-backed `ttParcel` objects. Thanks to FastCall arity detection, you only need to accept `parcel` when you actually inspect it (`def ttse__on_start(self):` and `def ttse__on_start(self, parcel: ttStartParcel):` are both valid):

| Parcel Class | Delivered To | Key Attributes |
| :--- | :--- | :--- |
| **`ttStartParcel`** | `ttse__on_start` *(lazy)* | `args`, `kwargs`, `payload` (`val`), `get(k, default)` |
| **`ttStateParcel`** | `ttse_<state>__on_enter` / `on_exit` *(lazy)* | `old_state`, `new_state`, `old_primary`, `old_sub`, `new_primary`, `new_sub`, `layer`, `payload` (`val`) |
| **`ttTimerParcel`** | `ttse__on_tmr_<name>` / `on_trigger` | `name`, `payload` (`val`), `trigger_at` |
| **`ttStoreParcel`** | `ttse__on_store_<name>` / `on_trigger` | `val`, `prev`, `prev_notified`, `samples`, `count`, `dropped`, `history(n)`, `avg()`, `min()`, `max()`, `sum()`, `dt`, `path`, `reason` |
| **`ttServiceParcel`** | `ttse__on_service_base_added` / `on_remove_service_base` | `client`, `args`, `kwargs`, `client_count`, `is_new_client`, `is_first`, `is_last`, `get(k, default)` |
| **`ttInfusionParcel`** | `ttse__on_infusion_finished` *(non-crucial child)* | `infusion` (`tonic`), `name`, `id`, `life_cycle` |

---

## 4. Recommended Reading Path

* **Core Concepts (`10`–`90`):** Read in order—each guide builds cleanly on the previous one.
* **API Reference:** Jump straight to the top-level **API Reference** whenever you need exact method signatures or `_tt_flavor` options.
* **Under the Hood & Living Blueprints:** Inspect internal locking, scheduling mechanics, and auto-generated Mermaid sequence traces from real v0.3 executions.

---

## `File: docs/core_concepts/active_data_store.md`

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

---

## `File: docs/core_concepts/at_your_service.md`

# Singletons & Services:</br> Shared Ingredients in the Lab

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Service](../assets/tasktonic-service.png)

</div>
<div class="tt-split-text" markdown="1">

As an application grows, several independent Tonics inevitably need access to the same shared ingredient—a serial bus, a database pool, a receipt printer, or a central hardware bridge. Duplicating connections invites chaos, while passing global references through ten layers of constructors turns clean architecture into spaghetti.

TaskTonic solves shared resources declaratively through **`scope`** in `_tt_flavor`. Any Tonic simply instantiates the Service class inside `ttse__on_start()`, and `ttLedger` takes care of the rest: atomic instance lookup, structured `ttServiceParcel` lifecycle events, and clean automatic teardown the moment the last client Tonic finishes.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **`scope: "SINGLETON"`:** A *Global Managed Actor Instance* registered in `ttLedger` without parent-child ownership.
* **`scope: "SERVICE"`:** A *Reference-Counted Shared Actor* that tracks active client Tonics atomically in `ttLedger`, maintains ordered client accounting on the Service's own Catalyst, and automatically shuts itself down when its last client finishes (*Atomic Orphaned Service Collection*).
* **`ttServiceParcel`:** A frozen, `__slots__`-backed event payload delivered to `ttse__on_service_base_added` and `ttse__on_remove_service_base` carrying `client`, caller `args`/`kwargs`, `client_count`, `is_new_client`, `is_first`, and `is_last`.
* **Abstract Service Base Pattern:** *Dependency Inversion / Service Locator Binding* via shared `_tt_flavor["name"]`.

</details>


## 1. `SINGLETON` vs. `SERVICE`: Choosing the Right Scope

Both shared scopes guarantee that only **one active instance** with a given name exists in `ttLedger`, and that `__init__()` and `ttse__on_start()` run **only once** upon initial creation.

The difference is **who keeps the component fizzing**:

| Feature | `"scope": "SINGLETON"` | `"scope": "SERVICE"` |
| :--- | :--- | :--- |
| **Instantiation** | Returns the existing active instance if already created. | Atomically retrieves the existing active instance and binds the caller as a client. |
| **Topology Parent (`base`)** | `None` (Root entity in `ttLedger`). | `None` (Root entity in `ttLedger`). |
| **Client Tracking** | Does **not** track which Tonics access it. | Automatically binds every calling Tonic in `ledger.service_clients`. |
| **Client Lifecycle Events** | None. | Fires `ttse__on_service_base_added(self, parcel: ttServiceParcel)` on connect and `ttse__on_remove_service_base(self, parcel: ttServiceParcel)` on disconnect. |
| **Automatic Teardown** | Stays alive until explicitly finished or application shutdown. | **Atomically re-verifies zero clients** (`_ttss__finish_if_orphaned`) and shuts down automatically when its last client finishes. |
| **Replacement While Finishing** | Evicted from lookup immediately upon `FINISHING`; new callers receive a fresh instance. | Evicted from lookup immediately upon `FINISHING`; new callers never attach to a dying Service. |
| **Typical Use Case** | Global loggers (`GlobalDistiller`), permanent monitors. | Shared hardware buses (I2C/Serial), socket pools, on-demand worker services. |

*(Tip: When you only need shared hierarchical data rather than an active hardware or protocol actor, prefer a named `ttStore("name")` with `ttStoreWatch` or `ttStoreCollector` Drops—see [6. Store, Collectors & Processors](active_data_store.md).)*

---

## 2. Implementing and Consuming a Service (`ttServiceParcel`)

### 2.1 Defining the Service
Declare `"scope": "SERVICE"` in `_tt_flavor`. Whenever a client Tonic instantiates the Service inside `ttse__on_start()` (or any Sparkle):

1. **First Client:** Pure Python `__init__()` executes once, `ttse__on_start()` runs once, and `_ttss__on_service_client_added` updates client accounting strictly on the Service's own Catalyst before dispatching `ttse__on_service_base_added(self, parcel: ttServiceParcel)` as an immediate follow-up event.
2. **Subsequent Clients:** `__init__()` is skipped, the running instance is returned immediately, the calling Tonic is atomically bound in `ledger.service_clients`, and `ttse__on_service_base_added(self, parcel)` is queued with that client's own `args` and `kwargs` (safely copied across Catalyst boundaries).

**`ttServiceParcel` Attributes & Helpers:**

* **`parcel.client`:** Reference to the connecting or disconnecting client Tonic.
* **`parcel.args` / `parcel.kwargs`:** Positional and keyword arguments passed by that client when instantiating `MyService(...)` (empty on disconnect). Supports dict lookups directly via `parcel.get("key", default)`, `parcel["key"]`, and `"key" in parcel`.
* **`parcel.client_count`:** Exact count of active clients computed on the Service's own Catalyst (100% free of out-of-order races across Catalysts).
* **`parcel.is_new_client`:** `True` on the first connection from this client, `False` if the same client calls `MyService()` again.
* **`parcel.is_first` / `parcel.is_last`:** `True` when `client_count == 1` (first active client) or `client_count == 0` (last client disconnected).

```python
from TaskTonic import ttServiceParcel, ttShutdownMode, ttTonic


class SerialPortService(ttTonic):
    _tt_flavor = {
        "name": "RS485_Bus",
        "scope": "SERVICE",
        "catalyst": {
            "name": "SerialBusCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, port="/dev/ttyUSB0", baudrate=115200, **kwargs):
        # Pure Python __init__ — runs ONLY ONCE on first creation
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.client_addresses = {}

    def ttse__on_start(self):
        self.log(f"Opening serial bus on {self.port} at {self.baudrate} baud.")
        self.to_state("online")

    def ttse__on_service_base_added(self, parcel: ttServiceParcel):
        # Runs strictly on SerialBusCatalyst for EVERY connecting client
        slave_addr = parcel.get("slave_addr")
        self.client_addresses[parcel.client.id] = slave_addr
        self.log(
            f"Client registered: {parcel.client.name} (addr={slave_addr}, "
            f"count={parcel.client_count}, first={parcel.is_first})"
        )

    def ttse__on_remove_service_base(self, parcel: ttServiceParcel):
        # Triggered automatically whenever a bound client Tonic finishes
        self.client_addresses.pop(parcel.client.id, None)
        self.log(
            f"Client disconnected: {parcel.client.name} "
            f"(remaining={parcel.client_count}, last={parcel.is_last})"
        )

    def ttsc_online__send_frame(self, hex_frame: str):
        self.log(f"TX -> {hex_frame}")

    def ttse__on_finishing(self):
        self.log(f"All clients finished! Closing serial port {self.port}.")
```

### 2.2 Consuming the Service
Any Tonic acquires the Service inside `ttse__on_start()` (or any Sparkle) by simply instantiating `SerialPortService(...)`—passing per-client metadata via keyword arguments that arrive inside `ttse__on_service_base_added(self, parcel)`:

```python
from TaskTonic import ttTonic


class ModbusSensor(ttTonic):
    def __init__(self, name: str, slave_addr: int):
        super().__init__(name=name)
        self.slave_addr = slave_addr
        self.bus = None

    def ttse__on_start(self):
        # Acquires the running 'RS485_Bus' (or creates it if first)
        # and delivers slave_addr via ttServiceParcel to ttse__on_service_base_added
        self.bus = SerialPortService(slave_addr=self.slave_addr)
        self.bus.ttsc__send_frame("01 03 00 00 00 02")
```

---

## 3. Atomic Orphaned Service Teardown & Race-Free Replacement

Two notorious pitfalls in concurrent systems are **zombie services** (background services that refuse to exit at shutdown) and **orphan ping-pong races** (a new client connecting at the exact microsecond the last old client disconnects).

TaskTonic eliminates both atomically through `ttLedger`:

1. Suppose `Sensor_A` and `Sensor_B` both instantiate `SerialPortService()`. `ttLedger` records `service_clients = {Sensor_A.id, Sensor_B.id}`.
2. When `Sensor_A` finishes, `ttLedger.unregister_tonic()` removes `Sensor_A.id` and queues `_ttss__on_service_client_removed(Sensor_A)` on `SerialPortService`, delivering `ttse__on_remove_service_base(parcel)` (`parcel.client_count == 1`, `parcel.is_last == False`). `SerialPortService` stays online.
3. When `Sensor_B` finishes, `ttLedger` queues `_ttss__on_service_client_removed(Sensor_B)` (`parcel.client_count == 0`, `parcel.is_last == True`) followed by `_ttss__finish_if_orphaned()`.
4. On `SerialPortService`'s own Catalyst, `_ttss__finish_if_orphaned()` atomically runs `try_mark_service_finishing_if_orphaned()`:
   * If a brand-new `Sensor_C` connected in the meantime, `len(clients) > 0` and teardown is **aborted**—the Service keeps running seamlessly.
   * If `len(clients) == 0`, the Service is **atomically marked `FINISHING` and evicted** from `ledger.services`. Any `Sensor_C` arriving a microsecond later instantiates a clean fresh Service, and identity checks during unregistration ensure the retiring instance never overwrites its successor.

---

## 4. Advanced Pattern: Interface Decoupling (Hardware vs. Mock)

Because `ttLedger` resolves Services by their **`_tt_flavor["name"]`**, you can declare a clean abstract Service contract, boot the concrete implementation in your `ttFormula` (or swap it via `distiller.substitute(...)` in tests), and keep every consumer decoupled from hardware specifics:

```python
from TaskTonic import ttFormula, ttTonic


# 1. Abstract Service Contract (Defines the shared Service name)
class ThermalPrinterService(ttTonic):
    _tt_flavor = {
        "name": "ReceiptPrinter",
        "scope": "SERVICE",
    }

    def ttsc__print_line(self, text: str):
        pass


# 2. Concrete Implementation A: Real USB Hardware
class UsbPrinterService(ThermalPrinterService):
    def __init__(self, usb_vendor_id: str = "0x04b8"):
        super().__init__()
        self.vendor_id = usb_vendor_id

    def ttsc__print_line(self, text: str):
        self.log(f"[USB {self.vendor_id}] Printing: {text}")


# 3. Concrete Implementation B: Virtual Test Printer
class MockPrinterService(ThermalPrinterService):
    def ttsc__print_line(self, text: str):
        self.log(f"[MOCK PRINTER] {text}", markers=["PRINTED"])


# 4. Consumer Tonic (Imports and instantiates only the base contract!)
class CheckoutTerminal(ttTonic):
    def ttse__on_start(self):
        # Resolves 'ReceiptPrinter' in ttLedger to whichever concrete class was booted
        self.printer = ThermalPrinterService()
        self.printer.ttsc__print_line("Total: EUR 42.50")


# 5. Bind the concrete implementation in your Formula
class PosAppFormula(ttFormula):
    def creating_starting_tonics(self):
        # Boot the concrete implementation first (registers 'ReceiptPrinter')
        UsbPrinterService(usb_vendor_id="0x04b8")
        # Now start the consumers
        CheckoutTerminal(name="Checkout_1")
```

---

## 5. Do's, Don'ts & Pitfalls

* **DO acquire Singletons and Services in `ttse__on_start()` (NEVER in `__init__`):** Under the Pure Python `__init__` contract, instantiating another Tonic (including a Singleton or Service) inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`. Acquiring circular peer Singletons (`A` $\leftrightarrow$ `B`) inside `ttse__on_start()` is completely safe and deadlock-free.
* **DO use `ttServiceParcel` for per-client arguments:** Because `__init__` executes only on the *first* creation, hardware-wide defaults (such as `baudrate=115200`) belong on initial startup, while per-client connection parameters (`slave_addr=4`, `channel="A"`) arrive cleanly in `ttse__on_service_base_added(self, parcel)` for *every* client via `parcel.args` and `parcel.kwargs`.
* **DON'T use `"scope": "SERVICE"` when a component must stay alive with zero clients:** A `SERVICE` automatically shuts down once its client count hits `0`. If a component should persist independently of active consumers, use `"scope": "SINGLETON"` instead.

---

## 6. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Scope Declaration & Service Events

| Member / Key | Purpose |
| :--- | :--- |
| `_tt_flavor = {"name": "...", "scope": "SINGLETON"}` | Declares a global managed Singleton registered under `"name"`. |
| `_tt_flavor = {"name": "...", "scope": "SERVICE"}` | Declares a reference-counted Service with client lifecycle events and automatic orphan teardown. |
| `ttse__on_service_base_added(self, parcel: ttServiceParcel)` | Event Sparkle triggered on the Service whenever a client Tonic binds to it. |
| `ttse__on_remove_service_base(self, parcel: ttServiceParcel)` | Event Sparkle triggered on the Service whenever a bound client Tonic finishes. |

### `ttServiceParcel` Attributes

| Attribute / Helper | Description |
| :--- | :--- |
| `parcel.client` | Reference to the connecting or disconnecting client Tonic. |
| `parcel.args` / `parcel.kwargs` | Arguments passed by the client when instantiating the Service (empty on disconnect). |
| `parcel[key]` / `parcel.get(key, default)` / `key in parcel` | Direct lookup helpers over `parcel.kwargs`. |
| `parcel.client_count` | Active client count computed on the Service's own Catalyst. |
| `parcel.is_new_client` | `True` on the client's first registration; `False` on repeat bindings by the same client. |
| `parcel.is_first` / `parcel.is_last` | `True` when `client_count == 1` (first client) or `client_count == 0` (final client left). |

---

## 7. Next Steps & Living Blueprints

* **Continue Learning:** [6. Store, Collectors & Processors](active_data_store.md)
* **Under the Hood:** [Lifecycle & Initialization Internals](../under_the_hood/lifecycle_initialization.md)
* **Living Architecture Blueprints:** [03. Multi-Client SERVICE & Atomic Orphan Teardown](../under_the_hood/traces/03_service_lifecycle.md)


---

## `File: docs/core_concepts/depending_on_your_state.md`

# Mastering State Machines in TaskTonic

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic State Machine](../assets/tasktonic-statemachine.png)

</div>
<div class="tt-split-text" markdown="1">

In reactive software, tracking *what a component is doing right now* often decays into a tangle of boolean flags—`is_connecting`, `is_authenticated`, `has_error`, `is_blinking`—scattered across `if/else` guards that no one dares to touch.

TaskTonic clears away that flag soup by building a **multi-layered, hierarchical (2D) State Machine** straight into `ttTonic`. Think of the three-way valve in the illustration: no bulky transition tables, no external libraries—just name your Sparkles after the state they belong to, and TaskTonic pours each bubble into the exact flask that is active right now.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **Tonic State Machine:** *Hierarchical (HSM) & Orthogonal Region Statechart* integrated directly with method-dispatch routing.
* **Late State Binding:** *Execution-Time Dynamic Dispatch* (evaluating active state when a bubble pops from the queue rather than when it was enqueued).
* **Transition Follow-Ups:** *Priority-Staged LIFO-to-Front Queueing* ensuring `on_exit` $\rightarrow$ `_ttss__set_layer_state` $\rightarrow$ `on_enter` execute atomically before the next queued user command.
* **Lazy `ttStateParcel`:** Zero-allocation transition payload (`old_state`, `new_state`, `layer`, `payload`) instantiated only when `on_exit` or `on_enter` accepts a parameter.
* **2D Sub-States & Parallel Layers:** *Composite States (`Primary.Secondary`)* and *Orthogonal Regions (`layer=0..N`)*.

</details>


## 1. Why and When to Use a State Machine?

A State Machine defines which Sparkles are valid in the current mode of your Tonic and automatically executes setup/cleanup hooks (`on_enter` / `on_exit`) whenever that mode changes.

* **When to use one:**
  * **Protocol & Connection Flows:** `disconnected` $\rightarrow$ `connecting` $\rightarrow$ `authenticating` $\rightarrow$ `ready`.
  * **Hardware & Device Control:** Ensuring an actuator responds to `move` commands only while `idle`, and ignores them safely in `emergency_stop`.
  * **Orthogonal Background Behavior (Parallel Layers):** Running an independent status-LED blinker or heartbeat monitor on `layer=1` while core business logic transitions freely on `layer=0`.
* **When NOT to use one:**
  * State machines are **optional**. If your Tonic is a stateless transformer or simple utility service, write generic Sparkles (`ttsc__process`) without ever calling `to_state()`.

---

## 2. How Transitions Work & Late State Binding

### 2.1 The Transition Sequence (Run-to-Completion)
Calling `self.to_state("new_state")` inside a Sparkle **never mutates the state mid-method**. Instead, it stages the transition in `self._next_states` so the active Sparkle finishes with 100% consistent state.

The moment your Sparkle finishes, TaskTonic commits the transition by pushing a strict follow-up sequence to the **very front** of the Catalyst queue:

1. **Current Sparkle Finishes:** Your method runs to its last line under the *old* state.
2. **`ttse__on_exit` Hooks Run:** Exit handler(s) for the *old* state execute while `self.get_state()` is still the old state.
3. **State Mutates (`_ttss__set_layer_state`):** The internal state layer updates to the *new* state and emits the `TO STATE` trace.
4. **`ttse__on_enter` Hooks Run:** Enter handler(s) for the *new* state execute under the new state.
5. **Next Queued Sparkle:** Only after `on_enter` completes does the Catalyst pull the next regular Sparkle from the queue.

### 2.2 The Queueing Secret: Late State Binding
**TaskTonic evaluates a Tonic's state when a Sparkle *executes*, NOT when it was queued.**

Imagine a user clicking two buttons in rapid succession:

1. User clicks **"Lock Door"** (queues `ttsc__lock`).
2. One millisecond later, user clicks **"Open Door"** (queues `ttsc__open`).

When the Catalyst executes `ttsc__lock`, the door transitions from `"unlocked"` to `"locked"`. Next, the Catalyst pops `ttsc__open` and checks the state *at that exact instant*. Because the state is now `"locked"`, TaskTonic routes straight to `ttsc_locked__open` (or drops it cleanly if undefined). Late binding protects you automatically without a single `if self.is_locked:` check.

---

## 3. Basic 1D State Syntax, `get_state()` & `ttStateParcel`

The naming convention for state-specific Sparkles is `prefix_<state>__<action>`. Call `self.get_state(layer=0)` to read the current `(primary, secondary)` tuple cleanly.

### 3.1 Passing Context Across Transitions (`payload` & `ttStateParcel`)
Both `to_state(state, layer=0, payload=None)` and `to_sub_state(sub_state, layer=0, payload=None)` accept an optional `payload`. When an `on_exit` or `on_enter` hook declares a parameter (`def ttse_error__on_enter(self, parcel: ttStateParcel):`), TaskTonic lazily creates and delivers a **`ttStateParcel`**:

* **`parcel.old_state` / `parcel.new_state`:** `(primary, secondary)` tuples (shortcuts: `old_primary`, `old_sub`, `new_primary`, `new_sub`).
* **`parcel.layer`:** State layer index (`0`, `1`, ...).
* **`parcel.payload`** *(alias: `parcel.val`)*: Optional payload passed to `to_state()` or `to_sub_state()`.

If a handler accepts only `(self)`, no `ttStateParcel` is allocated (zero overhead).

```python
from TaskTonic import ttStateParcel, ttTonic


class SmartDoor(ttTonic):
    def ttse__on_start(self):
        self.to_state("locked", payload={"reason": "initial_boot"})

    # --- STATE: LOCKED ---
    def ttse_locked__on_enter(self, parcel: ttStateParcel):
        reason = parcel.payload["reason"]
        self.log(f"Door locked (from={parcel.old_primary}, reason={reason})")

    def ttsc_locked__open(self):
        self.log("Denied: Cannot open while locked!")

    def ttsc_locked__unlock(self, pin_code: str):
        if pin_code == "1234":
            self.to_state("unlocked", payload={"by": "keypad"})

    # --- STATE: UNLOCKED ---
    def ttse_unlocked__on_enter(self, parcel: ttStateParcel):
        source = parcel.payload["by"]
        self.log(f"Door unlocked via {source}")

    def ttsc_unlocked__open(self):
        self.log("Opening door...")
        self.to_state("open")

    def ttsc_unlocked__lock(self):
        self.to_state("locked", payload={"reason": "manual_lock"})

    # --- GENERIC FALLBACK (Runs in any state unless overridden) ---
    def ttsc__status_report(self):
        self.log(f"Current state layer 0: {self.get_state(layer=0)}")
```

---

## 4. Hierarchical 2D States (`Primary.Secondary`) & Cascading

Often a main mode has sub-modes that share common commands and resources. While an espresso machine is `"active"`, it alternates between `"heating"` and `"pumping"`, yet an `abort` command should behave identically in *any* `"active"` sub-state.

TaskTonic supports **2D States** (`(primary, secondary)`) natively:

* Enter primary and sub-state together: `self.to_state(("active", "heating"))`
* Switch only the sub-state while staying inside the current primary state: `self.to_sub_state("pumping")`

### 4.1 Method Resolution Cascade (Specific $\rightarrow$ Primary $\rightarrow$ Generic)
When `self.ttsc__abort()` runs in state `("active", "heating")`, TaskTonic searches from most specific to most general:

1. **Exact Sub-State (`primary_secondary`):** `ttsc_active_heating__abort`
2. **Primary State (`primary`):** `ttsc_active__abort`
3. **Generic Fallback:** `ttsc__abort`

### 4.2 Transition Hooks Cascade (`on_exit` & `on_enter`)
TaskTonic cascades exit and enter hooks automatically in strict hierarchical order:

* **Entering `("active", "heating")` from `None`:**
  1. `ttse_active__on_enter` (primary state)
  2. `ttse_active_heating__on_enter` (sub-state)
* **Switching sub-state `("active", "heating")` $\rightarrow$ `("active", "pumping")` via `to_sub_state("pumping")`:**
  * Because `"active"` did not change, `ttse_active__on_exit` is **not** invoked!
  1. `ttse_active_heating__on_exit`
  2. `ttse_active_pumping__on_enter`
* **Leaving `("active", "pumping")` $\rightarrow$ `"idle"`:**
  1. `ttse_active_pumping__on_exit` (sub-state exits first)
  2. `ttse_active__on_exit` (primary state exits second)
  3. `ttse_idle__on_enter`

*(If no state-specific `on_enter` or `on_exit` handler exists for a transition, TaskTonic falls back to a generic `ttse__on_enter` or `ttse__on_exit` if defined.)*

```python
from TaskTonic import ttStateParcel, ttTonic


class EspressoMachine(ttTonic):
    def ttse__on_start(self):
        self.to_state("idle")

    def ttsc_idle__brew(self):
        # Enter composite state: primary='active', secondary='heating'
        self.to_state(("active", "heating"), payload={"target_c": 92})

    def ttse_active__on_enter(self):
        self.log("Main power relay ON.")

    def ttse_active_heating__on_enter(self, parcel: ttStateParcel):
        self.log(f"Boiler heating up to {parcel.payload['target_c']}C...")

    def ttsc_active_heating__temp_reached(self):
        # Stay in 'active', only switch sub-state to 'pumping'
        self.to_sub_state("pumping")

    def ttse_active_heating__on_exit(self):
        self.log("Boiler target reached.")

    def ttse_active_pumping__on_enter(self):
        self.log("Pump extracting espresso...")

    # Shared across ALL 'active' sub-states ('heating' AND 'pumping')
    def ttsc_active__abort(self):
        self.log("Aborting brew cycle!")
        self.to_state("idle")

    def ttse_active__on_exit(self):
        self.log("Main power relay OFF.")
```

---

## 5. Independent Parallel State Machines (`layer=1..N`)

What if your Tonic runs a main workflow (`calibrating` $\rightarrow$ `ready` $\rightarrow$ `error` on `layer=0`) and simultaneously needs an independent state machine—for instance, a status-LED blinker (`off` / `on`) or a separate telemetry mode?

Instead of multiplying states into combinations like `calibrating_led_on` and `calibrating_led_off`, pass **`layer=1`** (or any integer `> 0`) to `to_state()`:

* **Default Layer (`layer=0`):** Standard names with no layer prefix (`ttse_ready__on_enter`).
* **Layer `N` (`layer > 0`):** Prefix the state with the layer number (`<layer>_<primary>_<secondary>`), such as `ttse_1_led_blink_on__on_enter` or `ttsc_1_led_blink__stop_led`.
* **Priority Routing:** When a Sparkle runs, TaskTonic evaluates active layers from highest layer index down to `0` (`self._sorted_layers`), falling back to `layer=0` and finally the generic method.

```python
from TaskTonic import ttTimerSingleShot, ttTonic


class IndustrialController(ttTonic):
    def ttse__on_start(self):
        # Layer 0: Main machine state
        self.to_state("calibrating", layer=0)
        # Layer 1: Independent indicator LED state machine
        self.to_state(("led_blink", "on"), layer=1)

    # =========================================================================
    # LAYER 0: Main Process State Machine
    # =========================================================================
    def ttse_calibrating__on_enter(self):
        self.log("Layer 0: Calibrating sensors...")
        ttTimerSingleShot(
            seconds=2.0,
            on_trigger=self.ttsc__calibration_done,
        )

    def ttsc_calibrating__calibration_done(self):
        self.to_state("ready", layer=0)
        # Switch Layer 1 from blinking to solid green
        self.to_state("led_solid", layer=1)

    def ttse_ready__on_enter(self):
        self.log("Layer 0: Controller is READY.")

    # =========================================================================
    # LAYER 1: Independent LED State Machine (prefixed with '1_')
    # =========================================================================
    def ttse_1_led_blink_on__on_enter(self):
        self.log("Layer 1: [LED ON]")
        ttTimerSingleShot(seconds=0.5, on_trigger=self._tts__toggle_led)

    def _tts_1_led_blink_on__toggle_led(self):
        self.to_sub_state("off", layer=1)

    def ttse_1_led_blink_off__on_enter(self):
        self.log("Layer 1: [LED OFF]")
        ttTimerSingleShot(seconds=0.5, on_trigger=self._tts__toggle_led)

    def _tts_1_led_blink_off__toggle_led(self):
        self.to_sub_state("on", layer=1)

    def ttse_1_led_solid__on_enter(self):
        self.log("Layer 1: [LED SOLID GREEN]")
```

Notice how cleanly blinking stops: once `calibration_done` switches Layer 1 to `"led_solid"`, any still-in-flight `0.5s` timer from `led_blink_on` or `led_blink_off` fires into a state that defines no `_tts_1_led_solid__toggle_led`, so the bubble pops harmlessly and the blinker stops on the spot.

---

## 6. Do's, Don'ts & Pitfalls

* **DON'T call `to_state()` inside `__init__`:** Calling `to_state()` or `to_sub_state()` inside `__init__` violates the Pure Python `__init__` contract and raises `RuntimeError: Pure Python __init__ Violation`. Set your initial state inside `ttse__on_start()`.
* **DON'T use double underscores (`__`) inside state names:** TaskTonic uses `__` strictly to separate `prefix_state` from `action_name` for all core prefixes. Use single underscores for 2D states (`ttsc_primary_secondary__action`). Writing `ttsc_idle__sub__action` fails fast with a `TaskTonicSyntaxError` at import time.
* **DON'T call `to_state()` from outside the Tonic:** State is strictly private. Calling `other_tonic.to_state("off")` raises `RuntimeError: Strict Encapsulation Error`. Send a Command Sparkle (`other_tonic.ttsc__turn_off()`) and let the Tonic transition itself.
* **DO use `self.get_state(layer=0)` to read state:** Prefer `self.get_state()` over touching internal `_state_layers`.
* **DO remember that multiple `to_state()` calls on the same layer inside one Sparkle overwrite each other:** Because transitions stage in `self._next_states[layer]` and commit at the *end* of the Sparkle, calling `self.to_state("a")` followed by `self.to_state("b")` in the same method transitions only to `"b"`.

---

## 7. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### State Transition Methods & Naming Patterns

| Method / Pattern | Purpose |
| :--- | :--- |
| `self.to_state(state, layer=0, payload=None)` | Stages a 1D (`"idle"`), 2D (`("active", "heating")`), or reset (`None`) transition on `layer`. |
| `self.to_sub_state(sub_state, layer=0, payload=None)` | Switches only the secondary sub-state while keeping the current primary state active. |
| `self.get_state(layer=0) -> tuple` | Returns the active `(primary, secondary)` state tuple for `layer`. |
| `prefix_<primary>__<action>` | 1D state handler on Layer 0 (`ttsc_idle__brew`, `ttse_active__on_enter`). |
| `prefix_<primary>_<sub_state>__<action>` | 2D sub-state handler on Layer 0 (`ttse_active_heating__on_enter`). |
| `prefix_<layer>_<primary>[_<sub_state>]__<action>` | Parallel state layer handler (`ttse_1_led_blink_on__on_enter`). |

### `ttStateParcel` Attributes

| Attribute | Description |
| :--- | :--- |
| `old_state` / `new_state` | Previous and new `(primary, secondary)` tuples. |
| `old_primary` / `old_sub` / `new_primary` / `new_sub` | Direct shortcuts to the primary and secondary state strings (or `None`). |
| `layer` | Integer layer index (`0`, `1`, ...). |
| `payload` *(alias: `val`)* | Optional payload passed to `to_state()` or `to_sub_state()`. |

---

## 8. Next Steps & Living Blueprints

* **Continue Learning:** [5. Singletons & Services](at_your_service.md)
* **Under the Hood:** [Distiller & Scenario Engine (`_ttss__set_layer_state`)](../under_the_hood/distiller_scenario_engine.md)
* **Living Architecture Blueprints:** [04. 2D & Parallel Layer State Machines + Late Binding](../under_the_hood/traces/04_state_machine_2d_layers.md)


---

## `File: docs/core_concepts/logging_tracing_testing.md`

# Logging, Tracing & Testing:</br> Mastering the `ttDistiller`

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Distiller](../assets/tasktonic-distiller.png)

</div>
<div class="tt-split-text" markdown="1">

Testing concurrent, time-dependent software is usually where developer joy goes to die. A test passes 99 times locally and fails on run 100 in CI because a timer woke up two milliseconds late—and verifying a 30-second watchdog forces your test suite to sit idle for 30 real seconds.

In TaskTonic, observability and deterministic testing are brewed straight into the core. With **`ttDistiller`**, **`ttTime`** (Virtual Time), **`ttDistillerScenario`**, **`ttDistillerTraceDoc`**, and **`ttPlacebo`**, you can distill hours of simulated behavior into millisecond-fast, 100% repeatable `pytest` scenarios—and export living Markdown and Mermaid documentation directly from every verified run.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **`ttFormula.brew()` (`_bootstrap_environment`):** A *Two-Phase Environment Bootstrapper* initializing virtual time, `ttLedger` (with its static `ttStore` formula), `MainCatalyst`, and `GlobalDistiller` before any Tonic or Drop is allocated.
* **`ttDistiller` & `ttScreenPrinter`:** An *Asynchronous Telemetry Collector & ANSI Trace Formatter* running on an isolated `AMBIENT` Catalyst (`DistillerCatalyst`) with contagious `force_stealth` isolation.
* **Log Modes (`OFF`, `QUIET`, `FULL`, `STEALTH`):** *Zero-Overhead to Full-Telemetry Dispatchers* bound directly to specialized `_tt_fizz` execution methods at instantiation time.
* **`_tt_fizz_distilling`:** An *In-Place Contract Evaluator* that runs Sparkles and evaluates scenario assertions (`dassert`) and filters (`check`) atomically on the active Catalyst without stop-the-world barriers.
* **Late-Bound Path Resolver (`@Tonic` / `@Store`, `.attr`, `[key]`):** A *Unified Reflection & Indexing Engine* shared by `check`, `dassert`, and `alter_param`, guarded by automatic cross-Catalyst safety checks (`_tt_thread_safe`).
* **`ttPlacebo` & `substitute()`:** A *Dynamic Actor Test Double (Spy & Stub)* injected transparently at allocation time (`__new__`) that blocks all production code on the substituted class while keeping supervision and Service auto-teardown intact.

</details>


## 1. Configuring the Distiller & Tonic Log Modes

Configure logging and testing declaratively inside `creating_formula()` of your `ttFormula` (or override via keyword arguments in `MyFormula.brew(distiller="testing", real_time=False)`). Because `ttFormula._bootstrap_environment()` executes before the Formula allocates as a `ttTonic`, the clock, ledger, and distiller are active *before* the very first Tonic exists.

```python
from TaskTonic import ttFormula


class MyAppFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",             # "off" | "logging" | "testing"
            "tasktonic/distiller/real_time": False,       # False = Virtual Time, True = Wall Clock
            "tasktonic/distiller/output": "screen_text",  # "none" | "screen_text" | "screen_dump"
            "tasktonic/distiller/log_default": "OFF",     # "OFF" | "QUIET" | "FULL" | "STEALTH"
            "tasktonic/distiller/slow_sparkle_sec": 0.3,  # Highlight Sparkles slower than 300ms
        }
```

### 1.1 The Three Distiller Modes (`tasktonic/distiller`)

| Mode | Clock Default | Tonic Log Mode Resolution | Fizz Engine Used | When to Use |
| :--- | :--- | :--- | :--- | :--- |
| **`"off"`** | `real_time=True` | Everything is forced to **`STEALTH`**. Uses `_NullDistiller` (no `DistillerCatalyst` spawned). | `_tt_fizz_stealth` | High-speed production deployment with zero logging or trace overhead. |
| **`"logging"`** | `real_time=True` | Resolves: own `_tt_flavor["log_mode"]` $\rightarrow$ parent's mode $\rightarrow$ `tasktonic/distiller/log_default` (`"OFF"`). | `_tt_fizz_stealth`, `_tt_fizz_quiet`, or `_tt_fizz_full` | Live development, debugging, and production observability. |
| **`"testing"`** | `real_time=False` | Promotes **all** Tonics to **`FULL`** (preserving `QUIET` packing if explicitly configured), *unless* `STEALTH` or `force_stealth` is set. | **`_tt_fizz_distilling`** | Automated `pytest` unit and integration testing with `ttDistillerScenario`. |

### 1.2 Tonic Log Modes & Contagious `force_stealth`
Every Tonic exposes `self.log()`, supporting human-readable text, categorical `markers`, and structured key-value `probes`:

```python
self.log(
    "Boiler temperature updated",
    markers=["THERMAL", "OK"],
    probes={"temp_c": 92.5, "heater_on": True},
)
```

In `"logging"` mode, control verbosity per Tonic through `_tt_flavor`:

* **`"OFF"`:** Default fallback. Uses `_tt_fizz_stealth`—no log tags, no trace dicts, zero overhead.
* **`"QUIET"`:** **Transactional Smart Packing (`SP`).** Silently buffers events during a Sparkle. If the Sparkle finishes *without* calling `self.log()` or changing state, **nothing is emitted**. If it *did* log or transition state, it emits a single packed `SP`...`SE` block.
* **`"FULL"`:** Emits `SC` (Sparkle Queued with caller tracking), `SS` (Sparkle Start), all `SL`/`FS` logs and state transitions, and `SE` (Sparkle End with duration).
* **`"STEALTH"` & `"force_stealth": True`:** Suppresses all traces. Setting `"force_stealth": True` in `_tt_flavor` makes stealth **contagious across the creation tree**: every child Infusion spawned by a `force_stealth` Tonic inherits `force_stealth = True` automatically regardless of its own `_tt_flavor`. `ttDistiller` itself sets `"force_stealth": True` so its helpers (such as `ttScreenPrinter`) never pollute application traces.

Calling `self.log()` in `"OFF"` or `"STEALTH"` mode is a near-zero-cost no-op, so you can leave diagnostic logs right in your production code.

### 1.3 Reading Live Terminal Output (`ttScreenPrinter`)
When `tasktonic/distiller/output` is `"screen_text"`, `ttScreenPrinter` formats traces with color-coded 2-letter prefixes:

* **`FL` / `FC` / `FA` (Blue):** Framework Lifecycle (Tonic created/destroyed, Catalyst started/stopped, App finished).
* **`SC` / `SS` / `SE` (Dim / White):** Sparkle Queued (`<---`), Sparkle Started, Sparkle Ended (`[in 0.001s]`, or bright red `[in 0.350s!!]` if it exceeds `slow_sparkle_sec`).
* **`SP` (White):** Sparkle Packed (a `QUIET` Tonic that emitted a log or state transition during its run).
* **`FS` (Green):** Framework System action (`-> COMMIT PENDING` and `-> TO STATE [primary.secondary]`).
* **`SL` (Cyan):** Standard Tonic `self.log()` output, including `[markers]` and `| probes: {...}`.
* **`DL` / `DN` (Orange):** Distiller Tester Logs (`app.dlog(...)`) and automatic Scenario Notes.

---

## 2. Deterministic Scenario Testing (`ttDistillerScenario`)

When `tasktonic/distiller` is `"testing"`, brewing your Formula (`app = MyTestFormula.brew()`) prepares `app.distiller` with trace buffering enabled and freezes the virtual clock at `00:00:00.000` (`real_time=False`). Because `creating_starting_tonics()` executes inside `MainCatalyst` only once `scenario.execute()` begins, **all scenario rules are fully late-bound by text expressions**—you never reference live child Tonic instances while authoring the scenario.

For calendar-based scheduled timers (`TaskTonic.ttCraft`), call **`ttTime.set_virtual_epoch(anchor_dt.timestamp())`** right after brewing your Formula to anchor wall-clock dates (including leap years and DST transitions).

Orchestrate tests via **`scenario = app.distiller.create_scenario("Name")`** by chaining **Sequential Steps** (`add_step`) and **Background Triggers** (`add_trigger`).

### 2.1 The Fluent Scenario API: `.expect()`, `.and_expect()`, `.or_expect()`

Steps and triggers support full **Disjunctive Normal Form (DNF)** boolean logic:
`expect(A).and_expect(B).or_expect(C).and_expect(D)` evaluates as **`(A AND B) OR (C AND D)`**.
Adding a step with no `.expect()` clauses (`scenario.add_step("Drain").end_step()`) creates a **Drain-to-Completion step** that waits until `MainCatalyst` depletes all active Tonics and queued work.

Every `.expect(...)` clause supports the following match filters:

* **`tonic`:** Name of the Tonic (e.g., `"dut"` or `"Thermostat"`).
* **`on_state`:** Target state string (`"welcome"` or `"active.heating"` for 2D states). Combine with `layer=1` to match orthogonal state layers.
* **`on_sparkle`:** Name of a Sparkle that finished executing or was intercepted by a `ttPlacebo` (`"ttsc__start_demo"`, `"ttse__on_finished"`).
* **`on_log_marker`:** A marker string emitted via `self.log(..., markers=["READY"])`.
* **`on_probe`:** Dict matching logged probe values or predicates (`on_probe={"pongs": 3}`, `on_probe={"temp": lambda v: v < 18.0}`).
* **`on_time` / `on_step_duration` / `on_sparkle_duration`:** Float (50ms tolerance), `(min, max)` tuple, or predicate checking virtual timestamps and durations.
* **`check`:** Declarative late-bound path/condition filter evaluated against the matched Tonic or any `@TonicName` / `@StoreName` target (Section 2.2). If `tonic` and `on_state` match, yet `check` evaluates to `False`, **the scenario stays in the current step and waits for the next matching event**.

### 2.2 Late-Bound Path Expressions, `check`, `dassert` & Cross-Catalyst Safety

TaskTonic uses one unified late-bound path resolver across **filtering** (`.expect(check=...)`), **asserting** (`.on_match(dassert=...)`), and **mutating** (`.on_match(alter_param=...)`).

#### Path Expression Syntax
Every path string resolves *at evaluation time*, supporting optional `@TonicName` / `@StoreName` addressing, dot attributes (`.attr`), and bracket indexing (`[key]`):

* **Matched Tonic attributes:** `"step_cnt"`, `"sensor.temp"`, `"state"`
* **Lists, dicts, parcels, and Store cursors:** `"events[-1].val"`, `"events[-1][.]"`, `"ui_settings[theme]"`, `"ledger.formula[app/ui_theme]"`
* **Cross-Tonic & Named `ttStore` addressing via `@Name`:** `"@ClientA.temp_hits"`, `"@sensordata[drive/motor#0/power]"`

> **Cross-Catalyst Safety Guard (`_tt_thread_safe`):** Because `check`, `dassert`, and `alter_param` evaluate synchronously on the matched Tonic's Catalyst, accessing another Tonic via `@TonicName` on a **different Catalyst** automatically raises a `RuntimeError`—*unless* the target class declares `_tt_thread_safe = True` (as `ttStore`, `StoreNode`, and `PickSelection` do).

#### `check` vs. `dassert`

* **In `.expect(check=...)` (Filter):** Checks whether this event is the exact moment you are waiting for. Returns `False` quietly without failing the test.
* **In `.on_match(dassert=...)` (Hard Assertion):** Evaluates once the step matches. If any condition fails, the Distiller logs a `DASSERT_FAIL` note, aborts the scenario, marks the step `FAIL`, and raises an `AssertionError` in `pytest`.

Both `check` and `dassert` accept a **single item** or a **`list` of items** (short-circuit `AND` logic). Each item can be:

1. **A 2- or 3-tuple for equality (`==` default):**
   * `("step_cnt", 1)` $\rightarrow$ checks `tonic.step_cnt == 1`
   * `("@Store[drive/motor#0/power]", 60.0, "Unexpected motor power")` $\rightarrow$ with custom failure message
2. **A tuple with an operator sub-tuple `("op", *args)`:**
   * `("step_cnt", (">=", 2))` $\rightarrow$ checks `tonic.step_cnt >= 2`
   * `("ui_settings[opacity]", ("between", 0.5, 1.0))` $\rightarrow$ checks `0.5 <= opacity <= 1.0`
   * `("name", ("in", ["dut", "backup"]))` $\rightarrow$ membership check
   * `("pong_history", ("contains", 2))` $\rightarrow$ element or substring presence
   * `("ledger.formula[app/ui_theme]", ("is", None), "Key should be removed")` $\rightarrow$ identity check
   * *Supported operators:* `"=="`, `"!="`, `">"`, `">="`, `"<"`, `"<="`, `"between"`, `"in"`, `"not in"`, `"contains"`, `"is"`, `"is not"`.
3. **A callable (`lambda` or `def` function) or `(callable, "Custom message")`:**
   * `lambda ctx: len(ctx.tonic.throttle_events) == 2`
   * `ctx` (`ttMatchContext`) exposes `ctx.tonic`, `ctx.distiller`, `ctx.ledger`, `ctx.step`, `ctx.trace`, `ctx.dlog`, `ctx.get_tonic("Name")`, `ctx.dassert(cond, msg)`, and proxies attributes directly to `ctx.tonic`.

### 2.3 Injecting Actions & Flow Control in `.on_match()`

When a step or trigger matches (and its `dassert` checks pass), `.on_match()` runs actions in deterministic order:

* **`dlog`:** Logs an orange tester note (`DN`) into the trace output.
* **`dassert`:** Declarative assertion tuple, callable, or list of conditions.
* **`alter_param`:** 2-tuple `(path_expr, new_value)` (or list of 2-tuples) using the same late-bound path syntax (`("current_temp", 16.5)`, `("ui_settings[brightness]", 85)`, `("@Store[env/temp]", 25.0)`). Direct Tonic attributes route through `tt_test_alter()`, container subscripts perform `container[key] = value`, and `ctx.override_caller("Tester")` stays active so reactive follow-up Sparkles trace cleanly as `(from: Tester)`.
* **`trigger_sparkle`:** Tuple `("TonicName", "ttsc__method", (arg1, ...))` (or list of tuples) queueing a Sparkle with `"Tester"` as the caller.
* **`reply_from_placebo`:** Tuple `("PlaceboName", "ttse__on_reply", (arg1, ...))` instructing a `ttPlacebo` to send an Event Sparkle back to its parent TUT.
* **`callback` / `call_func`:** Custom Python hook function `fn(ctx)` or `fn(tonic, dlog)`—ideal for multi-step checks via `ctx.dassert(cond, msg)` or Store removals such as `lambda ctx: ctx.ui_settings.remove("temp_override")`.
* **`fast_forward_sec`:** Queues a virtual clock jump (`queue_fast_forward`) that runs once all pending Sparkles for the current timestamp (such as `on_enter` hooks) complete, advancing `ttTime` by `X` seconds and waking all Catalysts.
* **`yield_to_test=True`:** Pauses `MainCatalyst` and returns control from `scenario.execute()` back to your Python test script for deep manual inspections. Calling `scenario.execute()` again resumes from the next step.
* **`abort=True`:** Immediately stops the scenario run and exits `scenario.execute()`.

### 2.4 Non-Step Reactive Rules: `scenario.add_trigger()`

When you need an `.expect(...).on_match(...)` rule that stays active in the background rather than advancing your sequential test steps, use **`scenario.add_trigger(name, once=False, max_triggers=None)`**:

* **Background Placebo Responder:** Automatically respond to repeated `ttsc__ping` calls on a `ttPlacebo` (`max_triggers=3`) while your main steps focus on high-level state transitions.
* **Invariant Watchdog:** Watch for a forbidden state or error marker across the entire run and halt immediately via `.on_match(dassert=..., abort=True)`.

---

## 3. Testing Philosophy: Unit Testing vs. Integration Testing

TaskTonic draws a clear architectural boundary between **Unit Testing a single Tonic** and **Integration Testing multiple Tonics across Catalysts**:

| Dimension | 1. Tonic Unit Test *(Deep Inspection)* | 2. Integration Test *(Choreography)* |
| :--- | :--- | :--- |
| **Scope** | A single Tonic Under Test (TUT) isolated on `MainCatalyst`; child dependencies are replaced via `distiller.substitute(..., ttPlacebo)`. | Multiple real Tonics interacting across `MainCatalyst` and background worker Catalysts (`BgWorkerCatalyst`, etc.). |
| **Execution** | Runs 100% single-threaded on the main thread (`MainCatalyst`). | Multi-Catalyst: worker Catalysts run freely without artificial global gate locks. |
| **How to Inspect & Steer** | Combine declarative Steps with **`yield_to_test=True`**. Because `MainCatalyst` runs on the main thread, yielding freezes the entire world deterministically so your Python script can inspect attributes, verify encapsulation errors, and call `scenario.execute()` to resume. | Steer and verify strictly through **Steps, Triggers, `check`, `dassert`, `alter_param`, and `callback`**. Because evaluation executes *synchronously inside `_tt_fizz_distilling` on the matched Tonic's own Catalyst*, inspections are safe—and illegal cross-Catalyst access to non-`_tt_thread_safe` Tonics raises a `RuntimeError` immediately. |

---

## 4. Example A: Unit Testing a TUT with `ttPlacebo` & `yield_to_test`

When unit-testing an `UpdateManager` (TUT) that spawns a `NetworkDownloader` child Infusion, calling `self.distiller.substitute(NetworkDownloader, name="MockNet")` swaps the child at allocation time (`ttTonic.__new__`) with a **`ttPlacebo`**. Zero lines of `NetworkDownloader`'s production code—including its `__init__`, `ttse__on_start`, or `ttse__on_finishing`—ever execute, while framework supervision and Service auto-teardown continue working normally:

```python
import pytest
from TaskTonic import ttFormula, ttTonic


# =============================================================================
# 1. PRODUCTION CODE (100% Untouched)
# =============================================================================
class NetworkDownloader(ttTonic):
    def __init__(self, endpoint_url: str, retries: int = 3):
        super().__init__(name="NetDownloader")
        self.endpoint_url = endpoint_url
        self.retries = retries

    def ttse__on_start(self):
        raise RuntimeError(
            "Production on_start should not run under ttPlacebo!"
        )

    def ttsc__fetch_payload(self, version_tag: str):
        raise RuntimeError(
            "Real network socket should not open during unit tests!"
        )


class UpdateManager(ttTonic):
    def __init__(self, name: str = "UpdaterTUT"):
        super().__init__(name=name)
        self.installed_version = None

    def ttse__on_start(self):
        self.downloader = NetworkDownloader(
            "[https://api.tasktonic.dev](https://api.tasktonic.dev)",
            retries=5,
        )
        self.to_state("idle")

    def ttsc_idle__run_update(self):
        self.to_state("downloading")
        self.downloader.ttsc__fetch_payload("v1.0.0")

    def ttse_downloading__on_download_complete(self, data: dict):
        self.installed_version = data["version"]
        self.log(
            f"Update {data['version']} installed!",
            markers=["INSTALLED"],
        )
        self.to_state("completed")


# =============================================================================
# 2. UNIT TEST SCRIPT (Uses substitute(), yield_to_test, and dassert)
# =============================================================================
class UpdateTestFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.distiller.substitute(NetworkDownloader, name="MockNet")
        self.tut = UpdateManager(name="UpdaterTUT")


def test_unit_update_manager_with_placebo():
    app = UpdateTestFormula.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Test TUT with Placebo Infusion")
        # Step 1: Wait for TUT to reach 'idle', then yield to Python for deep check
        .add_step("Wait Idle & Yield")
            .expect(tonic="UpdaterTUT", on_state="idle")
            .on_match(
                dassert=("installed_version", ("is", None)),
                yield_to_test=True,
            )
            .end_step()
        # Step 2: Placebo intercepts 'ttsc__fetch_payload' and sends an event to TUT
        .add_step("Placebo Intercepts & Replies")
            .expect(tonic="MockNet", on_sparkle="ttsc__fetch_payload")
            .on_match(
                dlog="Placebo caught ttsc__fetch_payload! Sending simulated event...",
                reply_from_placebo=(
                    "MockNet",
                    "ttse__on_download_complete",
                    ({"version": "v1.0.0", "ok": True},),
                ),
            )
            .end_step()
        # Step 3: Verify TUT transitions to 'completed' and updated its attribute
        .add_step("Verify Completed")
            .expect(tonic="UpdaterTUT", on_state="completed")
            .on_match(
                dassert=("installed_version", "v1.0.0"),
            )
            .end_step()
    )

    try:
        # Phase 1: Run until 'Wait Idle & Yield' returns control to our test function
        scenario.execute(timeout_sec=1.0)

        # Deep unit-level inspection while MainCatalyst is deterministically paused
        mock_net = app.ledger.get_tonic_by_name("MockNet")
        assert mock_net.init_args == ("[https://api.tasktonic.dev](https://api.tasktonic.dev)",)
        assert mock_net.init_kwargs == {"retries": 5}
        with pytest.raises(RuntimeError, match="Strict Encapsulation Error"):
            app.tut.to_state("illegal_external_state_change")

        # Trigger the update command and resume the scenario
        app.tut.ttsc__run_update()
        trace = scenario.execute(timeout_sec=1.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)
```

---

## 5. Example B: Integration Testing Timers, `ttStore` & Late-Bound Paths

In an integration test, multiple Tonics, timers (`ttTimerRepeat`), and named `ttStore` instances cooperate. Using late-bound path expressions (`@hvac[...]`, 2-tuple `alter_param`), `check`, `dassert`, and `fast_forward_sec`, you can verify the entire interaction inside a single fluent scenario chain:

```python
from TaskTonic import ttFormula, ttStore, ttTimerParcel, ttTimerRepeat, ttTonic


class SmartThermostat(ttTonic):
    def __init__(self, name: str = "Thermostat"):
        super().__init__(name=name)
        self.store = ttStore("hvac")
        self.current_temp = 21.0
        self.target_temp = 18.0
        self.poll_count = 0

    def ttse__on_start(self):
        self.to_state("monitoring")
        ttTimerRepeat(seconds=10.0, name="check_temp")

    def ttse_monitoring__on_tmr_check_temp(self, parcel: ttTimerParcel):
        self.poll_count += 1
        self.log(
            f"Measured {self.current_temp}C",
            markers=["MEASURED"],
            probes={"temp": self.current_temp, "polls": self.poll_count},
        )
        if self.current_temp < self.target_temp:
            self.to_state("heating")

    def ttse_heating__on_enter(self):
        self.store["boiler/state"] = "ON"
        self.log(
            "Boiler turned ON!",
            markers=["BOILER_ON"],
            probes={"temp": self.current_temp},
        )


class ThermostatIntegrationFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.thermostat = SmartThermostat(name="Thermostat")


def test_thermostat_virtual_time_integration():
    app = ThermostatIntegrationFormula.brew()

    scenario = (
        app.distiller.create_scenario("Thermostat Virtual Time Integration")
        # Step 1: Wait for monitoring state, verify poll_count == 0, jump 20s (2 polls)
        .add_step("Initial Monitoring")
            .expect(tonic="Thermostat", on_state="monitoring")
            .on_match(
                dassert=("poll_count", 0),
                fast_forward_sec=20.0,
            )
            .end_step()
        # Step 2: Wait until poll_count == 2, then drop temperature to 16.5C and jump 10s
        .add_step("Wait for 2nd Poll & Drop Temp")
            .expect(
                tonic="Thermostat",
                on_log_marker="MEASURED",
                check=("poll_count", 2),
            )
            .on_match(
                dassert=("current_temp", 21.0),
                alter_param=("current_temp", 16.5),
                fast_forward_sec=10.0,
            )
            .end_step()
        # Step 3: Verify transition to 'heating' and Store update via '@hvac[...]'
        .add_step("Boiler Activates")
            .expect(
                tonic="Thermostat",
                on_log_marker="BOILER_ON",
                check=("@hvac[boiler/state]", "ON"),
            )
            .on_match(
                dassert=[
                    ("current_temp", ("<", 18.0)),
                    ("poll_count", 3),
                    ("@hvac[boiler/state]", "ON"),
                ],
            )
            .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert trace.get_probe_values("temp", tonic_name="Thermostat") == [
            21.0,
            21.0,
            16.5,
        ]
    finally:
        app.finish_distilling(reset_framework=True)
```

---

## 6. Inspecting Traces & Generating Living Docs (`ttDistillerTrace` & `ttDistillerTraceDoc`)

`scenario.execute()` returns a **`ttDistillerTrace`** object supporting rich slicing, sequence checks, and automated Markdown/Mermaid documentation export.

### 6.1 Trace Slicing & Verification (`ttDistillerTrace`)

* **Status & Counts:** `trace.result()`, `trace.result("Step Name")`, `trace.get_trigger_count("Trigger Name")`, and `trace.get_step_statuses()`.
* **Slicing Sub-Traces:**
  * `trace.for_step("Step Name")`: New `ttDistillerTrace` containing only events recorded during that step.
  * `trace.between_steps("Start Step", "End Step")`: Slices events between two step matches.
  * `trace.for_tonics("dut", "MockNet")`: Filters events involving specific Tonics.
  * `trace.between_time(start_sec=1.0, end_sec=5.0)`: Slices events by virtual timestamp.
  * `trace_a + trace_b`: Chronologically merges two `ttDistillerTrace` objects.
* **Data Extraction:**
  * `trace.get_probes("step_cnt", tonic_name="dut")` $\rightarrow$ `[(timestamp, val), ...]` (or `get_probe_values(...)` for `[val1, val2, ...]`).
  * `trace.get_states(tonic_name="dut", layer=0)` $\rightarrow$ `[(timestamp, "welcome"), ...]` (or `get_state_values(...)`).
  * `trace.get_sparkles(tonic_name="dut", fmt="full")` $\rightarrow$ `["dut.ttse__on_start", "dut[hello].ttse__on_enter", ...]`.
  * `trace.has_sequence(["state:booting", "sparkle:ttsc__ping", "marker:PONG_1", "probe:pongs=2"], strict=False)`.

### 6.2 Living Markdown & Mermaid Reports (`ttDistillerTraceDoc`)

Call `trace.create_doc("Title")` to assemble living Markdown and Mermaid architecture reports directly from a verified run. All generated diagrams use theme-safe translucent fills (`rgba(...)`) for both light and dark modes, and Unicode-safe label sanitization so they render cleanly across MkDocs Material and PyCharm Markdown Preview.

```python
doc = (
    trace.create_doc(title="DeviceClient Verification Report")
    .add_text("Auto-generated from live `ttDistillerScenario` execution.")
    .add_step_summary_table(title="Scenario Steps")
    .add_state_diagram("DeviceClient", title="State Diagram (`DeviceClient`)")
    .add_state_sequence("DeviceClient", title="State Sequence (`DeviceClient`)")
    .add_state_timeline("DeviceClient", title="State Timeline (`DeviceClient`)")
    .add_sequence_diagram(
        title="Full Sparkle & State Sequence",
        tonics=["DeviceClient"],
        tonic_order=["Tester", "DeviceClient"],
        include_steps=True,
        include_system_sparkles=False,
    )
    .add_probe_table("tx_count", tonic_name="DeviceClient")
    .add_probe_chart("tx_count", tonic_name="DeviceClient")
    .add_screen_log(title="Execution Log", colored=True, font_size=8)
)

doc.save("docs/reports/device_client_report.md")
```

### 6.3 The State Visualization Trio

Because no single diagram answers every architectural question, `ttDistillerTraceDoc` provides three complementary state views for any Tonic:

| Method | Primary Question Answered | Best Used For |
| :--- | :--- | :--- |
| `add_state_diagram()` | *Which states, sub-states, and edges were covered?* | Structural overview, deduplicated transition coverage, composite sub-state blocks |
| `add_state_sequence()` | *In what exact chronological order did transitions fire?* | Step-by-step transition order, sub-state entry/exit flow, frozen `0.000s` virtual-time runs |
| `add_state_timeline()` | *How long did each state stay active and how do layers align in time?* | Non-overlapping Gantt analysis, retry backoffs, parallel multi-layer alignment |

#### 1. State Diagram (`add_state_diagram`)
Deduplicates repeated transitions (default `label_mode="count"`, e.g. `(2x)`) and nests sub-states inside composite state blocks.

* **Variant A vs. Variant B exits:** Exits triggered by a sub-state-specific handler (e.g., `_tts_connected_flushing__flush`) originate directly from that sub-state node. Exits triggered by a primary-state or generic fallback handler (e.g., `ttsc__disconnect`) originate from the outer composite border.
* **Single vs. Multi-Layer:** A single active layer renders flat. When multiple layers are present, each renders in its own `Layer N` block side-by-side (or stacked via `separate_layers=True`).

```mermaid
stateDiagram-v2
    [*] --> connecting: ttse__on_start
    connecting --> reconnecting: _tts__attempt_connect (2x)
    reconnecting --> connecting: ttse__on_tmr_retry_connect (2x)
    connecting --> connected: _tts__attempt_connect
    state connected {
        state ".flushing" as connected_flushing
        state ".transmitting" as connected_transmitting
        [*] --> connected_flushing: ttse__on_enter
        connected_flushing --> connected_transmitting: _tts__flush
    }
    connected --> disconnected: ttsc__disconnect
    disconnected --> [*]: ttsc__finish
```

#### 2. State Sequence (`add_state_sequence`)
Draws every transition chronologically using dashed arrows (`-->>`) with `@timestamp` (and `(+delta)` when time elapsed). Sub-state activity is highlighted inside a translucent `rect` block; leaving a primary state directly from a sub-state inserts an implicit return arrow to the primary hub inside the block before exiting cleanly. Pass `numbered=True` to enable `autonumber`.

```mermaid
sequenceDiagram
    participant _start as [*]
    participant connecting as [connecting]
    participant connected as [connected]
    participant connected_flushing as [.flushing]
    participant connected_transmitting as [.transmitting]
    participant disconnected as [disconnected]

    _start-->>connecting: ttse__on_start @0.000s
    connecting-->>connected: _tts__attempt_connect @0.001s
    rect rgba(78, 201, 176, 0.14)
        connected-->>connected_flushing: ttse__on_enter @0.001s
        connected_flushing-->>connected_transmitting: _tts__flush @0.001s
        connected_transmitting-->>connected: @0.002s
    end
    connected-->>disconnected: ttsc__disconnect @0.002s
    disconnected-->>_start: ttsc__finish @0.002s
```

#### 3. State Timeline (`add_state_timeline`)
Renders a non-overlapping Mermaid Gantt chart with real trigger timestamps (`@0.000s`) in the left column and dynamic `leftPadding`. Same-level states never overlap visually: zero-duration cascades receive compact sequential visual slices while keeping their exact `@timestamp` on the left, and sub-state bars (`↳ .flushing`, `↳ .transmitting`) nest neatly beneath their parent bar.

```mermaid
%%{init: {'gantt': {'leftPadding': 225}}}%%
gantt
    title State Timeline - DeviceClient (Layer 0)
    dateFormat HH:mm:ss.SSS
    axisFormat %S.%L

    section ttse__on_start @0.000s
    connecting :active, 00:00:00.000, 100ms
    section _tts__attempt_connect @0.001s
    connected :active, 00:00:00.100, 200ms
    section ↳ ttse__on_enter @0.001s
    ↳ .flushing :done, 00:00:00.100, 100ms
    section ↳ _tts__flush @0.001s
    ↳ .transmitting :done, 00:00:00.200, 100ms
    section ttsc__disconnect @0.002s
    disconnected :active, 00:00:00.300, 100ms
```

### 6.4 Multi-Layer State Visualization

When a Tonic uses parallel state layers (e.g., Layer 0 running `a -> b -> c` while `[b].ttse__on_enter` activates Layer 1 `aa -> bb` and `[b].ttse__on_exit` clears Layer 1 back to `None`), leave `layers=None` to render all active layers together. Cross-layer triggers automatically display their originating state in TaskTonic's bracket notation (`[b].ttse__on_enter`, `[b].ttse__on_exit`).

```mermaid
stateDiagram-v2
    state "Layer 0" as L0 {
        state "a" as L0_a
        state "b" as L0_b
        state "c" as L0_c

        [*] --> L0_a: ttse__on_start
        L0_a --> L0_b: ttsc__to_b
        L0_b --> L0_c: ttsc__to_c
        L0_c --> [*]: ttsc__finish
    }

    state "Layer 1" as L1 {
        state "aa" as L1_aa
        state "bb" as L1_bb

        [*] --> L1_aa: [b].ttse__on_enter
        L1_aa --> L1_bb: _tts__step
        L1_bb --> [*]: [b].ttse__on_exit
    }
```

```mermaid
sequenceDiagram
    box rgba(86,156,214,0.12) Layer 0
        participant L0__start as [*]
        participant L0_a as [a]
        participant L0_b as [b]
        participant L0_c as [c]
    end
    box rgba(176,120,220,0.12) Layer 1
        participant L1__start as [*]
        participant L1_aa as [aa]
        participant L1_bb as [bb]
    end

    L0__start-->>L0_a: ttse__on_start @0.000s
    L0_a-->>L0_b: ttsc__to_b @1.000s (+1.0s)
    L1__start-->>L1_aa: [b].ttse__on_enter @1.000s
    L1_aa-->>L1_bb: _tts__step @2.500s (+1.5s)
    L1_bb-->>L1__start: [b].ttse__on_exit @4.000s (+1.5s)
    L0_b-->>L0_c: ttsc__to_c @4.000s (+3.0s)
    L0_c-->>L0__start: ttsc__finish @5.000s (+1.0s)
```

```mermaid
%%{init: {'gantt': {'leftPadding': 225}}}%%
gantt
    title State Timeline - ExampleTonic
    dateFormat HH:mm:ss.SSS
    axisFormat %M:%S
    tickInterval 1second

    section < LAYER 0 >
    ⠀ :done, 00:00:00.000, 0ms
    section ttse__on_start @0.000s
    a :active, 00:00:00.000, 1000ms
    section ttsc__to_b @1.000s
    b :active, 00:00:01.000, 3000ms
    section ttsc__to_c @4.000s
    c :active, 00:00:04.000, 1000ms
    section < LAYER 1 >
    ⠀ :done, 00:00:00.000, 0ms
    section [b].ttse__on_enter @1.000s
    aa :active, 00:00:01.000, 1500ms
    section _tts__step @2.500s
    bb :active, 00:00:02.500, 1500ms
```

### 6.5 Full Sparkle & State Sequence Diagrams (`add_sequence_diagram`)

Use `add_sequence_diagram()` to visualize message passing between `Tester` and one or more Tonics, complete with state notes, log notes, and `Step Matched` banners placed immediately after the triggering event.

Control left-to-right column order via `tonic_order`:

* If `tonic_order` is provided, listed participants appear first in that exact order (including `"Tester"` if specified).
* If `tonic_order` is omitted, `tonics` defines the initial order; any remaining participants follow in order of first appearance.

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant DeviceClient
    DeviceClient->>DeviceClient: ttse__on_start()
    Note over DeviceClient: STATE [connecting]
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    Note over DeviceClient: STATE [connected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note over DeviceClient: STATE [connected.transmitting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Wait for Transmitting
    end
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃1 ['TX']
    Tester->>DeviceClient: ttsc__disconnect()
    Note over DeviceClient: STATE [disconnected]
```
---

## 7. Do's & Don'ts of the `ttDistiller`

### DO's

* **DO configure distiller and time modes in `creating_formula()` (or `.brew(...)`):** Set `"tasktonic/distiller": "testing"` and `"tasktonic/distiller/real_time": False` so `ttFormula._bootstrap_environment()` initializes virtual time and `GlobalDistiller` before any Tonic is created.
* **DO keep scenarios 100% late-bound:** Never grab child Tonic attributes before `scenario.execute()` runs; address them declaratively via `"@StoreName[path]"`, `"attr[key]"`, or `ctx.get_tonic("Name")` inside `callback` hooks.
* **DO distinguish between `check` (filter) and `dassert` (assertion):** Use `check=...` inside `.expect()` when waiting for an attribute or Store path to reach a target value across multiple events. Use `dassert=...` inside `.on_match()` when the condition *must* hold at match time or fail the test immediately.
* **DO use the declarative tuple syntax for `check`, `dassert`, and `alter_param`:** Prefer `dassert=("@sensordata[drive/motor#0/power]", 60.0)` and `alter_param=("@sensordata[env/temp]", 25.0)` for direct reads/writes, and use `callback=lambda ctx: ...` for complex operations such as `.remove()` or multi-field checks.
* **DO use `ttTime.set_virtual_epoch()` for calendar timers:** Anchor wall-clock dates before running scheduled-timer scenarios (`TaskTonic.ttCraft`) so DST and leap-year tests are 100% repeatable.
* **DO use `yield_to_test=True` only in single-Catalyst Unit Tests (`MainCatalyst`):** When testing an isolated TUT on `MainCatalyst`, `yield_to_test=True` cleanly returns control to your Python test while virtual time is frozen.
* **DO use `dassert` and `callback` for Multi-Catalyst Integration Tests:** Let worker Catalysts run freely and inspect state inside `.on_match(dassert=..., callback=...)`, which runs safely inside `_tt_fizz_distilling` on the matched Tonic's own Catalyst.
* **DO set `"force_stealth": True` on custom logging or infrastructure Tonics:** Any helper Tonic spawned by a `force_stealth` Tonic inherits stealth automatically, preventing infinite logging loops.
* **DO call `app.finish_distilling(reset_framework=True)` (or use a `pytest` autouse fixture):** Always reset `ttLedger`, named `ttStore`s, Tonic caches, and `ttTime` between test runs.
* **DO combine the State Visualization Trio (`add_state_diagram`, `add_state_sequence`, `add_state_timeline`) for complex state machines:** Each view answers a different question (coverage, transition order, timing), and `separate_layers=True` keeps wide 3+ layer machines readable.
* **DO pass `tonic_order` to `add_sequence_diagram()` on multi-Tonic pipelines:** Keeps request/response arrows flowing cleanly left-to-right instead of jumping back and forth.

### DON'Ts

* **DON'T mutate Tonic states or attributes directly from outside:** Calling `dut.to_state(...)` from external test code raises a `Strict Encapsulation Error`. Use `.on_match(alter_param=("attr", val))` (or `("@Tonic.attr", val)`) or `dut.tt_test_alter("attr", val)`.
* **DON'T inspect non-thread-safe Tonics across Catalysts:** Accessing a worker Tonic on another Catalyst via `@Worker.attr` raises a `RuntimeError` unless that Tonic explicitly sets `_tt_thread_safe = True`. Match a step on the worker Tonic itself instead.
* **DON'T use `yield_to_test=True` to inspect background Worker Catalysts from the main thread:** Background Catalysts keep running when `MainCatalyst` yields; poking their attributes from the main Python thread creates race conditions.
* **DON'T pollute production Tonics with mock flags:** Never add `if is_testing:` branches to production classes. Use `self.distiller.substitute(RealClass, name="PlaceboName")` in your test Formula to swap dependencies transparently in `ttTonic.__new__`.
* **DON'T add `time.sleep()` or infinite self-queuing delay Tonics just to stretch Gantt timelines:** Blocking or never-idle Tonics stall `fast_forward_sec` quiescence. Use real virtual-time timers (`ttTimerSingleShot` / `ttTimerInterval`) or rely on `add_state_timeline()`'s built-in non-overlapping slice allocation.

---

## 8. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Distiller, Scenario & Placebo

| Member | Purpose |
| :--- | :--- |
| `app.distiller.create_scenario(name)` | Creates a fluent `ttDistillerScenario` builder. |
| `app.distiller.substitute(target_cls, with_tonic=ttPlacebo, name=None)` | Transparently swaps `target_cls` at allocation time without altering production code. |
| `scenario.add_step(name)` / `scenario.add_trigger(name, once=False, max_triggers=None)` | Defines sequential test steps or persistent background rules. |
| `.expect(...)` / `.and_expect(...)` / `.or_expect(...)` | DNF match filters (`tonic`, `on_state`, `layer`, `on_sparkle`, `on_log_marker`, `on_probe`, `on_time`, `on_step_duration`, `on_sparkle_duration`, `check`). |
| `.on_match(...)` | Executes actions (`dlog`, `dassert`, `alter_param`, `trigger_sparkle`, `reply_from_placebo`, `callback` / `call_func`, `fast_forward_sec`, `yield_to_test`, `abort`). |
| `scenario.execute(timeout_sec=...) -> ttDistillerTrace` | Runs (or resumes after `yield_to_test`) the scenario and returns the recorded trace. |
| `app.finish_distilling(reset_framework=True)` | Drains Distiller output and resets `ttLedger`, named `ttStore`s, caches, and `ttTime`. |
| `ttTime.set_virtual_epoch(timestamp)` | Anchors wall-clock calendar date/time in virtual-time mode (`real_time=False`). |

### `ttDistillerTrace` & `ttDistillerTraceDoc`

| Member | Purpose |
| :--- | :--- |
| `trace.result(step_name=None)` / `trace.get_step_statuses()` / `trace.get_trigger_count(name)` | Scenario pass/fail verification and trigger statistics. |
| `trace.for_step(...)` / `between_steps(...)` / `for_tonics(...)` / `between_time(...)` / `trace_a + trace_b` | Sub-trace slicing and chronological merging. |
| `trace.get_probes(...)` / `get_probe_values(...)` / `get_states(...)` / `get_state_values(...)` / `get_sparkles(...)` / `has_sequence(...)` | Structured data extraction and sequence assertions. |
| `trace.create_doc(title)` | Returns a `ttDistillerTraceDoc` fluent builder (`add_header`, `add_text`, `add_list`, `add_step_summary_table`, `add_screen_log`, `add_probe_table`, `add_probe_chart`, `add_sequence_diagram`, `add_state_diagram`, `save`). |

---

## 9. Next Steps & Living Blueprints

* **Continue Learning:** [9. Production, Errors & External Threads](production_errors_external_threads.md)
* **Under the Hood:** [Distiller & Scenario Engine Internals](../under_the_hood/distiller_scenario_engine.md)
* **Living Architecture Blueprints:** [06. Unit Testing a TUT with ttPlacebo](../under_the_hood/traces/06_placebo_unit_testing.md)

---

## `File: docs/core_concepts/production_errors_external_threads.md`

# Production, Errors & External Threads

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Production Safety](../assets/tasktonic-production.png)

</div>
<div class="tt-split-text" markdown="1">

Inside the TaskTonic lab, everything runs in crisp, isolated bubbles. The moment you open the lab window to production, however, your application meets the messy outside world: flaky sensors, dropped connections, third-party hardware SDKs running their own OS threads, external worker processes, and operators pressing `Ctrl+C` or restarting a service.

This guide covers the three practical boundaries every production TaskTonic application crosses: **fail-fast error handling**, **bridging external OS threads and processes safely** into your sparkling pipes, and **graceful shutdown** when the master switch is flipped.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **Fail-Fast Emergency Shutdown (`_trigger_emergency_shutdown`):** Uncaught exceptions inside a Sparkle print a full traceback and `ttLedger` dump and terminate the process immediately (`os._exit(1)`) in production—preventing silent zombie state—while re-raising cleanly in `"testing"` mode.
* **Expected Error Recovery & FIFO Flushing:** *Local `try/except` + 2D Sub-State Buffering (`("connected", "flushing")` $\rightarrow$ `("connected", None)`) + Backoff Timer Drop* so transient I/O faults recover without losing packets or breaking message order.
* **External Thread & Process Airlock:** Safe entry points (`tonic.ttsc__...()`, `tonic.ttse__...()`, and `ttStore("name")[path] = val`) that automatically isolate data via `_safe_copy()` and `RLock` when foreign OS threads or external child processes feed events into TaskTonic.
* **Graceful Signal Shutdown (`SIGINT` / `SIGTERM`):** Routing OS termination signals into `app.ttsc__finish()` so every Tonic runs `on_exit` $\rightarrow$ `on_finishing` $\rightarrow$ `on_finished` before the process exits.

</details>


## 1. Error Handling & The Fail-Fast Philosophy

In many thread-based Python apps, an uncaught exception on a background thread prints a traceback to stderr and silently kills that single thread—leaving the rest of the application limping along in a half-dead, corrupted state for hours.

TaskTonic takes an intentional **fail-fast** stance:

* **Uncaught Exception = Programming Bug:** If an unexpected exception escapes a Sparkle (such as a `KeyError`, `AttributeError`, or broken invariant), TaskTonic assumes the actor's state can no longer be trusted.
* **In Production (`"off"` / `"logging"`):** `_trigger_emergency_shutdown()` prints the full exception traceback together with a complete **`ttLedger` snapshot** (active Catalysts, Tonics, and states) and immediately terminates the process via `os._exit(1)`—allowing your OS supervisor (`systemd`, Docker, Kubernetes) to restart a clean instance.
* **In Testing (`"testing"`):** Instead of killing the test runner, the exception is captured and re-raised directly in `pytest` so failures surface immediately.

### Handling Expected Failures & Preserving FIFO Order (`DeviceClient`)
Transient real-world errors—timeouts, unplugged USB cables, malformed packets, or dropped sockets—are **not** bugs. Catch expected exceptions locally inside a Sparkle, transition to `"reconnecting"`, and retry with a non-blocking timer Drop.

What if callers keep sending `ttsc__tmt(data)` commands while the link is down—or while a reconnect is already in flight? Pairing a fallback buffer with a **2D sub-state** `("connected", "flushing")` keeps every transmit non-blocking and guarantees **strict FIFO order**:

1. While `"connecting"` or `"reconnecting"`, `ttsc__tmt` falls back to buffering into `self.tmt_pending`.
2. When the link comes up, `ttse_connected__on_enter` sees pending packets and stages `self.to_sub_state("flushing")`. Because state transitions execute as priority follow-ups at the front of the queue, the Tonic enters `("connected", "flushing")` **before** any `ttsc__tmt` that was already waiting in the queue can run.
3. While `"flushing"`, `ttsc_connected_flushing__tmt` overrides `ttsc_connected__tmt` so newly arriving packets keep appending to the back of `self.tmt_pending`, while `_tts_connected_flushing__flush` sends one packet per Sparkle via `_send_now()`.
4. Once the buffer is empty, `self.to_sub_state(None)` returns to `("connected", None)` and `ttsc_connected__tmt` resumes direct transmission through the exact same `_send_now()` helper.

```python
from collections import deque
from TaskTonic import ttStateParcel, ttTimerParcel, ttTimerSingleShot, ttTonic


class DeviceClient(ttTonic):
    def __init__(self, endpoint: str):
        super().__init__(name="DeviceClient")
        self.endpoint = endpoint
        self.retry_delay = 2.0
        self.tmt_pending = deque()

    def ttse__on_start(self):
        self.to_state("connecting")

    def ttse_connecting__on_enter(self):
        self._tts__attempt_connect()

    def _tts_connecting__attempt_connect(self):
        try:
            self._open_device_link(self.endpoint)
        except (ConnectionError, OSError) as err:
            self.log(f"Connection failed: {err}", markers=["CONN_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return

        self.retry_delay = 2.0
        self.to_state("connected")

    def ttse_reconnecting__on_enter(self, parcel: ttStateParcel):
        reason = parcel.payload["reason"]
        self.log(f"Retrying in {self.retry_delay:.1f}s (cause: {reason})")
        ttTimerSingleShot(seconds=self.retry_delay, name="retry_connect")
        self.retry_delay = min(self.retry_delay * 2.0, 30.0)

    def ttse_reconnecting__on_tmr_retry_connect(self, parcel: ttTimerParcel):
        self.to_state("connecting")

    # --- Connected: flush pending queue one Sparkle at a time ----------------
    def ttse_connected__on_enter(self):
        if self.tmt_pending:
            # Priority follow-up: runs BEFORE any already-queued ttsc__tmt
            self.to_sub_state("flushing")

    def ttse_connected_flushing__on_enter(self):
        self._tts__flush()

    def _tts_connected_flushing__flush(self):
        if not self.tmt_pending:
            self.to_sub_state(None)
            return

        # Peek first and pop only after success so mid-flush errors lose nothing
        data = self.tmt_pending[0]
        if not self._send_now(data):
            return

        self.tmt_pending.popleft()
        if self.tmt_pending:
            self._tts__flush()
        else:
            self.to_sub_state(None)

    def ttsc_connected_flushing__tmt(self, data):
        # Overrides ttsc_connected__tmt while flushing to preserve FIFO order
        self.tmt_pending.append(data)

    # --- Connected (sub-state None): direct transmit -------------------------
    def ttsc_connected__tmt(self, data):
        if not self._send_now(data):
            self.tmt_pending.append(data)

    # --- Fallback when connecting or reconnecting ----------------------------
    def ttsc__tmt(self, data):
        self.tmt_pending.append(data)

    def _send_now(self, data) -> bool:
        try:
            self._write_to_device(data)
            return True
        except (ConnectionError, OSError) as err:
            self.log(f"Transmit failed: {err}", markers=["TX_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return False

    def _open_device_link(self, endpoint: str):
        # Replace with real device/network handshake
        pass

    def _write_to_device(self, data):
        # Replace with real device/network write
        pass
```

Notice how cleanly every edge case resolves: if `_send_now()` fails halfway through flushing, the unsent item remains at index `0` of `self.tmt_pending`, the Tonic transitions back to `"reconnecting"`, and any already-queued `_tts__flush` bubble pops harmlessly.

---

## 2. Bridging External OS Threads & Processes (The Airlock)

Real applications regularly integrate third-party libraries that own their own OS threads—such as `paho-mqtt`, `pyserial` reader loops, GPIO interrupt listeners, or vendor hardware SDKs.

Think of the boundary between a foreign OS thread and TaskTonic as a **pressurized airlock**: raw external events enter through two safe ports and immediately become calm, ordered bubbles inside your Catalysts.

### 2.1 What Is Safe vs. Forbidden From a Foreign OS Thread

| Action From a Foreign OS Thread | Allowed? | Why / How TaskTonic Handles It |
| :--- | :---: | :--- |
| **`tonic.ttsc__...(*args, **kwargs)`** | **Safe** | Automatically detects the foreign thread (`get_catalyst() is None`), isolates mutable arguments via `_safe_copy()`, pushes atomically onto the Tonic's FIFO deque, and wakes the Catalyst. |
| **`tonic.ttse__...(*args, **kwargs)`** | **Safe** | Identical cross-boundary marshaling—ideal for forwarding external hardware or SDK events into a dedicated bridge Tonic. |
| **`ttStore("name")[path] = val`** / **`.set(...)`** | **Safe** | `ttStore` is lock-protected (`RLock`); writes immediately feed `ttStoreWatch` and `ttStoreCollector` Drops on any Catalyst. |
| **`tonic.to_state(...)` / `to_sub_state(...)`** | **Forbidden** | Raises `RuntimeError: Strict Encapsulation Error`. Queue a Command Sparkle (`tonic.ttsc__...()`) instead. |
| **Mutating `tonic.attr = ...` directly** | **Forbidden** | Bypasses Catalyst confinement and risks race conditions with running Sparkles. |
| **Creating `ttTimer*`, `ttStoreWatch`, or `ttStoreCollector`** | **Forbidden** | Raises `RuntimeError`: Drops must be created inside an active Tonic Sparkle so they bind to a Catalyst and `_my_drops`. |
| **Instantiating child `ttTonic`s** | **Forbidden** | Foreign threads have no active Tonic parent context. Spawn Tonics from `creating_starting_tonics()` or a Tonic Sparkle. |

### 2.2 Pattern: Wrapping a Foreign-Thread Library Inside a Bridge Tonic
Encapsulate the external library inside one dedicated bridge Tonic. The foreign thread's listener does nothing except forward incoming data through `self.ttse__...()` or `self.store[...]`, and `ttse__on_finishing()` stops the external thread cleanly during shutdown:

```python
import threading
from TaskTonic import ttStore, ttTonic


class MqttBridgeTonic(ttTonic):
    def __init__(self, broker_host: str):
        super().__init__(name="MqttBridge")
        self.broker_host = broker_host
        self.telemetry = ttStore("sensordata").at("mqtt")
        self._stop_event = threading.Event()
        self._external_thread = None

    def ttse__on_start(self):
        self.log(f"Starting external listener for {self.broker_host}")
        self._external_thread = threading.Thread(
            target=self._foreign_sdk_loop,
            name="ExternalMqttThread",
            daemon=True,
        )
        self._external_thread.start()
        self.to_state("listening")

    def _foreign_sdk_loop(self):
        """Simulates a third-party library running on its own OS thread."""
        while not self._stop_event.is_set():
            # Wait on external socket/SDK (never run this loop inside a Sparkle!)
            if self._stop_event.wait(timeout=1.0):
                break

            # Safe Port 1: Write high-frequency data directly into ttStore
            self.telemetry["last_rssi"] = -62

            # Safe Port 2: Queue an Event Sparkle onto this Tonic's Catalyst
            # Mutable dicts are automatically isolated by _safe_copy()
            self.ttse__on_external_packet({"topic": "home/temp", "val": 21.4})

    def ttse_listening__on_external_packet(self, packet: dict):
        # Back inside TaskTonic! Runs atomically on our Catalyst thread.
        self.log(f"Received {packet['topic']} = {packet['val']}")
        self.telemetry[packet["topic"]] = packet["val"]

    def ttse__on_finishing(self):
        # Always stop foreign threads cleanly during teardown
        self.log("Stopping external listener thread...")
        self._stop_event.set()
        if self._external_thread is not None:
            self._external_thread.join(timeout=2.0)
```

> **High-Frequency Tip:** If an external hardware thread emits thousands of readings per second, write them directly into a named `ttStore("daq")` and consume them through a **`ttStoreCollector`** Drop. That keeps the Catalyst queue uncrowded while preserving every sample in the collector's ringbuffer.

### 2.3 Delegating to External OS Processes (`subprocess` / `multiprocessing`)
When you need to invoke an external CLI tool or offload heavy **pure-Python CPU work** across multiple cores beyond Python's GIL, you can delegate that work to a separate OS process using `subprocess.Popen` or `multiprocessing.Process` via the exact same Bridge Tonic pattern:

* Launch the child process from `ttse__on_start()` or a Command Sparkle.
* Let a thin reader thread watch the process pipe or `multiprocessing.Queue` and forward completed results into your Catalyst via `self.ttse__...()` or `ttStore`.
* Always terminate and join the child process inside `ttse__on_finishing()` (`proc.terminate()`, `proc.wait(timeout=2.0)`) so no orphan OS processes survive shutdown.

> **Note on Dedicated Event Loops (GUI & OS Selectors):** While a Bridge Tonic is the right fit for standalone third-party threads or processes, full external event loops—such as a desktop GUI (`PySide6` / `Tkinter`) or OS-level `selectors` networking—integrate directly via specialized `ttCatalyst` subclasses (see [7. Understanding the ttCatalyst](understanding_ttcatalyst.md)).

---

## 3. Graceful Shutdown (`Ctrl+C`, `SIGINT` & `SIGTERM`)

Long-running production services—such as home automation hubs, gateways, or daemons running `SUSTAINED` Catalysts—must wind down cleanly when stopped via `Ctrl+C` (`SIGINT`) or `systemctl stop` / `docker stop` (`SIGTERM`).

Registering a lightweight signal handler that queues **`app.ttsc__finish()`** onto `MainCatalyst` triggers the full TaskTonic supervision cascade:

1. `MainCatalyst` wakes immediately and begins finishing the root `ttFormula`.
2. Every child Infusion runs `ttse_<state>__on_exit` $\rightarrow$ `ttse__on_finishing` $\rightarrow$ `ttse__on_finished`, closing serial ports, flushing `ttStoreCollector` buffers, and stopping external threads or child processes.
3. Services tear down cleanly as their last clients finish, and `DEPLETING` Catalysts exit automatically.

```python
import signal
import sys
from TaskTonic import ttCatalyst, ttFormula, ttShutdownMode, ttTonic


class GatewayController(ttTonic):
    def ttse__on_start(self):
        self.log("Gateway online. Press Ctrl+C to shut down cleanly.")

    def ttse__on_finishing(self):
        self.log("Flushing buffers and closing hardware handles...")

    def ttse__on_finished(self):
        self.log("Gateway stopped cleanly.")


class GatewayApp(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "GATEWAY",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        self.worker_cat = ttCatalyst(
            name="PersistentWorkers",
            shutdown_mode=ttShutdownMode.SUSTAINED,
        )
        self.gateway = GatewayController(name="Gateway")

    def ttse__on_finishing(self):
        # Stop any SUSTAINED Catalysts explicitly during root teardown
        if getattr(self, "worker_cat", None) is not None:
            self.worker_cat.stop()


def run_production_app():
    app = GatewayApp.brew()
    shutdown_requested = {"flag": False}

    def handle_os_signal(signum, frame):
        if shutdown_requested["flag"]:
            print("\nSecond signal received; forcing immediate exit.")
            sys.exit(1)
        shutdown_requested["flag"] = True
        print("\nShutdown signal received; winding down Tonics cleanly...")
        app.ttsc__finish()

    signal.signal(signal.SIGINT, handle_os_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_os_signal)

    app.sparkle()


if __name__ == "__main__":
    run_production_app()
```

Note the two-stage safeguard: the first `Ctrl+C` triggers an orderly `app.ttsc__finish()`, while a second `Ctrl+C` acts as a manual override if an external third-party thread refuses to release.

---

## 4. Production Configuration Checklist

Before deploying a TaskTonic service, verify four quick settings in `creating_formula()` and your teardown hooks:

1. **Choose the Right Distiller Mode:**
   * Maximum throughput (zero trace allocations, no `DistillerCatalyst`): `"tasktonic/distiller": "off"`.
   * Lean production observability: `"tasktonic/distiller": "logging"` with `"tasktonic/distiller/log_default": "QUIET"` (emits packed `SP` blocks only when a Tonic explicitly logs or changes state).
2. **Watch for Slow Sparkles:** Keep `"tasktonic/distiller/slow_sparkle_sec": 0.3` (or tighter, e.g., `0.1` for real-time loops) during staging so any blocking call surfaces immediately in bright red (`[in 0.342s!!]`).
3. **Flush Buffered Data in `ttse__on_finishing()`:** If a Tonic owns a `ttStoreCollector` with `drain=True` (such as a SQLite or file logger), call `final_batch = self.collector.read(drain=True)` inside `ttse__on_finishing()` so no trailing samples are lost at shutdown.
4. **Stop `SUSTAINED` Catalysts, Foreign Threads & Child Processes Explicitly:** `DEPLETING` Catalysts and all `ttDrop`s clean up automatically, whereas `ttShutdownMode.SUSTAINED` Catalysts, third-party OS threads, and child processes should always be stopped inside `ttse__on_finishing()`.

---

## 5. Do's, Don'ts & Pitfalls

* **DO catch expected I/O, protocol, and hardware errors locally:** Convert them into explicit states (`"reconnecting"`, `("connected", "flushing")`) paired with a `ttTimerSingleShot` retry Drop.
* **DO let unexpected programming bugs fail fast:** Never wrap an entire Sparkle in a blanket `except Exception: pass`—hiding broken state destroys the clarity of your actor model.
* **DO funnel external threads and processes through `ttsc__`/`ttse__` or `ttStore`:** Keep external listeners paper-thin so all business logic runs safely inside Sparkles on a Catalyst.
* **DO use `ttse__on_finishing()` for external cleanup:** Close sockets, join third-party threads, terminate child processes, stop `SUSTAINED` Catalysts, and flush `ttStoreCollector` tails there.
* **DON'T call `to_state()`, create `ttDrop`s, or mutate Tonic attributes from a foreign thread:** Always cross the airlock via a Sparkle call or `ttStore`.
* **DON'T put blocking `while` loops or `time.sleep()` inside a Sparkle:** If a third-party SDK requires a blocking read loop, run that loop in a small daemon thread managed by a bridge Tonic (Section 2) or on a dedicated worker Catalyst.

---

## 6. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Production Lifecycle, External Bridges & Shutdown

| Entry Point / Hook | Role |
| :--- | :--- |
| `tonic.ttsc__...(*args, **kwargs)` / `tonic.ttse__...(...)` | Safe entry from foreign OS threads and process reader threads (auto-isolated via `_safe_copy()`). |
| `ttStore("name")[path] = val` | Lock-protected (`RLock`) high-speed data bridge from any OS thread. |
| `self.to_sub_state("flushing")` / `self.to_sub_state(None)` | Enters and exits a 2D sub-state while staying inside the active primary state (`"connected"`). |
| `app.ttsc__finish()` | Triggers orderly top-down supervision teardown from a `SIGINT`/`SIGTERM` handler. |
| `catalyst.stop()` | Explicitly stops a `ttShutdownMode.SUSTAINED` Catalyst during root `ttse__on_finishing()`. |
| `collector.read(drain=True)` | Synchronously flushes trailing buffered samples during `ttse__on_finishing()`. |
| `"tasktonic/distiller": "off"` / `"logging"` | Disables tracing completely (`_NullDistiller`) or enables live `"QUIET"` / `"FULL"` observability. |
| `_trigger_emergency_shutdown` | Internal fail-fast handler printing traceback + `ttLedger` dump (`os._exit(1)` in production; re-raises in `"testing"`). |

---

## 7. Next Steps & Under the Hood

* **Complete Reference:** [API Reference](../api_reference.md)
* **Architecture & Class Map:** [Framework Architecture & Class Map](../under_the_hood/framework_architecture_class_map.md)
* **Lifecycle & Teardown Mechanics:** [Lifecycle & Initialization Internals](../under_the_hood/lifecycle_initialization.md)
* **Catalyst & Thread Boundaries:** [Catalyst Engine & Context Routing](../under_the_hood/catalyst_engine_context_routing.md)

---

## `File: docs/core_concepts/sparkling_programming.md`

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

---

## `File: docs/core_concepts/timers_without_waiting.md`

# Timers Without Waiting

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Timers](../assets/tasktonic-timers.png)

</div>
<div class="tt-split-text" markdown="1">

In TaskTonic, calling `time.sleep()` inside a Sparkle is strictly off-limits. Putting a thread to sleep freezes its **Catalyst**, stalling every Tonic sharing that loop—and the fizz goes flat immediately.

Instead, TaskTonic weaves time directly into the event loop through **Drops** (`ttDrop`) and **Timers** (`ttTimer*`). Drop a timer into your Tonic, let your Sparkle finish, and the Catalyst rests at **0% CPU** until the exact millisecond the timer expires and generates an event on its owning Tonic.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **Drop (`ttDrop`):** A lightweight, non-Tonic *Asynchronous Event Source* bound to a parent Tonic's lifecycle and evaluated inside the Catalyst's sorted timer wheel (`bisect` priority list).
* **Relative Timers (`TaskTonic`):** *Monotonic / Virtual-Clock Timers* (`ttTimerSingleShot`, `ttTimerRepeat`, `ttTimerPausing`) that seamlessly obey virtual time freezing and fast-forwarding during tests.
* **Scheduled Timers (`TaskTonic.ttCraft`):** *DST-Safe Wall-Clock Calendar Evaluators* (`ttTimerEveryYear`, `ttTimerEveryMonth`, `ttTimerEveryWeek`, `ttTimerEveryDay`, `ttTimerEveryHour`, `ttTimerEveryMinute`) with virtual-epoch testing support.
* **`ttTimerParcel`:** A frozen, `__slots__`-backed event payload carrying `name`, `payload`, and `trigger_at`.

</details>


## 1. Core Principles: How `ttDrop` and Timers Work

Unlike full `ttTonic` actors, a Timer subclasses **`ttDrop`**. Drops are ultra-lightweight helpers built specifically to generate Sparkle events on their owning Tonic without Ledger ID overhead or state machines.

Five rules govern every TaskTonic timer:

1. **Created Inside an Active Sparkle (NEVER in `__init__`):** A `ttDrop` automatically discovers the Tonic creating it (`self.my_tonic`) and attaches itself to that Tonic's Catalyst. Creating a timer outside a Tonic raises a `RuntimeError`, and creating one inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`. Always instantiate timers in `ttse__on_start()` or subsequent Sparkles.
2. **Automatic Lifecycle Cleanup:** Every timer registers itself in its owning Tonic's `_my_drops` set. When the Tonic finishes (`finish()`), all attached timers detach from the Catalyst automatically—no orphan events left behind.
3. **Starts Immediately Upon Creation:** Instantiating a timer calculates `trigger_at`, inserts it into the Catalyst's sorted drop list, and wakes the loop to recalculate its sleep timeout. *(The sole exception is `ttTimerPausing(..., start_paused=True)`.)*
4. **Standardized `ttTimerParcel` Delivery:** Every timer event delivers a `ttTimerParcel` (even for falsy payloads like `payload=0` or `payload=""`). FastCall arity detection lets event handlers accept `(self)`, `(self, parcel)`, or `(self, parcel=None)` with zero boilerplate.
5. **Fluent Method Chaining:** Control methods—`.start()`, `.stop()`, `.restart()`, `.pause()`, `.resume()`, and `.change_timer()`—all return `self`, enabling crisp one-liners like `self.tmr = ttTimerRepeat(seconds=1.5).stop()`.

---

## 2. Event Routing (`on_trigger` & Auto-Discovery) & `ttTimerParcel`

When a timer expires, it generates an event on its owning Tonic carrying a **`ttTimerParcel`**:

* **`parcel.name`:** The timer's name (`str`).
* **`parcel.payload`** *(aliases: `parcel.val`, `parcel.parcel`)*: Optional custom payload passed at creation (`None` if omitted).
* **`parcel.trigger_at`:** Exact Catalyst timestamp at which the timer was scheduled to expire.
* **Dict convenience helpers:** When `parcel.payload` is a `dict`, access keys directly via `parcel["zone"]`, `parcel.get("zone")`, and `"zone" in parcel`.

You can route the timer event explicitly via `on_trigger`, or let TaskTonic resolve the target Event Sparkle automatically via introspection (**most specific first**):

1. **Explicit Target Sparkle (`on_trigger`):** Pass any bound Sparkle method directly (highest priority).
2. **Named Timer Auto-Routing (`name="lights_off"`):** Searches the owning Tonic in order for:
   1. `ttse__on_tmr_lights_off` *(preferred—avoids collisions with non-timer events)*
   2. `ttse__on_lights_off`
3. **Generic Fallback:** If neither named handler exists (or no `name` was supplied), routes to `ttse__on_timer`. If no valid handler exists on the Tonic at all, TaskTonic fails fast with an `AttributeError` at timer creation.

*(Note: Auto-routed and explicit handlers both respect your Tonic's active state—for example, `ttse_active__on_tmr_lights_off` runs only while in `"active"`.)*

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class SmartRoom(ttTonic):
    def ttse__on_start(self):
        # 1. Explicit target Sparkle via on_trigger
        ttTimerSingleShot(seconds=2.0, on_trigger=self.ttsc__specific_action)

        # 2. Named Timer -> generates ttse__on_tmr_lights_off (fallback: ttse__on_lights_off)
        ttTimerSingleShot(
            seconds=10.0,
            name="lights_off",
            payload={"zone": "kitchen"},
        )

        # 3. Unnamed Timer -> generates generic ttse__on_timer
        ttTimerSingleShot(seconds=5.0)

    def ttsc__specific_action(self):
        # FastCall mode 0: parcel is safely discarded when not needed
        self.log("Explicit 2-second timer fired!")

    def ttse__on_tmr_lights_off(self, parcel: ttTimerParcel):
        zone = parcel["zone"]
        self.log(f"Turning off lights in {zone}!")

    def ttse__on_timer(self, parcel: ttTimerParcel):
        self.log(f"Generic fallback event for: {parcel.name}")
```

---

## 3. Relative Timers (`ttTimerSingleShot`, `ttTimerRepeat`, `ttTimerPausing`)

All relative timers accept `seconds`, `minutes`, `hours`, and `days` (as `int` or `float`), plus optional `name`, `on_trigger`, and `payload` parameters:

```python
ttTimerRepeat(seconds=30, minutes=5, name="heartbeat")
```

### 3.1 `ttTimerSingleShot` & The Watchdog Pattern
`ttTimerSingleShot` fires its event once and then calls `self.remove()` to detach itself cleanly from both the Catalyst and the Tonic.

By keeping a reference to a running single-shot timer and calling `.restart()` whenever activity arrives, you get an effortless **Watchdog Timer** for monitoring network streams or hardware heartbeats:

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class ConnectionMonitor(ttTonic):
    def ttse__on_start(self):
        # Start a 10-second watchdog
        self.watchdog = ttTimerSingleShot(
            seconds=10.0,
            name="connection_timeout",
        )
        self.to_state("collecting")

    def ttse_collecting__on_packet_received(self, packet):
        self.log("Packet received, resetting watchdog.")
        # Resets trigger_at to now() + 10.0s; never expires while packets arrive
        self.watchdog.restart()

    def ttse__on_tmr_connection_timeout(self, parcel: ttTimerParcel):
        self.log(
            "ALARM: No packet received for 10 seconds!",
            markers=["TIMEOUT"],
        )
        self.to_state("error")
```

### 3.2 `ttTimerRepeat` (Periodic Loops)
Generates an event continuously at a fixed interval (`self.trigger_at += self.period`) without cumulative drift—ideal for sensor polling, telemetry heartbeats, or periodic UI refreshes:

```python
from TaskTonic import ttTimerRepeat, ttTonic


class TelemetrySender(ttTonic):
    def ttse__on_start(self):
        self.poll_tmr = ttTimerRepeat(seconds=1.5, name="sensor_poll")

    def ttse__on_tmr_sensor_poll(self):
        self.log("Reading sensor...")

    def ttsc__slow_down_polling(self):
        # Adjust period to 10 seconds and restart the countdown immediately
        self.poll_tmr.change_timer(seconds=10.0).restart()
```

### 3.3 `ttTimerPausing` (Stateful Countdown)
`ttTimerPausing` lets you freeze an active countdown via `.pause()` and resume the exact remaining duration later via `.resume()`. Pass `start_paused=True` to construct it already paused.

When a `ttTimerPausing` expires and generates its event, it enters the paused state automatically; call `.resume()` inside your event handler whenever you want the next countdown cycle to begin.

---

## 4. Scheduled Timers: Absolute Calendar Time (`TaskTonic.ttCraft`)

While relative timers measure elapsed durations, **Scheduled Timers** (imported from `TaskTonic.ttCraft`) align with real-world calendar dates, leap years, and Daylight Saving Time (DST) transitions without wall-clock drift.

They accept integers, case-insensitive names (`"august"`, `"monday"`), `time_str` strings (`"23:59:59"`), negative indices (`day=-1` for the last day of the month, `in_week=-1` for the last weekday occurrence in a month), and ISO week numbers (`week=1`). Just like relative timers, they generate `ttTimerParcel` events on their owner and support `.start()`, `.stop()`, `.restart()`, and `.remove()`.

### 4.1 Overview of Scheduled Timer Classes

```python
from TaskTonic.ttCraft import (
    ttTimerEveryDay,
    ttTimerEveryHour,
    ttTimerEveryMinute,
    ttTimerEveryMonth,
    ttTimerEveryWeek,
    ttTimerEveryYear,
)

# --- 1. ttTimerEveryYear ---
ttTimerEveryYear(month=2, day=3, hour=8, minute=30)
ttTimerEveryYear(month="august", day=2, hour=10)
ttTimerEveryYear(month="december", day=-1, time_str="23:59:59")
ttTimerEveryYear(month="february", day="monday", in_week=-1, time_str="09:56:45")
ttTimerEveryYear(week=1, day="tuesday", hour=8)  # ISO week 1 Tuesday

# --- 2. ttTimerEveryMonth ---
ttTimerEveryMonth(day="wednesday", in_week=1, hour=10)
ttTimerEveryMonth(day="wednesday", in_week=-1, hour=10)
ttTimerEveryMonth(day=27, time_str="13:00:00")
ttTimerEveryMonth(day=-1, time_str="13:00:00")   # Last day of month (28/29/30/31)

# --- 3. ttTimerEveryWeek ---
ttTimerEveryWeek(day=0, time_str="23:59:59")     # 0 = Monday
ttTimerEveryWeek(day="sunday", hour=2, name="weekly_backup")

# --- 4. ttTimerEveryDay ---
ttTimerEveryDay(hour=5, minute=30, second=0)
ttTimerEveryDay(time_str="12:15:00")

# --- 5. ttTimerEveryHour & ttTimerEveryMinute ---
ttTimerEveryHour(time_str="15:00")               # 00:15, 01:15, 02:15, ...
ttTimerEveryHour(minute=15)
ttTimerEveryMinute(second=0)
ttTimerEveryMinute(second=2.5)                   # Float seconds supported
```

### 4.2 Testing Scheduled Timers in Virtual Time (`ttTime.set_virtual_epoch`)
In `ttDistillerScenario` virtual-time tests (`real_time=False`), the Catalyst clock starts at `0.0`. Call `ttTime.set_virtual_epoch(anchor_dt.timestamp())` right after brewing your Formula to anchor calendar calculations to any date—such as a leap day or a 23-hour/25-hour DST boundary—and use `fast_forward_sec` to simulate months or a full calendar year in milliseconds:

```python
from datetime import datetime
from TaskTonic import ttTime

anchor_dt = datetime(2026, 3, 28, 8, 59, 0)
app = MyScheduledFormula.brew(distiller="testing", real_time=False)
ttTime.set_virtual_epoch(anchor_dt.timestamp())
```

---

## 5. Do's, Don'ts & Pitfalls

* **DON'T create timers inside `__init__`:** Always instantiate timers inside `ttse__on_start()` (or another Sparkle) to satisfy the Pure Python `__init__` contract.
* **DON'T call `.start()` on an already running timer:** Calling `.start()` when `trigger_at != -1` raises `RuntimeError: Cannot start an already running timer`. To reset a running timer, always call `.restart()`.
* **DO remember that stopping a scheduled timer skips missed slots:** Calling `.stop()` followed by `.restart()` schedules the *next future occurrence* relative to `now()`—it never fires a catch-up burst for missed slots.
* **DO watch out when reusing an expired `ttTimerSingleShot`:** Once a `ttTimerSingleShot` fires, `reload()` calls `self.remove()`. Calling `.restart()` on a *running* single-shot works seamlessly (Watchdog pattern), and calling `.restart()` after expiration re-registers it on `_my_drops` and the Catalyst—or use `ttTimerPausing` when you want a reusable single-trigger countdown.
* **DO chain `.change_timer()` with `.restart()` when changing periods live:** `self.tmr.change_timer(seconds=5)` updates `self.period` for the *next* reload. Chain `self.tmr.change_timer(seconds=5).restart()` to apply the new interval immediately.

---

## 6. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Relative & Scheduled Timers

| Class | Import Path | Behavior |
| :--- | :--- | :--- |
| **`ttTimerSingleShot`** | `TaskTonic` | Generates one timer event after `seconds`/`minutes`/`hours`/`days`, then removes itself. |
| **`ttTimerRepeat`** | `TaskTonic` | Generates timer events repeatedly with drift-free interval (`trigger_at += period`). |
| **`ttTimerPausing`** | `TaskTonic` | Supports `.pause()` / `.resume()` and `start_paused=True`; auto-pauses on trigger. |
| **`ttTimerEveryYear` / `Month` / `Week` / `Day` / `Hour` / `Minute`** | `TaskTonic.ttCraft` | DST-safe absolute calendar timers supporting `time_str`, negative indices, and ISO weeks. |

### Control Methods & `ttTimerParcel`

| Member | Description |
| :--- | :--- |
| `.start()` / `.stop()` / `.restart()` / `.remove()` | Fluent lifecycle control (all return `self`). |
| `.pause()` / `.resume()` | Freeze and resume remaining time (`ttTimerPausing`). |
| `.change_timer(seconds=0, minutes=0, hours=0, days=0)` | Updates relative timer period (chain `.restart()` to apply immediately). |
| **`ttTimerParcel`** | Frozen event payload with `name`, `payload` (`val`, `parcel`), `trigger_at`, plus `parcel[key]`, `parcel.get(key)`, `key in parcel` for dict payloads. |
| `ttTime.set_virtual_epoch(timestamp)` | Anchors wall-clock date/time for scheduled timers in virtual-time tests. |

---

## 7. Next Steps & Living Blueprints

* **Continue Learning:** [4. State Machines](depending_on_your_state.md)
* **Under the Hood:** [Catalyst Engine & Context Routing](../under_the_hood/catalyst_engine_context_routing.md)
* **Living Architecture Blueprints:** [06. Unit Testing a TUT with ttPlacebo & Timers](../under_the_hood/traces/06_placebo_unit_testing.md)


---

## `File: docs/core_concepts/tonics_formulas_lifecycle.md`

# Brewing TaskTonic Applications

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Lifecycle](../assets/tasktonic-lifecycle.png)

</div>
<div class="tt-split-text" markdown="1">

Think of your running application as a glass of **Tonic**—here is what brings it to life:

* **The Liquid:** The base of the Tonic, the beginning of the lifecycle.
* **The Sparkles:** Work executes in short, atomic, non-interruptible steps called *Sparkles*.
* **The Fizz:** As Sparkles rise continuously across your Tonics, the whole application stays crisp, responsive, and cohesive—even while orchestrating dozens of concurrent workflows.
* **The Experience:** From first pour to clean finish—every Tonic begins calm (**`LIQUID`**), fizzes to life over the Catalyst burner (**`SPARKLING`**), drains safely at the sink behind the Zombie Shield (**`FINISHING`**), and rests cleanly recycled in the crate (**`FINISHED`**). This works fine, but tastes even better!

</div>
</div>

<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **`ttFormula`:** *Application Bootstrapper & Root Supervisor* that initializes `ttTime`, `ttLedger`, `MainCatalyst`, and `GlobalDistiller` before instantiating starting Tonics.
* **Tonic (`ttTonic`):** An *Actor / Active Object* configured declaratively via `_tt_flavor`, with built-in hierarchical state machines and automatic supervision.
* **Sparkle (`ttsc__`, `ttse__`, `tts__`):** An *Atomic Run-to-Completion Message* queued via method-name introspection.
* **Pure Python `__init__`:** *Strict Construction / Activation Split* ensuring a Tonic finishes constructing cleanly before entering the live event loop.
* **Base & Infusion (`crucial=True`):** *Automatic Supervision Tree* with downward cleanup by default, upward fate-sharing for crucial children, and `ttInfusionParcel` notifications for non-crucial children.
* **Parcel (`ttParcel`):** Lightweight, `__slots__`-based *Standardized Event Payloads* (`ttStartParcel`, `ttStateParcel`, `ttTimerParcel`, `ttStoreParcel`, `ttServiceParcel`, `ttInfusionParcel`).
* **Catalyst (`ttCatalyst`) & Drop (`ttDrop`):** *MPSC Event-Loop Scheduler* and *Consumer-Owned Asynchronous Hooks* (timers and Store watchers/collectors).

</details>

## 1. The Five Pillars of TaskTonic

TaskTonic brings the calm, predictable structure of cooperative state machines to modern Python. Every class and convention in the framework rests on five pillars:

1. **A scheduler that executes tiny, atomic actions** (Sparkles) sequentially without interruption.
2. **A natural, explicit hierarchy** of components (Bases and Infusions) that cleans up after itself.
3. **Managed Services and an intelligent, reactive Data Store** to bridge that hierarchy cleanly without reference spaghetti.
4. **Effortless concurrency separation:** Background threads are available declaratively whenever processes run at different speeds, while staying cleanly isolated from your business logic.
5. **Testability, testability, testability, and testability.**

---

## 2. Core Building Blocks & Architecture Overview

### 2.1 The Four Building Blocks

You can read, run, and verify almost any TaskTonic codebase by understanding four foundational classes:

* **`ttFormula` — The Recipe & Ignition Switch:** Every application starts here. A `ttFormula` prepares the laboratory before any actor allocates—initializing the clock (`ttTime`), central registry (`ttLedger`), configuration store (`self.ledger.formula`), and telemetry (`ttDistiller`)—and then launches your root Tonics when you call `MyApp.brew().sparkle()`.
* **`ttTonic` — The Active Ingredient:** The base class for your application logic. Each Tonic is a self-contained actor configured declaratively via `_tt_flavor`. It owns its own lifecycle (`ttLC`), optional state machine layers, child Infusions, and queued Sparkle methods (`ttsc__`, `ttse__`, `tts__`)—never touching raw locks or threads.
* **`ttCatalyst` — The Burner & Engine:** The event-loop scheduler that makes Tonics fizz. A Catalyst owns an execution thread, a FIFO/priority Sparkle queue, and a timer/Drop wheel. It pulls Sparkles off the queue one by one so every step runs atomically to completion, sleeping at **0% CPU** when idle. Most Tonics share `MainCatalyst` effortlessly, while heavy I/O or C-bound subsystems can declare their own Catalyst in `_tt_flavor`.
* **`ttDistiller` — The Inspector & Test Engine:** Built directly into the core to deliver on that fifth pillar—*testability*. During live runs, it captures structured execution traces and color-coded terminal logs on an isolated background Catalyst (`DistillerCatalyst`) without slowing down application loops. In test mode, it drives deterministic virtual-time scenarios (`ttDistillerScenario`) for both isolated **Tonic Unit Testing (TUT)**—transparently swapping child dependencies with `ttPlacebo`—and full multi-Catalyst **integration testing**, while distilling verified runs straight into Markdown and Mermaid documentation.

### 2.2 The Full Lab at a Glance

Around those four core building blocks sit four lightweight companions that handle time, shared data, payloads, and bookkeeping:

| Component | Class | Role in the Alchemist's Lab |
| :--- | :--- | :--- |
| **Formula** | `ttFormula` | **The Recipe & Ignition Switch.** Entry point of your application or test suite (`MyApp.brew().sparkle()`). Configures real or virtual time, prepares `ttLedger`, and boots the Catalysts. |
| **Tonic** | `ttTonic` | **The Active Ingredient.** The base class for your application logic. Manages its own lifecycle (`ttLC`), state machine layers, child hierarchy, and Sparkles. |
| **Catalyst** | `ttCatalyst` | **The Burner & Engine.** Owns an execution thread, a FIFO/priority Sparkle queue, and a Drop scheduler. Pulls Sparkles one by one and runs them atomically. |
| **Distiller** | `ttDistiller` | **The Inspector.** Captures execution traces, prints color-coded live logs, orchestrates deterministic virtual-time scenarios, and exports Markdown/Mermaid documentation. |
| **Drop & Timer** | `ttDrop` / `ttTimer*` | **The Timekeepers.** Lightweight non-blocking helpers attached to a Tonic and evaluated by its Catalyst. |
| **Store & Drops** | `ttStore` / `ttStoreWatch` / `ttStoreCollector` / `ttStoreProcessor` | **The Structured Memory.** `ttStore` is a pure hierarchical data tree (`ttStore()` for `self.ledger.formula`, or shared named singletons `ttStore("sensordata")`). Consumer Tonics attach `ttStoreWatch` or ringbuffer `ttStoreCollector` Drops, and `ttStoreProcessor` computes derived values. |
| **Parcel** | `ttParcel` | **The Messenger Envelope.** Frozen, `__slots__`-backed event payloads that safely isolate mutable data across Catalyst boundaries. |
| **Ledger** | `ttLedger` | **The Bookkeeper.** Central registry tracking active Tonics, Catalysts, Singletons, Services, and parent-child supervision trees. |
---

## 3. Bootstrapping an Application (`ttFormula`)

A `ttFormula` subclasses `ttTonic` and defines two hooks:

* **`creating_formula(self) -> dict`:** Returns configuration keys (distiller mode, real vs. virtual time, log output, and custom app parameters stored in `self.ledger.formula`).
* **`creating_starting_tonics(self)`:** Instantiates the root Tonics of your application once `MainCatalyst` starts.

Launch an application with **`MyFormula.brew().sparkle()`** (calling `MyFormula().sparkle()` also bootstraps automatically if `brew()` was not called first):

```python
from TaskTonic import ttFormula, ttTonic


class Greeter(ttTonic):
    def __init__(self, target: str):
        super().__init__(name="Greeter")
        self.target = target

    def ttse__on_start(self):
        self.log(f"Hello {self.target}!")
        self.finish()


class MyAppFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "MY APP",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "FULL",
            "app/greeting_target": "TaskTonic",
        }

    def creating_starting_tonics(self):
        target = self.ledger.formula.get("app/greeting_target", default="World")
        Greeter(target=target)


if __name__ == "__main__":
    MyAppFormula.brew().sparkle()
```

---

## 4. Anatomy of a Tonic (`ttTonic`)

### 4.1 Declarative Configuration (`_tt_flavor`)
Configure class-level actor metadata using the `_tt_flavor` dictionary. Subclasses inherit and override keys cleanly along the MRO, and invalid keys or types fail fast with a `TaskTonicSyntaxError` at import time:

```python
from TaskTonic import ttShutdownMode, ttTonic


class WeatherFetcher(ttTonic):
    _tt_flavor = {
        "name": "PrimaryWeatherFetcher",
        "scope": "SERVICE",                 # Optional: "SINGLETON" | "SERVICE"
        "log_mode": "QUIET",                # "OFF" | "QUIET" | "FULL" | "STEALTH"
        "force_stealth": False,             # True makes stealth contagious to children
        "catalyst": {                       # String name or full config dict
            "name": "NetworkCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }
```

If you omit `_tt_flavor`, the Tonic uses its class name, inherits its parent's `Catalyst` and `log_mode`, and links itself as a child **Infusion** of the Tonic that created it.

### 4.2 Sparkle Naming Conventions
You never register callbacks manually. Any method starting with a recognized prefix followed by a double underscore (`__`) automatically becomes a queued **Sparkle**:

* **`ttsc__` (Command Sparkle):** *Public Command.* Call from outside or inside the Tonic to request an action (`my_tonic.ttsc__start_process(speed=10)`).
* **`ttse__` (Event Sparkle):** *Event Handler.* Reacts to lifecycle hooks, timers, Store updates, or child notifications (`def ttse__on_timer(self, parcel):`).
* **`tts__` or `_tts__` (Internal Sparkle):** *Private Step.* Breaks internal work into smaller cooperative bubbles (`self._tts__process_next_batch()`).
* **`_ttss__` (System Sparkle):** Reserved for internal framework lifecycle steps.

> **The Golden Rule of Sparkles:** Calling `self.ttsc__calculate()` does **not** run the method on the current call stack. It places a bubble at the back of the Catalyst queue and returns `None` immediately. Keep each Sparkle short and non-blocking so the fizz never goes flat.

### 4.3 Built-In State Machines in Brief
Every `ttTonic` includes an optional 1D, 2D (`primary.secondary`), and multi-layer state machine. Transition with `self.to_state("active")` and inspect state with `self.get_state()`.

Placing the state name between the prefix and `__` restricts a Sparkle to that state:

* **State-Specific:** `def ttsc_idle__open(self):` runs *only* while in `"idle"`.
* **Generic Fallback:** `def ttsc__open(self):` runs in any state without a more specific handler.
* **Safe Pop:** If `ttsc__open()` arrives while in `"locked"` and no matching handler exists, the bubble pops harmlessly without raising an error.

*(See [4. State Machines](depending_on_your_state.md) for full 2D cascades, parallel layers, and `ttStateParcel`.)*

---

## 5. Pure Python `__init__`, Lifecycle (`ttLC`) & Zombie Shield

### 5.1 The Pure Python `__init__` Contract
TaskTonic strictly separates **Python object construction** (`__init__`) from **framework activation** (`ttse__on_start`). Because a Tonic is not registered in `ttLedger` or attached to its Catalyst until `__init__` completes cleanly, keeping `__init__` pure guarantees clean rollback on constructor errors and eliminates race conditions with background threads.

| Allowed in `__init__` | Forbidden in `__init__` (Put in `ttse__on_start`) |
| :--- | :--- |
| Calling `super().__init__(name=..., catalyst=..., crucial=..., payload=...)` | Instantiating child `ttTonic`s, Singletons, or Services |
| Assigning plain Python attributes (`self.port = port`, `self.count = 0`) | Creating `ttTimer*`, `ttStoreWatch`, or `ttStoreCollector` Drops |
| Binding `ttStore("name")` and `.at("path")` cursors | Calling `to_state()`, `to_sub_state()`, `self.log()`, or any Sparkle |

Violating this rule raises **`RuntimeError: Pure Python __init__ Violation`** immediately. To pass startup data into `ttse__on_start`, store attributes on `self` or accept a lazy **`ttStartParcel`**:

```python
from TaskTonic import ttStartParcel, ttTonic


class DeviceDriver(ttTonic):
    def __init__(self, port: str):
        super().__init__(name=f"Driver_{port}", payload={"retries": 3})
        self.port = port

    def ttse__on_start(self, parcel: ttStartParcel):
        self.log(
            f"Starting driver on {self.port} "
            f"(retries={parcel.payload['retries']})"
        )
```

### 5.2 The Four Lifecycle Phases (`ttLC`)
Every Tonic moves strictly forward through four phases:

1. **`ttLC.LIQUID` (0):** Allocated in `__new__`, running Pure Python `__init__`, and queued for activation.
2. **`ttLC.SPARKLING` (1):** Active on its Catalyst thread; `ttse__on_start()` executes and all Sparkles are accepted.
3. **`ttLC.FINISHING` (2):** Triggered by `self.finish()` (or `other.ttsc__finish()`). Any `SINGLETON`/`SERVICE` lookup entry is evicted immediately, active states run `ttse_<state>__on_exit`, the **Tightened Zombie Shield** activates (dropping late commands and cross-Catalyst `ttse__` callbacks), and `ttse__on_finishing()` runs.
4. **`ttLC.FINISHED` (3):** All attached `ttDrop`s (timers and Store watchers) are detached, the Tonic unregisters from its Catalyst and `ttLedger`, supervision cascades run, and `ttse__on_finished()` executes as the final hook.

---

## 6. Supervision Trees: Base, Infusions & `crucial=True`

Big Tonics need Infusions. Whenever Tonic A instantiates Tonic B inside `ttse__on_start()` (or any Sparkle), TaskTonic automatically registers Tonic A as the **Base** (parent) and Tonic B as an **Infusion** (child) in `ttLedger`—no `parent=self` argument needed:

* **Downward Cascade (Default):** Calling `self.finish()` on a parent automatically calls `ttsc__finish()` on all of its child Infusions and cleans up all attached Drops.
* **Non-Crucial Child (`crucial=False`, default):** When a non-crucial child finishes, the parent stays alive and—if it defines `ttse__on_infusion_finished(self, parcel: ttInfusionParcel)`—receives a `ttInfusionParcel` with `parcel.infusion`, `parcel.name`, and `parcel.id`.
* **Crucial Child (`crucial=True`):** Pass `crucial=True` atomically at instantiation (`SubTask(crucial=True)`) or call `self.mark_crucial(child)`. If a crucial child finishes, teardown cascades **upward** to the parent and **downward** to all remaining siblings.

```python
from TaskTonic import ttInfusionParcel, ttTonic


class SubTask(ttTonic):
    def __init__(self, name: str, crucial: bool = False):
        super().__init__(name=name, crucial=crucial)

    def ttse__on_start(self):
        self.log(f"{self.name} started")


class Supervisor(ttTonic):
    def __init__(self):
        super().__init__(name="Supervisor")

    def ttse__on_start(self):
        self.temp = SubTask(name="TempJob", crucial=False)
        self.core = SubTask(name="CoreLink", crucial=True)

    def ttse__on_infusion_finished(self, parcel: ttInfusionParcel):
        self.log(f"Optional child finished: {parcel.name} (id={parcel.id})")
```

---

## 7. A Quick Taste of Timers, Services & Testing

Each of these pillars has its own deep-dive guide next, but seeing them side by side shows how cleanly they fit into a Tonic:

* **Timers without Waiting (`3. Timers & Drops`):** Never call `time.sleep()`. Drop a `ttTimerSingleShot(seconds=2.5, name="water_hot")` in `ttse__on_start()` and handle `ttse__on_tmr_water_hot(self, parcel: ttTimerParcel)`.
* **Shared Services (`5. Singletons & Services`):** Set `"scope": "SERVICE"` in `_tt_flavor`. Clients bind automatically, trigger `ttse__on_service_base_added(self, parcel: ttServiceParcel)`, and the Service shuts itself down when its last client finishes.
* **Deterministic Virtual-Time Tests (`8. Logging, Tracing & Testing`):** Brew with `distiller="testing", real_time=False`, jump across seconds or months with `fast_forward_sec`, and export living Markdown/Mermaid reports via `trace.create_doc(...)`.

---

## 8. Putting It Together: The Traffic Light

This complete, runnable script combines `ttFormula`, `ttTonic`, Pure Python `__init__`, state-specific Sparkles, and `ttTimerSingleShot`:

```python
from TaskTonic import ttFormula, ttTimerParcel, ttTimerSingleShot, ttTonic


class TrafficLight(ttTonic):
    def __init__(self, cycles: int = 2):
        super().__init__(name="Intersection_1")
        self.remaining_cycles = cycles

    def ttse__on_start(self):
        self.to_state("red")

    # --- State: RED ---
    def ttse_red__on_enter(self):
        self.log("STOP (Red)", markers=["RED"])
        ttTimerSingleShot(seconds=3.0, on_trigger=self.ttsc__next)

    def ttsc_red__next(self, parcel: ttTimerParcel):
        self.to_state("green")

    # --- State: GREEN ---
    def ttse_green__on_enter(self):
        self.log("GO (Green)", markers=["GREEN"])
        ttTimerSingleShot(seconds=3.0, on_trigger=self.ttsc__next)

    def ttsc_green__next(self, parcel: ttTimerParcel):
        self.to_state("yellow")

    # --- State: YELLOW ---
    def ttse_yellow__on_enter(self):
        self.log("CAUTION (Yellow)", markers=["YELLOW"])
        ttTimerSingleShot(seconds=1.0, on_trigger=self.ttsc__next)

    def ttsc_yellow__next(self, parcel: ttTimerParcel):
        self.remaining_cycles -= 1
        if self.remaining_cycles > 0:
            self.to_state("red")
        else:
            self.log("Simulation complete, shutting down.")
            self.finish()


class TrafficSimFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "TrafficSim",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/log_default": "FULL",
        }

    def creating_starting_tonics(self):
        TrafficLight(cycles=1)


if __name__ == "__main__":
    TrafficSimFormula.brew().sparkle()
```

---

## 9. Origin Story: Why TaskTonic Was Born

<div class="tt-float-right" markdown="1">

![TaskTonic Lab](../assets/tasktonic-introduction.png)

</div>

TaskTonic grew out of embedded systems engineering, back in the era of 8-bit microcontrollers with just a few kilobytes of memory. Running multiple tasks on bare metal meant building one crisp main `while` loop that stepped through cooperative processes, where a `switch` statement determined which state to run next. Time-critical I/O was handled by hardware Interrupt Service Routines (ISRs)—those were effectively the threads. That discipline wires your mind to see complex systems as collections of tiny, predictable, state-driven actions.

Moving to modern Python, developers are usually pushed toward two uncomfortable extremes: `asyncio`—where `async/await` colors your entire call stack while still leaving you to build state machines, supervision trees, and shutdown choreography from scratch—or raw OS threads, which quickly invite lock-ordering bugs, race conditions, and flaky timing tests. Those two extremes are what sparked the five pillars at the top of this guide.

And the name? Every sensible project name was already taken. After a long brainstorming session—and a few strange detours checking domain names—**TaskTonic** surfaced. It was available, and it carried a crisp, lively energy. Once the name clicked, the entire alchemist's vocabulary followed: *Tonics, Sparkles, Catalysts, Formulas, Infusions, Drops, Parcels,* and the *Distiller*.

There is a practical benefit to that vocabulary, too: many constructs in TaskTonic look like ordinary Python methods on the surface, yet behave in a safely queued, state-aware way underneath. Giving them distinct names keeps your mental model sharp. Give it five minutes—once it clicks, everything falls into place and the fizz takes over.

---

## 10. Do's, Don'ts & Pitfalls

* **DO keep `__init__` Pure Python:** Put child creation, timers, Store watchers, `to_state()`, and `self.log()` inside `ttse__on_start()`.
* **DO break large Tonics into Infusions:** Small, focused Tonics are easier to read, test with `ttPlacebo`, and supervise cleanly.
* **DO pass `crucial=True` at instantiation for vital children:** Registering the crucial link inside `super().__init__(crucial=True)` eliminates any race window if a child on a background Catalyst finishes immediately.
* **DON'T call `time.sleep()` or expect return values from Sparkles:** Sparkles return `None` immediately and run atomically when popped from the Catalyst queue.

---

## 11. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### `ttFormula` & `ttTonic` Lifecycle

| Member | Purpose |
| :--- | :--- |
| `MyFormula.brew(**overrides)` | Bootstraps `ttTime`, `ttLedger`, `MainCatalyst`, and `GlobalDistiller`, then creates the Formula instance. |
| `app.sparkle()` | Starts `MainCatalyst` on the main thread and runs until depletion or shutdown. |
| `creating_formula(self) -> dict` | Hook returning static configuration keys stored in `self.ledger.formula`. |
| `creating_starting_tonics(self)` | Hook instantiating initial root Tonics once `MainCatalyst` starts. |
| `ttTonic.__init__(name=None, catalyst=None, crucial=False, payload=None)` | Pure Python constructor accepting optional instance name, Catalyst override, crucial flag, and `ttStartParcel` payload. |
| `self.finish()` / `tonic.ttsc__finish()` | Initiates graceful teardown (`FINISHING` → `FINISHED`) behind the Zombie Shield. |
| `self.mark_crucial(child_tonic)` | Marks an existing child Infusion as crucial (upward cascade on finish). |
| `self.log(msg, markers=None, probes=None)` | Emits structured trace logs (zero-cost no-op in `OFF` / `STEALTH` mode). |
| `self.life_cycle` (`ttLC`) | Current lifecycle phase: `ttLC.LIQUID` (`0`), `SPARKLING` (`1`), `FINISHING` (`2`), `FINISHED` (`3`). |

### `_tt_flavor` Keys & Lifecycle Parcels

| Item | Fields / Allowed Values |
| :--- | :--- |
| **`_tt_flavor`** | `"name": str`, `"scope": "SINGLETON" \| "SERVICE"`, `"log_mode": "OFF" \| "QUIET" \| "FULL" \| "STEALTH"`, `"force_stealth": bool`, `"catalyst": str \| dict` |
| **`ttStartParcel`** | Delivered lazily to `ttse__on_start(self, parcel)`: `args`, `kwargs`, `payload` (`val`), `get(k, default)` |
| **`ttInfusionParcel`** | Delivered to `ttse__on_infusion_finished(self, parcel)`: `infusion` (`tonic`), `name`, `id`, `life_cycle` |

---

## 12. Next Steps & Living Blueprints

* **Continue Learning:** [2. Sparkling Programming](sparkling_programming.md) | [AI-Assisted Coding](../ai_integration.md)
* **Under the Hood:** [Lifecycle & Initialization Internals](../under_the_hood/lifecycle_initialization.md)
* **Living Architecture Blueprints:**
  * [01. Single Tonic Lifecycle & Zombie Shield](../under_the_hood/traces/01_tonic_lifecycle.md)
  * [02. Supervision Tree (Crucial vs. Non-Crucial)](../under_the_hood/traces/02_supervision_tree.md)

---

## `File: docs/core_concepts/understanding_ttcatalyst.md`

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

---

## `File: docs/crafted_tonics/networking_and_sockets.md`

# TaskTonic Networking (`ttNetworking`)

The `ttNetworking` module provides a robust, non-blocking, asynchronous network stack fully integrated into the TaskTonic framework. It allows you to build highly concurrent network applications—like chat servers, IoT brokers, or webhook listeners—without writing a single line of traditional threading or `asyncio` boilerplate.

---

## 1. The Sockets API

For the standard developer, the networking module exposes simple, state-aware handlers for TCP, UDP, and HTTP protocols. These handlers are native `ttTonic` objects and communicate exclusively via Sparkles.

### TCP Communication (`TcpSocketHandler`)
The TCP handler can act as both a client and a server. It automatically manages connection states, buffering, and background reconnection.

**API Reference:**

| Initialization / Sparkle | Description | Type |
| :--- | :--- | :--- |
| `TcpStrSocketHandler(as_server, host, port)` | Instantiates a handler for simple string communication. Can bind as server or connect as client. | Initialization |
| `TcpDictSocketHandler(...)` | Instantiates a handler that safely packs and unpacks Python dictionaries. | Initialization |
| `ttsc__send_data(data)` | Asynchronously transmits the provided data payload. | Command |
| `ttse__on_socket_data(data)` | Event triggered when incoming data has been received (and decoded/unpacked). | Event |
| `ttse__on_socket_connected(addr)` | Event triggered when the connection to the host is successfully established. | Event |

**Example 1: A Simple TCP Echo Server**
```python
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore.ttNetworking import TcpStrSocketHandler

class EchoServer(ttTonic):
    def ttse__on_start(self):
        self.log("Starting Echo Server on port 5555...")
        self.net = TcpStrSocketHandler(as_server=True, host='0.0.0.0', port=5555)
        self.to_state('listening')

    def ttse__on_socket_connected(self, addr):
        self.log(f"Client connected from {addr}")

    def ttse__on_socket_data(self, data):
        self.log(f"Received: {data}")
        # Echo the data back to the client
        self.net.ttsc__send_data(f"ECHO: {data}")
```

**Example 2: TCP Server with Multi-Client Sessions**
For applications handling multiple concurrent clients, you should separate the listener logic from the session logic. A manager creates a `TcpServer` that queues incoming connections, while dedicated session Tonics pick them up using the `use_server` argument.

```python
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore.ttNetworking import TcpServer, TcpStrSocketHandler

class ServerSession(ttTonic):
    """Handles an individual client connection."""
    def ttse__on_start(self):
        self.log("Session started. Binding to server queue...")
        # Attach to the existing server. The server will pair this handler
        # with the next incoming connection in its queue automatically.
        self.net = TcpStrSocketHandler(use_server='MyDemoServer')

    def ttse__on_socket_data(self, data):
        # Respond to the specific client
        self.net.ttsc__send_data(f"Pong: {data}")

    def ttse__on_socket_finished(self):
        self.log("Client disconnected. Cleaning up session.")
        self.finish()

class ServerManager(ttTonic):
    """Manages the main server socket and spawns sessions for incoming clients."""
    def ttse__on_start(self):
        self.log("Starting Server Manager...")
        
        # Start the TCP server and bind new connections to our local sparkle
        self.server = TcpServer(
            port=8888,
            max_clients=20,
            name='MyDemoServer',
            on_new_sparkle=self.ttsc__handle_new_connection
        )

    def ttsc__handle_new_connection(self, addr):
        self.log(f"Manager received new connection from {addr}. Spawning session.")
        # Spawning a new session automatically claims the queued connection
        ServerSession()
```

### UDP Communication (`UdpSocketHandler`)
UDP is connectionless and stateless. It is ideal for high-speed, loss-tolerant streams or simple "Ping-Pong" broadcasts.

**API Reference:**

| Initialization / Sparkle | Description | Type |
| :--- | :--- | :--- |
| `UdpSocketHandler(as_server, host, port)` | Listens on a specific port (if `as_server=True`) or claims an ephemeral OS port (if `as_server=False`). | Initialization |
| `UdpDictSocketHandler(...)` | Automatically handles `pickle` serialization for dictionary objects. | Initialization |
| `ttsc__send_data(data, target_addr)` | Sends a payload to a specific target address (tuple of IP and Port). | Command |
| `ttse__on_udp_data(data, addr)` | Triggered on incoming datagrams, providing both the payload and the sender's address. | Event |

**Example: UDP Ping Client**
```python
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore.ttNetworking import UdpDictSocketHandler

class PingClient(ttTonic):
    def ttse__on_start(self):
        self.udp = UdpDictSocketHandler(as_server=False)
        self.to_state('ready')

    def ttse_ready__on_enter(self):
        # Send a JSON dictionary over UDP
        self.udp.ttsc__send_data({"action": "ping"}, ('127.0.0.1', 55555))

    def ttse__on_udp_data(self, data, addr):
        self.log(f"Received reply from {addr}: {data}")
```

### HTTP Webhooks
TaskTonic includes lightweight, asynchronous HTTP handlers designed specifically for IoT webhooks (like Shelly buttons) or quick REST API calls.

**API Reference:**

| Initialization / Sparkle | Description | Type |
| :--- | :--- | :--- |
| `HttpServerHandler(port)` | Starts a local server that parses incoming GET/POST requests and auto-replies with `200 OK`. | Initialization |
| `HttpClientHandler(host, port)` | Creates an asynchronous client to dispatch HTTP requests. | Initialization |
| `ttsc_connected__get(path)` | Sends an HTTP GET request to the specified path using `Connection: close`. | Command |
| `ttse__on_socket_data(data)` | Returns the parsed HTTP data as a dictionary (e.g., `{'method': 'GET', 'url': '/relay/0?turn=on'}`). | Event |

---

## 2. Extending Sockets (Serialization & Fragmentation)

Network streams (especially TCP) do not guarantee that your data arrives in neat, complete packages. A 10KB JSON payload might arrive in chunks, or two rapid messages might be glued together. 

TaskTonic provides a clean interface to solve this. You do not modify the base `TcpSocketHandler`. Instead, you subclass it and override two specific methods: `send_data_conversion` and `rcv_data_conversion`.

### Example: Building a Dictionary Socket (`TcpDictSocketHandler`)
Here is how you extend a socket to automatically pack and unpack Python dictionaries safely over a TCP stream using `pickle` and a 4-byte length header (to handle fragmentation).

```python
import struct
import pickle
from TaskTonic.ttTonicStore.ttNetworking import TcpSocketHandler

class TcpDictSocketHandler(TcpSocketHandler):
    def send_data_conversion(self, dict_data):
        """Packs a dictionary into bytes with a 4-byte length prefix."""
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')
            
        pdict = pickle.dumps(dict_data)
        # Prefix the payload with its exact length
        return struct.pack('!I', len(pdict)) + pdict

    def rcv_data_conversion(self, bdata):
        """Unpacks the byte stream, resolving TCP fragmentation."""
        dicts = []
        self.rcv_buf += bdata
        
        while len(self.rcv_buf) > 4:
            # Check the expected length of the upcoming payload
            plen = struct.unpack('!I', self.rcv_buf[:4])[0]
            
            if len(self.rcv_buf) < plen + 4:
                # Payload is incomplete (fragmented). Wait for more data.
                break 
                
            # We have a full payload! Extract it and load the dict.
            dicts.append(pickle.loads(self.rcv_buf[4 : plen + 4]))
            
            # Slice the buffer to process the next potential message
            self.rcv_buf = self.rcv_buf[plen + 4 :]
            
        # Return the list of completed dictionaries to the framework
        return dicts
```

---

## 3. Developer Notes: The `SelectorService` Engine

*(This section details the internal mechanics of `ttNetworking`. Standard users do not need to interact with this layer, but understanding it is crucial for framework developers.)*

Under the hood, all socket handlers delegate their raw OS-level operations to the `SelectorService`. This service is a specialized `ttCatalyst` that runs in the background. Its design solves several critical concurrency challenges inherent to Python.

### The Dual-Wait Problem
A standard TaskTonic `ttCatalyst` executes a `while` loop that sleeps efficiently by calling `queue.get(timeout=next_timer)`. It only wakes up when a Sparkle is queued or a timer expires. 

However, network sockets require the application to wait for the Operating System (via `selectors.select()`). Python cannot efficiently block a single thread on *both* a standard Queue and an OS Selector simultaneously without relying on heavy polling (busy-waiting), which burns CPU cycles.

### The Dummy Socket Solution
To solve this, the `SelectorService` overrides the core Catalyst loop to block exclusively on the OS `selector`. To ensure the Catalyst still processes normal TaskTonic Sparkles, it uses a custom `MyNotifyingQueue`. Whenever a Sparkle is put into this queue, it writes a single byte (`b'1'`) to an internal, hidden dummy socket pair (`_queue_filled_notify_channel`). This instantly wakes up the OS selector, allowing the Catalyst to process the Sparkle queue.

### Atomic Concurrency Benefits
A key architectural feature of TaskTonic networking is that **all sockets and their handlers run in the `SelectorService` thread**. By forcing all network I/O and socket handlers into the *same* Catalyst thread, TaskTonic's uninterruptible Sparkle mechanism applies seamlessly to network traffic. There are no race conditions between sending data, disconnecting, and receiving data. Traditional locks (`threading.Lock`) are entirely obsolete because operations are inherently serialized by the Sparkle queue.

### Level-Triggered Events vs. Edge-Triggered
Another crucial architectural decision was made regarding how data is read. OS Selectors in Python are **Level-Triggered** (not Edge-Triggered). This means the OS will constantly scream *"I have data!"* as long as the receive buffer is not empty.

If TaskTonic simply placed a `ttse__on_data_ready` Sparkle on the queue when the selector fired, the selector might fire hundreds of times before the Catalyst actually executes that Sparkle and drains the OS buffer, flooding the queue.

**The Solution:** The `SelectorService` reads the data *immediately* inside the active `select()` loop. This instantly drains the OS buffer, silencing the selector. The raw byte data is then passed directly as a parameter into the Sparkle work order (`rd_sparkle(data)`). 

Because the `SelectorService` Catalyst reads the data and executes the Sparkle within the exact same thread, the data can be passed safely by reference without triggering TaskTonic's cross-thread `copy.deepcopy()` overhead. This results in incredibly fast, memory-efficient networking that respects the framework's reactive philosophy.

---

## `File: docs/crafted_tonics/pyside_ui_the_tasktonic_way.md`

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

---

## `File: docs/private_use/OldCoreConcepts/10 - TaskTonic  - The introduction.md`

# TaskTonic Framework: Developer Documentation

<img src="../../assets/tasktonic-introduction.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

## 1. Philosophy & Metaphor

TaskTonic is a Python framework designed to tame application complexity through a structured, event-driven concurrency model.

The core philosophy is built around a glass of **Tonic**. Think of your running application as that glass of liquid. It comes to life through **Sparkles**—the **bubbles** rising gracefully to the surface.

* **The Flow:** Code is executed in small, atomic, non-interruptible units called *Sparkles* (bubbles).
* **The Fizz:** When these Sparkles rise continuously, your application "fizzes" with activity. It behaves as a single, responsive, cohesive whole, even when orchestrating dozens of logical processes simultaneously.
* **The Golden Rule:** A Sparkle must be short-lived. If one bubble takes too long to rise (blocking code), the flow stalls and the fizz goes flat. Because almost all software processes are reactive chains of short events, breaking tasks into small bubbles feels completely natural.

This architecture allows you to build highly responsive, concurrent applications—such as fluid GUIs, home automation controllers, IoT gateways, or network services—without the race conditions, deadlocks, and mental overhead of traditional multi-threading. And as a built-in bonus: deterministic testing and live execution tracing are integrated from the ground up.

<br clear="left"/>

---

> **From Tonic to Tech (For Seasoned Developers)**
> While TaskTonic uses an alchemist's vocabulary to distinguish its exact behavior from standard libraries, the concepts map cleanly to proven computer science patterns:
> * **Tonic (`ttTonic`):** An *Actor* or *Active Object* with built-in hierarchical state machine capabilities and automatic supervision.
> * **Sparkle (`ttsc__`, `ttse__`, `tts__`):** An *Atomic Message* or *Run-to-Completion Task* queued via introspection.
> * **Parcel (`ttParcel`):** A lightweight, `__slots__`-based *Standardized Event Payload* (`ttTimerParcel`, `ttStoreParcel`, `ttServiceParcel`, `ttInfusionParcel`, `ttStartParcel`, `ttStateParcel`) that safely isolates mutable data across threads.
> * **Catalyst (`ttCatalyst`):** An *Event Loop / MPSC (Multi-Producer, Single-Consumer) Scheduler* owning an execution thread and timer wheel.
> * **Base & Infusion:** A *Parent-Child Supervision Tree* that guarantees deterministic resource teardown.
> * **Drop (`ttDrop`):** A lightweight, consumer-owned *Timer, Store Watcher/Collector, or I/O Hook* bound to a Tonic's lifecycle and Catalyst.

## 2. Origin Story: Why TaskTonic Was Born

<img src="../../assets/tasktonic-tasting.png" align="right" width="300" style="margin-left: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Bar">

I originally started out as an embedded systems programmer, back in the era of 8-bit microcontrollers with just a few kilobytes of memory. Running multiple tasks on bare metal meant building one main `while` loop that stepped through various processes, where a `switch` statement determined which state to execute next. Fast, time-critical work was handled by hardware Interrupt Service Routines (ISRs)—those were effectively my threads. That background wired my brain to view complex systems as collections of tiny, cooperative actions driven by state machines.

Moving to modern Python, we have `asyncio` to run concurrent functions that eventually reconvene, and we have OS threads. While `asyncio` is powerful, I missed the natural structure of state-driven architecture; in every new project, you end up writing mountains of boilerplate orchestration code, and `async/await` virally infects your entire call stack. On the other hand, reaching for traditional threads inevitably brings the headaches we all know too well: deadlocks, race conditions, and accidental data corruption.

That is where the idea for **TaskTonic** was born, founded on five core pillars:
1. **A scheduler that executes tiny, atomic actions** (Sparkles) sequentially.
2. **A natural, explicit hierarchy** of components (Bases and Infusions) that cleans up after itself.
3. **Singleton Services and an intelligent, reactive Data Store** to bridge that hierarchy cleanly without spaghetti references.
4. **Zero threading worries:** Multi-threading is effortlessly available when processes run at different speeds, but completely hidden and safe for the developer.
5. **Testability, testability, testability, and testability.**

And then came the name. Every sensible project name I came up with was already taken. After a long brainstorming session—and stumbling into some rather bizarre corners of the internet checking domain names—**TaskTonic** emerged. It was available, and it radiated a certain crisp energy. Once the name clicked, I went all-in on the theme and bought out the entire alchemist's shop: *Tonics, Sparkles, Catalysts, Formulas, Infusions, Drops, Parcels,* and the *Distiller*.

There is a practical advantage to this vocabulary, too: many mechanisms in TaskTonic look similar to everyday programming constructs on the surface, but behave in a uniquely safe, queued way underneath. Giving them a distinct name keeps the mental model sharp. Once you make the small mental shift to thinking in *Tonics, Sparkles, and States*, all the puzzle pieces fall into place. Enjoy the fizz!

---

## 3. Core Architecture Overview

TaskTonic is built around a tight set of cooperating classes:

| Component | Class | Role in the Alchemist's Lab |
| :--- | :--- | :--- |
| **Tonic** | `ttTonic` | **The Active Ingredient.** The unified base class where you write your application logic. It manages its own lifecycle (`ttLC`), state machine layers, child hierarchy, and Sparkles. |
| **Catalyst** | `ttCatalyst` | **The Engine.** Owns an execution thread, a lock-free Sparkle queue, and a Drop scheduler. It pulls Sparkles one by one and executes them atomically. |
| **Formula** | `ttFormula` | **The Ignition Switch & Recipe.** The entry point of your application or test suite (`MyApp.brew().sparkle()`). It configures real or virtual time, initializes the Ledger and formula Store, and boots the Catalysts. |
| **Drop & Timer** | `ttDrop` / `ttTimer*` | **The Timekeepers.** Lightweight asynchronous helpers attached to a Tonic and evaluated by its Catalyst without blocking the thread. |
| **Store & Drops** | `ttStore` / `ttStoreWatch` / `ttStoreCollector` / `ttStoreProcessor` | **The Structured Memory.** `ttStore` is a pure, thread-safe hierarchical data tree (anonymous `ttStore()` for `self.ledger.formula`, or shared named singletons `ttStore("sensordata")`). Consumer Tonics attach `ttStoreWatch` or high-speed `ttStoreCollector` Drops, and `ttStoreProcessor` transforms data between paths. |
| **Parcel** | `ttParcel` (`ttTimerParcel`, `ttStoreParcel`, `ttServiceParcel`, ...) | **The Messenger Envelope.** Lightweight, `__slots__`-backed event payloads with safe automatic copying across Catalyst thread boundaries. |
| **Ledger** | `ttLedger` | **The Bookkeeper.** A thread-safe singleton registry tracking all active Tonics, Catalysts, Singletons, Services, and parent-child trees. |
| **Distiller** | `ttDistiller` | **The Inspector.** Captures execution traces, prints live color-coded terminal logs, and orchestrates deterministic scenario tests using virtual time. |

---

## 4. The Tonic (`ttTonic`)

The `ttTonic` class is the foundation for every component you build. It uses class-creation introspection to automatically turn your methods into queued **Sparkles** based on their naming prefixes.

### 4.1 Configuring a Tonic (`_tt_flavor`)
Instead of scattering configuration flags across `__init__` parameters, you configure a Tonic declaratively at the class level using the `_tt_flavor` dictionary:

```python
from TaskTonic import ttShutdownMode, ttTonic


class WeatherFetcher(ttTonic):
    _tt_flavor = {
        "name": "PrimaryWeatherFetcher",
        "log_mode": "QUIET",  # 'OFF', 'QUIET', 'FULL', or 'STEALTH'
        "catalyst": {
            "name": "NetworkCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }
```
If you omit `_tt_flavor`, the Tonic simply uses its class name, inherits the parent's `Catalyst` and `log_mode`, and attaches itself as an **infusion** (child) to the Tonic that created it.

### 4.2 Sparkle Naming Conventions
You never register callbacks manually. Every method that starts with a recognized prefix followed by a double underscore (`__`) becomes a queued Sparkle:

* **`ttsc__` (Command Sparkle):** *Public Command.* Call this from outside or inside the Tonic to request an action.
  * *Example:* `my_tonic.ttsc__start_process(speed=10)`
* **`ttse__` (Event Sparkle):** *Event Handler.* Reacts to external or internal events such as timers, Store updates, lifecycle hooks, or child notifications.
  * *Example:* `def ttse__on_timer(self, parcel):`
* **`tts__` or `_tts__` (Internal Sparkle):** *Private Step.* Used to break internal tasks into smaller sequential bubbles.
  * *Example:* `self._tts__process_next_batch()`
* **`_ttss__` (System Sparkle):** Reserved for internal TaskTonic lifecycle management.

> **Crucial Concept:** Calling `self.ttsc__calculate()` does **not** run the method immediately on the current stack frame. It places a work order (bubble) onto the Catalyst's queue and returns immediately. The Catalyst will execute it atomically when its turn arrives.

### 4.3 Built-in State Machines
Every `ttTonic` has a built-in, multi-layered state machine. You transition states using `self.to_state("state_name")` and inspect the current state with `self.get_state()`.

By placing the state name between the prefix and the double underscore (`prefix_state__action`), you restrict a Sparkle to that specific state:
* **State-Specific:** `def ttsc_idle__open(self):` — Runs *only* when the Tonic is in the `'idle'` state.
* **Generic Fallback:** `def ttsc__open(self):` — Runs in any state that does not define its own specific `open` handler.
* **Safe Pop:** If `ttsc__open()` is called while in state `'locked'`, and neither `ttsc_locked__open` nor a generic `ttsc__open` exists, the bubble pops harmlessly (ignored without raising an error).

### 4.4 Pure Python `__init__`, Lifecycle & Graceful Teardown
Every Tonic progresses through four lifecycle phases (`ttLC`): `LIQUID` (constructing), `SPARKLING` (active), `FINISHING` (shutting down), and `FINISHED` (destroyed).

* **Pure Python `__init__`:** Keep `__init__` strictly to plain Python attribute initialization (plus optional thread-safe `ttStore("name")` / `StoreNode` cursors). Calling TaskTonic operations (creating child Tonics, timers, watchers, calling `to_state()`, `log()`, or Sparkles) inside `__init__` is blocked by an active init-guard (`RuntimeError: Pure Python __init__ Violation`).
* **`ttse__on_start(self)` (or `(self, parcel: ttStartParcel)`):** Queued automatically once `__init__` succeeds and the Tonic is registered. Put your child creations, timers, Store watchers, and initial `to_state()` calls here.
* **`ttse__on_enter(self)` / `ttse__on_exit(self)`:** Triggered automatically during state transitions (may optionally accept `parcel: ttStateParcel` and be state-specific, e.g., `ttse_red__on_enter`).
* **`finish(self)` / `ttsc__finish(self)`:** Initiates a graceful teardown. It marks `FINISHING` atomically in the Ledger, exits active states, activates the Zombie Shield, removes active timers/drops, cascades `ttsc__finish()` to all child infusions, notifies parents and services, and triggers `ttse__on_finishing()` and `ttse__on_finished()`.

---

## 5. Timers, Services & Testing in Brief

### 5.1 Timers without Waiting (`ttTimer`)
Never call `time.sleep()` inside a Sparkle—it freezes the Catalyst. Instead, instantiate a timer Drop in `ttse__on_start()` (or any Sparkle):

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class CoffeeBrewer(ttTonic):
    def ttse__on_start(self):
        self.log("Heating water...")
        # Starts immediately and routes to ttse__on_tmr_water_hot (or ttse__on_water_hot)
        ttTimerSingleShot(seconds=2.5, name="water_hot")

    def ttse__on_tmr_water_hot(self, parcel: ttTimerParcel):
        self.log(f"Timer '{parcel.name}' fired! Water is hot.")
        self.finish()
```

### 5.2 Singletons & Services
Need a shared database or hardware port? Set `"scope": "SERVICE"` in `_tt_flavor`. Anyone instantiating `DatabaseService()` receives the exact same instance, receives a `ttServiceParcel` on connect/disconnect, and the Ledger automatically shuts the Service down when its last client Tonic finishes:

```python
from TaskTonic import ttServiceParcel, ttTonic


class DatabaseService(ttTonic):
    _tt_flavor = {
        "name": "MainDB",
        "scope": "SERVICE",
    }

    def ttse__on_service_base_added(self, parcel: ttServiceParcel):
        self.log(f"Client connected: {parcel.client.name} (total={parcel.client_count})")
```

### 5.3 Deterministic Testing (`ttDistillerScenario`)
By configuring `distiller="testing"` and `real_time=False`, TaskTonic freezes its virtual clock (`ttTime`) and lets you run multi-step test scenarios that fast-forward time instantly:

```python
app = MyFormula.brew(distiller="testing", real_time=False)

scenario = (
    app.distiller.create_scenario("Brewing Test")
    .add_step("Wait for heating")
        .expect(tonic="CoffeeBrewer", on_log_marker="HEATING")
        .on_match(fast_forward_sec=2.5)
        .end_step()
)

trace = scenario.execute(timeout_sec=1.0)
assert trace.result() is True
app.finish_distilling(reset_framework=True)
```

---

## 6. Complete Example: The Traffic Light

This self-contained example combines `ttFormula`, `ttTonic`, state-specific Sparkles, and `ttTimerSingleShot`:

```python
from TaskTonic import ttFormula, ttTimerParcel, ttTimerSingleShot, ttTonic


class TrafficLight(ttTonic):
    def __init__(self, cycles=2):
        super().__init__(name="Intersection_1")
        self.remaining_cycles = cycles

    def ttse__on_start(self):
        self.to_state("red")

    # --- State: RED ---
    def ttse_red__on_enter(self):
        self.log("STOP (Red)", markers=["RED"])
        ttTimerSingleShot(seconds=3.0, on_trigger=self.ttsc__next)

    def ttsc_red__next(self, parcel: ttTimerParcel):
        self.to_state("green")

    # --- State: GREEN ---
    def ttse_green__on_enter(self):
        self.log("GO (Green)", markers=["GREEN"])
        ttTimerSingleShot(seconds=3.0, on_trigger=self.ttsc__next)

    def ttsc_green__next(self, parcel: ttTimerParcel):
        self.to_state("yellow")

    # --- State: YELLOW ---
    def ttse_yellow__on_enter(self):
        self.log("CAUTION (Yellow)", markers=["YELLOW"])
        ttTimerSingleShot(seconds=1.0, on_trigger=self.ttsc__next)

    def ttsc_yellow__next(self, parcel: ttTimerParcel):
        self.remaining_cycles -= 1
        if self.remaining_cycles > 0:
            self.to_state("red")
        else:
            self.log("Simulation complete, shutting down.")
            self.finish()


class TrafficSimFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "TrafficSim",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/log_default": "FULL",
        }

    def creating_starting_tonics(self):
        TrafficLight(cycles=1)


if __name__ == "__main__":
    TrafficSimFormula.brew().sparkle()
```

---

## 7. AI-Assisted Development (AI SDK)

TaskTonic is designed with AI-assisted development in mind. To help you prompt Large Language Models (such as Gemini, Claude, or ChatGPT) effectively when building Tonics, we provide a live AI SDK (`rules.md`, `api.md`, `examples.md`, `tests.md`) containing the complete architectural rules, `_tt_flavor` schemas, naming conventions, and core reference patterns:

* **AI SDK Base URL:** `https://tasktonic.dev/ai_sdk/` (see **AI Integration** for IDE and web setup).

---

## `File: docs/private_use/OldCoreConcepts/20 - TaskTonic - Sparkling Programming.md`

# Sparkling Programming: Escape the Async & Threading Nightmare

<img src="../../assets/tasktonic-impression.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="Sparkling Programming">

If you are an experienced Python developer, you know the pain of concurrency. You have wrestled with the viral spread of `async/await` colouring every function in your codebase. You have hunted down elusive multi-threading race conditions, sprinkled `threading.Lock()` objects everywhere, and watched a GUI freeze because a background worker failed to marshal its signals back to the main thread.

**TaskTonic invites you to leave those headaches behind.**

TaskTonic allows you to build applications that orchestrate dozens of parallel logical workflows without the fragility of manual lock management. It introduces a paradigm called **Sparkling Programming**.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **Sparkle Execution:** *Run-to-Completion (RTC) Actor Message Processing*.
> * **Atomic Immutability:** *Single-Threaded Confinement per Catalyst* + *Automatic Safe-Copy Marshaling across Catalyst boundaries* (on both Sparkle calls and cross-Catalyst `__init__` arguments).
> * **Chunked Iterator Pattern:** *Cooperative Multitasking / Trampolining via FIFO Queueing*.
> * **Tonic Layering & Crucial Infusions:** *Hierarchical Supervision Trees with Atomic `crucial=True` Fate-Sharing and Non-Crucial `ttInfusionParcel` Notifications*.

## 1. The Core Paradigm: Atomic Immutability

In standard multi-threaded Python, if two threads call `my_object.calculate()` at the same time, shared attributes can be corrupted mid-calculation unless you guard them with locks. Even in single-threaded `asyncio`, every `await` statement is a suspension point where another coroutine can jump in and mutate `self` while your function is paused mid-flight.

TaskTonic eliminates both problems by breaking execution down into **Sparkles**—small, non-interruptible bubbles of work.

1. **Queueing instead of Immediate Execution:** When any thread calls `my_tonic.ttsc__do_work()`, the method does not run on the caller's stack. Instead, a wrapper places a work order at the back of the Tonic's **Catalyst** deque and returns immediately.
2. **Sequential Execution per Catalyst:** The Catalyst pulls one work order at a time and runs it to completion.
3. **Cross-Catalyst Argument Isolation:** If Tonic A (running on `MainCatalyst`) instantiates or calls a Sparkle on Tonic B (running on `WorkerCatalyst`), TaskTonic automatically detects the thread boundary and runs `_safe_copy()` on the arguments:
   * Mutable containers (`dict`, `list`, `set`, `tuple`) are recursively copied so sender and receiver never share mutable memory.
   * Standardized **`ttParcel`** subclasses isolate any mutable inner payloads via `_tt_safe_copy()` while passing primitive-only parcels with zero copy overhead.
   * Immutable primitives (`int`, `float`, `str`, `bool`, `bytes`, `None`), read-only `memoryview` / read-only NumPy arrays (`flags.writeable == False`), `ttTonic` references, and lock-protected thread-safe classes declaring `_tt_thread_safe = True` (`ttStore`, `StoreNode`, `PickSelection`, `ttCatalyst`) bypass `deepcopy` with zero overhead.

### Why This Changes Everything
Because a Sparkle never yields mid-execution and is always executed by its assigned Catalyst thread, **every Sparkle is 100% atomic**.

**While you are inside a Sparkle, the internal state and attributes of your Tonic cannot be mutated from the outside.** You never need a `threading.Lock()` inside your Tonic logic.

---

## 2. When to Use Which Pattern

| Scenario | Recommended Sparkling Pattern |
| :--- | :--- |
| **Waiting for I/O, timeouts, or delays** | Use a `ttTimerSingleShot` or `ttTimerRepeat` Drop. Never use `time.sleep()`. |
| **Iterating over 100,000+ items on the Main Catalyst** | Use the **Chunked Iterator Pattern** (Section 3.2) so UI events and timers can slip in between chunks. |
| **Heavy C-bound CPU crunching (e.g., NumPy, OpenCV)** | Assign the worker Tonic its own dedicated `Catalyst` via `_tt_flavor` (see Document `70`). |
| **Decomposing a complex workflow** | Use **Tonic Layering** (Base & Infusions) with atomic `crucial=True` or `ttse__on_infusion_finished` (Section 3.3). |
| **Sharing live data between decoupled subsystems** | Use a named `ttStore("name")` with `ttStoreWatch` / `ttStoreCollector` Drops (see Document `60`). |

---

## 3. Sparkling Patterns in Action

### 3.1 Example A: Fluid UIs without Thread Boilerplate
In a GUI framework like PySide6, waiting 2 seconds or coordinating asynchronous steps normally requires `QThread` and `Signal` boilerplate to keep the window from freezing. With TaskTonic, UI signals bind directly to Sparkles (via custom prefixes like `ttqt__` or `scoop__`), and timers keep the main loop completely responsive:

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class DownloadWidget(ttTonic):
    def __init__(self):
        super().__init__(name="DownloadWidget")
        self.status_text = "Ready"

    # Triggered when the user clicks the start button
    def ttsc__on_start_clicked(self):
        self.log("Button clicked. Starting non-blocking download...")
        self.status_text = "Downloading..."

        # Schedule completion in 2.0 seconds without blocking the Catalyst!
        ttTimerSingleShot(seconds=2.0, name="download_done")

    # Automatically routed when the 'download_done' timer expires
    def ttse__on_tmr_download_done(self, parcel: ttTimerParcel):
        self.log("Download complete!")
        self.status_text = "Done!"
```

### 3.2 Example B: The Chunked Iterator (Cooperative Big Data Processing)
A natural question from experienced developers is: *"If a Sparkle runs to completion without interruption, won't a loop over a million items block the Catalyst for seconds?"*

Yes—if you put all one million iterations inside a single Sparkle.
**The Sparkling Solution:** Turn your dataset into a Python iterator (`iter()`) and process a fast batch (e.g., 5,000 items) per Sparkle using `next()`. At the end of the batch, the Sparkle queues itself again (`self._tts__process_chunk()`).

Because `push_fifo` places the next chunk at the *back* of the Catalyst deque, any timer triggers, UI clicks, or `ttsc__cancel_job()` commands that arrived during those few milliseconds will be processed *before* the next chunk starts!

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

            # Not exhausted yet: queue the next bubble at the back of the line
            self._tts__process_chunk()

        except StopIteration:
            self.log(f"Finished all {self.processed_count} items smoothly!")
            self.to_state("done")

    def _do_fast_calculation(self, item):
        _ = item * item
```
Notice what happens if `ttsc__cancel_job()` is called mid-run: it executes cleanly between two chunks, changes the state from `'processing'` to `'idle'`, and when the already-queued `_tts__process_chunk` bubble pops up next, TaskTonic sees that `_tts_idle__process_chunk` does not exist and harmlessly drops it!

### 3.3 Example C: Tonic Layering, Crucial Infusions & `ttInfusionParcel`
When application logic grows, your classes shouldn't turn into thousand-line monoliths. TaskTonic encourages **Tonic Layering**.

Whenever Tonic A instantiates Tonic B inside one of its Sparkles (such as `ttse__on_start()`), TaskTonic's context tracker automatically registers Tonic A as the **Base** (parent) and Tonic B as an **Infusion** (child) in the `ttLedger`.
* **Top-Down Cleanup:** When the parent (`UpdateManager`) calls `self.finish()`, the Ledger automatically finishes all its child infusions (`NetworkDownloader`).
* **Bottom-Up Fate Sharing (`crucial=True` / `mark_crucial`):** Pass `crucial=True` directly when creating a vital child (`NetworkDownloader(name="UpdaterNet", crucial=True)`) to register the crucial link atomically under `ledger._lock` (zero race window even on fast background Catalysts), or call `self.mark_crucial(child)`. If that child finishes, the parent automatically finishes too.
* **Non-Crucial Completion Hook (`ttse__on_infusion_finished`):** If a *non-crucial* child finishes, the parent stays alive—and if the parent overrides `ttse__on_infusion_finished(self, parcel: ttInfusionParcel)`, it automatically receives a `ttInfusionParcel` with `parcel.infusion`, `parcel.name`, and `parcel.id`.

```python
from TaskTonic import ttInfusionParcel, ttTonic


class NetworkDownloader(ttTonic):
    def ttsc__fetch_payload(self, url):
        self.log(f"Fetching update package from {url}...")
        if self._tt_parent:
            self._tt_parent.ttse__on_download_complete({"version": "0.3.0", "ok": True})


class OptionalTelemetry(ttTonic):
    def ttse__on_start(self):
        self.log("Sent startup ping.")
        self.finish()


class UpdateManager(ttTonic):
    def ttse__on_start(self):
        # Crucial child: registered atomically with crucial=True
        self.downloader = NetworkDownloader(name="UpdaterNet", crucial=True)
        # Non-crucial child: finishing triggers ttse__on_infusion_finished on parent
        self.telemetry = OptionalTelemetry(name="TelemetryPing")
        self.to_state("idle")

    def ttse__on_infusion_finished(self, parcel: ttInfusionParcel):
        self.log(f"Non-crucial child '{parcel.name}' completed cleanly.")

    def ttsc_idle__run_update(self):
        self.to_state("downloading")
        self.downloader.ttsc__fetch_payload("[https://api.example.com/v0.3/pkg](https://api.example.com/v0.3/pkg)")

    def ttse_downloading__on_download_complete(self, payload):
        self.log(f"Package {payload['version']} received. Applying update...")
        self.to_state("completed")
        # Finishing the parent automatically finishes 'UpdaterNet' as well!
        self.finish()
```

---

## 4. Do's, Don'ts & Pitfalls

* **DO respect the Pure Python `__init__` contract:** Keep `__init__` purely for Python attributes and thread-safe `ttStore("name")` cursors. Creating child Tonics, timers, watchers, or calling `to_state()`, `log()`, or Sparkles inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`. Put all active setup in `ttse__on_start()`.
* **DO keep every Sparkle under ~50ms:** If a Sparkle takes longer than `tasktonic/distiller/slow_sparkle_sec` (default `0.3s`), `ttScreenPrinter` highlights its execution time in bright red (`[in 0.342s!!]`) to warn you of a bottleneck.
* **DON'T mutate another Tonic's attributes directly:** Never write `other_tonic.counter = 5` or `other_tonic.to_state("active")` from outside `other_tonic`. Calling `to_state()` from outside raises `RuntimeError: Strict Encapsulation Error`. Always communicate via `other_tonic.ttsc__...()` or through a shared `ttStore("name")` with `ttStoreWatch`/`ttStoreCollector`.
* **DON'T expect a return value from a Sparkle call:** Because `res = self.ttsc__compute()` only queues a work order on the Catalyst deque, `res` is always `None`. For a synchronous helper method that runs immediately on the current stack within the *same* Tonic, name it as a standard Python method without a TaskTonic prefix (e.g., `def _calculate_checksum(self):`).

---

## `File: docs/private_use/OldCoreConcepts/30 - TaskTonic - Timers without waiting.md`

# TaskTonic: Timers and Drops Without Waiting

<img src="../../assets/tasktonic-timers.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Timers">

In TaskTonic, blocking an execution thread with `time.sleep()` is strictly off-limits. Putting a thread to sleep freezes the **Catalyst**, preventing every Tonic on that Catalyst from processing queued Sparkles.

Instead, TaskTonic manages time through **Drops** (`ttDrop`) and **Timers** (`ttTimer*`). They let your Catalyst sleep with **0% CPU usage** until the exact millisecond a timer expires or a new Sparkle arrives.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **Drop (`ttDrop`):** A lightweight, non-Tonic *Asynchronous Event Source* bound to a parent Tonic's lifecycle and evaluated inside the Catalyst's sorted timer wheel (`bisect` priority list).
> * **Relative Timers (`TaskTonic`):** *Monotonic / Virtual-Clock Timers* (`ttTimerSingleShot`, `ttTimerRepeat`, `ttTimerPausing`) that respect virtual time freezing and fast-forwarding during tests.
> * **Scheduled Timers (`TaskTonic.ttCraft`):** *DST-Safe Wall-Clock Calendar Evaluators* (`ttTimerEveryYear`, `ttTimerEveryMonth`, `ttTimerEveryWeek`, `ttTimerEveryDay`, `ttTimerEveryHour`, `ttTimerEveryMinute`) with virtual-epoch testing support.
> * **`ttTimerParcel`:** A lightweight, `__slots__`-backed event payload carrying `name`, `payload`, and `trigger_at`.

## 1. Core Principles: How `ttDrop` and Timers Work

Unlike full `ttTonic` instances, a Timer is a subclass of **`ttDrop`**. Drops are ultra-lightweight helpers designed specifically to trigger Sparkles on their parent Tonic without the overhead of Ledger ID registration or state machines.

When working with TaskTonic timers, keep five fundamental rules in mind:

1. **Must be created inside an active Tonic Sparkle (NEVER in `__init__`):** A `ttDrop` automatically detects the Tonic creating it (`self.my_tonic`) and attaches itself to that Tonic's `Catalyst`. Creating a timer outside a Tonic raises a `RuntimeError`, and creating one inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`. Always create timers in `ttse__on_start()` or subsequent Sparkles.
2. **Automatic Lifecycle Cleanup:** Every timer registers itself in its parent Tonic's `_my_drops` set. When the parent Tonic finishes (`finish()`), all of its active timers are automatically removed from the Catalyst.
3. **Starts Immediately upon Creation:** Instantiating a timer immediately calculates its `trigger_at` timestamp, inserts it into the Catalyst's sorted drop list, and wakes the Catalyst loop to adjust its sleep timeout. (The only exception is `ttTimerPausing(..., start_paused=True)`).
4. **Standardized `ttTimerParcel` Delivery:** Every timer delivers a `ttTimerParcel` (even for falsy payloads like `payload=0` or `payload=""`). FastCall arity lets handlers accept `(self)`, `(self, parcel)`, or `(self, parcel=None)`.
5. **Fluent Method Chaining:** Control methods like `.start()`, `.stop()`, `.restart()`, `.pause()`, `.resume()`, and `.change_timer()` all return `self`, allowing clean one-liners like `self.tmr = ttTimerRepeat(seconds=1.5).stop()`.

---

## 2. Callback Routing (`on_trigger` & Auto-Discovery) & `ttTimerParcel`

When a timer expires, it fires a Sparkle on its parent Tonic with a **`ttTimerParcel`**:
* **`parcel.name`**: The timer's name (`str`).
* **`parcel.payload`** *(aliases: `parcel.val`, `parcel.parcel`)*: Optional custom payload passed at creation (`None` if omitted).
* **`parcel.trigger_at`**: Exact Catalyst timestamp at which the timer was scheduled to expire.
* **Dict convenience helpers:** When `parcel.payload` is a `dict`, you can access keys directly via `parcel["zone"]`, `parcel.get("zone")`, and `"zone" in parcel`.

You can define the target callback explicitly via `on_trigger`, or let TaskTonic resolve it automatically via introspection (**most specific first**):

1. **Explicit Callback (`on_trigger`):** Pass any bound Sparkle method directly (highest priority).
2. **Named Timer Auto-Routing (`name="lights_off"`):** Searches the parent Tonic in order for:
   1. `ttse__on_tmr_lights_off` *(preferred — avoids collisions with non-timer events)*
   2. `ttse__on_lights_off`
3. **Generic Fallback:** If neither named handler exists (or no `name` was given), it falls back to `ttse__on_timer`. If no valid handler exists on the parent Tonic at all, an `AttributeError` is raised immediately upon timer creation (fail-fast).

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class SmartRoom(ttTonic):
    def ttse__on_start(self):
        # 1. Explicit callback via on_trigger
        ttTimerSingleShot(seconds=2.0, on_trigger=self.ttsc__specific_action)

        # 2. Named Timer -> auto-routes to ttse__on_tmr_lights_off (fallback: ttse__on_lights_off)
        ttTimerSingleShot(seconds=10.0, name="lights_off", payload={"zone": "kitchen"})

        # 3. Unnamed Timer -> auto-routes to generic ttse__on_timer
        ttTimerSingleShot(seconds=5.0)

    def ttsc__specific_action(self):
        # FastCall mode 0: parcel is safely discarded when not needed
        self.log("Explicit 2-second timer fired!")

    def ttse__on_tmr_lights_off(self, parcel: ttTimerParcel):
        zone = parcel["zone"]
        self.log(f"Turning off lights in {zone}!")

    def ttse__on_timer(self, parcel: ttTimerParcel):
        self.log(f"Generic fallback fired for: {parcel.name}")
```

---

## 3. Relative Timers (`ttTimerSingleShot`, `ttTimerRepeat`, `ttTimerPausing`)

All relative timers accept `seconds`, `minutes`, `hours`, and `days` (as `int` or `float`), plus optional `name`, `on_trigger`, and `payload` parameters:

```python
ttTimerRepeat(seconds=30, minutes=5, name="heartbeat")
```

### 3.1 `ttTimerSingleShot` & The Watchdog Pattern
`ttTimerSingleShot` fires once and then calls `self.remove()` to detach itself completely from both the Catalyst and the Tonic.

By keeping a reference to a running single-shot timer and calling `.restart()` whenever activity occurs, you get a clean **Watchdog Timer** for monitoring network streams or hardware heartbeats:

```python
from TaskTonic import ttTimerParcel, ttTimerSingleShot, ttTonic


class ConnectionMonitor(ttTonic):
    def ttse__on_start(self):
        # Start a 10-second watchdog
        self.watchdog = ttTimerSingleShot(seconds=10.0, name="connection_timeout")
        self.to_state("collecting")

    def ttse_collecting__on_packet_received(self, packet):
        self.log("Packet received, resetting watchdog.")
        # Resets trigger_at to now() + 10.0s. As long as packets arrive, it never expires!
        self.watchdog.restart()

    def ttse__on_tmr_connection_timeout(self, parcel: ttTimerParcel):
        self.log("ALARM: No packet received for 10 seconds!", markers=["TIMEOUT"])
        self.to_state("error")
```

### 3.2 `ttTimerRepeat` (Periodic Loops)
Fires continuously at a fixed interval (`self.trigger_at += self.period`) without cumulative drift. Ideal for sensor polling, telemetry broadcasts, or periodic UI updates.

```python
class TelemetrySender(ttTonic):
    def ttse__on_start(self):
        self.poll_tmr = ttTimerRepeat(seconds=1.5, name="sensor_poll")

    def ttse__on_tmr_sensor_poll(self):
        self.log("Reading sensor...")

    def ttsc__slow_down_polling(self):
        # Adjust the period to 10 seconds and restart the countdown
        self.poll_tmr.change_timer(seconds=10.0).restart()
```

### 3.3 `ttTimerPausing` (Stateful Countdown)
`ttTimerPausing` allows you to freeze an active countdown via `.pause()` and continue the exact remaining duration later via `.resume()`. You can also create it in a paused state using `start_paused=True`.

When a `ttTimerPausing` expires and fires its callback, it automatically enters the paused state; call `.resume()` inside your handler when you want the next cycle to begin.

---

## 4. Scheduled Timers: Absolute Calendar Time (`TaskTonic.ttCraft`)

While relative timers count elapsed durations, **Scheduled Timers** (imported from `TaskTonic.ttCraft`) synchronize with real-world calendar dates, leap years, and Daylight Saving Time (DST) transitions without wall-clock drift.

They support integers, case-insensitive strings (`"august"`, `"monday"`), `time_str` formatting (`"23:59:59"`), negative indices (`day=-1` for the last day of the month, `in_week=-1` for the last weekday occurrence in a month), and ISO week numbers. Like relative timers, they deliver `ttTimerParcel` and support `.start()`, `.stop()`, `.restart()`, and `.remove()`.

### 4.1 Overview of Scheduled Timer Classes

```python
from TaskTonic.ttCraft import (
    ttTimerEveryDay,
    ttTimerEveryHour,
    ttTimerEveryMinute,
    ttTimerEveryMonth,
    ttTimerEveryWeek,
    ttTimerEveryYear,
)

# --- 1. ttTimerEveryYear ---
ttTimerEveryYear(month=2, day=3, hour=8, minute=30)
ttTimerEveryYear(month="august", day=2, hour=10)
ttTimerEveryYear(month="december", day=-1, time_str="23:59:59")
ttTimerEveryYear(month="february", day="monday", in_week=-1, time_str="09:56:45")
ttTimerEveryYear(week=1, day="tuesday", hour=8)  # ISO week 1 Tuesday

# --- 2. ttTimerEveryMonth ---
ttTimerEveryMonth(day="wednesday", in_week=1, hour=10)
ttTimerEveryMonth(day="wednesday", in_week=-1, hour=10)
ttTimerEveryMonth(day=27, time_str="13:00:00")
ttTimerEveryMonth(day=-1, time_str="13:00:00")   # Last calendar day of the month (28/29/30/31)

# --- 3. ttTimerEveryWeek ---
ttTimerEveryWeek(day=0, time_str="23:59:59")     # 0 = Monday
ttTimerEveryWeek(day="sunday", hour=2, name="weekly_backup")

# --- 4. ttTimerEveryDay ---
ttTimerEveryDay(hour=5, minute=30, second=0)
ttTimerEveryDay(time_str="12:15:00")

# --- 5. ttTimerEveryHour & ttTimerEveryMinute ---
ttTimerEveryHour(time_str="15:00")               # 00:15, 01:15, 02:15, ...
ttTimerEveryHour(minute=15)
ttTimerEveryMinute(second=0)
ttTimerEveryMinute(second=2.5)                   # Float seconds supported
```

### 4.2 Testing Scheduled Timers in Virtual Time (`ttTime.set_virtual_epoch`)
In `ttDistillerScenario` virtual-time tests (`real_time=False`), the Catalyst clock starts at `0.0`. Call `ttTime.set_virtual_epoch(anchor_dt.timestamp())` before executing your scenario to anchor wall-clock calendar calculations to any historical or future date (such as a leap year or a 23h/25h DST transition), then use `fast_forward_sec` to simulate months or a full year in milliseconds:

```python
from datetime import datetime
from TaskTonic import ttTime

anchor_dt = datetime(2026, 3, 28, 8, 59, 0)
app = MyScheduledFormula()
ttTime.set_virtual_epoch(anchor_dt.timestamp())
```

---

## 5. Do's, Don'ts & Pitfalls

* **DON'T create timers inside `__init__`:** Always instantiate timers inside `ttse__on_start()` (or another Sparkle) to satisfy the Pure Python `__init__` contract.
* **DON'T call `.start()` on an already running timer:** Calling `.start()` when `trigger_at != -1` raises `RuntimeError: Cannot start an already running timer`. To reset a running timer, always call `.restart()`.
* **Remember that stopping a scheduled timer skips missed slots:** Calling `.stop()` followed by `.restart()` later schedules the *next future occurrence* relative to `now()`—it never fires a burst for occurrences missed while stopped.
* **Watch out when restarting an expired `ttTimerSingleShot`:** Once a `ttTimerSingleShot` expires, `reload()` calls `self.remove()`. Calling `.restart()` on a *running* single-shot works (Watchdog pattern), and calling `.restart()` after expiration re-registers it on `_my_drops` and the Catalyst—or use `ttTimerPausing` for reusable single triggers.
* **Chain `.change_timer()` with `.restart()` when needed:** `self.tmr.change_timer(seconds=5)` updates `self.period` for the *next* reload. Chain `self.tmr.change_timer(seconds=5).restart()` to apply the new period immediately.

---

## `File: docs/private_use/OldCoreConcepts/40 - TaskTonic - Depending on your state.md`

# Mastering State Machines in TaskTonic

<img src="../../assets/tasktonic-statemachine.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic State Machine">

When building reactive systems, keeping track of "what the system is currently doing" can quickly devolve into a fragile web of boolean flags (`is_connecting`, `is_authenticated`, `has_error`, `is_blinking`).

TaskTonic eliminates this spaghetti code by building a **multi-layered, hierarchical (2D) State Machine** directly into the core `ttTonic` class. You don't need state configuration tables or external libraries—you simply name your methods according to the state they belong to.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **Tonic State Machine:** *Hierarchical (HSM) & Orthogonal Region Statechart* integrated with method-dispatch routing.
> * **Late State Binding:** *Execution-Time Dynamic Dispatch* (evaluating the active state when a message is popped from the queue rather than when it was enqueued).
> * **Transition Follow-Ups:** *Priority-Staged Lifo-to-Front Queueing* ensuring `on_exit` -> `_ttss__set_layer_state` -> `on_enter` execute atomically before the next queued user command.
> * **Lazy `ttStateParcel`:** Zero-allocation transition payload (`old_state`, `new_state`, `layer`, `payload`) allocated only when `on_exit` or `on_enter` accepts a parcel parameter.
> * **2D Sub-States & Parallel Layers:** *Composite States (`Primary.Secondary`)* and *Orthogonal Regions (`layer=0..N`)*.

## 1. Why and When to Use a State Machine?

A State Machine restricts which actions are valid based on the current mode of your Tonic, and automatically runs setup/cleanup hooks (`on_enter` / `on_exit`) when switching modes.

* **When to use one:**
  * **Protocol & Connection Flows:** (`disconnected` -> `connecting` -> `authenticating` -> `ready`).
  * **Hardware & Device Control:** Ensuring an actuator only responds to `move` commands when `idle`, ignoring them when in `emergency_stop`.
  * **Orthogonal Background Behavior (Parallel Layers):** Running an independent status-LED blinker or heartbeat monitor on `layer=1` while your main business logic transitions freely on `layer=0`.
* **When NOT to use one:**
  * State machines are **optional**. If your Tonic is a stateless data transformer or simple service, just use generic Sparkles (`ttsc__process`) without ever calling `to_state()`.

---

## 2. How Transitions Work & Late State Binding

### 2.1 The Transition Sequence (Run-to-Completion)
Calling `self.to_state("new_state")` inside a Sparkle **does not immediately mutate the state mid-method**. Instead, it stages the transition in `self._next_states` so your current Sparkle finishes with 100% consistent state.

The moment your Sparkle finishes, TaskTonic commits the transition by pushing a strict sequence of follow-up steps to the **very front** of the Catalyst queue:
1. **Current Sparkle Finishes:** Your method runs to its last line under the *old* state.
2. **`ttse__on_exit` Hooks Run:** The exit handler(s) for the *old* state execute while `self.get_state()` is still the old state.
3. **State Mutates (`_ttss__set_layer_state`):** The internal state layer updates to the *new* state and emits the `TO STATE` trace.
4. **`ttse__on_enter` Hooks Run:** The enter handler(s) for the *new* state execute under the new state.
5. **Next Queued Sparkle:** Only after `on_enter` completes does the Catalyst pull the next regular Sparkle from the queue.

### 2.2 The Queueing Secret: Late State Binding
**TaskTonic evaluates the state of a Tonic when a Sparkle is *executed*, NOT when it was placed on the queue.**

Imagine a user rapidly clicking two buttons in a UI:
1. User clicks **"Lock Door"** (queues `ttsc__lock`).
2. One millisecond later, user clicks **"Open Door"** (queues `ttsc__open`).

When the Catalyst executes `ttsc__lock`, the door transitions from `"unlocked"` to `"locked"`. Next, the Catalyst pulls `ttsc__open` from the queue and checks the state *at that exact moment*. Because the state is now `"locked"`, it looks for `ttsc_locked__open`. You never have to write `if self.is_locked:` guards inside your methods—the queue's late binding protects you automatically!

---

## 3. Basic 1D State Syntax, `get_state()` & `ttStateParcel`

The naming pattern for state-specific Sparkles is `prefix_<state>__<action>`. Use `self.get_state(layer=0)` to read the active `(primary, secondary)` tuple cleanly.

### 3.1 Passing Context Across Transitions (`payload` & `ttStateParcel`)
Both `to_state(state, layer=0, payload=None)` and `to_sub_state(sub_state, layer=0, payload=None)` accept an optional `payload`. If an `on_exit` or `on_enter` handler accepts a parameter (`def ttse_error__on_enter(self, parcel: ttStateParcel):`), TaskTonic lazily allocates and delivers a **`ttStateParcel`**:
* **`parcel.old_state` / `parcel.new_state`**: `(primary, secondary)` tuples (shortcuts: `old_primary`, `old_sub`, `new_primary`, `new_sub`).
* **`parcel.layer`**: State layer index (`0`, `1`, ...).
* **`parcel.payload`** *(alias: `parcel.val`)*: The optional payload passed to `to_state()` / `to_sub_state()`.

When a handler defines only `(self)`, no `ttStateParcel` is allocated (zero overhead).

```python
from TaskTonic import ttStateParcel, ttTonic


class SmartDoor(ttTonic):
    def ttse__on_start(self):
        self.to_state("locked", payload="initial_boot")

    # --- STATE: LOCKED ---
    def ttse_locked__on_enter(self, parcel: ttStateParcel):
        self.log(
            f"Door locked (from={parcel.old_primary}, reason={parcel.payload})"
        )

    def ttsc_locked__open(self):
        self.log("Denied: Cannot open while locked!")

    def ttsc_locked__unlock(self, pin_code):
        if pin_code == "1234":
            self.to_state("unlocked", payload={"by": "keypad"})

    # --- STATE: UNLOCKED ---
    def ttse_unlocked__on_enter(self, parcel: ttStateParcel):
        self.log(f"Door unlocked via {parcel.payload}")

    def ttsc_unlocked__open(self):
        self.log("Opening door...")
        self.to_state("open")

    def ttsc_unlocked__lock(self):
        self.to_state("locked", payload="manual_lock")

    # --- GENERIC FALLBACK (Runs in any state unless overridden) ---
    def ttsc__status_report(self):
        self.log(f"Current state layer 0: {self.get_state(layer=0)}")
```

---

## 4. Hierarchical 2D States (`Primary.Secondary`) & Cascading

Sometimes a state has sub-modes that share common behavior. For example, when a machine is `"active"`, it might alternate between `"heating"` and `"pumping"`, but an emergency stop command should work identically in *any* `"active"` sub-state.

TaskTonic supports **2D States** (`(primary, secondary)`) out of the box:
* Set both at once: `self.to_state(("active", "heating"))`
* Switch only the sub-state (keeping the current primary state): `self.to_sub_state("pumping")`

### 4.1 Method Resolution Cascade (Specific -> Primary -> Generic)
When `self.ttsc__stop()` is called while in state `("active", "heating")`, TaskTonic searches from most specific to most general:
1. **Exact Sub-state (`primary_secondary`):** `ttsc_active_heating__stop`
2. **Primary State (`primary`):** `ttsc_active__stop`
3. **Generic Fallback:** `ttsc__stop`

### 4.2 Transition Hooks Cascade (`on_exit` & `on_enter`)
When transitioning between 2D states, TaskTonic automatically cascades your exit and enter hooks in logical hierarchical order:
* **Transitioning from `None` to `("active", "heating")`:**
  1. Fires `ttse_active__on_enter` (entering primary state)
  2. Fires `ttse_active_heating__on_enter` (entering sub-state)
* **Switching sub-state from `("active", "heating")` to `("active", "pumping")` via `to_sub_state("pumping")`:**
  * Because the primary state `"active"` did not change, `ttse_active__on_exit` is **not** called!
  1. Fires `ttse_active_heating__on_exit`
  2. Fires `ttse_active_pumping__on_enter`
* **Leaving `("active", "pumping")` to `"idle"`:**
  1. Fires `ttse_active_pumping__on_exit` (exits sub-state first)
  2. Fires `ttse_active__on_exit` (exits primary state second)
  3. Fires `ttse_idle__on_enter`

*(Note: If no state-specific `on_enter` or `on_exit` method is defined for a transition, TaskTonic checks if you defined a generic `ttse__on_enter` or `ttse__on_exit` fallback).*

```python
from TaskTonic import ttStateParcel, ttTonic


class EspressoMachine(ttTonic):
    def ttse__on_start(self):
        self.to_state("idle")

    def ttsc_idle__brew(self):
        # Enter composite state: primary='active', secondary='heating'
        self.to_state(("active", "heating"), payload={"target_c": 92})

    def ttse_active__on_enter(self):
        self.log("Main power relay ON.")

    def ttse_active_heating__on_enter(self, parcel: ttStateParcel):
        self.log(f"Boiler heating up to {parcel.payload['target_c']}C...")

    def ttsc_active_heating__temp_reached(self):
        # Stay in 'active', only switch sub-state to 'pumping'
        self.to_sub_state("pumping")

    def ttse_active_heating__on_exit(self):
        self.log("Boiler target reached.")

    def ttse_active_pumping__on_enter(self):
        self.log("Pump extracting espresso...")

    # Shared across ALL 'active' sub-states ('heating' AND 'pumping')!
    def ttsc_active__abort(self):
        self.log("Aborting brew cycle!")
        self.to_state("idle")

    def ttse_active__on_exit(self):
        self.log("Main power relay OFF.")
```

---

## 5. Independent Parallel State Machines (`layer=1..N`)

What if your Tonic has a main operational flow (`idle` -> `working` -> `error` on `layer=0`), but you *also* want an independent state machine inside the same Tonic—for example, to control a status indicator LED (`off` / `blinking_on` / `blinking_off`) or an independent telemetry mode?

Instead of polluting your primary state with combinations like `working_led_on` and `working_led_off`, you simply pass **`layer=1`** (or any integer `> 0`) to `to_state()`!

### How Parallel Layers Work
* **Default Layer (`layer=0`):** Uses standard method names without a number prefix (`ttse_working__on_enter`).
* **Layer `N` (`layer > 0`):** Prefix the state name with the layer number (`<layer>_<primary>_<secondary>`), for example:
  * `ttse_1_led_blink_on__on_enter` (Layer 1, primary `"led_blink"`, sub-state `"on"`).
  * `ttsc_1_led_blink__stop_led` (Layer 1, primary `"led_blink"`).
* **Priority Routing:** If a regular Sparkle is called, TaskTonic checks active layers from highest layer number down to `0` (`self._sorted_layers`), falling back to `layer=0` and finally the generic method.

### Example: Independent Status LED Blinker on Layer 1

```python
from TaskTonic import ttTimerSingleShot, ttTonic


class IndustrialController(ttTonic):
    def ttse__on_start(self):
        # Layer 0: Main machine state
        self.to_state("calibrating", layer=0)
        # Layer 1: Independent indicator LED state machine
        self.to_state(("led_blink", "on"), layer=1)

    # =========================================================================
    # LAYER 0: Main Process State Machine
    # =========================================================================
    def ttse_calibrating__on_enter(self):
        self.log("Layer 0: Calibrating sensors...")
        ttTimerSingleShot(seconds=2.0, on_trigger=self.ttsc__calibration_done)

    def ttsc_calibrating__calibration_done(self):
        self.to_state("ready", layer=0)
        # Switch Layer 1 from blinking to solid green
        self.to_state("led_solid", layer=1)

    def ttse_ready__on_enter(self):
        self.log("Layer 0: Controller is READY.")

    # =========================================================================
    # LAYER 1: Independent LED State Machine (prefixed with '1_')
    # =========================================================================
    def ttse_1_led_blink_on__on_enter(self):
        self.log("Layer 1: [LED ON]")
        ttTimerSingleShot(seconds=0.5, on_trigger=self._tts__toggle_led)

    def _tts_1_led_blink_on__toggle_led(self):
        self.to_sub_state("off", layer=1)

    def ttse_1_led_blink_off__on_enter(self):
        self.log("Layer 1: [LED OFF]")
        ttTimerSingleShot(seconds=0.5, on_trigger=self._tts__toggle_led)

    def _tts_1_led_blink_off__toggle_led(self):
        self.to_sub_state("on", layer=1)

    def ttse_1_led_solid__on_enter(self):
        self.log("Layer 1: [LED SOLID GREEN]")
```
Notice how clean this is: when `calibration_done` switches Layer 1 to `"led_solid"`, the running `0.5s` timer from `led_blink_on` or `led_blink_off` may still fire once, but because `_tts_1_led_solid__toggle_led` does not exist, that timer event pops harmlessly and the blinking stops immediately!

---

## 6. Do's, Don'ts & Pitfalls

* **DON'T call `to_state()` inside `__init__`:** Calling `to_state()` or `to_sub_state()` inside `__init__` violates the Pure Python `__init__` contract and raises `RuntimeError: Pure Python __init__ Violation`. Always set your initial state inside `ttse__on_start()`.
* **DON'T use double underscores (`__`) inside state names:** TaskTonic uses `__` strictly to separate `prefix_state` from `action_name` for all core prefixes. Use single underscores for 2D states (`ttsc_primary_secondary__action`). Writing `ttsc_idle__sub__action` raises a `TaskTonicSyntaxError` at import time.
* **DON'T call `to_state()` from outside the Tonic:** State is strictly private to the Tonic. Calling `other_tonic.to_state("off")` raises `RuntimeError: Strict Encapsulation Error`. Send a command Sparkle (`other_tonic.ttsc__turn_off()`) and let the Tonic transition itself.
* **DO use `self.get_state(layer=0)` to inspect state:** Prefer `self.get_state()` over touching internal `_state_layers`.
* **Remember that multiple `to_state()` calls on the same layer within one Sparkle overwrite each other:** Because transitions are staged in `self._next_states[layer]` and committed at the *end* of the Sparkle, calling `self.to_state("a")` followed by `self.to_state("b")` in the same method will only transition to `"b"`.

---

## `File: docs/private_use/OldCoreConcepts/50 - Tasktonic - At your service.md`

# TaskTonic Services & Singleton Architecture

<img src="../../assets/tasktonic-service.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Service">

When building complex, concurrent applications, you inevitably need central components—such as database connection pools, hardware serial ports, or network bridges—that are shared across multiple Tonics without duplicating connections or corrupting state.

TaskTonic solves this at the framework level through declarative **`scope`** rules in `_tt_flavor`. Without writing manual thread locks or boilerplate singleton patterns, any Tonic can instantiate a shared Service or Singleton directly, and the `ttLedger` handles atomic instance resolution, structured `ttServiceParcel` notifications, and race-free automatic client teardown behind the scenes.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **`scope: 'SINGLETON'`:** A *Thread-Safe Global Actor Instance* registered in the central `ttLedger` without parent-child ownership.
> * **`scope: 'SERVICE'`:** A *Reference-Counted Shared Actor* that tracks active client Tonics atomically in `ttLedger`, maintains race-free client accounting on the Service's own Catalyst, and automatically tears itself down when its last client finishes (*Atomic Orphaned Service Collection*).
> * **`ttServiceParcel`:** A standardized event payload delivered to `ttse__on_service_base_added` and `ttse__on_remove_service_base` carrying `client`, caller `args`/`kwargs`, `client_count`, `is_new_client`, `is_first`, and `is_last`.
> * **Abstract Service Base Pattern:** *Dependency Inversion / Service Locator Binding* via shared `_tt_flavor["name"]`.

## 1. `SINGLETON` vs. `SERVICE`: Which Scope Should You Choose?

TaskTonic offers two distinct shared scopes via `_tt_flavor["scope"]`. Both guarantee that only **one active instance** with a given name exists in the `ttLedger`, and that `__init__()` and `ttse__on_start()` run **only once** upon the very first creation.

The difference lies in **who keeps the component alive**:

| Feature | `"scope": "SINGLETON"` | `"scope": "SERVICE"` |
| :--- | :--- | :--- |
| **Instantiation** | Returns existing active instance if already created. | Atomically retrieves existing active instance and binds caller as client. |
| **Topology Parent (`base`)** | `None` (Root entity in the Ledger). | `None` (Root entity in the Ledger). |
| **Client Tracking** | Does **not** track which Tonics access it. | Automatically binds the calling Tonic in `ledger.service_clients`. |
| **Client Lifecycle Hooks** | None. | Fires `ttse__on_service_base_added(self, parcel: ttServiceParcel)` on connect and `ttse__on_remove_service_base(self, parcel: ttServiceParcel)` on disconnect. |
| **Automatic Teardown** | Stays alive until explicitly finished or application shutdown. | **Atomically re-verifies zero clients** (`_ttss__finish_if_orphaned`) and shuts down automatically when its last client finishes. |
| **Replacement While Finishing** | Evicted from lookup immediately upon `FINISHING`; new callers get a fresh instance. | Evicted from lookup immediately upon `FINISHING`; new callers never bind to a dying Service. |
| **Typical Use Case** | Global loggers (`GlobalDistiller`), permanent monitors. | Shared hardware buses (I2C/Serial), socket pools, on-demand worker services. |

*(Note: For shared hierarchical state rather than an active hardware/protocol actor, prefer a named `ttStore("name")` with `ttStoreWatch` / `ttStoreCollector` Drops—see Document `60`.)*

---

## 2. Implementing and Consuming a Service (`ttServiceParcel`)

### 2.1 Defining the Service
You declare a Service using `_tt_flavor`. When a client Tonic instantiates the Service class inside `ttse__on_start()` (or another Sparkle):
1. **First Call:** `__init__()` executes once, `ttse__on_start()` is queued once, and `_ttss__on_service_client_added` updates client accounting strictly on the Service's own Catalyst before dispatching `ttse__on_service_base_added(self, parcel: ttServiceParcel)` as an immediate follow-up.
2. **Subsequent Calls:** `__init__()` is skipped, the existing instance is returned immediately, the calling Tonic is atomically bound in `ledger.service_clients`, and `ttse__on_service_base_added(self, parcel)` is queued with that caller's own `args` and `kwargs` (safely copied across Catalyst boundaries!).

**`ttServiceParcel` Attributes & Helpers:**
* **`parcel.client`**: Reference to the connecting or disconnecting client Tonic.
* **`parcel.args` / `parcel.kwargs`**: Positional and keyword arguments passed by that client when calling `MyService(...)` (empty on disconnect). Supports dict lookups directly via `parcel.get("key", default)`, `parcel["key"]`, and `"key" in parcel`.
* **`parcel.client_count`**: Exact count of active clients computed on the Service's own Catalyst thread (100% free of cross-Catalyst out-of-order races).
* **`parcel.is_new_client`**: `True` on the first connection from this client, `False` if the same client calls `MyService()` again.
* **`parcel.is_first` / `parcel.is_last`**: `True` when `client_count == 1` (first active client) or `client_count == 0` (last client disconnected).

```python
from TaskTonic import ttServiceParcel, ttShutdownMode, ttTonic


class SerialPortService(ttTonic):
    _tt_flavor = {
        "name": "RS485_Bus",
        "scope": "SERVICE",
        "catalyst": {
            "name": "SerialBusCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, port="/dev/ttyUSB0", baudrate=115200, **kwargs):
        # Pure Python __init__ — runs ONLY ONCE on first creation
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.client_addresses = {}

    def ttse__on_start(self):
        self.log(f"Opening serial bus on {self.port} at {self.baudrate} baud.")
        self.to_state("online")

    def ttse__on_service_base_added(self, parcel: ttServiceParcel):
        # Runs strictly on SerialBusCatalyst for EVERY connecting client
        slave_addr = parcel.get("slave_addr")
        self.client_addresses[parcel.client.id] = slave_addr
        self.log(
            f"Client registered: {parcel.client.name} (addr={slave_addr}, "
            f"count={parcel.client_count}, first={parcel.is_first})"
        )

    def ttse__on_remove_service_base(self, parcel: ttServiceParcel):
        # Runs automatically whenever a bound client Tonic finishes
        self.client_addresses.pop(parcel.client.id, None)
        self.log(
            f"Client disconnected: {parcel.client.name} "
            f"(remaining={parcel.client_count}, last={parcel.is_last})"
        )

    def ttsc_online__send_frame(self, hex_frame):
        self.log(f"TX -> {hex_frame}")

    def ttse__on_finishing(self):
        self.log(f"All clients finished! Closing serial port {self.port}.")
```

### 2.2 Consuming the Service
Any Tonic can acquire the Service inside `ttse__on_start()` (or any Sparkle) simply by instantiating `SerialPortService(...)`—and pass per-client metadata via `kwargs`, which arrives in `ttse__on_service_base_added(self, parcel)`!

```python
class ModbusSensor(ttTonic):
    def __init__(self, name, slave_addr):
        super().__init__(name=name)
        self.slave_addr = slave_addr
        self.bus = None

    def ttse__on_start(self):
        # Acquires the running 'RS485_Bus' (or creates it if first)
        # and passes slave_addr via ttServiceParcel to ttse__on_service_base_added
        self.bus = SerialPortService(slave_addr=self.slave_addr)
        self.bus.ttsc__send_frame("01 03 00 00 00 02")
```

---

## 3. Atomic Orphaned Service Teardown & Race-Free Replacement

One of the most common bugs in asynchronous systems is the "zombie service" (a background service that hangs at shutdown) or the "orphan ping-pong race" (a new client connects right as the last old client disconnects).

TaskTonic eliminates both through atomic Ledger checks:

1. Suppose `Sensor_A` and `Sensor_B` both instantiate `SerialPortService()`. The Ledger records `service_clients = {Sensor_A.id, Sensor_B.id}`.
2. When `Sensor_A` finishes, `ttLedger.unregister_tonic()` removes `Sensor_A.id` and queues `_ttss__on_service_client_removed(Sensor_A)` on `SerialPortService`, which immediately triggers `ttse__on_remove_service_base(parcel)` (`parcel.client_count == 1`, `parcel.is_last == False`). `SerialPortService` keeps running.
3. When `Sensor_B` finishes, the Ledger queues `_ttss__on_service_client_removed(Sensor_B)` (`parcel.client_count == 0`, `parcel.is_last == True`) followed by `_ttss__finish_if_orphaned()`.
4. On `SerialPortService`'s own Catalyst thread, `_ttss__finish_if_orphaned()` acquires `ledger._lock` and calls `try_mark_service_finishing_if_orphaned()`:
   * If a brand-new `Sensor_C` connected in the meantime, `len(clients) > 0` and teardown is **aborted**—the Service stays alive seamlessly.
   * If `len(clients) == 0`, the Service is **atomically marked `FINISHING` and evicted** from `ledger.services`. Any `Sensor_C` arriving a microsecond later immediately creates a clean fresh instance, and when the old Service finishes unregistering, identity checks ensure it never clobbers the fresh replacement in the Ledger!

---

## 4. Advanced Pattern: Interface Decoupling (Mock vs. Hardware)

Because TaskTonic resolves Services in the `ttLedger` by their **`_tt_flavor["name"]`**, you can define an abstract base class with the Service name, and boot the concrete implementation in your `ttFormula` at startup (or swap it via `distiller.substitute(...)` during tests):

```python
from TaskTonic import ttFormula, ttTonic


# 1. Abstract Service Contract (Defines the shared Service name)
class ThermalPrinterService(ttTonic):
    _tt_flavor = {
        "name": "ReceiptPrinter",
        "scope": "SERVICE",
    }

    def ttsc__print_line(self, text):
        pass


# 2. Concrete Implementation A: Real USB Hardware
class UsbPrinterService(ThermalPrinterService):
    def __init__(self, usb_vendor_id="0x04b8"):
        super().__init__()
        self.vendor_id = usb_vendor_id

    def ttsc__print_line(self, text):
        self.log(f"[USB {self.vendor_id}] Printing: {text}")


# 3. Concrete Implementation B: Virtual Test Printer
class MockPrinterService(ThermalPrinterService):
    def ttsc__print_line(self, text):
        self.log(f"[MOCK PRINTER] {text}", markers=["PRINTED"])


# 4. Consumer Tonic (Only imports and instantiates the base contract!)
class CheckoutTerminal(ttTonic):
    def ttse__on_start(self):
        # Looks up 'ReceiptPrinter' in the Ledger and gets whichever concrete class was booted!
        self.printer = ThermalPrinterService()
        self.printer.ttsc__print_line("Total: EUR 42.50")


# 5. Bind the desired implementation in your Formula
class PosAppFormula(ttFormula):
    def creating_starting_tonics(self):
        # Boot the concrete implementation first (registers 'ReceiptPrinter')
        UsbPrinterService(usb_vendor_id="0x04b8")
        # Now start the consumers
        CheckoutTerminal(name="Checkout_1")
```

---

## 5. Do's, Don'ts & Pitfalls

* **DO acquire Singletons and Services in `ttse__on_start()` (NEVER in `__init__`):** Under the Pure Python `__init__` contract, instantiating another Tonic (including a Singleton or Service) inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`. Acquiring circular peer Singletons (`A` <-> `B`) inside `ttse__on_start()` is 100% safe and deadlock-free.
* **DO use `ttServiceParcel` for per-client arguments:** Remember that `__init__` only runs the *first* time a Service is created—so constructor-level setup (like `baudrate=115200`) belongs on the first creation (or in `creating_starting_tonics()`), while per-client connection arguments (`slave_addr=4`, `port="COM2"`) are delivered to `ttse__on_service_base_added(self, parcel)` for *every* client via `parcel.args` and `parcel.kwargs`.
* **DON'T use `SERVICE` when a component must live forever with 0 clients:** A `SERVICE` shuts down when its bound client count drops to `0`. If a component should stay alive permanently regardless of active consumers, use `"scope": "SINGLETON"` instead.

---

## `File: docs/private_use/OldCoreConcepts/60 - TaskTonic - Active data store.md`

# TaskTonic Store: Reactive Data, Collectors & Processors

<img src="../../assets/tasktonic-store.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Store">

In complex, event-driven applications, sharing state cleanly across decoupled components is a central architectural challenge. While parent and child Tonics communicate naturally through direct Command and Event Sparkles, distant branches of your application—such as a hardware driver deep in an I/O tree, a DSP analyzer, and a dashboard widget in the UI—need a structured, thread-safe data layer without tight coupling or queue flooding.

TaskTonic solves this with the same clean separation it uses for time (`ttTime` vs. `ttTimer*`):
* **`ttStore`:** A pure Python, zero-dependency, thread-safe hierarchical data tree. Pass a `name` (`ttStore("sensordata")`) for a shared named singleton, or omit `name` (`ttStore()`) for a standalone anonymous store (such as `self.ledger.formula`).
* **`ttStoreWatch` & `ttStoreCollector` (`ttDrop`):** Active consumer Drops bound to a Tonic and its Catalyst—just like timers. `ttStoreWatch` handles standard and slow signals; `ttStoreCollector` absorbs high-frequency bursts into a thread-safe ringbuffer and notifies at a controlled pace.
* **`ttStoreProcessor` (`ttTonic`):** An optional processing Tonic (running on any Catalyst) that watches or collects from Store paths, computes derived values, and writes results back to normal Store subpaths.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **`ttStore` (`ttStore("name")` / `ttStore()`):** A *Thread-Safe Flat-Dictionary Tree & Named Singleton (Multiton)* with zero Tonic/Catalyst dependencies and O(1) path lookups.
> * **`StoreNode` (`.at("path")`):** A cached, persistent *Path Cursor / Scoped Sub-Store View* that stays valid across tree mutations.
> * **Hybrid Nodes & Smart Lists (`#` / `.`):** *Composite Value-and-Container Nodes* with auto-incrementing indexed keys.
> * **`Referrals` (`.refer()`):** *Canonical Path Aliases* resolved transparently across cursors, direct lookups, and watchers.
> * **`PickSelection` (`.pick()`):** A *Multi-Path & Collection Selector* supporting wildcards (`*`, `**`), hybrid values (`.`), and atomic batch reads/writes.
> * **`ttStoreWatch` & `ttStoreCollector` (`ttDrop`):** *Consumer-Owned Reactive Drops* executing all timers and cleanup on the subscriber's own Catalyst with frozen **`ttStoreParcel`** snapshots.
> * **`ttStoreProcessor` (`ttTonic`):** A *Store-to-Store Actor* separating pure data transformations from hardware/network I/O producers.

---

## 1. `ttStore`: Named Singletons vs. Anonymous Stores

`ttStore` is not a `ttTonic` and owns no Catalyst thread. It is a pure, lock-protected (`RLock`) data tree marked `_tt_thread_safe = True` so it can be read and written safely from any Catalyst at any time—including inside a Tonic's Pure Python `__init__` for setting up cached `StoreNode` cursors.

| Instantiation | Behavior | Typical Use Case |
| :--- | :--- | :--- |
| **`ttStore("sensordata")`** | **Named Singleton (Multiton).** Returns the exact same shared instance across all Tonics and Catalysts. | Live application state, telemetry, UI state, log streams (e.g., `"sensordata"`, `"ui"`, `"logs"`). |
| **`ttStore()`** | **Anonymous Instance.** Creates a brand-new, isolated store instance. | Static configuration (`self.ledger.formula`), private Tonic state, isolated unit tests. |

Because named stores are independent of client lifecycles, data never vanishes when temporary UI widgets or consumers finish. All named instances are automatically cleared by `ttLedger._reset_framework()` between test runs.

```python
from TaskTonic import ttStore, ttTonic


class MotorMonitor(ttTonic):
    def __init__(self, motor_id: str = "motor#0"):
        super().__init__(name=f"Monitor_{motor_id}")
        # Pure Python + thread-safe StoreNode cursors are safe in __init__
        self.store = ttStore("sensordata")
        self.motor = self.store.at(f"drive/{motor_id}")

    def ttse__on_start(self):
        # Active Drops (Watch / Collector) always start in ttse__on_start()
        region = self.ledger.formula.get("app/region", default="global")
        self.motor["region"] = region
```

---

## 2. Core Data Access & Scoped Sub-Stores (`StoreNode`)

### 2.1 Bracket Syntax (`[]`) vs. `.get()`, `.set()`, and `.update()`
Both `ttStore` and `StoreNode` support Python bracket syntax as well as explicit methods. Reading a missing path safely returns `None` instead of raising a `KeyError`.

* **`.set(...)`** writes values and creates any missing paths along the way.
* **`.update(...)`** writes values **only** to paths that already exist in the Store, silently ignoring unknown paths.

```python
store = ttStore("app")

# 1. Bracket syntax for quick reads and writes
store["machine/metrics/temperature"] = 22.5
current_temp = store["machine/metrics/temperature"]

# 2. .get() with a fallback default value
speed = store.get("machine/metrics/speed", default=60)

# 3. .set() for single values, dicts, or pair tuples (atomic batch)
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

### 2.2 Live Cursors (`StoreNode` via `.at()`) as Scoped Sub-Stores
A `StoreNode` returned by `.at("path")` is cached by the Store and **remains valid across the entire lifetime of your component**, even as branches and list items are added, updated, or removed. Bind `self.settings = ttStore("ui").at("settings")` once and work strictly relative to `self.settings` afterwards.

```python
class DisplayTonic(ttTonic):
    def __init__(self):
        super().__init__(name="Display")
        self.settings = ttStore("ui").at("settings")

    def ttse__on_start(self):
        self.settings["theme"] = "dark"
        self.settings["opacity"] = 0.95

        opacity_node = self.settings.at("opacity")
        current_opacity = opacity_node.get()
        opacity_node.set(0.9)
        self.log(f"Display opacity was {current_opacity}")
```

---

## 3. Hybrid Nodes & Smart Lists (`#`, `.`, `.append()`, `.extend()`)

Every path in `ttStore` is a **Hybrid Node**: it can simultaneously hold its own direct value (addressed with `"."`) **and** contain child sub-paths. Dynamic collections use **Smart Lists** with indexed keys (`#0`, `#1`, or `<prefix>#0`, `<prefix>#1`) sorted in natural numeric order:

* **Auto-Increment (`#`):** Creates the next numeric index under the branch.
* **Sticky Index (`.`):** Targets the most recently created `#` index under that cursor.
* **Explicit Methods (`.append()` & `.extend()`):** Programmatically create indexed children and return the new `StoreNode`.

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

---

## 4. Tree Navigation & Path Referrals (`.refer()`)

### 4.1 Navigating with `StoreNode`
* **`.path` / `.key` / `.parent` / `.list_root`**: Alias path string, final key segment, parent cursor, and nearest enclosing `#N` list-item ancestor.
* **`.children_keys(prefix=None)` / `.children(prefix=None)`**: Naturally sorted child keys or `StoreNode` cursors (`lamp#2` before `lamp#10`).
* **`.remove(subpath=None)` / `.pop(subpath=None, default=None)`**: Atomically deletes (or pops) a node and its descendants, and notifies watchers with `val=None`.

### 4.2 Path Referrals (`.refer()`)
Bridge canonical hardware trees (`devices/zigbee/lamp#0`) to functional names (`rooms/kitchen/main_light`) using `.refer()`. Referrals resolve transparently for reads, writes, `dict()`/`dumps()`, and watchers, while rejecting circular referrals with a `ValueError`.

```python
store = ttStore("home")
store["devices/zigbee/lamp#0/brightness"] = 0

kitchen_light = store.at("rooms/kitchen/main_light").refer("devices/zigbee/lamp#0")
kitchen_light["brightness"] = 85
assert store["rooms/kitchen/main_light/brightness"] == 85
```

---

## 5. `PickSelection`: Multi-Path Queries & Batch Writes

Calling `store.pick(...)` or `node.pick(...)` creates a **`PickSelection`**. It automatically distinguishes single-node picks from dynamic collections and supports:
* **Fixed subpaths:** `node.pick("api/on", "api/brightness")`
* **Hybrid direct value:** `"."` (e.g., `motor.pick(".", "rpm", "temp")`)
* **Wildcards:** `"*"` (direct children) and `"**"` (recursive deep scan, e.g., `store.pick("**/ui/**")`)
* **Prefix filtering:** `lights.pick("api/on", prefix="lamp")`
* **Keyword aliases:** `store.pick(room="sensors/room#0/temp", outside="sensors/outdoor/temp")`

```python
lights = ttStore("home").at("devices/lights")

# Write 'on' and 'brightness' under 'api' for every lamp in one atomic batch
lights.pick("api").set((
    ("on", True),
    ("brightness", 80),
))

# Extract a snapshot across all lamps with fallback defaults for missing fields
snapshot = lights.pick("api/on", "api/color").get(
    default={"api/color": "white"},
)

# Extract aliased values from arbitrary branches
summary = ttStore("home").pick(
    room_temp="sensors/room#0/temp",
    outside_temp="sensors/outdoor/temp",
).get(default=0.0)
```

---

## 6. Reactive Watching: `ttStoreWatch` (Standard & Slow Signals)

Just as `ttTimer*` is a `ttDrop` connecting a Tonic to **time**, **`ttStoreWatch`** is a `ttDrop` connecting a Tonic to **data**. It accepts either a `StoreNode` or a `PickSelection`, runs entirely under the consumer Tonic's ownership, and automatically detaches itself when the Tonic calls `finish()`.

### 6.1 Callback Auto-Routing & Control
When you pass `name="rpm_tick"`, TaskTonic resolves the target Event Sparkle on the calling Tonic in **most-specific-first** order:
1. `ttse__on_store_rpm_tick`
2. `ttse__on_rpm_tick`
3. `ttse__on_store`

You can also pass an explicit bound Sparkle via `on_trigger=self.ttse__custom_handler`. Like timers, all handlers work with state-specific routing (`ttse_ACTIVE__on_store_rpm_tick`) and FastCall parcel arity (`(self)`, `(self, parcel)`, or `(self, parcel=None)`), and every Drop supports `.pause()`, `.resume()`, `.remove()`, and `.read()`.

### 6.2 Independent Axes: `pulse`, `filter`, `edge_only`, `trigger_now` & `mode`
* **`pulse=False` *(default)* vs. `pulse=True`:** When `False`, writing the same value again is ignored. Set `pulse=True` for event/button paths where repeated identical writes must always fire.
* **`filter=...`:** Restricts notifications to matching values. Supports:
  * Exact value: `filter=True`
  * Declarative operator tuple (same syntax as `ttDistillerScenario`): `filter=(">=", 5.0)`, `filter=("between", 10.0, 20.0)`, `filter=("in", ["ERROR", "FAULT"])`
  * Custom trigger object: `filter=RangeTrigger(max_val=95.0, hysteresis=3.0, edge_only=True)`
  * Callable: `filter=lambda val: val > 5.0`
* **`edge_only=True`:** Fires only on the transition from non-matching to matching (prevents repeated alarms on `5.1`, `5.2`, `5.3`).
* **`delta=float`:** Fires numeric changes only when `abs(new_val - last_notified) >= delta`.
* **`recursive=True` & `exclude=[...]`:** Watches an entire subtree while excluding noisy branches.
* **`ignore_source="id"`:** Ignores writes originating from `with store.source("id"):`.
* **`trigger_now=True`:** Immediately queues an initial `ttStoreParcel` (`reason="init"`) with the current Store value so UI components initialize cleanly without duplicate startup code. (If a `filter` is active, it only fires if the current value matches the filter.)
* **`mode="stale"` + `interval=sec`:** Watchdog mode—fires a notification if **no** write arrives within `interval` seconds.

```python
from TaskTonic import RangeTrigger, ttStore, ttStoreParcel, ttStoreWatch, ttTonic


class BoilerGuard(ttTonic):
    def __init__(self):
        super().__init__(name="BoilerGuard")
        self.store = ttStore("boiler")

    def ttse__on_start(self):
        # 1. Event / pulse mode: fires on every write, even identical values
        ttStoreWatch(self.store.at("ui/btn_reset"), name="reset_btn", pulse=True)

        # 2. Value filter + initial sync for UI settings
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

        # 5. Watchdog / stale detection on heartbeat
        ttStoreWatch(
            self.store.at("sensors/heartbeat"),
            name="sensor_lost",
            mode="stale",
            interval=3.0,
        )

        # 6. Watching a PickSelection across a dynamic collection
        ttStoreWatch(
            self.store.at("lamps").pick("api/on", "api/brightness", prefix="lamp"),
            name="lamp_update",
        )

    def ttse__on_store_reset_btn(self):
        self.log("Reset button pressed!")

    def ttse__on_store_ui_settings(self, parcel: ttStoreParcel):
        self.log(f"UI setting {parcel.subpath} = {parcel.val} (reason={parcel.reason})")

    def ttse__on_store_high_pressure(self, parcel: ttStoreParcel):
        self.log(f"High pressure alarm: {parcel.val} bar", markers=["ALARM"])

    def ttse__on_store_overheat(self, parcel: ttStoreParcel):
        self.log(f"Boiler overheat: {parcel.val}C")

    def ttse__on_store_sensor_lost(self, parcel: ttStoreParcel):
        self.log(f"No sensor heartbeat for {parcel.dt:.1f}s")

    def ttse__on_store_lamp_update(self, parcel: ttStoreParcel):
        self.log(f"Lamp {parcel.path}: on={parcel['api/on']}, bri={parcel['api/brightness']}")
```

---

## 7. High-Speed Signals: `ttStoreCollector`

When a sensor, ADC, or network stream produces thousands of writes per second, queuing a Sparkle per write would flood the consumer's Catalyst queue. **`ttStoreCollector`** separates **full-speed ingestion** from **controlled-rate notification**:

* **Ingest (writer thread, O(1)):** Appends incoming scalars or dicts directly into a lock-protected ringbuffer (`deque(maxlen=maxlen)`). In `periodic` mode, the writer thread never even touches the consumer's Catalyst queue.
* **Notify (consumer Catalyst):** Local timer Drops on the consumer's Catalyst wake your Tonic at the configured cadence and deliver a frozen `ttStoreParcel` snapshot. Because all timers live on the consumer's Catalyst, virtual time (`ttTime.fast_forward`) in `ttDistillerScenario` works identically across all modes.

### 7.1 Delivery Modes & Buffer Controls

| Parameter | Options / Meaning |
| :--- | :--- |
| **`mode="periodic"`** + `interval=sec` | Fires on a fixed local timer cadence (`only_if_changed=True` skips idle ticks). Ideal for oscilloscopes, gauges, and PID loops. |
| **`mode="throttle"`** + `interval=sec` | Leading + trailing edge cooldown. First write notifies immediately; burst writes coalesce into one trailing batch. |
| **`mode="debounce"`** + `interval=sec` | Fires only after `interval` seconds of silence (no new writes). |
| **`mode="batch"`** + `batch_size=N` | Fires every `N` new samples (combine with `max_wait=sec` to flush partial batches during quiet periods). |
| **`maxlen=N` *(or `None`)*** | Ringbuffer capacity (`None` for unbounded). Tracks `parcel.dropped` whenever older items are evicted before being read. |
| **`drain=False` *(default)* / `True`** | When `False`, keeps a sliding window (`history()` stays populated, ideal for overlapping FFT or pre-trigger scopes). When `True`, clears delivered items on every notify (ideal for lossless log streams). |
| **`high_watermark=M`** | Triggers an immediate early flush (`reason="watermark"`) when buffered items reach `M`, enabling backpressure before `maxlen` overflows. |
| **`filter=...` & `filter_ingest=False`** | By default, all raw values enter the ringbuffer at full speed while `filter` gates notifications—giving you **pre-trigger history** for free. Set `filter_ingest=True` to buffer only matching values. |
| **`.read(drain=False)`** | Synchronously pulls a current `ttStoreParcel` snapshot on demand (e.g., flushing the final tail inside `ttse__on_finishing()`). |

### 7.2 Example: High-Speed Telemetry, Pre-Trigger Faults & Lossless UI Logs

```python
from TaskTonic import ttStore, ttStoreCollector, ttStoreParcel, ttTonic


class TelemetryAndLogDashboard(ttTonic):
    def __init__(self):
        super().__init__(name="TelemetryDashboard")
        self.daq = ttStore("daq")
        self.logs = ttStore("logs")

    def ttse__on_start(self):
        motor = self.daq.at("drive/motor#0")

        # 1. Oscilloscope / live gauge: 30 FPS periodic pull, sliding 1024-sample window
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

        # 2. Pre-trigger fault recorder: full-speed dict snapshots via pick(),
        #    notifies only when temp >= 85.0 with the 25 preceding snapshots intact
        self.fault_col = ttStoreCollector(
            motor.pick("rpm", "current", "temp"),
            name="motor_fault",
            maxlen=25,
            filter=lambda snap: (snap.get("temp") or 0.0) >= 85.0,
            edge_only=True,
        )

        # 3. Lossless burst log stream for UI: keeps identical lines (pulse=True),
        #    coalesces bursts into 100ms UI batches, and drains every delivered batch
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
            self.log(f"UI buffer dropped {parcel.dropped} lines; fetch gap from storage")
        lines = [str(item) for item in parcel.samples]
        self.log(f"Appended {len(lines)} lines to UI in one batch")

    def ttse__on_finishing(self):
        # Drain any remaining buffered entries cleanly before shutdown
        final_batch = self.log_col.read(drain=True)
        if final_batch.count > 0:
            self.log(f"Flushed final {final_batch.count} lines during shutdown")
```

---

## 8. Event Payload Reference (`ttStoreParcel`)

Both `ttStoreWatch` and `ttStoreCollector` deliver a single, frozen, `__slots__`-backed **`ttStoreParcel`** (subclass of `ttParcel`). Because all fields and sample tuples are snapshotted at notification time, concurrent high-speed writes can never mutate a parcel while your Sparkle is inspecting it.

* **Current & Reference Values:**
  * `parcel.val` *(aliases: `parcel.parcel`, `parcel.payload`)*: Latest value (scalar or `pick()` dict) at notification time.
  * `parcel.prev` *(alias: `parcel.old`)*: Value immediately preceding `parcel.val`.
  * `parcel.prev_notified`: Value at the **previous** notification moment (`None` on the very first notification).
  * `parcel.delta_since_notify`: `parcel.val - parcel.prev_notified` for numeric values, else `None`.
* **New Batch & Sliding History:**
  * `parcel.samples` (`tuple`): All new values received since the previous notification (`(val,)` for single updates).
  * `parcel.count` (`int`): Number of new updates since the previous notification.
  * `parcel.dropped` (`int`): Number of items evicted by `maxlen` since the previous notification (`0` if lossless).
  * `parcel.history(n=None) -> list`: Frozen list of up to the last `n` values from the ringbuffer up to this notification.
  * `parcel.get_back(steps: int)`: Look `steps` updates back (`0` = `val`, `1` = `prev`, `None` if out of range).
* **On-Demand Statistics:**
  * `parcel.avg(window=None)`, `parcel.min(window=None)`, `parcel.max(window=None)`, `parcel.sum(window=None)`: Computed over `parcel.samples` by default, or over the last `window` entries of the ringbuffer.
* **Timing & Context Metadata:**
  * `parcel.timestamp`, `parcel.prev_notified_at`, `parcel.dt` (`timestamp - prev_notified_at`).
  * `parcel.path`, `parcel.subpath`, `parcel.key`, `parcel.trigger_path`, `parcel.trigger_key`, `parcel.node`, `parcel.list_root`.
  * `parcel.source`: Source tag from `store.source(...)` / `store.group(source_id=...)`.
  * `parcel.reason`: Trigger reason (`"change"`, `"pulse"`, `"periodic"`, `"throttle"`, `"debounce"`, `"batch"`, `"watermark"`, `"stale"`, `"init"`, `"read"`).
* **Container Helpers:** `parcel["key"]` and `"key" in parcel` when `parcel.val` is a dict snapshot; `len(parcel)` and `iter(parcel)` over `parcel.samples`.

---

## 9. Separating I/O Producers from `ttStoreProcessor` & Atomic Grouping

### 9.1 Producers vs. Processors
Keep hardware/network I/O strictly separate from data processing:
1. **Producer / Driver (`ttTonic`):** Talks to sockets, serial buses, or ADC hardware and writes raw readings to an input path (e.g., `io/adc/ch0` or `io/ip/sensor_1`).
2. **Processor (`ttStoreProcessor(ttTonic)`):** Knows nothing about hardware or sockets. It reads from one or more Store paths via `ttStoreWatch`/`ttStoreCollector`, transforms the data (averaging, FFT, unit conversion, scaling), and writes derived results back to a normal Store subpath via `self.write_store(dst_node, result)`.

`ttStoreProcessor` automatically wraps `self.write_store(...)` in `with store.source(self.name):` to prevent feedback loops, supports `crucial=True`, and can run on any dedicated background Catalyst via `_tt_flavor["catalyst"]` or `catalyst=...`.

```python
from TaskTonic import (
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreProcessor,
)


# Pattern A: Stateful or heavy processor (e.g., 50% overlapping FFT on a DSP Catalyst)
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
        # Fires every 512 new samples while maintaining a 1024-sample sliding window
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


# Pattern B: One-liner processor for simple derived paths (inside a Tonic's ttse__on_start)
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

### 9.2 Atomic Grouping (`group()`) & Loop Prevention (`source()`)
* **`with store.group(source_id=None, notify=True):`** Coalesces all writes inside the block so each matching watcher receives a single notification upon exiting the block. Pass `notify=False` to mutate state silently.
* **`with store.source("ui_slider"):`** Shorthand for `group(source_id="ui_slider")`. Combine with `ignore_source="ui_slider"` on `ttStoreWatch` / `ttStoreCollector` to prevent bidirectional UI feedback loops.

```python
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

    def ttsc__user_moved_slider(self, new_val):
        with self.store.source("ui_slider"):
            self.vol.set(new_val)

    def ttse__on_store_external_volume(self, parcel: ttStoreParcel):
        self.log(f"External volume change -> update slider to {parcel.val}")
```

---

## 10. Do's, Don'ts & Best Practices

* **DO create `StoreNode` cursors in `__init__`, and `ttStoreWatch`/`ttStoreCollector` in `ttse__on_start()`:** Because `ttStore` is pure thread-safe Python, `self.motor = ttStore("daq").at("drive/motor#0")` is safe in `__init__`. Active Drops must always be created in `ttse__on_start()`, just like `ttTimer*`.
* **DO use `ttStoreCollector` for high-frequency data and lossless bursts:** Keep `ttStore` holding only the latest entry on a stream path (`logs/live_stream`), and attach a `drain=True` collector on a dedicated `StorageCatalyst` to batch-write to SQLite/disk without ever blocking I/O or UI Catalysts.
* **DO pass read-only chunks for ultra-high-rate (> 5 kHz) ADC/DMA streams:** Store immutable `bytes` or read-only NumPy arrays (`arr.setflags(write=False)`) so `_safe_copy` transfers blocks across Catalysts with zero copy overhead.
* **DO use `@StoreName[path]` in `ttDistillerScenario`:** Both static `ledger.formula` and any named `ttStore("sensordata")` work directly in `check`, `dassert`, and `alter_param` (e.g., `dassert=("@sensordata[drive/motor#0/power]", 60.0)`).
* **DON'T mutate stored mutable objects in place:** Mutating a `dict` or `list` leaf in place (`my_dict["a"] = 2`) bypasses `ttStore` change detection. Model structured data as Store subpaths (`node["a"] = 2`) or reassign the path.
* **DON'T do blocking disk or database writes inside `ttStore` or a UI Catalyst:** Always fan out to a `StorageCatalyst` Tonic with a `mode="batch", drain=True` collector and flush the tail in `ttse__on_finishing()` using `col.read(drain=True)`.

---

## 11. Complete Store API Reference

### 11.1 `ttStore` (Pure Thread-Safe Core & Named Singleton)

| Method / Operator | Description |
| :--- | :--- |
| `ttStore(name=None)` | Returns named singleton for `name`, or a new anonymous store when `name is None`. |
| `ttStore.get_instance(name) -> ttStore \| None` | Looks up an existing named store without creating one. |
| `ttStore.get_all_names() -> list[str]` | Returns sorted list of all active named stores. |
| `ttStore.reset_all()` | Clears all named singletons (called automatically by `ttLedger._reset_framework()`). |
| `at(path="") -> StoreNode` | Returns the cached `StoreNode` cursor for `path`. |
| `pick(*subpaths, prefix=None, **aliases) -> PickSelection` | Creates a `PickSelection` rooted at the Store root. |
| `get(path="", default=None) -> Any` | Thread-safe O(1) read of `path` (or root value when empty or `"."`). |
| `set(path_or_data, value=..., notify=True) -> StoreNode` | Writes a value, dict, or `(path, value)` batch from root, creating missing paths. |
| `update(path_or_data, value=..., notify=True) -> StoreNode` | Writes values from root **only** to paths that already exist. |
| `store[path]` / `store[path] = val` / `del store[path]` / `path in store` | Bracket read, write, removal, and existence check (referral-aware). |
| `dict(path="")` / `dump(path="")` / `dumps(path="")` | Subtree dict, naturally sorted `(rel_path, value)` list, and formatted text dump. |
| `group(source_id=None, notify=True)` / `source(source_id)` | Atomic event batching and origin tagging context managers. |

### 11.2 `StoreNode` & `PickSelection`

| Class & Member | Description |
| :--- | :--- |
| `StoreNode.path` / `.key` / `.parent` / `.list_root` | Alias path, final segment, parent cursor, and nearest `#N` list-item ancestor. |
| `StoreNode.at(subpath)` / `.refer(target)` / `.pick(...)` | Relative navigation, canonical path aliasing, and multi-path selection. |
| `StoreNode.get(...)` / `.set(...)` / `.update(...)` | Scoped relative reads and writes (supports `#` and `.` Smart List syntax). |
| `StoreNode.append(prefix=None, value=...)` / `.extend(list, prefix=None)` | Auto-incrementing indexed child creation. |
| `StoreNode.children_keys(prefix=None)` / `.children(prefix=None)` | Naturally sorted child keys and `StoreNode` iterators. |
| `StoreNode.remove(subpath=None)` / `.pop(subpath=None, default=None)` | Atomic removal / pop with `val=None` notifications. |
| `PickSelection.get(default=...)` / `.set(val, notify=True)` / `.update(val, notify=True)` | Snapshot extraction and batch writes across fixed paths, wildcards (`*`, `**`), and collections. |

### 11.3 `ttStoreWatch`, `ttStoreCollector`, `ttStoreProcessor` & Triggers

| Class / Method | Description |
| :--- | :--- |
| `ttStoreWatch(target, name=None, on_trigger=None, *, pulse=False, delta=None, filter=..., edge_only=False, recursive=False, exclude=None, ignore_source=None, trigger_now=False, mode="immediate", interval=0.0, default=...)` | Consumer-owned `ttDrop` for standard signals, `pulse=True` events, value filters, and `mode="stale"` watchdogs. Accepts `StoreNode` or `PickSelection`. |
| `ttStoreCollector(target, name=None, on_trigger=None, *, mode="periodic", interval=0.0, batch_size=None, max_wait=None, maxlen=100, drain=False, high_watermark=None, only_if_changed=False, pulse=False, delta=None, filter=..., filter_ingest=False, edge_only=False, recursive=False, exclude=None, ignore_source=None, trigger_now=False, default=...)` | Consumer-owned `ttDrop` with ringbuffer and controlled-rate notifications (`periodic`, `throttle`, `debounce`, `batch`, `immediate`). Accepts `StoreNode` or `PickSelection`. |
| `Drop.pause()` / `.resume()` / `.remove()` / `.read(drain=False)` | Fluent lifecycle control and synchronous on-demand `ttStoreParcel` snapshot pull. |
| `ttStoreProcessor(source=None, target=None, func=None, name=None, catalyst=None, crucial=False, mode="immediate", **drop_kwargs)` | Base `ttTonic` for Store-to-Store transformations (usable as subclass with `self.write_store(dst, val)` or as a one-liner). |
| `ttTrigger` / `RangeTrigger(min_val=None, max_val=None, hysteresis=0.0, edge_only=True)` | Base trigger class (`SKIP` sentinel, `process(parcel)`) and thread-safe hysteresis guard. |

---

## `File: docs/private_use/OldCoreConcepts/70 - TaskTonic - Understanding the ttCatalyst.md`

# The Engine of TaskTonic: Understanding the `ttCatalyst`

<img src="../../assets/tasktonic-catalyst.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Catalyst">

If a `ttTonic` is a specialized recipe of logic and states, the **`ttCatalyst`** is the engine that makes it fizz. Its primary responsibility is to drive execution by pulling Sparkles from its queue, evaluating time-bound Drops, and executing each bubble atomically on its dedicated thread.

To get the most out of TaskTonic—especially when combining fast UI or I/O loops with heavy background calculations—you need to understand how Catalysts operate, how their shutdown modes work, and how to assign a Tonic its own dedicated Catalyst.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **Catalyst (`ttCatalyst`):** A standalone, thread-safe (`_tt_thread_safe = True`) *Event-Loop Scheduler & Thread Runner* operating on a lock-free MPSC (Multi-Producer, Single-Consumer) `collections.deque`.
> * **`MainCatalyst`:** The primary *Foreground Event Loop* running on the main OS thread.
> * **Worker Catalyst:** A *Dedicated Background Thread Loop* spawned declaratively via `_tt_flavor["catalyst"]`.
> * **Shutdown Modes (`ttShutdownMode`):** *Lifecycle Depletion Policies* (`DEPLETING`, `AMBIENT`, `SUSTAINED`) controlling when an engine thread terminates.
> * **Modular Extension Hooks:** Subclass hooks (`wake`, `_pump_once`, `_wait_for_work`, `_poll_io`, `_on_loop_exit`) for GUI (`PySide6`/`Tkinter`) and OS-level `selectors` I/O Catalysts.

## 1. How the Catalyst Engine Works

Unlike application logic classes, `ttCatalyst` is a pure, lightweight execution engine. Every TaskTonic application has at least one Catalyst named **`MainCatalyst`**, which runs on the main Python thread when you call `formula.sparkle()`.

Inside its `_execution_loop()`, a Catalyst repeats a tight, zero-CPU-waste cycle powered by `_pump_once()` and `_wait_for_work()`:
1. **Evaluate Expired Drops:** Checks its sorted list of active `ttDrop`s (timers, Store watchers/collectors). Any Drop whose `trigger_at <= now()` is processed immediately.
2. **Execute Next Sparkle:** Pops the leftmost work order from its `deque` and executes the Sparkle inside an isolated `ttContext` execution scope, followed by `_poll_io()` if overridden.
3. **Stage Follow-Ups:** If the Sparkle triggered a state transition (`to_state()`) or service client update, the Catalyst immediately pushes the staged follow-ups (`on_exit`, `_ttss__set_layer_state`, `on_enter`) to the **front** of the deque so they run before any other queued work.
4. **Clear-Check-Wait Sleep (`_wait_for_work`):** When the queue is empty, the Catalyst clears `_wake_event`, re-reads the next Drop deadline and depletion flags to prevent lost wake-ups, and sleeps on `_wake_event.wait(timeout)`, consuming **0% CPU** until a timer expires or another thread pushes a Sparkle.

---

## 2. Catalyst Shutdown Modes (`ttShutdownMode`)

How does a Catalyst know when its job is done and its thread can exit? You control this via `ttShutdownMode`:

| Mode | Behavior | Typical Use Case |
| :--- | :--- | :--- |
| **`ttShutdownMode.DEPLETING`** *(Default)* | Atomically drains its remaining queue and Drops, retires itself from `ttLedger`, and exits as soon as all Tonics registered on it have finished. If a new Tonic requests the same Catalyst name right during depletion, TaskTonic safely creates a fresh Catalyst thread (zero stranded Tonics). | `MainCatalyst` and task-specific worker Catalysts that should exit cleanly when work completes. |
| **`ttShutdownMode.AMBIENT`** | Runs as a background daemon supporting the application. Stays alive until its parent Catalyst explicitly drains it during application teardown. | Background infrastructure like `DistillerCatalyst` (which keeps printing logs until the very end). |
| **`ttShutdownMode.SUSTAINED`** | Remains alive indefinitely even when 0 Tonics are currently attached to it, waiting for future Tonics or commands until `stop()` is called. | Long-lived worker pools or persistent listener threads. |

---

## 3. Giving a Tonic Its Own Catalyst (Heavy Processing)

By default, when Tonic A creates Tonic B, Tonic B inherits Tonic A's Catalyst. They share the same thread and queue, which means zero thread-crossing overhead.

However, what if you need to run a heavy, CPU-bound calculation (like a large NumPy matrix operation, image processing, or synchronous file compression) that takes 500ms? If you run that on `MainCatalyst`, every other Tonic on the main thread waits for 500ms.

### The Solution: Declarative Worker Catalysts
In TaskTonic, you don't write `threading.Thread` boilerplate. You simply declare a `"catalyst"` in your worker Tonic's `_tt_flavor`!

When the worker Tonic is instantiated:
1. TaskTonic atomically looks up or creates the named `ttCatalyst` in `ttLedger` (`get_or_create_catalyst`).
2. If it isn't running yet, it starts its background daemon thread automatically.
3. All Sparkles called on that worker Tonic (and any child infusions it creates) execute on that dedicated background thread.

```python
from TaskTonic import ttFormula, ttShutdownMode, ttTonic


class HeavyMathWorker(ttTonic):
    # Spin up (or attach to) a dedicated background Catalyst thread!
    _tt_flavor = {
        "catalyst": {
            "name": "MathWorkerCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def ttsc__crunch_matrix(self, matrix_size):
        self.log(f"Crunching {matrix_size}x{matrix_size} matrix on thread '{self.catalyst.name}'...")

        # Simulate heavy CPU-bound work (blocks ONLY MathWorkerCatalyst, NOT MainCatalyst!)
        total = sum(i * i for i in range(matrix_size * 1000))

        # Send the result safely back to our parent on MainCatalyst
        if self._tt_parent:
            self._tt_parent.ttse__on_math_done(total)

        # We are done! Finishing this Tonic automatically depletes and stops MathWorkerCatalyst.
        self.finish()


class MainController(ttTonic):
    def ttse__on_start(self):
        self.log("Spawning heavy worker...")
        self.worker = HeavyMathWorker(name="MatrixCruncher")
        self.worker.ttsc__crunch_matrix(500)
        self.log("MainCatalyst is completely free to handle UI and timers while worker crunches!")

    def ttse__on_math_done(self, result):
        self.log(f"Received result from worker thread: {result}")
        self.finish()


class CruncherApp(ttFormula):
    def creating_starting_tonics(self):
        MainController(name="Controller")


if __name__ == "__main__":
    CruncherApp.brew().sparkle()
```

---

## 4. Trade-Offs: When to Use Multiple Catalysts

**Why use a separate Catalyst:**
* **Responsiveness Isolation:** Keeps `MainCatalyst` (UI, fast state machines, watchdogs) responsive while another Catalyst crunches CPU-heavy C-bound work (NumPy/OpenCV) or waits on blocking I/O.

**Why you shouldn't give *every* Tonic its own Catalyst:**
* **Cross-Thread Safe-Copy Overhead:** Whenever a Tonic on Catalyst A instantiates or calls a Sparkle on a Tonic on Catalyst B, TaskTonic guarantees thread safety by running `_safe_copy()` on `args` and `kwargs` (deep-copying mutable `dict`, `list`, `set`, and `tuple` containers while passing primitives, `ttTonic` references, and `_tt_thread_safe = True` objects by reference). While completely safe, copying large mutable dicts across threads is slower than passing references within the same Catalyst.
* **Zero-Copy Giant Datasets (NumPy / `memoryview` / `ttStore`):** `_safe_copy()` intentionally skips copying read-only `memoryview` objects and read-only NumPy arrays (`arr.setflags(write=False)`). For shared high-speed telemetry or large immutable chunks, pass read-only buffers or publish them through a named `ttStore("daq")` with a `ttStoreCollector` Drop.
* **The Chunking Alternative (Iterators):** If you want a pure-Python calculation to be *cancellable* mid-flight without spawning extra threads, prefer the Chunked Iterator pattern (Document `20`).

---

## 5. Do's, Don'ts & Pitfalls

* **Best Practice — Group by Subsystem:** Assign a separate Catalyst to the *root* Tonic of a heavy subsystem or Service. All child infusions created by that Tonic automatically inherit its Catalyst and communicate with each other with zero copy penalty.
* **DO use `self.catalyst.is_current_thread()`** if you build custom infrastructure or Catalyst adapters that need to check thread affinity.
* **DON'T call `catalyst.stop()` manually from inside a Sparkle:** Finish your Tonics via `self.finish()` and let `ttShutdownMode.DEPLETING` (or `ttFormula`) drain the Catalyst cleanly.

---

## 6. Custom Catalyst Subclasses (GUI & OS Selector Loops)

Because `ttCatalyst` exposes clean, modular extension points, specialized event loops plug into `_tt_flavor["catalyst"]["type"]` without rewriting scheduling logic:

| Extension Method | Default Behavior | Used By Custom Catalysts |
| :--- | :--- | :--- |
| **`wake()`** | Sets `_wake_event`. | Qt (`postEvent` to `QApplication`), Tkinter, or Selector (`send(b"\x01")` to wake-up socket pair). |
| **`_pump_once()`** | Runs one non-blocking Drop or Sparkle step (`"busy" \| "idle" \| "yield" \| "stop"`). | GUI Catalysts invoke `_pump_once()` directly inside their native timer/event callback. |
| **`_wait_for_work()`** | Clear-Check-Wait sleep on `_wake_event`. | Selector Catalysts replace this with `selector.select(timeout=self._get_next_drop_timeout())`. |
| **`_poll_io()`** | No-op. | Selector Catalysts perform a non-blocking `selector.select(0.0)` between busy Sparkles to prevent I/O starvation. |
| **`_on_loop_exit()`** | No-op. | Releases OS sockets, selectors, or GUI handles once the Catalyst exits permanently. |

---

## `File: docs/private_use/OldCoreConcepts/90 - TaskTonic - Testing in the ttDistiller.md`

# Testing & Logging: Mastering the `ttDistiller`

<img src="../../assets/tasktonic-distiller.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Distiller">

Testing concurrent, event-driven software is notoriously painful. In standard multi-threaded or `asyncio` projects, you are at the mercy of the OS scheduler: a test passes 99 times in your IDE and fails on the 100th run in CI because a timer or thread woke up two milliseconds late. Even worse, testing a 30-second timeout normally forces your test suite to sit idle for 30 real seconds.

TaskTonic eliminates these headaches with the **`ttDistiller`**, **`ttTime`** (Virtual Time), **`ttDistillerScenario`**, **`ttDistillerTraceDoc`**, and **`ttPlacebo`**. Together, they turn multi-threaded, time-dependent applications into 100% deterministic, millisecond-fast test scenarios—without polluting production code with test hooks or slowing down Catalysts with global synchronization barriers.

<br clear="left"/>

---

> **From Tonic to Tech**
> * **`ttFormula.brew()` (`_bootstrap_environment`):** A *Two-Phase Environment Bootstrapper* that initializes virtual time, `ttLedger` (with its static `ttStore` formula), `MainCatalyst`, and `GlobalDistiller` before any Tonic or Drop is allocated.
> * **`ttDistiller` & `ttScreenPrinter`:** An *Asynchronous Telemetry Collector & ANSI Trace Formatter* running on an isolated `AMBIENT` Catalyst (`DistillerCatalyst`) with contagious `force_stealth` isolation.
> * **Log Modes (`OFF`, `QUIET`, `FULL`, `STEALTH`):** *Zero-Overhead to Full-Telemetry Dispatchers* bound directly to specialized `_tt_fizz` execution methods at instantiation time.
> * **`_tt_fizz_distilling`:** An *In-Place Contract Evaluator* that executes Sparkles and evaluates scenario assertions (`dassert`) and filters (`check`) atomically on the active Catalyst thread without stop-the-world barriers.
> * **Late-Bound Path Resolver (`@Tonic` / `@Store`, `.attr`, `[key]`):** A *Unified Reflection & Indexing Engine* shared by `check`, `dassert`, and `alter_param`, protected by automatic cross-catalyst safety checks (`_tt_thread_safe`).
> * **`ttPlacebo` & `substitute()`:** A *Dynamic Actor Test Double / Spy & Stub* injected transparently at allocation time (`__new__`) that blocks all production code (including production lifecycle hooks) on the substituted class while keeping framework supervision and Service auto-teardown intact.

---

## 1. Configuring the Distiller & Tonic Log Modes

In TaskTonic v0.3, the entire logging and testing infrastructure is configured declaratively inside `creating_formula()` of your `ttFormula` (or overridden via keyword arguments such as `distiller="testing"` and `real_time=False`). Because `ttFormula._bootstrap_environment()` runs before the Formula is initialized as a `ttTonic`, the clock, ledger, and distiller are active *before* the first Tonic is created.

```python
class MyAppFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",             # "off" | "logging" | "testing"
            "tasktonic/distiller/real_time": False,       # False = Virtual Time, True = Wall Clock
            "tasktonic/distiller/output": "screen_text",  # "none" | "screen_text" | "screen_dump"
            "tasktonic/distiller/log_default": "OFF",     # "OFF" | "QUIET" | "FULL" | "STEALTH"
            "tasktonic/distiller/slow_sparkle_sec": 0.3,  # Highlight sparkles slower than 300ms
        }
```

### 1.1 The Three Distiller Modes (`tasktonic/distiller`)

| Mode | Clock Default | Tonic Log Mode Resolution | Fizz Engine Used | When to Use |
| :--- | :--- | :--- | :--- | :--- |
| **`"off"`** | `real_time=True` | Everything is forced to **`STEALTH`**. Uses `_NullDistiller` (no `DistillerCatalyst` spawned). | `_tt_fizz_stealth` | High-speed production deployment with zero logging or trace overhead. |
| **`"logging"`** | `real_time=True` | Resolves: own `_tt_flavor["log_mode"]` $\rightarrow$ parent's mode $\rightarrow$ `tasktonic/distiller/log_default` (`"OFF"`). | `_tt_fizz_stealth`, `_tt_fizz_quiet`, or `_tt_fizz_full` | Live development, debugging, and production observability. |
| **`"testing"`** | `real_time=False` | Promotes **all** Tonics to **`FULL`** (preserving `QUIET` packing if explicitly configured), *unless* `STEALTH` or `force_stealth` is set. | **`_tt_fizz_distilling`** | Automated `pytest` unit and integration testing with `ttDistillerScenario`. |

### 1.2 Tonic Log Modes & Contagious `force_stealth`
Every Tonic provides `self.log()`, which supports human-readable messages, categorical `markers`, and key-value `probes`:

```python
self.log(
    "Boiler temperature updated",
    markers=["THERMAL", "OK"],
    probes={"temp_c": 92.5, "heater_on": True},
)
```

In `"logging"` mode, you control verbosity per Tonic via `_tt_flavor`:
* **`"OFF"`**: Default fallback. Uses `_tt_fizz_stealth`—no log tags, no trace dictionaries, zero overhead.
* **`"QUIET"`**: **Transactional Smart Packing (`SP`)**. Silently buffers events during a Sparkle. If the Sparkle finishes *without* calling `self.log()` or changing state, **nothing is emitted**. If it *did* log, it emits a single packed `SP`...`SE` block.
* **`"FULL"`**: Emits `SC` (Sparkle Queued with caller tracking), `SS` (Sparkle Start), all `SL`/`FS` logs and state transitions, and `SE` (Sparkle End with duration).
* **`"STEALTH"` & `"force_stealth": True`**: Suppresses all traces. Setting `"force_stealth": True` in `_tt_flavor` makes stealth **contagious across the creation tree**: any child Tonic (and its children) instantiated by a `force_stealth` Tonic automatically inherits `force_stealth = True` regardless of its own `_tt_flavor`. The `ttDistiller` itself uses `"force_stealth": True` so its internal helpers (such as `ttScreenPrinter`) never pollute application traces.

Calling `self.log()` in `"OFF"` or `"STEALTH"` mode is a near-zero-cost no-op, so you can keep diagnostic logs in production code without runtime overhead.

### 1.3 Reading the Live Terminal Output (`ttScreenPrinter`)
When `tasktonic/distiller/output` is set to `"screen_text"`, `ttScreenPrinter` formats traces with color-coded 2-letter prefixes:
* **`FL` / `FC` / `FA` (Blue):** Framework Lifecycle (Tonic created/destroyed, Catalyst started/stopped, App finished).
* **`SC` / `SS` / `SE` (Dim / White):** Sparkle Queued (`<---`), Sparkle Started, Sparkle Ended (`[in 0.001s]`, or bright red `[in 0.350s!!]` if it exceeds `slow_sparkle_sec`).
* **`SP` (White):** Sparkle Packed (a `QUIET` Tonic that emitted a log or state transition during its run).
* **`FS` (Green):** Framework System action (`-> COMMIT PENDING` and `-> TO STATE [primary.secondary]`).
* **`SL` (Cyan):** Standard Tonic `self.log()` output, including `[markers]` and `| probes: {...}`.
* **`DL` / `DN` (Orange):** Distiller Tester Logs (`app.dlog(...)`) and automatic Scenario Notes.

---

## 2. Deterministic Scenario Testing (`ttDistillerScenario`)

When `tasktonic/distiller` is set to `"testing"`, instantiating your Formula (`app = MyTestFormula.brew()` or `app = MyTestFormula()`) immediately prepares `app.distiller` with trace buffering enabled and the virtual clock frozen at `00:00:00.000` (`real_time=False`). Because `creating_starting_tonics()` executes inside `MainCatalyst` once `scenario.execute()` begins, **all scenario rules are fully late-bound by text expressions**—you never reference live child Tonic instances while building the scenario.

For calendar-based scheduled timers (`TaskTonic.ttCraft`), call **`ttTime.set_virtual_epoch(anchor_dt.timestamp())`** right after creating the Formula to anchor wall-clock dates (including leap years and DST transitions).

You orchestrate tests by creating a scenario via **`scenario = app.distiller.create_scenario("Name")`** and chaining **Sequential Steps** (`add_step`) and **Background Triggers** (`add_trigger`).

### 2.1 The Fluent Scenario API: `.expect()`, `.and_expect()`, `.or_expect()`

Steps and triggers support full **Disjunctive Normal Form (DNF)** boolean logic:
`expect(A).and_expect(B).or_expect(C).and_expect(D)` evaluates as **`(A AND B) OR (C AND D)`**.
If you add a step without any `.expect()` clauses (`scenario.add_step("Drain").end_step()`), it acts as a **Drain-to-Completion step**, waiting until `MainCatalyst` has depleted all active Tonics and queued work.

Every `.expect(...)` clause supports the following match filters:
* **`tonic`**: Name of the Tonic (e.g., `"dut"` or `"Thermostat"`).
* **`on_state`**: Target state string (e.g., `"welcome"` or `"active.heating"` for 2D states). Combine with `layer=1` to match orthogonal state layers.
* **`on_sparkle`**: Name of a Sparkle that finished executing or was intercepted by a `ttPlacebo` (e.g., `"ttsc__start_demo"` or `"ttse__on_finished"`).
* **`on_log_marker`**: A marker string emitted via `self.log(..., markers=["READY"])`.
* **`on_probe`**: Dict matching logged probe values or callables, e.g., `on_probe={"pongs": 3}` or `on_probe={"temp": lambda v: v < 18.0}`.
* **`on_time` / `on_step_duration` / `on_sparkle_duration`**: Float (with 50ms tolerance), `(min, max)` tuple, or callable checking virtual timestamps and durations.
* **`check`**: Declarative late-bound path/condition filter evaluated against the matched Tonic or any `@TonicName` / `@StoreName` target (see **Section 2.2**). If `tonic` and `on_state` match, but `check` evaluates to `False`, **the scenario stays in the current step and waits for the next matching event**.

### 2.2 Late-Bound Path Expressions, `check`, `dassert` & Cross-Catalyst Safety

TaskTonic uses one unified late-bound path resolver across **filtering** (`.expect(check=...)`), **asserting** (`.on_match(dassert=...)`), and **mutating** (`.on_match(alter_param=...)`).

#### Path Expression Syntax
Every path string is parsed and resolved *at evaluation time*, supporting optional `@TonicName` / `@StoreName` addressing, dot attributes (`.attr`), and bracket indexing (`[key]`):
* **Matched Tonic attributes:** `"step_cnt"`, `"sensor.temp"`, `"state"`
* **Lists, dicts, parcels, and Store cursors:** `"events[-1].val"`, `"events[-1][.]"`, `"ui_settings[theme]"`, `"ledger.formula[app/ui_theme]"`
* **Cross-Tonic & Named `ttStore` addressing via `@Name`:** `"@ClientA.temp_hits"`, `"@sensordata[drive/motor#0/power]"`

> **Thread Safety Guard (`_tt_thread_safe`):** Because `check`, `dassert`, and `alter_param` execute synchronously on the matched Tonic's Catalyst thread, accessing another Tonic via `@TonicName` on a **different Catalyst** automatically raises a `RuntimeError`—*unless* the target class declares `_tt_thread_safe = True` (as `ttStore`, `StoreNode`, and `PickSelection` do).

#### `check` vs. `dassert`
* **In `.expect(check=...)` (Filter):** Checks whether this event is the exact condition you are waiting for. Returns `False` quietly without failing the test.
* **In `.on_match(dassert=...)` (Hard Assertion):** Evaluates once the step matches. If any condition fails, the Distiller logs a `DASSERT_FAIL` note, aborts the scenario, marks the step as `FAIL`, and raises an `AssertionError` in `pytest`.

Both `check` and `dassert` accept a **single item** or a **`list` of items** (short-circuit `AND` logic). Each item can be:
1. **A 2- or 3-tuple for equality (`==` default):**
   * `("step_cnt", 1)` $\rightarrow$ checks `tonic.step_cnt == 1`
   * `("@Store[drive/motor#0/power]", 60.0, "Unexpected motor power")` $\rightarrow$ with custom failure message
2. **A tuple with an operator sub-tuple `("op", *args)`:**
   * `("step_cnt", (">=", 2))` $\rightarrow$ checks `tonic.step_cnt >= 2`
   * `("ui_settings[opacity]", ("between", 0.5, 1.0))` $\rightarrow$ checks `0.5 <= opacity <= 1.0`
   * `("name", ("in", ["dut", "backup"]))` $\rightarrow$ checks membership
   * `("pong_history", ("contains", 2))` $\rightarrow$ checks element or substring presence
   * `("ledger.formula[app/ui_theme]", ("is", None), "Key should be removed")` $\rightarrow$ identity check
   * *Supported operators:* `"=="`, `"!="`, `">"`, `">="`, `"<"`, `"<="`, `"between"`, `"in"`, `"not in"`, `"contains"`, `"is"`, `"is not"`.
3. **A callable (`lambda` or `def` function) or `(callable, "Custom message")`:**
   * `lambda ctx: len(ctx.tonic.throttle_events) == 2`
   * `ctx` (`ttMatchContext`) exposes `ctx.tonic`, `ctx.distiller`, `ctx.ledger`, `ctx.step`, `ctx.trace`, `ctx.dlog`, `ctx.get_tonic("Name")`, `ctx.dassert(cond, msg)`, and proxies attributes directly to `ctx.tonic`.

### 2.3 Injecting Actions & Flow Control in `.on_match()`

When a step or trigger matches (and its `dassert` checks pass), `.on_match()` executes actions in deterministic order:
* **`dlog`**: Logs an orange tester note (`DN`) into the trace output.
* **`dassert`**: Declarative assertion tuple, callable, or list of conditions.
* **`alter_param`**: 2-tuple `(path_expr, new_value)` (or list of 2-tuples) using the same late-bound path syntax (`("current_temp", 16.5)`, `("ui_settings[brightness]", 85)`, `("@Store[env/temp]", 25.0)`). Direct Tonic attributes route through `tt_test_alter()`, container subscripts perform `container[key] = value`, and thread-local `ctx.override_caller("Tester")` is active so reactive follow-up Sparkles trace cleanly as `(from: Tester)`.
* **`trigger_sparkle`**: Tuple `("TonicName", "ttsc__method", (arg1, ...))` (or list of tuples) queuing a Sparkle with `"Tester"` as the caller.
* **`reply_from_placebo`**: Tuple `("PlaceboName", "ttse__parent_cb", (arg1, ...))` instructing a `ttPlacebo` to fire a callback onto its parent TUT.
* **`callback` / `call_func`**: Custom Python function `fn(ctx)` or `fn(tonic, dlog)`—ideal for complex operations such as deleting Store branches (`lambda ctx: ctx.ui_settings.remove("temp_override")`) or custom multi-step checks via `ctx.dassert(cond, msg)`.
* **`fast_forward_sec`**: Queues a virtual clock jump (`queue_fast_forward`) that executes once all pending Sparkles for the current timestamp (such as `on_enter` hooks) have completed, advancing `ttTime` by `X` seconds and waking all Catalysts.
* **`yield_to_test=True`**: Pauses `MainCatalyst` and returns control from `scenario.execute()` back to your Python test script so you can perform deep manual inspections. Calling `scenario.execute()` again resumes the scenario from the next step.
* **`abort=True`**: Immediately aborts the scenario run and exits `scenario.execute()`.

### 2.4 Non-Step Reactive Rules: `scenario.add_trigger()`

Sometimes you want an `.expect(...).on_match(...)` rule that is **not** a sequential step in your test plan, but a background responder or invariant guard active throughout the scenario. Use **`scenario.add_trigger(name, once=False, max_triggers=None)`**:
* **Background Placebo Responder:** Automatically reply to repeated `ttsc__ping` calls on a `ttPlacebo` (`max_triggers=3`) while your main steps focus on high-level state transitions.
* **Invariant Watchdog:** Watch for a forbidden state or error marker across the entire run and stop the test immediately via `.on_match(dassert=..., abort=True)`.

---

## 3. Testing Philosophy: Unit Testing vs. Integration Testing

TaskTonic enforces a clear architectural boundary between **Unit Testing a single Tonic** and **Integration Testing multiple Tonics across Catalysts**:

| Dimension | 1. Tonic Unit Test *(Deep Inspection)* | 2. Integration Test *(Choreography)* |
| :--- | :--- | :--- |
| **Scope** | A single Tonic Under Test (TUT) isolated on `MainCatalyst`; child dependencies are replaced via `distiller.substitute(..., ttPlacebo)`. | Multiple real Tonics interacting across `MainCatalyst` and background worker Catalysts (`BgWorkerCatalyst`, etc.). |
| **Threading** | Runs 100% single-threaded on the main thread (`MainCatalyst`). | Multi-threaded: worker Catalysts run their own threads freely without artificial global gate locks. |
| **How to Inspect & Steer** | Combine declarative Steps with **`yield_to_test=True`**. Because `MainCatalyst` runs on the main thread, yielding freezes the entire world deterministically so your Python script can inspect internal structures, test encapsulation errors, and call `scenario.execute()` to resume. | Steer and verify strictly through **Steps, Triggers, `check`, `dassert`, `alter_param`, and `callback`**. Because evaluation executes *synchronously inside `_tt_fizz_distilling` on the matched Tonic's own thread*, inspections are 100% thread-safe—and illegal cross-catalyst access to non-thread-safe Tonics is caught immediately with a `RuntimeError`. |

---

## 4. Example A: Unit Testing a TUT with `ttPlacebo` & `yield_to_test`

When unit-testing an `UpdateManager` (TUT) that instantiates a `NetworkDownloader` child infusion, calling `self.distiller.substitute(NetworkDownloader, name="MockNet")` replaces the child at allocation time (`ttTonic.__new__`) with a **`ttPlacebo`**. None of `NetworkDownloader`'s production code—including its `__init__`, `ttse__on_start`, or `ttse__on_finishing`—ever runs, while framework lifecycle and Service auto-teardown continue to work normally:

```python
import pytest
from TaskTonic import ttFormula, ttTonic


# =============================================================================
# 1. PRODUCTION CODE (100% Untouched!)
# =============================================================================
class NetworkDownloader(ttTonic):
    def __init__(self, endpoint_url, retries=3):
        super().__init__(name="NetDownloader")
        self.endpoint_url = endpoint_url
        self.retries = retries

    def ttse__on_start(self):
        raise RuntimeError("Production on_start should not run under ttPlacebo!")

    def ttsc__fetch_payload(self, version_tag):
        raise RuntimeError("Real network socket should not open during unit tests!")


class UpdateManager(ttTonic):
    def __init__(self, name="UpdaterTUT"):
        super().__init__(name=name)
        self.installed_version = None

    def ttse__on_start(self):
        self.downloader = NetworkDownloader("[https://api.tasktonic.dev](https://api.tasktonic.dev)", retries=5)
        self.to_state("idle")

    def ttsc_idle__run_update(self):
        self.to_state("downloading")
        self.downloader.ttsc__fetch_payload("v0.3.0")

    def ttse_downloading__on_download_complete(self, data):
        self.installed_version = data["version"]
        self.log(f"Update {data['version']} installed!", markers=["INSTALLED"])
        self.to_state("completed")


# =============================================================================
# 2. UNIT TEST SCRIPT (Uses substitute(), yield_to_test, and dassert)
# =============================================================================
class UpdateTestFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.distiller.substitute(NetworkDownloader, name="MockNet")
        self.tut = UpdateManager(name="UpdaterTUT")


def test_unit_update_manager_with_placebo():
    app = UpdateTestFormula.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Test TUT with Placebo Infusion")
        # Step 1: Wait for TUT to reach 'idle', then yield to Python test for deep check
        .add_step("Wait Idle & Yield")
            .expect(tonic="UpdaterTUT", on_state="idle")
            .on_match(
                dassert=("installed_version", ("is", None)),
                yield_to_test=True,
            )
            .end_step()
        # Step 2: Placebo intercepts 'ttsc__fetch_payload' and replies to parent TUT
        .add_step("Placebo Intercepts & Replies")
            .expect(tonic="MockNet", on_sparkle="ttsc__fetch_payload")
            .on_match(
                dlog="Placebo caught ttsc__fetch_payload! Sending simulated response...",
                reply_from_placebo=(
                    "MockNet",
                    "ttse__on_download_complete",
                    ({"version": "v0.3.0", "ok": True},),
                ),
            )
            .end_step()
        # Step 3: Verify TUT transitions to 'completed' and updated its attribute
        .add_step("Verify Completed")
            .expect(tonic="UpdaterTUT", on_state="completed")
            .on_match(
                dassert=("installed_version", "v0.3.0"),
            )
            .end_step()
    )

    # Phase 1: Run until 'Wait Idle & Yield' returns control to our test function
    scenario.execute(timeout_sec=1.0)

    # Deep unit-level inspection while MainCatalyst is deterministically paused:
    mock_net = app.ledger.get_tonic_by_name("MockNet")
    assert mock_net.init_args == ("[https://api.tasktonic.dev](https://api.tasktonic.dev)",)
    assert mock_net.init_kwargs == {"retries": 5}
    with pytest.raises(RuntimeError, match="Strict Encapsulation Error"):
        app.tut.to_state("illegal_external_state_change")

    # Trigger the update command and resume the scenario
    app.tut.ttsc__run_update()
    trace = scenario.execute(timeout_sec=1.0)
    assert trace.result() is True

    app.finish_distilling(reset_framework=True)
```

---

## 5. Example B: Integration Testing Timers, `ttStore` & Late-Bound Paths

In an integration test, multiple Tonics, Timers (`ttTimerRepeat`), and named `ttStore` instances run together. Using late-bound path expressions (`@hvac[...]`, 2-tuple `alter_param`), `check`, `dassert`, and `fast_forward_sec`, we verify the entire interaction inside a single continuous fluent scenario chain:

```python
from TaskTonic import ttFormula, ttStore, ttTimerParcel, ttTimerRepeat, ttTonic


class SmartThermostat(ttTonic):
    def __init__(self, name="Thermostat"):
        super().__init__(name=name)
        self.store = ttStore("hvac")
        self.current_temp = 21.0
        self.target_temp = 18.0
        self.poll_count = 0

    def ttse__on_start(self):
        self.to_state("monitoring")
        ttTimerRepeat(seconds=10.0, name="check_temp")

    def ttse_monitoring__on_tmr_check_temp(self, parcel: ttTimerParcel):
        self.poll_count += 1
        self.log(
            f"Measured {self.current_temp}C",
            markers=["MEASURED"],
            probes={"temp": self.current_temp, "polls": self.poll_count},
        )
        if self.current_temp < self.target_temp:
            self.to_state("heating")

    def ttse_heating__on_enter(self):
        self.store["boiler/state"] = "ON"
        self.log(
            "Boiler turned ON!",
            markers=["BOILER_ON"],
            probes={"temp": self.current_temp},
        )


class ThermostatIntegrationFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.thermostat = SmartThermostat(name="Thermostat")


def test_thermostat_virtual_time_integration():
    app = ThermostatIntegrationFormula.brew()

    scenario = (
        app.distiller.create_scenario("Thermostat Virtual Time Integration")
        # Step 1: Wait for monitoring state, verify poll_count == 0, fast-forward 20s (2 polls)
        .add_step("Initial Monitoring")
            .expect(tonic="Thermostat", on_state="monitoring")
            .on_match(
                dassert=("poll_count", 0),
                fast_forward_sec=20.0,
            )
            .end_step()
        # Step 2: Filter until poll_count == 2, then drop temperature to 16.5C and jump 10s
        .add_step("Wait for 2nd Poll & Drop Temp")
            .expect(
                tonic="Thermostat",
                on_log_marker="MEASURED",
                check=("poll_count", 2),
            )
            .on_match(
                dassert=("current_temp", 21.0),
                alter_param=("current_temp", 16.5),
                fast_forward_sec=10.0,
            )
            .end_step()
        # Step 3: Verify transition to 'heating' and Store update via '@hvac[...]'
        .add_step("Boiler Activates")
            .expect(
                tonic="Thermostat",
                on_log_marker="BOILER_ON",
                check=("@hvac[boiler/state]", "ON"),
            )
            .on_match(
                dassert=[
                    ("current_temp", ("<", 18.0)),
                    ("poll_count", 3),
                    ("@hvac[boiler/state]", "ON"),
                ],
            )
            .end_step()
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True
    assert trace.get_probe_values("temp", tonic_name="Thermostat") == [21.0, 21.0, 16.5]

    app.finish_distilling(reset_framework=True)
```

---

## 6. Inspecting Traces & Generating Storyboards (`ttDistillerTrace` & `ttDistillerTraceDoc`)

`scenario.execute()` returns a `ttDistillerTrace` object that supports rich slicing, sequence verification, and living documentation generation:

### 6.1 Trace Slicing & Verification (`ttDistillerTrace`)
* **Status & Counts:** `trace.result()`, `trace.result("Step Name")`, `trace.get_trigger_count("Trigger Name")`, and `trace.get_step_statuses()`.
* **Slicing Sub-Traces:**
  * `trace.for_step("Step Name")`: Returns a new `ttDistillerTrace` containing only events recorded during that step.
  * `trace.between_steps("Start Step", "End Step")`: Slices events between two step matches.
  * `trace.for_tonics("dut", "MockNet")`: Filters events involving specific Tonics.
  * `trace.between_time(start_sec=1.0, end_sec=5.0)`: Slices events by virtual timestamp.
  * `trace_a + trace_b`: Chronologically combines two `ttDistillerTrace` objects.
* **Data Extraction:**
  * `trace.get_probes("step_cnt", tonic_name="dut")` $\rightarrow$ `[(timestamp, val), ...]` (or `get_probe_values(...)` for `[val1, val2, ...]`).
  * `trace.get_states(tonic_name="dut", layer=0)` $\rightarrow$ `[(timestamp, "welcome"), ...]` (or `get_state_values(...)`).
  * `trace.get_sparkles(tonic_name="dut", fmt="full")` $\rightarrow$ `['dut.ttse__on_start', 'dut[hello].ttse__on_enter', ...]`.
  * `trace.has_sequence(["state:booting", "sparkle:ttsc__ping", "marker:PONG_1", "probe:pongs=2"], strict=False)`.

### 6.2 Living Markdown & Mermaid Reports (`ttDistillerTraceDoc`)
Call `trace.create_doc("Title")` to assemble complete Markdown and Mermaid architecture reports:

```python
doc = (
    trace.create_doc("DISTILLER HELLO WORLD")
    .add_header("Single run to finish", level=2)
    .add_text("Start app and run to the end. Watch trace for output.")
    .add_step_summary_table(title="Testing steps")
    .add_screen_log(title="Testing log", colored=True)
    .add_probe_table("step_cnt", tonic_name="dut")
    .add_probe_chart("step_cnt", tonic_name="dut")
    .add_sequence_diagram(tonics=["myApp", "dut"])
    .add_state_diagram("dut", layer=0)
)
doc.save("test_report.md")
```

---

## 7. Do's & Don'ts of the `ttDistiller`

### DO's
* **DO configure distiller and time modes in `creating_formula()`:** Set `"tasktonic/distiller": "testing"` and `"tasktonic/distiller/real_time": False` so `ttFormula._bootstrap_environment()` initializes the virtual clock and `GlobalDistiller` before any Tonic is created.
* **DO keep scenarios 100% late-bound:** Never grab child Tonic attributes before `scenario.execute()` runs; address them declaratively via `"@StoreName[path]"`, `"attr[key]"`, or `ctx.get_tonic("Name")` inside callbacks.
* **DO distinguish between `check` (filter) and `dassert` (assertion):** Use `check=...` inside `.expect()` when waiting for an attribute or Store path to reach a target value across multiple events. Use `dassert=...` inside `.on_match()` when the condition *must* hold at match time or fail the test immediately.
* **DO use the declarative tuple syntax for `check`, `dassert`, and `alter_param`:** Prefer `dassert=("@sensordata[drive/motor#0/power]", 60.0)` and `alter_param=("@sensordata[env/temp]", 25.0)` for simple reads/writes, and drop down to `callback=lambda ctx: ...` for complex operations like `.remove()` or multi-field logic.
* **DO use `ttTime.set_virtual_epoch()` for calendar timers:** Anchor wall-clock dates before executing scheduled-timer scenarios (`TaskTonic.ttCraft`) so DST and leap-year tests are 100% repeatable.
* **DO use `yield_to_test=True` only in single-Catalyst Unit Tests (`MainCatalyst`):** When testing an isolated TUT on `MainCatalyst`, `yield_to_test=True` cleanly returns to your Python test function while virtual time is frozen.
* **DO use `dassert` and `callback` for Multi-Catalyst Integration Tests:** Let worker Catalysts run freely and inspect their state inside `.on_match(dassert=..., callback=...)`, which executes thread-safely inside `_tt_fizz_distilling` on the matched Tonic's own thread.
* **DO set `"force_stealth": True` on custom logging/infrastructure Tonics:** Any helper Tonic created by a `force_stealth` Tonic automatically inherits stealth mode, preventing infinite logging loops.
* **DO call `app.finish_distilling(reset_framework=True)` (or use a `conftest.py` autouse fixture):** Always reset `ttLedger`, named `ttStore`s, Tonic caches, and `ttTime` between `pytest` runs.

### DON'Ts
* **DON'T mutate Tonic states or attributes directly from outside:** Calling `dut.to_state(...)` from external test code raises a `Strict Encapsulation Error`. Always use `.on_match(alter_param=("attr", val))` (or `("@Tonic.attr", val)`) or `dut.tt_test_alter("attr", val)`.
* **DON'T inspect non-thread-safe Tonics across Catalysts:** Accessing a worker Tonic on another Catalyst via `@Worker.attr` raises a `RuntimeError` unless that Tonic explicitly sets `_tt_thread_safe = True`. Match a step on the worker Tonic itself instead.
* **DON'T use `yield_to_test=True` to inspect background Worker Catalysts from the main thread:** Background Catalysts continue running when `MainCatalyst` yields; poking their attributes from the main Python thread creates race conditions.
* **DON'T pollute production Tonics with mock flags:** Never add `if is_testing:` branches to production classes. Use `self.distiller.substitute(RealClass, name="PlaceboName")` in your test Formula to swap dependencies transparently in `ttTonic.__new__`.

---

## `File: docs/private_use/_In the future (or not)/Future distiller.md`

# TaskTonic Distiller Crucible: The Future of Event-Driven Testing

## Overview
The **Distiller Crucible** is a conceptual expansion of the `ttDistiller` laboratory environment. 
It envisions a completely independent, event-driven testing ecosystem that runs parallel to the 
production catalysts, offering unprecedented control, observation, and manipulation of 
TaskTonic applications.

## Core Features

### 1. The Time Machine (Record & Replay)
A lightweight, silent logger on the production `ttCatalyst` that records only incoming external 
triggers and original states. If a bug occurs, this binary log can be loaded into the 
Distiller Crucible. It acts as a DVR for the framework, replaying the exact sequence of sparkles 
with identical timing and payloads, ensuring 100% reproducibility of asynchronous race conditions.

### 2. The Chaos Catalyst (Chaos Engineering)
A specialized test catalyst designed to break the system rather than assist it. Configured via 
contracts, it randomly drops sparkles from the queue (simulating network loss), delays or 
prematurely fires timers, and injects fuzzed data into probes. This ensures `ttLiquid` tonics 
are robust and fail gracefully into error states rather than freezing.

### 3. Hot-Swapping & State Injection
Moves beyond observation into active manipulation. Using triggers, developers can pause the 
execution queue dynamically. For example, a contract can specify to pause when a tonic enters 
a certain state. Developers can then use a console or test script to live-mutate variables 
(probes). Once resumed, the system's reaction to the injected reality can be immediately observed.

### 4. Auto-Mocking Tonics
To test a single tonic in isolation within a complex chain, the Crucible automatically generates 
"shadow tonics" based on state-machines and `till_sparkle_in` contracts. These hollow shells 
return the exact required sparkles at the right moments without executing the heavy underlying 
logic, isolating the component under test.

### 5. Live Telemetry Dashboard
Replaces static end-of-run Markdown exports with a real-time WebSocket data stream to a local 
web interface. Developers can watch a live-updating Mermaid diagram and state blocks that 
dynamically change color (e.g., green for `ACTIVE`, red for `FNS_MUST`) as the test executes.

## Implementation via ttSparkleStack
The entire Crucible ecosystem can be elegantly implemented by leveraging the `ttSparkleStack`. 
Because every single execution across all catalysts passes through the `push()` and `pop()` 
methods of the stack, it serves as the ultimate, centralized interception point. 

By attaching a static `ttCrucible` listener to the stack:
*   **Recording:** `push()` silently serializes payloads and sources to a file without queue overhead.
*   **Chaos/Mutation:** `push()` checks the Crucible for active contracts before executing the 
    sparkle. If a chaos rule matches, it can modify `args`, overwrite `kwargs`, or deliberately 
    abort the execution.
*   **Hot-Swapping:** `push()` can evaluate a trigger and, if met, block the current thread 
    safely while exposing the instance variables to the testing interface for live injection.

This ensures zero changes are needed in the core `ttCatalyst` logic, keeping production blazing fast.

---

## `File: docs/private_use/_In the future (or not)/IP communication roadmap.md`

# TaskTonic Future Architecture Roadmap: IP, Protocols & Visual Dashboards

This document serves as the architectural vision and blueprint for expanding the TaskTonic framework into network communications (UDP, HTTP, HTTPS, MQTT) and a declarative, vector-based user interface layer.

---

## 1. Core Principles of the Network Layer

All future network expansions will build upon the existing `SelectorHandler` infrastructure. By hooking the underlying native TCP/UDP sockets directly into the selector engine via `EVENT_READ`, TaskTonic handles multi-device networking **synchronously within a single background thread**, completely avoiding thread-safety issues or overhead from external concurrency engines.

---

## 2. UDP Integration (The Immediate Next Step)

UDP (User Datagram Protocol) is essential for high-speed, low-overhead local smart home automation, specifically for components like **WiZ Bulbs** (which listen natively on UDP port 38899).

### Architectural Changes
* **Connectionless:** No `accept()` or `connect()` handshakes are required. The socket simply listens or throws datagrams.
* **No De-fragmentation:** Unlike TCP, UDP delivers packets atomically. The 4-byte framing header and `rcv_buf` reconstruction logic are obsolete; `recvfrom()` returns the full payload immediately.
* **Source Tracking:** Every incoming datagram returns a `(data, addr)` tuple. The sender's address (`addr`) must be tracked to route replies.

### Code Blueprint: `UdpSocketHandler`

```python
import socket
import pickle


class UdpSocketHandler:
    def __init__(self, host, port, as_server=False):
        self.host = host
        self.port = port
        self.as_server = as_server
        
        # SOCK_DGRAM specifies UDP
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        
        if self.as_server:
            self.sock.bind((self.host, self.port))

    def handle_read(self):
        """Called by the SelectorHandler when a UDP packet arrives."""
        try:
            data, addr = self.sock.recvfrom(65535)
            payload = pickle.loads(data)
            return payload, addr
        except Exception:
            return None, None

    def send_data(self, payload, target_addr):
        """Sends an atomic datagram to a specific target address."""
        try:
            data = pickle.dumps(payload)
            self.sock.sendto(data, target_addr)
        except Exception:
            pass
```

---

## 3. HTTP & HTTPS Integration (Shelly Components)

Shelly components expose a powerful local HTTP REST API. Integrating HTTP expands TaskTonic into a web-aware framework.

### HTTP Implementation Strategies
1. **Client Mode (TaskTonic commands Shelly):** TaskTonic sends a quick, standard HTTP GET request to the Shelly IP (e.g., `http://192.168.1.50/relay/0?turn=toggle`).
2. **Server Mode / Webhooks (Shelly commands TaskTonic):** Instead of continuous "long-polling" requests which hog resources, the Shelly is configured via its web UI to trigger an **I/O Action (Webhook)**. When a physical switch is flipped, Shelly fires an instantaneous HTTP GET to TaskTonic's lightweight HTTP Server (e.g., port 8080). TaskTonic parses the URL and immediately maps it to a Sparkle.

---

### Deep Dive: Is HTTPS a Big Step?

**Yes, transitioning from raw HTTP to HTTPS is a significant technical milestone.** While HTTP is just plain text sent over a standard TCP socket, HTTPS injects a mandatory **SSL/TLS cryptographic layer** right between TCP and HTTP.

```
HTTP:  [ Application (Plain Text) ] ----> [ TCP Socket ]
HTTPS: [ Application (Plain Text) ] ----> [ SSL/TLS Encryption ] ----> [ Secure TCP Socket ]
```

#### The Challenges of HTTPS in a Native Socket Framework:
1. **The TLS Handshake:** Before a single byte of data can be read, a complex multi-step cryptographic handshake must occur to exchange keys and verify identities.
2. **Certificate Management:** * **Server Mode:** If TaskTonic acts as an HTTPS server to receive secure webhooks, you **must** supply an SSL certificate (`.crt`) and a private key (`.key`). Local devices will reject self-signed certificates unless you manually force them to trust your custom Root CA.
   * **Client Mode:** If TaskTonic connects to a secure external server, it needs to verify the remote certificate using a local store of trusted authorities.
3. **Socket Wrapping:** In native Python sockets, you cannot just read/write anymore. You must wrap the raw socket using Python's `ssl` module.

#### Impact on `SelectorHandler`:
Fortunately, once an SSL socket finishes its handshake, it can still be registered with the `SelectorHandler` for `EVENT_READ`. However, the wrapping boilerplate introduces extra complexity:

```python
import socket
import ssl

# Example of wrapping a raw socket for HTTPS Server Mode
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(certfile="server.crt", keyfile="server.key")

raw_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
secure_socket = context.wrap_socket(raw_socket, server_side=True)
```

**Conclusion on HTTPS:** For purely local home automation networks (isolated Wi-Fi), raw HTTP is usually preferred due to zero certificate overhead. If external cloud interaction or absolute local encryption is required, the `ssl` module integration must be implemented.

---

## 4. MQTT Integration (The Unified Smart Home Backbone)

MQTT (Message Queuing Telemetry Transport) introduces a lightweight Pub/Sub architecture via a central agent (e.g., a **Mosquitto Broker**).

### Why MQTT is Superior for Smart Homes
* **Decentralized IPs:** TaskTonic no longer needs to keep track of individual Shelly IP addresses or host an HTTP Webhook server. It opens **one permanent TCP connection** to the Mosquitto Broker and subscribes to relevant topics.
* **1:1 Mapping with Store Paths:** MQTT uses a hierarchical slash-separated topic structure that mirrors TaskTonic's Store Paths perfectly.

### Architectural Harmony
Because an MQTT client library (like `paho-mqtt`) allows you to extract its underlying raw TCP file descriptor, you can effortlessly register the Mosquitto connection straight into the `SelectorHandler`. Incoming MQTT payload updates automatically translate directly to targeted Ledger paths:

```python
def on_mqtt_message(client, userdata, message):
    path = message.topic  # e.g., "tasktonic/store/livingroom/switch_1"
    payload = message.payload.decode('utf-8')
    
    ledger = ttLedger.get_instance()
    tonic = ledger.get_tonic_by_path(path)
    
    if tonic is not None:
        # Automatically direct the external network state to the correct internal Tonic
        tonic.ttse__on_external_update(payload)
```

---

## 5. Declarative SVG Dashboards

The future UI layer allows developers to draw beautiful, responsive dashboards using standard vector design software like **Inkscape**, completely bypassing HTML/CSS layout grid nightmares.

```
+------------------+      Sets ID to:       +------------------------+
| Inkscape Drawing |  ===================>  |  "tt_kitchen_light_1"  |
+------------------+                        +------------------------+
                                                        ||
                                                        || (Auto-Maps)
                                                        \/
                                            +------------------------+
                                            |  TaskTonic Store Path: |
                                            |  "kitchen/light_1"     |
                                            +------------------------+
```

### The Workflow Blueprint
1. **Design:** Draw the UI interface visually in Inkscape. Every interactive component (button, bulb, background panel) is given a specific **Object ID** following a naming convention that maps directly to the TaskTonic Store Paths (e.g., an ID of `tt_kitchen_light_1` maps to path `kitchen/light_1`).
2. **Parse:** Upon startup, TaskTonic's lightweight web server uses an XML parser (`xml.etree.ElementTree`) to scan the SVG file, automatically creating data bindings for every element prefixed with `tt_`.
3. **Stream (WebSockets):** The server serves the SVG to any screen or mobile device. A universal, lightweight embedded JavaScript engine handles bidirectional real-time communication over a persistent WebSocket connection:
   * **User Interaction:** Clicking an SVG element in the browser immediately relays a JSON action object back to TaskTonic over the WebSocket, pushing a Sparkle onto the queue.
   * **State Updates:** When an internal Tonic shifts state (e.g., via a UDP or MQTT event), TaskTonic pushes a state message down the WebSocket. The frontend JavaScript instantly locates the corresponding SVG ID and modifies its visual attributes (e.g., changing CSS `fill` colors to yellow) in real-time.

---

## Summary of Protocol Capabilities

| Protocol | Purpose in TaskTonic | Connection Style | Overhead | Complexity |
| :--- | :--- | :--- | :--- | :--- |
| **UDP** | WiZ Bulbs control | Connectionless Datagram | Lowest | Low |
| **HTTP** | Shelly controls & webhooks | Short-lived TCP per request | Medium | Low |
| **HTTPS** | Encrypted webhooks / external APIs | Secure TCP with TLS handshake | High | High (Certificates) |
| **MQTT** | Unified Shelly / Broker fabric | Single permanent TCP connection | Lowest | Low (via library) |
| **WebSockets**| Real-time SVG UI syncing | Single persistent HTTP Upgrade | Low | Medium |

---

## `File: docs/private_use/_In the future (or not)/distiller_output_sample.md`

"G:\Mijn Drive\python projects\TaskTonic\.venv\Scripts\python.exe" "G:\Mijn Drive\python projects\TaskTonic\examples\demo_life_cycle.py" 
Tonic 2 has been removed from Catalyst. (left [1, 4, 3, 5])
Tonic 4 has been removed from Catalyst. (left [1, 3, 5])
Tonic 5 has been removed from Catalyst. (left [1, 3])
Tonic 3 has been removed from Catalyst. (left [1])
Tonic 1 has been removed from Catalyst. (left [])
Catalyst[tt_main_catalyst] completed
# DEMO LIFE CYCLE REPORT

**Available Sparkles on DUT:** `['_ttss__complete', '_ttss__on_completion', '_ttss__on_service_base_removed', '_ttss__on_start', '_ttss__remove_service_base', 'ttsc__finish', 'ttsc__stop', 'ttsc__to_state', 'ttse__on_enter', 'ttse__on_exit', 'ttse__on_finished', 'ttse__on_remove_service_base', 'ttse__on_start', 'ttse__on_start_finishing']`

### Initial Ledger Dump

### Ledger Dump
```text
Ledger dump
 - 00[tt_main_catalyst] <ttDistiller> catalyzing:[] 
 |  - 01[TonicUnderTest] <DUT>
 |  |  - 02[02.INF] <INF>
> freed ids set()
> next id 3
> cleanup queue []

```

## 1. Creation Cycle

### Execution Flow
```mermaid
sequenceDiagram
    autonumber
    participant TestCode as TestCode
    participant tt_main_catalyst as tt_main_catalyst
    participant 02_INF as 02.INF
    participant TonicUnderTest as TonicUnderTest
    participant 04_INF as 04.INF
    participant 03_INF as 03.INF
    participant 05_INF as 05.INF

    tt_main_catalyst->>tt_main_catalyst: _ttss__on_start
    tt_main_catalyst->>tt_main_catalyst: ttse__on_start
    02_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    02_INF->>02_INF: _ttss__on_start
    02_INF->>02_INF: ttse__on_start
    TonicUnderTest->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    TonicUnderTest->>TonicUnderTest: _ttss__on_start
    TonicUnderTest->>TonicUnderTest: ttse__on_start
    04_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    04_INF->>04_INF: _ttss__on_start
    04_INF->>04_INF: ttse__on_start
    03_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    03_INF->>03_INF: _ttss__on_start
    03_INF->>03_INF: ttse__on_start
    05_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    05_INF->>05_INF: _ttss__on_start
    05_INF->>05_INF: ttse__on_start
```

### Sparkle Trace Log
| ID | Tonic | Sparkle | Source | State (In &rarr; Out) | Duration |
|---|---|---|---|---|---|
| 000 | tt_main_catalyst | _ttss__on_start | tt_main_catalyst.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttse__on_start | tt_main_catalyst.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 02.INF.__init__ | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | _ttss__on_start | 02.INF.__init__ | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttse__on_start | 02.INF.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | TonicUnderTest.__init__ | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | _ttss__on_start | TonicUnderTest.__init__ | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | ttse__on_start | TonicUnderTest.__init__ | -- &rarr; -- | 0.0003s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 04.INF.__init__ | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | _ttss__on_start | 04.INF.__init__ | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttse__on_start | 04.INF.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 03.INF.__init__ | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | _ttss__on_start | 03.INF.__init__ | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttse__on_start | 03.INF.__init__ | -- &rarr; -- | 0.0001s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 05.INF.__init__ | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | _ttss__on_start | 05.INF.__init__ | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttse__on_start | 05.INF.__init__ | -- &rarr; -- | 0.0000s |

**Stop Conditions Met:** `timeout`

### Probe Mutations
| Tonic | Sparkle | Probe | Old Value | New Value |
|---|---|---|---|---|
| tt_main_catalyst | _ttss__on_start | life_cycle | `10` | `11` |
| 02.INF | _ttss__on_start | life_cycle | `10` | `11` |
| TonicUnderTest | _ttss__on_start | life_cycle | `10` | `11` |
| 04.INF | _ttss__on_start | life_cycle | `10` | `11` |
| 03.INF | _ttss__on_start | life_cycle | `10` | `11` |
| 05.INF | _ttss__on_start | life_cycle | `10` | `11` |

### Intermediate Ledger Dump

### Ledger Dump
```text
Ledger dump
 - 00[tt_main_catalyst] <ttDistiller> catalyzing:[2, 1, 4, 3, 5] 
 |  - 01[TonicUnderTest] <DUT>
 |  |  - 02[02.INF] <INF>
 |  |  - 03[03.INF] <INF>
 |  |  |  - 04[04.INF] <INF>
 |  |  |  - 05[05.INF] <INF>
> freed ids set()
> next id 6
> cleanup queue []

```

## 2. Finish Cycle

### Execution Flow
```mermaid
sequenceDiagram
    autonumber
    participant TestCode as TestCode
    participant TonicUnderTest as TonicUnderTest
    participant 02_INF as 02.INF
    participant 03_INF as 03.INF
    participant 04_INF as 04.INF
    participant 05_INF as 05.INF
    participant tt_main_catalyst as tt_main_catalyst

    TestCode->>TonicUnderTest: ttsc__finish
    TonicUnderTest->>TonicUnderTest: ttse__on_start_finishing
    TonicUnderTest->>02_INF: ttsc__finish
    TonicUnderTest->>03_INF: ttsc__finish
    02_INF->>02_INF: ttse__on_start_finishing
    03_INF->>03_INF: ttse__on_start_finishing
    02_INF->>02_INF: _ttss__complete
    03_INF->>04_INF: ttsc__finish
    03_INF->>05_INF: ttsc__finish
    02_INF->>02_INF: ttse__on_finished
    02_INF->>02_INF: _ttss__on_completion
    02_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    04_INF->>04_INF: ttse__on_start_finishing
    05_INF->>05_INF: ttse__on_start_finishing
    04_INF->>04_INF: _ttss__complete
    05_INF->>05_INF: _ttss__complete
    04_INF->>04_INF: ttse__on_finished
    04_INF->>04_INF: _ttss__on_completion
    04_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    05_INF->>05_INF: ttse__on_finished
    05_INF->>05_INF: _ttss__on_completion
    05_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    05_INF->>03_INF: _ttss__complete
    03_INF->>03_INF: ttse__on_finished
    03_INF->>03_INF: _ttss__on_completion
    03_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    03_INF->>TonicUnderTest: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttsc__finish
    TonicUnderTest->>TonicUnderTest: ttse__on_finished
    TonicUnderTest->>TonicUnderTest: _ttss__on_completion
    TonicUnderTest->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    tt_main_catalyst->>tt_main_catalyst: ttse__on_start_finishing
    TonicUnderTest->>tt_main_catalyst: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttsc__finish
    tt_main_catalyst->>tt_main_catalyst: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttse__on_finished
    tt_main_catalyst->>tt_main_catalyst: _ttss__on_completion
```

### Sparkle Trace Log
| ID | Tonic | Sparkle | Source | State (In &rarr; Out) | Duration |
|---|---|---|---|---|---|
| 001 | TonicUnderTest | ttsc__finish | TestCode | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | ttse__on_start_finishing | TonicUnderTest.ttsc__finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttsc__finish | TonicUnderTest.finish | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttsc__finish | TonicUnderTest.finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttse__on_start_finishing | 02.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttse__on_start_finishing | 03.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | _ttss__complete | 02.INF.finish | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttsc__finish | 03.INF.finish | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttsc__finish | 03.INF.finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttse__on_finished | 02.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | _ttss__on_completion | 02.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 02.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttse__on_start_finishing | 04.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttse__on_start_finishing | 05.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | _ttss__complete | 04.INF.finish | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | _ttss__complete | 05.INF.finish | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttse__on_finished | 04.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | _ttss__on_completion | 04.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 04.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttse__on_finished | 05.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | _ttss__on_completion | 05.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 05.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | _ttss__complete | 05.INF._ttss__on_completion | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttse__on_finished | 03.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | _ttss__on_completion | 03.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 03.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | _ttss__complete | 03.INF._ttss__on_completion | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttsc__finish | tt_main_catalyst._ttss__remove_tonic_from_catalyst | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | ttse__on_finished | TonicUnderTest._ttss__complete | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | _ttss__on_completion | TonicUnderTest._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | TonicUnderTest._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttse__on_start_finishing | tt_main_catalyst.ttsc__finish | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__complete | TonicUnderTest._ttss__on_completion | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttsc__finish | tt_main_catalyst._ttss__remove_tonic_from_catalyst | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__complete | tt_main_catalyst.finish | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttse__on_finished | tt_main_catalyst._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__on_completion | tt_main_catalyst._ttss__complete | -- &rarr; -- | 0.0000s |

**Stop Conditions Met:** `catalyst finished`

### Performance: Top 3 Slowest Sparkles
| Duration | Tonic | Sparkle |
|---|---|---|
| 0.0000s | 02.INF | _ttss__on_completion |
| 0.0000s | tt_main_catalyst | _ttss__remove_tonic_from_catalyst |
| 0.0000s | TonicUnderTest | ttsc__finish |

### Probe Mutations
| Tonic | Sparkle | Probe | Old Value | New Value |
|---|---|---|---|---|
| TonicUnderTest | ttsc__finish | life_cycle | `11` | `21` |
| TonicUnderTest | ttse__on_start_finishing | life_cycle | `21` | `23` |
| 02.INF | ttsc__finish | life_cycle | `11` | `21` |
| 03.INF | ttsc__finish | life_cycle | `11` | `21` |
| 02.INF | ttse__on_start_finishing | life_cycle | `21` | `22` |
| 03.INF | ttse__on_start_finishing | life_cycle | `21` | `23` |
| 04.INF | ttsc__finish | life_cycle | `11` | `21` |
| 05.INF | ttsc__finish | life_cycle | `11` | `21` |
| 02.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| 04.INF | ttse__on_start_finishing | life_cycle | `21` | `22` |
| 05.INF | ttse__on_start_finishing | life_cycle | `21` | `22` |
| 04.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| 05.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| 03.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| tt_main_catalyst | ttsc__finish | life_cycle | `11` | `21` |
| TonicUnderTest | _ttss__on_completion | life_cycle | `22` | `30` |
| tt_main_catalyst | _ttss__on_completion | life_cycle | `22` | `30` |

### Final Ledger Dump

### Ledger Dump
```text
Ledger dump
> freed ids {0, 1, 2, 3, 4, 5}
> next id 6
> cleanup queue [<ID[-1]EOL INF 02.INF>, <ID[-1]EOL INF 04.INF>, <ID[-1]EOL INF 05.INF>, <ID[-1]EOL INF 03.INF>, <ID[-1]EOL DUT TonicUnderTest>, <ID[-1]EOL ttDistiller tt_main_catalyst>]

```


Process finished with exit code 0


---

## `File: docs/under_the_hood/catalyst_engine_context_routing.md`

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

---

## `File: docs/under_the_hood/distiller_scenario_engine.md`

# Under the Hood: The `ttDistiller` & Scenario Engine Architecture

Making multi-Catalyst, time-dependent software deterministically testable—without slowing down production loops or tangling Catalysts in global stop-the-world locks—requires careful coordination between `ttFormula`, `ttTonic`, `ttCatalyst`, and `ttTime`.

This document is written for framework architects and core developers who want to understand the exact internal mechanics, thread-safety guarantees, and design trade-offs behind `ttDistiller`, `ttDistillerScenario`, and `ttPlacebo`.

---

<div class="tt-tech" markdown="1">

> **From Tonic to Tech**
>
> * **In-Place `_tt_fizz_distilling`:** *Zero-Barrier Contract Evaluation* executing scenario rules (`check`, `dassert`, `alter_param`) synchronously on the active Catalyst thread right after each Sparkle completes.
> * **Two-Phase `_bootstrap_environment()`:** *Pre-Allocation Runtime Setup* initializing `ttTime`, `ttLedger`, `MainCatalyst`, and `GlobalDistiller` before `ttFormula` enters Pure Python `__init__`.
> * **Contagious `force_stealth`:** *Tree-Inherited Telemetry Suppression* preventing Distiller helpers (`ttScreenPrinter`) from triggering recursive logging loops.
> * **`_ttss__set_layer_state` System Sparkle:** *First-Class State Commit Hook* enabling exact `on_state` scenario matching even for states with no `on_enter` method.
> * **Unified Late-Bound Path Resolver & `_check_catalyst_safety`:** *Thread-Safe Reflection & Indexing Engine* powering `@Tonic`/`@Store` expressions across `check`, `dassert`, and `alter_param`.
> * **Dynamic Proxy MRO (`ttPlacebo`):** *Three-Tier Allocation-Time Test Double* blocking 100% of substituted production code while preserving supervision and Service auto-teardown.

</div>

---

## 1. Architectural Philosophy: Why Catalyst Sync Barriers Were Eliminated

Deterministic actor test runners often rely on a **"Stop-the-World" Catalyst Synchronization Barrier**—for example, a global `run_gate` event checked before every work order on every thread. While conceptually straightforward, global barriers introduce severe drawbacks:

1. **Lock Contention & Deadlock Risks:** Pausing and waking multiple worker threads after every single Sparkle requires cross-thread signaling, bypass rules for loggers, gate-clearing races, and fragile timeout recovery.
2. **Production Code Bleed:** Every `ttCatalyst._execution_loop` and `_process_work_order` ends up carrying gate-checking and distiller-hook logic, even in production builds.

### The TaskTonic Solution: In-Place `_tt_fizz_distilling` Execution
TaskTonic eliminates global catalyst barriers completely in favor of **In-Place Fizz Evaluation**:

* **`ttCatalyst` has zero gate logic.** Its `_execution_loop` simply pumps Drops and Sparkles from its lock-free MPSC `deque`.
* **Dispatch binding happens once at Tonic registration (`_core_init`):** Depending on `tasktonic/distiller` (`"off"`, `"logging"`, `"testing"`), each Tonic binds its `self._tt_fizz` pointer and Sparkle wrappers *once* during creation.
* **Atomic Evaluation on the Active Thread:** In `"testing"` mode, non-stealth Tonics bind to `_tt_fizz_distilling`. When a Sparkle or state transition finishes on *any* Catalyst, `_tt_fizz_distilling` immediately calls `self.distiller.on_sparkle_end(self.catalyst)` **synchronously on that Catalyst's own thread, before the next Sparkle is popped from the queue**.

---

## 2. Scenario-by-Scenario Deep Dive: Step-by-Step Mechanics

Below are the six core architectural mechanisms of the Distiller engine, traced step-by-step from bootstrap to teardown.

---

### Scenario 1: The Two-Phase Environment Bootstrap (`ttFormula.brew()` & `ttFormula.__new__()`)

#### The Problem & Trade-Off
`ttFormula` inherits from `ttTonic`, and under TaskTonic's Pure Python `__init__` contract, every `ttTonic.__init__` runs inside `init_guard_scope()` *before* `_core_init()`. If the clock, ledger, and distiller were initialized only inside `__init__` or `_core_init()`, `ttDistiller` instantiation would collide with the init-guard and `ttTime` would not yet be configured before the Formula allocates.

#### Step-by-Step Execution Flow
```python
class ttFormula(ttTonic):
    @classmethod
    def brew(cls, *args, **kwargs):
        cls._bootstrap_environment(kwargs)
        return cls(*args, **kwargs)

    def __new__(cls, *args, **kwargs):
        ledger = ttLedger()
        if not getattr(ledger, "_environment_brewed", False):
            cls._bootstrap_environment(dict(kwargs))
        return super().__new__(cls, *args, **kwargs)
```

1. **Pre-Allocation Bootstrap (`_bootstrap_environment`):** Whether the user calls `MyFormula.brew(...)` or `MyFormula(...)`, `_bootstrap_environment()` runs **before** `ttTonic.__new__` and `init_guard_scope()`. It allocates a bare temporary instance via `object.__new__(cls)` to read `creating_formula()` and merges runtime overrides (`distiller=...`, `real_time=...`).
2. **Clock Initialization (`ttTime.initialize`):** Before any Tonic or `ttDrop` exists, `ttTime` is initialized in real-time or virtual-time mode (`real_time=False` by default in `"testing"` mode) and frozen (`ttTime.freeze()`) when `real_time=False`.
3. **Ledger & Static Formula Store Setup:** `ttLedger()` is initialized with its anonymous `ledger.formula = ttStore()` populated with all `tasktonic/...` defaults and user entries from `creating_formula()`.
4. **`MainCatalyst` & `GlobalDistiller` Boot:**
   * The configured `MainCatalyst` (`is_main=True`) is instantiated and registered in `ttLedger`.
   * If `tasktonic/distiller == "off"`, a zero-overhead `_NullDistiller` is registered under `"GlobalDistiller"` and no `DistillerCatalyst` thread is created.
   * If `"logging"` or `"testing"`, the real `ttDistiller` singleton is instantiated on `DistillerCatalyst` (`ttShutdownMode.AMBIENT`). In `"testing"` mode, `distiller._is_testing = True` and `enable_test_buffer()` are activated immediately.
   * **`distiller.record_app_start()` runs synchronously during bootstrap** so the initial `app.start` trace is pinned at index `0` of `_test_buffer` before any scenario starts—preventing `DistillerCatalyst` from shifting buffer indices mid-test.
   * `ledger._environment_brewed = True` marks the environment ready.
5. **Standard Pure Python Formula Lifecycle:** `ttTonic.__new__` and `ttFormula.__init__` now run normally as Pure Python, after which `_finalize_tonic_startup()` queues `_ttss__startup_routine()` (which invokes `creating_starting_tonics()`) and `ttse__on_start()` onto `MainCatalyst._queue`. Because `MainCatalyst` has `is_main=True`, its queued startup Sparkles wait deterministically until `app.sparkle()` or `scenario.execute()` runs.

---

### Scenario 2: Contagious `force_stealth` & Dispatch Binding in `ttTonic._core_init`

#### The Problem & Trade-Off
`ttDistiller` is itself a `ttTonic` that spawns child Tonics (such as `ttScreenPrinter`). In `"testing"` mode, application Tonics are promoted to `FULL` logging and `_tt_fizz_distilling`. If a child Tonic created by the Distiller were promoted to `FULL`, printing a trace would emit a new trace, causing an **infinite recursion loop**.

#### Step-by-Step Execution Flow
Inside `ttTonic._core_init()`:

1. **Parent Discovery (`_get_creating_tonic`):** Finds `self._tt_parent` via stack inspection (or `ledger.context.get_base()`).
2. **Contagious `force_stealth` Inheritance:**
   ```python
   parent_force_stealth = getattr(self._tt_parent, "_force_stealth", False)
   self._force_stealth = bool(
       self._resolved_flavor.get("force_stealth", False) or parent_force_stealth
   )
   ```
   Because `ttDistiller` declares `"force_stealth": True`, every helper Tonic instantiated directly or indirectly by `ttDistiller` inherits `self._force_stealth = True`.
3. **Two-Tier Log Mode Resolution (`_configured_log_mode` vs. `_resolved_log_mode`):**
   * `_configured_log_mode` resolves: own `_tt_flavor["log_mode"]` $\rightarrow$ parent's `_configured_log_mode` $\rightarrow$ `ledger.formula.get("tasktonic/distiller/log_default", "OFF")`.
   * `_resolved_log_mode` and `_tt_fizz` bind once based on `distiller_mode`:
     * **`distiller_mode == "off"` OR `self._force_stealth` OR `_configured_log_mode == "STEALTH"`:** `_resolved_log_mode = "STEALTH"`, `_tt_fizz = _tt_fizz_stealth`, wrapper = `stealth_wrapper` (zero trace allocation).
     * **`distiller_mode == "testing"`:** `_resolved_log_mode = "FULL"`, `_tt_fizz = _tt_fizz_distilling`, wrapper = `full_wrapper`. *(If `_configured_log_mode == "QUIET"`, `_tt_fizz_distilling` delegates to `_tt_fizz_quiet` to preserve transactional `sparkle_packed` behavior while still calling `on_sparkle_end()` afterward.)*
     * **`distiller_mode == "logging"`:** Honors `"OFF"` (`_tt_fizz_stealth`), `"QUIET"` (`_tt_fizz_quiet`), or `"FULL"` (`_tt_fizz_full`).

---

### Scenario 3: State Transitions via System Sparkle (`_ttss__set_layer_state`)

#### The Problem & Trade-Off
Calling `self.to_state("welcome")` respects **Run-to-Completion** semantics: the state updates only after the current Sparkle finishes. `_commit_state_transitions()` stages three follow-ups at the **front** of the Catalyst deque:

1. `ttse_<old>__on_exit`
2. `_ttss__set_layer_state` (mutates `self._state_layers[layer]` and emits `"state_changed"`)
3. `ttse_<new>__on_enter`

Because `_ttss__set_layer_state` is a real System Sparkle routed through `self._tt_fizz`, it triggers `self.distiller.on_sparkle_end(self.catalyst)` in `"testing"` mode even when the target state defines **no** `on_enter` hook. Inside `_tt_fizz_full`, a short guard delegates `_ttss__set_layer_state` directly to `_tt_fizz_stealth` so redundant `SS`/`SE` lines do not clutter logs or Mermaid diagrams.

**Exact Timing Guarantee:**
When `on_state` matches inside `_ttss__set_layer_state`:

* `self._state_layers[layer]` is already updated to the new state.
* Any `trigger_sparkle` queued by `.on_match()` is pushed to the **back** of the deque (`push_fifo`), while `ttse_<new>__on_enter` is already at the **front** (`appendleft`).
* Any `fast_forward_sec` in `.on_match()` is queued via `main_catalyst.queue_fast_forward(...)`, so it waits until `ttse_<new>__on_enter` completes at the current timestamp before jumping the clock.

---

### Scenario 4: Thread-Safe In-Place Evaluation, Late-Bound Paths & Cross-Catalyst Guards

```mermaid
sequenceDiagram
    participant Cat as Catalyst Thread
    participant Tonic as DUT (_tt_fizz_distilling)
    participant Dist as GlobalDistiller
    participant Scen as ttDistillerScenario

    Cat->>Tonic: Execute Sparkle
    Tonic->>Dist: emit_trace(sparkle_start / log / sparkle_end)
    Tonic->>Dist: on_sparkle_end(catalyst)
    Dist->>Scen: on_sparkle_completed(main_cat) [under _scenario_lock + _eval_local]
    Scen->>Scen: Advance _trace_cursor over new traces
    Scen->>Scen: Evaluate Triggers & Current Step (.expect + check)
    alt Step Matched
        Scen->>Scen: _execute_actions(step)
        Scen->>Scen: 1. Run dassert (abort & capture error on fail)
        Scen->>Scen: 2. Run alter_param / trigger_sparkle / callback / queue_fast_forward
        Scen->>Scen: 3. Advance _current_step_idx (or signal stop on abort / yield / done)
    end
```

1. **Thread-Safe Re-Entrancy Guard (`_scenario_lock` + `threading.local()`):**
   When `_tt_fizz_distilling` invokes `distiller.on_sparkle_end(self.catalyst)`, the Distiller checks `self._eval_local.active` (a `threading.local()` flag) **before** acquiring `self._scenario_lock` (`RLock`). Using a per-thread flag instead of a shared boolean guarantees that concurrent background Catalysts wait cleanly on `_scenario_lock` and **never** skip traces while another thread is evaluating a scenario, while still preventing same-thread recursion if `.on_match()` emits a `dlog` or `test_alter` trace.
2. **Thread-Safe Buffer Access:**
   All appends (`emit_trace`) and cursor reads (`get_test_trace`, `slice_test_buffer`, `get_test_buffer_len`) synchronize on `distiller._trace_lock`, keeping `_boot_buffer` draining and `_test_buffer` slicing race-free across Catalysts.
3. **Unified Late-Bound Path Resolver (`_parse_path_expr` & `_resolve_root_tonic`):**
   `check`, `dassert`, and 2-tuple `alter_param` share one tokenizer and resolver:
   * If an expression begins with `@Name`, `_resolve_root_tonic()` first checks `ledger.get_tonic_by_name(Name)` and then falls back to `ttStore.get_instance(Name)`—allowing direct `@sensordata[drive/motor#0/power]` access to any named `ttStore`.
   * Splits remaining segments into attribute lookups (`('attr', name)`) and bracket subscripts (`('sub', key)`), preserving dots inside brackets (`events[-1][.]`) and coercing integer indices for sequences.
   * For `alter_param=(path_expr, value)`, direct attributes route through `tt_test_alter()`, nested attributes use `setattr()`, and subscript terminals execute `container[key] = value` inside `with ctx.override_caller("Tester"):` (thread-isolated via `ContextVar`).
4. **Cross-Catalyst Thread Safety Guard (`_check_catalyst_safety`):**
   Compares `target_tonic.catalyst` against `ledger.context.get_catalyst()`. If they differ and `getattr(target_tonic, "_tt_thread_safe", False)` is `False`, the scenario aborts immediately and re-raises a `RuntimeError` on the main `pytest` thread. Named `ttStore` instances have no `catalyst` attribute and set `_tt_thread_safe = True`, allowing safe reads and writes from any Catalyst.
5. **Error Capture & Single Final Drain:**
   When a step matches, `_execute_actions()` evaluates `dassert` first. Any `AssertionError`, `RuntimeError`, or `ValueError` calls `_abort_with_error()`, marks `step.matched = False`, logs `DASSERT_FAIL`, captures `self._captured_assertion_error`, and signals `main_catalyst.request_yield()`. In `scenario.execute()`'s `finally:` block, a single locked evaluation pass processes any remaining buffered traces before clearing `distiller._active_scenario` and re-raising the captured error in `pytest`.

---

### Scenario 5: `yield_to_test` & `abort` Without Thread Locks

Because `MainCatalyst` has `is_main=True`, `MainCatalyst.start()` does **not** spawn a background thread—it runs directly on the main Python thread when `scenario.execute()` calls `main_catalyst._execution_loop()`.

When a step on `MainCatalyst` matches with `.on_match(yield_to_test=True)`:

1. `_execute_actions()` sets `self._yield_paused = True`.
2. `on_sparkle_completed()` advances `self._current_step_idx` to the next step and calls `main_catalyst.request_yield()` (`self._yield_requested = True`).
3. `_tt_fizz_distilling` returns to `MainCatalyst._process_work_order()`, which flushes `_staging_follow_ups` onto `MainCatalyst._queue`.
4. On the next iteration of `_execution_loop()`, `_pump_once()` sees `self._yield_requested == True`, resets it, and returns `"yield"`.
5. `_execution_loop()` returns immediately without firing `_on_loop_exit()`, `scenario.execute()` freezes `ttTime`, and control returns cleanly to your `pytest` function with `MainCatalyst._queue` intact. Calling `scenario.execute()` again resumes from `self._current_step_idx`.

---

### Scenario 6: Transparent `ttPlacebo` Allocation & Lifecycle Isolation

How does `distiller.substitute(ProductionHardwareService, name="MockHw")` guarantee that **zero** lines of production code execute—even if `ProductionHardwareService` overrides `ttse__on_start`, `ttse__on_service_base_added`, or `ttse__on_finishing`—while preserving `SERVICE` auto-teardown and custom `ttPlacebo` subclasses?

1. **Registration:** `self.distiller.substitute(target_cls, with_tonic=ttPlacebo, name="MockHw")` stores `(replacement_cls, "MockHw")` in `ledger.substitutions[target_cls]`.
2. **Dynamic Proxy Class Synthesis in `ttTonic.__new__`:**
   Under `ttTonic._tt_creation_lock`, TaskTonic synthesizes and caches a proxy class `(replacement_cls, original_cls)` (cleared automatically by `ttLedger._reset_framework()` $\rightarrow$ `ttTonic._reset_caches()`):
   * `isinstance(instance, original_cls)` and `isinstance(instance, replacement_cls)` are **both `True`**.
   * `_tt_flavor` merges `original_cls._resolved_flavor` with `replacement_cls._resolved_flavor` (preserving `"scope": "SERVICE"`, Catalyst settings, etc.).
   * **`_tt_placebo_own_interfaces`** walks `replacement_cls.__mro__` stopping at `ttPlacebo` / `ttTonic` / `object`—capturing **only** Sparkles explicitly defined by the user on a custom `ttPlacebo` subclass, and *never* inheriting `ttTonic` or `original_cls` methods into this set.
3. **Bypassing Production `__init__`:** Because `replacement_cls` (`ttPlacebo`) is first in the MRO, `ttPlacebo.__init__` captures `self.init_args` and `self.init_kwargs` and calls `ttTonic.__init__` directly, skipping `original_cls.__init__`.
4. **Strict Three-Tier Dispatch in `ttPlacebo._get_pure_sparkle()`:**
   * **Tier 1 (Custom `ttPlacebo` Subclass Hook):** If `sparkle_name` is in `_tt_placebo_own_interfaces`, runs the method from `_tt_placebo_replacement_cls._tt_sparkle_map`.
   * **Tier 2 (Core Framework Lifecycle Mechanics):** If `sparkle_name` is in `standard_lifecycle_hooks` (`_ttss__startup_routine`, `_ttss__complete_finish`, `_ttss__set_layer_state`, `_ttss__finish_if_orphaned`, `_ttss__on_service_client_added`, `_ttss__on_service_client_removed`, `ttsc__finish`, `ttse__on_start`, `ttse__on_finishing`, `ttse__on_finished`, `ttse__on_service_base_added`, `ttse__on_remove_service_base`, `ttse__on_infusion_finished`), resolves it directly from **`ttTonic._tt_sparkle_map`**—so framework supervision and Service auto-teardown run cleanly while `original_cls`'s production hooks are completely bypassed.
   * **Tier 3 (All Other Sparkles):** Returns `_dynamic_placebo_runner`, which records `(sparkle_name, args, kwargs)` in `self.recorded_calls`, logs `markers=[sparkle_name, "PLACEBO"]`, and executes any configured `auto_reply` (with optional `ttTimerSingleShot` delay).

---

## 3. Related Guides & Living Blueprints

* **Architecture Overview:** [Framework Architecture & Class Map](framework_architecture_class_map.md) | [Catalyst Engine & Context Routing](catalyst_engine_context_routing.md)
* **Core Concepts:** [8. Logging, Tracing & Testing](../core_concepts/logging_tracing_testing.md)
* **Living Architecture Blueprints:**
  * [04. 2D & Parallel Layer State Machines + Late Binding](traces/04_state_machine_2d_layers.md)
  * [06. Unit Testing a TUT with ttPlacebo](traces/06_placebo_unit_testing.md)

---

## `File: docs/under_the_hood/framework_architecture_class_map.md`

# Framework Architecture & Class Map

If the *Core Concepts* teach you how to brew clean Tonics and enjoy the fizz, *Under the Hood* opens the glass housing of the lab so you can inspect every pipe, burner, and valve.

TaskTonic v0.3 is intentionally built around a **strict separation of concerns**:

* **Active Actors (`ttTonic`):** Stateful application logic that never touches locks or raw OS threads.
* **Lightweight Helpers (`ttDrop` & `ttParcel`):** Consumer-owned timers, Store watchers/collectors, and frozen `__slots__` envelopes that keep the hot path fast.
* **Thread-Free Infrastructure (`ttCatalyst`, `ttLedger`, `ttStore`, `ttTime`):** Standalone, lock-protected engines that deliberately do *not* inherit from `ttTonic`, avoiding circular actor overhead.

---

## 1. Class & Inheritance Map

TaskTonic's public and internal classes organize into **three clean inheritance trees**—one for actors, one for lifecycle-bound Drops, and one for event payloads:

```mermaid
classDiagram
    direction TB

    %% --- 1. Actor Hierarchy (ttTonic) ---
    class ttTonicSparkleMixin {
        <<mixin>>
        +Sparkle dispatch & introspection
    }
    class ttTonicStateMixin {
        <<mixin>>
        +to_state() / to_sub_state()
        +get_state()
    }
    class ttTonicLifecycleMixin {
        <<mixin>>
        +finish() / mark_crucial()
        +Zombie Shield & teardown
    }
    class ttTonic {
        +_tt_flavor: dict
        +ttse__on_start()
        +log()
    }
    class ttFormula {
        +brew()
        +sparkle()
        +creating_formula()
        +creating_starting_tonics()
    }
    class ttStoreProcessor {
        +write_store()
    }
    class ttDistiller {
        <<force_stealth>>
        +create_scenario()
        +substitute()
    }
    class ttScreenPrinter {
        <<force_stealth>>
        +ANSI trace output
    }
    class ttPlacebo {
        <<test double>>
        +init_args / init_kwargs
        +intercepts Sparkles
    }

    ttTonicSparkleMixin <|-- ttTonic
    ttTonicStateMixin <|-- ttTonic
    ttTonicLifecycleMixin <|-- ttTonic
    ttTonic <|-- ttFormula
    ttTonic <|-- ttStoreProcessor
    ttTonic <|-- ttDistiller
    ttTonic <|-- ttScreenPrinter
    ttTonic <|-- ttPlacebo

    %% --- 2. Drop Hierarchy (ttDrop) ---
    class ttDrop {
        <<abstract>>
        +my_tonic
        +catalyst
        +remove()
    }
    class _ttPeriodicTimer {
        <<internal>>
        +start() / stop() / restart()
        +change_timer()
    }
    class ttTimerSingleShot
    class ttTimerRepeat
    class ttTimerPausing {
        +pause() / resume()
    }
    class ScheduledTimers {
        <<TaskTonic.ttCraft>>
        +ttTimerEveryYear
        +ttTimerEveryMonth
        +ttTimerEveryWeek
        +ttTimerEveryDay
        +ttTimerEveryHour
        +ttTimerEveryMinute
    }
    class _ttBaseStoreDrop {
        <<internal>>
        +pause() / resume() / read()
    }
    class ttStoreWatch {
        +pulse / filter / edge_only / stale
    }
    class ttStoreCollector {
        +ringbuffer / periodic / throttle
        +debounce / batch / watermark
    }

    ttDrop <|-- _ttPeriodicTimer
    _ttPeriodicTimer <|-- ttTimerSingleShot
    _ttPeriodicTimer <|-- ttTimerRepeat
    _ttPeriodicTimer <|-- ttTimerPausing
    ttDrop <|-- ScheduledTimers
    ttDrop <|-- _ttBaseStoreDrop
    _ttBaseStoreDrop <|-- ttStoreWatch
    _ttBaseStoreDrop <|-- ttStoreCollector

    %% --- 3. Event Payload Hierarchy (ttParcel) ---
    class ttParcel {
        <<frozen slots>>
        +_tt_safe_copy()
    }
    class ttStartParcel {
        +args / kwargs / payload
    }
    class ttStateParcel {
        +old_state / new_state / layer / payload
    }
    class ttTimerParcel {
        +name / payload / trigger_at
    }
    class ttStoreParcel {
        +val / prev / samples / count / dropped
        +history() / avg() / min() / max()
    }
    class ttServiceParcel {
        +client / client_count / is_first / is_last
    }
    class ttInfusionParcel {
        +infusion / name / id / life_cycle
    }

    ttParcel <|-- ttStartParcel
    ttParcel <|-- ttStateParcel
    ttParcel <|-- ttTimerParcel
    ttParcel <|-- ttStoreParcel
    ttParcel <|-- ttServiceParcel
    ttParcel <|-- ttInfusionParcel
```

### Standalone Infrastructure Classes (Not `ttTonic` Subclasses)

Several foundational classes intentionally stay outside the `ttTonic` tree so they carry zero actor queueing overhead and can be accessed safely from any thread:

| Class | Thread Affinity | Role in the Engine |
| :--- | :--- | :--- |
| **`ttCatalyst`** | `_tt_thread_safe = True` | Owns one OS thread, a lock-free MPSC `collections.deque`, and a sorted `ttDrop` timer wheel. |
| **`ttLedger`** | Lock-protected Singleton | Central bookkeeper tracking active Tonics, Catalysts, Singletons, Services, supervision trees, and `ledger.formula`. |
| **`ttTime`** | Process-wide Clock | Monotonic / virtual clock (`real_time=False`), supporting `fast_forward` and `set_virtual_epoch()`. |
| **`ttContext`** | Thread-local (`threading.local`) | Tracks the currently executing Tonic, Catalyst, init-guard, and caller name during every Sparkle. |
| **`ttStore` / `StoreNode` / `PickSelection`** | `_tt_thread_safe = True` (`RLock`) | Pure hierarchical data tree (anonymous or named Multiton), cached path cursors, and wildcard selectors. |
| **`ttTrigger` / `RangeTrigger`** | Stateless / Lock-safe | Reusable value/hysteresis filters plugged into `ttStoreWatch` and `ttStoreCollector`. |
| **`ttDistillerScenario` / `ttDistillerTrace` / `ttDistillerTraceDoc`** | Testing & Reporting | Declarative DNF test runner, trace slicer, and Markdown/Mermaid documentation builder. |

---

## 2. Runtime Ownership & Thread-Boundary Map

An inheritance diagram shows *what classes are*, not *how live objects own each other across threads*. At runtime, every Tonic lives strictly on **one Catalyst thread**, while `ttLedger` and named `ttStore`s bridge those islands cleanly:

```mermaid
flowchart TB
    subgraph SHARED["Shared Coordination Layer (Lock-Protected, Thread-Independent)"]
        direction LR
        TIME["ttTime<br/>Real / Virtual Clock<br/>+ Virtual Epoch"]
        LEDGER["ttLedger (Singleton)<br/>Active Tonics & Catalysts<br/>Base -> Infusions Tree<br/>Singletons & Services<br/>formula: ttStore()"]
        STORE["ttStore('name') Multiton<br/>RLock Flat-Dict Tree<br/>StoreNode Cursors & Referrals<br/>PickSelection"]
    end

    subgraph MAIN["Main OS Thread — MainCatalyst (DEPLETING)"]
        direction TB
        MQ["MPSC Deque (FIFO + Priority Front)<br/>+ Sorted ttDrop Wheel (bisect)<br/>+ ttContext (Thread-Local)"]
        FORMULA["ttFormula (Root Tonic)"]
        TONIC_A["User ttTonic A<br/>_state_layers (0..N)<br/>_my_drops (Timers / Watches)"]
        TONIC_B["Child Infusion B<br/>(Inherits MainCatalyst)"]
        MQ --> FORMULA
        MQ --> TONIC_A
        MQ --> TONIC_B
        FORMULA -. "supervises" .-> TONIC_A
        TONIC_A -. "supervises / crucial" .-> TONIC_B
    end

    subgraph WORKER["Background OS Thread — WorkerCatalyst (DEPLETING / SUSTAINED)"]
        direction TB
        WQ["MPSC Deque + Sorted ttDrop Wheel<br/>+ ttContext (Thread-Local)"]
        SRV["SERVICE ttTonic / Heavy Worker<br/>_state_layers & _my_drops"]
        PROC["ttStoreProcessor<br/>(Watch / Collector -> Derived Write)"]
        WQ --> SRV
        WQ --> PROC
    end

    subgraph TELEMETRY["Ambient OS Thread — DistillerCatalyst (AMBIENT)"]
        direction TB
        DQ["MPSC Deque (force_stealth)"]
        DIST["ttDistiller (GlobalDistiller)<br/>Trace Buffer & Scenario Engine"]
        PRINTER["ttScreenPrinter<br/>ANSI Terminal Formatter"]
        DQ --> DIST
        DQ --> PRINTER
    end

    %% Ownership & Registration
    LEDGER -. "tracks & coordinates teardown" .-> MAIN
    LEDGER -. "tracks & coordinates teardown" .-> WORKER
    TIME -. "wakes expired Drops" .-> MQ
    TIME -. "wakes expired Drops" .-> WQ

    %% Cross-Catalyst Sparkle Boundary
    TONIC_A -- "ttsc__ / ttse__ / __init__<br/>(_safe_copy boundary)" --> WQ
    SRV -- "ttse__ callback<br/>(_safe_copy boundary)" --> MQ

    %% Reactive Store Dataflow
    TONIC_A -- "writes raw data" --> STORE
    STORE -- "O(1) ingest -> Collector / Watch Drop" --> PROC
    PROC -- "write_store() (source-tagged)" --> STORE
    STORE -- "Watch / Collector Drop" --> TONIC_B

    %% Telemetry Flow
    MQ -. "trace events (FULL / QUIET)<br/>(in-place _tt_fizz_distilling in test mode)" .-> DQ
    WQ -. "trace events" .-> DQ
```

---

## 3. Four Architectural Invariants Worth Knowing

Understanding these four design rules makes the rest of *Under the Hood* click immediately:

1. **Why `ttCatalyst` and `ttStore` Are Not Tonics:**
   Every Tonic needs a Catalyst to fizz. Making `ttCatalyst` or `ttStore` pure, lock-protected Python objects keeps the engine free of bootstrap loops, allows `StoreNode` cursors to be created safely during Pure Python `__init__`, and enables O(1) writes from any thread—including external hardware or network callback threads.
2. **Thread Confinement + Automatic Boundary Isolation (`_safe_copy`):**
   Within a single Catalyst, Sparkles share the same OS thread and pass Python references with zero copying. The moment a Sparkle call or Tonic instantiation crosses from Catalyst A to Catalyst B, TaskTonic automatically isolates mutable containers (`dict`, `list`, `set`, `tuple`) while passing immutable primitives, `ttTonic` references, read-only `memoryview`/NumPy buffers, and `_tt_thread_safe = True` objects zero-copy.
3. **Consumer-Owned Drops (`_my_drops`):**
   Both `ttTimer*` and `ttStoreWatch` / `ttStoreCollector` live on the **consumer's** Catalyst and register inside the consumer Tonic's `_my_drops` set. That single design choice delivers two big wins: automatic leak-free cleanup on `finish()`, and deterministic virtual-time testing across timers, watchdogs, throttles, and debounces.
4. **In-Place Scenario Evaluation (`_tt_fizz_distilling`):**
   In `"testing"` mode, `ttDistillerScenario` does not pause background Catalysts with global barriers. Instead, each Tonic binds `_tt_fizz_distilling` so `check`, `dassert`, and `alter_param` evaluate atomically on the matched Tonic's own thread—and any cross-Catalyst lookup targeting a non-`_tt_thread_safe` object is rejected immediately with a `RuntimeError`.

---

## 4. Deep Dives & Living Blueprints

* **Lifecycle & Locking Mechanics:** [210 - Lifecycle and Initialization](lifecycle_initialization.md)
* **Queue Pump, Clear-Check-Wait & Benchmarks:** [220 - Catalyst Engine and Context Routing](catalyst_engine_context_routing.md)
* **Distiller Engine, Path Resolver & Placebo MRO:** [230 - Distiller and Scenario Engine](distiller_scenario_engine.md)
* **Auto-Generated Runtime Traces:** [Living Architecture Blueprints](traces/index.md) (verified Mermaid sequence and state diagrams generated directly from live v0.3 scenario runs)

---

## `File: docs/under_the_hood/lifecycle_initialization.md`

# Under the Hood: Tonic Lifecycle & Initialization Architecture

From the outside, creating a `ttTonic` feels effortless—subclass `ttTonic`, assign plain attributes in `__init__`, and let the fizz start inside `ttse__on_start()`. Beneath the surface, however, a strict initialization and atomic lifecycle protocol guarantees clean construction, automatic supervision, and race-free teardown.

This document walks through how TaskTonic enforces the **Pure Python `__init__` contract**, handles MRO inheritance and cross-Catalyst argument isolation, coordinates `SINGLETON` and `SERVICE` instantiation, discovers parent-child (`base` $\rightarrow$ `infusion`) topology automatically, and executes atomic teardown cascades behind a tightened Zombie Shield.

---

<div class="tt-tech" markdown="1">

> **From Tonic to Tech**
>
> * **`__init_subclass__` Hook:** *Import-Time Class Meta-Validation, FastCall Arity Pre-Computation & Method Dispatch Table Generation*.
> * **Uniform `_wrap_subclass_init` + `init_guard_scope`:** *Contract-Enforcing Constructor Wrapper* (applied uniformly to `ttTonic.__init__` and every subclass) that runs Pure Python initialization before framework registration and rolls back cleanly on exceptions.
> * **Shared `_tt_singleton_init_lock` & Atomic Ledger Binding:** *Deadlock-Free Singleton/Service Allocation* eliminating AB-BA lock inversion and orphan-vs-new-client races.
> * **Atomic Teardown Cascade & Tightened Zombie Shield:** *Immediate `FINISHING` Ledger Eviction* + *Deterministic Supervision Tree Destruction* + *Service-Catalyst Accounting (`ttServiceParcel`)* + *Non-Crucial Completion Hooks (`ttInfusionParcel`)*.

</div>

---

## 1. The Four Lifecycle Phases (`ttLC`) & Tightened Zombie Shield

Every `ttTonic` instance progresses strictly forward through the `ttLC(IntEnum)` state machine (`_life_cycle` is initialized to `ttLC.LIQUID` immediately inside `ttTonic.__new__`):

| Phase | Value | Meaning & Framework Behavior |
| :--- | :---: | :--- |
| **`ttLC.LIQUID`** | `0` | **Constructing / Queued for Start.** Allocated in `__new__`; stays `LIQUID` throughout Pure Python `__init__` and until `_ttss__startup_routine()` executes on the Tonic's own Catalyst thread. `is_in_use()` is `True`. |
| **`ttLC.SPARKLING`** | `1` | **Active.** `_ttss__startup_routine()` has executed on the Catalyst thread, immediately followed by `ttse__on_start()`. All Sparkles (`ttsc__`, `ttse__`, `tts__`, custom prefixes) are accepted. `is_in_use()` is `True`. |
| **`ttLC.FINISHING`** | `2` | **Shutting Down.** `ledger.mark_finishing(self)` has atomically evicted any `SINGLETON`/`SERVICE` lookup entry and blocked ghost children; `self._tt_fizz` is switched to `_tt_fizz_zombie`. **Only** `_TEARDOWN_FINISHING_SPARKLES` (`ttse__on_exit`, `ttse__on_finishing`, `ttse__on_finished`, `_ttss__set_layer_state`, `_ttss__complete_finish`) may queue or execute. All pending commands and late cross-Catalyst `ttse__` events are dropped. `is_in_use()` is `False`. |
| **`ttLC.FINISHED`** | `3` | **Destroyed.** All Drops are removed, the Tonic is unregistered from its Catalyst and `ttLedger`, and **only** `ttse__on_finished` is allowed through `_TEARDOWN_FINISHED_SPARKLES`. `is_in_use()` is `False`. |

---

## 2. Thread Affinity Across the Lifecycle

A core design promise of TaskTonic is that a Tonic moves onto its own Catalyst thread right after creation, and once **`SPARKLING`** begins, every single piece of actor behavior runs exclusively on that Catalyst thread:

| Lifecycle Stage | Phase (`ttLC`) | Executing Thread | Isolation & Safety Mechanism |
| :--- | :---: | :--- | :--- |
| **`__new__` & Pure Python `__init__`** | `LIQUID` | Caller's thread | `init_guard_scope` blocks framework calls; if the target Catalyst differs from the caller's Catalyst, `init_args`/`init_kwargs` pass through `_safe_copy()` before `__init__` runs. |
| **`_core_init` & `_finalize_tonic_startup`** | `LIQUID` | Caller's thread | Registers atomically under `ledger._lock`, attaches to target `self.catalyst`, and pushes `_ttss__startup_routine()` + `ttse__on_start()` onto the target Catalyst's MPSC deque. |
| **`_ttss__startup_routine` & `ttse__on_start`** | `LIQUID` $\rightarrow$ `SPARKLING` | **Own Catalyst thread** | First code executed inside the Tonic's own execution scope; sets `life_cycle = "SPARKLING"` and activates timers, Drops, children, and initial states. |
| **All runtime Sparkles & State Hooks** | `SPARKLING` | **Own Catalyst thread** | Strictly single-threaded run-to-completion; incoming cross-Catalyst calls are isolated via `_safe_copy()`. |
| **`on_exit`, `on_finishing`, `_ttss__complete_finish`** | `FINISHING` | **Own Catalyst thread** | Zombie Shield drops late commands and events; Drops detach and supervision cascades queue cleanly. |
| **`ttse__on_finished`** | `FINISHED` | **Own Catalyst thread** | Final user hook executed after Ledger unregistration. |

---

## 3. Import-Time Validation (`__init_subclass__`)

Whenever Python loads a class inheriting from `ttTonic`, `ttTonic.__init_subclass__()` runs automatically before a single instance is allocated:

1. **Reserved-Attribute Guard:** Scans `cls.__dict__` for disallowed top-level `_tt_*` configuration attributes outside `_tt_flavor` and fails fast with a `TaskTonicSyntaxError`.
2. **MRO Flavor Merging & Schema Validation:** Walks `reversed(cls.__mro__)` to merge `_tt_flavor` dictionaries from base classes to subclasses, validating every key, type, and allowed value against `flavor_schema`.
3. **Sparkle Routing Table (`_build_sparkle_routing`):** Scans all methods across the MRO:
   * Rejects missing `__` typos (`ttsc_run`) and unknown `tt*` prefixes with exact file and line numbers.
   * Enforces **exactly one `__`** for core prefixes (`ttsc`, `ttse`, `tts`, `_tts`, `_ttss`), while allowing multiple `__` segments for declared custom prefixes in `_tt_custom_prefixes` (e.g., `ttqt_IDLE__btn_start__clicked`).
   * Pre-computes `_tt_call_mode` (`0` = `(self)`, `1` = `(self, parcel)`, `3` = `(self, parcel=default)`, `2` = multi-arg/`*args`/`**kwargs`) for zero-reflection FastCall dispatch.
   * Populates `cls._tt_sparkle_map`, `cls._tt_interfaces`, `cls._tt_states`, `cls._tt_state_labels`, and `cls._tt_all_sparkle_names`.
4. **Uniform `__init__` Wrapping:** Wraps `cls.__init__` with `_wrap_subclass_init`. `ttTonic.__init__` itself is also wrapped at module load time, so subclasses that omit `__init__` or forget to call `super().__init__()` still pass through the exact same lifecycle pipeline.

---

## 4. Allocation (`__new__`), Pure Python `__init__` & Rollback

### Phase A: Allocation & Atomic Resolution in `ttTonic.__new__`

1. **Init-Guard Enforcement:** Immediately calls `assert_not_in_init(f"instantiate '{cls.__name__}'")`. Instantiating a child Tonic, Singleton, or Service from inside another Tonic's `__init__` fails immediately with `RuntimeError: Pure Python __init__ Violation`.
2. **Placebo Substitution (`ledger.get_substitution`):** If `cls` is substituted in `ttDistiller`, dynamically synthesizes (and caches under `ttTonic._tt_creation_lock`) a proxy subclass `(replacement_cls, original_cls)` whose `_tt_placebo_own_interfaces` contains *only* Sparkles explicitly defined on a custom `replacement_cls`.
3. **Scope Resolution:**
   * **Regular Tonics:** Allocates a fresh instance with `_life_cycle = ttLC.LIQUID` and its own `_tt_init_lock`.
   * **`SINGLETON` / `SERVICE`:** Under `ttTonic._tt_creation_lock`:
     * For `SERVICE`, calls `ledger.get_and_bind_service(name, client_id)` atomically so an active Service cannot become orphaned between lookup and binding.
     * For `SINGLETON`, calls `ledger.get_singleton(name)` (which ignores instances in `ledger.finishing_ids`).
     * If an active or pending instance exists, returns it immediately; otherwise allocates a fresh instance and records it in `ttTonic._tt_pending_singletons[name]`.

### Phase B: Pure Python `__init__` & Post-Init Activation (`_wrap_subclass_init`)
When Python invokes `wrapped_init(self, *args, **kwargs)`:

1. **Fast Path for Already-Initialized Singletons/Services:** If `_tt_init_done` is `True`, skips initialization completely and calls `self._tt_handle_new_user(args, kwargs)` (which binds the client and queues `_ttss__on_service_client_added` on the Service's Catalyst).
2. **Deadlock-Free Locking:** Regular Tonics acquire `self._tt_init_lock`; `SINGLETON` and `SERVICE` instances share a single `ttTonic._tt_singleton_init_lock` so concurrent multi-thread initialization can never AB-BA deadlock.
3. **MRO `super().__init__()` Chaining:** Uses `self._tt_active_inits` (a `set` of currently executing `__init__` functions) to pass nested `super().__init__()` calls straight through to `original_init`, reserving post-init registration strictly for the outermost call.
4. **Cross-Catalyst Init Isolation:** If `_needs_init_safe_copy(self, kwargs)` detects that the new Tonic runs on a different Catalyst than the caller, `init_args` and `init_kwargs` (except `catalyst`) are passed through `_safe_copy()` before `original_init` sees them.
5. **Hard Init-Guard Execution:**
   * Temporarily populates `self.__dict__` with cached `_INIT_GUARD_STUBS` for every name in `_tt_all_sparkle_names`, blocking both calling and capturing unbound/unwrapped Sparkle references during `__init__`.
   * Executes `original_init(self, *init_args, **init_kwargs)` inside `with init_guard_scope(self):` (backed by a `threading.local()` in `ttContext.py`).
   * Cleans up all temporary stubs in `finally`.
   * *What IS allowed in `__init__`:* Plain Python attributes, `super().__init__(name=..., catalyst=..., crucial=..., payload=...)`, and thread-safe `ttStore("name")` / `StoreNode` cursor lookups (`.at("path")`).
6. **Post-Init Core Registration (`_core_init`):**
   * Only **after** `original_init` completes without exception does TaskTonic call `self._core_init(final_name, final_cat, scope, crucial=final_crucial)`:
     * Calls `ledger.register_tonic(self, register_base, crucial=crucial, initial_client=...)`, which atomically validates that `register_base` is active (not in `finishing_ids`), assigns `self.id`, records `crucial_infusions`, and registers `SINGLETON`/`SERVICE` entries.
     * Resolves `_force_stealth`, `_configured_log_mode`, `_resolved_log_mode`, and binds `self._tt_fizz` + Sparkle wrappers.
     * Resolves and attaches to `self.catalyst` (re-acquiring up to 3 times if a `DEPLETING` background Catalyst retired concurrently). If Catalyst attachment fails, `self.ledger.unregister_tonic(self.id)` rolls back registration cleanly.
7. **Exception Rollback:** If `original_init` or `_core_init` raises any exception, `self._tt_init_failed = True` is set and `pending_key` is removed from `_tt_pending_singletons`—leaving zero ghost entries in `ttLedger` and allowing subsequent retries.
8. **Startup Finalization (`_finalize_tonic_startup`) & Lazy `ttStartParcel`:**
   * Emits the `"register"` lifecycle trace and queues `_ttss__startup_routine()`.
   * Inspects `_tt_call_mode` of `ttse__on_start`: if mode `0` (`(self)`), calls `self.ttse__on_start()` with zero allocation; otherwise allocates `ttStartParcel(args=init_args, kwargs=init_kwargs, payload=final_payload)` and queues `self.ttse__on_start(parcel)`.
   * Finally, calls `self._tt_handle_new_user(init_args, init_kwargs)` for `SERVICE` instances.

---

## 5. Context Discovery: How a Tonic Finds Its `Base`

When Tonic A instantiates Tonic B inside a Sparkle (`self.child = ChildTonic()`), TaskTonic links them without requiring `parent=self` via a two-stage lookup in `_core_init`:

1. **Primary Lookup — Frame Inspection (`_get_creating_tonic`):** Walks up the active call stack frames (`inspect.currentframe().f_back`) looking for the nearest `self` local variable that is a `ttTonic` (excluding the new child itself).
2. **Secondary Lookup — `ttContext` (`self.ledger.context.get_base()`):** If the child was instantiated inside a standalone helper function with no `self` frame, falls back to the `contextvars.ContextVar("base")` set by the Catalyst when the current Sparkle began.

Checking stack frames first guarantees accurate topology even when Tonic A calls a regular synchronous helper method on Tonic B that spawns Tonic C (Tonic B is recorded as C's parent).

---

## 6. Atomic Teardown Cascade (`_begin_finish_sequence` $\rightarrow$ `_ttss__complete_finish`)

Teardown is initiated either by `self.finish()` / `self.ttsc__finish()` or (for orphaned Services) by `_ttss__finish_if_orphaned()`, which first runs `ledger.try_mark_service_finishing_if_orphaned(self)` atomically on the Service's own Catalyst thread:

1. **Atomic Ledger Eviction (`ledger.mark_finishing(self)`):**
   Adds `self.id` to `ledger.finishing_ids` (so any concurrent `register_tonic(..., base=self)` immediately fails with `RuntimeError: ... is tearing down`) and evicts `ledger.singletons[name]` / `ledger.services[name]` using an identity check (`is self`).
2. **State Reset Before Zombie Shield:**
   Stages `self.to_state(None, layer=layer)` for all active layers and calls `_commit_state_transitions()`, pushing all `ttse_<state>__on_exit` hooks to the front of the Catalyst deque.
3. **Zombie Shield Activation:**
   Sets `self.life_cycle = "FINISHING"` and swaps `self._tt_fizz = self._tt_fizz_zombie`. Any queued commands or non-teardown `ttse__` events arriving from other Catalysts are now silently dropped.
4. **Queueing Teardown Hooks:**
   Queues `self.ttse__on_finishing()` and `self._ttss__complete_finish()` onto the FIFO deque (running strictly after all `on_exit` follow-ups finish).
5. **Topology Unregistration & Cascade (`_ttss__complete_finish`):**
   * Removes every attached `ttDrop` in `self._my_drops` (timers, `ttStoreWatch`, `ttStoreCollector`).
   * Calls `self.catalyst.tonic_unregistered(self)` (triggering Catalyst depletion if this was the last Tonic on a `DEPLETING` Catalyst).
   * Calls `self.ledger.unregister_tonic(self.id)`, which severs links with identity checks (never clobbering a freshly created replacement of the same name) and returns `(success, child_ids, base_id, was_crucial, affected_services, orphaned_services)`.
   * Executes four deterministic notifications in order:
     1. **Active Services (`affected_services`):** Calls `srv._ttss__on_service_client_removed(self)`, which updates `srv._service_clients` on the Service's Catalyst and dispatches `ttse__on_remove_service_base(ttServiceParcel)` as a follow-up.
     2. **Downward Cascade (`child_ids`):** Calls `child.ttsc__finish()` on every child infusion.
     3. **Upward Parent Notification (`base_id`):** If `was_crucial`, calls `base.ttsc__finish()` (fate-sharing). Otherwise, if `base._is_overridden("ttse__on_infusion_finished")` is `True`, queues `base.ttse__on_infusion_finished(ttInfusionParcel(self))`.
     4. **Orphaned Services (`orphaned_services`):** Calls `srv._ttss__finish_if_orphaned()` so the Service atomically re-verifies zero clients before tearing down.
   * Finally sets `self.life_cycle = "FINISHED"` and queues `self.ttse__on_finished()`.

---

## 7. Related Guides & Living Blueprints

* **Architecture Overview:** [Framework Architecture & Class Map](framework_architecture_class_map.md) | [Catalyst Engine & Context Routing](catalyst_engine_context_routing.md)
* **Core Concepts:** [1. Tonics, Formulas & Lifecycle](../core_concepts/tonics_formulas_lifecycle.md) | [5. Singletons & Services](../core_concepts/at_your_service.md)
* **Living Architecture Blueprints:**
  * [01. Single Tonic Lifecycle & Zombie Shield](traces/01_tonic_lifecycle.md)
  * [02. Supervision Tree (Crucial vs. Non-Crucial)](traces/02_supervision_tree.md)
  * [03. Multi-Client SERVICE & Atomic Orphan Teardown](traces/03_service_lifecycle.md)

---

## `File: docs/under_the_hood/traces/01_tonic_lifecycle.md`

# Blueprint 01: Single Tonic Lifecycle & Zombie Shield

Auto-generated from a live `ttDistillerScenario` execution. Demonstrates creation (`LIQUID` -> `SPARKLING`), state entry, command processing, `finish()` teardown (`on_exit` -> `on_finishing` -> `DESTROYED` -> `on_finished`), and the tightened Zombie Shield dropping late commands and `ttse__` callbacks.

### State Transitions: Worker

```mermaid
stateDiagram-v2
    [*] --> active: ttse__on_start
    active --> [*]: ttsc__finish
```

### User-Level Sequence (Application Sparkles)

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant LifecycleDocFormula
    participant Worker
    LifecycleDocFormula->>LifecycleDocFormula: ttse__on_start()
    LifecycleDocFormula->>Worker: ttse__on_start()
    Note over Worker: STATE [active]
    Worker->>Worker: ttse__on_enter()
    Note right of Worker: Worker active (reason=boot_complete) ['ACTIVE_READY']
    Tester->>Worker: ttsc__process()
    Note right of Worker: Processed value=42 ['WORK_DONE']
    Tester->>Worker: ttsc__shutdown()
    Note right of Worker: Shutdown requested -> activating Zombie Shield
    Worker->>Worker: ttsc__finish()
    Worker->>Worker: ttse__on_exit()
    Note right of Worker: Exiting active state cleanly
    Note over Worker: STATE [None]
    Worker->>Worker: ttse__on_finishing()
    Note right of Worker: Running on_finishing cleanup
    Worker->>Worker: ttse__on_finished()
    Note right of Worker: Worker completely finished ['FINISHED_OK']
```

### Under-the-Hood Sequence (Including Internal _ttss__ System Sparkles)

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant LifecycleDocFormula
    participant Worker
    LifecycleDocFormula->>LifecycleDocFormula: _ttss__startup_routine()
    LifecycleDocFormula->>LifecycleDocFormula: ttse__on_start()
    LifecycleDocFormula->>Worker: _ttss__startup_routine()
    LifecycleDocFormula->>Worker: ttse__on_start()
    Note over Worker: STATE [active]
    Worker->>Worker: ttse__on_enter()
    Note right of Worker: Worker active (reason=boot_complete) ['ACTIVE_READY']
    Tester->>Worker: ttsc__process()
    Note right of Worker: Processed value=42 ['WORK_DONE']
    Tester->>Worker: ttsc__shutdown()
    Note right of Worker: Shutdown requested -> activating Zombie Shield
    Worker->>Worker: ttsc__finish()
    Worker->>Worker: ttse__on_exit()
    Note right of Worker: Exiting active state cleanly
    Note over Worker: STATE [None]
    Worker->>Worker: ttse__on_finishing()
    Note right of Worker: Running on_finishing cleanup
    Worker->>Worker: _ttss__complete_finish()
    Worker->>Worker: ttse__on_finished()
    Note right of Worker: Worker completely finished ['FINISHED_OK']
```

### Complete Execution Trace Log

<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px; font-family: Consolas, monospace; font-size: 8px; line-height: 1.35; overflow-x: auto;">
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">=== Scenario Started: &#x27;LifecycleDocFormula&#x27; at 00:00:00.000 ===</span>
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DistillerCatalyst (STARTED: Catalyst [AMBIENT])........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DistillerCatalyst&#x27;, &#x27;mode&#x27;: &#x27;AMBIENT&#x27;}}</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])........... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;MainCatalyst&#x27;, &#x27;mode&#x27;: &#x27;DEPLETING&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 02 - LifecycleDocFormula (CREATED: LifecycleDocFormula &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 2, &#x27;name&#x27;: &#x27;LifecycleDocFormula&#x27;, &#x27;base&#x27;: None, &#x27;type&#x27;: &#x27;LifecycleDocFormula&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0001] 02 - LifecycleDocFormula &lt;--- _ttss__startup_routine (from: System)</span>
<span style="color: #858585;">SC [00:00:00.000-0002] 02 - LifecycleDocFormula &lt;--- ttse__on_start (from: System)</span>
<span style="color: #858585;">SS [00:00:00.000-0001] 02 - LifecycleDocFormula._ttss__startup_routine()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - Worker (CREATED: LifecycleWorker &lt;C: MainCatalyst&gt;).... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Worker&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;LifecycleWorker&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;ttsc__process&#x27;, &#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;ttse__late_external_event&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;ttse__on_exit&#x27;, &#x27;ttsc__shutdown&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_enter&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: [&#x27;active&#x27;]}}</span>
<span style="color: #858585;">SC [00:00:00.000-0003] 03 - Worker &lt;--- _ttss__startup_routine (from: LifecycleDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0004] 03 - Worker &lt;--- ttse__on_start (from: LifecycleDocFormula)</span>
<span style="color: #858585;">SE [00:00:00.000-0001] 02 - LifecycleDocFormula._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0002] 02 - LifecycleDocFormula.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.000-0002] 02 - LifecycleDocFormula.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0003] 03 - Worker._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0003] 03 - Worker._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0004] 03 - Worker.ttse__on_start()</span>
<span style="color: #6a9955;">FS [00:00:00.000-0004] 03 - Worker -&gt; COMMIT PENDING............................... {&#x27;transitions&#x27;: {0: (&#x27;active&#x27;, None)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0004] 03 - Worker.ttse__on_start [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0004] 03 - Worker -&gt; TO STATE [active]</span>
<span style="color: #858585;">SS [00:00:00.000-0005] 03 - Worker[active].ttse__on_enter()........................ {&#x27;args&#x27;: (&lt;ttStateParcel layer=0 (None, None) -&gt; (&#x27;active&#x27;, None) payload=&#x27;boot_complete&#x27;&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0005] 03 - Worker active (reason=boot_complete) [&#x27;ACTIVE_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0005] 03 - Worker[active].ttse__on_enter [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Active -&gt; Process Work&#x27; matched on [tonic=&#x27;Worker&#x27;, on_log_marker=&#x27;ACTIVE_READY&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;Worker.ttsc__process(42)&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0006] 03 - Worker &lt;--- ttsc__process (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0006] 03 - Worker[active].ttsc__process()......................... {&#x27;args&#x27;: (42,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0006] 03 - Processed value=42 [&#x27;WORK_DONE&#x27;] | probes: {&#x27;val&#x27;: 42}</span>
<span style="color: #858585;">SE [00:00:00.000-0006] 03 - Worker[active].ttsc__process [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Work Done -&gt; Initiate Shutdown&#x27; matched on [tonic=&#x27;Worker&#x27;, on_log_marker=&#x27;WORK_DONE&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;Worker.ttsc__shutdown()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0007] 03 - Worker &lt;--- ttsc__shutdown (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0007] 03 - Worker.ttsc__shutdown()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0007] 03 - Shutdown requested -&gt; activating Zombie Shield</span>
<span style="color: #858585;">SC [00:00:00.000-0008] 03 - Worker &lt;--- ttsc__finish (from: Worker)</span>
<span style="color: #858585;">SC [00:00:00.000-0009] 03 - Worker &lt;--- ttsc__process (from: Worker)</span>
<span style="color: #858585;">SC [00:00:00.000-0010] 03 - Worker &lt;--- ttse__late_external_event (from: Worker)</span>
<span style="color: #858585;">SE [00:00:00.000-0007] 03 - Worker.ttsc__shutdown [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0008] 03 - Worker.ttsc__finish()</span>
<span style="color: #6a9955;">FS [00:00:00.000-0008] 03 - Worker -&gt; COMMIT PENDING............................... {&#x27;transitions&#x27;: {0: (None, None)}}</span>
<span style="color: #858585;">SC [00:00:00.000-0012] 03 - Worker &lt;--- ttse__on_finishing (from: Worker)</span>
<span style="color: #858585;">SC [00:00:00.000-0013] 03 - Worker &lt;--- _ttss__complete_finish (from: Worker)</span>
<span style="color: #858585;">SE [00:00:00.000-0008] 03 - Worker.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0011] 03 - Worker[active].ttse__on_exit()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0011] 03 - Exiting active state cleanly</span>
<span style="color: #858585;">SE [00:00:00.000-0011] 03 - Worker[active].ttse__on_exit [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0008] 03 - Worker -&gt; TO STATE [None]</span>
<span style="color: #858585;">SS [00:00:00.000-0012] 03 - Worker.ttse__on_finishing()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0012] 03 - Running on_finishing cleanup</span>
<span style="color: #858585;">SE [00:00:00.000-0012] 03 - Worker.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0013] 03 - Worker._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - Worker (DESTROYED)..................................... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Worker&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.000-0014] 03 - Worker &lt;--- ttse__on_finished (from: Worker)</span>
<span style="color: #858585;">SE [00:00:00.000-0013] 03 - Worker._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0014] 03 - Worker.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0014] 03 - Worker completely finished [&#x27;FINISHED_OK&#x27;]</span>
</pre>


---

## `File: docs/under_the_hood/traces/02_supervision_tree.md`

# Blueprint 02: Supervision Tree (Crucial vs. Non-Crucial)

Shows how TaskTonic manages parent-child lifecycles: finishing a non-crucial child (`TempChild`) keeps `Supervisor` alive and delivers a `ttInfusionParcel` to `ttse__on_infusion_finished`. Finishing a `crucial=True` child (`CrucialChild`) cascades teardown upward to `Supervisor` and downward to remaining siblings (`SiblingChild`).

### Supervision Tree Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant Supervisor
    participant TempChild
    participant CrucialChild
    participant SiblingChild
    TreeDocFormula->>Supervisor: ttse__on_start()
    Note right of Supervisor: Supervision tree built ['TREE_READY']
    Supervisor->>TempChild: ttse__on_start()
    Note right of TempChild: TempChild online ['TempChild_READY']
    Supervisor->>CrucialChild: ttse__on_start()
    Note right of CrucialChild: CrucialChild online ['CrucialChild_READY']
    Supervisor->>SiblingChild: ttse__on_start()
    Note right of SiblingChild: SiblingChild online ['SiblingChild_READY']
    Tester->>TempChild: ttsc__finish()
    TempChild->>TempChild: ttse__on_finishing()
    TempChild->>Supervisor: ttse__on_infusion_finished()
    Note right of Supervisor: Observed non-crucial finish: TempChild (id=4) ['INFUSION_NOTIFIED']
    TempChild->>TempChild: ttse__on_finished()
    Note right of TempChild: TempChild finished ['TempChild_DONE']
    Tester->>CrucialChild: ttsc__finish()
    CrucialChild->>CrucialChild: ttse__on_finishing()
    CrucialChild->>Supervisor: ttsc__finish()
    CrucialChild->>CrucialChild: ttse__on_finished()
    Note right of CrucialChild: CrucialChild finished ['CrucialChild_DONE']
    Supervisor->>Supervisor: ttse__on_finishing()
    Supervisor->>SiblingChild: ttsc__finish()
    Supervisor->>Supervisor: ttse__on_finished()
    Note right of Supervisor: Supervisor finished via crucial cascade ['SUPERVISOR_DONE']
    SiblingChild->>SiblingChild: ttse__on_finishing()
    SiblingChild->>SiblingChild: ttse__on_finished()
    Note right of SiblingChild: SiblingChild finished ['SiblingChild_DONE']
```

### Complete Execution Trace Log

<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px; font-family: Consolas, monospace; font-size: 8px; line-height: 1.35; overflow-x: auto;">
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">=== Scenario Started: &#x27;TreeDocFormula&#x27; at 00:00:00.000 ===</span>
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DistillerCatalyst (STARTED: Catalyst [AMBIENT])........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DistillerCatalyst&#x27;, &#x27;mode&#x27;: &#x27;AMBIENT&#x27;}}</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])........... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;MainCatalyst&#x27;, &#x27;mode&#x27;: &#x27;DEPLETING&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 02 - TreeDocFormula (CREATED: TreeDocFormula &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 2, &#x27;name&#x27;: &#x27;TreeDocFormula&#x27;, &#x27;base&#x27;: None, &#x27;type&#x27;: &#x27;TreeDocFormula&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0019] 02 - TreeDocFormula &lt;--- _ttss__startup_routine (from: System)</span>
<span style="color: #858585;">SC [00:00:00.000-0020] 02 - TreeDocFormula &lt;--- ttse__on_start (from: System)</span>
<span style="color: #858585;">SS [00:00:00.000-0019] 02 - TreeDocFormula._ttss__startup_routine()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - Supervisor (CREATED: SupervisorParent &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Supervisor&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;SupervisorParent&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0021] 03 - Supervisor &lt;--- _ttss__startup_routine (from: TreeDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0022] 03 - Supervisor &lt;--- ttse__on_start (from: TreeDocFormula)</span>
<span style="color: #858585;">SE [00:00:00.000-0019] 02 - TreeDocFormula._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0020] 02 - TreeDocFormula.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.000-0020] 02 - TreeDocFormula.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0021] 03 - Supervisor._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0021] 03 - Supervisor._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0022] 03 - Supervisor.ttse__on_start()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 04 - TempChild (CREATED: ChildWorker &lt;C: MainCatalyst&gt;)..... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 4, &#x27;name&#x27;: &#x27;TempChild&#x27;, &#x27;base&#x27;: 3, &#x27;type&#x27;: &#x27;ChildWorker&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0023] 04 - TempChild &lt;--- _ttss__startup_routine (from: Supervisor)</span>
<span style="color: #858585;">SC [00:00:00.000-0024] 04 - TempChild &lt;--- ttse__on_start (from: Supervisor)</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 05 - CrucialChild (CREATED: ChildWorker &lt;C: MainCatalyst&gt;).. {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 5, &#x27;name&#x27;: &#x27;CrucialChild&#x27;, &#x27;base&#x27;: 3, &#x27;type&#x27;: &#x27;ChildWorker&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0025] 05 - CrucialChild &lt;--- _ttss__startup_routine (from: Supervisor)</span>
<span style="color: #858585;">SC [00:00:00.000-0026] 05 - CrucialChild &lt;--- ttse__on_start (from: Supervisor)</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 06 - SiblingChild (CREATED: ChildWorker &lt;C: MainCatalyst&gt;).. {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 6, &#x27;name&#x27;: &#x27;SiblingChild&#x27;, &#x27;base&#x27;: 3, &#x27;type&#x27;: &#x27;ChildWorker&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0027] 06 - SiblingChild &lt;--- _ttss__startup_routine (from: Supervisor)</span>
<span style="color: #858585;">SC [00:00:00.000-0028] 06 - SiblingChild &lt;--- ttse__on_start (from: Supervisor)</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0022] 03 - Supervision tree built [&#x27;TREE_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0022] 03 - Supervisor.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0023] 04 - TempChild._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0023] 04 - TempChild._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0024] 04 - TempChild.ttse__on_start()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0024] 04 - TempChild online [&#x27;TempChild_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0024] 04 - TempChild.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0025] 05 - CrucialChild._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0025] 05 - CrucialChild._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0026] 05 - CrucialChild.ttse__on_start()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0026] 05 - CrucialChild online [&#x27;CrucialChild_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0026] 05 - CrucialChild.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0027] 06 - SiblingChild._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0027] 06 - SiblingChild._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0028] 06 - SiblingChild.ttse__on_start()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0028] 06 - SiblingChild online [&#x27;SiblingChild_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0028] 06 - SiblingChild.ttse__on_start [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Tree Online -&gt; Finish Non-Crucial TempChild&#x27; matched on [tonic=&#x27;TempChild&#x27;, on_log_marker=&#x27;TempChild_READY&#x27;] AND [tonic=&#x27;CrucialChild&#x27;, on_log_marker=&#x27;CrucialChild_READY&#x27;] AND [tonic=&#x27;SiblingChild&#x27;, on_log_marker=&#x27;SiblingChild_READY&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;TempChild.ttsc__finish()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0029] 04 - TempChild &lt;--- ttsc__finish (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0029] 04 - TempChild.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.000-0030] 04 - TempChild &lt;--- ttse__on_finishing (from: TempChild)</span>
<span style="color: #858585;">SC [00:00:00.000-0031] 04 - TempChild &lt;--- _ttss__complete_finish (from: TempChild)</span>
<span style="color: #858585;">SE [00:00:00.000-0029] 04 - TempChild.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0030] 04 - TempChild.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.000-0030] 04 - TempChild.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0031] 04 - TempChild._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 04 - TempChild (DESTROYED).................................. {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 4, &#x27;name&#x27;: &#x27;TempChild&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.000-0032] 03 - Supervisor &lt;--- ttse__on_infusion_finished (from: TempChild)</span>
<span style="color: #858585;">SC [00:00:00.000-0033] 04 - TempChild &lt;--- ttse__on_finished (from: TempChild)</span>
<span style="color: #858585;">SE [00:00:00.000-0031] 04 - TempChild._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0032] 03 - Supervisor.ttse__on_infusion_finished()................ {&#x27;args&#x27;: (&lt;ttInfusionParcel &#x27;TempChild&#x27; id=4&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0032] 03 - Observed non-crucial finish: TempChild (id=4) [&#x27;INFUSION_NOTIFIED&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0032] 03 - Supervisor.ttse__on_infusion_finished [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Supervisor Receives ttInfusionParcel -&gt; Finish CrucialChild&#x27; matched on [tonic=&#x27;Supervisor&#x27;, on_log_marker=&#x27;INFUSION_NOTIFIED&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;CrucialChild.ttsc__finish()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0034] 05 - CrucialChild &lt;--- ttsc__finish (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0033] 04 - TempChild.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0033] 04 - TempChild finished [&#x27;TempChild_DONE&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0033] 04 - TempChild.ttse__on_finished [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0034] 05 - CrucialChild.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.001-0035] 05 - CrucialChild &lt;--- ttse__on_finishing (from: CrucialChild)</span>
<span style="color: #858585;">SC [00:00:00.001-0036] 05 - CrucialChild &lt;--- _ttss__complete_finish (from: CrucialChild)</span>
<span style="color: #858585;">SE [00:00:00.001-0034] 05 - CrucialChild.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0035] 05 - CrucialChild.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.001-0035] 05 - CrucialChild.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0036] 05 - CrucialChild._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.001-----] 05 - CrucialChild (DESTROYED)............................... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 5, &#x27;name&#x27;: &#x27;CrucialChild&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.001-0037] 03 - Supervisor &lt;--- ttsc__finish (from: CrucialChild)</span>
<span style="color: #858585;">SC [00:00:00.001-0038] 05 - CrucialChild &lt;--- ttse__on_finished (from: CrucialChild)</span>
<span style="color: #858585;">SE [00:00:00.001-0036] 05 - CrucialChild._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0037] 03 - Supervisor.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.001-0039] 03 - Supervisor &lt;--- ttse__on_finishing (from: Supervisor)</span>
<span style="color: #858585;">SC [00:00:00.001-0040] 03 - Supervisor &lt;--- _ttss__complete_finish (from: Supervisor)</span>
<span style="color: #858585;">SE [00:00:00.001-0037] 03 - Supervisor.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0038] 05 - CrucialChild.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0038] 05 - CrucialChild finished [&#x27;CrucialChild_DONE&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.001-0038] 05 - CrucialChild.ttse__on_finished [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0039] 03 - Supervisor.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.001-0039] 03 - Supervisor.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0040] 03 - Supervisor._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.001-----] 03 - Supervisor (DESTROYED)................................. {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Supervisor&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.001-0041] 06 - SiblingChild &lt;--- ttsc__finish (from: Supervisor)</span>
<span style="color: #858585;">SC [00:00:00.001-0042] 03 - Supervisor &lt;--- ttse__on_finished (from: Supervisor)</span>
<span style="color: #858585;">SE [00:00:00.001-0040] 03 - Supervisor._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0041] 06 - SiblingChild.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.001-0043] 06 - SiblingChild &lt;--- ttse__on_finishing (from: SiblingChild)</span>
<span style="color: #858585;">SC [00:00:00.001-0044] 06 - SiblingChild &lt;--- _ttss__complete_finish (from: SiblingChild)</span>
<span style="color: #858585;">SE [00:00:00.001-0041] 06 - SiblingChild.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0042] 03 - Supervisor.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0042] 03 - Supervisor finished via crucial cascade [&#x27;SUPERVISOR_DONE&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.001-0042] 03 - Supervisor.ttse__on_finished [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0043] 06 - SiblingChild.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.001-0043] 06 - SiblingChild.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0044] 06 - SiblingChild._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.001-----] 06 - SiblingChild (DESTROYED)............................... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 6, &#x27;name&#x27;: &#x27;SiblingChild&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.001-0045] 06 - SiblingChild &lt;--- ttse__on_finished (from: SiblingChild)</span>
<span style="color: #858585;">SE [00:00:00.001-0044] 06 - SiblingChild._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0045] 06 - SiblingChild.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0045] 06 - SiblingChild finished [&#x27;SiblingChild_DONE&#x27;]</span>
</pre>


---

## `File: docs/under_the_hood/traces/03_service_lifecycle.md`

# Blueprint 03: Multi-Client SERVICE & Atomic Orphan Teardown

Demonstrates `scope: 'SERVICE'` with three clients passing per-client arguments via `ttServiceParcel`, incremental disconnects, and atomic `_ttss__finish_if_orphaned()` shutdown once the final client disconnects.

### Service Lifecycle Sequence (With Internal _ttss__ Accounting)

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant Client_1
    participant Client_2
    participant Client_3
    participant BusService
    ServiceDocFormula->>Client_1: _ttss__startup_routine()
    ServiceDocFormula->>Client_1: ttse__on_start()
    ServiceDocFormula->>Client_2: _ttss__startup_routine()
    ServiceDocFormula->>Client_2: ttse__on_start()
    ServiceDocFormula->>Client_3: _ttss__startup_routine()
    ServiceDocFormula->>Client_3: ttse__on_start()
    Client_1->>BusService: _ttss__startup_routine()
    Client_1->>BusService: ttse__on_start()
    Note right of BusService: BusService initialized ['SRV_START']
    Client_1->>BusService: _ttss__on_service_client_added()
    BusService->>BusService: ttse__on_service_base_added()
    Note right of BusService: Connected Client_1 (addr=1, count=1, first=True) ['SRV_ADD_1']
    Client_2->>BusService: _ttss__on_service_client_added()
    BusService->>BusService: ttse__on_service_base_added()
    Note right of BusService: Connected Client_2 (addr=2, count=2, first=False) ['SRV_ADD_2']
    Client_3->>BusService: _ttss__on_service_client_added()
    BusService->>BusService: ttse__on_service_base_added()
    Note right of BusService: Connected Client_3 (addr=3, count=3, first=False) ['SRV_ADD_3']
    Tester->>Client_1: ttsc__finish()
    Client_1->>Client_1: ttse__on_finishing()
    Client_1->>Client_1: _ttss__complete_finish()
    Client_1->>BusService: _ttss__on_service_client_removed()
    BusService->>BusService: ttse__on_remove_service_base()
    Note right of BusService: Disconnected Client_1 (count=2, last=False) ['SRV_REM_Client_1']
    Client_1->>Client_1: ttse__on_finished()
    Note right of Client_1: Client_1 offline ['Client_1_OFF']
    Tester->>Client_2: ttsc__finish()
    Client_2->>Client_2: ttse__on_finishing()
    Client_2->>Client_2: _ttss__complete_finish()
    Client_2->>BusService: _ttss__on_service_client_removed()
    BusService->>BusService: ttse__on_remove_service_base()
    Note right of BusService: Disconnected Client_2 (count=1, last=False) ['SRV_REM_Client_2']
    Client_2->>Client_2: ttse__on_finished()
    Note right of Client_2: Client_2 offline ['Client_2_OFF']
    Tester->>Client_3: ttsc__finish()
    Client_3->>Client_3: ttse__on_finishing()
    Client_3->>Client_3: _ttss__complete_finish()
    Client_3->>BusService: _ttss__on_service_client_removed()
    BusService->>BusService: ttse__on_remove_service_base()
    Note right of BusService: Disconnected Client_3 (count=0, last=True) ['SRV_REM_Client_3']
    Client_3->>BusService: _ttss__finish_if_orphaned()
    Client_3->>Client_3: ttse__on_finished()
    Note right of Client_3: Client_3 offline ['Client_3_OFF']
    BusService->>BusService: ttse__on_finishing()
    BusService->>BusService: _ttss__complete_finish()
    BusService->>BusService: ttse__on_finished()
    Note right of BusService: BusService auto-closed on zero clients ['SRV_FINISHED']
```

### Complete Execution Trace Log

<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px; font-family: Consolas, monospace; font-size: 8px; line-height: 1.35; overflow-x: auto;">
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">=== Scenario Started: &#x27;ServiceDocFormula&#x27; at 00:00:00.000 ===</span>
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DistillerCatalyst (STARTED: Catalyst [AMBIENT])........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DistillerCatalyst&#x27;, &#x27;mode&#x27;: &#x27;AMBIENT&#x27;}}</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])........... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;MainCatalyst&#x27;, &#x27;mode&#x27;: &#x27;DEPLETING&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 02 - ServiceDocFormula (CREATED: ServiceDocFormula &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 2, &#x27;name&#x27;: &#x27;ServiceDocFormula&#x27;, &#x27;base&#x27;: None, &#x27;type&#x27;: &#x27;ServiceDocFormula&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0050] 02 - ServiceDocFormula &lt;--- _ttss__startup_routine (from: System)</span>
<span style="color: #858585;">SC [00:00:00.000-0051] 02 - ServiceDocFormula &lt;--- ttse__on_start (from: System)</span>
<span style="color: #858585;">SS [00:00:00.000-0050] 02 - ServiceDocFormula._ttss__startup_routine()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - Client_1 (CREATED: BusClient &lt;C: MainCatalyst&gt;)........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Client_1&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;BusClient&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0052] 03 - Client_1 &lt;--- _ttss__startup_routine (from: ServiceDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0053] 03 - Client_1 &lt;--- ttse__on_start (from: ServiceDocFormula)</span>
<span style="color: #569cd6;">FL [00:00:00.002-----] 04 - Client_2 (CREATED: BusClient &lt;C: MainCatalyst&gt;)........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 4, &#x27;name&#x27;: &#x27;Client_2&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;BusClient&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.002-0054] 04 - Client_2 &lt;--- _ttss__startup_routine (from: ServiceDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.002-0055] 04 - Client_2 &lt;--- ttse__on_start (from: ServiceDocFormula)</span>
<span style="color: #569cd6;">FL [00:00:00.002-----] 05 - Client_3 (CREATED: BusClient &lt;C: MainCatalyst&gt;)........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 5, &#x27;name&#x27;: &#x27;Client_3&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;BusClient&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.002-0056] 05 - Client_3 &lt;--- _ttss__startup_routine (from: ServiceDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.002-0057] 05 - Client_3 &lt;--- ttse__on_start (from: ServiceDocFormula)</span>
<span style="color: #858585;">SE [00:00:00.002-0050] 02 - ServiceDocFormula._ttss__startup_routine [in 0.003s]</span>
<span style="color: #858585;">SS [00:00:00.002-0051] 02 - ServiceDocFormula.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.002-0051] 02 - ServiceDocFormula.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0052] 03 - Client_1._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.002-0052] 03 - Client_1._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0053] 03 - Client_1.ttse__on_start()</span>
<span style="color: #569cd6;">FL [00:00:00.002-----] 06 - BusService (CREATED: SharedBusService &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 6, &#x27;name&#x27;: &#x27;BusService&#x27;, &#x27;base&#x27;: 3, &#x27;type&#x27;: &#x27;SharedBusService&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.002-0058] 06 - BusService &lt;--- _ttss__startup_routine (from: Client_1)</span>
<span style="color: #858585;">SC [00:00:00.002-0059] 06 - BusService &lt;--- ttse__on_start (from: Client_1)</span>
<span style="color: #858585;">SC [00:00:00.002-0060] 06 - BusService &lt;--- _ttss__on_service_client_added (from: Client_1)</span>
<span style="color: #858585;">SE [00:00:00.002-0053] 03 - Client_1.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0054] 04 - Client_2._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.002-0054] 04 - Client_2._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0055] 04 - Client_2.ttse__on_start()</span>
<span style="color: #858585;">SC [00:00:00.002-0061] 06 - BusService &lt;--- _ttss__on_service_client_added (from: Client_2)</span>
<span style="color: #858585;">SE [00:00:00.002-0055] 04 - Client_2.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0056] 05 - Client_3._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.002-0056] 05 - Client_3._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0057] 05 - Client_3.ttse__on_start()</span>
<span style="color: #858585;">SC [00:00:00.002-0062] 06 - BusService &lt;--- _ttss__on_service_client_added (from: Client_3)</span>
<span style="color: #858585;">SE [00:00:00.002-0057] 05 - Client_3.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.002-0058] 06 - BusService._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.002-0058] 06 - BusService._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0059] 06 - BusService.ttse__on_start()</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0059] 06 - BusService initialized [&#x27;SRV_START&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0059] 06 - BusService.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0060] 06 - BusService._ttss__on_service_client_added()............ {&#x27;args&#x27;: (&lt;__main__._generate_03_service_lifecycle.&lt;locals&gt;.BusClient object at 0x0000018EFBB5C6E0&gt;, (), {&#x27;addr&#x27;: 1})}</span>
<span style="color: #858585;">SE [00:00:00.003-0060] 06 - BusService._ttss__on_service_client_added [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0063] 06 - BusService.ttse__on_service_base_added()............... {&#x27;args&#x27;: (&lt;ttServiceParcel client=&#x27;Client_1&#x27; count=1 new=True&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0063] 06 - Connected Client_1 (addr=1, count=1, first=True) [&#x27;SRV_ADD_1&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0063] 06 - BusService.ttse__on_service_base_added [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0061] 06 - BusService._ttss__on_service_client_added()............ {&#x27;args&#x27;: (&lt;__main__._generate_03_service_lifecycle.&lt;locals&gt;.BusClient object at 0x0000018EFBB4E710&gt;, (), {&#x27;addr&#x27;: 2})}</span>
<span style="color: #858585;">SE [00:00:00.003-0061] 06 - BusService._ttss__on_service_client_added [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0064] 06 - BusService.ttse__on_service_base_added()............... {&#x27;args&#x27;: (&lt;ttServiceParcel client=&#x27;Client_2&#x27; count=2 new=True&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0064] 06 - Connected Client_2 (addr=2, count=2, first=False) [&#x27;SRV_ADD_2&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0064] 06 - BusService.ttse__on_service_base_added [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0062] 06 - BusService._ttss__on_service_client_added()............ {&#x27;args&#x27;: (&lt;__main__._generate_03_service_lifecycle.&lt;locals&gt;.BusClient object at 0x0000018EFB617ED0&gt;, (), {&#x27;addr&#x27;: 3})}</span>
<span style="color: #858585;">SE [00:00:00.003-0062] 06 - BusService._ttss__on_service_client_added [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0065] 06 - BusService.ttse__on_service_base_added()............... {&#x27;args&#x27;: (&lt;ttServiceParcel client=&#x27;Client_3&#x27; count=3 new=True&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0065] 06 - Connected Client_3 (addr=3, count=3, first=False) [&#x27;SRV_ADD_3&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0065] 06 - BusService.ttse__on_service_base_added [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.003-----] ?? - Tester - Step &#x27;All 3 Clients Connected -&gt; Finish Client_1&#x27; matched on [tonic=&#x27;BusService&#x27;, on_log_marker=&#x27;SRV_ADD_3&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.003-----] ?? - Tester - Action: Triggered sparkle &#x27;Client_1.ttsc__finish()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.003-0066] 03 - Client_1 &lt;--- ttsc__finish (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.003-0066] 03 - Client_1.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.003-0067] 03 - Client_1 &lt;--- ttse__on_finishing (from: Client_1)</span>
<span style="color: #858585;">SC [00:00:00.003-0068] 03 - Client_1 &lt;--- _ttss__complete_finish (from: Client_1)</span>
<span style="color: #858585;">SE [00:00:00.003-0066] 03 - Client_1.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0067] 03 - Client_1.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.003-0067] 03 - Client_1.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0068] 03 - Client_1._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.003-----] 03 - Client_1 (DESTROYED)................................... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Client_1&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.003-0069] 06 - BusService &lt;--- _ttss__on_service_client_removed (from: Client_1)</span>
<span style="color: #858585;">SC [00:00:00.003-0070] 03 - Client_1 &lt;--- ttse__on_finished (from: Client_1)</span>
<span style="color: #858585;">SE [00:00:00.003-0068] 03 - Client_1._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0069] 06 - BusService._ttss__on_service_client_removed().......... {&#x27;args&#x27;: (&lt;__main__._generate_03_service_lifecycle.&lt;locals&gt;.BusClient object at 0x0000018EFBB5C6E0&gt;,)}</span>
<span style="color: #858585;">SE [00:00:00.003-0069] 06 - BusService._ttss__on_service_client_removed [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0071] 06 - BusService.ttse__on_remove_service_base().............. {&#x27;args&#x27;: (&lt;ttServiceParcel client=&#x27;Client_1&#x27; count=2 new=False&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0071] 06 - Disconnected Client_1 (count=2, last=False) [&#x27;SRV_REM_Client_1&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0071] 06 - BusService.ttse__on_remove_service_base [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.003-----] ?? - Tester - Step &#x27;Client_1 Removed -&gt; Finish Client_2&#x27; matched on [tonic=&#x27;BusService&#x27;, on_log_marker=&#x27;SRV_REM_Client_1&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.003-----] ?? - Tester - Action: Triggered sparkle &#x27;Client_2.ttsc__finish()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.003-0072] 04 - Client_2 &lt;--- ttsc__finish (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.003-0070] 03 - Client_1.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0070] 03 - Client_1 offline [&#x27;Client_1_OFF&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0070] 03 - Client_1.ttse__on_finished [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0072] 04 - Client_2.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.003-0073] 04 - Client_2 &lt;--- ttse__on_finishing (from: Client_2)</span>
<span style="color: #858585;">SC [00:00:00.003-0074] 04 - Client_2 &lt;--- _ttss__complete_finish (from: Client_2)</span>
<span style="color: #858585;">SE [00:00:00.003-0072] 04 - Client_2.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0073] 04 - Client_2.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.003-0073] 04 - Client_2.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0074] 04 - Client_2._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.003-----] 04 - Client_2 (DESTROYED)................................... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 4, &#x27;name&#x27;: &#x27;Client_2&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.003-0075] 06 - BusService &lt;--- _ttss__on_service_client_removed (from: Client_2)</span>
<span style="color: #858585;">SC [00:00:00.003-0076] 04 - Client_2 &lt;--- ttse__on_finished (from: Client_2)</span>
<span style="color: #858585;">SE [00:00:00.003-0074] 04 - Client_2._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0075] 06 - BusService._ttss__on_service_client_removed().......... {&#x27;args&#x27;: (&lt;__main__._generate_03_service_lifecycle.&lt;locals&gt;.BusClient object at 0x0000018EFBB4E710&gt;,)}</span>
<span style="color: #858585;">SE [00:00:00.003-0075] 06 - BusService._ttss__on_service_client_removed [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0077] 06 - BusService.ttse__on_remove_service_base().............. {&#x27;args&#x27;: (&lt;ttServiceParcel client=&#x27;Client_2&#x27; count=1 new=False&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0077] 06 - Disconnected Client_2 (count=1, last=False) [&#x27;SRV_REM_Client_2&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0077] 06 - BusService.ttse__on_remove_service_base [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.003-----] ?? - Tester - Step &#x27;Client_2 Removed -&gt; Finish Client_3&#x27; matched on [tonic=&#x27;BusService&#x27;, on_log_marker=&#x27;SRV_REM_Client_2&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.003-----] ?? - Tester - Action: Triggered sparkle &#x27;Client_3.ttsc__finish()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.003-0078] 05 - Client_3 &lt;--- ttsc__finish (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.003-0076] 04 - Client_2.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0076] 04 - Client_2 offline [&#x27;Client_2_OFF&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0076] 04 - Client_2.ttse__on_finished [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0078] 05 - Client_3.ttsc__finish()</span>
<span style="color: #858585;">SC [00:00:00.003-0079] 05 - Client_3 &lt;--- ttse__on_finishing (from: Client_3)</span>
<span style="color: #858585;">SC [00:00:00.003-0080] 05 - Client_3 &lt;--- _ttss__complete_finish (from: Client_3)</span>
<span style="color: #858585;">SE [00:00:00.003-0078] 05 - Client_3.ttsc__finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0079] 05 - Client_3.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.003-0079] 05 - Client_3.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0080] 05 - Client_3._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.003-----] 05 - Client_3 (DESTROYED)................................... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 5, &#x27;name&#x27;: &#x27;Client_3&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.003-0081] 06 - BusService &lt;--- _ttss__on_service_client_removed (from: Client_3)</span>
<span style="color: #858585;">SC [00:00:00.003-0082] 06 - BusService &lt;--- _ttss__finish_if_orphaned (from: Client_3)</span>
<span style="color: #858585;">SC [00:00:00.003-0083] 05 - Client_3 &lt;--- ttse__on_finished (from: Client_3)</span>
<span style="color: #858585;">SE [00:00:00.003-0080] 05 - Client_3._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0081] 06 - BusService._ttss__on_service_client_removed().......... {&#x27;args&#x27;: (&lt;__main__._generate_03_service_lifecycle.&lt;locals&gt;.BusClient object at 0x0000018EFB617ED0&gt;,)}</span>
<span style="color: #858585;">SE [00:00:00.003-0081] 06 - BusService._ttss__on_service_client_removed [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0084] 06 - BusService.ttse__on_remove_service_base().............. {&#x27;args&#x27;: (&lt;ttServiceParcel client=&#x27;Client_3&#x27; count=0 new=False&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0084] 06 - Disconnected Client_3 (count=0, last=True) [&#x27;SRV_REM_Client_3&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0084] 06 - BusService.ttse__on_remove_service_base [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0082] 06 - BusService._ttss__finish_if_orphaned()</span>
<span style="color: #858585;">SC [00:00:00.003-0085] 06 - BusService &lt;--- ttse__on_finishing (from: BusService)</span>
<span style="color: #858585;">SC [00:00:00.003-0086] 06 - BusService &lt;--- _ttss__complete_finish (from: BusService)</span>
<span style="color: #858585;">SE [00:00:00.003-0082] 06 - BusService._ttss__finish_if_orphaned [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.003-0083] 05 - Client_3.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.003-0083] 05 - Client_3 offline [&#x27;Client_3_OFF&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.003-0083] 05 - Client_3.ttse__on_finished [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.004-0085] 06 - BusService.ttse__on_finishing()</span>
<span style="color: #858585;">SE [00:00:00.004-0085] 06 - BusService.ttse__on_finishing [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.004-0086] 06 - BusService._ttss__complete_finish()</span>
<span style="color: #569cd6;">FL [00:00:00.004-----] 06 - BusService (DESTROYED)................................. {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;destruction&#x27;, &#x27;id&#x27;: 6, &#x27;name&#x27;: &#x27;BusService&#x27;}}</span>
<span style="color: #858585;">SC [00:00:00.004-0087] 06 - BusService &lt;--- ttse__on_finished (from: BusService)</span>
<span style="color: #858585;">SE [00:00:00.004-0086] 06 - BusService._ttss__complete_finish [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.004-0087] 06 - BusService.ttse__on_finished()</span>
<span style="color: #4ec9b0;">SL [00:00:00.004-0087] 06 - BusService auto-closed on zero clients [&#x27;SRV_FINISHED&#x27;]</span>
</pre>


---

## `File: docs/under_the_hood/traces/04_state_machine_2d_layers.md`

# Blueprint 04: 2D State Machine, Parallel Layers & Late Binding

Illustrates hierarchical 2D state cascades (`active` -> `active.heating` -> `active.pumping` -> `idle`), an independent orthogonal state machine on `layer=1`, `ttStateParcel` payload delivery, and Late State Binding dropping `ttsc__stale_idle_cmd`.

### Layer 0: Main Brew Cycle

```mermaid
stateDiagram-v2
    [*] --> idle: ttse__on_start
    idle --> active_heating: ttsc__brew
    active_heating --> active_pumping: ttsc__temp_ok
    active_pumping --> idle: ttsc__abort
```

### Layer 1: Independent Status LED

```mermaid
stateDiagram-v2
    [*] --> led_off: ttse__on_start
    led_off --> led_blink: ttsc__brew
```

### Transition & Hook Cascade Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant Espresso
    StateDocFormula->>Espresso: ttse__on_start()
    Note over Espresso: STATE [idle]
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: Idle and ready ['AT_IDLE']
    Note over Espresso: STATE [led.off] (L1)
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: LED off
    Tester->>Espresso: ttsc__brew()
    Espresso->>Espresso: ttse__on_exit()
    Note over Espresso: STATE [active.heating]
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: Main power relay ON
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: Heating to 92C ['HEATING']
    Espresso->>Espresso: ttse__on_exit()
    Note over Espresso: STATE [led.blink] (L1)
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: LED blinking
    Tester->>Espresso: ttsc__stale_idle_cmd()
    Tester->>Espresso: ttsc__temp_ok()
    Espresso->>Espresso: ttse__on_exit()
    Note right of Espresso: Heating complete
    Note over Espresso: STATE [active.pumping]
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: Extracting espresso ['PUMPING']
    Tester->>Espresso: ttsc__abort()
    Note right of Espresso: Cycle complete -> back to idle
    Espresso->>Espresso: ttse__on_exit()
    Note right of Espresso: Main power relay OFF
    Note over Espresso: STATE [idle]
    Espresso->>Espresso: ttse__on_enter()
    Note right of Espresso: Idle and ready ['AT_IDLE']
```

### Complete Execution Trace Log

<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px; font-family: Consolas, monospace; font-size: 8px; line-height: 1.35; overflow-x: auto;">
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">=== Scenario Started: &#x27;StateDocFormula&#x27; at 00:00:00.000 ===</span>
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DistillerCatalyst (STARTED: Catalyst [AMBIENT])........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DistillerCatalyst&#x27;, &#x27;mode&#x27;: &#x27;AMBIENT&#x27;}}</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])........... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;MainCatalyst&#x27;, &#x27;mode&#x27;: &#x27;DEPLETING&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 02 - StateDocFormula (CREATED: StateDocFormula &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 2, &#x27;name&#x27;: &#x27;StateDocFormula&#x27;, &#x27;base&#x27;: None, &#x27;type&#x27;: &#x27;StateDocFormula&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0092] 02 - StateDocFormula &lt;--- _ttss__startup_routine (from: System)</span>
<span style="color: #858585;">SC [00:00:00.000-0093] 02 - StateDocFormula &lt;--- ttse__on_start (from: System)</span>
<span style="color: #858585;">SS [00:00:00.000-0092] 02 - StateDocFormula._ttss__startup_routine()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - Espresso (CREATED: EspressoController &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;Espresso&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;EspressoController&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;ttse__on_infusion_finished&#x27;, &#x27;ttsc__stale_idle_cmd&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__brew&#x27;, &#x27;ttse__on_exit&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;_ttss__complete_finish&#x27;, &#x27;ttsc__temp_ok&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttsc__abort&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_enter&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: [&#x27;active_pumping&#x27;, &#x27;active_heating&#x27;, &#x27;idle&#x27;, &#x27;1_led_blink&#x27;, &#x27;1_led_off&#x27;, &#x27;active&#x27;]}}</span>
<span style="color: #858585;">SC [00:00:00.000-0094] 03 - Espresso &lt;--- _ttss__startup_routine (from: StateDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0095] 03 - Espresso &lt;--- ttse__on_start (from: StateDocFormula)</span>
<span style="color: #858585;">SE [00:00:00.000-0092] 02 - StateDocFormula._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0093] 02 - StateDocFormula.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.000-0093] 02 - StateDocFormula.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0094] 03 - Espresso._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0094] 03 - Espresso._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0095] 03 - Espresso.ttse__on_start()</span>
<span style="color: #6a9955;">FS [00:00:00.000-0095] 03 - Espresso -&gt; COMMIT PENDING............................. {&#x27;transitions&#x27;: {0: (&#x27;idle&#x27;, None), 1: (&#x27;led&#x27;, &#x27;off&#x27;)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0095] 03 - Espresso.ttse__on_start [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0095] 03 - Espresso -&gt; TO STATE [idle]</span>
<span style="color: #858585;">SS [00:00:00.000-0096] 03 - Espresso[idle].ttse__on_enter()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0096] 03 - Idle and ready [&#x27;AT_IDLE&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0096] 03 - Espresso[idle].ttse__on_enter [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Idle -&gt; Queue Brew + Stale Idle Command (Late Binding)&#x27; matched on [tonic=&#x27;Espresso&#x27;, on_log_marker=&#x27;AT_IDLE&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;Espresso.ttsc__brew()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0098] 03 - Espresso &lt;--- ttsc__brew (from: Tester)</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;Espresso.ttsc__stale_idle_cmd()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0099] 03 - Espresso &lt;--- ttsc__stale_idle_cmd (from: Tester)</span>
<span style="color: #6a9955;">FS [00:00:00.000-0095] 03 - Espresso -&gt; TO STATE [led.off] (layer 1)</span>
<span style="color: #858585;">SS [00:00:00.000-0097] 03 - Espresso[1.led.off].ttse__on_enter()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0097] 03 - LED off</span>
<span style="color: #858585;">SE [00:00:00.000-0097] 03 - Espresso[1.led.off].ttse__on_enter [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0098] 03 - Espresso[idle].ttsc__brew()</span>
<span style="color: #6a9955;">FS [00:00:00.000-0098] 03 - Espresso -&gt; COMMIT PENDING............................. {&#x27;transitions&#x27;: {0: (&#x27;active&#x27;, &#x27;heating&#x27;), 1: (&#x27;led&#x27;, &#x27;blink&#x27;)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0098] 03 - Espresso[idle].ttsc__brew [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0100] 03 - Espresso.ttse__on_exit()</span>
<span style="color: #858585;">SE [00:00:00.000-0100] 03 - Espresso.ttse__on_exit [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0098] 03 - Espresso -&gt; TO STATE [active.heating]</span>
<span style="color: #858585;">SS [00:00:00.000-0101] 03 - Espresso[active].ttse__on_enter()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0101] 03 - Main power relay ON</span>
<span style="color: #858585;">SE [00:00:00.000-0101] 03 - Espresso[active].ttse__on_enter [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0102] 03 - Espresso[active.heating].ttse__on_enter().............. {&#x27;args&#x27;: (&lt;ttStateParcel layer=0 (&#x27;idle&#x27;, None) -&gt; (&#x27;active&#x27;, &#x27;heating&#x27;) payload={&#x27;target_c&#x27;: 92}&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0102] 03 - Heating to 92C [&#x27;HEATING&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0102] 03 - Espresso[active.heating].ttse__on_enter [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Heating -&gt; Switch Sub-State to Pumping&#x27; matched on [tonic=&#x27;Espresso&#x27;, on_log_marker=&#x27;HEATING&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;Espresso.ttsc__temp_ok()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0105] 03 - Espresso &lt;--- ttsc__temp_ok (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0103] 03 - Espresso.ttse__on_exit()</span>
<span style="color: #858585;">SE [00:00:00.000-0103] 03 - Espresso.ttse__on_exit [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0098] 03 - Espresso -&gt; TO STATE [led.blink] (layer 1)</span>
<span style="color: #858585;">SS [00:00:00.000-0104] 03 - Espresso[1.led.blink].ttse__on_enter()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0104] 03 - LED blinking</span>
<span style="color: #858585;">SE [00:00:00.000-0104] 03 - Espresso[1.led.blink].ttse__on_enter [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0099] 03 - Espresso.ttsc__stale_idle_cmd()</span>
<span style="color: #858585;">SE [00:00:00.000-0099] 03 - Espresso.ttsc__stale_idle_cmd [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0105] 03 - Espresso[active.heating].ttsc__temp_ok()</span>
<span style="color: #6a9955;">FS [00:00:00.000-0105] 03 - Espresso -&gt; COMMIT PENDING............................. {&#x27;transitions&#x27;: {0: (&#x27;active&#x27;, &#x27;pumping&#x27;)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0105] 03 - Espresso[active.heating].ttsc__temp_ok [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0106] 03 - Espresso[active.heating].ttse__on_exit()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0106] 03 - Heating complete</span>
<span style="color: #858585;">SE [00:00:00.000-0106] 03 - Espresso[active.heating].ttse__on_exit [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0105] 03 - Espresso -&gt; TO STATE [active.pumping]</span>
<span style="color: #858585;">SS [00:00:00.000-0107] 03 - Espresso[active.pumping].ttse__on_enter()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0107] 03 - Extracting espresso [&#x27;PUMPING&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.000-0107] 03 - Espresso[active.pumping].ttse__on_enter [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Pumping -&gt; Abort Back to Idle&#x27; matched on [tonic=&#x27;Espresso&#x27;, on_log_marker=&#x27;PUMPING&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;Espresso.ttsc__abort()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0108] 03 - Espresso &lt;--- ttsc__abort (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0108] 03 - Espresso[active].ttsc__abort()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0108] 03 - Cycle complete -&gt; back to idle</span>
<span style="color: #6a9955;">FS [00:00:00.000-0108] 03 - Espresso -&gt; COMMIT PENDING............................. {&#x27;transitions&#x27;: {0: (&#x27;idle&#x27;, None), 1: (&#x27;led&#x27;, &#x27;off&#x27;)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0108] 03 - Espresso[active].ttsc__abort [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0109] 03 - Espresso[active].ttse__on_exit()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0109] 03 - Main power relay OFF</span>
<span style="color: #858585;">SE [00:00:00.000-0109] 03 - Espresso[active].ttse__on_exit [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0108] 03 - Espresso -&gt; TO STATE [idle]</span>
<span style="color: #858585;">SS [00:00:00.000-0110] 03 - Espresso[idle].ttse__on_enter()</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0110] 03 - Idle and ready [&#x27;AT_IDLE&#x27;]</span>
</pre>


---

## `File: docs/under_the_hood/traces/05_store_reactive_pipeline.md`

# Blueprint 05: Reactive ttStore Pipeline (Producer -> Processor -> Collector)

Shows clean separation between hardware I/O (`SensorDriver`), asynchronous derived computation (`PowerProcessor` running on `DspCatalyst`), and rate-limited UI consumption (`Dashboard` with a throttled `ttStoreCollector`).

### Cross-Catalyst Store Pipeline Sequence

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant SensorDriver
    participant PowerProcessor
    participant Dashboard
    StorePipelineFormula->>SensorDriver: ttse__on_start()
    Note right of SensorDriver: Sensor driver ready ['SENSOR_READY']
    StorePipelineFormula->>Dashboard: ttse__on_start()
    Note right of Dashboard: Dashboard collector armed ['DASH_READY']
    StorePipelineFormula->>PowerProcessor: ttse__on_start()
    Tester->>SensorDriver: ttsc__emit_burst()
    Note right of SensorDriver: Burst written to ttStore('daq') ['BURST_DONE']
    SensorDriver->>PowerProcessor: ttse__on_proc_input()
    SensorDriver->>PowerProcessor: ttse__on_proc_input()
    SensorDriver->>PowerProcessor: ttse__on_proc_input()
    SensorDriver->>PowerProcessor: ttse__on_proc_input()
    PowerProcessor->>Dashboard: ttse__on_store_power_gauge()
    Note right of Dashboard: Gauge update: 24.0W (coalesced=1, avg=24.0W) ['GAUGE_1']
    Dashboard->>Dashboard: ttse__on_store_power_gauge()
    Note right of Dashboard: Gauge update: 96.0W (coalesced=3, avg=72.0W) ['GAUGE_2']
```

### Recorded Gauge Probes

| Timestamp (s) | Probe | Value |
| :--- | :--- | :--- |
| `0.002` | `power_w` | `24.0` |
| `0.602` | `power_w` | `96.0` |

### Complete Execution Trace Log

<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px; font-family: Consolas, monospace; font-size: 8px; line-height: 1.35; overflow-x: auto;">
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">=== Scenario Started: &#x27;StorePipelineFormula&#x27; at 00:00:00.000 ===</span>
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DistillerCatalyst (STARTED: Catalyst [AMBIENT])........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DistillerCatalyst&#x27;, &#x27;mode&#x27;: &#x27;AMBIENT&#x27;}}</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])........... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;MainCatalyst&#x27;, &#x27;mode&#x27;: &#x27;DEPLETING&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 02 - StorePipelineFormula (CREATED: StorePipelineFormula &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 2, &#x27;name&#x27;: &#x27;StorePipelineFormula&#x27;, &#x27;base&#x27;: None, &#x27;type&#x27;: &#x27;StorePipelineFormula&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0123] 02 - StorePipelineFormula &lt;--- _ttss__startup_routine (from: System)</span>
<span style="color: #858585;">SC [00:00:00.000-0124] 02 - StorePipelineFormula &lt;--- ttse__on_start (from: System)</span>
<span style="color: #858585;">SS [00:00:00.000-0123] 02 - StorePipelineFormula._ttss__startup_routine()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - SensorDriver (CREATED: SensorProducer &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;SensorDriver&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;SensorProducer&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;ttsc__emit_burst&#x27;, &#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0125] 03 - SensorDriver &lt;--- _ttss__startup_routine (from: StorePipelineFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0126] 03 - SensorDriver &lt;--- ttse__on_start (from: StorePipelineFormula)</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DspCatalyst (STARTED: Catalyst [SUSTAINED])............ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DspCatalyst&#x27;, &#x27;mode&#x27;: &#x27;SUSTAINED&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 04 - PowerProcessor (CREATED: ttStoreProcessor &lt;C: DspCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 4, &#x27;name&#x27;: &#x27;PowerProcessor&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;ttStoreProcessor&#x27;, &#x27;catalyst&#x27;: &#x27;DspCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;ttse__on_proc_input&#x27;, &#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0127] 04 - PowerProcessor &lt;--- _ttss__startup_routine (from: StorePipelineFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0128] 04 - PowerProcessor &lt;--- ttse__on_start (from: StorePipelineFormula)</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 05 - Dashboard (CREATED: DashboardConsumer &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 5, &#x27;name&#x27;: &#x27;Dashboard&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;DashboardConsumer&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;ttse__on_store_power_gauge&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0129] 05 - Dashboard &lt;--- _ttss__startup_routine (from: StorePipelineFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0130] 05 - Dashboard &lt;--- ttse__on_start (from: StorePipelineFormula)</span>
<span style="color: #858585;">SE [00:00:00.000-0123] 02 - StorePipelineFormula._ttss__startup_routine [in 0.001s]</span>
<span style="color: #858585;">SS [00:00:00.000-0124] 02 - StorePipelineFormula.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.000-0124] 02 - StorePipelineFormula.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0125] 03 - SensorDriver._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0125] 03 - SensorDriver._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0126] 03 - SensorDriver.ttse__on_start()</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0126] 03 - Sensor driver ready [&#x27;SENSOR_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.001-0126] 03 - SensorDriver.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0129] 05 - Dashboard._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.001-0129] 05 - Dashboard._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0130] 05 - Dashboard.ttse__on_start()</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0130] 05 - Dashboard collector armed [&#x27;DASH_READY&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.001-0130] 05 - Dashboard.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0127] 04 - PowerProcessor._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.001-0127] 04 - PowerProcessor._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0128] 04 - PowerProcessor.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.001-0128] 04 - PowerProcessor.ttse__on_start [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.001-----] ?? - Tester - Step &#x27;Pipeline Armed -&gt; Emit Current Burst&#x27; matched on [tonic=&#x27;SensorDriver&#x27;, on_log_marker=&#x27;SENSOR_READY&#x27;] AND [tonic=&#x27;Dashboard&#x27;, on_log_marker=&#x27;DASH_READY&#x27;] AND [tonic=&#x27;PowerProcessor&#x27;, on_sparkle=&#x27;ttse__on_start&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.001-----] ?? - Tester - Action: Triggered sparkle &#x27;SensorDriver.ttsc__emit_burst()&#x27;</span>
<span style="color: #858585;">SC [00:00:00.001-0131] 03 - SensorDriver &lt;--- ttsc__emit_burst (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.001-0131] 03 - SensorDriver.ttsc__emit_burst()</span>
<span style="color: #858585;">SC [00:00:00.001-0132] 04 - PowerProcessor &lt;--- ttse__on_proc_input (from: SensorDriver)</span>
<span style="color: #858585;">SC [00:00:00.001-0133] 04 - PowerProcessor &lt;--- ttse__on_proc_input (from: SensorDriver)</span>
<span style="color: #858585;">SC [00:00:00.001-0134] 04 - PowerProcessor &lt;--- ttse__on_proc_input (from: SensorDriver)</span>
<span style="color: #858585;">SC [00:00:00.001-0135] 04 - PowerProcessor &lt;--- ttse__on_proc_input (from: SensorDriver)</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0131] 03 - Burst written to ttStore(&#x27;daq&#x27;) [&#x27;BURST_DONE&#x27;]</span>
<span style="color: #858585;">SE [00:00:00.001-0131] 03 - SensorDriver.ttsc__emit_burst [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0132] 04 - PowerProcessor.ttse__on_proc_input()................... {&#x27;args&#x27;: (&lt;ttStoreParcel &#x27;drive/motor#0&#x27;: {&#x27;voltage&#x27;: 24.0, &#x27;current&#x27;: 1.0} (prev=0.0)&gt;,)}</span>
<span style="color: #858585;">SC [00:00:00.001-0136] 05 - Dashboard &lt;--- ttse__on_store_power_gauge (from: PowerProcessor)</span>
<span style="color: #858585;">SE [00:00:00.001-0132] 04 - PowerProcessor.ttse__on_proc_input [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0133] 04 - PowerProcessor.ttse__on_proc_input()................... {&#x27;args&#x27;: (&lt;ttStoreParcel &#x27;drive/motor#0&#x27;: {&#x27;voltage&#x27;: 24.0, &#x27;current&#x27;: 2.0} (prev=1.0)&gt;,)}</span>
<span style="color: #858585;">SE [00:00:00.001-0133] 04 - PowerProcessor.ttse__on_proc_input [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0134] 04 - PowerProcessor.ttse__on_proc_input()................... {&#x27;args&#x27;: (&lt;ttStoreParcel &#x27;drive/motor#0&#x27;: {&#x27;voltage&#x27;: 24.0, &#x27;current&#x27;: 3.0} (prev=2.0)&gt;,)}</span>
<span style="color: #858585;">SE [00:00:00.001-0134] 04 - PowerProcessor.ttse__on_proc_input [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0135] 04 - PowerProcessor.ttse__on_proc_input()................... {&#x27;args&#x27;: (&lt;ttStoreParcel &#x27;drive/motor#0&#x27;: {&#x27;voltage&#x27;: 24.0, &#x27;current&#x27;: 4.0} (prev=3.0)&gt;,)}</span>
<span style="color: #858585;">SE [00:00:00.001-0135] 04 - PowerProcessor.ttse__on_proc_input [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.001-0136] 05 - Dashboard.ttse__on_store_power_gauge()................. {&#x27;args&#x27;: (&lt;ttStoreParcel &#x27;drive/motor#0/power&#x27;: 24.0 (prev=None)&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.001-0136] 05 - Gauge update: 24.0W (coalesced=1, avg=24.0W) [&#x27;GAUGE_1&#x27;] | probes: {&#x27;power_w&#x27;: 24.0}</span>
<span style="color: #858585;">SE [00:00:00.001-0136] 05 - Dashboard.ttse__on_store_power_gauge [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.001-----] ?? - Tester - Step &#x27;Leading Gauge Update -&gt; Fast-Forward 0.6s for Coalesced Trailing Batch&#x27; matched on [tonic=&#x27;Dashboard&#x27;, on_log_marker=&#x27;GAUGE_1&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.601-----] ?? - Tester - Action: Fast-forwarded time by 0.6s</span>
<span style="color: #858585;">SC [00:00:00.601-0137] 05 - Dashboard &lt;--- ttse__on_store_power_gauge (from: System)</span>
<span style="color: #858585;">SS [00:00:00.601-0137] 05 - Dashboard.ttse__on_store_power_gauge()................. {&#x27;args&#x27;: (&lt;ttStoreParcel &#x27;drive/motor#0/power&#x27;: 96.0 (count=3, reason=throttle)&gt;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.601-0137] 05 - Gauge update: 96.0W (coalesced=3, avg=72.0W) [&#x27;GAUGE_2&#x27;] | probes: {&#x27;power_w&#x27;: 96.0}</span>
</pre>


---

## `File: docs/under_the_hood/traces/06_placebo_unit_testing.md`

# Blueprint 06: Unit Testing a TUT with ttPlacebo

Shows zero-touch dependency substitution: `RemoteDownloader` is transparently replaced by `MockNet` (`ttPlacebo`) without altering production code. Embedded step markers show exactly where each scenario assertion matched.

### Scenario Step Verification

| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |
| :--- | :--- | :---: | :---: | :--- |
| `Step` | **TUT Idle -> Trigger Firmware Update** | `PASS` | 1 | `[tonic='UpdaterTUT', on_state='idle']` |
| `Step` | **Placebo Intercepts Fetch -> Simulate Response** | `PASS` | 1 | `[tonic='MockNet', on_sparkle='ttsc__fetch']` |
| `Step` | **Verify Installed & Ready** | `PASS` | 1 | `[tonic='UpdaterTUT', on_state='ready']` |

### TUT <-> Placebo Test Sequence (With Scenario Steps)

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    PlaceboDocFormula->>PlaceboDocFormula: ttse__on_start()
    PlaceboDocFormula->>UpdaterTUT: ttse__on_start()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: TUT Idle -> Trigger Firmware Update
    end
    Note over UpdaterTUT: STATE [idle]
    UpdaterTUT->>MockNet: ttse__on_start()
    Tester->>UpdaterTUT: ttsc__update()
    Note over UpdaterTUT: STATE [downloading]
    UpdaterTUT->>MockNet: ttsc__fetch()
    Note right of MockNet: Placebo intercepted 'ttsc__fetch' ['ttsc__fetch', 'PLACEBO']
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Placebo Intercepts Fetch -> Simulate Response
    end
    MockNet->>UpdaterTUT: ttse__on_payload()
    Note right of UpdaterTUT: Installed v0.3.0 ['INSTALLED']
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Verify Installed & Ready
    end
    Note over UpdaterTUT: STATE [ready]
```

### Complete Execution Trace Log

<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; border-radius: 6px; font-family: Consolas, monospace; font-size: 8px; line-height: 1.35; overflow-x: auto;">
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">=== Scenario Started: &#x27;PlaceboDocFormula&#x27; at 00:00:00.000 ===</span>
<span style="color: #569cd6;">============================================================</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - DistillerCatalyst (STARTED: Catalyst [AMBIENT])........ {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;DistillerCatalyst&#x27;, &#x27;mode&#x27;: &#x27;AMBIENT&#x27;}}</span>
<span style="color: #569cd6;">FC [00:00:00.000-----] ?? - MainCatalyst (STARTED: Catalyst [DEPLETING])........... {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;start&#x27;, &#x27;name&#x27;: &#x27;MainCatalyst&#x27;, &#x27;mode&#x27;: &#x27;DEPLETING&#x27;}}</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 02 - PlaceboDocFormula (CREATED: PlaceboDocFormula &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 2, &#x27;name&#x27;: &#x27;PlaceboDocFormula&#x27;, &#x27;base&#x27;: None, &#x27;type&#x27;: &#x27;PlaceboDocFormula&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0151] 02 - PlaceboDocFormula &lt;--- _ttss__startup_routine (from: System)</span>
<span style="color: #858585;">SC [00:00:00.000-0152] 02 - PlaceboDocFormula &lt;--- ttse__on_start (from: System)</span>
<span style="color: #858585;">SS [00:00:00.000-0151] 02 - PlaceboDocFormula._ttss__startup_routine()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 03 - UpdaterTUT (CREATED: FirmwareUpdaterTUT &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 3, &#x27;name&#x27;: &#x27;UpdaterTUT&#x27;, &#x27;base&#x27;: 2, &#x27;type&#x27;: &#x27;FirmwareUpdaterTUT&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;ttse__on_tmr_dl_timeout&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;ttsc__update&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_payload&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: [&#x27;downloading&#x27;, &#x27;idle&#x27;]}}</span>
<span style="color: #858585;">SC [00:00:00.000-0153] 03 - UpdaterTUT &lt;--- _ttss__startup_routine (from: PlaceboDocFormula)</span>
<span style="color: #858585;">SC [00:00:00.000-0154] 03 - UpdaterTUT &lt;--- ttse__on_start (from: PlaceboDocFormula)</span>
<span style="color: #858585;">SE [00:00:00.000-0151] 02 - PlaceboDocFormula._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0152] 02 - PlaceboDocFormula.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.000-0152] 02 - PlaceboDocFormula.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0153] 03 - UpdaterTUT._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0153] 03 - UpdaterTUT._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0154] 03 - UpdaterTUT.ttse__on_start()</span>
<span style="color: #569cd6;">FL [00:00:00.000-----] 04 - MockNet (CREATED: Placebo_RemoteDownloader &lt;C: MainCatalyst&gt;). {&#x27;lifecycle&#x27;: {&#x27;phase&#x27;: &#x27;creation&#x27;, &#x27;id&#x27;: 4, &#x27;name&#x27;: &#x27;MockNet&#x27;, &#x27;base&#x27;: 3, &#x27;type&#x27;: &#x27;Placebo_RemoteDownloader&#x27;, &#x27;catalyst&#x27;: &#x27;MainCatalyst&#x27;, &#x27;interfaces&#x27;: [&#x27;_ttss__complete_finish&#x27;, &#x27;ttse__on_infusion_finished&#x27;, &#x27;_ttss__on_service_client_removed&#x27;, &#x27;ttsc__finish&#x27;, &#x27;ttse__on_finishing&#x27;, &#x27;ttsc__fetch&#x27;, &#x27;ttse__on_start&#x27;, &#x27;ttse__on_service_base_added&#x27;, &#x27;_ttss__startup_routine&#x27;, &#x27;_ttss__on_service_client_added&#x27;, &#x27;_ttss__finish_if_orphaned&#x27;, &#x27;_ttss__set_layer_state&#x27;, &#x27;ttse__on_finished&#x27;, &#x27;ttse__on_remove_service_base&#x27;], &#x27;states&#x27;: []}}</span>
<span style="color: #858585;">SC [00:00:00.000-0155] 04 - MockNet &lt;--- _ttss__startup_routine (from: UpdaterTUT)</span>
<span style="color: #858585;">SC [00:00:00.000-0156] 04 - MockNet &lt;--- ttse__on_start (from: UpdaterTUT)</span>
<span style="color: #6a9955;">FS [00:00:00.000-0154] 03 - UpdaterTUT -&gt; COMMIT PENDING........................... {&#x27;transitions&#x27;: {0: (&#x27;idle&#x27;, None)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0154] 03 - UpdaterTUT.ttse__on_start [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0154] 03 - UpdaterTUT -&gt; TO STATE [idle]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;TUT Idle -&gt; Trigger Firmware Update&#x27; matched on [tonic=&#x27;UpdaterTUT&#x27;, on_state=&#x27;idle&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Triggered sparkle &#x27;UpdaterTUT.ttsc__update(&#x27;v0.3.0&#x27;)&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0157] 03 - UpdaterTUT &lt;--- ttsc__update (from: Tester)</span>
<span style="color: #858585;">SS [00:00:00.000-0155] 04 - MockNet._ttss__startup_routine()</span>
<span style="color: #858585;">SE [00:00:00.000-0155] 04 - MockNet._ttss__startup_routine [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0156] 04 - MockNet.ttse__on_start()</span>
<span style="color: #858585;">SE [00:00:00.000-0156] 04 - MockNet.ttse__on_start [in 0.000s]</span>
<span style="color: #858585;">SS [00:00:00.000-0157] 03 - UpdaterTUT[idle].ttsc__update()........................ {&#x27;args&#x27;: (&#x27;v0.3.0&#x27;,)}</span>
<span style="color: #858585;">SC [00:00:00.000-0158] 04 - MockNet &lt;--- ttsc__fetch (from: UpdaterTUT)</span>
<span style="color: #6a9955;">FS [00:00:00.000-0157] 03 - UpdaterTUT -&gt; COMMIT PENDING........................... {&#x27;transitions&#x27;: {0: (&#x27;downloading&#x27;, None)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0157] 03 - UpdaterTUT[idle].ttsc__update [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0157] 03 - UpdaterTUT -&gt; TO STATE [downloading]</span>
<span style="color: #858585;">SS [00:00:00.000-0158] 04 - MockNet.ttsc__fetch().................................. {&#x27;args&#x27;: (&#x27;v0.3.0&#x27;,)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0158] 04 - Placebo intercepted &#x27;ttsc__fetch&#x27; [&#x27;ttsc__fetch&#x27;, &#x27;PLACEBO&#x27;] | probes: {&#x27;sparkle&#x27;: &#x27;ttsc__fetch&#x27;, &#x27;call_args&#x27;: (&#x27;v0.3.0&#x27;,), &#x27;call_kwargs&#x27;: {}}</span>
<span style="color: #858585;">SE [00:00:00.000-0158] 04 - MockNet.ttsc__fetch [in 0.000s]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Placebo Intercepts Fetch -&gt; Simulate Response&#x27; matched on [tonic=&#x27;MockNet&#x27;, on_sparkle=&#x27;ttsc__fetch&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Action: Placebo &#x27;MockNet&#x27; replied &#x27;UpdaterTUT.ttse__on_payload({&#x27;version&#x27;: &#x27;v0.3.0&#x27;})&#x27;</span>
<span style="color: #858585;">SC [00:00:00.000-0159] 03 - UpdaterTUT &lt;--- ttse__on_payload (from: MockNet)</span>
<span style="color: #858585;">SS [00:00:00.000-0159] 03 - UpdaterTUT[downloading].ttse__on_payload()............. {&#x27;args&#x27;: ({&#x27;version&#x27;: &#x27;v0.3.0&#x27;},)}</span>
<span style="color: #4ec9b0;">SL [00:00:00.000-0159] 03 - Installed v0.3.0 [&#x27;INSTALLED&#x27;]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0159] 03 - UpdaterTUT -&gt; COMMIT PENDING........................... {&#x27;transitions&#x27;: {0: (&#x27;ready&#x27;, None)}}</span>
<span style="color: #858585;">SE [00:00:00.000-0159] 03 - UpdaterTUT[downloading].ttse__on_payload [in 0.000s]</span>
<span style="color: #6a9955;">FS [00:00:00.000-0159] 03 - UpdaterTUT -&gt; TO STATE [ready]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - Step &#x27;Verify Installed &amp; Ready&#x27; matched on [tonic=&#x27;UpdaterTUT&#x27;, on_state=&#x27;ready&#x27;]</span>
<span style="color: #ce9178;">DN [00:00:00.000-----] ?? - Tester - dassert passed in &#x27;Verify Installed &amp; Ready&#x27;</span>
</pre>


---

## `File: docs/under_the_hood/traces/index.md`

# Living Architecture Blueprints

These technical trace reports are **automatically generated** by running real `ttDistillerScenario` executions against the current TaskTonic v0.3 codebase (`python tools/generate_live_docs.py`). Every Mermaid sequence diagram, state diagram, and trace log reflects verified runtime behavior.

| Blueprint | Focus |
| :--- | :--- |
| [01_tonic_lifecycle.md](01_tonic_lifecycle.md) | Single Tonic Lifecycle & Tightened Zombie Shield |
| [02_supervision_tree.md](02_supervision_tree.md) | Supervision Tree (Crucial Cascade & ttInfusionParcel) |
| [03_service_lifecycle.md](03_service_lifecycle.md) | Multi-Client SERVICE & Atomic Orphan Teardown |
| [04_state_machine_2d_layers.md](04_state_machine_2d_layers.md) | 2D & Parallel Layer State Machines + Late Binding |
| [05_store_reactive_pipeline.md](05_store_reactive_pipeline.md) | Reactive ttStore Pipeline (Producer -> Processor -> Collector) |
| [06_placebo_unit_testing.md](06_placebo_unit_testing.md) | Unit Testing a TUT with ttPlacebo |


---

