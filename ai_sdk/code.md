# TaskTonic TaskTonic

## `File: TaskTonic/__init__.py`
```python
# In TaskTonic/__init__.py

from .ttTonic import ttTonic, ttLC
from .ttFormula import ttFormula
from .ttCatalyst import ttCatalyst, ttShutdownMode
from .ttLedger import ttLedger, ttTime
from .ttParcel import (
    ttInfusionParcel,
    ttParcel,
    ttServiceParcel,
    ttStoreParcel,
    ttTimerParcel,
    ttStartParcel,
    ttStateParcel,
)
from .ttTimer import ttTimerSingleShot, ttTimerRepeat, ttTimerPausing
from .internals.ttStore import ttStore
from .ttStoreDrops import ttStoreWatch, ttStoreCollector, ttTrigger, RangeTrigger
from .ttStoreProcessor import ttStoreProcessor

from .ttDistiller import ttDistiller
from .ttDistillerPlacebo import ttPlacebo
from .ttDrop import ttDrop
```

## `File: TaskTonic/__main__.py`
```python
# __main__.py
import os

START_CODE = """\
from TaskTonic import ttFormula, ttTimerParcel, ttTimerRepeat, ttTonic

\"\"\"
Welcome to TaskTonic v0.3!

This is Hello World, the TaskTonic way.
Run this file directly to see Sparkles, states, and non-blocking timers in action.
\"\"\"


class HelloWorld(ttTonic):
    def __init__(self, interval=1.5):
        super().__init__(name="HelloWorld")
        self.interval = interval

    def ttse__on_start(self):
        ttTimerRepeat(seconds=self.interval, name="step")
        self.to_state("hello")

    def ttse_hello__on_enter(self):
        self.log("Hello world")

    def ttse_hello__on_tmr_step(self, parcel: ttTimerParcel):
        self.to_state("welcome")

    def ttse_welcome__on_enter(self):
        self.log("Welcome to TaskTonic")

    def ttse_welcome__on_tmr_step(self, parcel: ttTimerParcel):
        self.to_state("ending")

    def ttse_ending__on_tmr_step(self, parcel: ttTimerParcel):
        self.finish()


class HelloWorldApp(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "HELLO WORLD",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        HelloWorld(interval=1.5)


if __name__ == "__main__":
    HelloWorldApp.brew().sparkle()
"""


def generate_starter_file():
    filename = "hellotasktonic.py"

    print("Welcome to TaskTonic!")

    if os.path.exists(filename):
        print(f"Starter file '{filename}' already exists in this directory.")
        return

    with open(filename, "w", encoding="utf-8") as f:
        f.write(START_CODE)

    print(f"Created starter file: {filename}")
    print(f"Run it directly with: python {filename}")


if __name__ == "__main__":
    generate_starter_file()
```

## `File: TaskTonic/ttCatalyst.py`
```python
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
```

## `File: TaskTonic/ttContext.py`
```python
import contextlib
import contextvars
import threading


_init_guard_local = threading.local()


def get_initializing_tonic():
    """Returns the ttTonic currently executing its __init__ on this thread, or None."""
    return getattr(_init_guard_local, "active_tonic", None)


def assert_not_in_init(action_desc: str) -> None:
    """Enforces the Pure Python __init__ contract on the current thread."""
    initializing = getattr(_init_guard_local, "active_tonic", None)
    if initializing is not None:
        raise RuntimeError(
            f"Pure Python __init__ Violation: Cannot {action_desc} inside "
            f"{initializing.__class__.__name__}.__init__(). "
            f"Move TaskTonic calls (child Tonics, Drops/Timers, Sparkles, to_state, log) "
            f"to ttse__on_start()."
        )


@contextlib.contextmanager
def init_guard_scope(tonic):
    """Marks 'tonic' as actively executing its Pure Python __init__ on this thread."""
    prev = getattr(_init_guard_local, "active_tonic", None)
    _init_guard_local.active_tonic = tonic
    try:
        yield
    finally:
        _init_guard_local.active_tonic = prev


class ttContext:
    """
    Manages the thread-local execution context for TaskTonic v0.3.
    Provides introspection for base-infusion linking and active execution catalysts.
    """

    def __init__(self):
        self._base = contextvars.ContextVar("base", default=None)
        self._catalyst = contextvars.ContextVar("catalyst", default=None)
        self._calling_sparkle = contextvars.ContextVar("calling_sparkle", default=(None, None))
        self._active_log_tag = contextvars.ContextVar("active_log_tag", default=None)
        self._caller_override = contextvars.ContextVar("caller_override", default=None)

    def get_base(self):
        """Returns the Tonic currently executing, acting as the base for new infusions."""
        return self._base.get()

    def get_catalyst(self):
        """Returns the Catalyst executing the current thread."""
        return self._catalyst.get()

    def get_calling_sparkle(self):
        """Returns a tuple of (caller_tonic, sparkle_name) for introspection."""
        return self._calling_sparkle.get()

    def get_active_log_tag(self):
        """Returns the active log tag for trace grouping."""
        return self._active_log_tag.get()

    @property
    def caller_override(self):
        """Thread-local caller override used during scenario action injection."""
        return self._caller_override.get()

    @caller_override.setter
    def caller_override(self, value):
        self._caller_override.set(value)

    @contextlib.contextmanager
    def override_caller(self, caller_name):
        """Temporarily overrides the recorded caller name for the current thread only."""
        token = self._caller_override.set(caller_name)
        try:
            yield
        finally:
            self._caller_override.reset(token)

    @contextlib.contextmanager
    def execution_scope(self, base_tonic, catalyst, sparkle_name, log_tag=None):
        """
        Safely sets the execution context for the duration of a Sparkle.
        Automatically restores the previous context when the block exits.
        """
        b_token = self._base.set(base_tonic)
        c_token = self._catalyst.set(catalyst)
        s_token = self._calling_sparkle.set((base_tonic, sparkle_name))
        t_token = self._active_log_tag.set(log_tag)

        try:
            yield
        finally:
            self._base.reset(b_token)
            self._catalyst.reset(c_token)
            self._calling_sparkle.reset(s_token)
            self._active_log_tag.reset(t_token)
```

## `File: TaskTonic/ttDistiller.py`
```python
# ttDistiller.py
from datetime import datetime
import threading
from .ttTonic import ttTonic
from .ttCatalyst import ttShutdownMode
from .ttTimer import ttTimerSingleShot
from .ttLedger import ttTime


class ttANSI:
    """ANSI Escape codes for colored terminal output."""
    RESET = "\033[0m"
    BLUE = "\033[94m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    RED = "\033[31m"
    DIM = "\033[2m"
    ORANGE = "\033[38;5;208m"


class ttScreenPrinter(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "DistillerCatalyst",
            "shutdown_mode": ttShutdownMode.AMBIENT,
        },
        "force_stealth": True,
    }

    def ttsc__print_trace(self, trace_dict):
        t_type = trace_dict.get("type")

        if t_type == "lifecycle":
            self._print_lifecycle(trace_dict)
        elif t_type == "sparkle_queued":
            self._print_queued(trace_dict)
        elif t_type == "sparkle_start":
            self._print_execution(trace_dict, "SS")
        elif t_type == "sparkle_end":
            self._print_execution(trace_dict, "SE")
        elif t_type == "sparkle_packed":
            self._print_packed(trace_dict)
        elif t_type == "system":
            self._print_system(trace_dict)
        elif t_type == "log":
            self._print_log(trace_dict)
        elif t_type == "dlog":
            self._print_dlog(trace_dict)

    def _format_time(self, ts):
        if ts < 315360000:
            hours, remainder = divmod(ts, 3600)
            minutes, seconds = divmod(remainder, 60)
            milliseconds = int((ts % 1) * 1000)
            return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}.{milliseconds:03d}"

        return datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3]

    def _display_sparkle_name(self, name):
        display_name = name
        if "__" in display_name:
            left, right = display_name.split("__", 1)
            for p in ("_ttss", "_tts", "ttsc", "ttse", "tts", "ttqt", "tttk", "scoop"):
                if left.startswith(p + "_") and left != p:
                    return f"{p}__{right}"
        return display_name

    def _resolve_state_str(self, t):
        if "state_label" in t:
            return t["state_label"] or ""
        states_dict = t.get("states", {})
        if not states_dict or 0 not in states_dict:
            return ""
        prim, sec = states_dict[0]
        if not prim:
            return ""
        return f"[{prim}.{sec}]" if sec else f"[{prim}]"

    def _build_prefix(self, ty, ts_val, tag_val, id_val, color):
        ts = self._format_time(ts_val)
        tag = str(tag_val).zfill(4) if tag_val is not None else "----"

        if isinstance(id_val, int):
            tid = str(id_val).zfill(2)
        elif id_val is None:
            tid = "??"
        else:
            tid = "--"

        prefix = f"{ty} [{ts}-{tag}] {tid} - "
        return f"{color}{prefix}"

    def _print_padded(self, prefix, main_text, info_dict=None):
        if info_dict:
            padding = max(1, 55 - len(main_text))
            main_text = f"{main_text}{'.' * padding} {info_dict}"
        print(f"{prefix}{main_text}{ttANSI.RESET}", flush=True)

    def _print_lifecycle(self, t):
        ts = t.get("timestamp", ttTime.now())
        entity = str(t.get("entity", "")).lower()
        action = str(t.get("action", "")).lower()
        name = t.get("name", "Unknown")
        t_id = t.get("id")

        if entity == "tonic" and action == "register":
            real_type = t.get("class_type", "ttTonic")
            if t_id is not None:
                tonic_obj = self.ledger.get_tonic_by_id(t_id)
                if tonic_obj:
                    real_type = tonic_obj.__class__.__name__

            cat_name = t.get("catalyst", "Unknown")
            prefix = self._build_prefix("FL", ts, None, t_id, ttANSI.BLUE)
            main_text = f"{name} (CREATED: {real_type} <C: {cat_name}>)"

            info_dict = {
                "lifecycle": {
                    "phase": "creation",
                    "id": t_id,
                    "name": name,
                    "base": t.get("base_id"),
                    "type": real_type,
                    "catalyst": cat_name,
                    "interfaces": t.get("interfaces", []),
                    "states": t.get("states", []),
                }
            }
            self._print_padded(prefix, main_text, info_dict)

        elif entity == "tonic" and action == "unregister":
            prefix = self._build_prefix("FL", ts, None, t_id, ttANSI.BLUE)
            main_text = f"{name} (DESTROYED)"
            info_dict = {"lifecycle": {"phase": "destruction", "id": t_id, "name": name}}
            self._print_padded(prefix, main_text, info_dict)

        elif entity == "catalyst":
            prefix = self._build_prefix("FC", ts, None, t_id, ttANSI.BLUE)
            mode = t.get("mode", "Unknown")

            if action == "start":
                main_text = f"{name} (STARTED: Catalyst [{mode}])"
            elif action == "unregister":
                main_text = f"{name} (STOPPED: Catalyst)"
            else:
                main_text = f"{name} ({action.upper()}: Catalyst)"

            info_dict = {"lifecycle": {"phase": action, "name": name, "mode": mode}}
            self._print_padded(prefix, main_text, info_dict)

        elif entity == "app":
            ts_str = self._format_time(ts)
            if action in ("start", "start_test"):
                print(f"{ttANSI.BLUE}============================================================{ttANSI.RESET}")
                print(f"{ttANSI.BLUE}=== Scenario Started: '{name}' at {ts_str} ==={ttANSI.RESET}")
                print(f"{ttANSI.BLUE}============================================================{ttANSI.RESET}")
            elif action == "finish":
                dur = t.get("duration_sec", 0)
                print(f"{ttANSI.BLUE}------------------------------------------------------------{ttANSI.RESET}")
                print(
                    f"{ttANSI.BLUE}FA [{ts_str}-----] -- - "
                    f"Logging finished. App duration: {dur:.3f}s{ttANSI.RESET}"
                )
                print(f"{ttANSI.BLUE}============================================================{ttANSI.RESET}")

    def _print_queued(self, t):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        caller = t.get("caller", "System")
        sparkle = self._display_sparkle_name(t.get("sparkle", "Unknown"))
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        prefix = self._build_prefix("SC", ts, log_tag, t_id, ttANSI.DIM)
        state_str = self._resolve_state_str(t)
        main_text = f"{t_name}{state_str} <--- {sparkle} (from: {caller})"
        self._print_padded(prefix, main_text)

    def _print_execution(self, t, ty="SS"):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        sparkle = self._display_sparkle_name(t.get("sparkle", "Unknown"))
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        color = ttANSI.RESET if ty == "SP" else ttANSI.DIM
        prefix = self._build_prefix(ty, ts, log_tag, t_id, color)
        state_str = self._resolve_state_str(t)

        if ty in ("SS", "SP"):
            main_text = f"{t_name}{state_str}.{sparkle}()"
            info_dict = {}
            args = t.get("args")
            kwargs = t.get("kwargs")
            if args:
                info_dict["args"] = args
            if kwargs:
                info_dict["kwargs"] = kwargs
            if not info_dict:
                info_dict = None
            self._print_padded(prefix, main_text, info_dict)
        else:
            dur = t.get("duration", 0.0)
            threshold = self.ledger.formula.get("tasktonic/distiller/slow_sparkle_sec", 0.3)
            if dur > threshold:
                dur_str = f"{ttANSI.RED}[in {dur:.3f}s!!]{color}"
            else:
                dur_str = f"[in {dur:.3f}s]"
            main_text = f"{t_name}{state_str}.{sparkle} {dur_str}"
            self._print_padded(prefix, main_text)

    def _print_packed(self, t):
        self._print_execution(t, "SP")
        for event in t.get("events", []):
            event_type = event.get("type")
            if event_type == "log":
                self._print_log(event)
            elif event_type == "system":
                self._print_system(event)
            elif event_type == "sparkle_start":
                self._print_execution(event, "SS")
            elif event_type == "sparkle_end":
                self._print_execution(event, "SE")
        self._print_execution(t, "SE")

    def _print_system(self, t):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        prefix = self._build_prefix("FS", ts, log_tag, t_id, ttANSI.GREEN)
        sys_action = t.get("system", "")

        if sys_action == "commit_state_transitions":
            main_text = f"{t_name} -> COMMIT PENDING"
            info_dict = {"transitions": t.get("transitions", {})}
            self._print_padded(prefix, main_text, info_dict)
        elif sys_action == "state_changed":
            prim, sec = t.get("state", (None, None))
            state_str = f"{prim}.{sec}" if sec else str(prim)
            layer = t.get("layer", 0)
            layer_str = f" (layer {layer})" if layer > 0 else ""
            main_text = f"{t_name} -> TO STATE [{state_str}]{layer_str}"
            self._print_padded(prefix, main_text)
        else:
            main_text = f"{t_name} -> {sys_action}"
            self._print_padded(prefix, main_text)

    def _print_log(self, t):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        prefix = self._build_prefix("SL", ts, log_tag, t_id, ttANSI.CYAN)
        msg = str(t.get("message", ""))
        markers = t.get("markers", [])
        probes = t.get("probes", {})

        if "STATE" in markers and "TO STATE:" in msg:
            state_val = msg.split("TO STATE:")[1].strip().replace("_", ".")
            fs_prefix = self._build_prefix("FS", ts, log_tag, t_id, ttANSI.GREEN)
            self._print_padded(fs_prefix, f"{t_name} -> TO STATE [{state_val}]")
            return

        if msg == "None":
            msg = ""

        probe_str = f"| probes: {probes}" if probes else ""
        marker_str = f" {markers}" if markers else ""
        content = f"{msg}{marker_str} {probe_str}".strip()

        if content.startswith("| "):
            content = content[2:]
        if not content:
            return

        content = content.replace("\n", "\n" + " " * 28)
        print(f"{prefix}{content}{ttANSI.RESET}", flush=True)

    def _print_dlog(self, t):
        ts = t.get("timestamp", ttTime.now())
        source = t.get("source", "Tester")
        dlog_type = t.get("dlog_type", "DL")
        msg = str(t.get("message", ""))
        markers = t.get("markers", [])
        probes = t.get("probes", {})

        prefix = self._build_prefix(dlog_type, ts, None, None, ttANSI.ORANGE)

        extras = ""
        if probes:
            extras += f" | probes: {probes}"
        if markers:
            extras += f" {markers}"

        lines = msg.split("\n")
        print(f"{prefix}{source} - {lines[0]}{extras}{ttANSI.RESET}", flush=True)

        indent_len = 28 + len(source) + 3
        indent = " " * indent_len

        for line in lines[1:]:
            print(f"{ttANSI.ORANGE}{indent}{line}{ttANSI.RESET}", flush=True)


class ttDistiller(ttTonic):
    _tt_flavor = {
        "name": "GlobalDistiller",
        "scope": "SINGLETON",
        "catalyst": {
            "name": "DistillerCatalyst",
            "shutdown_mode": ttShutdownMode.AMBIENT,
        },
        "log_mode": "STEALTH",
        "force_stealth": True,
    }

    _boot_buffer = []
    _printer_ready = False
    screen_active = False
    printer = None

    def __init__(self):
        self._trace_lock = threading.Lock()
        self._boot_buffer = []
        self._printer_ready = False
        self._app_start_recorded = False
        self.screen_active = False
        self.printer = None
        self._test_buffer = []
        self._keep_test_buffer = False
        self._is_testing = False
        self._scenario_lock = threading.RLock()
        self._eval_local = threading.local()
        self._active_scenario = None
        super().__init__(name="GlobalDistiller")

    def record_app_start(self):
        """
        Synchronously records the initial app start trace during bootstrap so
        DistillerCatalyst never shifts _test_buffer indices while a scenario is running.
        """
        project_name = self.ledger.formula.get("tasktonic/project/name", "TaskTonic App")
        start_time = self.ledger.formula.get("tasktonic/project/started@", ttTime.now())

        start_trace = {
            "type": "lifecycle",
            "entity": "app",
            "action": "start",
            "name": project_name,
            "timestamp": start_time,
        }

        with self._trace_lock:
            if self._app_start_recorded:
                return
            self._app_start_recorded = True
            self._boot_buffer.insert(0, start_trace)
            if self._keep_test_buffer or self._active_scenario is not None:
                if not self._test_buffer or self._test_buffer[0].get("entity") != "app":
                    self._test_buffer.insert(0, start_trace)

    def substitute(self, target_cls, with_tonic=None, name=None):
        """
        Substitutes 'target_cls' with 'with_tonic' (defaults to ttPlacebo) whenever
        instantiated during a test run, without touching production code.
        """
        if with_tonic is None:
            from .ttDistillerPlacebo import ttPlacebo
            with_tonic = ttPlacebo

        self.ledger.register_substitution(target_cls, with_tonic, forced_name=name)
        return self

    def enable_test_buffer(self):
        """Activates trace buffering in memory for scenario and trace assertions."""
        with self._trace_lock:
            if not self._keep_test_buffer:
                self._keep_test_buffer = True
                for trace in self._boot_buffer:
                    if trace not in self._test_buffer:
                        self._test_buffer.append(trace)

    def get_test_buffer_len(self):
        """Returns the current length of _test_buffer safely."""
        with self._trace_lock:
            return len(self._test_buffer)

    def get_test_trace(self, index):
        """Returns the trace at 'index' or None if out of bounds."""
        with self._trace_lock:
            if 0 <= index < len(self._test_buffer):
                return self._test_buffer[index]
            return None

    def slice_test_buffer(self, start, end):
        """Returns a thread-safe slice copy of _test_buffer."""
        with self._trace_lock:
            return list(self._test_buffer[start:end])

    def get_full_trace(self, scenario_name="Full Application Trace"):
        """Returns a ttDistillerTrace containing all traces recorded since app startup."""
        from .ttDistillerTrace import ttDistillerTrace

        with self._trace_lock:
            snapshot = list(self._test_buffer)
        return ttDistillerTrace(snapshot, scenario_name=scenario_name)

    def create_doc(self, title="Test Report"):
        """Creates a standalone ttDistillerTraceDoc bound initially to the full trace."""
        from .ttDistillerTraceDoc import ttDistillerTraceDoc
        return ttDistillerTraceDoc(self.get_full_trace(), title=title)

    def ttse__on_start(self):
        self.screen_active = self.ledger.formula.get("tasktonic/distiller/screen_print", False)

        if self.screen_active:
            self.printer = ttScreenPrinter(name="ScreenPrinter")
            self.mark_crucial(self.printer)

        if not self._app_start_recorded:
            self.record_app_start()

        # Drain boot buffer in strict FIFO order without holding _trace_lock during _route_trace
        while True:
            with self._trace_lock:
                if not self._boot_buffer:
                    self._printer_ready = True
                    break
                buffered_traces = list(self._boot_buffer)
                self._boot_buffer.clear()

            for trace in buffered_traces:
                self._route_trace(trace)

    def ttse__on_main_finished(self):
        ttTimerSingleShot(0.5, name="shutdown")

    def ttse__on_shutdown(self, _=None):
        self.finish()

    def on_sparkle_end(self, catalyst=None):
        """Called directly from _tt_fizz_distilling after a Sparkle or state transition completes."""
        if self._active_scenario is None:
            return
        if getattr(self._eval_local, "active", False):
            return

        with self._scenario_lock:
            scenario = self._active_scenario
            if scenario is None:
                return
            self._eval_local.active = True
            try:
                main_cat = self.ledger.get_catalyst("MainCatalyst")
                scenario.on_sparkle_completed(main_cat)
            finally:
                self._eval_local.active = False

    def emit_trace(self, trace_dict):
        if (
                trace_dict.get("type") == "lifecycle"
                and trace_dict.get("entity") == "tonic"
                and trace_dict.get("action") == "register"
                and "class_type" not in trace_dict
        ):
            t_obj = self.ledger.get_tonic_by_id(trace_dict.get("id"))
            if t_obj is not None:
                trace_dict["class_type"] = t_obj.__class__.__name__

        if "timestamp" not in trace_dict:
            trace_dict["timestamp"] = ttTime.now()

        with self._trace_lock:
            if self._keep_test_buffer or self._active_scenario is not None:
                self._test_buffer.append(trace_dict)

            if not self._printer_ready:
                self._boot_buffer.append(trace_dict)
                should_route = False
            else:
                should_route = True

        if should_route:
            self._route_trace(trace_dict)

    def _route_trace(self, trace_dict):
        if self.ledger.formula.get("tasktonic/distiller/screen_dump", False):
            print(trace_dict, flush=True)

        if not self.screen_active or self.printer is None:
            return

        self.printer.ttsc__print_trace(trace_dict)

    def emit_log(self, source_name, message, markers=None, probes=None, log_tag=None):
        safe_markers = markers if markers is not None else []
        safe_probes = probes if probes is not None else {}

        trace = {
            "type": "log",
            "source": source_name,
            "message": message,
            "markers": safe_markers,
            "probes": safe_probes,
            "log_tag": log_tag,
            "timestamp": ttTime.now(),
        }

        self.emit_trace(trace)

    def dlog(self, message, markers=None, probes=None, is_note=False):
        log_type = "DN" if is_note else "DL"

        self.emit_trace({
            "type": "dlog",
            "dlog_type": log_type,
            "source": "Tester",
            "message": str(message),
            "markers": markers or [],
            "probes": probes or {},
            "timestamp": ttTime.now(),
        })

    def create_scenario(self, name):
        from .ttDistillerScenario import ttDistillerScenario
        return ttDistillerScenario(name, self)
```

## `File: TaskTonic/ttDistillerPlacebo.py`
```python
# ttDistillerPlacebo.py
from .ttTimer import ttTimerSingleShot
from .ttTonic import ttTonic


class ttPlacebo(ttTonic):
    """
    A dynamic test stub Tonic used to substitute real child infusions or services
    during distilling without modifying production code[cite: 7].
    Automatically intercepts and queues any Sparkle call (ttsc__, ttse__, tts__)
    and records the arguments as probes for scenario assertions[cite: 7].
    """

    def __init__(self, *args, **kwargs):
        forced_name = getattr(self, "_tt_substituted_name", None)
        explicit_name = forced_name or kwargs.get("name")
        catalyst = kwargs.get("catalyst")

        self.init_args = args
        self.init_kwargs = dict(kwargs)
        self.recorded_calls = []
        self._auto_replies = {}

        # Call ttTonic.__init__ directly so the substituted production class's __init__
        # (which may expect different arguments or open real sockets) is bypassed!
        ttTonic.__init__(self, name=explicit_name, catalyst=catalyst)

    def auto_reply(self, on_sparkle, reply_sparkle, reply_args=(), reply_kwargs=None, delay_sec=0.0):
        """
        Configures an automatic callback to the parent (base) Tonic whenever
        'on_sparkle' is invoked on this Placebo[cite: 7].
        """
        self._auto_replies[on_sparkle] = {
            "reply_sparkle": reply_sparkle,
            "reply_args": reply_args,
            "reply_kwargs": reply_kwargs or {},
            "delay_sec": delay_sec,
        }
        return self

    def reply_to_base(self, sparkle_name, *args, **kwargs):
        """Immediately queues a callback Sparkle onto the parent (base) Tonic[cite: 7]."""
        if self._tt_parent is not None:
            target_method = getattr(self._tt_parent, sparkle_name, None)
            if target_method is not None:
                target_method(*args, **kwargs)

    def _get_pure_sparkle(self, sparkle_name):
        # 1. Explicit method defined on a custom ttPlacebo subclass wins
        if sparkle_name in getattr(self.__class__, "_tt_placebo_own_interfaces", set()):
            rep_cls = getattr(self.__class__, "_tt_placebo_replacement_cls", self.__class__)
            entry = rep_cls._tt_sparkle_map.get(sparkle_name)
            if entry and entry.get("generic") is not None:
                return entry["generic"]

        # 2. Core framework lifecycle sparkles run directly from ttTonic (NEVER original_cls user code!)
        standard_lifecycle_hooks = (
            "_ttss__startup_routine",
            "_ttss__complete_finish",
            "_ttss__set_layer_state",
            "_ttss__finish_if_orphaned",
            "_ttss__on_service_client_added",
            "_ttss__on_service_client_removed",
            "ttsc__finish",
            "ttse__on_start",
            "ttse__on_finishing",
            "ttse__on_finished",
            "ttse__on_service_base_added",
            "ttse__on_remove_service_base",
            "ttse__on_infusion_finished",
        )
        if sparkle_name in standard_lifecycle_hooks:
            entry = ttTonic._tt_sparkle_map.get(sparkle_name)
            if entry and entry.get("generic") is not None:
                return entry["generic"]

        def _dynamic_placebo_runner(instance, *args, **kwargs):
            return instance._handle_placebo_sparkle(sparkle_name, *args, **kwargs)

        return _dynamic_placebo_runner

    def _handle_placebo_sparkle(self, sparkle_name, *args, **kwargs):
        self.recorded_calls.append((sparkle_name, args, kwargs))

        self.log(
            f"Placebo intercepted '{sparkle_name}'",
            markers=[sparkle_name, "PLACEBO"],
            probes={
                "sparkle": sparkle_name,
                "call_args": args,
                "call_kwargs": kwargs,
            },
        )

        if sparkle_name in self._auto_replies:
            cfg = self._auto_replies[sparkle_name]
            r_sparkle = cfg["reply_sparkle"]
            r_args = cfg["reply_args"]
            r_kwargs = cfg["reply_kwargs"]
            delay = cfg["delay_sec"]

            if delay > 0.0:
                ttTimerSingleShot(
                    seconds=delay,
                    on_trigger=lambda _info: self.reply_to_base(r_sparkle, *r_args, **r_kwargs),
                )
            else:
                self.reply_to_base(r_sparkle, *r_args, **r_kwargs)

    def __getattr__(self, name):
        allowed_prefixes = ("ttsc", "ttse", "tts", "_tts", "_ttss") + tuple(self._tt_custom_prefixes)

        if "__" in name:
            left, _ = name.split("__", 1)
            if any(left == p or left.startswith(p + "_") for p in allowed_prefixes):
                wrapper = self._create_sparkle_wrapper(name)
                setattr(self, name, wrapper)
                return wrapper

        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")
```

## `File: TaskTonic/ttDistillerScenario.py`
```python
# ttDistillerScenario.py
import inspect
import threading
from .ttDistillerTrace import ttDistillerTrace
from .ttLedger import ttTime
from .internals.ttStore import ttStore


_MISSING_ATTR = object()

_CONDITION_OPS = {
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


def _parse_path_expr(expr):
    """
    Parses a late-bound path expression into (explicit_tonic_name, segments).
    Examples:
      - 'pulse_count' -> (None, [('attr', 'pulse_count')])
      - '@ClientA.temp_hits' -> ('ClientA', [('attr', 'temp_hits')])
      - '@Store[drive/motor#0/power]' -> ('Store', [('sub', 'drive/motor#0/power')])
      - 'events[-1].val' -> (None, [('attr', 'events'), ('sub', '-1'), ('attr', 'val')])
      - 'events[0][.]' -> (None, [('attr', 'events'), ('sub', '0'), ('sub', '.')])
    """
    text = str(expr).strip()
    if not text:
        raise ValueError("Empty path expression in Distiller.")

    explicit_tonic = None
    idx = 0
    length = len(text)

    if text.startswith("@"):
        idx = 1
        start = idx
        while idx < length and text[idx] not in (".", "["):
            idx += 1
        explicit_tonic = text[start:idx].strip()
        if not explicit_tonic:
            raise ValueError(
                f"Missing tonic name after '@' in path expression: {expr!r}"
            )
        if idx < length and text[idx] == ".":
            idx += 1

    segments = []
    while idx < length:
        ch = text[idx]
        if ch == ".":
            idx += 1
            continue
        if ch == "[":
            close_idx = text.find("]", idx + 1)
            if close_idx == -1:
                raise ValueError(f"Unclosed '[' in path expression: {expr!r}")
            raw_key = text[idx + 1 : close_idx]
            if (
                len(raw_key) >= 2
                and raw_key[0] == raw_key[-1]
                and raw_key[0] in ("'", '"')
            ):
                raw_key = raw_key[1:-1]
            segments.append(("sub", raw_key))
            idx = close_idx + 1
        else:
            start = idx
            while idx < length and text[idx] not in (".", "["):
                idx += 1
            attr_part = text[start:idx]
            if attr_part:
                segments.append(("attr", attr_part))

    return explicit_tonic, segments


def _coerce_subscript_key(container, raw_key):
    if isinstance(container, (list, tuple)):
        try:
            return int(raw_key)
        except ValueError:
            return raw_key
    if isinstance(container, dict) and raw_key not in container:
        try:
            int_key = int(raw_key)
            if int_key in container:
                return int_key
        except ValueError:
            pass
    return raw_key


def _step_resolve(current, kind, key, root_tonic=None):
    if kind == "attr":
        if key.endswith("()"):
            method_name = key[:-2]
            if hasattr(current, method_name):
                attr = getattr(current, method_name)
                if callable(attr):
                    return attr()
            return _MISSING_ATTR
        if isinstance(current, dict) and key in current:
            return current[key]
        if hasattr(current, key):
            return getattr(current, key)
        if (
            current is root_tonic
            and key == "state"
            and hasattr(root_tonic, "_state_layers")
        ):
            prim, sec = root_tonic._state_layers.get(0, (None, None))
            return f"{prim}.{sec}" if sec else str(prim)
        return _MISSING_ATTR

    sub_key = _coerce_subscript_key(current, key)
    try:
        return current[sub_key]
    except (KeyError, IndexError, TypeError):
        return _MISSING_ATTR


def _check_catalyst_safety(ledger, target_tonic, expr):
    active_cat = ledger.context.get_catalyst()
    if active_cat is None:
        active_cat = ledger.get_catalyst("MainCatalyst")
    target_cat = getattr(target_tonic, "catalyst", None)
    if (
        target_cat is not None
        and active_cat is not None
        and target_cat is not active_cat
        and not getattr(target_tonic, "_tt_thread_safe", False)
    ):
        raise RuntimeError(
            f"Cross-catalyst access '{expr}' to tonic '{target_tonic.name}' "
            f"(on '{target_cat.name}') from '{active_cat.name}' is forbidden. "
            "Set _tt_thread_safe = True on thread-safe Tonics."
        )


def _resolve_root_tonic(ctx, explicit_tonic, expr):
    if explicit_tonic is not None:
        target = ctx.ledger.get_tonic_by_name(explicit_tonic)
        if target is None:
            target = ttStore.get_instance(explicit_tonic)
        if target is None:
            return None, explicit_tonic
        _check_catalyst_safety(ctx.ledger, target, expr)
        return target, explicit_tonic

    target = ctx.tonic
    if target is None:
        return None, "Unknown"
    _check_catalyst_safety(ctx.ledger, target, expr)
    return target, getattr(target, "name", "Unknown")


def _resolve_target_path(ctx, path_expr):
    explicit_tonic, segments = _parse_path_expr(path_expr)
    root_tonic, display_name = _resolve_root_tonic(ctx, explicit_tonic, path_expr)
    if root_tonic is None:
        return _MISSING_ATTR, display_name, explicit_tonic is not None

    current = root_tonic
    for kind, key in segments:
        current = _step_resolve(current, kind, key, root_tonic=root_tonic)
        if current is _MISSING_ATTR:
            return _MISSING_ATTR, display_name, False

    return current, display_name, False


def _apply_alter_param(ctx, path_expr, value):
    explicit_tonic, segments = _parse_path_expr(path_expr)
    root_tonic, display_name = _resolve_root_tonic(ctx, explicit_tonic, path_expr)
    if root_tonic is None:
        if explicit_tonic is not None:
            raise ValueError(
                f"Cannot alter '{path_expr}': tonic '{explicit_tonic}' not found."
            )
        raise ValueError(
            f"Cannot alter '{path_expr}': no matched tonic in scope. "
            "Use '@TonicName' syntax."
        )

    if not segments:
        raise ValueError(
            f"Cannot alter '{path_expr}': no target attribute or subscript specified."
        )

    current = root_tonic
    for kind, key in segments[:-1]:
        current = _step_resolve(current, kind, key, root_tonic=root_tonic)
        if current is _MISSING_ATTR:
            raise ValueError(
                f"Cannot alter '{path_expr}': intermediate target '{key}' not found "
                f"on '{display_name}'."
            )

    last_kind, last_key = segments[-1]
    if last_kind == "attr":
        if current is root_tonic and hasattr(root_tonic, "tt_test_alter"):
            root_tonic.tt_test_alter(last_key, value)
        else:
            setattr(current, last_key, value)
    else:
        sub_key = _coerce_subscript_key(current, last_key)
        current[sub_key] = value

    return display_name


class ttMatchContext:
    """
    Context object passed to check/dassert/callback functions during scenario evaluation.
    Also proxies attribute access to the matched Tonic for convenience.
    """

    def __init__(self, tonic, distiller, step, trace):
        self.tonic = tonic
        self.distiller = distiller
        self.ledger = distiller.ledger
        self.step = step
        self.trace = trace
        self.dlog = distiller.dlog

    def get_tonic(self, name):
        return self.ledger.get_tonic_by_name(name)

    def dassert(self, condition, message="dassert failed"):
        if not condition:
            raise AssertionError(message)
        return True

    def __getattr__(self, name):
        if self.tonic is not None and hasattr(self.tonic, name):
            return getattr(self.tonic, name)
        raise AttributeError(
            f"'ttMatchContext' (and tonic '{getattr(self.tonic, 'name', None)}') "
            f"has no attribute '{name}'"
        )


def _invoke_callable(fn, ctx):
    sig = inspect.signature(fn)
    param_count = len(sig.parameters)
    if param_count >= 2:
        return fn(ctx.tonic, ctx.dlog)
    if param_count == 1:
        return fn(ctx)
    return fn()


def _evaluate_single_condition(ctx, item):
    if callable(item):
        res = _invoke_callable(item, ctx)
        if isinstance(res, (tuple, list)):
            passed = all(res)
        else:
            passed = bool(res)
        fn_name = getattr(item, "__name__", "<lambda>")
        return passed, f"Condition '{fn_name}' returned False"

    if not isinstance(item, tuple) or len(item) not in (2, 3):
        raise ValueError(
            f"Invalid condition item in Distiller: {item!r}. "
            "Expected callable or 2/3-tuple."
        )

    if callable(item[0]):
        fn, custom_msg = item[0], item[1]
        res = _invoke_callable(fn, ctx)
        passed = all(res) if isinstance(res, (tuple, list)) else bool(res)
        return passed, str(custom_msg)

    path_expr = item[0]
    spec = item[1]
    custom_msg = item[2] if len(item) == 3 else None

    if (
        isinstance(spec, tuple)
        and len(spec) >= 2
        and isinstance(spec[0], str)
        and spec[0] in _CONDITION_OPS
    ):
        op_str = spec[0].strip()
        op_args = spec[1:]
    else:
        op_str = "=="
        op_args = (spec,)

    actual, t_name, missing_tonic = _resolve_target_path(ctx, path_expr)
    if actual is _MISSING_ATTR:
        if missing_tonic:
            return False, custom_msg or f"Tonic '{t_name}' not found for '{path_expr}'"
        return False, custom_msg or f"Target '{t_name}:{path_expr}' does not exist"

    try:
        passed = bool(_CONDITION_OPS[op_str](actual, *op_args))
    except TypeError:
        passed = False

    if not passed:
        args_str = ", ".join(repr(a) for a in op_args)
        label = path_expr if str(path_expr).startswith("@") else f"{t_name}.{path_expr}"
        detail = custom_msg or (
            f"Check '{label} {op_str} {args_str}' failed (actual: {actual!r})"
        )
        return False, detail

    return True, ""


def _evaluate_condition_spec(ctx, spec, is_assert=False):
    if spec is None:
        return True

    items = spec if isinstance(spec, list) else [spec]
    for item in items:
        passed, detail = _evaluate_single_condition(ctx, item)
        if not passed:
            if is_assert:
                raise AssertionError(detail)
            return False
    return True


def _match_time_condition(actual_val, expected_cond, tolerance=0.05):
    if actual_val is None:
        return False
    if callable(expected_cond):
        return bool(expected_cond(actual_val))
    if isinstance(expected_cond, (tuple, list)) and len(expected_cond) == 2:
        low, high = expected_cond
        if low is not None and actual_val < low:
            return False
        if high is not None and actual_val > high:
            return False
        return True
    if isinstance(expected_cond, (int, float)):
        return abs(actual_val - float(expected_cond)) <= tolerance
    return False


class _ExpectClause:
    """
    Represents a single atomic expectation clause within an AND-group.
    """

    def __init__(
        self,
        scenario,
        step=None,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        self.scenario = scenario
        self.step = step
        self.conditions = {}
        self.layer = layer
        self.satisfied = False
        self.satisfied_at_ts = None

        if hasattr(tonic, "name"):
            tonic = tonic.name
        self.last_matched_tonic_name = tonic

        if tonic is not None:
            self.conditions["tonic"] = tonic
        if on_state is not None:
            self.conditions["on_state"] = on_state
        if on_log_marker is not None:
            self.conditions["on_log_marker"] = on_log_marker
        if on_sparkle is not None:
            self.conditions["on_sparkle"] = on_sparkle
        if on_probe is not None:
            self.conditions["on_probe"] = on_probe
        if on_time is not None:
            self.conditions["on_time"] = on_time
        if on_step_duration is not None:
            self.conditions["on_step_duration"] = on_step_duration
        if on_sparkle_duration is not None:
            self.conditions["on_sparkle_duration"] = on_sparkle_duration
        if on_test is not None:
            self.conditions["on_test"] = on_test
        if check is not None:
            self.conditions["check"] = check

    def matches_single_event(self, trace):
        if not self.conditions:
            return False

        ledger = self.scenario.distiller.ledger
        trace_source = trace.get("source")
        t_type = trace.get("type")

        if "tonic" in self.conditions:
            if trace_source != self.conditions["tonic"]:
                return False

        if "on_state" in self.conditions:
            if t_type != "system" or trace.get("system") != "state_changed":
                return False

            if trace.get("layer", 0) != self.layer:
                return False

            prim, sec = trace.get("state", (None, None))
            state_str = f"{prim}.{sec}" if sec else str(prim)
            if state_str != self.conditions["on_state"]:
                return False

        if "on_log_marker" in self.conditions:
            if t_type != "log":
                return False

            if self.conditions["on_log_marker"] not in trace.get("markers", []):
                return False

        if "on_probe" in self.conditions:
            if t_type != "log":
                return False

            probes = trace.get("probes", {})
            for p_key, p_expected in self.conditions["on_probe"].items():
                if p_key not in probes:
                    return False
                actual_val = probes[p_key]
                if callable(p_expected):
                    if not p_expected(actual_val):
                        return False
                elif actual_val != p_expected:
                    return False

        if "on_sparkle" in self.conditions:
            expected_sp = self.conditions["on_sparkle"]

            if t_type in ("sparkle_end", "sparkle_packed"):
                if trace.get("sparkle") != expected_sp:
                    return False
            elif (
                "on_state" in self.conditions
                and t_type == "system"
                and trace.get("system") == "state_changed"
            ):
                if trace.get("trigger_sparkle") != expected_sp:
                    return False
            else:
                return False

        if "on_time" in self.conditions:
            ts = trace.get("timestamp", ttTime.now())
            if not _match_time_condition(ts, self.conditions["on_time"]):
                return False

        if "on_step_duration" in self.conditions:
            ts = trace.get("timestamp", ttTime.now())
            step_start_ts = (
                getattr(self.step, "step_start_timestamp", 0.0) if self.step else 0.0
            )
            elapsed = ts - step_start_ts
            if not _match_time_condition(elapsed, self.conditions["on_step_duration"]):
                return False

        if "on_sparkle_duration" in self.conditions:
            dur = trace.get("duration")
            if not _match_time_condition(dur, self.conditions["on_sparkle_duration"]):
                return False

        if "on_test" in self.conditions:
            test_fn = self.conditions["on_test"]
            target_name = self.conditions.get("tonic") or trace_source
            tonic_obj = ledger.get_tonic_by_name(target_name) if target_name else None
            if tonic_obj is None and "tonic" in self.conditions:
                return False
            if not bool(test_fn(tonic_obj, self.scenario.distiller.dlog)):
                return False

        if "check" in self.conditions:
            target_name = self.conditions.get("tonic") or trace_source
            tonic_obj = ledger.get_tonic_by_name(target_name) if target_name else None
            if tonic_obj is None and "tonic" in self.conditions:
                return False
            ctx = ttMatchContext(tonic_obj, self.scenario.distiller, self.step, trace)
            if not _evaluate_condition_spec(
                ctx, self.conditions["check"], is_assert=False
            ):
                return False

        self.last_matched_tonic_name = self.conditions.get("tonic") or trace_source
        return True

    def matches_trace(self, trace):
        if trace.get("type") == "sparkle_packed":
            if self.matches_single_event(trace):
                return True
            for event in trace.get("events", []):
                if self.matches_single_event(event):
                    return True
            return False

        return self.matches_single_event(trace)

    def describe(self):
        parts = []
        for k, v in self.conditions.items():
            if callable(v):
                parts.append(f"{k}=<func:{getattr(v, '__name__', 'lambda')}>")
            else:
                parts.append(f"{k}={repr(v)}")
        return ", ".join(parts)


class ttDistillerScenarioStep:
    """
    A declarative step or persistent trigger in a ttDistillerScenario.
    Supports full Disjunctive Normal Form (DNF) logic:
      expect(A).and_expect(B).or_expect(C).and_expect(D)
    """

    def __init__(
        self,
        name,
        scenario,
        is_trigger=False,
        once=False,
        max_triggers=None,
        timeout_sec=None,
    ):
        self.name = name
        self.scenario = scenario
        self.is_trigger = is_trigger
        self.timeout_sec = timeout_sec
        if max_triggers is not None:
            self.max_triggers = max_triggers
        elif once:
            self.max_triggers = 1
        else:
            self.max_triggers = None

        self.or_groups = []
        self.actions = {}
        self.matched = False
        self.trigger_count = 0
        self.last_matched_tonic_name = None

        self.start_trace_offset = 0
        self.matched_trace_offset = None
        self.step_start_timestamp = 0.0
        self.matched_timestamp = None
        self.winning_group_idx = None
        self.winning_group_desc = None

    @property
    def is_drain_step(self):
        if self.is_trigger:
            return False
        if not self.or_groups:
            return True
        return all(not c.conditions for group in self.or_groups for c in group)

    @property
    def conditions(self):
        if self.or_groups and self.or_groups[0]:
            return self.or_groups[0][0].conditions
        return {}

    def _create_clause(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        return _ExpectClause(
            scenario=self.scenario,
            step=self,
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )

    def expect(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        clause = self._create_clause(
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )
        if not self.or_groups:
            self.or_groups.append([clause])
        else:
            self.or_groups[-1].append(clause)
        return self

    def and_expect(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        return self.expect(
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )

    def or_expect(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        clause = self._create_clause(
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )
        self.or_groups.append([clause])
        return self

    def on_match(
        self,
        trigger_sparkle=None,
        reply_from_placebo=None,
        alter_param=None,
        dlog=None,
        fast_forward_sec=None,
        call_func=None,
        callback=None,
        dassert=None,
        abort=False,
        yield_to_test=False,
    ):
        """Defines the assertions, actions, and flow control when the step/trigger matches."""
        if trigger_sparkle is not None:
            self.actions["trigger_sparkle"] = trigger_sparkle
        if reply_from_placebo is not None:
            self.actions["reply_from_placebo"] = reply_from_placebo
        if alter_param is not None:
            self.actions["alter_param"] = alter_param
        if dlog is not None:
            self.actions["dlog"] = dlog
        if fast_forward_sec is not None:
            self.actions["fast_forward_sec"] = fast_forward_sec
        if call_func is not None:
            self.actions["call_func"] = call_func
        if callback is not None:
            self.actions["callback"] = callback
        if dassert is not None:
            self.actions["dassert"] = dassert
        if abort:
            self.actions["abort"] = True
        if yield_to_test:
            self.actions["yield_to_test"] = True

        return self

    def end_step(self):
        return self.scenario

    def add_step(self, name, timeout_sec=None):
        return self.scenario.add_step(name, timeout_sec=timeout_sec)

    def add_trigger(self, name, once=False, max_triggers=None):
        return self.scenario.add_trigger(name, once=once, max_triggers=max_triggers)

    def execute(self, timeout_sec=5.0, step_timeout_sec=None, main_catalyst=None):
        return self.scenario.execute(
            timeout_sec=timeout_sec,
            step_timeout_sec=step_timeout_sec,
            main_catalyst=main_catalyst,
        )

    def reset_groups(self):
        for group in self.or_groups:
            for clause in group:
                clause.satisfied = False
                clause.satisfied_at_ts = None

    def evaluate(self, trace):
        if self.is_drain_step:
            return False

        ts = trace.get("timestamp", ttTime.now())

        for g_idx, group in enumerate(self.or_groups):
            newly_satisfied = False
            for clause in group:
                if not clause.satisfied and clause.matches_trace(trace):
                    clause.satisfied = True
                    clause.satisfied_at_ts = ts
                    newly_satisfied = True
                    self.last_matched_tonic_name = clause.last_matched_tonic_name

            if newly_satisfied and all(c.satisfied for c in group):
                self.winning_group_idx = g_idx
                self.winning_group_desc = " AND ".join(f"[{c.describe()}]" for c in group)
                self.matched_timestamp = ts
                return True

        return False

    def describe_conditions(self):
        if self.is_drain_step:
            return "[drain to completion]"
        group_strs = []
        for group in self.or_groups:
            and_str = " AND ".join(f"[{c.describe()}]" for c in group)
            if len(group) > 1 and len(self.or_groups) > 1:
                group_strs.append(f"({and_str})")
            else:
                group_strs.append(and_str)
        return " OR ".join(group_strs)

    def describe_pending(self):
        if self.is_drain_step:
            return "waiting=['[drain to completion]']"
        group_reports = []
        for group in self.or_groups:
            done = [f"[{c.describe()}]" for c in group if c.satisfied]
            waiting = [f"[{c.describe()}]" for c in group if not c.satisfied]
            group_reports.append(f"satisfied={done}, waiting={waiting}")
        return " | OR | ".join(group_reports)

    def to_status_dict(self):
        groups_detail = []
        for g_idx, group in enumerate(self.or_groups):
            clauses_info = [
                {
                    "description": c.describe(),
                    "satisfied": c.satisfied,
                    "satisfied_at_ts": c.satisfied_at_ts,
                }
                for c in group
            ]
            groups_detail.append({
                "group_index": g_idx,
                "all_satisfied": all(c.satisfied for c in group),
                "expression": " AND ".join(f"[{c.describe()}]" for c in group),
                "clauses": clauses_info,
            })

        return {
            "name": self.name,
            "type": "TRIGGER" if self.is_trigger else "STEP",
            "matched": self.matched,
            "trigger_count": (
                self.trigger_count if self.is_trigger else (1 if self.matched else 0)
            ),
            "expression": self.describe_conditions(),
            "winning_group_index": self.winning_group_idx,
            "winning_group": self.winning_group_desc,
            "matched_timestamp": self.matched_timestamp,
            "start_trace_index": self.start_trace_offset,
            "matched_trace_index": self.matched_trace_offset,
            "groups_detail": groups_detail,
        }


class ttDistillerScenario:
    """
    The main test orchestrator. Evaluates sequential steps, persistent triggers,
    per-step timeouts, and inline dasserts without catalyst sync barriers.
    """

    def __init__(self, name, distiller):
        self.name = name
        self.distiller = distiller
        self.steps = []
        self.triggers = []

        self._current_step_idx = 0
        start_offset = getattr(distiller, "_scenario_cursor", 0)
        self._trace_cursor = start_offset
        self._start_trace_idx = start_offset

        self._aborted = False
        self._yield_paused = False
        self._captured_assertion_error = None

        self._step_timer = None
        self._step_timed_out = False
        self._default_step_timeout_sec = None

    def add_step(self, name, timeout_sec=None):
        """
        Creates and appends a sequential test step to the scenario.
        Optional `timeout_sec` sets a dedicated real-time watchdog for this specific step.
        """
        step = ttDistillerScenarioStep(
            name,
            self,
            is_trigger=False,
            timeout_sec=timeout_sec,
        )
        self.steps.append(step)
        return step

    def add_trigger(self, name, once=False, max_triggers=None):
        """
        Creates a non-step background reactive rule (expect -> on_match)
        that remains active throughout the scenario without blocking step progression.
        """
        trigger = ttDistillerScenarioStep(
            name,
            self,
            is_trigger=True,
            once=once,
            max_triggers=max_triggers,
        )
        self.triggers.append(trigger)
        return trigger

    def _arm_step_timer(self, main_catalyst):
        if self._step_timer is not None:
            self._step_timer.cancel()
            self._step_timer = None

        if self._current_step_idx >= len(self.steps):
            return

        current_step = self.steps[self._current_step_idx]
        step_to = (
            current_step.timeout_sec
            if current_step.timeout_sec is not None
            else self._default_step_timeout_sec
        )
        if step_to is None or step_to <= 0:
            return

        watched_idx = self._current_step_idx

        def _on_step_timeout():
            with self.distiller._scenario_lock:
                if (
                    self._current_step_idx == watched_idx
                    and not self._aborted
                    and not self._yield_paused
                ):
                    self._step_timed_out = True
                    if main_catalyst:
                        main_catalyst.request_yield()

        self._step_timer = threading.Timer(step_to, _on_step_timeout)
        self._step_timer.daemon = True
        self._step_timer.start()

    @staticmethod
    def _normalize_action_list(item):
        if isinstance(item, list):
            return item
        return [item]

    def _resolve_step_tonic(self, step, matched_trace):
        ledger = self.distiller.ledger
        t_name = step.last_matched_tonic_name
        if not t_name and matched_trace:
            t_name = matched_trace.get("source")
        if t_name:
            return ledger.get_tonic_by_name(t_name)
        return None

    def _abort_with_error(self, step, exc, label):
        if step is not None:
            step.matched = False
        self._aborted = True
        self._captured_assertion_error = exc
        step_name = step.name if step is not None else self.name
        self.distiller.dlog(
            f"{label} in '{step_name}': {exc}",
            markers=["DASSERT_FAIL"],
            is_note=True,
        )

    def _execute_actions(self, step, main_catalyst=None, matched_trace=None):
        """Executes dassert checks, on_match actions, and abort/yield control."""
        kind_label = "Trigger" if step.is_trigger else "Step"
        cond_desc = step.winning_group_desc or step.describe_conditions()
        self.distiller.dlog(
            f"{kind_label} '{step.name}' matched on {cond_desc}",
            is_note=True,
        )

        tonic_obj = self._resolve_step_tonic(step, matched_trace)
        match_ctx = ttMatchContext(tonic_obj, self.distiller, step, matched_trace)

        ctx = self.distiller.ledger.context

        if "dlog" in step.actions:
            self.distiller.dlog(step.actions["dlog"], is_note=True)

        # 1. Evaluate dassert conditions first (stops test on failure!)
        if "dassert" in step.actions:
            try:
                _evaluate_condition_spec(
                    match_ctx, step.actions["dassert"], is_assert=True
                )
                self.distiller.dlog(
                    f"dassert passed in '{step.name}'",
                    is_note=True,
                )
            except (AssertionError, RuntimeError, ValueError) as exc:
                self._abort_with_error(step, exc, "DASSERT FAILED")
                return

        if "alter_param" in step.actions:
            with ctx.override_caller("Tester"):
                try:
                    for entry in self._normalize_action_list(step.actions["alter_param"]):
                        if not isinstance(entry, tuple) or len(entry) != 2:
                            raise ValueError(
                                f"Invalid alter_param entry: {entry!r}. "
                                "Expected 2-tuple (path_expr, value)."
                            )
                        path_expr, value = entry
                        target_name = _apply_alter_param(match_ctx, path_expr, value)
                        label = (
                            path_expr
                            if str(path_expr).startswith("@")
                            else f"{target_name}.{path_expr}"
                        )
                        self.distiller.dlog(
                            f"Action: Altered '{label}' to {repr(value)}",
                            is_note=True,
                        )
                except (AssertionError, RuntimeError, ValueError) as exc:
                    self._abort_with_error(step, exc, "ALTER_PARAM FAILED")
                    return


        if "trigger_sparkle" in step.actions:
            for target_name, method, args in self._normalize_action_list(
                step.actions["trigger_sparkle"]
            ):
                target_tonic = self.distiller.ledger.get_tonic_by_name(target_name)
                if target_tonic:
                    method_ref = getattr(target_tonic, method, None)
                    if method_ref:
                        args_str = f"({', '.join(repr(a) for a in args)})"
                        self.distiller.dlog(
                            f"Action: Triggered sparkle '{target_name}.{method}{args_str}'",
                            is_note=True,
                        )
                        with ctx.override_caller("Tester"):
                            method_ref(*args)
                    else:
                        self.distiller.dlog(
                            f"Action Failed: Method '{method}' not found on '{target_name}'",
                            is_note=True,
                        )

        if "reply_from_placebo" in step.actions:
            for placebo_name, parent_method, args in self._normalize_action_list(
                step.actions["reply_from_placebo"]
            ):
                placebo_tonic = self.distiller.ledger.get_tonic_by_name(placebo_name)
                if placebo_tonic and hasattr(placebo_tonic, "reply_to_base"):
                    args_str = f"({', '.join(repr(a) for a in args)})"
                    parent_name = getattr(
                        getattr(placebo_tonic, "_tt_parent", None), "name", "Base"
                    )
                    self.distiller.dlog(
                        f"Action: Placebo '{placebo_name}' replied "
                        f"'{parent_name}.{parent_method}{args_str}'",
                        is_note=True,
                    )
                    with ctx.override_caller(placebo_name):
                        placebo_tonic.reply_to_base(parent_method, *args)
                else:
                    self.distiller.dlog(
                        f"Action Failed: Placebo '{placebo_name}' could not reply '{parent_method}'",
                        is_note=True,
                    )

        for fn_key in ("call_func", "callback"):
            if fn_key in step.actions:
                func = step.actions[fn_key]
                if callable(func):
                    with ctx.override_caller("Tester"):
                        try:
                            _invoke_callable(func, match_ctx)
                            self.distiller.dlog(
                                f"Action: Executed {fn_key} '{getattr(func, '__name__', 'lambda')}'",
                                is_note=True,
                            )
                        except (AssertionError, RuntimeError, ValueError) as exc:
                            self._abort_with_error(step, exc, f"ERROR in {fn_key}")
                            return

        if "fast_forward_sec" in step.actions:
            ff_sec = step.actions["fast_forward_sec"]
            target_cat = main_catalyst or self.distiller.ledger.get_catalyst("MainCatalyst")

            def _do_queued_fast_forward(sec=ff_sec):
                ttTime.fast_forward(sec)
                self.distiller.dlog(
                    f"Action: Fast-forwarded time by {sec}s",
                    is_note=True,
                )

            if target_cat is not None and hasattr(target_cat, "queue_fast_forward"):
                target_cat.queue_fast_forward(_do_queued_fast_forward)
            else:
                _do_queued_fast_forward()

        if step.actions.get("abort"):
            self._aborted = True
            self.distiller.dlog(
                f"Action: Scenario aborted at '{step.name}'",
                is_note=True,
            )

        if step.actions.get("yield_to_test"):
            self._yield_paused = True
            self.distiller.dlog(
                f"Action: Scenario yielded to test at '{step.name}'",
                is_note=True,
            )

    def _check_drain_step(self, main_catalyst):
        steps_to_process = len(self.steps)
        if self._current_step_idx >= steps_to_process:
            return False

        current_step = self.steps[self._current_step_idx]
        if not current_step.is_drain_step:
            return False

        if main_catalyst and (
            main_catalyst._in_sparkle
            or main_catalyst._queue
            or main_catalyst._staging_follow_ups
            or getattr(main_catalyst, "_pending_fast_forwards", None)
        ):
            return False

        ledger = self.distiller.ledger
        active_main_tonics = [
            t
            for t in ledger.get_all_tonics()
            if getattr(t, "catalyst", None) is main_catalyst and t.life_cycle.is_in_use()
        ]

        if len(active_main_tonics) == 1:
            last_tonic = active_main_tonics[0]
            if ledger.base_map.get(last_tonic.id) is None:
                last_tonic.ttsc__finish()
                return False

        if not active_main_tonics:
            current_step.matched = True
            current_step.matched_timestamp = ttTime.now()
            current_step.winning_group_idx = 0
            current_step.winning_group_desc = "[drain to completion]"
            current_step.matched_trace_offset = (
                self.distiller.get_test_buffer_len() - self._start_trace_idx - 1
            )
            self._execute_actions(current_step, main_catalyst, matched_trace=None)
            self._current_step_idx += 1
            self._arm_step_timer(main_catalyst)
            return True

        return False

    def _signal_main_catalyst_stop(self, main_catalyst):
        if self._step_timer is not None:
            self._step_timer.cancel()
            self._step_timer = None

        while True:
            tr = self.distiller.get_test_trace(self._trace_cursor)
            if tr is None or tr.get("type") != "dlog":
                break
            self._trace_cursor += 1

        if main_catalyst:
            main_catalyst._scenario_complete_flag = True
            main_catalyst.request_yield()

    def on_sparkle_completed(self, main_catalyst):
        steps_to_process = len(self.steps)
        if (
            (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
            or self._aborted
        ):
            return

        while True:
            current_abs_idx = self._trace_cursor
            trace = self.distiller.get_test_trace(current_abs_idx)
            if trace is None:
                break
            self._trace_cursor += 1

            if trace.get("type") == "dlog":
                continue

            rel_idx = current_abs_idx - self._start_trace_idx

            for trig in self.triggers:
                if trig.max_triggers is not None and trig.trigger_count >= trig.max_triggers:
                    continue
                try:
                    trig_matched = trig.evaluate(trace)
                except (RuntimeError, ValueError) as exc:
                    self._abort_with_error(trig, exc, "EVALUATION ERROR")
                    self._signal_main_catalyst_stop(main_catalyst)
                    return

                if trig_matched:
                    trig.matched = True
                    trig.trigger_count += 1
                    trig.matched_trace_offset = rel_idx
                    self._execute_actions(trig, main_catalyst, matched_trace=trace)
                    trig.reset_groups()
                    if self._aborted or self._yield_paused:
                        self._signal_main_catalyst_stop(main_catalyst)
                        return

            if self._current_step_idx < steps_to_process:
                current_step = self.steps[self._current_step_idx]
                try:
                    step_matched = current_step.evaluate(trace)
                except (RuntimeError, ValueError) as exc:
                    self._abort_with_error(current_step, exc, "EVALUATION ERROR")
                    self._signal_main_catalyst_stop(main_catalyst)
                    return

                if step_matched:
                    current_step.matched = True
                    current_step.matched_trace_offset = rel_idx
                    self._execute_actions(current_step, main_catalyst, matched_trace=trace)
                    if self._aborted:
                        self._signal_main_catalyst_stop(main_catalyst)
                        return

                    self._current_step_idx += 1
                    if self._current_step_idx < steps_to_process:
                        next_rel = self.distiller.get_test_buffer_len() - self._start_trace_idx
                        self.steps[self._current_step_idx].start_trace_offset = next_rel
                        self.steps[self._current_step_idx].step_start_timestamp = trace.get(
                            "timestamp", ttTime.now()
                        )
                        self._arm_step_timer(main_catalyst)

                    if self._yield_paused:
                        self._signal_main_catalyst_stop(main_catalyst)
                        return

            if steps_to_process > 0 and self._current_step_idx >= steps_to_process:
                self._signal_main_catalyst_stop(main_catalyst)
                return

        if self._check_drain_step(main_catalyst):
            if (
                (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
                or self._aborted
                or self._yield_paused
            ):
                self._signal_main_catalyst_stop(main_catalyst)

    def _build_trace_result(self, success):
        raw_data = self.distiller.slice_test_buffer(self._start_trace_idx, self._trace_cursor)
        self._start_trace_idx = self._trace_cursor
        self.distiller._scenario_cursor = self._trace_cursor
        step_results = {s.name: s.matched for s in self.steps}
        step_results.update({t.name: t.matched for t in self.triggers})
        trigger_counts = {t.name: t.trigger_count for t in self.triggers}
        step_reports = [s.to_status_dict() for s in self.steps] + [
            t.to_status_dict() for t in self.triggers
        ]
        return ttDistillerTrace(
            raw_data,
            success=success,
            step_results=step_results,
            trigger_counts=trigger_counts,
            step_reports=step_reports,
            scenario_name=self.name,
        )

    def execute(
        self,
        timeout_sec=5.0,
        step_timeout_sec=None,
        main_catalyst=None,
        raise_on_assert=True,
    ):
        """
        Runs the scenario until completion, abort, yield_to_test, or timeout.
        - `timeout_sec`: Overall real-time safety timeout for the entire scenario run.
        - `step_timeout_sec`: Optional default real-time timeout per individual step
          (can also be overridden per step via `add_step("Name", timeout_sec=...)`).
        """
        if main_catalyst is None:
            main_catalyst = self.distiller.ledger.get_catalyst("MainCatalyst")

        if hasattr(self.distiller, "enable_test_buffer"):
            self.distiller.enable_test_buffer()

        if main_catalyst:
            main_catalyst._scenario_complete_flag = False
            main_catalyst._yield_requested = False

        self._yield_paused = False
        self._step_timed_out = False
        self._default_step_timeout_sec = step_timeout_sec

        steps_to_process = len(self.steps)
        if steps_to_process > 0 and self._current_step_idx == 0 and self._start_trace_idx == 0:
            self.steps[0].start_trace_offset = 0
            self.steps[0].step_start_timestamp = ttTime.now()

        with self.distiller._scenario_lock:
            self.distiller._active_scenario = self
            # 1. Check if already buffered traces satisfy current step(s)
            self.on_sparkle_completed(main_catalyst)
            early_done = (
                    (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
                    or self._aborted
                    or self._yield_paused
            )
            if early_done:
                if self._step_timer is not None:
                    self._step_timer.cancel()
                    self._step_timer = None
                self.distiller._active_scenario = None

        if early_done:
            if raise_on_assert and self._captured_assertion_error is not None:
                raise self._captured_assertion_error
            success = not self._aborted and (
                    self._yield_paused or self._current_step_idx >= steps_to_process
            )
            return self._build_trace_result(success=success)

        # 2. Overall scenario timeout timer + Per-step watchdog timer
        timed_out = False

        def _on_timeout():
            nonlocal timed_out
            timed_out = True
            if main_catalyst:
                main_catalyst.request_yield()

        timer = threading.Timer(timeout_sec, _on_timeout)
        timer.daemon = True
        timer.start()
        self._arm_step_timer(main_catalyst)

        try:
            ttTime.unfreeze()

            for cat in self.distiller.ledger.get_all_catalysts():
                if hasattr(cat, "start") and not getattr(cat, "_sparkling", False):
                    cat.start()
                if hasattr(cat, "wake"):
                    cat.wake()

            if main_catalyst:
                main_catalyst._scenario_complete_flag = False
                main_catalyst._yield_requested = False
                main_catalyst._sparkling = True
                main_catalyst._execution_loop()
        finally:
            timer.cancel()
            if self._step_timer is not None:
                self._step_timer.cancel()
                self._step_timer = None
            ttTime.freeze()
            with self.distiller._scenario_lock:
                if (
                        self._current_step_idx < steps_to_process
                        and not self._aborted
                        and not self._yield_paused
                        and not self._step_timed_out
                ):
                    self.on_sparkle_completed(main_catalyst)
                self.distiller._active_scenario = None

        if raise_on_assert and self._captured_assertion_error is not None:
            raise self._captured_assertion_error

        if self._yield_paused:
            return self._build_trace_result(success=True)

        success = (
            (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
            and not timed_out
            and not self._step_timed_out
            and not self._aborted
        )

        if not success and not self._aborted and self._current_step_idx < steps_to_process:
            pending_step = self.steps[self._current_step_idx]
            if self._step_timed_out:
                eff_to = (
                    pending_step.timeout_sec
                    if pending_step.timeout_sec is not None
                    else self._default_step_timeout_sec
                )
                label = f"STEP TIMEOUT ({eff_to}s)"
            else:
                label = f"SCENARIO TIMEOUT ({timeout_sec}s)"

            self.distiller.dlog(
                f"{label} in '{self.name}' at Step "
                f"{self._current_step_idx + 1}/{steps_to_process} '{pending_step.name}': "
                f"{pending_step.describe_pending()}",
                is_note=True,
            )
            self._trace_cursor = self.distiller.get_test_buffer_len()

        return self._build_trace_result(success=success)

```

## `File: TaskTonic/ttDistillerTrace.py`
```python
# ttDistillerTrace.py
import copy
from .ttDistillerTraceDoc import ttDistillerTraceDoc


class ttDistillerTrace:
    """
    Wraps the raw test engine traces and provides slicing, filtering, sequence verification,
    probe extraction, step status inspection, and delegates document generation to ttDistillerTraceDoc.
    """

    def __init__(
        self,
        raw_traces,
        success=True,
        step_results=None,
        trigger_counts=None,
        step_reports=None,
        scenario_name="Scenario",
    ):
        self._traces = list(raw_traces)
        self._success = success
        self._step_results = step_results or {}
        self._trigger_counts = trigger_counts or {}
        self._step_reports = step_reports or []
        self.scenario_name = scenario_name

    def __add__(self, other):
        """Combines two ttDistillerTrace instances chronologically into a single trace."""
        if not isinstance(other, ttDistillerTrace):
            return NotImplemented

        offset = len(self._traces)
        combined_traces = list(self._traces) + list(other._traces)
        combined_success = bool(self._success and other._success)

        combined_step_results = dict(self._step_results)
        combined_step_results.update(other._step_results)

        combined_trigger_counts = dict(self._trigger_counts)
        for k, v in other._trigger_counts.items():
            combined_trigger_counts[k] = combined_trigger_counts.get(k, 0) + v

        combined_reports = copy.deepcopy(self._step_reports)
        for rep in other._step_reports:
            shifted = copy.deepcopy(rep)
            if shifted.get("start_trace_index") is not None:
                shifted["start_trace_index"] += offset
            if shifted.get("matched_trace_index") is not None:
                shifted["matched_trace_index"] += offset
            combined_reports.append(shifted)

        combined_name = f"{self.scenario_name} + {other.scenario_name}"
        return ttDistillerTrace(
            combined_traces,
            success=combined_success,
            step_results=combined_step_results,
            trigger_counts=combined_trigger_counts,
            step_reports=combined_reports,
            scenario_name=combined_name,
        )

    # =========================================================================
    # 1. STATUS & STEP DIAGNOSTICS
    # =========================================================================
    def result(self, step_name=None):
        """Returns the overall success of the execution or of a specific step/trigger."""
        if step_name is not None:
            return self._step_results.get(step_name, False)
        return self._success

    def get_trigger_count(self, trigger_name):
        """Returns how many times a persistent trigger fired during the scenario."""
        return self._trigger_counts.get(trigger_name, 0)

    def get_step_statuses(self, only_steps=False):
        """
        Returns a list of detailed status dictionaries for every step (and trigger),
        including which DNF AND/OR expectation group caused the step to match.
        """
        if only_steps:
            return [r for r in self._step_reports if r["type"] == "STEP"]
        return list(self._step_reports)

    # =========================================================================
    # 2. SUB-TRACES & FILTERING
    # =========================================================================
    def _clone_with_traces(self, subset_traces, name_suffix=""):
        return ttDistillerTrace(
            subset_traces,
            success=self._success,
            step_results=dict(self._step_results),
            trigger_counts=dict(self._trigger_counts),
            step_reports=list(self._step_reports),
            scenario_name=f"{self.scenario_name}{name_suffix}",
        )

    def for_step(self, step_name):
        """
        Returns a sub-trace containing only the events recorded during 'step_name'
        (from the completion of the previous step up to and including 'step_name' match).
        """
        for report in self._step_reports:
            if report["name"] == step_name:
                start_idx = report.get("start_trace_index", 0) or 0
                end_idx = report.get("matched_trace_index")
                if end_idx is None:
                    subset = self._traces[start_idx:]
                else:
                    subset = self._traces[start_idx : end_idx + 1]
                return self._clone_with_traces(subset, f"[{step_name}]")
        raise KeyError(f"Step '{step_name}' not found in scenario '{self.scenario_name}'.")

    def between_steps(self, start_step=None, end_step=None):
        """
        Returns a sub-trace sliced between the match of 'start_step' and the match of 'end_step'.
        """
        start_idx = 0
        end_idx = len(self._traces)

        if start_step is not None:
            found_start = next((r for r in self._step_reports if r["name"] == start_step), None)
            if not found_start:
                raise KeyError(f"Start step '{start_step}' not found.")
            if found_start["matched_trace_index"] is not None:
                start_idx = found_start["matched_trace_index"] + 1

        if end_step is not None:
            found_end = next((r for r in self._step_reports if r["name"] == end_step), None)
            if not found_end:
                raise KeyError(f"End step '{end_step}' not found.")
            if found_end["matched_trace_index"] is not None:
                end_idx = found_end["matched_trace_index"] + 1

        return self._clone_with_traces(
            self._traces[start_idx:end_idx],
            f"[{start_step or 'START'}..{end_step or 'END'}]",
        )

    def for_tonics(self, *tonic_names):
        """Returns a filtered sub-trace containing only events involving the specified Tonics."""
        names_set = set(tonic_names)
        filtered = []
        for t in self._traces:
            src = t.get("source") or t.get("name")
            caller = t.get("caller")
            if src in names_set or caller in names_set:
                filtered.append(t)
        return self._clone_with_traces(filtered, f"[tonics={','.join(tonic_names)}]")

    def between_time(self, start_sec=None, end_sec=None):
        """Returns a sub-trace filtered by timestamp bounds."""
        filtered = []
        for t in self._traces:
            ts = t.get("timestamp", 0.0)
            if start_sec is not None and ts < start_sec:
                continue
            if end_sec is not None and ts > end_sec:
                continue
            filtered.append(t)
        return self._clone_with_traces(filtered, f"[t={start_sec}..{end_sec}]")

    # =========================================================================
    # 3. PROBES, STATES, LOGS & SEQUENCE VERIFICATION
    # =========================================================================
    def _iter_unpacked_events(self):
        for trace in self._traces:
            if trace.get("type") == "sparkle_packed":
                yield trace
                for event in trace.get("events", []):
                    yield event
            else:
                yield trace

    @staticmethod
    def _matches_tonic_filter(source_name, tonic_filter):
        if tonic_filter is None:
            return True
        if isinstance(tonic_filter, (list, tuple, set)):
            return source_name in tonic_filter
        return source_name == tonic_filter

    def get_probes(self, probe_name, tonic_name=None):
        """
        Returns a chronological list of tuples: [(timestamp, value), ...]
        for the requested probe (including probes inside packed QUIET sparkles).
        """
        results = []
        for event in self._iter_unpacked_events():
            if event.get("type") == "log":
                if not self._matches_tonic_filter(event.get("source"), tonic_name):
                    continue

                probes = event.get("probes", {})
                if probe_name in probes:
                    results.append((event.get("timestamp"), probes[probe_name]))

        return results

    def get_probe_values(self, probe_name, tonic_name=None):
        """Returns a flat chronological list of values: [val1, val2, ...] for the requested probe."""
        return [val for _, val in self.get_probes(probe_name, tonic_name=tonic_name)]

    def get_states(self, tonic_name=None, layer=0):
        """Returns a chronological list of state transitions: [(timestamp, state_str), ...]."""
        results = []
        for event in self._iter_unpacked_events():
            if (
                event.get("type") == "system"
                and event.get("system") == "state_changed"
                and event.get("layer", 0) == layer
            ):
                if not self._matches_tonic_filter(event.get("source"), tonic_name):
                    continue

                prim, sec = event.get("state", (None, None))
                state_str = f"{prim}.{sec}" if sec else str(prim)
                results.append((event.get("timestamp"), state_str))

        return results

    def get_state_values(self, tonic_name=None, layer=0):
        """Returns a flat chronological list of state strings: ['idle', 'active.heating', ...]."""
        return [state_str for _, state_str in self.get_states(tonic_name=tonic_name, layer=layer)]

    def get_sparkles(self, tonic_name=None, fmt="flat"):
        """
        Returns a chronological list of executed sparkles.
        - tonic_name: Optional str or list/tuple/set of tonic names.
        - fmt:
            * 'flat' / 'name' (default): 'ttse__on_enter'
            * 'tonic': 'dut.ttse__on_enter'
            * 'state' / 'full': 'dut[hello].ttse__on_enter' (or 'dut[1.test].ttsc__start_demo1',
              and 'dut.ttsc__finish' when the executed sparkle is stateless).
        """
        results = []
        fmt_mode = str(fmt).lower().strip()

        def format_entry(src, sp, trace_item):
            pure_sp = ttDistillerTraceDoc._display_sparkle_name(sp)
            if fmt_mode in ("tonic",):
                return f"{src}.{pure_sp}"
            if fmt_mode in ("state", "full"):
                st_str = ttDistillerTraceDoc._resolve_state_str(trace_item)
                return f"{src}{st_str}.{pure_sp}"
            return pure_sp

        for trace in self._traces:
            t_type = trace.get("type")
            src = trace.get("source")
            if not self._matches_tonic_filter(src, tonic_name):
                continue

            if t_type in ("sparkle_start", "sparkle_packed"):
                sp = trace.get("sparkle")
                if sp:
                    results.append(format_entry(src, sp, trace))
            elif t_type == "log" and "PLACEBO" in trace.get("markers", []):
                sp = trace.get("probes", {}).get("sparkle")
                if sp:
                    results.append(format_entry(src, sp, trace))
        return results

    def get_logs(self, tonic_name=None, marker=None):
        """Returns a chronological list of log messages: [(timestamp, source, message, markers, probes), ...]."""
        results = []
        for event in self._iter_unpacked_events():
            if event.get("type") == "log":
                if not self._matches_tonic_filter(event.get("source"), tonic_name):
                    continue
                markers = event.get("markers", [])
                if marker and marker not in markers:
                    continue
                results.append((
                    event.get("timestamp"),
                    event.get("source"),
                    event.get("message"),
                    markers,
                    event.get("probes", {}),
                ))

        return results

    def _event_matches_token(self, event, token):
        if ":" in token:
            kind, expected = token.split(":", 1)
            kind = kind.lower().strip()
        else:
            kind, expected = "any", token

        t_type = event.get("type")

        if kind in ("state", "any"):
            if t_type == "system" and event.get("system") == "state_changed":
                if event.get("layer", 0) == 0:
                    prim, sec = event.get("state", (None, None))
                    state_str = f"{prim}.{sec}" if sec else str(prim)
                    if state_str == expected:
                        return True

        if kind in ("sparkle", "any"):
            if t_type in ("sparkle_start", "sparkle_packed"):
                if event.get("sparkle") == expected:
                    return True
            elif t_type == "log" and "PLACEBO" in event.get("markers", []):
                if expected in event.get("markers", []):
                    return True

        if kind in ("marker", "any"):
            if t_type == "log" and expected in event.get("markers", []):
                return True

        if kind == "probe" and "=" in expected:
            p_key, p_val_str = expected.split("=", 1)
            if t_type == "log" and p_key in event.get("probes", {}):
                if str(event["probes"][p_key]) == p_val_str:
                    return True

        return False

    def has_sequence(self, expected_sequence, tonic_name=None, strict=False):
        """
        Verifies that the given sequence of events occurred in chronological order.
        """
        if not expected_sequence:
            return True

        events = [
            e
            for e in self._iter_unpacked_events()
            if self._matches_tonic_filter(e.get("source"), tonic_name)
        ]

        if not strict:
            seq_idx = 0
            for ev in events:
                if self._event_matches_token(ev, expected_sequence[seq_idx]):
                    seq_idx += 1
                    if seq_idx >= len(expected_sequence):
                        return True
            return False

        matched_tokens = []
        for ev in events:
            for token in expected_sequence:
                if self._event_matches_token(ev, token):
                    matched_tokens.append(token)
                    break

        n = len(expected_sequence)
        for i in range(len(matched_tokens) - n + 1):
            if matched_tokens[i : i + n] == list(expected_sequence):
                return True
        return False

        # =========================================================================
        # 4. DOCUMENT, SCREEN LOG & MERMAID DELEGATION (ttDistillerTraceDoc)
        # =========================================================================
        def create_doc(self, title=None):
            """Creates a fluent ttDistillerTraceDoc instance bound to this trace."""
            resolved_title = f"Test Report: {self.scenario_name}" if title is None else title
            return ttDistillerTraceDoc(self, title=resolved_title)

        def to_screen_log(self, colored=False, font_size=8):
            """Returns the trace formatted as a ttScreenPrinter log string."""
            return ttDistillerTraceDoc.format_screen_log(
                self,
                colored=colored,
                font_size=font_size,
            )

        def to_mermaid_sequence(
                self,
                tonics=None,
                tonic_order=None,
                include_states=True,
                include_logs=True,
                include_probes=False,
                include_steps=True,
                include_system_sparkles=False,
        ):
            """Generates a Mermaid sequenceDiagram from this trace."""
            target_trace = self.for_tonics(*tonics) if tonics else self
            return ttDistillerTraceDoc.format_mermaid_sequence(
                target_trace,
                tonics=tonics,
                tonic_order=tonic_order,
                include_states=include_states,
                include_logs=include_logs,
                include_probes=include_probes,
                include_steps=include_steps,
                include_system_sparkles=include_system_sparkles,
                step_reports=self._step_reports,
            )

        def to_mermaid_states(
                self,
                tonic_name,
                layers=None,
                layer=None,
                separate_layers=False,
                label_mode="count",
                max_numbers=6,
        ):
            """Generates a deduplicated Mermaid stateDiagram-v2 for 'tonic_name'."""
            return ttDistillerTraceDoc.format_mermaid_states(
                self,
                tonic_name,
                layers=layers,
                layer=layer,
                separate_layers=separate_layers,
                label_mode=label_mode,
                max_numbers=max_numbers,
            )

        def to_mermaid_state_sequence(
                self,
                tonic_name,
                layers=None,
                separate_layers=False,
                numbered=False,
        ):
            """Generates a chronological Mermaid state sequenceDiagram for 'tonic_name'."""
            return ttDistillerTraceDoc.format_mermaid_state_sequence(
                self,
                tonic_name,
                layers=layers,
                separate_layers=separate_layers,
                numbered=numbered,
            )

        def to_mermaid_state_timeline(
                self,
                tonic_name,
                layers=None,
                fallback_to_sequence=False,
                numbered=False,
        ):
            """Generates a non-overlapping Mermaid Gantt state timeline for 'tonic_name'."""
            return ttDistillerTraceDoc.format_mermaid_state_timeline(
                self,
                tonic_name,
                layers=layers,
                fallback_to_sequence=fallback_to_sequence,
                numbered=numbered,
            )

        def to_mermaid_timeline(self, probe_name, tonic_name=None):
            """Generates a Mermaid xychart-beta timeline for 'probe_name'."""
            return ttDistillerTraceDoc.format_mermaid_timeline(
                self,
                probe_name,
                tonic_name=tonic_name,
            )

        def __len__(self):
            return len(self._traces)

```

## `File: TaskTonic/ttDistillerTraceDoc.py`
```python
# ttDistillerTraceDoc.py
from datetime import datetime
import html
import re
from .ttLedger import ttTime


class ttDistillerTraceDoc:
    """
    Fluent Markdown, Mermaid & Screen-Log document generator for one or more ttDistillerTrace objects.
    Assembles rich test reports, storyboard summaries, sequence diagrams with embedded test steps,
    state diagrams, state sequences, state timelines, probe tables, and formatted screen logs.
    """

    # Known TaskTonic Sparkle method prefixes (longest first to avoid partial matches)
    _SPARKLE_PREFIXES = (
        "_ttss",
        "_tts",
        "ttsc",
        "ttse",
        "tts",
        "ttqt",
        "tttk",
        "scoop",
    )

    # Prefix color palette matching VS Code / terminal trace themes
    _HTML_COLORS = {
        "BLUE": "#569cd6",
        "DIM": "#858585",
        "RESET": "#d4d4d4",
        "GREEN": "#6a9955",
        "CYAN": "#4ec9b0",
        "ORANGE": "#ce9178",
        "RED": "#f44747",
    }

    # Theme-safe translucent fills for multi-layer boxes (no spaces inside rgba())
    _LAYER_BOX_COLORS = (
        "rgba(86,156,214,0.12)",
        "rgba(176,120,220,0.12)",
        "rgba(106,153,85,0.12)",
        "rgba(206,145,120,0.12)",
    )

    # Theme-safe translucent fills for sequenceDiagram rect highlight blocks
    _SUBSTATE_RECT_COLOR = "rgba(78, 201, 176, 0.14)"
    _STEP_RECT_COLOR = "rgba(86, 156, 214, 0.14)"

    # Unicode replacements avoid Mermaid's internal encodeEntities() placeholders
    _MERMAID_SEQ_TRANS = str.maketrans({
        "#": "\uFF03",
        ";": "\u037E",
        "<": "\u2039",
        ">": "\u203A",
        '"': "'",
        "\r": "",
        "\n": "<br/>",
    })

    _MERMAID_STATE_TRANS = str.maketrans({
        "#": "\uFF03",
        ";": "\u037E",
        ":": "\uFF1A",
        "<": "\u2039",
        ">": "\u203A",
        "\r": "",
        "\n": " ",
    })

    _MERMAID_GANTT_TRANS = str.maketrans({
        "#": "\uFF03",
        ";": "\u037E",
        ":": "\uFF1A",
        ",": "\uFF0C",
        '"': "'",
        "\r": "",
        "\n": " ",
    })

    _MERMAID_QUOTED_TRANS = str.maketrans({
        '"': "'",
        "\r": "",
        "\n": " ",
    })

    def __init__(self, trace=None, title=None):
        self.trace = trace
        self.sections = []
        if title:
            self.add_header(title, level=1)

    def use_trace(self, trace):
        self.trace = trace
        return self

    def _resolve_trace(self, trace=None):
        active = trace if trace is not None else self.trace
        if active is None:
            raise ValueError("No ttDistillerTrace bound to ttDistillerTraceDoc.")
        return active

    @classmethod
    def _sanitize_mermaid_sequence(cls, text):
        """Escapes characters that break or truncate Mermaid sequenceDiagram text."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        text_str = text_str.replace("->", "\u2192").replace("<-", "\u2190")
        sanitized = text_str.translate(cls._MERMAID_SEQ_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _sanitize_mermaid_state_label(cls, text):
        """Escapes characters that break Mermaid stateDiagram-v2 transition labels."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        text_str = text_str.replace("->", "\u2192").replace("<-", "\u2190")
        sanitized = text_str.translate(cls._MERMAID_STATE_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _sanitize_mermaid_gantt(cls, text):
        """Escapes characters that break Mermaid gantt section or task labels."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        text_str = text_str.replace("->", "\u2192").replace("<-", "\u2190")
        sanitized = text_str.translate(cls._MERMAID_GANTT_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _sanitize_mermaid_quoted(cls, text):
        """Sanitizes text placed inside double-quoted Mermaid strings."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        sanitized = text_str.translate(cls._MERMAID_QUOTED_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _make_mermaid_id(cls, raw):
        """Builds a clean Mermaid identifier from an arbitrary state or layer name."""
        cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(raw))
        if not cleaned or cleaned[0].isdigit():
            return f"s_{cleaned}"
        return cleaned

    @classmethod
    def _extract_handler_state_part(cls, raw_name):
        """Extracts the bound state suffix from a raw Sparkle method name, or '' if generic."""
        if not raw_name or "__" not in raw_name:
            return ""
        left, _ = raw_name.split("__", 1)
        for prefix in cls._SPARKLE_PREFIXES:
            if left.startswith(prefix + "_") and left != prefix:
                return left[len(prefix) + 1:]
        return ""

    @classmethod
    def _is_substate_handler(cls, raw_name, prim, sec, layer=0):
        """Returns True only when raw_name explicitly binds to the given (prim, sec) sub-state."""
        if not prim or not sec:
            return False
        state_part = cls._extract_handler_state_part(raw_name)
        if not state_part:
            return False
        expected = f"{prim}_{sec}"
        if state_part == expected:
            return True
        if layer > 0 and state_part in (f"L{layer}_{expected}", f"l{layer}_{expected}"):
            return True
        return False

    @classmethod
    def _state_part_matches_state(cls, state_part, prim, sec, layer):
        """Returns True if state_part corresponds to the given (prim, sec) on layer."""
        if not state_part or prim is None:
            return False
        candidates = {prim}
        if layer > 0:
            candidates.add(f"L{layer}_{prim}")
            candidates.add(f"l{layer}_{prim}")
        if sec is not None:
            candidates.add(f"{prim}_{sec}")
            if layer > 0:
                candidates.add(f"L{layer}_{prim}_{sec}")
                candidates.add(f"l{layer}_{prim}_{sec}")
        return state_part in candidates

    @classmethod
    def _format_transition_trigger(
            cls,
            raw_trigger,
            from_prim,
            from_sec,
            to_prim,
            to_sec,
            layer,
            substate_lookup,
    ):
        """Formats a trigger Sparkle, prefixing [state]. when triggered cross-layer."""
        base_label = cls._display_sparkle_name(raw_trigger)
        state_part = cls._extract_handler_state_part(raw_trigger)
        if not state_part:
            return base_label
        if cls._state_part_matches_state(state_part, from_prim, from_sec, layer):
            return base_label
        if cls._state_part_matches_state(state_part, to_prim, to_sec, layer):
            return base_label
        display_state = substate_lookup.get(state_part, state_part)
        return f"[{display_state}].{base_label}"

    @classmethod
    def _format_duration_short(cls, seconds):
        """Formats an elapsed duration compactly (e.g. 250ms, 2.0s, 1m5.5s)."""
        if seconds >= 60.0:
            minutes, secs = divmod(seconds, 60.0)
            return f"{int(minutes)}m{secs:.1f}s"
        if seconds >= 1.0:
            return f"{seconds:.1f}s"
        ms = int(round(seconds * 1000.0))
        return f"{ms}ms"

    @classmethod
    def _format_hhmmss_ms(cls, seconds):
        """Formats relative seconds as HH:mm:ss.SSS for Mermaid gantt charts."""
        total_ms = max(0, int(round(seconds * 1000.0)))
        hours, rem_ms = divmod(total_ms, 3600000)
        minutes, rem_ms = divmod(rem_ms, 60000)
        secs, ms = divmod(rem_ms, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"

    @classmethod
    def _choose_gantt_axis(cls, total_span_sec):
        """Selects an uncluttered axisFormat and optional tickInterval for a gantt chart."""
        if total_span_sec < 2.0:
            return "%S.%L", None
        if total_span_sec < 120.0:
            candidates = (1, 2, 3, 5, 10, 15, 20, 30)
            chosen = candidates[-1]
            for step in candidates:
                if total_span_sec / step <= 5.5:
                    chosen = step
                    break
            return "%M:%S", f"{chosen}second"
        candidates = (1, 2, 5, 10, 15, 30, 60)
        chosen = candidates[-1]
        for step in candidates:
            if (total_span_sec / 60.0) / step <= 5.5:
                chosen = step
                break
        return "%H:%M:%S", f"{chosen}minute"

    @classmethod
    def _resolve_layers_arg(cls, layers=None, layer=None):
        """Normalizes layers/layer arguments into a list of layer indices or None."""
        if layer is not None:
            return [layer]
        if isinstance(layers, int):
            return [layers]
        if layers is not None:
            return list(layers)
        return None

    @classmethod
    def _extract_state_transitions(cls, trace_obj, tonic_name, layers=None):
        """Extracts normalized state transitions and relative trace timing for one Tonic."""
        layer_filter = set(layers) if layers is not None else None
        active_raw_sparkle = "init"
        current_raw_sparkle = "init"
        sparkle_by_tag = {}
        pending_layer_triggers = {}
        known_substates = set()
        raw_transitions = []
        first_ts = None
        last_ts = None

        for event in trace_obj._iter_unpacked_events():
            ev_ts = event.get("timestamp")
            if isinstance(ev_ts, (int, float)):
                if first_ts is None:
                    first_ts = ev_ts
                last_ts = ev_ts

            if event.get("source") != tonic_name:
                continue

            t_type = event.get("type")
            if t_type in ("sparkle_start", "sparkle_packed"):
                raw_sp = event.get("sparkle", "sparkle")
                current_raw_sparkle = raw_sp
                tag = event.get("log_tag")
                if tag is not None:
                    sparkle_by_tag[tag] = raw_sp
                sp = cls._display_sparkle_name(raw_sp)
                if sp not in ("ttse__on_exit", "ttse__on_enter"):
                    active_raw_sparkle = raw_sp

            elif t_type == "system" and event.get("system") == "commit_state_transitions":
                for tr_layer in (event.get("transitions") or {}).keys():
                    pending_layer_triggers[tr_layer] = current_raw_sparkle

            elif t_type == "system" and event.get("system") == "state_changed":
                layer = event.get("layer", 0)
                prim, sec = event.get("state", (None, None))
                if prim is not None and sec is not None:
                    known_substates.add((prim, sec))

                pending_sp = pending_layer_triggers.pop(layer, None)
                if layer_filter is not None and layer not in layer_filter:
                    continue

                tag = event.get("log_tag")
                tag_sp = sparkle_by_tag.get(tag) if tag is not None else None
                ev_sp = event.get("trigger_sparkle")

                if ev_sp:
                    ev_base = cls._display_sparkle_name(ev_sp)
                    if cls._extract_handler_state_part(ev_sp):
                        raw_trigger = ev_sp
                    elif tag_sp and cls._display_sparkle_name(tag_sp) == ev_base:
                        raw_trigger = tag_sp
                    elif pending_sp and cls._display_sparkle_name(pending_sp) == ev_base:
                        raw_trigger = pending_sp
                    else:
                        raw_trigger = ev_sp
                elif tag_sp:
                    raw_trigger = tag_sp
                elif pending_sp:
                    raw_trigger = pending_sp
                else:
                    raw_trigger = active_raw_sparkle

                ts_val = ev_ts if isinstance(ev_ts, (int, float)) else (last_ts or 0.0)
                raw_transitions.append({
                    "layer": layer,
                    "prim": prim,
                    "sec": sec,
                    "raw_trigger": raw_trigger,
                    "ts": ts_val,
                })

        if first_ts is None or first_ts < 315360000:
            base_ts = 0.0
        else:
            base_ts = first_ts

        substate_lookup = {f"{p}_{s}": f"{p}.{s}" for p, s in known_substates}
        cur_state_by_layer = {}

        for item in raw_transitions:
            layer = item["layer"]
            from_prim, from_sec = cur_state_by_layer.get(layer, (None, None))
            to_prim, to_sec = item["prim"], item["sec"]
            item["rel_ts"] = max(0.0, item["ts"] - base_ts)
            item["trigger"] = cls._format_transition_trigger(
                item["raw_trigger"],
                from_prim,
                from_sec,
                to_prim,
                to_sec,
                layer,
                substate_lookup,
            )
            cur_state_by_layer[layer] = (to_prim, to_sec)

        trace_end_rel = max(0.0, (last_ts - base_ts)) if last_ts is not None else 0.0
        return raw_transitions, trace_end_rel

    def add_header(self, text, level=2):
        hashes = "#" * max(1, min(6, int(level)))
        self.sections.append(f"{hashes} {text}\n")
        return self

    def add_text(self, text):
        self.sections.append(f"{text}\n")
        return self

    def add_list(self, items, ordered=False):
        lines = []
        for idx, item in enumerate(items, start=1):
            prefix = f"{idx}." if ordered else "-"
            lines.append(f"{prefix} {item}")
        self.sections.append("\n".join(lines) + "\n")
        return self

    def add_step_summary_table(self, title="Scenario Step & Trigger Analysis", trace=None):
        if title:
            self.add_header(title, level=3)

        base_trace = self._resolve_trace(trace)
        statuses = base_trace.get_step_statuses()
        if not statuses:
            self.add_text("_No steps or triggers recorded._")
            return self

        lines = [
            "| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |",
            "| :--- | :--- | :---: | :---: | :--- |",
        ]
        for st in statuses:
            badge = "PASS" if st["matched"] else "FAIL"
            win = st["winning_group"] or st["expression"]
            phase_label = "Trigger" if st["type"] == "TRIGGER" else "Step"
            lines.append(
                f"| `{phase_label}` | **{st['name']}** | `{badge}` | "
                f"{st['trigger_count']} | `{win}` |"
            )
        self.sections.append("\n".join(lines) + "\n")
        return self

    def add_probe_table(self, *probe_names, tonic_name=None, title="Recorded Probes", trace=None):
        if title:
            self.add_header(title, level=3)

        base_trace = self._resolve_trace(trace)
        rows = []
        for p_name in probe_names:
            for ts, val in base_trace.get_probes(p_name, tonic_name=tonic_name):
                rows.append((ts, p_name, val))

        rows.sort(key=lambda r: r[0])
        if not rows:
            self.add_text("_No matching probes recorded._")
            return self

        lines = [
            "| Timestamp (s) | Probe | Value |",
            "| :--- | :--- | :--- |",
        ]
        for ts, p_name, val in rows:
            lines.append(f"| `{ts:.3f}` | `{p_name}` | `{repr(val)}` |")
        self.sections.append("\n".join(lines) + "\n")
        return self

    def add_screen_log(
            self,
            title="Complete Execution Trace Log",
            colored=True,
            font_size=8,
            trace=None,
    ):
        """Adds a formatted screen trace log block to the document."""
        if title:
            self.add_header(title, level=3)

        base_trace = self._resolve_trace(trace)
        log_block = self.format_screen_log(
            base_trace,
            colored=colored,
            font_size=font_size,
        )
        if not colored:
            self.sections.append(f"```text\n{log_block}\n```\n")
        else:
            self.sections.append(log_block + "\n")
        return self

    @classmethod
    def format_screen_log(cls, trace_obj, colored=False, font_size=8):
        entries = []
        for t in trace_obj._traces:
            cls._format_trace_entry(t, entries)

        if not colored:
            return "\n".join(text for _, text in entries)

        html_lines = [
            f'<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; '
            f'border-radius: 6px; font-family: Consolas, monospace; '
            f'font-size: {font_size}px; line-height: 1.35; overflow-x: auto;">'
        ]
        for color_key, text in entries:
            hex_color = cls._HTML_COLORS.get(color_key, "#d4d4d4")
            escaped = html.escape(text)
            if "!!]" in escaped and color_key == "DIM":
                escaped = escaped.replace(
                    "[in ",
                    f'<span style="color: {cls._HTML_COLORS["RED"]}; font-weight: bold;">[in ',
                ).replace("!!]", "!!]</span>")
            html_lines.append(f'<span style="color: {hex_color};">{escaped}</span>')
        html_lines.append("</pre>")
        return "\n".join(html_lines)

    @classmethod
    def _format_time(cls, ts):
        if ts < 315360000:
            hours, remainder = divmod(ts, 3600)
            minutes, seconds = divmod(remainder, 60)
            milliseconds = int((ts % 1) * 1000)
            return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}.{milliseconds:03d}"
        return datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3]

    @classmethod
    def _display_sparkle_name(cls, name):
        display_name = name
        if "__" in display_name:
            left, right = display_name.split("__", 1)
            for prefix in cls._SPARKLE_PREFIXES:
                if left.startswith(prefix + "_") and left != prefix:
                    return f"{prefix}__{right}"
        return display_name

    @classmethod
    def _format_states(cls, states_dict):
        if not states_dict or 0 not in states_dict:
            return ""
        prim, sec = states_dict[0]
        if not prim:
            return ""
        return f"[{prim}.{sec}]" if sec else f"[{prim}]"

    @classmethod
    def _resolve_state_str(cls, t):
        if "state_label" in t:
            return t["state_label"] or ""
        return cls._format_states(t.get("states", {}))

    @classmethod
    def _build_prefix(cls, ty, ts_val, tag_val, id_val):
        ts = cls._format_time(ts_val)
        tag = str(tag_val).zfill(4) if tag_val is not None else "----"
        if isinstance(id_val, int):
            tid = str(id_val).zfill(2)
        elif id_val is None:
            tid = "??"
        else:
            tid = "--"
        return f"{ty} [{ts}-{tag}] {tid} - "

    @classmethod
    def _append_padded(cls, entries, color_key, prefix, main_text, info_dict=None):
        if info_dict:
            padding = max(1, 55 - len(main_text))
            main_text = f"{main_text}{'.' * padding} {info_dict}"
        entries.append((color_key, f"{prefix}{main_text}"))

    @classmethod
    def _format_trace_entry(cls, t, entries, ty_override=None):
        t_type = t.get("type")
        ts = t.get("timestamp", ttTime.now())

        if t_type == "lifecycle":
            entity = str(t.get("entity", "")).lower()
            action = str(t.get("action", "")).lower()
            name = t.get("name", "Unknown")
            t_id = t.get("id")

            if entity == "tonic" and action == "register":
                real_type = t.get("class_type", "ttTonic")
                cat_name = t.get("catalyst", "Unknown")
                prefix = cls._build_prefix("FL", ts, None, t_id)
                main_text = f"{name} (CREATED: {real_type} <C: {cat_name}>)"
                info_dict = {
                    "lifecycle": {
                        "phase": "creation",
                        "id": t_id,
                        "name": name,
                        "base": t.get("base_id"),
                        "type": real_type,
                        "catalyst": cat_name,
                        "interfaces": t.get("interfaces", []),
                        "states": t.get("states", []),
                    }
                }
                cls._append_padded(entries, "BLUE", prefix, main_text, info_dict)

            elif entity == "tonic" and action == "unregister":
                prefix = cls._build_prefix("FL", ts, None, t_id)
                main_text = f"{name} (DESTROYED)"
                info_dict = {"lifecycle": {"phase": "destruction", "id": t_id, "name": name}}
                cls._append_padded(entries, "BLUE", prefix, main_text, info_dict)

            elif entity == "catalyst":
                prefix = cls._build_prefix("FC", ts, None, t_id)
                mode = t.get("mode", "Unknown")
                if action == "start":
                    main_text = f"{name} (STARTED: Catalyst [{mode}])"
                elif action == "unregister":
                    main_text = f"{name} (STOPPED: Catalyst)"
                else:
                    main_text = f"{name} ({action.upper()}: Catalyst)"
                info_dict = {"lifecycle": {"phase": action, "name": name, "mode": mode}}
                cls._append_padded(entries, "BLUE", prefix, main_text, info_dict)

            elif entity == "app":
                ts_str = cls._format_time(ts)
                if action in ("start", "start_test"):
                    entries.append(("BLUE", "=" * 60))
                    entries.append(("BLUE", f"=== Scenario Started: '{name}' at {ts_str} ==="))
                    entries.append(("BLUE", "=" * 60))
                elif action == "finish":
                    dur = t.get("duration_sec", 0)
                    entries.append(("BLUE", "-" * 60))
                    entries.append((
                        "BLUE",
                        f"FA [{ts_str}-----] -- - Logging finished. App duration: {dur:.3f}s",
                    ))
                    entries.append(("BLUE", "=" * 60))

        elif t_type == "sparkle_queued":
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            caller = t.get("caller", "System")
            sparkle = cls._display_sparkle_name(t.get("sparkle", "Unknown"))
            t_id = t.get("id")
            prefix = cls._build_prefix("SC", ts, log_tag, t_id)
            state_str = cls._resolve_state_str(t)
            main_text = f"{t_name}{state_str} <--- {sparkle} (from: {caller})"
            cls._append_padded(entries, "DIM", prefix, main_text)

        elif t_type in ("sparkle_start", "sparkle_end") or ty_override in ("SS", "SE", "SP"):
            ty = ty_override or ("SS" if t_type == "sparkle_start" else "SE")
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            sparkle = cls._display_sparkle_name(t.get("sparkle", "Unknown"))
            t_id = t.get("id")
            color_key = "RESET" if ty == "SP" else "DIM"
            prefix = cls._build_prefix(ty, ts, log_tag, t_id)
            state_str = cls._resolve_state_str(t)

            if ty in ("SS", "SP"):
                main_text = f"{t_name}{state_str}.{sparkle}()"
                info_dict = {}
                if t.get("args"):
                    info_dict["args"] = t.get("args")
                if t.get("kwargs"):
                    info_dict["kwargs"] = t.get("kwargs")
                cls._append_padded(entries, color_key, prefix, main_text, info_dict or None)
            else:
                dur = t.get("duration", 0.0)
                dur_str = f"[in {dur:.3f}s!!]" if dur > 0.3 else f"[in {dur:.3f}s]"
                main_text = f"{t_name}{state_str}.{sparkle} {dur_str}"
                cls._append_padded(entries, color_key, prefix, main_text)

        elif t_type == "sparkle_packed":
            cls._format_trace_entry(t, entries, ty_override="SP")
            for event in t.get("events", []):
                cls._format_trace_entry(event, entries)
            cls._format_trace_entry(t, entries, ty_override="SE")

        elif t_type == "system":
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            t_id = t.get("id")
            prefix = cls._build_prefix("FS", ts, log_tag, t_id)
            sys_action = t.get("system", "")

            if sys_action == "commit_state_transitions":
                main_text = f"{t_name} -> COMMIT PENDING"
                info_dict = {"transitions": t.get("transitions", {})}
                cls._append_padded(entries, "GREEN", prefix, main_text, info_dict)
            elif sys_action == "state_changed":
                prim, sec = t.get("state", (None, None))
                state_str = f"{prim}.{sec}" if sec else str(prim)
                layer = t.get("layer", 0)
                layer_str = f" (layer {layer})" if layer > 0 else ""
                main_text = f"{t_name} -> TO STATE [{state_str}]{layer_str}"
                cls._append_padded(entries, "GREEN", prefix, main_text)
            else:
                main_text = f"{t_name} -> {sys_action}"
                cls._append_padded(entries, "GREEN", prefix, main_text)

        elif t_type == "log":
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            t_id = t.get("id")
            prefix = cls._build_prefix("SL", ts, log_tag, t_id)
            msg = str(t.get("message", ""))
            markers = t.get("markers", [])
            probes = t.get("probes", {})

            if "STATE" in markers and "TO STATE:" in msg:
                state_val = msg.split("TO STATE:")[1].strip().replace("_", ".")
                fs_prefix = cls._build_prefix("FS", ts, log_tag, t_id)
                cls._append_padded(
                    entries,
                    "GREEN",
                    fs_prefix,
                    f"{t_name} -> TO STATE [{state_val}]",
                )
                return

            if msg == "None":
                msg = ""

            probe_str = f"| probes: {probes}" if probes else ""
            marker_str = f" {markers}" if markers else ""
            content = f"{msg}{marker_str} {probe_str}".strip()
            if content.startswith("| "):
                content = content[2:]
            if content:
                content = content.replace("\n", "\n" + " " * 28)
                entries.append(("CYAN", f"{prefix}{content}"))

        elif t_type == "dlog":
            source = t.get("source", "Tester")
            dlog_type = t.get("dlog_type", "DL")
            msg = str(t.get("message", ""))
            markers = t.get("markers", [])
            probes = t.get("probes", {})
            prefix = cls._build_prefix(dlog_type, ts, None, None)

            extras = ""
            if probes:
                extras += f" | probes: {probes}"
            if markers:
                extras += f" {markers}"

            msg_lines = msg.split("\n")
            entries.append(("ORANGE", f"{prefix}{source} - {msg_lines[0]}{extras}"))
            indent = " " * (28 + len(source) + 3)
            for l_str in msg_lines[1:]:
                entries.append(("ORANGE", f"{indent}{l_str}"))

    def add_sequence_diagram(
            self,
            title="Sparkle & State Sequence Diagram",
            tonics=None,
            tonic_order=None,
            include_states=True,
            include_logs=True,
            include_probes=False,
            include_steps=True,
            include_system_sparkles=False,
            trace=None,
    ):
        """Adds a Sparkle & State sequence diagram with optional participant ordering."""
        if title:
            self.add_header(title, level=3)
        base_trace = self._resolve_trace(trace)
        target_trace = base_trace.for_tonics(*tonics) if tonics else base_trace
        mermaid_block = self.format_mermaid_sequence(
            target_trace,
            tonics=tonics,
            tonic_order=tonic_order,
            include_states=include_states,
            include_logs=include_logs,
            include_probes=include_probes,
            include_steps=include_steps,
            include_system_sparkles=include_system_sparkles,
            step_reports=base_trace._step_reports,
        )
        self.sections.append(mermaid_block + "\n")
        return self

    def add_state_diagram(
            self,
            tonic_name,
            layers=None,
            layer=None,
            separate_layers=False,
            title=None,
            label_mode="count",
            max_numbers=6,
            trace=None,
    ):
        """Adds a deduplicated stateDiagram-v2 with composite sub-state and multi-layer blocks."""
        resolved_layers = self._resolve_layers_arg(layers=layers, layer=layer)
        if title is None:
            if resolved_layers is not None and len(resolved_layers) == 1:
                header = f"State Machine Flow: `{tonic_name}` (Layer {resolved_layers[0]})"
            else:
                header = f"State Machine Flow: `{tonic_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)

        base_trace = self._resolve_trace(trace)
        diagram = self.format_mermaid_states(
            base_trace,
            tonic_name,
            layers=resolved_layers,
            separate_layers=separate_layers,
            label_mode=label_mode,
            max_numbers=max_numbers,
        )
        self.sections.append(diagram + "\n")
        return self

    def add_state_sequence(
            self,
            tonic_name,
            layers=None,
            separate_layers=False,
            numbered=False,
            title=None,
            trace=None,
    ):
        """Adds a chronological state sequence diagram with timestamps and sub-state blocks."""
        resolved_layers = self._resolve_layers_arg(layers=layers)
        if title is None:
            header = f"State Sequence: `{tonic_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)

        base_trace = self._resolve_trace(trace)
        diagram = self.format_mermaid_state_sequence(
            base_trace,
            tonic_name,
            layers=resolved_layers,
            separate_layers=separate_layers,
            numbered=numbered,
        )
        self.sections.append(diagram + "\n")
        return self

    def add_state_timeline(
            self,
            tonic_name,
            layers=None,
            title=None,
            fallback_to_sequence=False,
            numbered=False,
            trace=None,
    ):
        """Adds a non-overlapping Gantt state timeline across one or more layers."""
        resolved_layers = self._resolve_layers_arg(layers=layers)
        if title is None:
            header = f"State Timeline: `{tonic_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)

        base_trace = self._resolve_trace(trace)
        diagram = self.format_mermaid_state_timeline(
            base_trace,
            tonic_name,
            layers=resolved_layers,
            fallback_to_sequence=fallback_to_sequence,
            numbered=numbered,
        )
        self.sections.append(diagram + "\n")
        return self

    def add_probe_chart(self, probe_name, tonic_name=None, title=None, trace=None):
        if title is None:
            header = f"Probe Timeline: `{probe_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)
        base_trace = self._resolve_trace(trace)
        self.sections.append(
            self.format_mermaid_timeline(base_trace, probe_name, tonic_name=tonic_name) + "\n"
        )
        return self

    @classmethod
    def format_mermaid_sequence(
            cls,
            trace_obj,
            tonics=None,
            tonic_order=None,
            include_states=True,
            include_logs=True,
            include_probes=False,
            include_steps=True,
            include_system_sparkles=False,
            step_reports=None,
    ):
        """Formats a Sparkle & State sequenceDiagram with configurable participant ordering."""
        body_lines = []
        queued_callers = {}
        appeared_order = []
        appeared_set = set()

        def _note_participant(name):
            if name and name not in appeared_set:
                appeared_set.add(name)
                appeared_order.append(name)

        step_markers_map = {}
        if include_steps and step_reports:
            for rep in step_reports:
                m_idx = rep.get("matched_trace_index")
                if m_idx is not None:
                    step_markers_map.setdefault(m_idx, []).append(rep["name"])

        for idx, event in enumerate(trace_obj._iter_unpacked_events()):
            t_type = event.get("type")
            src = event.get("source")

            if t_type == "sparkle_queued":
                tag = event.get("log_tag")
                if tag is not None:
                    queued_callers[tag] = event.get("caller", "System")

            elif t_type in ("sparkle_start", "sparkle_packed"):
                sp = cls._display_sparkle_name(event.get("sparkle", ""))
                if include_system_sparkles or not sp.startswith("_ttss__"):
                    tag = event.get("log_tag")
                    caller = queued_callers.get(tag, "System")
                    if caller == "System" and src:
                        caller = src
                    _note_participant(caller)
                    _note_participant(src)
                    safe_sp = cls._sanitize_mermaid_sequence(sp)
                    body_lines.append(f"    {caller}->>{src}: {safe_sp}()")

            elif (
                include_states
                and t_type == "system"
                and event.get("system") == "state_changed"
            ):
                prim, sec = event.get("state", (None, None))
                st_str = f"{prim}.{sec}" if sec else str(prim)
                layer = event.get("layer", 0)
                l_str = f" (L{layer})" if layer > 0 else ""
                _note_participant(src)
                safe_state = cls._sanitize_mermaid_sequence(st_str)
                body_lines.append(f"    Note over {src}: STATE [{safe_state}]{l_str}")

            elif include_logs and t_type == "log":
                msg = event.get("message") or ""
                markers = event.get("markers", [])
                probes = event.get("probes", {})
                m_str = f" {markers}" if markers else ""
                p_str = f" {probes}" if (include_probes and probes) else ""
                raw_note = f"{msg}{m_str}{p_str}".strip()
                clean_note = cls._sanitize_mermaid_sequence(raw_note)
                if clean_note:
                    _note_participant(src)
                    body_lines.append(f"    Note right of {src}: {clean_note}")

            # Emit step match banner immediately after the triggering event
            if idx in step_markers_map:
                _note_participant("Tester")
                for s_name in step_markers_map[idx]:
                    safe_step = cls._sanitize_mermaid_sequence(s_name)
                    body_lines.append(f"    rect {cls._STEP_RECT_COLOR}")
                    body_lines.append(f"    Note over Tester: Step Matched: {safe_step}")
                    body_lines.append("    end")

        if tonic_order is not None:
            preferred = list(tonic_order)
        elif tonics is not None:
            preferred = list(tonics)
        else:
            preferred = []

        explicit_tonics = set(tonics or [])
        ordered_participants = []
        seen_participants = set()

        for name in preferred:
            if name in seen_participants:
                continue
            if name in appeared_set or name in explicit_tonics:
                ordered_participants.append(name)
                seen_participants.add(name)

        for name in appeared_order:
            if name not in seen_participants:
                ordered_participants.append(name)
                seen_participants.add(name)

        header_lines = ["```mermaid", "sequenceDiagram", "    autonumber"]
        for name in ordered_participants:
            if name == "Tester":
                header_lines.append("    actor Tester")
            else:
                header_lines.append(f"    participant {name}")

        lines = header_lines + body_lines + ["```"]
        return "\n".join(lines)

    @classmethod
    def _format_state_edge_label(cls, base_label, steps, label_mode, max_numbers):
        """Formats a deduplicated stateDiagram-v2 transition label according to label_mode."""
        if not base_label:
            return ""
        if label_mode == "plain":
            return base_label
        if label_mode == "numbered":
            if len(steps) > max_numbers:
                shown = ", ".join(f"\uFF03{n}" for n in steps[:max_numbers])
                return f"{base_label} ({shown}, ... {len(steps)}x)"
            shown = ", ".join(f"\uFF03{n}" for n in steps)
            return f"{base_label} ({shown})"
        if len(steps) > 1:
            return f"{base_label} ({len(steps)}x)"
        return base_label

    @classmethod
    def _build_state_diagram_layer_lines(
            cls,
            layer_transitions,
            layer,
            label_mode,
            max_numbers,
            id_prefix="",
            indent="    ",
    ):
        """Builds Mermaid stateDiagram-v2 lines for a single layer."""
        lines = []
        if not layer_transitions:
            return lines

        def _prim_id(prim_name):
            return cls._make_mermaid_id(f"{id_prefix}{prim_name}")

        def _sub_id(prim_name, sec_name):
            return cls._make_mermaid_id(f"{id_prefix}{prim_name}_{sec_name}")

        composite_prims = {}
        substate_parent_map = {}
        simple_prim_aliases = {}

        for item in layer_transitions:
            prim = item["prim"]
            sec = item["sec"]
            if prim is None:
                continue
            pid = _prim_id(prim)
            if sec is not None:
                sid = _sub_id(prim, sec)
                if pid not in composite_prims:
                    composite_prims[pid] = {
                        "prim": prim,
                        "subs": [],
                        "edge_order": [],
                        "edge_steps": {},
                    }
                sub_entry = (sid, sec)
                if sub_entry not in composite_prims[pid]["subs"]:
                    composite_prims[pid]["subs"].append(sub_entry)
                substate_parent_map[sid] = pid
            elif pid not in simple_prim_aliases:
                simple_prim_aliases[pid] = prim

        outer_order = []
        outer_steps = {}

        def _record_outer(src_id, dst_id, lbl, step_num):
            key = (src_id, dst_id, lbl)
            if key not in outer_steps:
                outer_order.append(key)
                outer_steps[key] = []
            outer_steps[key].append(step_num)

        def _record_inner(pid, src_id, dst_id, lbl, step_num):
            comp = composite_prims[pid]
            key = (src_id, dst_id, lbl)
            if key not in comp["edge_steps"]:
                comp["edge_order"].append(key)
                comp["edge_steps"][key] = []
            comp["edge_steps"][key].append(step_num)

        cur_prim = None
        cur_sec = None

        for step_num, item in enumerate(layer_transitions, start=1):
            to_prim = item["prim"]
            to_sec = item["sec"]
            label = cls._sanitize_mermaid_state_label(item["trigger"])
            raw_trigger = item.get("raw_trigger", "")

            cur_pid = _prim_id(cur_prim) if cur_prim is not None else None
            to_pid = _prim_id(to_prim) if to_prim is not None else None

            # Case 1: Intra-composite transition (staying inside the same primary state)
            if (
                cur_prim is not None
                and cur_prim == to_prim
                and cur_pid in composite_prims
                and (cur_sec is not None or to_sec is not None)
            ):
                src_inner = _sub_id(cur_prim, cur_sec) if cur_sec is not None else "[*]"
                dst_inner = _sub_id(to_prim, to_sec) if to_sec is not None else "[*]"
                _record_inner(cur_pid, src_inner, dst_inner, label, step_num)
                cur_prim, cur_sec = to_prim, to_sec
                continue

            # Resolve outer source node (Variant A vs Variant B when leaving a composite)
            if cur_prim is None:
                src_outer = "[*]"
            elif (
                cur_pid in composite_prims
                and cur_sec is not None
                and cls._is_substate_handler(raw_trigger, cur_prim, cur_sec, layer=layer)
            ):
                src_outer = _sub_id(cur_prim, cur_sec)
            else:
                src_outer = cur_pid

            dst_outer = "[*]" if to_prim is None else to_pid
            _record_outer(src_outer, dst_outer, label, step_num)

            # Direct jump into a sub-state from another primary state: record internal entry
            if to_pid in composite_prims and to_sec is not None:
                _record_inner(to_pid, "[*]", _sub_id(to_prim, to_sec), "", step_num)

            cur_prim, cur_sec = to_prim, to_sec

        # Declare clean display labels whenever prefixed IDs are used for non-composite states
        if id_prefix:
            for pid, prim_label in simple_prim_aliases.items():
                if pid in composite_prims:
                    continue
                safe_prim = cls._sanitize_mermaid_quoted(prim_label)
                lines.append(f'{indent}state "{safe_prim}" as {pid}')

        emitted_composites = set()
        inner_indent = indent + "    "

        def _emit_composite(pid):
            if pid in emitted_composites or pid not in composite_prims:
                return
            emitted_composites.add(pid)
            comp = composite_prims[pid]
            safe_prim = cls._sanitize_mermaid_quoted(comp["prim"])
            if safe_prim == pid:
                lines.append(f"{indent}state {pid} {{")
            else:
                lines.append(f'{indent}state "{safe_prim}" as {pid} {{')
            for sid, sec_name in comp["subs"]:
                safe_sec = cls._sanitize_mermaid_quoted(f".{sec_name}")
                lines.append(f'{inner_indent}state "{safe_sec}" as {sid}')
            for inner_key in comp["edge_order"]:
                i_src, i_dst, i_base = inner_key
                i_steps = comp["edge_steps"][inner_key]
                i_label = cls._format_state_edge_label(
                    i_base,
                    i_steps,
                    label_mode,
                    max_numbers,
                )
                if i_label:
                    lines.append(f"{inner_indent}{i_src} --> {i_dst}: {i_label}")
                else:
                    lines.append(f"{inner_indent}{i_src} --> {i_dst}")
            lines.append(f"{indent}}}")

        for outer_key in outer_order:
            src_state, dst_state, base_label = outer_key
            if src_state in substate_parent_map:
                _emit_composite(substate_parent_map[src_state])

            steps = outer_steps[outer_key]
            full_label = cls._format_state_edge_label(
                base_label,
                steps,
                label_mode,
                max_numbers,
            )
            lines.append(f"{indent}{src_state} --> {dst_state}: {full_label}")

            if dst_state in composite_prims:
                _emit_composite(dst_state)

        for pid in composite_prims:
            _emit_composite(pid)

        return lines

    @classmethod
    def format_mermaid_states(
            cls,
            trace_obj,
            tonic_name,
            layers=None,
            layer=None,
            separate_layers=False,
            label_mode="count",
            max_numbers=6,
    ):
        """Formats a deduplicated stateDiagram-v2 across one or more layers.

        Uses Variant A (exit directly from sub-state node) when the transition was
        triggered by a sub-state-specific handler, and Variant B (exit from the
        composite primary state border) for primary or generic fallback handlers.
        """
        resolved_layers = cls._resolve_layers_arg(layers=layers, layer=layer)
        transitions, _ = cls._extract_state_transitions(
            trace_obj,
            tonic_name,
            layers=resolved_layers,
        )
        if not transitions:
            return "_No state transitions recorded._"

        active_layers = sorted({item["layer"] for item in transitions})

        if len(active_layers) == 1:
            only_layer = active_layers[0]
            body = cls._build_state_diagram_layer_lines(
                transitions,
                only_layer,
                label_mode,
                max_numbers,
                id_prefix="",
                indent="    ",
            )
            return "\n".join(["```mermaid", "stateDiagram-v2"] + body + ["```"])

        if separate_layers:
            blocks = []
            for lyr in active_layers:
                lyr_items = [item for item in transitions if item["layer"] == lyr]
                body = cls._build_state_diagram_layer_lines(
                    lyr_items,
                    lyr,
                    label_mode,
                    max_numbers,
                    id_prefix="",
                    indent="    ",
                )
                blocks.append(f"#### Layer {lyr}\n")
                blocks.append("\n".join(["```mermaid", "stateDiagram-v2"] + body + ["```"]))
            return "\n".join(blocks)

        lines = ["```mermaid", "stateDiagram-v2"]
        for idx, lyr in enumerate(active_layers):
            if idx > 0:
                lines.append("")
            lyr_items = [item for item in transitions if item["layer"] == lyr]
            lines.append(f'    state "Layer {lyr}" as L{lyr} {{')
            lines.extend(
                cls._build_state_diagram_layer_lines(
                    lyr_items,
                    lyr,
                    label_mode,
                    max_numbers,
                    id_prefix=f"L{lyr}_",
                    indent="        ",
                )
            )
            lines.append("    }")
        lines.append("```")
        return "\n".join(lines)

    @classmethod
    def _build_state_sequence_block(cls, transitions, active_layers, numbered=False):
        """Builds one Mermaid sequenceDiagram block representing state transitions."""
        multi_layer = len(active_layers) > 1

        # Group participants per layer; primary states with sub-states always keep a hub column
        layer_groups = {layer: [] for layer in active_layers}
        layer_group_map = {layer: {} for layer in active_layers}
        for item in transitions:
            layer = item["layer"]
            prim = item["prim"]
            sec = item["sec"]
            if prim is None:
                continue
            groups = layer_group_map[layer]
            if prim not in groups:
                entry = {"prim": prim, "has_bare": False, "subs": []}
                groups[prim] = entry
                layer_groups[layer].append(entry)
            entry = groups[prim]
            if sec is None:
                entry["has_bare"] = True
            elif sec not in entry["subs"]:
                entry["subs"].append(sec)

        def _pid(layer, prim, sec):
            prefix = f"L{layer}_" if multi_layer else ""
            if prim is None:
                return f"{prefix}_start"
            if sec is None:
                return cls._make_mermaid_id(f"{prefix}{prim}")
            return cls._make_mermaid_id(f"{prefix}{prim}_{sec}")

        lines = ["```mermaid", "sequenceDiagram"]
        if numbered:
            lines.append("    autonumber")

        for idx, layer in enumerate(active_layers):
            indent = "    "
            if multi_layer:
                color = cls._LAYER_BOX_COLORS[idx % len(cls._LAYER_BOX_COLORS)]
                lines.append(f"    box {color} Layer {layer}")
                indent = "        "

            start_id = _pid(layer, None, None)
            lines.append(f"{indent}participant {start_id} as [*]")

            for entry in layer_groups[layer]:
                prim = entry["prim"]
                safe_prim = cls._sanitize_mermaid_sequence(prim)
                prim_id = _pid(layer, prim, None)
                lines.append(f"{indent}participant {prim_id} as [{safe_prim}]")
                for sec in entry["subs"]:
                    sub_id = _pid(layer, prim, sec)
                    safe_sec = cls._sanitize_mermaid_sequence(sec)
                    lines.append(f"{indent}participant {sub_id} as [.{safe_sec}]")

            if multi_layer:
                lines.append("    end")

        current_state = {layer: (None, None) for layer in active_layers}
        last_ts = {layer: None for layer in active_layers}
        in_sub_rect = False
        rect_context = None

        for item in transitions:
            layer = item["layer"]
            to_prim = item["prim"]
            to_sec = item["sec"]
            from_prim, from_sec = current_state[layer]

            safe_trigger = cls._sanitize_mermaid_sequence(item["trigger"])
            rel_ts = item["rel_ts"]
            prev_ts = last_ts[layer]
            if prev_ts is not None and (rel_ts - prev_ts) >= 0.0005:
                dt_str = cls._format_duration_short(rel_ts - prev_ts)
                time_tag = f"@{rel_ts:.3f}s (+{dt_str})"
            else:
                time_tag = f"@{rel_ts:.3f}s"

            is_intra_sub = (
                from_prim is not None
                and from_prim == to_prim
                and (from_sec is not None or to_sec is not None)
            )

            # Case 1: Staying inside the same primary state (entering, switching, or exiting sub-state)
            if is_intra_sub:
                cur_context = (layer, from_prim)
                if in_sub_rect and rect_context != cur_context:
                    lines.append("    end")
                    in_sub_rect = False
                    rect_context = None

                if not in_sub_rect:
                    lines.append(f"    rect {cls._SUBSTATE_RECT_COLOR}")
                    in_sub_rect = True
                    rect_context = cur_context

                from_id = _pid(layer, from_prim, from_sec)
                to_id = _pid(layer, to_prim, to_sec)
                lines.append(f"        {from_id}-->>{to_id}: {safe_trigger} {time_tag}")

                # Explicit return to bare primary state closes the sub-state block immediately
                if to_sec is None:
                    lines.append("    end")
                    in_sub_rect = False
                    rect_context = None

                current_state[layer] = (to_prim, to_sec)
                last_ts[layer] = rel_ts
                continue

            # Case 2: Leaving a primary state while still in a sub-state -> collapse back to [prim]
            if from_sec is not None:
                from_sub_id = _pid(layer, from_prim, from_sec)
                from_prim_id = _pid(layer, from_prim, None)
                if not in_sub_rect or rect_context != (layer, from_prim):
                    if in_sub_rect:
                        lines.append("    end")
                    lines.append(f"    rect {cls._SUBSTATE_RECT_COLOR}")
                    in_sub_rect = True
                    rect_context = (layer, from_prim)
                lines.append(f"        {from_sub_id}-->>{from_prim_id}: @{rel_ts:.3f}s")
                lines.append("    end")
                in_sub_rect = False
                rect_context = None
                from_id = from_prim_id
            else:
                if in_sub_rect:
                    lines.append("    end")
                    in_sub_rect = False
                    rect_context = None
                from_id = _pid(layer, from_prim, None)

            # Case 3: Direct jump into a sub-state of a new primary state -> land on [prim], enter rect
            if to_prim is not None and to_sec is not None:
                to_prim_id = _pid(layer, to_prim, None)
                to_sub_id = _pid(layer, to_prim, to_sec)
                lines.append(f"    {from_id}-->>{to_prim_id}: {safe_trigger} {time_tag}")
                lines.append(f"    rect {cls._SUBSTATE_RECT_COLOR}")
                lines.append(f"        {to_prim_id}-->>{to_sub_id}: @{rel_ts:.3f}s")
                in_sub_rect = True
                rect_context = (layer, to_prim)
            else:
                to_id = _pid(layer, to_prim, None)
                lines.append(f"    {from_id}-->>{to_id}: {safe_trigger} {time_tag}")

            current_state[layer] = (to_prim, to_sec)
            last_ts[layer] = rel_ts

        if in_sub_rect:
            lines.append("    end")

        lines.append("```")
        return "\n".join(lines)

    @classmethod
    def format_mermaid_state_sequence(
            cls,
            trace_obj,
            tonic_name,
            layers=None,
            separate_layers=False,
            numbered=False,
    ):
        """Formats one or more chronological Mermaid state sequence diagrams."""
        resolved_layers = cls._resolve_layers_arg(layers=layers)
        transitions, _ = cls._extract_state_transitions(
            trace_obj,
            tonic_name,
            layers=resolved_layers,
        )
        if not transitions:
            return "_No state transitions recorded._"

        active_layers = sorted({item["layer"] for item in transitions})
        if separate_layers and len(active_layers) > 1:
            blocks = []
            for layer in active_layers:
                layer_items = [item for item in transitions if item["layer"] == layer]
                blocks.append(f"#### Layer {layer}\n")
                blocks.append(
                    cls._build_state_sequence_block(
                        layer_items,
                        [layer],
                        numbered=numbered,
                    )
                )
            return "\n".join(blocks)

        return cls._build_state_sequence_block(
            transitions,
            active_layers,
            numbered=numbered,
        )

    @classmethod
    def _allocate_gantt_spans(cls, transitions, active_layers, trace_end_rel, min_slice_sec):
        """Allocates non-overlapping, cross-layer-aligned visual spans in chronological order."""
        layer_spans = {layer: [] for layer in active_layers}
        active_primary = {layer: None for layer in active_layers}
        active_sub = {layer: None for layer in active_layers}
        global_clock = 0.0

        def _close_sub(layer, real_ts):
            nonlocal global_clock
            sub = active_sub[layer]
            if sub is None:
                return
            end_t = max(real_ts, global_clock, sub["vis_start"] + min_slice_sec)
            sub["vis_end"] = end_t
            global_clock = max(global_clock, end_t)
            active_sub[layer] = None

        def _close_primary(layer, real_ts):
            nonlocal global_clock
            _close_sub(layer, real_ts)
            span = active_primary[layer]
            if span is None:
                return
            end_t = max(real_ts, global_clock, span["vis_start"] + min_slice_sec)
            span["vis_end"] = end_t
            global_clock = max(global_clock, end_t)
            active_primary[layer] = None

        for item in transitions:
            layer = item["layer"]
            ts = item["rel_ts"]
            prim = item["prim"]
            sec = item["sec"]
            trigger = item["trigger"]

            if prim is None:
                _close_primary(layer, ts)
                continue

            cur_prim = active_primary[layer]
            if cur_prim is not None and prim == cur_prim["prim"]:
                cur_sub = active_sub[layer]
                if cur_sub is not None and cur_sub["sec"] != sec:
                    _close_sub(layer, ts)
                if sec is not None and (active_sub[layer] is None or active_sub[layer]["sec"] != sec):
                    start_t = max(ts, global_clock, cur_prim["vis_start"])
                    new_sub = {
                        "sec": sec,
                        "real_start": ts,
                        "vis_start": start_t,
                        "vis_end": None,
                        "trigger": trigger,
                    }
                    cur_prim["sub_spans"].append(new_sub)
                    active_sub[layer] = new_sub
                continue

            _close_primary(layer, ts)
            start_t = max(ts, global_clock)
            new_prim = {
                "prim": prim,
                "real_start": ts,
                "vis_start": start_t,
                "vis_end": None,
                "trigger": trigger,
                "sub_spans": [],
            }
            layer_spans[layer].append(new_prim)
            active_primary[layer] = new_prim

            if sec is not None:
                new_sub = {
                    "sec": sec,
                    "real_start": ts,
                    "vis_start": start_t,
                    "vis_end": None,
                    "trigger": trigger,
                }
                new_prim["sub_spans"].append(new_sub)
                active_sub[layer] = new_sub

        for layer in active_layers:
            _close_primary(layer, trace_end_rel)

        return layer_spans

    @classmethod
    def format_mermaid_state_timeline(
            cls,
            trace_obj,
            tonic_name,
            layers=None,
            fallback_to_sequence=False,
            numbered=False,
    ):
        """Formats a non-overlapping Mermaid Gantt state timeline across one or more layers."""
        resolved_layers = cls._resolve_layers_arg(layers=layers)
        transitions, trace_end_rel = cls._extract_state_transitions(
            trace_obj,
            tonic_name,
            layers=resolved_layers,
        )
        if not transitions:
            return "_No state transitions recorded._"

        active_layers = sorted({item["layer"] for item in transitions})

        # Compute real span strictly over this Tonic's transitions (and open tail if any)
        has_open_tail = False
        for layer in active_layers:
            layer_items = [item for item in transitions if item["layer"] == layer]
            if layer_items and layer_items[-1]["prim"] is not None:
                has_open_tail = True
                break

        real_starts = [item["rel_ts"] for item in transitions if item["prim"] is not None]
        if not real_starts:
            return "_No state transitions recorded._"

        real_ends = [item["rel_ts"] for item in transitions]
        if has_open_tail:
            real_ends.append(trace_end_rel)

        total_real_span = max(0.0, max(real_ends) - min(real_starts))
        if total_real_span < 0.001 and fallback_to_sequence:
            note = (
                "_All state transitions occurred at `0.000s` (frozen virtual time) "
                "— rendered as State Sequence._\n\n"
            )
            seq_block = cls._build_state_sequence_block(
                transitions,
                active_layers,
                numbered=numbered,
            )
            return note + seq_block

        if total_real_span < 0.05:
            min_slice_sec = 0.100
        else:
            min_slice_sec = max(0.050, total_real_span * 0.03)

        layer_spans = cls._allocate_gantt_spans(
            transitions,
            active_layers,
            trace_end_rel,
            min_slice_sec,
        )

        vis_starts = []
        vis_ends = []
        for layer in active_layers:
            for span in layer_spans[layer]:
                vis_starts.append(span["vis_start"])
                vis_ends.append(span["vis_end"])

        if not vis_starts:
            return "_No state transitions recorded._"

        global_min_vis = min(vis_starts)
        total_vis_span = max(0.0, max(vis_ends) - global_min_vis)
        axis_fmt, tick_interval = cls._choose_gantt_axis(total_vis_span)

        show_layer_headers = len(active_layers) > 1 or active_layers[0] != 0
        dummy_start_str = cls._format_hhmmss_ms(global_min_vis)
        rows = []

        for layer in active_layers:
            spans = layer_spans[layer]
            if not spans:
                continue
            if show_layer_headers:
                rows.append((f"< LAYER {layer} >", "\u2800", "done", dummy_start_str, 0))

            for span in spans:
                safe_trigger = cls._sanitize_mermaid_gantt(span["trigger"])
                sec_label = f"{safe_trigger} @{span['real_start']:.3f}s"
                safe_prim = cls._sanitize_mermaid_gantt(span["prim"])
                start_str = cls._format_hhmmss_ms(span["vis_start"])
                vis_ms = max(1, int(round((span["vis_end"] - span["vis_start"]) * 1000.0)))
                rows.append((sec_label, safe_prim, "active", start_str, vis_ms))

                for sub in span["sub_spans"]:
                    safe_sub_trig = cls._sanitize_mermaid_gantt(sub["trigger"])
                    sub_sec_label = f"\u21B3 {safe_sub_trig} @{sub['real_start']:.3f}s"
                    safe_sub = cls._sanitize_mermaid_gantt(sub["sec"])
                    sub_bar_label = f"\u21B3 .{safe_sub}"
                    sub_start_str = cls._format_hhmmss_ms(sub["vis_start"])
                    sub_vis_ms = max(1, int(round((sub["vis_end"] - sub["vis_start"]) * 1000.0)))
                    rows.append((sub_sec_label, sub_bar_label, "done", sub_start_str, sub_vis_ms))

        if not rows:
            return "_No state transitions recorded._"

        max_section_len = max(len(row[0]) for row in rows)
        left_padding = max(140, min(380, max_section_len * 7 + 30))

        multi_layer = len(active_layers) > 1
        safe_title = cls._sanitize_mermaid_gantt(
            f"State Timeline - {tonic_name}"
            if multi_layer
            else f"State Timeline - {tonic_name} (Layer {active_layers[0]})"
        )

        lines = [
            "```mermaid",
            f"%%{{init: {{'gantt': {{'leftPadding': {left_padding}}}}}}}%%",
            "gantt",
            f"    title {safe_title}",
            "    dateFormat HH:mm:ss.SSS",
            f"    axisFormat {axis_fmt}",
        ]
        if tick_interval is not None:
            lines.append(f"    tickInterval {tick_interval}")

        for sec_label, bar_label, style_tag, start_str, visual_ms in rows:
            lines.append(f"    section {sec_label}")
            lines.append(f"    {bar_label} :{style_tag}, {start_str}, {visual_ms}ms")

        lines.append("```")
        return "\n".join(lines)

    @classmethod
    def format_mermaid_timeline(cls, trace_obj, probe_name, tonic_name=None):
        pts = trace_obj.get_probes(probe_name, tonic_name=tonic_name)
        x_vals = [f'"{ts:.2f}s"' for ts, _ in pts]
        y_vals = [str(val) for _, val in pts]
        safe_title = cls._sanitize_mermaid_quoted(probe_name)

        lines = [
            "```mermaid",
            "xychart-beta",
            f'    title "Probe: {safe_title}"',
            f"    x-axis [{', '.join(x_vals)}]" if x_vals else '    x-axis ["0.00s"]',
            f"    line [{', '.join(y_vals)}]" if y_vals else "    line [0]",
            "```",
        ]
        return "\n".join(lines)

    def render(self):
        return "\n".join(self.sections).strip() + "\n"

    def save(self, file_path):
        content = self.render()
        with open(file_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        return content
```

## `File: TaskTonic/ttDrop.py`
```python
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
```

## `File: TaskTonic/ttFormula.py`
```python
# ttFormula.py
import threading
from .ttTonic import ttTonic
from .ttCatalyst import ttCatalyst, ttShutdownMode
from .ttLedger import ttLedger, ttTime
from .ttDistiller import ttDistiller


class _NullDistiller:
    """Zero-overhead dummy distiller used when tasktonic/distiller='off' in production."""

    class _DummyLC:
        def is_in_use(self) -> bool:
            return False

    life_cycle = _DummyLC()
    _is_testing = False
    _keep_test_buffer = False
    _active_scenario = None

    def enable_test_buffer(self) -> None:
        pass

    def emit_trace(self, trace_dict: dict) -> None:
        pass

    def emit_log(self, *args, **kwargs) -> None:
        pass

    def dlog(self, *args, **kwargs) -> None:
        pass

    def on_sparkle_end(self, catalyst: ttCatalyst = None) -> None:
        pass


class ttFormula(ttTonic):
    """
    The Ignition Switch for TaskTonic v0.3.
    Use `app = MyFormula.brew(...)` to bootstrap the clock, ledger, main catalyst,
    and distiller before instantiating the Formula and its starting Tonics.
    """

    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    @classmethod
    def _bootstrap_environment(cls, init_kwargs: dict):
        """
        Prepares ttTime, ttLedger, MainCatalyst, and GlobalDistiller
        BEFORE the Formula itself is instantiated as a ttTonic.
        """
        temp_obj = object.__new__(cls)
        app_formula = temp_obj.creating_formula() or {}
        if isinstance(app_formula, (list, tuple)):
            app_formula = dict(app_formula)

        distiller_arg = init_kwargs.pop("distiller", None)
        if distiller_arg is False:
            distiller_mode = "off"
        elif distiller_arg is True:
            distiller_mode = "testing"
        elif isinstance(distiller_arg, str):
            distiller_mode = distiller_arg.lower()
        else:
            distiller_mode = str(app_formula.get("tasktonic/distiller", "off")).lower()

        if distiller_mode not in ("off", "logging", "testing"):
            raise ValueError(
                f"Invalid tasktonic/distiller mode '{distiller_mode}'. "
                f"Expected 'off', 'logging', or 'testing'."
            )

        default_rt = distiller_mode != "testing"
        real_time = bool(
            init_kwargs.pop(
                "real_time",
                app_formula.get("tasktonic/distiller/real_time", default_rt),
            )
        )

        # 1. Initialize clock BEFORE any Tonic or Drop is created!
        ttTime.initialize(real_time=real_time)
        if not real_time:
            ttTime.freeze()

        # 2. Initialize Ledger and store framework flags on the Ledger singleton
        ledger = ttLedger()
        ledger.distiller_mode = distiller_mode
        ledger.use_distiller = distiller_mode != "off"
        ledger.real_time = real_time

        output_cfg = app_formula.get("tasktonic/distiller/output", "screen_text")
        screen_print = app_formula.get(
            "tasktonic/distiller/screen_print",
            output_cfg in ("screen_text", True) and distiller_mode != "off",
        )
        screen_dump = app_formula.get(
            "tasktonic/distiller/screen_dump",
            output_cfg == "screen_dump",
        )
        default_log = app_formula.get(
            "tasktonic/distiller/log_default",
            app_formula.get("tasktonic/tonic/default_log_mode", "OFF"),
        )

        # 3. Populate ledger.formula
        ledger.formula.set((
            ("tasktonic/project/name", cls.__name__),
            ("tasktonic/project/started@", ttTime.now()),
            ("tasktonic/project/status", "starting"),
            ("tasktonic/distiller", distiller_mode),
            ("tasktonic/distiller/real_time", real_time),
            ("tasktonic/distiller/output", output_cfg),
            ("tasktonic/distiller/screen_print", bool(screen_print)),
            ("tasktonic/distiller/screen_dump", bool(screen_dump)),
            ("tasktonic/distiller/slow_sparkle_sec", 0.3),
            ("tasktonic/distiller/log_default", default_log),
        ))

        if app_formula:
            ledger.formula.set(app_formula)
            ledger.formula.set("tasktonic/distiller", distiller_mode)
            ledger.formula.set("tasktonic/distiller/real_time", real_time)

        # 4. Instantiate the configured MainCatalyst (supports custom types like ttPyside6Ui)
        cat_cfg = cls._resolved_flavor.get("catalyst", {})
        if isinstance(cat_cfg, dict):
            cat_name = cat_cfg.get("name", "MainCatalyst")
            cat_type = cat_cfg.get("type", ttCatalyst) or ttCatalyst
            cat_mode = cat_cfg.get("shutdown_mode", ttShutdownMode.DEPLETING)
        else:
            cat_name = str(cat_cfg) if cat_cfg else "MainCatalyst"
            cat_type = ttCatalyst
            cat_mode = ttShutdownMode.DEPLETING

        main_cat = cat_type(
            name=cat_name,
            shutdown_mode=cat_mode,
            is_main=True,
        )

        # 5. Instantiate GlobalDistiller or lightweight _NullDistiller
        if distiller_mode == "off":
            distiller = _NullDistiller()
            ledger.tonic_by_name["GlobalDistiller"] = distiller
            ledger.singletons["GlobalDistiller"] = distiller
            main_cat.distiller = None
        else:
            distiller = ttDistiller()
            main_cat.distiller = distiller
            if distiller_mode == "testing":
                distiller._is_testing = True
                distiller.enable_test_buffer()
            distiller.record_app_start()

        ledger._environment_brewed = True
        return ledger, distiller, main_cat

    @classmethod
    def brew(cls, *args, **kwargs):
        """
        Official TaskTonic bootstrapper.
        Brews the framework environment (Clock, Ledger, MainCatalyst, Distiller)
        and then instantiates the Formula as a standard ttTonic.
        """
        cls._bootstrap_environment(kwargs)
        return cls(*args, **kwargs)

    def __new__(cls, *args, **kwargs):
        ledger = ttLedger()
        if not getattr(ledger, "_environment_brewed", False):
            cls._bootstrap_environment(dict(kwargs))
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, name=None, **kwargs):
        kwargs.pop("distiller", None)
        kwargs.pop("real_time", None)

        ledger = ttLedger()
        self.ledger = ledger
        self.distiller = ledger.get_tonic_by_name("GlobalDistiller")
        self.distiller_mode = getattr(ledger, "distiller_mode", "off")
        self.use_distiller = getattr(ledger, "use_distiller", False)
        self.real_time = getattr(ledger, "real_time", True)

        super().__init__(name=name or self.__class__.__name__, **kwargs)

    def creating_formula(self):
        return None

    def _ttss__startup_routine(self):
        super()._ttss__startup_routine()
        self.creating_starting_tonics()

    def creating_starting_tonics(self):
        pass

    def sparkle(self):
        """
        Production/Logging run: unfreezes time, starts all Catalysts,
        and runs MainCatalyst until completion.
        """
        self.ledger.formula.set("tasktonic/project/status", "running")

        for cat in self.ledger.get_all_catalysts():
            if hasattr(cat, "start") and not getattr(cat, "_sparkling", False):
                cat.start()

        ttTime.unfreeze()

        if self.catalyst:
            self.catalyst.drain_to_completion()

        self.ledger.formula.set("tasktonic/project/status", "finished")
        start_time = self.ledger.formula.get("tasktonic/project/started@", ttTime.now())

        self.distiller.emit_trace({
            "type": "lifecycle",
            "entity": "app",
            "action": "finish",
            "name": self.ledger.formula.get("tasktonic/project/name", "TaskTonic App"),
            "duration_sec": ttTime.now() - start_time,
        })

        if self.use_distiller:
            self.distiller.emit_log("App", self.ledger.sdump())

        self._shutdown_root_tonics()
        return self

    def distilling(self, real_time=None, boot: bool = False):
        """
        Returns the active Distiller for scenario testing.
        If boot=True, immediately runs the Formula's startup sparkles so child Tonics exist.
        """
        if real_time is not None and real_time != self.real_time:
            self.real_time = real_time
            self.ledger.real_time = real_time
            ttTime.initialize(real_time=real_time)
            if not real_time:
                ttTime.freeze()

        if hasattr(self.distiller, "enable_test_buffer"):
            self.distiller.enable_test_buffer()

        if boot:
            sc_boot = self.distiller.create_scenario("BOOT_FRAMEWORK")
            sc_boot.add_step("Boot Formula").expect(
                tonic=self.name,
                on_sparkle="ttse__on_start",
            )
            sc_boot.execute(timeout_sec=2.0)

        return self.distiller

    def finish_distilling(self, timeout_sec: float = 2.0, reset_framework: bool = False):
        """Gracefully shuts down the application and test engine."""
        ttTime.unfreeze()

        # 1. Trigger graceful teardown of the formula and its child tonics
        self.ttsc__finish()

        # 2. Let MainCatalyst drain its teardown sparkles (with a safety timeout)
        if self.catalyst:
            self._drain_catalyst_with_timeout(self.catalyst, timeout_sec)

        # 3. Shutdown remaining root tonics (such as GlobalDistiller)
        self._shutdown_root_tonics(timeout_sec=timeout_sec)

        if reset_framework:
            self.reset_framework()

    def _drain_catalyst_with_timeout(self, catalyst: ttCatalyst, timeout_sec: float):
        timer = threading.Timer(timeout_sec, catalyst.request_stop)
        timer.daemon = True
        timer.start()
        try:
            catalyst.drain_to_completion()
        finally:
            timer.cancel()

    def _shutdown_root_tonics(self, timeout_sec: float = 2.0):
        if not hasattr(self, "ledger") or not self.ledger:
            return

        for tid in self.ledger.get_root_tonic_ids():
            if tid != self.id:
                root_tonic = self.ledger.get_tonic_by_id(tid)
                if root_tonic and root_tonic.life_cycle.is_in_use():
                    if hasattr(root_tonic, "ttse__on_main_finished"):
                        root_tonic.ttse__on_main_finished()
                    else:
                        root_tonic.ttsc__finish()

                    r_cat = getattr(root_tonic, "catalyst", None)
                    if r_cat and r_cat != self.catalyst:
                        with r_cat._lifecycle_lock:
                            r_cat._draining = True
                        r_cat.wake()
                        if getattr(r_cat, "thread", None) and r_cat.thread.is_alive():
                            r_cat.thread.join(timeout=timeout_sec)

    def dlog(self, message, markers=None, probes=None, is_note=False):
        if self.distiller:
            self.distiller.dlog(message, markers=markers, probes=probes, is_note=is_note)

    def reset_framework(self):
        if hasattr(self, "ledger") and self.ledger:
            for cat in self.ledger.get_all_catalysts():
                if getattr(cat, "_sparkling", False):
                    cat.stop()

        ttLedger._reset_framework()
        ttTime.reset()
```

## `File: TaskTonic/ttLedger.py`
```python
# ttLedger.py
import threading
import time
from .ttContext import ttContext
from .internals import ttStore


class ttLedger:
    """
    A thread-safe singleton registry that acts as the single source of truth
    for identity, topology, and service resolution in TaskTonic v0.3.
    """
    _instance = None
    _lock = threading.RLock()
    _init_done = False

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._init_done:
            return

        with self._lock:
            if self._init_done:
                return

            self.context = ttContext()

            self.tonics = {}
            self.tonic_by_name = {}
            self.singletons = {}
            self.services = {}
            self.service_clients = {}
            self.finishing_ids = set()
            self.substitutions = {}

            self.base_map = {}
            self.infusions_map = {}
            self.crucial_infusions = set()

            self._catalysts = {}
            self.formula = ttStore()

            self.distiller_mode = "off"
            self.use_distiller = False
            self.real_time = True
            self._environment_brewed = False

            self._next_id = 1
            self._init_done = True

    def register_substitution(self, target_cls, replacement_cls, forced_name=None):
        """Registers a class substitution (e.g. replacing a real Tonic with a ttPlacebo)."""
        with self._lock:
            self.substitutions[target_cls] = (replacement_cls, forced_name)

    def get_substitution(self, target_cls):
        """Returns (replacement_cls, forced_name) if target_cls is substituted, else None."""
        with self._lock:
            return self.substitutions.get(target_cls)

    def clear_substitutions(self):
        """Removes all active class substitutions."""
        with self._lock:
            self.substitutions.clear()

    def register_tonic(self, tonic, base=None, crucial=False, initial_client=None):
        """
        Atomically validates parent state, assigns an ID, stores the Tonic,
        optionally marks it crucial, and builds the topology tree.
        """
        with self._lock:
            if base is not None:
                base_id = getattr(base, "id", None)
                if (
                    base_id not in self.tonics
                    or base_id in self.finishing_ids
                    or not base.life_cycle.is_in_use()
                ):
                    raise RuntimeError(
                        f"Cannot register '{tonic.name}'. "
                        f"Topology base '{base.name}' is tearing down."
                    )

            scope = tonic._resolved_flavor.get("scope", "").upper()
            if scope and not tonic.name:
                raise ValueError(f"Tonic must have a name in scope {scope}.")

            tid = self._next_id
            self._next_id += 1

            self.tonics[tid] = tonic

            if tonic.name:
                self.tonic_by_name[tonic.name] = tonic

            if scope == "SINGLETON":
                self.singletons[tonic.name] = tonic
            elif scope == "SERVICE":
                self.services[tonic.name] = tonic
                clients = set()
                if initial_client is not None:
                    c_id = getattr(initial_client, "id", None)
                    if (
                        c_id is not None
                        and c_id in self.tonics
                        and c_id not in self.finishing_ids
                    ):
                        clients.add(c_id)
                self.service_clients[tid] = clients

            self.infusions_map[tid] = []

            if base is not None:
                self.base_map[tid] = base.id
                if base.id in self.infusions_map:
                    self.infusions_map[base.id].append(tid)
                if crucial:
                    self.crucial_infusions.add(tid)
            else:
                self.base_map[tid] = None

            return tid

    def mark_finishing(self, tonic):
        """
        Atomically marks a Tonic as FINISHING and evicts SINGLETON/SERVICE lookup
        entries (with identity check) so new callers never bind to a dying instance.
        """
        with self._lock:
            tid = getattr(tonic, "id", None)
            if tid is None or tid not in self.tonics:
                return
            self.finishing_ids.add(tid)

            scope = tonic._resolved_flavor.get("scope", "").upper()
            if scope == "SINGLETON":
                if self.singletons.get(tonic.name) is tonic:
                    del self.singletons[tonic.name]
            elif scope == "SERVICE":
                if self.services.get(tonic.name) is tonic:
                    del self.services[tonic.name]

    def try_mark_service_finishing_if_orphaned(self, tonic) -> bool:
        """
        Atomically checks that a SERVICE still has zero active clients AND marks it
        FINISHING under a single lock, eliminating the orphan-vs-new-client race.
        """
        with self._lock:
            tid = getattr(tonic, "id", None)
            if tid is None or tid not in self.tonics or tid in self.finishing_ids:
                return False
            clients = self.service_clients.get(tid)
            if clients is None or len(clients) > 0:
                return False
            self.finishing_ids.add(tid)
            if self.services.get(tonic.name) is tonic:
                del self.services[tonic.name]
            return True

    def get_and_bind_service(self, service_name, client_id=None):
        """
        Atomically retrieves an active SERVICE by name and binds client_id to it
        under a single lock acquisition.
        """
        with self._lock:
            srv = self.services.get(service_name)
            if srv is None:
                return None
            if srv.id not in self.tonics or srv.id in self.finishing_ids:
                return None
            if (
                client_id is not None
                and client_id != srv.id
                and client_id in self.tonics
                and client_id not in self.finishing_ids
            ):
                self.service_clients[srv.id].add(client_id)
            return srv

    def bind_service_client(self, service_id, client_id) -> bool:
        """
        Binds an active client to an active service.
        Returns True if both service and client are active and bound, False otherwise.
        """
        with self._lock:
            if (
                service_id in self.service_clients
                and service_id in self.tonics
                and service_id not in self.finishing_ids
                and client_id is not None
                and client_id != service_id
                and client_id in self.tonics
                and client_id not in self.finishing_ids
            ):
                self.service_clients[service_id].add(client_id)
                return True
            return False

    def is_service_orphaned(self, service_id) -> bool:
        """Returns True if the service is registered and currently has zero active clients."""
        with self._lock:
            clients = self.service_clients.get(service_id)
            if clients is None:
                return False
            return len(clients) == 0

    def mark_crucial(self, tonic_id) -> bool:
        """
        Marks an existing registered tonic as a crucial infusion.
        Returns True if the tonic is still registered, False if it already finished.
        """
        with self._lock:
            if tonic_id in self.tonics:
                self.crucial_infusions.add(tonic_id)
                return True
            return False

    def unregister_tonic(self, tonic_id):
        """
        Removes the Tonic and severs all links (with identity checks to avoid
        clobbering a freshly created replacement with the same name).
        Returns: (success, infusion_ids, base_id, was_crucial, affected_services, orphaned_services)
        """
        with self._lock:
            affected_services = []
            orphaned_services = []
            for srv_id, clients in self.service_clients.items():
                if tonic_id in clients:
                    clients.discard(tonic_id)
                    affected_services.append(srv_id)
                    if len(clients) == 0:
                        orphaned_services.append(srv_id)

            tonic = self.tonics.pop(tonic_id, None)
            self.finishing_ids.discard(tonic_id)

            if tonic is None:
                return False, [], None, False, [], []

            if tonic.name and self.tonic_by_name.get(tonic.name) is tonic:
                del self.tonic_by_name[tonic.name]

            scope = tonic._resolved_flavor.get("scope", "").upper()
            if scope == "SINGLETON":
                if self.singletons.get(tonic.name) is tonic:
                    del self.singletons[tonic.name]
            elif scope == "SERVICE":
                if self.services.get(tonic.name) is tonic:
                    del self.services[tonic.name]
                self.service_clients.pop(tonic_id, None)

            base_id = self.base_map.pop(tonic_id, None)

            was_crucial = tonic_id in self.crucial_infusions
            self.crucial_infusions.discard(tonic_id)

            if base_id is not None:
                if base_id in self.infusions_map:
                    if tonic_id in self.infusions_map[base_id]:
                        self.infusions_map[base_id].remove(tonic_id)

            infusions_ids = self.infusions_map.pop(tonic_id, [])

            return True, infusions_ids, base_id, was_crucial, affected_services, orphaned_services

    def get_singleton(self, service_name):
        with self._lock:
            inst = self.singletons.get(service_name)
            if inst is not None and inst.id in self.finishing_ids:
                return None
            return inst

    def get_service(self, service_name):
        with self._lock:
            inst = self.services.get(service_name)
            if inst is not None and inst.id in self.finishing_ids:
                return None
            return inst

    def get_tonic_by_name(self, name):
        with self._lock:
            return self.tonic_by_name.get(name)

    def get_tonic_by_id(self, tid):
        with self._lock:
            return self.tonics.get(tid)

    def register_catalyst(self, catalyst):
        """Registers the catalyst using its name as the unique identifier."""
        with self._lock:
            self._catalysts[catalyst.name] = catalyst
            return catalyst.name

    def unregister_catalyst(self, cat_name, catalyst=None):
        """Removes a Catalyst from the registry if it still matches 'catalyst' (when given)."""
        with self._lock:
            current = self._catalysts.get(cat_name)
            if current is None:
                return
            if catalyst is not None and current is not catalyst:
                return
            del self._catalysts[cat_name]

    def get_catalyst(self, name):
        """Returns the catalyst if it is already registered, otherwise None."""
        with self._lock:
            return self._catalysts.get(name)

    def get_all_catalysts(self):
        """Returns a thread-safe snapshot list of all registered Catalysts."""
        with self._lock:
            return list(self._catalysts.values())

    def get_all_tonics(self):
        """Returns a thread-safe snapshot list of all registered Tonics."""
        with self._lock:
            return list(self.tonics.values())

    def get_root_tonic_ids(self):
        """Returns a thread-safe snapshot list of root Tonic IDs (base_id is None)."""
        with self._lock:
            return [tid for tid, base_id in self.base_map.items() if base_id is None]

    def get_or_create_catalyst(self, name, cat_type=None, shutdown_mode=None, is_main=False):
        """Atomically returns an existing Catalyst by name or creates and registers a new one."""
        with self._lock:
            existing = self._catalysts.get(name)
            if existing is not None:
                return existing

            if cat_type is None:
                from .ttCatalyst import ttCatalyst
                cat_type = ttCatalyst

            if shutdown_mode is None:
                from .ttCatalyst import ttShutdownMode
                shutdown_mode = ttShutdownMode.DEPLETING

            return cat_type(name=name, shutdown_mode=shutdown_mode, is_main=is_main)

    @classmethod
    def _reset_framework(cls):
        """
        Completely resets the framework. Clears the singleton instance, named stores,
        Tonic class caches, and static flags.
        """
        ttStore.reset_all()
        try:
            from .ttTonic import ttTonic
            ttTonic._reset_caches()
        except Exception:
            pass
        cls._instance = None
        cls._lock = threading.RLock()
        cls._init_done = False

    def sdump(self):
        """Returns a formatted string representing the current topology of the Ledger."""
        with self._lock:
            lines = ["Ledger dump"]

            def _dump_node(tid, indent=""):
                tonic = self.tonics.get(tid)

                if tonic is None:
                    return

                life_cycle = f" ttLC.{tonic.life_cycle.name}"

                is_crucial = tid in self.crucial_infusions
                crucial_flag = " [CRUCIAL]" if is_crucial else ""

                class_name = tonic.__class__.__name__
                name = tonic.name or "Unnamed"

                s_flag = ""
                if tid in self.service_clients:
                    client_cnt = len(self.service_clients[tid])
                    s_flag = f" [SERVICE: {client_cnt} clients]"
                elif name in self.singletons:
                    s_flag = " [SINGLETON]"

                lines.append(
                    f"{indent}- {tid:02d}[{name}] <{class_name}>{life_cycle}{crucial_flag}{s_flag}"
                )

                children = self.infusions_map.get(tid, [])
                for child_id in children:
                    _dump_node(child_id, indent + " |  ")

            root_ids = [tid for tid, base_id in self.base_map.items() if base_id is None]

            for root_id in root_ids:
                _dump_node(root_id, " ")

            return "\n".join(lines)

class ttTime:
    """
    Thread-safe virtual time management for TaskTonic.
    Ensures deterministic testing by decoupling from the system clock.
    """
    _time_lock = threading.Lock()
    _real_time_mode = True
    _start_epoch = 0.0
    _virtual_wall_epoch = 0.0
    _total_frozen_time = 0.0
    _fast_forward_offset = 0.0

    _freeze_start_time = 0.0
    _is_frozen = False

    @classmethod
    def initialize(cls, real_time=True, virtual_epoch=None):
        """Initializes the clock for a new test or production run."""
        with cls._time_lock:
            cls._real_time_mode = real_time
            cls._start_epoch = time.time()
            cls._virtual_wall_epoch = (
                float(virtual_epoch) if virtual_epoch is not None else cls._start_epoch
            )
            cls._total_frozen_time = 0.0
            cls._fast_forward_offset = 0.0
            cls._is_frozen = False
            cls._freeze_start_time = 0.0

    @classmethod
    def set_virtual_epoch(cls, epoch_timestamp: float) -> None:
        """Sets the wall-clock anchor timestamp used by scheduled timers in virtual time mode."""
        with cls._time_lock:
            cls._virtual_wall_epoch = float(epoch_timestamp)

    @classmethod
    def wall_offset(cls) -> float:
        """Returns the offset to convert Catalyst timestamps to wall-clock Unix epoch seconds."""
        with cls._time_lock:
            if cls._real_time_mode:
                return 0.0
            return cls._virtual_wall_epoch

    @classmethod
    def now(cls):
        """Returns the current virtual or real time."""
        with cls._time_lock:
            current_real = time.time()

            if cls._real_time_mode:
                return current_real

            active_real = cls._freeze_start_time if cls._is_frozen else current_real
            virtual_time = (
                (active_real - cls._start_epoch)
                - cls._total_frozen_time
                + cls._fast_forward_offset
            )
            return virtual_time

    @classmethod
    def freeze(cls):
        """Pauses the virtual clock."""
        with cls._time_lock:
            if not cls._is_frozen and not cls._real_time_mode:
                cls._freeze_start_time = time.time()
                cls._is_frozen = True

    @classmethod
    def unfreeze(cls):
        """Resumes the virtual clock and accumulates the paused duration atomically."""
        with cls._time_lock:
            if cls._is_frozen and not cls._real_time_mode:
                frozen_duration = time.time() - cls._freeze_start_time
                cls._total_frozen_time += frozen_duration
                cls._is_frozen = False

    @classmethod
    def fast_forward(cls, seconds: float) -> None:
        """Instantly jumps the virtual clock forward and wakes all Catalysts."""
        with cls._time_lock:
            cls._fast_forward_offset += seconds

        ledger = ttLedger()
        if ledger is not None:
            for cat in ledger.get_all_catalysts():
                if hasattr(cat, "wake"):
                    cat.wake()

    @classmethod
    def reset(cls):
        """Wipes the time state for framework reset."""
        cls.initialize(real_time=True)
```

## `File: TaskTonic/ttParcel.py`
```python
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
```

## `File: TaskTonic/ttStoreDrops.py`
```python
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
```

## `File: TaskTonic/ttStoreProcessor.py`
```python
# ttStoreProcessor.py
from typing import Any, Callable, Optional, Union

from .internals.ttStore import PickSelection, StoreNode
from .ttParcel import ttStoreParcel
from .ttStoreDrops import ttStoreCollector, ttStoreWatch, ttTrigger
from .ttTonic import ttTonic


class ttStoreProcessor(ttTonic):
    """
    Base Tonic for Store-to-Store data processing.
    - Subclass pattern: create ttStoreWatch/ttStoreCollector in ttse__on_start()
      and write outputs via self.write_store(dst_node, value).
    - One-liner pattern: ttStoreProcessor(source=node_or_pick, target=dst_node_or_path, func=fn)
    Automatically tags outgoing writes with self.name as source to prevent feedback loops.
    """

    def __init__(
            self,
            source: Union[StoreNode, PickSelection, None] = None,
            target: Union[StoreNode, str, None] = None,
            func: Optional[Callable[[ttStoreParcel], Any]] = None,
            name: Optional[str] = None,
            catalyst: Any = None,
            crucial: bool = False,
            mode: str = "immediate",
            **drop_kwargs: Any,
    ):
        self._proc_source = source
        self._proc_target = target
        self._proc_func = func
        self._proc_mode = mode
        self._proc_drop_kwargs = dict(drop_kwargs)
        self._proc_drop = None
        super().__init__(name=name, catalyst=catalyst, crucial=crucial)

    def ttse__on_start(self):
        if getattr(self, "_proc_source", None) is None or getattr(self, "_proc_func", None) is None:
            return

        if isinstance(self._proc_source, PickSelection):
            store = self._proc_source._parent_node._store
        else:
            store = self._proc_source._store

        if isinstance(self._proc_target, str):
            self._proc_target = store.at(self._proc_target)

        collector_keys = (
            "interval",
            "batch_size",
            "max_wait",
            "maxlen",
            "drain",
            "high_watermark",
            "only_if_changed",
            "filter_ingest",
        )
        needs_collector = (
            self._proc_mode in ("periodic", "throttle", "debounce", "batch")
            or any(k in self._proc_drop_kwargs for k in collector_keys)
        )

        drop_kwargs = dict(self._proc_drop_kwargs)
        drop_kwargs.setdefault("ignore_source", self.name)

        if needs_collector:
            self._proc_drop = ttStoreCollector(
                self._proc_source,
                on_trigger=self.ttse__on_proc_input,
                mode=self._proc_mode,
                **drop_kwargs,
            )
        else:
            self._proc_drop = ttStoreWatch(
                self._proc_source,
                on_trigger=self.ttse__on_proc_input,
                mode=self._proc_mode,
                **drop_kwargs,
            )

    def ttse__on_proc_input(self, parcel: ttStoreParcel):
        if self._proc_func is None or self._proc_target is None:
            return

        result = self._proc_func(parcel)
        if result is not None and result is not ttTrigger.SKIP:
            self.write_store(self._proc_target, result)

    def write_store(self, target_node: StoreNode, value: Any, notify: bool = True):
        """Writes to target_node tagged with self.name as source to prevent self-loops."""
        with target_node._store.source(self.name):
            target_node.set(value, notify=notify)
```

## `File: TaskTonic/ttTimer.py`
```python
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
```

## `File: TaskTonic/ttTonic.py`
```python
# ttTonic.py
from enum import IntEnum
import functools
import inspect
import sys
import threading

from .ttContext import assert_not_in_init, init_guard_scope
from .ttLedger import ttTime
from .ttParcel import ttStartParcel
from .ttTonicLifecycleMixin import ttTonicLifecycleMixin
from .ttTonicSparkleMixin import TaskTonicSyntaxError, _safe_copy, ttTonicSparkleMixin
from .ttTonicStateMixin import ttTonicStateMixin


def _needs_init_safe_copy(tonic, kwargs) -> bool:
    """Returns True if 'tonic' will execute on a different Catalyst than the caller."""
    active_cat = tonic.ledger.context.get_catalyst()
    if active_cat is None:
        return False

    explicit_cat = kwargs.get("catalyst")
    if explicit_cat is not None:
        if isinstance(explicit_cat, str):
            return explicit_cat != active_cat.name
        return explicit_cat is not active_cat

    config_cat = tonic._resolved_flavor.get("catalyst")
    if isinstance(config_cat, dict):
        cat_name = config_cat.get("name")
        if cat_name:
            return cat_name != active_cat.name
    elif isinstance(config_cat, str) and config_cat:
        return config_cat != active_cat.name

    return False

_INIT_GUARD_STUBS = {}
def _get_init_guard_stub(sparkle_name: str):
    """Returns a cached stub that blocks invoking or capturing Sparkles during __init__."""
    stub = _INIT_GUARD_STUBS.get(sparkle_name)
    if stub is None:
        def _blocked_sparkle(*args, **kwargs):
            assert_not_in_init(f"invoke sparkle '{sparkle_name}'")
            raise RuntimeError(
                f"Invalid Sparkle reference '{sparkle_name}' captured during __init__(). "
                f"Bind or reference Sparkle callbacks in ttse__on_start()."
            )

        _blocked_sparkle.__name__ = sparkle_name
        _INIT_GUARD_STUBS[sparkle_name] = _blocked_sparkle
        stub = _blocked_sparkle
    return stub

def _wrap_subclass_init(original_init):
    """
    Uniformly wraps ttTonic.__init__ and every subclass __init__:
    - Uses one shared _tt_singleton_init_lock for SINGLETON/SERVICE instances (zero AB-BA deadlock).
    - Enforces the Pure Python __init__ contract via init_guard_scope().
    - Runs _core_init() and _finalize_tonic_startup() ONLY after original_init succeeds.
    - Rolls back pending singleton entries cleanly on exception.
    """
    @functools.wraps(original_init)
    def wrapped_init(self, *args, **kwargs):
        if getattr(self, "_tt_init_done", False):
            self._tt_handle_new_user(args, kwargs)
            return

        scope = self._resolved_flavor.get("scope", "").upper()
        lock_cm = (
            ttTonic._tt_singleton_init_lock
            if scope in ("SINGLETON", "SERVICE")
            else self._tt_init_lock
        )

        with lock_cm:
            if getattr(self, "_tt_init_done", False):
                self._tt_handle_new_user(args, kwargs)
                return

            if getattr(self, "_tt_init_failed", False):
                raise RuntimeError(
                    f"Initialization of {scope or 'Tonic'} '{self.name}' failed in another thread."
                )

            active_inits = getattr(self, "_tt_active_inits", None)
            if active_inits is None:
                active_inits = set()
                self._tt_active_inits = active_inits

            # super().__init__() call to an ancestor __init__ within an active outermost init
            if len(active_inits) > 0:
                active_inits.add(original_init)
                try:
                    original_init(self, *args, **kwargs)
                finally:
                    active_inits.discard(original_init)
                return

            # Outermost __init__ call for this instance
            active_inits.add(original_init)
            self._tt_in_init = True
            pending_key = getattr(self, "_tt_pending_key", None)

            init_args = args
            init_kwargs = kwargs
            if (args or kwargs) and _needs_init_safe_copy(self, kwargs):
                init_args = tuple(_safe_copy(a) for a in args)
                init_kwargs = {
                    k: (_safe_copy(v) if k != "catalyst" else v)
                    for k, v in kwargs.items()
                }

            try:
                # 1. Execute Pure Python __init__ under hard init-guard (including own Sparkles)
                all_sparkles = getattr(self.__class__, "_tt_all_sparkle_names", ())
                for sp_name in all_sparkles:
                    self.__dict__[sp_name] = _get_init_guard_stub(sp_name)
                try:
                    with init_guard_scope(self):
                        original_init(self, *init_args, **init_kwargs)
                finally:
                    for sp_name in all_sparkles:
                        if self.__dict__.get(sp_name) is _INIT_GUARD_STUBS.get(sp_name):
                            del self.__dict__[sp_name]

                # 2. Pure Python __init__ succeeded -> register & bind in Ledger/Catalyst
                opts = getattr(self, "_tt_init_opts", {})
                sub_name = getattr(self, "_tt_substituted_name", None)
                final_name = (
                    sub_name
                    or opts.get("name")
                    or init_kwargs.get("name")
                    or self._resolved_flavor.get("name", self.__class__.__name__)
                )
                final_cat = (
                    opts["catalyst"]
                    if "catalyst" in opts and opts["catalyst"] is not None
                    else init_kwargs.get("catalyst")
                )
                final_crucial = bool(
                    opts.get("crucial", False) or init_kwargs.get("crucial", False)
                )
                final_payload = opts.get("payload", init_kwargs.get("payload"))

                self._core_init(final_name, final_cat, scope, crucial=final_crucial)
                self._tt_core_ready = True
                self._tt_init_done = True

                if pending_key is not None:
                    with ttTonic._tt_creation_lock:
                        if ttTonic._tt_pending_singletons.get(pending_key) is self:
                            del ttTonic._tt_pending_singletons[pending_key]

                # 3. Emit register trace and queue startup sparkles (with lazy ttStartParcel)
                self._finalize_tonic_startup(
                    start_args=init_args,
                    start_kwargs=init_kwargs,
                    start_payload=final_payload,
                )
            except Exception:
                self._tt_init_failed = True
                if pending_key is not None:
                    with ttTonic._tt_creation_lock:
                        if ttTonic._tt_pending_singletons.get(pending_key) is self:
                            del ttTonic._tt_pending_singletons[pending_key]
                raise
            finally:
                active_inits.discard(original_init)
                self._tt_in_init = False

        self._tt_handle_new_user(init_args, init_kwargs)

    wrapped_init._tt_is_wrapped_init = True
    return wrapped_init


class ttLC(IntEnum):
    LIQUID = 0
    SPARKLING = 1
    FINISHING = 2
    FINISHED = 3

    @classmethod
    def from_any(cls, value):
        if isinstance(value, cls):
            return value

        if isinstance(value, str):
            try:
                return cls[value.upper()]
            except KeyError:
                raise ValueError(f"'{value}' is not a valid name for {cls.__name__}")

        if isinstance(value, int):
            try:
                return cls(value)
            except ValueError:
                raise ValueError(f"'{value}' is not a valid value for {cls.__name__}")

        raise TypeError(f"Cannot convert type '{type(value).__name__}' to {cls.__name__}")

    def is_liquid(self):
        return self == ttLC.LIQUID

    def is_sparkling(self):
        return self == ttLC.SPARKLING

    def is_in_use(self):
        return self <= ttLC.SPARKLING

    def is_finishing(self):
        return self == ttLC.FINISHING

    def is_finished(self):
        return self == ttLC.FINISHED


class ttTonic(ttTonicSparkleMixin, ttTonicStateMixin, ttTonicLifecycleMixin):
    """
    Unified application logic base class for TaskTonic v0.3.
    """
    _tt_pending_singletons = {}
    _tt_substituted_classes = {}
    _tt_creation_lock = threading.RLock()
    _tt_singleton_init_lock = threading.RLock()

    @classmethod
    def _reset_caches(cls):
        """Clears pending singleton tracking and dynamic placebo class caches."""
        with cls._tt_creation_lock:
            cls._tt_pending_singletons.clear()
            cls._tt_substituted_classes.clear()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        legacy_flags = [
            "_tt_is_service",
            "_tt_base_liquid",
            "_tt_force_name",
            "_tt_auto_finish_without_infusions",
            "_tt_non_critical_infusion",
            "_tt_force_log_mode",
            "_tt_force_stealth_logging",
        ]

        for flag in legacy_flags:
            if flag in cls.__dict__:
                error_msg = (
                    f"Legacy Syntax Error in class '{cls.__name__}': "
                    f"The V0.2 flag '{flag}' is no longer supported in V0.3. "
                    f"Please migrate this configuration to the declarative '_tt_flavor' dictionary."
                )
                print(error_msg, file=sys.stderr, flush=True)
                raise TaskTonicSyntaxError(error_msg)

        cls._resolved_flavor = {}

        for base in reversed(cls.__mro__):
            if hasattr(base, "_tt_flavor") and isinstance(base._tt_flavor, dict):
                cls._resolved_flavor.update(base._tt_flavor)

        flavor_schema = {
            "name": {"type": str},
            "scope": {"type": str, "allowed": ["SINGLETON", "SERVICE"]},
            "log_mode": {"type": str, "allowed": ["OFF", "QUIET", "FULL", "STEALTH"]},
            "force_stealth": {"type": bool},
            "shutdown_mode": {"type": object},
            "catalyst": {
                "type": (str, dict),
                "schema": {
                    "name": {"type": str},
                    "type": {"type": type},
                    "shutdown_mode": {"type": object},
                },
            },
        }

        def validate_flavor_dict(target_dict, schema, path=""):
            for key, val in target_dict.items():
                if key not in schema:
                    raise TaskTonicSyntaxError(
                        f"Flavor Syntax Error in class '{cls.__name__}': "
                        f"Unknown key '{key}' found in _tt_flavor{path}."
                    )

                rules = schema[key]
                expected_type = rules.get("type")

                if val is not None and expected_type is not None and not isinstance(val, expected_type):
                    raise TaskTonicSyntaxError(
                        f"Flavor Syntax Error in class '{cls.__name__}': "
                        f"Value for '{key}' in _tt_flavor{path} must be of correct type."
                    )

                allowed_values = rules.get("allowed")

                if (
                    val is not None
                    and allowed_values is not None
                    and isinstance(val, str)
                    and val.upper() not in allowed_values
                ):
                    raise TaskTonicSyntaxError(
                        f"Flavor Syntax Error in class '{cls.__name__}': "
                        f"Invalid value '{val}' for '{key}'."
                    )

                if isinstance(val, dict) and "schema" in rules:
                    validate_flavor_dict(val, rules["schema"], path=f"['{key}']")

        validate_flavor_dict(cls._resolved_flavor, flavor_schema)
        cls._build_sparkle_routing()

        if "__init__" in cls.__dict__ and not getattr(cls.__dict__["__init__"], "_tt_is_wrapped_init", False):
            setattr(cls, "__init__", _wrap_subclass_init(cls.__dict__["__init__"]))

    @staticmethod
    def _get_creating_tonic(exclude_instance=None):
        frame = inspect.currentframe()

        try:
            f = frame.f_back
            while f:
                caller_self = f.f_locals.get("self")
                if caller_self is not None and isinstance(caller_self, ttTonic) and caller_self is not exclude_instance:
                    return caller_self
                f = f.f_back
        finally:
            del frame
            del f

        return None

    def __new__(cls, *args, **kwargs):
        assert_not_in_init(f"instantiate '{cls.__name__}'")

        ledger = ttLedger()
        original_cls = cls
        forced_sub_name = None

        sub_info = ledger.get_substitution(cls)
        if sub_info is not None:
            replacement_cls, forced_sub_name = sub_info
            cache_key = (original_cls, replacement_cls)
            with ttTonic._tt_creation_lock:
                if cache_key not in ttTonic._tt_substituted_classes:
                    merged_flavor = dict(original_cls._resolved_flavor)
                    merged_flavor.update(replacement_cls._resolved_flavor)
                    own_interfaces = set()
                    rep_interfaces = getattr(replacement_cls, "_tt_interfaces", set())
                    for base in replacement_cls.__mro__:
                        if base is ttTonic or base is ttPlacebo or base is object:
                            break
                        for attr_name, attr_val in base.__dict__.items():
                            if (
                                    callable(attr_val)
                                    and "__" in attr_name
                                    and not attr_name.startswith("__")
                            ):
                                norm_name = replacement_cls._normalize_generic_sparkle_name(
                                    attr_name
                                )
                                if norm_name in rep_interfaces:
                                    own_interfaces.add(norm_name)
                    proxy_cls = type(
                        f"Placebo_{original_cls.__name__}",
                        (replacement_cls, original_cls),
                        {
                            "_tt_flavor": merged_flavor,
                            "_tt_placebo_own_interfaces": own_interfaces,
                            "_tt_placebo_replacement_cls": replacement_cls,
                        },
                    )
                    ttTonic._tt_substituted_classes[cache_key] = proxy_cls
                cls = ttTonic._tt_substituted_classes[cache_key]

        scope = (
            cls._resolved_flavor.get("scope", "").upper()
            or original_cls._resolved_flavor.get("scope", "").upper()
        )
        default_cls_name = original_cls._resolved_flavor.get("name", original_cls.__name__)
        name = forced_sub_name or kwargs.get("name") or default_cls_name

        if scope not in ("SINGLETON", "SERVICE"):
            instance = super().__new__(cls)
            instance._tt_init_lock = threading.RLock()
            instance._tt_in_init = False
            instance._tt_core_ready = False
            instance._tt_init_done = False
            instance._tt_init_failed = False
            instance._tt_init_opts = {}
            instance._tt_pending_key = None
            instance.ledger = ledger
            instance.name = name
            instance._life_cycle = ttLC.LIQUID
            if sub_info is not None:
                instance._tt_substituted_name = name
                instance._tt_original_class = original_cls
            return instance

        with ttTonic._tt_creation_lock:
            if scope == "SERVICE":
                client = cls._get_creating_tonic()
                if client is None:
                    client = ledger.context.get_base()
                client_id = getattr(client, "id", None)
                existing_instance = ledger.get_and_bind_service(name, client_id)
            else:
                existing_instance = ledger.get_singleton(name)

            if existing_instance:
                return existing_instance

            if name in ttTonic._tt_pending_singletons:
                return ttTonic._tt_pending_singletons[name]

            instance = super().__new__(cls)
            instance._tt_init_lock = threading.RLock()
            instance._tt_in_init = False
            instance._tt_core_ready = False
            instance._tt_init_done = False
            instance._tt_init_failed = False
            instance._tt_init_opts = {}
            instance._tt_pending_key = name
            instance.ledger = ledger
            instance.name = name
            instance._life_cycle = ttLC.LIQUID
            if sub_info is not None:
                instance._tt_substituted_name = name
                instance._tt_original_class = original_cls

            ttTonic._tt_pending_singletons[name] = instance
            return instance

    def __init__(self, name=None, catalyst=None, crucial=False, payload=None):
        """
        Pure Python base initializer. Captures framework options for post-init
        registration inside _wrap_subclass_init().
        """
        opts = getattr(self, "_tt_init_opts", None)
        if opts is None:
            opts = {}
            self._tt_init_opts = opts

        if name is not None:
            opts["name"] = name
            if not getattr(self, "_tt_substituted_name", None):
                self.name = name
        if catalyst is not None:
            opts["catalyst"] = catalyst
        if crucial:
            opts["crucial"] = True
        if payload is not None:
            opts["payload"] = payload

    def _tt_handle_new_user(self, args=(), kwargs=None):
        if not getattr(self, "_tt_is_service", False):
            return

        client = self._get_creating_tonic(exclude_instance=self)

        if client is None:
            client = self.ledger.context.get_base()

        if client is not None and hasattr(client, "id") and client is not self:
            if self.ledger.bind_service_client(self.id, client.id):
                self._ttss__on_service_client_added(
                    client, args, kwargs if kwargs is not None else {}
                )

    def _core_init(self, name, catalyst, scope, crucial=False):
        self._life_cycle = ttLC.LIQUID
        self.name = name or self._resolved_flavor.get("name", self.__class__.__name__)

        is_flat_singleton = (scope == "SINGLETON")
        is_service = (scope == "SERVICE")

        self._state_layers = {}
        self._next_states = {}
        self._next_state_payloads = {}
        self._sorted_layers = []
        self._service_clients = set() if is_service else None

        self.ledger = ttLedger()
        topology_base = self._get_creating_tonic(exclude_instance=self)

        if topology_base is None:
            topology_base = self.ledger.context.get_base()

        self._tt_parent = topology_base
        self._tt_is_service = is_service
        register_base = None if (is_flat_singleton or is_service) else topology_base

        self.id = self.ledger.register_tonic(
            self,
            register_base,
            crucial=crucial,
            initial_client=topology_base if is_service else None,
        )

        if getattr(self, "distiller", None) is not None:
            pass
        elif isinstance(self, ttDistiller):
            self.distiller = self
        elif self._tt_parent is not None and getattr(self._tt_parent, "distiller", None) is not None:
            self.distiller = self._tt_parent.distiller
        else:
            existing_distiller = self.ledger.get_tonic_by_name("GlobalDistiller")
            if existing_distiller is not None:
                self.distiller = existing_distiller
            else:
                self.distiller = ttDistiller()

        # 1. Resolve force_stealth inheritance (from own _tt_flavor or parent tonic)
        parent_force_stealth = getattr(self._tt_parent, "_force_stealth", False)
        self._force_stealth = bool(
            self._resolved_flavor.get("force_stealth", False) or parent_force_stealth
        )

        distiller_mode = str(self.ledger.formula.get("tasktonic/distiller", "off")).lower()

        # 2. Resolve configured log_mode (own flavor -> parent -> tasktonic/distiller/log_default)
        raw_mode = self._resolved_flavor.get("log_mode")
        if not raw_mode and self._tt_parent is not None:
            raw_mode = getattr(self._tt_parent, "_configured_log_mode", None)
        if not raw_mode:
            raw_mode = self.ledger.formula.get(
                "tasktonic/distiller/log_default",
                self.ledger.formula.get("tasktonic/tonic/default_log_mode", "OFF"),
            )
        self._configured_log_mode = str(raw_mode).upper()

        # 3. Apply distiller_mode & force_stealth rules to determine active _resolved_log_mode and _tt_fizz
        if distiller_mode == "off" or self._force_stealth or self._configured_log_mode == "STEALTH":
            self._resolved_log_mode = "STEALTH"
            self._submit_trace = lambda trace_dict: None
            self._tt_fizz = self._tt_fizz_stealth
        elif distiller_mode == "testing":
            self._resolved_log_mode = "FULL"
            if self._configured_log_mode == "QUIET":
                self._quiet_buffer = []
                self._submit_trace = self._quiet_buffer.append
            else:
                self._submit_trace = self.distiller.emit_trace
            self._tt_fizz = self._tt_fizz_distilling
        else:
            self._resolved_log_mode = self._configured_log_mode
            if self._resolved_log_mode == "OFF":
                self._submit_trace = lambda trace_dict: None
                self._tt_fizz = self._tt_fizz_stealth
            elif self._resolved_log_mode == "QUIET":
                self._quiet_buffer = []
                self._submit_trace = self._quiet_buffer.append
                self._tt_fizz = self._tt_fizz_quiet
            else:
                self._submit_trace = self.distiller.emit_trace
                self._tt_fizz = self._tt_fizz_full

        if hasattr(self.__class__, "_tt_interfaces"):
            for sparkle_name in self.__class__._tt_interfaces:
                setattr(self, sparkle_name, self._create_sparkle_wrapper(sparkle_name))

        active_catalyst = self.ledger.context.get_catalyst()
        config_cat = self._resolved_flavor.get("catalyst")
        cat_name, cat_type, cat_shutdown_mode = None, None, None

        if isinstance(config_cat, dict):
            cat_name = config_cat.get("name")
            cat_type = config_cat.get("type")
            cat_shutdown_mode = config_cat.get("shutdown_mode")
        elif isinstance(config_cat, str):
            cat_name = config_cat

        if cat_type is None:
            cat_type = ttCatalyst

        try:
            if isinstance(catalyst, str):
                self.catalyst = self.ledger.get_catalyst(catalyst)

                if not self.catalyst:
                    raise RuntimeError(f"Catalyst '{catalyst}' is not registered.")

            elif catalyst is None and cat_name:
                mode = cat_shutdown_mode or self._resolved_flavor.get(
                    "shutdown_mode", ttShutdownMode.DEPLETING
                )
                self.catalyst = self.ledger.get_or_create_catalyst(
                    name=cat_name,
                    cat_type=cat_type,
                    shutdown_mode=mode,
                )

            elif catalyst is not None:
                self.catalyst = catalyst
            elif topology_base is not None:
                self.catalyst = topology_base.catalyst
            elif active_catalyst is not None:
                self.catalyst = active_catalyst
            else:
                raise RuntimeError("Cannot instantiate ttTonic outside of an active execution scope.")

            # Register on Catalyst; if a DEPLETING Catalyst retired concurrently, re-acquire once
            registered = self.catalyst.tonic_registered(self)
            if not registered:
                if catalyst is None and cat_name:
                    mode = cat_shutdown_mode or self._resolved_flavor.get(
                        "shutdown_mode", ttShutdownMode.DEPLETING
                    )
                    for _ in range(3):
                        self.catalyst = self.ledger.get_or_create_catalyst(
                            name=cat_name,
                            cat_type=cat_type,
                            shutdown_mode=mode,
                        )
                        if self.catalyst.tonic_registered(self):
                            registered = True
                            break
                if not registered:
                    raise RuntimeError(
                        f"Cannot attach '{self.name}' to retired Catalyst '{self.catalyst.name}'."
                    )
        except Exception:
            self.ledger.unregister_tonic(self.id)
            raise

        self._catalyst_queue = self.catalyst._queue

        if hasattr(self.catalyst, "start") and not getattr(self.catalyst, "_sparkling", False):
            self.catalyst.start()

        self._bind_custom_prefixes()

    def _finalize_tonic_startup(self, start_args=(), start_kwargs=None, start_payload=None):
        """Emits creation trace and queues startup sparkles after all subclass __init__ logic completed."""
        if not getattr(self, "_force_stealth", False) and self._resolved_log_mode != "STEALTH":
            self.distiller.emit_trace({
                "type": "lifecycle",
                "entity": "tonic",
                "action": "register",
                "name": self.name,
                "id": self.id,
                "base_id": getattr(getattr(self, "_tt_parent", None), "id", None),
                "catalyst": getattr(getattr(self, "catalyst", None), "name", None),
                "interfaces": list(getattr(self.__class__, "_tt_interfaces", [])),
                "states": list(getattr(self.__class__, "_tt_states", [])),
            })

        self._ttss__startup_routine()

        start_fn = self._get_pure_sparkle("ttse__on_start")
        start_mode = getattr(start_fn, "_tt_call_mode", 0) if start_fn else 0
        if start_mode == 0:
            self.ttse__on_start()
        else:
            parcel = ttStartParcel(
                args=start_args,
                kwargs=start_kwargs if start_kwargs is not None else {},
                payload=start_payload,
            )
            self.ttse__on_start(parcel)

    def _bind_custom_prefixes(self):
        if hasattr(self, "_get_custom_prefixes"):
            custom_binders = self._get_custom_prefixes()

            for prefix, binder in custom_binders.items():
                for interface in self._tt_interfaces:
                    if interface.startswith(prefix + "__"):
                        binder(prefix, interface)

    @property
    def life_cycle(self):
        return self._life_cycle

    @life_cycle.setter
    def life_cycle(self, value):
        self._life_cycle = ttLC.from_any(value)

    def mark_crucial(self, infusion):
        assert_not_in_init(f"call mark_crucial() on '{self.name}'")

        if infusion is not None and hasattr(infusion, "id"):
            still_alive = self.ledger.mark_crucial(infusion.id)
            if not still_alive and self.life_cycle.is_in_use():
                self.ttsc__finish()

        return infusion

    def log(self, message=None, markers=None, probes=None):
        assert_not_in_init(f"call log() on '{self.name}'")

        if self._resolved_log_mode in ("STEALTH", "OFF"):
            return

        self._submit_trace({
            "type": "log",
            "source": self.name,
            "id": self.id,
            "t_id": self.id,
            "message": message,
            "markers": markers if markers is not None else [],
            "probes": probes if probes is not None else {},
            "log_tag": self.ledger.context.get_active_log_tag(),
            "timestamp": ttTime.now(),
        })

    def tt_test_alter(self, param_name, new_value):
        """
        TESTING BACKDOOR: Safely alters internal attributes during testing.
        Bypasses strict encapsulation by temporarily injecting a valid execution scope.
        """
        if not hasattr(self, "ledger") or not self.ledger:
            object.__setattr__(self, param_name, new_value)
            return

        catalyst = getattr(self, "catalyst", None)
        if not catalyst:
            catalyst = self.ledger.get_catalyst("MainCatalyst")

        if not catalyst:
            print(f"[TaskTonic] tt_test_alter: Failed to alter '{param_name}', no Catalyst found.", file=sys.stderr)
            return

        with self.ledger.context.execution_scope(self, catalyst, "tt_test_alter", None):
            setattr(self, param_name, new_value)

        distiller = self.ledger.get_tonic_by_name("GlobalDistiller")
        if distiller and distiller.life_cycle.is_in_use():
            distiller.emit_trace({
                "type": "system",
                "system": "test_alter",
                "source": self.name,
                "id": self.id,
                "t_id": self.id,
                "param": param_name,
                "value": new_value,
                "timestamp": ttTime.now(),
            })


from .ttLedger import ttLedger
from .ttDistiller import ttDistiller
from .ttCatalyst import ttCatalyst, ttShutdownMode
from .ttDistillerPlacebo import ttPlacebo

ttTonic._build_sparkle_routing()
ttTonic.__init__ = _wrap_subclass_init(ttTonic.__init__)

```

## `File: TaskTonic/ttTonicLifecycleMixin.py`
```python
# ttTonicLifecycleMixin.py
from typing import TYPE_CHECKING, Any
from .ttParcel import ttInfusionParcel, ttServiceParcel


class ttTonicLifecycleMixin:
    """
    Mixin handling atomic lifecycle transitions, service client accounting,
    and finishing teardown cascades.
    """
    if TYPE_CHECKING:
        id: int
        name: str
        life_cycle: Any
        ledger: Any
        catalyst: Any
        distiller: Any

        def to_state(self, state, layer=0):
            pass

        def _queue_follow_up_sparkle(self, sparkle_name, *args, _tt_direct_sparkle=None, **kwargs):
            pass

        def _is_overridden(self, sparkle_name) -> bool:
            return False

    def _ttss__startup_routine(self):
        self.life_cycle = "SPARKLING"

    def finish(self):
        self.ttsc__finish()

    def _begin_finish_sequence(self):
        """
        Shared atomic teardown initiator called by ttsc__finish() and
        _ttss__finish_if_orphaned() on this Tonic's own Catalyst thread.
        """
        if not self.life_cycle.is_in_use():
            return

        # 1. Immediately mark FINISHING in Ledger and evict SINGLETON/SERVICE lookup entries
        self.ledger.mark_finishing(self)

        # 2. Clear states and commit them BEFORE activating zombie shield
        for layer in list(getattr(self, "_state_layers", {}).keys()):
            self.to_state(None, layer=layer)

        if hasattr(self, "_commit_state_transitions"):
            self._commit_state_transitions()

        # 3. Transition to FINISHING and activate tightened zombie shield
        self.life_cycle = "FINISHING"
        self._tt_fizz = getattr(self, "_tt_fizz_zombie")

        # 4. Queue teardown hooks
        self.ttse__on_finishing()
        self._ttss__complete_finish()

    def ttsc__finish(self):
        self._begin_finish_sequence()

    def _ttss__finish_if_orphaned(self):
        """
        Re-checks service orphan status atomically under ledger._lock on the
        Service's own Catalyst thread before initiating teardown.
        """
        if not self.life_cycle.is_in_use():
            return

        if self.ledger.try_mark_service_finishing_if_orphaned(self):
            self._begin_finish_sequence()

    def _ttss__on_service_client_added(self, client, args=(), kwargs=None):
        """
        Updates client accounting strictly on the Service's own Catalyst thread
        so client_count, is_first, and is_new_client are 100% free of cross-Catalyst races.
        Dispatches ttse__on_service_base_added as an immediate follow-up before any client commands.
        """
        if not self.life_cycle.is_in_use():
            return

        if getattr(self, "_service_clients", None) is None:
            self._service_clients = set()

        cid = getattr(client, "id", id(client))
        is_new = cid not in self._service_clients
        self._service_clients.add(cid)

        parcel = ttServiceParcel(
            client=client,
            args=args,
            kwargs=kwargs if kwargs is not None else {},
            client_count=len(self._service_clients),
            is_new_client=is_new,
        )
        self._queue_follow_up_sparkle("ttse__on_service_base_added", parcel)

    def _ttss__on_service_client_removed(self, client):
        """
        Updates client accounting strictly on the Service's own Catalyst thread
        and dispatches ttse__on_remove_service_base as an immediate follow-up
        before _ttss__finish_if_orphaned() can run.
        """
        if not self.life_cycle.is_in_use():
            return

        if getattr(self, "_service_clients", None) is None:
            self._service_clients = set()

        cid = getattr(client, "id", id(client))
        self._service_clients.discard(cid)

        parcel = ttServiceParcel(
            client=client,
            args=(),
            kwargs={},
            client_count=len(self._service_clients),
            is_new_client=False,
        )
        self._queue_follow_up_sparkle("ttse__on_remove_service_base", parcel)

    def _ttss__complete_finish(self):
        if self.life_cycle.is_finished():
            return

        for drop in list(getattr(self, "_my_drops", [])):
            drop.remove()

        self.catalyst.tonic_unregistered(self)

        (
            success,
            child_ids,
            base_id,
            was_crucial,
            affected_services,
            orphaned_services,
        ) = self.ledger.unregister_tonic(self.id)

        if not success:
            return

        if not getattr(self, "_force_stealth", False) and getattr(self, "_resolved_log_mode", "") != "STEALTH":
            self.distiller.emit_trace({
                "type": "lifecycle",
                "entity": "tonic",
                "action": "unregister",
                "name": self.name,
                "id": self.id,
            })

        # 1. Notify active services that this client is disconnecting (FIFO before orphan check)
        for srv_id in affected_services:
            srv = self.ledger.get_tonic_by_id(srv_id)
            if srv and srv.life_cycle.is_in_use():
                srv._ttss__on_service_client_removed(self)

        # 2. Cascade teardown downward to all child infusions
        for child_id in child_ids:
            child = self.ledger.get_tonic_by_id(child_id)
            if child:
                child.ttsc__finish()

        # 3. Notify parent base: crucial child finishes base; non-crucial notifies optional hook
        if base_id is not None:
            base = self.ledger.get_tonic_by_id(base_id)
            if base and base.life_cycle.is_in_use():
                if was_crucial:
                    base.ttsc__finish()
                elif base._is_overridden("ttse__on_infusion_finished"):
                    base.ttse__on_infusion_finished(ttInfusionParcel(self))

        # 4. Ask potentially orphaned services to atomically re-verify before tearing down
        for srv_id in orphaned_services:
            srv = self.ledger.get_tonic_by_id(srv_id)
            if srv and srv.life_cycle.is_in_use():
                srv._ttss__finish_if_orphaned()

        self.life_cycle = "FINISHED"
        self.ttse__on_finished()

    def ttse__on_start(self):
        pass

    def ttse__on_finishing(self):
        pass

    def ttse__on_finished(self):
        pass

    def ttse__on_service_base_added(self, parcel):
        pass

    def ttse__on_remove_service_base(self, parcel):
        pass

    def ttse__on_infusion_finished(self, parcel):
        pass
```

## `File: TaskTonic/ttTonicSparkleMixin.py`
```python
# ttTonicSparkleMixin.py
import copy
import inspect
import itertools
import sys
from typing import Any, Dict, TYPE_CHECKING, Tuple
from .ttLedger import ttTime
from .ttContext import assert_not_in_init
from .ttParcel import ttParcel


def _safe_copy(obj):
    if isinstance(obj, (int, float, str, bool, bytes, type(None))):
        return obj
    if isinstance(obj, memoryview) and obj.readonly:
        return obj
    flags = getattr(obj, "flags", None)
    if flags is not None and getattr(flags, "writeable", True) is False:
        return obj
    if isinstance(obj, ttParcel):
        return obj._tt_safe_copy(_safe_copy)
    if getattr(obj, "_tt_thread_safe", False) or hasattr(obj, "_tt_init_lock"):
        return obj
    if isinstance(obj, dict):
        return {_safe_copy(k): _safe_copy(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_safe_copy(x) for x in obj]
    if isinstance(obj, tuple):
        return tuple(_safe_copy(x) for x in obj)
    if isinstance(obj, set):
        return {_safe_copy(x) for x in obj}
    try:
        return copy.deepcopy(obj)
    except Exception:
        return obj


class TaskTonicSyntaxError(Exception):
    pass


_TEARDOWN_FINISHING_SPARKLES = frozenset({
    "ttse__on_exit",
    "ttse__on_finishing",
    "ttse__on_finished",
    "_ttss__set_layer_state",
    "_ttss__complete_finish",
})
_TEARDOWN_FINISHED_SPARKLES = frozenset({
    "ttse__on_finished",
})

class ttTonicSparkleMixin:
    _tt_sparkle_map = None
    _tt_interfaces = None
    _tt_states = None
    _tt_state_labels = None
    _tt_custom_prefixes = ("scoop",)
    _tt_global_tag_counter = itertools.count(1)

    if TYPE_CHECKING:
        id: int
        name: str
        life_cycle: Any
        catalyst: Any
        ledger: Any
        distiller: Any
        _state_layers: Dict[int, Tuple[Any, Any]]
        _sorted_layers: list
        _quiet_buffer: list

        def _commit_state_transitions(self) -> None:
            pass

    @staticmethod
    def _format_state_key_label(state_key):
        if not state_key:
            return ""
        parts = state_key.split("_")
        if parts[0].isdigit():
            layer_str = parts[0]
            rest = ".".join(parts[1:])
            return f"[{layer_str}.{rest}]" if rest else f"[{layer_str}]"
        return f"[{'.'.join(parts)}]"

    @classmethod
    def _build_sparkle_routing(cls):
        cls._tt_sparkle_map = {}
        cls._tt_interfaces = set()
        cls._tt_states = set()
        cls._tt_state_labels = {}

        core_prefixes = ("ttsc", "ttse", "tts", "_tts", "_ttss")
        custom_prefixes = tuple(cls._tt_custom_prefixes)
        allowed_prefixes = core_prefixes + custom_prefixes

        def throw_syntax_error(message, func_obj):
            try:
                file_name = inspect.getfile(func_obj)
                _, line_num = inspect.getsourcelines(func_obj)
            except (TypeError, OSError):
                try:
                    file_name = inspect.getfile(cls)
                    _, line_num = inspect.getsourcelines(cls)
                except (TypeError, OSError):
                    file_name = "Unknown"
                    line_num = 0

            error_text = (
                f"\nTaskTonic Syntax Error in class {cls.__name__}:\n"
                f'  File "{file_name}", line {line_num}\n'
                f"  TaskTonicSyntaxError: {message}\n"
            )
            print(error_text, file=sys.stderr, flush=True)
            raise TaskTonicSyntaxError(message)

        for base in reversed(cls.__mro__):
            if base is object:
                continue

            for name, attr in base.__dict__.items():
                if not callable(attr) or name.startswith("__"):
                    continue

                is_tt_method = (
                        name.startswith("tt")
                        or name.startswith("_tt")
                        or any(name.startswith(p + "_") for p in custom_prefixes)
                )
                dunder_count = name.count("__")

                if is_tt_method and dunder_count == 0:
                    for p in allowed_prefixes:
                        if name.startswith(p + "_"):
                            suggestion = name.replace("_", "__", 1)
                            throw_syntax_error(
                                f"'{name}' is missing '__'. Did you mean '{suggestion}'?",
                                attr,
                            )
                    continue

                if dunder_count >= 1:
                    left, action = name.split("__", 1)
                    prefix = next(
                        (p for p in allowed_prefixes if left == p or left.startswith(p + "_")),
                        None,
                    )

                    if not prefix:
                        if is_tt_method:
                            if dunder_count > 1:
                                throw_syntax_error(
                                    f"'{name}' has multiple '__'. Use a single '_' for states.",
                                    attr,
                                )
                            throw_syntax_error(
                                f"'{name}' uses an unknown TaskTonic prefix.",
                                attr,
                            )
                        continue

                    if prefix in core_prefixes and dunder_count > 1:
                        throw_syntax_error(
                            f"'{name}' has multiple '__'. Use a single '_' for states.",
                            attr,
                        )
                        continue

                    sparkle_name = f"{prefix}__{action}"
                    cls._tt_interfaces.add(sparkle_name)

                    if sparkle_name not in cls._tt_sparkle_map:
                        cls._tt_sparkle_map[sparkle_name] = {"generic": None, "states": {}}

                    # Pre-compute positional arity mode for high-speed dispatch
                    code = getattr(attr, "__code__", None)
                    if code:
                        has_varargs = bool(code.co_flags & 0x04)
                        has_varkw = bool(code.co_flags & 0x08)
                        if has_varargs or has_varkw:
                            attr._tt_call_mode = 2
                        elif code.co_argcount <= 1:
                            attr._tt_call_mode = 0
                        elif code.co_argcount == 2:
                            defaults = getattr(attr, "__defaults__", None)
                            num_defaults = len(defaults) if defaults else 0
                            if num_defaults == 0:
                                attr._tt_call_mode = 1
                            else:
                                attr._tt_call_mode = 3
                        else:
                            attr._tt_call_mode = 2
                    else:
                        attr._tt_call_mode = 2

                    state_key = left[len(prefix) + 1 :] if len(left) > len(prefix) else None

                    if state_key:
                        label = cls._format_state_key_label(state_key)
                        cls._tt_sparkle_map[sparkle_name]["states"][state_key] = attr
                        cls._tt_states.add(state_key)
                        cls._tt_state_labels[name] = label
                    else:
                        cls._tt_sparkle_map[sparkle_name]["generic"] = attr
                        cls._tt_state_labels[name] = ""

        cls._tt_all_sparkle_names = (
                frozenset(cls._tt_interfaces) | frozenset(cls._tt_state_labels.keys())
        )

    def _invoke_pure_sparkle(self, pure_sparkle, args, kwargs):
        """
        FastCall dispatcher handling optional 'parcel' injection and arity matching.
        - Mode 0: Method takes only 'self' -> discards extra args.
        - Mode 1: Method takes 'self, parcel' without default -> injects None if empty.
        - Mode 3: Method takes 'self, parcel=default' -> calls without args if empty.
        - Mode 2: Multi-argument commands or varargs -> standard (*args, **kwargs).
        """
        mode = getattr(pure_sparkle, "_tt_call_mode", 2)
        if mode == 0:
            return pure_sparkle(self)
        if mode == 1:
            if args:
                return pure_sparkle(self, args[0])
            if kwargs:
                return pure_sparkle(self, **kwargs)
            return pure_sparkle(self, None)
        if mode == 3:
            if args:
                return pure_sparkle(self, args[0])
            if kwargs:
                return pure_sparkle(self, **kwargs)
            return pure_sparkle(self)
        return pure_sparkle(self, *args, **kwargs)

    @classmethod
    def _normalize_generic_sparkle_name(cls, name):
        if "__" in name:
            left, right = name.split("__", 1)
            all_prefixes = ("_ttss", "_tts", "ttsc", "ttse", "tts") + tuple(cls._tt_custom_prefixes)
            for p in all_prefixes:
                if left.startswith(p + "_") and left != p:
                    return f"{p}__{right}"
        return name

    def _resolve_caller_name(self, sparkle_name=""):
        override = getattr(self.ledger.context, "caller_override", None)
        if override:
            return override
        caller_tonic, _ = self.ledger.context.get_calling_sparkle()
        if caller_tonic is not None:
            if (
                getattr(caller_tonic, "_force_stealth", False)
                or getattr(caller_tonic, "_resolved_log_mode", "") == "STEALTH"
            ):
                return "Tester"
            return getattr(caller_tonic, "name", "System")
        if sparkle_name.startswith("ttse__") or sparkle_name.startswith("_ttss__"):
            return "System"
        if (
            getattr(self.distiller, "_keep_test_buffer", False)
            and not isinstance(self, type(self.ledger.formula))
        ):
            return "Tester"
        return "System"

    def _create_sparkle_wrapper(self, sparkle_name):
        log_mode = getattr(self, "_resolved_log_mode", "OFF")
        distiller_mode = str(self.ledger.formula.get("tasktonic/distiller", "off")).lower()
        allowed_in_finishing = sparkle_name in _TEARDOWN_FINISHING_SPARKLES
        allowed_in_finished = sparkle_name in _TEARDOWN_FINISHED_SPARKLES

        def stealth_wrapper(*args, **kwargs):
            lc = self._life_cycle
            if lc > 1:
                if lc == 2:
                    if not allowed_in_finishing:
                        return
                elif not allowed_in_finished:
                    return
            self._queue_sparkle(self._tt_fizz_stealth, sparkle_name, None, *args, **kwargs)

        def quiet_wrapper(*args, **kwargs):
            lc = self._life_cycle
            if lc > 1:
                if lc == 2:
                    if not allowed_in_finishing:
                        return
                elif not allowed_in_finished:
                    return
            log_tag = next(self.__class__._tt_global_tag_counter)
            self._queue_sparkle(self._tt_fizz_quiet, sparkle_name, log_tag, *args, **kwargs)

        def full_wrapper(*args, **kwargs):
            lc = self._life_cycle
            if lc > 1:
                if lc == 2:
                    if not allowed_in_finishing:
                        return
                elif not allowed_in_finished:
                    return
            log_tag = next(self.__class__._tt_global_tag_counter)
            caller_name = self._resolve_caller_name(sparkle_name)

            self.distiller.emit_trace({
                "type": "sparkle_queued",
                "source": self.name,
                "id": self.id,
                "sparkle": sparkle_name,
                "log_tag": log_tag,
                "caller": caller_name,
                "timestamp": ttTime.now(),
            })
            target_fizz = (
                self._tt_fizz_distilling
                if distiller_mode == "testing"
                else self._tt_fizz_full
            )
            self._queue_sparkle(target_fizz, sparkle_name, log_tag, *args, **kwargs)

        if log_mode in ("STEALTH", "OFF"):
            wrapper = stealth_wrapper
        elif log_mode == "FULL":
            wrapper = full_wrapper
        else:
            wrapper = quiet_wrapper

        wrapper.__name__ = sparkle_name
        wrapper._tt_is_wrapper = True
        return wrapper

    def _is_overridden(self, sparkle_name):
        sparkle_variants = self._tt_sparkle_map.get(sparkle_name)
        if not sparkle_variants:
            return False

        if sparkle_variants["states"]:
            return True

        generic = sparkle_variants["generic"]
        if not generic:
            return False

        return generic.__qualname__ not in (
            f"ttTonic.{sparkle_name}",
            f"ttTonicLifecycleMixin.{sparkle_name}",
        )

    def _get_fizz_method(self):
        log_mode = getattr(self, "_resolved_log_mode", "OFF")
        if not self.life_cycle.is_in_use():
            return self._tt_fizz_zombie
        if log_mode in ("STEALTH", "OFF"):
            return self._tt_fizz_stealth
        if log_mode == "FULL":
            distiller_mode = str(self.ledger.formula.get("tasktonic/distiller", "off")).lower()
            if distiller_mode == "testing":
                return self._tt_fizz_distilling
            return self._tt_fizz_full
        return self._tt_fizz_quiet

    def _queue_sparkle(self, method, sparkle_name, log_tag, *args, **kwargs):
        assert_not_in_init(f"invoke sparkle '{sparkle_name}' on '{self.name}'")

        if self.catalyst and not self.catalyst.is_current_thread():
            args = tuple(_safe_copy(a) for a in args)
            kwargs = {k: _safe_copy(v) for k, v in kwargs.items()}

        self.catalyst.push_fifo((self, method, sparkle_name, log_tag, args, kwargs))

    def _queue_follow_up_sparkle(self, sparkle_name, *args, _tt_direct_sparkle=None, **kwargs):
        """Queues a state hook or system follow-up directly to the front of the Catalyst deque."""
        log_mode = getattr(self, "_resolved_log_mode", "OFF")
        is_internal_state_step = (sparkle_name == "_ttss__set_layer_state")
        log_tag = (
            None
            if (log_mode in ("STEALTH", "OFF") or is_internal_state_step)
            else next(self.__class__._tt_global_tag_counter)
        )
        method = self._get_fizz_method()

        if _tt_direct_sparkle is not None:
            kwargs = dict(kwargs)
            kwargs["_tt_direct_sparkle"] = _tt_direct_sparkle

        generic_name = self._normalize_generic_sparkle_name(sparkle_name)
        self.catalyst.push_follow_up((self, method, generic_name, log_tag, args, kwargs))

    def tt_direct(self, sparkle_name, *args, **kwargs):
        assert_not_in_init(f"call tt_direct('{sparkle_name}') on '{self.name}'")

        sparkle_entry = self._tt_sparkle_map.get(sparkle_name)
        generic_method = sparkle_entry.get("generic") if sparkle_entry else None

        if generic_method:
            return self._invoke_pure_sparkle(generic_method, args, kwargs)

        raise AttributeError(f"Generic sparkle '{sparkle_name}' not found in {self.name}.")

    def _get_pure_sparkle(self, sparkle_name):
        sparkle_variants = self._tt_sparkle_map.get(sparkle_name)
        if not sparkle_variants:
            return None

        states = sparkle_variants["states"]
        if not states or not getattr(self, "_state_layers", {}):
            return sparkle_variants["generic"]

        for layer in getattr(self, "_sorted_layers", []):
            p, s = self._state_layers[layer]

            if not p:
                continue

            l_pref = f"{layer}_" if layer > 0 else ""

            if s and f"{l_pref}{p}_{s}" in states:
                return states[f"{l_pref}{p}_{s}"]

            if f"{l_pref}{p}" in states:
                return states[f"{l_pref}{p}"]

        return sparkle_variants["generic"]

    def _resolve_pure_and_label(self, sparkle_name, _tt_direct_sparkle=None):
        if _tt_direct_sparkle:
            pure_sparkle = getattr(self.__class__, _tt_direct_sparkle, None)
            state_label = self.__class__._tt_state_labels.get(_tt_direct_sparkle, "")
        else:
            pure_sparkle = self._get_pure_sparkle(sparkle_name)
            fn_name = getattr(pure_sparkle, "__name__", "") if pure_sparkle else ""
            state_label = self.__class__._tt_state_labels.get(fn_name, "")
        return pure_sparkle, state_label

    def _tt_fizz_zombie(self, sparkle_name, log_tag, *args, _tt_direct_sparkle=None, **kwargs):
        lc = self._life_cycle
        if lc == 2:
            if sparkle_name not in _TEARDOWN_FINISHING_SPARKLES:
                return None
        elif lc >= 3:
            if sparkle_name not in _TEARDOWN_FINISHED_SPARKLES:
                return None
        else:
            return None

        log_mode = getattr(self, "_resolved_log_mode", "OFF")
        if log_mode in ("STEALTH", "OFF"):
            return self._tt_fizz_stealth(
                sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
            )
        if log_mode == "FULL":
            distiller_mode = str(self.ledger.formula.get("tasktonic/distiller", "off")).lower()
            if distiller_mode == "testing":
                return self._tt_fizz_distilling(
                    sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
                )
            return self._tt_fizz_full(
                sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
            )
        return self._tt_fizz_quiet(
            sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
        )

    def _tt_fizz_stealth(self, sparkle_name, log_tag, *args, _tt_direct_sparkle=None, **kwargs):
        if _tt_direct_sparkle:
            pure_sparkle = getattr(self.__class__, _tt_direct_sparkle, None)
        else:
            pure_sparkle = self._get_pure_sparkle(sparkle_name)

        if pure_sparkle:
            result = self._invoke_pure_sparkle(pure_sparkle, args, kwargs)
        else:
            result = None

        if getattr(self, "_next_states", None):
            self._commit_state_transitions()

        return result

    def _tt_fizz_quiet(self, sparkle_name, log_tag, *args, _tt_direct_sparkle=None, **kwargs):
        if hasattr(self, "_quiet_buffer"):
            self._quiet_buffer.clear()

        t_start = ttTime.now()
        generic_sparkle_name = self._normalize_generic_sparkle_name(sparkle_name)
        pure_sparkle, state_label = self._resolve_pure_and_label(
            sparkle_name, _tt_direct_sparkle
        )

        if pure_sparkle:
            result = self._invoke_pure_sparkle(pure_sparkle, args, kwargs)
        else:
            result = None

        if getattr(self, "_next_states", None):
            self._commit_state_transitions()

        if hasattr(self, "_quiet_buffer") and self._quiet_buffer:
            if generic_sparkle_name == "_ttss__set_layer_state":
                for ev in self._quiet_buffer:
                    self.distiller.emit_trace(ev)
            else:
                first_ts = self._quiet_buffer[0].get("timestamp", ttTime.now())
                self.distiller.emit_trace({
                    "type": "sparkle_packed",
                    "source": self.name,
                    "id": self.id,
                    "sparkle": generic_sparkle_name,
                    "state_label": state_label,
                    "log_tag": log_tag,
                    "timestamp": first_ts,
                    "duration": ttTime.now() - t_start,
                    "events": list(self._quiet_buffer),
                })

            self._quiet_buffer.clear()

        return result

    def _tt_fizz_full(self, sparkle_name, log_tag, *args, _tt_direct_sparkle=None, **kwargs):
        generic_sparkle_name = self._normalize_generic_sparkle_name(sparkle_name)

        if generic_sparkle_name == "_ttss__set_layer_state":
            return self._tt_fizz_stealth(
                sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
            )

        pure_sparkle, state_label = self._resolve_pure_and_label(
            sparkle_name, _tt_direct_sparkle
        )

        self.distiller.emit_trace({
            "type": "sparkle_start",
            "source": self.name,
            "id": self.id,
            "sparkle": generic_sparkle_name,
            "state_label": state_label,
            "log_tag": log_tag,
            "timestamp": ttTime.now(),
            "args": args,
            "kwargs": kwargs,
        })

        t_start = ttTime.now()

        if pure_sparkle:
            result = self._invoke_pure_sparkle(pure_sparkle, args, kwargs)
        else:
            result = None

        if getattr(self, "_next_states", None):
            self._commit_state_transitions()

        dur = ttTime.now() - t_start

        self.distiller.emit_trace({
            "type": "sparkle_end",
            "source": self.name,
            "id": self.id,
            "sparkle": generic_sparkle_name,
            "state_label": state_label,
            "log_tag": log_tag,
            "duration": dur,
            "timestamp": ttTime.now(),
        })

        return result

    def _tt_fizz_distilling(self, sparkle_name, log_tag, *args, _tt_direct_sparkle=None, **kwargs):
        """
        Used in 'testing' mode for all non-stealth Tonics.
        Preserves QUIET packed structure if configured, and triggers scenario evaluation after execution.
        """
        if getattr(self, "_configured_log_mode", "FULL") == "QUIET":
            result = self._tt_fizz_quiet(
                sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
            )
        else:
            result = self._tt_fizz_full(
                sparkle_name, log_tag, *args, _tt_direct_sparkle=_tt_direct_sparkle, **kwargs
            )

        if self.distiller is not None and getattr(self.distiller, "_active_scenario", None) is not None:
            self.distiller.on_sparkle_end(self.catalyst)

        return result
```

## `File: TaskTonic/ttTonicStateMixin.py`
```python
# ttTonicStateMixin.py
from typing import Any, Dict, Tuple, TYPE_CHECKING
from .ttContext import assert_not_in_init
from .ttLedger import ttTime
from .ttParcel import ttStateParcel


class ttTonicStateMixin:
    """
    Mixin handling the n-layer state machine logic for TaskTonic.
    Schedules state transitions and on_exit/on_enter hooks as follow-up sparkles on the Catalyst.
    """

    if TYPE_CHECKING:
        id: int
        name: str
        ledger: Any
        distiller: Any
        catalyst: Any
        _resolved_log_mode: str
        _state_layers: Dict[int, Tuple[Any, Any]]
        _next_states: Dict[int, Tuple[Any, Any]]
        _next_state_payloads: Dict[int, Any]
        _sorted_layers: list
        _tt_sparkle_map: Dict[str, Any]

        def _submit_trace(self, trace_dict: dict) -> None:
            pass

        def _is_overridden(self, sparkle_name: str) -> bool:
            return False

        def _queue_follow_up_sparkle(self, sparkle_name: str, *args: Any, **kwargs: Any) -> None:
            pass

    def get_state(self, layer: int = 0) -> Tuple[Any, Any]:
        """Returns the current (primary, sub_state) tuple for the given layer."""
        return getattr(self, "_state_layers", {}).get(layer, (None, None))

    def to_state(self, state, layer: int = 0, payload: Any = None):
        assert_not_in_init(f"call to_state({state!r}) on '{self.name}'")

        if self.ledger.context.get_base() is not self:
            raise RuntimeError(
                f"Strict Encapsulation Error: Cannot alter internal state of '{self.name}' from outside."
            )

        if state is None:
            state_tuple = (None, None)
        elif isinstance(state, tuple):
            if len(state) >= 2:
                state_tuple = (state[0], state[1])
            elif len(state) == 1:
                state_tuple = (state[0], None)
            else:
                state_tuple = (None, None)
        else:
            state_tuple = (state, None)

        self._next_states[layer] = state_tuple
        if payload is not None:
            if not hasattr(self, "_next_state_payloads"):
                self._next_state_payloads = {}
            self._next_state_payloads[layer] = payload
        elif hasattr(self, "_next_state_payloads"):
            self._next_state_payloads.pop(layer, None)

    def to_sub_state(self, sub_state, layer: int = 0, payload: Any = None):
        current_primary, _ = self.get_state(layer=layer)
        self.to_state((current_primary, sub_state), layer=layer, payload=payload)

    def _commit_state_transitions(self):
        """
        Called at the end of a Sparkle if _next_states is non-empty.
        Stages all exit hooks, the state update, and enter hooks as immediate follow-up sparkles.
        """
        if not getattr(self, "_next_states", None):
            return

        planned_transitions = self._next_states.copy()
        self._next_states.clear()

        payloads_map = getattr(self, "_next_state_payloads", None)
        planned_payloads = payloads_map.copy() if payloads_map else {}
        if payloads_map:
            payloads_map.clear()

        _, active_sparkle = self.ledger.context.get_calling_sparkle()
        active_tag = self.ledger.context.get_active_log_tag()

        if getattr(self, "_resolved_log_mode", "OFF") not in ("STEALTH", "OFF"):
            self._submit_trace({
                "type": "system",
                "system": "commit_state_transitions",
                "source": getattr(self, "name", "Unknown"),
                "id": getattr(self, "id", None),
                "transitions": planned_transitions,
                "trigger_sparkle": active_sparkle,
                "log_tag": active_tag,
                "timestamp": ttTime.now(),
            })

        for layer, new_state_tuple in planned_transitions.items():
            old_state_tuple = self._state_layers.get(layer, (None, None))

            if old_state_tuple == new_state_tuple:
                continue

            self._schedule_state_change(
                layer,
                old_state_tuple,
                new_state_tuple,
                payload=planned_payloads.get(layer),
                trigger_sparkle=active_sparkle,
                trigger_tag=active_tag,
            )

    def _ttss__set_layer_state(
        self,
        layer,
        new_state_tuple,
        trigger_sparkle=None,
        trigger_tag=None,
    ):
        """System sparkle that mutates the active state between on_exit and on_enter."""
        self._state_layers[layer] = new_state_tuple
        if getattr(self, "_sorted_layers", None) is None:
            self._sorted_layers = []
        if layer not in self._sorted_layers:
            self._sorted_layers.append(layer)
            self._sorted_layers.sort(reverse=True)

        log_mode = getattr(self, "_resolved_log_mode", "OFF")
        if log_mode not in ("STEALTH", "OFF"):
            self.distiller.emit_trace({
                "type": "system",
                "system": "state_changed",
                "source": getattr(self, "name", "Unknown"),
                "id": getattr(self, "id", None),
                "layer": layer,
                "state": new_state_tuple,
                "trigger_sparkle": trigger_sparkle,
                "log_tag": trigger_tag or self.ledger.context.get_active_log_tag(),
                "timestamp": ttTime.now(),
            })

    def _schedule_state_change(
        self,
        layer,
        old_tuple,
        new_tuple,
        payload=None,
        trigger_sparkle=None,
        trigger_tag=None,
    ):
        old_p, old_s = old_tuple
        new_p, new_s = new_tuple

        l_pref = f"{layer}_" if layer > 0 else ""
        exits = []
        enters = []

        if old_p != new_p:
            if old_s:
                exits.append(f"{l_pref}{old_p}_{old_s}")
            if old_p:
                exits.append(f"{l_pref}{old_p}")
            if new_p:
                enters.append(f"{l_pref}{new_p}")
            if new_s:
                enters.append(f"{l_pref}{new_p}_{new_s}")
        elif old_s != new_s:
            if old_s:
                exits.append(f"{l_pref}{old_p}_{old_s}")
            if new_s:
                enters.append(f"{l_pref}{new_p}_{new_s}")

        parcel_cache = None

        def get_state_parcel():
            nonlocal parcel_cache
            if parcel_cache is None:
                parcel_cache = ttStateParcel(
                    old_state=old_tuple,
                    new_state=new_tuple,
                    layer=layer,
                    payload=payload,
                )
            return parcel_cache

        def stage_cascade(base_name, states_to_check):
            fired_any = False
            suffix = base_name.split("__")[1]

            for state_val in states_to_check:
                specific_name = f"ttse_{state_val}__{suffix}"
                fn = getattr(self.__class__, specific_name, None)
                if fn is not None:
                    mode = getattr(fn, "_tt_call_mode", 0)
                    if mode == 0:
                        self._queue_follow_up_sparkle(base_name, _tt_direct_sparkle=specific_name)
                    else:
                        self._queue_follow_up_sparkle(
                            base_name, get_state_parcel(), _tt_direct_sparkle=specific_name
                        )
                    fired_any = True

            if not fired_any:
                if self._is_overridden(base_name):
                    fn = self._tt_sparkle_map.get(base_name, {}).get("generic")
                    mode = getattr(fn, "_tt_call_mode", 0) if fn else 0
                    if mode == 0:
                        self._queue_follow_up_sparkle(base_name, _tt_direct_sparkle=base_name)
                    else:
                        self._queue_follow_up_sparkle(
                            base_name, get_state_parcel(), _tt_direct_sparkle=base_name
                        )

        # 1. Stage EXITS as follow-up sparkles (runs while state is still old_tuple)
        if exits:
            stage_cascade("ttse__on_exit", exits)

        # 2. Stage the actual state dictionary update right after exits finish as a system sparkle
        self._queue_follow_up_sparkle(
            "_ttss__set_layer_state",
            layer,
            new_tuple,
            trigger_sparkle,
            trigger_tag,
        )

        # 3. Stage ENTERS as follow-up sparkles (runs after state has become new_tuple)
        if enters:
            stage_cascade("ttse__on_enter", enters)
```

## `File: TaskTonic/internals/RWLock.py`
```python
"""
Tool lib for private classes
"""
import threading


class RWLock:
    """
    Read/Write lock for accessing admin data with version indicator.
    You can read data, until a (or more) writing requests. Then writing is allowed just after all read operations are
    finished. After the last write operation completes, the lock is released and reading is allowed again.
    Every write will increase self.version checking on version will tell you if your data is old. Version wraps to
    zero after 2^31−1 = 2.147.483.647 operations, so use if version != stored_version!!
    """

    # noinspection PyProtectedMember
    class ReadAccessContext:
        def __init__(self, rw_lock_instance):
            self._rw_lock = rw_lock_instance

        def __enter__(self):
            self._rw_lock._acquire_read()

        def __exit__(self, exc_type, exc_val, exc_tb):
            self._rw_lock._release_read()
            return False

    # noinspection PyProtectedMember
    class WriteAccessContext:
        def __init__(self, rw_lock_instance):
            self._rw_lock = rw_lock_instance

        def __enter__(self):
            self._rw_lock._acquire_write()

        def __exit__(self, exc_type, exc_val, exc_tb):
            self._rw_lock._release_write()
            return False

    def __init__(self):
        self.version = 0
        self._readers_active = 0
        self._writers_waiting = 0
        self._writing = False
        self._lock = threading.Lock()
        self._can_read = threading.Condition(self._lock)
        self._can_write = threading.Condition(self._lock)

    def read_access(self):
        return self.ReadAccessContext(self)

    def write_access(self):
        return self.WriteAccessContext(self)

    def _acquire_read(self):
        with self._lock:
            while self._writing or self._writers_waiting:
                self._can_read.wait()
            self._readers_active += 1

    def _release_read(self):
        with self._lock:
            self._readers_active -= 1
            if not self._readers_active and self._writers_waiting:
                self._can_write.notify_all()

    def _acquire_write(self):
        with self._lock:
            self._writers_waiting += 1
            while self._readers_active > 0 or self._writing:
                self._can_write.wait()
            self._writers_waiting -= 1
            self._writing = True
            self.version = (self.version + 1) & 0b0111_1111_1111_1111_1111_1111_1111_1111

    def _release_write(self):
        with self._lock:
            self._writing = False
            if self._writers_waiting:
                self._can_write.notify_all()
            else:
                self._can_read.notify_all()

```

## `File: TaskTonic/internals/__init__.py`
```python
from .RWLock import RWLock
from .ttStore import ttStore

```

## `File: TaskTonic/internals/ttStore.py`
```python
# internals/ttStore.py
import contextlib
import re
import threading
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple, Union


_NATURAL_SORT_RE = re.compile(r"(#\d+)")
_MISSING = object()
_SKIP = object()


def _extract_list_index(key: str, prefix: Optional[str]) -> int:
    """Fast C-speed string parser for list indices like '#0' or 'sensor#12'."""
    if prefix:
        target = f"{prefix}#"
        if not key.startswith(target):
            return -1
        num_part = key[len(target):]
    else:
        if not key.startswith("#"):
            return -1
        num_part = key[1:]

    if num_part.isdigit():
        return int(num_part)
    return -1


def _natural_sort_key(key: str) -> List[Any]:
    if "#" not in key:
        return [key.lower()]
    return [
        int(t[1:]) if t.startswith("#") and t[1:].isdigit() else t.lower()
        for t in _NATURAL_SORT_RE.split(key)
    ]


def _resolve_default(field: str, default: Any) -> Tuple[bool, Any]:
    """
    Determines whether a missing field should be included and with what value.
    Returns (should_include, resolved_value).
    """
    if default is _MISSING:
        return False, None
    if isinstance(default, dict):
        if field in default:
            return True, default[field]
        return False, None
    return True, default


# ==============================================================================
# 1. PickSelection (Universal Multi-Path & Heterogeneous Collection Selector)
# ==============================================================================
class PickSelection:
    """
    Universal selector created via node.pick(...) or store.pick(...).
    Supports fixed subpaths, '.' for direct value, '*' wildcards, and '**' deep trees.
    All reads and writes acquire the underlying store lock for thread safety.
    """
    _tt_thread_safe = True
    __slots__ = ("_parent_node", "_subpaths", "_aliases", "_prefix", "_is_deep_scan")

    def __init__(
        self,
        parent_node: "StoreNode",
        subpaths: Tuple[str, ...],
        aliases: Dict[str, str],
        prefix: Optional[str] = None,
    ):
        self._parent_node = parent_node
        cleaned = []
        is_deep = False
        for sp in subpaths:
            s = sp.strip("/")
            if s == "**":
                is_deep = True
                cleaned.append("**")
                continue
            if s.startswith("**/"):
                is_deep = True
                s = s[3:]
            elif "/**" in s:
                is_deep = True
            if s or sp in (".", ""):
                cleaned.append(s if s else ".")
        self._subpaths = tuple(cleaned)
        self._aliases = {k: v.strip("/") for k, v in aliases.items()}
        self._prefix = prefix
        self._is_deep_scan = is_deep

    def _is_collection_mode_unlocked(self) -> bool:
        """Must be called while holding store._lock."""
        if self._aliases or self._is_deep_scan:
            return False

        base = self._parent_node._canonical_path
        store = self._parent_node._store

        if self._prefix is not None:
            return True

        for sp in self._subpaths:
            if sp in (".", "*", "**") or sp.endswith("/*") or sp.endswith("/**"):
                continue
            direct = f"{base}/{sp}" if base else sp
            if direct in store._data:
                return False

        children = store._children.get(base, set())
        for ch in children:
            if "#" in ch:
                return True
            ch_path = f"{base}/{ch}" if base else ch
            if store._children.get(ch_path):
                return True

        return False

    def _resolve_collection_items_unlocked(self) -> List[Tuple[str, str]]:
        """Must be called while holding store._lock."""
        store = self._parent_node._store
        base = self._parent_node._canonical_path
        base_prefix = f"{base}/" if base else ""

        items_found: Dict[str, str] = {}
        direct_children = self._parent_node.children_keys(prefix=self._prefix)

        for sp in self._subpaths:
            if sp in ("*", "**"):
                for ch in direct_children:
                    ch_canon = f"{base}/{ch}" if base else ch
                    items_found[ch] = ch_canon
            elif sp.endswith("/**") or sp.endswith("/*"):
                folder = sp[:-3] if sp.endswith("/**") else sp[:-2]
                folder = folder.strip("/")
                match_prefix = f"/{folder}/" if folder else "/"
                for known in store._known_paths:
                    if base and not known.startswith(base_prefix):
                        continue
                    rel = known[len(base_prefix):] if base else known
                    if match_prefix in f"/{rel}/":
                        item_rel = rel.split("/", 1)[0]
                        if (
                            self._prefix is not None
                            and not item_rel.startswith(f"{self._prefix}#")
                        ):
                            continue
                        item_canon = f"{base}/{item_rel}" if base else item_rel
                        items_found[item_rel] = item_canon
            elif sp == ".":
                for ch in direct_children:
                    ch_canon = f"{base}/{ch}" if base else ch
                    items_found[ch] = ch_canon
            else:
                suffix = f"/{sp}"
                matched_any_deep = False
                for known in store._known_paths:
                    if base and not known.startswith(base_prefix):
                        continue
                    if known.endswith(suffix):
                        rel_full = known[len(base_prefix):] if base else known
                        item_rel = rel_full[: -len(suffix)]
                        if not item_rel:
                            continue
                        if self._prefix is not None:
                            first_seg = item_rel.split("/", 1)[0]
                            if not first_seg.startswith(f"{self._prefix}#"):
                                continue
                        item_canon = f"{base}/{item_rel}" if base else item_rel
                        items_found[item_rel] = item_canon
                        matched_any_deep = True

                if not matched_any_deep:
                    for ch in direct_children:
                        ch_canon = f"{base}/{ch}" if base else ch
                        items_found[ch] = ch_canon

        sorted_keys = sorted(items_found.keys(), key=_natural_sort_key)
        return [(k, items_found[k]) for k in sorted_keys]

    def _extract_item_dict_unlocked(self, item_canon: str, default: Any) -> Dict[str, Any]:
        """Must be called while holding store._lock."""
        store = self._parent_node._store
        result: Dict[str, Any] = {}

        if self._aliases:
            for alias_key, rel_path in self._aliases.items():
                target = f"{item_canon}/{rel_path}" if item_canon else rel_path
                if store._referrals:
                    target = store._resolve_alias_unlocked(target)
                if target in store._data:
                    result[alias_key] = store._data[target]
                else:
                    inc, val = _resolve_default(alias_key, default)
                    if inc:
                        result[alias_key] = val
            return result

        for sp in self._subpaths:
            if sp == "*":
                for ch_key in store._get_children_keys(item_canon):
                    target = f"{item_canon}/{ch_key}" if item_canon else ch_key
                    if target in store._data:
                        result[ch_key] = store._data[target]
            elif sp == "**":
                for k, v in store._get_subtree_unlocked(item_canon):
                    result[k if k else "."] = v
            elif sp == ".":
                target = item_canon
                if target in store._data:
                    result["."] = store._data[target]
                else:
                    inc, val = _resolve_default(".", default)
                    if inc:
                        result["."] = val
            elif sp.endswith("/*"):
                sub_folder = sp[:-2].strip("/")
                folder_canon = f"{item_canon}/{sub_folder}" if item_canon else sub_folder
                for ch_key in store._get_children_keys(folder_canon):
                    target = f"{folder_canon}/{ch_key}"
                    if target in store._data:
                        key_out = f"{sub_folder}/{ch_key}" if sub_folder else ch_key
                        result[key_out] = store._data[target]
            elif sp.endswith("/**"):
                sub_folder = sp[:-3].strip("/")
                prefix = f"{item_canon}/" if item_canon else ""
                segment_match = f"/{sub_folder}/" if sub_folder else "/"
                for known in store._known_paths:
                    if prefix and not known.startswith(prefix):
                        continue
                    rel = known[len(prefix):] if prefix else known
                    if (
                        (not sub_folder or segment_match in f"/{rel}/")
                        and known in store._data
                    ):
                        result[rel] = store._data[known]
            else:
                target = f"{item_canon}/{sp}" if item_canon else sp
                if store._referrals:
                    target = store._resolve_alias_unlocked(target)
                if target in store._data:
                    result[sp] = store._data[target]
                else:
                    inc, val = _resolve_default(sp, default)
                    if inc:
                        result[sp] = val

        return result

    def get(self, default: Any = _MISSING) -> Dict[str, Any]:
        """Thread-safe snapshot retrieval for single objects or collections."""
        store = self._parent_node._store
        with store._lock:
            if not self._is_collection_mode_unlocked():
                return self._extract_item_dict_unlocked(
                    self._parent_node._canonical_path, default
                )

            output: Dict[str, Any] = {}
            for item_rel, item_canon in self._resolve_collection_items_unlocked():
                item_dict = self._extract_item_dict_unlocked(item_canon, default)
                if item_dict:
                    output[item_rel] = item_dict
            return output

    def set(self, value: Any, notify: bool = True) -> "StoreNode":
        """Writes value(s) to all picked paths, creating non-existent fields if needed."""
        self._apply_write(value, only_existing=False, notify=notify)
        return self._parent_node

    def update(self, value: Any, notify: bool = True) -> "StoreNode":
        """Writes value(s) ONLY to picked paths that already exist in the store."""
        self._apply_write(value, only_existing=True, notify=notify)
        return self._parent_node

    def _apply_write(self, value: Any, only_existing: bool, notify: bool):
        store = self._parent_node._store
        with store.group(notify=notify):
            with store._lock:
                is_col = self._is_collection_mode_unlocked()
                items = (
                    self._resolve_collection_items_unlocked()
                    if is_col
                    else [("", self._parent_node._canonical_path)]
                )
            for _, item_canon in items:
                self._write_to_item(item_canon, value, only_existing, notify)

    def _write_to_item(
        self, item_canon: str, value: Any, only_existing: bool, notify: bool
    ):
        store = self._parent_node._store
        if self._aliases:
            if isinstance(value, dict):
                for alias_key, rel_path in self._aliases.items():
                    if alias_key in value:
                        target = f"{item_canon}/{rel_path}" if item_canon else rel_path
                        store._write_canonical(target, value[alias_key], notify, only_existing)
            return

        if (
            isinstance(value, (list, tuple))
            and value
            and isinstance(value[0], (list, tuple))
            and len(value[0]) == 2
        ):
            value = dict(value)

        if isinstance(value, dict):
            if len(self._subpaths) == 1 and self._subpaths[0] not in ("*", "**", "."):
                sub_target = self._subpaths[0]
                base_target = f"{item_canon}/{sub_target}" if item_canon else sub_target
                for k, v in value.items():
                    target = f"{base_target}/{k.strip('/')}" if k != "." else base_target
                    store._write_canonical(target, v, notify, only_existing)
                return

            for k, v in value.items():
                if k == ".":
                    store._write_canonical(item_canon, v, notify, only_existing)
                    continue

                allowed = (
                    "*" in self._subpaths
                    or "**" in self._subpaths
                    or k in self._subpaths
                    or any(
                        sp.endswith("/*") and k.startswith(sp[:-1])
                        for sp in self._subpaths
                    )
                )
                if allowed:
                    target = f"{item_canon}/{k}" if item_canon else k
                    store._write_canonical(target, v, notify, only_existing)
        else:
            for sp in self._subpaths:
                if sp == ".":
                    store._write_canonical(item_canon, value, notify, only_existing)
                elif sp == "*" or sp.endswith("/*"):
                    folder = (
                        item_canon
                        if sp == "*"
                        else (f"{item_canon}/{sp[:-2]}" if item_canon else sp[:-2])
                    )
                    for ch_key in store._get_children_keys(folder):
                        target = f"{folder}/{ch_key}" if folder else ch_key
                        store._write_canonical(target, value, notify, only_existing)
                else:
                    target = f"{item_canon}/{sp}" if item_canon else sp
                    store._write_canonical(target, value, notify, only_existing)


# ==============================================================================
# 2. StoreNode (Cached Thread-Safe Structural Cursor)
# ==============================================================================
class StoreNode:
    """
    Cached structural node returned by store.at(path).
    - node['sub'] / node.get('sub') / node.set('sub', val) operate on VALUES.
    - node.at('sub') navigates the tree and returns a cached StoreNode.
    """
    _tt_thread_safe = True
    __slots__ = ("_store", "_path", "_canonical_path")

    def __init__(
        self, store: "ttStore", path: str, canonical_path: Optional[str] = None
    ):
        self._store = store
        self._path = path
        self._canonical_path = canonical_path if canonical_path is not None else path

    @property
    def path(self) -> str:
        return self._path

    @property
    def key(self) -> str:
        if not self._path:
            return ""
        return self._path.rsplit("/", 1)[-1]

    @property
    def parent(self) -> "StoreNode":
        if "/" not in self._path:
            return self._store.at("")
        parent_path, _ = self._path.rsplit("/", 1)
        return self._store.at(parent_path)

    @property
    def list_root(self) -> Optional["StoreNode"]:
        parts = self._path.split("/")
        for i in range(len(parts) - 1, -1, -1):
            part = parts[i]
            if "#" in part and part[-1].isdigit():
                return self._store.at("/".join(parts[: i + 1]))
        return None

    def get(self, subpath: str = "", default: Any = None) -> Any:
        clean = subpath.strip("/") if subpath else ""
        if not clean or clean == ".":
            with self._store._lock:
                v = self._store._data.get(self._canonical_path)
            return v if v is not None else default
        with self._store._lock:
            target = self._resolve_subpath_unlocked(clean)
            v = self._store._data.get(target)
        return v if v is not None else default

    def set(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> "StoreNode":
        return self._write_node(path_or_data, value, only_existing=False, notify=notify)

    def update(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> "StoreNode":
        return self._write_node(path_or_data, value, only_existing=True, notify=notify)

    def _write_node(
        self,
        path_or_data: Any,
        value: Any,
        only_existing: bool,
        notify: bool,
    ) -> "StoreNode":
        if value is _MISSING:
            if isinstance(path_or_data, dict):
                with self._store.group(notify=notify):
                    for k, v in path_or_data.items():
                        self._write_node(
                            str(k), v, only_existing=only_existing, notify=notify
                        )
                return self

            if isinstance(path_or_data, (list, tuple)):
                is_batch = (
                    len(path_or_data) > 0
                    and isinstance(path_or_data[0], (list, tuple))
                    and len(path_or_data[0]) == 2
                )
                if is_batch:
                    with self._store.group(notify=notify):
                        for k, v in path_or_data:
                            self._write_node(
                                str(k), v, only_existing=only_existing, notify=notify
                            )
                    return self

            self._store._write_canonical(
                self._canonical_path,
                path_or_data,
                notify=notify,
                only_existing=only_existing,
            )
            return self

        if isinstance(path_or_data, str):
            sub = path_or_data.strip("/")
            if not sub or sub == ".":
                self._store._write_canonical(
                    self._canonical_path,
                    value,
                    notify=notify,
                    only_existing=only_existing,
                )
            elif not only_existing and ("#" in sub or "." in sub):
                self._smart_set_path(sub, value, notify)
            else:
                with self._store._lock:
                    target = self._resolve_subpath_unlocked(sub)
                self._store._write_canonical(
                    target, value, notify=notify, only_existing=only_existing
                )
            return self

        raise ValueError(f"Invalid arguments for set/update: {path_or_data}")

    def __getitem__(self, subpath: str) -> Any:
        return self.get(subpath, default=None)

    def __setitem__(self, subpath: str, value: Any):
        self.set(subpath, value, notify=True)

    def __delitem__(self, subpath: str):
        self.remove(subpath)

    def at(self, subpath: str) -> "StoreNode":
        clean = subpath.strip("/")
        if not clean or clean == ".":
            return self
        full_alias = f"{self._path}/{clean}" if self._path else clean
        return self._store.at(full_alias)

    def refer(self, target_path: Union[str, "StoreNode"]) -> "StoreNode":
        target_str = (
            target_path.path
            if isinstance(target_path, StoreNode)
            else target_path.strip("/")
        )
        self._store._register_referral(self._path, target_str)
        return self

    def pick(
        self, *subpaths: str, prefix: Optional[str] = None, **aliases: str
    ) -> PickSelection:
        if not subpaths and not aliases:
            subpaths = ("*",)
        return PickSelection(self, subpaths, aliases, prefix=prefix)

    def append(self, prefix: Optional[str] = None, value: Any = _MISSING) -> "StoreNode":
        new_node = self._store._create_list_child(self, prefix)
        if value is not _MISSING:
            new_node.set(value)
        return new_node

    def extend(self, data_list: List[Any], prefix: Optional[str] = None) -> "StoreNode":
        if not isinstance(data_list, list):
            raise ValueError("extend() expects a list")
        with self._store.group():
            for item_data in data_list:
                child = self.append(prefix)
                child.set(item_data)
        return self

    def children_keys(self, prefix: Optional[str] = None) -> List[str]:
        keys = self._store._get_children_keys(self._canonical_path)
        if prefix is not None:
            target = f"{prefix}#"
            keys = [k for k in keys if k.startswith(target)]
        return keys

    def children(self, prefix: Optional[str] = None) -> Iterator["StoreNode"]:
        for k in self.children_keys(prefix=prefix):
            yield self.at(k)

    def remove(self, subpath: Optional[str] = None) -> None:
        target = self.at(subpath) if subpath else self
        self._store._remove_node(target)

    def pop(self, subpath: Optional[str] = None, default: Any = None) -> Any:
        target = self.at(subpath) if subpath else self
        return self._store._pop_node(target, default=default)

    def dict(self) -> Dict[str, Any]:
        items = self._store._get_subtree(self._path, self._canonical_path)
        return {(k if k else "."): v for k, v in items}

    def dump(self) -> List[Tuple[str, Any]]:
        return self._store._get_subtree(self._path, self._canonical_path)

    def dumps(self) -> str:
        data = self.dump()
        lines = [f"Dump of <{self._path or 'ROOT'}>:"]
        if not data:
            lines.append("  (empty)")
        else:
            for k, v in data:
                lines.append(f"  {k or '.'} = {v}")
        return "\n".join(lines)

    def group(self, source_id: Optional[str] = None, notify: bool = True):
        return self._store.group(source_id=source_id, notify=notify)

    def source(self, source_id: str):
        return self._store.source(source_id=source_id)

    def _resolve_subpath_unlocked(self, subpath: str) -> str:
        clean = subpath.strip("/")
        if self._store._referrals:
            full_alias = f"{self._path}/{clean}" if self._path else clean
            return self._store._resolve_alias_unlocked(full_alias)
        return f"{self._canonical_path}/{clean}" if self._canonical_path else clean

    def _smart_set_path(self, relative_path: str, value: Any, notify: bool):
        parts = relative_path.split("/")
        last_idx = len(parts) - 1

        with self._store._lock:
            cursor = self
            for i, part in enumerate(parts):
                if not part:
                    continue
                elif part == "#":
                    cursor = cursor.append(None)
                elif part == ".":
                    cursor = cursor._get_last_list_child_unlocked(prefix=None)
                elif part.endswith("#"):
                    cursor = cursor.append(part[:-1])
                elif part.endswith("."):
                    prefix = part[:-1]
                    raw_children = self._store._children.get(
                        cursor._canonical_path, set()
                    )
                    if prefix in raw_children:
                        cursor = cursor.at(prefix)._get_last_list_child_unlocked(
                            prefix=None
                        )
                    else:
                        cursor = cursor._get_last_list_child_unlocked(prefix=prefix)
                else:
                    cursor = cursor.at(part)

                if i == last_idx:
                    target_canon = cursor._canonical_path
                    break
            else:
                return

        self._store._write_canonical(target_canon, value, notify=notify)

    def _get_last_list_child_unlocked(
        self, prefix: Optional[str] = None
    ) -> "StoreNode":
        children = self._store._children.get(self._canonical_path)
        if not children:
            return self
        max_idx = -1
        last_key = None
        for k in children:
            idx = _extract_list_index(k, prefix)
            if idx > max_idx:
                max_idx = idx
                last_key = k
        if last_key:
            return self.at(last_key)
        return self

    def __iter__(self) -> Iterator[str]:
        return iter(self.children_keys())

    def __repr__(self) -> str:
        with self._store._lock:
            v = self._store._data.get(self._canonical_path)
        ref_str = (
            f" -> '{self._canonical_path}'"
            if self._path != self._canonical_path
            else ""
        )
        val_str = f": {v}" if v is not None else ""
        return f"<StoreNode '{self._path}'{ref_str}{val_str}>"


# ==============================================================================
# 3. ttStore (Thread-Safe Flat-Dict Tree & Named Singleton)
# ==============================================================================
class ttStore:
    """
    Pure Python, zero-dependency, thread-safe hierarchical data store.
    - ttStore("name"): returns a shared named singleton (Multiton).
    - ttStore(): returns a fresh anonymous store instance (e.g. ledger.formula).
    Supports lightweight consumer-owned watchers (ttStoreWatch / ttStoreCollector)
    with strict lock-free dispatch outside store._lock.
    """
    _tt_thread_safe = True
    _instances: Dict[str, "ttStore"] = {}
    _instances_lock = threading.Lock()

    def __new__(cls, name: Optional[str] = None):
        if name is None:
            instance = super().__new__(cls)
            instance._init_store_engine(name=None)
            return instance

        with cls._instances_lock:
            instance = cls._instances.get(name)
            if instance is None:
                instance = super().__new__(cls)
                instance._init_store_engine(name=name)
                cls._instances[name] = instance
            return instance

    def __init__(self, name: Optional[str] = None):
        # Initialization completed atomically in __new__
        pass

    @classmethod
    def get_instance(cls, name: str) -> Optional["ttStore"]:
        with cls._instances_lock:
            return cls._instances.get(name)

    @classmethod
    def get_all_names(cls) -> List[str]:
        with cls._instances_lock:
            return sorted(cls._instances.keys())

    @classmethod
    def reset_all(cls) -> None:
        with cls._instances_lock:
            cls._instances.clear()

    def _init_store_engine(self, name: Optional[str] = None):
        if getattr(self, "_store_engine_ready", False):
            return
        self.name = name
        self._lock = threading.RLock()
        self._data: Dict[str, Any] = {}
        self._known_paths: Set[str] = {""}
        self._children: Dict[str, Set[str]] = {"": set()}
        self._nodes: Dict[str, StoreNode] = {"": StoreNode(self, "", "")}
        self._referrals: Dict[str, str] = {}

        # Thin watcher registry (zero cost when _has_watchers is False)
        self._has_watchers: bool = False
        self._exact_watchers: Dict[str, List[Any]] = {}
        self._tree_watchers: Dict[str, List[Any]] = {}
        self._pick_watchers: List[Any] = []
        self._local = threading.local()

        self._store_engine_ready = True

    def at(self, path: str = "") -> StoreNode:
        clean = path.strip("/")
        with self._lock:
            node = self._nodes.get(clean)
            if node is None:
                canonical = (
                    self._resolve_alias_unlocked(clean)
                    if self._referrals
                    else clean
                )
                node = StoreNode(self, clean, canonical)
                self._nodes[clean] = node
            return node

    def pick(
        self, *subpaths: str, prefix: Optional[str] = None, **aliases: str
    ) -> PickSelection:
        return self._nodes[""].pick(*subpaths, prefix=prefix, **aliases)

    def get(self, path: str = "", default: Any = None) -> Any:
        clean = path.strip("/") if path else ""
        if clean == ".":
            clean = ""
        with self._lock:
            if self._referrals and clean:
                clean = self._resolve_alias_unlocked(clean)
            v = self._data.get(clean)
        return v if v is not None else default

    def set(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> StoreNode:
        root = self._nodes[""]
        if isinstance(path_or_data, str) and value is not _MISSING:
            clean = path_or_data.strip("/")
            if "#" not in clean and "." not in clean:
                with self._lock:
                    target = (
                        self._resolve_alias_unlocked(clean)
                        if self._referrals
                        else clean
                    )
                self._write_canonical(
                    target, value, notify=notify, only_existing=False
                )
                return root
        return root.set(path_or_data, value, notify=notify)

    def update(
        self,
        path_or_data: Any,
        value: Any = _MISSING,
        notify: bool = True,
    ) -> StoreNode:
        root = self._nodes[""]
        if isinstance(path_or_data, str) and value is not _MISSING:
            clean = path_or_data.strip("/")
            with self._lock:
                target = (
                    self._resolve_alias_unlocked(clean)
                    if self._referrals
                    else clean
                )
            self._write_canonical(
                target, value, notify=notify, only_existing=True
            )
            return root
        return root.update(path_or_data, value, notify=notify)

    def __getitem__(self, path: str) -> Any:
        return self.get(path, default=None)

    def __setitem__(self, path: str, value: Any):
        self.set(path, value, notify=True)

    def __delitem__(self, path: str):
        self.at(path).remove()

    def __contains__(self, path: str) -> bool:
        clean = path.strip("/")
        with self._lock:
            if self._referrals:
                clean = self._resolve_alias_unlocked(clean)
            return clean in self._known_paths

    # --- Thread-Local Atomic Grouping & Source Tagging ---

    def _ensure_local_state(self):
        if not hasattr(self._local, "batch_stack"):
            self._local.batch_stack = 0
            self._local.pending_events = []
            self._local.current_source = None
            self._local.group_notify = True

    @contextlib.contextmanager
    def group(self, source_id: Optional[str] = None, notify: bool = True):
        self._ensure_local_state()

        prev_src = self._local.current_source
        prev_notify = self._local.group_notify

        if source_id is not None:
            self._local.current_source = source_id
        self._local.group_notify = prev_notify and notify
        self._local.batch_stack += 1

        try:
            yield
        finally:
            self._local.batch_stack -= 1
            if self._local.batch_stack == 0 and self._local.group_notify:
                self._flush_pending()
            if source_id is not None:
                self._local.current_source = prev_src
            self._local.group_notify = prev_notify

    @contextlib.contextmanager
    def source(self, source_id: str):
        with self.group(source_id=source_id):
            yield

    # --- Thin Watcher Registration (Called by ttStoreWatch / ttStoreCollector) ---

    def _attach_watcher(
        self,
        watcher: Any,
        base_node: StoreNode,
        recursive: bool = False,
        pick_sel: Optional[PickSelection] = None,
    ) -> None:
        with self._lock:
            if pick_sel is not None:
                if watcher not in self._pick_watchers:
                    self._pick_watchers.append(watcher)
                for known_p in list(self._known_paths):
                    self._try_bind_pick_path_unlocked(watcher, known_p)
            elif recursive:
                routes = self._tree_watchers.setdefault(base_node._canonical_path, [])
                if watcher not in routes:
                    routes.append(watcher)
            else:
                routes = self._exact_watchers.setdefault(base_node._canonical_path, [])
                if watcher not in routes:
                    routes.append(watcher)
            self._has_watchers = True

    def _detach_watcher(self, watcher: Any) -> None:
        with self._lock:
            if watcher in self._pick_watchers:
                self._pick_watchers.remove(watcher)
            for route_dict in (self._exact_watchers, self._tree_watchers):
                for path_key in list(route_dict.keys()):
                    if watcher in route_dict[path_key]:
                        route_dict[path_key].remove(watcher)
                        if not route_dict[path_key]:
                            del route_dict[path_key]
            self._has_watchers = bool(
                self._exact_watchers or self._tree_watchers or self._pick_watchers
            )

    def _try_bind_pick_path_unlocked(self, watcher: Any, canonical_path: str) -> None:
        """Must be called while holding self._lock."""
        if not canonical_path:
            return
        ps = watcher.pick_sel
        base = watcher.base_node._canonical_path

        if ps._aliases:
            for rel_p in ps._aliases.values():
                target = f"{base}/{rel_p}" if base else rel_p
                if self._referrals:
                    target = self._resolve_alias_unlocked(target)
                if canonical_path == target:
                    routes = self._exact_watchers.setdefault(canonical_path, [])
                    if watcher not in routes:
                        routes.append(watcher)
            return

        prefix = f"{base}/" if base else ""
        if base and not canonical_path.startswith(prefix) and canonical_path != base:
            return

        rel = canonical_path[len(prefix):] if base else canonical_path

        if ps._prefix is not None:
            first_seg = rel.split("/", 1)[0]
            if not first_seg.startswith(f"{ps._prefix}#"):
                return

        matched = False
        for sp in ps._subpaths:
            if sp in ("*", "**"):
                matched = True
                break
            elif sp == ".":
                if canonical_path == base or rel == "":
                    matched = True
                    break
            elif sp.endswith("/*"):
                folder = sp[:-2].strip("/")
                if rel.startswith(f"{folder}/") or f"/{folder}/" in rel:
                    matched = True
                    break
            elif sp.endswith("/**"):
                folder = sp[:-3].strip("/")
                if (
                    not folder
                    or rel.startswith(f"{folder}/")
                    or f"/{folder}/" in f"/{rel}/"
                ):
                    matched = True
                    break
            else:
                if rel == sp or rel.endswith(f"/{sp}"):
                    matched = True
                    break

        if matched:
            routes = self._exact_watchers.setdefault(canonical_path, [])
            if watcher not in routes:
                routes.append(watcher)

    def _map_to_alias(self, canonical_event_path: str, base_node: StoreNode) -> str:
        if base_node._path == base_node._canonical_path:
            return canonical_event_path
        canon_base = base_node._canonical_path
        alias_base = base_node._path
        if canonical_event_path == canon_base:
            return alias_base
        prefix = f"{canon_base}/"
        if canonical_event_path.startswith(prefix):
            rel = canonical_event_path[len(prefix):]
            return f"{alias_base}/{rel}" if alias_base else rel
        return canonical_event_path

    # --- Internal Storage, Indexing & Lock-Free Dispatch ---

    def _write_canonical(
        self,
        canonical_path: str,
        value: Any,
        notify: bool = True,
        only_existing: bool = False,
    ):
        with self._lock:
            is_known = canonical_path in self._known_paths
            if only_existing and not is_known:
                return

            old_val = self._data.get(canonical_path)
            self._data[canonical_path] = value

            if not is_known:
                self._index_new_path_unlocked(canonical_path)

            has_watchers = self._has_watchers

        if notify and has_watchers:
            self._record_event(canonical_path, value, old_val)

    def _record_event(self, canonical_path: str, new_val: Any, old_val: Any):
        self._ensure_local_state()
        if not self._local.group_notify:
            return

        self._local.pending_events.append(
            (canonical_path, new_val, old_val, self._local.current_source)
        )
        if self._local.batch_stack == 0:
            self._flush_pending()

    def _flush_pending(self):
        if not getattr(self._local, "pending_events", None):
            return

        while self._local.pending_events:
            events = self._local.pending_events
            self._local.pending_events = []

            watcher_batches: Dict[Any, List[Tuple[str, Any, Any, Optional[str]]]] = {}
            watcher_order: List[Any] = []
            deleted_paths: Set[str] = set()

            with self._lock:
                if not self._has_watchers:
                    continue
                has_tree = bool(self._tree_watchers)

                for ev in events:
                    p = ev[0]
                    if ev[1] is None and p not in self._known_paths:
                        deleted_paths.add(p)

                    exact = self._exact_watchers.get(p)
                    if exact:
                        for w in exact:
                            if w not in watcher_batches:
                                watcher_batches[w] = [ev]
                                watcher_order.append(w)
                            else:
                                watcher_batches[w].append(ev)

                    if has_tree:
                        curr = p
                        while True:
                            tree = self._tree_watchers.get(curr)
                            if tree:
                                for w in tree:
                                    if w not in watcher_batches:
                                        watcher_batches[w] = [ev]
                                        watcher_order.append(w)
                                    else:
                                        watcher_batches[w].append(ev)
                            if not curr:
                                break
                            curr = curr.rsplit("/", 1)[0] if "/" in curr else ""

                # Prune dynamic pick-watcher exact bindings for deleted paths AFTER routing
                if deleted_paths and self._pick_watchers:
                    pick_set = set(self._pick_watchers)
                    for dp in deleted_paths:
                        if dp in self._exact_watchers:
                            remaining = [
                                w for w in self._exact_watchers[dp] if w not in pick_set
                            ]
                            if remaining:
                                self._exact_watchers[dp] = remaining
                            else:
                                del self._exact_watchers[dp]

            # Dispatch strictly OUTSIDE self._lock (deadlock-free lock order)
            for w in watcher_order:
                w._ingest_batch(watcher_batches[w])

    def _index_new_path_unlocked(self, path: str):
        """Must be called while holding self._lock."""
        curr = path
        added: List[str] = []

        while curr and curr not in self._known_paths:
            self._known_paths.add(curr)
            if "/" in curr:
                parent, child_key = curr.rsplit("/", 1)
            else:
                parent, child_key = "", curr

            ch_set = self._children.get(parent)
            if ch_set is None:
                ch_set = set()
                self._children[parent] = ch_set
            if child_key not in ch_set:
                ch_set.add(child_key)
                added.append(curr)
            curr = parent

        if self._pick_watchers:
            for full_p in reversed(added):
                for watcher in self._pick_watchers:
                    self._try_bind_pick_path_unlocked(watcher, full_p)

    def _register_referral(self, alias_path: str, target_path: str):
        clean_alias = alias_path.strip("/")
        clean_target = target_path.strip("/")
        if clean_alias == clean_target:
            return

        with self._lock:
            curr = clean_target
            visited = {clean_alias}
            while curr:
                if curr in visited:
                    raise ValueError(
                        f"Circular referral detected between '{alias_path}' and '{target_path}'"
                    )
                visited.add(curr)
                curr = self._referrals.get(curr)

            self._referrals[clean_alias] = clean_target
            self._index_new_path_unlocked(clean_alias)

            resolved_target = self._resolve_alias_unlocked(clean_target)
            alias_prefix = f"{clean_alias}/"
            for np, node in self._nodes.items():
                if np == clean_alias:
                    self._rebind_node_canonical_unlocked(node, resolved_target)
                elif np.startswith(alias_prefix):
                    rel = np[len(alias_prefix):]
                    self._rebind_node_canonical_unlocked(node, f"{resolved_target}/{rel}")

    def _rebind_node_canonical_unlocked(self, node: StoreNode, new_canonical: str):
        old_canonical = node._canonical_path
        if old_canonical == new_canonical:
            return
        node._canonical_path = new_canonical

        for route_dict in (self._exact_watchers, self._tree_watchers):
            if old_canonical in route_dict:
                moved = [w for w in route_dict[old_canonical] if w.base_node is node]
                for w in moved:
                    route_dict[old_canonical].remove(w)
                    route_dict.setdefault(new_canonical, []).append(w)
                if not route_dict[old_canonical]:
                    del route_dict[old_canonical]

    def _resolve_alias_unlocked(self, path: str) -> str:
        """Must be called while holding self._lock."""
        if not self._referrals or not path:
            return path
        visited = set()
        curr = path
        while True:
            matched = False
            check = curr
            while check:
                if check in self._referrals:
                    if check in visited:
                        raise ValueError(f"Circular referral detected at '{path}'")
                    visited.add(check)
                    target = self._referrals[check]
                    if check == curr:
                        curr = target
                    else:
                        curr = f"{target}/{curr[len(check) + 1:]}"
                    matched = True
                    break
                if "/" in check:
                    check = check.rsplit("/", 1)[0]
                else:
                    check = ""
            if not matched:
                return curr

    def _create_list_child(
        self, parent_node: StoreNode, prefix: Optional[str]
    ) -> StoreNode:
        canon = parent_node._canonical_path
        with self._lock:
            children = self._children.get(canon, set())
            max_idx = -1
            for k in children:
                idx = _extract_list_index(k, prefix)
                if idx > max_idx:
                    max_idx = idx
            new_key = f"{prefix}#{max_idx + 1}" if prefix else f"#{max_idx + 1}"
            new_canon = f"{canon}/{new_key}" if canon else new_key
            self._index_new_path_unlocked(new_canon)
            return parent_node.at(new_key)

    def _get_children_keys(self, canonical_path: str) -> List[str]:
        with self._lock:
            ch = self._children.get(canonical_path)
            if not ch:
                return []
            return sorted(ch, key=_natural_sort_key)

    def _remove_node_unlocked(self, node: StoreNode) -> List[Tuple[str, Any]]:
        """Must be called while holding self._lock. Returns list of (path, old_val) removed."""
        canon = node._canonical_path
        if not canon:
            removed = [(p, v) for p, v in self._data.items() if v is not None]
            self._data.clear()
            return removed

        if node._path in self._referrals:
            del self._referrals[node._path]
            return []

        prefix = f"{canon}/"
        to_delete = [
            p for p in self._known_paths if p == canon or p.startswith(prefix)
        ]

        removed_events: List[Tuple[str, Any]] = []
        for p in to_delete:
            old_val = self._data.pop(p, None)
            if old_val is not None:
                removed_events.append((p, old_val))
            self._known_paths.discard(p)
            self._children.pop(p, None)

        parent, child_key = canon.rsplit("/", 1) if "/" in canon else ("", canon)
        if parent in self._children:
            self._children[parent].discard(child_key)

        return removed_events

    def _remove_node(self, node: StoreNode) -> None:
        with self._lock:
            removed_events = self._remove_node_unlocked(node)
            has_watchers = self._has_watchers

        if has_watchers and removed_events:
            with self.group(notify=True):
                for p, old_val in removed_events:
                    self._record_event(p, None, old_val)

    def _pop_node(self, node: StoreNode, default: Any = None) -> Any:
        """Atomically reads and removes 'node' under a single lock acquisition."""
        with self._lock:
            val = self._data.get(node._canonical_path)
            result = val if val is not None else default
            removed_events = self._remove_node_unlocked(node)
            has_watchers = self._has_watchers

        if has_watchers and removed_events:
            with self.group(notify=True):
                for p, old_val in removed_events:
                    self._record_event(p, None, old_val)

        return result

    def _get_subtree_unlocked(
        self, canonical_base: str, alias_base: Optional[str] = None
    ) -> List[Tuple[str, Any]]:
        """Must be called while holding self._lock."""
        prefix = f"{canonical_base}/" if canonical_base else ""
        base_len = len(canonical_base) + 1 if canonical_base else 0

        results_map: Dict[str, Any] = {}

        if not canonical_base:
            for p, v in self._data.items():
                if v is not None:
                    results_map[p] = v
        else:
            for p, v in self._data.items():
                if v is not None and (p == canonical_base or p.startswith(prefix)):
                    rel = "" if p == canonical_base else p[base_len:]
                    results_map[rel] = v

        eff_alias = alias_base if alias_base is not None else canonical_base
        if self._referrals and eff_alias:
            alias_prefix = f"{eff_alias}/"
            for ref_alias in self._referrals:
                if ref_alias.startswith(alias_prefix):
                    rel_ref_prefix = ref_alias[len(alias_prefix):]
                    resolved_target = self._resolve_alias_unlocked(ref_alias)
                    target_prefix = f"{resolved_target}/"
                    for p, v in self._data.items():
                        if v is None:
                            continue
                        if p == resolved_target:
                            results_map[rel_ref_prefix] = v
                        elif p.startswith(target_prefix):
                            sub_k = p[len(target_prefix):]
                            results_map[f"{rel_ref_prefix}/{sub_k}"] = v

        sorted_keys = sorted(results_map.keys(), key=_natural_sort_key)
        return [(k, results_map[k]) for k in sorted_keys]

    def _get_subtree(
        self, alias_base: str, canonical_base: Optional[str] = None
    ) -> List[Tuple[str, Any]]:
        with self._lock:
            canon = (
                canonical_base
                if canonical_base is not None
                else (
                    self._resolve_alias_unlocked(alias_base)
                    if self._referrals
                    else alias_base
                )
            )
            return self._get_subtree_unlocked(canon, alias_base=alias_base)

    def dict(self, path: str = "") -> Dict[str, Any]:
        return self.at(path).dict()

    def dump(self, path: str = "") -> List[Tuple[str, Any]]:
        return self.at(path).dump()

    def dumps(self, path: str = "") -> str:
        return self.at(path).dumps()
```

## `File: TaskTonic/ttCraft/__init__.py`
```python
"""
TaskTonic Craft Package (ttCraft)
---------------------------------
This package houses production-ready, robust auxiliary modules, adapters,
and integrations (such as networking, UI bindings like PySide, and advanced timers)
that operate seamlessly alongside the TaskTonic core concurrency engine.
Components placed here are fully tested, stable, and ready for deployment
in production environments.
"""
# TaskTonic/ttCraft/__init__.py
from .ttTimerScheduled import (
    stime,
    ttTimerEveryDay,
    ttTimerEveryHour,
    ttTimerEveryMinute,
    ttTimerEveryMonth,
    ttTimerEveryWeek,
    ttTimerEveryYear,
    ttTimerScheduled,
)

__all__ = []
```

## `File: TaskTonic/ttCraft/ttTimerScheduled.py`
```python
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
```

## `File: TaskTonic/ttCraft/ttUiCatalyst.py`
```python
# TaskTonic/ttCraft/ttUiCatalyst.py
import math
import threading
import time

from ..ttCatalyst import ttCatalyst


class ttUiCatalyst(ttCatalyst):
    """
    Abstract Catalyst base class driven by a native GUI event loop (PySide6, Tkinter, etc.).
    Uses coalesced wake-ups, bounded per-frame sparkle slices, Clear-Check-Schedule idle
    transitions, and exception propagation across native GUI loop boundaries.
    """

    def _init_core(self, ledger, name, shutdown_mode, is_main):
        super()._init_core(ledger, name, shutdown_mode, is_main)

        if not self.is_main:
            raise RuntimeError(
                f"{self.__class__.__name__} must run as MainCatalyst on the main OS thread."
            )

        max_slice_ms = float(self.ledger.formula.get("tasktonic/ui/max_slice_ms", 8.0))
        self._max_slice_sec = max(0.001, max_slice_ms / 1000.0)
        self._max_sparkles_per_slice = max(
            1,
            int(self.ledger.formula.get("tasktonic/ui/max_sparkles_per_slice", 64)),
        )

        self._wake_lock = threading.Lock()
        self._wake_pending = False
        self._loop_running = False
        self._yielded_in_loop = False
        self._captured_exc = None

        self._init_ui_backend()

    # ------------------------------------------------------------------
    # Abstract hooks implemented by toolkit-specific subclasses
    # ------------------------------------------------------------------
    def _init_ui_backend(self):
        raise NotImplementedError()

    def _post_ui_wake(self):
        raise NotImplementedError()

    def _arm_ui_timer(self, delay_ms: int):
        raise NotImplementedError()

    def _cancel_ui_timer(self):
        raise NotImplementedError()

    def _run_ui_loop(self):
        raise NotImplementedError()

    def _quit_ui_loop(self):
        raise NotImplementedError()

    # ------------------------------------------------------------------
    # Thread-safe coalesced wake-up & bounded UI pump
    # ------------------------------------------------------------------
    def wake(self):
        """Coalesced thread-safe wake-up hook signaling the native GUI loop at most once."""
        should_post = False
        with self._wake_lock:
            if self._loop_running and not self._wake_pending:
                self._wake_pending = True
                should_post = True

        if should_post:
            self._post_ui_wake()

    def _has_immediate_work(self) -> bool:
        """Returns True if queued work, lifecycle flags, or an expired Drop needs pumping now."""
        if (
            self._queue
            or self._pending_fast_forwards
            or self._yield_requested
            or self._scenario_complete_flag
            or not self._sparkling
        ):
            return True

        now = self.now()
        with self._drops_lock:
            next_trigger = self.drops[0].trigger_at if self.drops else None

        if next_trigger is not None and next_trigger <= now:
            return True

        with self._lifecycle_lock:
            should_deplete = self._draining and not self._active_tonics

        if should_deplete and next_trigger is None:
            return True

        return False

    def _pump_ui_slice(self):
        """
        Executes a bounded slice of TaskTonic steps on the GUI thread, then yields back
        to the native painter (if busy) or arms the native Drop timer (if idle).
        """
        if not self._loop_running:
            return

        self._cancel_ui_timer()
        deadline = time.perf_counter() + self._max_slice_sec
        steps = 0
        status = "idle"

        try:
            while self._sparkling:
                status = self._pump_once()

                if status == "yield":
                    self._yielded_in_loop = True
                    self._quit_ui_loop()
                    return

                if status == "stop":
                    self._quit_ui_loop()
                    return

                if status == "idle":
                    break

                steps += 1
                if steps >= self._max_sparkles_per_slice or time.perf_counter() >= deadline:
                    break
        except Exception as exc:
            self._captured_exc = exc
            self._quit_ui_loop()
            return

        if not self._sparkling:
            self._quit_ui_loop()
            return

        if status == "busy":
            # Keep _wake_pending=True and yield one turn to the native GUI loop
            self._post_ui_wake()
            return

        # Clear-Check-Schedule: prevents lost wake-ups from background Catalysts
        repost = False
        with self._wake_lock:
            if self._has_immediate_work():
                repost = True
            else:
                self._wake_pending = False

        if repost:
            self._post_ui_wake()
        else:
            timeout_sec = self._get_next_drop_timeout(default_timeout=60.0)
            if timeout_sec > 0.0:
                delay_ms = max(1, math.ceil(timeout_sec * 1000.0))
            else:
                delay_ms = 0
            self._arm_ui_timer(delay_ms)

    def _execution_loop(self):
        self.thread = threading.current_thread()
        self._captured_exc = None
        self._yielded_in_loop = False

        try:
            with self._wake_lock:
                self._loop_running = True
                self._wake_pending = True

            self._post_ui_wake()
            self._run_ui_loop()
        finally:
            self._cancel_ui_timer()
            with self._wake_lock:
                self._loop_running = False
                self._wake_pending = False

            if not self._yielded_in_loop and not self._sparkling:
                self._on_loop_exit()
                if self._depleted_in_loop and not self.is_main:
                    self._emit_lifecycle("unregister")

        if self._captured_exc is not None:
            exc = self._captured_exc
            self._captured_exc = None
            raise exc
        
```

## `File: TaskTonic/ttCraft/ttPySide/__init__.py`
```python
# TaskTonic/ttCraft/ttPySide/__init__.py
from .ttPysideCatalyst import ttPysideCatalyst
from .ttPysideTonic import ttPysideTonic

__all__ = [
    "ttPysideCatalyst",
    "ttPysideTonic",
]
```

## `File: TaskTonic/ttCraft/ttPySide/ttPysideCatalyst.py`
```python
# TaskTonic/ttCraft/ttPySide/ttPysideCatalyst.py
import sys

from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QObject, QTimer
from PySide6.QtWidgets import QApplication
import shiboken6

from ..ttUiCatalyst import ttUiCatalyst


class _SparkleWakeEvent(QEvent):
    EVENT_TYPE = QEvent.Type(QEvent.registerEventType())

    def __init__(self):
        super().__init__(_SparkleWakeEvent.EVENT_TYPE)


class _QtWakeBridge(QObject):
    """Internal QObject owned by ttPysideCatalyst to receive thread-safe Qt wake events."""

    def __init__(self, catalyst: "ttPysideCatalyst"):
        super().__init__()
        self._catalyst = catalyst
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timer_timeout)

    def customEvent(self, event):
        if event.type() == _SparkleWakeEvent.EVENT_TYPE:
            event.accept()
            self._catalyst._pump_ui_slice()
        else:
            super().customEvent(event)

    def _on_timer_timeout(self):
        self._catalyst._pump_ui_slice()

    def arm_timer(self, delay_ms: int):
        if shiboken6.isValid(self._timer):
            self._timer.start(delay_ms)

    def cancel_timer(self):
        if shiboken6.isValid(self._timer) and self._timer.isActive():
            self._timer.stop()


class ttPysideCatalyst(ttUiCatalyst):
    """
    PySide6-backed MainCatalyst for TaskTonic v0.3.
    Drives TaskTonic Sparkles and Drops directly inside the Qt main event loop.
    """

    def _init_ui_backend(self):
        app_args = self.ledger.formula.get("tasktonic/ui/app_args", None)
        existing_app = QApplication.instance()
        if existing_app is not None:
            self.qt_app = existing_app
        else:
            self.qt_app = QApplication(app_args if app_args is not None else sys.argv)

        # Let TaskTonic depletion control shutdown so all teardown hooks finish cleanly
        self.qt_app.setQuitOnLastWindowClosed(False)
        self.qt_app.aboutToQuit.connect(self._on_qt_about_to_quit)

        self._qt_bridge = _QtWakeBridge(self)
        self._active_event_loop = None

    def _on_qt_about_to_quit(self):
        self.request_stop()

    def _post_ui_wake(self):
        bridge = self._qt_bridge
        if bridge is not None and shiboken6.isValid(bridge):
            QCoreApplication.postEvent(bridge, _SparkleWakeEvent())

    def _arm_ui_timer(self, delay_ms: int):
        bridge = self._qt_bridge
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.arm_timer(delay_ms)

    def _cancel_ui_timer(self):
        bridge = self._qt_bridge
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.cancel_timer()

    def _run_ui_loop(self):
        loop = QEventLoop()
        self._active_event_loop = loop
        try:
            loop.exec()
        finally:
            self._active_event_loop = None

    def _quit_ui_loop(self):
        loop = self._active_event_loop
        if loop is not None and loop.isRunning():
            loop.quit()

    def _on_loop_exit(self):
        try:
            self.qt_app.aboutToQuit.disconnect(self._on_qt_about_to_quit)
        except (RuntimeError, TypeError):
            pass

        bridge = self._qt_bridge
        self._qt_bridge = None
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.cancel_timer()
            bridge.deleteLater()

        # Flush deferred deletes so C++ widgets destroyed during teardown release cleanly
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
```

## `File: TaskTonic/ttCraft/ttPySide/ttPysideTonic.py`
```python
# TaskTonic/ttCraft/ttPySide/ttPysideTonic.py
from collections import deque
import inspect
from typing import Any, Dict, Optional, Tuple, Type

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QWidget
import shiboken6

from ...ttDistillerPlacebo import ttPlacebo
from ...ttTonic import ttTonic

_TT_BLUEPRINT_ATTR = "_tt_ui_blueprint"
_TT_BOUND_TONIC_ATTR = "_tt_ui_tonic"
_RESERVED_TONIC_KWARGS = frozenset({
    "name",
    "catalyst",
    "crucial",
    "payload",
    "owns_view",
})
_AUTO_PARENT = object()


class _QtViewEventFilter(QObject):
    """Intercepts Qt close events on a bound view and routes them to ttse__on_close_event()."""

    def __init__(self, tonic: "ttPysideTonic"):
        super().__init__()
        self._tonic = tonic

    def eventFilter(self, watched, event):
        tonic = self._tonic
        if tonic is None or watched is not tonic.view:
            return False

        if event.type() == QEvent.Type.Close:
            if tonic.life_cycle.is_in_use():
                event.ignore()
                caller_label = f"QtUI:{tonic.name}"
                with tonic.ledger.context.override_caller(caller_label):
                    tonic.ttse__on_close_event()
                return True
            return False

        return False

    def detach(self):
        self._tonic = None


class ttPysideTonic(ttTonic):
    """
    Composition-based TaskTonic base class for PySide6 views.

    Define a nested 'View' QWidget/QMainWindow subclass (or assign an external widget class
    to 'View'), place child views inside parent views via 'ChildTonic.get_view(parent, ...)',
    and bind Qt signals declaratively with 'ttqt__<signal>' or 'ttqt__<widget>__<signal>'
    (including state prefixes such as 'ttqt_idle__btn_start__clicked').
    """

    _tt_custom_prefixes = ("scoop", "ttqt")
    _tt_flavor = {
        "catalyst": "MainCatalyst",
    }

    View: Optional[Type[QWidget]] = None
    expected_view_type: Any = None
    expected_widgets: Any = None

    def __init__(
        self,
        view: Any = None,
        parent: Any = _AUTO_PARENT,
        owns_view: Optional[bool] = None,
        view_kwargs: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
        catalyst: Any = None,
        crucial: bool = False,
        payload: Any = None,
    ):
        super().__init__(
            name=name,
            catalyst=catalyst,
            crucial=crucial,
            payload=payload,
        )
        self._init_view = view
        self._init_qt_parent = parent
        self._init_view_kwargs = dict(view_kwargs) if view_kwargs else {}
        self._owns_view = owns_view

        if view is not None and not isinstance(view, type):
            self.view = view
        else:
            self.view = None

        self._qt_destroyed = False
        self._qt_connections = []
        self._qt_event_filter: Optional[_QtViewEventFilter] = None
        self._destroyed_slot = None

    # ------------------------------------------------------------------
    # Class-level View Factory & Fail-Fast Validation
    # ------------------------------------------------------------------
    @classmethod
    def get_view(
        cls,
        parent: Any = None,
        *,
        view: Any = None,
        view_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """
        Builds (or adopts an alternative) Qt widget, validates it against this Tonic's
        contract, attaches the Tonic blueprint for automatic hydration, and returns the widget.
        """
        if view is not None and not isinstance(view, type):
            widget = view
            tonic_kwargs = dict(kwargs)
        else:
            view_cls = view if view is not None else cls.View
            if view_cls is None:
                raise RuntimeError(
                    f"{cls.__name__} defines no 'View' class and no 'view' argument was provided."
                )
            v_kwargs, tonic_kwargs = cls._split_get_view_kwargs(
                view_cls,
                kwargs,
                explicit_view_kwargs=view_kwargs,
            )
            widget = cls._construct_view(view_cls, parent, v_kwargs)

        if isinstance(widget, QObject) and shiboken6.isValid(widget):
            tonic_name = tonic_kwargs.get("name")
            if tonic_name and not widget.objectName():
                widget.setObjectName(str(tonic_name))

        cls.validate_view(widget)

        if getattr(widget, _TT_BLUEPRINT_ATTR, None) is not None:
            raise RuntimeError(
                f"Widget '{widget}' already has a pending TaskTonic UI blueprint attached."
            )
        if getattr(widget, _TT_BOUND_TONIC_ATTR, None) is not None:
            raise RuntimeError(
                f"Widget '{widget}' is already bound to a TaskTonic instance."
            )

        setattr(widget, _TT_BLUEPRINT_ATTR, (cls, tonic_kwargs))
        return widget

    @classmethod
    def _split_get_view_kwargs(
        cls,
        view_cls: Type[Any],
        kwargs: Dict[str, Any],
        explicit_view_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        v_kwargs = dict(explicit_view_kwargs) if explicit_view_kwargs else {}
        t_kwargs: Dict[str, Any] = {}

        if not kwargs:
            return v_kwargs, t_kwargs

        view_params, view_has_varkw = cls._inspect_init_params(view_cls)
        tonic_params, _ = cls._inspect_init_params(cls)

        for key, val in kwargs.items():
            if key in _RESERVED_TONIC_KWARGS:
                t_kwargs[key] = val
            elif key in view_params:
                v_kwargs[key] = val
            elif key in tonic_params:
                t_kwargs[key] = val
            elif view_has_varkw:
                v_kwargs[key] = val
            else:
                t_kwargs[key] = val

        return v_kwargs, t_kwargs

    @staticmethod
    def _inspect_init_params(target_cls: Type[Any]):
        try:
            sig = inspect.signature(target_cls.__init__)
        except (TypeError, ValueError):
            return set(), False

        param_names = set()
        has_varkw = False
        for p_name, param in sig.parameters.items():
            if p_name in ("self", "parent"):
                continue
            if param.kind == inspect.Parameter.VAR_KEYWORD:
                has_varkw = True
            elif param.kind != inspect.Parameter.VAR_POSITIONAL:
                param_names.add(p_name)

        return param_names, has_varkw

    @staticmethod
    def _construct_view(view_cls: Type[Any], parent: Any, view_kwargs: Dict[str, Any]):
        if parent is None:
            try:
                sig = inspect.signature(view_cls.__init__)
                params = list(sig.parameters.values())[1:]
                accepts_parent = any(
                    p.name == "parent"
                    or p.kind in (
                        inspect.Parameter.VAR_POSITIONAL,
                        inspect.Parameter.VAR_KEYWORD,
                    )
                    for p in params
                )
                if not accepts_parent:
                    return view_cls(**view_kwargs)
            except (TypeError, ValueError):
                pass
            return view_cls(None, **view_kwargs)

        return view_cls(parent, **view_kwargs)

    @classmethod
    def _parse_qt_sparkle(cls, sparkle_name: str) -> Tuple[Optional[str], str]:
        rest = sparkle_name[6:]  # strip 'ttqt__'
        if not rest:
            raise RuntimeError(
                f"Invalid naming for sparkle '{sparkle_name}'. "
                f"Expected 'ttqt__<signal>' or 'ttqt__<widget>__<signal>'."
            )
        if "__" in rest:
            widget_name, signal_name = rest.rsplit("__", 1)
            return widget_name, signal_name
        return None, rest

    @staticmethod
    def _resolve_child_widget(root_widget: Any, widget_name: str):
        child = getattr(root_widget, widget_name, None)
        if child is not None:
            return child

        ui_holder = getattr(root_widget, "ui", None)
        if ui_holder is not None:
            child = getattr(ui_holder, widget_name, None)
            if child is not None:
                return child

        if isinstance(root_widget, QObject) and shiboken6.isValid(root_widget):
            return root_widget.findChild(QObject, widget_name)

        return None

    @staticmethod
    def _is_qt_signal(obj: Any) -> bool:
        return (
            obj is not None
            and callable(getattr(obj, "connect", None))
            and callable(getattr(obj, "disconnect", None))
        )

    @classmethod
    def validate_view(cls, widget: Any) -> None:
        """
        Fail-fast validation checking expected_view_type, expected_widgets,
        and every declared 'ttqt__' widget/signal interface.
        Override in subclasses to enforce additional custom view contracts.
        """
        if widget is None or not isinstance(widget, QObject) or not shiboken6.isValid(widget):
            raise TypeError(
                f"{cls.__name__} requires a valid PySide6 QObject/QWidget view, got {widget!r}."
            )

        if cls.expected_view_type is not None:
            if not isinstance(widget, cls.expected_view_type):
                raise TypeError(
                    f"{cls.__name__} expects view of type {cls.expected_view_type}, "
                    f"got {type(widget).__name__}."
                )

        if cls.expected_widgets:
            if isinstance(cls.expected_widgets, dict):
                for w_name, w_type in cls.expected_widgets.items():
                    found = cls._resolve_child_widget(widget, w_name)
                    if found is None:
                        raise RuntimeError(
                            f"View '{type(widget).__name__}' for '{cls.__name__}' "
                            f"is missing required child widget '{w_name}'."
                        )
                    if w_type is not None and not isinstance(found, w_type):
                        raise TypeError(
                            f"Child widget '{w_name}' on '{cls.__name__}' must be of type "
                            f"{w_type}, got {type(found).__name__}."
                        )
            else:
                for w_name in cls.expected_widgets:
                    found = cls._resolve_child_widget(widget, w_name)
                    if found is None:
                        raise RuntimeError(
                            f"View '{type(widget).__name__}' for '{cls.__name__}' "
                            f"is missing required child widget '{w_name}'."
                        )

        interfaces = getattr(cls, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("ttqt__"):
                continue

            w_name, s_name = cls._parse_qt_sparkle(sparkle_name)
            if w_name is None:
                target = widget
                target_label = type(widget).__name__
            else:
                target = cls._resolve_child_widget(widget, w_name)
                if target is None:
                    raise RuntimeError(
                        f"Widget '{w_name}' not found on view '{type(widget).__name__}' "
                        f"for '{cls.__name__}.{sparkle_name}'."
                    )
                target_label = w_name

            signal_obj = getattr(target, s_name, None)
            if not cls._is_qt_signal(signal_obj):
                raise RuntimeError(
                    f"Signal '{s_name}' not found on '{target_label}' "
                    f"for '{cls.__name__}.{sparkle_name}'."
                )

    # ------------------------------------------------------------------
    # Lifecycle, Hydration & Signal Binding (UI Thread)
    # ------------------------------------------------------------------
    def _bind_custom_prefixes(self):
        # Deferred until _ttss__startup_routine() runs on the UI Catalyst thread
        pass

    @property
    def view_alive(self) -> bool:
        """Returns True if self.view exists and its underlying C++ QObject is still valid."""
        return (
            self.view is not None
            and not self._qt_destroyed
            and shiboken6.isValid(self.view)
        )

    @staticmethod
    def tonic_of(widget: Any) -> Optional[ttTonic]:
        """Returns the TaskTonic (or ttPlacebo) instance bound to 'widget', or None."""
        if widget is None:
            return None
        return getattr(widget, _TT_BOUND_TONIC_ATTR, None)

    def activate_view(self, widget: Any) -> ttTonic:
        """
        Activates a widget prepared with 'ChildTonic.get_view(...)' dynamically during a Sparkle.
        The calling Tonic automatically becomes the 'base' in ttLedger.
        """
        existing = getattr(widget, _TT_BOUND_TONIC_ATTR, None)
        if existing is not None:
            return existing

        blueprint = getattr(widget, _TT_BLUEPRINT_ATTR, None)
        if blueprint is None:
            raise RuntimeError(
                f"Widget '{widget}' has no blueprint attached. "
                f"Create it via 'SomeTonic.get_view(...)' before calling activate_view()."
            )

        delattr(widget, _TT_BLUEPRINT_ATTR)
        child_cls, child_kwargs = blueprint
        child_tonic = child_cls(view=widget, **child_kwargs)
        setattr(widget, _TT_BOUND_TONIC_ATTR, child_tonic)
        return child_tonic

    def _resolve_auto_qt_parent(self):
        if self._init_qt_parent is not _AUTO_PARENT:
            return self._init_qt_parent

        cursor = getattr(self, "_tt_parent", None)
        while cursor is not None:
            candidate_view = getattr(cursor, "view", None)
            if isinstance(candidate_view, QWidget) and shiboken6.isValid(candidate_view):
                return candidate_view
            cursor = getattr(cursor, "_tt_parent", None)

        return None

    def _ttss__startup_routine(self):
        super()._ttss__startup_routine()

        if self.view is None:
            view_cls = self._init_view if isinstance(self._init_view, type) else self.View
            if view_cls is None:
                raise RuntimeError(
                    f"{self.__class__.__name__} has no 'View' class and received no 'view' instance."
                )
            qt_parent = self._resolve_auto_qt_parent()
            self.view = self._construct_view(view_cls, qt_parent, self._init_view_kwargs)
            if self.name and isinstance(self.view, QObject) and not self.view.objectName():
                self.view.setObjectName(str(self.name))
            if self._owns_view is None:
                self._owns_view = True
        else:
            if self._owns_view is None:
                is_top_level = (
                    isinstance(self.view, QWidget)
                    and shiboken6.isValid(self.view)
                    and self.view.parent() is None
                )
                self._owns_view = is_top_level

        self.validate_view(self.view)

        if hasattr(self.view, _TT_BLUEPRINT_ATTR):
            delattr(self.view, _TT_BLUEPRINT_ATTR)
        setattr(self.view, _TT_BOUND_TONIC_ATTR, self)

        self._install_qt_lifecycle_hooks()
        self._bind_qt_signals()
        self._hydrate_children(self.view)

    def _install_qt_lifecycle_hooks(self):
        self._qt_event_filter = _QtViewEventFilter(self)
        self.view.installEventFilter(self._qt_event_filter)

        def _on_destroyed(_obj=None):
            self._on_qt_view_destroyed()

        self._destroyed_slot = _on_destroyed
        self.view.destroyed.connect(_on_destroyed)

    def _bind_qt_signals(self):
        interfaces = getattr(self.__class__, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("ttqt__"):
                continue

            w_name, s_name = self._parse_qt_sparkle(sparkle_name)
            if w_name is None:
                target = self.view
                caller_label = f"QtUI:{self.name}"
            else:
                target = self._resolve_child_widget(self.view, w_name)
                caller_label = f"QtUI:{w_name}"

            signal_obj = getattr(target, s_name)
            tonic_wrapper = getattr(self, sparkle_name)

            def _make_slot(wrapper, label):
                def _qt_slot(*args, **kwargs):
                    if not self.life_cycle.is_in_use():
                        return
                    with self.ledger.context.override_caller(label):
                        wrapper(*args, **kwargs)
                return _qt_slot

            slot_fn = _make_slot(tonic_wrapper, caller_label)
            try:
                signal_obj.connect(slot_fn)
            except Exception as exc:
                raise RuntimeError(
                    f"[ttPySide] Failed to connect '{sparkle_name}': {exc}"
                ) from exc

            self._qt_connections.append((signal_obj, slot_fn))

    def _hydrate_children(self, root_widget: QObject):
        """
        Walks the Qt child tree and activates the direct next layer of child UI blueprints
        within this Tonic's execution scope so ttLedger mirrors the UI hierarchy automatically.
        """
        queue = deque(root_widget.children())
        while queue:
            child = queue.popleft()
            if child is self._qt_event_filter:
                continue

            if getattr(child, _TT_BLUEPRINT_ATTR, None) is not None:
                self.activate_view(child)
                # Stop descending: the newly activated child Tonic hydrates its own subtree
                continue

            if getattr(child, _TT_BOUND_TONIC_ATTR, None) is not None:
                continue

            if isinstance(child, QObject) and shiboken6.isValid(child):
                queue.extend(child.children())

    # ------------------------------------------------------------------
    # Safe Dual-Tree Teardown (TaskTonic -> Qt AND Qt -> TaskTonic)
    # ------------------------------------------------------------------
    def _disconnect_qt_events(self):
        for signal_obj, slot_fn in self._qt_connections:
            try:
                signal_obj.disconnect(slot_fn)
            except (RuntimeError, TypeError):
                pass
        self._qt_connections.clear()

    def _detach_qt_lifecycle_hooks(self):
        if self._destroyed_slot is not None and self.view_alive:
            try:
                self.view.destroyed.disconnect(self._destroyed_slot)
            except (RuntimeError, TypeError):
                pass
        self._destroyed_slot = None

        if self._qt_event_filter is not None:
            if self.view_alive:
                try:
                    self.view.removeEventFilter(self._qt_event_filter)
                except RuntimeError:
                    pass
            self._qt_event_filter.detach()
            self._qt_event_filter = None

    def _detach_child_ui_tonics(self):
        """
        Detaches still-active child ttPysideTonic widgets before deleting self.view so
        parent C++ deletion never destroys a child widget while its Tonic is still finishing.
        Ownership (_owns_view=True) transfers to each detached child Tonic to prevent leaks.
        """
        if not self.view_alive:
            return

        queue = deque(self.view.children())
        while queue:
            child = queue.popleft()
            if child is self._qt_event_filter:
                continue

            bound_tonic = getattr(child, _TT_BOUND_TONIC_ATTR, None)
            if bound_tonic is not None:
                if (
                    isinstance(bound_tonic, ttPysideTonic)
                    and not isinstance(bound_tonic, ttPlacebo)
                    and not bound_tonic.life_cycle.is_finished()
                ):
                    bound_tonic._owns_view = True
                    if isinstance(child, QWidget) and shiboken6.isValid(child):
                        child.hide()
                        child.setParent(None)
                continue

            if isinstance(child, QObject) and shiboken6.isValid(child):
                queue.extend(child.children())

    def _on_qt_view_destroyed(self):
        self._qt_destroyed = True
        self._disconnect_qt_events()
        self._destroyed_slot = None
        if self._qt_event_filter is not None:
            self._qt_event_filter.detach()
            self._qt_event_filter = None

        if self.life_cycle.is_in_use():
            self._queue_follow_up_sparkle("ttsc__finish")

    def _ttss__complete_finish(self):
        self._disconnect_qt_events()
        self._detach_qt_lifecycle_hooks()

        view_to_delete = None
        if self.view_alive:
            if getattr(self.view, _TT_BOUND_TONIC_ATTR, None) is self:
                delattr(self.view, _TT_BOUND_TONIC_ATTR)
            if self._owns_view:
                if isinstance(self.view, QWidget):
                    self.view.hide()
                self._detach_child_ui_tonics()
                view_to_delete = self.view

        super()._ttss__complete_finish()

        if view_to_delete is not None and shiboken6.isValid(view_to_delete):
            if isinstance(view_to_delete, QWidget):
                view_to_delete.close()
            view_to_delete.deleteLater()

    def ttse__on_close_event(self):
        """Default handler when the user closes the Qt window. Override to intercept."""
        self.finish()
```

## `File: TaskTonic/ttCraft/ttTkInter/__init__.py`
```python
# TaskTonic/ttCraft/ttTkInter/__init__.py
from .ttTkinterCatalyst import ttTkinterCatalyst
from .ttTkinterTonic import ttTkinterTonic

__all__ = [
    "ttTkinterCatalyst",
    "ttTkinterTonic",
]

```

## `File: TaskTonic/ttCraft/ttTkInter/ttTkinterCatalyst.py`
```python
# TaskTonic/ttCraft/ttTkInter/ttTkinterCatalyst.py
import atexit
import os
import sys
import time
import tkinter as tk

from ..ttUiCatalyst import ttUiCatalyst


def _ensure_tcl_tk_env():
    """Resolves TCL_LIBRARY / TK_LIBRARY in Windows venvs (Python 3.13 lookup bug)."""
    if sys.platform != "win32":
        return

    tcl_env = os.environ.get("TCL_LIBRARY", "")
    tk_env = os.environ.get("TK_LIBRARY", "")
    tcl_ok = bool(tcl_env) and os.path.isdir(tcl_env)
    tk_ok = bool(tk_env) and os.path.isdir(tk_env)
    if tcl_ok and tk_ok:
        return

    candidate_roots = (
        os.path.join(sys.base_prefix, "tcl"),
        os.path.join(sys.prefix, "tcl"),
    )
    for tcl_root in candidate_roots:
        if not os.path.isdir(tcl_root):
            continue

        entries = sorted(os.listdir(tcl_root))
        if not tcl_ok:
            for entry in entries:
                if entry.startswith("tcl"):
                    full = os.path.join(tcl_root, entry)
                    if os.path.isfile(os.path.join(full, "init.tcl")):
                        os.environ["TCL_LIBRARY"] = full
                        tcl_ok = True
                        break

        if not tk_ok:
            for entry in entries:
                if entry.startswith("tk"):
                    full = os.path.join(tcl_root, entry)
                    if os.path.isfile(os.path.join(full, "tk.tcl")):
                        os.environ["TK_LIBRARY"] = full
                        tk_ok = True
                        break

        if tcl_ok and tk_ok:
            return


def _create_hidden_tk_root() -> tk.Tk:
    """Creates a hidden tk.Tk() root with retry for the transient Windows Tcl init.tcl glitch."""
    _ensure_tcl_tk_env()
    last_exc = None
    for attempt in range(3):
        try:
            root = tk.Tk()
            root.withdraw()
            return root
        except tk.TclError as exc:
            last_exc = exc
            if "init.tcl" not in str(exc) or attempt == 2:
                raise
            time.sleep(0.02 * (attempt + 1))

    raise last_exc


class ttTkinterCatalyst(ttUiCatalyst):
    """
    Tkinter-backed MainCatalyst for TaskTonic v0.3.
    Reuses a single hidden tk.Tk() root per process (analogous to QApplication.instance()),
    cleans up child widgets on loop exit, and destroys the Tcl interpreter at process exit.
    """

    _shared_tk_root = None
    _atexit_registered = False

    @classmethod
    def _acquire_shared_root(cls) -> tk.Tk:
        root = cls._shared_tk_root
        if root is not None:
            try:
                if root.winfo_exists():
                    root.withdraw()
                    return root
            except tk.TclError:
                pass
            cls._shared_tk_root = None

        root = _create_hidden_tk_root()
        cls._shared_tk_root = root
        if not cls._atexit_registered:
            atexit.register(cls._destroy_shared_root)
            cls._atexit_registered = True
        return root

    @classmethod
    def _destroy_shared_root(cls):
        root = cls._shared_tk_root
        cls._shared_tk_root = None
        if root is not None:
            try:
                if root.winfo_exists():
                    root.destroy()
            except tk.TclError:
                pass

    def _init_ui_backend(self):
        self._bg_poll_ms = max(
            1,
            int(self.ledger.formula.get("tasktonic/ui/tk_poll_ms", 10)),
        )
        self._tk_root = self._acquire_shared_root()
        self._wake_after_id = None
        self._timer_after_id = None

    @property
    def tk_root(self):
        """Returns the hidden root tk.Tk instance driving the Tcl/Tk event loop."""
        return self._tk_root

    def _post_ui_wake(self):
        root = self._tk_root
        if root is None:
            return

        # Tcl/Tk is single-threaded: only call root.after() from the UI thread.
        # Background threads rely on _wake_pending + the bounded idle timer in _arm_ui_timer().
        if not self.is_current_thread():
            return

        if self._wake_after_id is not None:
            return

        try:
            self._wake_after_id = root.after(0, self._on_tk_wake)
        except tk.TclError:
            self._wake_after_id = None

    def _on_tk_wake(self):
        self._wake_after_id = None
        self._pump_ui_slice()

    def _on_tk_timer(self):
        self._timer_after_id = None
        self._pump_ui_slice()

    def _arm_ui_timer(self, delay_ms: int):
        root = self._tk_root
        if root is None:
            return

        self._cancel_ui_timer()
        with self._wake_lock:
            if self._wake_pending:
                effective_ms = 0
            else:
                effective_ms = min(delay_ms, self._bg_poll_ms)

        try:
            self._timer_after_id = root.after(effective_ms, self._on_tk_timer)
        except tk.TclError:
            self._timer_after_id = None

    def _cancel_ui_timer(self):
        root = self._tk_root
        timer_id = self._timer_after_id
        self._timer_after_id = None
        if root is not None and timer_id is not None:
            try:
                root.after_cancel(timer_id)
            except tk.TclError:
                pass

    def _cancel_ui_wake(self):
        root = self._tk_root
        wake_id = self._wake_after_id
        self._wake_after_id = None
        if root is not None and wake_id is not None:
            try:
                root.after_cancel(wake_id)
            except tk.TclError:
                pass

    def _run_ui_loop(self):
        root = self._tk_root
        if root is None:
            return
        root.mainloop()

    def _quit_ui_loop(self):
        root = self._tk_root
        if root is None:
            return
        try:
            root.quit()
        except tk.TclError:
            pass

    def _on_loop_exit(self):
        self._cancel_ui_timer()
        self._cancel_ui_wake()

        root = self._tk_root
        self._tk_root = None
        if root is not None:
            try:
                if root.winfo_exists():
                    for child in list(root.winfo_children()):
                        try:
                            child.destroy()
                        except tk.TclError:
                            pass
            except tk.TclError:
                pass
```

## `File: TaskTonic/ttCraft/ttTkInter/ttTkinterTonic.py`
```python
# TaskTonic/ttCraft/ttTkInter/ttTkinterTonic.py
from collections import deque
import inspect
import tkinter as tk
from typing import Any, Dict, Optional, Tuple, Type

from ...ttDistillerPlacebo import ttPlacebo
from ...ttTonic import ttTonic

_TT_BLUEPRINT_ATTR = "_tt_ui_blueprint"
_TT_BOUND_TONIC_ATTR = "_tt_ui_tonic"
_RESERVED_TONIC_KWARGS = frozenset({
    "name",
    "catalyst",
    "crucial",
    "payload",
    "owns_view",
})
_AUTO_PARENT = object()
_COMMAND_ALIASES = frozenset({"command", "clicked"})
_VAR_TRACE_MODES = {
    "write": "write",
    "changed": "write",
    "read": "read",
    "unset": "unset",
}


def _is_tk_alive(widget: Any) -> bool:
    if widget is None or not isinstance(widget, tk.Misc):
        return False
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:
        return False


def _to_tk_event_sequence(event_name: str) -> str:
    if event_name.startswith("virtual_"):
        virtual_name = event_name[8:]
        if not virtual_name:
            raise RuntimeError("Invalid virtual event name 'virtual_'. Expected 'virtual_<Name>'.")
        return f"<<{virtual_name}>>"
    return f"<{event_name.replace('_', '-')}>"


def _safe_unbind(widget: tk.Misc, sequence: str, funcid: str) -> None:
    """Removes only 'funcid' from 'sequence' without clearing sibling Tk bindings."""
    try:
        current = widget.bind(sequence)
        if current:
            remaining = [
                line for line in current.splitlines()
                if funcid not in line
            ]
            widget.bind(sequence, "\n".join(remaining))
        widget.deletecommand(funcid)
    except tk.TclError:
        pass


class ttTkinterTonic(ttTonic):
    """
    Composition-based TaskTonic base class for Tkinter / ttk views.

    Define a nested 'View' tk.Toplevel/ttk.Frame subclass (or assign an external widget class
    to 'View'), place child views inside parent views via 'ChildTonic.get_view(parent, ...)',
    and bind Tk callbacks/events declaratively with 'tttk__<event>' or
    'tttk__<widget>__<event>' (including state prefixes such as
    'tttk_idle__btn_start__command' or 'tttk_ready__clicked').
    """

    _tt_custom_prefixes = ("scoop", "tttk")
    _tt_flavor = {
        "catalyst": "MainCatalyst",
    }

    View: Optional[Type[tk.Misc]] = None
    expected_view_type: Any = None
    expected_widgets: Any = None

    def __init__(
        self,
        view: Any = None,
        parent: Any = _AUTO_PARENT,
        owns_view: Optional[bool] = None,
        view_kwargs: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
        catalyst: Any = None,
        crucial: bool = False,
        payload: Any = None,
    ):
        super().__init__(
            name=name,
            catalyst=catalyst,
            crucial=crucial,
            payload=payload,
        )
        self._init_view = view
        self._init_tk_parent = parent
        self._init_view_kwargs = dict(view_kwargs) if view_kwargs else {}
        self._owns_view = owns_view

        if view is not None and not isinstance(view, type):
            self.view = view
        else:
            self.view = None

        self._tk_destroyed = False
        self._tk_command_widgets = []
        self._tk_event_bindings = []
        self._tk_var_traces = []
        self._destroy_bind_id = None
        self._has_wm_protocol = False
        self._pending_view_children = set()
        self._awaiting_destroy_ancestors = []

    # ------------------------------------------------------------------
    # Class-level View Factory & Fail-Fast Validation
    # ------------------------------------------------------------------
    @classmethod
    def get_view(
        cls,
        parent: Any = None,
        *,
        view: Any = None,
        view_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """
        Builds (or adopts an alternative) Tkinter widget, validates it against this Tonic's
        contract, attaches the Tonic blueprint for automatic hydration, and returns the widget.
        """
        created_here = False
        if view is not None and not isinstance(view, type):
            widget = view
            tonic_kwargs = dict(kwargs)
        else:
            view_cls = view if view is not None else cls.View
            if view_cls is None:
                raise RuntimeError(
                    f"{cls.__name__} defines no 'View' class and no 'view' argument was provided."
                )
            v_kwargs, tonic_kwargs = cls._split_get_view_kwargs(
                view_cls,
                kwargs,
                explicit_view_kwargs=view_kwargs,
            )
            widget = cls._construct_view(view_cls, parent, v_kwargs)
            created_here = True

        try:
            cls.validate_view(widget)
        except Exception:
            if created_here and _is_tk_alive(widget):
                try:
                    widget.destroy()
                except tk.TclError:
                    pass
            raise

        if getattr(widget, _TT_BLUEPRINT_ATTR, None) is not None:
            raise RuntimeError(
                f"Widget '{widget}' already has a pending TaskTonic UI blueprint attached."
            )
        if getattr(widget, _TT_BOUND_TONIC_ATTR, None) is not None:
            raise RuntimeError(
                f"Widget '{widget}' is already bound to a TaskTonic instance."
            )

        setattr(widget, _TT_BLUEPRINT_ATTR, (cls, tonic_kwargs))
        return widget

    @classmethod
    def _split_get_view_kwargs(
        cls,
        view_cls: Type[Any],
        kwargs: Dict[str, Any],
        explicit_view_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        v_kwargs = dict(explicit_view_kwargs) if explicit_view_kwargs else {}
        t_kwargs: Dict[str, Any] = {}

        if not kwargs:
            return v_kwargs, t_kwargs

        view_params, view_has_varkw = cls._inspect_init_params(view_cls)
        tonic_params, _ = cls._inspect_init_params(cls)

        for key, val in kwargs.items():
            if key in _RESERVED_TONIC_KWARGS:
                t_kwargs[key] = val
            elif key in view_params:
                v_kwargs[key] = val
            elif key in tonic_params:
                t_kwargs[key] = val
            elif view_has_varkw:
                v_kwargs[key] = val
            else:
                t_kwargs[key] = val

        return v_kwargs, t_kwargs

    @staticmethod
    def _inspect_init_params(target_cls: Type[Any]):
        try:
            sig = inspect.signature(target_cls.__init__)
        except (TypeError, ValueError):
            return set(), False

        param_names = set()
        has_varkw = False
        for p_name, param in sig.parameters.items():
            if p_name in ("self", "master", "parent"):
                continue
            if param.kind == inspect.Parameter.VAR_KEYWORD:
                has_varkw = True
            elif param.kind != inspect.Parameter.VAR_POSITIONAL:
                param_names.add(p_name)

        return param_names, has_varkw

    @staticmethod
    def _construct_view(view_cls: Type[Any], parent: Any, view_kwargs: Dict[str, Any]):
        if parent is None:
            try:
                sig = inspect.signature(view_cls.__init__)
                params = list(sig.parameters.values())[1:]
                accepts_parent = any(
                    p.name in ("master", "parent")
                    or p.kind in (
                        inspect.Parameter.VAR_POSITIONAL,
                        inspect.Parameter.VAR_KEYWORD,
                    )
                    for p in params
                )
                if not accepts_parent:
                    return view_cls(**view_kwargs)
            except (TypeError, ValueError):
                pass
            return view_cls(None, **view_kwargs)

        return view_cls(parent, **view_kwargs)

    @classmethod
    def _parse_tk_sparkle(cls, sparkle_name: str) -> Tuple[Optional[str], str]:
        rest = sparkle_name[6:]  # strip 'tttk__'
        if not rest:
            raise RuntimeError(
                f"Invalid naming for sparkle '{sparkle_name}'. "
                f"Expected 'tttk__<event>' or 'tttk__<widget>__<event>'."
            )
        if "__" in rest:
            widget_name, event_name = rest.rsplit("__", 1)
            return widget_name, event_name
        return None, rest

    @staticmethod
    def _resolve_child_widget(root_widget: Any, widget_name: str):
        child = getattr(root_widget, widget_name, None)
        if child is not None:
            return child

        ui_holder = getattr(root_widget, "ui", None)
        if ui_holder is not None:
            child = getattr(ui_holder, widget_name, None)
            if child is not None:
                return child

        if _is_tk_alive(root_widget):
            children_map = getattr(root_widget, "children", None)
            if isinstance(children_map, dict) and widget_name in children_map:
                return children_map[widget_name]

        return None

    @classmethod
    def _validate_target_event(
        cls,
        target: Any,
        target_label: str,
        event_name: str,
        sparkle_name: str,
    ) -> None:
        if isinstance(target, tk.Variable):
            if event_name not in _VAR_TRACE_MODES:
                raise RuntimeError(
                    f"Unsupported tk.Variable event '{event_name}' on '{target_label}' "
                    f"for '{cls.__name__}.{sparkle_name}'. "
                    f"Expected one of: {sorted(_VAR_TRACE_MODES.keys())}."
                )
            return

        if not _is_tk_alive(target):
            raise RuntimeError(
                f"Target '{target_label}' for '{cls.__name__}.{sparkle_name}' "
                f"is not an active Tkinter widget."
            )

        if event_name in _COMMAND_ALIASES:
            try:
                supported_keys = target.keys()
            except tk.TclError:
                supported_keys = ()
            if "command" not in supported_keys:
                raise RuntimeError(
                    f"Widget '{target_label}' ({type(target).__name__}) does not support "
                    f"'command' for '{cls.__name__}.{sparkle_name}'."
                )
            return

        seq = _to_tk_event_sequence(event_name)
        try:
            # Query-mode bind(seq) returns "" silently in Tcl/Tk; validate via a dummy bindtag
            target.tk.call("bind", "_tt_validate_tag", seq, "break")
            target.tk.call("bind", "_tt_validate_tag", seq, "")
        except tk.TclError as exc:
            raise RuntimeError(
                f"Invalid Tkinter event '{seq}' on '{target_label}' "
                f"for '{cls.__name__}.{sparkle_name}': {exc}"
            ) from exc

    @classmethod
    def validate_view(cls, widget: Any) -> None:
        """
        Fail-fast validation checking expected_view_type, expected_widgets,
        and every declared 'tttk__' widget/event interface.
        Override in subclasses to enforce additional custom view contracts.
        """
        if not _is_tk_alive(widget):
            raise TypeError(
                f"{cls.__name__} requires an active Tkinter widget/window view, got {widget!r}."
            )

        if cls.expected_view_type is not None:
            if not isinstance(widget, cls.expected_view_type):
                raise TypeError(
                    f"{cls.__name__} expects view of type {cls.expected_view_type}, "
                    f"got {type(widget).__name__}."
                )

        if cls.expected_widgets:
            if isinstance(cls.expected_widgets, dict):
                for w_name, w_type in cls.expected_widgets.items():
                    found = cls._resolve_child_widget(widget, w_name)
                    if found is None:
                        raise RuntimeError(
                            f"View '{type(widget).__name__}' for '{cls.__name__}' "
                            f"is missing required child widget '{w_name}'."
                        )
                    if w_type is not None and not isinstance(found, w_type):
                        raise TypeError(
                            f"Child widget '{w_name}' on '{cls.__name__}' must be of type "
                            f"{w_type}, got {type(found).__name__}."
                        )
            else:
                for w_name in cls.expected_widgets:
                    found = cls._resolve_child_widget(widget, w_name)
                    if found is None:
                        raise RuntimeError(
                            f"View '{type(widget).__name__}' for '{cls.__name__}' "
                            f"is missing required child widget '{w_name}'."
                        )

        interfaces = getattr(cls, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("tttk__"):
                continue

            w_name, ev_name = cls._parse_tk_sparkle(sparkle_name)
            if w_name is None:
                target = widget
                target_label = type(widget).__name__
            else:
                target = cls._resolve_child_widget(widget, w_name)
                if target is None:
                    raise RuntimeError(
                        f"Widget '{w_name}' not found on view '{type(widget).__name__}' "
                        f"for '{cls.__name__}.{sparkle_name}'."
                    )
                target_label = w_name

            cls._validate_target_event(target, target_label, ev_name, sparkle_name)

    # ------------------------------------------------------------------
    # Lifecycle, Hydration & Event Binding (UI Thread)
    # ------------------------------------------------------------------
    def _bind_custom_prefixes(self):
        # Deferred until _ttss__startup_routine() runs on the UI Catalyst thread
        pass

    @property
    def view_alive(self) -> bool:
        """Returns True if self.view exists and its underlying Tcl/Tk widget is still valid."""
        return not self._tk_destroyed and _is_tk_alive(self.view)

    @staticmethod
    def tonic_of(widget: Any) -> Optional[ttTonic]:
        """Returns the TaskTonic (or ttPlacebo) instance bound to 'widget', or None."""
        if widget is None:
            return None
        return getattr(widget, _TT_BOUND_TONIC_ATTR, None)

    def request_close(self) -> None:
        """Routes a programmatic close request through the same close guard as WM_DELETE_WINDOW."""
        if self.life_cycle.is_in_use():
            caller_label = f"TkUI:{self.name}"
            with self.ledger.context.override_caller(caller_label):
                self.ttse__on_close_event()

    def activate_view(self, widget: Any) -> ttTonic:
        """
        Activates a widget prepared with 'ChildTonic.get_view(...)' dynamically during a Sparkle.
        The calling Tonic automatically becomes the 'base' in ttLedger.
        """
        existing = getattr(widget, _TT_BOUND_TONIC_ATTR, None)
        if existing is not None:
            return existing

        blueprint = getattr(widget, _TT_BLUEPRINT_ATTR, None)
        if blueprint is None:
            raise RuntimeError(
                f"Widget '{widget}' has no blueprint attached. "
                f"Create it via 'SomeTonic.get_view(...)' before calling activate_view()."
            )

        delattr(widget, _TT_BLUEPRINT_ATTR)
        child_cls, child_kwargs = blueprint
        child_tonic = child_cls(view=widget, **child_kwargs)
        setattr(widget, _TT_BOUND_TONIC_ATTR, child_tonic)
        return child_tonic

    def _resolve_auto_tk_parent(self):
        if self._init_tk_parent is not _AUTO_PARENT:
            return self._init_tk_parent

        cursor = getattr(self, "_tt_parent", None)
        while cursor is not None:
            candidate_view = getattr(cursor, "view", None)
            if _is_tk_alive(candidate_view):
                return candidate_view
            cursor = getattr(cursor, "_tt_parent", None)

        return getattr(self.catalyst, "tk_root", None)

    def _ttss__startup_routine(self):
        super()._ttss__startup_routine()

        if self.view is None:
            view_cls = self._init_view if isinstance(self._init_view, type) else self.View
            if view_cls is None:
                raise RuntimeError(
                    f"{self.__class__.__name__} has no 'View' class and received no 'view' instance."
                )
            tk_parent = self._resolve_auto_tk_parent()
            self.view = self._construct_view(view_cls, tk_parent, self._init_view_kwargs)
            if self._owns_view is None:
                self._owns_view = True
        else:
            if self._owns_view is None:
                tk_root = getattr(self.catalyst, "tk_root", None)
                is_top_level = isinstance(self.view, tk.Toplevel) or (
                    tk_root is not None and getattr(self.view, "master", None) is tk_root
                )
                self._owns_view = is_top_level

        self.validate_view(self.view)

        if hasattr(self.view, _TT_BLUEPRINT_ATTR):
            delattr(self.view, _TT_BLUEPRINT_ATTR)
        setattr(self.view, _TT_BOUND_TONIC_ATTR, self)

        self._install_tk_lifecycle_hooks()
        self._bind_tk_events()
        self._hydrate_children(self.view)

    def _install_tk_lifecycle_hooks(self):
        if isinstance(self.view, tk.Wm):
            self.view.protocol("WM_DELETE_WINDOW", self._on_wm_delete_window)
            self._has_wm_protocol = True

        def _on_destroy(event):
            if event.widget is self.view:
                self._on_tk_view_destroyed()

        self._destroy_bind_id = self.view.bind("<Destroy>", _on_destroy, add="+")

    def _on_wm_delete_window(self):
        self.request_close()

    def _bind_tk_events(self):
        interfaces = getattr(self.__class__, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("tttk__"):
                continue

            w_name, ev_name = self._parse_tk_sparkle(sparkle_name)
            if w_name is None:
                target = self.view
                caller_label = f"TkUI:{self.name}"
            else:
                target = self._resolve_child_widget(self.view, w_name)
                caller_label = f"TkUI:{w_name}"

            tonic_wrapper = getattr(self, sparkle_name)

            if isinstance(target, tk.Variable):
                mode = _VAR_TRACE_MODES[ev_name]

                def _make_var_cb(var_obj, wrapper, label):
                    def _var_slot(*_trace_args):
                        if not self.life_cycle.is_in_use():
                            return
                        try:
                            val = var_obj.get()
                        except tk.TclError:
                            return
                        with self.ledger.context.override_caller(label):
                            wrapper(val)
                    return _var_slot

                cb = _make_var_cb(target, tonic_wrapper, caller_label)
                trace_id = target.trace_add(mode, cb)
                self._tk_var_traces.append((target, mode, trace_id))
                continue

            if ev_name in _COMMAND_ALIASES:
                def _make_cmd_cb(wrapper, label):
                    def _cmd_slot(*args, **kwargs):
                        if not self.life_cycle.is_in_use():
                            return
                        with self.ledger.context.override_caller(label):
                            wrapper(*args, **kwargs)
                    return _cmd_slot

                cb = _make_cmd_cb(tonic_wrapper, caller_label)
                target.configure(command=cb)
                self._tk_command_widgets.append(target)
                continue

            seq = _to_tk_event_sequence(ev_name)

            def _make_event_cb(wrapper, label):
                def _ev_slot(event):
                    if not self.life_cycle.is_in_use():
                        return
                    with self.ledger.context.override_caller(label):
                        wrapper(event)
                return _ev_slot

            cb = _make_event_cb(tonic_wrapper, caller_label)
            funcid = target.bind(seq, cb, add="+")
            self._tk_event_bindings.append((target, seq, funcid))

    def _hydrate_children(self, root_widget: tk.Misc):
        """
        Walks the Tkinter child tree and activates the direct next layer of child UI blueprints
        within this Tonic's execution scope so ttLedger mirrors the UI hierarchy automatically.
        """
        if not _is_tk_alive(root_widget):
            return

        queue = deque(root_widget.winfo_children())
        while queue:
            child = queue.popleft()
            if getattr(child, _TT_BLUEPRINT_ATTR, None) is not None:
                self.activate_view(child)
                continue

            if getattr(child, _TT_BOUND_TONIC_ATTR, None) is not None:
                continue

            if _is_tk_alive(child):
                queue.extend(child.winfo_children())

    # ------------------------------------------------------------------
    # Safe Dual-Tree Teardown (Deferred Parent Destroy + External Destroy)
    # ------------------------------------------------------------------
    def _disconnect_tk_events(self):
        for widget in self._tk_command_widgets:
            if _is_tk_alive(widget):
                try:
                    widget.configure(command="")
                except tk.TclError:
                    pass
        self._tk_command_widgets.clear()

        for widget, seq, funcid in self._tk_event_bindings:
            if _is_tk_alive(widget):
                _safe_unbind(widget, seq, funcid)
        self._tk_event_bindings.clear()

        for var_obj, mode, trace_id in self._tk_var_traces:
            try:
                var_obj.trace_remove(mode, trace_id)
            except tk.TclError:
                pass
        self._tk_var_traces.clear()

    def _detach_tk_lifecycle_hooks(self):
        if self._has_wm_protocol and self.view_alive and isinstance(self.view, tk.Wm):
            try:
                self.view.protocol("WM_DELETE_WINDOW", "")
            except tk.TclError:
                pass
        self._has_wm_protocol = False

        if self._destroy_bind_id is not None and self.view_alive:
            _safe_unbind(self.view, "<Destroy>", self._destroy_bind_id)
        self._destroy_bind_id = None

    def _collect_active_descendant_ui_tonics(self):
        """Finds all still-active ttTkinterTonic descendants hosted inside self.view."""
        active = []
        if not self.view_alive:
            return active

        queue = deque(self.view.winfo_children())
        while queue:
            child = queue.popleft()
            bound_tonic = getattr(child, _TT_BOUND_TONIC_ATTR, None)
            if (
                isinstance(bound_tonic, ttTkinterTonic)
                and not isinstance(bound_tonic, ttPlacebo)
                and not bound_tonic.life_cycle.is_finished()
            ):
                active.append(bound_tonic)

            if _is_tk_alive(child):
                queue.extend(child.winfo_children())

        return active

    def _hide_owned_view(self):
        if not self.view_alive:
            return
        try:
            if isinstance(self.view, tk.Wm):
                self.view.withdraw()
            else:
                mgr = self.view.winfo_manager()
                if mgr == "pack":
                    self.view.pack_forget()
                elif mgr == "grid":
                    self.view.grid_forget()
                elif mgr == "place":
                    self.view.place_forget()
        except tk.TclError:
            pass

    def _destroy_owned_view(self):
        if not self.view_alive:
            return
        try:
            self.view.destroy()
        except tk.TclError:
            pass
        self._tk_destroyed = True

    def _on_descendant_ui_finished(self, child_tonic: "ttTkinterTonic"):
        self._pending_view_children.discard(child_tonic)
        if not self._pending_view_children and self._owns_view:
            self._destroy_owned_view()

    def _on_tk_view_destroyed(self):
        self._tk_destroyed = True
        self._destroy_bind_id = None
        self._has_wm_protocol = False
        self._tk_command_widgets.clear()
        self._tk_event_bindings.clear()

        for var_obj, mode, trace_id in self._tk_var_traces:
            try:
                var_obj.trace_remove(mode, trace_id)
            except tk.TclError:
                pass
        self._tk_var_traces.clear()

        if self.life_cycle.is_in_use():
            self._queue_follow_up_sparkle("ttsc__finish")

    def _ttss__complete_finish(self):
        self._disconnect_tk_events()
        self._detach_tk_lifecycle_hooks()

        destroy_now = False
        if self.view_alive:
            if getattr(self.view, _TT_BOUND_TONIC_ATTR, None) is self:
                delattr(self.view, _TT_BOUND_TONIC_ATTR)

            if self._owns_view:
                self._hide_owned_view()
                active_children = self._collect_active_descendant_ui_tonics()
                if active_children:
                    # Tcl/Tk cannot reparent widgets: defer parent destroy until children finish
                    self._pending_view_children = set(active_children)
                    for child in active_children:
                        child._awaiting_destroy_ancestors.append(self)
                else:
                    destroy_now = True

        super()._ttss__complete_finish()

        if destroy_now:
            self._destroy_owned_view()

        ancestors = list(self._awaiting_destroy_ancestors)
        self._awaiting_destroy_ancestors.clear()
        for ancestor in ancestors:
            ancestor._on_descendant_ui_finished(self)

    def ttse__on_close_event(self):
        """Default handler when WM_DELETE_WINDOW fires. Override (even per state) to intercept."""
        self.finish()

```

## `File: TaskTonic/ttLab/__init__.py`
```python
"""
TaskTonic Lab Package (ttLab)
-----------------------------
This package serves as the experimental sandbox for TaskTonic. It contains
prototypes, bleeding-edge features, and exploratory modules that are currently
undergoing development, testing, and real-world validation. Components in
this namespace may evolve or graduate to the craft package once finalized.
"""

__all__ = []
```

