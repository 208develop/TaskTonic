import time

from TaskTonic import ttTimerSingleShot
from TaskTonic.ttTonic import ttTonic
from TaskTonic.ttFormula import ttFormula


class CoffeeMachine(ttTonic):
    """A reactive state-machine simulating a coffee maker."""

    _tt_flavor = {
        'log_mode': 'FULL'  # Try setting this to 'STEALTH' to see the logs disappear!
    }

    def ttse__on_start(self):
        self.to_state('idle')
        self.log("Machine is starting up...")
        # time.sleep(0.5)
        self.log("simulate long sparkle..")

    def ttsc__brew(self, coffee_type):
        self.log(f"Incoming order: {coffee_type}", markers=["ORDER"])
        self.coffee_type = coffee_type
        self.to_state('heating')


    def ttse_idle__on_enter(self):
        self.log("Machine is ready for input.")

    def ttse_heating__on_enter(self):
        self.log("Heating water to optimal temperature...", probes={"temp": 20, "pressure": 1.2})
        # Simulate background work by queueing the next state transition
        self.to_sub_state('init')

    def ttse_heating_init__on_enter(self):
        self.log("Starting heating...")
        self.to_sub_state('on')

    def ttse_heating_on__on_enter(self):
        self.log("Water is heating...")
        self.tts__heat(20)

    def tts_heating__heat(self, temp):
        self.log(probes={'temp': temp})
        if temp >= 85:
            self.to_state('brewing')
        else:
            self.tts__heat(temp + 5)

    def ttse_heating__on_exit(self):
        self.log("Water has reached optimal temperature.")
        time.sleep(0.35)
        self.log("simulate long sparkle..")

    def ttse_brewing__on_enter(self):
        self.log(f"Brewing a fresh {self.coffee_type}...", markers=["ACTION"])
        self.to_state('serving')

    def ttse_serving__on_enter(self):
        self.log("Coffee is ready for pickup!", markers=["DONE"])
        self.to_state('idle')
        # We finish the tonic to allow the depleting catalyst to shut down
        self.finish()


class CoffeeShop(ttFormula):
    """The root application formula."""

    def __init__(self, is_testing=False, **kwargs):
        self.is_testing = is_testing
        super().__init__(**kwargs)
        self.machine = None

    def creating_formula(self):
        return(
            ('tasktonic/distiller/screen_print', True),
            ('tasktonic/distiller/screen_dump', False),
            ('tasktonic/distiller/slow_sparkle_sec', 0.1),
            ('tasktonic/tonic/default_log_mode', 'FULL'),
        )

    def creating_starting_tonics(self):
        self.machine = CoffeeMachine(name="Barista_01")
        self.mark_crucial(self.machine)

    def ttse__on_start(self):
        # Simulate a customer pressing the brew button immediately after boot
        if not self.is_testing:
            ttTimerSingleShot(.5, name='stimuli')

    def ttse__on_stimuli(self, _=None):
        # Simulate a customer pressing the brew button immediately after boot
        self.machine.ttsc__brew("Espresso")


def run_production():
    print("\n" + "=" * 60)
    print("=== SCENARIO 1: PRODUCTION RUN (SPARKLING) ===")
    print("=" * 60)

    # 1. Instantiate the formula
    app = CoffeeShop()

    # 2. Sparkle starts the engines, blocks the thread, and handles the teardown automatically
    app.sparkle()

    app.reset_framework() # Reset the framework for the next test

def run_test():
    print("\n" + "=" * 60)
    print("=== SCENARIO 2: TEST RUN (DISTILLING) ===")
    print("=" * 60)

    # 1. Instantiate the formula
    app = CoffeeShop(is_testing=True)

    # 2. Bootstrap the testing engine
    distiller = app.distilling()

    # 3. Create the Fluent Scenario
    scenario = distiller.create_scenario("Flying Espresso Run")

    # 4. Define step 1: Wait for idle state, then inject the brew command
    scenario.add_step("Startup & Order") \
        .expect(tonic="Barista_01", on_state="idle") \
        .on_match(
            trigger_sparkle=("Barista_01", "ttsc__brew", ["Espresso"]),
            dlog="Machine is idle, automatic test-order placed!"
        )

    # 5. Define step 2: Wait for the ORDER marker to confirm processing
    scenario.add_step("Wait for Order") \
        .expect(tonic="Barista_01", on_log_marker="ORDER")

    try:
        # 6. Execute the entire scenario
        trace = scenario.execute(timeout_sec=5.0, main_catalyst=app.catalyst)

        if trace.result():
            app.dlog(
                f"Match found! History contains {len(trace)} traces.\n"
                f"Scenario '{scenario.name}' completed successfully."
            )
            app.dlog(app.ledger.sdump())
        else:
            print("Test failed: Timeout reached.")

    except Exception as e:
        print(f"Test crashed: {e}")

    finally:
        # 7. Graceful shutdown cascade and clean state
        app.finish_distilling(timeout_sec=2.0, reset_framework=True)


if __name__ == "__main__":
    run_production()
    #
    # # Give OS threads a moment to cleanly shut down before starting the test
    # time.sleep(0.5)

    # run_test()