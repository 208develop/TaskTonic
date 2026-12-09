"""TaskTonic Example: Resilient DeviceClient with FIFO Flushing & Retries.

Demonstrates:
1. Simple connect, enter connected.transmitting, 3x transmit, disconnect.
2. Connect with 2 failed attempts (2.0s and 4.0s virtual-time backoff) before success.
3. Direct transmit 1: 2 messages buffered during connecting, flushed in connected.flushing,
   then 2 sent in connected.transmitting.
4. Direct transmit 2: 2nd message queued right behind _tts__attempt_connect (pre-switch race),
   proving that priority state follow-ups enter ('connected', 'flushing') before queued
   commands execute, preserving strict FIFO transmit order.

Outputs live FULL traces to the terminal and writes a combined Markdown report containing
explanations, device transmit lists, all 3 state presentations (State Diagram, State Sequence,
and State Timeline), and full Sparkle sequence diagrams for all scenarios.
"""

from collections import deque
from pathlib import Path
import tempfile

from TaskTonic import (
    ttFormula,
    ttStateParcel,
    ttTimerParcel,
    ttTimerSingleShot,
    ttTonic,
)


# =============================================================================
# 1. EXTERNAL SIMULATED DEVICE (Plain Python class, NOT a ttTonic)
# =============================================================================
class SimulatedDevice:
    """Simulates an external hardware or network device with an observable send log."""

    def __init__(self, fail_open_times: int = 0):
        self.fail_open_times = fail_open_times
        self.open_attempts = 0
        self.is_open = False
        self.sent: list[str] = []

    def open(self, endpoint: str):
        self.open_attempts += 1
        if self.open_attempts <= self.fail_open_times:
            raise ConnectionError(
                f"Simulated link failure #{self.open_attempts} on {endpoint}"
            )
        self.is_open = True
        self.sent.append(">> OPEN DEVICE")

    def transmit(self, data: str):
        if not self.is_open:
            raise ConnectionError("Cannot transmit while device is closed")
        self.sent.append(data)

    def close(self):
        if self.is_open:
            self.is_open = False
            self.sent.append("<< DEVICE CLOSED")


# =============================================================================
# 2. DEVICE CLIENT TONIC (2D Sub-States: flushing -> transmitting + Backoff)
# =============================================================================
class DeviceClient(ttTonic):
    """Manages connection retries, FIFO transmit buffering, and graceful disconnect."""

    def __init__(self, device: SimulatedDevice, endpoint: str = "sim://ttyUSB0"):
        super().__init__(name="DeviceClient")
        self.device = device
        self.endpoint = endpoint
        self.retry_delay = 2.0
        self.tmt_pending: deque[str] = deque()
        self.tx_count = 0

    def ttse__on_start(self):
        self.to_state("connecting")

    def ttse_connecting__on_enter(self):
        self.log("Entering connecting state", markers=["CONNECTING_ENTER"])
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
        self.log(
            f"Retrying in {self.retry_delay:.1f}s (cause: {reason})",
            markers=["RETRY_SCHEDULED"],
        )
        ttTimerSingleShot(seconds=self.retry_delay, name="retry_connect")
        self.retry_delay = min(self.retry_delay * 2.0, 30.0)

    def ttse_reconnecting__on_tmr_retry_connect(self, parcel: ttTimerParcel):
        self.to_state("connecting")

    # --- Connected: flush pending queue one Sparkle at a time ----------------
    def ttse_connected__on_enter(self):
        self.log("Device link connected", markers=["CONNECTED"])
        if self.tmt_pending:
            # Priority follow-up: runs BEFORE any already-queued ttsc__tmt
            self.to_sub_state("flushing")
        else:
            self.to_sub_state("transmitting")

    def ttse_connected__on_exit(self):
        self._close_device_link()

    def ttse_connected_flushing__on_enter(self):
        self.log("Flushing buffered transmissions", markers=["FLUSHING"])
        self._tts__flush()

    def _tts_connected_flushing__flush(self):
        if not self.tmt_pending:
            self.to_sub_state("transmitting")
            return

        # Peek first and pop only after success so mid-flush errors lose nothing
        data = self.tmt_pending[0]
        if not self._send_now(data):
            return

        self.tmt_pending.popleft()
        if self.tmt_pending:
            self._tts__flush()
        else:
            self.log("Pending buffer flushed", markers=["FLUSH_DONE"])
            self.to_sub_state("transmitting")

    def ttsc_connected_flushing__tmt(self, data: str):
        # Overrides ttsc__tmt while flushing to preserve FIFO order
        self.log(f"Buffered while flushing: {data}", markers=["BUFFERED"])
        self.tmt_pending.append(data)

    # --- Connected (sub-state transmitting): direct transmit -----------------
    def ttsc_connected_transmitting__tmt(self, data: str):
        if not self._send_now(data):
            self.tmt_pending.append(data)

    # --- Fallback when connecting or reconnecting ----------------------------
    def ttsc__tmt(self, data: str):
        self.log(f"Buffered while offline: {data}", markers=["BUFFERED"])
        self.tmt_pending.append(data)

    # --- Disconnect & Teardown -----------------------------------------------
    def ttsc__disconnect(self):
        self.log("Disconnect requested", markers=["DISCONNECT"])
        self.to_state("disconnected")

    def ttse_disconnected__on_enter(self):
        self.log("DeviceClient disconnected", markers=["DISCONNECTED"])
        self.finish()

    def ttse__on_finishing(self):
        self._close_device_link()

    # --- Synchronous Device Helpers ------------------------------------------
    def _send_now(self, data: str) -> bool:
        try:
            self._write_to_device(data)
            self.tx_count += 1
            self.log(
                f"Transmitted: {data}",
                markers=["TX"],
                probes={"tx_count": self.tx_count},
            )
            return True
        except (ConnectionError, OSError) as err:
            self.log(f"Transmit failed: {err}", markers=["TX_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return False

    def _open_device_link(self, endpoint: str):
        self.device.open(endpoint)

    def _write_to_device(self, data: str):
        self.device.transmit(data)

    def _close_device_link(self):
        self.device.close()


# =============================================================================
# 3. FORMULA (Testing Mode with Live FULL Terminal Output)
# =============================================================================
class DeviceDemoFormula(ttFormula):
    """Boots DeviceClient connected to the supplied SimulatedDevice."""

    def __init__(self, device: SimulatedDevice, endpoint: str = "sim://ttyUSB0"):
        super().__init__(name="DeviceDemoApp")
        self.device = device
        self.endpoint = endpoint

    def creating_formula(self):
        return {
            "tasktonic/project/name": "DeviceClientDemo",
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "FULL",
        }

    def creating_starting_tonics(self):
        self.client = DeviceClient(
            device=self.device,
            endpoint=self.endpoint,
        )


# =============================================================================
# 4. MARKDOWN REPORT HELPERS
# =============================================================================
def _render_trace_doc(doc) -> str:
    """Renders a ttDistillerTraceDoc to a Markdown string cleanly."""
    if hasattr(doc, "render"):
        return doc.render()
    if hasattr(doc, "to_markdown"):
        return doc.to_markdown()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir) / "section.md"
        doc.save(str(tmp_path))
        return tmp_path.read_text(encoding="utf-8")


def _format_device_log_markdown(device: SimulatedDevice) -> str:
    """Formats SimulatedDevice.sent as a clean Markdown numbered list."""
    lines = [
        f"Total open attempts: **{device.open_attempts}**",
        "",
        "Recorded entries in `SimulatedDevice.sent`:",
        "",
    ]
    for index, entry in enumerate(device.sent, start=1):
        lines.append(f"{index}. `{entry}`")
    return "\n".join(lines)


def _build_scenario_markdown(
    title: str,
    explanation: str,
    trace,
    device: SimulatedDevice,
) -> str:
    """Builds the Markdown section for one completed scenario run."""
    doc = (
        trace.create_doc()
        .add_header(title, level=2)
        .add_text(explanation)
        .add_header("Device Transmit List", level=3)
        .add_text(_format_device_log_markdown(device))
        .add_step_summary_table(title="Scenario Steps")
        .add_state_diagram(
            "DeviceClient",
            layer=0,
            title="State Diagram (`DeviceClient`)",
            label_mode="count",
        )
        .add_state_sequence(
            "DeviceClient",
            title="State Sequence (`DeviceClient`)",
        )
        .add_state_timeline(
            "DeviceClient",
            title="State Timeline (`DeviceClient`)",
        )
        .add_sequence_diagram(
            title="Full Sparkle & State Sequence Diagram",
            include_steps=True,
            include_system_sparkles=False,
        )
    )
    return _render_trace_doc(doc).strip()


# =============================================================================
# 5. THE FOUR SCENARIOS
# =============================================================================
def run_scenario_1_simple() -> str:
    """Scenario 1: Connect immediately, transmit 3x in connected.transmitting, disconnect."""
    print("\n" + "=" * 80)
    print("SCENARIO 1: Simple Connect, Transmit 3x & Disconnect")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=0)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("1. Simple Connect & Transmit 3x")
        .add_step("Wait for Transmitting & Send 3 Messages")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dlog="Connected (transmitting)! Fast-forwarding 0.5s and sending MSG #1..#3...",
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #1",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #2",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
            ],
        )
        .end_step()
        .add_step("All 3 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 3),
        )
        .on_match(
            dlog="3 messages sent. Fast-forwarding 1.0s and requesting disconnect...",
            fast_forward_sec=1.0,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        assert device.open_attempts == 1
        explanation = (
            "The client connects on the first attempt, enters sub-state "
            "`connected.transmitting`, transmits three numbered payloads "
            "directly, and closes the simulated device cleanly when "
            "`ttsc__disconnect` arrives."
        )
        return _build_scenario_markdown(
            title="Scenario 1: Simple Connect, Transmit 3x & Disconnect",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


def run_scenario_2_with_retries() -> str:
    """Scenario 2: Fail open 2x with virtual-time backoff (2s, 4s), succeed on 3rd."""
    print("\n" + "=" * 80)
    print("SCENARIO 2: Connect With 2 Failed Attempts & Exponential Backoff")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=2)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("2. Connect With 2 Retries")
        .add_step("Attempt 1 Fails -> Fast-Forward 2.0s")
        .expect(
            tonic="DeviceClient",
            on_state="reconnecting",
            check=("retry_delay", 2.0),
        )
        .on_match(
            dlog="Attempt 1 failed; fast-forwarding 2.0s for retry...",
            fast_forward_sec=2.0,
        )
        .end_step()
        .add_step("Attempt 2 Fails -> Fast-Forward 4.0s")
        .expect(
            tonic="DeviceClient",
            on_state="reconnecting",
            check=("retry_delay", 4.0),
        )
        .on_match(
            dlog="Attempt 2 failed; fast-forwarding 4.0s for retry...",
            fast_forward_sec=4.0,
        )
        .end_step()
        .add_step("Attempt 3 Succeeds -> Send 3 Messages")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dassert=("retry_delay", 2.0),
            dlog="Connected on attempt 3! Sending 3 numbered messages...",
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #1",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #2",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
            ],
        )
        .end_step()
        .add_step("All 3 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 3),
        )
        .on_match(
            dlog="3 messages sent. Fast-forwarding 1.5s and requesting disconnect...",
            fast_forward_sec=1.5,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        assert device.open_attempts == 3
        explanation = (
            "The simulated device rejects the first two `open()` calls with "
            "`ConnectionError`. `DeviceClient` catches the error locally, "
            "transitions to `reconnecting`, schedules non-blocking retry "
            "timers (2.0s, then 4.0s), succeeds on attempt 3, resets "
            "`retry_delay` back to 2.0s, enters `connected.transmitting`, "
            "transmits 3 messages, and disconnects."
        )
        return _build_scenario_markdown(
            title="Scenario 2: Connect With 2 Retries & Backoff",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


def run_scenario_3_direct_tmt_1() -> str:
    """Scenario 3: Send 2x during connecting (buffered), then 2x in transmitting."""
    print("\n" + "=" * 80)
    print("SCENARIO 3: Direct Transmit 1 (2x While Connecting, 2x After Flush)")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=0)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("3. Direct Transmit 1 (Buffer & Flush)")
        .add_step("Send 2 Messages While Connecting")
        .expect(tonic="DeviceClient", on_state="connecting")
        .on_match(
            dlog="Sending MSG #1 and MSG #2 while still connecting...",
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #1",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #2",)),
            ],
        )
        .end_step()
        .add_step("Enter Flushing Sub-State")
        .expect(tonic="DeviceClient", on_state="connected.flushing")
        .on_match(
            dassert=("tx_count", 0),
            dlog="Entered connected.flushing to drain MSG #1 and MSG #2...",
        )
        .end_step()
        .add_step("Flush Complete -> Send 2 Direct Messages")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dassert=("tx_count", 2),
            dlog="Entered connected.transmitting; sending MSG #3 and MSG #4...",
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #4",)),
            ],
        )
        .end_step()
        .add_step("All 4 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 4),
        )
        .on_match(
            dlog="4 messages sent in FIFO order. Fast-forwarding 1.0s and disconnecting...",
            fast_forward_sec=1.0,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "MSG #4",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        explanation = (
            "Two messages (`MSG #1`, `MSG #2`) arrive while the client is "
            "still in state `connecting` and fall back to `ttsc__tmt`, "
            "buffering into `tmt_pending`. As soon as the device opens, "
            "`ttse_connected__on_enter` switches to sub-state "
            "`connected.flushing`, sends both buffered messages one Sparkle "
            "at a time, switches to `connected.transmitting`, and transmits "
            "`MSG #3` and `MSG #4` directly."
        )
        return _build_scenario_markdown(
            title="Scenario 3: Direct Transmit 1 (Buffered During Connect)",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


def run_scenario_4_direct_tmt_2_race() -> str:
    """Scenario 4: 2nd transmit queued right behind _tts__attempt_connect (pre-switch race)."""
    print("\n" + "=" * 80)
    print("SCENARIO 4: Direct Transmit 2 (Pre-Switch Queue Race Protection)")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=0)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("4. Direct Transmit 2 (Pre-Switch Race)")
        .add_step("Queue MSG #1 Before Connect Attempt")
        .expect(tonic="DeviceClient", on_state="connecting")
        .on_match(
            dlog="Queuing MSG #1 while connecting (runs before connect)...",
            trigger_sparkle=("DeviceClient", "ttsc__tmt", ("MSG #1",)),
        )
        .end_step()
        .add_step("Queue MSG #2 Right Behind Connect Attempt")
        .expect(tonic="DeviceClient", on_log_marker="CONNECTING_ENTER")
        .on_match(
            dlog=(
                "Queuing MSG #2 right behind _tts__attempt_connect "
                "(already in FIFO queue when state switches to connected)..."
            ),
            trigger_sparkle=("DeviceClient", "ttsc__tmt", ("MSG #2",)),
        )
        .end_step()
        .add_step("Flushing Sub-State Intercepts Queued MSG #2")
        .expect(tonic="DeviceClient", on_state="connected.flushing")
        .on_match(
            dassert=("tx_count", 0),
            dlog=(
                "Priority follow-up entered connected.flushing BEFORE "
                "already-queued MSG #2 executes!"
            ),
        )
        .end_step()
        .add_step("Flush Complete (MSG #1 & #2) -> Send MSG #3 & #4")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dassert=("tx_count", 2),
            dlog=(
                "MSG #1 and MSG #2 flushed in strict FIFO order; "
                "sending MSG #3 and MSG #4 in connected.transmitting..."
            ),
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #4",)),
            ],
        )
        .end_step()
        .add_step("All 4 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 4),
        )
        .on_match(
            dlog="All 4 messages sent in strict FIFO order. Fast-forwarding 1.0s and disconnecting...",
            fast_forward_sec=1.0,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "MSG #4",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        explanation = (
            "Tests the subtle pre-switch queue race: `MSG #1` is queued while "
            "in `connecting` (buffered before `_tts__attempt_connect`), and "
            "`MSG #2` is queued immediately after `ttse_connecting__on_enter` "
            "so it sits right behind `_tts__attempt_connect` in the FIFO "
            "deque. When `_tts__attempt_connect` succeeds and calls "
            "`to_state('connected')`, priority follow-ups run "
            "`ttse_connected__on_enter` and enter `connected.flushing` "
            "**before** `MSG #2` pops off the deque. Late state binding "
            "therefore routes `MSG #2` into `ttsc_connected_flushing__tmt`, "
            "appending it behind `MSG #1`, before transitioning to "
            "`connected.transmitting` for `MSG #3` and `MSG #4`."
        )
        return _build_scenario_markdown(
            title="Scenario 4: Direct Transmit 2 (Pre-Switch Queue Race)",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 6. MAIN ENTRY POINT
# =============================================================================
def main():
    sections = [
        run_scenario_1_simple(),
        run_scenario_2_with_retries(),
        run_scenario_3_direct_tmt_1(),
        run_scenario_4_direct_tmt_2_race(),
    ]

    output_path = Path(__file__).with_name("device_client_scenarios.md")
    intro = (
        "# DeviceClient Live Scenario Report\n\n"
        "Auto-generated from live `ttDistillerScenario` runs of "
        "`DeviceClient` against `SimulatedDevice`. Every scenario asserts "
        "strict FIFO order in `SimulatedDevice.sent`.\n"
    )
    report_text = intro + "\n---\n\n" + "\n\n---\n\n".join(sections) + "\n"
    output_path.write_text(report_text, encoding="utf-8", newline="\n")

    print("\n" + "=" * 80)
    print(f"All 4 scenarios PASSED! Report written to: {output_path.resolve()}")
    print("=" * 80)


if __name__ == "__main__":
    main()