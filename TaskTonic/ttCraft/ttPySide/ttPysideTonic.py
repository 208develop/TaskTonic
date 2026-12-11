# TaskTonic/ttCraft/ttPySide/ttPysideTonic.py
from collections import deque
import inspect
from typing import Any, Dict, Optional, Tuple, Type

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QWidget
import shiboken6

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


class _QtViewEventFilter(QObject):
    """Intercepts Qt close events on a bound view and routes them to ttse__on_close_event()."""

    def __init__(self, tonic: "ttPysideTonic"):
        super().__init__()
        self._tonic = tonic

    def eventFilter(self, watched, event):
        tonic = self._tonic
        if tonic is None or watched is not tonic.view:
            return False

        if event.type() == QEvent.Type.Close:
            if tonic.life_cycle.is_in_use():
                event.ignore()
                caller_label = f"QtUI:{tonic.name}"
                with tonic.ledger.context.override_caller(caller_label):
                    tonic.ttse__on_close_event()
                return True
            return False

        return False

    def detach(self):
        self._tonic = None


class ttPysideTonic(ttTonic):
    """
    Composition-based TaskTonic base class for PySide6 views.

    Define a nested 'View' QWidget/QMainWindow subclass (or assign an external widget class
    to 'View'), place child views inside parent views via 'ChildTonic.get_view(parent, ...)',
    and bind Qt signals declaratively with 'ttqt__<signal>' or 'ttqt__<widget>__<signal>'
    (including state prefixes such as 'ttqt_idle__btn_start__clicked').
    """

    _tt_custom_prefixes = ("scoop", "ttqt")
    _tt_flavor = {
        "catalyst": "MainCatalyst",
    }

    View: Optional[Type[QWidget]] = None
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
        self._init_qt_parent = parent
        self._init_view_kwargs = dict(view_kwargs) if view_kwargs else {}
        self._owns_view = owns_view

        if view is not None and not isinstance(view, type):
            self.view = view
        else:
            self.view = None

        self._qt_destroyed = False
        self._qt_connections = []
        self._qt_event_filter: Optional[_QtViewEventFilter] = None
        self._destroyed_slot = None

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
        Builds (or adopts an alternative) Qt widget, validates it against this Tonic's
        contract, attaches the Tonic blueprint for automatic hydration, and returns the widget.
        """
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

        if isinstance(widget, QObject) and shiboken6.isValid(widget):
            tonic_name = tonic_kwargs.get("name")
            if tonic_name and not widget.objectName():
                widget.setObjectName(str(tonic_name))

        cls.validate_view(widget)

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
            if p_name in ("self", "parent"):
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
                    p.name == "parent"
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
    def _parse_qt_sparkle(cls, sparkle_name: str) -> Tuple[Optional[str], str]:
        rest = sparkle_name[6:]  # strip 'ttqt__'
        if not rest:
            raise RuntimeError(
                f"Invalid naming for sparkle '{sparkle_name}'. "
                f"Expected 'ttqt__<signal>' or 'ttqt__<widget>__<signal>'."
            )
        if "__" in rest:
            widget_name, signal_name = rest.rsplit("__", 1)
            return widget_name, signal_name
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

        if isinstance(root_widget, QObject) and shiboken6.isValid(root_widget):
            return root_widget.findChild(QObject, widget_name)

        return None

    @staticmethod
    def _is_qt_signal(obj: Any) -> bool:
        return (
            obj is not None
            and callable(getattr(obj, "connect", None))
            and callable(getattr(obj, "disconnect", None))
        )

    @classmethod
    def validate_view(cls, widget: Any) -> None:
        """
        Fail-fast validation checking expected_view_type, expected_widgets,
        and every declared 'ttqt__' widget/signal interface.
        Override in subclasses to enforce additional custom view contracts.
        """
        if widget is None or not isinstance(widget, QObject) or not shiboken6.isValid(widget):
            raise TypeError(
                f"{cls.__name__} requires a valid PySide6 QObject/QWidget view, got {widget!r}."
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
            if not sparkle_name.startswith("ttqt__"):
                continue

            w_name, s_name = cls._parse_qt_sparkle(sparkle_name)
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

            signal_obj = getattr(target, s_name, None)
            if not cls._is_qt_signal(signal_obj):
                raise RuntimeError(
                    f"Signal '{s_name}' not found on '{target_label}' "
                    f"for '{cls.__name__}.{sparkle_name}'."
                )

    # ------------------------------------------------------------------
    # Lifecycle, Hydration & Signal Binding (UI Thread)
    # ------------------------------------------------------------------
    def _bind_custom_prefixes(self):
        # Deferred until _ttss__startup_routine() runs on the UI Catalyst thread
        pass

    @property
    def view_alive(self) -> bool:
        """Returns True if self.view exists and its underlying C++ QObject is still valid."""
        return (
            self.view is not None
            and not self._qt_destroyed
            and shiboken6.isValid(self.view)
        )

    @staticmethod
    def tonic_of(widget: Any) -> Optional[ttTonic]:
        """Returns the TaskTonic (or ttPlacebo) instance bound to 'widget', or None."""
        if widget is None:
            return None
        return getattr(widget, _TT_BOUND_TONIC_ATTR, None)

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

    def _resolve_auto_qt_parent(self):
        if self._init_qt_parent is not _AUTO_PARENT:
            return self._init_qt_parent

        cursor = getattr(self, "_tt_parent", None)
        while cursor is not None:
            candidate_view = getattr(cursor, "view", None)
            if isinstance(candidate_view, QWidget) and shiboken6.isValid(candidate_view):
                return candidate_view
            cursor = getattr(cursor, "_tt_parent", None)

        return None

    def _ttss__startup_routine(self):
        super()._ttss__startup_routine()

        if self.view is None:
            view_cls = self._init_view if isinstance(self._init_view, type) else self.View
            if view_cls is None:
                raise RuntimeError(
                    f"{self.__class__.__name__} has no 'View' class and received no 'view' instance."
                )
            qt_parent = self._resolve_auto_qt_parent()
            self.view = self._construct_view(view_cls, qt_parent, self._init_view_kwargs)
            if self.name and isinstance(self.view, QObject) and not self.view.objectName():
                self.view.setObjectName(str(self.name))
            if self._owns_view is None:
                self._owns_view = True
        else:
            if self._owns_view is None:
                is_top_level = (
                    isinstance(self.view, QWidget)
                    and shiboken6.isValid(self.view)
                    and self.view.parent() is None
                )
                self._owns_view = is_top_level

        self.validate_view(self.view)

        if hasattr(self.view, _TT_BLUEPRINT_ATTR):
            delattr(self.view, _TT_BLUEPRINT_ATTR)
        setattr(self.view, _TT_BOUND_TONIC_ATTR, self)

        self._install_qt_lifecycle_hooks()
        self._bind_qt_signals()
        self._hydrate_children(self.view)

    def _install_qt_lifecycle_hooks(self):
        self._qt_event_filter = _QtViewEventFilter(self)
        self.view.installEventFilter(self._qt_event_filter)

        def _on_destroyed(_obj=None):
            self._on_qt_view_destroyed()

        self._destroyed_slot = _on_destroyed
        self.view.destroyed.connect(_on_destroyed)

    def _bind_qt_signals(self):
        interfaces = getattr(self.__class__, "_tt_interfaces", ()) or ()
        for sparkle_name in interfaces:
            if not sparkle_name.startswith("ttqt__"):
                continue

            w_name, s_name = self._parse_qt_sparkle(sparkle_name)
            if w_name is None:
                target = self.view
                caller_label = f"QtUI:{self.name}"
            else:
                target = self._resolve_child_widget(self.view, w_name)
                caller_label = f"QtUI:{w_name}"

            signal_obj = getattr(target, s_name)
            tonic_wrapper = getattr(self, sparkle_name)

            def _make_slot(wrapper, label):
                def _qt_slot(*args, **kwargs):
                    if not self.life_cycle.is_in_use():
                        return
                    with self.ledger.context.override_caller(label):
                        wrapper(*args, **kwargs)
                return _qt_slot

            slot_fn = _make_slot(tonic_wrapper, caller_label)
            try:
                signal_obj.connect(slot_fn)
            except Exception as exc:
                raise RuntimeError(
                    f"[ttPySide] Failed to connect '{sparkle_name}': {exc}"
                ) from exc

            self._qt_connections.append((signal_obj, slot_fn))

    def _hydrate_children(self, root_widget: QObject):
        """
        Walks the Qt child tree and activates the direct next layer of child UI blueprints
        within this Tonic's execution scope so ttLedger mirrors the UI hierarchy automatically.
        """
        queue = deque(root_widget.children())
        while queue:
            child = queue.popleft()
            if child is self._qt_event_filter:
                continue

            if getattr(child, _TT_BLUEPRINT_ATTR, None) is not None:
                self.activate_view(child)
                # Stop descending: the newly activated child Tonic hydrates its own subtree
                continue

            if getattr(child, _TT_BOUND_TONIC_ATTR, None) is not None:
                continue

            if isinstance(child, QObject) and shiboken6.isValid(child):
                queue.extend(child.children())

    # ------------------------------------------------------------------
    # Safe Dual-Tree Teardown (TaskTonic -> Qt AND Qt -> TaskTonic)
    # ------------------------------------------------------------------
    def _disconnect_qt_events(self):
        for signal_obj, slot_fn in self._qt_connections:
            try:
                signal_obj.disconnect(slot_fn)
            except (RuntimeError, TypeError):
                pass
        self._qt_connections.clear()

    def _detach_qt_lifecycle_hooks(self):
        if self._destroyed_slot is not None and self.view_alive:
            try:
                self.view.destroyed.disconnect(self._destroyed_slot)
            except (RuntimeError, TypeError):
                pass
        self._destroyed_slot = None

        if self._qt_event_filter is not None:
            if self.view_alive:
                try:
                    self.view.removeEventFilter(self._qt_event_filter)
                except RuntimeError:
                    pass
            self._qt_event_filter.detach()
            self._qt_event_filter = None

    def _detach_child_ui_tonics(self):
        """
        Detaches still-active child ttPysideTonic widgets before deleting self.view so
        parent C++ deletion never destroys a child widget while its Tonic is still finishing.
        Ownership (_owns_view=True) transfers to each detached child Tonic to prevent leaks.
        """
        if not self.view_alive:
            return

        queue = deque(self.view.children())
        while queue:
            child = queue.popleft()
            if child is self._qt_event_filter:
                continue

            bound_tonic = getattr(child, _TT_BOUND_TONIC_ATTR, None)
            if bound_tonic is not None:
                if (
                    isinstance(bound_tonic, ttPysideTonic)
                    and not isinstance(bound_tonic, ttPlacebo)
                    and not bound_tonic.life_cycle.is_finished()
                ):
                    bound_tonic._owns_view = True
                    if isinstance(child, QWidget) and shiboken6.isValid(child):
                        child.hide()
                        child.setParent(None)
                continue

            if isinstance(child, QObject) and shiboken6.isValid(child):
                queue.extend(child.children())

    def _on_qt_view_destroyed(self):
        self._qt_destroyed = True
        self._disconnect_qt_events()
        self._destroyed_slot = None
        if self._qt_event_filter is not None:
            self._qt_event_filter.detach()
            self._qt_event_filter = None

        if self.life_cycle.is_in_use():
            self._queue_follow_up_sparkle("ttsc__finish")

    def _ttss__complete_finish(self):
        self._disconnect_qt_events()
        self._detach_qt_lifecycle_hooks()

        view_to_delete = None
        if self.view_alive:
            if getattr(self.view, _TT_BOUND_TONIC_ATTR, None) is self:
                delattr(self.view, _TT_BOUND_TONIC_ATTR)
            if self._owns_view:
                if isinstance(self.view, QWidget):
                    self.view.hide()
                self._detach_child_ui_tonics()
                view_to_delete = self.view

        super()._ttss__complete_finish()

        if view_to_delete is not None and shiboken6.isValid(view_to_delete):
            if isinstance(view_to_delete, QWidget):
                view_to_delete.close()
            view_to_delete.deleteLater()

    def ttse__on_close_event(self):
        """Default handler when the user closes the Qt window. Override to intercept."""
        self.finish()