# ttFormula.py
import threading
from .ttTonic import ttTonic
from .ttCatalyst import ttCatalyst, ttShutdownMode
from .ttLedger import ttLedger, ttTime
from .ttDistiller import ttDistiller


class _NullDistiller:
    """Zero-overhead dummy distiller used when tasktonic/distiller='off' in production."""

    class _DummyLC:
        def is_in_use(self) -> bool:
            return False

    life_cycle = _DummyLC()
    _is_testing = False
    _keep_test_buffer = False
    _active_scenario = None

    def enable_test_buffer(self) -> None:
        pass

    def emit_trace(self, trace_dict: dict) -> None:
        pass

    def emit_log(self, *args, **kwargs) -> None:
        pass

    def dlog(self, *args, **kwargs) -> None:
        pass

    def on_sparkle_end(self, catalyst: ttCatalyst = None) -> None:
        pass


class ttFormula(ttTonic):
    """
    The Ignition Switch for TaskTonic v0.3.
    Use `app = MyFormula.brew(...)` to bootstrap the clock, ledger, main catalyst,
    and distiller before instantiating the Formula and its starting Tonics.
    """

    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    @classmethod
    def _bootstrap_environment(cls, init_kwargs: dict):
        """
        Prepares ttTime, ttLedger, MainCatalyst, and GlobalDistiller
        BEFORE the Formula itself is instantiated as a ttTonic.
        """
        temp_obj = object.__new__(cls)
        app_formula = temp_obj.creating_formula() or {}
        if isinstance(app_formula, (list, tuple)):
            app_formula = dict(app_formula)

        distiller_arg = init_kwargs.pop("distiller", None)
        if distiller_arg is False:
            distiller_mode = "off"
        elif distiller_arg is True:
            distiller_mode = "testing"
        elif isinstance(distiller_arg, str):
            distiller_mode = distiller_arg.lower()
        else:
            distiller_mode = str(app_formula.get("tasktonic/distiller", "off")).lower()

        if distiller_mode not in ("off", "logging", "testing"):
            raise ValueError(
                f"Invalid tasktonic/distiller mode '{distiller_mode}'. "
                f"Expected 'off', 'logging', or 'testing'."
            )

        default_rt = distiller_mode != "testing"
        real_time = bool(
            init_kwargs.pop(
                "real_time",
                app_formula.get("tasktonic/distiller/real_time", default_rt),
            )
        )

        # 1. Initialize clock BEFORE any Tonic or Drop is created!
        ttTime.initialize(real_time=real_time)
        if not real_time:
            ttTime.freeze()

        # 2. Initialize Ledger and store framework flags on the Ledger singleton
        ledger = ttLedger()
        ledger.distiller_mode = distiller_mode
        ledger.use_distiller = distiller_mode != "off"
        ledger.real_time = real_time

        output_cfg = app_formula.get("tasktonic/distiller/output", "screen_text")
        screen_print = app_formula.get(
            "tasktonic/distiller/screen_print",
            output_cfg in ("screen_text", True) and distiller_mode != "off",
        )
        screen_dump = app_formula.get(
            "tasktonic/distiller/screen_dump",
            output_cfg == "screen_dump",
        )
        default_log = app_formula.get(
            "tasktonic/distiller/log_default",
            app_formula.get("tasktonic/tonic/default_log_mode", "OFF"),
        )

        # 3. Populate ledger.formula
        ledger.formula.set((
            ("tasktonic/project/name", cls.__name__),
            ("tasktonic/project/started@", ttTime.now()),
            ("tasktonic/project/status", "starting"),
            ("tasktonic/distiller", distiller_mode),
            ("tasktonic/distiller/real_time", real_time),
            ("tasktonic/distiller/output", output_cfg),
            ("tasktonic/distiller/screen_print", bool(screen_print)),
            ("tasktonic/distiller/screen_dump", bool(screen_dump)),
            ("tasktonic/distiller/slow_sparkle_sec", 0.3),
            ("tasktonic/distiller/log_default", default_log),
        ))

        if app_formula:
            ledger.formula.set(app_formula)
            ledger.formula.set("tasktonic/distiller", distiller_mode)
            ledger.formula.set("tasktonic/distiller/real_time", real_time)

        # 4. Instantiate the configured MainCatalyst (supports custom types like ttPyside6Ui)
        cat_cfg = cls._resolved_flavor.get("catalyst", {})
        if isinstance(cat_cfg, dict):
            cat_name = cat_cfg.get("name", "MainCatalyst")
            cat_type = cat_cfg.get("type", ttCatalyst) or ttCatalyst
            cat_mode = cat_cfg.get("shutdown_mode", ttShutdownMode.DEPLETING)
        else:
            cat_name = str(cat_cfg) if cat_cfg else "MainCatalyst"
            cat_type = ttCatalyst
            cat_mode = ttShutdownMode.DEPLETING

        main_cat = cat_type(
            name=cat_name,
            shutdown_mode=cat_mode,
            is_main=True,
        )

        # 5. Instantiate GlobalDistiller or lightweight _NullDistiller
        if distiller_mode == "off":
            distiller = _NullDistiller()
            ledger.tonic_by_name["GlobalDistiller"] = distiller
            ledger.singletons["GlobalDistiller"] = distiller
            main_cat.distiller = None
        else:
            distiller = ttDistiller()
            main_cat.distiller = distiller
            if distiller_mode == "testing":
                distiller._is_testing = True
                distiller.enable_test_buffer()
            distiller.record_app_start()

        ledger._environment_brewed = True
        return ledger, distiller, main_cat

    @classmethod
    def brew(cls, *args, **kwargs):
        """
        Official TaskTonic bootstrapper.
        Brews the framework environment (Clock, Ledger, MainCatalyst, Distiller)
        and then instantiates the Formula as a standard ttTonic.
        """
        cls._bootstrap_environment(kwargs)
        return cls(*args, **kwargs)

    def __new__(cls, *args, **kwargs):
        ledger = ttLedger()
        if not getattr(ledger, "_environment_brewed", False):
            cls._bootstrap_environment(dict(kwargs))
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, name=None, **kwargs):
        kwargs.pop("distiller", None)
        kwargs.pop("real_time", None)

        ledger = ttLedger()
        self.ledger = ledger
        self.distiller = ledger.get_tonic_by_name("GlobalDistiller")
        self.distiller_mode = getattr(ledger, "distiller_mode", "off")
        self.use_distiller = getattr(ledger, "use_distiller", False)
        self.real_time = getattr(ledger, "real_time", True)

        super().__init__(name=name or self.__class__.__name__, **kwargs)

    def creating_formula(self):
        return None

    def _ttss__startup_routine(self):
        super()._ttss__startup_routine()
        self.creating_starting_tonics()

    def creating_starting_tonics(self):
        pass

    def sparkle(self):
        """
        Production/Logging run: unfreezes time, starts all Catalysts,
        and runs MainCatalyst until completion.
        """
        self.ledger.formula.set("tasktonic/project/status", "running")

        for cat in self.ledger.get_all_catalysts():
            if hasattr(cat, "start") and not getattr(cat, "_sparkling", False):
                cat.start()

        ttTime.unfreeze()

        if self.catalyst:
            self.catalyst.drain_to_completion()

        self.ledger.formula.set("tasktonic/project/status", "finished")
        start_time = self.ledger.formula.get("tasktonic/project/started@", ttTime.now())

        self.distiller.emit_trace({
            "type": "lifecycle",
            "entity": "app",
            "action": "finish",
            "name": self.ledger.formula.get("tasktonic/project/name", "TaskTonic App"),
            "duration_sec": ttTime.now() - start_time,
        })

        if self.use_distiller:
            self.distiller.emit_log("App", self.ledger.sdump())

        self._shutdown_root_tonics()
        return self

    def distilling(self, real_time=None, boot: bool = False):
        """
        Returns the active Distiller for scenario testing.
        If boot=True, immediately runs the Formula's startup sparkles so child Tonics exist.
        """
        if real_time is not None and real_time != self.real_time:
            self.real_time = real_time
            self.ledger.real_time = real_time
            ttTime.initialize(real_time=real_time)
            if not real_time:
                ttTime.freeze()

        if hasattr(self.distiller, "enable_test_buffer"):
            self.distiller.enable_test_buffer()

        if boot:
            sc_boot = self.distiller.create_scenario("BOOT_FRAMEWORK")
            sc_boot.add_step("Boot Formula").expect(
                tonic=self.name,
                on_sparkle="ttse__on_start",
            )
            sc_boot.execute(timeout_sec=2.0)

        return self.distiller

    def finish_distilling(self, timeout_sec: float = 2.0, reset_framework: bool = False):
        """Gracefully shuts down the application and test engine."""
        ttTime.unfreeze()

        # 1. Trigger graceful teardown of the formula and its child tonics
        self.ttsc__finish()

        # 2. Let MainCatalyst drain its teardown sparkles (with a safety timeout)
        if self.catalyst:
            self._drain_catalyst_with_timeout(self.catalyst, timeout_sec)

        # 3. Shutdown remaining root tonics (such as GlobalDistiller)
        self._shutdown_root_tonics(timeout_sec=timeout_sec)

        if reset_framework:
            self.reset_framework()

    def _drain_catalyst_with_timeout(self, catalyst: ttCatalyst, timeout_sec: float):
        timer = threading.Timer(timeout_sec, catalyst.request_stop)
        timer.daemon = True
        timer.start()
        try:
            catalyst.drain_to_completion()
        finally:
            timer.cancel()

    def _shutdown_root_tonics(self, timeout_sec: float = 2.0):
        if not hasattr(self, "ledger") or not self.ledger:
            return

        for tid in self.ledger.get_root_tonic_ids():
            if tid != self.id:
                root_tonic = self.ledger.get_tonic_by_id(tid)
                if root_tonic and root_tonic.life_cycle.is_in_use():
                    if hasattr(root_tonic, "ttse__on_main_finished"):
                        root_tonic.ttse__on_main_finished()
                    else:
                        root_tonic.ttsc__finish()

                    r_cat = getattr(root_tonic, "catalyst", None)
                    if r_cat and r_cat != self.catalyst:
                        with r_cat._lifecycle_lock:
                            r_cat._draining = True
                        r_cat.wake()
                        if getattr(r_cat, "thread", None) and r_cat.thread.is_alive():
                            r_cat.thread.join(timeout=timeout_sec)

    def dlog(self, message, markers=None, probes=None, is_note=False):
        if self.distiller:
            self.distiller.dlog(message, markers=markers, probes=probes, is_note=is_note)

    def reset_framework(self):
        if hasattr(self, "ledger") and self.ledger:
            for cat in self.ledger.get_all_catalysts():
                if getattr(cat, "_sparkling", False):
                    cat.stop()

        ttLedger._reset_framework()
        ttTime.reset()