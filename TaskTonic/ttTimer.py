# ttTimer.py
from .ttDrop import ttDrop


class _ttPeriodicTimer(ttDrop):
    """Internal base for periodic timers."""

    def __init__(
        self,
        seconds=0.0,
        minutes=0.0,
        hours=0.0,
        days=0.0,
        name=None,
        on_trigger=None,
        payload=None,
    ):
        super().__init__(name=name, on_trigger=on_trigger, payload=payload)
        self.period = days * 86400.0 + hours * 3600.0 + minutes * 60.0 + seconds
        self.start()

    def _get_tonic_trigger(self):
        """Searches the parent tonic for a timer callback (most specific first)."""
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

    def start(self):
        if self.period <= 0:
            self.trigger_at = -1
            return self

        if self.trigger_at == -1:
            if self.my_tonic.life_cycle.is_in_use():
                if not hasattr(self.my_tonic, "_my_drops"):
                    self.my_tonic._my_drops = set()
                self.my_tonic._my_drops.add(self)
            self.trigger_at = self.catalyst.now() + self.period
            self.catalyst.add_drop(self)
        else:
            raise RuntimeError(f"Cannot start an already running timer ({self.name})")

        return self

    def stop(self):
        self.trigger_at = -1
        self.catalyst.remove_drop(self)
        return self

    def restart(self):
        self.stop()
        self.start()
        return self

    def change_timer(self, seconds=0.0, minutes=0.0, hours=0.0, days=0.0):
        self.period = days * 86400.0 + hours * 3600.0 + minutes * 60.0 + seconds
        return self


class ttTimerSingleShot(_ttPeriodicTimer):
    def reload(self, reference_time):
        self.remove()


class ttTimerRepeat(_ttPeriodicTimer):
    def reload(self, reference_time):
        self.trigger_at += self.period


class ttTimerPausing(_ttPeriodicTimer):
    def __init__(
        self,
        seconds=0.0,
        minutes=0.0,
        hours=0.0,
        days=0.0,
        name=None,
        on_trigger=None,
        payload=None,
        start_paused=False,
    ):
        super().__init__(
            seconds=seconds,
            minutes=minutes,
            hours=hours,
            days=days,
            name=name,
            on_trigger=on_trigger,
            payload=payload,
        )

        self.paused_at = -1
        if start_paused:
            self.pause()

    def reload(self, reference_time):
        self.paused_at = self.trigger_at
        self.trigger_at = -1

    def pause(self):
        if self.paused_at != -1:
            return self

        self.paused_at = self.catalyst.now()

        if self.trigger_at == -1:
            return self

        self.catalyst.remove_drop(self)
        return self

    def resume(self):
        if self.paused_at == -1 or self.period == 0:
            return self

        if self.trigger_at == -1:
            self.trigger_at = self.catalyst.now() + self.period
        else:
            self.trigger_at += self.catalyst.now() - self.paused_at

        self.paused_at = -1
        self.catalyst.add_drop(self)
        return self