# distiller_coffee_machine.py

from TaskTonic import ttFormula, ttTonic, ttTimerRepeat, ttTimerSingleShot


class ControlPanel(ttTonic):
    def __init__(self, name="Panel"):
        super().__init__(name=name)
        self.status_display = "IDLE"

    def ttse__on_start(self):
        self.to_state("ready")

    def ttse_ready__on_enter(self):
        self.status_display = "READY"
        self.log("Display updated: READY", markers=["DISPLAY"], probes={"status": self.status_display})

    def ttsc_ready__press_espresso(self):
        self.status_display = "GRINDING ESPRESSO"
        self.log("Espresso requested", markers=["BTN_ESPRESSO"], probes={"status": self.status_display})
        if self._tt_parent:
            self._tt_parent.ttsc__start_espresso_cycle()

    def ttsc_ready__press_lungo(self):
        self.status_display = "GRINDING LUNGO"
        self.log("Lungo requested", markers=["BTN_LUNGO"], probes={"status": self.status_display})
        if self._tt_parent:
            self._tt_parent.ttsc__start_lungo_cycle()

    def ttsc__update_display(self, text):
        self.status_display = text
        self.log(f"Display updated: {text}", markers=["DISPLAY"], probes={"status": self.status_display})


class WaterTank(ttTonic):
    def __init__(self, name="Tank"):
        super().__init__(name=name)
        self.water_level_ml = 1000.0

    def ttsc__consume(self, amount_ml):
        self.water_level_ml -= amount_ml
        self.log(f"Water consumed: {amount_ml}ml", probes={"level": self.water_level_ml})


class WaterPump(ttTonic):
    def __init__(self, name="Pump"):
        super().__init__(name=name)
        self.pumping = False

    def ttsc__pump_water(self, amount_ml):
        self.pumping = True
        self.log(f"Pump active for {amount_ml}ml", markers=["PUMP_ON"])
        ttTimerSingleShot(seconds=0.5, name="pump_timer")

    def ttse__on_pump_timer(self, info):
        self.pumping = False
        self.log("Pump stopped", markers=["PUMP_OFF"])
        if self._tt_parent:
            self._tt_parent.ttse__on_water_pumped()


class Boiler(ttTonic):
    def __init__(self, name="Boiler"):
        super().__init__(name=name)
        self.current_temp = 20.0
        self.target_temp = 92.0
        self.heater_on = False

    def ttse__on_start(self):
        self.to_state("idle")

    def ttse_idle__on_enter(self):
        self.log("Boiler idle at room temperature", markers=["BOILER_IDLE"])

    def ttsc_idle__heat_up(self):
        self.heater_on = True
        self.to_state("heating")
        self.log("Boiler heating started", markers=["HEATER_ON"])
        ttTimerRepeat(seconds=1.0, name="thermal_loop")

    def ttse_heating__on_enter(self):
        pass

    def ttse_heating__on_thermal_loop(self, info):
        if self.current_temp < self.target_temp:
            self.current_temp = min(self.target_temp, self.current_temp + 15.0)
            self.log(
                f"Boiler heating: {self.current_temp}°C",
                markers=["HEATING_TICK"],
                probes={"temp": self.current_temp},
            )
        if self.current_temp >= self.target_temp:
            self.heater_on = False
            self.to_state("ready")

    def ttse_ready__on_enter(self):
        self.log("Boiler ready at target temperature", markers=["BOILER_READY"], probes={"temp": self.current_temp})
        if self._tt_parent and hasattr(self._tt_parent, "ttse__on_boiler_ready"):
            self._tt_parent.ttse__on_boiler_ready()


class BeanGrinder(ttTonic):
    def __init__(self, name="Grinder"):
        super().__init__(name=name)
        self.grinding = False

    def ttsc__grind(self, duration_sec=1.0):
        self.grinding = True
        self.log("Grinding beans started", markers=["GRIND_ON"])
        ttTimerSingleShot(seconds=duration_sec, name="grind_timer")

    def ttse__on_grind_timer(self, info):
        self.grinding = False
        self.log("Grinding beans finished", markers=["GRIND_OFF"])
        if self._tt_parent:
            self._tt_parent.ttse__on_grinding_finished()


class BrewUnit(ttTonic):
    def __init__(self, name="BrewUnit"):
        super().__init__(name=name)
        self.brewing = False

    def ttsc__brew(self, duration_sec=1.5):
        self.brewing = True
        self.log("Brewing coffee started", markers=["BREW_ON"])
        ttTimerSingleShot(seconds=duration_sec, name="brew_timer")

    def ttse__on_brew_timer(self, info):
        self.brewing = False
        self.log("Brewing coffee finished", markers=["BREW_OFF"])
        if self._tt_parent:
            self._tt_parent.ttse__on_brewing_finished()


class CoffeeMachineOrchestrator(ttTonic):
    def __init__(self, name="CoffeeMachine"):
        super().__init__(name=name)
        self.current_cycle = None

    def ttse__on_start(self):
        self.panel = ControlPanel(name="Panel")
        self.tank = WaterTank(name="Tank")
        self.pump = WaterPump(name="Pump")
        self.boiler = Boiler(name="Boiler")
        self.grinder = BeanGrinder(name="Grinder")
        self.brew_unit = BrewUnit(name="BrewUnit")
        self.to_state("idle")

    def ttse_idle__on_enter(self):
        self.panel.ttsc__update_display("READY")
        self.log("Coffee machine initialized and ready", markers=["MACHINE_READY"])

    def ttsc_idle__start_espresso_cycle(self):
        self.current_cycle = "ESPRESSO"
        self.to_state("grinding")
        self.panel.ttsc__update_display("GRINDING ESPRESSO")
        self.grinder.ttsc__grind(duration_sec=1.0)

    def ttsc_idle__start_lungo_cycle(self):
        self.current_cycle = "LUNGO"
        self.to_state("grinding")
        self.panel.ttsc__update_display("GRINDING LUNGO")
        self.grinder.ttsc__grind(duration_sec=1.5)

    def ttse__on_grinding_finished(self):
        self.panel.ttsc__update_display("HEATING WATER")
        self.to_state("heating")
        self.boiler.ttsc__heat_up()

    def ttse__on_boiler_ready(self):
        self.panel.ttsc__update_display(f"PUMPING WATER FOR {self.current_cycle}")
        self.to_state("pumping")
        self.tank.ttsc__consume(50.0 if self.current_cycle == "ESPRESSO" else 100.0)
        self.pump.ttsc__pump_water(50.0 if self.current_cycle == "ESPRESSO" else 100.0)

    def ttse__on_water_pumped(self):
        self.panel.ttsc__update_display(f"BREWING {self.current_cycle}")
        self.to_state("brewing")
        self.brew_unit.ttsc__brew(duration_sec=1.5 if self.current_cycle == "ESPRESSO" else 2.5)

    def ttse__on_brewing_finished(self):
        self.panel.ttsc__update_display("COFFEE READY")
        self.to_state("idle")
        self.log("Coffee cycle successfully completed", markers=["COFFEE_READY"])


class CoffeeFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "screen_dump",
        }

    def creating_starting_tonics(self):
        self.machine = CoffeeMachineOrchestrator(name="CoffeeMachine")


def test_01_unit_test_boiler():
    class BoilerTestFormula(ttFormula):
        def creating_formula(self):
            return {"tasktonic/distiller": "testing", "tasktonic/distiller/real_time": False}

        def creating_starting_tonics(self):
            self.boiler = Boiler(name="TestBoiler")

    app = BoilerTestFormula.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Boiler Unit Test")
        .add_step("Wait Idle")
        .expect(tonic="TestBoiler", on_state="idle")
        .on_match(
            dassert=("current_temp", 20.0),
            trigger_sparkle=("TestBoiler", "ttsc__heat_up", ()),
        )
        .end_step()
        .add_step("Start Heating")
        .expect(tonic="TestBoiler", on_state="heating")
        .on_match(
            dassert=("heater_on", True),
            fast_forward_sec=7.0,
        )
        .end_step()
        .add_step("Boiler Reaches Ready")
        .expect(tonic="TestBoiler", on_state="ready")
        .on_match(
            dassert=("current_temp", (" >= ", 92.0)),
        )
        .end_step()
    )

    trace = scenario.execute(timeout_sec=3.0)
    assert trace.result() is True

    doc = trace.create_doc("Boiler Unit Report")
    doc.add_step_summary_table()
    doc.add_sequence_diagram(tonics=["TestBoiler"])
    doc.save("boiler_unit_report.md")

    app.finish_distilling(reset_framework=True)


def test_02_unit_test_machine_with_placebo():
    app = CoffeeFormula.brew()
    distiller = app.distiller

    distiller.substitute(Boiler, name="MockBoiler")

    def _reply_boiler_ready(placebo_tonic, dlog):
        dlog("Placebo MockBoiler simulating heating complete, replying boiler ready")
        placebo_tonic.reply_to_base("ttse__on_boiler_ready", ())

    scenario = (
        distiller.create_scenario("Machine Unit Test with Placebo Boiler")
        .add_step("Wait Idle")
        .expect(tonic="CoffeeMachine", on_state="idle")
        .on_match(trigger_sparkle=("CoffeeMachine.Panel", "ttsc__press_espresso", ()))
        .end_step()
        .add_step("Grind Finished, Boiler Called")
        .expect(tonic="MockBoiler", on_sparkle="ttsc__heat_up")
        .on_match(
            call_func=_reply_boiler_ready,
        )
        .end_step()
        .add_step("Brew Completed")
        .expect(tonic="CoffeeMachine", on_log_marker="COFFEE_READY")
        .end_step()
    )

    trace = scenario.execute(timeout_sec=5.0)
    assert trace.result() is True

    doc = trace.create_doc("Machine Unit Report")
    doc.add_step_summary_table()
    doc.add_sequence_diagram(tonics=["CoffeeMachine", "CoffeeMachine.Panel", "MockBoiler"])
    doc.save("machine_unit_report.md")

    app.finish_distilling(reset_framework=True)


def test_03_integration_test_full_coffee_cycle():
    app = CoffeeFormula.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Full Coffee Machine Integration Test")
            .add_step("Panel Ready & Press Espresso")
                .expect(tonic="CoffeeMachine.Panel", on_state="ready")
                .on_match(
                    trigger_sparkle=("CoffeeMachine.Panel", "ttsc__press_espresso", ()),
                )
                .end_step()
        .add_step("Grinding Espresso")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "GRINDING ESPRESSO")
        .on_match(fast_forward_sec=1.0)
        .end_step()
        .add_step("Heating Water")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "HEATING WATER")
        .on_match(fast_forward_sec=7.0)
        .end_step()
        .add_step("Brewing Espresso")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "BREWING ESPRESSO")
        .on_match(fast_forward_sec=2.0)
        .end_step()
        .add_step("Espresso Ready")
        .expect(tonic="CoffeeMachine", on_log_marker="COFFEE_READY")
        .on_match(trigger_sparkle=("CoffeeMachine.Panel", "ttsc__press_lungo", ()))
        .end_step()
        .add_step("Brewing Lungo")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "BREWING LUNGO")
        .on_match(fast_forward_sec=3.0)
        .end_step()
        .add_step("Final Finish")
        .expect(tonic="CoffeeMachine", on_log_marker="COFFEE_READY")
        .end_step()
    )

    trace = scenario.execute(timeout_sec=10.0)
    assert trace.result() is True

    doc = trace.create_doc("Coffee Integration Report")
    doc.add_step_summary_table()
    doc.add_sequence_diagram(tonics=["CoffeeMachine", "CoffeeMachine.Panel", "CoffeeMachine.Boiler", "CoffeeMachine.Grinder", "CoffeeMachine.BrewUnit"])
    doc.save("coffee_integration_report.md")

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_01_unit_test_boiler()
    test_02_unit_test_machine_with_placebo()
    test_03_integration_test_full_coffee_cycle()
    print("All coffee machine distiller tests passed successfully!")