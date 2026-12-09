# testing/tasktonic/test_13_concurrency_store.py
import threading
import time

from TaskTonic import (
    ttCatalyst,
    ttFormula,
    ttParcel,
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerParcel,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttTonicSparkleMixin import _safe_copy


def test_named_store_singleton_and_reset():
    s1 = ttStore("shared_cfg")
    s2 = ttStore("shared_cfg")
    s_anon_1 = ttStore()
    s_anon_2 = ttStore()

    assert s1 is s2
    assert s_anon_1 is not s_anon_2
    assert s_anon_1 is not s1

    s1["a/b"] = 123
    assert s2["a/b"] == 123

    ttStore.reset_all()
    assert ttStore.get_instance("shared_cfg") is None
    assert ttStore("shared_cfg")["a/b"] is None


def test_atomic_store_pop_single_winner_under_contention():
    """
    8 threads concurrently call node.pop('ticket') on the same key.
    Exactly one thread must receive the value; all others must receive None.
    """
    store = ttStore()
    for round_idx in range(30):
        store["pool/ticket"] = f"TOKEN_{round_idx}"
        barrier = threading.Barrier(8)
        winners = []
        lock = threading.Lock()

        def worker():
            barrier.wait(timeout=2.0)
            val = store.at("pool").pop("ticket", default=None)
            if val is not None:
                with lock:
                    winners.append(val)

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=2.0)

        assert winners == [f"TOKEN_{round_idx}"]


def test_exact_watcher_receives_delete_notification():
    """Verifies that removing a node notifies an exact ttStoreWatch with val=None."""
    class DeleteWatchTonic(ttTonic):
        def __init__(self):
            super().__init__(name="DelWatcher")
            self.store = ttStore("del_test")
            self.seen = []

        def ttse__on_start(self):
            self.store["item/flag"] = "ACTIVE"
            ttStoreWatch(self.store.at("item/flag"), name="flag")
            self.store.at("item/flag").remove()

        def ttse__on_store_flag(self, parcel: ttStoreParcel):
            self.seen.append((parcel.val, parcel.prev))
            if parcel.val is None:
                self.log("Delete notified", markers=["DEL_SEEN"])

    class DeleteFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": False,
                "tasktonic/distiller/output": "none",
            }

        def creating_starting_tonics(self):
            self.w = DeleteWatchTonic()

    app = DeleteFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Exact Delete Notify")
            .add_step("Wait Delete Notification")
                .expect(tonic="DelWatcher", on_log_marker="DEL_SEEN")
                .on_match(dassert=("seen", [(None, "ACTIVE")]))
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True
    finally:
        app.finish_distilling(reset_framework=True)


def test_parcel_safe_copy_isolates_mutable_payloads_and_falsy_timer():
    """
    Verifies:
    1. Custom ttParcel subclasses are safe-by-default across Catalyst boundaries.
    2. ttStoreParcel and ttTimerParcel isolate mutable dicts/lists while keeping
       primitives and read-only memoryviews zero-copy.
    3. ttTimerSingleShot delivers falsy payload (0 / False / '') via ttTimerParcel.
    """
    class CustomParcel(ttParcel):
        __slots__ = ("data", "label")

        def __init__(self, data, label):
            self.data = data
            self.label = label

    p_custom = CustomParcel(data={"nums": [1, 2]}, label="x")
    p_copy = _safe_copy(p_custom)
    assert p_copy is not p_custom
    p_copy.data["nums"].append(99)
    assert p_custom.data["nums"] == [1, 2]

    # Primitive ttStoreParcel is zero-copy; dict ttStoreParcel is isolated
    s = ttStore()
    sp_prim = ttStoreParcel(s, "a", 42, prev=10)
    assert _safe_copy(sp_prim) is sp_prim

    sp_dict = ttStoreParcel(s, "m", {"rpm": 100}, samples=({"rpm": 100},))
    sp_dict_copy = _safe_copy(sp_dict)
    assert sp_dict_copy is not sp_dict
    sp_dict_copy.val["rpm"] = 999
    assert sp_dict.val["rpm"] == 100

    # Read-only memoryview stays zero-copy
    ro_view = memoryview(b"abcdef")
    assert _safe_copy(ro_view) is ro_view

    # Falsy timer payload (0) is delivered intact in ttTimerParcel
    class FalsyTimerTonic(ttTonic):
        def __init__(self):
            super().__init__(name="FalsyTmr")
            self.received_parcel = None

        def ttse__on_start(self):
            ttTimerSingleShot(seconds=0.5, name="zero_payload", payload=0)
            self.log("Armed", markers=["ARMED"])

        def ttse__on_tmr_zero_payload(self, parcel: ttTimerParcel):
            self.received_parcel = parcel
            self.log("Fired", markers=["FIRED"])

    class FalsyTimerFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": False,
                "tasktonic/distiller/output": "none",
            }

        def creating_starting_tonics(self):
            self.t = FalsyTimerTonic()

    app = FalsyTimerFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Falsy Timer Parcel")
            .add_step("Armed")
                .expect(tonic="FalsyTmr", on_log_marker="ARMED")
                .on_match(fast_forward_sec=0.6)
                .end_step()
            .add_step("Fired")
                .expect(tonic="FalsyTmr", on_log_marker="FIRED")
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True
        assert isinstance(app.t.received_parcel, ttTimerParcel)
        assert app.t.received_parcel.payload == 0
        assert app.t.received_parcel.val == 0
        assert app.t.received_parcel.name == "zero_payload"
    finally:
        app.finish_distilling(reset_framework=True)


def test_store_pick_and_collector_deadlock_fuzzer():
    """
    8-thread AB-BA deadlock fuzzer:
    - 4 writer threads continuously mutate picked paths in ttStore("fuzz").
    - 4 background Catalysts continuously attach/detach PickSelection watches
      and throttled collectors and finish Tonics.
    Must complete cleanly well within the timeout with zero deadlocks or errors.
    """
    errors = []
    stop_writers = threading.Event()

    class FuzzSubscriber(ttTonic):
        def __init__(self, name, catalyst, rounds=15):
            super().__init__(name=name, catalyst=catalyst)
            self.store = ttStore("fuzz")
            self.rounds = rounds
            self.current_round = 0
            self.watch = None
            self.col = None

        def ttse__on_start(self):
            self._cycle()

        def _cycle(self):
            if self.watch is not None:
                self.watch.remove()
            if self.col is not None:
                self.col.remove()

            if self.current_round >= self.rounds:
                self.log(f"{self.name} done", markers=[f"{self.name}_DONE"])
                self.finish()
                return

            self.current_round += 1
            lights = self.store.at("lights")
            self.watch = ttStoreWatch(
                lights.pick("api/on", "api/bri", prefix="lamp"),
                name="pick_ev",
                pulse=True,
            )
            self.col = ttStoreCollector(
                lights.pick("api/bri", prefix="lamp"),
                name="col_ev",
                pulse=True,
                mode="throttle",
                interval=0.005,
                maxlen=16,
            )
            self.tts__next_cycle()

        def tts__next_cycle(self):
            self._cycle()

        def ttse__on_store_pick_ev(self, parcel: ttStoreParcel):
            _ = parcel.val

        def ttse__on_store_col_ev(self, parcel: ttStoreParcel):
            _ = parcel.avg()

    class FuzzerFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": True,
                "tasktonic/distiller/output": "none",
            }

        def creating_starting_tonics(self):
            s = ttStore("fuzz")
            lights = s.at("lights")
            for idx in range(3):
                lamp = lights.append("lamp")
                lamp.set({"api/on": True, "api/bri": idx * 10})

            self.bg_cats = []
            for idx in range(4):
                cat = ttCatalyst(
                    name=f"FuzzCat_{idx}", shutdown_mode=ttShutdownMode.SUSTAINED
                )
                self.bg_cats.append(cat)
                FuzzSubscriber(name=f"FuzzSub_{idx}", catalyst=cat, rounds=15)

    app = FuzzerFormula()

    def writer_loop(writer_id: int):
        store = ttStore("fuzz")
        i = 0
        try:
            while not stop_writers.is_set():
                i += 1
                store[f"lights/lamp#{i % 3}/api/bri"] = (writer_id * 1000) + i
                store[f"lights/lamp#{i % 3}/api/on"] = (i % 2 == 0)
        except Exception as exc:
            errors.append(exc)

    writers = [threading.Thread(target=writer_loop, args=(w,)) for w in range(4)]
    for t in writers:
        t.start()

    try:
        step = app.distiller.create_scenario("8-Thread Store Deadlock Fuzzer").add_step(
            "All 4 Fuzz Subscribers Completed"
        )
        step.expect(tonic="FuzzSub_0", on_log_marker="FuzzSub_0_DONE")
        step.and_expect(tonic="FuzzSub_1", on_log_marker="FuzzSub_1_DONE")
        step.and_expect(tonic="FuzzSub_2", on_log_marker="FuzzSub_2_DONE")
        step.and_expect(tonic="FuzzSub_3", on_log_marker="FuzzSub_3_DONE")

        trace = step.end_step().execute(timeout_sec=5.0)
        assert trace.result() is True, "Deadlock or stall detected in Store Fuzzer!"
        assert errors == []
    finally:
        stop_writers.set()
        for t in writers:
            t.join(timeout=2.0)
        for cat in getattr(app, "bg_cats", []):
            cat.stop()
        app.finish_distilling(reset_framework=True)
