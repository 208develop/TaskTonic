from TaskTonic import ttTonic, ttFormula, ttTimerRepeat, ttTimerSingleShot

class CoffeeMachine(ttTonic):
    """
    Demonstrates the essence of TaskTonic: Non-blocking, state-driven,
    and event-reactive components using late state binding.
    """
    def __init__(self, coffee_type="Espresso", **kwargs):
        super().__init__(**kwargs)
        self.coffee_type = coffee_type
        self.water_temp = 24
        self.water_level = 100


    def ttse__on_start(self):
        machine_settings = self.ledger.formula.at('module/machine')
        self.to_state('heater_off', layer=1) # run simulation
        ttTimerRepeat(seconds=machine_settings.get('sim_period', 1.0), name='tm_sim_tick')
        ttTimerSingleShot(seconds=2.3, on_trigger=self.ttsc__brew)
        ttTimerSingleShot(seconds=20, on_trigger=self.ttsc__turn_off)
        # Dos: Use on_start for clean initialization and transitioning to a default state.
        self.log(f"Starting Coffee Machine. Ready to brew {self.coffee_type}.")
        self.to_state('idle')

    # --- STATE: IDLE ---
    def ttse_idle__on_enter(self):
        self.log("Machine is IDLE and waiting for commands.")

    def ttsc_idle__brew(self, _=None):
        # Dos: Restrict commands to specific states. This cannot be called while brewing.
        if self.water_level < 20:
            self.log("Not enough water! Please refill.")
            self.to_state('error')
            return

        self.log("Brew command received. Heating water...")
        self.water_level -= 20
        self.to_state('heating')

    # --- STATE: HEATING ---
    def ttse_heating__on_enter(self):
        # Dos: Use Timers instead of time.sleep() to prevent blocking the Catalyst!
        # The naming convention automatically routes expiration to ttse__on_tm_heating_done
        # ttTimerSingleShot(seconds=2.0, name='tm_heating_done')
        self.to_sub_state('on')

    def ttse_heating_on__on_enter(self):
        self.log("Heater on...")
        self.ttsc__heater_on()

    def ttse_heating_on__new_water_temp(self, temp):
        self.log(f"Heating water, now {temp} degrees...")
        if temp >= 80:
            self.to_sub_state('off')

    def ttse_heating_on__on_exit(self):
        self.log("Heater off...")
        self.ttsc__heater_off()

    def ttse_heating_off__new_water_temp(self, temp):
        self.log(f"Heating water, now {temp} degrees...")
        if temp <= 75:
            self.ttse__on_tm_heating_done()

    def ttse_heating__on_tm_heating_done(self, _=None):
        self.log("Water heated to optimal temperature. Starting extraction...")
        self.to_state('brewing')

    # --- STATE: BREWING ---
    def ttse_brewing__on_enter(self):
        ttTimerSingleShot(seconds=3.0, name='tm_brewing_done')

    def ttse_brewing__on_tm_brewing_done(self, timer_info):
        self.log(f"Your {self.coffee_type} is ready! Enjoy.")
        self.to_state('idle')

    # --- STATE: ERROR ---
    def ttse_error__on_enter(self):
        self.log("Machine is in ERROR state. Manual intervention required.")

    def ttsc_error__refill(self):
        self.log("Refilling water tank...")
        self.water_level = 100
        self.to_state('idle')

    # --- GENERIC FALLBACK SPARKLES ---
    def ttsc__turn_off(self, _=None):
        # Generic command available in ALL states (unless overridden by a state-specific sparkle).
        # Dos: Always use ttsc__finish to cleanly shut down the Tonic and free ledger IDs.
        self.log("Shutting down the coffee machine gracefully.")
        self.ttsc__finish()


    # --- SIMULATIE WATER HEATER ---
    # use state layer 1 for simulation
    def ttsc__heater_on(self):
        self.to_state('heater_on', layer=1)

    def ttsc__heater_off(self):
        self.to_state('heater_off', layer=1)

    def ttse_1_heater_on__on_tm_sim_tick(self, _):
        self.water_temp += 5
        self.log(f"HEATING WATER: now {self.water_temp}°C")
        self.ttse__new_water_temp(self.water_temp)

    def ttse_1_heater_off__on_tm_sim_tick(self, _):
        if self.water_temp > 20: self.water_temp -= 2
        self.log(f"WATER: now {self.water_temp}°C", probes={"temp": self.water_temp})
        self.ttse__new_water_temp(self.water_temp)

class CoffeeShopApp(ttFormula):

    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'Coffee Simulator'),
            ('module/machine/sim_period', 0.5),
        )

    def creating_starting_tonics(self):
        # We maken de Barista aan en markeren deze direct als cruciaal
        self.mark_crucial(CoffeeMachine(coffee_type="Cappuccino", name="Barista_01"))


if __name__ == "__main__":
    # Bootstraps the ledger, creates the Main Catalyst, and starts the infinite processing loop.
    CoffeeShopApp().sparkle()
