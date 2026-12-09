# testing/tasktonic/test_12_concurrency_core.py
import threading
from TaskTonic import ttCatalyst, ttFormula, ttShutdownMode, ttTime, ttTonic
from TaskTonic.ttContext import ttContext


def test_tttime_freeze_unfreeze_monotonicity_under_concurrency():
    """
    Verifies that ttTime.now() never jumps forward and backward when another thread
    repeatedly freezes and unfreezes virtual time.
    """
    ttTime.initialize(real_time=False)
    stop_event = threading.Event()
    violations = []

    def reader():
        prev = ttTime.now()
        while not stop_event.is_set():
            curr = ttTime.now()
            if curr + 1e-6 < prev:
                violations.append((prev, curr))
                break
            prev = curr

    readers = [threading.Thread(target=reader) for _ in range(4)]
    for t in readers:
        t.start()

    try:
        for _ in range(300):
            ttTime.freeze()
            ttTime.unfreeze()
    finally:
        stop_event.set()
        for t in readers:
            t.join(timeout=2.0)
        ttTime.reset()

    assert violations == [], f"Non-monotonic virtual time detected: {violations}"


def test_ttcontext_caller_override_is_thread_isolated():
    """
    Verifies that overriding caller_override on one thread does not leak to other threads.
    """
    ctx = ttContext()
    barrier = threading.Barrier(2)
    observed = {}

    def thread_a():
        with ctx.override_caller("Tester"):
            barrier.wait()
            observed["a_inside"] = ctx.caller_override
            barrier.wait()
        observed["a_after"] = ctx.caller_override

    def thread_b():
        barrier.wait()
        observed["b_during_a"] = ctx.caller_override
        with ctx.override_caller("PlaceboB"):
            observed["b_inside"] = ctx.caller_override
        observed["b_after"] = ctx.caller_override
        barrier.wait()

    ta = threading.Thread(target=thread_a)
    tb = threading.Thread(target=thread_b)
    ta.start()
    tb.start()
    ta.join(timeout=2.0)
    tb.join(timeout=2.0)

    assert observed["a_inside"] == "Tester"
    assert observed["a_after"] is None
    assert observed["b_during_a"] is None
    assert observed["b_inside"] == "PlaceboB"
    assert observed["b_after"] is None


class ParallelBurstWorker(ttTonic):
    def __init__(self, name, catalyst, barrier, iterations=15):
        super().__init__(name=name, catalyst=catalyst)
        self.barrier = barrier
        self.iterations = iterations
        self.completed = 0

    def ttse__on_start(self):
        self.to_state("running")

    def ttse_running__on_enter(self):
        self.ttsc__run_burst()

    def ttsc_running__run_burst(self):
        # Synchronize all 4 background Catalysts to maximize contention on on_sparkle_end
        self.barrier.wait(timeout=2.0)
        for idx in range(self.iterations):
            self.completed = idx + 1
            self.log(
                f"{self.name} step {self.completed}",
                markers=[f"{self.name}_STEP_{self.completed}"],
                probes={"step": self.completed},
            )
        self.log(f"{self.name} done", markers=[f"{self.name}_DONE"])


class MultiCatalystDistillerFormula(ttFormula):
    def __init__(self, worker_count=4, iterations=15):
        self.worker_count = worker_count
        self.iterations = iterations
        super().__init__()

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        barrier = threading.Barrier(self.worker_count)
        self.bg_cats = []
        self.workers = []
        for idx in range(self.worker_count):
            cat = ttCatalyst(
                name=f"BurstCat_{idx}",
                shutdown_mode=ttShutdownMode.SUSTAINED,
            )
            worker = ParallelBurstWorker(
                name=f"Worker_{idx}",
                catalyst=cat,
                barrier=barrier,
                iterations=self.iterations,
            )
            self.bg_cats.append(cat)
            self.workers.append(worker)


def test_distiller_scenario_never_misses_concurrent_background_catalyst_traces():
    """
    Runs 4 background Catalysts hitting ttDistiller.on_sparkle_end simultaneously.
    With the old global _evaluating_scenario flag, traces could be skipped and hang
    until timeout; with threading.local(), all 4 workers must deterministically match.
    """
    for _ in range(5):
        app = MultiCatalystDistillerFormula(worker_count=4, iterations=15)
        try:
            step = app.distiller.create_scenario("4-Catalyst Concurrent Evaluation").add_step(
                "All 4 Workers Done"
            )
            step.expect(tonic="Worker_0", on_log_marker="Worker_0_DONE")
            step.and_expect(tonic="Worker_1", on_log_marker="Worker_1_DONE")
            step.and_expect(tonic="Worker_2", on_log_marker="Worker_2_DONE")
            step.and_expect(tonic="Worker_3", on_log_marker="Worker_3_DONE")
            scenario = step.end_step()

            trace = scenario.execute(timeout_sec=3.0)
            assert trace.result() is True

            # Verify app start trace sits stably at index 0 and was never inserted mid-run
            first_trace = app.distiller.get_test_trace(0)
            assert first_trace is not None
            assert first_trace.get("entity") == "app"
            assert first_trace.get("action") == "start"
        finally:
            for cat in getattr(app, "bg_cats", []):
                cat.stop()
            app.finish_distilling(reset_framework=True)

import time


class _ManualEventDrop:
    """Minimal ttDrop double for testing Catalyst Clear-Check-Wait wake-up timing."""

    def __init__(self, trigger_at, fired_event):
        self.trigger_at = trigger_at
        self.fired_event = fired_event

    def process(self, reference_time):
        self.trigger_at = -1
        self.fired_event.set()
        return 0.0

    def __lt__(self, other):
        return self.trigger_at < other.trigger_at


def test_catalyst_clear_check_wait_no_lost_wakeup():
    """
    Adds short-deadline Drops from another thread while a background Catalyst is
    entering its idle Clear-Check-Wait sleep. Without re-reading next_trigger after
    _wake_event.clear(), a missed wake-up would stall for 60 seconds.
    """
    ttTime.initialize(real_time=True)
    cat = ttCatalyst(name="WakeTestCat", shutdown_mode=ttShutdownMode.SUSTAINED)
    cat.start()
    try:
        for _ in range(25):
            fired = threading.Event()
            drop = _ManualEventDrop(trigger_at=ttTime.now() + 0.01, fired_event=fired)
            cat.add_drop(drop)
            assert fired.wait(timeout=0.5), "Lost wake-up detected on ttCatalyst!"
    finally:
        cat.stop()


def test_concurrent_catalyst_creation_and_start_is_single_instance():
    """
    8 threads concurrently request and start the same named Catalyst via a Barrier.
    Verifies only 1 Catalyst instance and 1 OS worker thread are created.
    """
    barrier = threading.Barrier(8)
    instances = []
    lock = threading.Lock()

    def worker():
        barrier.wait(timeout=2.0)
        cat = ttCatalyst(name="SlamCat", shutdown_mode=ttShutdownMode.SUSTAINED)
        cat.start()
        with lock:
            instances.append(cat)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=3.0)

    try:
        assert len(instances) == 8
        assert len({id(c) for c in instances}) == 1
        cat = instances[0]
        assert cat.thread is not None and cat.thread.is_alive()
        matching_threads = [t for t in threading.enumerate() if t.name == "SlamCat" and t.is_alive()]
        assert len(matching_threads) == 1
    finally:
        if instances:
            instances[0].stop()


class EphemeralBgTonic(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "EphemeralBgCat",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def ttse__on_start(self):
        assert self.catalyst.is_current_thread() is True
        if self._tt_parent is not None:
            self._tt_parent.ttse__on_ephemeral_done(self.name)
        self.finish()


class ResurrectionCoordinator(ttTonic):
    def __init__(self, target_runs=30):
        super().__init__(name="ResurrectionCoord")
        self.target_runs = target_runs
        self.completed = 0

    def ttse__on_start(self):
        self._spawn_next()

    def _spawn_next(self):
        EphemeralBgTonic(name=f"Eph_{self.completed}")

    def ttse__on_ephemeral_done(self, worker_name):
        self.completed += 1
        if self.completed < self.target_runs:
            # Spawn immediately while EphemeralBgCat is actively depleting its last Tonic
            self._spawn_next()
        else:
            self.log("All resurrection rounds passed", markers=["RESURRECTION_OK"])


class ResurrectionFormula(ttFormula):
    def __init__(self, target_runs=30):
        self.target_runs = target_runs
        super().__init__()

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.coord = ResurrectionCoordinator(target_runs=self.target_runs)


def test_depleting_catalyst_resurrection_never_strands_tonic():
    """
    Repeatedly finishes the last Tonic on a DEPLETING background Catalyst while
    immediately creating a new Tonic on that same Catalyst name.
    Verifies no Tonic is ever stranded on a dead Catalyst thread.
    """
    app = ResurrectionFormula(target_runs=30)
    try:
        scenario = (
            app.distiller.create_scenario("DEPLETING Catalyst Resurrection")
            .add_step("All 30 Ephemeral Tonics Completed")
                .expect(tonic="ResurrectionCoord", on_log_marker="RESURRECTION_OK")
                .on_match(dassert=("completed", 30))
                .end_step()
        )
        trace = scenario.execute(timeout_sec=4.0)
        assert trace.result() is True

        # Allow the final EphemeralBgCat thread a brief moment to complete depletion
        deadline = time.time() + 1.0
        while app.ledger.get_catalyst("EphemeralBgCat") is not None and time.time() < deadline:
            time.sleep(0.01)

        assert app.ledger.get_catalyst("EphemeralBgCat") is None
    finally:
        app.finish_distilling(reset_framework=True)