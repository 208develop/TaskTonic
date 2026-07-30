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