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