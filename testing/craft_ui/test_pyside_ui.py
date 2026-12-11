# tests/test_pyside_ui.py
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
import pytest
import shiboken6

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst, ttPysideTonic


# =============================================================================
# Shared Test UI Tonics
# =============================================================================
class SpecialButtonTonic(ttPysideTonic):
    expected_view_type = QAbstractButton

    class View(QPushButton):
        def __init__(self, parent=None, text="Go"):
            super().__init__(text, parent)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.click_count = 0
        self.finishing_view_alive = None

    def ttse__on_start(self):
        self.to_state("ready")

    def ttqt_ready__clicked(self):
        self.click_count += 1
        self.view.setText("Cooling")
        self.to_state("cooldown")
        ttTimerSingleShot(seconds=1.0, name="reset")

    def ttse_cooldown__on_tmr_reset(self):
        self.view.setText("Go")
        self.to_state("ready")

    def ttse__on_finishing(self):
        self.finishing_view_alive = self.view_alive


class JobPanelTonic(ttPysideTonic):
    expected_widgets = {"lbl_status": QLabel}

    class View(QFrame):
        def __init__(self, parent=None):
            super().__init__(parent)
            layout = QVBoxLayout(self)
            self.lbl_status = QLabel("Idle", self)
            self.btn_go = SpecialButtonTonic.get_view(self, text="Go", name="BtnGo")
            layout.addWidget(self.lbl_status)
            layout.addWidget(self.btn_go)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.btn_tonic = None
        self.finishing_view_alive = None

    def ttse__on_start(self):
        self.to_state("idle")
        self.btn_tonic = self.tonic_of(self.view.btn_go)

    def ttsc__set_status(self, text: str):
        self.view.lbl_status.setText(text)
        self.log(f"Status: {text}", markers=["STATUS_SET"])

    def ttse__on_finishing(self):
        self.finishing_view_alive = self.view_alive


class MainWindowTonic(ttPysideTonic):
    class View(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("PySide Test Window")
            central = QWidget(self)
            layout = QVBoxLayout(central)

            self.job_panel = JobPanelTonic.get_view(central, name="JobPanel")
            self.btn_quit = QPushButton("Quit", central)

            layout.addWidget(self.job_panel)
            layout.addWidget(self.btn_quit)
            self.setCentralWidget(central)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.close_blocked_count = 0

    def ttse__on_start(self):
        self.to_state("clean")

    def ttsc__mark_dirty(self):
        self.to_state("dirty")

    def ttsc__mark_clean(self):
        self.to_state("clean")

    def ttse_dirty__on_close_event(self):
        self.close_blocked_count += 1
        self.log("Close blocked while dirty", markers=["CLOSE_BLOCKED"])

    def ttqt__btn_quit__clicked(self):
        self.finish()


class BaseUiTestFormula(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "none",
        }


# =============================================================================
# 1. Hierarchy, Automatic Base Tree, Signal Routing & Virtual Time
# =============================================================================
def test_hierarchy_signals_and_virtual_time():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("UI Hierarchy & Virtual Time")
            .add_step("Button Ready -> Click")
                .expect(tonic="BtnGo", on_state="ready")
                .on_match(
                    dassert=[
                        ("view.text()", "Go"),
                        ("click_count", 0),
                    ],
                    callback=lambda ctx: ctx.view.click(),
                )
                .end_step()
            .add_step("Button Enters Cooldown -> Click Ignored -> Jump 1s")
                .expect(tonic="BtnGo", on_state="cooldown")
                .on_match(
                    dassert=[
                        ("click_count", 1),
                        ("view.text()", "Cooling"),
                    ],
                    callback=lambda ctx: ctx.view.click(),
                    fast_forward_sec=1.0,
                )
                .end_step()
            .add_step("Button Returns to Ready")
                .expect(tonic="BtnGo", on_state="ready")
                .on_match(
                    dassert=[
                        ("click_count", 1),
                        ("view.text()", "Go"),
                    ],
                    yield_to_test=True,
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Verify automatic 3-level ttLedger topology
        main_win = app.ledger.get_tonic_by_name("MainWin")
        job_panel = app.ledger.get_tonic_by_name("JobPanel")
        btn_go = app.ledger.get_tonic_by_name("BtnGo")

        assert app.ledger.base_map[main_win.id] == app.id
        assert app.ledger.base_map[job_panel.id] == main_win.id
        assert app.ledger.base_map[btn_go.id] == job_panel.id
        assert job_panel.btn_tonic is btn_go
        assert main_win.tonic_of(main_win.view.job_panel) is job_panel
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 2. Fail-Fast View Validation & Alternative View Support
# =============================================================================
def test_validate_view_fail_fast_and_alternative_view():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            pass

    app = AppFormula.brew()
    try:
        # Wrong expected_view_type
        with pytest.raises(TypeError, match="expects view of type"):
            SpecialButtonTonic.get_view(view=QLabel("Not a button"), name="BadBtn")

        # Missing expected_widgets
        with pytest.raises(RuntimeError, match="missing required child widget 'lbl_status'"):
            JobPanelTonic.get_view(view=QFrame(), name="BadPanel")

        # Missing ttqt__ widget
        class BadSignalTonic(ttPysideTonic):
            class View(QWidget):
                pass

            def ttqt__missing_btn__clicked(self):
                pass

        with pytest.raises(RuntimeError, match="Widget 'missing_btn' not found"):
            BadSignalTonic.get_view(name="BadSig")

        # Missing signal on widget
        class WrongSignalTonic(ttPysideTonic):
            class View(QWidget):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.lbl = QLabel("Hi", self)

            def ttqt__lbl__clicked(self):
                pass

        with pytest.raises(RuntimeError, match="Signal 'clicked' not found"):
            WrongSignalTonic.get_view(name="WrongSig")

        # Valid alternative view class
        class CompactJobView(QFrame):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.lbl_status = QLabel("Compact", self)

        alt_widget = JobPanelTonic.get_view(view=CompactJobView, name="CompactPanel")
        assert isinstance(alt_widget, CompactJobView)
        assert alt_widget.objectName() == "CompactPanel"

        # Duplicate blueprint attachment blocked
        with pytest.raises(RuntimeError, match="already has a pending"):
            JobPanelTonic.get_view(view=alt_widget, name="Duplicate")

        alt_widget.deleteLater()
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 3. ttPlacebo Substitution of a Child UI Tonic
# =============================================================================
def test_placebo_substitutes_child_ui_tonic():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.distiller.substitute(JobPanelTonic, name="MockPanel")
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Placebo Child UI")
            .add_step("MainWin Ready -> Send Command to MockPanel")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(
                    trigger_sparkle=("MockPanel", "ttsc__set_status", ("Updated",)),
                )
                .end_step()
            .add_step("MockPanel Intercepts Command")
                .expect(tonic="MockPanel", on_sparkle="ttsc__set_status")
                .on_match(yield_to_test=True)
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        main_win = app.ledger.get_tonic_by_name("MainWin")
        mock_panel = app.ledger.get_tonic_by_name("MockPanel")
        assert main_win.tonic_of(main_win.view.job_panel) is mock_panel
        assert len(mock_panel.recorded_calls) == 1
        # BtnGo inside the substituted panel was never hydrated
        assert app.ledger.get_tonic_by_name("BtnGo") is None
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 4. Close Event Interception & Safe Dual-Tree Teardown
# =============================================================================
def test_close_interception_and_safe_parent_teardown():
    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.win = MainWindowTonic(name="MainWin", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Close Event & Parent Cascade")
            .add_step("Start Clean -> Mark Dirty")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(trigger_sparkle=("MainWin", "ttsc__mark_dirty", ()))
                .end_step()
            .add_step("Dirty -> Attempt Window Close")
                .expect(tonic="MainWin", on_state="dirty")
                .on_match(callback=lambda ctx: ctx.view.close())
                .end_step()
            .add_step("Close Blocked -> Mark Clean")
                .expect(tonic="MainWin", on_log_marker="CLOSE_BLOCKED")
                .on_match(
                    dassert=("close_blocked_count", 1),
                    trigger_sparkle=("MainWin", "ttsc__mark_clean", ()),
                )
                .end_step()
            .add_step("Clean -> Click Quit Button")
                .expect(tonic="MainWin", on_state="clean")
                .on_match(callback=lambda ctx: ctx.view.btn_quit.click())
                .end_step()
            .add_step("All UI Tonics Finish Cleanly")
                .expect(tonic="BtnGo", on_sparkle="ttse__on_finished")
                .and_expect(tonic="JobPanel", on_sparkle="ttse__on_finished")
                .and_expect(tonic="MainWin", on_sparkle="ttse__on_finished")
                .end_step()
        )

        # Capture references before teardown completes
        job_panel_ref = []
        btn_go_ref = []
        scenario.add_trigger("Capture Refs", once=True).expect(
            tonic="BtnGo",
            on_state="ready",
        ).on_match(
            callback=lambda ctx: (
                job_panel_ref.append(ctx.get_tonic("JobPanel")),
                btn_go_ref.append(ctx.tonic),
            ),
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True

        # Both child Tonics still had a valid C++ view during their ttse__on_finishing()
        assert job_panel_ref[0].finishing_view_alive is True
        assert btn_go_ref[0].finishing_view_alive is True

        # Flush deferred deletes and verify C++ objects were cleanly released
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        QCoreApplication.processEvents()
        assert not shiboken6.isValid(job_panel_ref[0].view)
        assert not shiboken6.isValid(btn_go_ref[0].view)
    finally:
        app.finish_distilling(reset_framework=True)


def test_external_qt_destroy_and_dynamic_activate_view():
    class DynamicHostTonic(ttPysideTonic):
        class View(QWidget):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.layout_box = QVBoxLayout(self)

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.card_view = None
            self.card_tonic = None

        def ttse__on_start(self):
            self.to_state("ready")

        def ttsc__add_dynamic_button(self):
            self.card_view = SpecialButtonTonic.get_view(
                self.view,
                text="Dynamic",
                name="DynBtn",
                owns_view=True,
            )
            self.view.layout_box.addWidget(self.card_view)
            self.card_tonic = self.activate_view(self.card_view)

        def ttsc__destroy_qt_child_externally(self):
            # Simulate pure Qt deleting a widget out from under its Tonic
            self.card_view.setParent(None)
            self.card_view.deleteLater()

    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.host = DynamicHostTonic(name="Host", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Dynamic Activation & External Qt Destroy")
            .add_step("Host Ready -> Add Dynamic Button")
                .expect(tonic="Host", on_state="ready")
                .on_match(trigger_sparkle=("Host", "ttsc__add_dynamic_button", ()))
                .end_step()
            .add_step("Dynamic Button Ready -> Destroy Externally")
                .expect(tonic="DynBtn", on_state="ready")
                .on_match(
                    dassert=("view.text()", "Dynamic"),
                    trigger_sparkle=("Host", "ttsc__destroy_qt_child_externally", ()),
                )
                .end_step()
            .add_step("Dynamic Button Finishes After Qt Destroy")
                .expect(tonic="DynBtn", on_sparkle="ttse__on_finished")
                .end_step()
        )

        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 5. Cross-Catalyst Background Worker -> UI Catalyst (Sparkle + ttStoreWatch)
# =============================================================================
def test_background_catalyst_updates_ui_thread_safely():
    class BgWorker(ttTonic):
        _tt_flavor = {
            "catalyst": {
                "name": "BgWorkerCatalyst",
                "shutdown_mode": ttShutdownMode.DEPLETING,
            },
        }

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.store = ttStore("telemetry")

        def ttsc__produce(self, count: int):
            for idx in range(1, count + 1):
                self.store["sensor/value"] = idx
            if self._tt_parent is not None:
                self._tt_parent.ttse__on_worker_done(count)

    class DashboardTonic(ttPysideTonic):
        class View(QWidget):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.lbl_val = QLabel("0", self)

        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.store = ttStore("telemetry")
            self.received_values = []
            self.worker = None

        def ttse__on_start(self):
            ttStoreWatch(self.store.at("sensor/value"), name="sensor_val")
            self.worker = BgWorker(name="Worker")
            self.to_state("listening")

        def ttse__on_store_sensor_val(self, parcel: ttStoreParcel):
            self.received_values.append(parcel.val)
            self.view.lbl_val.setText(str(parcel.val))

        def ttse__on_worker_done(self, final_count: int):
            self.log(
                f"Worker finished {final_count}",
                markers=["DONE"],
                probes={"final": final_count},
            )
            self.to_state("done")

    class AppFormula(BaseUiTestFormula):
        def creating_starting_tonics(self):
            self.dash = DashboardTonic(name="Dash", crucial=True)

    app = AppFormula.brew()
    try:
        scenario = (
            app.distiller.create_scenario("Background Catalyst -> PySide UI")
            .add_step("Dashboard Listening -> Start Worker")
                .expect(tonic="Dash", on_state="listening")
                .on_match(trigger_sparkle=("Worker", "ttsc__produce", (25,)))
                .end_step()
            .add_step("Dashboard Receives All Updates on UI Thread")
                .expect(tonic="Dash", on_state="done")
                .on_match(
                    dassert=[
                        ("view.lbl_val.text()", "25"),
                        ("received_values[-1]", 25),
                    ],
                )
                .end_step()
        )

        trace = scenario.execute(timeout_sec=3.0)
        assert trace.result() is True
    finally:
        app.finish_distilling(reset_framework=True)