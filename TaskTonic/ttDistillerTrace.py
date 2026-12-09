# ttDistillerTrace.py
import copy
from .ttDistillerTraceDoc import ttDistillerTraceDoc


class ttDistillerTrace:
    """
    Wraps the raw test engine traces and provides slicing, filtering, sequence verification,
    probe extraction, step status inspection, and delegates document generation to ttDistillerTraceDoc.
    """

    def __init__(
        self,
        raw_traces,
        success=True,
        step_results=None,
        trigger_counts=None,
        step_reports=None,
        scenario_name="Scenario",
    ):
        self._traces = list(raw_traces)
        self._success = success
        self._step_results = step_results or {}
        self._trigger_counts = trigger_counts or {}
        self._step_reports = step_reports or []
        self.scenario_name = scenario_name

    def __add__(self, other):
        """Combines two ttDistillerTrace instances chronologically into a single trace."""
        if not isinstance(other, ttDistillerTrace):
            return NotImplemented

        offset = len(self._traces)
        combined_traces = list(self._traces) + list(other._traces)
        combined_success = bool(self._success and other._success)

        combined_step_results = dict(self._step_results)
        combined_step_results.update(other._step_results)

        combined_trigger_counts = dict(self._trigger_counts)
        for k, v in other._trigger_counts.items():
            combined_trigger_counts[k] = combined_trigger_counts.get(k, 0) + v

        combined_reports = copy.deepcopy(self._step_reports)
        for rep in other._step_reports:
            shifted = copy.deepcopy(rep)
            if shifted.get("start_trace_index") is not None:
                shifted["start_trace_index"] += offset
            if shifted.get("matched_trace_index") is not None:
                shifted["matched_trace_index"] += offset
            combined_reports.append(shifted)

        combined_name = f"{self.scenario_name} + {other.scenario_name}"
        return ttDistillerTrace(
            combined_traces,
            success=combined_success,
            step_results=combined_step_results,
            trigger_counts=combined_trigger_counts,
            step_reports=combined_reports,
            scenario_name=combined_name,
        )

    # =========================================================================
    # 1. STATUS & STEP DIAGNOSTICS
    # =========================================================================
    def result(self, step_name=None):
        """Returns the overall success of the execution or of a specific step/trigger."""
        if step_name is not None:
            return self._step_results.get(step_name, False)
        return self._success

    def get_trigger_count(self, trigger_name):
        """Returns how many times a persistent trigger fired during the scenario."""
        return self._trigger_counts.get(trigger_name, 0)

    def get_step_statuses(self, only_steps=False):
        """
        Returns a list of detailed status dictionaries for every step (and trigger),
        including which DNF AND/OR expectation group caused the step to match.
        """
        if only_steps:
            return [r for r in self._step_reports if r["type"] == "STEP"]
        return list(self._step_reports)

    # =========================================================================
    # 2. SUB-TRACES & FILTERING
    # =========================================================================
    def _clone_with_traces(self, subset_traces, name_suffix=""):
        return ttDistillerTrace(
            subset_traces,
            success=self._success,
            step_results=dict(self._step_results),
            trigger_counts=dict(self._trigger_counts),
            step_reports=list(self._step_reports),
            scenario_name=f"{self.scenario_name}{name_suffix}",
        )

    def for_step(self, step_name):
        """
        Returns a sub-trace containing only the events recorded during 'step_name'
        (from the completion of the previous step up to and including 'step_name' match).
        """
        for report in self._step_reports:
            if report["name"] == step_name:
                start_idx = report.get("start_trace_index", 0) or 0
                end_idx = report.get("matched_trace_index")
                if end_idx is None:
                    subset = self._traces[start_idx:]
                else:
                    subset = self._traces[start_idx : end_idx + 1]
                return self._clone_with_traces(subset, f"[{step_name}]")
        raise KeyError(f"Step '{step_name}' not found in scenario '{self.scenario_name}'.")

    def between_steps(self, start_step=None, end_step=None):
        """
        Returns a sub-trace sliced between the match of 'start_step' and the match of 'end_step'.
        """
        start_idx = 0
        end_idx = len(self._traces)

        if start_step is not None:
            found_start = next((r for r in self._step_reports if r["name"] == start_step), None)
            if not found_start:
                raise KeyError(f"Start step '{start_step}' not found.")
            if found_start["matched_trace_index"] is not None:
                start_idx = found_start["matched_trace_index"] + 1

        if end_step is not None:
            found_end = next((r for r in self._step_reports if r["name"] == end_step), None)
            if not found_end:
                raise KeyError(f"End step '{end_step}' not found.")
            if found_end["matched_trace_index"] is not None:
                end_idx = found_end["matched_trace_index"] + 1

        return self._clone_with_traces(
            self._traces[start_idx:end_idx],
            f"[{start_step or 'START'}..{end_step or 'END'}]",
        )

    def for_tonics(self, *tonic_names):
        """Returns a filtered sub-trace containing only events involving the specified Tonics."""
        names_set = set(tonic_names)
        filtered = []
        for t in self._traces:
            src = t.get("source") or t.get("name")
            caller = t.get("caller")
            if src in names_set or caller in names_set:
                filtered.append(t)
        return self._clone_with_traces(filtered, f"[tonics={','.join(tonic_names)}]")

    def between_time(self, start_sec=None, end_sec=None):
        """Returns a sub-trace filtered by timestamp bounds."""
        filtered = []
        for t in self._traces:
            ts = t.get("timestamp", 0.0)
            if start_sec is not None and ts < start_sec:
                continue
            if end_sec is not None and ts > end_sec:
                continue
            filtered.append(t)
        return self._clone_with_traces(filtered, f"[t={start_sec}..{end_sec}]")

    # =========================================================================
    # 3. PROBES, STATES, LOGS & SEQUENCE VERIFICATION
    # =========================================================================
    def _iter_unpacked_events(self):
        for trace in self._traces:
            if trace.get("type") == "sparkle_packed":
                yield trace
                for event in trace.get("events", []):
                    yield event
            else:
                yield trace

    @staticmethod
    def _matches_tonic_filter(source_name, tonic_filter):
        if tonic_filter is None:
            return True
        if isinstance(tonic_filter, (list, tuple, set)):
            return source_name in tonic_filter
        return source_name == tonic_filter

    def get_probes(self, probe_name, tonic_name=None):
        """
        Returns a chronological list of tuples: [(timestamp, value), ...]
        for the requested probe (including probes inside packed QUIET sparkles).
        """
        results = []
        for event in self._iter_unpacked_events():
            if event.get("type") == "log":
                if not self._matches_tonic_filter(event.get("source"), tonic_name):
                    continue

                probes = event.get("probes", {})
                if probe_name in probes:
                    results.append((event.get("timestamp"), probes[probe_name]))

        return results

    def get_probe_values(self, probe_name, tonic_name=None):
        """Returns a flat chronological list of values: [val1, val2, ...] for the requested probe."""
        return [val for _, val in self.get_probes(probe_name, tonic_name=tonic_name)]

    def get_states(self, tonic_name=None, layer=0):
        """Returns a chronological list of state transitions: [(timestamp, state_str), ...]."""
        results = []
        for event in self._iter_unpacked_events():
            if (
                event.get("type") == "system"
                and event.get("system") == "state_changed"
                and event.get("layer", 0) == layer
            ):
                if not self._matches_tonic_filter(event.get("source"), tonic_name):
                    continue

                prim, sec = event.get("state", (None, None))
                state_str = f"{prim}.{sec}" if sec else str(prim)
                results.append((event.get("timestamp"), state_str))

        return results

    def get_state_values(self, tonic_name=None, layer=0):
        """Returns a flat chronological list of state strings: ['idle', 'active.heating', ...]."""
        return [state_str for _, state_str in self.get_states(tonic_name=tonic_name, layer=layer)]

    def get_sparkles(self, tonic_name=None, fmt="flat"):
        """
        Returns a chronological list of executed sparkles.
        - tonic_name: Optional str or list/tuple/set of tonic names.
        - fmt:
            * 'flat' / 'name' (default): 'ttse__on_enter'
            * 'tonic': 'dut.ttse__on_enter'
            * 'state' / 'full': 'dut[hello].ttse__on_enter' (or 'dut[1.test].ttsc__start_demo1',
              and 'dut.ttsc__finish' when the executed sparkle is stateless).
        """
        results = []
        fmt_mode = str(fmt).lower().strip()

        def format_entry(src, sp, trace_item):
            pure_sp = ttDistillerTraceDoc._display_sparkle_name(sp)
            if fmt_mode in ("tonic",):
                return f"{src}.{pure_sp}"
            if fmt_mode in ("state", "full"):
                st_str = ttDistillerTraceDoc._resolve_state_str(trace_item)
                return f"{src}{st_str}.{pure_sp}"
            return pure_sp

        for trace in self._traces:
            t_type = trace.get("type")
            src = trace.get("source")
            if not self._matches_tonic_filter(src, tonic_name):
                continue

            if t_type in ("sparkle_start", "sparkle_packed"):
                sp = trace.get("sparkle")
                if sp:
                    results.append(format_entry(src, sp, trace))
            elif t_type == "log" and "PLACEBO" in trace.get("markers", []):
                sp = trace.get("probes", {}).get("sparkle")
                if sp:
                    results.append(format_entry(src, sp, trace))
        return results

    def get_logs(self, tonic_name=None, marker=None):
        """Returns a chronological list of log messages: [(timestamp, source, message, markers, probes), ...]."""
        results = []
        for event in self._iter_unpacked_events():
            if event.get("type") == "log":
                if not self._matches_tonic_filter(event.get("source"), tonic_name):
                    continue
                markers = event.get("markers", [])
                if marker and marker not in markers:
                    continue
                results.append((
                    event.get("timestamp"),
                    event.get("source"),
                    event.get("message"),
                    markers,
                    event.get("probes", {}),
                ))

        return results

    def _event_matches_token(self, event, token):
        if ":" in token:
            kind, expected = token.split(":", 1)
            kind = kind.lower().strip()
        else:
            kind, expected = "any", token

        t_type = event.get("type")

        if kind in ("state", "any"):
            if t_type == "system" and event.get("system") == "state_changed":
                if event.get("layer", 0) == 0:
                    prim, sec = event.get("state", (None, None))
                    state_str = f"{prim}.{sec}" if sec else str(prim)
                    if state_str == expected:
                        return True

        if kind in ("sparkle", "any"):
            if t_type in ("sparkle_start", "sparkle_packed"):
                if event.get("sparkle") == expected:
                    return True
            elif t_type == "log" and "PLACEBO" in event.get("markers", []):
                if expected in event.get("markers", []):
                    return True

        if kind in ("marker", "any"):
            if t_type == "log" and expected in event.get("markers", []):
                return True

        if kind == "probe" and "=" in expected:
            p_key, p_val_str = expected.split("=", 1)
            if t_type == "log" and p_key in event.get("probes", {}):
                if str(event["probes"][p_key]) == p_val_str:
                    return True

        return False

    def has_sequence(self, expected_sequence, tonic_name=None, strict=False):
        """
        Verifies that the given sequence of events occurred in chronological order.
        """
        if not expected_sequence:
            return True

        events = [
            e
            for e in self._iter_unpacked_events()
            if self._matches_tonic_filter(e.get("source"), tonic_name)
        ]

        if not strict:
            seq_idx = 0
            for ev in events:
                if self._event_matches_token(ev, expected_sequence[seq_idx]):
                    seq_idx += 1
                    if seq_idx >= len(expected_sequence):
                        return True
            return False

        matched_tokens = []
        for ev in events:
            for token in expected_sequence:
                if self._event_matches_token(ev, token):
                    matched_tokens.append(token)
                    break

        n = len(expected_sequence)
        for i in range(len(matched_tokens) - n + 1):
            if matched_tokens[i : i + n] == list(expected_sequence):
                return True
        return False

        # =========================================================================
        # 4. DOCUMENT, SCREEN LOG & MERMAID DELEGATION (ttDistillerTraceDoc)
        # =========================================================================
        def create_doc(self, title=None):
            """Creates a fluent ttDistillerTraceDoc instance bound to this trace."""
            resolved_title = f"Test Report: {self.scenario_name}" if title is None else title
            return ttDistillerTraceDoc(self, title=resolved_title)

        def to_screen_log(self, colored=False, font_size=8):
            """Returns the trace formatted as a ttScreenPrinter log string."""
            return ttDistillerTraceDoc.format_screen_log(
                self,
                colored=colored,
                font_size=font_size,
            )

        def to_mermaid_sequence(
                self,
                tonics=None,
                tonic_order=None,
                include_states=True,
                include_logs=True,
                include_probes=False,
                include_steps=True,
                include_system_sparkles=False,
        ):
            """Generates a Mermaid sequenceDiagram from this trace."""
            target_trace = self.for_tonics(*tonics) if tonics else self
            return ttDistillerTraceDoc.format_mermaid_sequence(
                target_trace,
                tonics=tonics,
                tonic_order=tonic_order,
                include_states=include_states,
                include_logs=include_logs,
                include_probes=include_probes,
                include_steps=include_steps,
                include_system_sparkles=include_system_sparkles,
                step_reports=self._step_reports,
            )

        def to_mermaid_states(
                self,
                tonic_name,
                layers=None,
                layer=None,
                separate_layers=False,
                label_mode="count",
                max_numbers=6,
        ):
            """Generates a deduplicated Mermaid stateDiagram-v2 for 'tonic_name'."""
            return ttDistillerTraceDoc.format_mermaid_states(
                self,
                tonic_name,
                layers=layers,
                layer=layer,
                separate_layers=separate_layers,
                label_mode=label_mode,
                max_numbers=max_numbers,
            )

        def to_mermaid_state_sequence(
                self,
                tonic_name,
                layers=None,
                separate_layers=False,
                numbered=False,
        ):
            """Generates a chronological Mermaid state sequenceDiagram for 'tonic_name'."""
            return ttDistillerTraceDoc.format_mermaid_state_sequence(
                self,
                tonic_name,
                layers=layers,
                separate_layers=separate_layers,
                numbered=numbered,
            )

        def to_mermaid_state_timeline(
                self,
                tonic_name,
                layers=None,
                fallback_to_sequence=False,
                numbered=False,
        ):
            """Generates a non-overlapping Mermaid Gantt state timeline for 'tonic_name'."""
            return ttDistillerTraceDoc.format_mermaid_state_timeline(
                self,
                tonic_name,
                layers=layers,
                fallback_to_sequence=fallback_to_sequence,
                numbered=numbered,
            )

        def to_mermaid_timeline(self, probe_name, tonic_name=None):
            """Generates a Mermaid xychart-beta timeline for 'probe_name'."""
            return ttDistillerTraceDoc.format_mermaid_timeline(
                self,
                probe_name,
                tonic_name=tonic_name,
            )

        def __len__(self):
            return len(self._traces)
