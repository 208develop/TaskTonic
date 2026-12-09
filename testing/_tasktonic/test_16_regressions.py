# testing/_tasktonic/test_16_regressions.py
from TaskTonic import (
    ttFormula,
    ttLC,
    ttPlacebo,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreProcessor,
    ttTonic,
    ttTimerSingleShot,
)


# ==============================================================================
# TEST 1: ttPlacebo Never Executes Production Lifecycle Hooks on Substituted Class
# ==============================================================================
class ProductionHardwareService(ttTonic):
    _tt_flavor = {
        "name": "ProdHwService",
        "scope": "SERVICE",
    }

    def __init__(self, device_path="/dev/real_hw"):
        super().__init__()
        self.device_path = device_path

    def ttse__on_start(self):
        raise RuntimeError("Production ttse__on_start MUST NOT run under ttPlacebo!")

    def ttse__on_service_base_added(self, parcel):
        raise RuntimeError("Production ttse__on_service_base_added MUST NOT run under ttPlacebo!")

    def ttse__on_remove_service_base(self, parcel):
        raise RuntimeError("Production ttse__on_remove_service_base MUST NOT run under ttPlacebo!")

    def ttse__on_finishing(self):
        raise RuntimeError("Production ttse__on_finishing MUST NOT run under ttPlacebo!")

    def ttse__on_finished(self):
        raise RuntimeError("Production ttse__on_finished MUST NOT run under ttPlacebo!")

    def ttsc__send_cmd(self, cmd):
        raise RuntimeError("Production ttsc__send_cmd MUST NOT run under ttPlacebo!")


class CustomServicePlacebo(ttPlacebo):
    def ttse__on_start(self):
        self.custom_started = True
        self.log("Custom placebo started", markers=["CUSTOM_PLACEBO_START"])


class ServiceClientTUT(ttTonic):
    def __init__(self):
        super().__init__(name="SvcClientTUT")
        self.hw = None

    def ttse__on_start(self):
        self.hw = ProductionHardwareService(device_path="/dev/ttyUSB0")
        self.hw.ttsc__send_cmd("PING")
        self.log("Client sent command", markers=["CLIENT_SENT"])


class PlaceboServiceFormula(ttFormula):
    def __init__(self, with_tonic=None):
        self.with_tonic = with_tonic
        super().__init__()

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.distiller.substitute(
            ProductionHardwareService,
            with_tonic=self.with_tonic,
            name="ProdHwService",
        )
        self.client = ServiceClientTUT()


def test_placebo_blocks_production_lifecycle_hooks_and_auto_tears_down_service():
    app = PlaceboServiceFormula(with_tonic=None)
    try:
        scenario = (
            app.distiller.create_scenario("Placebo Service Isolation")
            .add_step("Intercept Command Without Running Production Hooks")
                .expect(tonic="ProdHwService", on_sparkle="ttsc__send_cmd")
                .on_match(trigger_sparkle=("SvcClientTUT", "ttsc__finish", ()))
                .end_step()
            .add_step("Service Placebo Auto-Finishes When Last Client Leaves")
                .expect(tonic="ProdHwService", on_sparkle="ttse__on_finished")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        placebo = app.client.hw
        assert placebo.life_cycle == ttLC.FINISHED
        # Only user command was recorded, NOT internal _ttss__ / lifecycle hooks
        assert [call[0] for call in placebo.recorded_calls] == ["ttsc__send_cmd"]
    finally:
        app.finish_distilling(reset_framework=True)


def test_custom_placebo_subclass_own_lifecycle_hook_still_runs():
    app = PlaceboServiceFormula(with_tonic=CustomServicePlacebo)
    try:
        scenario = (
            app.distiller.create_scenario("Custom Placebo Subclass Hook")
            .add_step("Custom Placebo Started & Intercepted Command")
                .expect(tonic="ProdHwService", on_log_marker="CUSTOM_PLACEBO_START")
                .and_expect(tonic="ProdHwService", on_sparkle="ttsc__send_cmd")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert getattr(app.client.hw, "custom_started", False) is True
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 2: Collector pause()/resume() in Throttle, Batch+max_wait & Crucial Processor
# ==============================================================================
class CollectorRegressionTonic(ttTonic):
    def __init__(self):
        super().__init__(name="ColReg")
        self.store = ttStore("col_reg")
        self.throttle_vals = []
        self.batch_snapshots = []

    def ttse__on_start(self):
        self.thr_col = ttStoreCollector(
            self.store.at("thr/val"),
            name="thr",
            mode="throttle",
            interval=1.0,
        )
        self.batch_col = ttStoreCollector(
            self.store.at("bat/val"),
            name="bat",
            pulse=True,
            mode="batch",
            batch_size=3,
            max_wait=1.0,
            drain=True,
        )
        self.proc = ttStoreProcessor(
            source=self.store.at("proc/in"),
            target=self.store.at("proc/out"),
            func=lambda p: p.val * 2,
            name="CrucialProc",
            crucial=True,
        )
        self.log("Collectors ready", markers=["COL_READY"])

    def ttsc__step_pause_throttle(self):
        self.store["thr/val"] = 1
        self.thr_col.pause()
        self.store["thr/val"] = 2
        self.thr_col.resume()
        self.store["thr/val"] = 3

    def ttsc__step_batch_fill_first(self):
        # Start batch #1 at t=0.0 (arms max_wait for t=1.0) and trigger batch #2 at t=0.6
        self.store["bat/val"] = "A1"
        ttTimerSingleShot(
            seconds=0.6,
            on_trigger=self.ttsc__step_batch_complete_and_start_second,
        )

    def ttsc__step_batch_complete_and_start_second(self, parcel=None):
        # Runs at t=0.6: finishes batch #1 (size=3) and starts batch #2 ('B1')
        self.store["bat/val"] = "A2"
        self.store["bat/val"] = "A3"
        self.store["bat/val"] = "B1"
        self.log("Batch 2 started", markers=["BAT2_STARTED"])

    def ttse__on_store_thr(self, parcel: ttStoreParcel):
        self.throttle_vals.append(parcel.val)
        self.log(f"Thr={parcel.val}", markers=[f"THR_{parcel.val}"])

    def ttse__on_store_bat(self, parcel: ttStoreParcel):
        self.batch_snapshots.append((round(parcel.timestamp, 2), parcel.samples))
        self.log(
            f"Bat={parcel.samples}",
            markers=[f"BAT_N_{len(self.batch_snapshots)}"],
        )


class CollectorRegressionFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.reg = CollectorRegressionTonic()

def test_collector_pause_resume_throttle_batch_max_wait_and_crucial_processor():
    app = CollectorRegressionFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Collector Pause/Resume & Batch MaxWait")
            .add_step("Ready -> Test Throttle Pause/Resume & Start Batch 1")
                .expect(tonic="ColReg", on_log_marker="COL_READY")
                .on_match(
                    trigger_sparkle=[
                        ("ColReg", "ttsc__step_pause_throttle", ()),
                        ("ColReg", "ttsc__step_batch_fill_first", ()),
                    ],
                )
                .end_step()
            .add_step("Verify Throttle Resumed Immediately -> Jump 0.6s")
                .expect(tonic="ColReg", on_log_marker="THR_3")
                .on_match(
                    dassert=("throttle_vals", [1, 3]),
                    fast_forward_sec=0.6,
                )
                .end_step()
            .add_step("At t=0.6s Batch 1 Complete & Batch 2 Started -> Jump 1.1s to t=1.7s")
                .expect(tonic="ColReg", on_log_marker="BAT_N_1")
                .and_expect(tonic="ColReg", on_log_marker="BAT2_STARTED")
                .on_match(
                    dassert=(
                        lambda ctx: ctx.tonic.batch_snapshots[0][1] == ("A1", "A2", "A3"),
                        "Batch 1 samples mismatch",
                    ),
                    fast_forward_sec=1.1,
                )
                .end_step()
            .add_step("Batch 2 Flushes Only After Full max_wait (t>=1.6s)")
                .expect(tonic="ColReg", on_log_marker="BAT_N_2")
                .on_match(
                    dassert=[
                        (
                            lambda ctx: ctx.tonic.batch_snapshots[1][1] == ("B1",),
                            "Batch 2 samples mismatch",
                        ),
                        (
                            lambda ctx: ctx.tonic.batch_snapshots[1][0] >= 1.6,
                            "Batch 2 flushed too early due to stale max_wait timer",
                        ),
                    ],
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert app.reg.proc.id in app.ledger.crucial_infusions
    finally:
        app.finish_distilling(reset_framework=True)