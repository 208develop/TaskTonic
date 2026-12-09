# ttCatalyst.py
import bisect
from collections import deque
from enum import Enum
import os
import sys
import threading
import traceback
from .ttLedger import ttLedger, ttTime

_STOP_SENTINEL = object()


class ttShutdownMode(Enum):
    DEPLETING = 0
    AMBIENT = 1
    SUSTAINED = 2


class ttCatalyst:
    """
    Standalone execution engine for TaskTonic v0.3.
    Uses a lock-free MPSC deque on the hot path and synchronized lifecycle hooks
    on the cold path, with extension points for GUI (Qt) and I/O (selector) loops.
    """
    _tt_thread_safe = True

    def __new__(cls, name="MainCatalyst", *args, **kwargs):
        ledger = ttLedger()
        with ledger._lock:
            existing = ledger._catalysts.get(name)
            if existing is not None:
                return existing

            if "shutdown_mode" in kwargs:
                shutdown_mode = kwargs["shutdown_mode"]
            elif len(args) > 0 and isinstance(args[0], ttShutdownMode):
                shutdown_mode = args[0]
            else:
                shutdown_mode = ttShutdownMode.DEPLETING

            if "is_main" in kwargs:
                is_main = kwargs["is_main"]
            elif len(args) > 1 and isinstance(args[1], bool):
                is_main = args[1]
            else:
                is_main = False

            instance = super().__new__(cls)
            instance._init_core(
                ledger=ledger,
                name=name,
                shutdown_mode=shutdown_mode,
                is_main=is_main,
            )
            return instance

    def _init_core(self, ledger, name, shutdown_mode, is_main):
        """Atomically initializes core engine fields under ledger._lock."""
        self.name = name
        self.is_main = is_main or (name == "MainCatalyst")

        self._queue = deque()
        self._staging_follow_ups = []
        self._pending_fast_forwards = deque()

        self.drops = []
        self._drops_lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()

        self._wake_event = threading.Event()
        self.thread = None

        self._sparkling = False
        self._draining = False
        self._retired = False
        self._depleted_in_loop = False
        self._yield_requested = False
        self._scenario_complete_flag = False
        self._in_sparkle = False

        self.shutdown_mode = shutdown_mode
        self._active_tonics = set()
        self._has_had_tonics = False
        self._ambient_catalysts = []

        self.ledger = ledger
        self.distiller = None
        self.id = self.ledger.register_catalyst(self)
        self._tt_init_done = True

    def __init__(self, name="MainCatalyst", shutdown_mode=ttShutdownMode.DEPLETING, is_main=False):
        if getattr(self, "_tt_init_done", False):
            return
        ledger = ttLedger()
        with ledger._lock:
            if not getattr(self, "_tt_init_done", False):
                self._init_core(
                    ledger=ledger,
                    name=name,
                    shutdown_mode=shutdown_mode,
                    is_main=is_main,
                )

    def now(self):
        return ttTime.now()

    def is_current_thread(self) -> bool:
        """Returns True when called from this Catalyst's own execution thread."""
        return self.thread is threading.current_thread()

    def wake(self):
        """
        Thread-safe wake-up hook.
        Subclasses (such as Qt or Selector Catalysts) override this to signal their OS loop.
        """
        self._wake_event.set()

    def push_fifo(self, work_order):
        self._queue.append(work_order)
        self.wake()

    def push_follow_up(self, work_order):
        if self._in_sparkle and threading.current_thread() is self.thread:
            self._staging_follow_ups.append(work_order)
        else:
            self._queue.appendleft(work_order)
            self.wake()

    def queue_fast_forward(self, ff_callable):
        """
        Schedules a virtual clock jump to execute only after all currently queued
        sparkles (such as on_enter hooks) on this timestamp have finished.
        """
        self._pending_fast_forwards.append(ff_callable)
        self.wake()

    def add_drop(self, drop):
        with self._drops_lock:
            if drop not in self.drops:
                bisect.insort(self.drops, drop)
        self.wake()

    def remove_drop(self, drop):
        with self._drops_lock:
            if drop in self.drops:
                self.drops.remove(drop)

    def request_yield(self):
        self._yield_requested = True
        self.wake()

    def request_stop(self):
        with self._lifecycle_lock:
            self._sparkling = False
        self._queue.appendleft(_STOP_SENTINEL)
        self.wake()

    def _emit_lifecycle(self, action):
        if self.distiller and self.distiller.life_cycle.is_in_use():
            try:
                self.distiller.emit_trace({
                    "type": "lifecycle",
                    "entity": "catalyst",
                    "action": action,
                    "name": self.name,
                    "mode": self.shutdown_mode.name,
                })
            except Exception:
                pass

    def register_ambient(self, child_catalyst):
        with self._lifecycle_lock:
            if child_catalyst not in self._ambient_catalysts:
                self._ambient_catalysts.append(child_catalyst)

    def tonic_registered(self, tonic) -> bool:
        """
        Registers an active Tonic on this Catalyst.
        Returns False if a DEPLETING Catalyst has already retired, signaling the caller to re-acquire.
        """
        with self._lifecycle_lock:
            if self._retired:
                return False
            self._active_tonics.add(tonic)
            self._has_had_tonics = True
            self._draining = False
            return True

    def tonic_unregistered(self, tonic):
        should_wake = False
        with self._lifecycle_lock:
            self._active_tonics.discard(tonic)
            if self.shutdown_mode == ttShutdownMode.DEPLETING:
                if self._has_had_tonics and not self._active_tonics and not self._draining:
                    self._draining = True
                    should_wake = True

        if should_wake:
            self.wake()

    def start(self):
        distiller = self.ledger.get_tonic_by_name("GlobalDistiller")
        should_emit = False

        with self._lifecycle_lock:
            if self._sparkling or self._retired:
                return

            self.distiller = distiller
            self._sparkling = True
            should_emit = True

            if self.is_main:
                self.thread = threading.current_thread()
            else:
                self.thread = threading.Thread(
                    target=self._execution_loop,
                    name=self.name,
                    daemon=True,
                )
                self.thread.start()

        if should_emit:
            self._emit_lifecycle("start")

    def stop(self):
        self.request_stop()
        self._shutdown_ambients()
        if self.thread and self.thread.is_alive() and threading.current_thread() is not self.thread:
            self.thread.join(timeout=1.0)

        with self._lifecycle_lock:
            already_unregistered = self._depleted_in_loop
            self._retired = True

        if not already_unregistered:
            self._emit_lifecycle("unregister")
        self.ledger.unregister_catalyst(self.id, catalyst=self)

    def drain_to_completion(self):
        with self._lifecycle_lock:
            self._draining = True
        self.wake()
        self._shutdown_ambients()

        if self.is_main or threading.current_thread() is self.thread:
            self.thread = threading.current_thread()
            with self._lifecycle_lock:
                self._sparkling = True
            self._execution_loop()
        elif self.thread and self.thread.is_alive():
            self.thread.join()

        with self._lifecycle_lock:
            already_unregistered = self._depleted_in_loop
            self._retired = True

        if not already_unregistered:
            self._emit_lifecycle("unregister")
        self.ledger.unregister_catalyst(self.id, catalyst=self)

    def _shutdown_ambients(self):
        with self._lifecycle_lock:
            ambients = list(self._ambient_catalysts)
        for ambient in ambients:
            ambient.drain_to_completion()

    def _evaluate_drops(self):
        current_time = self.now()
        while True:
            with self._drops_lock:
                if not self.drops or self.drops[0].trigger_at > current_time:
                    break
                drop = self.drops.pop(0)

            drop.process(current_time)
            if drop.trigger_at != -1:
                with self._drops_lock:
                    if drop not in self.drops:
                        bisect.insort(self.drops, drop)

    def _try_complete_depletion(self) -> bool:
        """
        Atomically verifies depletion and retires background Catalysts from the Ledger
        so a newly created Tonic can never attach to an exiting thread.
        Lock order: ledger._lock -> _lifecycle_lock -> _drops_lock.
        """
        with self.ledger._lock:
            with self._lifecycle_lock:
                if not self._draining or self._active_tonics:
                    return False

                with self._drops_lock:
                    if self.drops:
                        return False

                if self._queue or self._pending_fast_forwards or self._staging_follow_ups:
                    return False

                self._sparkling = False
                if not self.is_main:
                    self._retired = True
                    self._depleted_in_loop = True
                    self.ledger.unregister_catalyst(self.id, catalyst=self)
                return True

    def _get_next_drop_timeout(self, default_timeout: float = 60.0) -> float:
        """Returns seconds until the next scheduled Drop expires (or default_timeout)."""
        now = self.now()
        with self._drops_lock:
            next_trigger = self.drops[0].trigger_at if self.drops else None

        if next_trigger is None:
            return default_timeout
        return max(0.0, next_trigger - now)

    def _poll_io(self):
        """
        Extension hook called after processing a Sparkle while the queue is busy.
        Selector Catalysts override this with a non-blocking select(0.0) to prevent I/O starvation.
        """
        pass

    def _on_loop_exit(self):
        """
        Extension hook called once when the Catalyst loop permanently exits (not on test yield).
        Selector or GUI Catalysts override this to release OS resources cleanly.
        """
        pass

    def _pump_once(self) -> str:
        """
        Executes one non-blocking engine step.
        Returns: 'busy', 'idle', 'yield', or 'stop'.
        """
        # 1. Check immediate yield (for MainCatalyst in test scenarios)
        if self._yield_requested:
            self._yield_requested = False
            return "yield"

        # 2. Check clean yield after scenario completion
        if (
            getattr(self, "_scenario_complete_flag", False)
            and not self._queue
            and not self._staging_follow_ups
        ):
            self._scenario_complete_flag = False
            return "yield"

        if self._queue and self._queue[0] is _STOP_SENTINEL:
            self._queue.popleft()
            with self._lifecycle_lock:
                self._sparkling = False
            return "stop"

        # 3. Evaluate any expired Drops first
        with self._drops_lock:
            has_expired_drop = bool(self.drops and self.drops[0].trigger_at <= self.now())

        if has_expired_drop:
            self._evaluate_drops()
            return "busy"

        # 4. Pop and execute the next Sparkle from the single deque
        if self._queue:
            work_order = self._queue.popleft()
            if work_order is _STOP_SENTINEL:
                with self._lifecycle_lock:
                    self._sparkling = False
                return "stop"
            self._process_work_order(work_order)
            self._poll_io()
            return "busy"

        # 4b. Queue is idle for the current timestamp: execute pending virtual time jump
        if self._pending_fast_forwards:
            ff_action = self._pending_fast_forwards.popleft()
            ff_action()
            return "busy"

        # 5. If queue is empty during an active scenario with a drain step, notify distiller
        if (
            self.is_main
            and self.distiller is not None
            and getattr(self.distiller, "_active_scenario", None) is not None
        ):
            self.distiller.on_sparkle_end(self)
            if self._yield_requested or getattr(self, "_scenario_complete_flag", False):
                return "busy"

        # 6. Atomic depletion check when queue and drops are empty
        if self._try_complete_depletion():
            return "stop"

        return "idle"

    def _wait_for_work(self):
        """
        Clear-Check-Wait sleep hook.
        Re-reads next_trigger and draining state AFTER clearing _wake_event to prevent lost wake-ups.
        """
        self._wake_event.clear()
        now = self.now()

        with self._lifecycle_lock:
            is_sparkling = self._sparkling
            should_deplete = self._draining and not self._active_tonics

        with self._drops_lock:
            next_trigger = self.drops[0].trigger_at if self.drops else None

        if (
            self._queue
            or self._pending_fast_forwards
            or self._yield_requested
            or not is_sparkling
            or (should_deplete and next_trigger is None)
            or (next_trigger is not None and next_trigger <= now)
            or getattr(self, "_scenario_complete_flag", False)
        ):
            return

        timeout = max(0.0, next_trigger - now) if next_trigger is not None else 60.0
        self._wake_event.wait(timeout=timeout)

    def _execution_loop(self):
        self.thread = threading.current_thread()
        yielded = False

        try:
            while self._sparkling:
                status = self._pump_once()
                if status == "yield":
                    yielded = True
                    return
                if status == "stop":
                    break
                if status == "idle":
                    self._wait_for_work()
        finally:
            if not yielded and not self._sparkling:
                self._on_loop_exit()
                if self._depleted_in_loop and not self.is_main:
                    self._emit_lifecycle("unregister")

    def _process_work_order(self, work_order):
        if len(work_order) == 4:
            instance, method, args, kwargs = work_order
            sparkle_name = method.__name__
            log_tag = None
        else:
            instance, method, sparkle_name, log_tag, args, kwargs = work_order

        self._in_sparkle = True
        try:
            with self.ledger.context.execution_scope(instance, self, sparkle_name, log_tag):
                if method.__name__ in (
                    "_tt_fizz_stealth",
                    "_tt_fizz_quiet",
                    "_tt_fizz_full",
                    "_tt_fizz_distilling",
                    "_tt_fizz_zombie",
                ):
                    active_fizz = getattr(instance, "_tt_fizz", method)
                    active_fizz(sparkle_name, log_tag, *args, **kwargs)
                else:
                    method(*args, **kwargs)
        except Exception as e:
            self._staging_follow_ups.clear()
            self._trigger_emergency_shutdown(e, instance, sparkle_name, args, kwargs)
        finally:
            self._in_sparkle = False
            if self._staging_follow_ups:
                for follow_up in reversed(self._staging_follow_ups):
                    self._queue.appendleft(follow_up)
                self._staging_follow_ups.clear()

    def _trigger_emergency_shutdown(self, exception, instance, sparkle_name, args, kwargs):
        state_layers = getattr(instance, "_state_layers", {})
        prim, sec = state_layers.get(0, getattr(instance, "_state_2d", (None, None)))

        if self.distiller and self.distiller.life_cycle.is_in_use():
            self.distiller.emit_log(
                source_name=self.name,
                message=f"FATAL EXCEPTION in {instance.name}.{sparkle_name}",
                markers=["FATAL", "CRASH"],
            )

        print("\n" + "=" * 80, file=sys.stderr, flush=True)
        print(f"[TaskTonic FATAL] Unhandled Runtime Exception in Catalyst '{self.name}'", file=sys.stderr, flush=True)
        print("-" * 80, file=sys.stderr, flush=True)
        print(f"Target       : {instance.name} ({instance.__class__.__name__})", file=sys.stderr, flush=True)
        print(f"State        : Primary: {prim}, Secondary: {sec}", file=sys.stderr, flush=True)
        print(f"Sparkle      : {sparkle_name}", file=sys.stderr, flush=True)

        if args:
            print(f"Arguments    : {args}", file=sys.stderr, flush=True)
        if kwargs:
            print(f"Kwargs       : {kwargs}", file=sys.stderr, flush=True)

        print("=" * 80, file=sys.stderr, flush=True)
        traceback.print_exception(type(exception), exception, exception.__traceback__)
        print("\n" + "=" * 80, file=sys.stderr, flush=True)
        print("LEDGER STATE AT CRASH:", file=sys.stderr, flush=True)
        print(self.ledger.sdump(), file=sys.stderr, flush=True)
        print("=" * 80 + "\n", file=sys.stderr, flush=True)

        self.ledger.fatal_error = exception

        if self.distiller and getattr(self.distiller, "_active_scenario", None):
            with self._lifecycle_lock:
                self._sparkling = False
            self.wake()
            if self.is_main:
                raise exception
        else:
            os._exit(1)