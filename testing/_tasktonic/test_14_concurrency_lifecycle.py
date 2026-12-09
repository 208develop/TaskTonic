# testing/_tasktonic/test_14_concurrency_lifecycle.py
import threading
import time
import pytest

from TaskTonic import (
    ttCatalyst,
    ttFormula,
    ttInfusionParcel,
    ttServiceParcel,
    ttShutdownMode,
    ttTonic,
)


# ==============================================================================
# TEST 1: Service Parcel Args/Kwargs, Cross-Catalyst Copy & Orphan Ping-Pong
# ==============================================================================
class SerialBusService(ttTonic):
    _tt_flavor = {
        "name": "SerialBusService",
        "scope": "SERVICE",
        "catalyst": {
            "name": "ServiceBgCat",
            "shutdown_mode": ttShutdownMode.SUSTAINED,
        },
    }

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.active_ports = {}
        self.history = []
        self.count_mismatches = 0

    def ttse__on_service_base_added(self, parcel: ttServiceParcel):
        port = parcel.get("port")
        cfg = parcel.get("cfg")
        if isinstance(cfg, dict):
            # Mutate local copy to verify caller's dict on another Catalyst is isolated
            cfg["opened_by_service"] = True
        self.active_ports[parcel.client.id] = port
        if parcel.client_count != len(self.active_ports):
            self.count_mismatches += 1
        self.history.append(("add", parcel.client.name, port, parcel.client_count, parcel.is_first))
        self.log(
            f"Service added {parcel.client.name} ({port})",
            markers=[f"SRV_ADD_{parcel.client.name}"],
        )

    def ttse__on_remove_service_base(self, parcel: ttServiceParcel):
        self.active_ports.pop(parcel.client.id, None)
        if parcel.client_count != len(self.active_ports):
            self.count_mismatches += 1
        self.history.append(("rem", parcel.client.name, None, parcel.client_count, parcel.is_last))
        self.log(
            f"Service removed {parcel.client.name}",
            markers=[f"SRV_REM_{parcel.client.name}"],
        )

    def ttse__on_finished(self):
        self.log("SerialBusService terminated", markers=["SRV_FINISHED"])


class SerialClient(ttTonic):
    def __init__(self, name, port, cfg_dict, catalyst=None):
        super().__init__(name=name, catalyst=catalyst)
        self.port = port
        self.cfg_dict = cfg_dict
        self.service = None

    def ttse__on_start(self):
        self.service = SerialBusService(port=self.port, cfg=self.cfg_dict)
        self.log(f"{self.name} online", markers=[f"{self.name}_ONLINE"])


class ServiceParcelFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": True,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.cfg_a = {"baud": 115200}
        self.cfg_b = {"baud": 9600}
        self.cat_a = ttCatalyst(name="ClientCatA", shutdown_mode=ttShutdownMode.SUSTAINED)
        self.cat_b = ttCatalyst(name="ClientCatB", shutdown_mode=ttShutdownMode.SUSTAINED)
        self.client_a = SerialClient(name="ClientA", port="COM1", cfg_dict=self.cfg_a, catalyst=self.cat_a)
        self.client_b = SerialClient(name="ClientB", port="COM2", cfg_dict=self.cfg_b, catalyst=self.cat_b)


def test_service_parcel_cross_catalyst_accounting_and_safe_copy():
    app = ServiceParcelFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Cross-Catalyst ttServiceParcel")
            .add_step("Both Clients Connected")
                .expect(tonic="SerialBusService", on_log_marker="SRV_ADD_ClientA")
                .and_expect(tonic="SerialBusService", on_log_marker="SRV_ADD_ClientB")
                .on_match(
                    trigger_sparkle=[
                        ("ClientA", "ttsc__finish", ()),
                        ("ClientB", "ttsc__finish", ()),
                    ]
                )
                .end_step()
            .add_step("Service Auto-Closes After Last Client")
                .expect(tonic="SerialBusService", on_log_marker="SRV_FINISHED")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=3.0)
        assert trace.result() is True

        srv = app.client_a.service
        assert srv is app.client_b.service
        assert srv.count_mismatches == 0
        # Verify caller dicts were safely copied across Catalysts
        assert "opened_by_service" not in app.cfg_a
        assert "opened_by_service" not in app.cfg_b

        adds = [h for h in srv.history if h[0] == "add"]
        rems = [h for h in srv.history if h[0] == "rem"]
        assert [a[3] for a in adds] == [1, 2]
        assert [a[4] for a in adds] == [True, False]
        assert [r[3] for r in rems] == [1, 0]
        assert [r[4] for r in rems] == [False, True]
    finally:
        for cat_name in ("ClientCatA", "ClientCatB", "ServiceBgCat"):
            cat = app.ledger.get_catalyst(cat_name)
            if cat:
                cat.stop()
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 2: Finishing Service Eviction + Replacement Never Clobbered in Ledger
# ==============================================================================
class ReplaceableService(ttTonic):
    _tt_flavor = {
        "name": "ReplaceableSvc",
        "scope": "SERVICE",
    }

    def __init__(self, tag="v1"):
        super().__init__()
        self.tag = tag

    def ttse__on_finishing(self):
        self.log(f"Finishing {self.tag}", markers=[f"SVC_FINISHING_{self.tag}"])

    def ttse__on_finished(self):
        self.log(f"Finished {self.tag}", markers=[f"SVC_FINISHED_{self.tag}"])


class ReplacementCoord(ttTonic):
    def __init__(self):
        super().__init__(name="RepCoord")
        self.svc_1 = None
        self.svc_2 = None

    def ttse__on_start(self):
        self.svc_1 = ReplaceableService(tag="v1")
        self.svc_1.ttsc__finish()

    def ttsc__spawn_replacement(self):
        # Called while svc_1 is in FINISHING -> must create a fresh svc_2!
        self.svc_2 = ReplaceableService(tag="v2")
        self.log("Replacement spawned", markers=["SVC2_SPAWNED"])


class ReplacementFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.coord = ReplacementCoord()


def test_finishing_service_creates_fresh_replacement_and_never_clobbers_ledger():
    app = ReplacementFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Service Replacement During FINISHING")
            .add_step("Old Service Enters FINISHING -> Request Replacement")
                .expect(tonic="ReplaceableSvc", on_log_marker="SVC_FINISHING_v1")
                .on_match(trigger_sparkle=("RepCoord", "ttsc__spawn_replacement", ()))
                .end_step()
            .add_step("Old Service Finished & Replacement Spawned")
                .expect(tonic="ReplaceableSvc", on_log_marker="SVC_FINISHED_v1")
                .and_expect(tonic="RepCoord", on_log_marker="SVC2_SPAWNED")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert app.coord.svc_1 is not app.coord.svc_2
        assert app.coord.svc_2.tag == "v2"
        # Old svc_1 unregister must NOT have removed svc_2 from Ledger registries!
        assert app.ledger.get_service("ReplaceableSvc") is app.coord.svc_2
        assert app.ledger.get_tonic_by_name("ReplaceableSvc") is app.coord.svc_2
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 3: Atomic crucial=True, mark_crucial() Safety Net & ttse__on_infusion_finished
# ==============================================================================
class InstantBgChild(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "FastChildCat",
            "shutdown_mode": ttShutdownMode.SUSTAINED,
        },
    }

    def ttse__on_start(self):
        self.finish()


class CrucialKwargParent(ttTonic):
    def __init__(self):
        super().__init__(name="CrucialKwargParent")

    def ttse__on_start(self):
        # Atomic crucial=True at registration time (zero race window!)
        InstantBgChild(name="AtomicCrucialChild", crucial=True)

    def ttse__on_finished(self):
        self.log("Parent cascaded via crucial=True", markers=["CRUCIAL_KWARG_OK"])


class LateMarkCrucialParent(ttTonic):
    def __init__(self):
        super().__init__(name="LateMarkParent")

    def ttse__on_start(self):
        self.child = InstantBgChild(name="AlreadyDeadChild")
        self.log("Child launched", markers=["LATE_CHILD_LAUNCHED"])

    def ttsc__mark_after_death(self):
        # Child is already FINISHED and unregistered; mark_crucial safety net must finish self
        self.mark_crucial(self.child)

    def ttse__on_finished(self):
        self.log("Parent caught dead crucial child", markers=["LATE_MARK_OK"])


class NonCrucialSupervisor(ttTonic):
    def __init__(self):
        super().__init__(name="Supervisor")
        self.finished_children = []

    def ttse__on_start(self):
        InstantBgChild(name="TempWorker")

    def ttse__on_infusion_finished(self, parcel: ttInfusionParcel):
        self.finished_children.append((parcel.name, parcel.id, parcel.infusion.life_cycle.name))
        self.log(f"Observed child finish: {parcel.name}", markers=["INFUSION_NOTIFIED"])


class LifecycleHooksFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": True,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.p1 = CrucialKwargParent()
        self.p2 = LateMarkCrucialParent()
        self.sup = NonCrucialSupervisor()


def test_atomic_crucial_kwarg_safety_net_and_infusion_finished_parcel():
    app = LifecycleHooksFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Crucial & Non-Crucial Infusion Hooks")
            .add_step("Verify crucial=True, Infusion Parcel & Dead Child")
                .expect(tonic="CrucialKwargParent", on_log_marker="CRUCIAL_KWARG_OK")
                .and_expect(tonic="Supervisor", on_log_marker="INFUSION_NOTIFIED")
                .and_expect(tonic="AlreadyDeadChild", on_sparkle="ttse__on_finished")
                .on_match(trigger_sparkle=("LateMarkParent", "ttsc__mark_after_death", ()))
                .end_step()
            .add_step("Verify Late mark_crucial Safety Net Finished Parent")
                .expect(tonic="LateMarkParent", on_log_marker="LATE_MARK_OK")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=3.0)
        assert trace.result() is True
        assert app.sup.life_cycle.is_in_use() is True
        assert len(app.sup.finished_children) == 1
        assert app.sup.finished_children[0][0] == "TempWorker"
    finally:
        cat = app.ledger.get_catalyst("FastChildCat")
        if cat:
            cat.stop()
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 4: Tightened Zombie Shield Blocks Late ttse__ After FINISHING / FINISHED
# ==============================================================================
class ZombieTargetTonic(ttTonic):
    def __init__(self):
        super().__init__(name="ZombieTarget")
        self.events = []

    def ttse__on_start(self):
        self.to_state("ACTIVE")

    def ttse_ACTIVE__on_enter(self):
        self.log("Active", markers=["ZOMBIE_ACTIVE"])

    def ttsc__begin_teardown_and_queue_late_event(self):
        self.ttsc__finish()
        # Queued right after ttsc__finish -> arrives while FINISHING; must be blocked!
        self.ttse__on_late_callback("during_finishing")

    def ttse_ACTIVE__on_exit(self):
        self.events.append("on_exit")

    def ttse__on_finishing(self):
        self.events.append("on_finishing")

    def ttse__on_finished(self):
        self.events.append("on_finished")
        self.log("Zombie finished", markers=["ZOMBIE_FINISHED"])

    def ttse__on_late_callback(self, phase):
        self.events.append(f"ILLEGAL:{phase}")


class ZombieFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.target = ZombieTargetTonic()


def test_zombie_shield_blocks_late_ttse_during_finishing_and_after_finished():
    app = ZombieFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Tightened Zombie Shield")
            .add_step("Active -> Trigger Finish + Late Event")
                .expect(tonic="ZombieTarget", on_log_marker="ZOMBIE_ACTIVE")
                .on_match(
                    trigger_sparkle=(
                        "ZombieTarget",
                        "ttsc__begin_teardown_and_queue_late_event",
                        (),
                    )
                )
                .end_step()
            .add_step("Verify Teardown Completed Without Late Callback")
                .expect(tonic="ZombieTarget", on_log_marker="ZOMBIE_FINISHED")
                .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Queue another late event after FINISHED -> must also be dropped cleanly
        app.target.ttse__on_late_callback("after_finished")
        assert app.target.events == ["on_exit", "on_finishing", "on_finished"]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 5: Atomic Ghost-Child Rejection in ttLedger.register_tonic
# ==============================================================================
def test_ledger_rejects_child_registration_for_finishing_parent():
    class DummyTonic(ttTonic):
        def ttse__on_start(self):
            self.to_state("RUNNING")

    class DummyFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": False,
                "tasktonic/distiller/output": "none",
            }

        def creating_starting_tonics(self):
            self.parent = DummyTonic(name="DyingParent")

    app = DummyFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Ghost Child Rejection")
            .add_step("Parent Running")
                .expect(tonic="DyingParent", on_state="RUNNING")
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True

        # Atomically mark parent as finishing in Ledger -> registering a child must raise
        app.ledger.mark_finishing(app.parent)
        ghost = object.__new__(DummyTonic)
        ghost.name = "GhostChild"
        ghost._resolved_flavor = {}
        with pytest.raises(RuntimeError, match="is tearing down"):
            app.ledger.register_tonic(ghost, base=app.parent)
    finally:
        app.finish_distilling(reset_framework=True)