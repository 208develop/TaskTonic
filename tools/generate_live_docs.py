# tools/generate_live_docs.py
"""
Generates deterministic 'Living Architecture' technical documentation from real
TaskTonic v0.3 Distiller scenario runs into docs/UnderTheHood/traces/.
"""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from TaskTonic import (
    ttCatalyst,
    ttFormula,
    ttInfusionParcel,
    ttServiceParcel,
    ttShutdownMode,
    ttStateParcel,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreProcessor,
    ttStoreWatch,
    ttTimerParcel,
    ttTimerSingleShot,
    ttTonic,
)


def _testing_formula_cfg(real_time: bool = False) -> dict:
    return {
        "tasktonic/distiller": "testing",
        "tasktonic/distiller/real_time": real_time,
        "tasktonic/distiller/output": "none",
    }


# ==============================================================================
# BLUEPRINT 1: Single Tonic Full Lifecycle & Tightened Zombie Shield
# ==============================================================================
def _generate_01_tonic_lifecycle(out_dir: Path) -> tuple[str, str]:
    class LifecycleWorker(ttTonic):
        def __init__(self):
            super().__init__(name="Worker")
            self.blocked_calls = []

        def ttse__on_start(self):
            self.to_state("active", payload="boot_complete")

        def ttse_active__on_enter(self, parcel: ttStateParcel):
            self.log(
                f"Worker active (reason={parcel.payload})",
                markers=["ACTIVE_READY"],
            )

        def ttsc_active__process(self, value):
            self.log(f"Processed value={value}", markers=["WORK_DONE"], probes={"val": value})

        def ttsc__shutdown(self):
            self.log("Shutdown requested -> activating Zombie Shield")
            self.finish()
            # Both calls below are queued after ttsc__finish() and dropped by the Zombie Shield
            self.ttsc__process(999)
            self.ttse__late_external_event("stale")

        def ttse__late_external_event(self, tag):
            self.blocked_calls.append(tag)

        def ttse_active__on_exit(self):
            self.log("Exiting active state cleanly")

        def ttse__on_finishing(self):
            self.log("Running on_finishing cleanup")

        def ttse__on_finished(self):
            self.log("Worker completely finished", markers=["FINISHED_OK"])

    class LifecycleDocFormula(ttFormula):
        def creating_formula(self):
            return _testing_formula_cfg(real_time=False)

        def creating_starting_tonics(self):
            self.worker = LifecycleWorker()

    app = LifecycleDocFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Single Tonic Lifecycle & Zombie Shield")
            .add_step("Active -> Process Work")
                .expect(tonic="Worker", on_log_marker="ACTIVE_READY")
                .on_match(trigger_sparkle=("Worker", "ttsc__process", (42,)))
                .end_step()
            .add_step("Work Done -> Initiate Shutdown")
                .expect(tonic="Worker", on_log_marker="WORK_DONE")
                .on_match(trigger_sparkle=("Worker", "ttsc__shutdown", ()))
                .end_step()
            .add_step("Verify Clean Teardown")
                .expect(tonic="Worker", on_log_marker="FINISHED_OK")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert app.worker.blocked_calls == []

        filename = "01_tonic_lifecycle.md"
        doc = (
            trace.create_doc("Blueprint 01: Single Tonic Lifecycle & Zombie Shield")
            .add_text(
                "Auto-generated from a live `ttDistillerScenario` execution. "
                "Demonstrates creation (`LIQUID` -> `SPARKLING`), state entry, command processing, "
                "`finish()` teardown (`on_exit` -> `on_finishing` -> `DESTROYED` -> `on_finished`), "
                "and the tightened Zombie Shield dropping late commands and `ttse__` callbacks."
            )
            .add_state_diagram("Worker", title="State Transitions: Worker")
            .add_sequence_diagram(
                title="User-Level Sequence (Application Sparkles)",
                tonics=["LifecycleDocFormula", "Worker"],
                include_steps=False,
                include_system_sparkles=False,
            )
            .add_sequence_diagram(
                title="Under-the-Hood Sequence (Including Internal _ttss__ System Sparkles)",
                tonics=["LifecycleDocFormula", "Worker"],
                include_steps=False,
                include_system_sparkles=True,
            )
            .add_screen_log(title="Complete Execution Trace Log", colored=True)
        )
        doc.save(out_dir / filename)
        return filename, "Single Tonic Lifecycle & Tightened Zombie Shield"
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# BLUEPRINT 2: Supervision Tree (Crucial vs. Non-Crucial Infusions)
# ==============================================================================
def _generate_02_supervision_tree(out_dir: Path) -> tuple[str, str]:
    class ChildWorker(ttTonic):
        def __init__(self, name, crucial=False):
            super().__init__(name=name, crucial=crucial)

        def ttse__on_start(self):
            self.log(f"{self.name} online", markers=[f"{self.name}_READY"])

        def ttse__on_finished(self):
            self.log(f"{self.name} finished", markers=[f"{self.name}_DONE"])

    class SupervisorParent(ttTonic):
        def __init__(self):
            super().__init__(name="Supervisor")

        def ttse__on_start(self):
            self.temp = ChildWorker(name="TempChild", crucial=False)
            self.core = ChildWorker(name="CrucialChild", crucial=True)
            self.helper = ChildWorker(name="SiblingChild", crucial=False)
            self.log("Supervision tree built", markers=["TREE_READY"])

        def ttse__on_infusion_finished(self, parcel: ttInfusionParcel):
            self.log(
                f"Observed non-crucial finish: {parcel.name} (id={parcel.id})",
                markers=["INFUSION_NOTIFIED"],
            )

        def ttse__on_finished(self):
            self.log("Supervisor finished via crucial cascade", markers=["SUPERVISOR_DONE"])

    class TreeDocFormula(ttFormula):
        def creating_formula(self):
            return _testing_formula_cfg(real_time=False)

        def creating_starting_tonics(self):
            self.sup = SupervisorParent()

    app = TreeDocFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Supervision Tree Cascade")
            .add_step("Tree Online -> Finish Non-Crucial TempChild")
                .expect(tonic="TempChild", on_log_marker="TempChild_READY")
                .and_expect(tonic="CrucialChild", on_log_marker="CrucialChild_READY")
                .and_expect(tonic="SiblingChild", on_log_marker="SiblingChild_READY")
                .on_match(trigger_sparkle=("TempChild", "ttsc__finish", ()))
                .end_step()
            .add_step("Supervisor Receives ttInfusionParcel -> Finish CrucialChild")
                .expect(tonic="Supervisor", on_log_marker="INFUSION_NOTIFIED")
                .on_match(trigger_sparkle=("CrucialChild", "ttsc__finish", ()))
                .end_step()
            .add_step("Crucial Cascade Finishes Supervisor & SiblingChild")
                .expect(tonic="Supervisor", on_log_marker="SUPERVISOR_DONE")
                .and_expect(tonic="SiblingChild", on_log_marker="SiblingChild_DONE")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        filename = "02_supervision_tree.md"
        doc = (
            trace.create_doc("Blueprint 02: Supervision Tree (Crucial vs. Non-Crucial)")
            .add_text(
                "Shows how TaskTonic manages parent-child lifecycles: finishing a non-crucial child "
                "(`TempChild`) keeps `Supervisor` alive and delivers a `ttInfusionParcel` to "
                "`ttse__on_infusion_finished`. Finishing a `crucial=True` child (`CrucialChild`) "
                "cascades teardown upward to `Supervisor` and downward to remaining siblings (`SiblingChild`)."
            )
            .add_sequence_diagram(
                title="Supervision Tree Sequence",
                tonics=["Supervisor", "TempChild", "CrucialChild", "SiblingChild"],
                include_steps=False,
                include_system_sparkles=False,
            )
            .add_screen_log(title="Complete Execution Trace Log")
        )
        doc.save(out_dir / filename)
        return filename, "Supervision Tree (Crucial Cascade & ttInfusionParcel)"
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# BLUEPRINT 3: Multi-Client SERVICE Lifecycle & Atomic Orphan Teardown
# ==============================================================================
def _generate_03_service_lifecycle(out_dir: Path) -> tuple[str, str]:
    class SharedBusService(ttTonic):
        _tt_flavor = {
            "name": "BusService",
            "scope": "SERVICE",
        }

        def __init__(self, *args, **kwargs):
            super().__init__()
            self.clients = []

        def ttse__on_start(self):
            self.log("BusService initialized", markers=["SRV_START"])

        def ttse__on_service_base_added(self, parcel: ttServiceParcel):
            self.clients.append(parcel.client.name)
            self.log(
                f"Connected {parcel.client.name} (addr={parcel.get('addr')}, "
                f"count={parcel.client_count}, first={parcel.is_first})",
                markers=[f"SRV_ADD_{parcel.client_count}"],
            )

        def ttse__on_remove_service_base(self, parcel: ttServiceParcel):
            if parcel.client.name in self.clients:
                self.clients.remove(parcel.client.name)
            self.log(
                f"Disconnected {parcel.client.name} "
                f"(count={parcel.client_count}, last={parcel.is_last})",
                markers=[f"SRV_REM_{parcel.client.name}"],
            )

        def ttse__on_finished(self):
            self.log("BusService auto-closed on zero clients", markers=["SRV_FINISHED"])

    class BusClient(ttTonic):
        def __init__(self, name, addr):
            super().__init__(name=name)
            self.addr = addr
            self.bus = None

        def ttse__on_start(self):
            self.bus = SharedBusService(addr=self.addr)

        def ttse__on_finished(self):
            self.log(f"{self.name} offline", markers=[f"{self.name}_OFF"])

    class ServiceDocFormula(ttFormula):
        def creating_formula(self):
            return _testing_formula_cfg(real_time=False)

        def creating_starting_tonics(self):
            self.c1 = BusClient(name="Client_1", addr=1)
            self.c2 = BusClient(name="Client_2", addr=2)
            self.c3 = BusClient(name="Client_3", addr=3)

    app = ServiceDocFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Multi-Client SERVICE Lifecycle")
            .add_step("All 3 Clients Connected -> Finish Client_1")
                .expect(tonic="BusService", on_log_marker="SRV_ADD_3")
                .on_match(trigger_sparkle=("Client_1", "ttsc__finish", ()))
                .end_step()
            .add_step("Client_1 Removed -> Finish Client_2")
                .expect(tonic="BusService", on_log_marker="SRV_REM_Client_1")
                .on_match(trigger_sparkle=("Client_2", "ttsc__finish", ()))
                .end_step()
            .add_step("Client_2 Removed -> Finish Client_3")
                .expect(tonic="BusService", on_log_marker="SRV_REM_Client_2")
                .on_match(trigger_sparkle=("Client_3", "ttsc__finish", ()))
                .end_step()
            .add_step("Last Client Removed -> Service Auto-Closes")
                .expect(tonic="BusService", on_log_marker="SRV_FINISHED")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        filename = "03_service_lifecycle.md"
        doc = (
            trace.create_doc("Blueprint 03: Multi-Client SERVICE & Atomic Orphan Teardown")
            .add_text(
                "Demonstrates `scope: 'SERVICE'` with three clients passing per-client arguments "
                "via `ttServiceParcel`, incremental disconnects, and atomic `_ttss__finish_if_orphaned()` "
                "shutdown once the final client disconnects."
            )
            .add_sequence_diagram(
                title="Service Lifecycle Sequence (With Internal _ttss__ Accounting)",
                tonics=["Client_1", "Client_2", "Client_3", "BusService"],
                include_steps=False,
                include_system_sparkles=True,
            )
            .add_screen_log(title="Complete Execution Trace Log")
        )
        doc.save(out_dir / filename)
        return filename, "Multi-Client SERVICE & Atomic Orphan Teardown"
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# BLUEPRINT 4: 2D State Machine, Parallel Layer 1 & Late State Binding
# ==============================================================================
def _generate_04_state_machine(out_dir: Path) -> tuple[str, str]:
    class EspressoController(ttTonic):
        def __init__(self):
            super().__init__(name="Espresso")
            self.stale_cmd_hit = False

        def ttse__on_start(self):
            self.to_state("idle", layer=0)
            self.to_state(("led", "off"), layer=1)

        def ttse_idle__on_enter(self):
            self.log("Idle and ready", markers=["AT_IDLE"])

        def ttsc_idle__brew(self):
            self.to_state(("active", "heating"), layer=0, payload={"target_c": 92})
            self.to_sub_state("blink", layer=1)

        def ttsc_idle__stale_idle_cmd(self):
            self.stale_cmd_hit = True

        def ttse_active__on_enter(self):
            self.log("Main power relay ON")

        def ttse_active_heating__on_enter(self, parcel: ttStateParcel):
            self.log(f"Heating to {parcel.payload['target_c']}C", markers=["HEATING"])

        def ttsc_active_heating__temp_ok(self):
            self.to_sub_state("pumping", layer=0)

        def ttse_active_heating__on_exit(self):
            self.log("Heating complete")

        def ttse_active_pumping__on_enter(self):
            self.log("Extracting espresso", markers=["PUMPING"])

        def ttsc_active__abort(self):
            self.log("Cycle complete -> back to idle")
            self.to_state("idle", layer=0)
            self.to_sub_state("off", layer=1)

        def ttse_active__on_exit(self):
            self.log("Main power relay OFF")

        def ttse_1_led_blink__on_enter(self):
            self.log("LED blinking")

        def ttse_1_led_off__on_enter(self):
            self.log("LED off")

    class StateDocFormula(ttFormula):
        def creating_formula(self):
            return _testing_formula_cfg(real_time=False)

        def creating_starting_tonics(self):
            self.machine = EspressoController()

    app = StateDocFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("2D & Multi-Layer State Machine")
            .add_step("Idle -> Queue Brew + Stale Idle Command (Late Binding)")
                .expect(tonic="Espresso", on_log_marker="AT_IDLE")
                .on_match(
                    trigger_sparkle=[
                        ("Espresso", "ttsc__brew", ()),
                        ("Espresso", "ttsc__stale_idle_cmd", ()),
                    ]
                )
                .end_step()
            .add_step("Heating -> Switch Sub-State to Pumping")
                .expect(tonic="Espresso", on_log_marker="HEATING")
                .on_match(trigger_sparkle=("Espresso", "ttsc__temp_ok", ()))
                .end_step()
            .add_step("Pumping -> Abort Back to Idle")
                .expect(tonic="Espresso", on_log_marker="PUMPING")
                .on_match(trigger_sparkle=("Espresso", "ttsc__abort", ()))
                .end_step()
            .add_step("Returned to Idle (Stale Command Safely Dropped)")
                .expect(tonic="Espresso", on_log_marker="AT_IDLE")
                .on_match(dassert=("stale_cmd_hit", False))
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        filename = "04_state_machine_2d_layers.md"
        doc = (
            trace.create_doc("Blueprint 04: 2D State Machine, Parallel Layers & Late Binding")
            .add_text(
                "Illustrates hierarchical 2D state cascades (`active` -> `active.heating` -> "
                "`active.pumping` -> `idle`), an independent orthogonal state machine on `layer=1`, "
                "`ttStateParcel` payload delivery, and Late State Binding dropping `ttsc__stale_idle_cmd`."
            )
            .add_state_diagram("Espresso", layer=0, title="Layer 0: Main Brew Cycle")
            .add_state_diagram("Espresso", layer=1, title="Layer 1: Independent Status LED")
            .add_sequence_diagram(
                title="Transition & Hook Cascade Sequence",
                tonics=["Espresso"],
                include_steps=False,
                include_system_sparkles=False,
            )
            .add_screen_log(title="Complete Execution Trace Log")
        )
        doc.save(out_dir / filename)
        return filename, "2D & Parallel Layer State Machines + Late Binding"
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# BLUEPRINT 5: Reactive ttStore Pipeline (Producer -> Processor -> Collector)
# ==============================================================================
def _generate_05_store_pipeline(out_dir: Path) -> tuple[str, str]:
    class SensorProducer(ttTonic):
        def __init__(self):
            super().__init__(name="SensorDriver")
            self.motor = ttStore("daq").at("drive/motor#0")

        def ttse__on_start(self):
            self.motor.set({"voltage": 24.0, "current": 0.0})
            self.log("Sensor driver ready", markers=["SENSOR_READY"])

        def ttsc__emit_burst(self):
            for amp in (1.0, 2.0, 3.0, 4.0):
                self.motor["current"] = amp
            self.log("Burst written to ttStore('daq')", markers=["BURST_DONE"])

    class DashboardConsumer(ttTonic):
        def __init__(self):
            super().__init__(name="Dashboard")
            self.motor = ttStore("daq").at("drive/motor#0")
            self.power_updates = []

        def ttse__on_start(self):
            self.col = ttStoreCollector(
                self.motor.at("power"),
                name="power_gauge",
                mode="throttle",
                interval=0.5,
                maxlen=32,
            )
            self.log("Dashboard collector armed", markers=["DASH_READY"])

        def ttse__on_store_power_gauge(self, parcel: ttStoreParcel):
            self.power_updates.append((parcel.val, parcel.count))
            self.log(
                f"Gauge update: {parcel.val}W (coalesced={parcel.count}, avg={parcel.avg():.1f}W)",
                markers=[f"GAUGE_{len(self.power_updates)}"],
                probes={"power_w": parcel.val},
            )

    class StorePipelineFormula(ttFormula):
        def creating_formula(self):
            return _testing_formula_cfg(real_time=False)

        def creating_starting_tonics(self):
            self.dsp_cat = ttCatalyst(
                name="DspCatalyst",
                shutdown_mode=ttShutdownMode.SUSTAINED,
            )
            self.sensor = SensorProducer()
            motor = ttStore("daq").at("drive/motor#0")
            self.proc = ttStoreProcessor(
                source=motor.pick("voltage", "current"),
                target=motor.at("power"),
                func=lambda p: round((p["voltage"] or 0.0) * (p["current"] or 0.0), 1),
                name="PowerProcessor",
                catalyst=self.dsp_cat,
            )
            self.dash = DashboardConsumer()

    app = StorePipelineFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Reactive ttStore Pipeline")
            .add_step("Pipeline Armed -> Emit Current Burst")
                .expect(tonic="SensorDriver", on_log_marker="SENSOR_READY")
                .and_expect(tonic="Dashboard", on_log_marker="DASH_READY")
                .and_expect(tonic="PowerProcessor", on_sparkle="ttse__on_start")
                .on_match(trigger_sparkle=("SensorDriver", "ttsc__emit_burst", ()))
                .end_step()
            .add_step("Leading Gauge Update -> Fast-Forward 0.6s for Coalesced Trailing Batch")
                .expect(tonic="Dashboard", on_log_marker="GAUGE_1")
                .on_match(fast_forward_sec=0.6)
                .end_step()
            .add_step("Verify Final Coalesced Power Reading (96.0W)")
                .expect(tonic="Dashboard", on_log_marker="GAUGE_2")
                .on_match(dassert=("@daq[drive/motor#0/power]", 96.0))
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        filename = "05_store_reactive_pipeline.md"
        doc = (
            trace.create_doc("Blueprint 05: Reactive ttStore Pipeline (Producer -> Processor -> Collector)")
            .add_text(
                "Shows clean separation between hardware I/O (`SensorDriver`), asynchronous derived "
                "computation (`PowerProcessor` running on `DspCatalyst`), and rate-limited UI consumption "
                "(`Dashboard` with a throttled `ttStoreCollector`)."
            )
            .add_sequence_diagram(
                title="Cross-Catalyst Store Pipeline Sequence",
                tonics=["SensorDriver", "PowerProcessor", "Dashboard"],
                include_steps=False,
                include_system_sparkles=False,
            )
            .add_probe_table("power_w", tonic_name="Dashboard", title="Recorded Gauge Probes")
            .add_screen_log(title="Complete Execution Trace Log")
        )
        doc.save(out_dir / filename)
        return filename, "Reactive ttStore Pipeline (Producer -> Processor -> Collector)"
    finally:
        if getattr(app, "dsp_cat", None) is not None:
            app.dsp_cat.stop()
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# BLUEPRINT 6: Unit Testing a TUT with ttPlacebo & Virtual Time
# ==============================================================================
def _generate_06_placebo_testing(out_dir: Path) -> tuple[str, str]:
    class RemoteDownloader(ttTonic):
        def __init__(self, endpoint):
            super().__init__(name="Downloader")
            self.endpoint = endpoint

        def ttse__on_start(self):
            raise RuntimeError("Real downloader must never run under ttPlacebo!")

        def ttsc__fetch(self, version):
            raise RuntimeError("Real network must never be called under ttPlacebo!")

    class FirmwareUpdaterTUT(ttTonic):
        def __init__(self):
            super().__init__(name="UpdaterTUT")
            self.installed = None

        def ttse__on_start(self):
            self.net = RemoteDownloader("https://updates.example.com")
            self.to_state("idle")

        def ttsc_idle__update(self, version):
            self.to_state("downloading")
            self.net.ttsc__fetch(version)
            self.timeout = ttTimerSingleShot(seconds=10.0, name="dl_timeout")

        def ttse_downloading__on_payload(self, data):
            self.timeout.stop()
            self.installed = data["version"]
            self.log(f"Installed {self.installed}", markers=["INSTALLED"])
            self.to_state("ready")

        def ttse_downloading__on_tmr_dl_timeout(self, parcel: ttTimerParcel):
            self.to_state("error")

    class PlaceboDocFormula(ttFormula):
        def creating_formula(self):
            return _testing_formula_cfg(real_time=False)

        def creating_starting_tonics(self):
            self.distiller.substitute(RemoteDownloader, name="MockNet")
            self.tut = FirmwareUpdaterTUT()

    app = PlaceboDocFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Unit Testing TUT with ttPlacebo")
            .add_step("TUT Idle -> Trigger Firmware Update")
                .expect(tonic="UpdaterTUT", on_state="idle")
                .on_match(trigger_sparkle=("UpdaterTUT", "ttsc__update", ("v0.3.0",)))
                .end_step()
            .add_step("Placebo Intercepts Fetch -> Simulate Response")
                .expect(tonic="MockNet", on_sparkle="ttsc__fetch")
                .on_match(
                    reply_from_placebo=(
                        "MockNet",
                        "ttse__on_payload",
                        ({"version": "v0.3.0"},),
                    )
                )
                .end_step()
            .add_step("Verify Installed & Ready")
                .expect(tonic="UpdaterTUT", on_state="ready")
                .on_match(dassert=("installed", "v0.3.0"))
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        filename = "06_placebo_unit_testing.md"
        doc = (
            trace.create_doc("Blueprint 06: Unit Testing a TUT with ttPlacebo")
            .add_text(
                "Shows zero-touch dependency substitution: `RemoteDownloader` is transparently "
                "replaced by `MockNet` (`ttPlacebo`) without altering production code. "
                "Embedded step markers show exactly where each scenario assertion matched."
            )
            .add_step_summary_table(title="Scenario Step Verification")
            .add_sequence_diagram(
                title="TUT <-> Placebo Test Sequence (With Scenario Steps)",
                tonics=None,
                include_steps=True,
                include_system_sparkles=False,
            )
            .add_screen_log(title="Complete Execution Trace Log")
        )
        doc.save(out_dir / filename)
        return filename, "Unit Testing a TUT with ttPlacebo"
    finally:
        app.finish_distilling(reset_framework=True)


def generate_all_live_docs(root_dir: Path | str | None = None) -> Path:
    """Runs all living documentation blueprints and writes an index page."""
    base_root = Path(root_dir) if root_dir is not None else PROJECT_ROOT
    out_dir = base_root / "docs" / "UnderTheHood" / "traces"
    out_dir.mkdir(parents=True, exist_ok=True)

    generators = (
        _generate_01_tonic_lifecycle,
        _generate_02_supervision_tree,
        _generate_03_service_lifecycle,
        _generate_04_state_machine,
        _generate_05_store_pipeline,
        _generate_06_placebo_testing,
    )

    print(f"--- Generating Living Architecture Blueprints in: {out_dir} ---")
    generated = []
    for gen_fn in generators:
        fname, title = gen_fn(out_dir)
        generated.append((fname, title))
        print(f"  + Generated live trace doc: {fname}")

    index_lines = [
        "# Living Architecture Blueprints",
        "",
        "These technical trace reports are **automatically generated** by running real "
        "`ttDistillerScenario` executions against the current TaskTonic v0.3 codebase "
        "(`python tools/generate_live_docs.py`). Every Mermaid sequence diagram, state diagram, "
        "and trace log reflects verified runtime behavior.",
        "",
        "| Blueprint | Focus |",
        "| :--- | :--- |",
    ]
    for fname, title in generated:
        index_lines.append(f"| [{fname}]({fname}) | {title} |")

    (out_dir / "index.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")
    print("  + Generated live trace index: index.md")
    print("--- Living Architecture Generation Complete! ---\n")
    return out_dir


if __name__ == "__main__":
    generate_all_live_docs(PROJECT_ROOT)