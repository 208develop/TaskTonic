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