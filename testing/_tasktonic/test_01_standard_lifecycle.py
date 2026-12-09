# test_01_standard_lifecycle.py
import pytest
from TaskTonic import ttFormula, ttLC, ttTonic


class LifecycleTargetTonic(ttTonic):
    def __init__(self, name="TargetTonic"):
        super().__init__(name=name)
        self.init_lc_state = self.life_cycle
        self.events_order = ["__init__"]
        self.threshold = 10

    def ttse__on_start(self):
        self.start_lc_state = self.life_cycle
        self.events_order.append("on_start")
        self.to_state("operational")

    def ttse_operational__on_enter(self):
        self.events_order.append("enter_operational")
        self.log("Target is now operational", markers=["READY"])

    def ttsc_operational__do_work(self, value):
        self.events_order.append(f"work:{value}")
        self.log(
            f"Processed {value}",
            markers=["WORK_DONE"],
            probes={"val": value, "threshold": self.threshold},
        )

    def ttsc__initiate_shutdown(self):
        self.events_order.append("initiate_shutdown")
        self.finish()
        self.ttsc__should_be_ignored_during_finishing()

    def ttsc__should_be_ignored_during_finishing(self):
        self.events_order.append("ERROR_ZOMBIE_COMMAND_EXECUTED")

    def ttse_operational__on_exit(self):
        self.events_order.append("exit_operational")

    def ttse__on_finishing(self):
        self.finishing_lc_state = self.life_cycle
        self.events_order.append("on_finishing")

    def ttse__on_finished(self):
        self.finished_lc_state = self.life_cycle
        self.events_order.append("on_finished")
        self.log("Target has completely finished", markers=["TERMINATED"])


class StandardLifecycleFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.target = LifecycleTargetTonic(name="TargetTonic")


def test_standard_tonic_lifecycle_and_encapsulation():
    app = StandardLifecycleFormula()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Lifecycle & Encapsulation Scenario")
        .add_step("Startup & Ready")
            .expect(tonic="TargetTonic", on_log_marker="READY")
            .on_match(
                dassert=[
                    ("init_lc_state", ttLC.LIQUID),
                    ("start_lc_state", ttLC.SPARKLING),
                ],
                yield_to_test=True,
            )
            .end_step()
        .add_step("Work Completed")
            .expect(tonic="TargetTonic", on_log_marker="WORK_DONE")
            .on_match(
                trigger_sparkle=("TargetTonic", "ttsc__initiate_shutdown", ()),
            )
            .end_step()
        .add_step("Clean Termination")
            .expect(tonic="TargetTonic", on_log_marker="TERMINATED")
            .end_step()
    )

    # Phase 1: Run until yield_to_test after READY
    scenario.execute(timeout_sec=2.0)

    target = app.target
    assert app.ledger.get_tonic_by_name("TargetTonic") is target

    # Verify Strict Encapsulation: external code cannot mutate Tonic state directly
    with pytest.raises(RuntimeError, match="Strict Encapsulation Error"):
        target.to_state("hacked_state")

    # Alter parameter and queue work, then resume scenario to completion
    target.tt_test_alter("threshold", 99)
    target.ttsc__do_work(42)

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    assert trace.get_probes("val", tonic_name="TargetTonic")[0][1] == 42
    assert trace.get_probes("threshold", tonic_name="TargetTonic")[0][1] == 99

    assert target.finishing_lc_state == ttLC.FINISHING
    assert target.finished_lc_state == ttLC.FINISHED
    assert target.life_cycle.is_finished() is True

    expected_sequence = [
        "__init__",
        "on_start",
        "enter_operational",
        "work:42",
        "initiate_shutdown",
        "exit_operational",
        "on_finishing",
        "on_finished",
    ]
    assert target.events_order == expected_sequence
    assert "ERROR_ZOMBIE_COMMAND_EXECUTED" not in target.events_order

    assert app.ledger.get_tonic_by_name("TargetTonic") is None
    assert app.ledger.get_tonic_by_id(target.id) is None

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_standard_tonic_lifecycle_and_encapsulation()
    print("Test 01 passed successfully!")