import time
from TaskTonic import *


# ==========================================
# 1. DE CLASSES (Met lichte test-optimalisaties)
# ==========================================

class ParentStub(ttTonic):
    _tt_flavor = {'log_mode': 'FULL'}

    def ttse__on_start(self):
        self.to_state('ready')  # Toegevoegd: Startpunt voor de test

    def ttsc__start_dut(self, dut_class):
        # We geven de DUT expliciet een naam voor de test
        self.dut = self.mark_crucial(dut_class(name="Main_DUT"))

    def ttsc__poke_dut(self, value):
        self.dut.ttsc__poke(value)

    def ttse__dut_reaction(self, value):
        self.log(f"DUT Reaction: {value}")


class DUT(ttTonic):
    _tt_flavor = {'log_mode': 'FULL'}

    def ttse__on_start(self):
        # Toegevoegd: Expliciete namen voor gerichte test-targeting
        self.ch_state = self.mark_crucial(StateChild(name="DUT_State"))
        self.ch_catalyst = self.mark_crucial(CatalystChild(name="DUT_Timer"))

    def ttsc__poke(self, value):
        self.log(f"POKED: {value}")
        # Routeer de poke door naar het state child
        self.ch_state.ttsc__poke(value)

    def ttse__ch_state(self, state):
        self.log(f"Child state changed to: {state}", probes={'ch_state': state})

    def ttse__ch_state_finish(self):
        self.log('ch_state_finish', markers=["STATE_DONE"])  # Toegevoegd marker

    def ttse__ch_catalyst(self):
        self.log("CH Catalyst triggered", markers=["TIMER_FIRED"])  # Toegevoegd marker


class StateChild(ttTonic):
    _tt_flavor = {'log_mode': 'FULL'}

    def ttse__on_start(self):
        self.to_state('init')

    def ttse__on_enter(self):
        self.log(f"Entering state: {self._state_layers[0]}")
        self._tt_parent.ttse__ch_state(self._state_layers[0])

    def ttsc_init__poke(self, value):
        self.log(f"POKED init: {value}")
        self.to_state('active')

    def ttsc_active__poke(self, value):
        self.log(f"POKED active: {value}", probes={'active_value': value})
        if value == 10:
            self.to_state('final')

    def ttsc_final__poke(self, value):
        self.log(f"POKED final: {value}")
        self._tt_parent.ttse__ch_state_finish()
        self.finish()


class CatalystChild(ttTonic):
    _tt_flavor = {
        'catalyst': {
            'name': 'CatalystChild',
            'shutdown_mode': ttShutdownMode.AMBIENT,
        },
        'log_mode': 'FULL',
    }

    def ttse__on_start(self):
        # Start een 1-seconde timer in de achtergrond catalyst
        ttTimerRepeat(1, name="tm_interval")

    def ttse__on_tm_interval(self, info):
        self._tt_parent.ttse__ch_catalyst()


# ==========================================
# 2. DE ROOT FORMULA
# ==========================================

class TestApp(ttFormula):
    """Root applicatie puur voor deze test setup."""

    def creating_formula(self):
        return (
            ('tasktonic/distiller/screen_print', True),
            ('tasktonic/distiller/screen_dump', False),
            ('tasktonic/tonic/default_log_mode', 'FULL'),
        )

    def creating_starting_tonics(self):
        self.stub = self.mark_crucial(ParentStub(name="TestParent"))
        # self.stub.ttsc__start_dut(DUT)


# ==========================================
# 3. HET TEST SCRIPT
# ==========================================

def run_integration_test():
    print("\n" + "=" * 60)
    print("=== STARTING DUT INTEGRATION TEST ===")
    print("=" * 60)

    app = TestApp(distiller=True, real_time=False)

    # Bevries de applicatie in virtuele tijd (00:00:00.000)
    distiller = app.distilling(real_time=False)
    scenario = distiller.create_scenario("DUT Lifecycle & Timer Test")

    # STAP 1: Wacht tot Parent klaar is, injecteer dan het commando om DUT te starten
    scenario.add_step("Boot sequence") \
        .expect(tonic="TestParent", on_state="ready") \
        .on_match(
            trigger_sparkle=("TestParent", "ttsc__start_dut", [DUT]),
            dlog="Parent is ready. Triggering DUT startup."
        )

    # STAP 2: Wacht tot de StateChild de 'init' state heeft bereikt
    # We roepen poke(5) aan om hem naar 'active' te forceren
    scenario.add_step("Initialize DUT") \
        .expect(tonic="DUT_State", on_state="init") \
        .on_match(
            trigger_sparkle=("Main_DUT", "ttsc__poke", [5]),
            dlog="DUT initialized. Poking with 5 to transition to 'active'."
        )

    # STAP 3: Zodra we 'active' zijn, spoelen we de virtuele tijd vooruit
    # Dit forceert de ttTimerRepeat in CatalystChild om onmiddellijk af te gaan!
    scenario.add_step("Time Travel Test") \
        .expect(tonic="DUT_State", on_state="active") \
        .on_match(
            fast_forward_sec=1.5,
            dlog="State is active. Fast-forwarding 1.5s to trigger background timer."
        )

    # STAP 4: Wacht op de timer actie, en stuur dan de final poke (10)
    scenario.add_step("Trigger Final") \
        .expect(tonic="Main_DUT", on_log_marker="TIMER_FIRED") \
        .on_match(
            trigger_sparkle=("Main_DUT", "ttsc__poke", [10]),
            dlog="Timer verified! Poking with 10 to transition to 'final'."
        )

    # STAP 5: Wacht tot het kind in 'final' belandt en stuur de afsluitende poke
    scenario.add_step("Finish Sequence") \
        .expect(tonic="DUT_State", on_state="final") \
        .on_match(
            trigger_sparkle=("Main_DUT", "ttsc__poke", [99]),
            dlog="Sending final poke to shut down the state child."
        )

    # Wacht tot Main_DUT de finish marker van de child doorkrijgt
    scenario.add_step("Verify Shutdown") \
        .expect(tonic="Main_DUT", on_log_marker="STATE_DONE")

    try:
        # Pomp de queue synchroon door tot alle stappen voltooid zijn
        print("\n" + "=" * 60)
        trace = scenario.execute(timeout_sec=2, main_catalyst=app.catalyst)

        if trace.result():
            print("\n" + "=" * 60)
            print(f"✅ TEST PASSED: All {len(scenario.steps)} steps executed successfully!")

            # Post-run verificatie op de opgenomen virtuele data
            probes = trace.get_probes('active_value', tonic_name='DUT_State')
            if probes:
                print(f"📊 Captured probe values for 'active_value': {probes}")
        else:
            print("\n❌ TEST FAILED: Timeout reached before scenario completed.")

    finally:
        app.finish_distilling(timeout_sec=2.0, reset_framework=True)


def free_run():
    app = TestApp()
    # app.stub.ttsc__start_dut()
    app.sparkle()


if __name__ == "__main__":
    run_integration_test()
    # free_run()
