# TaskTonic Tasktonic

## `File: TaskTonic\__init__.py`
```python
from .ttLedger import ttLedger
from .ttSparkleStack import ttSparkleStack
from .ttFormula import ttFormula
from .ttLiquid import ttLiquid
from .ttTonic import ttTonic
from .ttCatalyst import ttCatalyst

from .ttLogger import ttLog
from .ttTimer import ttTimerSingleShot, ttTimerRepeat, ttTimerPausing
```

## `File: TaskTonic\ttLedger.py`
```python
from .ttSparkleStack import ttSparkleStack
from . import ttLiquid, ttTonic
from .internals.RWLock import RWLock
from .internals.Store import Store


class ttLedger:
    """A thread-safe singleton class that serves as the central registry for all ttEssence instances.

    The Ledger is the authoritative source of truth for the state of the entire
    system. It assigns unique IDs, stores records of all active essences, and
    provides methods to look up essences by ID or name.
    """
    _lock = RWLock()
    _instance = None
    _singleton_init_done = False

    class Reservation(object):
        def __init__(self, tid, name):
            self.id = tid
            self.name = name

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            with cls._lock.write_access():
                if cls._instance is None:
                    cls._instance = super().__new__(cls, *args, **kwargs)
                    cls._singleton_init_done = False
        return cls._instance

    def __init__(self):
        if self._singleton_init_done:
            return

        with self._lock.write_access():
            if self._singleton_init_done:
                return

            # O(1) Data structures for high performance ID tracking
            self.tonics = {}
            self.tonic_by_name = {}
            self.tonic_by_service = {}
            self.formula = Store()

            # ID Pool mechanics
            self._next_id = 0
            self._freed_ids = set()
            self._needs_cleaning = False  # Flag to indicate that cleanup is needed, cleanup_queue is thread-local

            # init thread data, a data structure depending on active thread.
            self._singleton_init_done = True

    def update_formula(self, formula, val=None):
        """Updates the application's formula

        :param formula: The application definition object, typically a DataShare
                        instance containing configuration.
        :type formula: str, Collection[Tuple[str, Any]] or Dict[str, Any]]
        :param val: used if formula is a string to create a key, val pair
        :type val: any, optional
        """
        self.formula.set(formula, val)

    def _get_free_id(self):
        """Returns the next available ID by either reusing a freed ID or incrementing the counter.
        Caller must hold the write lock.
        """
        if self._freed_ids:
            return self._freed_ids.pop()

        tid = self._next_id
        self._next_id += 1
        return tid

    def make_reservation(self, service_name=None):
        with self._lock.write_access():
            tid = self._get_free_id()
            self.tonics[tid] = self.Reservation(tid, service_name)

            if service_name is not None:
                self.tonic_by_name[service_name] = self.tonics[tid]

        return tid

    def check_reservation(self, reservation, raise_on_err=False):
        if isinstance(reservation, str):
            reservation = self.tonic_by_name.get(reservation, None)
            if reservation is not None and isinstance(reservation, self.Reservation):
                return reservation.id
        elif isinstance(reservation, int) and reservation >= 0:
            res_obj = self.tonics.get(reservation)
            if isinstance(res_obj, self.Reservation):
                return reservation

        if raise_on_err:
            raise RuntimeError(f'ID "{reservation}" is not a reservation')

        return None

    def register(self, liquid, reservation=None):
        """Registers a ttLiquid instance and assigns it a unique ID.

        :param liquid: The ttLiquid instance to be registered.
        :type liquid: ttLiquid

        :raises TypeError: If `liquid` is not a ttLiquid instance
        :return: The unique integer ID assigned to the liquid.
        :rtype: int
        """
        from TaskTonic.ttLiquid import ttLiquid
        if not isinstance(liquid, ttLiquid):
            raise TypeError('liquid must be of type ttLiquid')

        with self._lock.write_access():
            if reservation is not None:
                ess_id = self.check_reservation(reservation, raise_on_err=True)
            else:
                ess_id = self._get_free_id()

            self.tonics[ess_id] = liquid
            self.tonic_by_name[liquid.name] = liquid

        return ess_id

    def unregister(self, liquid):
        """Unregisters a ttLiquid instance from the ledger and queues it for cleanup.

        :param liquid: The ttLiquid instance to unregister.
        :type liquid: ttLiquid
        """
        from TaskTonic import ttLiquid
        if isinstance(liquid, (ttLiquid, self.Reservation)):
            pass
        elif isinstance(liquid, int):
            # Check bounds via dictionary get instead of length
            liquid_obj = self.tonics.get(liquid)
            if liquid == -1 or liquid_obj is None:
                raise RuntimeError(f"Id '{liquid}' not found to unregister")
            liquid = liquid_obj
        elif isinstance(liquid, str):
            liquid = self.tonic_by_name[liquid]
        else:
            raise TypeError('essence must be of type ttEssence or int or str')

        with self._lock.write_access():
            stale_obj = self.tonics.pop(liquid.id, None)

            if stale_obj is not None:
                self._needs_cleaning = True
                ttSparkleStack().ledger_cleanup_queue.append(stale_obj)
                self._freed_ids.add(liquid.id)

            self.tonic_by_name.pop(liquid.name, None)
            liquid.id = -1

    def cleanup_pending(self):
        """ Checks if cleaning is needed. """
        return bool(self._needs_cleaning)

    def do_cleanup(self):
        """Processes a single queued object for deferred cleanup to prevent blocking the execution loop.
        Compacts ID space simultaneously. Designed to be called during system idle time.
        """
        item_to_clean = None

        with self._lock.write_access():
            # 1. Grab exactly one item from the queue (FIFO)
            cleanup_queue = ttSparkleStack().ledger_cleanup_queue
            if cleanup_queue:
                item_to_clean = cleanup_queue.pop(0)

            # 2. Compact the ID space
            if not self.tonics:
                self._next_id = 0
                self._freed_ids.clear()
            else:
                max_active_id = max(self.tonics.keys())
                new_next_id = max_active_id + 1

                if self._next_id > new_next_id:
                    self._next_id = new_next_id
                    self._freed_ids = {
                        tid for tid in self._freed_ids
                        if tid < new_next_id
                    }

        # 3. Execute the potentially slow clean_up method completely outside the lock
        if item_to_clean is not None:
            if hasattr(item_to_clean, '_clean_up'):
                item_to_clean._clean_up()
        else:
            self._needs_cleaning = False


    def get_id_by_name(self, name):
        """Retrieves the ID of an liquid by its registered name.

        :param name: The name of the liquid to find.
        :type name: str
        :return: The integer ID of the liquid, or -1 if not found.
        :rtype: int
        """
        with self._lock.read_access():
            ess = self.tonic_by_name.get(name, None)
            if ess is not None:
                return ess.id
            return -1

    def get_tonic_by_name(self, name):
        """Retrieves a ttEssence instance by its registered name.

        :param name: The name of the liquid to retrieve.
        :type name: str
        :return: The ttEssence instance, or None if not found.
        :rtype: ttEssence or None
        """
        with self._lock.read_access():
            return self.tonic_by_name.get(name, None)

    def get_tonic_by_id(self, id):
        """Retrieves a ttEssence instance by its unique ID.

        :param id: The unique integer ID of the essence.
        :type id: int
        :return: The ttEssence instance, or None if not found.
        :rtype: ttEssence or None
        """
        with self._lock.read_access():
            return self.tonics.get(id, None)

    def get_service_by_name(self, service):
        """Retrieves a ttEssence instance by its service name.

        :param service: The name of the service of the essence to retrieve.
        :type service: str
        :return: The ttEssence instance, or None if not found.
        :rtype: ttEssence or None
        """
        with self._lock.read_access():
            srv = self.tonic_by_name.get(service, None)
            if srv and hasattr(srv, 'service_bases'):
                return srv
            return None

    def sdump(self):
        def sdumptonic(t, b, indent):
            s = f'\n{indent}{t.id:02d}[{t.name}] <{t.__class__.__name__}>'

            if hasattr(t, 'tonics_sparkling'):
                s += f' catalyzing:{t.tonics_sparkling} '

            if t.life_cycle.isfinishing():
                s += ' FINISHING '

            if hasattr(t, 'service_bases'):
                if t.base != b:
                    return s + ' SERVICE COPY'
                for sb in t.servicing_bases:
                    s += f'\n{indent}  sb: {sb.id:02d}[{sb.name}]'

            for i in t.infusions:
                if i.life_cycle.iscompleted():
                    s += f'\n | {indent}{i.id:02d}[{i.name}] <COMPLETED>'
                else:
                    s += sdumptonic(i, t, ' | ' + indent)
            return s


        from .ttLiquid import ttLiquid
        s = 'Ledger dump'

        # Changed from iterating list to iterating dict values
        for t in self.tonics.values():
            if isinstance(t, ttLiquid):
                if t.base is None:
                    s += sdumptonic(t, None, ' - ')
            elif isinstance(t, self.Reservation):
                s += f'\n - <RESERVATION> {t.id:02d}[{t.name}]'

        return s + '\n'

```

## `File: TaskTonic\ttTonic.py`
```python
from sys import prefix

from .ttSparkleStack import ttSparkleStack
from .ttLiquid import ttLiquid, ttLC
import re, threading, copy, queue


class _QueueGateKeeper():
    def __init__(self):
        self.startup = queue.SimpleQueue()
        self.thread_id = None
        self.catalyst_queue = None

    def put(self, item):
        if self.thread_id is None:
            self.startup.put(item)
        else:
            if threading.get_ident() == self.thread_id:
                self.catalyst_queue.put(item)
            else:
                self.startup.put(item)

    def release_catalyst_queue_for_this_thread(self, catalyst_queue):
        self.catalyst_queue = catalyst_queue
        self.thread_id = threading.get_ident()

    def drain_to_catalyst_queue(self):
        while not self.startup.empty():
            self.catalyst_queue.put(self.startup.get())

    def release(self):
        while not self.startup.empty():
            self.catalyst_queue.put(self.startup.get())
        del self.startup


class ttTonic(ttLiquid):
    """
    A robust, passive framework class for creating task-oriented objects (Tonics).

    This class automatically discovers methods (sparkles) based on naming conventions,
    handles state management, and provides a structured logging system. All sparkle
    types (ttsc, ttse, tts, _tts) are handled uniformly by placing a 'work order'
    on a queue, which is then processed by an external execution loop.
    """
    _tt_non_critical_infusion = False

    def __init__(self, name=None, log_mode=None, catalyst=None):
        """
        Initializes the Tonic instance, discovers sparkles, and calls startup methods.

        :param context: The context in which this tonic operates.
        :param name: An optional name for the tonic. Defaults to the class name.
        :param fixed_id: An optional fixed ID for the tonic.
        """
        super().__init__(name=name, log_mode=log_mode)
        self.catalyst = catalyst
        self.catalyst_queue = _QueueGateKeeper()
        self._startup_queue = self.catalyst_queue
        # Discover all sparkles and build the execution system.
        self.state = -1  # Start with no state (-1)
        self._pending_state = -1
        self._sparkle_init()

    def _tt_post_init_action(self):
        # Bind to catalyst, but do NOT swap the queue yet.
        # The _startup_queue acts as our thread-safe buffer.
        from .ttCatalyst import ttCatalyst

        if isinstance(self.catalyst, ttCatalyst):
            pass  # already set
        elif isinstance(self.catalyst, str):
            self.catalyst = self.ledger.get_tonic_by_name(self.catalyst)
        elif hasattr(self.base, 'catalyst') and self.base.catalyst is not None:
            self.catalyst = self.base.catalyst
        else:
            self.catalyst = self.ledger.get_tonic_by_name('tt_main_catalyst')

        self.log(flags={'catalyst': self.catalyst.name})
        self.catalyst._ttss__add_tonic_to_catalyst(self.id)

        super()._tt_post_init_action()

        # 1. release all sparkle calls to catalyst queue, stil keeping others catalysts away
        self._startup_queue.release_catalyst_queue_for_this_thread(self.catalyst.catalyst_queue)

        # 2. Push mandatory startup sparkles directly to the real queue via the gatekeeper.
        # This guarantees they are processed first.
        self._ttss__tonic_startup()
        self.ttse__on_start()

        if self.state > -1:
            self._ttss__init_state(self.state)
            self.state = -1

        # 3. Draining all startup sparkles to catalyst queue
        self._startup_queue.drain_to_catalyst_queue()

        # 4. Switch to the real catalyst queue.
        self.catalyst_queue = self.catalyst.catalyst_queue

        # 5. Release Gatekeeper, and drain the sparkle that came during the switch
        self._startup_queue.release()

        # 6. Cleanup
        del self._startup_queue

        if hasattr(self, '_auto_bind'):
            for auto_bind in self._auto_bind:
                prefix, sparkle, binder = auto_bind
                binder(prefix, sparkle)


    def _get_custom_prefixes(self):
            """
            Hook for syntax extension with new prefixes and the binding method to call
             for binding an event to the sparkle (ea. {'ttqt': self.qt_event_binder}).
            """
            return {}


    def _sparkle_init(self):
        """
        Performs a one-time, intensive setup to discover all sparkles, build
        the dispatch system, and create the public-facing callable methods. This
        is the core of the Tonic's introspection and setup logic.

        Called from the Essence metaclass after completion of __init__
        """

        # Prevent _sparkle_init  to runs twice
        # (e.g., due to the complex initialization order in ttPysideWidget
        # involving metaclasses and multiple inheritance).
        if getattr(self, '_sparkle_init_done', False): return
        self._sparkle_init_done = True

        sp_stck = ttSparkleStack()

        prefix_extension = self._get_custom_prefixes()
        prefixes = ['ttsc', 'ttse', 'tts', '_tts', '_ttss']
        prefixes.extend(prefix_extension.keys())
        prefix_pattern = "|".join(prefixes)

        # Define the regular expressions used to identify different sparkle types.
        # state_pattern = re.compile(f'^({prefix_pattern})_([a-zA-Z0-9_]+)__([a-zA-Z0-9_]+)$')
        # general_pattern = re.compile(f'^({prefix_pattern})__([a-zA-Z0-9_]+)$')
        general_pattern = re.compile(f'^({prefix_pattern})__(.+)$')
        state_pattern = re.compile(f'^({prefix_pattern})_(.+?)__(.+)$')

        # --- Phase 1: Discover all implementations from the class hierarchy (MRO) ---
        state_impls, generic_impls = {}, {}
        states, sparkle_names = set(), set()
        prefixes_by_cmd = {}

        # Iterate through the MRO (Method Resolution Order) in reverse to ensure
        # that methods in child classes correctly override those in parent classes.
        for cls in reversed(self.__class__.__mro__):
            if cls in (ttLiquid, object):
                continue
            for name, method in cls.__dict__.items():
                s_match = state_pattern.match(name)
                g_match = general_pattern.match(name)
                if g_match:
                    # Found a generic sparkle (e.g., 'ttsc__initialize')
                    prefix, sp_name = g_match.groups()
                    generic_impls[(prefix, sp_name)] = method
                    sparkle_names.add(sp_name)
                    prefixes_by_cmd.setdefault(sp_name, set()).add(prefix)
                elif s_match:
                    # Found a state-specific sparkle (e.g., 'ttsc_waiting__process')
                    prefix, state_name, sp_name = s_match.groups()
                    state_impls[(prefix, state_name, sp_name)] = method
                    states.add(state_name)
                    sparkle_names.add(sp_name)
                    prefixes_by_cmd.setdefault(sp_name, set()).add(prefix)


        # --- Phase 2: Build fast lookup tables for states ---
        self._state_to_index = {name: i for i, name in enumerate(sorted(list(states)))}
        self._index_to_state = sorted(list(states))
        num_states = len(self._index_to_state)

        # --- Phase 3A: Create fallback methods for state on_enter and on_exit
        if num_states:
            self._direct_execute_ttse__on_enter = self.ttse__on_enter
            self._direct_execute_ttse__on_exit = self.ttse__on_exit
        # --- Phase 3B: Create and bind all public-facing dispatcher methods ---
        sparkle_list = []
        for sp_name in sparkle_names:
            is_state_aware = any(sp_name == key[2] for key in state_impls.keys())
            for prefix in prefixes_by_cmd[sp_name]:
                interface_name = f"{prefix}__{sp_name}"
                sparkle_list.append(interface_name)

                # --- Path A: This is a state-aware command ---
                if is_state_aware:
                    # For state-aware commands, we build a list of methods, one for each state.
                    handler_list = [self._noop] * num_states
                    generic_handler = generic_impls.get((prefix, sp_name))
                    if generic_handler:
                        handler_list = [generic_handler] * num_states
                    for state_idx, state_name in enumerate(self._index_to_state):
                        state_handler = state_impls.get((prefix, state_name, sp_name))
                        if state_handler:
                            handler_list[state_idx] = state_handler

                    def create_put_state_sparkle(_list, _name):
                        # Create a state execution that will select the correct method by state from the list at
                        #  runtime and create the put_state_sparkle to put if on the queue
                        def create_executer():
                            def execute_state_sparkle(self, *args, **kwargs):
                                state_sparkle = _list[self.state]
                                self.log(flags={'state': self.state})
                                state_sparkle(self, *args, **kwargs)
                            execute_state_sparkle.__name__ = _name
                            return execute_state_sparkle

                        def put_state_sparkle(self, *args, **kwargs):
                            if threading.get_ident() != self.catalyst.thread_id:
                                args = tuple((arg if callable(arg) else copy.deepcopy(arg)) for arg in args)
                                kwargs = {key: (value if callable(value) else copy.deepcopy(value))
                                          for key, value in kwargs.items()}
                            sp_stack = ttSparkleStack()
                            self.catalyst_queue.put((self, create_executer(), args, kwargs, sp_stack.get_stack()))
                        return put_state_sparkle

                    # Bind the new put_state_sparkle function to the instance, making it a method.
                    setattr(self, interface_name, create_put_state_sparkle(handler_list, interface_name).__get__(self))

                    # Create direct-execute methods only for 'on_enter' and 'on_exit'
                    if interface_name in ['ttse__on_enter', 'ttse__on_exit']:
                        direct_method_name = f"_direct_execute_{interface_name}"

                        # This factory creates the direct execution method
                        # It needs to capture the handler_list (_list)
                        def create_direct_executor(_list, _name):
                            # This is the exact logic copied from 'execute_state_sparkle'
                            def direct_execute_method(self, *args, **kwargs):
                                state_sparkle = _list[self.state]
                                self.log(flags={'state': self.state})
                                state_sparkle(self, *args, **kwargs)
                            direct_execute_method.__name__ = _name
                            return direct_execute_method

                        # Bind the new direct method to the instance
                        setattr(self,
                                direct_method_name,
                                create_direct_executor(handler_list, interface_name).__get__(self))

                # --- Path B: This is a generic-only command ---
                else:
                    handler_method = generic_impls[(prefix, sp_name)]

                    def create_put_sparkle(_method):
                        # This put_sparkle always uses the one generic method.
                        def put_sparkle(self, *args, **kwargs):
                            if threading.get_ident() != self.catalyst.thread_id:
                                args = tuple((arg if callable(arg) else copy.deepcopy(arg)) for arg in args)
                                kwargs = {key: (value if callable(value) else copy.deepcopy(value))
                                          for key, value in kwargs.items()}
                            sp_stack = ttSparkleStack()
                            self.catalyst_queue.put((self, _method, args, kwargs, sp_stack.get_stack()))
                        return put_sparkle

                    # Bind the new put_sparkle function to the instance, making it a method.
                    setattr(self, interface_name, create_put_sparkle(handler_method).__get__(self))

            # --- Phase 4: Build fast lookup tables for sparkles ---
            self.sparkles = sorted(sparkle_list)

            # --- Phase 5: patch the _execute_sparkle function to normal mode ---
            self._execute_sparkle = self.__exec_sparkle

            # --- Phase 6: prpare for auto binding sparkles for extended syntax
            auto_bind = []
            for sparkle in self.sparkles:
                for prefix, binder in prefix_extension.items():
                    if sparkle.startswith(prefix):
                        auto_bind.append((prefix, sparkle, binder))
            if auto_bind: self._auto_bind = auto_bind

            # Log the results of the discovery process.
            self.log(lifecycle={'states': self._index_to_state, 'sparkles': self.sparkles})

    def _noop(self, *args, **kwargs):
        """A do-nothing method used as a default for unbound sparkles."""
        pass

    def to_state(self, state, force_reenter=False):
        """
        Requests a state transition. The change is handled by the _execute_sparkle
        method after the current sparkle finishes.

        :param state: The name (str) or index (int) of the target state. When target == -1, stop machine stops
        :param force_reenter: When True, forces the transition (on_exit and on_enter) even if already in the state.
        """
        if isinstance(state, str):
            to_state = self._state_to_index.get(state, None)
            if to_state is None: return
        elif isinstance(state, int) and 0 <= state < len(self._index_to_state):
            to_state = state
        elif isinstance(state, int) and state == -1:
            to_state = -1
        else:
            return

        if not force_reenter and to_state == self.state: return

        if self.life_cycle.isactive() or to_state==-1:
            if self.state >= 0:
                self.catalyst._execute_extra_sparkle(self, self._direct_execute_ttse__on_exit)
            if to_state >= 0:
                self.catalyst._execute_extra_sparkle(self, self._ttinternal_state_change_to, to_state)
                self.catalyst._execute_extra_sparkle(self, self._direct_execute_ttse__on_enter)
            else:
                self.catalyst._execute_extra_sparkle(self, self._ttinternal_state_machine_stop)
        else:
            self.state = to_state

    def reenter_current_state(self):
        """
        Forces a reentry of the current state by executing on_exit followed by on_enter.
        This is useful for resetting the internal logic of the current state.
        """
        if self.state >= 0:
            self.to_state(self.state, force_reenter=True)

    def _ttinternal_state_change_to(self, state):
        self.log(lifecycle={'phase': 'new_state', 'state': self.state, 'new_state': state})
        self.state = state

    def _ttinternal_state_machine_stop(self):
        self.log(lifecycle={'phase': 'new_state', 'state': self.state, 'new_state': None})
        self.state = -1
        pass

    def get_active_state(self):
        if self.state == -1: return '--'
        return self._index_to_state[self.state]

    def _execute_sparkle(self, sparkle_method, *args, **kwargs):
        """
        The single, central method for executing any sparkle from the queue. It
        is called by the external execution loop. It also handles logging and
        state transitions.

        This is the placeholder. On tonic startup this is replaced by __exec_sparkle, with this functionality.
        On finishing the tonic __exec_system_sparkle which only handles the system calls, and filters out user sparkles

        :param sparkle_method: The unbound method of the sparkle to execute.
        :param args: Positional arguments for the sparkle.
        :param kwargs: Keyword arguments for the sparkle.
        """
        pass

    def __exec_sparkle(self, sparkle_method, *args, **kwargs):
        """
        sparkle execution in running mode
        """
        interface_name = sparkle_method.__name__
        sp_stck = ttSparkleStack()
        self.log(flags={'sparkle': interface_name,
                        'source': f'{sp_stck.source_tonic_name}.{sp_stck.source_sparkle_name}',
                        'source_id': sp_stck.source_tonic_id,
                       },
                 )
        # Execute the user's actual sparkle code, passing self to bind it.
        sparkle_method(self, *args, **kwargs)
        self.log(close_log=True)

    def __exec_sparkle_when_finishing(self, sparkle_method, *args, **kwargs):
        """
        sparkle execution in normal mode
        """
        if self.id < 0: return  # Tonic already unregistered (probably old sparkle in queue)

        sp_stck = ttSparkleStack()
        calling_tonic = sp_stck.get_tonic()

        interface_name = sparkle_method.__name__

        if interface_name.startswith('_ttss') \
        or interface_name in [
            'ttse__on_finished', 'ttse__on_exit',
            'ttse__on_service_base_completed', '_ttinternal_state_machine_stop',
        ]\
        or calling_tonic in self.infusions:
            self.__exec_sparkle(sparkle_method, *args, **kwargs)

    def get_current_state_name(self):
        """
        Gets the name of the current state.

        :return: The name of the state (str) or "None".
        """
        if self.state == -1: return "--"
        return self._index_to_state[self.state]

    # standard tonic sparkle
    def ttse__on_start(self): pass
    def ttse__on_finished(self): pass
    def ttse__on_enter(self): pass
    def ttse__on_exit(self): pass

    def ttsc__to_state(self, state, force_reenter=False):
        """External command to safely transition to a new state via the Catalyst queue."""
        self.to_state(state, force_reenter=force_reenter)

    # --- System Lifecycle Sparkles ---
    def _ttss__tonic_startup(self):
        """System-level sparkle for internal framework setup."""
        self.life_cycle=ttLC.SPARKLING

    def _ttss__init_state(self, state):
        self.to_state(state)

    def finish(self):
        self.ttsc__finish()

    def ttsc__finish(self):
        if not self.life_cycle.isactive(): return

        calling_tonic = ttSparkleStack().source_tonic

        if hasattr(self, 'servicing_bases'):
            # service tonic
            if calling_tonic in self.servicing_bases:
                self.ttse__on_remove_service_base(calling_tonic)
                self._ttss__remove_service_base(calling_tonic)
                return

        # start finishing the tonic
        self.log(lifecycle={'phase': 'finishing'})
        self.life_cycle = ttLC.FNS_MUST
        self.ttse__on_start_finishing(calling_tonic)

    def ttse__on_start_finishing(self, calling_tonic):
        """
        Overwrite to implement your own finish procedure. Always shutdown
        with super().ttse__on_start_finish(calling_tonic or None).
        When tonic is a service, all service bases are closed.
        :param calling_tonic:
        :return:
        """
        self._execute_sparkle = self.__exec_sparkle_when_finishing  # patch the _execute_sparkle function to finish mode

        sp_stck = ttSparkleStack()
        sp_stck.push(self, 'finish')
        self._finish_infusions()
        sp_stck.pop()

        if hasattr(self, 'servicing_bases'):
            for sb in self.servicing_bases:
                sb._ttss__on_infusion_completed(self)

    def ttse__on_remove_service_base(self, base):
        """
        Event to remove service base. Inherit to add your own admin removal.
        Actual removing is done calling super()
        :param base: The service base to remove
        """
        pass

    def _ttss__remove_service_base(self, base):
        """
        system sparkle, removing service from base
        :param base: The service base to remove
        """
        if base in self.servicing_bases:
            self.servicing_bases.remove(base)
            try: getattr(base, f'ttse__on_{self.name}_completed')()
            except AttributeError: pass
            try: getattr(base, '_ttss__on_infusion_completed')(self)
            except AttributeError: pass

            # check if service has to finish
            if base == self.base:
                self.finish()
            no_real_clients = True
            for sb in self.servicing_bases:
                if hasattr(sb, '_tt_depending_services') and self.name in sb._tt_depending_services: continue
                no_real_clients = False
                break
            if no_real_clients:
                self.finish()


    def _ttss__on_infusion_completed(self, infusion):
        super()._ttss__on_infusion_completed(infusion)


    def _ttss__complete(self):
        # stop tonic
        if self.state != -1: self.to_state(-1)  # stop state machine if active
        self.ttse__on_finished()  # stop tonic (user level)
        self._ttss__on_completion()  # cleanup tonic (system level)
        # last sparkle for this tonic, when executed the fizz is gone
        self.catalyst._ttss__remove_tonic_from_catalyst(self.id)

    def _ttss__on_completion(self):
        if self.base:
            self.base._ttss__on_infusion_completed(self)
        self._completion()


    def _ttss__on_service_base_removed(self):
        """
        Smart service teardown: Checks if remaining service bases are
        actual clients, or internal 'workers/dependencies' of this service.
        """
        if not hasattr(self, 'servicing_bases'): return

        my_service_name = getattr(self.__class__, '_tt_is_service', self.name)
        no_real_clients = True

        for base in self.servicing_bases:
            if hasattr(base, '_tt_depending_services') and my_service_name in base._tt_depending_services: continue
            no_real_clients = False
            break

        if no_real_clients: self.finish()

```

## `File: TaskTonic\ttCatalyst.py`
```python
from .ttSparkleStack import ttSparkleStack
from .ttTonic import ttTonic
import queue, threading, time


class ttCatalyst(ttTonic):
    """
    The central executor in the TaskTonic framework, it makes the tonic sparkle. The catalyst itself behaves as
    and can be used as a tonic.

    Only the main catalyst (id==0) is executed from main (from the formula class). It is possible to let all the
    tonic sparkle by one catalyst. However, if a catalyst is created in the tonic chaine, it is launched in its
    own thread.

    A Catalyst is a special type of Tonic that manages the main execution queue
    (the 'catalyst_queue') and controls the lifecycle of other Tonics. It pulls
    'sparkles' from the queue and executes them for the correct tonics
    """
    _tt_force_log_mode = 'quiet'

    def __init__(self, name=None, log_mode=None, dont_start_yet=False):
        """
        Initializes the Catalyst and its master queue.

        :param name: An optional name for this Catalyst.
        :param fixed_id: An optional fixed ID for this Catalyst.
        """
        # Initialize the base ttTonic functionality. The Catalyst is also a Tonic.
        super().__init__(name=name, log_mode=log_mode)
        # The master queue that all Tonics managed by this Catalyst will use.
        self.catalyst_queue = self.new_catalyst_queue()
        self.extra_sparkles = []
        self.catalyst = self  # Tonics have to have a catalyst
        # internals
        self.sparkling = False
        self.tonics_sparkling = []
        self.thread_id = -1
        self.timers = []



        if self.id > 0 and not dont_start_yet: # id 0 (main catalyst) will be started in formula
            self.start_sparkling()

    def new_catalyst_queue(self):
        return queue.SimpleQueue()

    def start_sparkling(self):
        """
        Starts the main execution loop of the Catalyst.

        The main Catalyst (id=0) runs its loop in the main thread, blocking
        execution. Other Catalysts will start their loop in a separate thread.
        """
        if self.sparkling: return

        if self.id == 0:
            # If this is the main Catalyst, run its loop in the current thread.
            self.sparkle()
        else:
            # For other Catalysts, spawn a new background thread for the loop or wait when application is starting up
            if self.ledger.formula.get('tasktonic/project/status', 'starting') == 'starting':
                return  # dont startup jet, will be done just before main_catalyst starts sparkling
            threading.Thread(target=self.sparkle).start()

    def sparkle(self):
        """
        The main execution loop of the Catalyst.

        This method continuously pulls work orders (instance, sparkle, args, kwargs)
        from the queue and executes them. It runs until the `self.sparkling` flag
        is set to False.
        """
        self.thread_id = threading.get_ident()
        sp_stck = ttSparkleStack()
        sp_stck.catalyst = self
        self.sparkling = True

        # The loop continues as long as the Catalyst is in a sparkling state.

        while self.sparkling:
            reference = time.time()
            next_timer_expire = 0.0

            while next_timer_expire == 0.0:
                next_timer_expire = self.timers[0].check_on_expiration(reference) if self.timers else 60.0

            # Shorten the timeout if garbage collection is pending
            if self.ledger.cleanup_pending():
                next_timer_expire = min(next_timer_expire, 0.001)

            try:
                # Block until a sparkle arrives or the timer/cleanup timeout expires
                queue_item = self.catalyst_queue.get(timeout=next_timer_expire)
                instance, sparkle, args, kwargs, sp_stck.source = queue_item

                sp_name = sparkle.__name__
                sp_stck.push(instance, sp_name)
                instance._execute_sparkle(sparkle, *args, **kwargs)
                sp_stck.pop()

                sp_stck.source = (instance, sp_name)

                while self.extra_sparkles:
                    instance, sparkle, args, kwargs = self.extra_sparkles.pop(0)
                    sp_stck.push(instance, sparkle.__name__)
                    instance._execute_sparkle(sparkle, *args, **kwargs)
                    sp_stck.pop()

            except queue.Empty:
                # Timeout reached: queue is empty. Perform cleanup if it was requested.
                if self.ledger.cleanup_pending():
                    self.ledger.do_cleanup()


    def _execute_extra_sparkle(self, instance, sparkle, *args, **kwargs):
        if hasattr(sparkle, '__func__'): sparkle = sparkle.__func__ # make an unbound method (without self)
        self.extra_sparkles.append((instance, sparkle, args, kwargs))

    def _ttss__add_tonic_to_catalyst(self, tonic_id):
        """
        A system-level sparkle called by a Tonic during its initialization
        to register itself with the Catalyst.

        :param tonic_id: The Tonic id that is starting up.
        """
        if tonic_id not in self.tonics_sparkling:
            self.tonics_sparkling.append(tonic_id)

    def _ttss__remove_tonic_from_catalyst(self, tonic_id):
        """
        A system-level sparkle called by a Tonic when it has completed its
        lifecycle and is shutting down.
        """
        if tonic_id in self.tonics_sparkling:
            self.tonics_sparkling.remove(tonic_id)

        # 1. Respect the GC flag: is this Catalyst allowed to auto-finish at all?
        if not getattr(self, '_tt_auto_finish_without_infusions', True):
            return

        # 2. Are there any external tonics (guests) left on this Catalyst?
        infusion_ids = {i.id for i in self.infusions}
        infusion_ids.add(self.id)
        external_tonics = set(self.tonics_sparkling) - infusion_ids

        if external_tonics:
            return  # Guests are still running, stay alive

        # 3. Only own infusions are left. Are they all non-critical background tasks?
        # We MUST check this here. If we skip this, the Catalyst will shut down
        # as soon as the last guest leaves, killing any running critical infusions!
        for infusion in self.infusions:
            if infusion.id in self.tonics_sparkling:
                if not getattr(infusion, '_tt_non_critical_infusion', False):
                    return  # Critical infusion found, stay alive

        # 4. No guests left, and only non-critical infusions remain.
        self.finish()

    def _ttss__main_catalyst_finished(self):
        # Default: Stop when main catalyst is finished. You can override this method for other behavior
        # self.log('Finish catalyst')
        self.finish()

    def _ttss__on_completion(self):
        self.sparkling = False
        super()._ttss__on_completion()

```

## `File: TaskTonic\ttFormula.py`
```python
from .ttSparkleStack import ttSparkleStack
from .ttLedger import ttLedger
from .ttCatalyst import ttCatalyst
import time


class ttFormula():
    def __init__(self):

        # 1/ INIT, init parameters ----------------------------------------------------------------------------------
        self.ledger = ttLedger()
        sp_stck = ttSparkleStack()
        from .ttLoggers import ttLogService, ttScreenLogService, ttIpLogService
        from .ttLogger import ttLog
        self.ledger.update_formula((
            # project parameters
            ('tasktonic/project/name', 'tasktonic app'),
            ('tasktonic/project/started@', time.time()),
            ('tasktonic/project/status', 'starting'),

            # default logger is screen, quiet logging
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),

            # set log services
            ('tasktonic/log/service#', 'off'),
            ('tasktonic/log/service./service', ttLogService), # base class, without logging
            ('tasktonic/log/service#', 'screen'),
            ('tasktonic/log/service./service', ttScreenLogService),
            ('tasktonic/log/service./arguments', {}),
            ('tasktonic/log/service#', 'ip'),
            ('tasktonic/log/service./service', ttIpLogService),
            ('tasktonic/log/service./arguments', {}),
        ))

        # 2/ FORMULA, load the user formula -------------------------------------------------------------------------
        app_formula = self.creating_formula()
        if app_formula:
            self.ledger.update_formula(app_formula)

        # make id reservation for main catalyst
        self.ledger.make_reservation(service_name='tt_main_catalyst')

        # 3/ TONIC LOGGER, start the system log function if set -----------------------------------------------------
        log_formula = self.ledger.formula.at('tasktonic/log')
        self._logger = None
        self._log_mode = None
        self._log = None
        log_to = log_formula.get('to', 'off')

        if log_to != 'off':
            from .ttLogger import ttLogService, ttLog
            log_service = None
            services = log_formula.children(prefix='service')
            for service in services:
                if service.v == log_to:
                    s_kwargs = service.get('arguments', {})
                    log_service = service.get('service')(*(), **s_kwargs)  ## startup logger service
                    break
            if log_service is None:
                raise RuntimeError(f'Log to service "{log_to}" not supported.')

        # 4/ CATALYST, start the main catalyst ----------------------------------------------------------------------
        self.creating_main_catalyst()

        main_catalyst = self.ledger.get_tonic_by_name('tt_main_catalyst')
        if not isinstance(main_catalyst, ttCatalyst):
            raise RuntimeError(f'Main catalyst {main_catalyst} in formula is not a ttCatalyst instance')

        # 5/ TONICS, startup the system by creating the starting tonics ---------------------------------------------
        # sp_stck.push(self.ledger.get_tonic_by_name('tt_main_catalyst'), '__formula__')
        sp_stck.push(None, '__formula__')
        self.creating_starting_tonics()
        sp_stck.pop()


        # 6/ STARTUP, start created catalysts and them start main catalyst ------------------------------------------
        if not self.ledger.formula.get('tasktonic/testing/dont_start_catalysts', False):

            self.ledger.update_formula('tasktonic/project/status', 'start_catalysts')
            for liquid in [l for tid, l in self.ledger.tonics.items() if tid > 0]: # must be copied, because threads get started and ledger can be changed
                if isinstance(liquid, ttCatalyst):
                    liquid.start_sparkling()

            self.ledger.update_formula('tasktonic/project/status', 'main_running')
            main_catalyst.start_sparkling()
            self.ledger.update_formula('tasktonic/project/status', 'main_finished')

            # notify unfinished catalysts in ledger records
            for liquid in [l for tid, l in self.ledger.tonics.items() if tid > 0]:
                if hasattr(liquid, '_ttss__main_catalyst_finished'):
                    liquid._ttss__main_catalyst_finished()



    def creating_formula(self):
        return None

    def creating_main_catalyst(self):
        ttCatalyst(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        pass


```

## `File: TaskTonic\ttLiquid.py`
```python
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
    _tt_non_critical_infusion = True

# -- LIFECYCLE CREATION -------------------------------------------------------------------------------
    _crucial_infusions = None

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

    def tt_mark_crucial(self, infusion):
        """Marks a infusion as crucial. A finished crucial infusion will cause the liquid to finish.
        """
        if self._crucial_infusions is None:
            # Creates instance-level list only when needed
            self._crucial_infusions = [infusion]
        else:
            if infusion not in self._crucial_infusions:
                self._crucial_infusions.append(infusion)

        return infusion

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

        if self.life_cycle.isfinishing():
            # when finishing, wait till all infusions are finished as instructed
            if not self.infusions:
                self.life_cycle = ttLC.FNS_FINISHING
                self._ttss__complete()
            return

        # Check on finishing self
        # - when crucial infusion
        # - when auto finish without infusions is enabled
        #   and removed infusion is not critical
        #   and only non-critical infusions are left

        if self._crucial_infusions and infusion in self._crucial_infusions:
            self.finish()
            return

        if getattr(self, '_tt_auto_finish_without_infusions', True):
            if getattr(infusion, '_tt_non_critical_infusion', False): return
            for i in self.infusions:
                if not getattr(i, '_tt_non_critical_infusion', False): return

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

    def __getattr__(self, name):
        """
        Fallback for missing attributes. In active state, normal behavior.
        In detached state, it logs a warning and returns a DeadDrop instance for safety.
        """
        if self.__dict__.get('life_cycle') == ttLC.DETACHED:
            from .ttSparkleStack import ttSparkleStack
            sp_stck = ttSparkleStack()
            calling = sp_stck.get_tonic()
            source = f"{sp_stck.get_tonic_name()}.{sp_stck.get_sparkle_name()}"

            msg = f"WARNING: Attribute '{name}' accessed on detached liquid {self.name} from {source}."

            if calling:
                if calling.life_cycle < ttLC._completed:
                    if hasattr(calling, 'log'):
                        calling.log(msg)
                    if hasattr(calling, 'ttse__on_system_error'):
                        calling.ttse__on_system_error(msg)

            print(f'NOOP (getattr): {msg}')

            # Return an initialized instance of the black-hole object
            return _ttDeadDrop()

        # If active, raise the standard Python error for missing attributes
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")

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
    ttDeadDrop & Liquid Detachment
    ==============================
    Replaces the former 'ttFinishedLiquid' shell with a more robust and
    performant Null Object Pattern (Black-Hole Object).

    When a ttLiquid completes its lifecycle, it undergoes a '_clean_up' process.
    This process safely purges internal data from the instance's dictionary to 
    prevent memory leaks, and sets the lifecycle status to DETACHED.

    Behavior:
    - Memory Management: The original object remains, but its data is safely purged 
      from its __dict__. Critical tracking attributes like 'id' (set to -1), 'name', 
      and 'life_cycle' are retained for identification.
    - Warning Generation: If a detached liquid is accessed for reading, its native 
      __getattr__ intercepts the call, logs a warning to the calling tonic, and 
      returns a ttDeadDrop instance instead of raising an AttributeError.
    - Safe-Access (The Black-Hole): The ttDeadDrop object absorbs any subsequent 
      method calls or chained attribute lookups (e.g., detached.config.get_port() ) 
      without throwing TypeErrors or AttributeErrors. 
    - Boolean Evaluation: A ttDeadDrop instance safely evaluates to False in boolean 
      checks (e.g., 'if liquid.missing_data:').

    Usage:
    This class is instantiated and returned exclusively by ttLiquid.__getattr__ 
    when the liquid is in a DETACHED state. It should not be instantiated manually.
"""


class _ttDeadDrop:
    """
    A complete black-hole object used for finished liquids.
    It completely absorbs method calls, attribute accesses, iterations,
    and string formatting without crashing the framework.
    """

    def __getattr__(self, name):
        return self

    def __call__(self, *args, **kwargs):
        return self

    def __bool__(self):
        return False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    def __str__(self):
        return "<ttDeadDrop: Detached>"

    def __repr__(self):
        return "<ttDeadDrop: Detached>"

    def __len__(self):
        return 0

    def __iter__(self):
        # Return an empty iterator to safely bypass for-loops
        yield from []

    def __getitem__(self, key):
        return self

    def __setitem__(self, key, value):
        pass

    def __setattr__(self, name, value):
        pass

```

## `File: TaskTonic\ttTimer.py`
```python
import time, bisect, re

from .ttLiquid import ttLiquid
from .ttSparkleStack import ttSparkleStack


class ttTimer(ttLiquid):
    _tt_force_stealth_logging = True
    """
    Base implementatie of timers. Inherit when you're creating a timer class.
    BE AWARE: Never use to create an instance!!
    """
    TIMER_PATTERN = re.compile(r"(tm|tmr|timer)_|_(tm|tmr|timer)")

    def __init__(self, sparkle_back=None, marker=None, **kwargs):
        from TaskTonic.ttLogger import ttLog
        super().__init__(**kwargs)
        if self.__class__ is ttTimer:
            raise RuntimeError('ttTimer is a base class and not meant to be instantiated')
        self.expire = -1  # -1 -> timer not running

        self.catalyst = self.base.catalyst
        self.sparkle_back = sparkle_back if sparkle_back is not None else self._handle_empty_sparkle_back
        self.marker = marker


    def _handle_empty_sparkle_back(self, info):
        """
        Gets called at expiration when sparkle_back is empty. Checks for the valid callback,
         call that method and set sparkle_back for the next time.
         (this can not be done in __init__ because sparkles of the base may not be initialised yet.)
        """
        if self.name.startswith(f'{self.id:02d}.'):
            # standard named, given by TaskTonic: use generic sparkle_back
            name = ''
        else:
            # user named, use specific sparkle_back
            name = self.name.strip().lower().replace(" ", "_")

        try:
            self.sparkle_back = \
                getattr(self.base, f"ttse__on_{name}",
                getattr(self.base, f"ttse__on_tmr_{name}",
                getattr(self.base, "ttse__on_timer",
                None)))
            self.sparkle_back(info)
        except AttributeError:
            raise AttributeError(f"{self.base} does not have a valid sparkle_back for timers")

    # used to sort timers in the list
    def __lt__(self, other):
        return self.expire < other.expire

    def start(self):
        """
        starts timer
        """
        if self.id == -1: raise RuntimeError(f'Cannot start a finished timer')
        if self.period <= 0:
            self.expire = -1
            return self
        if self.expire == -1:
            self.expire = time.time() + self.period
            bisect.insort(self.catalyst.timers, self)
        else:
            raise RuntimeError(f"Can't start a running timer ({self})")
        return self

    def restart(self):
        """
        Restarts timer
         Can be used for timeout on events. Restart timer at every event, and get notified on set timeout
        """
        if self.id == -1: raise RuntimeError(f'Cannot restart a finished timer')
        self.stop()
        self.start()
        return self

    def stop(self):
        """
        stops timer
        """
        self.expire = -1
        if self in self.catalyst.timers:
            self.catalyst.timers.remove(self)
        return self

    def check_on_expiration(self, reference):
        if reference >= self.expire:
            sp_stck = ttSparkleStack()
            info = {'id': self.id, 'name': self.name}
            if self.marker is not None:
                info['marker'] = self.marker

            # Update the source explicitly for this timer execution
            sp_stck.source = (self, 'expired', self.id)

            sp_stck.push(self, 'expired')
            self.sparkle_back(info)
            sp_stck.pop()
            self.reload_on_expire(reference)
            return 0.0  # ==0, expired
        else:
            return self.expire - reference  # >0, not expired, seconds before expiring returned

    def reload_on_expire(self, reference, info):
        raise Exception('Timer callback_and_reload() must be overridden with proper implementation')

    def finish(self):
        if self.life_cycle.isfinishing() or self.id == -1:
            return

        self.stop()
        super().finish()

class _ttPeriodicTimer(ttTimer):
    def __init__(self, seconds=0.0, minutes=0.0, hours=0.0, days=0.0, name=None, sparkle_back=None):
        super().__init__(name=name, sparkle_back=sparkle_back)
        self.period = days * 86400.0 + hours * 3600.0 + minutes * 60.0 + seconds
        self.start()

    def change_timer(self, seconds=0.0, minutes=0.0, hours=0.0, days=0.0):
        self.period = days * 86400.0 + hours * 3600.0 + minutes * 60.0 + seconds
        return self

class ttTimerSingleShot(_ttPeriodicTimer):
    def reload_on_expire(self, reference):
        self.catalyst.timers.remove(self)
        self.finish()

class ttTimerRepeat(_ttPeriodicTimer):
    def reload_on_expire(self, reference):
        self.catalyst.timers.remove(self)
        self.expire += self.period
        bisect.insort(self.catalyst.timers, self)

class ttTimerPausing(_ttPeriodicTimer):
    def __init__(self, seconds=0.0, minutes=0.0, hours=0.0, days=0.0, name=None, sparkle_back=None, start_paused=False):
        self.paused_at = -1
        super().__init__(seconds=seconds, minutes=minutes, hours=hours, days=days, name=name, sparkle_back=sparkle_back)
        if start_paused: self.pause()

    def reload_on_expire(self, reference):
        self.catalyst.timers.remove(self)
        self.paused_at = self.expire
        self.expire = -1

    def pause(self):
        if self.paused_at != -1: return self
        self.paused_at = time.time()
        if self.expire == -1: return self
        self.catalyst.timers.remove(self)
        return self

    def resume(self):
        if self.paused_at == -1 or self.period == 0: return self
        if self.expire == -1:
            self.expire = time.time() + self.period
        else:
            self.expire += time.time() - self.paused_at
        self.pause_at = -1
        bisect.insort(self.catalyst.timers, self)
        return self


```

## `File: TaskTonic\ttLogger.py`
```python
from .ttCatalyst import ttCatalyst
from .ttLiquid import ttLiquid
import enum


class ttLog(enum.IntEnum):
    """
    Defines the available logging verbosity levels for an essence.
    """

    def _generate_next_value_(name, start, count, last_values):
        return count  # first enum gets int val 0

    STEALTH = enum.auto()  # No logging at all
    OFF = enum.auto()  # Logs lifecycle, creating and finishing of Essence
    QUIET = enum.auto()  # + Logs sparkles, only if log line is given
    FULL = enum.auto()  # + Logs sparkles, always

    @classmethod
    def from_any(cls, value):
        """
        Converts a string, int, or existing ttLog instance
        into a ttLog member.

        Args:
            value (any): The input to convert (e.g., "QUIET", 2).

        Returns:
            ttLog: The corresponding enum member.

        Raises:
            ValueError: If the string or int does not match a valid member.
            TypeError: If the input type is not convertible.
        """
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

#-----------------------------------------------------------------------------------------------------

# empty log class, base for all loggers in ttLoggers map
# A logservice allways gets te service name log_service
class ttLogOff(ttLiquid):
    _tt_is_service = 'tt_log_service'
    _tt_base_liquid = True
    _tt_force_stealth_logging = True

    def put_log(self, log):
        pass

class ttLogService(ttCatalyst):
    _tt_is_service = 'tt_log_service'
    _tt_base_liquid = True
    _tt_force_log_mode = ttLog.STEALTH
    _tt_non_critical_infusion = True
    _tt_auto_finish_without_infusions = False

    def __init__(self, dont_start_yet=False):
        super().__init__(dont_start_yet=dont_start_yet)

    def _ttss__main_catalyst_finished(self):
        self.finish()

    def put_log(self, log):
        pass

```

## `File: TaskTonic\ttSparkleStack.py`
```python
import contextvars
"""
The Sparkle stack is used and maintained bij the TaskTonic Framework.
- The stack keeps track of the active sparkles and the calling sparkles.
- The stack is located in the tread local space, so at every moment the stack is accessed you read the
   values of the active stack and therefore the active catalyst

Stack maintenance by TaskTonic:
- With every catalyst that is started the initial context is set at None, '' (no tasktonic context, no sparkle).
   The instance of the catalyst is copied and the calling sparkle is set to None
- Every time a sparkle is called (and putted in the sparkling queue) the active sparkle is also stored in that queue
   as the source sparkle.
- At execution of a sparkle the active sparkle is pushed on stack as a set of instance, sparkle name. Also de source
   sparkle is set. When executing a sparkle you can refer to that source, ie for returning data.
- Every time a ttEssence, or subclass, is initiated the new instance is pushed with sparkle __init__. This is done in 
   the init of ttEssense so only after you call super().__init__() in your subclass. Popping the stack is done by
   TaskTonic after the whole init sequence is completed.
- Every time the ttFormula is executed, before starting tonics are created, the context main_catalyst, "__formula__"
   is pushed.
- Be aware that the calling sparkle is always the executing sparkle even when nested inits are putted on stack


Note on using:    
 Don't create a parameter self.sparkle_stack in your class! At creating the data of the current thread is locked for 
 that parameter. If a method is called from an other thread self.sparkle_stack refers to the first thread!!
 Always use in your method:
    sp_stck = ttSparkleStack()
    sp_stck.push.....
    sp_stck.get_essence...
    etc
    
    or 
    ttSparkleStack().get_essence... # for single use
    
"""

_sparkle_context: contextvars.ContextVar = contextvars.ContextVar("sparkle_context")
class ttSparkleStack:
    """
    Represents the execution context stack for a single thread.

    It tracks the hierarchy of 'Essences' and 'Sparkles' (methods/actions)
    currently being executed, allowing introspection of the caller.
    """
    def __new__(cls):
        try:
            # 1. get thread instance
            instance = _sparkle_context.get()
            return instance
        except LookupError:
            # 2. init if not existing
            instance = super().__new__(cls)
            instance.catalyst = None
            instance.stack = [(None, "", -1)]
            instance._source = (None, "", -1)
            instance.ledger_cleanup_queue = []
            _sparkle_context.set(instance)
            return instance

    def push(self, liquid, sparkle):
        """
        Pushes a new execution frame onto the stack.

        note: also push id for when the tonic finished before requesting the data

        Args:
            liquid: The object instance context.
            sparkle (str): The name of the action/method being invoked.
        """
        # Check for the thread-specific flag dynamically set by the Formula or Distiller
        if getattr(self, 'trace_sync_calls', False):
            if sparkle in ['__init__', '__init_sb__']:
                self._inject_to_distiller(liquid, sparkle)

        self.stack.append((liquid, sparkle, liquid.id if liquid else -1))

    def _inject_to_distiller(self, instance, sparkle_name):
        # If the catalyst is ready, inject directly
        if hasattr(self, 'catalyst') and hasattr(self.catalyst, 'inject_sync_trace'):
            self.catalyst.inject_sync_trace(
                instance,
                sparkle_name,
                self.get_stack()
            )
        # If no catalyst is present yet, use the early buffer
        elif hasattr(self, 'early_sync_traces'):
            self.early_sync_traces.append((
                instance,
                sparkle_name,
                self.get_stack()
            ))



    def pop(self):
        """Removes the top execution frame from the stack."""
        self.stack.pop()

    def get_stack(self, pos=-1):
        return self.stack[pos]

    def get_tonic(self, pos=-1):
        return self.stack[pos][0]

    def get_tonic_name(self, pos=-1):
        tonic = self.stack[pos][0]
        return tonic.name if tonic else ""

    def get_sparkle_name(self, pos=-1):
        return self.stack[pos][1]


    @property
    def source(self):
        return self._source

    @source.setter
    def source(self, src):
        self._source = src if len(src) == 3 else \
            ((src[0], src[0].name, src[0].id) if src[0] is not None else
             (None, "", -1))

    @property
    def source_tonic(self):
        return self.source[0]

    @property
    def source_tonic_name(self):
        return "" if self.source[0] is None else self.source[0].name

    @property
    def source_tonic_id(self):
        return self.source[2]

    @property
    def source_sparkle_name(self):
        return self.source[1]

```

## `File: TaskTonic\__main__.py`
```python
import os

START_CODE = """\
from TaskTonic import *

\"\"\"
Welcome to TaskTonic!

This is Hello World, the TaskTonic way.
Look at it, try it, and read the docs
\"\"\"

class HelloWorld(ttTonic):
    def __init__(self, interval=1.5):
        super().__init__()
        self.interval = interval

    def ttse__on_start(self):
        ttTimerRepeat(seconds=self.interval, name='tm_step')
        self.to_state('hello')

    def ttse_hello__on_enter(self):
        self.log('Hello world')

    def ttse_hello__on_tm_step(self, tinfo):
        self.to_state('welcome')

    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.to_state('ending')

    def ttse_ending__on_tm_step(self, tinfo):
        self.ttsc__finish()


class myApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'HELLO WORLD'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        HelloWorld(1.5)
        # HelloWorld(.2) # you can try a second tonic!!!


if __name__ == '__main__':
    myApp()
"""


def generate_starter_file():
    filename = "hello_tasktonic.py"

    print("🍹 Welkom bij TaskTonic!")

    if os.path.exists(filename):
        print(f"⚠️ Je hebt al een '{filename}' in deze map staan.")
        return

    # Maak het bestand aan voor de gebruiker
    with open(filename, "w", encoding="utf-8") as f:
        f.write(START_CODE)

    print(f"✅ We hebben een startbestand voor je klaargezet: {filename}")
    print(f"🚀 Open het bestand in je editor, of test het direct met:")
    print(f"   python {filename}")


if __name__ == "__main__":
    generate_starter_file()
```

## `File: TaskTonic\internals\__init__.py`
```python
from .RWLock import RWLock
# from .DataShare import DataShare
from .Store import Store, Item

```

## `File: TaskTonic\internals\RWLock.py`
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

## `File: TaskTonic\internals\Store.py`
```python
import threading
import re
import contextlib
from typing import Any, Dict, List, Optional, Union, Iterator, Tuple, Callable, Iterable

# ------------------------------------------------------------------------------
# Type definitions
# ------------------------------------------------------------------------------
PathStr = str
# ChangeEvent: (path, new_value, old_value, source_id)
ChangeEvent = Tuple[str, Any, Any, Optional[str]]
ListenerCallback = Callable[[List[ChangeEvent]], None]
DumpData = Iterable[Tuple[str, Any]]


# ------------------------------------------------------------------------------
# Class: StoreLink (The Smart Proxy Node)
# ------------------------------------------------------------------------------
class StoreLink:
    """
    A smart node that resides inside the Store's storage tree.
    It acts as a proxy to another path and manages its own subscriptions.
    """
    __slots__ = ('store', 'alias_path', 'target_path', 'bubble_events')

    def __init__(self, store: 'Store', alias_path: str, target_path: str, bubble_events: bool = False):
        self.store = store
        self.alias_path = alias_path.strip("/")
        self.target_path = target_path.strip("/")
        self.bubble_events = bubble_events

    def setup(self):
        """Called when the link is inserted into the store."""
        if self.bubble_events:
            self.store.at(self.target_path).subscribe(self._on_target_change, recursive=True, owner=self)

    def teardown(self):
        """Called when this link is removed from the store."""
        if self.bubble_events:
            self.store.unsubscribe(self)

    def _on_target_change(self, events):
        """Routes events from the canonical path to the alias path."""
        for path, new_val, old_val, source_id in events:
            # If the canonical item is destroyed, self-destruct the link
            if new_val is None and path == self.target_path:
                self.store.remove_item(self.alias_path)
                continue

            # Route the event deeper if the change happened in a sub-property
            relative_target = path[len(self.target_path):]
            inject_path = f"{self.alias_path}{relative_target}".strip("/")
            self.store._inject_event(inject_path, new_val, old_val, source_id)

    def __repr__(self):
        return f"<StoreLink(bubble_events={self.bubble_events}) {self.alias_path} -> {self.target_path}>"


# ------------------------------------------------------------------------------
# Class: Item (The Cursor/View)
# ------------------------------------------------------------------------------
class Item:
    """
    Represents a specific cursor/view on a path in the Store.
    Acts like a pointer to a specific location in the data tree.
    """
    __slots__ = ('_store', '_path')

    def __init__(self, store: 'Store', path: PathStr):
        self._store = store
        self._path = path.strip("/")

    @property
    def path(self) -> str:
        """Returns the absolute path of this item."""
        return self._path

    @property
    def v(self) -> Any:
        """
        Property for direct value access.
        Writing to .v ALWAYS sends a notification (notify=True), unless inside a silent group.
        """
        return self._store.get_value(self._path)

    @v.setter
    def v(self, value: Any):
        self._store.set_value(self._path, value, notify=True)

    # --- NAVIGATION HELPERS ---

    @property
    def parent(self) -> 'Item':
        """
        Returns an Item cursor pointing to the direct parent container.
        Example: "users/#0/name" -> "users/#0"
        """
        if "/" not in self._path:
            # Already at root or top-level, return root
            return self._store.at("")

        parent_path, _ = self._path.rsplit("/", 1)
        return self._store.at(parent_path)

    @property
    def list_root(self) -> Optional['Item']:
        """
        Walks up the path tree to find the nearest List Item ancestor.
        Identifies ancestors by the '#' syntax (e.g., '#0', 'user#1').

        Use this when a deep property changes (e.g. 'users/#0/address/street')
        and you need the context of the user record ('users/#0').

        Returns None if no list index is found in the path.
        """
        parts = self._path.split("/")

        # Iterate backwards to find the deepest list index
        for i in range(len(parts) - 1, -1, -1):
            part = parts[i]
            # Check syntax: contains '#' and ends with digit (e.g. "#0" or "name#1")
            if "#" in part and part[-1].isdigit():
                root_path = "/".join(parts[:i + 1])
                return self._store.at(root_path)

        return None

    # --- VALUE ACCESS ---

    def val(self, default: Any = None) -> Any:
        """
        Retrieves the value of THIS item (self).
        Returns 'default' if the value is None or item doesn't exist.
        """
        value = self.v
        return value if value is not None else default

    def get(self, key: str, default: Any = None) -> Any:
        """
        Dictionary-style lookup for CHILDREN.
        Retrieves the value of a child item relative to this item.

        Args:
            key: Relative path/key to the child.
            default: Value to return if child doesn't exist.
        """
        target_path = f"{self._path}/{key}" if self._path else key
        val = self._store.get_value(target_path)
        return val if val is not None else default

    # --- SET LOGIC ---

    def set(self, data: Union[DumpData, str, dict, tuple], value: Any = None, notify: bool = True) -> 'Item':
        """
        Versatile setter method.

        Args:
            data:
                - str: Relative path/key to set 'value' to.
                - dict: Batch update {key: val}.
                - list/tuple: Batch update [(key, val)] OR Value if not pairs.
            value: The value to set (only used if data is a string).
            notify: If False, this update will NOT trigger callbacks (Silent Mode).
        """

        # 1. Dictionary Batch
        if isinstance(data, dict):
            with self._store.group(notify=notify):
                for k, v in data.items():
                    self.set(str(k), v, notify=notify)
            return self

        # 2. List or Tuple Batch (STRUCTURAL UPDATE)
        # We only treat it as a batch if it contains pairs.
        if isinstance(data, (list, tuple)):
            # Check if it looks like a batch of pairs
            is_batch = len(data) > 0 and isinstance(data[0], (list, tuple)) and len(data[0]) == 2

            if is_batch:
                with self._store.group(notify=notify):
                    for entry in data:
                        k, v = entry
                        self.set(k, v, notify=notify)
                return self

            # If not a batch of pairs, it falls through to be treated as a VALUE (list assignment)

        # 3. Single Key (String) -> WRITE VALUE
        if isinstance(data, str):
            path_str = data

            # Check for Dynamic Syntax (# or .) which needs parsing
            if "#" in path_str or "." in path_str:
                self._smart_set_path(path_str, value, notify)
            else:
                # Static Path -> Fast Write
                if path_str == "" or path_str == ".":
                    self._store.set_value(self._path, value, notify=notify)
                else:
                    target_path = f"{self._path}/{path_str}" if self._path else path_str
                    self._store.set_value(target_path.strip("/"), value, notify=notify)
            return self

        raise ValueError(f"Invalid arguments for set(). Got type: {type(data)}")

    def _smart_set_path(self, relative_path: str, value: Any, notify: bool):
        """Parses path strings with special characters (#, .)."""
        parts = relative_path.split("/")
        cursor = self

        for i, part in enumerate(parts):
            is_last_part = (i == len(parts) - 1)

            if part == "":
                continue
            elif part == "#":
                cursor = cursor.append(None)
            elif part == ".":
                cursor = self._get_last_list_item(cursor, prefix=None)
            elif part.endswith("#"):
                cursor = cursor.append(part[:-1])
            elif part.endswith("."):
                prefix = part[:-1]
                children_keys = cursor._store.get_children_keys(cursor.path)
                if prefix in children_keys:
                    cursor = cursor.at(prefix)
                    cursor = self._get_last_list_item(cursor, prefix=None)
                else:
                    cursor = self._get_last_list_item(cursor, prefix=prefix)
            else:
                cursor = cursor.at(part)

            if is_last_part:
                cursor._store.set_value(cursor.path, value, notify=notify)
                return

    def _get_last_list_item(self, cursor: 'Item', prefix: str = None) -> 'Item':
        children = cursor._store.get_children_keys(cursor.path)
        if prefix:
            pattern = re.compile(r"^" + re.escape(prefix) + r"#(\d+)$")
        else:
            pattern = re.compile(r"^#(\d+)$")

        max_idx = -1
        last_key = None
        for key in children:
            match = pattern.match(key)
            if match:
                idx = int(match.group(1))
                if idx > max_idx:
                    max_idx = idx
                    last_key = key
        return cursor.at(last_key) if last_key else cursor

    # --- MANIPULATION ---

    def remove(self, subpath: str = None) -> None:
        """
        Remove Item from store
        :param subpath: sub path to remove, if empty, remove item
        :return:
        """
        target = f"{self._path}/{subpath}".strip("/") if subpath else self._path
        self._store.remove_item(target)

    def pop(self, subpath: str = None) -> Any:
        """
        Remove Item from store and return its value after that
        :param subpath: sub path to remove, if empty, remove item
        :return:
        """
        target = f"{self._path}/{subpath}".strip("/") if subpath else self._path
        val = self._store.get_value(target)
        self._store.remove_item(target)
        return val

    def append(self, prefix: str = None) -> 'Item':
        """
        Creates a new list child item with an auto-incrementing index (e.g. #0, #1).
        :param prefix: List prefix (e.g. sensor, because sensor#0 etc)
        :return: Item
        """
        return self._store.create_list_item(self._path, prefix)

    def extend(self, data_list: List[Any], prefix: str = None) -> 'Item':
        """
        Appends multiple items to the list.
        :param data_list: list of data to append
        :param prefix: List prefix (e.g. sensor, because sensor#0 etc)
        :return: Item with created list
        """
        if not isinstance(data_list, list):
            raise ValueError("extend() expects a list")
        for data in data_list:
            new_item = self.append(prefix)
            # If data looks like a batch tuple structure, set it as structure
            is_valid_tuple = isinstance(data, (list, tuple)) and len(data) > 0
            if is_valid_tuple and isinstance(data[0], (list, tuple)) and len(data[0]) == 2:
                new_item.set(data)
            else:
                new_item.v = data
        return self

    def set_each(self, subpath: str, value: Any, prefix: str = None) -> 'Item':
        """
        Updates a specific subpath for each child of the current item.
        Filters children by prefix if provided.

        Args:
            subpath: The relative path to update (e.g., "brightness" or "state").
            value: The new value to apply.
            prefix: Optional filter for children (e.g., "lamp").

        Returns:
            The current Item instance for method chaining.
        """
        with self.group():
            for child in self.children(prefix=prefix):
                target_item = child.at(subpath)
                target_item.v = value

        return self

    def link_to(self, target_path: str, bubble_events: bool = False) -> 'Item':
        """
        Creates a StoreLink at the current item's path, pointing to a target path.

        Args:
            target_path: The canonical path this link should point to.
            bubble_events: If True, changes on the target will bubble up this alias path.

        Returns:
            The current Item instance for method chaining.
        """
        link_obj = StoreLink(self._store, self._path, target_path, bubble_events=bubble_events)
        self._store.set_value(self._path, link_obj, notify=True)
        return self

    # --- QUERY ---

    def children(self, prefix: str = None) -> Iterator['Item']:
        """Iterates over children keys."""
        for key in self._store.get_children_keys(self._path):
            if prefix is not None:
                target_start = f"{prefix}#"
                if not key.startswith(target_start):
                    continue
            yield self.at(key)

    @property
    def key(self) -> str:
        """Returns the last segment of the path (e.g., '#0' from 'ui/id/#0')."""
        if not self._path:
            return ""
        return self._path.split('/')[-1]

    def dump(self) -> DumpData:
        return self._store.get_subtree(self._path)

    def dumps(self) -> str:
        data = self.dump()
        lines = [f"Dump of <{self._path or 'ROOT'}>:"]
        if not data:
            lines.append("  (empty)")
        else:
            for key, val in data:
                display_key = key if key else "."
                lines.append(f"  {display_key} = {val}")
        return "\n".join(lines)

    # --- CONTEXT MANAGERS ---

    def group(self, source_id: str = None, notify: bool = True):
        """
        Proxy to the Store's group context manager.
        Allows batching updates directly from an Item instance.
        """
        return self._store.group(source_id=source_id, notify=notify)

    def source(self, source_id: str):
        """
        Proxy to the Store's source context manager.
        """
        return self._store.source(source_id=source_id)

    # --- SUBSCRIBING ---

    def subscribe(self, path_or_callback: Union[str, List[str], ListenerCallback],
                  callback: ListenerCallback = None,
                  ignore_source: str = None, recursive: bool = False,
                  exclude: List[str] = None, extract: List[str] = None,
                  trigger_now: bool = False, owner: object = None) -> 'Item':
        """
        Subscribes to changes on this item or its relative sub-paths.
        """
        # Logic to handle item.subscribe(callback) vs item.subscribe("path", callback)
        if callable(path_or_callback):
            # Case: item.subscribe(callback)
            target_path = self._path
            real_callback = path_or_callback
        else:
            # Case: item.subscribe("subpath", callback) or item.subscribe(["a", "b"], callback)
            real_callback = callback
            if isinstance(path_or_callback, list):
                target_path = [f"{self._path}/{p}".strip("/") for p in path_or_callback]
            else:
                target_path = f"{self._path}/{path_or_callback}".strip("/")

        if real_callback is None:
            raise ValueError("A callback must be provided to subscribe().")

        self._store.subscribe(
            target_path,
            real_callback,
            ignore_source=ignore_source,
            recursive=recursive,
            exclude=exclude,
            extract=extract,
            trigger_now=trigger_now,
            owner=owner  # Pass the owner to the store
        )
        return self

    def unsubscribe(self, target: Union[ListenerCallback, object] = None) -> 'Item':
        """
        Unsubscribe from this item.
        If target is None, it removes all subscriptions where THIS item instance is the owner.
        Otherwise, it removes the specific callback or owner provided.
        """
        if target is None:
            # If no target is given, we assume the user wants to clear
            # everything linked to this item's specific path
            self._store.unsubscribe(self._path)
        else:
            self._store.unsubscribe(target)
        return self

    # --- MAGIC ---

    def at(self, subpath: str) -> 'Item':
        """
        Returns Item at subpath. From there you can access the item directly
        :param subpath: subpath of item
        :return:
        """
        full_path = f"{self._path}/{subpath}" if self._path else subpath
        return self._store.at(full_path)

    def __getitem__(self, key: str) -> 'Item':
        return self.at(key)

    def __setitem__(self, key: str, value: Any):
        self.set(key, value)

    def __delitem__(self, key: str):
        self.remove(key)

    def __iter__(self) -> Iterator[str]:
        return iter(self._store.get_children_keys(self._path))

    def __repr__(self):
        val = self.v
        return f"<Item '{self._path}': {val}>" if val is not None else f"<Item '{self._path}'>"


# ------------------------------------------------------------------------------
# Class: Store (Base Functionality)
# ------------------------------------------------------------------------------
class Store:
    """
    Thread-safe, hierarchical data store (Functional Core).
    Supports:
    - Pub/Sub with Ancestor Lookup (O(depth) instead of O(subscribers)).
    - Grouped updates (Batching).
    - Silent updates (notify=False) per set or per group.
    - MQTT-style wildcards (* and **)
    - Atomic Snapshots via extraction
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._storage: Dict[str, Dict[str, Any]] = {}
        # Pre-allocate root
        self._storage[""] = {"val": None, "children": set()}
        self._subscribers: Dict[str, List[Dict]] = {}
        # Thread Local Storage for batching contexts
        self._local = threading.local()

    def _resolve_deep_path(self, path: str, visited_links: set = None) -> str:
        """
        Resolves paths segment by segment to support deep writing/reading into StoreLinks.
        Example: 'alias/folder/prop' -> hits link at 'alias/folder' -> returns 'target/device/prop'
        """
        if visited_links is None:
            visited_links = set()

        parts = path.strip("/").split("/")
        current_path = ""

        for i, part in enumerate(parts):
            current_path = f"{current_path}/{part}" if current_path else part

            with self._lock:
                entry = self._storage.get(current_path)

            if entry and isinstance(entry["val"], StoreLink):
                if current_path in visited_links:
                    raise ValueError(f"Circular StoreLink detected at {current_path}")
                visited_links.add(current_path)

                target_base = entry["val"].target_path
                remaining_parts = parts[i + 1:]

                if remaining_parts:
                    rest_of_path = "/".join(remaining_parts)
                    new_full_path = f"{target_base}/{rest_of_path}"
                    return self._resolve_deep_path(new_full_path, visited_links)
                else:
                    return target_base

        return current_path

    # --- Context Managers ---

    @contextlib.contextmanager
    def group(self, source_id: str = None, notify: bool = True):
        """
        Context manager to group multiple changes.
        Args:
            source_id: Optional source tag.
            notify: If False, ALL changes inside are silent (overrides set()).
        """
        # 1. Init Locals
        if not hasattr(self._local, "batch_stack"):
            self._local.batch_stack = 0
            self._local.pending_changes = []
        if not hasattr(self._local, "current_source"):
            self._local.current_source = None
        if not hasattr(self._local, "group_notify"):
            self._local.group_notify = True

        # 2. Save previous states
        prev_src = self._local.current_source
        prev_notify = self._local.group_notify

        # 3. Apply new context
        if source_id is not None:
            self._local.current_source = source_id

        # Combine parent silence with current request
        self._local.group_notify = prev_notify and notify

        self._local.batch_stack += 1

        try:
            yield
        finally:
            self._local.batch_stack -= 1

            # 4. Flush only if notifying and root/end of batch
            if self._local.batch_stack == 0 and self._local.group_notify:
                self._flush_notifications()

            # 5. Restore
            if source_id is not None:
                self._local.current_source = prev_src
            self._local.group_notify = prev_notify

    @contextlib.contextmanager
    def source(self, source_id: str):
        with self.group(source_id=source_id):
            yield

    # --- Core Access ---

    def at(self, path: str) -> Item:
        return Item(self, path)

    def set(self, path_or_data: Union[str, DumpData, dict], value: Any = None, notify: bool = True) -> Item:
        return self.at("").set(path_or_data, value, notify=notify)

    def get(self, path: str, default: Any = None) -> Any:
        """Shortcut to retrieve value by absolute path."""
        val = self.get_value(path)
        return val if val is not None else default

    def __getitem__(self, path: str) -> Item:
        return self.at(path)

    def __setitem__(self, path: str, value: Any):
        self.at("").set(path, value)

    def __delitem__(self, path: str):
        self.remove_item(path)

    def subscribe(self, path: Union[str, List[str]], callback: ListenerCallback,
                  ignore_source: str = None, recursive: bool = False,
                  exclude: List[str] = None, extract: List[str] = None,
                  trigger_now: bool = False, owner: object = None) -> Union[int, List[int]]:
        """
        Register a callback.
                recursive: If True, trigger on path and descendants.
        :param exclude: List of absolute sub-paths to ignore (e.g. ['sensor/current']).
        :param extract: List of relative fields to return as a flat dict in new_val.
        :param trigger_now: Immediately fire the callback with current state.
        :param owner: Optional object instance to link this subscription to.
        """

        # If a list of paths is provided, subscribe to each one individually
        if isinstance(path, list):
            for p in path:
                self.subscribe(p, callback, ignore_source, recursive,
                               exclude, extract, trigger_now, owner)
            return

        clean_path = path.strip("/")
        clean_exclude = [e.strip("/") for e in exclude] if exclude else []

        # Determine static prefix for O(1) lookups and compile regex if wildcard is used
        is_wildcard = "*" in clean_path
        static_prefix = clean_path
        pattern = None

        if is_wildcard:
            static_prefix = clean_path.split("*")[0].rstrip("/")

            # Convert MQTT-style to regex safely using a placeholder
            regex_str = clean_path.replace("**", "\0").replace("*", "[^/]+").replace("\0", ".*")
            regex_str = "^" + regex_str

            if not recursive:
                regex_str += "$"
            pattern = re.compile(regex_str)

        with self._lock:
            if static_prefix not in self._subscribers:
                self._subscribers[static_prefix] = []

            # Detect owner if not explicitly provided
            effective_owner = owner
            if effective_owner is None and hasattr(callback, "__self__"):
                effective_owner = callback.__self__

            self._subscribers[static_prefix].append({
                "cb": callback,
                "owner": effective_owner,
                "ignore_source": ignore_source,
                "recursive": recursive,
                "exclude": clean_exclude,
                "extract": extract,
                "pattern": pattern,
                "raw_path": clean_path
            })

        if trigger_now:
            self._trigger_init_event(clean_path, callback, extract, pattern)

    def unsubscribe(self, target: Union[ListenerCallback, object, List[Any]]):
        """
        Remove subscriptions by callback function or class instance (owner).
        """
        if isinstance(target, list):
            for t in target:
                self.unsubscribe(t)
            return

        with self._lock:
            for path in list(self._subscribers.keys()):
                # Filter based on callback or owner
                self._subscribers[path] = [
                    s for s in self._subscribers[path]
                    if s["cb"] != target and s["owner"] != target
                ]

                if not self._subscribers[path]:
                    del self._subscribers[path]

    def _trigger_init_event(self, path: str, callback: ListenerCallback,
                            extract: List[str] = None, pattern: re.Pattern = None):
        """Helper to fire immediate initial state for UI components."""
        events = []

        if pattern:
            # --- WILDCARD INIT ---
            static_prefix = path.split("*")[0].rstrip("/")
            matched_bases = set()

            # Find all existing paths that match the wildcard pattern
            with self._lock:
                for stored_path in self._storage.keys():
                    if stored_path.startswith(static_prefix) and pattern.match(stored_path):
                        base_path = pattern.match(stored_path).group(0)
                        matched_bases.add(base_path)

            if not matched_bases:
                return

            # Build a snapshot for each matched base path
            for base_path in matched_bases:
                if extract:
                    snapshot = {}
                    for field in extract:
                        if field == ".":
                            snapshot["."] = self.get_value(base_path)
                        else:
                            target = f"{base_path}/{field}" if base_path else field
                            snapshot[field] = self.get_value(target)
                    events.append((base_path, snapshot, None, "init"))
                else:
                    events.append((base_path, self.get_value(base_path), None, "init"))
        else:
            # --- STANDARD INIT ---
            current_val = self.get_value(path)

            if extract:
                snapshot = {}
                for field in extract:
                    if field == ".":
                        snapshot["."] = current_val
                    else:
                        target = f"{path}/{field}" if path else field
                        snapshot[field] = self.get_value(target)
                current_val = snapshot

            events.append((path, current_val, None, "init"))

        if events:
            try:
                callback(events)
            except Exception as e:
                print(f"[Store] Init callback error {path}: {e}")

    def dump(self) -> DumpData:
        return self.at("").dump()

    def dumps(self) -> str:
        return self.at("").dumps()

    # --- Implementation Details ---

    def _ensure_node(self, path: str):
        parts = path.split("/")
        current_path = ""
        for i, part in enumerate(parts):
            parent_path = current_path
            if i > 0:
                current_path = f"{current_path}/{part}"
            else:
                current_path = part

            if current_path not in self._storage:
                self._storage[current_path] = {"val": None, "children": set()}
                parent_entry = self._storage.get(parent_path)
                if parent_entry:
                    parent_entry["children"].add(part)

    def set_value(self, path: str, value: Any, notify: bool = True):
        clean_path = path.strip("/")

        with self._lock:
            # If we are directly storing a StoreLink, assign it at the explicit alias path
            if isinstance(value, StoreLink):
                entry = self._storage.get(clean_path)
                old_val = entry["val"] if entry else None
                if isinstance(old_val, StoreLink):
                    old_val.teardown()

                self._ensure_node(clean_path)
                self._storage[clean_path]["val"] = value
                value.setup()

                if notify:
                    self._queue_notification(clean_path, value, old_val)
                return

            # For normal values, resolve the path to support deep writing into links
            resolved_path = self._resolve_deep_path(clean_path)
            entry = self._storage.get(resolved_path)

            if entry:
                old_value = entry["val"]
                entry["val"] = value
            else:
                self._ensure_node(resolved_path)
                entry = self._storage[resolved_path]
                old_value = entry["val"]
                entry["val"] = value

        if notify and old_value != value:
            self._queue_notification(resolved_path, value, old_value)

    def get_value(self, path: str) -> Any:
        resolved_path = self._resolve_deep_path(path.strip("/"))
        with self._lock:
            if resolved_path in self._storage:
                return self._storage[resolved_path]["val"]
            return None

    def remove_item(self, path: str):
        clean_path = path.strip("/")
        if clean_path == "":
            with self._lock:
                self._storage[""]["val"] = None
            return

        with self._lock:
            # Check if the exact path itself is a StoreLink.
            # If it is, we want to remove the link, NOT follow it and delete the target!
            entry = self._storage.get(clean_path)
            if entry and isinstance(entry["val"], StoreLink):
                resolved_path = clean_path
            else:
                resolved_path = self._resolve_deep_path(clean_path)

            if resolved_path not in self._storage:
                return

            old_val = self._storage[resolved_path]["val"]
            if isinstance(old_val, StoreLink):
                old_val.teardown()

            self._queue_notification(resolved_path, None, old_val)
            self._recursive_delete(resolved_path)

            if "/" in resolved_path:
                parent_path, child_key = resolved_path.rsplit("/", 1)
            else:
                parent_path, child_key = "", resolved_path

            if parent_path in self._storage:
                self._storage[parent_path]["children"].discard(child_key)

    def _recursive_delete(self, path: str):
        if path not in self._storage:
            return
        children = list(self._storage[path]["children"])
        for child_key in children:
            child_path = f"{path}/{child_key}"
            if child_path in self._storage:
                old_val = self._storage[child_path]["val"]
                if isinstance(old_val, StoreLink):
                    old_val.teardown()
                self._queue_notification(child_path, None, old_val)
            self._recursive_delete(child_path)

        if path in self._subscribers:
            del self._subscribers[path]
        del self._storage[path]

    def create_list_item(self, base_path: str, prefix: str = None) -> Item:
        clean_path = base_path.strip("/")
        with self._lock:
            if clean_path not in self._storage:
                self._ensure_node(clean_path)

            children = self._storage[clean_path]["children"]
            max_idx = -1

            if prefix:
                pattern = re.compile(r"^" + re.escape(prefix) + r"#(\d+)$")
            else:
                pattern = re.compile(r"^#(\d+)$")

            for child in children:
                match = pattern.match(child)
                if match:
                    idx = int(match.group(1))
                    if idx > max_idx:
                        max_idx = idx

            new_key = f"{prefix}#{max_idx + 1}" if prefix else f"#{max_idx + 1}"
            new_path = f"{clean_path}/{new_key}" if clean_path else new_key

            self.set_value(new_path, None)
            return self.at(new_path)

    def _natural_sort_key(self, key: str):
        """Helper to properly sort strings containing TaskTonic list indices like '#2' and '#10'."""
        return [
            int(t[1:]) if t.startswith('#') and t[1:].isdigit() else t.lower()
            for t in re.split(r'(#\d+)', key)
        ]

    def get_children_keys(self, path: str) -> List[str]:
        resolved_path = self._resolve_deep_path(path.strip("/"))
        with self._lock:
            if resolved_path in self._storage:
                return sorted(list(self._storage[resolved_path]["children"]), key=self._natural_sort_key)
            return []

    def get_subtree(self, base_path: str) -> DumpData:
        clean_base = base_path.strip("/")
        result = []
        with self._lock:
            for path in sorted(self._storage.keys(), key=self._natural_sort_key):
                if clean_base and len(path) < len(clean_base):
                    continue
                if path not in self._storage:
                    continue
                val = self._storage[path]["val"]
                if val is not None:
                    if clean_base == "":
                        is_self = (path == "")
                        is_child = (path != "")
                    else:
                        is_self = (path == clean_base)
                        is_child = path.startswith(clean_base + "/")

                    if is_self or is_child:
                        rel_key = "" if is_self else (path if clean_base == "" else path[len(clean_base) + 1:])
                        # If exporting a StoreLink, format it so it can be restored later
                        if isinstance(val, StoreLink):
                            link_data = {"$link": val.target_path, "bubble_events": val.bubble_events}
                            result.append((rel_key, link_data))
                        else:
                            result.append((rel_key, val))
        return result

    def _queue_notification(self, path: str, new_val: Any, old_val: Any):
        if not hasattr(self._local, "batch_stack"):
            self._local.batch_stack = 0
            self._local.pending_changes = []
            self._local.group_notify = True

        # If group is silent, drop event immediately
        if hasattr(self._local, "group_notify") and not self._local.group_notify:
            return

        if not hasattr(self._local, "current_source"):
            self._local.current_source = None

        event = (path, new_val, old_val, self._local.current_source)
        self._local.pending_changes.append(event)

        if self._local.batch_stack == 0:
            self._flush_notifications()

    def _inject_event(self, path: str, new_val: Any, old_val: Any, source_id: str = None):
        """Allows StoreLinks to manually inject events into the current batch sequence."""
        if not hasattr(self._local, "pending_changes"):
            self._local.batch_stack = 0
            self._local.pending_changes = []
            self._local.group_notify = True
            self._local.current_source = None

        if hasattr(self._local, "group_notify") and not self._local.group_notify:
            return

        event = (path, new_val, old_val, source_id)
        self._local.pending_changes.append(event)

        if self._local.batch_stack == 0:
            self._flush_notifications()

    def _flush_notifications(self):
        # OPTIMIZED: Ancestor Lookup Strategy
        if not hasattr(self._local, "pending_changes") or not self._local.pending_changes:
            return

        events = self._local.pending_changes
        self._local.pending_changes = []

        # 1. Identify all relevant paths (the path itself + all ancestors)
        relevant_sub_paths = set()
        for event in events:
            path = event[0]
            relevant_sub_paths.add(path)
            while "/" in path:
                path, _ = path.rsplit("/", 1)
                relevant_sub_paths.add(path)
            if path != "":
                relevant_sub_paths.add("")  # Root always relevant

        # 2. Retrieve only subscribers on those paths (O(1) lookups)
        with self._lock:
            relevant_entries = []
            for sub_path in relevant_sub_paths:
                if sub_path in self._subscribers:
                    relevant_entries.append((sub_path, self._subscribers[sub_path]))

        # 3. Process events per subscriber safely through a clean pipeline
        for sub_path, sub_entries in relevant_entries:
            # Get all events relevant to this base lookup path
            events_in_scope = [e for e in events if e[0] == sub_path or e[0].startswith(sub_path + "/")]

            if not events_in_scope:
                continue

            for entry in sub_entries:
                filtered_events = []

                # --- A. Apply All Filters ---
                for e in events_in_scope:
                    ep = e[0]

                    # 1. Source filter
                    if entry["ignore_source"] is not None and e[3] == entry["ignore_source"]:
                        continue

                    # 2. Wildcard Regex filter
                    pattern = entry.get("pattern")
                    if pattern and not pattern.match(ep):
                        continue

                    # 3. Recursive filter
                    # If not recursive, the path must match exactly.
                    # Wildcards handle non-recursive via a $ at the end of the regex.
                    if not entry["recursive"]:
                        if pattern:
                            pass
                        elif ep != sub_path:
                            continue

                    # 4. Exclude filter
                    if entry["exclude"]:
                        if any(ep == ex or ep.startswith(ex + "/") for ex in entry["exclude"]):
                            continue

                    filtered_events.append(e)

                if not filtered_events:
                    continue

                # --- B. Apply Snapshots (extract) ---
                extract_fields = entry.get("extract")
                if extract_fields:
                    final_events = []
                    seen_bases = set()

                    for e in filtered_events:
                        # Find the correct base path for the snapshot.
                        # Wildcards use the dynamically matched regex segment.
                        if pattern:
                            base_path = pattern.match(e[0]).group(0)
                        else:
                            base_path = sub_path

                        # Deduplicate batch updates for the same snapshot root
                        if base_path in seen_bases:
                            continue
                        seen_bases.add(base_path)

                        # Generate the atomic snapshot
                        snapshot = {}
                        for field in extract_fields:
                            if field == ".":
                                snapshot["."] = self.get_value(base_path)
                            else:
                                target = f"{base_path}/{field}" if base_path else field
                                snapshot[field] = self.get_value(target)

                        final_events.append((base_path, snapshot, e[2], e[3]))
                else:
                    final_events = filtered_events

                # --- C. Emit Callback ---
                try:
                    entry["cb"](final_events)
                except Exception as e:
                    print(f"[Store] Callback error {sub_path}: {e}")

```

## `File: TaskTonic\ttLoggers\__init__.py`
```python
from .ttScreenLogger import ttLogService, ttScreenLogService
from .ttIpLogger import ttIpLogService

```

## `File: TaskTonic\ttLoggers\ttScreenLogger.py`
```python
from ..ttTimer import ttTimerRepeat
from ..ttLogger import ttLogService
import time

class ttScreenLogService(ttLogService):

    def __init__(self, name=None):
        super().__init__()
        self.log_records = []
        prj = self.ledger.formula.at('tasktonic/project')
        ts = prj['started@'].v
        lt = time.localtime(ts)
        l_time_start = f'{time.strftime("%H%M%S", lt)}.{int((ts - int(ts)) * 1000):03d}'

        print(f"[{l_time_start}] TaskTonic log for {prj['name'].v}, started at {time.strftime('%H:%M:%S', lt)}")
        print(41 * '-=')

    def _tt_init_service_base(self, base, *args, **kwargs):
        self.log(close_log=True)

    def put_log(self, log):
        # if self._log.get('íd', -1) == -1: return
        self.ttsc__add_log(log)

    def ttse__on_start(self):
        pass

    def ttse__on_finished(self):
        print(41*'-=')
        print('Logging finished')
        print(self.ledger.sdump())

    def ttsc__add_log(self, log):
        """
        Formats and prints the collected log entry for an event, then resets it.
        """
        l_id = log.get('id', -1)
        if l_id < 0:
            raise RuntimeError(f'Error in log entry {log}')

        if log.get('lifecycle',{}).get('phase', '') == 'creation':
            while len(self.log_records) <= l_id:
                self.log_records.append(None)
            self.log_records[l_id] = log.copy()

        sparkle_name = log.get('sparkle', '')
        sparkle_state_idx = log.get('state', -1)

        if sparkle_name == '_ttinternal_state_change_to':
            sparkle_name = f" TO STATE [{self.log_records[l_id]['lifecycle']['states'][log['lifecycle']['new_state']]}]"

        ts = log['start@']
        lt = time.localtime(ts)
        l_time_start = f'{time.strftime("%H%M%S", lt)}.{int((ts - int(ts)) * 1000):03d}'

        header = f"{self.log_records[l_id]['lifecycle']['name']}"
        if sparkle_state_idx >= 0:
            header += f"[{self.log_records[l_id]['lifecycle']['states'][sparkle_state_idx]}]"
        header += f".{sparkle_name}"

        dont_print_flags = ['id', 'start@', 'log', 'sparkle', 'state', 'sparkles', 'states', 'duration']
        flags_to_print = {k: v for k, v in log.items() if k not in dont_print_flags}

        du = log.get('duration',0.0)
        l_du = '' if du <= .15 else f'DURATION: {du:1.3f} sec !!! '

        print(f"[{l_time_start}] {l_id:02d} - {header:.<65} {l_du}{flags_to_print}")
        if l_states := log.get('states'):
            print(f"{16 * ' '}== STATES: |", end='')
            for state in l_states: print(f" {state} |", end='')
            print()
        if l_sparkles := log.get('sparkles'):
            print(f"{16 * ' '}== SPARKLES: |", end='')
            for sparkle in l_sparkles:
                if not sparkle.startswith('_ttss'): print(f" {sparkle} |", end='')
            print()

        if log.get('log'):
            for line in log['log']:
                line = str(line).replace('\n', f"\n{18*' '}")
                print(f"{16 * ' '}- {line}")

```

## `File: TaskTonic\ttLoggers\ttIpLogger.py`
```python
from TaskTonic.ttLogger import ttLogService, ttLog
from TaskTonic.ttTonicStore.ttNetworking import TcpDictSocketHandler


class ttIpLogService(ttLogService):
    _tt_force_stealth_logging = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.net = None
        self.counter = None

        prj = self.ledger.formula.at('tasktonic/project')
        target = self.ledger.formula.get('tasktonic/log/target', 'localhost:1767')
        self.log_bucket = [{
            'start_new_session': True,
            'project': prj['name'].v,
            'start@': prj['started@'].v,
            'target': target,
            'logger_version': 0,
        }]

    def put_log(self, log):
        # if self._log.get('íd', -1)==-1: return
        self.ttsc__add_log(log)

    def ttse__on_start(self):
        self.counter = 0
        target = self.ledger.formula.get('tasktonic/log/to/target', 'localhost:1767')
        target = self.ledger.formula.get('app_data/startup_args/target', target)

        if isinstance(target, int):
            target_host = 'localhost'
            target_port = target
        elif isinstance(target, str):
            s = target.split(':')
            target_host = s[0] if len(s) == 2 else 'localhost'
            target_port = int(s[-1])
        else:
            raise TypeError(f'Logger target [{target}] has wrong type')

        self.net = TcpDictSocketHandler(as_client=True, host=target_host, port=target_port)
        self.log(f'Connecting to log service at {target_host}:{target_port}')
        self.to_state('wait_for_connection')

    def ttse__on_socket_status(self, status, info=None):
        self.log(f"Network status changed: {status}")

    def ttse__on_socket_connected(self, addr):
        self.to_state('connected')
        self.log(f"Connected to log service at {addr}")

    def ttsc_wait_for_connection__add_log(self, log):
        self.log_bucket.append(log)

    def ttse_connected__on_enter(self):
        for log in self.log_bucket:
            self.net.ttsc__send_data(log)
        self.log_bucket = []

    def ttsc_connected__add_log(self, log):
        self.net.ttsc__send_data(log)

    def ttse_connected__on_disconnected(self):
        self.to_state('disconnected')
        self.log('Log server disconnected')

    def ttsc_disconnected__add_log(self, log):
        pass




```

## `File: TaskTonic\ttTonicStore\ttDistiller.py`
```python
from TaskTonic import ttLiquid, ttCatalyst, ttFormula, ttLog, ttSparkleStack
import queue, threading, time, copy


class ttDistillerFormula(ttFormula):
    def __init__(self, *args, **kwargs):
        sp_stck = ttSparkleStack()

        # Enable tracing strictly for this specific thread's stack
        sp_stck.trace_sync_calls = True

        # Prepare a buffer for traces occurring before the catalyst is born
        sp_stck.early_sync_traces = []

        super().__init__(*args, **kwargs)

    def creating_main_catalyst(self):
        # 2. Instantiate the Distiller instead of the regular Catalyst
        distiller = ttDistiller(name='tt_main_catalyst')

        # 3. Setup initial status dict so very early sync traces have a place to land
        distiller.active_status = {
            'status': 'starting',
            'start@': time.time(),
            'sparkle_trace': [],
        }
        # Flush the early buffered traces into the newly created Distiller
        return distiller


class ttDistiller(ttCatalyst):
    """
    The TaskTonic Test Harness
       The Distiller is the dedicated testing environment for the TaskTonic framework. Where the Catalyst
       is designed for high-speed, real-time production, the Distiller is its analytical counterpart,
       designed for controlled observation and debugging.
    """
    _tt_force_log_mode = ttLog.STEALTH

    def __init__(self, name='tt_main_catalyst', **kwargs):
        super().__init__(name=name, **kwargs)

    def start_sparkling(self):
        sp_stck = ttSparkleStack()
        sp_stck.catalyst = self

        self.thread_id = threading.get_ident()
        sp_stck.catalyst = self
        self.sparkling = True

    def sparkle(self,
                sparkle_count=None,
                timeout=None,
                till_state_in=None,
                till_sparkle_in=None,
                contract=None):

        status = {}
        sp_stck = ttSparkleStack()
        if self.sparkling:
            if contract is None:
                contract = {}

            def ccheck(item, default, ext=None, force_list=False):
                c = ext if ext is not None else contract.get(item, default)
                if force_list and not isinstance(c, list):
                    c = [c]
                contract[item] = c

            ccheck('timeout', 3600.0, timeout)
            ccheck('till_state_in', [], till_state_in, force_list=True)
            ccheck('till_sparkle_in', [], till_sparkle_in, force_list=True)
            ccheck('probes', [], force_list=True)

            # Always start a fresh status for every sparkle run
            status = {
                'status': 'running',
                'start@': time.time(),
                'sparkle_trace': [],
            }

            # Ingest early buffered sync traces (e.g., from formula initialization) if they exist
            if hasattr(self, 'early_sync_traces') and self.early_sync_traces:
                status['sparkle_trace'].extend(self.early_sync_traces)
                self.early_sync_traces = []

            # Temporarily bind for synchronous injections occurring *during* this loop
            self.active_status = status

            ending_at = time.time() + contract['timeout']

            while self.sparkling and not status.get('stop_condition', False):
                reference = time.time()
                next_timer_expire = 0.0
                while next_timer_expire == 0.0:
                    next_timer_expire = self.timers[0].check_on_expiration(reference) if self.timers else 60.0

                if reference + next_timer_expire > ending_at:
                    next_timer_expire = ending_at - reference
                    if next_timer_expire < 0.0:
                        next_timer_expire = 0.0

                try:
                    item = self.catalyst_queue.get(timeout=next_timer_expire)
                    instance, sparkle, args, kwargs, sp_stck.source = item

                    self.execute_with_testlog(instance, sparkle, args, kwargs, status, contract)

                    # Update the source in the sparkle stack so extra_sparkles (like state changes)
                    # are correctly attributed to the tonic that triggered them.
                    sp_stck.source = (instance, sparkle.__name__)

                    if sparkle_count:
                        sparkle_count -= 1

                    # State transitions must never be interrupted.
                    # Drain the extra_sparkles completely.
                    while self.extra_sparkles:
                        instance_ex, sparkle_ex, args_ex, kwargs_ex = self.extra_sparkles.pop(0)
                        self.execute_with_testlog(instance_ex, sparkle_ex, args_ex, kwargs_ex, status, contract)
                        if sparkle_count:
                            sparkle_count -= 1

                except queue.Empty:
                    pass

                if time.time() >= ending_at:
                    status.setdefault('stop_condition', []).append('timeout')
                if sparkle_count is not None and sparkle_count <= 0:
                    status.setdefault('stop_condition', []).append('sparkle_count')

        if not self.sparkling:
            status.update({'status': 'catalyst finished'})
            status.setdefault('stop_condition', []).append('catalyst finished')

        if hasattr(self, 'active_status'):
            del self.active_status
        status.update({'end@': time.time()})
        return status

    def execute_with_testlog(self, instance, sparkle, args, kwargs, status, contract):
        def _freeze_value(value):
            """
            Creates a static snapshot of a variable.
            Ensures dynamic objects are converted to their string representation.
            """
            type_name = type(value).__name__
            if type_name == 'ttLiquid':
                return str(value)

            if isinstance(value, dict):
                return {k: _freeze_value(v) for k, v in value.items()}

            if isinstance(value, (list, tuple)):
                return [_freeze_value(v) for v in value]

            if isinstance(value, (int, float, bool, str, type(None))):
                return value

            if isinstance(value, ttLiquid):
                return value.__str__()

            try:
                return copy.deepcopy(value)
            except:
                return str(value)

        # 1. Determine requested probes (tonic specific OR global fallback)
        tonic_contract = contract.get('tonics', {}).get(instance.name, {})
        requested_probes = tonic_contract.get('probes', contract.get('probes', []))

        sp_stck = ttSparkleStack()

        # 2. Freeze probes BEFORE sparkle execution
        probes_at_enter = {
            p: _freeze_value(getattr(instance, p))
            for p in requested_probes
            if hasattr(instance, p)
        }

        src = sp_stck.source
        step_status = {
            'id': instance.id,
            'tonic': instance.name,
            'sparkle': sparkle.__name__,
            'args': args,
            'kwargs': kwargs,
            'source': src,
            'source_id': sp_stck.source_tonic_id,
            'source_name': sp_stck.source_tonic_name,
            'source_sparkle': sp_stck.source_sparkle_name,
            'at_enter': {
                '@': time.time(),
                'state': instance.get_current_state_name(),
                'life_cycle': instance.life_cycle.name,
                'probes': probes_at_enter,
            }
        }

        # 3. Execute the Sparkle
        sp_stck.push(instance, sparkle.__name__)
        instance._execute_sparkle(sparkle, *args, **kwargs)
        sp_stck.pop()

        # 4. Freeze probes AFTER sparkle execution
        probes_at_exit = {
            p: _freeze_value(getattr(instance, p))
            for p in requested_probes
            if hasattr(instance, p)
        }

        step_status.update({
            'at_exit': {
                '@': time.time(),
                'state': instance.get_current_state_name(),
                'life_cycle': instance.life_cycle.name,
                'probes': probes_at_exit,
                'sparkling': self.sparkling,
            }
        })
        status['sparkle_trace'].append(step_status)

        # 5. Evaluate stop conditions
        just_executed = {
            'tonic': instance.name,
            'sparkle': sparkle.__name__
        }
        self._evaluate_contract(contract, status, just_executed)

    def _evaluate_contract(self, contract, status, just_executed):
        """
        Evaluates both global legacy conditions and the new per-tonic conditions.
        Applies an OR-logic within a single tonic (any condition met marks it as matched).
        Ensures tonics are only counted once per distiller run.
        """
        if 'contract_met' in status.get('stop_condition', []):
            return True

        # --- Legacy Global Conditions ---
        if just_executed['sparkle'] in contract.get('till_sparkle_in', []):
            status.setdefault('stop_condition', []).append(f"sparkle_trigger: [{just_executed['sparkle']}]")
            return True

        instance = self.ledger.get_tonic_by_name(just_executed['tonic'])
        if instance and instance.get_current_state_name() in contract.get('till_state_in', []):
            status.setdefault('stop_condition', []).append(f"state_trigger: [{instance.get_current_state_name()}]")
            return True

        # --- New Per-Tonic Advanced Conditions ---
        tonics_dict = contract.get('tonics', {})
        if not tonics_dict:
            return False

        # Determine target count
        target_count = contract.get('stop_match_count', 1)
        if target_count == 'all':
            target_count = len(tonics_dict)

        # Retrieve or initialize the persistent details tracking before the loop
        details = status.get('contract_details', {
            'match_count': 0,
            'target_count': target_count,
            'matched_tonics': {}
        })

        new_matches_found = 0

        for tonic_name, rules in tonics_dict.items():
            # Skip if this tonic has already fulfilled its contract in a previous sparkle
            if tonic_name in details['matched_tonics']:
                continue

            tonic = self.ledger.get_tonic_by_name(tonic_name)
            if not tonic:
                continue

            match_reasons = []

            # Condition 1: State Match
            if 'till_state_in' in rules:
                current_state = tonic.get_current_state_name()
                if current_state in rules['till_state_in']:
                    match_reasons.append(f"state: '{current_state}'")

            # Condition 2: Sparkle Match
            if 'till_sparkle_in' in rules:
                if tonic_name == just_executed['tonic'] and just_executed['sparkle'] in rules['till_sparkle_in']:
                    match_reasons.append(f"sparkle: '{just_executed['sparkle']}'")

            # Condition 3: Probe Match
            if 'stop_on_probe' in rules:
                for probe_name, expected_val in rules['stop_on_probe'].items():
                    if hasattr(tonic, probe_name) and getattr(tonic, probe_name) == expected_val:
                        match_reasons.append(f"probe: {probe_name} == {expected_val}")

            # If this tonic hit any of its rules, record it permanently
            if match_reasons:
                details['matched_tonics'][tonic_name] = match_reasons
                new_matches_found += 1

        # Apply the newly found matches to the persistent counter
        details['match_count'] += new_matches_found
        status['contract_details'] = details

        # Did we reach the required number of matched tonics?
        if details['match_count'] >= details['target_count']:
            status.setdefault('stop_condition', []).append('contract_met')
            return True

        return False

    def inject_sync_trace(self, instance, method_name, source):
        """
        Injects a trace entry into the log for synchronous methods like __init__.
        """
        if not hasattr(self, 'active_status'):
            return

        source_id = source[2] if source and len(source) > 2 else -1
        source_name = source[0].name if source and source[0] else 'None'
        source_sparkle = source[1] if source and len(source) > 1 else 'None'

        trace_entry = {
            'id': getattr(instance, 'id', -1),
            'tonic': getattr(instance, 'name', 'Unknown'),
            'sparkle': method_name,
            'source': source,
            'source_id': source_id,
            'source_name': source_name,
            'source_sparkle': source_sparkle,
            'at_enter': {
                '@': time.time(),
                'state': '--',
                'life_cycle': 'ínit',
                'probes': {},
            },
            'at_exit': {
                '@': time.time(),
                'state': '--',
                'life_cycle': 'init',
                'probes': {},
                'sparkling': getattr(self, 'sparkling', False),
            }
        }

        self.active_status.setdefault('sparkle_trace', []).append(trace_entry)

    def finish_distiller(self, timeout=0.5, contract=None):
        for liq in list(self.ledger.tonics.values()):
            if isinstance(liq, ttLiquid):
                liq.finish()
            elif isinstance(liq, self.ledger.Reservation):
                self.ledger.unregister(liq)

        stat = self.sparkle(timeout=timeout, contract=contract)

        # # Forced reset of the ledger to create a new singleton when distiller is restarted.
        # self.ledger._instance = None
        # self.ledger._singleton_init_done = False
        return stat

    def teardown_test_environment(self):
        """
        Officially tears down the TaskTonic environment for unit testing.
        It finishes the distiller, waits for background threads (like the SelectorService)
        to cleanly exit, and performs a hard reset of the ttLedger Singleton.
        """
        import time
        from TaskTonic import ttLedger

        # 1. Initiate standard shutdown
        self.finish_distiller()

        # 2. Force the Ledger reset and wait for dangling threads
        if ttLedger._instance:
            for t in list(ttLedger._instance.tonics.values()):
                if t and hasattr(t, 'sparkling') and t.id > 0:
                    start_t = time.time()
                    while t.sparkling and time.time() - start_t < 1.0:
                        time.sleep(0.01)

            # Clear out the administration
            ttLedger._instance.records = []
            ttLedger._instance.tonics = {}
            ttLedger._instance.formula = None

        # 3. Destroy the Singleton locks
        ttLedger._instance = None
        ttLedger._singleton_init_done = False

    def stat_print(self, statuses, filter=None):
        import time
        print('=== Sparkling ==')

        if isinstance(filter, int):
            filter = [filter]
        elif isinstance(filter, list):
            pass
        elif filter is None:
            pass
        else:
            raise TypeError('filter is not None, a number or a list of numbers')

        named_statuses = self._normalize_statuses(statuses)

        for name, status in named_statuses:
            if name:
                print(f"--- Note: {name} ---")

            for t in status.get('sparkle_trace', []):
                if filter is None or t['id'] in filter:
                    e = t['at_enter']
                    x = t['at_exit']
                    ts = e['@']
                    te = x['@']
                    l_ts = f'{time.strftime("%H%M%S", time.localtime(ts))}.{int((ts - int(ts)) * 1000):03d}'
                    l_te = f'{time.strftime("%H%M%S", time.localtime(te))}.{int((te - int(te)) * 1000):03d}'
                    l_duration = f'{(te - ts):2.3f}'
                    s = t['source']
                    src = (s[0].name if s[0] else 'None') + '.' + s[1]

                    print(
                        f"{t['id']:03d} - {t['tonic']}.{t['sparkle']} ( {t.get('args', [])}, {t.get('kwargs', {})} ) <-- {src}\n"
                        f"   at enter                                 at exit\n"
                        f"   {l_ts}                               {l_te}                               < {l_duration}s\n"
                        f"   {e['state']:.<40} {x['state']:.<40} < state"
                    )
                    pe = e.get('probes', {})
                    px = x.get('probes', {})
                    p = sorted(set(pe.keys()) | set(px.keys()))
                    for key in p:
                        print(f"   {str(pe.get(key, '-')):.<40} {str(px.get(key, '-')):.<40} < {key}")
                    print()

            dur = status.get("end@", 0) - status.get("start@", 0)
            print(
                f'>> stopped : {status.get("stop_condition", [])}, duration {dur:2.03f}s, Catalyst Status {status.get("status", "unknown")}')

    # =========================================================================
    # Markdown Report Generator API
    # =========================================================================

    def _normalize_statuses(self, statuses):
        """
        Normalizes input to a list of tuples: [(name_or_note, status_dict), ...]
        Handles:
        - Single status dictionary
        - List/Tuple of status dictionaries
        - Dictionary mapping names/notes to status dictionaries
        - Single tuple (name_or_note, status_dictionary)
        - List/Tuple of tuples [(name, dict), (name, dict)]
        """
        if isinstance(statuses, dict):
            if 'sparkle_trace' in statuses and 'status' in statuses:
                return [(None, statuses)]
            return list(statuses.items())

        elif isinstance(statuses, (list, tuple)):
            if not statuses:
                return []

            # Check if it is a single (name, trace) tuple directly passed
            if len(statuses) == 2 and (isinstance(statuses[0], str) or statuses[0] is None):
                if isinstance(statuses[1], dict) and 'sparkle_trace' in statuses[1]:
                    return [statuses]

            # Check if it is a sequence of tuples
            if isinstance(statuses[0], tuple):
                return list(statuses)

            # Otherwise, treat as a flat sequence of trace dictionaries
            return [(None, s) for s in statuses]

        return [(None, statuses)]
    def md_create(self, title="TaskTonic Distiller Report"):
        """Initializes a new markdown report."""
        self._md_document = [f"# {title}", ""]

    def md_add_txt(self, text):
        """Appends plain text or custom markdown to the report."""
        self._md_document.extend([text, ""])

    def md_add_ledger(self):
        """Appends the current state of the ledger as a code block."""
        dump = self.ledger.sdump()
        self._md_document.extend(["### Ledger Dump", "````text", dump, "````", ""])

    def md_add_mermaid_flow(self, statuses, test_names=None):
        """
        Generates a Mermaid sequence diagram based on the provided status log(s).
        Allows passing a list of tuples `[(note, status), ...]` to annotate the flow.
        """
        named_statuses = self._normalize_statuses(statuses)
        self._md_document.extend(["### Execution Flow", "````mermaid", "sequenceDiagram", "    autonumber"])

        participants = {}
        for name, status in named_statuses:
            for trace in status.get('sparkle_trace', []):
                participants[trace['id']] = trace['tonic']
                src_obj = trace['source'][0]

                if src_obj:
                    participants[trace['source_id']] = trace['source_name']

        self._md_document.append('    actor Tester as Tester')
        for key in sorted(participants.keys()):
            participant_name = participants[key]
            safe_alias = participant_name.replace(".", "_").replace(" ", "_")
            self._md_document.append(f'    participant {safe_alias} as {participant_name}')

        self._md_document.append("")

        # Create a valid Mermaid span (first actor, last actor) instead of a full list
        all_aliases = ["Tester"]
        for k in sorted(participants.keys()):
            all_aliases.append(participants[k].replace(".", "_").replace(" ", "_"))

        if len(all_aliases) > 1:
            span_str = f"{all_aliases[0]}, {all_aliases[-1]}"
        else:
            span_str = all_aliases[0]

        if test_names:
            if not isinstance(test_names, list):
                test_names = [test_names]
            for test_name in test_names:
                self._md_document.append(f"    Note over {span_str}: {test_name}")
            self._md_document.append("")

        for note_name, status in named_statuses:
            if note_name:
                self._md_document.append(f"    Note over {span_str}: {note_name}")
                self._md_document.append("")

            for trace in status.get('sparkle_trace', []):
                target_alias = trace['tonic'].replace(".", "_").replace(" ", "_")
                src_obj = trace['source'][0]

                if src_obj:
                    src_alias = src_obj.name.replace(".", "_").replace(" ", "_")
                else:
                    src_alias = "Tester"

                sparkle_name = trace['sparkle']
                self._md_document.append(f"    {src_alias}->>{target_alias}: {sparkle_name}")

                note = ""

                state_in = trace['at_enter']['state']
                state_out = trace['at_exit']['state']

                if state_in != state_out:
                    note += f"state: {state_in} -> {state_out}<br>"

                probes_in = trace['at_enter'].get('probes', {})
                probes_out = trace['at_exit'].get('probes', {})
                for probe_key in set(probes_in.keys()).union(probes_out.keys()):
                    val_in = probes_in.get(probe_key)
                    val_out = probes_out.get(probe_key)
                    if val_in != val_out:
                        note += f"{probe_key}: {val_in} -> {val_out}<br>"

                if note:
                    self._md_document.append(f"    note over {target_alias}: {note[:-4]}")

        self._md_document.extend(["````", ""])

    def md_add_trace_table(self, statuses):
        """
        Generates a detailed table of the sparkle trace log from multiple statuses.
        Includes relative execution time and life cycle changes.
        """
        named_statuses = self._normalize_statuses(statuses)
        self._md_document.extend([
            "### Sparkle Trace Log",
            "| Time | ID | Tonic | Sparkle | Source | State (In &rarr; Out) | Life Cycle (In &rarr; Out) | Duration |",
            "|---|---|---|---|---|---|---|---|"
        ])

        start_time = None
        for name, status in named_statuses:
            if start_time is None:
                start_time = self.ledger.formula.get('tasktonic/project/started@', 0)

            for trace in status.get('sparkle_trace', []):
                t_id = f"{trace['id']:03d}"
                tonic = trace['tonic']
                sparkle = trace['sparkle']
                src_obj = trace['source'][0]

                if src_obj:
                    src_str = f"{src_obj.name}.{trace['source'][1]}"
                else:
                    src_str = "TestCode"

                time_in = trace['at_enter']['@']
                relative_time = time_in - start_time
                time_str = f"+{relative_time:.3f}s"

                state_in = trace['at_enter']['state']
                state_out = trace['at_exit']['state']

                lc_in = trace['at_enter'].get('life_cycle', '-')
                lc_out = trace['at_exit'].get('life_cycle', '-')

                duration = trace['at_exit']['@'] - trace['at_enter']['@']

                row = (
                    f"| {time_str} | {t_id} | {tonic} | {sparkle} | {src_str} | "
                    f"{state_in} &rarr; {state_out} | {lc_in} &rarr; {lc_out} | {duration:.4f}s |"
                )
                self._md_document.append(row)

        self._md_document.append("")

        if named_statuses:
            last_status = named_statuses[-1][1]
            stop_conditions = ", ".join(last_status.get('stop_condition', []))
            self._md_document.extend([f"**Stop Conditions Met:** `{stop_conditions}`", ""])

    def md_add_contract_details(self, statuses):
        """Appends a table showing the evaluated contract stop conditions per tonic."""
        named_statuses = self._normalize_statuses(statuses)

        if not named_statuses:
            return

        last_status = named_statuses[-1][1]
        details = last_status.get('contract_details')
        if not details:
            return

        self._md_document.extend([
            "### Contract Evaluation Details",
            f"**Match Count:** {details.get('match_count', 0)} / {details.get('target_count', 'All')}",
            "",
            "| Tonic | Matched Reasons |",
            "|---|---|"
        ])

        for tonic, reasons in details.get('matched_tonics', {}).items():
            reasons_str = ", ".join(reasons)
            self._md_document.append(f"| {tonic} | {reasons_str} |")

        self._md_document.append("")

    def md_add_performance_top(self, statuses, top_n=5):
        """Appends a table of the slowest sparkles across all provided statuses."""
        named_statuses = self._normalize_statuses(statuses)
        timed_traces = []

        for name, status in named_statuses:
            for trace in status.get('sparkle_trace', []):
                duration = trace['at_exit']['@'] - trace['at_enter']['@']
                timed_traces.append((duration, trace))

        if not timed_traces:
            return

        timed_traces.sort(key=lambda x: x[0], reverse=True)
        top_traces = timed_traces[:top_n]

        self._md_document.extend([
            f"### Performance: Top {top_n} Slowest Sparkles",
            "| Duration | Tonic | Sparkle |",
            "|---|---|---|"
        ])

        for duration, trace in top_traces:
            self._md_document.append(f"| {duration:.4f}s | {trace['tonic']} | {trace['sparkle']} |")

        self._md_document.append("")

    def md_add_probe_history(self, statuses, sort_by_tonic=False, filter_tonics=None):
        """
        Appends a table showing the mutations of tracked probes during execution.
        Supports time tracking, sorting, and filtering by tonic name.
        """
        named_statuses = self._normalize_statuses(statuses)
        self._md_document.extend([
            "### Probe Mutations",
            "| Time | Tonic | Sparkle | Probe | Old Value | New Value |",
            "|---|---|---|---|---|---|"
        ])

        if filter_tonics and not isinstance(filter_tonics, list):
            filter_tonics = [filter_tonics]

        mutations = []
        start_time = None

        for name, status in named_statuses:
            if start_time is None:
                start_time = status.get('start@', 0.0)

            for trace in status.get('sparkle_trace', []):
                tonic_name = trace['tonic']

                if filter_tonics:
                    if tonic_name not in filter_tonics:
                        continue

                probes_in = trace['at_enter'].get('probes', {})
                probes_out = trace['at_exit'].get('probes', {})

                time_in = trace['at_enter']['@']
                relative_time = time_in - start_time

                for probe_key in set(probes_in.keys()).union(probes_out.keys()):
                    val_in = probes_in.get(probe_key)
                    val_out = probes_out.get(probe_key)

                    if val_in != val_out:
                        mutations.append({
                            'time': relative_time,
                            'tonic': tonic_name,
                            'sparkle': trace['sparkle'],
                            'probe': probe_key,
                            'val_in': val_in,
                            'val_out': val_out
                        })

        if sort_by_tonic:
            mutations.sort(key=lambda x: (x['tonic'], x['time']))

        if mutations:
            for m in mutations:
                time_str = f"+{m['time']:.3f}s"
                row = (
                    f"| {time_str} | {m['tonic']} | {m['sparkle']} | "
                    f"{m['probe']} | `{m['val_in']}` | `{m['val_out']}` |"
                )
                self._md_document.append(row)
        else:
            self._md_document.append("| - | - | - | No probe mutations detected | - | - |")

        self._md_document.append("")

    def md_get_output(self):
        """Returns the fully compiled markdown document as a string."""
        return "\n".join(getattr(self, '_md_document', ["*No markdown generated.*"]))

    def md_save_to_file(self, filepath):
        """Convenience method to save the markdown directly to a file."""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(self.md_get_output())
```

## `File: TaskTonic\ttTonicStore\__init__.py`
```python
from .ttDistiller import ttDistiller, ttDistillerFormula
from .ttStore import ttStore
from .ttTimerScheduled import (ttTimerEveryYear, ttTimerEveryMonth, ttTimerEveryWeek, ttTimerEveryDay,
                               ttTimerEveryHour, ttTimerEveryMinute)

# Optional imports for PySide6
try:
    from .ttPyside6Ui import ttPyside6Ui
    from .ttPysideWidget import ttPysideWindow, ttPysideWidget
except ImportError:
    pass

# Optional imports for Tkinter
try:
    from .ttTkinterUi import ttTkinterUi
    from .ttTkinterWidget import ttTkinterFrame
except ImportError:
    pass
```

## `File: TaskTonic\ttTonicStore\ttPysideWidget.py`
```python
import re
from PySide6.QtWidgets import QWidget, QMainWindow
from PySide6.QtCore import QObject, Qt

from .. import ttLedger, ttSparkleStack
from ..ttLiquid import __ttLiquidMeta
from ..ttTonic import ttTonic

# Dynamische resolutie van de Qt Metaclass
PySideMeta = type(QObject)


class ttPysideMeta(__ttLiquidMeta, PySideMeta):
    """
    Lost het metaclass conflict op tussen TaskTonic (ttEssence) en PySide6 (QObject).
    """
    pass

class ttPysideMixin:
    """
    Voegt de 'ttqt' functionaliteit toe aan widgets.
    """

    def _get_custom_prefixes(self):
        """
        Hook voor ttTonic. Retourneert onze prefix en de binder methode.
        """
        # We gebruiken de SmartPrefix om compatibel te zijn met de logica in ttTonic
        return {'ttqt': self._bind_qt_event}

    def _bind_qt_event(self, prefix, sparkle_name):
        """
        Deze methode wordt door ttTonic aangeroepen voor elke gevonden 'ttqt' method.
        sparkle_name is de naam van de 'interface method' (bijv. ttqt__btn__clicked)
        die ttTonic al heeft omgezet naar een queue-wrapper.
        """
        # 1. Parse de naam: ttqt__(widget)__(signaal)
        # We halen 'ttqt__' eraf.
        base_name = sparkle_name[6:]  # len('ttqt__') == 6

        # We zoeken de LAATSTE dubbele underscore om widget en signaal te scheiden.
        # Dit staat toe dat widget namen zelf dubbele underscores bevatten (bv. self.main__btn).
        if "__" not in base_name:
            raise RuntimeError(f"Invalid naming for sparkle '{sparkle_name}'. Expected ttqt__widget__signal.")

        w_name, s_name = base_name.rsplit("__", 1)

        # 2. Vind het widget
        if not hasattr(self, w_name):
            # Dit kan gebeuren als de UI nog niet is opgebouwd bij init.
            # Zorg dat setup_ui() wordt aangeroepen vòòr super().__init__().
            raise RuntimeError(f"Widget '{w_name}' not found during binding of '{sparkle_name}'.")

        widget = getattr(self, w_name)

        # 3. Vind het signaal
        if not hasattr(widget, s_name):
            raise RuntimeError(f"Error: Signal '{s_name}' not found on '{w_name}'.")

        signal = getattr(widget, s_name)

        # 4. Haal de wrapper op die ttTonic heeft gemaakt
        # Deze wrapper zet de taak op de queue.
        tonic_wrapper = getattr(self, sparkle_name)

        # 5. Verbinden!
        try:
            signal.connect(tonic_wrapper)
        except Exception as e:
            raise RuntimeError(f"[ttPyside] Failed to connect {sparkle_name}: {e}")


class ttPysideWidget(ttPysideMixin, QWidget, ttTonic, metaclass=ttPysideMeta):
    def __init__(self, parent=None, **kwargs):
        ttTonic.__init__(self, **kwargs)

        qt_parent = parent
        tt_context = ttSparkleStack().get_tonic()
        if qt_parent is None and isinstance(tt_context, QWidget):
            qt_parent = tt_context

        QWidget.__init__(self, qt_parent)
        self.setup_ui()

    def setup_ui(self):
        pass

    def closeEvent(self, event):
        if self.life_cycle.isfinishing():
            event.accept()
        else:
            event.ignore()
            self.finish()

    def ttse__on_finished(self):
        # self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.deleteLater()


class ttPysideWindow(ttPysideMixin, QMainWindow, ttTonic, metaclass=ttPysideMeta):
    def __init__(self, parent=None, **kwargs):
        ttTonic.__init__(self, **kwargs)

        qt_parent = parent
        tt_base = self.base

        if qt_parent is None and isinstance(tt_base, QWidget):
            qt_parent = tt_base

        QMainWindow.__init__(self, qt_parent)

    def closeEvent(self, event):
        if self.life_cycle.isfinishing():
            event.accept()
        else:
            event.ignore()
            self.ttse__on_close_event()

    def ttse__on_close_event(self):
        self.ttsc__finish()

    def ttse__on_finished(self):
        # self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.close()
```

## `File: TaskTonic\ttTonicStore\ttPyside6Ui.py`
```python
# ttPyside6Ui.py
import sys, queue, time
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QObject, QEvent, QCoreApplication, QTimer

from .. import ttSparkleStack
from ..ttCatalyst import ttCatalyst
from .ttPysideWidget import ttPysideMeta


class SparkleEvent(QEvent):
    EVENT_TYPE = QEvent.Type(QEvent.registerEventType())

    def __init__(self, payload):
        super().__init__(SparkleEvent.EVENT_TYPE)
        self.payload = payload


class PysideQueue(queue.SimpleQueue):
    def __init__(self, catalyst_ui):
        super().__init__()
        self.catalyst_ui = catalyst_ui

    def put(self, item, block=True, timeout=None):
        super().put(item, block, timeout)
        event = SparkleEvent(item)
        QCoreApplication.postEvent(self.catalyst_ui, event)


class ttPyside6Ui(ttCatalyst, QObject, metaclass=ttPysideMeta):
    def __init__(self, name=None, app_args=None):
        ttCatalyst.__init__(self, name=name)
        QObject.__init__(self)
        if QApplication.instance():
            self.app = QApplication.instance()
        else:
            self.app = QApplication(app_args or sys.argv)

        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setSingleShot(True)
        self._heartbeat_timer.timeout.connect(self._on_qt_timer_timeout)

    def new_catalyst_queue(self):
        return PysideQueue(catalyst_ui=self)

    def start_sparkling(self):
        if self.id != 0:
            raise RuntimeError(f'{self.__class__.__name__} must be a main catalyst (id==0)')

        self._schedule_next_timer()
        ttSparkleStack().catalyst = self

        self.app.exec()
        super().sparkle()  # finish last TaskTonic calls (if any) after ui ended

    def customEvent(self, event):
        if event.type() == SparkleEvent.EVENT_TYPE:
            sp_stck = ttSparkleStack()
            try:
                item = self.catalyst_queue.get_nowait()
                instance, sparkle, args, kwargs, sp_stck.source = item
                sp_name = sparkle.__name__
                sp_stck.push(instance, sp_name)
                instance._execute_sparkle(sparkle, *args, **kwargs)
                sp_stck.pop()

                sp_stck.source = (instance, sp_name)
                self._process_extra_sparkles()

            except queue.Empty:
                # Idle moment: queue is empty, so we perform exactly 1 cleanup chunk
                if self.ledger.cleanup_pending():
                    self.ledger.do_cleanup()
            except RuntimeError as e:
                # Vangt "Internal C++ object already deleted" veilig op
                # en voorkomt dat de hele Catalyst queue vastloopt!
                print(f"[ttPyside6Ui] Warning: Ignored execution on deleted widget: {e}")
            except Exception as e:
                # Verkeerde Python string-raise gerepareerd
                raise RuntimeError(f"[ttPyside6Ui] Critical TaskTonic Error: {e}")
            finally:
                self._schedule_next_timer()
            event.accept()
        else:
            super().customEvent(event)

    def _process_extra_sparkles(self):
        sp_stck = ttSparkleStack()
        while self.extra_sparkles:
            payload = self.extra_sparkles.pop(0)
            instance, sparkle, args, kwargs = payload
            sp_stck.push(instance, sparkle.__name__)
            instance._execute_sparkle(sparkle, *args, **kwargs)
            sp_stck.pop()

    def _schedule_next_timer(self):
        reference = time.time()
        next_timer_expire = 0.0
        while next_timer_expire == 0.0:
            next_timer_expire = self.timers[0].check_on_expiration(reference) if self.timers else 60

        # Yield to Qt event loop, but force a fast wakeup if cleanup is pending
        if self.ledger.cleanup_pending():
            next_timer_expire = min(next_timer_expire, 0.001)

        self._heartbeat_timer.stop()

        if next_timer_expire > 0.0:
            ms = max(0, int(next_timer_expire * 1000))
            self._heartbeat_timer.start(ms)

    def _on_qt_timer_timeout(self):
        # Kickstart a cleanup cycle if needed when a timer expires
        if self.catalyst_queue.empty() and self.ledger.cleanup_pending():
            QCoreApplication.postEvent(self, SparkleEvent(None))

        self._schedule_next_timer()
```

## `File: TaskTonic\ttTonicStore\ttStore.py`
```python
# ------------------------------------------------------------------------------
# Class: ttStore (TaskTonic Service Wrapper)
# ------------------------------------------------------------------------------

from TaskTonic import ttTonic, ttTimerSingleShot
from ..internals.Store import Store, Item

class ttStore(ttTonic, Store):
    """
    TaskTonic specific wrapper that integrates Store with the Ledger.
    Defined as a Singleton Service via _tt_is_service.
    """

    # Determines service name in ttEssenceMeta logic
    _tt_is_service = True

    def __init__(self, *args, **kwargs):
        ttTonic.__init__(self, *args, **kwargs)
        Store.__init__(self)

    def _init_service(self, *args, **kwargs):
        """Called every time the service is requested/accessed via ledger."""
        pass

    def ttse__on_remove_service_base(self, base):
        if base:
            self.unsubscribe(base)


```

## `File: TaskTonic\ttTonicStore\ttTimerScheduled.py`
```python
import time
import calendar as cal
import bisect
from TaskTonic.ttTimer import ttTimer


def stime(t):
    tm = time.localtime(t)
    return f'{ttTimerScheduled.days[tm.tm_wday + 7]} {tm.tm_year:04d}-{tm.tm_mon:02d}-{tm.tm_mday:02d} ' \
           f'{tm.tm_hour:02}:{tm.tm_min:02}:{tm.tm_sec:02}'


class ttTimerScheduled(ttTimer):
    months = [
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",

        "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"
    ]
    days = [
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        "mon", "tue", "wed", "thu", "fri", "sat", "sun"
    ]

    def __init__(self, name=None,
                 month=None, week=None, day=None, in_week=None, hour=None, minute=None, second=None,
                 time_str=None, t_units=3, sparkle_back=None):
        super().__init__(name=name, sparkle_back=sparkle_back)
        if month is not None or week is not None:  # year period
            self._month = None
            self._week = None
            if isinstance(month, int):
                if week is not None:
                    raise ValueError(f'Both month and week given')
                if month < 1 or month > 12:
                    raise ValueError(f'Invalid month (1..12) "{month}"')
                self._month = month
            elif isinstance(month, str):
                if week is not None:
                    raise ValueError(f'Both month and week given')
                month = month.strip().lower()
                if month in self.months:
                    self._month = self.months.index(month) % 12 + 1
                else:
                    raise ValueError(f'Invalid day "{month}"')
            elif isinstance(week, int):
                if month is not None:
                    raise ValueError(f'Both month and week given')
                if week < 1 or week > 53:
                    raise ValueError(f'Invalid week (1..53) "{month}"')
                self._week = week

            else:
                raise ValueError(f'Invalid month or week "{month}" - "{week}"')

        if day is not None:
            self._day = None
            self._in_week = None
            if isinstance(day, int):
                self._day = day
                if day < -31 or day > 31:
                    raise ValueError(f'Invalid day (1..31 or -1..-31) "{day}"')
            elif isinstance(day, str):
                day = day.strip().lower()
                if day in self.days:
                    self._day = self.days.index(day) % 7
                    if in_week is None:
                        in_week = 1  # default when day name given
                else:
                    raise ValueError(f'Invalid day "{day}"')
            else:
                raise ValueError(f'Invalid day "{day}"')
            if in_week is not None:
                self._in_week = in_week
                if self._day > 6:
                    raise ValueError(f'Invalid day (0..6 when in_week given) "{day}"')

        if isinstance(hour, int):
            if t_units < 3:
                raise ValueError(f'to many time elements hour:00:00')
            self._hour = hour
            self._minute = 0
            self._second = 0
        elif hour is not None:
            raise ValueError(f'hour must be an integer')

        if isinstance(minute, int):
            if t_units < 2:
                raise ValueError(f'to many time elements minute:00')
            self._minute = minute
            self._second = 0
        elif minute is not None:
            raise ValueError(f'minute must be an integer')

        if isinstance(second, (int, float)):
            self._second = second
        elif second is not None:
            raise ValueError(f'second must be an integer or float')
        if isinstance(time_str, str):
            tu = time_str.split(':')
            try:
                tl = [int(u) for u in tu]
                while len(tl) < t_units:
                    tl.append(0)
                if len(tl) > t_units:
                    raise ValueError(f'to many time elements "{time_str}"')
                if len(tl) == 1:
                    self._second = tl[0]
                elif len(tl) == 2:
                    self._minute, self._second = tl
                elif len(tl) == 3:
                    self._hour, self._minute, self._second = tl

            except ValueError as e:
                raise ValueError(f'Invalid time_str "{e}"')
        elif time_str is not None:
            raise ValueError(f'time_str must be an string')
        self.start()

    def __str__(self):
        s = (self.__class__.__name__[:20]).ljust(21)
        if hasattr(self, "_month") and self._month is not None:
            s += self.months[self._month - 1]
            if hasattr(self, "_in_week") and self._in_week is not None:
                s += f', {self.days[self._day]} {self._in_week}'
            else:
                s += " " + str(self._day)
        elif hasattr(self, "_week") and self._week is not None:
            s += "week " + str(self._week) + ", " + self.days[self._day]
        elif hasattr(self, "_day") and self._day is not None:
            if self._in_week is not None:
                s += f'{self.days[self._day]}{f", {self._in_week}" if self._in_week > 0 else ""}'
            else:
                s += "day " + str(self._day)
        s = s.ljust(45)
        s += f'{self._hour:02}:' if hasattr(self, "_hour") else "   "
        s += f'{self._minute:02}:' if hasattr(self, "_minute") else "   "
        s += f'{self._second:02}' if hasattr(self, "_second") else "  "
        s += f',  expires @ {stime(self.expire) if self.expire >=0 else "-1"}'

        return s

    def reload_on_expire(self, reference_time):
        self.catalyst.timers.remove(self)
        self.next_trigger(reference_time)
        bisect.insort(self.catalyst.timers, self)


    def start(self):
        if self.id == -1: raise RuntimeError(f'Cannot start a finished timer')
        if self.expire == -1:
            self.expire = 0
            n = time.time()
            self.next_trigger(n)
            if self.expire <= n:  # after first time initialisation expire time can buy in the past; recalculate
                self.next_trigger(n)
            bisect.insort(self.catalyst.timers, self)
        else:
            raise RuntimeError(f"Can't start a running timer ({self})")
        return self

    def restart(self):
        if self.expire == -1:
            self.start()

    def next_trigger(self, now):
        raise RuntimeError('next_trigger must be overridden')

    def ts_replace(self, ts, year=None, month=None, day=None, hour=None, minute=None, second=None):
        return time.struct_time((ts.tm_year if year is None else year,
                                 ts.tm_mon if month is None else month,
                                 ts.tm_mday if day is None else day,
                                 ts.tm_hour if hour is None else hour,
                                 ts.tm_min if minute is None else minute,
                                 ts.tm_sec if second is None else second, -1, -1, -1))

    def ts_add_time(self, ts, week=0, day=0, hour=0, minute=0, second=0):
        return time.localtime(time.mktime(ts) + week * 604800 + day * 86400 + hour * 3600 + minute * 60 + second)


class ttTimerEveryYear(ttTimerScheduled):
    def __init__(self, name=None,
                 month=None, week=None, day=None, in_week=None, hour=0, minute=0, second=0,
                 time_str=None, sparkle_back=None):
        super().__init__(name=name,
                         month=month, week=week, day=day, in_week=in_week, hour=hour, minute=minute, second=second,
                         time_str=time_str, sparkle_back=sparkle_back)

    def next_trigger(self, now):
        m = 1 if self._month is None else self._month
        if self.expire == 0:
            n = time.localtime(now)
            t = time.struct_time((n.tm_year, m, 1, self._hour, self._minute, self._second, -1, -1, -1))
        else:
            t = time.localtime(
                self.expire +
                (0 if self._month is not None else
                 (((7 * 24 * 3600) if self._week == 1 else 0) - ((14 * 24 * 3600) if self._week >= 52 else 0)))
            )
            t = self.ts_replace(t, year=t.tm_year + 1, month=m, day=1)
        first_day, days_in_month = cal.monthrange(t.tm_year, t.tm_mon)

        if self._month is None:  # by week
            t = self.ts_add_time(t, week=self._week - 1, day=self._day + 3 - (first_day + 3) % 7)
            t = self.ts_replace(t, hour=self._hour, minute=self._minute, second=self._second)

        else:  # by month
            if self._in_week is None:  # day in month
                if self._day > 0:
                    t = self.ts_replace(t, day=min(days_in_month, self._day))
                else:
                    t = self.ts_replace(t, day=max(1, days_in_month + self._day + 1))
            else:  # weekday
                wday_first_in_month = 1 + (7 + self._day - first_day) % 7
                wday_last_in_month = wday_first_in_month + (days_in_month - wday_first_in_month) // 7 * 7
                if self._in_week > 0:
                    t = self.ts_replace(t, day=min(wday_last_in_month, wday_first_in_month + (self._in_week - 1) * 7),
                                        hour=self._hour)
                else:
                    t = self.ts_replace(t, day=max(wday_first_in_month, wday_last_in_month - (-self._in_week - 1) * 7),
                                        hour=self._hour)
        self.expire = time.mktime(t)


class ttTimerEveryMonth(ttTimerScheduled):
    def __init__(self, name=None,
                 day=None, in_week=None, hour=0, minute=0, second=0,
                 time_str=None, sparkle_back=None):
        super().__init__(name=name,
                         month=None, week=None, day=day, in_week=in_week, hour=hour, minute=minute, second=second,
                         time_str=time_str, sparkle_back=sparkle_back)

    def next_trigger(self, now):
        if self.expire == 0:
            n = time.localtime(now)
            t = time.struct_time((n.tm_year, n.tm_mon, 1, self._hour, self._minute, self._second, -1, -1, -1))
        else:
            t = time.localtime(self.expire + 31 * 86400)  # next month
            t = self.ts_replace(t, day=1, hour=self._hour, minute=self._minute, second=self._second)
        first_day, days_in_month = cal.monthrange(t.tm_year, t.tm_mon)

        if self._in_week is None:  # day in month
            if self._day > 0:
                t = self.ts_replace(t, day=min(days_in_month, self._day))
            else:
                t = self.ts_replace(t, day=max(1, days_in_month + self._day + 1))
        else:  # weekday
            wday_first_in_month = 1 + (7 + self._day - first_day) % 7
            wday_last_in_month = wday_first_in_month + (days_in_month - wday_first_in_month) // 7 * 7
            if self._in_week > 0:
                t = self.ts_replace(t, day=min(wday_last_in_month, wday_first_in_month + (self._in_week - 1) * 7),
                                    hour=self._hour)
            else:
                t = self.ts_replace(t, day=max(wday_first_in_month, wday_last_in_month - (-self._in_week - 1) * 7),
                                    hour=self._hour)

        self.expire = time.mktime(t)


class ttTimerEveryWeek(ttTimerScheduled):
    def __init__(self, name=None,
                 day=None, hour=0, minute=0, second=0,
                 time_str=None, sparkle_back=None):
        super().__init__(name=name,
                         month=None, week=None, day=day, in_week=0, hour=hour, minute=minute, second=second,
                         time_str=time_str, sparkle_back=sparkle_back)

    def next_trigger(self, now):
        if self.expire > 0:
            self.expire = time.mktime(self.ts_replace(time.localtime(self.expire + 604800), hour=self._hour))
        else:
            n = time.localtime(now)
            t = time.localtime(now + (7 + self._day - n.tm_wday) % 7 * 86400)
            t = self.ts_replace(t, hour=self._hour, minute=self._minute, second=self._second)
            self.expire = time.mktime(t)


class ttTimerEveryDay(ttTimerScheduled):
    def __init__(self, name=None,
                 hour=0, minute=0, second=0,
                 time_str=None, sparkle_back=None):
        super().__init__(name=name,
                         month=None, week=None, day=None, in_week=None, hour=hour, minute=minute, second=second,
                         time_str=time_str, sparkle_back=sparkle_back)

    def next_trigger(self, now):
        if self.expire > 0:
            self.expire = time.mktime(self.ts_replace(time.localtime(self.expire + 86400), hour=self._hour))
        else:
            n = time.localtime(now)
            t = self.ts_replace(n, hour=self._hour, minute=self._minute, second=self._second)
            self.expire = time.mktime(t)


class ttTimerEveryHour(ttTimerScheduled):
    def __init__(self, name=None,
                 minute=0, second=0,
                 time_str=None, sparkle_back=None):
        super().__init__(name=name,
                         month=None, week=None, day=None, in_week=None, hour=None, minute=minute, second=second,
                         time_str=time_str, t_units=2, sparkle_back=sparkle_back)

    def next_trigger(self, now):
        if self.expire > 0:
            self.expire += 3600
        else:
            self.expire = now // 3600 * 3600 + self._minute * 60 + self._second


class ttTimerEveryMinute(ttTimerScheduled):
    def __init__(self, name=None,
                 second=0,
                 time_str=None, sparkle_back=None):
        super().__init__(name=name,
                         month=None, week=None, day=None, in_week=None, hour=None, minute=None, second=second,
                         time_str=time_str, t_units=1, sparkle_back=sparkle_back)

    def next_trigger(self, now):
        if self.expire > 0:
            self.expire += 60
        else:
            self.expire = now // 60 * 60 + self._second

```

## `File: TaskTonic\ttTonicStore\ttTkinterUi.py`
```python
import os
import sys

# Re-route the Tcl/Tk libraries to the base Python installation
base_prefix = getattr(sys, "base_prefix", sys.prefix)
os.environ['TCL_LIBRARY'] = os.path.join(base_prefix, 'tcl', 'tcl8.6')
os.environ['TK_LIBRARY'] = os.path.join(base_prefix, 'tcl', 'tk8.6')

import tkinter as tk
import queue
import time
from .. import ttSparkleStack
from ..ttCatalyst import ttCatalyst


class TkinterQueue(queue.SimpleQueue):
    def __init__(self, catalyst_ui):
        super().__init__()
        self.catalyst_ui = catalyst_ui
        self.root = catalyst_ui.root

    def put(self, item, block=True, timeout=None):
        super().put(item, block, timeout)
        # Genereer een thread-safe virtueel event om de mainloop te triggeren
        self.root.event_generate("<<SparkleEvent>>", when="tail")


class ttTkinterUi(ttCatalyst):
    def __init__(self, name=None):
        self.root = tk.Tk()
        super().__init__(name=name)

        # Koppel het virtuele event aan de custom Sparkle verwerker
        self.root.bind("<<SparkleEvent>>", self.customEvent)
        self._timer_id = None

    def new_catalyst_queue(self):
        return TkinterQueue(catalyst_ui=self)

    def start_sparkling(self):
        if self.id != 0:
            raise RuntimeError(f'{self.__class__.__name__} must be a main catalyst (id==0)')

        self._schedule_next_timer()
        ttSparkleStack().catalyst = self

        self.root.mainloop()
        super().sparkle()  # Verwerk overgebleven TaskTonic calls als het scherm sluit

    def customEvent(self, event=None):
        sp_stck = ttSparkleStack()
        try:
            item = self.catalyst_queue.get_nowait()
            instance, sparkle, args, kwargs, sp_stck.source = item
            sp_name = sparkle.__name__

            sp_stck.push(instance, sp_name)
            instance._execute_sparkle(sparkle, *args, **kwargs)
            sp_stck.pop()

            sp_stck.source = (instance, sp_name)
            self._process_extra_sparkles()

        except queue.Empty:
            pass
        except Exception as e:
            print(f"[ttTkinterUi] Error: {e}")
        finally:
            self._schedule_next_timer()

    def _process_extra_sparkles(self):
        sp_stck = ttSparkleStack()
        while self.extra_sparkles:
            payload = self.extra_sparkles.pop(0)
            instance, sparkle, args, kwargs = payload
            sp_stck.push(instance, sparkle.__name__)
            instance._execute_sparkle(sparkle, *args, **kwargs)
            sp_stck.pop()

    def _schedule_next_timer(self):
        reference = time.time()
        next_timer_expire = 0.0
        while next_timer_expire == 0.0:
            next_timer_expire = self.timers[0].check_on_expiration(reference) if self.timers else 60.0

        if self._timer_id is not None:
            self.root.after_cancel(self._timer_id)
            self._timer_id = None

        if next_timer_expire > 0.0:
            ms = max(0, int(next_timer_expire * 1000))
            if ms > 60000: ms = 60000  # Max 1 minuut wachten als er geen timers zijn
            self._timer_id = self.root.after(ms, self._on_tk_timer_timeout)

    def _on_tk_timer_timeout(self):
        self._schedule_next_timer()

        # TaskTonic/ttTonicStore/ttTkinterUi.py

    def ttse__on_finished(self):
        # Als de Catalyst écht klaar is met z'n queues,
        # sluiten we pas het Tkinter fundament af.
        if self.root:
            try:
                self.root.destroy()
            except tk.TclError:
                pass
        super().ttse__on_finished()
```

## `File: TaskTonic\ttTonicStore\ttTkinterWidget.py`
```python
import tkinter as tk
from .. import ttSparkleStack
from ..ttTonic import ttTonic


class ttTkinterMixin:
    """
    Voegt de 'tttk' functionaliteit toe aan Tkinter widgets.
    """

    def _get_custom_prefixes(self):
        return {'tttk': self._bind_tk_event}

    def _bind_tk_event(self, prefix, sparkle_name):
        # Format: tttk__widget_name__event_or_command
        base_name = sparkle_name[6:]  # Haal 'tttk__' eraf

        if "__" not in base_name:
            raise RuntimeError(f"Invalid naming for sparkle '{sparkle_name}'. Expected tttk__widget__event.")

        w_name, e_name = base_name.rsplit("__", 1)

        if not hasattr(self, w_name):
            raise RuntimeError(f"Widget '{w_name}' not found during binding of '{sparkle_name}'.")

        widget = getattr(self, w_name)
        tonic_wrapper = getattr(self, sparkle_name)

        # Bepaal of het een attribuut 'command' is of een reguliere event binding
        if e_name == "command":
            widget.configure(command=tonic_wrapper)
        else:
            # Bijv. e_name == "<Button-1>" of "<Return>"
            widget.bind(e_name, tonic_wrapper)


class ttTkinterFrame(ttTkinterMixin, tk.Frame, ttTonic):
    def __init__(self, parent=None, **kwargs):
        if getattr(self, '_ui_init_done', False):
            return

        ttTonic.__init__(self, **kwargs)

        tk_parent = parent
        tt_context = ttSparkleStack().get_tonic()

        # Vind de juiste master/parent
        if tk_parent is None and isinstance(tt_context, (tk.Tk, tk.Frame)):
            tk_parent = tt_context
        elif tk_parent is None and hasattr(self.base, 'root'):
            tk_parent = self.base.root

        tk.Frame.__init__(self, tk_parent)
        self.setup_ui()
        self._ui_init_done = True

    def setup_ui(self):
        """Override deze functie om je widgets aan te maken"""
        pass

```

## `File: TaskTonic\ttTonicStore\_design_sepc_continued.md`
# TaskTonic Network Architecture Guide

This document outlines the four-layer network stack in the TaskTonic framework. It provides a blueprint for building persistent connections, such as WebSocket clients, and custom data protocols like String, Dict, and JSON.

## The Four-Layer Architecture

TaskTonic uses a strict separation of concerns to maximize code reusability across servers and clients.

### Layer 1 (L1) - Transport
Handles raw OS-level socket I/O using non-blocking selectors. It knows nothing about the data it transmits.
*   **Components:** `ttL1TcpListener` (for accepting server connections), `ttL1TcpSocketHandler` (for active client/server data streams).
*   **Responsibilities:** Reading bytes from the network, writing bytes to the network, and managing connection drops or retries.

### Layer 2 (L2) - Framing & Parsing
The extraction layer. It buffers raw bytes from L1 and slices them into complete, logical messages (frames).
*   **Components:** `ttL2HttpParser`, `ttL2JsonParser`, `ttL2StringParser`.
*   **Responsibilities:** Detecting the start and end of a message to prevent data fragmentation.
*   **Strategies:**
    *   **Delimiter-based:** (Used for String/JSON). Reads until a specific byte is found (e.g., `\n` or `\0`).
    *   **Length-prefixed:** (Used for Binary/Dict/WebSocket). Reads a fixed-size header to determine the exact payload length, then waits for exactly that many bytes.

### Layer 3 (L3) - Protocol
The state machine engine. It enforces protocol rules, handles timeouts, and routes cleanly parsed data to the user application.
*   **Components:** `ttL3HttpProtocol`, `ttL3HttpClientProtocol`, `ttL3WsClientProtocol`.
*   **Responsibilities:** Connection handshakes, keep-alive pings, converting Python objects to L2-compatible bytes (and vice versa), and protocol-specific routing.

### Layer 4 (L4) - User API
The high-level user interface. This is the code the end-user interacts with.
*   **Components:** `ttTcpServer`, `ttWsClient`, `ttTcpClient`.
*   **Responsibilities:** Providing easy-to-use hooks (e.g., `ttse__on_start`, `ttse__ws_rcv_data`) without exposing the underlying socket mechanics.

---

## Implementing Data Protocols (String, JSON, Dict)

To build persistent TCP connections for custom data, you need to pair an L2 Parser with an L3 Protocol.

### 1. The String Protocol
*   **L2 (`ttL2StringParser`):** Uses a delimiter (e.g., `\n`). It buffers bytes until it finds the delimiter, decodes the chunk to UTF-8, and passes the complete string to L3.
*   **L3 (`ttL3StringProtocol`):** Receives the string. It can offer simple routing (e.g., if the string starts with `"CMD:"`, route to a specific command handler in L4).

### 2. The JSON Protocol
*   **L2 (`ttL2JsonParser`):** Similar to the String parser, it uses a delimiter (like `\n` or `\0`) to frame the data. Relying purely on counting `{` and `}` is not recommended due to escape characters.
*   **L3 (`ttL3JsonProtocol`):** Receives the complete JSON string from L2, calls `json.loads()`, and passes the resulting Python dictionary to L4. It catches JSON decoding errors and can send an error response back.

### 3. The Dict Protocol (Binary/Pickle/MessagePack)
*   **L2 (`ttL2DictParser`):** Uses a Length-Prefixed approach. It reads the first 4 bytes to determine the payload size (e.g., an integer representing 512 bytes). It buffers until exactly 512 bytes are received, then passes the binary payload to L3.
*   **L3 (`ttL3DictProtocol`):** Receives the binary payload, deserializes it (using `pickle`, `msgpack`, or similar), and delivers a native Python dictionary to L4.

---

## Blueprint: WebSocket Client

The WebSocket client utilizes the existing TCP connection handler but requires a specific L3 Protocol to manage the handshake and a masking mechanism for outgoing data.

1.  **L1 Transport:** Uses `ttL1TcpSocketHandler` in 'client' mode.
2.  **L3 Protocol (`ttL3WsClientProtocol`):**
    *   Generates a random base64 `Sec-WebSocket-Key`.
    *   Sends an HTTP GET request with `Upgrade: websocket`.
    *   Validates the server's HTTP 101 response.
    *   Instructs the L2 Parser to switch to WebSocket mode.
    *   **Crucial:** Applies a 4-byte mask to all outgoing WebSocket frames before sending them to L2 (as required by RFC 6455 for clients).
3.  **L4 API (`ttWsClient`):** Exposes `ttse__ws_connected`, `ttse__ws_rcv_data`, and `ttsc__send_message` to the developer.

---

## TaskTonic Framework: Dos & Don'ts

*   **Do:** Ensure all code, class names, variables, and comments are written exclusively in English.
*   **Do:** Start all statements inside a control block (like `if`, `for`, `while`) on a new, properly indented line. Never place code on the same line as the colon.
*   **Do:** Enforce a strict maximum line length of 120 characters across the framework to maintain readability.
*   **Do:** Always wrap markdown code blocks in exactly four backticks.
*   **Do:** Use the `Protocol` suffix for all Layer 3 classes to clearly distinguish them from Layer 4 `Session` classes.
*   **Don't:** Mix protocol state logic (L3) with framing logic (L2). Keep the layers strictly isolated.

---

## `File: TaskTonic\ttTonicStore\ttNetworking\__init__.py`
```python
from .ttSelectorService import SelectorService
from .ttTcpSockets import TcpServer, TcpSocketHandler, TcpStrSocketHandler, TcpDictSocketHandler
from .ttUdpSockets import UdpSocketHandler, UdpDictSocketHandler
from .ttHttpSockets import HttpServerHandler, HttpClientHandler


```

## `File: TaskTonic\ttTonicStore\ttNetworking\ttSelectorService.py`
```python
# TaskTonic/ttTonicStore/ttNetworking/ttL0SelectorService.py

from TaskTonic import ttCatalyst, ttSparkleStack
import socket
import selectors
import threading
import queue
import time


'''
Designer Note: 
The SelectorHandler is designed as a catalyst for both itself and the socket handlers. This ensures 
that all 'sparkles' are executed from the same thread, which is required because Python's selectors 
are not thread-safe by design.

In the sparkling loop, we need to monitor both the catalyst queue and selector events. Since we 
want to avoid polling (busy waiting), a adapted queue is created: MyNotifyingQueue. Putting data now 
also signals a notification channel to trigger a selector event. This wakes up the loop, allowing 
it to process the queue and execute the sparkles.
'''


class SelectorService(ttCatalyst):
    """
    The central engine for OS-level network I/O.
    This Catalyst blocks on selectors.select() instead of a standard queue,
    making it highly efficient for handling (thousands of) sockets.
    """
    # NEW SERVICE NAME to avoid conflicts with legacy code
    _tt_is_service = 'networking_selector_service'
    _tt_base_liquid = True

    def __init__(self, *args, name=None, log_mode=None, **kwargs):
        super().__init__(name, log_mode, dont_start_yet=True)

        self.register_data = {}
        self._queue_filled_notify_channel = None
        self._queue_filled_notify_channel_read = None

        # Startup notifier
        self.selector = selectors.DefaultSelector()
        self._queue_filled_notify_channel, self._queue_filled_notify_channel_read = socket.socketpair()
        self._queue_filled_notify_channel.setblocking(False)
        self._queue_filled_notify_channel_read.setblocking(False)

        # Register the notification socket
        self.selector.register(
            self._queue_filled_notify_channel_read,
            selectors.EVENT_READ,
            (1, self._handle_queue_filled_notify_channel, None)
        )
        self.start_sparkling()

    def _init_service(self, *args, context=None, **kwargs):
        pass

    def new_catalyst_queue(self):
        class MyNotifyingQueue(queue.SimpleQueue):
            def __init__(self, catalyst, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.catalyst = catalyst

            def put(self, item):
                super().put(item)
                try:
                    # Wake up the selector loop!
                    self.catalyst._queue_filled_notify_channel.send(b'1')
                except:
                    pass

        return MyNotifyingQueue(self)

    def sparkle(self):
        self.thread_id = threading.get_ident()
        sp_stck = ttSparkleStack()
        sp_stck.catalyst = self
        self.sparkling = True
        sparkles_in_queue = True

        while self.sparkling:
            reference = time.time()
            next_timer_expire = 0.0

            while next_timer_expire == 0.0:
                if self.timers:
                    next_timer_expire = self.timers[0].check_on_expiration(reference)
                else:
                    next_timer_expire = 60.0

            if sparkles_in_queue:
                next_timer_expire = 0.0

            try:
                # Block efficiently at the OS level
                events = self.selector.select(timeout=next_timer_expire)

                sp_stck.push(self, 'os_network_event')
                for key, mask in events:
                    sock = key.fileobj
                    mode, rd_sparkle, wr_sparkle = key.data

                    if mode == 1:  # Connection read/write (TCP or UDP data)
                        if mask & selectors.EVENT_READ:
                            # Check socket type to determine the correct read method
                            if sock.type == socket.SOCK_DGRAM:
                                try:
                                    # UDP: Read datagram and capture sender address
                                    data, addr = sock.recvfrom(65535)
                                    if data:
                                        # Queue the Sparkle with data AND address
                                        rd_sparkle(data, addr)
                                except OSError:
                                    pass
                            else:
                                try:
                                    # TCP: Read stream data
                                    data = sock.recv(65536)
                                except OSError:
                                    data = b''

                                # An empty byte string in TCP means the connection is closed
                                if not data:
                                    self.unregister(sock=sock)

                                # Queue the Sparkle with just the data
                                rd_sparkle(data)

                        if mask & selectors.EVENT_WRITE:
                            wr_sparkle()

                    elif mode == 2:  # TCP server accept
                        conn, addr = sock.accept()
                        conn.setblocking(False)
                        rd_sparkle(conn, addr)
                sp_stck.pop()

            except TimeoutError:
                pass
            except OSError as e:
                if getattr(e, 'winerror', 0) == 10038:
                    pass  # Bad file descriptor
                else:
                    raise e
            except Exception:
                raise

            # Process pending TaskTonic Sparkles
            try:
                instance, sparkle, args, kwargs, sp_stck.source = self.catalyst_queue.get_nowait()
                sp_name = sparkle.__name__
                sp_stck.push(instance, sp_name)
                instance._execute_sparkle(sparkle, *args, **kwargs)
                sp_stck.pop()

                sp_stck.source = (instance, sp_name)
                while self.extra_sparkles:
                    instance, sparkle, args, kwargs = self.extra_sparkles.pop(0)
                    sp_stck.push(instance, sparkle.__name__)
                    instance._execute_sparkle(sparkle, *args, **kwargs)
                    sp_stck.pop()
                sparkles_in_queue = True
            except queue.Empty:
                sparkles_in_queue = False

        # Cleanup
        self.selector.unregister(self._queue_filled_notify_channel_read)
        self._queue_filled_notify_channel.close()
        self._queue_filled_notify_channel_read.close()

    def _handle_queue_filled_notify_channel(self, data):
        pass  # Flush the dummy byte

    def register(self, sock, context, mode=1, mask=None, rd=None, wr=None, rd_sparkle=None, wr_sparkle=None):
        if sock is None: sock = context.comm_socket

        if mask is None:
            mask = 0
            if rd is not None and rd: mask |= selectors.EVENT_READ
            if wr is not None and wr: mask |= selectors.EVENT_WRITE
            if mask == 0: mask = selectors.EVENT_READ

        if rd_sparkle is None:
            defaults_rd = ['ttse__on_socket_rd', 'ttse__on_udp_data', 'ttse__on_tcp_data']
            for default_name in defaults_rd:
                if hasattr(context, default_name):
                    rd_sparkle = getattr(context, default_name)
                    break
            # Fail-fast alleen als we NU direct willen lezen en niets hebben gevonden
            if mask & selectors.EVENT_READ and rd_sparkle is None:
                raise RuntimeError(
                    f"[{context.name}] Selector registration failed: Socket configured for "
                    f"READ events, but no default method found."
                )

        if wr_sparkle is None:
            defaults_wr = ['ttse__on_socket_wr', 'ttse__on_udp_wr', 'ttse__on_tcp_wr']
            for default_name in defaults_wr:
                if hasattr(context, default_name):
                    wr_sparkle = getattr(context, default_name)
                    break
            if mask & selectors.EVENT_WRITE and wr_sparkle is None:
                raise RuntimeError(
                    f"[{context.name}] Selector registration failed: Socket configured for "
                    f"WRITE events, but no default method found."
                )

        self.register_data[sock] = {'mask': mask, 'data': (mode, rd_sparkle, wr_sparkle)}
        self.selector.register(sock, mask, (mode, rd_sparkle, wr_sparkle))

    def unregister(self, sock=None):
        try:
            self.selector.unregister(sock)
        except:
            pass
        try:
            self.register_data.pop(sock)
        except:
            pass

    def modify(self, sock, mask=None, rd=None, wr=None):
        if mask is None:
            mask = self.register_data[sock]['mask']
            if rd is not None:
                mask = mask & ~selectors.EVENT_READ | (selectors.EVENT_READ if rd else 0)
            if wr is not None:
                mask = mask & ~selectors.EVENT_WRITE | (selectors.EVENT_WRITE if wr else 0)

        if mask == 0:
            if self.register_data[sock]['mask'] != 0:
                self.selector.unregister(sock)
        else:
            if self.register_data[sock]['mask'] == 0:
                self.selector.register(sock, mask, self.register_data[sock]['data'])
            else:
                self.selector.modify(sock, mask, self.register_data[sock]['data'])
        self.register_data[sock]['mask'] = mask

    def _ttss__main_catalyst_finished(self):
        pass

```

## `File: TaskTonic\ttTonicStore\ttNetworking\ttTcpSockets.py`
```python
import socket
import errno
import struct
import pickle
from TaskTonic import ttTonic, ttLog, ttTimerSingleShot
from .ttSelectorService import SelectorService

def _get_networking_selector_service():
    from TaskTonic import ttLedger
    ledger = ttLedger()
    nss = ledger.get_service_by_name('networking_selector_service')
    if not nss:
        nss = SelectorService(catalyst=-1, log_mode=ttLog.QUIET)
    return nss

class TcpServer:
    # Launching class for a TCP server
    #   select the service depending on de host and port
    def __new__(cls, port=-1, host='0.0.0.0', name=None, max_clients=1, on_new_sparkle=None, **kwargs):
        if name is None:
            name = f"tcp_server_{host.replace('.', '_').replace(':', '_')}:{port}"
        return _TcpServer(port=port, host=host, name=name, max_clients=max_clients, on_new_sparkle=on_new_sparkle, **kwargs)

    def __init__(self, port=-1, host='0.0.0.0', name=None, max_clients=1, on_new_sparkle=None, **kwargs):
        pass


class _TcpServer(ttTonic):
    _tt_is_service = True

    def __init__(self, port=-1, host='0.0.0.0', name=None, max_clients=1, on_new_sparkle=None, **kwargs):
        nss = _get_networking_selector_service()
        super().__init__(name=name, catalyst=nss.catalyst, **kwargs)

        if port == -1:
            raise ValueError("Port must be specified for server")

        self.port = port
        self.host = host
        self.max_clients = max_clients
        self.server_socket = None
        self.socket_queue = []
        self.socket_handler_queue = []
        self.on_new_sparkle = on_new_sparkle

    def _tt_post_init_action(self):
        super()._tt_post_init_action()
        self.selector_handler = SelectorService()

    def _tt_init_service_base(self, base, *args, on_new_sparkle=None, **kwargs):
        if isinstance(base, TcpSocketHandler):
            self.ttse__on_new_socket_handler(base, on_new_sparkle)

    def ttse__on_start(self):
        self.log(f'Init server: {self.host}:{self.port}')
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(self.max_clients)
        self.server_socket.setblocking(False)
        self.to_state('server_wait_for_connection')
        self.selector_handler.register(self.server_socket, self, rd=1, mode=2, rd_sparkle=self.ttse__on_new_connection)

    def ttse__on_new_connection(self, conn, addr):
        # check is base (ie a session manager) wants a notification on new connection
        if self.on_new_sparkle: self.on_new_sparkle(addr)
        if self.socket_handler_queue:
            sh, on_new_sparkle = self.socket_handler_queue.pop(0)
            self.log(f'New connection for {self.name}: {addr} to {sh.name}')
            on_new_sparkle(conn, addr)
        else:
            self.log(f'New connection for {self.name}: {addr} in queue')
            self.socket_queue.append((conn, addr))

    def ttse__on_new_socket_handler(self, sh, on_new_sparkle=None):
        if on_new_sparkle is None:
            on_new_sparkle = getattr(sh, 'ttse__on_new_server_connection', None)
            if on_new_sparkle is None:
                on_new_sparkle = getattr(sh, f'ttse__on_new_{self.name}_connection', None)
                if on_new_sparkle is None:
                    raise RuntimeError(f'Handler {sh.name} does not have a sparkle to handle new server connection')

        if self.socket_queue:
            conn, addr = self.socket_queue.pop(0)
            self.log(f'Queued connection for {self.name}: {addr} to {sh.name}')
            on_new_sparkle(conn, addr)
        else:
            self.log(f'Queued socket handler for {self.name}: {sh.name}')
            self.socket_handler_queue.append((sh, on_new_sparkle))

    def ttse__on_finished(self):
        self.selector_handler.unregister(sock=self.server_socket)
        self.server_socket.close()
        for conn, _ in self.socket_queue: conn.close()



class TcpSocketHandler(ttTonic):
    def __init__(self, as_server=None, as_client=None, use_server=None,
                 host=None, port=None, **kwargs):

        nss = _get_networking_selector_service()
        super().__init__(catalyst=nss.catalyst, **kwargs)

        self.comm_socket = None
        self.comm_addr = None
        self.retry = 0
        self.rcv_buf = b''
        self.send_buf = b''
        self.buffering_send = False

        self.host = host
        self.port = port

        self.server = None
        if use_server is not None:
            self.server = TcpServer(name=use_server)
            self.as_server = True
        elif as_server is not None and as_server:
            if host is None or port is None:
                raise ValueError('host and port must be specified when as_server is True')
            self.server = TcpServer(host=host, port=port, max_clients=1)
            self.as_server = True
        elif as_client is not None and as_client:
            self.as_server = False
        else:
            raise ValueError('Wrong configuration of as_server, as_client and use_server')

    def _tt_post_init_action(self):
        super()._tt_post_init_action()
        self.selector_handler = SelectorService()

    def ttse__on_start(self):
        st_init = 'server_wait_for_connection' if self.as_server else 'init_client'
        self.log(st_init)
        self.to_state(st_init)
        self.ttsc__start_init()

    def ttse__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status(self.get_active_state())

    def ttse_server_wait_for_connection__on_new_server_connection(self, conn, addr):
        self.comm_socket = conn
        self.comm_addr = addr
        self.to_state('connected')
        self.selector_handler.register(self.comm_socket, self, rd=1)


    def ttsc_init_client__start_init(self):
        self.log(f'Init client: connect to {self.host}:{self.port}')
        self.comm_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.comm_socket.setblocking(False)

        try:
            self.selector_handler.register(self.comm_socket, self, wr=1)
            self.comm_socket.connect((self.host, self.port))
        except BlockingIOError as e:
            if e.errno == errno.EINPROGRESS or e.errno == errno.WSAEWOULDBLOCK:
                self.to_state('client_wait_for_connection')
                return
            else:
                raise e

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')
        self.selector_handler.modify(self.comm_socket, rd=1, wr=0)

    def ttse_client_wait_for_connection__on_socket_wr(self):
        err = self.comm_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if err:
            import os
            self.log(f"Connection failed: {os.strerror(err)}")
            self.selector_handler.unregister(self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None

            if self.retry > 3:
                self.finish()
            else:
                self.retry += 1
                self.to_state('wait_for_retry')
            return

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')
        self.selector_handler.modify(self.comm_socket, rd=1, wr=0)

    def ttse_wait_for_retry__on_enter(self):
        self.log("Scheduling connection retry in 2 seconds...")
        ttTimerSingleShot(seconds=2, name='tm_retry')

    def ttse_wait_for_retry__on_tm_retry(self, _):
        self.log("Attempting to reconnect to the server...")
        self.to_state('init_client')
        self.ttsc__start_init()

    def ttse_connected__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('connected')
        if hasattr(self.base, 'ttse__on_socket_connected'):
            self.base.ttse__on_socket_connected(self.comm_addr)

    def ttse_connected__on_socket_rd(self, data):
        if data:
            for d in self.rcv_data_conversion(data):
                self.base.ttse__on_socket_data(d)
        else:
            self.comm_socket = None
            if hasattr(self.base, 'ttse__on_socket_status'):
                self.base.ttse__on_socket_status('disconnected')

            if hasattr(self.base, 'ttse__on_disconnected'):
                self.base.ttse__on_disconnected()

            self.finish()

    def ttse_connected__on_socket_wr(self):
        self._send(self.send_buf)

    def ttsc_connected__send_data(self, data):
        bdata = self.send_data_conversion(data)
        if self.buffering_send:
            self.send_buf += bdata
        else:
            self._send(bdata)

    def _send(self, bdata):
        try:
            sent = self.comm_socket.send(bdata)
        except BlockingIOError:
            sent = 0

        if sent == len(bdata):
            self.send_buf = b''
            self.buffering_send = False
            self.selector_handler.modify(self.comm_socket, wr=0)
        else:
            self.send_buf = bdata[sent:]
            self.buffering_send = True
            self.selector_handler.modify(self.comm_socket, wr=1)

    def ttse_connected__on_exit(self):
        self.log(f'Disconnected from {self.comm_addr}')

    def send_data_conversion(self, bdata):
        return bdata

    def rcv_data_conversion(self, bdata):
        return [bdata]

    def ttse__on_finished(self):
        """Cleanup socket resources before allowing the tonic to complete."""
        if hasattr(self.base, 'ttse__on_socket_finished'):
            self.base.ttse__on_socket_finished()

        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('finished')

        if self.comm_socket:
            self.selector_handler.unregister(sock=self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None


class TcpStrSocketHandler(TcpSocketHandler):
    def send_data_conversion(self, str_data):
        if not isinstance(str_data, str):
            raise TypeError('Data must be a string')
        return str_data.encode('utf-8')

    def rcv_data_conversion(self, bdata):
        return [bdata.decode('utf-8', errors='replace')]


class TcpDictSocketHandler(TcpSocketHandler):
    def send_data_conversion(self, dict_data):
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')
        pdict = pickle.dumps(dict_data)
        return b'' + struct.pack('!I', len(pdict)) + pdict

    def rcv_data_conversion(self, bdata):
        dicts = []
        self.rcv_buf += bdata
        while len(self.rcv_buf) > 4:
            plen = struct.unpack('!I', self.rcv_buf[:4])[0]
            if len(self.rcv_buf) < plen + 4:
                break
            dicts.append(pickle.loads(self.rcv_buf[4:plen + 4]))
            self.rcv_buf = self.rcv_buf[plen + 4:]
        return dicts

```

## `File: TaskTonic\ttTonicStore\ttNetworking\ttUdpSockets.py`
```python
# TaskTonic/ttTonicStore/ttNetworking/ttUdpSockets.py

import socket
import pickle
from TaskTonic import ttTonic, ttLog
from .ttSelectorService import SelectorService


class UdpSocketHandler(ttTonic):
    """
    A lightweight, connectionless UDP handler.
    Ideal for fast, local smart home communication (e.g., WiZ Bulbs).
    """

    def __init__(self, host='0.0.0.0', port=0, as_server=False, **kwargs):
        from TaskTonic import ttLedger
        ledger = ttLedger()

        # REQUEST THE SERVICE
        srv = ledger.get_service_by_name('networking_selector_service')
        if not srv:
            srv = SelectorService(log_mode=ttLog.QUIET)

        super().__init__(catalyst=srv.catalyst, **kwargs)

        self.host = host
        self.port = port
        self.as_server = as_server
        self.selector_handler = SelectorService()
        self.sock = None

    def ttse__on_start(self):
        self.log(f'Initializing UDP socket on {self.host}:{self.port}')

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)

        if self.as_server:
            # Bind to a specific port to listen for incoming datagrams
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind((self.host, self.port))
            self.log(f'UDP Server listening on port {self.port}')
        else:
            self.sock.bind(('0.0.0.0', 0))
            allocated_port = self.sock.getsockname()[1]
            self.log(f'UDP Client bound to ephemeral port {allocated_port}')

        # Mode 1 means it's a standard Read/Write connection (not an 'accept' server)
        self.selector_handler.register(
            self.sock,
            self,
            rd=1,
            mode=1,
            rd_sparkle=self.ttse__on_udp_receive
        )
        self.to_state('ready')

    def ttse_ready__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('udp_ready')

    def ttse_ready__on_udp_receive(self, data, addr):
        """
        Since the SelectorHandler passes raw bytes, we need to extract
        both the data and the sender's address.
        Note: The standard TCP logic in SelectorHandler only reads data,
        not the address. We need to slightly adjust our approach.
        """
        # Read the full datagram directly from the socket
        try:
            payload = self.rcv_data_conversion(data)

            # Pass the data and the origin address up to the parent Tonic
            if hasattr(self.base, 'ttse__on_udp_data'):
                self.base.ttse__on_udp_data(payload, addr)

        except BlockingIOError:
            pass
        except Exception as e:
            self.log(f"UDP Receive Error: {e}")

    def ttsc_ready__send_data(self, data, target_addr):
        """
        Sends a UDP datagram to a specific address.
        :param data: The payload (dict, str, etc.)
        :param target_addr: Tuple (IP, Port)
        """
        bdata = self.send_data_conversion(data)
        try:
            self.sock.sendto(bdata, target_addr)
        except Exception as e:
            self.log(f"UDP Send Error to {target_addr}: {e}")

    def ttse__on_finished(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('finished')

        if self.sock:
            self.selector_handler.unregister(sock=self.sock)
            self.sock.close()

    # --- Conversion Methods (Override these in subclasses) ---

    def send_data_conversion(self, data):
        """Override to customize serialization (e.g., Pickle, JSON)."""
        return data

    def rcv_data_conversion(self, bdata):
        """Override to customize deserialization."""
        return bdata


class UdpDictSocketHandler(UdpSocketHandler):
    """A UDP handler specifically for transmitting Python dictionaries via Pickle."""

    def send_data_conversion(self, dict_data):
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')
        return pickle.dumps(dict_data)

    def rcv_data_conversion(self, bdata):
        try:
            return pickle.loads(bdata)
        except Exception as e:
            self.log(f"Pickle decode error: {e}")
            return None
```

## `File: TaskTonic\ttTonicStore\ttNetworking\ttHttpSockets.py`
```python
# TaskTonic/ttTonicStore/ttNetworking/ttHttpSockets.py

from .ttTcpSockets import TcpSocketHandler


class HttpServerHandler(TcpSocketHandler):
    """
    A lightweight, asynchronous HTTP server designed to receive
    webhooks from local IoT devices (like Shelly buttons or relays).
    """

    def __init__(self, port=8080, **kwargs):
        super().__init__(as_server=True, host='0.0.0.0', port=port, **kwargs)
        self.request_buffer = b''

    def rcv_data_conversion(self, bdata):
        """
        Parses the raw incoming TCP stream to extract the HTTP request line.
        """
        self.request_buffer += bdata

        # Check if the HTTP headers are complete (identified by a double CRLF)
        if b'\r\n\r\n' in self.request_buffer:
            headers_raw, body = self.request_buffer.split(b'\r\n\r\n', 1)

            # Decode the headers safely
            header_text = headers_raw.decode('utf-8', errors='ignore')
            header_lines = header_text.split('\r\n')

            # The first line is the Request Line (e.g., "GET /relay/0?turn=on HTTP/1.1")
            request_line = header_lines[0]
            parts = request_line.split(' ')

            if len(parts) >= 2:
                method = parts[0]
                url = parts[1]

                # Send a standard HTTP 200 OK back to the device to close the transaction
                response = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK"
                self._send(response)

                # Reset the buffer for the next incoming request
                self.request_buffer = b''

                # Return the parsed data as a dictionary
                return [{'method': method, 'url': url}]

        return []

class HttpClientHandler(TcpSocketHandler):
    """
    A lightweight, asynchronous HTTP client designed to send quick
    commands to local IoT devices.
    """

    def __init__(self, host, port=80, **kwargs):
        super().__init__(as_client=True, host=host, port=port, **kwargs)
        self.target_host = host
        # self.response_buffer = b''

    def ttsc_connected__get(self, path="/"):
        request = f"GET {path} HTTP/1.1\r\nHost: {self.target_host}\r\nConnection: close\r\n\r\n"
        self.ttsc__send_data(request.encode('utf-8'))

    def rcv_data_conversion(self, bdata):
        return [{'body': bdata.decode('utf-8', errors='ignore')}]

        self.response_buffer += bdata

        # Nu zoeken we veilig in de gecombineerde buffer
        if b'\r\n\r\n' in self.response_buffer:
            headers, body = self.response_buffer.split(b'\r\n\r\n', 1)
            res = [{'body': body.decode('utf-8', errors='ignore')}]
            self.response_buffer = b''  # Reset na succes
            return res

        return []
```

## `File: TaskTonic\ttTonicStore\ttConnect\__init__.py`
```python
from .ttTcpServer import ttTcpServer, ttTcpSession
from .ttHttpClient import ttHttpGet, ttHttpPost


```

## `File: TaskTonic\ttTonicStore\ttConnect\_design_spec.md`
# Design Specification: ttConnect Module

## 1. Goal and Philosophy
The `ttConnect` module is the central network and communication interface for the TaskTonic framework. The design is asynchronous, non-blocking, and strictly layered. The module prevents application logic from getting entangled in bit-masking, byte-buffering, or OS-level socket I/O.

### Architectural Model
This flowchart shows how responsibilities are strictly separated from top (abstract app logic) to bottom (raw I/O bytes).

```mermaid
flowchart TD
    subgraph L4 [L4: Application Layer]
        DashboardServer[DashboardServer]
        StateSync[ttStateSync]
        HttpFetch[ttHttpFetch]
    end

    subgraph L3 [L3: Session & Routing Layer]
        HttpSession[ttHttpSession]
        TcpServer[ttTcpServer]
    end

    subgraph L2 [L2: Protocol Layer]
        HttpHandler[HttpProtocolHandler]
        WsHandler[WsProtocolHandler]
    end

    subgraph L1 [L1: Core Transport Layer]
        Selector[SelectorService]
        TcpSocket[TcpSocketHandler]
        UdpSocket[UdpSocketHandler]
    end

    %% Connections L4 <-> L3
    DashboardServer -->|Spawns| HttpSession
    
    %% Connections L4 <-> L2 (Single Shot)
    HttpFetch -->|Creates| HttpHandler
    
    %% Connections L3 <-> L2
    HttpSession -->|Reads/Writes| HttpHandler
    HttpSession -->|Upgrades to| WsHandler

    %% Connections L2 <-> L1
    HttpHandler -->|Parses Bytes| TcpSocket
    WsHandler -->|Parses Frames| TcpSocket
    
    %% Connections L1 internal
    TcpServer -->|Listens via| Selector
    TcpSocket -->|Registers in| Selector
    UdpSocket -->|Registers in| Selector
```

---

## 2. The 4 Network Layers

*   **L1: Core Transport (OS I/O)**
    *   **Responsibility:** Managing physical sockets and asynchronous OS events.
    *   **Components:** `SelectorService`[cite: 1], `TcpSocketHandler`[cite: 2], `UdpSocketHandler`[cite: 4].
    *   **Output:** Fires raw byte streams (e.g., `ttse__on_socket_rd(b'data')`).

*   **L2: Protocol & Serialization**
    *   **Responsibility:** Structuring fragmented bytes into meaningful data blocks and vice versa.
    *   **Components:** `HttpProtocolHandler`, `WsProtocolHandler`, `DictSerializer`.
    *   **Output:** Fires parsed sets to the application layer (e.g., `ttse__on_http_request(headers_dict, body_bytes)`). Manages internal buffers until a message is complete.

*   **L3: Session & Routing**
    *   **Responsibility:** Managing logical connections, authentication, and protocol upgrades.
    *   **Components:** `ttHttpSession`, `ttTcpServer`[cite: 2], URL Router.
    *   **Output:** Decides whether an incoming request is a static file, a webhook, or a protocol upgrade[cite: 5].

*   **L4: Application Toolbox (App Level)**
    *   **Responsibility:** Executing specific, high-level network tasks.
    *   **Components:** `ttHttpFetch` (Single-Shot), `ttStateSync` (Debouncer).

---

## 3. L4 Components & State Sync Flow

### 3.1. ttHttpFetch (Single-Shot Client)
An autonomous *fire-and-forget* client for REST or webhook calls. Utilizes `ttTimerSingleShot` to terminate hanging connections[cite: 5].

### 3.2. ttStateSync (The "Dimmer" Solution)
A state synchronization proxy to prevent network overload during rapid data updates (debouncing).

```mermaid
sequenceDiagram
    participant Store as Data Store
    participant Sync as ttStateSync (L4)
    participant Fetch as ttHttpFetch (L4)
    participant Net as ttConnect (L1-L2)
    
    Store->>Sync: Update (Target=10%)
    Sync->>Sync: Start Debounce Timer (100ms)
    
    Store->>Sync: Update (Target=40%)
    Note over Sync: Overwrites internal target (40%),<br/>timer continues.
    
    Store->>Sync: Update (Target=100%)
    Note over Sync: Overwrites internal target (100%),<br/>timer continues.
    
    Sync-->>Sync: Timer Expired (100ms)
    Note over Sync: Network is idle.
    
    Sync->>Fetch: Fire Fetch (Target=100%)
    Note right of Sync: Status = BUSY
    
    Fetch->>Net: Send HTTP Request (100%)
    
    Store->>Sync: Update (Target=80%)
    Note over Sync: Overwrites target (80%).<br/>Starts new timer.
    
    Sync-->>Sync: Timer Expired (100ms)
    Note over Sync: Network is BUSY.<br/>Does nothing, waits.
    
    Net-->>Fetch: HTTP 200 OK
    Fetch-->>Sync: Reply Sparkle (Success)
    
    Note right of Sync: Status = IDLE.<br/>Last sent = 100%.
    
    Note over Sync: Check: 80% != 100%.<br/>Restarts process immediately!
    Sync->>Fetch: Fire Fetch (Target=80%)
```

---

## 4. Testing Strategy (The Distiller)

*   **Testing L2 (Protocol Handlers):** The `SelectorService` (L1) is **not** started in the distiller. Instead, we instantiate the L2 Protocol Handler and feed it directly via the distiller with mock bytes through its incoming Sparkle.
    *   *Test 1 (Fragmentation):* Send `b'GET / HTTP/1.1\r\n'` in tick 1, and `b'Host: local\r\n\r\n'` in tick 2. Verify that the Handler only fires the parsed sparkle in tick 2.
    *   *Test 2 (Garbage):* Send random binary data. Verify that the Handler outputs the status `invalid_protocol` via `ttse__on_socket_status`[cite: 2].
*   **Testing L3/L4:** Here we mock L2. We send parsed *dicts* directly to the session or sync component to verify if routing and timers respond correctly[cite: 5].

---

## 5. Architecture & Code Requirements

1.  **Parsed Data:** Always send fully parsed, structured elements (dicts, lists, tuples) from L2 to L3. Never send fragmented bytes into the application layer.
2.  **Lifecycle Management:** Use the `ttse__on_socket_status` sparkle consistently across all layers to pass connection statuses ('ready', 'connected', 'error', 'finished')[cite: 2, 4].
3.  **Language:** Write all code (including variables, class names, strings in print statements, and comments) strictly in English.
4.  **If-statements:** Always break statements after a colon (`:`) in an `if`-statement onto a new line.
5.  **Line Length:** Lines of code must not exceed 120 characters.
6.  **Separation of Concerns:** Strictly isolate data debouncing/syncing (`ttStateSync`) from network protocols (`ttHttpFetch`). The network client must always remain "dumb" and send exactly what it is instructed to.
7.  **Buffer Limits:** Implement hard limits on buffers in L2 handlers (e.g., max 8KB for HTTP headers). Close the socket immediately (fail-fast) upon exceedance to prevent memory leaks.
8.  **Test Isolation:** Do not start I/O OS-loops (like the `SelectorService`) or real sockets during unit tests in the distiller. Feed the L2 handlers exclusively with mock events.
9.  **No Queues for Status:** Never place network requests for current device statuses (like dimmers) in a traditional queue. Always use the latest overwritten status via the state-sync principle.

---

## 6. Code Structure Example

```python
from TaskTonic import ttTonic, ttTimerSingleShot

class StateSync(ttTonic):
    def __init__(self, target_ip, **kwargs):
        super().__init__(**kwargs)
        self.target_ip = target_ip
        self.target_state = None
        self.last_sent_state = None
        self.network_busy = False
        self.debounce_timer = None

    def ttse__on_store_update(self, new_state):
        self.target_state = new_state
        if not self.debounce_timer:
            self.debounce_timer = ttTimerSingleShot(0.1, name='debounce')

    def ttse__on_debounce(self, _):
        self.debounce_timer = None
        
        if not self.network_busy and self.target_state != self.last_sent_state:
            self.network_busy = True
            
            # Spawn single-shot fetch
            HttpFetch(
                ip=self.target_ip, 
                payload=self.target_state, 
                reply_sparkle=self.ttsc__on_fetch_reply
            )

    def ttsc__on_fetch_reply(self, success):
        self.network_busy = False
        
        if success:
            self.last_sent_state = self.target_state
        
        # Check if state changed during network operation
        if self.target_state != self.last_sent_state:
            self.debounce_timer = ttTimerSingleShot(0.01, name='debounce')
```

---

## 7. Extensions: RS-232, IPC, and MQTT

These three forms of communication integrate seamlessly into the layered `ttConnect` model. The principle of moving bytes (L1) and interpreting bytes (L2) is universal, allowing you to add new transport layers or protocols without breaking the application layer.

### 7.1. RS-232 (Serial Communication)
RS-232 falls entirely within this architecture. Instead of a network socket over ethernet or Wi-Fi, you manage a physical communication port (for example, via the `pyserial` library).
*   **L1 (Transport):** A `SerialPortHandler` is added to the `SelectorService`. It reads and writes raw bytes to and from the physical COM port (TX/RX).
*   **L2 (Protocol):** A specific parser, such as a `ModbusProtocolHandler` or a custom device parser, turns the incoming byte stream into a usable set or dictionary.

### 7.2. Inter-Process Communication (IPC)
For communication between different independent Python processes on the same server, you use the exact same layered setup, but with a more efficient transport mechanism.
*   **L1 (Transport):** You can use Unix Domain Sockets (`UnixSocketHandler`) for blazing-fast local I/O, or simply deploy the existing `TcpSocketHandler` on `localhost` (127.0.0.1).
*   **L2 (Protocol):** The `DictSerializer` is perfect for this. It packs Python dicts, wraps them in bytes, and sends them over the local connection.

### 7.3. MQTT (Message Queuing Telemetry Transport)
MQTT is a standard IoT protocol and runs over a TCP connection. Because it is a connection-oriented protocol with its own rules (like ping-timeouts and subscriptions), it requires logic across multiple layers.
*   **L1 (Transport):** Uses the standard `TcpSocketHandler` to connect to an MQTT broker on port 1883.
*   **L2 (Protocol):** An `MqttProtocolHandler` translates incoming binary MQTT packets into abstract actions (such as `PUBLISH`, `SUBSCRIBE`, `PINGREQ`) and unpacks the payloads.
*   **L3 (Session):** An `MqttSession` (Tonic) manages the connection state. It monitors the `keep-alive` timer, handles the *Quality of Service* (QoS), and performs retries if the broker is temporarily unreachable.
*   **L4 (Application):** Your app layer does not need to know anything about packets or timeouts; it simply calls: `ttMqttClient.publish(topic, payload)`.

### Architectural Model for Extensions

```mermaid
flowchart TD
    subgraph L4 [L4: Application Layer]
        App[Application Logic]
        MqttClient[ttMqttClient]
    end

    subgraph L3 [L3: Session & Routing Layer]
        MqttSession[MqttSession]
        IpcSession[IpcSessionManager]
    end

    subgraph L2 [L2: Protocol Layer]
        MqttHandler[MqttProtocolHandler]
        ModbusHandler[ModbusProtocolHandler]
        DictHandler[DictSerializer]
    end

    subgraph L1 [L1: Core Transport Layer]
        TcpSocket[TcpSocketHandler]
        SerialPort[SerialPortHandler]
        UnixSocket[UnixSocketHandler]
    end

    %% MQTT Flow
    MqttClient -->|Pub/Sub| MqttSession
    MqttSession -->|Manages state| MqttHandler
    MqttHandler -->|MQTT Packets| TcpSocket

    %% RS-232 Flow
    App -->|Reads/Writes| ModbusHandler
    ModbusHandler -->|Raw Bytes| SerialPort

    %% IPC Flow
    App -->|Dicts| IpcSession
    IpcSession -->|Routes| DictHandler
    DictHandler -->|Serialized Bytes| UnixSocket
```

### Requirements for Extensions
*   **Transport Isolation:** An L2 handler (like the `MqttProtocolHandler`) must never assume that data is arriving directly via a TCP socket. The handler exclusively receives bytes and returns bytes. This ensures MQTT can effortlessly run over WebSockets (WSS) or even a serial port in the future.
*   **Non-Blocking I/O in L1:** Local serial ports (`SerialPortHandler`) or IPC pipes must also be read asynchronously and non-blocking within the `SelectorService`, to prevent the main communication loop from stalling.
*   **Autonomous Recovery in L3:** For protocols like MQTT or persistent IPC connections, the L3 component must autonomously detect network loss, execute retries, and restore subscriptions. The L4 application should not manage these details and must simply rely on data flowing as long as the L3 status indicates 'connected'.

---

## 7.4. Store Sync (Distributed Data Store)

Store Sync functions as the ultimate interface between independent applications (IPC or over the network). In this architecture, applications (L4) do not communicate directly with each other, but exclusively with their own local data store. The `ttConnect` module handles the synchronization invisibly.

*   **L1 (Transport):** Uses a transparent `TcpSocketHandler` (for network) or a `UnixSocketHandler` (for IPC) to connect between nodes.
*   **L2 (Protocol):** Uses the `DictSerializer` to efficiently pack store updates (such as `path`, `new_value`, `old_value`, `source`) into bytes (e.g., via Pickle or JSON) and unpack them.
*   **L3 (Session):** A specific `StoreSyncSession`. This Tonic recursively subscribes to the local store. As soon as there is a local change, it sends it via L2 to the other node. Conversely, it receives parsed dicts from L2 and overwrites (sets) the local store with them.
*   **L4 (Application):** Completely decoupled. The application reads and writes to the local `ttTonicStore` as if it were standalone.

### Architectural Flow: Store Sync

```mermaid
flowchart TD
    subgraph Node A [Application A]
        AppA[App Logic A]
        StoreA[(Local Store A)]
        SyncSessionA[StoreSyncSession]
        DictHandlerA[DictSerializer]
        TcpA[TcpSocketHandler]
        
        AppA <-->|Get/Set| StoreA
        StoreA -->|Subscribe Events| SyncSessionA
        SyncSessionA -->|Update Dicts| DictHandlerA
        DictHandlerA -->|Bytes| TcpA
    end

    subgraph Node B [Application B]
        TcpB[TcpSocketHandler]
        DictHandlerB[DictSerializer]
        SyncSessionB[StoreSyncSession]
        StoreB[(Local Store B)]
        AppB[App Logic B]
        
        TcpA <-->|Network / IPC| TcpB
        
        TcpB -->|Bytes| DictHandlerB
        DictHandlerB -->|Update Dicts| SyncSessionB
        SyncSessionB -->|Set| StoreB
        StoreB -->|Trigger Events| AppB
    end
```

---

## 8. Design Requirements

To guarantee the stability and reusability of your code framework, the following design requirements apply strictly to the entire `ttConnect` module.

### Structure & Responsibilities Requirements
*   Always send fully parsed, structured elements (dicts, lists, tuples) from L2 to L3. Never send fragmented bytes.
*   Consistently use the `ttse__on_socket_status` sparkle across all layers for lifecycle management ('ready', 'connected', 'error', 'finished').
*   Strictly isolate data debouncing/syncing (`ttStateSync`) from network protocols (`ttHttpFetch`). The network client must always remain "dumb".
*   Do not use infinitely growing buffers in L2 handlers. Enforce hard limits (e.g., 8KB for headers) and close the socket immediately (fail-fast) upon exceedance.
*   Do not start I/O OS-loops or real sockets during unit tests in the distiller. Feed L2 handlers purely with mocked events.
*   Never place network requests for device statuses (like dimmers) in a traditional queue; always use the latest overwritten status.

### Store Sync Requirements
*   Always filter in the `StoreSyncSession` (L3) based on the `source` of the store update to prevent infinite loops (ping-pong effects) between synchronized stores. Only send an update over the network if the local change did not originate from the sync session itself.
*   The application layer (L4) must not handle network statuses during a Store Sync. If the connection drops, L4 simply continues writing to the local store. It is the responsibility of L3 to buffer changes or perform a resync once the connection is restored.

### Code Standards Requirements
1.  **Language:** Code (including variables, function names, comments, and strings in print statements) MUST strictly be written in English.
2.  **Line Length:** Lines of code must never exceed 120 characters.
3.  **If-statements:** Code executed after an `if` statement's colon (`:`) must strictly be placed on a new line. Never use single-line `if` statements.

### Code Structure Example: StoreSyncSession

```python
from TaskTonic import ttTonic

class StoreSyncSession(ttTonic):
    def __init__(self, target_store, sync_path, **kwargs):
        super().__init__(**kwargs)
        self.target_store = target_store
        self.sync_path = sync_path

    def ttse__on_start(self):
        # Subscribe to local changes to forward them over the network
        self.target_store.subscribe(
            self.sync_path + '/**',
            self.ttse__on_local_store_update,
            recursive=True
        )

    def ttse__on_local_store_update(self, updates):
        for path, new_value, old_value, source in updates:
            # Prevent infinite sync loops: only forward if WE didn't cause the update
            if source != self.id:
                sync_payload = {
                    'action': 'set',
                    'path': path,
                    'value': new_value
                }
                
                if hasattr(self.base, 'ttsc__send_data'):
                    self.base.ttsc__send_data(sync_payload)

    def ttse__on_remote_sync_data(self, payload):
        if not isinstance(payload, dict):
            return
            
        action = payload.get('action')
        if action == 'set':
            path = payload.get('path')
            value = payload.get('value')
            
            # Apply remote changes to local store, using our ID as the source
            with self.target_store.source(self.id):
                self.target_store.set(path, value)
```

# 9. Naming

### Internal Components (L1 till L3)
*   **Layer 1 (Core Transport)**
    *   `ttL1SelectorService`
    *   `ttL1TcpSocketHandler`
    *   `ttL1UdpSocketHandler`
*   **Layer 2 (Protocol & Serialization)**
    *   `ttL2HttpParser`
    *   `ttL2WsParser`
    *   `ttL2DictSerializer`
*   **Layer 3 (Session & Routing)**
    *   `ttL3HttpSession`
    *   `ttL3TcpListener`
    *   `ttL3StoreSyncNode`

### Publc App-Tools (L4 - No layer id)
*   `ttFetch`
*   `ttSmartSync`
*   `ttWebhookTrigger`

# 10. connection dict

Every layer has to be initialysed. In stead of repeat all parameters we use a connection dict. 
Every can parse en check this in `__init__`. It is defined as:
```python
connection_dict = {
    # Layer 1 definition
    'transport': 'tcp',      # tcp | udp | rs232
    
    # Layer 2 definition
    'parser': 'json',        # transparent | http | str | json
    
    # Operating mode
    'role': 'server',        # client | server | session
    
    # Addressing
    'host': 'localhost',
    'port': 8080,            
    'addr': ('127.0.0.1', 8080), # Standard socket tuple
    
    # Role-specific configurations
    'server': {
        'max_clients': 1,
        'max_os_listen': 1, #default 1, or 511 when max_clients > 1
        'close_after_last_socket': False
    },
    
    'session': {
        'addr': None,        # To be generated/assigned
        'listener_id': None, # Links back to the parent server
    },
    
    # Timeouts in milliseconds
    'timeout': (5000, 30000) # (connect_timeout, data_timeout)
        or
    'timeout': 30000 # both data and connection timeout
}
```

---

## `File: TaskTonic\ttTonicStore\ttConnect\ttL2HttpParser.py`
```python
from TaskTonic import ttTonic
from .ttL1TcpSockets import ttL1TcpSocketHandler


class ttL2HttpParser(ttTonic):
    """
    L2 Protocol Handler for HTTP traffic.
    Transforms byte streams into structured headers and payload using native states.
    Supports both 'server' (Request parsing) and 'client' (Response parsing) roles.
    Includes WebSocket unframing when upgraded.
    """

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        if connection is None:
            raise ValueError("Connection must be provided")

        self.connection = connection
        self.is_client = (self.connection.get('role') == 'client')

        self.socket = self.tt_mark_crucial(ttL1TcpSocketHandler(connection=self.connection))
        self.request_buffer = b''
        self.max_buffer_size = 8192
        self.current_headers = {}
        self.current_method = ''
        self.current_path = ''
        self.current_status = 0
        self.expected_body_length = 0

        # DataFrame parsing state for WebSockets
        self.ws_opcode = None

        self.to_state('headers')

    def ttse__on_socket_data(self, data):
        """Receives raw byte chunks from the L1 transport layer."""
        if not data:
            return

        self.request_buffer += data

        if len(self.request_buffer) > self.max_buffer_size:
            self.log("Buffer limit exceeded. Closing connection.")
            self.ttse__on_connection_lost()
            self.finish()
            return

        self.ttsc__process_buffer()

    # ==========================================
    # HTTP: HEADERS STATE
    # ==========================================
    def ttse_headers__on_enter(self):
        """Reset header variables upon entering the headers state."""
        self.expected_body_length = 0
        self.current_headers = {}
        self.current_status = 0
        self.current_method = ''
        self.current_path = ''

    def ttsc_headers__process_buffer(self):
        """Processes the buffer state machine for headers."""
        if b'\r\n\r\n' in self.request_buffer:
            headers_raw, remaining_data = self.request_buffer.split(b'\r\n\r\n', 1)
            self.request_buffer = remaining_data

            header_text = headers_raw.decode('utf-8', errors='ignore')
            lines = header_text.split('\r\n')

            if len(lines) == 0:
                return

            request_line = lines[0].split(' ', 2)
            if len(request_line) >= 2:
                if not self.is_client:
                    # Server mode: GET /path HTTP/1.1
                    self.current_method = request_line[0]
                    self.current_path = request_line[1]
                else:
                    # Client mode: HTTP/1.1 200 OK
                    status_str = request_line[1]
                    if status_str.isdigit():
                        self.current_status = int(status_str)
                    else:
                        self.current_status = 0

            for line in lines[1:]:
                if ':' in line:
                    key, value = line.split(':', 1)
                    self.current_headers[key.strip().lower()] = value.strip()

            content_length_str = self.current_headers.get('content-length', '0')
            if content_length_str.isdigit():
                self.expected_body_length = int(content_length_str)
            else:
                self.expected_body_length = 0

            self.to_state('body')
            self.ttsc__process_buffer()

    # ==========================================
    # HTTP: BODY STATE
    # ==========================================
    def ttsc_body__process_buffer(self):
        """Processes the buffer state machine for the payload body."""
        if len(self.request_buffer) >= self.expected_body_length:
            body_data = self.request_buffer[:self.expected_body_length]
            self.request_buffer = self.request_buffer[self.expected_body_length:]

            if not self.is_client:
                # Server routing
                if hasattr(self.base, 'ttse__on_l2_http_request'):
                    self.base.ttse__on_l2_http_request(
                        self.current_method,
                        self.current_path,
                        self.current_headers,
                        body_data
                    )
            else:
                # Client routing
                if hasattr(self.base, 'ttse__on_l2_http_response'):
                    self.base.ttse__on_l2_http_response(
                        self.current_status,
                        self.current_headers,
                        body_data
                    )

            self.to_state('headers')
            self.ttsc__process_buffer()

    # ==========================================
    # WEBSOCKET STATE (Upgraded Protocol)
    # ==========================================
    def ttsc__upgrade_to_web_socket(self):
        """Command called by L3 when the HTTP 101 Handshake is complete."""
        self.to_state('websocket')

    def ttsc_websocket__process_buffer(self):
        """Parses incoming WebSocket frames, handles unmasking, and delivers payload."""
        # A minimal WebSocket frame is 2 bytes long
        while len(self.request_buffer) >= 2:
            # First byte: FIN bit and Opcode
            b1 = self.request_buffer[0]
            fin = b1 & 0x80
            opcode = b1 & 0x0F

            # Second byte: Mask bit and Payload Length
            b2 = self.request_buffer[1]
            masked = b2 & 0x80
            payload_length = b2 & 0x7F

            header_length = 2

            # Determine actual payload length if extended
            if payload_length == 126:
                if len(self.request_buffer) < 4:
                    return  # Wait for more data
                payload_length = int.from_bytes(self.request_buffer[2:4], 'big')
                header_length = 4
            elif payload_length == 127:
                if len(self.request_buffer) < 10:
                    return  # Wait for more data
                payload_length = int.from_bytes(self.request_buffer[2:10], 'big')
                header_length = 10

            # If masking is used, the next 4 bytes are the masking key
            masks = None
            if masked:
                if len(self.request_buffer) < header_length + 4:
                    return  # Wait for more data
                masks = self.request_buffer[header_length:header_length + 4]
                header_length += 4

            # Check if we have the full payload in the buffer
            if len(self.request_buffer) < header_length + payload_length:
                return  # Frame incomplete, wait for more data

            # Extract the raw payload
            raw_payload = self.request_buffer[header_length:header_length + payload_length]

            # Slice the buffer to prepare for the next frame
            self.request_buffer = self.request_buffer[header_length + payload_length:]

            # Close connection opcode (0x8)
            if opcode == 0x8:
                self.ttse__on_connection_lost()
                self.finish()
                return

            # Ping opcode (0x9) -> Send Pong
            if opcode == 0x9:
                pong_frame = bytearray([0x8A, payload_length])
                if payload_length > 0:
                    pong_frame.extend(raw_payload)
                self.ttsc__send_data(bytes(pong_frame))
                continue

            # Unmask the payload if required (client to server MUST be masked)
            decoded = bytearray(payload_length)
            if masked:
                for i in range(payload_length):
                    decoded[i] = raw_payload[i] ^ masks[i % 4]
            else:
                decoded = bytearray(raw_payload)

            # Send text frames (opcode 1) or binary frames (opcode 2) up to L3
            if opcode in (0x1, 0x2):
                if hasattr(self.base, 'ttse__on_l2_ws_data'):
                    # Depending on your L3 implementation, you might want to decode text frames here
                    # But providing the raw bytes/string up to L3 is safest.
                    data_to_send = decoded.decode('utf-8', errors='ignore') if opcode == 0x1 else bytes(decoded)
                    self.base.ttse__on_l2_ws_data(data_to_send)

    # ==========================================
    # CORE L1 COMMUNICATION
    # ==========================================
    def ttsc__send(self, data):
        self.socket.ttsc__send(data)

    def ttsc__send_data(self, data):
        """Alternative naming used by WebSocket L3."""
        self.socket.ttsc__send(data)

    def ttse__on_connected(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def ttse__on_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()

```

## `File: TaskTonic\ttTonicStore\ttConnect\ttL3HttpProtocol.py`
```python
import hashlib
import base64
from TaskTonic import ttTonic, ttTimerSingleShot
from .ttL2HttpParser import ttL2HttpParser


class ttL3HttpProtocol(ttTonic):
    """
    L3 Layer handling HTTP protocol, routing, and WebSocket upgrades.
    Communicates upwards to L4 (base) directly via standard ttse__ events.

    Mandatory L4 (Base) API Contract:
    ---------------------------------
    def ttse__on_http_get(self, path, headers): pass
    def ttse__on_http_file(self, path, headers): pass
    def ttse__on_http_post(self, path, headers, body): pass
    def ttse__ws_connected(self, path): pass
    def ttse__ws_disconnected(self, path): pass
    def ttse__ws_rcv_data(self, path, data): pass
    """

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        if connection.get('transport', '') != 'tcp':
            raise ValueError('Connection transport must be tcp')
        if connection.get('parser', '') != 'http':
            raise ValueError('Parser must be http')


        self.parser = self.tt_mark_crucial(ttL2HttpParser(connection))
        self.socket_timeout = connection.get('timeout', (30_000, 5_000))
        self.ws_path = None
        self.timeout_timer = None
        self.upgrade_headers = {}
        self.to_state('http')

    def ttse__on_start(self):
        """Called automatically when the Tonic starts."""
        pass

    def ttse__on_connected(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def ttse__on_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()

    # ==========================================
    # STATE: HTTP
    # ==========================================
    def ttse_http__on_enter(self):
        """Lifecycle hook executed automatically when entering the 'http' state."""
        # Start the timeout timer for HTTP connections.
        # Auto-binds to ttse__on_session_timeout due to the name parameter.
        self.timeout_timer = ttTimerSingleShot(
            seconds=self.socket_timeout[1],
            name='session_timeout'
        )

    def ttse_http__on_l2_http_request(self, method, path, headers, body):
        """Event specific to the 'http' state, triggered by L2."""
        # Restart timer on every received data chunk to prevent timeout
        if self.timeout_timer:
            self.timeout_timer.restart()

        if self._is_websocket_upgrade(headers):
            self.ws_path = path
            self.upgrade_headers = headers
            self.to_state('websocket')
            return

        # Strict API Assumption: self.base implements these
        if hasattr(self.base, 'ttse__on_http_req'):
            self.base.ttse__on_http_req(method, path, headers, body)
        else:
            self.log("Base does not implement ttse__on_http_req")
            self.ttsc_http__send_error(501, "Not Implemented")
            self.finish()

    def ttsc_http__send(self, data, status=200, headers=None):
        """Command specific to sending data while in 'http' state."""
        self._send_as_http_response(data, status, headers)

    def ttsc_http__send_error(self, err_code, err_mess=None, data=None):
        self._send_as_http_error(err_code, err_mess, data)

    def ttse_http__on_session_timeout(self, _):
        """Triggered when the HTTP socket is idle for too long."""
        self.log("Session timed out due to inactivity.")
        self.timeout_timer = None
        self.finish()

    def ttse_http__on_exit(self):
        """Lifecycle hook executed automatically when exiting the 'http' state."""
        if self.timeout_timer:
            self.timeout_timer.finish()

    # ==========================================
    # STATE: WEBSOCKET
    # ==========================================

    def ttse_websocket__on_enter(self):
        """
        Lifecycle hook executed automatically when entering the 'websocket' state.
        Handles the actual upgrade mechanics and disables HTTP timeouts.
        """
        # 1. Inform L2 parser to switch to WebSocket mode via a semantic command
        self.parser.ttsc__upgrade_to_web_socket()

        # 2. Construct and send the HTTP 101 Switching Protocols response
        ws_key = self.upgrade_headers.get('sec-websocket-key', '')
        magic_string = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        accept_hash = hashlib.sha1((ws_key + magic_string).encode('utf-8')).digest()
        accept_key = base64.b64encode(accept_hash).decode('utf-8')

        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept_key}\r\n\r\n"
        )
        self._send_as_http_response(response.encode('utf-8'))

        # 3. Inform L4 base that upgrade is complete
        self.base.ttse__ws_connected(self.ws_path)

    def ttse_websocket__on_l2_ws_data(self, data):
        """Event specific to the 'websocket' state."""
        self.base.ttse__ws_rcv_data(self.ws_path, data)

    def ttsc_websocket__send(self, data, status=200, headers=None):
        """Command specific to sending data while in 'websocket' state."""
        self._send_as_ws_frame(data)

    def ttse_websocket__on_exit(self):
        """Lifecycle hook executed automatically when exiting the 'websocket' state."""
        self.base.ttse__ws_disconnected(self.ws_path)

    # ==========================================
    # HELPERS
    # ==========================================

    def _send_as_http_response(self, data, status=200, headers=None, status_msg=None):
        """Format basic HTTP headers if missing and send to L2."""
        if isinstance(data, str):
            data = data.encode('utf-8')

        if not data.startswith(b"HTTP/"):
            # Use the provided status message, or fall back to a default
            if status_msg is None:
                status_msg = "OK" if status == 200 else "Status"

            header_lines = [
                f"HTTP/1.1 {status} {status_msg}",
                f"Content-Length: {len(data)}"
            ]

            # Add dynamic headers
            if headers and isinstance(headers, dict):
                for key, val in headers.items():
                    header_lines.append(f"{key}: {val}")

            # Closing header
            header_lines.append("\r\n")
            header_str = "\r\n".join(header_lines)

            data = header_str.encode('utf-8') + data

        self.parser.ttsc__send(data)

    def _send_as_http_error(self, err_code, err_mess=None, data=None):
        """Format basic HTTP error response, inject default explanations and send to L2."""
        http_status_codes = {
            400: ("Bad Request", "The server cannot process the request due to a client error."),
            401: ("Unauthorized", "Authentication is required and has failed or not yet been provided."),
            403: ("Forbidden", "The client does not have access rights to the requested content."),
            404: ("Not Found", "The server cannot find the requested resource."),
            405: ("Method Not Allowed", "The request method is known but not supported by the target resource."),
            408: ("Request Timeout", "The server would like to shut down this unused connection."),
            409: ("Conflict", "The request conflicts with the current state of the server."),
            429: ("Too Many Requests", "The client has sent too many requests in a given amount of time."),
            500: ("Internal Server Error", "The server encountered an unexpected condition."),
            501: ("Not Implemented",
                  "The server does not support the functionality required to fulfill the request."),
            502: ("Bad Gateway", "The server received an invalid response from the upstream server."),
            503: ("Service Unavailable", "The server is currently unable to handle the request."),
            504: ("Gateway Timeout", "The server did not receive a timely response from the upstream server.")
        }

        if err_code in http_status_codes:
            default_mess, explanation = http_status_codes[err_code]
        else:
            default_mess = "Error"
            explanation = "Error"

        if err_mess is None:
            err_mess = default_mess

        if data is None:
            # Build a helpful default body containing the explanation
            data = f"{err_code} {err_mess}\n\nDetails: {explanation}"

        # Delegate the actual formatting and packing entirely to _send_as_http_response
        self._send_as_http_response(
            data=data,
            status=err_code,
            headers={'Content-Type': 'text/plain'},
            status_msg=err_mess
        )

    def _send_as_ws_frame(self, data):
        """Format as a basic unmasked WebSocket text frame and send to L2."""
        if isinstance(data, str):
            data = data.encode('utf-8')

        frame = bytearray()
        frame.append(129)  # FIN bit set + Text frame opcode (0x1)

        length = len(data)
        if length <= 125:
            frame.append(length)
        elif length <= 65535:
            frame.append(126)
            frame.extend(length.to_bytes(2, 'big'))
        else:
            frame.append(127)
            frame.extend(length.to_bytes(8, 'big'))

        frame.extend(data)
        self.parser.ttsc__send_data(bytes(frame))

    def _is_websocket_upgrade(self, headers):
        """Check if 'Upgrade' header requests 'websocket'."""
        if headers:
            upgrade_val = headers.get('upgrade', '').lower()
            if upgrade_val == 'websocket':
                return True
        return False



    
```

## `File: TaskTonic\ttTonicStore\ttConnect\ttL0SelectorService.py`
```python
# TaskTonic/ttTonicStore/ttNetworking/ttL0SelectorService.py

from TaskTonic import ttCatalyst, ttSparkleStack
import socket
import selectors
import threading
import queue
import time


'''
Designer Note: 
The SelectorHandler is designed as a catalyst for both itself and the socket handlers. This ensures 
that all 'sparkles' are executed from the same thread, which is required because Python's selectors 
are not thread-safe by design.

In the sparkling loop, we need to monitor both the catalyst queue and selector events. Since we 
want to avoid polling (busy waiting), a adapted queue is created: MyNotifyingQueue. Putting data now 
also signals a notification channel to trigger a selector event. This wakes up the loop, allowing 
it to process the queue and execute the sparkles.
'''

class SelectorService(ttCatalyst):
    """
    The central engine for OS-level network I/O.
    This Catalyst blocks on selectors.select() instead of a standard queue,
    making it highly efficient for handling (thousands of) sockets.
    """
    # NEW SERVICE NAME to avoid conflicts with legacy code
    _tt_is_service = 'networking_selector_service'
    _tt_base_liquid = True
    _tt_force_stealth_logging = True

    def __init__(self, *args, **kwargs):
        super().__init__(dont_start_yet=True)

        self.register_data = {}
        self._queue_filled_notify_channel = None
        self._queue_filled_notify_channel_read = None

        # Startup notifier
        self.selector = selectors.DefaultSelector()
        self._queue_filled_notify_channel, self._queue_filled_notify_channel_read = socket.socketpair()
        self._queue_filled_notify_channel.setblocking(False)
        self._queue_filled_notify_channel_read.setblocking(False)

        # Register the notification socket
        self.selector.register(
            self._queue_filled_notify_channel_read,
            selectors.EVENT_READ,
            (1, self._handle_queue_filled_notify_channel, None)
        )
        self.start_sparkling()

    def _init_service(self, *args, context=None, **kwargs):
        pass

    def new_catalyst_queue(self):
        class MyNotifyingQueue(queue.SimpleQueue):
            def __init__(self, catalyst, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.catalyst = catalyst

            def put(self, item):
                super().put(item)
                try:
                    # Wake up the selector loop!
                    self.catalyst._queue_filled_notify_channel.send(b'1')
                except:
                    pass

        return MyNotifyingQueue(self)

    def sparkle(self):
        self.thread_id = threading.get_ident()
        sp_stck = ttSparkleStack()
        sp_stck.catalyst = self
        self.sparkling = True
        sparkles_in_queue = True

        while self.sparkling:
            reference = time.time()
            next_timer_expire = 0.0

            while next_timer_expire == 0.0:
                if self.timers:
                    next_timer_expire = self.timers[0].check_on_expiration(reference)
                else:
                    next_timer_expire = 60.0

            if sparkles_in_queue:
                next_timer_expire = 0.0

            try:
                # Block efficiently at the OS level
                events = self.selector.select(timeout=next_timer_expire)

                sp_stck.push(self, 'os_network_event')
                for key, mask in events:
                    sock = key.fileobj
                    mode, rd_sparkle, wr_sparkle = key.data

                    if mode == 1:  # Connection read/write (TCP or UDP data)
                        if mask & selectors.EVENT_READ:
                            # Check socket type to determine the correct read method
                            if sock.type == socket.SOCK_DGRAM:
                                try:
                                    # UDP: Read datagram and capture sender address
                                    data, addr = sock.recvfrom(65535)
                                    if data:
                                        # Queue the Sparkle with data AND address
                                        rd_sparkle(data, addr)
                                except OSError:
                                    pass
                            else:
                                try:
                                    # TCP: Read stream data
                                    data = sock.recv(65536)
                                except OSError:
                                    data = b''

                                # An empty byte string in TCP means the connection is closed
                                if not data:
                                    self.unregister(sock=sock)

                                # Queue the Sparkle with just the data
                                rd_sparkle(data)

                        if mask & selectors.EVENT_WRITE:
                            wr_sparkle()

                    elif mode == 2:  # TCP server accept
                        conn, addr = sock.accept()
                        conn.setblocking(False)
                        rd_sparkle(conn, addr)
                sp_stck.pop()

            except TimeoutError:
                pass
            except OSError as e:
                if getattr(e, 'winerror', 0) == 10038:
                    pass  # Bad file descriptor
                else:
                    raise e
            except Exception:
                raise

            # Process pending TaskTonic Sparkles
            try:
                instance, sparkle, args, kwargs, sp_stck.source = self.catalyst_queue.get_nowait()
                sp_name = sparkle.__name__
                sp_stck.push(instance, sp_name)
                instance._execute_sparkle(sparkle, *args, **kwargs)
                sp_stck.pop()

                sp_stck.source = (instance, sp_name)
                while self.extra_sparkles:
                    instance, sparkle, args, kwargs = self.extra_sparkles.pop(0)
                    sp_stck.push(instance, sparkle.__name__)
                    instance._execute_sparkle(sparkle, *args, **kwargs)
                    sp_stck.pop()
                sparkles_in_queue = True
            except queue.Empty:
                sparkles_in_queue = False

        # Cleanup
        self.selector.unregister(self._queue_filled_notify_channel_read)
        self._queue_filled_notify_channel.close()
        self._queue_filled_notify_channel_read.close()

    def _handle_queue_filled_notify_channel(self, data):
        pass  # Flush the dummy byte

    def register(self, sock, context, mode=1, mask=None, rd=None, wr=None, rd_sparkle=None, wr_sparkle=None):
        if sock is None: sock = context.comm_socket

        if mask is None:
            mask = 0
            if rd is not None and rd: mask |= selectors.EVENT_READ
            if wr is not None and wr: mask |= selectors.EVENT_WRITE
            if mask == 0: mask = selectors.EVENT_READ

        if rd_sparkle is None:
            defaults_rd = ['ttse__on_socket_rd', 'ttse__on_udp_data', 'ttse__on_tcp_data']
            for default_name in defaults_rd:
                if hasattr(context, default_name):
                    rd_sparkle = getattr(context, default_name)
                    break
            # Fail-fast alleen als we NU direct willen lezen en niets hebben gevonden
            if mask & selectors.EVENT_READ and rd_sparkle is None:
                raise RuntimeError(
                    f"[{context.name}] Selector registration failed: Socket configured for "
                    f"READ events, but no default method found."
                )

        if wr_sparkle is None:
            defaults_wr = ['ttse__on_socket_wr', 'ttse__on_udp_wr', 'ttse__on_tcp_wr']
            for default_name in defaults_wr:
                if hasattr(context, default_name):
                    wr_sparkle = getattr(context, default_name)
                    break
            if mask & selectors.EVENT_WRITE and wr_sparkle is None:
                raise RuntimeError(
                    f"[{context.name}] Selector registration failed: Socket configured for "
                    f"WRITE events, but no default method found."
                )

        self.register_data[sock] = {'mask': mask, 'data': (mode, rd_sparkle, wr_sparkle)}
        self.selector.register(sock, mask, (mode, rd_sparkle, wr_sparkle))

    def unregister(self, sock=None):
        try:
            self.selector.unregister(sock)
        except:
            pass
        try:
            self.register_data.pop(sock)
        except:
            pass

    def modify(self, sock, mask=None, rd=None, wr=None):
        if mask is None:
            mask = self.register_data[sock]['mask']
            if rd is not None:
                mask = mask & ~selectors.EVENT_READ | (selectors.EVENT_READ if rd else 0)
            if wr is not None:
                mask = mask & ~selectors.EVENT_WRITE | (selectors.EVENT_WRITE if wr else 0)

        if mask == 0:
            if self.register_data[sock]['mask'] != 0:
                self.selector.unregister(sock)
        else:
            if self.register_data[sock]['mask'] == 0:
                self.selector.register(sock, mask, self.register_data[sock]['data'])
            else:
                self.selector.modify(sock, mask, self.register_data[sock]['data'])
        self.register_data[sock]['mask'] = mask

    def _ttss__main_catalyst_finished(self):
        pass

```

## `File: TaskTonic\ttTonicStore\ttConnect\ttL1TcpSockets.py`
```python
import socket, errno

from TaskTonic import ttTonic, ttLog, ttTimerSingleShot
from .ttL0SelectorService import SelectorService

class ttL1TcpSocketHandler(ttTonic):
    def __init__(self, connection=None, **kwargs):

        self.selector_service = self.tt_mark_crucial(SelectorService())
        super().__init__(catalyst='networking_selector_service', **kwargs)

        if connection is None:
            raise ValueError('Connection must be specified')
        self.connection = connection

        # connection check and init
        if connection.get('transport', '') != 'tcp':
            raise ValueError('Connection transport must be tcp')

        # init
        self.comm_socket = None
        self.comm_addr = None
        self.retry = 0
        self.rcv_buf = b''
        self.send_buf = b''
        self.buffering_send = False

        self.host = connection['host']
        self.port = connection['port']

        conn_role = connection.get('role', '')

        if conn_role == 'server':
            raise ValueError('Server configuration not supported, use Server class instead')

        elif conn_role == 'client':
            self.to_state('init_client')

        elif conn_role == 'session':
            self.to_state('init_session')
        else:
            raise ValueError('Error in connection dict, unknown role')

    def ttse__on_start(self):
        pass

    def ttse_init_session__on_enter(self):
        listener = self.ledger.get_tonic_by_id(self.connection['session']['listener_id'])
        self.comm_addr = self.connection['session']['addr']
        self.comm_socket = listener.claim_client(self.comm_addr)
        self.selector_service.register(self.comm_socket, self)
        self.to_state('connected')

    def ttse_init_client__on_enter(self):
        self.log(f'Init client: connect to {self.host}:{self.port}')
        self.comm_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.comm_socket.setblocking(False)

        try:
            self.selector_service.register(self.comm_socket, self, wr=1)
            self.comm_socket.connect((self.host, self.port))
        except BlockingIOError as e:
            # Dit is het verwachte asynchrone gedrag: de verbinding is 'in progress'
            if e.errno == errno.EINPROGRESS or e.errno == errno.WSAEWOULDBLOCK:
                self.to_state('client_wait_for_connection')
            else:
                self.log(f"Blocking connection error: {e}")
                self.finish()
            return
        except Exception as e:
            # Vangt socket.gaierror (DNS fouten), ConnectionRefusedError, etc. af
            self.log(f"Connection failed (Network/DNS error): {e}")
            self.finish()
            return

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')

    def ttse_client_wait_for_connection__on_socket_wr(self):
        err = self.comm_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if err:
            import os
            self.log(f"Connection failed: {os.strerror(err)}")
            self.selector_service.unregister(self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None

            if self.retry > 3:
                self.finish()
            else:
                self.retry += 1
                self.to_state('wait_for_retry')
            return

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')

    def ttse_wait_for_retry__on_enter(self):
        self.log("Scheduling connection retry in 2 seconds...")
        ttTimerSingleShot(seconds=2, name='tm_retry')

    def ttse_wait_for_retry__on_tm_retry(self, _):
        self.log("Attempting to reconnect to the server...")
        self.to_state('init_client')

    def ttse_connected__on_enter(self):
        self.selector_service.modify(self.comm_socket, rd=1, wr=0)
        self._update_connection_active()

    def ttse_connected__on_socket_rd(self, data):
        if data:
            self.base.ttse__on_socket_data(data)
        else:
            self.finish()

    def ttse_connected__on_socket_wr(self):
        self._send(self.send_buf)

    def ttsc_connected__send(self, data):
        self._send(data)

    def ttsc_connected__send_data(self, bdata):
        if self.buffering_send:
            self.send_buf += bdata
        else:
            self._send(bdata)

    def _send(self, bdata):
        try:
            sent = self.comm_socket.send(bdata)
        except BlockingIOError:
            sent = 0

        if sent == len(bdata):
            self.send_buf = b''
            self.buffering_send = False
            self.selector_service.modify(self.comm_socket, wr=0)
        else:
            self.send_buf = bdata[sent:]
            self.buffering_send = True
            self.selector_service.modify(self.comm_socket, wr=1)

    def ttse_connected__on_exit(self):
        self.log(f'Disconnected from {self.comm_addr}')
        self._update_connection_lost()

    def ttse__on_finished(self):
        """Cleanup socket resources before allowing the tonic to complete."""
        if hasattr(self.base, 'ttse__on_socket_finished'):
            self.base.ttse__on_socket_finished()

        if self.comm_socket:
            self.selector_service.unregister(sock=self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None
            if self.connection['role'] == 'session':
                listener = self.ledger.get_tonic_by_id(self.connection['session']['listener_id'])
                if listener:
                    listener.release_client(self.comm_addr)

    #== Helper methods ===========================================================================================
    def _update_connection_active(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def _update_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()

```

## `File: TaskTonic\ttTonicStore\ttConnect\ttL1TcpListener.py`
```python
import socket, threading

from TaskTonic import ttTonic, ttLog, ttTimerSingleShot
from .ttL0SelectorService import SelectorService


class ttL1TcpListener(ttTonic):
    def __init__(self, connection=None, on_new_sparkle=None, **kwargs):
        self.selector_service = self.tt_mark_crucial(SelectorService())
        super().__init__(catalyst='networking_selector_service', **kwargs)

        self.connection = connection if connection is not None else {}

        if connection.get('role', '') != 'server':
            raise ValueError("Connection role for ttL1TcpListener must be 'server'")
        if connection.get('transport', '') != 'tcp':
            raise ValueError("Transport for ttL1TcpListener must be 'tcp'")

        addr = connection.get('addr', (None, None))
        self.port = connection.get('port', addr[1])
        self.host = connection.get('host', addr[0])
        if self.port is None or self.host is None:
            raise ValueError("Port and host must be specified for ttL1TcpListener")

        if 'server' not in connection:
            raise ValueError("Server configuration must be specified for ttL1TcpListener")

        server = connection['server']
        self.max_clients = server.get('max_clients')
        self.max_os_listen = server.get('max_os_listen')
        self.close_after_last_socket = server.get('close_after_last_socket', False)

        if self.max_os_listen is None:
            self.max_os_listen = 1 if self.max_clients and self.max_clients == 1 else 511
        self.max_reached = False

        self.server_socket = None
        self.clients = {}
        self.on_new_sparkle = on_new_sparkle

    def ttse__on_start(self):
        self.log(f'Init listener: {self.host}:{self.port}')
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(self.max_os_listen)
        self.server_socket.setblocking(False)
        self.selector_service.register(self.server_socket, self, rd=1, mode=2, rd_sparkle=self.ttse__on_incoming_connection)

    def ttse__on_incoming_connection(self, conn, addr):
        self.log(f'New client {addr[0]}:{addr[1]} connected to listener {self.host}:{self.port}')

        self.clients[addr] = {
            'conn': conn,
        }

        session_connection = {
            'role': 'session',
            'transport': 'tcp',
            'parser': self.connection.get('parser'),
            'host': self.host,
            'port': self.port,
            'addr': (self.host, self.port),
            'session': {
                'addr': addr,
                'listener_id': self.id,
            },
            'timeout': self.connection.get('timeout'),
        }

        if self.on_new_sparkle: self.on_new_sparkle(session_connection)

        if len(self.clients) == self.max_clients:
            self.log(f'Listener {self.host}:{self.port} reached max clients ({self.max_clients})')
            self.selector_service.modify(self.server_socket, rd=0)
            self.max_reached = True

    def ttsc__recheck_max_clients(self):
        client_cnt = len(self.clients)
        if self.close_after_last_socket and client_cnt ==0:
            self.log(f'Listener {self.host}:{self.port} closed after last client')
            self.finish()
            return

        if self.max_reached and client_cnt < self.max_clients:
            self.log(f'Listener {self.host}:{self.port} reopened for new clients')
            self.selector_service.modify(self.server_socket, rd=1)
            self.max_reached = False

    def ttse__on_finished(self):
        self.selector_service.unregister(sock=self.server_socket)
        self.server_socket.close()
        for client in self.clients.values():
            client['conn'].close()

    # == Client admin ======================================================================================
    def release_client(self, addr):
        if self.catalyst.thread_id != threading.get_ident():
            raise RuntimeError("Must be called from L1 tonic in the selector service thread")

        client_admin = self.clients.pop(addr, None)
        if client_admin is None: return

        conn = client_admin['conn']
        conn.close()

        if self.max_reached: self.ttsc__recheck_max_clients()

    def claim_client(self, addr):
        if self.catalyst.thread_id != threading.get_ident():
            raise RuntimeError("Must be called from L1 tonic in the selector service thread")

        client_admin = self.clients.get(addr)
        if client_admin is None: return None
        if client_admin.get('claimed', False): return None
        client_admin['claimed'] = True

        return client_admin['conn']

```

## `File: TaskTonic\ttTonicStore\ttConnect\ttTcpServer.py`
```python
from TaskTonic import ttTonic, ttLog
from .ttL1TcpListener import ttL1TcpListener


class ttTcpServer(ttTonic):
    _tt_auto_finish_without_infusions = False
    _simple_path_router = None

    def __init__(
        self,
        host, port,
        parser='http',
        max_clients=-1, # no limit
        max_os_listen=None, # None creates default 1 when max_clients == 1, else 511
        timeout=None,
        close_after_last_socket = False,
        **kwargs
    ):
        super().__init__(**kwargs)

        if isinstance(timeout, int):
            timeout = (timeout, timeout)
        elif isinstance(timeout, (tuple, list)):
            timeout = (timeout[0], timeout[1])
        else:
            timeout = (30, 30)

        self.connection = {
            'role': 'server',
            'transport': 'tcp',
            'parser': parser,
            'host': host,
            'port': port,
            'addr': (host, port),
            'server': {
                'max_clients': max_clients,
                'max_os_listen': max_os_listen if max_os_listen is not None else 1 if max_clients == 1 else 511,
                'close_after_last_socket': close_after_last_socket
            },
            'timeout': timeout,
        }
        self.listener = None

    def ttse__on_start(self):
        self.log(f'Init {self.connection['role']} server: {self.connection['host']}:{self.connection['port']}')
        self.listener = ttL1TcpListener(connection=self.connection, on_new_sparkle=self.ttse__on_new_session)

    def ttse__on_new_session(self, connection):
        if hasattr(self.base, 'ttse__on_new_session'): # delegate to base server
            self.base.ttse__on_new_session(connection)
        else: # simple server, handles sessions events by itself
            ttTcpSimpleSession(connection=connection, path_router=self._simple_path_router)


class ttTcpSession(ttTonic):
    def __init__(self, connection, path_router=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        if path_router is None and self.connection['parser'] == 'http':
            self.path_router = {
                'GET': {
                    '/': 'ttse__on_http_get_file',
                },
            }
        else:
            self.path_router = path_router

    def _ttss__tonic_startup(self):
        super()._ttss__tonic_startup()

        # add to system sparkle, this hold on_start clean
        addr = self.connection['session']['addr']
        self.log(f'New session {addr[0]}:{addr[1]}')
        self.session = self.tt_mark_crucial(self._start_new_session(connection=self.connection))

    def ttse__on_start(self):
        pass

    # == Session commands ===============================================================================
    def ttsc__send(self, data, status=200, headers=None):
        self.session.ttsc__send(data, status=status, headers=headers)

    def ttsc__send_error(self, err_code, err_mess=None, data=None):
        self.session.ttsc__send_error(err_code, err_mess, data)

    # == Session api to handle ==========================================================================
    # def ttse__on_http_get(self, path, headers): pass
    # def ttse__on_http_post(self, path, headers, body): pass
    # def ttse__ws_connected(self, path): pass
    # def ttse__ws_disconnected(self, path): pass
    # def ttse__ws_rcv_data(self, path, data): pass

    # == Path router ====================================================================================
    def ttse__on_http_req(self, method, path, headers, data):
        if method not in self.path_router:
            self.log(f'HTTP {method} not implemented')
            self.ttsc__send_error(405)
            self.ttsc__finish()
            return

        path_router = self.path_router[method]

        # Scan the router for a matching prefix
        for prefix, handler_name in path_router.items():
            if path.startswith(prefix):
                # Safely get the method from the base (MyServer)
                handler_method = getattr(self, handler_name, getattr(self.base, handler_name, None))

                if handler_method:
                    self.log(f'HTTP {method} {path} -> {handler_name}')
                    # Pass the method along so _routed_sparkle knows the exact signature required
                    self._routed_sparkle(handler_method, method, path, headers, data)
                    return

        # No valid path found for method
        self.log(f'HTTP {method} {path} not found')
        self.ttsc__send_error(404)
        self.ttsc__finish()

    def _routed_sparkle(self, handler_method, method, path, headers, data):
        # We explicitly check the HTTP method, NOT whether 'data' contains bytes
        if method in ['POST', 'PUT', 'PATCH']:
            handler_method(self, path, headers, data)
        else:
            handler_method(self, path, headers)


    # == Helpers =====================================================================================
    def _start_new_session(self, *args, **kwargs):
        from .ttL3HttpProtocol import ttL3HttpProtocol
        sessions = {
            'http': ttL3HttpProtocol,
            'transparent': None,
            'str': None,
            'dict': None,
        }
        session_type = sessions[self.connection['parser']]
        return session_type(*args, **kwargs)


class ttTcpSimpleSession(ttTcpSession):
    # == Session api to handle ==========================================================================
    #  adds session to api, to send back data

    def ttse__ws_connected(self, path):
        raise NotImplementedError('Simple server does not support WebSocket')

    def ttse__ws_disconnected(self, path):
        raise NotImplementedError('Simple server does not support WebSocket')

    def ttse__ws_rcv_data(self, path, data):
        raise NotImplementedError('Simple server does not support WebSocket')
```

## `File: TaskTonic\ttTonicStore\ttConnect\ttL3HttpClientProtocol.py`
```python
from TaskTonic import ttTonic
from .ttL2HttpParser import ttL2HttpParser

class ttL3HttpClientProtocol(ttTonic):
    """
    L3 Protocol Session for outgoing HTTP client connections.
    Builds the HTTP request strings and delegates parsed responses upward.
    """

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)

        if connection is None:
            raise ValueError("Connection must be provided")

        self.connection = connection
        self.parser = self.tt_mark_crucial(ttL2HttpParser(connection=self.connection))

    def ttse__on_start(self):
        self.log("L3 HTTP Client Session started.")

    def ttse__on_connected(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def ttse__on_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()


    def ttsc__send_get_request(self, path, extra_headers=None):
        host = self.connection.get('host', 'localhost')
        headers = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n"

        if extra_headers:
            for key, value in extra_headers.items():
                headers += f"{key}: {value}\r\n"

        headers += "\r\n"
        self.parser.ttsc__send(headers.encode('utf-8'))

    def ttsc__send_post_request(self, path, payload, extra_headers=None):
        host = self.connection.get('host', 'localhost')
        payload_bytes = payload.encode('utf-8')
        content_length = len(payload_bytes)

        headers = (
            f"POST {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"Content-Length: {content_length}\r\n"
            f"Connection: close\r\n"
        )

        if extra_headers:
            for key, value in extra_headers.items():
                headers += f"{key}: {value}\r\n"

        headers += "\r\n"

        full_request = headers.encode('utf-8') + payload_bytes
        self.parser.ttsc__send(full_request)

    def ttse__on_l2_http_response(self, status, headers, body):
        if hasattr(self.base, 'ttse__on_http_response'):
            self.base.ttse__on_http_response(status, headers, body)

```

## `File: TaskTonic\ttTonicStore\ttConnect\ttHttpClient.py`
```python
from TaskTonic import ttTonic, ttTimerSingleShot
from .ttL3HttpClientProtocol import ttL3HttpClientProtocol

class _HttpClientBase(ttTonic):
    def __init__(self, host, port, path, headers=None, timeout=3, retries=3, **kwargs):
        super().__init__(**kwargs)
        self.connection = {
            'role': 'client',
            'transport': 'tcp',
            'parser': 'http',
            'host': host,
            'port': port,
        }
        self.session = None
        self.tm = None
        self.timeout = timeout
        self.retries = retries

    def ttse__on_start(self):
        self.ttsc__start_new_session()

    def ttsc__start_new_session(self):
        self.session = ttL3HttpClientProtocol(connection=self.connection)
        self.tm = ttTimerSingleShot(seconds=self.timeout, name='session_timeout')

    def ttse__on_connected(self):
        pass

    def ttse__on_http_response(self, status, headers, body):
        # Determine the logical result based on standard HTTP status codes
        if 200 <= status < 300:
            result_str = 'success'
        else:
            result_str = 'http_error'
        self._notify_base( result_str, status, body)
        self.finish()

    def ttse__on_session_timeout(self, _):
        if self._no_retries_left():
            self.log("HTTP Request timed out.")
            self._notify_base( 'timeout', 408, 'Request timed out')
            self.finish()

    def _ttss__on_infusion_completed(self, infusion):
        if self.session is not None and self.session == infusion:
            if self._no_retries_left():
                self._notify_base( 'failed', 0, 'Session terminated prematurely')
                self.finish()
        super()._ttss__on_infusion_completed(infusion)

    def finish(self):
        self.session=None
        super().finish()

    def _no_retries_left(self):
        self.retries -= 1
        if self.retries > 0:
            self.session.finish()
            self.tm.finish()
            self.session = None
            self.tm = None
            self.ttsc__start_new_session()
            return False
        return True


    def _notify_base(self, result, http_status, data):
        try:
            name = self.name.strip().lower().replace(" ", "_")
            sparkle_back = \
                getattr(self.base, f"ttse__on_{name}_result",
                getattr(self.base, f"ttse__on_req_{name}_result",
                getattr(self.base, "ttse__on_http_req_result",
                None)))
            sparkle_back(self, result, http_status, data)
        except AttributeError:
            raise AttributeError(f"{self.base} does not have a valid sparkle_back for http requests")


class ttHttpGet(_HttpClientBase):
    """One-shot HTTP GET Client."""
    def __init__(self, host, port, path, headers=None, timeout=3, retries=3, **kwargs):
        super().__init__(host, port, path, headers=headers, timeout=timeout, retries=retries, **kwargs)
        self.path = path
        self.headers = headers

    def ttse__on_connected(self):
        self.session.ttsc__send_get_request(self.path, self.headers)


class ttHttpPost(_HttpClientBase):
    """One-shot HTTP POST Client."""
    def __init__(self, host, port, path, payload, headers=None, timeout=3, retries=3, **kwargs):
        super().__init__(host, port, path, headers=headers, timeout=timeout, retries=retries, **kwargs)
        self.path = path
        self.headers = headers
        self.payload = payload

    def ttse__on_connected(self):
        self.session.ttsc__send_post_request(self.path, self.payload, self.headers)


class ttHttpWebSocket(_HttpClientBase):
    """
    Persistent WebSocket Client.
    Overrides standard HTTP completion to maintain an active connection.
    """

    def __init__(self, host, port, path, headers=None, timeout=5, retries=3, **kwargs):
        super().__init__(host, port, path, headers=headers, timeout=timeout, retries=retries, **kwargs)
        self.path = path
        self.headers = headers if headers is not None else {}
        self.is_upgraded = False

    def ttse__on_connected(self):
        # Triggered by _HttpClientBase when the TCP connection is established
        self.log(f"Initiating WebSocket handshake for {self.path}")
        # Assuming the session has a method to format and send the handshake
        self.session.ttsc__send_ws_handshake(self.path, self.headers)

    def ttse__on_http_response(self, status, headers, body):
        # Override the base behavior which expects 200-299 and finishes the liquid
        if status == 101:
            self.is_upgraded = True
            self.log("WebSocket handshake successful. Upgraded to WS.")

            # Stop the initial connection timeout timer
            if self.tm:
                self.tm.finish()
                self.tm = None

            self._notify_ws_event('connected', None)
        else:
            self.log(f"WebSocket handshake failed. Status: {status}")
            self._notify_ws_event('failed', status)
            self.finish()

    def ttse__ws_rcv_data(self, data):
        # Sparkle called by the session when a WebSocket frame is received
        if self.is_upgraded:
            self._notify_ws_event('data', data)

    def ttsc__send_message(self, message):
        # Method for the base to send data out
        if self.is_upgraded:
            if self.session:
                self.session.ttsc__send_ws_frame(message)
        else:
            self.log("Cannot send message: WebSocket is not upgraded.")

    def _notify_ws_event(self, event_type, data):
        """Routes specific WS events to the parent base."""
        try:
            name = self.name.strip().lower().replace(" ", "_")
            sparkle_back = getattr(
                self.base, f"ttse__on_{name}_ws_{event_type}",
                getattr(self.base, f"ttse__on_ws_{event_type}", None)
            )

            if sparkle_back:
                sparkle_back(self, data)

        except AttributeError:
            raise AttributeError(f"{self.base} does not have a valid sparkle for {event_type}")

```

