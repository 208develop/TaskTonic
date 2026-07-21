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

        from .ttTonic import ttTonic
        from .ttLiquid import ttLiquid, ttFinishedLiquid
        s = 'Ledger dump'

        # Changed from iterating list to iterating dict values
        for t in self.tonics.values():
            if isinstance(t, ttLiquid):
                if t.base is None:
                    s += sdumptonic(t, None, ' - ')
            elif isinstance(t, ttFinishedLiquid):
                s += f'\n - {t.id:02d}[{t.name}] <COMPLETED>'
            elif isinstance(t, self.Reservation):
                s += f'\n - <RESERVATION> {t.id:02d}[{t.name}]'

        return s + '\n'
