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