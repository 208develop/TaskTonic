# TaskTonic testing

## `File: testing/conftest.py`
```python
# tasktonic/conftest.py
import pytest
from TaskTonic import ttLedger, ttTime

# Ignore specific subfolders relative to this conftest.py
collect_ignore = ["test_ttConnect", ]

@pytest.fixture(autouse=True)
def auto_reset_tasktonic_framework():
    """
    Guarantees a clean slate before and after every single test function,
    even if an assertion fails mid-test.
    """
    yield
    ledger = ttLedger()
    for cat in ledger.get_all_catalysts():
        if getattr(cat, "_sparkling", False):
            cat.stop()
    ttLedger._reset_framework()
    ttTime.reset()
```

## `File: testing/service_client_lifecycle_report.md`
# Service Multi-Client Lifecycle Verification

## Complete Lifecycle Sequence: Serv & SUser (1..3)

Verifies instantiation, incremental client registration, single unsubscriptions, and auto-teardown.

### Lifecycle Steps

| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |
| :--- | :--- | :---: | :---: | :--- |
| `Step` | **Service Instantiation** | `PASS` | 1 | `[tonic='Serv', on_log_marker='SERV_CREATED']` |
| `Step` | **User 1 Connect** | `PASS` | 1 | `[tonic='Serv', on_log_marker='CLIENT_ADDED_SUser_1']` |
| `Step` | **User 2 Connect** | `PASS` | 1 | `[tonic='Serv', on_log_marker='CLIENT_ADDED_SUser_2']` |
| `Step` | **User 3 Connect** | `PASS` | 1 | `[tonic='Serv', on_log_marker='CLIENT_ADDED_SUser_3']` |
| `Step` | **Service Receives User 1 Disconnect** | `PASS` | 1 | `[tonic='Serv', on_log_marker='CLIENT_REMOVED_SUser_1']` |
| `Step` | **User 1 Offline** | `PASS` | 1 | `[tonic='SUser_1', on_log_marker='SUser_1_OFFLINE']` |
| `Step` | **Service Receives User 2 Disconnect** | `PASS` | 1 | `[tonic='Serv', on_log_marker='CLIENT_REMOVED_SUser_2']` |
| `Step` | **User 2 Offline** | `PASS` | 1 | `[tonic='SUser_2', on_log_marker='SUser_2_OFFLINE']` |
| `Step` | **Service Receives User 3 Disconnect** | `PASS` | 1 | `[tonic='Serv', on_log_marker='CLIENT_REMOVED_SUser_3']` |
| `Step` | **User 3 Offline** | `PASS` | 1 | `[tonic='SUser_3', on_log_marker='SUser_3_OFFLINE']` |
| `Step` | **Service Auto-Closes on Zero Clients** | `PASS` | 1 | `[tonic='Serv', on_log_marker='SERV_FINISHED']` |

### Sparkle & State Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor Tester
    participant MultiUserFormula
    participant SUser_1
    participant SUser_2
    participant SUser_3
    participant Serv
    MultiUserFormula->>MultiUserFormula: ttse__on_start()
    MultiUserFormula->>SUser_1: ttse__on_start()
    Note right of SUser_1: SUser_1 connected to Serv ['SUser_1_ONLINE']
    MultiUserFormula->>SUser_2: ttse__on_start()
    Note right of SUser_2: SUser_2 connected to Serv ['SUser_2_ONLINE']
    MultiUserFormula->>SUser_3: ttse__on_start()
    Note right of SUser_3: SUser_3 connected to Serv ['SUser_3_ONLINE']
    SUser_1->>Serv: ttse__on_start()
    Note right of Serv: Service created and ready ['SERV_CREATED']
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Service Instantiation
    end
    Serv->>Serv: ttse__on_service_base_added()
    Note right of Serv: Client connected: SUser_1 ['CLIENT_ADDED_SUser_1', 'CLIENT_ADDED']
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: User 1 Connect
    end
    Serv->>Serv: ttse__on_service_base_added()
    Note right of Serv: Client connected: SUser_2 ['CLIENT_ADDED_SUser_2', 'CLIENT_ADDED']
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: User 2 Connect
    end
    Serv->>Serv: ttse__on_service_base_added()
    Note right of Serv: Client connected: SUser_3 ['CLIENT_ADDED_SUser_3', 'CLIENT_ADDED']
    Tester->>SUser_1: ttsc__finish()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: User 3 Connect
    end
    SUser_1->>SUser_1: ttse__on_finishing()
    Serv->>Serv: ttse__on_remove_service_base()
    Note right of Serv: Client disconnected: SUser_1 ['CLIENT_REMOVED_SUser_1', 'CLIENT_REMOVED']
    SUser_1->>SUser_1: ttse__on_finished()
    Note right of SUser_1: SUser_1 finished ['SUser_1_OFFLINE']
    Tester->>SUser_2: ttsc__finish()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Service Receives User 1 Disconnect
    end
    SUser_2->>SUser_2: ttse__on_finishing()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: User 1 Offline
    end
    Serv->>Serv: ttse__on_remove_service_base()
    Note right of Serv: Client disconnected: SUser_2 ['CLIENT_REMOVED_SUser_2', 'CLIENT_REMOVED']
    SUser_2->>SUser_2: ttse__on_finished()
    Note right of SUser_2: SUser_2 finished ['SUser_2_OFFLINE']
    Tester->>SUser_3: ttsc__finish()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Service Receives User 2 Disconnect
    end
    SUser_3->>SUser_3: ttse__on_finishing()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: User 2 Offline
    end
    Serv->>Serv: ttse__on_remove_service_base()
    Note right of Serv: Client disconnected: SUser_3 ['CLIENT_REMOVED_SUser_3', 'CLIENT_REMOVED']
    SUser_3->>SUser_3: ttse__on_finished()
    Note right of SUser_3: SUser_3 finished ['SUser_3_OFFLINE']
    Serv->>Serv: ttse__on_finishing()
    rect rgb(240, 244, 248)
    Note over Tester: Step Matched: Service Receives User 3 Disconnect
    end
    Serv->>Serv: ttse__on_finished()
    Note right of Serv: Service terminated ['SERV_FINISHED']
```


---

## `File: testing/_tasktonic/test_01_standard_lifecycle.py`
```python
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
```

## `File: testing/_tasktonic/test_02_infusions_and_placebos.py`
```python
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
```

## `File: testing/_tasktonic/test_03_state_machines.py`
```python
# test_03_state_machines.py
from TaskTonic import ttFormula, ttTonic


class MultiDimensionalStateTonic(ttTonic):
    def __init__(self, name="StateMaster"):
        super().__init__(name=name)
        self.hook_history = []
        self.layer1_history = []
        self.stale_command_ran = False

    def ttse__on_start(self):
        self.to_state("idle", layer=0)
        self.to_state(("led", "off"), layer=1)

    def ttse_idle__on_enter(self):
        self.hook_history.append("enter:idle")
        self.log("Entered idle", markers=["AT_IDLE"])

    def ttse_idle__on_exit(self):
        self.hook_history.append("exit:idle")

    def ttsc_idle__start_brewing(self):
        self.hook_history.append("cmd:start_brewing_begin")
        self.to_state(("active", "heating"), layer=0)
        assert self._state_layers.get(0) == ("idle", None)
        self.hook_history.append("cmd:start_brewing_end")

    def ttsc_idle__idle_only_action(self):
        self.stale_command_ran = True
        self.hook_history.append("ERROR:idle_only_action_ran")

    def ttse_active__on_enter(self):
        self.hook_history.append("enter:active")

    def ttse_active__on_exit(self):
        self.hook_history.append("exit:active")

    def ttsc_active__emergency_abort(self):
        self.hook_history.append("cmd:emergency_abort")
        self.to_state("idle", layer=0)

    def ttse_active_heating__on_enter(self):
        self.hook_history.append("enter:active.heating")
        self.log("Heating boiler", markers=["AT_HEATING"])

    def ttse_active_heating__on_exit(self):
        self.hook_history.append("exit:active.heating")

    def ttsc_active_heating__temp_ok(self):
        self.hook_history.append("cmd:temp_ok")
        self.to_sub_state("pumping", layer=0)

    def ttse_active_pumping__on_enter(self):
        self.hook_history.append("enter:active.pumping")
        self.log("Pumping water", markers=["AT_PUMPING"])

    def ttse_active_pumping__on_exit(self):
        self.hook_history.append("exit:active.pumping")

    def ttse_1_led__on_enter(self):
        self.layer1_history.append("L1:enter:led")

    def ttse_1_led_off__on_enter(self):
        self.layer1_history.append("L1:enter:led.off")

    def ttse_1_led_off__on_exit(self):
        self.layer1_history.append("L1:exit:led.off")

    def ttsc_1_led_off__toggle_led(self):
        self.to_sub_state("on", layer=1)

    def ttse_1_led_on__on_enter(self):
        self.layer1_history.append("L1:enter:led.on")
        self.log("LED is now ON", markers=["LED_ON"])

    def ttse_1_led_on__on_exit(self):
        self.layer1_history.append("L1:exit:led.on")

    def ttsc_1_led_on__toggle_led(self):
        self.to_sub_state("off", layer=1)


class StateMachineTestFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.sm = MultiDimensionalStateTonic(name="StateMaster")


def test_1d_2d_and_parallel_layer_state_machines():
    app = StateMachineTestFormula()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("2D & Layer 1 State Machine Flow")
        .add_step("Initial Idle")
            .expect(tonic="StateMaster", on_log_marker="AT_IDLE")
            .on_match(yield_to_test=True)
            .end_step()
        .add_step("Entered Heating & LED On")
            .expect(tonic="StateMaster", on_log_marker="AT_HEATING")
            .on_match(trigger_sparkle=("StateMaster", "ttsc__temp_ok", ()))
            .end_step()
        .add_step("Sub-state Switched to Pumping")
            .expect(tonic="StateMaster", on_log_marker="AT_PUMPING")
            .on_match(trigger_sparkle=("StateMaster", "ttsc__emergency_abort", ()))
            .end_step()
        .add_step("Returned to Idle")
            .expect(tonic="StateMaster", on_log_marker="AT_IDLE")
            .on_match(dassert=("stale_command_ran", False))
            .end_step()
    )

    # Step 1: Run until Initial Idle yields back to test
    scenario.execute(timeout_sec=1.0)

    sm = app.sm
    sm.ttsc__start_brewing()
    sm.ttsc__idle_only_action()
    sm.ttsc__toggle_led()

    # Step 2: Resume scenario and run through heating -> pumping -> abort back to idle
    trace_flow = scenario.execute(timeout_sec=2.0)
    assert trace_flow.result() is True

    expected_layer0_hooks = [
        "enter:idle",
        "cmd:start_brewing_begin",
        "cmd:start_brewing_end",
        "exit:idle",
        "enter:active",
        "enter:active.heating",
        "cmd:temp_ok",
        "exit:active.heating",
        "enter:active.pumping",
        "cmd:emergency_abort",
        "exit:active.pumping",
        "exit:active",
        "enter:idle",
    ]
    assert sm.hook_history == expected_layer0_hooks

    expected_layer1_hooks = [
        "L1:enter:led",
        "L1:enter:led.off",
        "L1:exit:led.off",
        "L1:enter:led.on",
    ]
    assert sm.layer1_history == expected_layer1_hooks
    assert sm._state_layers[0] == ("idle", None)
    assert sm._state_layers[1] == ("led", "on")

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_1d_2d_and_parallel_layer_state_machines()
    print("Test 03 passed successfully!")
```

## `File: testing/_tasktonic/test_04_singletons_and_services.py`
```python
# test_04_singletons_and_services.py
from TaskTonic import ttFormula, ttLC, ttTonic


class CircularSingletonA(ttTonic):
    _tt_flavor = {
        "name": "CircA",
        "scope": "SINGLETON",
    }

    def __init__(self):
        super().__init__()
        self.init_count = getattr(self, "init_count", 0) + 1
        self.peer_b = None

    def ttse__on_start(self):
        self.peer_b = CircularSingletonB()


class CircularSingletonB(ttTonic):
    _tt_flavor = {
        "name": "CircB",
        "scope": "SINGLETON",
    }

    def __init__(self):
        super().__init__()
        self.init_count = getattr(self, "init_count", 0) + 1
        self.peer_a = None

    def ttse__on_start(self):
        self.peer_a = CircularSingletonA()


class GlobalAuditSingleton(ttTonic):
    _tt_flavor = {
        "name": "AuditSingleton",
        "scope": "SINGLETON",
    }

    def __init__(self):
        super().__init__()
        self.events = []

    def ttsc__record(self, msg):
        self.events.append(msg)


class SharedHardwareService(ttTonic):
    _tt_flavor = {
        "name": "I2CBusService",
        "scope": "SERVICE",
    }

    def __init__(self, bus_id=1):
        super().__init__()
        self.init_runs = getattr(self, "init_runs", 0) + 1
        self.bus_id = bus_id
        self.registered_clients = []

    def ttse__on_service_base_added(self, parcel):
        self.registered_clients.append(parcel.client.name)
        self.log(f"Service added client: {parcel.client.name}", markers=[f"ADDED_{parcel.client.name}"])

    def ttse__on_finished(self):
        self.log("I2CBusService auto-finished after last client left!", markers=["SERVICE_AUTO_CLOSED"])


class BusClientTonic(ttTonic):
    def __init__(self, name, bus_id_arg):
        super().__init__(name=name)
        self.bus_id_arg = bus_id_arg

    def ttse__on_start(self):
        self.audit = GlobalAuditSingleton()
        self.bus = SharedHardwareService(bus_id=self.bus_id_arg)
        self.audit.ttsc__record(f"{self.name}_started")


class ServiceTestFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.circ_a = CircularSingletonA()
        self.circ_b = CircularSingletonB()
        self.client_1 = BusClientTonic(name="Client_1", bus_id_arg=1)
        self.client_2 = BusClientTonic(name="Client_2", bus_id_arg=99)


def test_singletons_circular_init_and_orphaned_service_teardown():
    app = ServiceTestFormula()
    distiller = app.distiller

    scenario = distiller.create_scenario("Service Client Lifecycle")

    scenario.add_step("Client 1 Registered").expect(
        tonic="I2CBusService",
        on_log_marker="ADDED_Client_1",
    )
    scenario.add_step("Client 2 Registered").expect(
        tonic="I2CBusService",
        on_log_marker="ADDED_Client_2",
    ).on_match(
        dassert=[
            ("init_runs", 1),
            ("bus_id", 1),
            ("registered_clients", ["Client_1", "Client_2"]),
        ],
        trigger_sparkle=("Client_1", "ttsc__finish", ()),
    )

    trace1 = scenario.execute(timeout_sec=2.0)
    assert trace1.result() is True

    assert app.circ_a is app.circ_b.peer_a
    assert app.circ_b is app.circ_a.peer_b
    assert app.circ_a.init_count == 1
    assert app.circ_b.init_count == 1

    srv = app.ledger.get_service("I2CBusService")
    assert srv is not None

    sc_mid = distiller.create_scenario("Finish Last Client")
    app.client_2.ttsc__finish()

    sc_mid.add_step("Service Auto-Closes on Last Client Exit").expect(
        tonic="I2CBusService",
        on_log_marker="SERVICE_AUTO_CLOSED",
    )

    trace2 = sc_mid.execute(timeout_sec=2.0)
    assert trace2.result() is True

    assert app.client_1.life_cycle == ttLC.FINISHED
    assert app.client_2.life_cycle == ttLC.FINISHED
    assert srv.life_cycle == ttLC.FINISHED
    assert app.ledger.get_service("I2CBusService") is None

    audit = app.ledger.get_singleton("AuditSingleton")
    assert audit is not None
    assert audit.life_cycle == ttLC.SPARKLING
    assert audit.events == ["Client_1_started", "Client_2_started"]

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_singletons_circular_init_and_orphaned_service_teardown()
    print("Test 04 passed successfully!")
```

## `File: testing/_tasktonic/test_04a_service_client_lifecycle.py`
```python
# testing/tasktonic/test_04a_service_client_lifecycle.py
from TaskTonic import ttFormula, ttLC, ttTonic


class Serv(ttTonic):
    _tt_flavor = {
        "name": "Serv",
        "scope": "SERVICE",
    }

    def __init__(self):
        super().__init__()
        self.active_users = []
        self.total_add_count = 0
        self.total_remove_count = 0

    def ttse__on_start(self):
        self.log("Service created and ready", markers=["SERV_CREATED"])

    def ttse__on_service_base_added(self, parcel):
        self.active_users.append(parcel.client.name)
        self.total_add_count += 1
        self.log(
            f"Client connected: {parcel.client.name}",
            markers=[f"CLIENT_ADDED_{parcel.client.name}", "CLIENT_ADDED"],
            probes={"active_count": len(self.active_users)},
        )

    def ttse__on_remove_service_base(self, parcel):
        if parcel.client.name in self.active_users:
            self.active_users.remove(parcel.client.name)
        self.total_remove_count += 1
        self.log(
            f"Client disconnected: {parcel.client.name}",
            markers=[f"CLIENT_REMOVED_{parcel.client.name}", "CLIENT_REMOVED"],
            probes={"active_count": len(self.active_users)},
        )

    def ttse__on_finished(self):
        self.log("Service terminated", markers=["SERV_FINISHED"])


class ServUser(ttTonic):
    def __init__(self, name):
        super().__init__(name=name)

    def ttse__on_start(self):
        self.serv = Serv()
        self.log(f"{self.name} connected to Serv", markers=[f"{self.name}_ONLINE"])

    def ttse__on_finished(self):
        self.log(f"{self.name} finished", markers=[f"{self.name}_OFFLINE"])


class MultiUserFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "screen_text",
        }

    def creating_starting_tonics(self):
        self.user1 = ServUser(name="SUser_1")
        self.user2 = ServUser(name="SUser_2")
        self.user3 = ServUser(name="SUser_3")


def test_service_three_clients_lifecycle_and_trace():
    app = MultiUserFormula()
    distiller = app.distiller

    # =========================================================================
    # SCENARIO 1: Startup & Registration of all 3 clients
    # =========================================================================
    sc_startup = distiller.create_scenario("Service Startup and 3-Client Connect")

    sc_startup.add_step("Service Instantiation").expect(
        tonic="Serv",
        on_log_marker="SERV_CREATED",
    )

    sc_startup.add_step("User 1 Connect").expect(
        tonic="Serv",
        on_log_marker="CLIENT_ADDED_SUser_1",
    )

    sc_startup.add_step("User 2 Connect").expect(
        tonic="Serv",
        on_log_marker="CLIENT_ADDED_SUser_2",
    )

    sc_startup.add_step("User 3 Connect").expect(
        tonic="Serv",
        on_log_marker="CLIENT_ADDED_SUser_3",
    ).on_match(
        dassert=[
            ("total_add_count", 3),
            ("active_users", ["SUser_1", "SUser_2", "SUser_3"]),
        ]
    )

    trace_startup = sc_startup.execute(timeout_sec=2.0)
    assert trace_startup.result() is True

    serv = app.ledger.get_service("Serv")
    assert serv is not None
    assert serv.life_cycle == ttLC.SPARKLING
    assert len(serv.active_users) == 3

    # =========================================================================
    # SCENARIO 2: Disconnect User 1 (Service stays active)
    # Volgorde in Catalyst FIFO: Eerst ttse__on_remove_service_base, dan ttse__on_finished
    # =========================================================================
    sc_close_1 = distiller.create_scenario("Disconnect User 1")

    sc_close_1.add_step("Service Receives User 1 Disconnect").expect(
        tonic="Serv",
        on_log_marker="CLIENT_REMOVED_SUser_1",
    ).on_match(
        dassert=[
            ("total_remove_count", 1),
            ("active_users", ["SUser_2", "SUser_3"]),
        ]
    )

    sc_close_1.add_step("User 1 Offline").expect(
        tonic="SUser_1",
        on_log_marker="SUser_1_OFFLINE",
    )

    app.user1.ttsc__finish()
    trace_close_1 = sc_close_1.execute(timeout_sec=2.0)
    assert trace_close_1.result() is True
    assert app.user1.life_cycle == ttLC.FINISHED
    assert serv.life_cycle == ttLC.SPARKLING

    # =========================================================================
    # SCENARIO 3: Disconnect User 2 (Service stays active)
    # =========================================================================
    sc_close_2 = distiller.create_scenario("Disconnect User 2")

    sc_close_2.add_step("Service Receives User 2 Disconnect").expect(
        tonic="Serv",
        on_log_marker="CLIENT_REMOVED_SUser_2",
    ).on_match(
        dassert=[
            ("total_remove_count", 2),
            ("active_users", ["SUser_3"]),
        ]
    )

    sc_close_2.add_step("User 2 Offline").expect(
        tonic="SUser_2",
        on_log_marker="SUser_2_OFFLINE",
    )

    app.user2.ttsc__finish()
    trace_close_2 = sc_close_2.execute(timeout_sec=2.0)
    assert trace_close_2.result() is True
    assert app.user2.life_cycle == ttLC.FINISHED
    assert serv.life_cycle == ttLC.SPARKLING

    # =========================================================================
    # SCENARIO 4: Disconnect User 3 (Orphaned Service Auto-Closes)
    # =========================================================================
    sc_close_3 = distiller.create_scenario("Disconnect User 3 and Teardown Service")

    sc_close_3.add_step("Service Receives User 3 Disconnect").expect(
        tonic="Serv",
        on_log_marker="CLIENT_REMOVED_SUser_3",
    ).on_match(
        dassert=[
            ("total_remove_count", 3),
            ("active_users", []),
        ]
    )

    sc_close_3.add_step("User 3 Offline").expect(
        tonic="SUser_3",
        on_log_marker="SUser_3_OFFLINE",
    )

    sc_close_3.add_step("Service Auto-Closes on Zero Clients").expect(
        tonic="Serv",
        on_log_marker="SERV_FINISHED",
    )

    app.user3.ttsc__finish()
    trace_close_3 = sc_close_3.execute(timeout_sec=2.0)
    assert trace_close_3.result() is True

    # Final structural verification
    assert app.user3.life_cycle == ttLC.FINISHED
    assert serv.life_cycle == ttLC.FINISHED
    assert app.ledger.get_service("Serv") is None

    # Assemble and export full sequence living documentation
    full_trace = trace_startup + trace_close_1 + trace_close_2 + trace_close_3
    doc = (
        full_trace.create_doc("Service Multi-Client Lifecycle Verification")
        .add_header("Complete Lifecycle Sequence: Serv & SUser (1..3)", level=2)
        .add_text("Verifies instantiation, incremental client registration, single unsubscriptions, and auto-teardown.")
        .add_step_summary_table(title="Lifecycle Steps")
        .add_sequence_diagram(tonics=["MultiUserFormula", "SUser_1", "SUser_2", "SUser_3", "Serv"])
    )
    doc.save("service_client_lifecycle_report.md")

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_service_three_clients_lifecycle_and_trace()
    print("Test passed successfully!")
```

## `File: testing/_tasktonic/test_05_timers_and_virtual_time.py`
```python
# test_05_timers_and_virtual_time.py
from TaskTonic import (
    ttFormula,
    ttTimerPausing,
    ttTimerRepeat,
    ttTimerSingleShot,
    ttTonic,
)


class TimerShowcaseTonic(ttTonic):
    def __init__(self):
        super().__init__(name="TimerTonic")
        self.repeat_ticks = 0
        self.watchdog_triggered = False
        self.pausing_triggered = False

    def ttse__on_start(self):
        self.watchdog = ttTimerSingleShot(seconds=10.0, name="watchdog")
        self.repeater = ttTimerRepeat(seconds=3.0, name="heartbeat")
        self.pauser = ttTimerPausing(seconds=10.0, name="pausable_job")
        self.log("Timers initialized", markers=["TIMERS_READY"])

    def ttsc__feed_watchdog_and_pause_job(self):
        self.watchdog.restart()
        self.pauser.pause()
        self.log("Watchdog fed and job paused at t=6s", markers=["FED_AND_PAUSED"])

    def ttsc__resume_job(self):
        self.pauser.resume()
        self.log("Job resumed", markers=["JOB_RESUMED"])

    def ttse__on_heartbeat(self, info):
        self.repeat_ticks += 1
        self.log(
            f"Heartbeat #{self.repeat_ticks}",
            markers=[f"HB_{self.repeat_ticks}"],
            probes={"tick": self.repeat_ticks},
        )

    def ttse__on_watchdog(self, info):
        self.watchdog_triggered = True
        self.log("Watchdog expired!", markers=["WATCHDOG_BARKED"])

    def ttse__on_pausable_job(self, info):
        self.pausing_triggered = True
        self.log("Pausable job completed!", markers=["PAUSABLE_DONE"])


class TimerTestFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.t_tonic = TimerShowcaseTonic()


def test_watchdog_repeat_and_pausing_timers_in_virtual_time():
    app = TimerTestFormula()
    distiller = app.distiller

    scenario = distiller.create_scenario("Deterministic Timer Suite")

    scenario.add_step("Start & Advance 6s").expect(
        tonic="TimerTonic",
        on_log_marker="TIMERS_READY",
    ).on_match(
        fast_forward_sec=6.0,
    )

    scenario.add_step("At t=6s: Trigger Feed & Pause").expect(
        tonic="TimerTonic",
        on_log_marker="HB_2",
    ).on_match(
        trigger_sparkle=("TimerTonic", "ttsc__feed_watchdog_and_pause_job", ()),
    )

    scenario.add_step("Once Paused at t=6s, Advance 10s to t=16s").expect(
        tonic="TimerTonic",
        on_log_marker="FED_AND_PAUSED",
    ).on_match(
        fast_forward_sec=10.0,
    )

    scenario.add_step("Watchdog Expires at t=16s, Resume Pauser").expect(
        tonic="TimerTonic",
        on_log_marker="WATCHDOG_BARKED",
    ).on_match(
        dassert=[
            ("watchdog_triggered", True),
            ("pausing_triggered", False),
        ],
        trigger_sparkle=("TimerTonic", "ttsc__resume_job", ()),
    )

    scenario.add_step("Advance 6s after Resume").expect(
        tonic="TimerTonic",
        on_log_marker="JOB_RESUMED",
    ).on_match(
        fast_forward_sec=6.0,
    )

    scenario.add_step("Pausable Job Fires 6s After Resume").expect(
        tonic="TimerTonic",
        on_log_marker="PAUSABLE_DONE",
    ).on_match(
        dassert=[
            ("pausing_triggered", True),
            ("repeat_ticks", (">=", 5)),
        ]
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    tonic = app.t_tonic
    assert len(tonic.catalyst.drops) > 0
    tonic.finish()
    app.finish_distilling()
    assert len(tonic.catalyst.drops) == 0

    app.reset_framework()


if __name__ == "__main__":
    test_watchdog_repeat_and_pausing_timers_in_virtual_time()
    print("Test 05 passed successfully!")
```

## `File: testing/_tasktonic/test_06_multi_catalyst_and_store.py`
```python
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
```

## `File: testing/_tasktonic/test_07_syntax_and_flavor_validation.py`
```python
# test_07_syntax_and_flavor_validation.py
import pytest
from TaskTonic import ttFormula, ttLC, ttTonic
from TaskTonic.ttTonicSparkleMixin import TaskTonicSyntaxError


def test_legacy_flags_and_flavor_schema_validation():
    with pytest.raises(TaskTonicSyntaxError, match="Legacy Syntax Error"):
        class LegacyFlagTonic(ttTonic):
            _tt_is_service = "old_service"

    with pytest.raises(TaskTonicSyntaxError, match="Unknown key 'invalid_key'"):
        class UnknownFlavorKeyTonic(ttTonic):
            _tt_flavor = {
                "invalid_key": True,
            }

    with pytest.raises(TaskTonicSyntaxError, match="Invalid value 'LOUD'"):
        class InvalidLogModeTonic(ttTonic):
            _tt_flavor = {
                "log_mode": "LOUD",
            }

    with pytest.raises(TaskTonicSyntaxError, match="Invalid value 'GLOBAL'"):
        class InvalidScopeTonic(ttTonic):
            _tt_flavor = {
                "scope": "GLOBAL",
            }

    with pytest.raises(TaskTonicSyntaxError, match="must be of correct type"):
        class InvalidCatalystTypeTonic(ttTonic):
            _tt_flavor = {
                "catalyst": {
                    "name": 12345,
                },
            }


def test_sparkle_method_naming_syntax_validation():
    with pytest.raises(TaskTonicSyntaxError, match="is missing '__'"):
        class MissingDunderTonic(ttTonic):
            def ttsc_do_something(self):
                pass

    with pytest.raises(TaskTonicSyntaxError, match="has multiple '__'"):
        class MultipleDunderTonic(ttTonic):
            def ttsc_idle__sub__action(self):
                pass

    with pytest.raises(TaskTonicSyntaxError, match="uses an unknown TaskTonic prefix"):
        class UnknownPrefixTonic(ttTonic):
            def ttxyz__action(self):
                pass


def test_mro_flavor_inheritance_missing_super_init_and_tt_direct():
    class BaseConfiguredTonic(ttTonic):
        _tt_flavor = {
            "log_mode": "QUIET",
            "name": "BaseName",
        }

        def ttsc__compute_sync(self, x, y):
            return x + y

    class SubConfiguredTonic(BaseConfiguredTonic):
        _tt_flavor = {
            "name": "OverriddenSubName",
        }

        def __init__(self, custom_val):
            # INTENTIONALLY OMIT super().__init__() to test _wrap_subclass_init safety net!
            self.custom_val = custom_val
            self.sync_result = None

        def ttse__on_start(self):
            self.sync_result = self.tt_direct("ttsc__compute_sync", 15, 27)
            self.log("SubTonic started", markers=["SUB_STARTED"])

    class ValidationFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": False,
            }

        def creating_starting_tonics(self):
            self.sub = SubConfiguredTonic(custom_val="hello")

    assert SubConfiguredTonic._resolved_flavor["log_mode"] == "QUIET"
    assert SubConfiguredTonic._resolved_flavor["name"] == "OverriddenSubName"

    app = ValidationFormula()
    distiller = app.distiller

    scenario = distiller.create_scenario("Verify Init Safety Net & tt_direct")
    scenario.add_step("Wait Sub Started").expect(
        tonic="OverriddenSubName",
        on_log_marker="SUB_STARTED",
    ).on_match(
        dassert=[
            ("name", "OverriddenSubName"),
            ("custom_val", "hello"),
            ("life_cycle", ttLC.SPARKLING),
            ("sync_result", 42),
        ]
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    # Configured log_mode was QUIET, promoted to FULL in testing mode
    assert app.sub._configured_log_mode == "QUIET"
    assert app.sub._resolved_log_mode == "FULL"

    with pytest.raises(AttributeError, match="not found"):
        app.sub.tt_direct("ttsc__non_existent")

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_legacy_flags_and_flavor_schema_validation()
    test_sparkle_method_naming_syntax_validation()
    test_mro_flavor_inheritance_missing_super_init_and_tt_direct()
    print("Test 07 passed successfully!")
```

## `File: testing/_tasktonic/test_08a_store_static.py`
```python
# test_08a_store_static.py
import threading
from typing import List
import pytest

from TaskTonic import ttStore


def test_static_basic_get_set_and_brackets():
    store = ttStore()
    store["machine/status"] = "idle"
    store["machine/temp"] = 21.5

    assert store["machine/status"] == "idle"
    assert store.get("machine/temp") == 21.5
    assert store["machine/unknown"] is None
    assert store.get("machine/unknown", default=99) == 99

    assert "machine/status" in store
    del store["machine/status"]
    assert store["machine/status"] is None


def test_static_node_navigation_and_caching():
    store = ttStore()
    node_a = store.at("devices/motors/motor_1")
    node_b = store.at("/devices/motors/motor_1/")

    assert node_a is node_b
    assert node_a.path == "devices/motors/motor_1"
    assert node_b.path == "devices/motors/motor_1"
    assert node_a.key == "motor_1"
    assert node_a.parent.path == "devices/motors"
    assert store.at("top").parent.path == ""

    node_a.set("active")
    node_a["rpm"] = 1500
    node_a.set("current", 3.2)

    assert node_a.get() == "active"
    assert node_a.get(".") == "active"
    assert node_a["."] == "active"
    assert node_a[""] == "active"
    assert node_a["rpm"] == 1500
    assert node_a.get("current") == 3.2
    assert store["devices/motors/motor_1/rpm"] == 1500

    popped = node_a.pop("current")
    assert popped == 3.2
    assert node_a["current"] is None


def test_static_set_vs_update_and_batches():
    store = ttStore()
    store.set({
        "config/host": "localhost",
        "config/port": 8080,
    })
    store.set((
        ("config/debug", True),
        ("config/retries", 3),
    ))

    assert store["config/host"] == "localhost"
    assert store["config/retries"] == 3

    store.update("config/port", 9090)
    store.update("config/non_existent", "ignored")

    assert store["config/port"] == 9090
    assert "config/non_existent" not in store

    cfg = store.at("config")
    cfg.update({"host": "127.0.0.1", "missing_field": 123})
    assert cfg["host"] == "127.0.0.1"
    assert cfg["missing_field"] is None

    cfg.set({"host": "localhost", "missing_field": 123})
    assert cfg["host"] == "localhost"
    assert cfg["missing_field"] == 123


def test_static_hybrid_nodes_smart_lists_and_dot_value():
    store = ttStore()
    motor = store.at("machine/motor")
    motor.set((
        (".", "Brushless_V2"),
        ("rpm", 3000),
        ("temp", 45.5),
    ))

    assert motor.get() == "Brushless_V2"
    assert motor["."] == "Brushless_V2"
    assert motor[""] == "Brushless_V2"
    assert motor["rpm"] == 3000
    assert motor["temp"] == 45.5

    snap = motor.pick(".", "rpm", "temp").get()
    assert snap == {
        ".": "Brushless_V2",
        "rpm": 3000,
        "temp": 45.5,
    }

    # Verify pick("**") returns full subtree including '.'
    assert motor.pick("**").get() == {
        ".": "Brushless_V2",
        "rpm": 3000,
        "temp": 45.5,
    }
    assert motor.dict() == {
        ".": "Brushless_V2",
        "rpm": 3000,
        "temp": 45.5,
    }

    users = store.at("users")
    users.set("#/name", "Alice")
    users.set("./role", "Admin")
    users.set("#/name", "Bob")
    users.set("./role", "User")

    assert store["users/#0/name"] == "Alice"
    assert store["users/#0/role"] == "Admin"
    assert store["users/#1/name"] == "Bob"

    sensors = store.at("hardware")
    s0 = sensors.append(prefix="sensor", value="PressureSensor")
    s0["unit"] = "bar"
    assert s0.key == "sensor#0"
    assert s0.get() == "PressureSensor"

    # Hybrid dict in append() and extend()
    s_hybrid = sensors.append().set({".": "punt", "leaf": 1})
    assert s_hybrid.get() == "punt"
    assert s_hybrid["leaf"] == 1

    sensors.extend(["Flow1", {".": "Flow2", "leaf": 2}], prefix="flow")
    assert store["hardware/flow#0"] == "Flow1"
    assert store["hardware/flow#1"] == "Flow2"
    assert store["hardware/flow#1/leaf"] == 2

    deep_node = store.at("hardware/sensor#0/calibration/offset")
    assert deep_node.list_root is not None
    assert deep_node.list_root.path == "hardware/sensor#0"

    list_test = store.at("nat_sort")
    for i in range(12):
        list_test.append("item", i)
    keys = list_test.children_keys(prefix="item")
    assert keys[2] == "item#2"
    assert keys[10] == "item#10"


def test_static_refer_aliasing_and_circular_detection():
    store = ttStore()
    store["devices/zigbee/lamp#0/on"] = True
    store["devices/zigbee/lamp#0/bri"] = 75
    store["devices/zigbee/lamp#1/on"] = False
    store["devices/zigbee/lamp#1/bri"] = 20

    kitchen = store.at("rooms/kitchen/light").refer("devices/zigbee/lamp#0")
    assert kitchen["on"] is True
    assert kitchen["bri"] == 75

    # Verify parent subtree dict() and store.dumps(path) expand nested referrals
    rooms_dict = store.at("rooms").dict()
    assert rooms_dict == {
        "kitchen/light/bri": 75,
        "kitchen/light/on": True,
    }
    assert "kitchen/light/bri = 75" in store.dumps("rooms")

    kitchen["bri"] = 90
    assert store["devices/zigbee/lamp#0/bri"] == 90

    kitchen.refer("devices/zigbee/lamp#1")
    assert kitchen["on"] is False
    assert kitchen["bri"] == 20

    store.at("link/a").refer("link/b")
    with pytest.raises(ValueError, match="Circular referral"):
        store.at("link/b").refer("link/a")


def test_static_pick_collections_relative_batches_and_deep_scans():
    store = ttStore()
    lights = store.at("devices/lights")

    lights.append("lamp")
    lights.append("lamp")
    lights.append("lamp")

    # Relative batch write under 'api' across all items in collection
    lights.pick("api").set((
        ("on", True),
        ("brightness", 80),
    ))

    assert store["devices/lights/lamp#0/api/on"] is True
    assert store["devices/lights/lamp#0/api/brightness"] == 80
    assert store["devices/lights/lamp#1/api/brightness"] == 80

    store["devices/lights/lamp#2/api/color"] = "#FF0000"

    # Update only modifies existing paths
    lights.pick("api/color").update("#00FF00")
    assert store["devices/lights/lamp#0/api/color"] is None
    assert store["devices/lights/lamp#2/api/color"] == "#00FF00"

    snap = lights.pick("api/on", "api/color").get(default={"api/color": "white"})
    assert snap["lamp#0"] == {"api/on": True, "api/color": "white"}
    assert snap["lamp#2"] == {"api/on": True, "api/color": "#00FF00"}

    # Root and intermediate deep wildcard scans ('**/ui/**' and '**')
    store["devices/lights/lamp#0/ui/widget"] = "slider"
    store["rooms/living/ui/theme"] = "dark"

    root_ui = store.pick("**/ui/**").get()
    assert root_ui.get("devices/lights/lamp#0/ui/widget") == "slider"
    assert root_ui.get("rooms/living/ui/theme") == "dark"

    dev_scan = store.at("devices").pick("**/ui/**").get()
    assert dev_scan.get("lights/lamp#0/ui/widget") == "slider"
    assert "rooms/living/ui/theme" not in dev_scan

    full_dict = store.pick("**").get()
    assert full_dict == store.dict()
    assert full_dict["rooms/living/ui/theme"] == "dark"


def test_static_thread_safety_concurrent_operations():
    store = ttStore()
    errors: List[Exception] = []

    def worker(worker_id: int):
        try:
            node = store.at(f"concurrent/worker_{worker_id}")
            for i in range(100):
                node[f"key_{i}"] = i
                _ = node.get(f"key_{i}")
                _ = store.at("concurrent").pick("*").get()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(errors) == 0
```

## `File: testing/_tasktonic/test_08b_store_service.py`
```python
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
```

## `File: testing/_tasktonic/test_09_log_modes_and_packing.py`
```python
# test_09_log_modes_and_packing.py
from TaskTonic import ttFormula, ttTonic


class InheritedChildTonic(ttTonic):
    # No log_mode in _tt_flavor -> inherits 'QUIET' from QuietParentTonic
    def ttsc__silent_step(self):
        _ = 2 + 2

    def ttsc__logging_step(self):
        self.log(
            "Child logged inside QUIET mode",
            markers=["QUIET_LOGGED"],
            probes={"quiet_probe": 777},
        )


class QuietParentTonic(ttTonic):
    _tt_flavor = {
        "log_mode": "QUIET",
    }

    def ttse__on_start(self):
        self.child = self.mark_crucial(InheritedChildTonic(name="QuietChild"))


class ForceStealthParentTonic(ttTonic):
    _tt_flavor = {
        "force_stealth": True,
    }

    def ttse__on_start(self):
        # Even though InheritedChildTonic has no stealth flavor, it must inherit force_stealth!
        self.stealth_child = InheritedChildTonic(name="ForcedStealthChild")
        self.log("This log is suppressed", markers=["NEVER_LOGGED"], probes={"p": 1})


class NormalTrackedTonic(ttTonic):
    def ttse__on_start(self):
        self.to_state("ready")


class LogModesFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.q_parent = QuietParentTonic(name="QuietParent")
        self.s_parent = ForceStealthParentTonic(name="StealthParent")
        self.tracked = NormalTrackedTonic(name="TrackedTonic")


def test_log_modes_inheritance_force_stealth_and_ledger_sdump():
    app = LogModesFormula()
    distiller = app.distiller

    sc_boot = distiller.create_scenario("Boot Log Mode Tonics")
    sc_boot.add_step("Tracked Tonic Reaches Ready").expect(
        tonic="TrackedTonic",
        on_state="ready",
    )
    trace_boot = sc_boot.execute(timeout_sec=2.0)
    assert trace_boot.result() is True

    # 1. Verify configured log_mode inheritance and promotion in testing mode
    q_child = app.q_parent.child
    assert app.q_parent._configured_log_mode == "QUIET"
    assert q_child._configured_log_mode == "QUIET"
    assert app.tracked._resolved_log_mode == "FULL"

    # 2. Verify force_stealth inheritance (StealthParent -> ForcedStealthChild)
    s_child = app.s_parent.stealth_child
    assert app.s_parent._force_stealth is True
    assert s_child._force_stealth is True
    assert app.s_parent._resolved_log_mode == "STEALTH"
    assert s_child._resolved_log_mode == "STEALTH"
    assert trace_boot.get_probes("p", tonic_name="StealthParent") == []

    # 3. Verify QUIET packing and probe extraction in scenario
    sc_quiet = distiller.create_scenario("Quiet Packing Scenario")
    q_child.ttsc__silent_step()
    q_child.ttsc__logging_step()

    sc_quiet.add_step("Match Inside Packed Quiet Trace").expect(
        tonic="QuietChild",
        on_log_marker="QUIET_LOGGED",
    )
    trace_quiet = sc_quiet.execute(timeout_sec=2.0)
    assert trace_quiet.result() is True

    packed_sparkles = [
        t.get("sparkle")
        for t in trace_quiet._traces
        if t.get("type") == "sparkle_packed" and t.get("source") == "QuietChild"
    ]
    assert "ttsc__silent_step" not in packed_sparkles
    assert "ttsc__logging_step" in packed_sparkles
    assert trace_quiet.get_probes("quiet_probe", tonic_name="QuietChild")[0][1] == 777

    # 4. Verify Ledger sdump() output contains topology and flags
    dump_str = app.ledger.sdump()
    assert "Ledger dump" in dump_str
    assert "[QuietParent] <QuietParentTonic> ttLC.SPARKLING" in dump_str
    assert "[QuietChild] <InheritedChildTonic> ttLC.SPARKLING [CRUCIAL]" in dump_str
    assert "[GlobalDistiller] <ttDistiller> ttLC.SPARKLING [SINGLETON]" in dump_str

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_log_modes_inheritance_force_stealth_and_ledger_sdump()
    print("Test 09 passed successfully!")
```

## `File: testing/_tasktonic/test_10_catalyst_modes_and_edge_cases.py`
```python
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
```

## `File: testing/_tasktonic/test_11_scenario_triggers_probes_and_logic.py`
```python
# test_11_scenario_triggers_probes_and_logic.py
import pytest
from TaskTonic import ttFormula, ttTonic


class RemoteGateway(ttTonic):
    def ttsc__ping(self, seq):
        raise RuntimeError("Should be substituted by ttPlacebo!")


class SmartNodeTUT(ttTonic):
    def __init__(self, name="NodeTUT"):
        super().__init__(name=name)
        self.pong_history = []
        self.custom_callback_ran = False

    def ttse__on_start(self):
        self.gateway = RemoteGateway(name="Gateway")
        self.to_state("booting")

    def ttse_booting__on_enter(self):
        self.gateway.ttsc__ping(1)

    def ttse__on_pong(self, seq):
        self.pong_history.append(seq)
        self.log(
            f"Pong #{seq} received",
            markers=[f"PONG_{seq}"],
            probes={"pongs": len(self.pong_history)},
        )
        if len(self.pong_history) < 3:
            self.gateway.ttsc__ping(seq + 1)
        else:
            self.to_state("synchronized")

    def ttse_synchronized__on_enter(self):
        self.log("Node is synchronized", markers=["SYNC_OK"])


class AdvancedScenarioFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
        }

    def creating_starting_tonics(self):
        self.distiller.substitute(RemoteGateway, name="MockGateway")
        self.node = SmartNodeTUT(name="NodeTUT")


def test_triggers_dnf_and_or_probes_check_dassert_and_markdown_doc():
    app = AdvancedScenarioFormula()
    distiller = app.distiller

    scenario = distiller.create_scenario("Advanced Scenario Features")

    def _auto_pong_responder(placebo_tonic, dlog):
        _, args, _ = placebo_tonic.recorded_calls[-1]
        seq_num = args[0]
        dlog(f"Trigger replying pong for seq={seq_num}")
        placebo_tonic.reply_to_base("ttse__on_pong", seq_num)

    scenario.add_trigger("Auto Gateway Pong", max_triggers=3).expect(
        tonic="MockGateway",
        on_sparkle="ttsc__ping",
    ).on_match(
        call_func=_auto_pong_responder,
    )

    def _on_sync_achieved(tonic, dlog):
        dlog(f"call_func executed on {tonic.name}!")
        tonic.custom_callback_ran = True

    # Test DNF with tuple 'check' filter and tuple 'dassert' verification!
    scenario.add_step("Verify DNF (A & B) | (C & D)").expect(
        tonic="NodeTUT",
        on_state="impossible_state",
    ).and_expect(
        tonic="NodeTUT",
        on_log_marker="NEVER_HAPPENS",
    ).or_expect(
        tonic="NodeTUT",
        on_probe={"pongs": lambda count: count >= 3},
    ).and_expect(
        tonic="NodeTUT",
        check=("pong_history", [1, 2, 3]),
    ).on_match(
        dassert=[
            ("pong_history", [1, 2, 3]),
            ("pong_history", ("contains", 2)),
        ],
        alter_param=("ledger.formula[cluster/node_1/status]", "online"),
        call_func=_on_sync_achieved,
    )

    scenario.add_step("Verify Synchronized & Store Online").expect(
        tonic="NodeTUT",
        on_state="synchronized",
        check=("ledger.formula[cluster/node_1/status]", "online"),
    ).on_match(
        dassert=("custom_callback_ran", True),
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    assert trace.get_trigger_count("Auto Gateway Pong") == 3
    assert app.node.pong_history == [1, 2, 3]
    assert app.node.custom_callback_ran is True
    assert app.ledger.formula.get("cluster/node_1/status") == "online"

    assert trace.get_state_values("NodeTUT") == ["booting", "synchronized"]
    assert trace.has_sequence([
        "state:booting",
        "sparkle:ttsc__ping",
        "marker:PONG_1",
        "probe:pongs=2",
        "marker:PONG_3",
        "state:synchronized",
    ]) is True

    md_report = (
        trace.create_doc("NodeTUT Synchronization Storyboard")
        .add_text("Automated verification report generated by `ttDistillerTrace`.")
        .add_step_summary_table()
        .add_probe_table("pongs", tonic_name="NodeTUT")
        .add_sequence_diagram(tonics=["NodeTUT", "MockGateway"])
        .add_state_diagram("NodeTUT")
        .add_screen_log(title="Complete Execution Screen Log")
        .render()
    )
    assert "sequenceDiagram" in md_report
    assert "stateDiagram-v2" in md_report
    assert "FL [" in md_report

    # Verify failing dassert raises AssertionError in pytest
    sc_fail = distiller.create_scenario("Failing dassert check")
    app.node.log("Trigger log for dassert failure", markers=["TEST_FAIL"])
    sc_fail.add_step("Intentional Fail").expect(
        tonic="NodeTUT",
        on_log_marker="TEST_FAIL",
    ).on_match(
        dassert=("pong_history", ("==", [9, 9, 9]), "History mismatch intentional fail"),
    )

    with pytest.raises(AssertionError, match="History mismatch intentional fail"):
        sc_fail.execute(timeout_sec=1.0)

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_triggers_dnf_and_or_probes_check_dassert_and_markdown_doc()
    print("Test 11 passed successfully!")
```

## `File: testing/_tasktonic/test_12_concurrency_core.py`
```python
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
```

## `File: testing/_tasktonic/test_13_concurrency_store.py`
```python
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

```

## `File: testing/_tasktonic/test_14_concurrency_lifecycle.py`
```python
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
```

## `File: testing/_tasktonic/test_15_init_contract.py`
```python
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
```

## `File: testing/_tasktonic/test_16_regressions.py`
```python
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
```

## `File: testing/craft_timers/test_01_scheduled_timers.py`
```python
# testing/tasktonic/test_01_scheduled_timers.py
from datetime import datetime
import pytest

from TaskTonic import ttFormula, ttTime, ttTimerParcel, ttTonic
from TaskTonic.ttCraft import (
    stime,
    ttTimerEveryDay,
    ttTimerEveryHour,
    ttTimerEveryMinute,
    ttTimerEveryMonth,
    ttTimerEveryWeek,
    ttTimerEveryYear,
)


def _wall_dt(trigger_at: float) -> datetime:
    """Converts a Catalyst trigger_at timestamp back to local wall-clock datetime."""
    return datetime.fromtimestamp(trigger_at + ttTime.wall_offset())


# ==============================================================================
# TEST 1: EveryMinute (float seconds), EveryHour, EveryDay & EveryWeek
# ==============================================================================
class ShortCycleScheduledTonic(ttTonic):
    def __init__(self):
        super().__init__(name="ShortSched")
        self.min_hits = []
        self.hour_hits = []
        self.day_hits = []
        self.week_hits = []

    def ttse__on_start(self):
        self.t_min = ttTimerEveryMinute(second=2.5, name="min_tick", payload={"tag": "m"})
        self.t_hour = ttTimerEveryHour(time_str="15:00", name="hour_tick")
        self.t_day = ttTimerEveryDay(time_str="05:30:00", name="day_tick")
        self.t_week = ttTimerEveryWeek(day="sunday", hour=2, name="week_backup")
        self.log("Short scheduled timers ready", markers=["SHORT_READY"])

    def ttse__on_tmr_min_tick(self, parcel: ttTimerParcel):
        self.min_hits.append((_wall_dt(parcel.trigger_at), parcel.payload))
        self.log("Min tick", markers=[f"MIN_{len(self.min_hits)}"])

    def ttse__on_hour_tick(self, parcel: ttTimerParcel):
        self.hour_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Hour tick", markers=[f"HOUR_{len(self.hour_hits)}"])

    def ttse__on_day_tick(self, parcel: ttTimerParcel):
        self.day_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Day tick", markers=[f"DAY_{len(self.day_hits)}"])

    def ttse__on_week_backup(self, parcel: ttTimerParcel):
        self.week_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Week tick", markers=[f"WEEK_{len(self.week_hits)}"])


class ShortScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.sched = ShortCycleScheduledTonic()


def test_every_minute_hour_day_and_week_in_virtual_time():
    # Anchor virtual clock to Saturday 2026-06-13 23:59:50 (no DST transition nearby)
    anchor_dt = datetime(2026, 6, 13, 23, 59, 50)
    app = ShortScheduledFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Short-Cycle Scheduled Timers")
            # 1. Start at 23:59:50 -> jump 75s to 00:01:05 (expect 2 min ticks at 00:00:02.5 & 00:01:02.5)
            .add_step("Ready & Advance 75s")
                .expect(tonic="ShortSched", on_log_marker="SHORT_READY")
                .on_match(fast_forward_sec=75.0)
                .end_step()
            # 2. After 2nd minute tick -> stop minute timer, jump to 02:15:30 (Sunday)
            .add_step("Verify 2 Minute Ticks & Advance to Sunday 02:15:30")
                .expect(tonic="ShortSched", on_log_marker="MIN_2")
                .on_match(
                    callback=lambda ctx: ctx.tonic.t_min.stop(),
                    fast_forward_sec=(
                        datetime(2026, 6, 14, 2, 15, 30).timestamp()
                        - (anchor_dt.timestamp() + 75.0)
                    ),
                )
                .end_step()
            # 3. Verify 3 hourly hits (00:15, 01:15, 02:15) and Sunday 02:00 weekly backup,
            #    then jump to Monday 05:31:00 to catch 2 daily ticks (Sun 05:30 & Mon 05:30)
            .add_step("Verify Hour & Week Ticks -> Advance to Monday 05:31")
                .expect(tonic="ShortSched", on_log_marker="HOUR_3")
                .and_expect(tonic="ShortSched", on_log_marker="WEEK_1")
                .on_match(
                    callback=lambda ctx: ctx.tonic.t_hour.stop(),
                    fast_forward_sec=(
                        datetime(2026, 6, 15, 5, 31, 0).timestamp()
                        - datetime(2026, 6, 14, 2, 15, 30).timestamp()
                    ),
                )
                .end_step()
            .add_step("Verify 2 Daily Ticks")
                .expect(tonic="ShortSched", on_log_marker="DAY_2")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Verify float seconds and ttTimerParcel payload
        assert len(app.sched.min_hits) == 2
        assert app.sched.min_hits[0][0] == datetime(2026, 6, 14, 0, 0, 2, 500000)
        assert app.sched.min_hits[1][0] == datetime(2026, 6, 14, 0, 1, 2, 500000)
        assert app.sched.min_hits[0][1] == {"tag": "m"}

        # Verify hourly rollovers
        assert app.sched.hour_hits == [
            datetime(2026, 6, 14, 0, 15, 0),
            datetime(2026, 6, 14, 1, 15, 0),
            datetime(2026, 6, 14, 2, 15, 0),
        ]

        # Verify weekly backup on Sunday 02:00
        assert app.sched.week_hits == [datetime(2026, 6, 14, 2, 0, 0)]

        # Verify daily hits on Sunday & Monday 05:30
        assert app.sched.day_hits == [
            datetime(2026, 6, 14, 5, 30, 0),
            datetime(2026, 6, 15, 5, 30, 0),
        ]

        # Verify __str__ formatting and cleanup on finish()
        assert "expires @" in str(app.sched.t_day)
        assert stime(anchor_dt.timestamp()).startswith("sat 2026-06-13")

        app.sched.finish()
        app.finish_distilling()
        assert len(app.sched.catalyst.drops) == 0
    finally:
        app.reset_framework()


# ==============================================================================
# TEST 2: EveryMonth (day=-1 across Leap Feb & Apr, plus weekday in_week=1 / -1)
# ==============================================================================
class MonthlyScheduledTonic(ttTonic):
    def __init__(self):
        super().__init__(name="MonthSched")
        self.month_end_hits = []
        self.first_wed_hits = []
        self.last_wed_hits = []

    def ttse__on_start(self):
        # Last day of every month at 23:59:59 (tests Jan 31 -> Feb 29 -> Mar 31 -> Apr 30)
        self.t_end = ttTimerEveryMonth(day=-1, time_str="23:59:59", name="month_end")
        # First Wednesday at 10:00
        self.t_first_wed = ttTimerEveryMonth(day="wednesday", in_week=1, hour=10, name="first_wed")
        # Last Wednesday at 10:00
        self.t_last_wed = ttTimerEveryMonth(day="wednesday", in_week=-1, hour=10, name="last_wed")
        self.log("Monthly timers ready", markers=["MONTH_READY"])

    def ttse__on_month_end(self, parcel: ttTimerParcel):
        self.month_end_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Month end", markers=[f"MEND_{len(self.month_end_hits)}"])

    def ttse__on_first_wed(self, parcel: ttTimerParcel):
        self.first_wed_hits.append(_wall_dt(parcel.trigger_at))

    def ttse__on_last_wed(self, parcel: ttTimerParcel):
        self.last_wed_hits.append(_wall_dt(parcel.trigger_at))


class MonthlyScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.sched = MonthlyScheduledTonic()


def test_every_month_negative_day_leap_year_and_relational_weekdays():
    # Anchor in leap year 2024 on Jan 31 23:59:50
    anchor_dt = datetime(2024, 1, 31, 23, 59, 50)
    target_dt = datetime(2024, 5, 1, 0, 1, 0)
    app = MonthlyScheduledFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Monthly Leap Year & Weekday Rollover")
            .add_step("Ready & Advance Across Jan->Apr 2024")
                .expect(tonic="MonthSched", on_log_marker="MONTH_READY")
                .on_match(fast_forward_sec=target_dt.timestamp() - anchor_dt.timestamp())
                .end_step()
            .add_step("Verify 4 Month-End Triggers (No Skipped Months)")
                .expect(tonic="MonthSched", on_log_marker="MEND_4")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Must hit Jan 31, Feb 29 (leap!), Mar 31, and Apr 30 without skipping Feb or Apr
        assert app.sched.month_end_hits == [
            datetime(2024, 1, 31, 23, 59, 59),
            datetime(2024, 2, 29, 23, 59, 59),
            datetime(2024, 3, 31, 23, 59, 59),
            datetime(2024, 4, 30, 23, 59, 59),
        ]

        # First Wednesdays of Feb, Mar, Apr 2024
        assert app.sched.first_wed_hits == [
            datetime(2024, 2, 7, 10, 0, 0),
            datetime(2024, 3, 6, 10, 0, 0),
            datetime(2024, 4, 3, 10, 0, 0),
        ]

        # Last Wednesdays of Feb, Mar, Apr 2024
        assert app.sched.last_wed_hits == [
            datetime(2024, 2, 28, 10, 0, 0),
            datetime(2024, 3, 27, 10, 0, 0),
            datetime(2024, 4, 24, 10, 0, 0),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 3: EveryYear (Absolute Date, Negative Day, Weekday-in-Month, ISO Week)
# ==============================================================================
class YearlyScheduledTonic(ttTonic):
    def __init__(self):
        super().__init__(name="YearSched")
        self.year_end_hits = []
        self.last_feb_mon_hits = []
        self.iso_w1_hits = []

    def ttse__on_start(self):
        self.t_yend = ttTimerEveryYear(month="december", day=-1, time_str="23:59:59", name="year_end")
        self.t_feb_mon = ttTimerEveryYear(
            month="february", day="monday", in_week=-1, time_str="09:56:45", name="last_feb_mon"
        )
        self.t_iso = ttTimerEveryYear(week=1, day="tuesday", hour=8, name="iso_w1_tue")
        self.log("Yearly timers ready", markers=["YEAR_READY"])

    def ttse__on_year_end(self, parcel: ttTimerParcel):
        self.year_end_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Year end", markers=[f"YEND_{len(self.year_end_hits)}"])

    def ttse__on_last_feb_mon(self, parcel: ttTimerParcel):
        self.last_feb_mon_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Last Feb Mon", markers=[f"FEBMON_{len(self.last_feb_mon_hits)}"])

    def ttse__on_iso_w1_tue(self, parcel: ttTimerParcel):
        self.iso_w1_hits.append(_wall_dt(parcel.trigger_at))
        self.log("ISO W1 Tue", markers=[f"ISOW1_{len(self.iso_w1_hits)}"])


class YearlyScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.sched = YearlyScheduledTonic()


def test_every_year_absolute_weekday_and_iso_week():
    # Anchor on 2025-12-29 00:00:00 (Monday of ISO 2026-W01!)
    anchor_dt = datetime(2025, 12, 29, 0, 0, 0)
    target_dt = datetime(2027, 3, 1, 0, 0, 0)
    app = YearlyScheduledFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Yearly Scheduled Timers")
            .add_step("Ready & Advance Across 2026->2027")
                .expect(tonic="YearSched", on_log_marker="YEAR_READY")
                .on_match(fast_forward_sec=target_dt.timestamp() - anchor_dt.timestamp())
                .end_step()
            .add_step("Verify All 2-Year Triggers")
                .expect(tonic="YearSched", on_log_marker="YEND_2")
                .and_expect(tonic="YearSched", on_log_marker="FEBMON_2")
                .and_expect(tonic="YearSched", on_log_marker="ISOW1_2")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        assert app.sched.year_end_hits == [
            datetime(2025, 12, 31, 23, 59, 59),
            datetime(2026, 12, 31, 23, 59, 59),
        ]

        # Last Monday of February in 2026 (Feb 23) and 2027 (Feb 22)
        assert app.sched.last_feb_mon_hits == [
            datetime(2026, 2, 23, 9, 56, 45),
            datetime(2027, 2, 22, 9, 56, 45),
        ]

        # ISO Week 1 Tuesday: 2026-W01-Tue is 2025-12-30; 2027-W01-Tue is 2027-01-05
        assert app.sched.iso_w1_hits == [
            datetime(2025, 12, 30, 8, 0, 0),
            datetime(2027, 1, 5, 8, 0, 0),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 4: Validation Errors & Control Methods (start / stop / restart)
# ==============================================================================
class ValidationTonic(ttTonic):
    def __init__(self):
        super().__init__(name="ValTonic")
        self.validation_passed = False

    def ttse__on_start(self):
        with pytest.raises(ValueError, match="Both month and week"):
            ttTimerEveryYear(month=1, week=1, day=1)

        with pytest.raises(ValueError, match="Invalid month"):
            ttTimerEveryYear(month=13, day=1)

        with pytest.raises(ValueError, match="Invalid month"):
            ttTimerEveryYear(month="notamonth", day=1)

        with pytest.raises(ValueError, match="Invalid week"):
            ttTimerEveryYear(week=54, day="monday")

        with pytest.raises(ValueError, match="Invalid day"):
            ttTimerEveryMonth(day=0)

        with pytest.raises(ValueError, match="Invalid weekday"):
            ttTimerEveryWeek(day=7)

        with pytest.raises(ValueError, match="Too many time elements"):
            ttTimerEveryHour(time_str="01:02:03")

        with pytest.raises(ValueError, match="Invalid hour"):
            ttTimerEveryDay(hour=24)

        # Verify start() on running timer raises RuntimeError, while stop()/restart() work
        tmr = ttTimerEveryMinute(second=10, name="ctrl_tmr")
        with pytest.raises(RuntimeError, match="already running"):
            tmr.start()
        tmr.stop()
        assert tmr.trigger_at == -1
        tmr.restart()
        assert tmr.trigger_at >= 0
        tmr.remove()

        self.validation_passed = True
        self.log("Validation checks passed", markers=["VAL_OK"])

    def ttse__on_timer(self, parcel: ttTimerParcel):
        pass


class ValidationScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.val = ValidationTonic()


def test_scheduled_timer_validation_and_controls():
    app = ValidationScheduledFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Scheduled Timer Validation")
            .add_step("Verify Validation")
                .expect(tonic="ValTonic", on_log_marker="VAL_OK")
                .on_match(dassert=("validation_passed", True))
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True
    finally:
        app.finish_distilling(reset_framework=True)
```

## `File: testing/craft_timers/test_02_scheduled_expiration.py`
```python
# testing/craft_timers/test_02_scheduled_expiration.py
import calendar as cal
from datetime import date, datetime, timedelta

from TaskTonic import ttFormula, ttTime, ttTimerParcel, ttTimerSingleShot, ttTonic
from TaskTonic.ttCraft import (
    ttTimerEveryDay,
    ttTimerEveryMinute,
    ttTimerEveryMonth,
    ttTimerEveryWeek,
    ttTimerEveryYear,
)


def _wall_dt(trigger_at: float) -> datetime:
    """Converts a Catalyst trigger_at timestamp back to local wall-clock datetime."""
    return datetime.fromtimestamp(trigger_at + ttTime.wall_offset())


# ==============================================================================
# TEST 1: Exact Boundary (No Early Fire) & Stop/Restart Skips Missed Slots
# ==============================================================================
class BoundaryControlTonic(ttTonic):
    def __init__(self):
        super().__init__(name="BoundaryTonic")
        self.hits = []
        self.hit_count = 0

    def ttse__on_start(self):
        self.tmr = ttTimerEveryMinute(second=30, name="half_min")
        # Probe fires 5 seconds BEFORE half_min is due (12:00:25 vs 12:00:30)
        ttTimerSingleShot(seconds=25.0, name="probe_before")
        self.log("Boundary tonic ready", markers=["BOUNDARY_READY"])

    def ttse__on_tmr_probe_before(self, parcel: ttTimerParcel):
        self.log("Before-expiry probe fired", markers=["BEFORE_OK"])

    def ttse__on_tmr_half_min(self, parcel: ttTimerParcel):
        self.hits.append(_wall_dt(parcel.trigger_at))
        self.hit_count = len(self.hits)
        self.log(f"Scheduled hit #{self.hit_count}", markers=[f"HIT_{self.hit_count}"])

    def ttsc__stop_and_arm_probe(self):
        self.tmr.stop()
        # Probe fires 3 minutes later to prove 3 missed occurrences stay silent
        ttTimerSingleShot(seconds=180.0, name="probe_stopped")
        self.log("Timer stopped", markers=["STOPPED"])

    def ttse__on_tmr_probe_stopped(self, parcel: ttTimerParcel):
        self.log("Stopped-window probe fired", markers=["STILL_STOPPED"])

    def ttsc__restart_timer(self):
        self.tmr.restart()
        self.log("Timer restarted", markers=["RESTARTED"])


class BoundaryFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            # "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.ctrl = BoundaryControlTonic()


def test_exact_boundary_no_early_fire_and_stop_restart_skip():
    anchor_dt = datetime(2026, 6, 15, 12, 0, 0)
    app = BoundaryFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Boundary & Stop/Restart Expiration")
            # 1. Jump 25.5s to 12:00:25.5 -> probe_before fires, half_min must NOT have fired yet
            .add_step("Ready -> Jump Before Expiry")
                .expect(tonic="BoundaryTonic", on_log_marker="BOUNDARY_READY")
                .on_match(fast_forward_sec=25.5)
                .end_step()
            # 2. Assert 0 hits before 12:00:30, then jump 6s past 12:00:30
            .add_step("Verify No Early Fire -> Jump Past 12:00:30")
                .expect(tonic="BoundaryTonic", on_log_marker="BEFORE_OK")
                .on_match(
                    dassert=("hit_count", 0),
                    fast_forward_sec=6.0,
                )
                .end_step()
            # 3. Hit #1 fires at 12:00:30 -> stop timer and arm 180s silence probe
            .add_step("Verify Hit #1 -> Stop Timer")
                .expect(tonic="BoundaryTonic", on_log_marker="HIT_1")
                .on_match(
                    dassert=("hit_count", 1),
                    trigger_sparkle=("BoundaryTonic", "ttsc__stop_and_arm_probe", ()),
                )
                .end_step()
            # 4. Jump 181s past 12:01:30, 12:02:30, and 12:03:30 while stopped
            .add_step("Stopped -> Jump 3 Minutes")
                .expect(tonic="BoundaryTonic", on_log_marker="STOPPED")
                .on_match(fast_forward_sec=181.0)
                .end_step()
            # 5. Verify still only 1 hit -> restart timer
            .add_step("Verify Silence While Stopped -> Restart")
                .expect(tonic="BoundaryTonic", on_log_marker="STILL_STOPPED")
                .on_match(
                    dassert=("hit_count", 1),
                    trigger_sparkle=("BoundaryTonic", "ttsc__restart_timer", ()),
                )
                .end_step()
            # 6. Jump 60s to 12:04:32 -> must fire next future slot (12:04:30), not missed ones
            .add_step("Restarted -> Jump To Next Slot")
                .expect(tonic="BoundaryTonic", on_log_marker="RESTARTED")
                .on_match(fast_forward_sec=60.0)
                .end_step()
            .add_step("Verify Hit #2 At Next Future Slot")
                .expect(tonic="BoundaryTonic", on_log_marker="HIT_2")
                .on_match(dassert=("hit_count", 2))
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        assert app.ctrl.hits == [
            datetime(2026, 6, 15, 12, 0, 30),
            datetime(2026, 6, 15, 12, 4, 30),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 2: Step-by-Step DST Spring-Forward (23h Day) & Fall-Back (25h Day)
# ==============================================================================
class DstWatcherTonic(ttTonic):
    def __init__(self):
        super().__init__(name="DstWatcher")
        self.day_hits = []
        self.week_hits = []

    def ttse__on_start(self):
        ttTimerEveryDay(hour=9, minute=0, second=0, name="daily_9am")
        ttTimerEveryWeek(day="sunday", hour=9, minute=0, second=0, name="sunday_9am")
        self.log("DST timers armed", markers=["DST_READY"])

    def ttse__on_tmr_daily_9am(self, parcel: ttTimerParcel):
        self.day_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Daily 9am fired", markers=[f"DAY_{len(self.day_hits)}"])

    def ttse__on_tmr_sunday_9am(self, parcel: ttTimerParcel):
        self.week_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Sunday 9am fired", markers=[f"SUN_{len(self.week_hits)}"])


class DstFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            # "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.watcher = DstWatcherTonic()


def _run_dst_window(start_date: date):
    """
    Steps day-by-day across Saturday -> Sunday (DST transition) -> Monday.
    Verifies exact 09:00:00 local wall-clock firing on all 3 days with zero drift.
    """
    sat = start_date
    sun = start_date + timedelta(days=1)
    mon = start_date + timedelta(days=2)

    t0 = datetime(sat.year, sat.month, sat.day, 8, 59, 0).timestamp()
    t1 = datetime(sat.year, sat.month, sat.day, 9, 1, 0).timestamp()
    t2 = datetime(sun.year, sun.month, sun.day, 9, 1, 0).timestamp()
    t3 = datetime(mon.year, mon.month, mon.day, 9, 1, 0).timestamp()

    app = DstFormula()
    ttTime.set_virtual_epoch(t0)

    try:
        scenario = (
            app.distiller.create_scenario(f"DST Window {sun.isoformat()}")
            .add_step("Start -> Saturday 09:01")
                .expect(tonic="DstWatcher", on_log_marker="DST_READY")
                .on_match(fast_forward_sec=t1 - t0)
                .end_step()
            .add_step("Saturday Fired -> Sunday 09:01 (Across DST)")
                .expect(tonic="DstWatcher", on_log_marker="DAY_1")
                .on_match(fast_forward_sec=t2 - t1)
                .end_step()
            .add_step("Sunday Fired -> Monday 09:01")
                .expect(tonic="DstWatcher", on_log_marker="DAY_2")
                .and_expect(tonic="DstWatcher", on_log_marker="SUN_1")
                .on_match(fast_forward_sec=t3 - t2)
                .end_step()
            .add_step("Monday Fired")
                .expect(tonic="DstWatcher", on_log_marker="DAY_3")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        assert app.watcher.day_hits == [
            datetime(sat.year, sat.month, sat.day, 9, 0, 0),
            datetime(sun.year, sun.month, sun.day, 9, 0, 0),
            datetime(mon.year, mon.month, mon.day, 9, 0, 0),
        ]
        assert app.watcher.week_hits == [
            datetime(sun.year, sun.month, sun.day, 9, 0, 0),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


def test_dst_spring_forward_and_fall_back_wall_clock_accuracy():
    # Europe/Amsterdam 2026 DST dates: Sunday 2026-03-29 (23h) and Sunday 2026-10-25 (25h)
    _run_dst_window(date(2026, 3, 28))
    _run_dst_window(date(2026, 10, 24))


# ==============================================================================
# TEST 3: Full-Year Incremental Fast-Forward (365 Days, Zero Cumulative Drift)
# ==============================================================================
class FullYearTonic(ttTonic):
    def __init__(self):
        super().__init__(name="FullYear")
        self.day_hits = []
        self.week_hits = []
        self.mid_month_hits = []
        self.month_end_hits = []
        self.year_hits = []

    def ttse__on_start(self):
        ttTimerEveryDay(hour=6, minute=0, second=0, name="daily_6am")
        ttTimerEveryWeek(day="monday", hour=6, minute=0, second=0, name="monday_6am")
        ttTimerEveryMonth(day=15, hour=6, minute=0, second=0, name="mid_month")
        ttTimerEveryMonth(day=-1, hour=23, minute=59, second=0, name="month_end")
        ttTimerEveryYear(month="july", day=1, hour=12, minute=0, second=0, name="mid_year")
        self.log("Full year timers armed", markers=["YEAR_READY"])

    def ttse__on_tmr_daily_6am(self, parcel: ttTimerParcel):
        self.day_hits.append(_wall_dt(parcel.trigger_at))

    def ttse__on_tmr_monday_6am(self, parcel: ttTimerParcel):
        self.week_hits.append(_wall_dt(parcel.trigger_at))

    def ttse__on_tmr_mid_month(self, parcel: ttTimerParcel):
        self.mid_month_hits.append(_wall_dt(parcel.trigger_at))

    def ttse__on_tmr_month_end(self, parcel: ttTimerParcel):
        self.month_end_hits.append(_wall_dt(parcel.trigger_at))
        self.log(
            f"Month {len(self.month_end_hits)} ended",
            markers=[f"MEND_{len(self.month_end_hits)}"],
        )

    def ttse__on_tmr_mid_year(self, parcel: ttTimerParcel):
        self.year_hits.append(_wall_dt(parcel.trigger_at))


class FullYearFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            # "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.yr = FullYearTonic()


def test_full_year_incremental_fast_forward_zero_drift():
    """
    Steps incrementally through all 12 months of 2026 (365 days across both DST changes).
    Verifies exact trigger counts and timestamps with zero cumulative drift.
    """
    year = 2026
    prev_ts = datetime(year, 1, 1, 0, 0, 0).timestamp()
    app = FullYearFormula()
    ttTime.set_virtual_epoch(prev_ts)

    try:
        scenario = app.distiller.create_scenario("Full Year 2026 Incremental Expiration")

        for month in range(1, 13):
            last_day = cal.monthrange(year, month)[1]
            target_ts = datetime(year, month, last_day, 23, 59, 30).timestamp()
            delta_sec = target_ts - prev_ts
            prev_ts = target_ts

            prev_marker = "YEAR_READY" if month == 1 else f"MEND_{month - 1}"
            scenario.add_step(f"Advance Through Month {month:02d}").expect(
                tonic="FullYear",
                on_log_marker=prev_marker,
            ).on_match(
                fast_forward_sec=delta_sec,
            ).end_step()

        scenario.add_step("Verify Final Month 12 End").expect(
            tonic="FullYear",
            on_log_marker="MEND_12",
        ).end_step()

        trace = scenario.execute(timeout_sec=4.0)
        assert trace.result() is True

        # 365 exact daily hits at 06:00:00 (Jan 1 .. Dec 31)
        expected_days = [
            datetime(year, 1, 1, 6, 0, 0) + timedelta(days=offset)
            for offset in range(365)
        ]
        assert app.yr.day_hits == expected_days

        # 52 Mondays in 2026 (Jan 5 .. Dec 28) all at 06:00:00
        expected_mondays = [dt for dt in expected_days if dt.weekday() == 0]
        assert len(expected_mondays) == 52
        assert app.yr.week_hits == expected_mondays

        # 12 mid-month hits on the 15th at 06:00:00
        assert app.yr.mid_month_hits == [
            datetime(year, m, 15, 6, 0, 0) for m in range(1, 13)
        ]

        # 12 month-end hits on exact last calendar day at 23:59:00
        assert app.yr.month_end_hits == [
            datetime(year, m, cal.monthrange(year, m)[1], 23, 59, 0)
            for m in range(1, 13)
        ]

        # 1 yearly hit on July 1 at 12:00:00
        assert app.yr.year_hits == [datetime(year, 7, 1, 12, 0, 0)]
    finally:
        app.finish_distilling(reset_framework=True)
```

## `File: testing/craft_ui/test_pyside_ui.py`
```python
# tests/test_pyside_ui.py
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
import pytest
import shiboken6

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst, ttPysideTonic


# =============================================================================
# Shared Test UI Tonics
# =============================================================================
class SpecialButtonTonic(ttPysideTonic):
    expected_view_type = QAbstractButton

    class View(QPushButton):
        def __init__(self, parent=None, text="Go"):
            super().__init__(text, parent)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.click_count = 0
        self.finishing_view_alive = None

    def ttse__on_start(self):
        self.to_state("ready")

    def ttqt_ready__clicked(self):
        self.click_count += 1
        self.view.setText("Cooling")
        self.to_state("cooldown")
        ttTimerSingleShot(seconds=1.0, name="reset")

    def ttse_cooldown__on_tmr_reset(self):
        self.view.setText("Go")
        self.to_state("ready")

    def ttse__on_finishing(self):
        self.finishing_view_alive = self.view_alive


class JobPanelTonic(ttPysideTonic):
    expected_widgets = {"lbl_status": QLabel}

    class View(QFrame):
        def __init__(self, parent=None):
            super().__init__(parent)
            layout = QVBoxLayout(self)
            self.lbl_status = QLabel("Idle", self)
            self.btn_go = SpecialButtonTonic.get_view(self, text="Go", name="BtnGo")
            layout.addWidget(self.lbl_status)
            layout.addWidget(self.btn_go)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.btn_tonic = None
        self.finishing_view_alive = None

    def ttse__on_start(self):
        self.to_state("idle")
        self.btn_tonic = self.tonic_of(self.view.btn_go)

    def ttsc__set_status(self, text: str):
        self.view.lbl_status.setText(text)
        self.log(f"Status: {text}", markers=["STATUS_SET"])

    def ttse__on_finishing(self):
        self.finishing_view_alive = self.view_alive


class MainWindowTonic(ttPysideTonic):
    class View(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("PySide Test Window")
            central = QWidget(self)
            layout = QVBoxLayout(central)

            self.job_panel = JobPanelTonic.get_view(central, name="JobPanel")
            self.btn_quit = QPushButton("Quit", central)

            layout.addWidget(self.job_panel)
            layout.addWidget(self.btn_quit)
            self.setCentralWidget(central)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.close_blocked_count = 0

    def ttse__on_start(self):
        self.to_state("clean")

    def ttsc__mark_dirty(self):
        self.to_state("dirty")

    def ttsc__mark_clean(self):
        self.to_state("clean")

    def ttse_dirty__on_close_event(self):
        self.close_blocked_count += 1
        self.log("Close blocked while dirty", markers=["CLOSE_BLOCKED"])

    def ttqt__btn_quit__clicked(self):
        self.finish()


class BaseUiTestFormula(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }


# =============================================================================
# 1. Hierarchy, Automatic Base Tree, Signal Routing & Virtual Time
# =============================================================================
def test_hierarchy_signals_and_virtual_time():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("UI Hierarchy & Virtual Time")
            .add_step("Button Ready -> Click")
                .expect(tonic="BtnGo", on_state="ready")
                .on_match(
                    dassert=[
                        ("view.text()", "Go"),
                        ("click_count", 0),
                    ],
                    callback=lambda ctx: ctx.view.click(),
                )
                .end_step()
            .add_step("Button Enters Cooldown -> Click Ignored -> Jump 1s")
                .expect(tonic="BtnGo", on_state="cooldown")
                .on_match(
                    dassert=[
                        ("click_count", 1),
                        ("view.text()", "Cooling"),
                    ],
                    callback=lambda ctx: ctx.view.click(),
                    fast_forward_sec=1.0,
                )
                .end_step()
            .add_step("Button Returns to Ready")
                .expect(tonic="BtnGo", on_state="ready")
                .on_match(
                    dassert=[
                        ("click_count", 1),
                        ("view.text()", "Go"),
                    ],
                    yield_to_test=True,
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Verify automatic 3-level ttLedger topology
        main_win = app.ledger.get_tonic_by_name("MainWin")
        job_panel = app.ledger.get_tonic_by_name("JobPanel")
        btn_go = app.ledger.get_tonic_by_name("BtnGo")

        assert app.ledger.base_map[main_win.id] == app.id
        assert app.ledger.base_map[job_panel.id] == main_win.id
        assert app.ledger.base_map[btn_go.id] == job_panel.id
        assert job_panel.btn_tonic is btn_go
        assert main_win.tonic_of(main_win.view.job_panel) is job_panel
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 2. Fail-Fast View Validation & Alternative View Support
# =============================================================================
def test_validate_view_fail_fast_and_alternative_view():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            pass

    app = AppFormula.brew()
    try:
        # Wrong expected_view_type
        with pytest.raises(TypeError, match="expects view of type"):
            SpecialButtonTonic.get_view(view=QLabel("Not a button"), name="BadBtn")

        # Missing expected_widgets
        with pytest.raises(RuntimeError, match="missing required child widget 'lbl_status'"):
            JobPanelTonic.get_view(view=QFrame(), name="BadPanel")

        # Missing ttqt__ widget
        class BadSignalTonic(ttPysideTonic):
            class View(QWidget):
                pass

            def ttqt__missing_btn__clicked(self):
                pass

        with pytest.raises(RuntimeError, match="Widget 'missing_btn' not found"):
            BadSignalTonic.get_view(name="BadSig")

        # Missing signal on widget
        class WrongSignalTonic(ttPysideTonic):
            class View(QWidget):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.lbl = QLabel("Hi", self)

            def ttqt__lbl__clicked(self):
                pass

        with pytest.raises(RuntimeError, match="Signal 'clicked' not found"):
            WrongSignalTonic.get_view(name="WrongSig")

        # Valid alternative view class
        class CompactJobView(QFrame):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.lbl_status = QLabel("Compact", self)

        alt_widget = JobPanelTonic.get_view(view=CompactJobView, name="CompactPanel")
        assert isinstance(alt_widget, CompactJobView)
        assert alt_widget.objectName() == "CompactPanel"

        # Duplicate blueprint attachment blocked
        with pytest.raises(RuntimeError, match="already has a pending"):
            JobPanelTonic.get_view(view=alt_widget, name="Duplicate")

        alt_widget.deleteLater()
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 3. ttPlacebo Substitution of a Child UI Tonic
# =============================================================================
def test_placebo_substitutes_child_ui_tonic():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.distiller.substitute(JobPanelTonic, name="MockPanel")
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Placebo Child UI")
            .add_step("MainWin Ready -> Send Command to MockPanel")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(
                    trigger_sparkle=("MockPanel", "ttsc__set_status", ("Updated",)),
                )
                .end_step()
            .add_step("MockPanel Intercepts Command")
                .expect(tonic="MockPanel", on_sparkle="ttsc__set_status")
                .on_match(yield_to_test=True)
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        main_win = app.ledger.get_tonic_by_name("MainWin")
        mock_panel = app.ledger.get_tonic_by_name("MockPanel")
        assert main_win.tonic_of(main_win.view.job_panel) is mock_panel
        assert len(mock_panel.recorded_calls) == 1
        # BtnGo inside the substituted panel was never hydrated
        assert app.ledger.get_tonic_by_name("BtnGo") is None
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 4. Close Event Interception & Safe Dual-Tree Teardown
# =============================================================================
def test_close_interception_and_safe_parent_teardown():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Close Event & Parent Cascade")
            .add_step("Start Clean -> Mark Dirty")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(trigger_sparkle=("MainWin", "ttsc__mark_dirty", ()))
                .end_step()
            .add_step("Dirty -> Attempt Window Close")
                .expect(tonic="MainWin", on_state="dirty")
                .on_match(callback=lambda ctx: ctx.view.close())
                .end_step()
            .add_step("Close Blocked -> Mark Clean")
                .expect(tonic="MainWin", on_log_marker="CLOSE_BLOCKED")
                .on_match(
                    dassert=("close_blocked_count", 1),
                    trigger_sparkle=("MainWin", "ttsc__mark_clean", ()),
                )
                .end_step()
            .add_step("Clean -> Click Quit Button")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(callback=lambda ctx: ctx.view.btn_quit.click())
                .end_step()
            .add_step("All UI Tonics Finish Cleanly")
                .expect(tonic="BtnGo", on_sparkle="ttse__on_finished")
                .and_expect(tonic="JobPanel", on_sparkle="ttse__on_finished")
                .and_expect(tonic="MainWin", on_sparkle="ttse__on_finished")
                .end_step()
        )

        # Capture references before teardown completes
        job_panel_ref = []
        btn_go_ref = []
        scenario.add_trigger("Capture Refs", once=True).expect(
            tonic="BtnGo",
            on_state="ready",
        ).on_match(
            callback=lambda ctx: (
                job_panel_ref.append(ctx.get_tonic("JobPanel")),
                btn_go_ref.append(ctx.tonic),
            ),
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Both child Tonics still had a valid C++ view during their ttse__on_finishing()
        assert job_panel_ref[0].finishing_view_alive is True
        assert btn_go_ref[0].finishing_view_alive is True

        # Flush deferred deletes and verify C++ objects were cleanly released
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert not shiboken6.isValid(job_panel_ref[0].view)
        assert not shiboken6.isValid(btn_go_ref[0].view)
    finally:
        app.finish_distilling(reset_framework=True)


def test_external_qt_destroy_and_dynamic_activate_view():
    class DynamicHostTonic(ttPysideTonic):
        class View(QWidget):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.layout_box = QVBoxLayout(self)

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.card_view = None
            self.card_tonic = None

        def ttse__on_start(self):
            self.to_state("ready")

        def ttsc__add_dynamic_button(self):
            self.card_view = SpecialButtonTonic.get_view(
                self.view,
                text="Dynamic",
                name="DynBtn",
                owns_view=True,
            )
            self.view.layout_box.addWidget(self.card_view)
            self.card_tonic = self.activate_view(self.card_view)

        def ttsc__destroy_qt_child_externally(self):
            # Simulate pure Qt deleting a widget out from under its Tonic
            self.card_view.setParent(None)
            self.card_view.deleteLater()

    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.host = DynamicHostTonic(name="Host", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Dynamic Activation & External Qt Destroy")
            .add_step("Host Ready -> Add Dynamic Button")
                .expect(tonic="Host", on_state="ready")
                .on_match(trigger_sparkle=("Host", "ttsc__add_dynamic_button", ()))
                .end_step()
            .add_step("Dynamic Button Ready -> Destroy Externally")
                .expect(tonic="DynBtn", on_state="ready")
                .on_match(
                    dassert=("view.text()", "Dynamic"),
                    trigger_sparkle=("Host", "ttsc__destroy_qt_child_externally", ()),
                )
                .end_step()
            .add_step("Dynamic Button Finishes After Qt Destroy")
                .expect(tonic="DynBtn", on_sparkle="ttse__on_finished")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 5. Cross-Catalyst Background Worker -> UI Catalyst (Sparkle + ttStoreWatch)
# =============================================================================
def test_background_catalyst_updates_ui_thread_safely():
    class BgWorker(ttTonic):
        _tt_flavor = {
            "catalyst": {
                "name": "BgWorkerCatalyst",
                "shutdown_mode": ttShutdownMode.DEPLETING,
            },
        }

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.store = ttStore("telemetry")

        def ttsc__produce(self, count: int):
            for idx in range(1, count + 1):
                self.store["sensor/value"] = idx
            if self._tt_parent is not None:
                self._tt_parent.ttse__on_worker_done(count)

    class DashboardTonic(ttPysideTonic):
        class View(QWidget):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.lbl_val = QLabel("0", self)

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.store = ttStore("telemetry")
            self.received_values = []
            self.worker = None

        def ttse__on_start(self):
            ttStoreWatch(self.store.at("sensor/value"), name="sensor_val")
            self.worker = BgWorker(name="Worker")
            self.to_state("listening")

        def ttse__on_store_sensor_val(self, parcel: ttStoreParcel):
            self.received_values.append(parcel.val)
            self.view.lbl_val.setText(str(parcel.val))

        def ttse__on_worker_done(self, final_count: int):
            self.log(
                f"Worker finished {final_count}",
                markers=["DONE"],
                probes={"final": final_count},
            )
            self.to_state("done")

    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.dash = DashboardTonic(name="Dash", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Background Catalyst -> PySide UI")
            .add_step("Dashboard Listening -> Start Worker")
                .expect(tonic="Dash", on_state="listening")
                .on_match(trigger_sparkle=("Worker", "ttsc__produce", (25,)))
                .end_step()
            .add_step("Dashboard Receives All Updates on UI Thread")
                .expect(tonic="Dash", on_state="done")
                .on_match(
                    dassert=[
                        ("view.lbl_val.text()", "25"),
                        ("received_values[-1]", 25),
                    ],
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=3.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)
```

## `File: testing/craft_ui/test_tkinter_ui.py`
```python
# testing/craft_ui/test_tkinter_ui.py
import tkinter as tk
from tkinter import ttk

import pytest

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttTkInter import ttTkinterCatalyst, ttTkinterTonic


# =============================================================================
# Shared Test UI Tonics
# =============================================================================
class SpecialButtonTonic(ttTkinterTonic):
    expected_view_type = (tk.Button, ttk.Button)

    class View(tk.Button):
        def __init__(self, parent=None, text="Go"):
            super().__init__(parent, text=text)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.click_count = 0
        self.finishing_view_alive = None

    def ttse__on_start(self):
        self.to_state("ready")

    def tttk_ready__clicked(self):
        self.click_count += 1
        self.view.configure(text="Cooling")
        self.to_state("cooldown")
        ttTimerSingleShot(seconds=1.0, name="reset")

    def ttse_cooldown__on_tmr_reset(self):
        self.view.configure(text="Go")
        self.to_state("ready")

    def ttse__on_finishing(self):
        self.finishing_view_alive = self.view_alive


class JobPanelTonic(ttTkinterTonic):
    expected_widgets = {"lbl_status": tk.Label}

    class View(tk.Frame):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.lbl_status = tk.Label(self, text="Idle")
            self.lbl_status.pack()
            self.btn_go = SpecialButtonTonic.get_view(self, text="Go", name="BtnGo")
            self.btn_go.pack()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.btn_tonic = None
        self.finishing_view_alive = None

    def ttse__on_start(self):
        self.to_state("idle")
        self.btn_tonic = self.tonic_of(self.view.btn_go)

    def ttsc__set_status(self, text: str):
        self.view.lbl_status.configure(text=text)
        self.log(f"Status: {text}", markers=["STATUS_SET"])

    def ttse__on_finishing(self):
        self.finishing_view_alive = self.view_alive


class MainWindowTonic(ttTkinterTonic):
    class View(tk.Toplevel):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.withdraw()
            self.title("Tkinter Test Window")

            central = tk.Frame(self)
            central.pack(fill="both", expand=True)

            self.job_panel = JobPanelTonic.get_view(central, name="JobPanel")
            self.job_panel.pack()

            self.btn_quit = tk.Button(central, text="Quit")
            self.btn_quit.pack()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.close_blocked_count = 0

    def ttse__on_start(self):
        self.to_state("clean")

    def ttsc__mark_dirty(self):
        self.to_state("dirty")

    def ttsc__mark_clean(self):
        self.to_state("clean")

    def ttse_dirty__on_close_event(self):
        self.close_blocked_count += 1
        self.log("Close blocked while dirty", markers=["CLOSE_BLOCKED"])

    def tttk__btn_quit__command(self):
        self.finish()


class BaseTkTestFormula(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttTkinterCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }


# =============================================================================
# 1. Hierarchy, Automatic Base Tree, Command Routing & Virtual Time
# =============================================================================
def test_hierarchy_signals_and_virtual_time():
    class AppFormula(BaseTkTestFormula):
        def creating_starting_tonics(self):
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Tk UI Hierarchy & Virtual Time")
            .add_step("Button Ready -> Invoke")
                .expect(tonic="BtnGo", on_state="ready")
                .on_match(
                    dassert=[
                        ("view[text]", "Go"),
                        ("click_count", 0),
                    ],
                    callback=lambda ctx: ctx.view.invoke(),
                )
                .end_step()
            .add_step("Button Enters Cooldown -> Click Ignored -> Jump 1s")
                .expect(tonic="BtnGo", on_state="cooldown")
                .on_match(
                    dassert=[
                        ("click_count", 1),
                        ("view[text]", "Cooling"),
                    ],
                    callback=lambda ctx: ctx.view.invoke(),
                    fast_forward_sec=1.0,
                )
                .end_step()
            .add_step("Button Returns to Ready")
                .expect(tonic="BtnGo", on_state="ready")
                .on_match(
                    dassert=[
                        ("click_count", 1),
                        ("view[text]", "Go"),
                    ],
                    yield_to_test=True,
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        main_win = app.ledger.get_tonic_by_name("MainWin")
        job_panel = app.ledger.get_tonic_by_name("JobPanel")
        btn_go = app.ledger.get_tonic_by_name("BtnGo")

        assert app.ledger.base_map[main_win.id] == app.id
        assert app.ledger.base_map[job_panel.id] == main_win.id
        assert app.ledger.base_map[btn_go.id] == job_panel.id
        assert job_panel.btn_tonic is btn_go
        assert main_win.tonic_of(main_win.view.job_panel) is job_panel
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 2. Fail-Fast View Validation & Alternative View Support
# =============================================================================
def test_validate_view_fail_fast_and_alternative_view():
    class AppFormula(BaseTkTestFormula):
        def creating_starting_tonics(self):
            pass

    app = AppFormula.brew()
    try:
        root = app.catalyst.tk_root

        # Wrong expected_view_type
        wrong_lbl = tk.Label(root, text="Not a button")
        with pytest.raises(TypeError, match="expects view of type"):
            SpecialButtonTonic.get_view(view=wrong_lbl, name="BadBtn")
        wrong_lbl.destroy()

        # Missing expected_widgets
        empty_frame = tk.Frame(root)
        with pytest.raises(RuntimeError, match="missing required child widget 'lbl_status'"):
            JobPanelTonic.get_view(view=empty_frame, name="BadPanel")
        empty_frame.destroy()

        # Missing tttk__ widget
        class BadWidgetTonic(ttTkinterTonic):
            class View(tk.Frame):
                pass

            def tttk__missing_btn__command(self):
                pass

        with pytest.raises(RuntimeError, match="Widget 'missing_btn' not found"):
            BadWidgetTonic.get_view(root, name="BadSig")

        # Widget does not support 'command'
        class NoCommandTonic(ttTkinterTonic):
            class View(tk.Frame):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.lbl = tk.Label(self, text="Hi")

            def tttk__lbl__command(self):
                pass

        with pytest.raises(RuntimeError, match="does not support 'command'"):
            NoCommandTonic.get_view(root, name="NoCmd")

        # Invalid Tk event sequence
        class BadEventTonic(ttTkinterTonic):
            class View(tk.Frame):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.lbl = tk.Label(self, text="Hi")

            def tttk__lbl__NotARealTkEvent(self, event):
                pass

        with pytest.raises(RuntimeError, match="Invalid Tkinter event"):
            BadEventTonic.get_view(root, name="BadEvent")

        # Valid alternative view class
        class CompactJobView(tk.Frame):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.lbl_status = tk.Label(self, text="Compact")

        alt_widget = JobPanelTonic.get_view(root, view=CompactJobView, name="CompactPanel")
        assert isinstance(alt_widget, CompactJobView)

        # Duplicate blueprint attachment blocked
        with pytest.raises(RuntimeError, match="already has a pending"):
            JobPanelTonic.get_view(view=alt_widget, name="Duplicate")

        alt_widget.destroy()
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 3. ttPlacebo Substitution of a Child UI Tonic
# =============================================================================
def test_placebo_substitutes_child_ui_tonic():
    class AppFormula(BaseTkTestFormula):
        def creating_starting_tonics(self):
            self.distiller.substitute(JobPanelTonic, name="MockPanel")
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Placebo Child Tk UI")
            .add_step("MainWin Ready -> Send Command to MockPanel")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(
                    trigger_sparkle=("MockPanel", "ttsc__set_status", ("Updated",)),
                )
                .end_step()
            .add_step("MockPanel Intercepts Command")
                .expect(tonic="MockPanel", on_sparkle="ttsc__set_status")
                .on_match(yield_to_test=True)
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        main_win = app.ledger.get_tonic_by_name("MainWin")
        mock_panel = app.ledger.get_tonic_by_name("MockPanel")
        assert main_win.tonic_of(main_win.view.job_panel) is mock_panel
        assert len(mock_panel.recorded_calls) == 1
        assert app.ledger.get_tonic_by_name("BtnGo") is None
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 4. Close Event Interception & Safe Deferred Parent Teardown
# =============================================================================
def test_close_interception_and_safe_parent_teardown():
    class AppFormula(BaseTkTestFormula):
        def creating_starting_tonics(self):
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Tk Close Event & Parent Cascade")
            .add_step("Start Clean -> Mark Dirty")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(trigger_sparkle=("MainWin", "ttsc__mark_dirty", ()))
                .end_step()
            .add_step("Dirty -> Attempt Window Close")
                .expect(tonic="MainWin", on_state="dirty")
                .on_match(callback=lambda ctx: ctx.tonic.request_close())
                .end_step()
            .add_step("Close Blocked -> Mark Clean")
                .expect(tonic="MainWin", on_log_marker="CLOSE_BLOCKED")
                .on_match(
                    dassert=("close_blocked_count", 1),
                    trigger_sparkle=("MainWin", "ttsc__mark_clean", ()),
                )
                .end_step()
            .add_step("Clean -> Click Quit Button")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(callback=lambda ctx: ctx.view.btn_quit.invoke())
                .end_step()
            .add_step("All UI Tonics Finish Cleanly")
                .expect(tonic="BtnGo", on_sparkle="ttse__on_finished")
                .and_expect(tonic="JobPanel", on_sparkle="ttse__on_finished")
                .and_expect(tonic="MainWin", on_sparkle="ttse__on_finished")
                .end_step()
        )

        main_win_ref = []
        job_panel_ref = []
        btn_go_ref = []
        scenario.add_trigger("Capture Refs", once=True).expect(
            tonic="BtnGo",
            on_state="ready",
        ).on_match(
            callback=lambda ctx: (
                main_win_ref.append(ctx.get_tonic("MainWin")),
                job_panel_ref.append(ctx.get_tonic("JobPanel")),
                btn_go_ref.append(ctx.tonic),
            ),
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Deferred parent destroy kept child Tk views alive throughout their on_finishing()
        assert job_panel_ref[0].finishing_view_alive is True
        assert btn_go_ref[0].finishing_view_alive is True

        # Once all children finished, MainWin destroyed its Toplevel cleanly
        assert main_win_ref[0].view_alive is False
        assert job_panel_ref[0].view_alive is False
        assert btn_go_ref[0].view_alive is False
    finally:
        app.finish_distilling(reset_framework=True)


def test_external_tk_destroy_and_dynamic_activate_view():
    class DynamicHostTonic(ttTkinterTonic):
        class View(tk.Frame):
            def __init__(self, parent=None):
                super().__init__(parent)

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.card_view = None
            self.card_tonic = None

        def ttse__on_start(self):
            self.to_state("ready")

        def ttsc__add_dynamic_button(self):
            self.card_view = SpecialButtonTonic.get_view(
                self.view,
                text="Dynamic",
                name="DynBtn",
                owns_view=True,
            )
            self.card_view.pack()
            self.card_tonic = self.activate_view(self.card_view)

        def ttsc__destroy_tk_child_externally(self):
            # Simulate pure Tkinter deleting a widget out from under its Tonic
            self.card_view.destroy()

    class AppFormula(BaseTkTestFormula):
        def creating_starting_tonics(self):
            self.host = DynamicHostTonic(name="Host", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Tk Dynamic Activation & External Destroy")
            .add_step("Host Ready -> Add Dynamic Button")
                .expect(tonic="Host", on_state="ready")
                .on_match(trigger_sparkle=("Host", "ttsc__add_dynamic_button", ()))
                .end_step()
            .add_step("Dynamic Button Ready -> Destroy Externally")
                .expect(tonic="DynBtn", on_state="ready")
                .on_match(
                    dassert=("view[text]", "Dynamic"),
                    trigger_sparkle=("Host", "ttsc__destroy_tk_child_externally", ()),
                )
                .end_step()
            .add_step("Dynamic Button Finishes After Tk Destroy")
                .expect(tonic="DynBtn", on_sparkle="ttse__on_finished")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 5. Cross-Catalyst Background Worker -> UI Catalyst (Sparkle + ttStoreWatch)
# =============================================================================
def test_background_catalyst_updates_ui_thread_safely():
    class BgWorker(ttTonic):
        _tt_flavor = {
            "catalyst": {
                "name": "BgWorkerCatalyst",
                "shutdown_mode": ttShutdownMode.DEPLETING,
            },
        }

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.store = ttStore("telemetry")

        def ttsc__produce(self, count: int):
            for idx in range(1, count + 1):
                self.store["sensor/value"] = idx
            if self._tt_parent is not None:
                self._tt_parent.ttse__on_worker_done(count)

    class DashboardTonic(ttTkinterTonic):
        class View(tk.Frame):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.var_val = tk.StringVar(self, value="0")
                self.lbl_val = tk.Label(self, textvariable=self.var_val)
                self.lbl_val.pack()

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.store = ttStore("telemetry")
            self.received_values = []
            self.var_writes = []
            self.worker = None

        def ttse__on_start(self):
            ttStoreWatch(self.store.at("sensor/value"), name="sensor_val")
            self.worker = BgWorker(name="Worker")
            self.to_state("listening")

        def tttk__var_val__write(self, new_text: str):
            self.var_writes.append(new_text)

        def ttse__on_store_sensor_val(self, parcel: ttStoreParcel):
            self.received_values.append(parcel.val)
            self.view.var_val.set(str(parcel.val))

        def ttse__on_worker_done(self, final_count: int):
            self.log(
                f"Worker finished {final_count}",
                markers=["DONE"],
                probes={"final": final_count},
            )
            self.to_state("done")

    class AppFormula(BaseTkTestFormula):
        def creating_starting_tonics(self):
            self.dash = DashboardTonic(name="Dash", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Background Catalyst -> Tkinter UI")
            .add_step("Dashboard Listening -> Start Worker")
                .expect(tonic="Dash", on_state="listening")
                .on_match(trigger_sparkle=("Worker", "ttsc__produce", (25,)))
                .end_step()
            .add_step("Dashboard Receives All Updates on UI Thread")
                .expect(tonic="Dash", on_state="done")
                .on_match(
                    dassert=[
                        ("view.var_val.get()", "25"),
                        ("received_values[-1]", 25),
                    ],
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=3.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)

```

## `File: testing/test_ttConnect/test_end-to-end.py`
```python
# =================================================================================================
# Test 4: End-to-End Network Stack Test (test_end-to-end.py)
# =================================================================================================
import socket
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttTcpServer import ttTcpServer
from TaskTonic.ttTonicStore.ttConnect.ttHttpClient import ttHttpGet, ttHttpPost


def get_free_port():
    """
    Dynamically allocates a free port from the OS to prevent 'Address in use' CI/CD errors.
    Binds strictly to localhost to match the E2E setup.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class E2EServer(ttTcpServer):
    def __init__(self, port, **kwargs):
        super().__init__(host='127.0.0.1', port=port, parser='http', **kwargs)

        self._simple_path_router = {
            'GET': {'/api/data': 'ttse__on_http_get_data'},
            'POST': {'/api/data': 'ttse__on_http_post_data'}
        }

        self.get_hit = 0
        self.post_hit = 0
        self.post_data = b""

    def ttse__on_http_get_data(self, session, path, headers):
        self.get_hit += 1
        session.ttsc__send(b"Hello GET")

    def ttse__on_http_post_data(self, session, path, headers, data):
        self.post_hit += 1
        self.post_data = data
        session.ttsc__send(b"Hello POST")


class E2EClient(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.get_result = None
        self.post_result = None
        self.active_client = None

    def ttsc__start_get(self):
        self.active_client = ttHttpGet(
            host='127.0.0.1',
            port=self.port,
            path='/api/data',
            name='get_test'
        )

    def ttse__on_get_test_result(self, client, result, status, data):
        self.get_result = data

    def ttsc__start_post(self):
        self.active_client = ttHttpPost(
            host='127.0.0.1',
            port=self.port,
            path='/api/data',
            payload='{"key": "value"}',
            name='post_test'
        )

    def ttse__on_post_test_result(self, client, result, status, data):
        self.post_result = data


class E2ETestFormula(ttDistillerFormula):
    def __init__(self):
        self.test_port = get_free_port()
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.server = E2EServer(port=self.test_port, name="TestServer")
        self.client = E2EClient(port=self.test_port, name="TestClient")


def test_end_to_end_http_communication():
    """
    Tests the complete L0 to L4 stack by spinning up a real server and client
    in the same Distiller environment.
    """
    app = E2ETestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    # Allow the server a fraction of a second to bind its listener socket
    dist.sparkle(timeout=0.5)

    # ==========================================
    # PHASE 1: HTTP GET E2E
    # ==========================================
    app.client.ttsc__start_get()

    # Timeout increased to 5.0s to allow for real OS TCP handshakes and potential retries
    contract_get = {
        'timeout': 5.0,
        'tonics': {
            'TestClient': {
                'probes': ['get_result'],
                'stop_on_probe': {'get_result': b"Hello GET"}
            }
        }
    }

    dist.sparkle(contract=contract_get)

    assert app.server.get_hit == 1
    assert app.client.get_result == b"Hello GET"
    print("E2E HTTP GET flow passed.")

    # ==========================================
    # PHASE 2: HTTP POST E2E
    # ==========================================
    app.client.ttsc__start_post()

    contract_post = {
        'timeout': 5.0,
        'tonics': {
            'TestClient': {
                'probes': ['post_result'],
                'stop_on_probe': {'post_result': b"Hello POST"}
            }
        }
    }

    dist.sparkle(contract=contract_post)

    assert app.server.post_hit == 1
    assert app.server.post_data == b'{"key": "value"}'
    assert app.client.post_result == b"Hello POST"
    print("E2E HTTP POST flow passed.")

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_end_to_end_http_communication()


```

## `File: testing/test_ttConnect/test_http_L2_L3_integration.py`
```python
# =================================================================================================
# Test 1: L1-L4 Integration Test (test_http_L2_L3_integration.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol import ttL3HttpProtocol


class MockL1Socket(ttTonic):
    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_bytes = bytearray()

    def simulate_incoming_network_data(self, raw_bytes):
        if self.base is not None:
            if hasattr(self.base, 'ttse__on_socket_data'):
                self.base.ttse__on_socket_data(raw_bytes)

    def ttsc__send(self, data):
        self.sent_bytes.extend(data)


class L4IntegrationServer(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_count = 0
        self.post_count = 0
        self.post_body = b""

        conn_config = {
            'role': 'server',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 8080
        }

        self.l3_protocol = ttL3HttpProtocol(connection=conn_config, name="Integration_L3")
        self.l3_protocol.socket_timeout = (0.5, 0.5)

    def ttse__on_http_req(self, method, path, headers, body):
        if method == 'GET':
            self.response_count += 1
            self.l3_protocol.ttsc_http__send(b"Integration Hello")

        if method == 'POST':
            self.post_count += 1
            self.post_body = body
            self.l3_protocol.ttsc_http__send(b"Post Received")

    def ttse__ws_connected(self, path):
        pass

    def ttse__ws_disconnected(self, path):
        pass

    def ttse__ws_rcv_data(self, path, data):
        pass


class IntegrationTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.l4_server = L4IntegrationServer(name="L4Server")


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_l2_l3_integration_http_get_flow():
    app = IntegrationTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    l2_parser = app.l4_server.l3_protocol.parser
    l1_socket = l2_parser.socket

    raw_http_request = b"GET /api/hello HTTP/1.1\r\nHost: localhost\r\n\r\n"
    l1_socket.simulate_incoming_network_data(raw_http_request)

    contract_get = {
        'timeout': 1.0,
        'tonics': {
            'L4Server': {
                'probes': ['response_count'],
                'stop_on_probe': {'response_count': 1}
            }
        }
    }

    dist.sparkle(contract=contract_get)

    assert app.l4_server.response_count == 1
    print("Integration HTTP GET flow passed.")
    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_l2_l3_integration_http_post_flow():
    app = IntegrationTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    l2_parser = app.l4_server.l3_protocol.parser
    l1_socket = l2_parser.socket

    payload = b'{"user": "test"}'
    length = len(payload)

    raw_http_request = (
                           f"POST /api/data HTTP/1.1\r\n"
                           f"Host: localhost\r\n"
                           f"Content-Length: {length}\r\n\r\n"
                       ).encode('utf-8') + payload

    l1_socket.simulate_incoming_network_data(raw_http_request)

    contract_post = {
        'timeout': 1.0,
        'tonics': {
            'L4Server': {
                'probes': ['post_count'],
                'stop_on_probe': {'post_count': 1}
            }
        }
    }

    dist.sparkle(contract=contract_post)

    assert app.l4_server.post_count == 1
    assert app.l4_server.post_body == payload
    print("Integration HTTP POST flow passed.")
    dist.teardown_test_environment()


if __name__ == "__main__":
    test_l2_l3_integration_http_get_flow()
    test_l2_l3_integration_http_post_flow()

```

## `File: testing/test_ttConnect/test_ttHttpClient.py`
```python
# =================================================================================================
# Test 6: L4 HTTP Client API Test (test_ttHttpClient.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttHttpClient import ttHttpGet


class MockL3ClientProtocol(ttTonic):
    """Mocks the L3 protocol to isolate the user-facing L4 HTTP clients."""

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.get_requests = []

    def ttsc__send_get_request(self, path, extra_headers=None):
        self.get_requests.append(path)
        # Directly simulate a successful HTTP 200 response back to the L4 Client
        self.base.ttse__on_http_response(200, {}, b"Mock Data")


class MockCallerApp(ttTonic):
    """Simulates a user application starting an HTTP GET request."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.result_status = 0
        self.result_data = None
        self.client = None

    def ttse__on_start(self):
        # By instantiating ttHttpGet inside a sparkle of this tonic,
        # TaskTonic automatically assigns MockCallerApp as its base.
        self.client = ttHttpGet(
            host="localhost",
            port=80,
            path="/test",
            name="http_get_client"
        )

    def ttse__on_http_get_client_result(self, client, result, status, data):
        self.result_status = status
        self.result_data = data


class HttpClientTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.caller = MockCallerApp(name="Caller")


@patch('TaskTonic.ttTonicStore.ttConnect.ttHttpClient.ttL3HttpClientProtocol', new=MockL3ClientProtocol)
def test_http_get_client_api_routing():
    app = HttpClientTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    # Process the queue so the client gets instantiated inside ttse__on_start
    dist.sparkle(timeout=0.2)

    # Trigger the connection success to mimic L1/L3 behavior
    app.caller.client.ttse__on_connected()

    contract = {
        'timeout': 2.0,
        'tonics': {
            'Caller': {
                'probes': ['result_status'],
                'stop_on_probe': {'result_status': 200}
            }
        }
    }

    dist.sparkle(contract=contract)

    assert app.caller.result_status == 200
    assert app.caller.result_data == b"Mock Data"

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_http_get_client_api_routing()
    
```

## `File: testing/test_ttConnect/test_ttL2HttpParser.py`
```python
# =================================================================================================
# Test 2: L2 Parser Test (test_ttL2HttpParser.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser import ttL2HttpParser


class MockL1Socket(ttTonic):
    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_bytes = bytearray()

    def ttsc__send(self, data):
        self.sent_bytes.extend(data)


class MockL3Protocol(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.received_requests = []
        self.received_ws_data = []
        self.request_count = 0
        self.error_count = 0
        self.ws_data_count = 0

        conn = {
            'role': 'server',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 8080
        }
        self.parser = ttL2HttpParser(connection=conn)

    def ttse__on_l2_http_request(self, method, path, headers, body):
        self.received_requests.append({
            'method': method,
            'path': path,
            'headers': headers,
            'body': body
        })
        self.request_count += 1

    def ttse__on_l2_ws_data(self, data):
        self.received_ws_data.append(data)
        self.ws_data_count += 1

    def ttse__on_connection_lost(self):
        self.error_count += 1


class HttpParserTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.protocol = MockL3Protocol(name="MockL3Protocol")
        self.dut = self.protocol.parser


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_http_parser_flow():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttse__on_socket_data(b"POST /api/test HTTP/1.1\r\nHost: local")

    payload = b"host\r\nContent-Length: 4\r\n\r\nData"
    pipelined_request = b"GET /api/next HTTP/1.1\r\n\r\n"

    app.dut.ttse__on_socket_data(payload + pipelined_request)

    parse_contract = {
        'timeout': 1.0,
        'stop_match_count': 1,
        'tonics': {
            'MockL3Protocol': {
                'probes': ['request_count'],
                'stop_on_probe': {'request_count': 2}
            }
        }
    }

    dist.sparkle(contract=parse_contract)

    assert len(app.protocol.received_requests) == 2
    assert app.protocol.received_requests[0]['body'] == b'Data'

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_ws_masked_frame_parsing():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttsc__upgrade_to_web_socket()

    # Raw WebSocket frame: FIN + Text (0x81), Masked + Length 5 (0x85)
    # Masking key: [0x37, 0xfa, 0x21, 0x3d]
    # Payload for "Hello"
    raw_ws_frame = bytes([
        0x81, 0x85,
        0x37, 0xfa, 0x21, 0x3d,
        0x7f, 0x9f, 0x4d, 0x51, 0x58
    ])

    app.dut.ttse__on_socket_data(raw_ws_frame)

    parse_contract = {
        'timeout': 1.0,
        'stop_match_count': 1,
        'tonics': {
            'MockL3Protocol': {
                'probes': ['ws_data_count'],
                'stop_on_probe': {'ws_data_count': 1}
            }
        }
    }

    dist.sparkle(contract=parse_contract)

    assert len(app.protocol.received_ws_data) > 0
    assert app.protocol.received_ws_data[0] == "Hello"

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_ws_ping_frame():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttsc__upgrade_to_web_socket()

    # Ping frame (Opcode 0x89), Unmasked, Length 4, Payload: "ping"
    raw_ping = bytes([0x89, 0x04, 0x70, 0x69, 0x6e, 0x67])
    app.dut.ttse__on_socket_data(raw_ping)

    # Trigger the framework to process the buffer and generate the Pong
    ping_contract = {
        'timeout': 1.0,
        'tonics': {
            app.dut.socket.name: {
                'till_sparkle_in': ['ttsc__send']
            }
        }
    }

    dist.sparkle(contract=ping_contract)

    # Pong frame expected: Opcode 0x8A, Unmasked, Length 4, Payload: "ping"
    expected_pong = bytes([0x8A, 0x04, 0x70, 0x69, 0x6e, 0x67])

    l1_socket = app.dut.socket
    assert expected_pong in l1_socket.sent_bytes

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_ws_close_frame():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttsc__upgrade_to_web_socket()

    # Close frame (Opcode 0x88)
    raw_close = bytes([0x88, 0x00])
    app.dut.ttse__on_socket_data(raw_close)

    parse_contract = {
        'timeout': 1.0,
        'tonics': {
            'MockL3Protocol': {
                'probes': ['error_count'],
                'stop_on_probe': {'error_count': 1}
            }
        }
    }

    dist.sparkle(contract=parse_contract)

    assert app.protocol.error_count == 1
    dist.teardown_test_environment()


if __name__ == "__main__":
    test_http_parser_flow()
    test_ws_masked_frame_parsing()
    test_ws_ping_frame()
    test_ws_close_frame()


```

## `File: testing/test_ttConnect/test_ttL3HttpClientProtocol.py`
```python
# =================================================================================================
# Test 5: L3 HTTP Client Protocol Test (test_ttL3HttpClientProtocol.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL3HttpClientProtocol import ttL3HttpClientProtocol


class MockL2ClientParser(ttTonic):
    """Mocks the L2 parser to isolate the L3 HTTP Client Protocol."""

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_data = []

    def ttsc__send(self, data):
        self.sent_data.append(data)

    def ttsc__simulate_response(self, status, headers, body):
        self.base.ttse__on_l2_http_response(status, headers, body)


class L4MockClientApp(ttTonic):
    """Acts as the L4 user API injecting requests into L3."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_status = 0
        self.response_body = b""

        conn = {
            'role': 'client',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 80
        }
        self.dut = ttL3HttpClientProtocol(connection=conn, name="DUT_L3_Client")

    def ttse__on_http_response(self, status, headers, body):
        self.response_status = status
        self.response_body = body


class HttpClientProtocolTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.l4_client = L4MockClientApp(name="L4Client")


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpClientProtocol.ttL2HttpParser', new=MockL2ClientParser)
def test_l3_client_protocol_get_formatting():
    app = HttpClientProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    parser = app.l4_client.dut.parser

    # 1. Trigger the DUT to format and send a GET request
    app.l4_client.dut.ttsc__send_get_request(path="/api/test")

    # 2. Simulate the parser receiving a valid HTTP 200 response
    parser.ttsc__simulate_response(200, {}, b"Success")

    contract = {
        'timeout': 1.0,
        'tonics': {
            'L4Client': {
                'probes': ['response_status'],
                'stop_on_probe': {'response_status': 200}
            }
        }
    }

    dist.sparkle(contract=contract)

    # Verify L4 received the correct data
    assert app.l4_client.response_status == 200
    assert app.l4_client.response_body == b"Success"

    # Verify L3 correctly formatted the HTTP string for L2
    assert len(parser.sent_data) > 0
    assert b"GET /api/test HTTP/1.1\r\n" in parser.sent_data[0]
    assert b"Host: localhost\r\n" in parser.sent_data[0]

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpClientProtocol.ttL2HttpParser', new=MockL2ClientParser)
def test_l3_client_protocol_post_formatting():
    app = HttpClientProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    parser = app.l4_client.dut.parser

    app.l4_client.dut.ttsc__send_post_request(path="/api/submit", payload='{"id": 1}')

    parser.ttsc__simulate_response(201, {}, b"Created")

    contract = {
        'timeout': 1.0,
        'tonics': {
            'L4Client': {
                'probes': ['response_status'],
                'stop_on_probe': {'response_status': 201}
            }
        }
    }

    dist.sparkle(contract=contract)

    assert app.l4_client.response_status == 201

    # Verify POST specific headers were generated correctly
    sent_request = parser.sent_data[0]
    assert b"POST /api/submit HTTP/1.1\r\n" in sent_request
    assert b"Content-Length: 9\r\n" in sent_request
    assert b'{"id": 1}' in sent_request

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_l3_client_protocol_get_formatting()
    test_l3_client_protocol_post_formatting()
    
```

## `File: testing/test_ttConnect/test_ttL3HttpProtocol.py`
```python
# =================================================================================================
# Test 3: L3 Protocol Architecture Test (test_ttL3HttpProtocol.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol import ttL3HttpProtocol


class MockL2HttpParser(ttTonic):
    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_data = []
        self.ws_upgraded = False

    def ttsc__simulate_request(self, method, path, headers, body):
        self.base.ttse_http__on_l2_http_request(method, path, headers, body)

    def ttsc__simulate_ws_data(self, data):
        self.base.ttse_websocket__on_l2_ws_data(data)

    def ttsc__send(self, data):
        self.sent_data.append(data)

    def ttsc__send_data(self, data):
        self.sent_data.append(data)

    def ttsc__upgrade_to_web_socket(self):
        self.ws_upgraded = True


class L4TestServer(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_count = 0
        self.ws_connected = False
        self.ws_rcv_data = None
        self.error_triggered = 0

        conn = {
            'role': 'server',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 8080
        }
        self.dut = ttL3HttpProtocol(connection=conn, name="DUT_L3")
        self.dut.socket_timeout = (0.5, 0.5)

    def ttsc__trigger_404_error(self):
        self.error_triggered += 1
        self.dut.ttsc_http__send_error(404)

    def ttse__on_http_req(self, method, path, headers, body):
        self.response_count += 1
        self.dut.ttsc_http__send(b"Hello via L4")

    def ttse__ws_connected(self, path):
        self.ws_connected = True

    def ttse__ws_disconnected(self, path):
        self.ws_connected = False

    def ttse__ws_rcv_data(self, path, data):
        self.ws_rcv_data = data
        self.dut.ttsc_websocket__send(b"ECHO: " + data)


class HttpProtocolTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.l4_server = L4TestServer(name="L4Server")


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol.ttL2HttpParser', new=MockL2HttpParser)
def test_l3_http_protocol_architectural():
    app = HttpProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    parser = app.l4_server.dut.parser

    # TEST 1: HTTP GET ROUTING
    parser.ttsc__simulate_request(
        method="GET",
        path="/api/hello",
        headers={"host": "localhost"},
        body=b""
    )

    contract_get = {
        'timeout': 1.0,
        'stop_match_count': 'all',
        'tonics': {
            'L4Server': {
                'probes': ['response_count'],
                'stop_on_probe': {'response_count': 1},
            },
            parser.name: {
                'till_sparkle_in': ['ttsc__send'],
            },
        }
    }

    trace = dist.sparkle(contract=contract_get)
    assert 'contract_met' in trace['stop_condition']

    assert app.l4_server.response_count == 1
    assert len(parser.sent_data) > 0
    print("Test 1 (HTTP GET) passed.")

    # TEST 2: WEBSOCKET UPGRADE
    ws_headers = {
        "upgrade": "websocket",
        "sec-websocket-key": "dGhlIHNhbXBsZSBub25jZQ=="
    }

    parser.ttsc__simulate_request(
        method="GET",
        path="/ws",
        headers=ws_headers,
        body=b""
    )

    contract_ws_upg = {
        'timeout': 1.0,
        'tonics': {
            'L4Server': {
                'probes': ['ws_connected'],
                'stop_on_probe': {'ws_connected': True}
            }
        }
    }

    dist.sparkle(contract=contract_ws_upg)

    assert parser.ws_upgraded is True
    assert app.l4_server.ws_connected is True
    print("Test 2 (WebSocket Upgrade) passed.")

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol.ttL2HttpParser', new=MockL2HttpParser)
def test_http_error_generation():
    app = HttpProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.l4_server.ttsc__trigger_404_error()
    parser = app.l4_server.dut.parser

    # We change the contract to wait until the parser ACTUALLY receives the data
    contract_error = {
        'timeout': 1.0,
        'tonics': {
            parser.name: {
                'till_sparkle_in': ['ttsc__send']
            }
        }
    }

    dist.sparkle(contract=contract_error)

    assert len(parser.sent_data) > 0
    assert b"404 Not Found" in parser.sent_data[-1]

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_l3_http_protocol_architectural()
    test_http_error_generation()
    
```

