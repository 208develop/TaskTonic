# TaskTonic/ttCraft/ttTkInter/ttTkinterTonic.py
from collections import deque
import inspect
import tkinter as tk
from typing import Any, Dict, Optional, Tuple, Type

from ...ttDistillerPlacebo import ttPlacebo
from ...ttTonic import ttTonic

_TT_BLUEPRINT_ATTR = "_tt_ui_blueprint"
_TT_BOUND_TONIC_ATTR = "_tt_ui_tonic"
_RESERVED_TONIC_KWARGS = frozenset({
    "name",
    "catalyst",
    "crucial",
    "payload",
    "owns_view",
})
_AUTO_PARENT = object()
_COMMAND_ALIASES = frozenset({"command", "clicked"})
_VAR_TRACE_MODES = {
    "write": "write",
    "changed": "write",
    "read": "read",
    "unset": "unset",
}


def _is_tk_alive(widget: Any) -> bool:
    if widget is None or not isinstance(widget, tk.Misc):
        return False
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:
        return False


def _to_tk_event_sequence(event_name: str) -> str:
    if event_name.startswith("virtual_"):
        virtual_name = event_name[8:]
        if not virtual_name:
            raise RuntimeError("Invalid virtual event name 'virtual_'. Expected 'virtual_<Name>'.")
        return f"<<{virtual_name}>>"
    return f"<{event_name.replace('_', '-')}>"


def _safe_unbind(widget: tk.Misc, sequence: str, funcid: str) -> None:
    """Removes only 'funcid' from 'sequence' without clearing sibling Tk bindings."""
    try:
        current = widget.bind(sequence)
        if current:
            remaining = [
                line for line in current.splitlines()
                if funcid not in line
            ]
            widget.bind(sequence, "\n".join(remaining))
        widget.deletecommand(funcid)
    except tk.TclError:
        pass


class ttTkinterTonic(ttTonic):
    """
    Composition-based TaskTonic base class for Tkinter / ttk views.

    Define a nested 'View' tk.Toplevel/ttk.Frame subclass (or assign an external widget class
    to 'View'), place child views inside parent views via 'ChildTonic.get_view(parent, ...)',
    and bind Tk callbacks/events declaratively with 'tttk__<event>' or
    'tttk__<widget>__<event>' (including state prefixes such as
    'tttk_idle__btn_start__command' or 'tttk_ready__clicked').
    """

    _tt_custom_prefixes = ("scoop", "tttk")
    _tt_flavor = {
        "catalyst": "MainCatalyst",
    }

    View: Optional[Type[tk.Misc]] = None
    expected_view_type: Any = None
    expected_widgets: Any = None

    def __init__(
        self,
        view: Any = None,
        parent: Any = _AUTO_PARENT,
        owns_view: Optional[bool] = None,
        view_kwargs: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
        catalyst: Any = None,
        crucial: bool = False,
        payload: Any = None,
    ):
        super().__init__(
            name=name,
            catalyst=catalyst,
            crucial=crucial,
            payload=payload,
        )
        self._init_view = view
        self._init_tk_parent = parent
        self._init_view_kwargs = dict(view_kwargs) if view_kwargs else {}
        self._owns_view = owns_view

        if view is not None and not isinstance(view, type):
            self.view = view
        else:
            self.view = None

        self._tk_destroyed = False
        self._tk_command_widgets = []
        self._tk_event_bindings = []
        self._tk_var_traces = []
        self._destroy_bind_id = None
        self._has_wm_protocol = False
        self._pending_view_children = set()
        self._awaiting_destroy_ancestors = []

    # ------------------------------------------------------------------
    # Class-level View Factory & Fail-Fast Validation
    # ------------------------------------------------------------------
    @classmethod
    def get_view(
        cls,
        parent: Any = None,
        *,
        view: Any = None,
        view_kwargs: Optional[Dict[str, Any]] = None,
        **kwargs,
    ):
        """
        Builds (or adopts an alternative) Tkinter widget, validates it against this Tonic's
        contract, attaches the Tonic blueprint for automatic hydration, and returns the widget.
        """
        created_here = False
        if view is not None and not isinstance(view, type):
            widget = view
            tonic_kwargs = dict(kwargs)
        else:
            view_cls = view if view is not None else cls.View
            if view_cls is None:
                raise RuntimeError(
                    f"{cls.__name__} defines no 'View' class and no 'view' argument was provided."
                )
            v_kwargs, tonic_kwargs = cls._split_get_view_kwargs(
                view_cls,
                kwargs,
                explicit_view_kwargs=view_kwargs,
            )
            widget = cls._construct_view(view_cls, parent, v_kwargs)
            created_here = True

        try:
            cls.validate_view(widget)
        except Exception:
            if created_here and _is_tk_alive(widget):
                try:
                    widget.destroy()
                except tk.TclError:
                    pass
            raise

        if getattr(widget, _TT_BLUEPRINT_ATTR, None) is not None:
            raise RuntimeError(
                f"Widget '{widget}' already has a pending TaskTonic UI blueprint attached."
            )
        if getattr(widget, _TT_BOUND_TONIC_ATTR, None) is not None:
            raise RuntimeError(
                f"Widget '{widget}' is already bound to a TaskTonic instance."
            )

        setattr(widget, _TT_BLUEPRINT_ATTR, (cls, tonic_kwargs))
        return widget

    @classmethod
    def _split_get_view_kwargs(
        cls,
        view_cls: Type[Any],
        kwargs: Dict[str, Any],
        explicit_view_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        v_kwargs = dict(explicit_view_kwargs) if explicit_view_kwargs else {}
        t_kwargs: Dict[str, Any] = {}

        if not kwargs:
            return v_kwargs, t_kwargs

        view_params, view_has_varkw = cls._inspect_init_params(view_cls)
        tonic_params, _ = cls._inspect_init_params(cls)

        for key, val in kwargs.items():
            if key in _RESERVED_TONIC_KWARGS:
                t_kwargs[key] = val
            elif key in view_params:
                v_kwargs[key] = val
            elif key in tonic_params:
                t_kwargs[key] = val
            elif view_has_varkw:
                v_kwargs[key] = val
            else:
                t_kwargs[key] = val

        return v_kwargs, t_kwargs

    @staticmethod
    def _inspect_init_params(target_cls: Type[Any]):
        try:
            sig = inspect.signature(target_cls.__init__)
        except (TypeError, ValueError):
            return set(), False

        param_names = set()
        has_varkw = False
        for p_name, param in sig.parameters.items():
            if p_name in ("self", "master", "parent"):
                continue
            if param.kind == inspect.Parameter.VAR_KEYWORD:
                has_varkw = True
            elif param.kind != inspect.Parameter.VAR_POSITIONAL:
                param_names.add(p_name)

        return param_names, has_varkw

    @staticmethod
    def _construct_view(view_cls: Type[Any], parent: Any, view_kwargs: Dict[str, Any]):
        if parent is None:
            try:
                sig = inspect.signature(view_cls.__init__)
                params = list(sig.parameters.values())[1:]
                accepts_parent = any(
                    p.name in ("master", "parent")
                    or p.kind in (
                        inspect.Parameter.VAR_POSITIONAL,
                        inspect.Parameter.VAR_KEYWORD,
                    )
                    for p in params
                )
                if not accepts_parent:
                    return view_cls(**view_kwargs)
            except (TypeError, ValueError):
                pass
            return view_cls(None, **view_kwargs)

        return view_cls(parent, **view_kwargs)

    @classmethod
    def _parse_tk_sparkle(cls, sparkle_name: str) -> Tuple[Optional[str], str]:
        rest = sparkle_name[6:]  # strip 'tttk__'
        if not rest:
            raise RuntimeError(
                f"Invalid naming for sparkle '{sparkle_name}'. "
                f"Expected 'tttk__<event>' or 'tttk__<widget>__<event>'."
            )
        if "__" in rest:
            widget_name, event_name = rest.rsplit("__", 1)
            return widget_name, event_name
        return None, rest

    @staticmethod
    def _resolve_child_widget(root_widget: Any, widget_name: str):
        child = getattr(root_widget, widget_name, None)
        if child is not None:
            return child

        ui_holder = getattr(root_widget, "ui", None)
        if ui_holder is not None:
            child = getattr(ui_holder, widget_name, None)
            if child is not None:
                return child

        if _is_tk_alive(root_widget):
            children_map = getattr(root_widget, "children", None)
            if isinstance(children_map, dict) and widget_name in children_map:
                return children_map[widget_name]

        return None

    @classmethod
    def _validate_target_event(
        cls,
        target: Any,
        target_label: str,
        event_name: str,
        sparkle_name: str,
    ) -> None:
        if isinstance(target, tk.Variable):
            if event_name not in _VAR_TRACE_MODES:
                raise RuntimeError(
                    f"Unsupported tk.Variable event '{event_name}' on '{target_label}' "
                    f"for '{cls.__name__}.{sparkle_name}'. "
                    f"Expected one of: {sorted(_VAR_TRACE_MODES.keys())}."
                )
            return

        if not _is_tk_alive(target):
            raise RuntimeError(
                f"Target '{target_label}' for '{cls.__name__}.{sparkle_name}' "
                f"is not an active Tkinter widget."
            )

        if event_name in _COMMAND_ALIASES:
            try:
                supported_keys = target.keys()
            except tk.TclError:
                supported_keys = ()
            if "command" not in supported_keys:
                raise RuntimeError(
                    f"Widget '{target_label}' ({type(target).__name__}) does not support "
                    f"'command' for '{cls.__name__}.{sparkle_name}'."
                )
            return

        seq = _to_tk_event_sequence(event_name)
        try:
            # Query-mode bind(seq) returns "" silently in Tcl/Tk; validate via a dummy bindtag
            target.tk.call("bind", "_tt_validate_tag", seq, "break")
            target.tk.call("bind", "_tt_validate_tag", seq, "")
        except tk.TclError as exc:
            raise RuntimeError(
                f"Invalid Tkinter event '{seq}' on '{target_label}' "
                f"for '{cls.__name__}.{sparkle_name}': {exc}"
            ) from exc

    @classmethod
    def validate_view(cls, widget: Any) -> None:
        """
        Fail-fast validation checking expected_view_type, expected_widgets,
        and every declared 'tttk__' widget/event interface.
        Override in subclasses to enforce additional custom view contracts.
        """
        if not _is_tk_alive(widget):
            raise TypeError(
                f"{cls.__name__} requires an active Tkinter widget/window view, got {widget!r}."
            )

        if cls.expected_view_type is not None:
            if not isinstance(widget, cls.expected_view_type):
                raise TypeError(
                    f"{cls.__name__} expects view of type {cls.expected_view_type}, "
                    f"got {type(widget).__name__}."
                )

        if cls.expected_widgets:
            if isinstance(cls.expected_widgets, dict):
                for w_name, w_type in cls.expected_widgets.items():
                    found = cls._resolve_child_widget(widget, w_name)
                    if found is None:
                        raise RuntimeError(
                            f"View '{type(widget).__name__}' for '{cls.__name__}' "
                            f"is missing required child widget '{w_name}'."
                        )
                    if w_type is not None and not isinstance(found, w_type):
                        raise TypeError(
                            f"Child widget '{w_name}' on '{cls.__name__}' must be of type "
                            f"{w_type}, got {type(found).__name__}."
                        )
            else:
                for w_name in cls.expected_widgets:
                    found = cls._resolve_child_widget(widget, w_name)
                    if found is None:
                        raise RuntimeError(
                            f"View '{type(widget).__name__}' for '{cls.__name__}' "
                            f"is missing required child widget '{w_name}'."
                        )

        interfaces = getattr(cls, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("tttk__"):
                continue

            w_name, ev_name = cls._parse_tk_sparkle(sparkle_name)
            if w_name is None:
                target = widget
                target_label = type(widget).__name__
            else:
                target = cls._resolve_child_widget(widget, w_name)
                if target is None:
                    raise RuntimeError(
                        f"Widget '{w_name}' not found on view '{type(widget).__name__}' "
                        f"for '{cls.__name__}.{sparkle_name}'."
                    )
                target_label = w_name

            cls._validate_target_event(target, target_label, ev_name, sparkle_name)

    # ------------------------------------------------------------------
    # Lifecycle, Hydration & Event Binding (UI Thread)
    # ------------------------------------------------------------------
    def _bind_custom_prefixes(self):
        # Deferred until _ttss__startup_routine() runs on the UI Catalyst thread
        pass

    @property
    def view_alive(self) -> bool:
        """Returns True if self.view exists and its underlying Tcl/Tk widget is still valid."""
        return not self._tk_destroyed and _is_tk_alive(self.view)

    @staticmethod
    def tonic_of(widget: Any) -> Optional[ttTonic]:
        """Returns the TaskTonic (or ttPlacebo) instance bound to 'widget', or None."""
        if widget is None:
            return None
        return getattr(widget, _TT_BOUND_TONIC_ATTR, None)

    def request_close(self) -> None:
        """Routes a programmatic close request through the same close guard as WM_DELETE_WINDOW."""
        if self.life_cycle.is_in_use():
            caller_label = f"TkUI:{self.name}"
            with self.ledger.context.override_caller(caller_label):
                self.ttse__on_close_event()

    def activate_view(self, widget: Any) -> ttTonic:
        """
        Activates a widget prepared with 'ChildTonic.get_view(...)' dynamically during a Sparkle.
        The calling Tonic automatically becomes the 'base' in ttLedger.
        """
        existing = getattr(widget, _TT_BOUND_TONIC_ATTR, None)
        if existing is not None:
            return existing

        blueprint = getattr(widget, _TT_BLUEPRINT_ATTR, None)
        if blueprint is None:
            raise RuntimeError(
                f"Widget '{widget}' has no blueprint attached. "
                f"Create it via 'SomeTonic.get_view(...)' before calling activate_view()."
            )

        delattr(widget, _TT_BLUEPRINT_ATTR)
        child_cls, child_kwargs = blueprint
        child_tonic = child_cls(view=widget, **child_kwargs)
        setattr(widget, _TT_BOUND_TONIC_ATTR, child_tonic)
        return child_tonic

    def _resolve_auto_tk_parent(self):
        if self._init_tk_parent is not _AUTO_PARENT:
            return self._init_tk_parent

        cursor = getattr(self, "_tt_parent", None)
        while cursor is not None:
            candidate_view = getattr(cursor, "view", None)
            if _is_tk_alive(candidate_view):
                return candidate_view
            cursor = getattr(cursor, "_tt_parent", None)

        return getattr(self.catalyst, "tk_root", None)

    def _ttss__startup_routine(self):
        super()._ttss__startup_routine()

        if self.view is None:
            view_cls = self._init_view if isinstance(self._init_view, type) else self.View
            if view_cls is None:
                raise RuntimeError(
                    f"{self.__class__.__name__} has no 'View' class and received no 'view' instance."
                )
            tk_parent = self._resolve_auto_tk_parent()
            self.view = self._construct_view(view_cls, tk_parent, self._init_view_kwargs)
            if self._owns_view is None:
                self._owns_view = True
        else:
            if self._owns_view is None:
                tk_root = getattr(self.catalyst, "tk_root", None)
                is_top_level = isinstance(self.view, tk.Toplevel) or (
                    tk_root is not None and getattr(self.view, "master", None) is tk_root
                )
                self._owns_view = is_top_level

        self.validate_view(self.view)

        if hasattr(self.view, _TT_BLUEPRINT_ATTR):
            delattr(self.view, _TT_BLUEPRINT_ATTR)
        setattr(self.view, _TT_BOUND_TONIC_ATTR, self)

        self._install_tk_lifecycle_hooks()
        self._bind_tk_events()
        self._hydrate_children(self.view)

    def _install_tk_lifecycle_hooks(self):
        if isinstance(self.view, tk.Wm):
            self.view.protocol("WM_DELETE_WINDOW", self._on_wm_delete_window)
            self._has_wm_protocol = True

        def _on_destroy(event):
            if event.widget is self.view:
                self._on_tk_view_destroyed()

        self._destroy_bind_id = self.view.bind("<Destroy>", _on_destroy, add="+")

    def _on_wm_delete_window(self):
        self.request_close()

    def _bind_tk_events(self):
        interfaces = getattr(self.__class__, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("tttk__"):
                continue

            w_name, ev_name = self._parse_tk_sparkle(sparkle_name)
            if w_name is None:
                target = self.view
                caller_label = f"TkUI:{self.name}"
            else:
                target = self._resolve_child_widget(self.view, w_name)
                caller_label = f"TkUI:{w_name}"

            tonic_wrapper = getattr(self, sparkle_name)

            if isinstance(target, tk.Variable):
                mode = _VAR_TRACE_MODES[ev_name]

                def _make_var_cb(var_obj, wrapper, label):
                    def _var_slot(*_trace_args):
                        if not self.life_cycle.is_in_use():
                            return
                        try:
                            val = var_obj.get()
                        except tk.TclError:
                            return
                        with self.ledger.context.override_caller(label):
                            wrapper(val)
                    return _var_slot

                cb = _make_var_cb(target, tonic_wrapper, caller_label)
                trace_id = target.trace_add(mode, cb)
                self._tk_var_traces.append((target, mode, trace_id))
                continue

            if ev_name in _COMMAND_ALIASES:
                def _make_cmd_cb(wrapper, label):
                    def _cmd_slot(*args, **kwargs):
                        if not self.life_cycle.is_in_use():
                            return
                        with self.ledger.context.override_caller(label):
                            wrapper(*args, **kwargs)
                    return _cmd_slot

                cb = _make_cmd_cb(tonic_wrapper, caller_label)
                target.configure(command=cb)
                self._tk_command_widgets.append(target)
                continue

            seq = _to_tk_event_sequence(ev_name)

            def _make_event_cb(wrapper, label):
                def _ev_slot(event):
                    if not self.life_cycle.is_in_use():
                        return
                    with self.ledger.context.override_caller(label):
                        wrapper(event)
                return _ev_slot

            cb = _make_event_cb(tonic_wrapper, caller_label)
            funcid = target.bind(seq, cb, add="+")
            self._tk_event_bindings.append((target, seq, funcid))

    def _hydrate_children(self, root_widget: tk.Misc):
        """
        Walks the Tkinter child tree and activates the direct next layer of child UI blueprints
        within this Tonic's execution scope so ttLedger mirrors the UI hierarchy automatically.
        """
        if not _is_tk_alive(root_widget):
            return

        queue = deque(root_widget.winfo_children())
        while queue:
            child = queue.popleft()
            if getattr(child, _TT_BLUEPRINT_ATTR, None) is not None:
                self.activate_view(child)
                continue

            if getattr(child, _TT_BOUND_TONIC_ATTR, None) is not None:
                continue

            if _is_tk_alive(child):
                queue.extend(child.winfo_children())

    # ------------------------------------------------------------------
    # Safe Dual-Tree Teardown (Deferred Parent Destroy + External Destroy)
    # ------------------------------------------------------------------
    def _disconnect_tk_events(self):
        for widget in self._tk_command_widgets:
            if _is_tk_alive(widget):
                try:
                    widget.configure(command="")
                except tk.TclError:
                    pass
        self._tk_command_widgets.clear()

        for widget, seq, funcid in self._tk_event_bindings:
            if _is_tk_alive(widget):
                _safe_unbind(widget, seq, funcid)
        self._tk_event_bindings.clear()

        for var_obj, mode, trace_id in self._tk_var_traces:
            try:
                var_obj.trace_remove(mode, trace_id)
            except tk.TclError:
                pass
        self._tk_var_traces.clear()

    def _detach_tk_lifecycle_hooks(self):
        if self._has_wm_protocol and self.view_alive and isinstance(self.view, tk.Wm):
            try:
                self.view.protocol("WM_DELETE_WINDOW", "")
            except tk.TclError:
                pass
        self._has_wm_protocol = False

        if self._destroy_bind_id is not None and self.view_alive:
            _safe_unbind(self.view, "<Destroy>", self._destroy_bind_id)
        self._destroy_bind_id = None

    def _collect_active_descendant_ui_tonics(self):
        """Finds all still-active ttTkinterTonic descendants hosted inside self.view."""
        active = []
        if not self.view_alive:
            return active

        queue = deque(self.view.winfo_children())
        while queue:
            child = queue.popleft()
            bound_tonic = getattr(child, _TT_BOUND_TONIC_ATTR, None)
            if (
                isinstance(bound_tonic, ttTkinterTonic)
                and not isinstance(bound_tonic, ttPlacebo)
                and not bound_tonic.life_cycle.is_finished()
            ):
                active.append(bound_tonic)

            if _is_tk_alive(child):
                queue.extend(child.winfo_children())

        return active

    def _hide_owned_view(self):
        if not self.view_alive:
            return
        try:
            if isinstance(self.view, tk.Wm):
                self.view.withdraw()
            else:
                mgr = self.view.winfo_manager()
                if mgr == "pack":
                    self.view.pack_forget()
                elif mgr == "grid":
                    self.view.grid_forget()
                elif mgr == "place":
                    self.view.place_forget()
        except tk.TclError:
            pass

    def _destroy_owned_view(self):
        if not self.view_alive:
            return
        try:
            self.view.destroy()
        except tk.TclError:
            pass
        self._tk_destroyed = True

    def _on_descendant_ui_finished(self, child_tonic: "ttTkinterTonic"):
        self._pending_view_children.discard(child_tonic)
        if not self._pending_view_children and self._owns_view:
            self._destroy_owned_view()

    def _on_tk_view_destroyed(self):
        self._tk_destroyed = True
        self._destroy_bind_id = None
        self._has_wm_protocol = False
        self._tk_command_widgets.clear()
        self._tk_event_bindings.clear()

        for var_obj, mode, trace_id in self._tk_var_traces:
            try:
                var_obj.trace_remove(mode, trace_id)
            except tk.TclError:
                pass
        self._tk_var_traces.clear()

        if self.life_cycle.is_in_use():
            self._queue_follow_up_sparkle("ttsc__finish")

    def _ttss__complete_finish(self):
        self._disconnect_tk_events()
        self._detach_tk_lifecycle_hooks()

        destroy_now = False
        if self.view_alive:
            if getattr(self.view, _TT_BOUND_TONIC_ATTR, None) is self:
                delattr(self.view, _TT_BOUND_TONIC_ATTR)

            if self._owns_view:
                self._hide_owned_view()
                active_children = self._collect_active_descendant_ui_tonics()
                if active_children:
                    # Tcl/Tk cannot reparent widgets: defer parent destroy until children finish
                    self._pending_view_children = set(active_children)
                    for child in active_children:
                        child._awaiting_destroy_ancestors.append(self)
                else:
                    destroy_now = True

        super()._ttss__complete_finish()

        if destroy_now:
            self._destroy_owned_view()

        ancestors = list(self._awaiting_destroy_ancestors)
        self._awaiting_destroy_ancestors.clear()
        for ancestor in ancestors:
            ancestor._on_descendant_ui_finished(self)

    def ttse__on_close_event(self):
        """Default handler when WM_DELETE_WINDOW fires. Override (even per state) to intercept."""
        self.finish()
