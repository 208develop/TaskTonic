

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