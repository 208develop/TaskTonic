# testing/tasktonic/test_01_scheduled_timers.py
from datetime import datetime
import pytest

from TaskTonic import ttFormula, ttTime, ttTimerParcel, ttTonic
from TaskTonic.ttCraft import (
    stime,
    ttTimerEveryDay,
    ttTimerEveryHour,
    ttTimerEveryMinute,
    ttTimerEveryMonth,
    ttTimerEveryWeek,
    ttTimerEveryYear,
)


def _wall_dt(trigger_at: float) -> datetime:
    """Converts a Catalyst trigger_at timestamp back to local wall-clock datetime."""
    return datetime.fromtimestamp(trigger_at + ttTime.wall_offset())


# ==============================================================================
# TEST 1: EveryMinute (float seconds), EveryHour, EveryDay & EveryWeek
# ==============================================================================
class ShortCycleScheduledTonic(ttTonic):
    def __init__(self):
        super().__init__(name="ShortSched")
        self.min_hits = []
        self.hour_hits = []
        self.day_hits = []
        self.week_hits = []

    def ttse__on_start(self):
        self.t_min = ttTimerEveryMinute(second=2.5, name="min_tick", payload={"tag": "m"})
        self.t_hour = ttTimerEveryHour(time_str="15:00", name="hour_tick")
        self.t_day = ttTimerEveryDay(time_str="05:30:00", name="day_tick")
        self.t_week = ttTimerEveryWeek(day="sunday", hour=2, name="week_backup")
        self.log("Short scheduled timers ready", markers=["SHORT_READY"])

    def ttse__on_tmr_min_tick(self, parcel: ttTimerParcel):
        self.min_hits.append((_wall_dt(parcel.trigger_at), parcel.payload))
        self.log("Min tick", markers=[f"MIN_{len(self.min_hits)}"])

    def ttse__on_hour_tick(self, parcel: ttTimerParcel):
        self.hour_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Hour tick", markers=[f"HOUR_{len(self.hour_hits)}"])

    def ttse__on_day_tick(self, parcel: ttTimerParcel):
        self.day_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Day tick", markers=[f"DAY_{len(self.day_hits)}"])

    def ttse__on_week_backup(self, parcel: ttTimerParcel):
        self.week_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Week tick", markers=[f"WEEK_{len(self.week_hits)}"])


class ShortScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.sched = ShortCycleScheduledTonic()


def test_every_minute_hour_day_and_week_in_virtual_time():
    # Anchor virtual clock to Saturday 2026-06-13 23:59:50 (no DST transition nearby)
    anchor_dt = datetime(2026, 6, 13, 23, 59, 50)
    app = ShortScheduledFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Short-Cycle Scheduled Timers")
            # 1. Start at 23:59:50 -> jump 75s to 00:01:05 (expect 2 min ticks at 00:00:02.5 & 00:01:02.5)
            .add_step("Ready & Advance 75s")
                .expect(tonic="ShortSched", on_log_marker="SHORT_READY")
                .on_match(fast_forward_sec=75.0)
                .end_step()
            # 2. After 2nd minute tick -> stop minute timer, jump to 02:15:30 (Sunday)
            .add_step("Verify 2 Minute Ticks & Advance to Sunday 02:15:30")
                .expect(tonic="ShortSched", on_log_marker="MIN_2")
                .on_match(
                    callback=lambda ctx: ctx.tonic.t_min.stop(),
                    fast_forward_sec=(
                        datetime(2026, 6, 14, 2, 15, 30).timestamp()
                        - (anchor_dt.timestamp() + 75.0)
                    ),
                )
                .end_step()
            # 3. Verify 3 hourly hits (00:15, 01:15, 02:15) and Sunday 02:00 weekly backup,
            #    then jump to Monday 05:31:00 to catch 2 daily ticks (Sun 05:30 & Mon 05:30)
            .add_step("Verify Hour & Week Ticks -> Advance to Monday 05:31")
                .expect(tonic="ShortSched", on_log_marker="HOUR_3")
                .and_expect(tonic="ShortSched", on_log_marker="WEEK_1")
                .on_match(
                    callback=lambda ctx: ctx.tonic.t_hour.stop(),
                    fast_forward_sec=(
                        datetime(2026, 6, 15, 5, 31, 0).timestamp()
                        - datetime(2026, 6, 14, 2, 15, 30).timestamp()
                    ),
                )
                .end_step()
            .add_step("Verify 2 Daily Ticks")
                .expect(tonic="ShortSched", on_log_marker="DAY_2")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Verify float seconds and ttTimerParcel payload
        assert len(app.sched.min_hits) == 2
        assert app.sched.min_hits[0][0] == datetime(2026, 6, 14, 0, 0, 2, 500000)
        assert app.sched.min_hits[1][0] == datetime(2026, 6, 14, 0, 1, 2, 500000)
        assert app.sched.min_hits[0][1] == {"tag": "m"}

        # Verify hourly rollovers
        assert app.sched.hour_hits == [
            datetime(2026, 6, 14, 0, 15, 0),
            datetime(2026, 6, 14, 1, 15, 0),
            datetime(2026, 6, 14, 2, 15, 0),
        ]

        # Verify weekly backup on Sunday 02:00
        assert app.sched.week_hits == [datetime(2026, 6, 14, 2, 0, 0)]

        # Verify daily hits on Sunday & Monday 05:30
        assert app.sched.day_hits == [
            datetime(2026, 6, 14, 5, 30, 0),
            datetime(2026, 6, 15, 5, 30, 0),
        ]

        # Verify __str__ formatting and cleanup on finish()
        assert "expires @" in str(app.sched.t_day)
        assert stime(anchor_dt.timestamp()).startswith("sat 2026-06-13")

        app.sched.finish()
        app.finish_distilling()
        assert len(app.sched.catalyst.drops) == 0
    finally:
        app.reset_framework()


# ==============================================================================
# TEST 2: EveryMonth (day=-1 across Leap Feb & Apr, plus weekday in_week=1 / -1)
# ==============================================================================
class MonthlyScheduledTonic(ttTonic):
    def __init__(self):
        super().__init__(name="MonthSched")
        self.month_end_hits = []
        self.first_wed_hits = []
        self.last_wed_hits = []

    def ttse__on_start(self):
        # Last day of every month at 23:59:59 (tests Jan 31 -> Feb 29 -> Mar 31 -> Apr 30)
        self.t_end = ttTimerEveryMonth(day=-1, time_str="23:59:59", name="month_end")
        # First Wednesday at 10:00
        self.t_first_wed = ttTimerEveryMonth(day="wednesday", in_week=1, hour=10, name="first_wed")
        # Last Wednesday at 10:00
        self.t_last_wed = ttTimerEveryMonth(day="wednesday", in_week=-1, hour=10, name="last_wed")
        self.log("Monthly timers ready", markers=["MONTH_READY"])

    def ttse__on_month_end(self, parcel: ttTimerParcel):
        self.month_end_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Month end", markers=[f"MEND_{len(self.month_end_hits)}"])

    def ttse__on_first_wed(self, parcel: ttTimerParcel):
        self.first_wed_hits.append(_wall_dt(parcel.trigger_at))

    def ttse__on_last_wed(self, parcel: ttTimerParcel):
        self.last_wed_hits.append(_wall_dt(parcel.trigger_at))


class MonthlyScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.sched = MonthlyScheduledTonic()


def test_every_month_negative_day_leap_year_and_relational_weekdays():
    # Anchor in leap year 2024 on Jan 31 23:59:50
    anchor_dt = datetime(2024, 1, 31, 23, 59, 50)
    target_dt = datetime(2024, 5, 1, 0, 1, 0)
    app = MonthlyScheduledFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Monthly Leap Year & Weekday Rollover")
            .add_step("Ready & Advance Across Jan->Apr 2024")
                .expect(tonic="MonthSched", on_log_marker="MONTH_READY")
                .on_match(fast_forward_sec=target_dt.timestamp() - anchor_dt.timestamp())
                .end_step()
            .add_step("Verify 4 Month-End Triggers (No Skipped Months)")
                .expect(tonic="MonthSched", on_log_marker="MEND_4")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Must hit Jan 31, Feb 29 (leap!), Mar 31, and Apr 30 without skipping Feb or Apr
        assert app.sched.month_end_hits == [
            datetime(2024, 1, 31, 23, 59, 59),
            datetime(2024, 2, 29, 23, 59, 59),
            datetime(2024, 3, 31, 23, 59, 59),
            datetime(2024, 4, 30, 23, 59, 59),
        ]

        # First Wednesdays of Feb, Mar, Apr 2024
        assert app.sched.first_wed_hits == [
            datetime(2024, 2, 7, 10, 0, 0),
            datetime(2024, 3, 6, 10, 0, 0),
            datetime(2024, 4, 3, 10, 0, 0),
        ]

        # Last Wednesdays of Feb, Mar, Apr 2024
        assert app.sched.last_wed_hits == [
            datetime(2024, 2, 28, 10, 0, 0),
            datetime(2024, 3, 27, 10, 0, 0),
            datetime(2024, 4, 24, 10, 0, 0),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 3: EveryYear (Absolute Date, Negative Day, Weekday-in-Month, ISO Week)
# ==============================================================================
class YearlyScheduledTonic(ttTonic):
    def __init__(self):
        super().__init__(name="YearSched")
        self.year_end_hits = []
        self.last_feb_mon_hits = []
        self.iso_w1_hits = []

    def ttse__on_start(self):
        self.t_yend = ttTimerEveryYear(month="december", day=-1, time_str="23:59:59", name="year_end")
        self.t_feb_mon = ttTimerEveryYear(
            month="february", day="monday", in_week=-1, time_str="09:56:45", name="last_feb_mon"
        )
        self.t_iso = ttTimerEveryYear(week=1, day="tuesday", hour=8, name="iso_w1_tue")
        self.log("Yearly timers ready", markers=["YEAR_READY"])

    def ttse__on_year_end(self, parcel: ttTimerParcel):
        self.year_end_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Year end", markers=[f"YEND_{len(self.year_end_hits)}"])

    def ttse__on_last_feb_mon(self, parcel: ttTimerParcel):
        self.last_feb_mon_hits.append(_wall_dt(parcel.trigger_at))
        self.log("Last Feb Mon", markers=[f"FEBMON_{len(self.last_feb_mon_hits)}"])

    def ttse__on_iso_w1_tue(self, parcel: ttTimerParcel):
        self.iso_w1_hits.append(_wall_dt(parcel.trigger_at))
        self.log("ISO W1 Tue", markers=[f"ISOW1_{len(self.iso_w1_hits)}"])


class YearlyScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.sched = YearlyScheduledTonic()


def test_every_year_absolute_weekday_and_iso_week():
    # Anchor on 2025-12-29 00:00:00 (Monday of ISO 2026-W01!)
    anchor_dt = datetime(2025, 12, 29, 0, 0, 0)
    target_dt = datetime(2027, 3, 1, 0, 0, 0)
    app = YearlyScheduledFormula()
    ttTime.set_virtual_epoch(anchor_dt.timestamp())

    try:
        scenario = (
            app.distiller.create_scenario("Yearly Scheduled Timers")
            .add_step("Ready & Advance Across 2026->2027")
                .expect(tonic="YearSched", on_log_marker="YEAR_READY")
                .on_match(fast_forward_sec=target_dt.timestamp() - anchor_dt.timestamp())
                .end_step()
            .add_step("Verify All 2-Year Triggers")
                .expect(tonic="YearSched", on_log_marker="YEND_2")
                .and_expect(tonic="YearSched", on_log_marker="FEBMON_2")
                .and_expect(tonic="YearSched", on_log_marker="ISOW1_2")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        assert app.sched.year_end_hits == [
            datetime(2025, 12, 31, 23, 59, 59),
            datetime(2026, 12, 31, 23, 59, 59),
        ]

        # Last Monday of February in 2026 (Feb 23) and 2027 (Feb 22)
        assert app.sched.last_feb_mon_hits == [
            datetime(2026, 2, 23, 9, 56, 45),
            datetime(2027, 2, 22, 9, 56, 45),
        ]

        # ISO Week 1 Tuesday: 2026-W01-Tue is 2025-12-30; 2027-W01-Tue is 2027-01-05
        assert app.sched.iso_w1_hits == [
            datetime(2025, 12, 30, 8, 0, 0),
            datetime(2027, 1, 5, 8, 0, 0),
        ]
    finally:
        app.finish_distilling(reset_framework=True)


# ==============================================================================
# TEST 4: Validation Errors & Control Methods (start / stop / restart)
# ==============================================================================
class ValidationTonic(ttTonic):
    def __init__(self):
        super().__init__(name="ValTonic")
        self.validation_passed = False

    def ttse__on_start(self):
        with pytest.raises(ValueError, match="Both month and week"):
            ttTimerEveryYear(month=1, week=1, day=1)

        with pytest.raises(ValueError, match="Invalid month"):
            ttTimerEveryYear(month=13, day=1)

        with pytest.raises(ValueError, match="Invalid month"):
            ttTimerEveryYear(month="notamonth", day=1)

        with pytest.raises(ValueError, match="Invalid week"):
            ttTimerEveryYear(week=54, day="monday")

        with pytest.raises(ValueError, match="Invalid day"):
            ttTimerEveryMonth(day=0)

        with pytest.raises(ValueError, match="Invalid weekday"):
            ttTimerEveryWeek(day=7)

        with pytest.raises(ValueError, match="Too many time elements"):
            ttTimerEveryHour(time_str="01:02:03")

        with pytest.raises(ValueError, match="Invalid hour"):
            ttTimerEveryDay(hour=24)

        # Verify start() on running timer raises RuntimeError, while stop()/restart() work
        tmr = ttTimerEveryMinute(second=10, name="ctrl_tmr")
        with pytest.raises(RuntimeError, match="already running"):
            tmr.start()
        tmr.stop()
        assert tmr.trigger_at == -1
        tmr.restart()
        assert tmr.trigger_at >= 0
        tmr.remove()

        self.validation_passed = True
        self.log("Validation checks passed", markers=["VAL_OK"])

    def ttse__on_timer(self, parcel: ttTimerParcel):
        pass


class ValidationScheduledFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }

    def creating_starting_tonics(self):
        self.val = ValidationTonic()


def test_scheduled_timer_validation_and_controls():
    app = ValidationScheduledFormula()
    try:
        scenario = (
            app.distiller.create_scenario("Scheduled Timer Validation")
            .add_step("Verify Validation")
                .expect(tonic="ValTonic", on_log_marker="VAL_OK")
                .on_match(dassert=("validation_passed", True))
                .end_step()
        )
        assert scenario.execute(timeout_sec=2.0).result() is True
    finally:
        app.finish_distilling(reset_framework=True)