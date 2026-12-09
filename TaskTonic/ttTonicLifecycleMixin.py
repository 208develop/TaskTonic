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