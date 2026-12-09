# ttParcel.py
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple


_PRIMITIVE_TYPES = (int, float, str, bool, bytes, type(None))


def _is_numeric(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


class ttParcel:
    """
    Lightweight, __slots__-based base class for standardized TaskTonic event payloads.
    Safe-by-default across Catalyst thread boundaries: copies non-primitive attributes
    via copy_fn unless a subclass explicitly overrides _tt_safe_copy().
    """
    _tt_thread_safe = True
    __slots__ = ()

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttParcel":
        cls = self.__class__
        if cls is ttParcel:
            return self

        slot_names: List[str] = []
        for base in cls.__mro__:
            slots = getattr(base, "__slots__", ())
            if isinstance(slots, str):
                slot_names.append(slots)
            else:
                slot_names.extend(slots)

        needs_copy = False
        for name in slot_names:
            val = getattr(self, name, None)
            if not isinstance(val, _PRIMITIVE_TYPES):
                needs_copy = True
                break

        has_dict = hasattr(self, "__dict__") and bool(self.__dict__)
        if not needs_copy and not has_dict:
            return self

        clone = cls.__new__(cls)
        for name in slot_names:
            if hasattr(self, name):
                setattr(clone, name, copy_fn(getattr(self, name)))
        if has_dict:
            for k, v in self.__dict__.items():
                setattr(clone, k, copy_fn(v))
        return clone


class ttTimerParcel(ttParcel):
    """Event parcel delivered to timer Sparkles (ttse__on_tmr_<name>, ttse__on_<name>, ttse__on_timer)."""
    __slots__ = ("name", "payload", "trigger_at")

    def __init__(self, name: str, payload: Any = None, trigger_at: float = 0.0):
        self.name = name
        self.payload = payload
        self.trigger_at = trigger_at

    @property
    def val(self) -> Any:
        return self.payload

    @property
    def parcel(self) -> Any:
        return self.payload

    def get(self, key: str, default: Any = None) -> Any:
        if isinstance(self.payload, dict):
            return self.payload.get(key, default)
        return default

    def __getitem__(self, key: str) -> Any:
        if isinstance(self.payload, dict):
            return self.payload[key]
        raise TypeError(f"ttTimerParcel.payload is {type(self.payload).__name__}, not a dict.")

    def __contains__(self, key: str) -> bool:
        if isinstance(self.payload, dict):
            return key in self.payload
        return False

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttTimerParcel":
        if isinstance(self.payload, _PRIMITIVE_TYPES):
            return self
        return ttTimerParcel(
            name=self.name,
            payload=copy_fn(self.payload),
            trigger_at=self.trigger_at,
        )

    def __repr__(self) -> str:
        if self.payload is not None:
            return f"<ttTimerParcel '{self.name}' payload={self.payload!r}>"
        return f"<ttTimerParcel '{self.name}'>"


class ttStoreParcel(ttParcel):
    """
    Frozen event snapshot delivered by ttStoreWatch and ttStoreCollector.
    Provides current/previous values, batch samples, ringbuffer history, drop counts,
    and on-demand statistics without exposing mutable internal buffers.
    """
    __slots__ = (
        "_store",
        "path",
        "val",
        "prev",
        "prev_notified",
        "source",
        "base_path",
        "trigger_path",
        "count",
        "dropped",
        "samples",
        "_history",
        "timestamp",
        "prev_notified_at",
        "reason",
    )

    def __init__(
        self,
        store: Any,
        path: str,
        val: Any,
        prev: Any = None,
        prev_notified: Any = None,
        source: Optional[str] = None,
        base_path: str = "",
        trigger_path: Optional[str] = None,
        count: int = 1,
        dropped: int = 0,
        samples: Optional[Tuple[Any, ...]] = None,
        history: Optional[Tuple[Any, ...]] = None,
        timestamp: float = 0.0,
        prev_notified_at: Optional[float] = None,
        reason: str = "change",
    ):
        self._store = store
        self.path = path
        self.val = val
        self.prev = prev
        self.prev_notified = prev_notified
        self.source = source
        self.base_path = base_path
        self.trigger_path = trigger_path if trigger_path is not None else path
        self.count = count
        self.dropped = dropped
        self.samples = samples if samples is not None else ((val,) if count > 0 else ())
        self._history = history
        self.timestamp = timestamp
        self.prev_notified_at = prev_notified_at
        self.reason = reason

    @property
    def old(self) -> Any:
        return self.prev

    @property
    def parcel(self) -> Any:
        return self.val

    @property
    def payload(self) -> Any:
        return self.val

    @property
    def delta_since_notify(self) -> Optional[float]:
        if _is_numeric(self.val) and _is_numeric(self.prev_notified):
            return self.val - self.prev_notified
        return None

    @property
    def dt(self) -> Optional[float]:
        if self.prev_notified_at is not None:
            return self.timestamp - self.prev_notified_at
        return None

    @property
    def subpath(self) -> str:
        if not self.base_path:
            return self.path
        if self.path == self.base_path:
            return ""
        prefix = f"{self.base_path}/"
        if self.path.startswith(prefix):
            return self.path[len(prefix):]
        return self.path

    @property
    def key(self) -> str:
        if not self.path:
            return ""
        return self.path.rsplit("/", 1)[-1]

    @property
    def trigger_key(self) -> str:
        if not self.trigger_path:
            return ""
        return self.trigger_path.rsplit("/", 1)[-1]

    @property
    def node(self) -> Any:
        return self._store.at(self.path)

    @property
    def list_root(self) -> Any:
        return self.node.list_root

    def history(self, n: Optional[int] = None) -> List[Any]:
        if self._history is None:
            if not self.samples:
                return []
            src = self.samples
        else:
            src = self._history

        if n is None:
            return list(src)
        if n <= 0:
            return []
        return list(src[-n:])

    def get_back(self, steps: int) -> Any:
        if steps < 0:
            return None
        if self._history is not None:
            if steps < len(self._history):
                return self._history[-1 - steps]
            return None
        if steps == 0:
            return self.val
        if steps == 1:
            return self.prev
        return None

    def _numeric_window(self, window: Optional[int] = None) -> List[float]:
        seq = self.samples if window is None else self.history(window)
        return [x for x in seq if _is_numeric(x)]

    def avg(self, window: Optional[int] = None) -> Optional[float]:
        nums = self._numeric_window(window)
        if not nums:
            return None
        return sum(nums) / len(nums)

    def min(self, window: Optional[int] = None) -> Optional[float]:
        nums = self._numeric_window(window)
        if not nums:
            return None
        return min(nums)

    def max(self, window: Optional[int] = None) -> Optional[float]:
        nums = self._numeric_window(window)
        if not nums:
            return None
        return max(nums)

    def sum(self, window: Optional[int] = None) -> Optional[float]:
        nums = self._numeric_window(window)
        if not nums:
            return None
        return sum(nums)

    def with_val(self, new_val: Any, count: Optional[int] = None) -> "ttStoreParcel":
        return ttStoreParcel(
            store=self._store,
            path=self.path,
            val=new_val,
            prev=self.prev,
            prev_notified=self.prev_notified,
            source=self.source,
            base_path=self.base_path,
            trigger_path=self.trigger_path,
            count=self.count if count is None else count,
            dropped=self.dropped,
            samples=self.samples,
            history=self._history,
            timestamp=self.timestamp,
            prev_notified_at=self.prev_notified_at,
            reason=self.reason,
        )

    def get(self, key: str, default: Any = None) -> Any:
        if isinstance(self.val, dict):
            return self.val.get(key, default)
        return default

    def __getitem__(self, key: str) -> Any:
        if isinstance(self.val, dict):
            return self.val.get(key)
        raise TypeError(f"ttStoreParcel.val is {type(self.val).__name__}, not a dict.")

    def __contains__(self, key: str) -> bool:
        if isinstance(self.val, dict):
            return key in self.val
        return False

    def __iter__(self) -> Iterator[Any]:
        return iter(self.samples)

    def __len__(self) -> int:
        return len(self.samples)

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttStoreParcel":
        all_prim = (
            isinstance(self.val, _PRIMITIVE_TYPES)
            and isinstance(self.prev, _PRIMITIVE_TYPES)
            and isinstance(self.prev_notified, _PRIMITIVE_TYPES)
            and all(isinstance(x, _PRIMITIVE_TYPES) for x in self.samples)
            and (
                self._history is None
                or all(isinstance(x, _PRIMITIVE_TYPES) for x in self._history)
            )
        )
        if all_prim:
            return self

        return ttStoreParcel(
            store=self._store,
            path=self.path,
            val=copy_fn(self.val),
            prev=copy_fn(self.prev),
            prev_notified=copy_fn(self.prev_notified),
            source=self.source,
            base_path=self.base_path,
            trigger_path=self.trigger_path,
            count=self.count,
            dropped=self.dropped,
            samples=tuple(copy_fn(x) for x in self.samples),
            history=(
                tuple(copy_fn(x) for x in self._history)
                if self._history is not None
                else None
            ),
            timestamp=self.timestamp,
            prev_notified_at=self.prev_notified_at,
            reason=self.reason,
        )

    def __repr__(self) -> str:
        if self.count > 1:
            return (
                f"<ttStoreParcel '{self.path}': {self.val!r} "
                f"(count={self.count}, reason={self.reason})>"
            )
        return f"<ttStoreParcel '{self.path}': {self.val!r} (prev={self.prev!r})>"

class ttServiceParcel(ttParcel):
    """
    Event parcel delivered to SERVICE lifecycle hooks on the Service's own Catalyst:
      - ttse__on_service_base_added(self, parcel)
      - ttse__on_remove_service_base(self, parcel)
    """
    __slots__ = ("client", "args", "kwargs", "client_count", "is_new_client")

    def __init__(
        self,
        client: Any,
        args: Tuple[Any, ...] = (),
        kwargs: Optional[Dict[str, Any]] = None,
        client_count: int = 0,
        is_new_client: bool = False,
    ):
        self.client = client
        self.args = args
        self.kwargs = kwargs if kwargs is not None else {}
        self.client_count = client_count
        self.is_new_client = is_new_client

    @property
    def is_first(self) -> bool:
        """True when this event resulted in the first active client (count == 1)."""
        return self.client_count == 1

    @property
    def is_last(self) -> bool:
        """True when no active clients remain after disconnect (count == 0)."""
        return self.client_count == 0

    def get(self, key: str, default: Any = None) -> Any:
        return self.kwargs.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self.kwargs[key]

    def __contains__(self, key: str) -> bool:
        return key in self.kwargs

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttServiceParcel":
        if not self.args and not self.kwargs:
            return self
        return ttServiceParcel(
            client=self.client,
            args=copy_fn(self.args),
            kwargs=copy_fn(self.kwargs),
            client_count=self.client_count,
            is_new_client=self.is_new_client,
        )

    def __repr__(self) -> str:
        c_name = getattr(self.client, "name", repr(self.client))
        return (
            f"<ttServiceParcel client='{c_name}' "
            f"count={self.client_count} new={self.is_new_client}>"
        )


class ttInfusionParcel(ttParcel):
    """
    Event parcel delivered to ttse__on_infusion_finished(self, parcel)
    when a non-crucial child Tonic finishes.
    """
    __slots__ = ("infusion", "name", "id")

    def __init__(self, infusion: Any):
        self.infusion = infusion
        self.name = getattr(infusion, "name", "")
        self.id = getattr(infusion, "id", None)

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttInfusionParcel":
        return self

    def __repr__(self) -> str:
        return f"<ttInfusionParcel '{self.name}' id={self.id}>"

class ttStartParcel(ttParcel):
    """
    Lazy event parcel delivered to ttse__on_start(self, parcel) when the handler
    accepts a parcel parameter. Not allocated when ttse__on_start(self) takes no args.
    """
    __slots__ = ("args", "kwargs", "payload")

    def __init__(
        self,
        args: Tuple[Any, ...] = (),
        kwargs: Optional[Dict[str, Any]] = None,
        payload: Any = None,
    ):
        self.args = args
        self.kwargs = kwargs if kwargs is not None else {}
        self.payload = payload

    @property
    def val(self) -> Any:
        return self.payload

    def get(self, key: str, default: Any = None) -> Any:
        return self.kwargs.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self.kwargs[key]

    def __contains__(self, key: str) -> bool:
        return key in self.kwargs

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttStartParcel":
        if (
            not self.args
            and not self.kwargs
            and isinstance(self.payload, _PRIMITIVE_TYPES)
        ):
            return self
        return ttStartParcel(
            args=copy_fn(self.args),
            kwargs=copy_fn(self.kwargs),
            payload=copy_fn(self.payload),
        )

    def __repr__(self) -> str:
        return f"<ttStartParcel args={self.args!r} kwargs={self.kwargs!r} payload={self.payload!r}>"


class ttStateParcel(ttParcel):
    """
    Lazy event parcel delivered to state on_exit / on_enter hooks when the handler
    accepts a parcel parameter. Carries old/new state tuples, layer, and optional payload.
    """
    __slots__ = ("old_state", "new_state", "layer", "payload")

    def __init__(
        self,
        old_state: Tuple[Any, Any],
        new_state: Tuple[Any, Any],
        layer: int = 0,
        payload: Any = None,
    ):
        self.old_state = old_state
        self.new_state = new_state
        self.layer = layer
        self.payload = payload

    @property
    def old_primary(self) -> Any:
        return self.old_state[0]

    @property
    def old_sub(self) -> Any:
        return self.old_state[1]

    @property
    def new_primary(self) -> Any:
        return self.new_state[0]

    @property
    def new_sub(self) -> Any:
        return self.new_state[1]

    @property
    def val(self) -> Any:
        return self.payload

    def _tt_safe_copy(self, copy_fn: Callable[[Any], Any]) -> "ttStateParcel":
        if isinstance(self.payload, _PRIMITIVE_TYPES):
            return self
        return ttStateParcel(
            old_state=self.old_state,
            new_state=self.new_state,
            layer=self.layer,
            payload=copy_fn(self.payload),
        )

    def __repr__(self) -> str:
        return (
            f"<ttStateParcel layer={self.layer} "
            f"{self.old_state!r} -> {self.new_state!r} payload={self.payload!r}>"
        )