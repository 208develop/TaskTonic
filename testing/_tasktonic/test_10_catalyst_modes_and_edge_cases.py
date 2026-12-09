# test_10_catalyst_modes_and_edge_cases.py
from TaskTonic import ttCatalyst, ttFormula, ttShutdownMode, ttTonic


class EphemeralWorkerTonic(ttTonic):
    def ttse__on_start(self):
        self.log(f"{self.name} started on {self.catalyst.name}", markers=[f"{self.name}_STARTED"])

    def ttsc__complete_and_finish(self):
        self.finish()

    def ttse__on_finished(self):
        self.log(f"{self.name} finished", markers=[f"{self.name}_FINISHED"])


class IllegalChildCreatorTonic(ttTonic):
    def __init__(self):
        super().__init__(name="IllegalParent")
        self.teardown_creation_error = None

    def ttse__on_start(self):
        self.log("Parent started", markers=["PARENT_STARTED"])

    def ttse__on_finishing(self):
        try:
            EphemeralWorkerTonic(name="IllegalChild")
        except RuntimeError as err:
            self.teardown_creation_error = str(err)
        self.log("Finishing hook ran", markers=["FINISHING_HOOK_DONE"])


class EdgeCasesFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.sustained_cat = ttCatalyst(
            name="SustainedCat",
            shutdown_mode=ttShutdownMode.SUSTAINED,
        )
        self.depleting_cat = ttCatalyst(
            name="DepletingCat",
            shutdown_mode=ttShutdownMode.DEPLETING,
        )

        self.illegal_parent = IllegalChildCreatorTonic()
        self.w_sustained = EphemeralWorkerTonic(name="SustainedWorker", catalyst=self.sustained_cat)
        self.w_depleting = EphemeralWorkerTonic(name="DepletingWorker", catalyst=self.depleting_cat)


def test_catalyst_shutdown_modes_teardown_guard_and_scenario_timeout():
    app = EdgeCasesFormula()
    distiller = app.distiller

    sc_main = distiller.create_scenario("Test Teardown Guard & Worker Catalysts")
    sc_main.add_step("Wait IllegalParent Started").expect(
        tonic="IllegalParent",
        on_log_marker="PARENT_STARTED",
    ).on_match(
        trigger_sparkle=("IllegalParent", "ttsc__finish", ()),
    )
    sc_main.add_step("Wait IllegalParent Finishing Hook").expect(
        tonic="IllegalParent",
        on_log_marker="FINISHING_HOOK_DONE",
    ).on_match(
        dassert=("teardown_creation_error", ("contains", "is tearing down")),
        trigger_sparkle=[
            ("SustainedWorker", "ttsc__complete_and_finish", ()),
            ("DepletingWorker", "ttsc__complete_and_finish", ()),
        ],
    )
    sc_main.add_step("Wait DepletingWorker Finished").expect(
        tonic="DepletingWorker",
        on_log_marker="DepletingWorker_FINISHED",
    )

    assert sc_main.execute(timeout_sec=2.0).result() is True

    assert app.depleting_cat._draining is True
    assert app.sustained_cat._draining is False
    assert app.sustained_cat._sparkling is True

    sc_timeout = distiller.create_scenario("Intentional Timeout Scenario")
    sc_timeout.add_step("Step That Never Matches").expect(
        tonic="NonExistentTonic",
        on_log_marker="NEVER_HAPPENS",
    )
    trace_timeout = sc_timeout.execute(timeout_sec=0.1)
    assert trace_timeout.result() is False
    assert trace_timeout.result("Step That Never Matches") is False

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_catalyst_shutdown_modes_teardown_guard_and_scenario_timeout()
    print("Test 10 passed successfully!")