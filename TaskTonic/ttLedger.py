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