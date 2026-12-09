# TaskTonic v0.3 — AI Engineering Rules & Architectural Laws

You are writing Python code for **TaskTonic v0.3**, a zero-dependency, event-driven actor concurrency framework.
Follow every architectural law, naming convention, and style constraint below without exception.

---

## 1. Core Mental Model ("Sparkling" Concurrency)

- **Actors (`ttTonic`) & Engines (`ttCatalyst`):** Every `ttTonic` runs on a single `ttCatalyst` event loop. Public calls queue asynchronous work units (**Sparkles**) onto a lock-free MPSC FIFO queue.
- **No Shared Mutable State / No Locks:** Never coordinate Tonics with `threading.Lock`, `threading.Event`, `queue.Queue`, or direct cross-Tonic attribute mutation. Communicate via **Sparkles**, standardized **`ttParcel`** payloads, or the thread-safe reactive **`ttStore`**.
- **Atomic, Non-Blocking Sparkles:** Every Sparkle must execute quickly and return control to its `ttCatalyst`.
  - **NEVER** call `time.sleep()`, blocking `input()`, or synchronous wait loops inside a Sparkle.
  - **NEVER** block a Catalyst on slow I/O; isolate blocking drivers on a dedicated worker `ttCatalyst` (or external thread that queues `ttsc__` Sparkles back).
  - **DO** break multi-step or batch work into cooperative self-queued Sparkles (e.g., `self._tts__flush()` processing one item per Sparkle) so priority events and shutdowns stay responsive.
  - **DO** use `ttTimerSingleShot`, `ttTimerRepeat`, `ttTimerPausing` (or `TaskTonic.ttCraft` calendar timers) for delays and schedules.

---

## 2. Pure Python `__init__` Contract

`ttTonic.__init__` executes under `init_guard_scope`. Violating this raises `RuntimeError: Pure Python __init__ Violation`.

- **ALLOWED in `__init__`:**
  - `super().__init__(name=..., catalyst=..., crucial=..., payload=...)`
  - Pure Python attribute initialization (`self.count = 0`, `self.pending = deque()`)
  - Acquiring thread-safe `ttStore("name")` handles and `StoreNode` cursors (`self.node = ttStore("app").at("sensor")`)
- **FORBIDDEN in `__init__`:**
  - Instantiating child Tonics, Singletons, or Services
  - Creating `ttDrop` instances (timers, `ttStoreWatch`, `ttStoreCollector`)
  - Calling Sparkles, `self.to_state()`, `self.to_sub_state()`, `self.log()`, `self.mark_crucial()`, or `self.tt_direct()`
- **RULE:** Always put child creation, Drops, initial logging, and initial `self.to_state(...)` inside **`ttse__on_start(self)`**.

---

## 3. Declarative Configuration (`_tt_flavor` & Class Flags)

Configure Tonic behavior declaratively via `_tt_flavor` (merged across MRO and validated in `__init_subclass__`):

```python
from TaskTonic import ttShutdownMode, ttTonic


class MyService(ttTonic):
    _tt_thread_safe = False           # Set True ONLY on lock-protected services/payloads
    _tt_custom_prefixes = ("scoop",)  # Extend for UI binders (e.g., ("scoop", "ttqt"))

    _tt_flavor = {
        "name": "MyService",          # Default instance name
        "scope": "SERVICE",           # Optional: "SINGLETON" or "SERVICE"
        "log_mode": "QUIET",          # "OFF" | "QUIET" | "FULL" | "STEALTH"
        "force_stealth": False,       # Contagious stealth across creation subtree
        "shutdown_mode": ttShutdownMode.DEPLETING,
        "catalyst": "WorkerCatalyst", # Catalyst name str OR {"name", "type", "shutdown_mode"}
    }
```

- **FORBIDDEN Legacy v0.2 Flags (raise `TaskTonicSyntaxError` at import time):**
  Never use `_tt_is_service`, `_tt_base_liquid`, `_tt_force_name`, `_tt_auto_finish_without_infusions`, `_tt_non_critical_infusion`, `_tt_force_log_mode`, or `_tt_force_stealth_logging`.

---

## 4. Sparkle Naming, Routing & FastCall Parcels

Core prefixes allow **strictly one** `__` separator (custom prefixes in `_tt_custom_prefixes` allow multiple `__`):

| Prefix | Purpose | Who Calls It |
| :--- | :--- | :--- |
| `ttsc__` | Public Command Sparkle | External callers, parent/peer Tonics, tests |
| `ttse__` | Event / Callback Sparkle | Lifecycle hooks, Drops, child-to-parent callbacks |
| `tts__` / `_tts__` | Internal / Private Sparkle | The Tonic itself (`self._tts__step()`) |
| `_ttss__` | Framework System Sparkle | **TaskTonic core ONLY — never define or call directly** |
| `scoop__` | Custom UI / External Binder | UI adapters / custom bindings |

### State-Specific Method Routing
Use state-bound handlers instead of `if self.is_connected:` / `if self.mode == ...:` boolean flags:

- **Layer 0 Primary:** `<prefix>_<primary>__<action>` (e.g., `ttsc_idle__start`)
- **Layer 0 2D (`Primary.Secondary`):** `<prefix>_<primary>_<secondary>__<action>` (e.g., `ttsc_connected_flushing__tmt`)
- **Layer N (`N > 0`) Primary:** `<prefix>_<N>_<primary>__<action>` (e.g., `ttse_1_blinking__on_enter`)
- **Layer N (`N > 0`) 2D:** `<prefix>_<N>_<primary>_<secondary>__<action>` (e.g., `_tts_1_led_on__toggle`)
- **Fallback:** Define `<prefix>__<action>` (no state suffix) to catch calls in any unhandled state.

### State Machine Rules
- Transition exclusively via `self.to_state(state, layer=0, payload=None)` and `self.to_sub_state(sub_state, layer=0, payload=None)`.
- **Strict Encapsulation:** Never call `other_tonic.to_state(...)` from outside that Tonic (raises `Strict Encapsulation Error`).
- **Atomic Commit & Priority Follow-Ups:** State changes commit at the end of the current Sparkle. Resulting `on_exit` / `on_enter` hooks run as priority follow-ups *before* already-queued FIFO commands, and late state binding resolves queued commands against the newly committed state.

### Standardized `ttParcel` & FastCall Arity
Core events deliver lightweight `ttParcel` subclasses (`ttTimerParcel`, `ttStoreParcel`, `ttServiceParcel`, `ttInfusionParcel`, `ttStartParcel`, `ttStateParcel`):

- Define `def ttse__on_enter(self):` when you do not need the parcel (skips lazy allocation).
- Define `def ttse__on_enter(self, parcel: ttStateParcel):` when you need `.payload`, `.old_state`, `.new_state`, etc.
- Auto-routing order for Drops:
  - **Timers:** `ttse__on_tmr_<name>` -> `ttse__on_<name>` -> `ttse__on_timer`
  - **Store Drops:** `ttse__on_store_<name>` -> `ttse__on_<name>` -> `ttse__on_store`

---

## 5. Lifecycle, Supervision & Teardown

- **Crucial Children:** Pass `crucial=True` directly when instantiating a child Tonic inside `ttse__on_start()` (atomic and race-free; prefer over calling `self.mark_crucial(child)` afterward). When a crucial child finishes, its parent automatically initiates teardown.
- **Services (`scope: "SERVICE"`):** Auto-register clients and auto-teardown when orphaned. Handle client attachment/removal in `ttse__on_service_base_added(self, parcel)` and `ttse__on_remove_service_base(self, parcel)`.
- **Teardown & Tightened Zombie Shield:** Call `self.finish()` (or `ttsc__finish()`). During `FINISHING`, normal commands/internal Sparkles are dropped; only `ttse__on_exit`, `ttse__on_finishing`, and `ttse__on_finished` execute. Release external resources in `ttse_<state>__on_exit` and/or `ttse__on_finishing`.

---

## 6. Reactive State Tree (`ttStore`, Drops & `ttStoreProcessor`)

- **Named vs. Anonymous:** Use `ttStore("domain")` for shared thread-safe Multitons; `ttStore()` (anonymous) is for isolated trees like `self.ledger.formula`.
- **Cursors & Batches:** Cache `StoreNode` cursors with `.at("path/sub")`, read/write multiple paths with `.pick(...)`, and wrap related writes in `with store.group():` for atomic event delivery.
- **Loop Prevention:** Tag writes with `with store.source(self.name):` and filter with `ignore_source=self.name` on `ttStoreWatch` / `ttStoreCollector` (or use `ttStoreProcessor.write_store(...)`).
- **Consumer-Owned Drops:** Instantiate `ttStoreWatch` and `ttStoreCollector` inside `ttse__on_start()` (never in `__init__`). Use `ttStoreCollector` (`periodic`, `throttle`, `debounce`, `batch`) to absorb high-frequency writer bursts.

---

## 7. Formula Bootstrapping & Deterministic Testing (`ttDistiller`)

### Bootstrapping (`ttFormula`)
- Always declare framework settings in `creating_formula()` and root Tonics in `creating_starting_tonics()`.
- Always start via **`MyFormula.brew(...)`**.
  - Production/logging: `app = MyFormula.brew(); app.sparkle()`
  - Automated tests: set `"tasktonic/distiller": "testing"` and `"tasktonic/distiller/real_time": False`, run `scenario.execute(...)`, and always call **`app.finish_distilling(reset_framework=True)`** inside a `finally:` block.
- For calendar timers (`TaskTonic.ttCraft`), call `ttTime.set_virtual_epoch(anchor_ts)` immediately after `.brew()`.

### Scenario Rules (`ttDistillerScenario`)
- **100% Late-Bound:** Never reference child Tonic instances while building a scenario. Use string paths (`"attr"`, `"events[-1].val"`, `"@StoreName[a/b]"`, `"@TonicName.attr"`).
- **`check` vs. `dassert`:**
  - `.expect(..., check=...)` is a **non-failing filter** (keeps waiting if `False`).
  - `.on_match(dassert=...)` is a **hard assertion** (aborts and fails the test if `False`).
- **Declarative Tuples:** Prefer `("attr", expected)`, `("attr", (">=", 2))`, `("@store[path]", val, "msg")`, and `alter_param=("attr", new_val)` over verbose lambdas. Use `callback=lambda ctx: ...` for complex actions like `store_node.remove(...)`.
- **Unit Test vs. Integration Test:**
  - **Unit Test (Single `MainCatalyst`):** Isolate the Tonic Under Test by calling `self.distiller.substitute(DepClass, name="MockDep")` in `creating_starting_tonics()` (injects `ttPlacebo` in `__new__`; zero production code runs). Never add `if is_testing:` flags to production classes. `yield_to_test=True` is allowed here for deep inspection.
  - **Integration Test (Multi-Catalyst):** Never use `yield_to_test=True` to inspect background Catalysts from the main thread, and never read non-`_tt_thread_safe` Tonics across Catalysts via `@OtherTonic.attr`. Match steps on the target Tonic and evaluate inside `check` / `dassert` / `callback`.

### Living Documentation (`ttDistillerTraceDoc`)
- Generate reports directly from real `ttDistillerScenario` traces via `trace.create_doc(title=...)`.
- Use the **State Visualization Trio** for state-heavy Tonics:
  1. `add_state_diagram(tonic, layers=None, separate_layers=False, label_mode="count")` — deduplicated structure, composite sub-state blocks, Variant A/B exits, `[state].sparkle` cross-layer labels.
  2. `add_state_sequence(tonic, layers=None, separate_layers=False, numbered=False)` — chronological transitions with `@timestamp (+delta)` and translucent sub-state blocks.
  3. `add_state_timeline(tonic, layers=None)` — non-overlapping Gantt aligned across layers with dynamic `leftPadding` and `< LAYER N >` headers for multi-layer or non-zero layers.
- Use `add_sequence_diagram(tonics=..., tonic_order=...)` to control left-to-right participant ordering on multi-Tonic pipelines.
- **NEVER** add `time.sleep()` or infinite self-queuing delay Tonics to stretch Gantt timelines—they prevent `fast_forward_sec` quiescence. Use real virtual-time timers or rely on `add_state_timeline()`'s sequential visual slice allocation.

---

## 8. Code Quality & Formatting Standards

- **Language:** All code, identifiers, comments, docstrings, log messages, and print statements must be strictly in **English**.
- **Line Length:** Maximum **120 characters** per line.
- **`if` Statement Formatting:** Never place statements on the same line after an `if` colon; always put the body on a new indented line.
- **Zero Dependency Bloat:** Keep core TaskTonic modules pure Python standard library. Place production extensions in `ttCraft` and experimental modules in `ttLab`.
- **Clean File IO:** Write generated Markdown/text reports with `encoding="utf-8"` and `newline="\n"`.    
