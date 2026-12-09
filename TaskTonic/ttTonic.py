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
