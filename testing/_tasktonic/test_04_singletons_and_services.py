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