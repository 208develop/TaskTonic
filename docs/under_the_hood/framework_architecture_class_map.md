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