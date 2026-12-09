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