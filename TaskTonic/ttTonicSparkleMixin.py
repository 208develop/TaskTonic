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

        if self.catalyst and self.ledger.context.get_catalyst() is not self.catalyst:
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