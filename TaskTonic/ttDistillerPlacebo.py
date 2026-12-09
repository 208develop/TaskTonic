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