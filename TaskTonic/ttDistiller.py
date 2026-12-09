# ttDistiller.py
from datetime import datetime
import threading
from .ttTonic import ttTonic
from .ttCatalyst import ttShutdownMode
from .ttTimer import ttTimerSingleShot
from .ttLedger import ttTime


class ttANSI:
    """ANSI Escape codes for colored terminal output."""
    RESET = "\033[0m"
    BLUE = "\033[94m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    RED = "\033[31m"
    DIM = "\033[2m"
    ORANGE = "\033[38;5;208m"


class ttScreenPrinter(ttTonic):
    _tt_flavor = {
        "catalyst": {
            "name": "DistillerCatalyst",
            "shutdown_mode": ttShutdownMode.AMBIENT,
        },
        "force_stealth": True,
    }

    def ttsc__print_trace(self, trace_dict):
        t_type = trace_dict.get("type")

        if t_type == "lifecycle":
            self._print_lifecycle(trace_dict)
        elif t_type == "sparkle_queued":
            self._print_queued(trace_dict)
        elif t_type == "sparkle_start":
            self._print_execution(trace_dict, "SS")
        elif t_type == "sparkle_end":
            self._print_execution(trace_dict, "SE")
        elif t_type == "sparkle_packed":
            self._print_packed(trace_dict)
        elif t_type == "system":
            self._print_system(trace_dict)
        elif t_type == "log":
            self._print_log(trace_dict)
        elif t_type == "dlog":
            self._print_dlog(trace_dict)

    def _format_time(self, ts):
        if ts < 315360000:
            hours, remainder = divmod(ts, 3600)
            minutes, seconds = divmod(remainder, 60)
            milliseconds = int((ts % 1) * 1000)
            return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}.{milliseconds:03d}"

        return datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3]

    def _display_sparkle_name(self, name):
        display_name = name
        if "__" in display_name:
            left, right = display_name.split("__", 1)
            for p in ("_ttss", "_tts", "ttsc", "ttse", "tts", "ttqt", "tttk", "scoop"):
                if left.startswith(p + "_") and left != p:
                    return f"{p}__{right}"
        return display_name

    def _resolve_state_str(self, t):
        if "state_label" in t:
            return t["state_label"] or ""
        states_dict = t.get("states", {})
        if not states_dict or 0 not in states_dict:
            return ""
        prim, sec = states_dict[0]
        if not prim:
            return ""
        return f"[{prim}.{sec}]" if sec else f"[{prim}]"

    def _build_prefix(self, ty, ts_val, tag_val, id_val, color):
        ts = self._format_time(ts_val)
        tag = str(tag_val).zfill(4) if tag_val is not None else "----"

        if isinstance(id_val, int):
            tid = str(id_val).zfill(2)
        elif id_val is None:
            tid = "??"
        else:
            tid = "--"

        prefix = f"{ty} [{ts}-{tag}] {tid} - "
        return f"{color}{prefix}"

    def _print_padded(self, prefix, main_text, info_dict=None):
        if info_dict:
            padding = max(1, 55 - len(main_text))
            main_text = f"{main_text}{'.' * padding} {info_dict}"
        print(f"{prefix}{main_text}{ttANSI.RESET}", flush=True)

    def _print_lifecycle(self, t):
        ts = t.get("timestamp", ttTime.now())
        entity = str(t.get("entity", "")).lower()
        action = str(t.get("action", "")).lower()
        name = t.get("name", "Unknown")
        t_id = t.get("id")

        if entity == "tonic" and action == "register":
            real_type = t.get("class_type", "ttTonic")
            if t_id is not None:
                tonic_obj = self.ledger.get_tonic_by_id(t_id)
                if tonic_obj:
                    real_type = tonic_obj.__class__.__name__

            cat_name = t.get("catalyst", "Unknown")
            prefix = self._build_prefix("FL", ts, None, t_id, ttANSI.BLUE)
            main_text = f"{name} (CREATED: {real_type} <C: {cat_name}>)"

            info_dict = {
                "lifecycle": {
                    "phase": "creation",
                    "id": t_id,
                    "name": name,
                    "base": t.get("base_id"),
                    "type": real_type,
                    "catalyst": cat_name,
                    "interfaces": t.get("interfaces", []),
                    "states": t.get("states", []),
                }
            }
            self._print_padded(prefix, main_text, info_dict)

        elif entity == "tonic" and action == "unregister":
            prefix = self._build_prefix("FL", ts, None, t_id, ttANSI.BLUE)
            main_text = f"{name} (DESTROYED)"
            info_dict = {"lifecycle": {"phase": "destruction", "id": t_id, "name": name}}
            self._print_padded(prefix, main_text, info_dict)

        elif entity == "catalyst":
            prefix = self._build_prefix("FC", ts, None, t_id, ttANSI.BLUE)
            mode = t.get("mode", "Unknown")

            if action == "start":
                main_text = f"{name} (STARTED: Catalyst [{mode}])"
            elif action == "unregister":
                main_text = f"{name} (STOPPED: Catalyst)"
            else:
                main_text = f"{name} ({action.upper()}: Catalyst)"

            info_dict = {"lifecycle": {"phase": action, "name": name, "mode": mode}}
            self._print_padded(prefix, main_text, info_dict)

        elif entity == "app":
            ts_str = self._format_time(ts)
            if action in ("start", "start_test"):
                print(f"{ttANSI.BLUE}============================================================{ttANSI.RESET}")
                print(f"{ttANSI.BLUE}=== Scenario Started: '{name}' at {ts_str} ==={ttANSI.RESET}")
                print(f"{ttANSI.BLUE}============================================================{ttANSI.RESET}")
            elif action == "finish":
                dur = t.get("duration_sec", 0)
                print(f"{ttANSI.BLUE}------------------------------------------------------------{ttANSI.RESET}")
                print(
                    f"{ttANSI.BLUE}FA [{ts_str}-----] -- - "
                    f"Logging finished. App duration: {dur:.3f}s{ttANSI.RESET}"
                )
                print(f"{ttANSI.BLUE}============================================================{ttANSI.RESET}")

    def _print_queued(self, t):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        caller = t.get("caller", "System")
        sparkle = self._display_sparkle_name(t.get("sparkle", "Unknown"))
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        prefix = self._build_prefix("SC", ts, log_tag, t_id, ttANSI.DIM)
        state_str = self._resolve_state_str(t)
        main_text = f"{t_name}{state_str} <--- {sparkle} (from: {caller})"
        self._print_padded(prefix, main_text)

    def _print_execution(self, t, ty="SS"):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        sparkle = self._display_sparkle_name(t.get("sparkle", "Unknown"))
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        color = ttANSI.RESET if ty == "SP" else ttANSI.DIM
        prefix = self._build_prefix(ty, ts, log_tag, t_id, color)
        state_str = self._resolve_state_str(t)

        if ty in ("SS", "SP"):
            main_text = f"{t_name}{state_str}.{sparkle}()"
            info_dict = {}
            args = t.get("args")
            kwargs = t.get("kwargs")
            if args:
                info_dict["args"] = args
            if kwargs:
                info_dict["kwargs"] = kwargs
            if not info_dict:
                info_dict = None
            self._print_padded(prefix, main_text, info_dict)
        else:
            dur = t.get("duration", 0.0)
            threshold = self.ledger.formula.get("tasktonic/distiller/slow_sparkle_sec", 0.3)
            if dur > threshold:
                dur_str = f"{ttANSI.RED}[in {dur:.3f}s!!]{color}"
            else:
                dur_str = f"[in {dur:.3f}s]"
            main_text = f"{t_name}{state_str}.{sparkle} {dur_str}"
            self._print_padded(prefix, main_text)

    def _print_packed(self, t):
        self._print_execution(t, "SP")
        for event in t.get("events", []):
            event_type = event.get("type")
            if event_type == "log":
                self._print_log(event)
            elif event_type == "system":
                self._print_system(event)
            elif event_type == "sparkle_start":
                self._print_execution(event, "SS")
            elif event_type == "sparkle_end":
                self._print_execution(event, "SE")
        self._print_execution(t, "SE")

    def _print_system(self, t):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        prefix = self._build_prefix("FS", ts, log_tag, t_id, ttANSI.GREEN)
        sys_action = t.get("system", "")

        if sys_action == "commit_state_transitions":
            main_text = f"{t_name} -> COMMIT PENDING"
            info_dict = {"transitions": t.get("transitions", {})}
            self._print_padded(prefix, main_text, info_dict)
        elif sys_action == "state_changed":
            prim, sec = t.get("state", (None, None))
            state_str = f"{prim}.{sec}" if sec else str(prim)
            layer = t.get("layer", 0)
            layer_str = f" (layer {layer})" if layer > 0 else ""
            main_text = f"{t_name} -> TO STATE [{state_str}]{layer_str}"
            self._print_padded(prefix, main_text)
        else:
            main_text = f"{t_name} -> {sys_action}"
            self._print_padded(prefix, main_text)

    def _print_log(self, t):
        ts = t.get("timestamp", ttTime.now())
        t_name = t.get("source", "Unknown")
        log_tag = t.get("log_tag")
        t_id = t.get("id") or getattr(self.ledger.get_tonic_by_name(t_name), "id", None)

        prefix = self._build_prefix("SL", ts, log_tag, t_id, ttANSI.CYAN)
        msg = str(t.get("message", ""))
        markers = t.get("markers", [])
        probes = t.get("probes", {})

        if "STATE" in markers and "TO STATE:" in msg:
            state_val = msg.split("TO STATE:")[1].strip().replace("_", ".")
            fs_prefix = self._build_prefix("FS", ts, log_tag, t_id, ttANSI.GREEN)
            self._print_padded(fs_prefix, f"{t_name} -> TO STATE [{state_val}]")
            return

        if msg == "None":
            msg = ""

        probe_str = f"| probes: {probes}" if probes else ""
        marker_str = f" {markers}" if markers else ""
        content = f"{msg}{marker_str} {probe_str}".strip()

        if content.startswith("| "):
            content = content[2:]
        if not content:
            return

        content = content.replace("\n", "\n" + " " * 28)
        print(f"{prefix}{content}{ttANSI.RESET}", flush=True)

    def _print_dlog(self, t):
        ts = t.get("timestamp", ttTime.now())
        source = t.get("source", "Tester")
        dlog_type = t.get("dlog_type", "DL")
        msg = str(t.get("message", ""))
        markers = t.get("markers", [])
        probes = t.get("probes", {})

        prefix = self._build_prefix(dlog_type, ts, None, None, ttANSI.ORANGE)

        extras = ""
        if probes:
            extras += f" | probes: {probes}"
        if markers:
            extras += f" {markers}"

        lines = msg.split("\n")
        print(f"{prefix}{source} - {lines[0]}{extras}{ttANSI.RESET}", flush=True)

        indent_len = 28 + len(source) + 3
        indent = " " * indent_len

        for line in lines[1:]:
            print(f"{ttANSI.ORANGE}{indent}{line}{ttANSI.RESET}", flush=True)


class ttDistiller(ttTonic):
    _tt_flavor = {
        "name": "GlobalDistiller",
        "scope": "SINGLETON",
        "catalyst": {
            "name": "DistillerCatalyst",
            "shutdown_mode": ttShutdownMode.AMBIENT,
        },
        "log_mode": "STEALTH",
        "force_stealth": True,
    }

    _boot_buffer = []
    _printer_ready = False
    screen_active = False
    printer = None

    def __init__(self):
        self._trace_lock = threading.Lock()
        self._boot_buffer = []
        self._printer_ready = False
        self._app_start_recorded = False
        self.screen_active = False
        self.printer = None
        self._test_buffer = []
        self._keep_test_buffer = False
        self._is_testing = False
        self._scenario_lock = threading.RLock()
        self._eval_local = threading.local()
        self._active_scenario = None
        super().__init__(name="GlobalDistiller")

    def record_app_start(self):
        """
        Synchronously records the initial app start trace during bootstrap so
        DistillerCatalyst never shifts _test_buffer indices while a scenario is running.
        """
        project_name = self.ledger.formula.get("tasktonic/project/name", "TaskTonic App")
        start_time = self.ledger.formula.get("tasktonic/project/started@", ttTime.now())

        start_trace = {
            "type": "lifecycle",
            "entity": "app",
            "action": "start",
            "name": project_name,
            "timestamp": start_time,
        }

        with self._trace_lock:
            if self._app_start_recorded:
                return
            self._app_start_recorded = True
            self._boot_buffer.insert(0, start_trace)
            if self._keep_test_buffer or self._active_scenario is not None:
                if not self._test_buffer or self._test_buffer[0].get("entity") != "app":
                    self._test_buffer.insert(0, start_trace)

    def substitute(self, target_cls, with_tonic=None, name=None):
        """
        Substitutes 'target_cls' with 'with_tonic' (defaults to ttPlacebo) whenever
        instantiated during a test run, without touching production code.
        """
        if with_tonic is None:
            from .ttDistillerPlacebo import ttPlacebo
            with_tonic = ttPlacebo

        self.ledger.register_substitution(target_cls, with_tonic, forced_name=name)
        return self

    def enable_test_buffer(self):
        """Activates trace buffering in memory for scenario and trace assertions."""
        with self._trace_lock:
            if not self._keep_test_buffer:
                self._keep_test_buffer = True
                for trace in self._boot_buffer:
                    if trace not in self._test_buffer:
                        self._test_buffer.append(trace)

    def get_test_buffer_len(self):
        """Returns the current length of _test_buffer safely."""
        with self._trace_lock:
            return len(self._test_buffer)

    def get_test_trace(self, index):
        """Returns the trace at 'index' or None if out of bounds."""
        with self._trace_lock:
            if 0 <= index < len(self._test_buffer):
                return self._test_buffer[index]
            return None

    def slice_test_buffer(self, start, end):
        """Returns a thread-safe slice copy of _test_buffer."""
        with self._trace_lock:
            return list(self._test_buffer[start:end])

    def get_full_trace(self, scenario_name="Full Application Trace"):
        """Returns a ttDistillerTrace containing all traces recorded since app startup."""
        from .ttDistillerTrace import ttDistillerTrace

        with self._trace_lock:
            snapshot = list(self._test_buffer)
        return ttDistillerTrace(snapshot, scenario_name=scenario_name)

    def create_doc(self, title="Test Report"):
        """Creates a standalone ttDistillerTraceDoc bound initially to the full trace."""
        from .ttDistillerTraceDoc import ttDistillerTraceDoc
        return ttDistillerTraceDoc(self.get_full_trace(), title=title)

    def ttse__on_start(self):
        self.screen_active = self.ledger.formula.get("tasktonic/distiller/screen_print", False)

        if self.screen_active:
            self.printer = ttScreenPrinter(name="ScreenPrinter")
            self.mark_crucial(self.printer)

        if not self._app_start_recorded:
            self.record_app_start()

        # Drain boot buffer in strict FIFO order without holding _trace_lock during _route_trace
        while True:
            with self._trace_lock:
                if not self._boot_buffer:
                    self._printer_ready = True
                    break
                buffered_traces = list(self._boot_buffer)
                self._boot_buffer.clear()

            for trace in buffered_traces:
                self._route_trace(trace)

    def ttse__on_main_finished(self):
        ttTimerSingleShot(0.5, name="shutdown")

    def ttse__on_shutdown(self, _=None):
        self.finish()

    def on_sparkle_end(self, catalyst=None):
        """Called directly from _tt_fizz_distilling after a Sparkle or state transition completes."""
        if self._active_scenario is None:
            return
        if getattr(self._eval_local, "active", False):
            return

        with self._scenario_lock:
            scenario = self._active_scenario
            if scenario is None:
                return
            self._eval_local.active = True
            try:
                main_cat = self.ledger.get_catalyst("MainCatalyst")
                scenario.on_sparkle_completed(main_cat)
            finally:
                self._eval_local.active = False

    def emit_trace(self, trace_dict):
        if (
                trace_dict.get("type") == "lifecycle"
                and trace_dict.get("entity") == "tonic"
                and trace_dict.get("action") == "register"
                and "class_type" not in trace_dict
        ):
            t_obj = self.ledger.get_tonic_by_id(trace_dict.get("id"))
            if t_obj is not None:
                trace_dict["class_type"] = t_obj.__class__.__name__

        if "timestamp" not in trace_dict:
            trace_dict["timestamp"] = ttTime.now()

        with self._trace_lock:
            if self._keep_test_buffer or self._active_scenario is not None:
                self._test_buffer.append(trace_dict)

            if not self._printer_ready:
                self._boot_buffer.append(trace_dict)
                should_route = False
            else:
                should_route = True

        if should_route:
            self._route_trace(trace_dict)

    def _route_trace(self, trace_dict):
        if self.ledger.formula.get("tasktonic/distiller/screen_dump", False):
            print(trace_dict, flush=True)

        if not self.screen_active or self.printer is None:
            return

        self.printer.ttsc__print_trace(trace_dict)

    def emit_log(self, source_name, message, markers=None, probes=None, log_tag=None):
        safe_markers = markers if markers is not None else []
        safe_probes = probes if probes is not None else {}

        trace = {
            "type": "log",
            "source": source_name,
            "message": message,
            "markers": safe_markers,
            "probes": safe_probes,
            "log_tag": log_tag,
            "timestamp": ttTime.now(),
        }

        self.emit_trace(trace)

    def dlog(self, message, markers=None, probes=None, is_note=False):
        log_type = "DN" if is_note else "DL"

        self.emit_trace({
            "type": "dlog",
            "dlog_type": log_type,
            "source": "Tester",
            "message": str(message),
            "markers": markers or [],
            "probes": probes or {},
            "timestamp": ttTime.now(),
        })

    def create_scenario(self, name):
        from .ttDistillerScenario import ttDistillerScenario
        return ttDistillerScenario(name, self)