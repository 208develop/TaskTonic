# test_02_infusions_and_placebos.py
from TaskTonic import ttFormula, ttLC, ttTonic


class CrucialDatabaseWorker(ttTonic):
    def __init__(self, db_uri, pool_size=5):
        super().__init__(name="DBWorker")
        self.db_uri = db_uri
        self.pool_size = pool_size

    def ttsc__query(self, sql):
        raise RuntimeError("Real DB should be substituted by ttPlacebo in unit tests!")


class NonCrucialTelemetryWorker(ttTonic):
    def __init__(self, endpoint):
        super().__init__(name="TelemetryWorker")
        self.endpoint = endpoint

    def ttsc__send_metric(self, metric_name, value):
        raise RuntimeError("Real Telemetry should be substituted by ttPlacebo in unit tests!")


class SystemOrchestratorTUT(ttTonic):
    def __init__(self, name="OrchestratorTUT"):
        super().__init__(name=name)
        self.last_db_rows = None
        self.telemetry_ack_received = False

    def ttse__on_start(self):
        self.db = self.mark_crucial(
            CrucialDatabaseWorker("postgres://localhost/prod", pool_size=10)
        )
        self.telemetry = NonCrucialTelemetryWorker("https://metrics.local")
        self.to_state("ready")

    def ttse_ready__on_enter(self):
        self.log("Orchestrator is ready", markers=["TUT_READY"])

    def ttsc_ready__execute_workflow(self):
        self.db.ttsc__query("SELECT * FROM sensors")
        self.telemetry.ttsc__send_metric("workflow_runs", 1)

    def ttse_ready__on_db_result(self, rows):
        self.last_db_rows = rows
        self.log(f"Received {len(rows)} rows from DB", markers=["DB_OK"])

    def ttse_ready__on_telemetry_ack(self, status):
        self.telemetry_ack_received = (status == "ACK")
        self.log("Telemetry ACK received", markers=["TELEMETRY_OK"])

    def ttse__on_finished(self):
        self.log("OrchestratorTUT finished", markers=["TUT_FINISHED"])


class PlaceboHierarchyFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.distiller.substitute(CrucialDatabaseWorker, name="PlaceboDB")
        self.distiller.substitute(NonCrucialTelemetryWorker, name="PlaceboTelemetry")
        self.tut = SystemOrchestratorTUT(name="OrchestratorTUT")


def test_placebo_interaction_and_crucial_vs_non_crucial_teardown():
    app = PlaceboHierarchyFormula()
    distiller = app.distiller

    sc_boot = distiller.create_scenario("Boot TUT and Placebos")
    sc_boot.add_step("Wait for TUT Ready").expect(
        tonic="OrchestratorTUT",
        on_log_marker="TUT_READY",
    )
    assert sc_boot.execute(timeout_sec=2.0).result() is True

    placebo_db = app.ledger.get_tonic_by_name("PlaceboDB")
    placebo_tel = app.ledger.get_tonic_by_name("PlaceboTelemetry")
    assert placebo_db is not None
    assert placebo_tel is not None

    assert placebo_db.init_args == ("postgres://localhost/prod",)
    assert placebo_db.init_kwargs == {"pool_size": 10}
    assert placebo_tel.init_args == ("https://metrics.local",)
    assert placebo_db.id in app.ledger.crucial_infusions
    assert placebo_tel.id not in app.ledger.crucial_infusions

    placebo_tel.auto_reply(
        on_sparkle="ttsc__send_metric",
        reply_sparkle="ttse__on_telemetry_ack",
        reply_args=("ACK",),
    )

    # --- PART 1: Bidirectional Placebo Communication ---
    sc1 = distiller.create_scenario("Placebo Communication")
    app.tut.ttsc__execute_workflow()

    sc1.add_step("DB Placebo Intercepts Query").expect(
        tonic="PlaceboDB",
        on_sparkle="ttsc__query",
    ).on_match(
        reply_from_placebo=(
            "PlaceboDB",
            "ttse__on_db_result",
            ([{"id": 1, "temp": 21.5}],),
        ),
    )

    sc1.add_step("TUT Receives DB & Telemetry Results").expect(
        tonic="OrchestratorTUT",
        on_log_marker="DB_OK",
    ).and_expect(
        tonic="OrchestratorTUT",
        on_log_marker="TELEMETRY_OK",
    ).on_match(
        dassert=[
            ("last_db_rows", [{"id": 1, "temp": 21.5}]),
            ("telemetry_ack_received", True),
        ]
    )

    trace1 = sc1.execute(timeout_sec=2.0)
    assert trace1.result() is True
    assert placebo_db.recorded_calls[0][0] == "ttsc__query"
    assert placebo_db.recorded_calls[0][1] == ("SELECT * FROM sensors",)

    # --- PART 2: Non-Crucial Child Finishes -> TUT Must Stay Alive! ---
    sc2 = distiller.create_scenario("Non-Crucial Teardown")
    placebo_tel.finish()
    app.tut.db.ttsc__query("SELECT 1")

    sc2.add_step("Wait Telemetry Finished").expect(
        tonic="PlaceboTelemetry",
        on_sparkle="ttse__on_finished",
    ).on_match(
        trigger_sparkle=("PlaceboDB", "ttsc__query", ("SELECT 1",)),
    )
    sc2.add_step("Verify TUT Still Alive").expect(
        tonic="PlaceboDB",
        on_sparkle="ttsc__query",
    )

    trace2 = sc2.execute(timeout_sec=2.0)
    assert trace2.result() is True
    assert placebo_tel.life_cycle == ttLC.FINISHED
    assert app.ledger.get_tonic_by_name("PlaceboTelemetry") is None
    assert app.tut.life_cycle == ttLC.SPARKLING

    # --- PART 3: Crucial Child Finishes -> TUT Must Automatically Finish! ---
    sc3 = distiller.create_scenario("Crucial Teardown Cascade")
    placebo_db.finish()

    sc3.add_step("TUT Cascades to Finished").expect(
        tonic="OrchestratorTUT",
        on_log_marker="TUT_FINISHED",
    )

    trace3 = sc3.execute(timeout_sec=2.0)
    assert trace3.result() is True
    assert placebo_db.life_cycle == ttLC.FINISHED
    assert app.tut.life_cycle == ttLC.FINISHED
    assert app.ledger.get_tonic_by_name("OrchestratorTUT") is None

    app.finish_distilling(reset_framework=True)


def test_parent_finish_cascades_down_to_all_children():
    app = PlaceboHierarchyFormula()
    distiller = app.distiller

    sc_boot = distiller.create_scenario("Boot TUT")
    sc_boot.add_step("Wait Ready").expect(
        tonic="OrchestratorTUT",
        on_log_marker="TUT_READY",
    )
    assert sc_boot.execute(timeout_sec=2.0).result() is True

    placebo_db = app.ledger.get_tonic_by_name("PlaceboDB")
    placebo_tel = app.ledger.get_tonic_by_name("PlaceboTelemetry")
    assert placebo_db is not None
    assert placebo_tel is not None

    sc_finish = distiller.create_scenario("Downward Teardown Cascade")
    app.tut.ttsc__finish()

    sc_finish.add_step("Wait TUT Finished").expect(
        tonic="OrchestratorTUT",
        on_log_marker="TUT_FINISHED",
    )
    assert sc_finish.execute(timeout_sec=2.0).result() is True

    app.finish_distilling()

    assert app.tut.life_cycle == ttLC.FINISHED
    assert placebo_db.life_cycle == ttLC.FINISHED
    assert placebo_tel.life_cycle == ttLC.FINISHED
    assert app.ledger.get_tonic_by_name("PlaceboDB") is None
    assert app.ledger.get_tonic_by_name("PlaceboTelemetry") is None

    app.reset_framework()


if __name__ == "__main__":
    test_placebo_interaction_and_crucial_vs_non_crucial_teardown()
    test_parent_finish_cascades_down_to_all_children()
    print("Test 02 passed successfully!")