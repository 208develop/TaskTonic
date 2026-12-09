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