# ttTonicStateMixin.py
from typing import Any, Dict, Tuple, TYPE_CHECKING
from .ttContext import assert_not_in_init
from .ttLedger import ttTime
from .ttParcel import ttStateParcel


class ttTonicStateMixin:
    """
    Mixin handling the n-layer state machine logic for TaskTonic.
    Schedules state transitions and on_exit/on_enter hooks as follow-up sparkles on the Catalyst.
    """

    if TYPE_CHECKING:
        id: int
        name: str
        ledger: Any
        distiller: Any
        catalyst: Any
        _resolved_log_mode: str
        _state_layers: Dict[int, Tuple[Any, Any]]
        _next_states: Dict[int, Tuple[Any, Any]]
        _next_state_payloads: Dict[int, Any]
        _sorted_layers: list
        _tt_sparkle_map: Dict[str, Any]

        def _submit_trace(self, trace_dict: dict) -> None:
            pass

        def _is_overridden(self, sparkle_name: str) -> bool:
            return False

        def _queue_follow_up_sparkle(self, sparkle_name: str, *args: Any, **kwargs: Any) -> None:
            pass

    def get_state(self, layer: int = 0) -> Tuple[Any, Any]:
        """Returns the current (primary, sub_state) tuple for the given layer."""
        return getattr(self, "_state_layers", {}).get(layer, (None, None))

    def to_state(self, state, layer: int = 0, payload: Any = None):
        assert_not_in_init(f"call to_state({state!r}) on '{self.name}'")

        if self.ledger.context.get_base() is not self:
            raise RuntimeError(
                f"Strict Encapsulation Error: Cannot alter internal state of '{self.name}' from outside."
            )

        if state is None:
            state_tuple = (None, None)
        elif isinstance(state, tuple):
            if len(state) >= 2:
                state_tuple = (state[0], state[1])
            elif len(state) == 1:
                state_tuple = (state[0], None)
            else:
                state_tuple = (None, None)
        else:
            state_tuple = (state, None)

        self._next_states[layer] = state_tuple
        if payload is not None:
            if not hasattr(self, "_next_state_payloads"):
                self._next_state_payloads = {}
            self._next_state_payloads[layer] = payload
        elif hasattr(self, "_next_state_payloads"):
            self._next_state_payloads.pop(layer, None)

    def to_sub_state(self, sub_state, layer: int = 0, payload: Any = None):
        current_primary, _ = self.get_state(layer=layer)
        self.to_state((current_primary, sub_state), layer=layer, payload=payload)

    def _commit_state_transitions(self):
        """
        Called at the end of a Sparkle if _next_states is non-empty.
        Stages all exit hooks, the state update, and enter hooks as immediate follow-up sparkles.
        """
        if not getattr(self, "_next_states", None):
            return

        planned_transitions = self._next_states.copy()
        self._next_states.clear()

        payloads_map = getattr(self, "_next_state_payloads", None)
        planned_payloads = payloads_map.copy() if payloads_map else {}
        if payloads_map:
            payloads_map.clear()

        _, active_sparkle = self.ledger.context.get_calling_sparkle()
        active_tag = self.ledger.context.get_active_log_tag()

        if getattr(self, "_resolved_log_mode", "OFF") not in ("STEALTH", "OFF"):
            self._submit_trace({
                "type": "system",
                "system": "commit_state_transitions",
                "source": getattr(self, "name", "Unknown"),
                "id": getattr(self, "id", None),
                "transitions": planned_transitions,
                "trigger_sparkle": active_sparkle,
                "log_tag": active_tag,
                "timestamp": ttTime.now(),
            })

        for layer, new_state_tuple in planned_transitions.items():
            old_state_tuple = self._state_layers.get(layer, (None, None))

            if old_state_tuple == new_state_tuple:
                continue

            self._schedule_state_change(
                layer,
                old_state_tuple,
                new_state_tuple,
                payload=planned_payloads.get(layer),
                trigger_sparkle=active_sparkle,
                trigger_tag=active_tag,
            )

    def _ttss__set_layer_state(
        self,
        layer,
        new_state_tuple,
        trigger_sparkle=None,
        trigger_tag=None,
    ):
        """System sparkle that mutates the active state between on_exit and on_enter."""
        self._state_layers[layer] = new_state_tuple
        if getattr(self, "_sorted_layers", None) is None:
            self._sorted_layers = []
        if layer not in self._sorted_layers:
            self._sorted_layers.append(layer)
            self._sorted_layers.sort(reverse=True)

        log_mode = getattr(self, "_resolved_log_mode", "OFF")
        if log_mode not in ("STEALTH", "OFF"):
            self.distiller.emit_trace({
                "type": "system",
                "system": "state_changed",
                "source": getattr(self, "name", "Unknown"),
                "id": getattr(self, "id", None),
                "layer": layer,
                "state": new_state_tuple,
                "trigger_sparkle": trigger_sparkle,
                "log_tag": trigger_tag or self.ledger.context.get_active_log_tag(),
                "timestamp": ttTime.now(),
            })

    def _schedule_state_change(
        self,
        layer,
        old_tuple,
        new_tuple,
        payload=None,
        trigger_sparkle=None,
        trigger_tag=None,
    ):
        old_p, old_s = old_tuple
        new_p, new_s = new_tuple

        l_pref = f"{layer}_" if layer > 0 else ""
        exits = []
        enters = []

        if old_p != new_p:
            if old_s:
                exits.append(f"{l_pref}{old_p}_{old_s}")
            if old_p:
                exits.append(f"{l_pref}{old_p}")
            if new_p:
                enters.append(f"{l_pref}{new_p}")
            if new_s:
                enters.append(f"{l_pref}{new_p}_{new_s}")
        elif old_s != new_s:
            if old_s:
                exits.append(f"{l_pref}{old_p}_{old_s}")
            if new_s:
                enters.append(f"{l_pref}{new_p}_{new_s}")

        parcel_cache = None

        def get_state_parcel():
            nonlocal parcel_cache
            if parcel_cache is None:
                parcel_cache = ttStateParcel(
                    old_state=old_tuple,
                    new_state=new_tuple,
                    layer=layer,
                    payload=payload,
                )
            return parcel_cache

        def stage_cascade(base_name, states_to_check):
            fired_any = False
            suffix = base_name.split("__")[1]

            for state_val in states_to_check:
                specific_name = f"ttse_{state_val}__{suffix}"
                fn = getattr(self.__class__, specific_name, None)
                if fn is not None:
                    mode = getattr(fn, "_tt_call_mode", 0)
                    if mode == 0:
                        self._queue_follow_up_sparkle(base_name, _tt_direct_sparkle=specific_name)
                    else:
                        self._queue_follow_up_sparkle(
                            base_name, get_state_parcel(), _tt_direct_sparkle=specific_name
                        )
                    fired_any = True

            if not fired_any:
                if self._is_overridden(base_name):
                    fn = self._tt_sparkle_map.get(base_name, {}).get("generic")
                    mode = getattr(fn, "_tt_call_mode", 0) if fn else 0
                    if mode == 0:
                        self._queue_follow_up_sparkle(base_name, _tt_direct_sparkle=base_name)
                    else:
                        self._queue_follow_up_sparkle(
                            base_name, get_state_parcel(), _tt_direct_sparkle=base_name
                        )

        # 1. Stage EXITS as follow-up sparkles (runs while state is still old_tuple)
        if exits:
            stage_cascade("ttse__on_exit", exits)

        # 2. Stage the actual state dictionary update right after exits finish as a system sparkle
        self._queue_follow_up_sparkle(
            "_ttss__set_layer_state",
            layer,
            new_tuple,
            trigger_sparkle,
            trigger_tag,
        )

        # 3. Stage ENTERS as follow-up sparkles (runs after state has become new_tuple)
        if enters:
            stage_cascade("ttse__on_enter", enters)