# test_08b_store_service.py
from typing import Any, List
import pytest

from TaskTonic import (
    RangeTrigger,
    ttCatalyst,
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreProcessor,
    ttStoreWatch,
    ttTonic,
)


# ==============================================================================
# TEST 1: Named Store Singleton, Arity, State Routing, Group Batching & Pick '.'
# ==============================================================================
class StoreSubscriberTonic(ttTonic):
    def __init__(self, name="SubClient"):
        super().__init__(name=name)
        self.store = ttStore("Store")
        self.events: List[ttStoreParcel] = []
        self.state_events: List[str] = []
        self.plain_hits: int = 0
        self.opt_values: List[Any] = []
        self.last_val: Any = None
        self.last_count: int = 0

    def ttse__on_start(self):
        self.to_state("IDLE")
        self.log("Subscriber ready", markers=["CLIENT_READY"])

    def ttsc__setup_arity_and_state_subs(self):
        self.store["sensors/room#0/temp"] = 20.0
        ttStoreWatch(self.store.at("sensors/room#0/temp"), name="temp", trigger_now=True)
        ttStoreWatch(self.store.at("triggers/bell"), name="plain_bell")
        ttStoreWatch(self.store.at("triggers/opt"), name="opt_bell")
        ttStoreWatch(self.store.at("data/stream"), name="stream")

    def ttsc__switch_state(self, target_state: str):
        self.to_state(target_state)

    def ttsc__fire_arity_and_state_writes(self):
        self.store["triggers/bell"] = "DING"
        self.store["triggers/opt"] = "OPT_PAYLOAD"
        self.store["data/stream"] = 100

    def ttsc__fire_paused_stream_write(self):
        self.store["data/stream"] = 200

    def ttsc__setup_group_and_pick_subs(self):
        ttStoreWatch(
            self.store.at("motors"),
            name="custom",
            recursive=True,
            ignore_source="ui_slider",
        )
        motor = self.store.at("machine/motor")
        motor.set((
            (".", "Motor_V3"),
            ("rpm", 2800),
            ("temp", 42.0),
        ))
        ttStoreWatch(motor.pick(".", "rpm", "temp"), name="motor_snap", trigger_now=True)

    def ttsc__fire_grouped_writes(self):
        with self.store.source("ui_slider"):
            self.store["motors/m1"] = 100

        with self.store.group(notify=False):
            self.store["motors/m1"] = 200
            self.store["motors/m2"] = 300

        with self.store.group(source_id="plc"):
            self.store["motors/m1"] = 250
            self.store["motors/m2"] = 350
            self.store["motors/m3"] = 450

    def ttse__on_plain_bell(self):
        self.plain_hits += 1
        self.log("Plain bell rang", markers=["BELL_PLAIN"])

    def ttse__on_store_temp(self, parcel: ttStoreParcel):
        self.events.append(parcel)
        self.last_val = parcel.parcel
        self.log(
            f"Temp event: {parcel.val}",
            markers=["TEMP_EV"],
            probes={"temp": parcel.val, "source": parcel.source},
        )

    def ttse__on_opt_bell(self, parcel=None):
        val = parcel.val if parcel is not None else None
        self.opt_values.append(val)
        self.log("Opt bell rang", markers=["BELL_OPT"])

    def ttse_ACTIVE__on_stream(self, parcel: ttStoreParcel):
        entry = f"ACTIVE:{parcel.val}"
        self.state_events.append(entry)
        self.log(entry, markers=["STREAM_ACTIVE"])

    def ttse_PAUSED__on_stream(self, parcel: ttStoreParcel):
        entry = f"PAUSED:{parcel.val}"
        self.state_events.append(entry)
        self.log(entry, markers=["STREAM_PAUSED"])

    def ttse__on_custom(self, parcel: ttStoreParcel):
        self.events.append(parcel)
        self.last_val = parcel.val
        self.last_count = parcel.count
        self.log(
            f"Custom event count={parcel.count}",
            markers=["CUSTOM_EV"],
            probes={"val": parcel.val, "count": parcel.count},
        )

    def ttse__on_motor_snap(self, parcel: ttStoreParcel):
        self.events.append(parcel)
        self.last_val = parcel.val
        self.log("Motor snapshot", markers=["MOTOR_SNAP"])


class StoreCoreReactiveFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.store = ttStore("Store")
        self.client = StoreSubscriberTonic(name="SubClient")


def test_store_arity_states_groups_and_picks():
    app = StoreCoreReactiveFormula()

    scenario = (
        app.distiller.create_scenario("Store Arity, State Routing & Group Batching")
        .add_step("Client Ready")
            .expect(tonic="SubClient", on_state="IDLE")
            .on_match(
                trigger_sparkle=[
                    ("SubClient", "ttsc__switch_state", ("ACTIVE",)),
                    ("SubClient", "ttsc__setup_arity_and_state_subs", ()),
                ],
            )
            .end_step()
        .add_step("Verify Init Temp & Fire Writes")
            .expect(tonic="SubClient", on_log_marker="TEMP_EV")
            .on_match(
                dassert=[
                    ("last_val", 20.0),
                    ("@Store[sensors/room#0/temp]", 20.0),
                ],
                trigger_sparkle=("SubClient", "ttsc__fire_arity_and_state_writes", ()),
            )
            .end_step()
        .add_step("Verify ACTIVE Stream & Arity")
            .expect(tonic="SubClient", on_log_marker="STREAM_ACTIVE")
            .on_match(
                dassert=[
                    ("plain_hits", 1),
                    ("opt_values", ["OPT_PAYLOAD"]),
                    ("state_events", ["ACTIVE:100"]),
                ],
                trigger_sparkle=[
                    ("SubClient", "ttsc__switch_state", ("PAUSED",)),
                    ("SubClient", "ttsc__fire_paused_stream_write", ()),
                ],
            )
            .end_step()
        .add_step("Verify PAUSED Stream")
            .expect(tonic="SubClient", on_log_marker="STREAM_PAUSED")
            .on_match(
                dassert=("state_events", ["ACTIVE:100", "PAUSED:200"]),
                trigger_sparkle=[
                    ("SubClient", "ttsc__setup_group_and_pick_subs", ()),
                    ("SubClient", "ttsc__fire_grouped_writes", ()),
                ],
            )
            .end_step()
        .add_step("Verify Motor Snapshot")
            .expect(tonic="SubClient", on_log_marker="MOTOR_SNAP")
            .on_match(
                dassert=[
                    ("events[-1][.]", "Motor_V3"),
                    ("events[-1][rpm]", 2800),
                    ("events[-1][temp]", 42.0),
                ],
            )
            .end_step()
        .add_step("Verify Consolidated Batch")
            .expect(
                tonic="SubClient",
                on_log_marker="CUSTOM_EV",
                check=("last_count", 3),
            )
            .on_match(
                dassert=[
                    ("last_count", 3),
                    ("last_val", 450),
                    ("@Store[motors/m3]", 450),
                ],
            )
            .end_step()
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True
    app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 2: Filters, Virtual-Time Collector Modes (Throttle, Periodic, Batch, Stale)
#         & ttStoreProcessor (also on a dedicated background Catalyst)
# ==============================================================================
class CollectorAndProcessorClient(ttTonic):
    def __init__(self, name="FilterClient", proc_catalyst=None):
        super().__init__(name=name)
        self.store = ttStore("Store")
        self.proc_catalyst = proc_catalyst
        self.pulse_count = 0
        self.adc_vals: List[float] = []
        self.alarm_vals: List[float] = []
        self.filter_vals: List[float] = []
        self.throttle_events: List[ttStoreParcel] = []
        self.periodic_events: List[ttStoreParcel] = []
        self.batch_events: List[ttStoreParcel] = []
        self.stale_count = 0
        self.power_val: float = 0.0

    def ttse__on_start(self):
        ttStoreWatch(self.store.at("io/button"), name="btn", pulse=True)
        ttStoreWatch(self.store.at("io/adc"), name="adc", delta=1.0)
        ttStoreWatch(
            self.store.at("boiler/pressure"),
            name="alarm",
            filter=RangeTrigger(max_val=5.0, hysteresis=0.5, edge_only=True),
        )
        ttStoreWatch(
            self.store.at("safety/temp"),
            name="high_temp",
            filter=(">=", 80.0),
            edge_only=True,
        )

        # Virtual-time Throttle Collector (1.0s cooldown)
        self.throttle_col = ttStoreCollector(
            self.store.at("fast/sensor"),
            name="throttled",
            mode="throttle",
            interval=1.0,
            maxlen=100,
        )

        # Periodic Collector (0.5s, ringbuffer=5, tracks dropped items)
        self.periodic_col = ttStoreCollector(
            self.store.at("fast/scope"),
            name="scope",
            pulse=True,
            mode="periodic",
            interval=0.5,
            maxlen=5,
            only_if_changed=True,
        )

        # Lossless Drain Batch Collector (batch_size=3)
        self.batch_col = ttStoreCollector(
            self.store.at("logs/stream"),
            name="log_batch",
            pulse=True,
            mode="batch",
            batch_size=3,
            maxlen=None,
            drain=True,
        )

        # Stale Watchdog (fires after 2.0s without updates)
        self.stale_watch = ttStoreWatch(
            self.store.at("io/heartbeat"),
            name="hb_stale",
            mode="stale",
            interval=2.0,
            edge_only=True,
        )

        # One-liner ttStoreProcessor (voltage * current -> power)
        self.motor = self.store.at("drive/motor#0")
        self.motor.set({"voltage": 24.0, "current": 0.0})
        self.power_proc = ttStoreProcessor(
            source=self.motor.pick("voltage", "current"),
            target=self.motor.at("power"),
            func=lambda p: round((p["voltage"] or 0.0) * (p["current"] or 0.0), 2),
            name="PowerProc",
            catalyst=self.proc_catalyst,
        )
        ttStoreWatch(self.motor.at("power"), name="power")
        self.to_state("READY")

    def ttsc__exercise_filters_and_processor(self):
        self.store["io/button"] = "PRESS"
        self.store["io/button"] = "PRESS"

        for v in (10.0, 10.4, 10.9, 11.2):
            self.store["io/adc"] = v

        for p in (4.5, 5.2, 5.5, 4.7, 4.4, 5.1):
            self.store["boiler/pressure"] = p

        for t in (70.0, 82.0, 85.0, 75.0, 90.0):
            self.store["safety/temp"] = t

        self.store["drive/motor#0/current"] = 2.5

    def ttsc__fire_collectors(self):
        # Throttle burst: 1 fires immediately; 2..5 buffered until t+1.0s
        for s in (1, 2, 3, 4, 5):
            self.store["fast/sensor"] = s

        # Scope burst: 8 writes into maxlen=5 -> 3 dropped, avg of last 5
        for x in (10, 20, 30, 40, 50, 60, 70, 80):
            self.store["fast/scope"] = x

        # Lossless batch of 3 identical strings + 1 leftover for read(drain=True)
        self.store["logs/stream"] = "LINE"
        self.store["logs/stream"] = "LINE"
        self.store["logs/stream"] = "LINE"
        self.store["logs/stream"] = "TAIL"

    def ttse__on_btn(self, parcel: ttStoreParcel):
        self.pulse_count += 1

    def ttse__on_adc(self, parcel: ttStoreParcel):
        self.adc_vals.append(parcel.val)

    def ttse__on_alarm(self, parcel: ttStoreParcel):
        self.alarm_vals.append(parcel.val)

    def ttse__on_high_temp(self, parcel: ttStoreParcel):
        self.filter_vals.append(parcel.val)

    def ttse__on_power(self, parcel: ttStoreParcel):
        self.power_val = parcel.val
        self.log(f"Power computed: {parcel.val}W", markers=["POWER_READY"])

    def ttse__on_throttled(self, parcel: ttStoreParcel):
        self.throttle_events.append(parcel)
        self.log(
            f"Throttle val={parcel.val} count={parcel.count}",
            markers=["THROTTLE_EV"],
            probes={"val": parcel.val, "count": parcel.count},
        )

    def ttse__on_scope(self, parcel: ttStoreParcel):
        self.periodic_events.append(parcel)
        self.log(
            f"Scope val={parcel.val} dropped={parcel.dropped}",
            markers=["SCOPE_EV"],
        )

    def ttse__on_log_batch(self, parcel: ttStoreParcel):
        self.batch_events.append(parcel)
        self.log(f"Batch count={parcel.count}", markers=["BATCH_EV"])

    def ttse__on_hb_stale(self, parcel: ttStoreParcel):
        self.stale_count += 1
        self.log("Heartbeat stale!", markers=["STALE_EV"])


class StoreCollectorFormula(ttFormula):
    def __init__(self, use_bg_processor=False):
        self.use_bg_processor = use_bg_processor
        super().__init__()

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.bg_cat = None
        if self.use_bg_processor:
            self.bg_cat = ttCatalyst(
                name="BgProcCatalyst", shutdown_mode=ttShutdownMode.SUSTAINED
            )
        self.client = CollectorAndProcessorClient(
            name="FilterClient", proc_catalyst=self.bg_cat
        )


def test_store_filters_collectors_and_virtual_time_modes():
    app = StoreCollectorFormula(use_bg_processor=False)

    scenario = (
        app.distiller.create_scenario("Filters, Collectors & Virtual Time")
        .add_step("Client Ready")
            .expect(tonic="FilterClient", on_state="READY")
            .on_match(
                trigger_sparkle=("FilterClient", "ttsc__exercise_filters_and_processor", ()),
            )
            .end_step()
        .add_step("Verify Filters & Processor")
            .expect(
                tonic="FilterClient",
                on_log_marker="POWER_READY",
                check=("motor[power]", ("==", 60.0)),
            )
            .on_match(
                dassert=[
                    ("pulse_count", 2),
                    ("adc_vals", [10.0, 11.2]),
                    ("alarm_vals", [5.2, 5.1]),
                    ("filter_vals", [82.0, 90.0]),
                    ("power_val", 60.0),
                    ("@Store[drive/motor#0/power]", 60.0),
                ],
                trigger_sparkle=("FilterClient", "ttsc__fire_collectors", ()),
            )
            .end_step()
        .add_step("Leading Throttle + Lossless Batch -> Jump 1.1s")
            .expect(tonic="FilterClient", on_log_marker="THROTTLE_EV", on_probe={"val": 1})
            .and_expect(tonic="FilterClient", on_log_marker="BATCH_EV")
            .on_match(
                dassert=[
                    ("throttle_events[-1].val", 1),
                    (lambda ctx: ctx.tonic.batch_events[0].samples == ("LINE", "LINE", "LINE"), "Batch mismatch"),
                ],
                fast_forward_sec=1.1,
            )
            .end_step()
        .add_step("Trailing Throttle + Periodic Scope -> Jump 1.0s for Stale")
            .expect(tonic="FilterClient", on_log_marker="THROTTLE_EV", on_probe={"val": 5, "count": 4})
            .and_expect(tonic="FilterClient", on_log_marker="SCOPE_EV")
            .on_match(
                dassert=[
                    ("throttle_events[-1].val", 5),
                    ("throttle_events[-1].count", 4),
                    (lambda ctx: ctx.tonic.throttle_events[-1].history(5) == [1, 2, 3, 4, 5], "History mismatch"),
                    (lambda ctx: ctx.tonic.periodic_events[-1].dropped == 3, "Expected 3 dropped scope samples"),
                    (lambda ctx: ctx.tonic.periodic_events[-1].avg() == 60.0, "Expected avg of [40,50,60,70,80] == 60"),
                ],
                fast_forward_sec=1.0,
            )
            .end_step()
        .add_step("Verify Stale Watchdog Fired")
            .expect(tonic="FilterClient", on_log_marker="STALE_EV")
            .on_match(dassert=("stale_count", 1))
            .end_step()
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    # Verify manual read(drain=True) flushes the leftover 'TAIL' item cleanly
    tail = app.client.batch_col.read(drain=True)
    assert tail.samples == ("TAIL",)
    assert app.client.batch_col.read(drain=True).count == 0

    app.finish_distilling(reset_framework=True)


def test_store_processor_on_separate_background_catalyst():
    app = StoreCollectorFormula(use_bg_processor=True)
    try:
        scenario = (
            app.distiller.create_scenario("Background Catalyst Processor")
            .add_step("Wait Ready & Trigger")
            .expect(tonic="FilterClient", on_state="READY")
            .and_expect(tonic="PowerProc", on_sparkle="ttse__on_start")
            .on_match(
                trigger_sparkle=("FilterClient", "ttsc__exercise_filters_and_processor", ()),
            )
            .end_step()
            .add_step("Verify Cross-Catalyst Processor Output")
            .expect(tonic="FilterClient", on_log_marker="POWER_READY")
            .on_match(
                dassert=[
                    ("power_val", 60.0),
                    ("@Store[drive/motor#0/power]", 60.0),
                ],
            )
            .end_step()
        )
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert "PowerProc.ttse__on_proc_input" in trace.get_sparkles(
            tonic_name="PowerProc", fmt="tonic"
        )
    finally:
        if app.bg_cat is not None:
            app.bg_cat.stop()
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 3: Drop Ownership Cleanup on Finish & Late-Bound @Store[...] Checks
# ==============================================================================
class LifecycleClientTonic(ttTonic):
    def __init__(self, name):
        super().__init__(name=name)
        self.store = ttStore("Store")
        self.temp_hits = 0
        self.hum_hits = 0

    def ttse__on_start(self):
        self.temp_watch = ttStoreWatch(self.store.at("env/temp"), name="temp")
        self.hum_watch = ttStoreWatch(self.store.at("env/hum"), name="hum")
        self.to_state("SUBSCRIBED")

    def ttsc__unsub_temp_only(self):
        self.temp_watch.remove()
        self.log("Unsubscribed temp", markers=["UNSUB_TEMP"])

    def ttse__on_temp(self, parcel: ttStoreParcel):
        self.temp_hits += 1
        self.log(f"{self.name} temp={parcel.val}", markers=["GOT_TEMP"])

    def ttse__on_hum(self, parcel: ttStoreParcel):
        self.hum_hits += 1
        self.log(f"{self.name} hum={parcel.val}", markers=["GOT_HUM"])

    def ttse__on_finished(self):
        self.log(f"{self.name} offline", markers=[f"{self.name}_OFFLINE"])


class StoreLifecycleFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.store = ttStore("Store")
        self.client_a = LifecycleClientTonic(name="ClientA")
        self.client_b = LifecycleClientTonic(name="ClientB")


def test_store_drop_auto_cleanup_and_late_bound_alter_param():
    app = StoreLifecycleFormula()

    scenario = (
        app.distiller.create_scenario("Drop Cleanup & Late-Bound @Store")
        .add_step("Both Clients Subscribed")
            .expect(tonic="ClientA", on_state="SUBSCRIBED")
            .and_expect(tonic="ClientB", on_state="SUBSCRIBED")
            .on_match(trigger_sparkle=("ClientA", "ttsc__unsub_temp_only", ()))
            .end_step()
        .add_step("Write via @Store[...] After Remove")
            .expect(tonic="ClientA", on_log_marker="UNSUB_TEMP")
            .on_match(
                alter_param=[
                    ("@Store[env/temp]", 25.0),
                    ("@Store[env/hum]", 60.0),
                ],
            )
            .end_step()
        .add_step("Verify Isolation & Finish ClientB")
            .expect(tonic="ClientA", on_log_marker="GOT_HUM")
            .and_expect(tonic="ClientB", on_log_marker="GOT_TEMP")
            .and_expect(tonic="ClientB", on_log_marker="GOT_HUM")
            .on_match(
                dassert=[
                    ("@ClientA.temp_hits", 0),
                    ("@ClientA.hum_hits", 1),
                    ("@ClientB.temp_hits", 1),
                    ("@ClientB.hum_hits", 1),
                    ("@Store[env/temp]", 25.0),
                    ("@Store[env/hum]", 60.0),
                ],
                trigger_sparkle=("ClientB", "ttsc__finish", ()),
            )
            .end_step()
        .add_step("Verify ClientB Drops Automatically Detached")
            .expect(tonic="ClientB", on_log_marker="ClientB_OFFLINE")
            .on_match(
                dassert=[
                    (
                        lambda ctx: len(ttStore("Store")._exact_watchers.get("env/temp", [])) == 0,
                        "ClientB temp watch was not detached on finish",
                    ),
                    (
                        lambda ctx: len(ttStore("Store")._exact_watchers.get("env/hum", [])) == 1,
                        "Only ClientA hum watch should remain",
                    ),
                ],
            )
            .end_step()
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True
    app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 4: Cross-Catalyst Safety Guard Still Blocks Non-Thread-Safe Tonics
# ==============================================================================
class BgUnsafeWorker(ttTonic):
    def __init__(self, name="BgUnsafe", catalyst=None):
        super().__init__(name=name, catalyst=catalyst)
        self.secret_counter = 42

    def ttse__on_start(self):
        self.to_state("RUNNING")


class MainGuardObserver(ttTonic):
    def ttse__on_start(self):
        self.to_state("READY")


class CrossCatalystGuardFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.bg_cat = ttCatalyst(
            name="UnsafeWorkerCat", shutdown_mode=ttShutdownMode.SUSTAINED
        )
        self.worker = BgUnsafeWorker(name="BgUnsafe", catalyst=self.bg_cat)
        self.observer = MainGuardObserver(name="MainObserver")


def test_distiller_blocks_cross_catalyst_non_thread_safe_access():
    app = CrossCatalystGuardFormula()
    scenario = (
        app.distiller.create_scenario("Cross-Catalyst Safety Guard")
        .add_step("Attempt Illegal Cross-Catalyst Inspection")
            .expect(tonic="MainObserver", on_state="READY")
            .on_match(dassert=("@BgUnsafe.secret_counter", 42))
            .end_step()
    )
    try:
        with pytest.raises(RuntimeError, match="Cross-catalyst access"):
            scenario.execute(timeout_sec=2.0)
    finally:
        if hasattr(app, "bg_cat"):
            app.bg_cat.stop()
        app.finish_distilling(reset_framework=True)