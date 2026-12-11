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
        