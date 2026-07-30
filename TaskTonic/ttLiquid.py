import enum
import time
import functools
from .ttSparkleStack import ttSparkleStack

class ttLC(enum.IntEnum):
    _init = 0
    NEW = 1
    CREATE = 2
    _end_init = 99
    _active = 100
    STATIC = 101
    SPARKLING = 102
    _end_active = 199
    _finish = 200
    FNS_CHECK = 201
    FNS_MUST = 202
    FNS_FINISHING = 203
    FNS_WAIT_FOR_DEPENDING = 204
    _end_finish = 299
    _completed = 300
    COMPLETED = 301
    DETACHED = 302


    def isinit(self):
        return ttLC._init <= self <= ttLC._end_init

    def isactive(self):
        return ttLC._active <= self <= ttLC._end_active

    def isfinishing(self):
        return ttLC._finish <= self <= ttLC._end_finish

    def iscompleted(self):
        return self >= ttLC._completed

    def iseol(self):
        return self >= ttLC._finish


class __ttLiquidMeta(type):
    """
    Minimal metaclass to wrap __init__ BEFORE PySide/Shiboken locks the class definition.
    This guarantees compatibility with C++ bindings while enabling TaskTonic routing.
    """

    def __new__(mcs, name, bases, attrs):
        original_init = attrs.get('__init__')

        if original_init:
            @functools.wraps(original_init)
            def wrapped_init(self, *args, **kwargs):
                self._tt_route_init(original_init, *args, **kwargs)

            # Explicitly set __wrapped__ to guarantee PySide/Shiboken compatibility
            wrapped_init.__wrapped__ = original_init
            attrs['__init__'] = wrapped_init

        return super().__new__(mcs, name, bases, attrs)



class ttLiquid(metaclass=__ttLiquidMeta):
    """
    A base class for all active components within the TaskTonic framework.

    Each 'Liquid' represents a distinct, addressable entity with its own
    lifecycle, context (parent), and subjects (children). It automatically
    registers itself with the central ttLedger upon creation to receive a unique ID.
    """

# -- LIFECYCLE CREATION -------------------------------------------------------------------------------

    def __new__(cls, *args, **kwargs):
        """
        Intercepts creation to handle singleton (service) logic.
        """
        from .ttLedger import ttLedger
        ledger = ttLedger()

        service_name = getattr(cls, '_tt_is_service', None)
        forced_name = getattr(cls, '_tt_force_name', None)
        is_service = service_name is not None and service_name

        if isinstance(forced_name, str):
            if isinstance(service_name, str):
                raise RuntimeError(f'Conflict: _tt_force_name {forced_name} given when _tt_is_service = {service_name}')
            name = forced_name
        else:
            name = kwargs.get('name', None)

        if is_service:
            if isinstance(service_name, str):
                if name:
                    raise RuntimeError(f'Conflict: name {name} given when _tt_is_service = {service_name}')
                name = service_name
            elif isinstance(service_name, bool):
                if name is None:
                    raise RuntimeError('Name must contain service name when _tt_is_service == True')
            else:
                raise RuntimeError(f'Invalid _tt_is_service value: {service_name}')

            liquid = ledger.get_tonic_by_name(name)
            if isinstance(liquid, ttLiquid): return liquid

        # new liquid
        liquid = super().__new__(cls)
        liquid.id = None
        liquid.name = name
        return liquid

    def _tt_route_init(self, original_init, *args, **kwargs):
        """
        Acts as the pre-init router using an explicit state machine.

        Understanding the Python Call Stack & MRO Interruption:
        Due to Python's synchronous execution and Method Resolution Order (MRO),
        an 'original_init' is paused (not finished) the moment it calls
        'super().__init__()'. This results in nested, recursive entries into
        this router for every parent class in the chain.

        To prevent external C++ bindings (like PySide) from accidentally
        re-triggering an already paused or completed init during this complex
        nested chain, we track all unique executions in the '_tt_executed_inits' set.

        States:
        NEW (uninitialized)
        CREATE (bootstrap and __init__ chain running)
        STATIC (the static liquid is ready for use)
        """
        sp_stck = ttSparkleStack()

        if not hasattr(self, 'life_cycle'):
            self.life_cycle = ttLC.NEW

        if self.life_cycle == ttLC.NEW:
            self.life_cycle = ttLC.CREATE
            self._bootstrap(sp_stck, *args, **kwargs)

            # start __init__ chain
            sp_stck.push(self, '__init__')
            self.log(lifecycle={
                'phase': 'creation',
                'id': self.id,
                'name': self.name,
                'base': self.base.id if self.base else -1,
                'type': self.__class__.__name__,
            })

            # for checking super().__init__ chain at parameter changes
            self._init_kwargs_check = {
                'name': kwargs.get('name', None),
                'log_mode': kwargs.get('log_mode', None)
            }

            # Prevent double execution of any init in the chain
            self._tt_executed_inits = {original_init}
            original_init(self, *args, **kwargs)

            # Clean up immediately after the chain resolves
            del self._tt_executed_inits
            del self._init_kwargs_check

            self._tt_post_init_action()
            sp_stck.pop()
            self.log(close_log=True)

            self.life_cycle = ttLC.STATIC
            self._tt_handle_existing_service(sp_stck, *args, **kwargs)
            return

        elif self.life_cycle.isinit():
            # Safeguard: if this specific init was already executed in this chain, skip it
            if original_init in getattr(self, '_tt_executed_inits', set()): return
            self._tt_executed_inits.add(original_init)

            for key in self._init_kwargs_check.keys():
                if key in kwargs and self._init_kwargs_check[key] != kwargs[key]:
                    raise RuntimeError(
                        f"Conflict: Cannot dynamically alter {key} to '{kwargs[key]}' via super(). "
                        f"Use _tt_force_{key}' or pass '{key}' during instantiation."
                    )

            original_init(self, *args, **kwargs)
            return

        elif self.life_cycle.isactive():
            self._tt_handle_existing_service(sp_stck, *args, **kwargs)
            return

    def _tt_handle_existing_service(self, sp_stck, *args, **kwargs):
        """
        Handles the logic when an existing singleton is requested again.
        """
        if not hasattr(self, 'servicing_bases'): return

        base = sp_stck.get_tonic()
        if base is not None:
            base._tt_add_infusion(self)

            if base not in self.servicing_bases:
                self.servicing_bases.append(base)

            sp_stck.push(self, '__init_sb__')
            self.log(lifecycle={
                'phase': 'service_added',
                'id': self.id,
                'name': self.name,
                'base': self.base.id if self.base else -1,
                'type': self.__class__.__name__,
            })

            self._tt_init_service_base(base, *args, **kwargs)
            sp_stck.pop()
            self.log(close_log=True)

    def _bootstrap(self, sp_stck, *args, **kwargs):
        """
        Setup logic creating all TaskTonic environment parameters.
        """
        from .ttLedger import ttLedger
        ledger = ttLedger()
        cls = self.__class__

        calling_liquid = sp_stck.get_tonic()

        is_base_liquid = getattr(cls, '_tt_base_liquid', False)
        is_service = getattr(cls, '_tt_is_service', None) is not None


        # Check if __new__ was bypassed (e.g., due to C++ metaclass mixing like PySide6)
        if not hasattr(self, 'id'):
            if is_service:
                raise RuntimeError('Probable metaclass problem: services not allowed when metaclass mixing')
            # Fallback initialization for bypassed __new__
            self.id = None
            self.name = kwargs.get('name', None)

        # check on double bootstrap execution
        if self.id is not None: return

        # NOTE: self.id=None and self.name=name//None are set in __new__ !


        base = None if is_base_liquid or is_service else calling_liquid

        self.ledger = ledger

        if self.name: self.id = ledger.check_reservation(self.name) # check if reservation for this name
        if self.id is None: self.id = ledger.make_reservation() # make reservation if no name and no resevation
        if self.name is None: self.name = f'{self.id:02d}.{cls.__name__}' # make name if no name

        self.base = base
        if is_service: self.servicing_bases = []

        self.infusions = []

        ledger.register(self, reservation=self.id)

        if base: base._tt_add_infusion(self)
        elif calling_liquid: calling_liquid._tt_add_infusion(self)

        inherited_deps = getattr(calling_liquid, '_tt_depending_services', set())
        if inherited_deps or is_service:
            self._tt_depending_services = inherited_deps.copy()
            if is_service:
                self._tt_depending_services.add(self.name)

        # init sparkles if tonic
        if hasattr(self, '_tt_sparkle_init'): self._tt_sparkle_init()

        # setup logger
        log_formula = self.ledger.formula.at('tasktonic/log')
        self._logger = None
        self._log_mode = None
        self._log = None
        log_to = log_formula.get('to', 'off')

        from .ttLogger import ttLogService, ttLog

        if getattr(self, '_tt_force_stealth_logging', False) or log_to == 'off':
            self.set_log_mode(ttLog.STEALTH)
        else:
            log_mode = getattr(self, '_tt_force_log_mode', kwargs.get('log_mode', None))
            if log_mode is None:
                if self.base and self.base._log_mode:
                    log_mode = self.base._log_mode
                elif self.ledger.formula:
                    log_mode = log_formula.get('default', ttLog.STEALTH)
                else:
                    log_mode = ttLog.STEALTH

            self.set_log_mode(log_mode)

            if log_mode != ttLog.STEALTH:
                self._logger = ttLogService()

    def __init__(self, *args, name=None, log_mode=None, **kwargs):
        """
        Initializes a new ttLiquid instance.
        """
        pass

    def __str__(self):
        if self.life_cycle.iseol():
            return f'<ID[{self.id:02d}]EOL {self.__class__.__name__} {self.name}>'
        base_id = self.base.id if self.base else -1
        return f'<ID[{self.id:02d}]B[{base_id:02d}] {self.__class__.__name__} {self.name}>'

    def __repr__(self):
        return self.__str__()

    def __deepcopy__(self, memodict=None):
        if memodict is None:
            memodict = {}
        return self

    def _tt_post_init_action(self):
        """
        A post-initialization hook called by the router.
        """
        pass

    def _tt_init_service_base(self, base, *args, **kwargs):
        """
        A hook called by the router *every time* a service is accessed.
        """
        pass

    def _tt_add_infusion(self, infusion):
        if infusion in self.infusions:
            return
        self.infusions.append(infusion)

    # -- LIFECYCLE FINISH ------------------------------------------------------------------------------
    '''
    Lifecycle finsh routines.
    Note Liquid is a static object, so finish() is static.
    However at some points sparkle names are used, static on a Liquid, Sparkling at a Tonic
    '''

    def finish(self):
        """
        Finishes Liquid.

        ( Static finish in one cycle )
        """
        if not self.life_cycle.isactive(): return

        self.life_cycle = ttLC.FNS_CHECK
        self._finish_infusions()

    def _finish_infusions(self):
        if self.infusions:
            for infusion in self.infusions.copy():
                infusion.finish()
            self.life_cycle = ttLC.FNS_WAIT_FOR_DEPENDING
        else:
            self.life_cycle = ttLC.FNS_FINISHING
            self._ttss__complete()

    def _ttss__on_infusion_completed(self, infusion):
        if infusion in self.infusions:
            self.infusions.remove(infusion)

        if not self.infusions:
            if self.life_cycle.isfinishing():
                self.life_cycle = ttLC.FNS_FINISHING
                self._ttss__complete()
            else: #finish the liquid if al infusions stopped
                self.finish()

    def _ttss__complete(self):
        if self.base:
            sp_stck = ttSparkleStack()
            sp_stck.push(self, 'expired')
            self.base._ttss__on_infusion_completed(self)
            sp_stck.pop()

        self._completion()

    def _completion(self):


        self.log(lifecycle={'phase': 'finished'})
        self.ledger.unregister(self.id)
        self.life_cycle = ttLC.COMPLETED
        self.id=-1

        # Neutralize methods dynamically using MRO, strictly limited to the TaskTonic hierarchy
        methods_to_neutralize = set()
        safe_methods = {'_clean_up', '_noop_warning'}

        # for cls in self.__class__.__mro__:
        #     # Only process classes that inherit from ttLiquid (skips PySide6/Qt and object)
        #     if not issubclass(cls, ttLiquid): continue
        #
        #     for attr_name, attr_value in cls.__dict__.items():
        #         # Target only regular methods (skip Python's internal __dunder__ methods)
        #         if callable(attr_value) and not attr_name.startswith('__') and attr_name not in safe_methods:
        #             methods_to_neutralize.add(attr_name)

        if hasattr(self, '_sparkles'):
            methods_to_neutralize = set(self._sparkles)

        # Neutralize all discovered TaskTonic methods on the instance level
        for method_name in methods_to_neutralize:
            setattr(self, method_name, self._noop_warning(method_name))

    def _noop_warning(self, method_name):
        """Factory method to create a localized no-op that retains warning capabilities."""

        def noop_warning(*args, **kwargs):
            from .ttSparkleStack import ttSparkleStack
            sp_stck = ttSparkleStack()
            calling = sp_stck.get_tonic()

            if calling and calling.life_cycle < ttLC._completed:
                msg = f"WARNING: {method_name} called on finished liquid {self.name}."

                if hasattr(calling, 'log'):
                    calling.log(msg)

                if hasattr(calling, 'ttse__on_system_error'):
                    calling.ttse__on_system_error(msg)

                print(f'NOOP: {msg}')

            return None

        return noop_warning

    def _clean_up(self):
        """ Called from the ledger cleanup"""
        # Clear Liquid, and replace with fallback checker ttFinishedLiquid
        self.life_cycle = ttLC.DETACHED
        self.id = -1

        # Create a static list of keys to remove to prevent dictionary iteration errors
        # Keep critical state parameters intact
        keys_to_remove = [
            k for k in self.__dict__.keys()
            if not callable(self.__dict__[k]) and k not in ('life_cycle', 'id', 'name')
        ]
        # Purge the memory safely
        for key in keys_to_remove:
            self.__dict__.pop(key, None)

    # fallback for tonic finish
    def ttsc__finish(self):
        self.finish()


    # -- LOGGING ----------------------------------------------------------------------------------------------

    def log(self, line=None, flags=None, lifecycle=None,
            lane_color=None, marker=None, probe=None, close_log=False):
        """
        Adds a text line and/or (system) flags to the current log entry.
        """
        pass

    def _log_full(self, line=None, flags=None, lifecycle=None,
                  lane_color=None, marker=None, probe=None, close_log=False):
        """Internal log handler for the FULL log mode."""
        if self._log is None:
            self._log = {'id': self.id, 'start@': time.time(), 'log': []}

        if flags:
            self._log.update(flags)

        if lifecycle:
            self._log.setdefault('lifecycle', {}).update(lifecycle)

        if lane_color or marker or probe:
            meta = self._log.setdefault('meta', {})
            if lane_color:
                meta['lane_color'] = lane_color
            if marker:
                meta.setdefault('marker', []).append(marker)
            if probe:
                meta.setdefault('probe', {}).update(probe)

        if line:
            self._log['log'].append(line)

        if close_log:
            self._log['duration'] = time.time() - self._log['start@']
            self._log_push(self._log)
            self._log = None

    def _log_quiet(self, line=None, flags=None, lifecycle=None,
                   lane_color=None, marker=None, probe=None, close_log=False):
        """Internal log handler for the QUIET log mode."""
        if self._log is None:
            self._log = {'id': self.id, 'start@': time.time(), 'log': []}

        if lifecycle:
            self._log.setdefault('lifecycle', {}).update(lifecycle)

        if flags:
            self._log.update(flags)

        if lane_color or marker or probe:
            meta = self._log.setdefault('meta', {})
            if lane_color:
                meta['lane_color'] = lane_color
            if marker:
                meta.setdefault('marker', []).append(marker)
            if probe:
                meta.setdefault('probe', {}).update(probe)

        if line:
            self._log['log'].append(line)

        if close_log:
            if self._log['log'] or 'lifecycle' in self._log or 'meta' in self._log:
                self._log_push(self._log)
            self._log = None

    def _log_off(self, line=None, flags=None, lifecycle=None,
                 lane_color=None, marker=None, probe=None, close_log=False):
        """Internal log handler for the OFF log mode (lifecycle only)."""
        if lifecycle:
            if self._log is None:
                self._log = {'id': self.id, 'start@': time.time()}
            self._log.setdefault('lifecycle', {}).update(lifecycle)

        if close_log and self._log:
            self._log_push(self._log)
            self._log = None

    def _log_stealth(self, line=None, flags=None, lifecycle=None,
                     lane_color=None, marker=None, probe=None, close_log=False):
        """Internal log handler for the STEALTH log mode (does nothing)."""
        pass

    def set_log_mode(self, log_mode):
        """
        Sets the logging function for this Liquid instance.
        """
        from .ttLogger import ttLog
        log_implementations = [self._log_stealth, self._log_off, self._log_quiet, self._log_full]
        log_mode = ttLog.from_any(log_mode)
        self._log_mode = log_mode

        try:
            self.log = log_implementations[log_mode]
        except IndexError:
            raise NotImplementedError(f"Log mode '{log_mode.name}' is not implemented in ttLiquid.set_log_mode.")

    def _log_push(self, log):
        """
        Internal helper to push the completed log dictionary to the logger.
        """
        if self._logger:
            self._logger.put_log(log)

# ----------------------------------------------------------------------------------------------------------
"""
    ttFinishedLiquid
    ================
    Acts as an 'immutable shell' for liquid objects that have completed their 
    lifecycle. This class is designed to prevent dangling references and 
    memory leaks within the TaskTonic framework.

    Behavior:
    - Memory Management: Once the liquid is finished, the original object should 
      clear its internal data (big_data). This shell ensures that any residual 
      references are neutralized.
    - Fail-Fast: Any attempt to modify attributes results in an AttributeError.
    - Safe-Access: Intercepts calls to methods defined in the 'sparkles' list. 
      Instead of executing, it triggers a warning/error in the calling tonic 
      via its logging or error handlers and returns a no-op.
    - Idempotency: Always returns -1 for 'id', regardless of internal status.

    Usage:
    Replace the active object with an instance of this class as soon as the 
    lifecycle status is 'finished' to block unauthorized access to stale data.
    
"""


class ttFinishedLiquid:
    """
    Acts as an 'immutable shell' for liquid objects that have completed their
    lifecycle. Handles both pure Python objects and C++ (PySide6) objects gracefully.
    """

    @staticmethod
    def replacing(liquid):
        if liquid.__dict__.get('lock_finished_liquid', False):
            return

        if hasattr(liquid, '_log'):
            liquid.log(close_log=True)

        # secure critical parameters if present
        name = getattr(liquid, 'name', None)
        sparkles = getattr(liquid, 'sparkles', [])

        # add sparkles/methods whitelist
        sparkles.extend([
            'ttsc__finish',
            'finish',
            'log',
            '_execute_sparkle'
        ])

        # clear object
        liquid.__dict__.clear()

        # replace object (with fallback for C++/PySide6)
        try:
            liquid.__class__ = ttFinishedLiquid
        except TypeError:
            # Bind the class methods directly to this specific instance
            liquid.is_locked = ttFinishedLiquid.is_locked.__get__(liquid)
            liquid.__getattr__ = ttFinishedLiquid.__getattr__.__get__(liquid)
            liquid.__setattr__ = ttFinishedLiquid.__setattr__.__get__(liquid)
            liquid._noop = ttFinishedLiquid._noop.__get__(liquid)

        # restore critical parameters
        liquid.__dict__['id'] = -1
        liquid.__dict__['life_cycle'] = ttLC.DETACHED
        liquid.__dict__['name'] = name if name else '<finished: name not set>'
        liquid.__dict__['sparkles'] = sparkles

        # lock initialization
        liquid.__dict__['lock_finished_liquid'] = True

    def is_locked(self):
        return self.lock_finished_liquid if hasattr(self, 'lock_finished_liquid') else False

    def __getattr__(self, attr):
        if self.is_locked():
            # Check the sparkles whitelist
            if attr in self.sparkles:
                from .ttSparkleStack import ttSparkleStack
                sp_stck = ttSparkleStack()
                calling = sp_stck.get_tonic()

                if calling and calling.life_cycle < ttLC._completed:
                    if hasattr(calling, 'log'):
                        calling.log(f"WARNING: {attr} called in finished liquid {self.name}.")

                    if hasattr(calling, 'ttse__on_system_error'):
                        calling.ttse__on_system_error(f"WARNING: {attr} called in finished liquid {self.name}.")

                    print(f'NOOP: {attr}')

                return self._noop

            raise AttributeError(f"{attr} is not available in a finished liquid {self.name}.")
        else:
            return super().__getattribute__(attr)

    def __setattr__(self, name, value):
        if self.is_locked():
            raise AttributeError(f"Setting {name} is not available in a finished liquid {self.name}.")
        else:
            return super().__setattr__(name, value)

    def _noop(self, *args, **kwargs):
        pass