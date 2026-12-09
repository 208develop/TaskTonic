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
