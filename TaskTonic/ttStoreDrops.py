# ttStoreDrops.py
from collections import deque
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from .internals.ttStore import PickSelection, StoreNode, _MISSING, _SKIP, ttStore
from .ttDrop import ttDrop
from .ttParcel import ttStoreParcel


_FILTER_OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    "in": lambda a, b: a in b,
    "not in": lambda a, b: a not in b,
    "contains": lambda a, b: b in a,
    "is": lambda a, b: a is b,
    "is not": lambda a, b: a is not b,
    "between": lambda a, low, high: low <= a <= high,
}


# ==============================================================================
# 1. Triggers (Value Filters & Hysteresis Guards)
# ==============================================================================
class ttTrigger:
    """Base class for custom store filters/transformers."""
    SKIP = _SKIP

    def process(self, parcel: ttStoreParcel) -> Any:
        if parcel.val == parcel.prev:
            return self.SKIP
        return parcel


class RangeTrigger(ttTrigger):
    """Thread-safe Min/Max guard trigger with optional hysteresis and edge detection."""

    def __init__(
        self,
        min_val: Optional[float] = None,
        max_val: Optional[float] = None,
        hysteresis: float = 0.0,
        edge_only: bool = True,
    ):
        self.min_val = min_val
        self.max_val = max_val
        self.hysteresis = hysteresis
        self.edge_only = edge_only
        self._in_alarm: Dict[str, bool] = {}
        self._lock = threading.Lock()

    def process(self, parcel: ttStoreParcel) -> Any:
        val = parcel.val
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            return self.SKIP

        with self._lock:
            was_alarm = self._in_alarm.get(parcel.path, False)
            if not was_alarm:
                is_alarm = (
                    (self.min_val is not None and val < self.min_val)
                    or (self.max_val is not None and val > self.max_val)
                )
            else:
                low_clr = (
                    (self.min_val + self.hysteresis)
                    if self.min_val is not None
                    else None
                )
                high_clr = (
                    (self.max_val - self.hysteresis)
                    if self.max_val is not None
                    else None
                )
                is_alarm = (
                    (low_clr is not None and val < low_clr)
                    or (high_clr is not None and val > high_clr)
                )

            self._in_alarm[parcel.path] = is_alarm

        if self.edge_only:
            if is_alarm and not was_alarm:
                return parcel
            return self.SKIP
        if is_alarm:
            return parcel
        return self.SKIP


def _eval_declarative_filter(filter_spec: Any, val: Any) -> bool:
    if callable(filter_spec):
        return bool(filter_spec(val))

    if (
        isinstance(filter_spec, tuple)
        and len(filter_spec) >= 2
        and isinstance(filter_spec[0], str)
        and filter_spec[0].strip() in _FILTER_OPS
    ):
        op_fn = _FILTER_OPS[filter_spec[0].strip()]
        try:
            return bool(op_fn(val, *filter_spec[1:]))
        except TypeError:
            return False

    return val == filter_spec


# ==============================================================================
# 2. Internal Base Store Drop
# ==============================================================================
class _ttBaseStoreDrop(ttDrop):
    """
    Shared consumer-owned Drop base for ttStoreWatch and ttStoreCollector.
    Lock discipline: never acquires store._lock while holding self._lock.
    All Catalyst drop-wheel mutations run strictly on self.catalyst's thread.
    """

    def __init__(
        self,
        target: Union[StoreNode, PickSelection],
        name: Optional[str] = None,
        on_trigger: Optional[Callable] = None,
        *,
        pulse: bool = False,
        delta: Optional[float] = None,
        filter: Any = _MISSING,
        edge_only: bool = False,
        recursive: bool = False,
        exclude: Optional[List[str]] = None,
        ignore_source: Optional[str] = None,
        default: Any = _MISSING,
    ):
        if isinstance(target, PickSelection):
            self.pick_sel: Optional[PickSelection] = target
            self.base_node: StoreNode = target._parent_node
            self.store: ttStore = self.base_node._store
            default_name = (
                target._subpaths[0]
                .rsplit("/", 1)[-1]
                .replace("*", "all")
                .replace(".", "val")
                if target._subpaths
                else (self.base_node.key or "pick")
            )
        elif isinstance(target, StoreNode):
            self.pick_sel = None
            self.base_node = target
            self.store = target._store
            default_name = target.key or "root"
        else:
            raise TypeError(
                f"Expected StoreNode or PickSelection as target, got {type(target).__name__}"
            )

        self.pulse = pulse
        self.delta = delta
        self.filter_spec = filter
        self.edge_only = edge_only
        self.recursive = recursive and self.pick_sel is None
        self.exclude = tuple(e.strip("/") for e in exclude) if exclude else ()
        self.ignore_source = ignore_source
        self.pick_default = default

        self._lock = threading.RLock()
        self._disposed = False
        self._paused = False
        self._last_delta_vals: Dict[str, float] = {}
        self._last_edge_states: Dict[str, bool] = {}
        self._last_notified_vals: Dict[str, Any] = {}
        self._last_notified_ts: Dict[str, float] = {}
        self._desired_trigger_at: float = -1.0

        super().__init__(name=name or default_name, on_trigger=on_trigger)

    def _get_tonic_trigger(self):
        """Most-specific-first routing: ttse__on_store_<name> -> ttse__on_<name> -> ttse__on_store."""
        clean_name = (
            self.name.strip().lower().replace(" ", "_").replace("#", "")
        )
        return getattr(
            self.my_tonic,
            f"ttse__on_store_{clean_name}",
            getattr(
                self.my_tonic,
                f"ttse__on_{clean_name}",
                getattr(self.my_tonic, "ttse__on_store", None),
            ),
        )

    def _passes_source_and_exclude(self, alias_path: str, source: Optional[str]) -> bool:
        if self.ignore_source is not None and source == self.ignore_source:
            return False
        if self.exclude:
            base_prefix = f"{self.base_node.path}/" if self.base_node.path else ""
            subpath = (
                alias_path[len(base_prefix):]
                if base_prefix and alias_path.startswith(base_prefix)
                else alias_path
            )
            for ex in self.exclude:
                if (
                    alias_path == ex
                    or alias_path.startswith(f"{ex}/")
                    or subpath == ex
                    or subpath.startswith(f"{ex}/")
                ):
                    return False
        return True

    def _apply_value_filter_unlocked(
        self, parcel: ttStoreParcel
    ) -> Optional[ttStoreParcel]:
        """Must be called while holding self._lock."""
        if self.filter_spec is _MISSING:
            return parcel

        if isinstance(self.filter_spec, ttTrigger):
            res = self.filter_spec.process(parcel)
            if res is _SKIP or res is None:
                return None
            if isinstance(res, ttStoreParcel):
                return res
            return parcel.with_val(res)

        matched = _eval_declarative_filter(self.filter_spec, parcel.val)
        if self.edge_only:
            was_matched = self._last_edge_states.get(parcel.path, False)
            self._last_edge_states[parcel.path] = matched
            if matched and not was_matched:
                return parcel
            return None

        if matched:
            return parcel
        return None

    def _extract_candidates(
        self, raw_events: List[Tuple[str, Any, Any, Optional[str]]]
    ) -> List[Tuple[str, Any, Any, Optional[str], str]]:
        """
        Transforms raw store events into (alias_path, val, prev, source, trigger_path) tuples.
        Acquires store._lock ONLY when PickSelection needs a snapshot; never holds self._lock.
        """
        if self.pick_sel is None:
            candidates = []
            for canon_p, new_val, old_val, src in raw_events:
                alias_p = self.store._map_to_alias(canon_p, self.base_node)
                if not self._passes_source_and_exclude(alias_p, src):
                    continue
                if not self.pulse and new_val == old_val:
                    continue
                candidates.append((alias_p, new_val, old_val, src, alias_p))
            return candidates

        # PickSelection mode: filter source/pulse first, then take snapshot(s) under store._lock
        valid_raw = []
        for canon_p, new_val, old_val, src in raw_events:
            if self.ignore_source is not None and src == self.ignore_source:
                continue
            if not self.pulse and new_val == old_val:
                continue
            valid_raw.append((canon_p, new_val, old_val, src))

        if not valid_raw:
            return []

        ps = self.pick_sel
        base_canon = self.base_node._canonical_path
        base_alias = self.base_node.path

        with self.store._lock:
            is_col = ps._is_collection_mode_unlocked()
            if not is_col:
                snap = ps._extract_item_dict_unlocked(base_canon, self.pick_default)
                last_p, _, _, last_src = valid_raw[-1]
                return [(base_alias, snap, valid_raw[0][2], last_src, last_p)]

            seen_items: Dict[str, List[Tuple[str, Any, Any, Optional[str]]]] = {}
            item_order: List[Tuple[str, str]] = []
            for ev in valid_raw:
                item_rel, item_canon = self._find_owning_collection_item(ev[0])
                if item_canon not in seen_items:
                    seen_items[item_canon] = [ev]
                    item_order.append((item_rel, item_canon))
                else:
                    seen_items[item_canon].append(ev)

            results = []
            for item_rel, item_canon in item_order:
                item_evs = seen_items[item_canon]
                snap = ps._extract_item_dict_unlocked(item_canon, self.pick_default)
                item_alias = f"{base_alias}/{item_rel}" if base_alias else item_rel
                last_p, _, _, last_src = item_evs[-1]
                results.append((item_alias, snap, item_evs[0][2], last_src, last_p))
            return results

    def _find_owning_collection_item(self, canonical_prop_path: str) -> Tuple[str, str]:
        base = self.base_node._canonical_path
        prefix = f"{base}/" if base else ""
        rel = (
            canonical_prop_path[len(prefix):]
            if base and canonical_prop_path.startswith(prefix)
            else canonical_prop_path
        )

        for sp in self.pick_sel._subpaths:
            if (
                sp not in ("*", "**", ".")
                and not sp.endswith("/*")
                and not sp.endswith("/**")
            ):
                suffix = f"/{sp}"
                if rel.endswith(suffix):
                    item_rel = rel[: -len(suffix)]
                    item_canon = f"{base}/{item_rel}" if base else item_rel
                    return item_rel, item_canon

        item_rel = rel.split("/", 1)[0]
        item_canon = f"{base}/{item_rel}" if base else item_rel
        return item_rel, item_canon

    def _request_arm_timer(self, target_time: float) -> None:
        """Schedules timer arming strictly on the consumer Catalyst's own thread."""
        with self._lock:
            if self._disposed:
                return
            self._desired_trigger_at = target_time

        if self.catalyst.is_current_thread():
            self._arm_drop_on_catalyst()
        else:
            self.catalyst.push_fifo((self.my_tonic, self._arm_drop_on_catalyst, (), {}))

    def _arm_drop_on_catalyst(self) -> None:
        """Runs strictly on self.catalyst's thread to update catalyst.drops safely."""
        with self._lock:
            if self._disposed or self._paused:
                return
            desired = self._desired_trigger_at

        if desired < 0:
            self.trigger_at = -1
            self.catalyst.remove_drop(self)
            return

        self.catalyst.remove_drop(self)
        self.trigger_at = desired
        self.catalyst.add_drop(self)

    def _dispatch_parcel(self, parcel: ttStoreParcel) -> None:
        if self._disposed:
            return
        try:
            self.on_trigger(parcel)
        except Exception as exc:
            print(f"[ttStoreDrop] Trigger error in '{self.name}': {exc}")

    def pause(self):
        with self._lock:
            self._paused = True
            self._desired_trigger_at = -1.0
        self.trigger_at = -1
        self.catalyst.remove_drop(self)
        return self

    def resume(self):
        with self._lock:
            self._paused = False
        return self

    def remove(self):
        self.store._detach_watcher(self)
        with self._lock:
            self._disposed = True
            self._desired_trigger_at = -1.0
        super().remove()

    def reload(self, reference_time):
        pass


# ==============================================================================
# 3. ttStoreWatch (Lightweight Immediate & Stale Watchdog Drop)
# ==============================================================================
class ttStoreWatch(_ttBaseStoreDrop):
    """
    Consumer-owned Drop for standard/slow store signals, event triggers (pulse=True),
    value filters (filter=...), and stale watchdogs (mode='stale').
    """

    def __init__(
        self,
        target: Union[StoreNode, PickSelection],
        name: Optional[str] = None,
        on_trigger: Optional[Callable] = None,
        *,
        pulse: bool = False,
        delta: Optional[float] = None,
        filter: Any = _MISSING,
        edge_only: bool = False,
        recursive: bool = False,
        exclude: Optional[List[str]] = None,
        ignore_source: Optional[str] = None,
        trigger_now: bool = False,
        mode: str = "immediate",
        interval: float = 0.0,
        default: Any = _MISSING,
    ):
        self.mode = mode.lower()
        if self.mode not in ("immediate", "stale"):
            raise ValueError(
                f"ttStoreWatch supports mode='immediate' or 'stale', got '{mode}'."
            )
        if self.mode == "stale" and interval <= 0:
            raise ValueError("ttStoreWatch mode='stale' requires interval > 0.")

        self.interval = float(interval)
        self._last_write_ts: float = 0.0
        self._stale_notified: bool = False

        super().__init__(
            target=target,
            name=name,
            on_trigger=on_trigger,
            pulse=pulse,
            delta=delta,
            filter=filter,
            edge_only=edge_only,
            recursive=recursive,
            exclude=exclude,
            ignore_source=ignore_source,
            default=default,
        )

        self._last_write_ts = self.catalyst.now()
        self.store._attach_watcher(
            self, self.base_node, recursive=self.recursive, pick_sel=self.pick_sel
        )

        if self.mode == "stale":
            self._request_arm_timer(self._last_write_ts + self.interval)

        if trigger_now:
            self._emit_init()

    def _emit_init(self) -> None:
        now = self.catalyst.now()
        init_parcels: List[ttStoreParcel] = []

        if self.pick_sel is not None:
            val = self.pick_sel.get(default=self.pick_default)
            raw = ttStoreParcel(
                store=self.store,
                path=self.base_node.path,
                val=val,
                prev=None,
                prev_notified=None,
                source="init",
                base_path=self.base_node.path,
                count=1,
                samples=(val,),
                timestamp=now,
                reason="init",
            )
            with self._lock:
                filtered = self._apply_value_filter_unlocked(raw)
                if filtered is not None:
                    self._last_notified_vals[filtered.path] = filtered.val
                    self._last_notified_ts[filtered.path] = now
                    init_parcels.append(filtered)
        elif self.recursive:
            items = self.base_node.dump()
            for rel, val in items:
                full_p = (
                    f"{self.base_node.path}/{rel}"
                    if self.base_node.path and rel
                    else (rel or self.base_node.path)
                )
                if not self._passes_source_and_exclude(full_p, "init"):
                    continue
                raw = ttStoreParcel(
                    store=self.store,
                    path=full_p,
                    val=val,
                    prev=None,
                    prev_notified=None,
                    source="init",
                    base_path=self.base_node.path,
                    count=1,
                    samples=(val,),
                    timestamp=now,
                    reason="init",
                )
                with self._lock:
                    filtered = self._apply_value_filter_unlocked(raw)
                    if filtered is not None:
                        self._last_notified_vals[filtered.path] = filtered.val
                        self._last_notified_ts[filtered.path] = now
                        init_parcels.append(filtered)
        else:
            val = self.base_node.get()
            raw = ttStoreParcel(
                store=self.store,
                path=self.base_node.path,
                val=val,
                prev=None,
                prev_notified=None,
                source="init",
                base_path=self.base_node.path,
                count=1,
                samples=(val,),
                timestamp=now,
                reason="init",
            )
            with self._lock:
                filtered = self._apply_value_filter_unlocked(raw)
                if filtered is not None:
                    self._last_notified_vals[filtered.path] = filtered.val
                    self._last_notified_ts[filtered.path] = now
                    init_parcels.append(filtered)

        for p in init_parcels:
            self._dispatch_parcel(p)

    def _ingest_batch(
        self, raw_events: List[Tuple[str, Any, Any, Optional[str]]]
    ) -> None:
        if self._disposed or self._paused:
            return

        now = self.catalyst.now()
        if self.mode == "stale":
            with self._lock:
                if self._disposed or self._paused:
                    return
                self._last_write_ts = now
                self._stale_notified = False
            return

        candidates = self._extract_candidates(raw_events)
        if not candidates:
            return

        to_dispatch: List[ttStoreParcel] = []

        with self._lock:
            if self._disposed or self._paused:
                return

            accepted: List[ttStoreParcel] = []
            for alias_p, val, prev, src, trig_p in candidates:
                if self.delta is not None:
                    if not isinstance(val, (int, float)) or isinstance(val, bool):
                        continue
                    last_d = self._last_delta_vals.get(alias_p)
                    if last_d is not None and abs(val - last_d) < self.delta:
                        continue
                    self._last_delta_vals[alias_p] = val

                prev_notif = self._last_notified_vals.get(alias_p)
                prev_ts = self._last_notified_ts.get(alias_p)
                reason = "pulse" if (self.pulse and val == prev) else "change"

                cand_parcel = ttStoreParcel(
                    store=self.store,
                    path=alias_p,
                    val=val,
                    prev=prev,
                    prev_notified=prev_notif,
                    source=src,
                    base_path=self.base_node.path,
                    trigger_path=trig_p,
                    count=1,
                    samples=(val,),
                    timestamp=now,
                    prev_notified_at=prev_ts,
                    reason=reason,
                )
                filtered = self._apply_value_filter_unlocked(cand_parcel)
                if filtered is not None:
                    accepted.append(filtered)

            if not accepted:
                return

            if len(accepted) == 1:
                out = accepted[0]
            else:
                last = accepted[-1]
                out = ttStoreParcel(
                    store=self.store,
                    path=last.path,
                    val=last.val,
                    prev=accepted[0].prev,
                    prev_notified=self._last_notified_vals.get(last.path),
                    source=last.source,
                    base_path=self.base_node.path,
                    trigger_path=last.trigger_path,
                    count=len(accepted),
                    samples=tuple(p.val for p in accepted),
                    timestamp=now,
                    prev_notified_at=self._last_notified_ts.get(last.path),
                    reason=last.reason,
                )

            self._last_notified_vals[out.path] = out.val
            self._last_notified_ts[out.path] = now
            to_dispatch.append(out)

        for p in to_dispatch:
            self._dispatch_parcel(p)

    def process(self, reference_time: float) -> float:
        """Handles lazy watchdog evaluation on the consumer Catalyst thread (mode='stale')."""
        if self.mode != "stale":
            self.trigger_at = -1
            return 0.0

        if reference_time < self.trigger_at:
            return self.trigger_at - reference_time

        with self._lock:
            if self._disposed or self._paused:
                self.trigger_at = -1
                return 0.0

            elapsed = reference_time - self._last_write_ts
            if elapsed < self.interval:
                self.trigger_at = self._last_write_ts + self.interval
                return 0.0

            if self.edge_only and self._stale_notified:
                self.trigger_at = reference_time + self.interval
                return 0.0

            self._stale_notified = True
            prev_ts = self._last_write_ts
            prev_notif = self._last_notified_vals.get(self.base_node.path)
            self._last_write_ts = reference_time
            self.trigger_at = reference_time + self.interval

        # Read store outside self._lock to maintain strict lock discipline
        last_val = self.base_node.get() if self.pick_sel is None else None

        with self._lock:
            if self._disposed or self._paused:
                return 0.0
            self._last_notified_vals[self.base_node.path] = last_val
            self._last_notified_ts[self.base_node.path] = reference_time

        to_dispatch = ttStoreParcel(
            store=self.store,
            path=self.base_node.path,
            val=last_val,
            prev=last_val,
            prev_notified=prev_notif,
            source=None,
            base_path=self.base_node.path,
            count=0,
            samples=(),
            timestamp=reference_time,
            prev_notified_at=prev_ts,
            reason="stale",
        )
        self._dispatch_parcel(to_dispatch)
        return 0.0

    def read(self, drain: bool = False) -> ttStoreParcel:
        now = self.catalyst.now()
        val = (
            self.pick_sel.get(default=self.pick_default)
            if self.pick_sel is not None
            else self.base_node.get()
        )
        with self._lock:
            prev_notif = self._last_notified_vals.get(self.base_node.path)
            prev_ts = self._last_notified_ts.get(self.base_node.path)
        return ttStoreParcel(
            store=self.store,
            path=self.base_node.path,
            val=val,
            prev=prev_notif,
            prev_notified=prev_notif,
            source=None,
            base_path=self.base_node.path,
            count=1,
            samples=(val,),
            timestamp=now,
            prev_notified_at=prev_ts,
            reason="read",
        )

    def resume(self):
        super().resume()
        if self.mode == "stale":
            now = self.catalyst.now()
            with self._lock:
                self._last_write_ts = now
                self._stale_notified = False
            self._request_arm_timer(now + self.interval)
        return self


# ==============================================================================
# 4. ttStoreCollector (High-Speed Ringbuffer & Controlled-Rate Drop)
# ==============================================================================
class ttStoreCollector(_ttBaseStoreDrop):
    """
    Consumer-owned Drop for high-frequency telemetry and burst streams.
    Ingests into a thread-safe ringbuffer at full speed on writer threads,
    and notifies the consumer Tonic at a controlled cadence (periodic, throttle,
    debounce, batch, or immediate) with frozen ttStoreParcel snapshots.
    """

    def __init__(
        self,
        target: Union[StoreNode, PickSelection],
        name: Optional[str] = None,
        on_trigger: Optional[Callable] = None,
        *,
        mode: str = "periodic",
        interval: float = 0.0,
        batch_size: Optional[int] = None,
        max_wait: Optional[float] = None,
        maxlen: Optional[int] = 100,
        drain: bool = False,
        high_watermark: Optional[int] = None,
        only_if_changed: bool = False,
        pulse: bool = False,
        delta: Optional[float] = None,
        filter: Any = _MISSING,
        filter_ingest: bool = False,
        edge_only: bool = False,
        recursive: bool = False,
        exclude: Optional[List[str]] = None,
        ignore_source: Optional[str] = None,
        trigger_now: bool = False,
        default: Any = _MISSING,
    ):
        self.mode = mode.lower()
        if self.mode not in ("immediate", "periodic", "throttle", "debounce", "batch"):
            raise ValueError(
                f"Invalid ttStoreCollector mode '{mode}'. "
                "Expected 'immediate', 'periodic', 'throttle', 'debounce', or 'batch'."
            )

        if self.mode in ("periodic", "throttle", "debounce") and interval <= 0:
            raise ValueError(f"ttStoreCollector mode='{self.mode}' requires interval > 0.")

        if self.mode == "batch" and (batch_size is None or batch_size <= 0):
            raise ValueError("ttStoreCollector mode='batch' requires batch_size > 0.")

        self.interval = float(interval)
        self.batch_size = batch_size
        self.max_wait = float(max_wait) if max_wait is not None else None
        self.maxlen = maxlen
        self.drain = drain
        self.high_watermark = high_watermark
        self.only_if_changed = only_if_changed
        self.filter_ingest = filter_ingest

        self._history_buf: deque = deque(maxlen=maxlen)
        self._pending_samples: deque = deque(maxlen=maxlen)
        self._unnotified_count: int = 0
        self._dropped_count: int = 0
        self._last_path: str = ""
        self._last_trigger_path: str = ""
        self._last_val: Any = None
        self._last_prev: Any = None
        self._last_source: Optional[str] = None
        self._has_value: bool = False
        self._last_write_ts: float = 0.0
        self._batch_first_ts: float = 0.0

        self._in_cooldown: bool = False
        self._timer_armed: bool = False

        super().__init__(
            target=target,
            name=name,
            on_trigger=on_trigger,
            pulse=pulse,
            delta=delta,
            filter=filter,
            edge_only=edge_only,
            recursive=recursive,
            exclude=exclude,
            ignore_source=ignore_source,
            default=default,
        )

        self._last_path = self.base_node.path
        self._last_trigger_path = self.base_node.path

        self.store._attach_watcher(
            self, self.base_node, recursive=self.recursive, pick_sel=self.pick_sel
        )

        if self.mode == "periodic":
            self._timer_armed = True
            self._request_arm_timer(self.catalyst.now() + self.interval)

        if trigger_now:
            self._emit_init()

    def _emit_init(self) -> None:
        now = self.catalyst.now()
        val = (
            self.pick_sel.get(default=self.pick_default)
            if self.pick_sel is not None
            else self.base_node.get()
        )
        parcel_to_send: Optional[ttStoreParcel] = None

        with self._lock:
            self._last_val = val
            self._last_prev = None
            self._has_value = True
            self._history_buf.append(val)
            raw = ttStoreParcel(
                store=self.store,
                path=self.base_node.path,
                val=val,
                prev=None,
                prev_notified=None,
                source="init",
                base_path=self.base_node.path,
                count=1,
                samples=(val,),
                history=tuple(self._history_buf),
                timestamp=now,
                reason="init",
            )
            filtered = self._apply_value_filter_unlocked(raw)
            if filtered is not None:
                self._last_notified_vals[filtered.path] = filtered.val
                self._last_notified_ts[filtered.path] = now
                parcel_to_send = filtered

        if parcel_to_send is not None:
            self._dispatch_parcel(parcel_to_send)

    def _build_snapshot_unlocked(
        self, now: float, reason: str, do_drain: bool
    ) -> ttStoreParcel:
        """Must be called while holding self._lock."""
        samples_tuple = tuple(self._pending_samples)
        history_tuple = tuple(self._history_buf)
        count = self._unnotified_count
        dropped = self._dropped_count
        path = self._last_path or self.base_node.path

        prev_notif = self._last_notified_vals.get(path)
        prev_ts = self._last_notified_ts.get(path)

        parcel = ttStoreParcel(
            store=self.store,
            path=path,
            val=self._last_val,
            prev=self._last_prev,
            prev_notified=prev_notif,
            source=self._last_source,
            base_path=self.base_node.path,
            trigger_path=self._last_trigger_path or path,
            count=count,
            dropped=dropped,
            samples=samples_tuple,
            history=history_tuple,
            timestamp=now,
            prev_notified_at=prev_ts,
            reason=reason,
        )

        self._pending_samples.clear()
        self._unnotified_count = 0
        self._dropped_count = 0
        self._batch_first_ts = 0.0
        if do_drain:
            self._history_buf.clear()

        if count > 0 or reason == "read":
            self._last_notified_vals[path] = parcel.val
            self._last_notified_ts[path] = now

        return parcel

    def _ingest_batch(
        self, raw_events: List[Tuple[str, Any, Any, Optional[str]]]
    ) -> None:
        if self._disposed or self._paused:
            return

        candidates = self._extract_candidates(raw_events)
        if not candidates:
            return

        now = self.catalyst.now()
        to_dispatch: Optional[ttStoreParcel] = None
        arm_target_time: Optional[float] = None

        with self._lock:
            if self._disposed or self._paused:
                return

            matched_any_trigger = False

            for alias_p, val, prev, src, trig_p in candidates:
                if self.delta is not None:
                    if not isinstance(val, (int, float)) or isinstance(val, bool):
                        continue
                    last_d = self._last_delta_vals.get(alias_p)
                    if last_d is not None and abs(val - last_d) < self.delta:
                        continue
                    self._last_delta_vals[alias_p] = val

                # Optional ingest-stage filtering
                if self.filter_spec is not _MISSING and self.filter_ingest:
                    probe_parcel = ttStoreParcel(
                        store=self.store,
                        path=alias_p,
                        val=val,
                        prev=prev,
                        source=src,
                        base_path=self.base_node.path,
                        trigger_path=trig_p,
                        timestamp=now,
                    )
                    res = self._apply_value_filter_unlocked(probe_parcel)
                    if res is None:
                        continue
                    val = res.val
                    matched_any_trigger = True

                # Append to ringbuffer and pending samples, tracking evicted items
                if self.maxlen is not None and len(self._pending_samples) >= self.maxlen:
                    self._dropped_count += 1

                self._history_buf.append(val)
                self._pending_samples.append(val)
                if self._unnotified_count == 0:
                    self._batch_first_ts = now
                self._unnotified_count += 1
                self._last_prev = self._last_val if self._has_value else prev
                self._last_val = val
                self._last_path = alias_p
                self._last_trigger_path = trig_p
                self._last_source = src
                self._has_value = True
                self._last_write_ts = now

                # Post-ingest notification filter (enables pre-trigger history!)
                if self.filter_spec is not _MISSING and not self.filter_ingest:
                    probe_parcel = ttStoreParcel(
                        store=self.store,
                        path=alias_p,
                        val=val,
                        prev=self._last_prev,
                        source=src,
                        base_path=self.base_node.path,
                        trigger_path=trig_p,
                        timestamp=now,
                    )
                    if self._apply_value_filter_unlocked(probe_parcel) is not None:
                        matched_any_trigger = True
                elif self.filter_spec is _MISSING:
                    matched_any_trigger = True

            if self._unnotified_count == 0:
                return

            # High-watermark early flush (overrides periodic/batch waiting to protect memory)
            if (
                self.high_watermark is not None
                and self._unnotified_count >= self.high_watermark
            ):
                to_dispatch = self._build_snapshot_unlocked(
                    now, reason="watermark", do_drain=self.drain
                )
            elif self.mode == "immediate":
                if matched_any_trigger:
                    to_dispatch = self._build_snapshot_unlocked(
                        now, reason="change", do_drain=self.drain
                    )
            elif self.mode == "periodic":
                # Writer thread never touches consumer Catalyst in periodic mode
                pass
            elif self.mode == "throttle":
                if matched_any_trigger and not self._in_cooldown:
                    self._in_cooldown = True
                    self._timer_armed = True
                    arm_target_time = now + self.interval
                    to_dispatch = self._build_snapshot_unlocked(
                        now, reason="throttle", do_drain=self.drain
                    )
            elif self.mode == "debounce":
                if matched_any_trigger and not self._timer_armed:
                    self._timer_armed = True
                    arm_target_time = now + self.interval
            elif self.mode == "batch":
                if matched_any_trigger and self._unnotified_count >= self.batch_size:
                    to_dispatch = self._build_snapshot_unlocked(
                        now, reason="batch", do_drain=self.drain
                    )
                elif (
                    self.max_wait is not None
                    and self.max_wait > 0
                    and not self._timer_armed
                ):
                    self._timer_armed = True
                    arm_target_time = now + self.max_wait

        # IMPORTANT: Arm timer BEFORE dispatching leading parcel so timer is already
        # registered on consumer Catalyst when the leading Sparkle runs!
        if arm_target_time is not None:
            self._request_arm_timer(arm_target_time)

        if to_dispatch is not None:
            self._dispatch_parcel(to_dispatch)

    def process(self, reference_time: float) -> float:
        """Runs strictly on self.catalyst's thread when a periodic/throttle/debounce/batch timer fires."""
        if reference_time < self.trigger_at:
            return self.trigger_at - reference_time

        to_dispatch: Optional[ttStoreParcel] = None

        with self._lock:
            if self._disposed or self._paused:
                self.trigger_at = -1
                self._timer_armed = False
                return 0.0

            if self.mode == "periodic":
                self.trigger_at = reference_time + self.interval
                if not self.only_if_changed or self._unnotified_count > 0:
                    if self._has_value or not self.only_if_changed:
                        to_dispatch = self._build_snapshot_unlocked(
                            reference_time, reason="periodic", do_drain=self.drain
                        )

            elif self.mode == "throttle":
                if self._unnotified_count > 0:
                    to_dispatch = self._build_snapshot_unlocked(
                        reference_time, reason="throttle", do_drain=self.drain
                    )
                    self.trigger_at = reference_time + self.interval
                else:
                    self._in_cooldown = False
                    self._timer_armed = False
                    self.trigger_at = -1

            elif self.mode == "debounce":
                quiet_until = self._last_write_ts + self.interval
                if reference_time < quiet_until:
                    self.trigger_at = quiet_until
                else:
                    self._timer_armed = False
                    self.trigger_at = -1
                    if self._unnotified_count > 0:
                        to_dispatch = self._build_snapshot_unlocked(
                            reference_time, reason="debounce", do_drain=self.drain
                        )

            elif self.mode == "batch":
                if self._unnotified_count == 0:
                    self._timer_armed = False
                    self.trigger_at = -1
                elif self.max_wait is not None and reference_time < (
                        self._batch_first_ts + self.max_wait
                ):
                    self.trigger_at = self._batch_first_ts + self.max_wait
                else:
                    self._timer_armed = False
                    self.trigger_at = -1
                    to_dispatch = self._build_snapshot_unlocked(
                        reference_time, reason="batch", do_drain=self.drain
                    )

        if to_dispatch is not None:
            self._dispatch_parcel(to_dispatch)
        return 0.0

    def read(self, drain: bool = False) -> ttStoreParcel:
        """Synchronously pulls a frozen ttStoreParcel snapshot from the collector buffer."""
        now = self.catalyst.now()
        with self._lock:
            if self._has_value or self._unnotified_count > 0:
                if drain:
                    return self._build_snapshot_unlocked(now, reason="read", do_drain=True)
                path = self._last_path or self.base_node.path
                return ttStoreParcel(
                    store=self.store,
                    path=path,
                    val=self._last_val,
                    prev=self._last_prev,
                    prev_notified=self._last_notified_vals.get(path),
                    source=self._last_source,
                    base_path=self.base_node.path,
                    trigger_path=self._last_trigger_path or path,
                    count=self._unnotified_count,
                    dropped=self._dropped_count,
                    samples=tuple(self._pending_samples),
                    history=tuple(self._history_buf),
                    timestamp=now,
                    prev_notified_at=self._last_notified_ts.get(path),
                    reason="read",
                )

        # Fallback if nothing ingested yet
        val = (
            self.pick_sel.get(default=self.pick_default)
            if self.pick_sel is not None
            else self.base_node.get()
        )
        return ttStoreParcel(
            store=self.store,
            path=self.base_node.path,
            val=val,
            prev=None,
            prev_notified=None,
            source=None,
            base_path=self.base_node.path,
            count=0,
            samples=(),
            history=(),
            timestamp=now,
            reason="read",
        )

    def pause(self):
        with self._lock:
            self._in_cooldown = False
            self._timer_armed = False
        return super().pause()

    def resume(self):
        super().resume()
        if self.mode == "periodic":
            with self._lock:
                self._timer_armed = True
            self._request_arm_timer(self.catalyst.now() + self.interval)
        return self