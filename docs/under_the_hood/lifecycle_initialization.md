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