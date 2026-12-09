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