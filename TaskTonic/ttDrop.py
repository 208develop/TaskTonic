# ttDrop.py
from .ttParcel import ttTimerParcel


class ttDrop:
    """
    Lightweight base class for Catalyst-linked asynchronous helpers (Timers, Store Watchers/Collectors).
    Owned strictly by its parent Tonic and automatically cleaned up on Tonic finish().
    """

    def __init__(self, name=None, on_trigger=None, payload=None):
        self.name = name or self.__class__.__name__
        assert_not_in_init(f"create drop '{self.name}'")
        self.trigger_at = -1
        self.payload = payload

        self.my_tonic = ttTonic._get_creating_tonic()
        if self.my_tonic is None:
            self.my_tonic = ttLedger().context.get_base()

        if not self.my_tonic:
            raise RuntimeError(f"'{self.name}' must be created within a ttTonic scope.")

        self.catalyst = self.my_tonic.catalyst
        self.on_trigger = on_trigger if on_trigger else self._get_tonic_trigger()

        if self.on_trigger is None:
            raise AttributeError(
                f"'{self.my_tonic.name}' has no valid callback for '{self.name}'"
            )

        if not hasattr(self.my_tonic, "_my_drops"):
            self.my_tonic._my_drops = set()

        self.my_tonic._my_drops.add(self)

    def _get_tonic_trigger(self):
        """Searches the parent tonic for a fallback method."""
        clean_name = self.name.strip().lower().replace(" ", "_")

        return getattr(
            self.my_tonic,
            f"ttse__on_{clean_name}",
            getattr(self.my_tonic, "ttse__on_drop", None),
        )

    def remove(self):
        """Unregisters the drop from both the tonic and the catalyst."""
        self.trigger_at = -1

        drops_set = getattr(self.my_tonic, "_my_drops", None)
        if drops_set is not None:
            drops_set.discard(self)

        if hasattr(self.catalyst, "remove_drop"):
            self.catalyst.remove_drop(self)

    def process(self, reference_time):
        """Called by the Catalyst. Returns the wait time (delta) in seconds."""
        if reference_time >= self.trigger_at:
            parcel = ttTimerParcel(
                name=self.name,
                payload=self.payload,
                trigger_at=self.trigger_at,
            )
            self.on_trigger(parcel)
            self.reload(reference_time)
            return 0.0

        return self.trigger_at - reference_time

    def reload(self, reference_time):
        """Must be overridden by specific timed drops to recalculate the next trigger."""
        raise NotImplementedError()

    def __lt__(self, other):
        """Used for bisect sorting in the Catalyst drops list."""
        return self.trigger_at < other.trigger_at


from .ttContext import assert_not_in_init
from .ttLedger import ttLedger
from .ttTonic import ttTonic