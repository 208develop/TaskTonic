# TaskTonic/ttCraft/ttTimerScheduled.py
import calendar as cal
from datetime import date, datetime, timedelta
import math
import time
from typing import Optional

from TaskTonic.ttDrop import ttDrop
from TaskTonic.ttLedger import ttTime


def stime(timestamp: float) -> str:
    """Formats a wall-clock Unix timestamp into a readable weekday/date/time string."""
    tm = time.localtime(timestamp)
    day_abbr = ttTimerScheduled.days[tm.tm_wday + 7]
    return (
        f"{day_abbr} {tm.tm_year:04d}-{tm.tm_mon:02d}-{tm.tm_mday:02d} "
        f"{tm.tm_hour:02d}:{tm.tm_min:02d}:{tm.tm_sec:02d}"
    )


class ttTimerScheduled(ttDrop):
    """
    Base class for wall-clock scheduled calendar timers in TaskTonic v0.3.
    Supports both real-time wall-clock operation and deterministic virtual time testing
    via ttTime.wall_offset().
    """

    months = [
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",
        "jan", "feb", "mar", "apr", "may", "jun",
        "jul", "aug", "sep", "oct", "nov", "dec",
    ]
    days = [
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        "mon", "tue", "wed", "thu", "fri", "sat", "sun",
    ]

    def __init__(
        self,
        name=None,
        month=None,
        week=None,
        day=None,
        in_week=None,
        hour=None,
        minute=None,
        second=None,
        time_str=None,
        t_units=3,
        on_trigger=None,
        payload=None,
        _by_weekday=False,
    ):
        super().__init__(name=name, on_trigger=on_trigger, payload=payload)

        self._month: Optional[int] = None
        self._week: Optional[int] = None
        self._day: Optional[int] = None
        self._in_week: Optional[int] = None
        self._by_weekday: bool = _by_weekday
        self._hour: Optional[int] = None
        self._minute: Optional[int] = None
        self._second: float = 0.0
        self._wall_trigger_at: float = -1.0

        self._parse_month_and_week(month, week)
        self._parse_day_and_in_week(day, in_week)
        self._parse_time_fields(hour, minute, second, time_str, t_units)

        self.start()

    def _parse_month_and_week(self, month, week):
        if month is not None and week is not None:
            raise ValueError("Both month and week given; specify only one.")

        if month is not None:
            if isinstance(month, int) and not isinstance(month, bool):
                if month < 1 or month > 12:
                    raise ValueError(f'Invalid month (1..12): "{month}"')
                self._month = month
            elif isinstance(month, str):
                clean_month = month.strip().lower()
                if clean_month in self.months:
                    self._month = self.months.index(clean_month) % 12 + 1
                else:
                    raise ValueError(f'Invalid month: "{month}"')
            else:
                raise ValueError(f'Invalid month: "{month}"')

        if week is not None:
            if isinstance(week, int) and not isinstance(week, bool):
                if week < 1 or week > 53:
                    raise ValueError(f'Invalid week (1..53): "{week}"')
                self._week = week
            else:
                raise ValueError(f'Invalid week: "{week}"')

    def _parse_day_and_in_week(self, day, in_week):
        if day is None:
            if in_week is not None:
                raise ValueError("in_week cannot be specified without day.")
            return

        if isinstance(day, int) and not isinstance(day, bool):
            self._day = day
            if self._by_weekday or in_week is not None:
                if day < 0 or day > 6:
                    raise ValueError(f'Invalid weekday (0..6): "{day}"')
            else:
                if day == 0 or day < -31 or day > 31:
                    raise ValueError(f'Invalid day (1..31 or -1..-31): "{day}"')
        elif isinstance(day, str):
            clean_day = day.strip().lower()
            if clean_day in self.days:
                self._day = self.days.index(clean_day) % 7
                if not self._by_weekday and in_week is None:
                    in_week = 1
            else:
                raise ValueError(f'Invalid day: "{day}"')
        else:
            raise ValueError(f'Invalid day: "{day}"')

        if in_week is not None:
            if not isinstance(in_week, int) or isinstance(in_week, bool) or in_week == 0:
                raise ValueError(f'Invalid in_week (non-zero int): "{in_week}"')
            if self._day < 0 or self._day > 6:
                raise ValueError(f'Invalid day (0..6 when in_week given): "{day}"')
            self._in_week = in_week

    def _parse_time_fields(self, hour, minute, second, time_str, t_units):
        if hour is not None:
            if not isinstance(hour, int) or isinstance(hour, bool):
                raise ValueError("hour must be an integer.")
            if t_units < 3:
                raise ValueError("Too many time elements for this timer (hour not supported).")
            if hour < 0 or hour > 23:
                raise ValueError(f'Invalid hour (0..23): "{hour}"')
            self._hour = hour
            self._minute = 0
            self._second = 0.0

        if minute is not None:
            if not isinstance(minute, int) or isinstance(minute, bool):
                raise ValueError("minute must be an integer.")
            if t_units < 2:
                raise ValueError("Too many time elements for this timer (minute not supported).")
            if minute < 0 or minute > 59:
                raise ValueError(f'Invalid minute (0..59): "{minute}"')
            self._minute = minute
            self._second = 0.0

        if second is not None:
            if not isinstance(second, (int, float)) or isinstance(second, bool):
                raise ValueError("second must be an int or float.")
            if second < 0 or second >= 60:
                raise ValueError(f'Invalid second (0..59.999): "{second}"')
            self._second = float(second)

        if time_str is not None:
            if not isinstance(time_str, str):
                raise ValueError("time_str must be a string.")
            parts = time_str.strip().split(":")
            if len(parts) > t_units:
                raise ValueError(f'Too many time elements in time_str "{time_str}".')
            try:
                parsed = []
                for idx, part in enumerate(parts):
                    is_last = idx == len(parts) - 1
                    if is_last and "." in part:
                        parsed.append(float(part))
                    else:
                        parsed.append(int(part))
            except ValueError as exc:
                raise ValueError(f'Invalid time_str "{time_str}": {exc}')

            while len(parsed) < t_units:
                parsed.append(0)

            if t_units == 1:
                sec_val = float(parsed[0])
                if sec_val < 0 or sec_val >= 60:
                    raise ValueError(f'Invalid second in time_str "{time_str}".')
                self._second = sec_val
            elif t_units == 2:
                min_val, sec_val = int(parsed[0]), float(parsed[1])
                if min_val < 0 or min_val > 59 or sec_val < 0 or sec_val >= 60:
                    raise ValueError(f'Invalid minute/second in time_str "{time_str}".')
                self._minute = min_val
                self._second = sec_val
            elif t_units == 3:
                hr_val, min_val, sec_val = int(parsed[0]), int(parsed[1]), float(parsed[2])
                if hr_val < 0 or hr_val > 23 or min_val < 0 or min_val > 59 or sec_val < 0 or sec_val >= 60:
                    raise ValueError(f'Invalid hour/minute/second in time_str "{time_str}".')
                self._hour = hr_val
                self._minute = min_val
                self._second = sec_val

    def _get_tonic_trigger(self):
        """Most-specific-first routing: ttse__on_tmr_<name> -> ttse__on_<name> -> ttse__on_timer."""
        clean_name = self.name.strip().lower().replace(" ", "_")
        return getattr(
            self.my_tonic,
            f"ttse__on_tmr_{clean_name}",
            getattr(
                self.my_tonic,
                f"ttse__on_{clean_name}",
                getattr(self.my_tonic, "ttse__on_timer", None),
            ),
        )

    def _build_local_timestamp(self, target_date: date) -> float:
        sec_int = int(self._second)
        sec_frac = self._second - sec_int
        dt = datetime(
            target_date.year,
            target_date.month,
            target_date.day,
            self._hour if self._hour is not None else 0,
            self._minute if self._minute is not None else 0,
            sec_int,
        )
        return dt.timestamp() + sec_frac

    def _resolve_day_in_month(self, year: int, month: int) -> int:
        first_wday, days_in_month = cal.monthrange(year, month)

        if self._in_week is None:
            if self._day > 0:
                return min(days_in_month, self._day)
            return max(1, days_in_month + self._day + 1)

        first_match = 1 + (7 + self._day - first_wday) % 7
        last_match = first_match + ((days_in_month - first_match) // 7) * 7
        if self._in_week > 0:
            return min(last_match, first_match + (self._in_week - 1) * 7)
        return max(first_match, last_match - (-self._in_week - 1) * 7)

    def start(self):
        if self.trigger_at != -1:
            raise RuntimeError(f"Cannot start an already running timer ({self.name})")

        if self.my_tonic.life_cycle.is_in_use():
            if not hasattr(self.my_tonic, "_my_drops"):
                self.my_tonic._my_drops = set()
            self.my_tonic._my_drops.add(self)

        offset = ttTime.wall_offset()
        wall_now = self.catalyst.now() + offset
        self._wall_trigger_at = -1.0

        self._wall_trigger_at = self._compute_first_wall_trigger(wall_now)
        while self._wall_trigger_at <= wall_now:
            self._wall_trigger_at = self._compute_next_wall_trigger(self._wall_trigger_at)

        self.trigger_at = self._wall_trigger_at - offset
        self.catalyst.add_drop(self)
        return self

    def stop(self):
        self.trigger_at = -1
        self._wall_trigger_at = -1.0
        self.catalyst.remove_drop(self)
        return self

    def restart(self):
        self.stop()
        self.start()
        return self

    def remove(self):
        self._wall_trigger_at = -1.0
        super().remove()

    def reload(self, reference_time: float):
        """Called by ttDrop.process() after firing; advances trigger_at to the next occurrence."""
        offset = ttTime.wall_offset()
        self._wall_trigger_at = self._compute_next_wall_trigger(self._wall_trigger_at)
        self.trigger_at = self._wall_trigger_at - offset

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        raise NotImplementedError()

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        raise NotImplementedError()

    def __str__(self):
        text = self.__class__.__name__[:20].ljust(21)
        if self._month is not None:
            text += self.months[self._month - 1]
            if self._in_week is not None:
                text += f", {self.days[self._day]} {self._in_week}"
            else:
                text += f" {self._day}"
        elif self._week is not None:
            text += f"week {self._week}, {self.days[self._day]}"
        elif self._day is not None:
            if self._by_weekday:
                text += self.days[self._day]
            elif self._in_week is not None:
                text += f"{self.days[self._day]}, {self._in_week}"
            else:
                text += f"day {self._day}"

        text = text.ljust(45)
        text += f"{self._hour:02d}:" if self._hour is not None else "   "
        text += f"{self._minute:02d}:" if self._minute is not None else "   "
        if self._second.is_integer():
            text += f"{int(self._second):02d}"
        else:
            text += f"{self._second:05.2f}"
        exp_str = stime(self._wall_trigger_at) if self._wall_trigger_at >= 0 else "-1"
        text += f",  expires @ {exp_str}"
        return text


class ttTimerEveryYear(ttTimerScheduled):
    """Fires once every year on a specific month/day, weekday-in-month, or ISO week/day."""

    def __init__(
        self,
        name=None,
        month=None,
        week=None,
        day=None,
        in_week=None,
        hour=0,
        minute=0,
        second=0,
        time_str=None,
        on_trigger=None,
        payload=None,
    ):
        if month is None and week is None:
            raise ValueError("ttTimerEveryYear requires either 'month' or 'week'.")
        if day is None:
            raise ValueError("ttTimerEveryYear requires 'day'.")

        self._scheduled_year: int = 0
        super().__init__(
            name=name,
            month=month,
            week=week,
            day=day,
            in_week=in_week,
            hour=hour,
            minute=minute,
            second=second,
            time_str=time_str,
            t_units=3,
            on_trigger=on_trigger,
            payload=payload,
            _by_weekday=(week is not None),
        )

    def _trigger_for_year(self, year: int) -> float:
        if self._week is not None:
            max_iso_week = date(year, 12, 28).isocalendar().week
            eff_week = min(self._week, max_iso_week)
            target_date = date.fromisocalendar(year, eff_week, self._day + 1)
        else:
            day_num = self._resolve_day_in_month(year, self._month)
            target_date = date(year, self._month, day_num)
        return self._build_local_timestamp(target_date)

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        dt = datetime.fromtimestamp(wall_now)
        if self._week is not None:
            self._scheduled_year = dt.isocalendar().year
        else:
            self._scheduled_year = dt.year
        return self._trigger_for_year(self._scheduled_year)

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        self._scheduled_year += 1
        return self._trigger_for_year(self._scheduled_year)


class ttTimerEveryMonth(ttTimerScheduled):
    """Fires once every month on a specific day (1..31, -1..-31) or weekday-in-month."""

    def __init__(
        self,
        name=None,
        day=None,
        in_week=None,
        hour=0,
        minute=0,
        second=0,
        time_str=None,
        on_trigger=None,
        payload=None,
    ):
        if day is None:
            raise ValueError("ttTimerEveryMonth requires 'day'.")

        self._scheduled_year: int = 0
        self._scheduled_month: int = 0
        super().__init__(
            name=name,
            month=None,
            week=None,
            day=day,
            in_week=in_week,
            hour=hour,
            minute=minute,
            second=second,
            time_str=time_str,
            t_units=3,
            on_trigger=on_trigger,
            payload=payload,
        )

    def _trigger_for_month(self, year: int, month: int) -> float:
        day_num = self._resolve_day_in_month(year, month)
        return self._build_local_timestamp(date(year, month, day_num))

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        dt = datetime.fromtimestamp(wall_now)
        self._scheduled_year = dt.year
        self._scheduled_month = dt.month
        return self._trigger_for_month(self._scheduled_year, self._scheduled_month)

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        if self._scheduled_month == 12:
            self._scheduled_year += 1
            self._scheduled_month = 1
        else:
            self._scheduled_month += 1
        return self._trigger_for_month(self._scheduled_year, self._scheduled_month)


class ttTimerEveryWeek(ttTimerScheduled):
    """Fires once every week on a specific weekday (0..6 or 'monday'..'sunday')."""

    def __init__(
        self,
        name=None,
        day=None,
        hour=0,
        minute=0,
        second=0,
        time_str=None,
        on_trigger=None,
        payload=None,
    ):
        if day is None:
            raise ValueError("ttTimerEveryWeek requires 'day'.")

        self._scheduled_date: Optional[date] = None
        super().__init__(
            name=name,
            month=None,
            week=None,
            day=day,
            in_week=None,
            hour=hour,
            minute=minute,
            second=second,
            time_str=time_str,
            t_units=3,
            on_trigger=on_trigger,
            payload=payload,
            _by_weekday=True,
        )

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        dt = datetime.fromtimestamp(wall_now)
        days_ahead = (self._day - dt.weekday()) % 7
        self._scheduled_date = dt.date() + timedelta(days=days_ahead)
        return self._build_local_timestamp(self._scheduled_date)

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        self._scheduled_date = self._scheduled_date + timedelta(days=7)
        return self._build_local_timestamp(self._scheduled_date)


class ttTimerEveryDay(ttTimerScheduled):
    """Fires once every day at the specified wall-clock hour/minute/second."""

    def __init__(
        self,
        name=None,
        hour=0,
        minute=0,
        second=0,
        time_str=None,
        on_trigger=None,
        payload=None,
    ):
        self._scheduled_date: Optional[date] = None
        super().__init__(
            name=name,
            month=None,
            week=None,
            day=None,
            in_week=None,
            hour=hour,
            minute=minute,
            second=second,
            time_str=time_str,
            t_units=3,
            on_trigger=on_trigger,
            payload=payload,
        )

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        dt = datetime.fromtimestamp(wall_now)
        self._scheduled_date = dt.date()
        return self._build_local_timestamp(self._scheduled_date)

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        self._scheduled_date = self._scheduled_date + timedelta(days=1)
        return self._build_local_timestamp(self._scheduled_date)


class ttTimerEveryHour(ttTimerScheduled):
    """Fires once every hour at the specified minute and second."""

    def __init__(
        self,
        name=None,
        minute=0,
        second=0,
        time_str=None,
        on_trigger=None,
        payload=None,
    ):
        super().__init__(
            name=name,
            month=None,
            week=None,
            day=None,
            in_week=None,
            hour=None,
            minute=minute,
            second=second,
            time_str=time_str,
            t_units=2,
            on_trigger=on_trigger,
            payload=payload,
        )

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        dt = datetime.fromtimestamp(wall_now)
        sec_int = int(self._second)
        sec_frac = self._second - sec_int
        cand = dt.replace(minute=self._minute, second=sec_int, microsecond=0).timestamp()
        return cand + sec_frac

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        return prev_wall_trigger + 3600.0


class ttTimerEveryMinute(ttTimerScheduled):
    """Fires once every minute at the specified second (int or float)."""

    def __init__(
        self,
        name=None,
        second=0,
        time_str=None,
        on_trigger=None,
        payload=None,
    ):
        super().__init__(
            name=name,
            month=None,
            week=None,
            day=None,
            in_week=None,
            hour=None,
            minute=None,
            second=second,
            time_str=time_str,
            t_units=1,
            on_trigger=on_trigger,
            payload=payload,
        )

    def _compute_first_wall_trigger(self, wall_now: float) -> float:
        return math.floor(wall_now / 60.0) * 60.0 + self._second

    def _compute_next_wall_trigger(self, prev_wall_trigger: float) -> float:
        return prev_wall_trigger + 60.0