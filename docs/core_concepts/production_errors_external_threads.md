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