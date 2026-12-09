# testing/_tasktonic/test_15_init_contract.py
import pytest

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStartParcel,
    ttStateParcel,
    ttStore,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttTonicSparkleMixin import TaskTonicSyntaxError


# ==============================================================================
# TEST 1: Hard Pure Python __init__ Guard + Clean Rollback on Exception
# ==============================================================================
class GoodChild(ttTonic):
    pass


class IllegalChildInInit(ttTonic):
    def __init__(self):
        super().__init__(name="IllegalChildHost")
        GoodChild(name="ForbiddenChild")


class IllegalTimerInInit(ttTonic):
    def __init__(self):
        super().__init__(name="IllegalTimerHost")
        ttTimerSingleShot(seconds=1.0, name="forbidden_tmr")


class IllegalStateInInit(ttTonic):
    def __init__(self):
        super().__init__(name="IllegalStateHost")
        self.to_state("ACTIVE")


class IllegalLogInInit(ttTonic):
    def __init__(self):
        super().__init__(name="IllegalLogHost")
        self.log("Forbidden log in init")


class IllegalSparkleInInit(ttTonic):
    def __init__(self):
        super().__init__(name="IllegalSparkleHost")
        self.ttsc__ping()

    def ttsc__ping(self):
        pass


class FlakySingleton(ttTonic):
    _tt_flavor = {"name": "FlakySing", "scope": "SINGLETON"}
    should_fail = True

    def __init__(self):
        super().__init__()
        if FlakySingleton.should_fail:
            raise ValueError("Init exploded cleanly")
        self.ready = True


class GuardRunnerTonic(ttTonic):
    def __init__(self):
        super().__init__(name="GuardRunner")
        # Pure Python + thread-safe ttStore cursor in __init__ MUST be allowed
        self.cfg_node = ttStore("init_cfg").at("settings")
        self.all_passed = False

    def ttse__on_start(self):
        with pytest.raises(RuntimeError, match="Pure Python __init__ Violation"):
            IllegalChildInInit()

        with pytest.raises(RuntimeError, match="Pure Python __init__ Violation"):
            IllegalTimerInInit()

        with pytest.raises(RuntimeError, match="Pure Python __init__ Violation"):
            IllegalStateInInit()

        with pytest.raises(RuntimeError, match="Pure Python __init__ Violation"):
            IllegalLogInInit()

        with pytest.raises(RuntimeError, match="Pure Python __init__ Violation"):
            IllegalSparkleInInit()

        # Verify zero residue in Ledger from any of the failed initializations
        for bad_name in (
            "IllegalChildHost",
            "IllegalTimerHost",
            "IllegalStateHost",
            "IllegalLogHost",
            "IllegalSparkleHost",
        ):
            assert self.ledger.get_tonic_by_name(bad_name) is None

        # Verify Singleton rollback on exception allows a clean subsequent retry
        FlakySingleton.should_fail = True
        with pytest.raises(ValueError, match="Init exploded cleanly"):
            FlakySingleton()
        assert self.ledger.get_singleton("FlakySing") is None

        FlakySingleton.should_fail = False
        ok_sing = FlakySingleton()
        assert ok_sing.ready is True
        assert self.ledger.get_singleton("FlakySing") is ok_sing

        self.all_passed = True
        self.log("Init guard & rollback verified", markers=["GUARD_OK"])


class GuardFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.runner = GuardRunnerTonic()


def test_init_guard_blocks_tasktonic_calls_and_rolls_back_cleanly():
    app = GuardFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Pure Python __init__ Guard & Rollback")
            .add_step("Verify All Guard Checks")
                .expect(tonic="GuardRunner", on_log_marker="GUARD_OK")
                .on_match(dassert=("all_passed", True))
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 2: ttStartParcel, ttStateParcel, get_state() & Cross-Catalyst Init Copy
# ==============================================================================
class BgParcelWorker(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "InitCopyBgCat",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, cfg_dict, payload=None):
        super().__init__(name="BgParcelWorker", payload=payload)
        # Mutate our local copy during __init__ to verify caller's dict is untouched
        cfg_dict["worker_mutated"] = True
        self.cfg = cfg_dict
        self.start_info = None
        self.state_trace = []

    def ttse__on_start(self, parcel: ttStartParcel):
        self.start_info = (parcel.payload, parcel.get("payload"), self.cfg["mode"])
        self.to_state("RUNNING", payload={"reason": "boot"})

    def ttse_RUNNING__on_enter(self, parcel: ttStateParcel):
        self.state_trace.append(
            ("enter_running", parcel.old_state, parcel.new_state, parcel.layer, parcel.payload)
        )
        assert self.get_state() == ("RUNNING", None)
        self.to_sub_state("HEATING", payload="target=90C")

    def ttse_RUNNING_HEATING__on_enter(self, parcel: ttStateParcel):
        self.state_trace.append(
            ("enter_heating", parcel.old_state, parcel.new_state, parcel.payload)
        )
        self.to_state("IDLE", payload={"done": True})

    def ttse_RUNNING_HEATING__on_exit(self, parcel: ttStateParcel):
        self.state_trace.append(
            ("exit_heating", parcel.old_state, parcel.new_state, parcel.payload)
        )

    def ttse_IDLE__on_enter(self, parcel: ttStateParcel):
        self.state_trace.append(
            ("enter_idle", parcel.old_state, parcel.new_state, parcel.payload)
        )
        self.log("Worker completed parcels", markers=["PARCEL_WORKER_DONE"])


class ParcelHostFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": True,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.caller_cfg = {"mode": "turbo"}
        self.worker = BgParcelWorker(self.caller_cfg, payload={"seed": 42})


def test_start_parcel_state_parcel_and_cross_catalyst_init_copy():
    app = ParcelHostFormula()
    try:
        scenario = (
            app.distiller.create_scenario("ttStartParcel & ttStateParcel")
            .add_step("Worker Completed Transitions")
                .expect(tonic="BgParcelWorker", on_log_marker="PARCEL_WORKER_DONE")
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True

        # Cross-Catalyst init safe-copy protected caller's dict
        assert "worker_mutated" not in app.caller_cfg
        assert app.worker.start_info == ({"seed": 42}, {"seed": 42}, "turbo")

        assert app.worker.state_trace == [
            ("enter_running", (None, None), ("RUNNING", None), 0, {"reason": "boot"}),
            ("enter_heating", ("RUNNING", None), ("RUNNING", "HEATING"), "target=90C"),
            ("exit_heating", ("RUNNING", "HEATING"), ("IDLE", None), {"done": True}),
            ("enter_idle", ("RUNNING", "HEATING"), ("IDLE", None), {"done": True}),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 3: Custom-Prefix Multi-Dunder Routing (e.g. ttqt__widget__signal)
# ==============================================================================
def test_custom_prefix_allows_multi_dunder_while_core_prefixes_stay_strict():
    class QtStyleTonic(ttTonic):
        _tt_custom_prefixes = ("scoop", "ttqt")

        def __init__(self):
            super().__init__(name="QtStyle")
            self.hits = []

        def ttse__on_start(self):
            self.to_state("IDLE")

        def ttqt_IDLE__btn_start__clicked(self):
            self.hits.append("IDLE_CLICK")
            self.to_state("ACTIVE")

        def ttqt__btn_start__clicked(self):
            self.hits.append("GENERIC_CLICK")
            self.log("Qt generic click", markers=["QT_DONE"])

    assert "ttqt__btn_start__clicked" in QtStyleTonic._tt_interfaces
    assert "IDLE" in QtStyleTonic._tt_states

    # Core prefixes still strictly reject multiple '__'
    with pytest.raises(TaskTonicSyntaxError, match="has multiple '__'"):
        class BadCoreMultiDunder(ttTonic):
            _tt_custom_prefixes = ("scoop", "ttqt")

            def ttsc__sub__action(self):
                pass

    class QtRoutingFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": False,
                "tasktonic/distiller/output": "none",
            }

        def creating_starting_tonics(self):
            self.qt = QtStyleTonic()

    app = QtRoutingFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Custom Prefix Multi-Dunder State Routing")
            .add_step("IDLE Ready -> Fire Qt Signal Twice")
                .expect(tonic="QtStyle", on_state="IDLE")
                .on_match(
                    trigger_sparkle=[
                        ("QtStyle", "ttqt__btn_start__clicked", ()),
                        ("QtStyle", "ttqt__btn_start__clicked", ()),
                    ]
                )
                .end_step()
            .add_step("Generic Click Handled In ACTIVE")
                .expect(tonic="QtStyle", on_log_marker="QT_DONE")
                .on_match(dassert=("hits", ["IDLE_CLICK", "GENERIC_CLICK"]))
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True
    finally:
        app.finish_distilling(reset_framework=True)