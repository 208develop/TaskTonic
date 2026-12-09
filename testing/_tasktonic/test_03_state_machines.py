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