# test_06_multi_catalyst_and_store.py
from TaskTonic import ttFormula, ttShutdownMode, ttStore, ttStoreWatch, ttTonic


class BackgroundWorkerTonic(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "BgWorkerCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def ttsc__process_payload(self, payload_dict, reply_target):
        payload_dict["numbers"].append(999)
        payload_dict["mutated_by_worker"] = True
        reply_target.ttse__on_worker_finished(payload_dict["numbers"])
        self.finish()


class MainCoordinatorTonic(ttTonic):
    def __init__(self):
        super().__init__(name="Coordinator")
        self.store = ttStore("app_store")
        self.original_payload = {"numbers": [1, 2, 3]}
        self.worker_result = None
        self.external_store_updates = []
        self.extracted_snapshots = []

    def ttse__on_start(self):
        ttStoreWatch(
            self.store.at("audio/volume"),
            on_trigger=self.ttse__on_volume_changed,
            ignore_source="ui_slider",
        )

        ttStoreWatch(
            self.store.at("sensors").pick("name", "unit", "value", prefix="temp"),
            on_trigger=self.ttse__on_sensor_snapshot,
        )

        self.worker = BackgroundWorkerTonic(name="BgWorker")
        self.worker.ttsc__process_payload(self.original_payload, self)

    def ttse__on_worker_finished(self, result_list):
        self.worker_result = result_list

        with self.store.source("ui_slider"):
            self.store.set("audio/volume", 50)

        with self.store.source("remote_api"):
            self.store.set("audio/volume", 85)

            sensors = self.store.at("sensors")
            with self.store.group():
                sensors.set("temp#/name", "Kitchen Sensor")
                sensors.set("temp./unit", "C")
                sensors.set("temp./value", 22.4)

    def ttse__on_volume_changed(self, parcel):
        self.external_store_updates.append((parcel.val, parcel.source))

    def ttse__on_sensor_snapshot(self, parcel):
        self.extracted_snapshots.append((parcel.path, parcel.val))
        self.log("Store & Worker checks complete", markers=["ALL_DONE"])


class MultiCatStoreFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.coord = MainCoordinatorTonic()


def test_cross_catalyst_safe_copy_and_reactive_store():
    app = MultiCatStoreFormula.brew()
    distiller = app.distiller

    scenario = distiller.create_scenario("Multi-Catalyst & Store Scenario")
    scenario.add_step("Wait for Worker and Store Snapshot").expect(
        tonic="Coordinator",
        on_log_marker="ALL_DONE",
    ).and_expect(
        tonic="Coordinator",
        on_sparkle="ttse__on_volume_changed",
    ).on_match(
        dassert=[
            ("original_payload", {"numbers": [1, 2, 3]}),
            ("worker_result", [1, 2, 3, 999]),
            ("external_store_updates", [(85, "remote_api")]),
        ]
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    assert len(app.coord.extracted_snapshots) == 1
    snap_path, snap_dict = app.coord.extracted_snapshots[0]
    assert snap_path == "sensors/temp#0"
    assert snap_dict == {"name": "Kitchen Sensor", "unit": "C", "value": 22.4}

    app.finish_distilling(reset_framework=True)


def test_production_null_distiller_zero_overhead_mode():
    class QuickProdTonic(ttTonic):
        def ttse__on_start(self):
            self.log("This log is a no-op in distiller='off' mode")
            self.finish()

    class ProdFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "off",
            }

        def creating_starting_tonics(self):
            self.worker = self.mark_crucial(QuickProdTonic(name="ProdWorker"))

    app = ProdFormula.brew()

    assert app.ledger.get_catalyst("DistillerCatalyst") is None

    app.sparkle()

    assert app.worker._resolved_log_mode == "STEALTH"
    assert app.worker.distiller is app.distiller
    assert app.worker.life_cycle.is_finished() is True
    assert app.life_cycle.is_finished() is True

    app.reset_framework()