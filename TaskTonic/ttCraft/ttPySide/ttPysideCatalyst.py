# TaskTonic/ttCraft/ttPySide/ttPysideCatalyst.py
import sys

from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QObject, QTimer
from PySide6.QtWidgets import QApplication
import shiboken6

from ..ttUiCatalyst import ttUiCatalyst


class _SparkleWakeEvent(QEvent):
    EVENT_TYPE = QEvent.Type(QEvent.registerEventType())

    def __init__(self):
        super().__init__(_SparkleWakeEvent.EVENT_TYPE)


class _QtWakeBridge(QObject):
    """Internal QObject owned by ttPysideCatalyst to receive thread-safe Qt wake events."""

    def __init__(self, catalyst: "ttPysideCatalyst"):
        super().__init__()
        self._catalyst = catalyst
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._on_timer_timeout)

    def customEvent(self, event):
        if event.type() == _SparkleWakeEvent.EVENT_TYPE:
            event.accept()
            self._catalyst._pump_ui_slice()
        else:
            super().customEvent(event)

    def _on_timer_timeout(self):
        self._catalyst._pump_ui_slice()

    def arm_timer(self, delay_ms: int):
        if shiboken6.isValid(self._timer):
            self._timer.start(delay_ms)

    def cancel_timer(self):
        if shiboken6.isValid(self._timer) and self._timer.isActive():
            self._timer.stop()


class ttPysideCatalyst(ttUiCatalyst):
    """
    PySide6-backed MainCatalyst for TaskTonic v0.3.
    Drives TaskTonic Sparkles and Drops directly inside the Qt main event loop.
    """

    def _init_ui_backend(self):
        app_args = self.ledger.formula.get("tasktonic/ui/app_args", None)
        existing_app = QApplication.instance()
        if existing_app is not None:
            self.qt_app = existing_app
        else:
            self.qt_app = QApplication(app_args if app_args is not None else sys.argv)

        # Let TaskTonic depletion control shutdown so all teardown hooks finish cleanly
        self.qt_app.setQuitOnLastWindowClosed(False)
        self.qt_app.aboutToQuit.connect(self._on_qt_about_to_quit)

        self._qt_bridge = _QtWakeBridge(self)
        self._active_event_loop = None

    def _on_qt_about_to_quit(self):
        self.request_stop()

    def _post_ui_wake(self):
        bridge = self._qt_bridge
        if bridge is not None and shiboken6.isValid(bridge):
            QCoreApplication.postEvent(bridge, _SparkleWakeEvent())

    def _arm_ui_timer(self, delay_ms: int):
        bridge = self._qt_bridge
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.arm_timer(delay_ms)

    def _cancel_ui_timer(self):
        bridge = self._qt_bridge
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.cancel_timer()

    def _run_ui_loop(self):
        loop = QEventLoop()
        self._active_event_loop = loop
        try:
            loop.exec()
        finally:
            self._active_event_loop = None

    def _quit_ui_loop(self):
        loop = self._active_event_loop
        if loop is not None and loop.isRunning():
            loop.quit()

    def _on_loop_exit(self):
        try:
            self.qt_app.aboutToQuit.disconnect(self._on_qt_about_to_quit)
        except (RuntimeError, TypeError):
            pass

        bridge = self._qt_bridge
        self._qt_bridge = None
        if bridge is not None and shiboken6.isValid(bridge):
            bridge.cancel_timer()
            bridge.deleteLater()

        # Flush deferred deletes so C++ widgets destroyed during teardown release cleanly
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()