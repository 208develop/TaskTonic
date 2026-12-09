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