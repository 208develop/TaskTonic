# ttDistillerScenario.py
import inspect
import threading
from .ttDistillerTrace import ttDistillerTrace
from .ttLedger import ttTime
from .internals.ttStore import ttStore


_MISSING_ATTR = object()

_CONDITION_OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    "in": lambda a, b: a in b,
    "not in": lambda a, b: a not in b,
    "contains": lambda a, b: b in a,
    "is": lambda a, b: a is b,
    "is not": lambda a, b: a is not b,
    "between": lambda a, low, high: low <= a <= high,
}


def _parse_path_expr(expr):
    """
    Parses a late-bound path expression into (explicit_tonic_name, segments).
    Examples:
      - 'pulse_count' -> (None, [('attr', 'pulse_count')])
      - '@ClientA.temp_hits' -> ('ClientA', [('attr', 'temp_hits')])
      - '@Store[drive/motor#0/power]' -> ('Store', [('sub', 'drive/motor#0/power')])
      - 'events[-1].val' -> (None, [('attr', 'events'), ('sub', '-1'), ('attr', 'val')])
      - 'events[0][.]' -> (None, [('attr', 'events'), ('sub', '0'), ('sub', '.')])
    """
    text = str(expr).strip()
    if not text:
        raise ValueError("Empty path expression in Distiller.")

    explicit_tonic = None
    idx = 0
    length = len(text)

    if text.startswith("@"):
        idx = 1
        start = idx
        while idx < length and text[idx] not in (".", "["):
            idx += 1
        explicit_tonic = text[start:idx].strip()
        if not explicit_tonic:
            raise ValueError(
                f"Missing tonic name after '@' in path expression: {expr!r}"
            )
        if idx < length and text[idx] == ".":
            idx += 1

    segments = []
    while idx < length:
        ch = text[idx]
        if ch == ".":
            idx += 1
            continue
        if ch == "[":
            close_idx = text.find("]", idx + 1)
            if close_idx == -1:
                raise ValueError(f"Unclosed '[' in path expression: {expr!r}")
            raw_key = text[idx + 1 : close_idx]
            if (
                len(raw_key) >= 2
                and raw_key[0] == raw_key[-1]
                and raw_key[0] in ("'", '"')
            ):
                raw_key = raw_key[1:-1]
            segments.append(("sub", raw_key))
            idx = close_idx + 1
        else:
            start = idx
            while idx < length and text[idx] not in (".", "["):
                idx += 1
            attr_part = text[start:idx]
            if attr_part:
                segments.append(("attr", attr_part))

    return explicit_tonic, segments


def _coerce_subscript_key(container, raw_key):
    if isinstance(container, (list, tuple)):
        try:
            return int(raw_key)
        except ValueError:
            return raw_key
    if isinstance(container, dict) and raw_key not in container:
        try:
            int_key = int(raw_key)
            if int_key in container:
                return int_key
        except ValueError:
            pass
    return raw_key


def _step_resolve(current, kind, key, root_tonic=None):
    if kind == "attr":
        if key.endswith("()"):
            method_name = key[:-2]
            if hasattr(current, method_name):
                attr = getattr(current, method_name)
                if callable(attr):
                    return attr()
            return _MISSING_ATTR
        if isinstance(current, dict) and key in current:
            return current[key]
        if hasattr(current, key):
            return getattr(current, key)
        if (
            current is root_tonic
            and key == "state"
            and hasattr(root_tonic, "_state_layers")
        ):
            prim, sec = root_tonic._state_layers.get(0, (None, None))
            return f"{prim}.{sec}" if sec else str(prim)
        return _MISSING_ATTR

    sub_key = _coerce_subscript_key(current, key)
    try:
        return current[sub_key]
    except (KeyError, IndexError, TypeError):
        return _MISSING_ATTR


def _check_catalyst_safety(ledger, target_tonic, expr):
    active_cat = ledger.context.get_catalyst()
    if active_cat is None:
        active_cat = ledger.get_catalyst("MainCatalyst")
    target_cat = getattr(target_tonic, "catalyst", None)
    if (
        target_cat is not None
        and active_cat is not None
        and target_cat is not active_cat
        and not getattr(target_tonic, "_tt_thread_safe", False)
    ):
        raise RuntimeError(
            f"Cross-catalyst access '{expr}' to tonic '{target_tonic.name}' "
            f"(on '{target_cat.name}') from '{active_cat.name}' is forbidden. "
            "Set _tt_thread_safe = True on thread-safe Tonics."
        )


def _resolve_root_tonic(ctx, explicit_tonic, expr):
    if explicit_tonic is not None:
        target = ctx.ledger.get_tonic_by_name(explicit_tonic)
        if target is None:
            target = ttStore.get_instance(explicit_tonic)
        if target is None:
            return None, explicit_tonic
        _check_catalyst_safety(ctx.ledger, target, expr)
        return target, explicit_tonic

    target = ctx.tonic
    if target is None:
        return None, "Unknown"
    _check_catalyst_safety(ctx.ledger, target, expr)
    return target, getattr(target, "name", "Unknown")


def _resolve_target_path(ctx, path_expr):
    explicit_tonic, segments = _parse_path_expr(path_expr)
    root_tonic, display_name = _resolve_root_tonic(ctx, explicit_tonic, path_expr)
    if root_tonic is None:
        return _MISSING_ATTR, display_name, explicit_tonic is not None

    current = root_tonic
    for kind, key in segments:
        current = _step_resolve(current, kind, key, root_tonic=root_tonic)
        if current is _MISSING_ATTR:
            return _MISSING_ATTR, display_name, False

    return current, display_name, False


def _apply_alter_param(ctx, path_expr, value):
    explicit_tonic, segments = _parse_path_expr(path_expr)
    root_tonic, display_name = _resolve_root_tonic(ctx, explicit_tonic, path_expr)
    if root_tonic is None:
        if explicit_tonic is not None:
            raise ValueError(
                f"Cannot alter '{path_expr}': tonic '{explicit_tonic}' not found."
            )
        raise ValueError(
            f"Cannot alter '{path_expr}': no matched tonic in scope. "
            "Use '@TonicName' syntax."
        )

    if not segments:
        raise ValueError(
            f"Cannot alter '{path_expr}': no target attribute or subscript specified."
        )

    current = root_tonic
    for kind, key in segments[:-1]:
        current = _step_resolve(current, kind, key, root_tonic=root_tonic)
        if current is _MISSING_ATTR:
            raise ValueError(
                f"Cannot alter '{path_expr}': intermediate target '{key}' not found "
                f"on '{display_name}'."
            )

    last_kind, last_key = segments[-1]
    if last_kind == "attr":
        if current is root_tonic and hasattr(root_tonic, "tt_test_alter"):
            root_tonic.tt_test_alter(last_key, value)
        else:
            setattr(current, last_key, value)
    else:
        sub_key = _coerce_subscript_key(current, last_key)
        current[sub_key] = value

    return display_name


class ttMatchContext:
    """
    Context object passed to check/dassert/callback functions during scenario evaluation.
    Also proxies attribute access to the matched Tonic for convenience.
    """

    def __init__(self, tonic, distiller, step, trace):
        self.tonic = tonic
        self.distiller = distiller
        self.ledger = distiller.ledger
        self.step = step
        self.trace = trace
        self.dlog = distiller.dlog

    def get_tonic(self, name):
        return self.ledger.get_tonic_by_name(name)

    def dassert(self, condition, message="dassert failed"):
        if not condition:
            raise AssertionError(message)
        return True

    def __getattr__(self, name):
        if self.tonic is not None and hasattr(self.tonic, name):
            return getattr(self.tonic, name)
        raise AttributeError(
            f"'ttMatchContext' (and tonic '{getattr(self.tonic, 'name', None)}') "
            f"has no attribute '{name}'"
        )


def _invoke_callable(fn, ctx):
    sig = inspect.signature(fn)
    param_count = len(sig.parameters)
    if param_count >= 2:
        return fn(ctx.tonic, ctx.dlog)
    if param_count == 1:
        return fn(ctx)
    return fn()


def _evaluate_single_condition(ctx, item):
    if callable(item):
        res = _invoke_callable(item, ctx)
        if isinstance(res, (tuple, list)):
            passed = all(res)
        else:
            passed = bool(res)
        fn_name = getattr(item, "__name__", "<lambda>")
        return passed, f"Condition '{fn_name}' returned False"

    if not isinstance(item, tuple) or len(item) not in (2, 3):
        raise ValueError(
            f"Invalid condition item in Distiller: {item!r}. "
            "Expected callable or 2/3-tuple."
        )

    if callable(item[0]):
        fn, custom_msg = item[0], item[1]
        res = _invoke_callable(fn, ctx)
        passed = all(res) if isinstance(res, (tuple, list)) else bool(res)
        return passed, str(custom_msg)

    path_expr = item[0]
    spec = item[1]
    custom_msg = item[2] if len(item) == 3 else None

    if (
        isinstance(spec, tuple)
        and len(spec) >= 2
        and isinstance(spec[0], str)
        and spec[0] in _CONDITION_OPS
    ):
        op_str = spec[0].strip()
        op_args = spec[1:]
    else:
        op_str = "=="
        op_args = (spec,)

    actual, t_name, missing_tonic = _resolve_target_path(ctx, path_expr)
    if actual is _MISSING_ATTR:
        if missing_tonic:
            return False, custom_msg or f"Tonic '{t_name}' not found for '{path_expr}'"
        return False, custom_msg or f"Target '{t_name}:{path_expr}' does not exist"

    try:
        passed = bool(_CONDITION_OPS[op_str](actual, *op_args))
    except TypeError:
        passed = False

    if not passed:
        args_str = ", ".join(repr(a) for a in op_args)
        label = path_expr if str(path_expr).startswith("@") else f"{t_name}.{path_expr}"
        detail = custom_msg or (
            f"Check '{label} {op_str} {args_str}' failed (actual: {actual!r})"
        )
        return False, detail

    return True, ""


def _evaluate_condition_spec(ctx, spec, is_assert=False):
    if spec is None:
        return True

    items = spec if isinstance(spec, list) else [spec]
    for item in items:
        passed, detail = _evaluate_single_condition(ctx, item)
        if not passed:
            if is_assert:
                raise AssertionError(detail)
            return False
    return True


def _match_time_condition(actual_val, expected_cond, tolerance=0.05):
    if actual_val is None:
        return False
    if callable(expected_cond):
        return bool(expected_cond(actual_val))
    if isinstance(expected_cond, (tuple, list)) and len(expected_cond) == 2:
        low, high = expected_cond
        if low is not None and actual_val < low:
            return False
        if high is not None and actual_val > high:
            return False
        return True
    if isinstance(expected_cond, (int, float)):
        return abs(actual_val - float(expected_cond)) <= tolerance
    return False


class _ExpectClause:
    """
    Represents a single atomic expectation clause within an AND-group.
    """

    def __init__(
        self,
        scenario,
        step=None,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        self.scenario = scenario
        self.step = step
        self.conditions = {}
        self.layer = layer
        self.satisfied = False
        self.satisfied_at_ts = None

        if hasattr(tonic, "name"):
            tonic = tonic.name
        self.last_matched_tonic_name = tonic

        if tonic is not None:
            self.conditions["tonic"] = tonic
        if on_state is not None:
            self.conditions["on_state"] = on_state
        if on_log_marker is not None:
            self.conditions["on_log_marker"] = on_log_marker
        if on_sparkle is not None:
            self.conditions["on_sparkle"] = on_sparkle
        if on_probe is not None:
            self.conditions["on_probe"] = on_probe
        if on_time is not None:
            self.conditions["on_time"] = on_time
        if on_step_duration is not None:
            self.conditions["on_step_duration"] = on_step_duration
        if on_sparkle_duration is not None:
            self.conditions["on_sparkle_duration"] = on_sparkle_duration
        if on_test is not None:
            self.conditions["on_test"] = on_test
        if check is not None:
            self.conditions["check"] = check

    def matches_single_event(self, trace):
        if not self.conditions:
            return False

        ledger = self.scenario.distiller.ledger
        trace_source = trace.get("source")
        t_type = trace.get("type")

        if "tonic" in self.conditions:
            if trace_source != self.conditions["tonic"]:
                return False

        if "on_state" in self.conditions:
            if t_type != "system" or trace.get("system") != "state_changed":
                return False

            if trace.get("layer", 0) != self.layer:
                return False

            prim, sec = trace.get("state", (None, None))
            state_str = f"{prim}.{sec}" if sec else str(prim)
            if state_str != self.conditions["on_state"]:
                return False

        if "on_log_marker" in self.conditions:
            if t_type != "log":
                return False

            if self.conditions["on_log_marker"] not in trace.get("markers", []):
                return False

        if "on_probe" in self.conditions:
            if t_type != "log":
                return False

            probes = trace.get("probes", {})
            for p_key, p_expected in self.conditions["on_probe"].items():
                if p_key not in probes:
                    return False
                actual_val = probes[p_key]
                if callable(p_expected):
                    if not p_expected(actual_val):
                        return False
                elif actual_val != p_expected:
                    return False

        if "on_sparkle" in self.conditions:
            expected_sp = self.conditions["on_sparkle"]

            if t_type in ("sparkle_end", "sparkle_packed"):
                if trace.get("sparkle") != expected_sp:
                    return False
            elif (
                "on_state" in self.conditions
                and t_type == "system"
                and trace.get("system") == "state_changed"
            ):
                if trace.get("trigger_sparkle") != expected_sp:
                    return False
            else:
                return False

        if "on_time" in self.conditions:
            ts = trace.get("timestamp", ttTime.now())
            if not _match_time_condition(ts, self.conditions["on_time"]):
                return False

        if "on_step_duration" in self.conditions:
            ts = trace.get("timestamp", ttTime.now())
            step_start_ts = (
                getattr(self.step, "step_start_timestamp", 0.0) if self.step else 0.0
            )
            elapsed = ts - step_start_ts
            if not _match_time_condition(elapsed, self.conditions["on_step_duration"]):
                return False

        if "on_sparkle_duration" in self.conditions:
            dur = trace.get("duration")
            if not _match_time_condition(dur, self.conditions["on_sparkle_duration"]):
                return False

        if "on_test" in self.conditions:
            test_fn = self.conditions["on_test"]
            target_name = self.conditions.get("tonic") or trace_source
            tonic_obj = ledger.get_tonic_by_name(target_name) if target_name else None
            if tonic_obj is None and "tonic" in self.conditions:
                return False
            if not bool(test_fn(tonic_obj, self.scenario.distiller.dlog)):
                return False

        if "check" in self.conditions:
            target_name = self.conditions.get("tonic") or trace_source
            tonic_obj = ledger.get_tonic_by_name(target_name) if target_name else None
            if tonic_obj is None and "tonic" in self.conditions:
                return False
            ctx = ttMatchContext(tonic_obj, self.scenario.distiller, self.step, trace)
            if not _evaluate_condition_spec(
                ctx, self.conditions["check"], is_assert=False
            ):
                return False

        self.last_matched_tonic_name = self.conditions.get("tonic") or trace_source
        return True

    def matches_trace(self, trace):
        if trace.get("type") == "sparkle_packed":
            if self.matches_single_event(trace):
                return True
            for event in trace.get("events", []):
                if self.matches_single_event(event):
                    return True
            return False

        return self.matches_single_event(trace)

    def describe(self):
        parts = []
        for k, v in self.conditions.items():
            if callable(v):
                parts.append(f"{k}=<func:{getattr(v, '__name__', 'lambda')}>")
            else:
                parts.append(f"{k}={repr(v)}")
        return ", ".join(parts)


class ttDistillerScenarioStep:
    """
    A declarative step or persistent trigger in a ttDistillerScenario.
    Supports full Disjunctive Normal Form (DNF) logic:
      expect(A).and_expect(B).or_expect(C).and_expect(D)
    """

    def __init__(
        self,
        name,
        scenario,
        is_trigger=False,
        once=False,
        max_triggers=None,
        timeout_sec=None,
    ):
        self.name = name
        self.scenario = scenario
        self.is_trigger = is_trigger
        self.timeout_sec = timeout_sec
        if max_triggers is not None:
            self.max_triggers = max_triggers
        elif once:
            self.max_triggers = 1
        else:
            self.max_triggers = None

        self.or_groups = []
        self.actions = {}
        self.matched = False
        self.trigger_count = 0
        self.last_matched_tonic_name = None

        self.start_trace_offset = 0
        self.matched_trace_offset = None
        self.step_start_timestamp = 0.0
        self.matched_timestamp = None
        self.winning_group_idx = None
        self.winning_group_desc = None

    @property
    def is_drain_step(self):
        if self.is_trigger:
            return False
        if not self.or_groups:
            return True
        return all(not c.conditions for group in self.or_groups for c in group)

    @property
    def conditions(self):
        if self.or_groups and self.or_groups[0]:
            return self.or_groups[0][0].conditions
        return {}

    def _create_clause(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        return _ExpectClause(
            scenario=self.scenario,
            step=self,
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )

    def expect(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        clause = self._create_clause(
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )
        if not self.or_groups:
            self.or_groups.append([clause])
        else:
            self.or_groups[-1].append(clause)
        return self

    def and_expect(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        return self.expect(
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )

    def or_expect(
        self,
        tonic=None,
        on_state=None,
        on_log_marker=None,
        on_sparkle=None,
        on_probe=None,
        on_time=None,
        on_step_duration=None,
        on_sparkle_duration=None,
        on_test=None,
        check=None,
        layer=0,
    ):
        clause = self._create_clause(
            tonic=tonic,
            on_state=on_state,
            on_log_marker=on_log_marker,
            on_sparkle=on_sparkle,
            on_probe=on_probe,
            on_time=on_time,
            on_step_duration=on_step_duration,
            on_sparkle_duration=on_sparkle_duration,
            on_test=on_test,
            check=check,
            layer=layer,
        )
        self.or_groups.append([clause])
        return self

    def on_match(
        self,
        trigger_sparkle=None,
        reply_from_placebo=None,
        alter_param=None,
        dlog=None,
        fast_forward_sec=None,
        call_func=None,
        callback=None,
        dassert=None,
        abort=False,
        yield_to_test=False,
    ):
        """Defines the assertions, actions, and flow control when the step/trigger matches."""
        if trigger_sparkle is not None:
            self.actions["trigger_sparkle"] = trigger_sparkle
        if reply_from_placebo is not None:
            self.actions["reply_from_placebo"] = reply_from_placebo
        if alter_param is not None:
            self.actions["alter_param"] = alter_param
        if dlog is not None:
            self.actions["dlog"] = dlog
        if fast_forward_sec is not None:
            self.actions["fast_forward_sec"] = fast_forward_sec
        if call_func is not None:
            self.actions["call_func"] = call_func
        if callback is not None:
            self.actions["callback"] = callback
        if dassert is not None:
            self.actions["dassert"] = dassert
        if abort:
            self.actions["abort"] = True
        if yield_to_test:
            self.actions["yield_to_test"] = True

        return self

    def end_step(self):
        return self.scenario

    def add_step(self, name, timeout_sec=None):
        return self.scenario.add_step(name, timeout_sec=timeout_sec)

    def add_trigger(self, name, once=False, max_triggers=None):
        return self.scenario.add_trigger(name, once=once, max_triggers=max_triggers)

    def execute(self, timeout_sec=5.0, step_timeout_sec=None, main_catalyst=None):
        return self.scenario.execute(
            timeout_sec=timeout_sec,
            step_timeout_sec=step_timeout_sec,
            main_catalyst=main_catalyst,
        )

    def reset_groups(self):
        for group in self.or_groups:
            for clause in group:
                clause.satisfied = False
                clause.satisfied_at_ts = None

    def evaluate(self, trace):
        if self.is_drain_step:
            return False

        ts = trace.get("timestamp", ttTime.now())

        for g_idx, group in enumerate(self.or_groups):
            newly_satisfied = False
            for clause in group:
                if not clause.satisfied and clause.matches_trace(trace):
                    clause.satisfied = True
                    clause.satisfied_at_ts = ts
                    newly_satisfied = True
                    self.last_matched_tonic_name = clause.last_matched_tonic_name

            if newly_satisfied and all(c.satisfied for c in group):
                self.winning_group_idx = g_idx
                self.winning_group_desc = " AND ".join(f"[{c.describe()}]" for c in group)
                self.matched_timestamp = ts
                return True

        return False

    def describe_conditions(self):
        if self.is_drain_step:
            return "[drain to completion]"
        group_strs = []
        for group in self.or_groups:
            and_str = " AND ".join(f"[{c.describe()}]" for c in group)
            if len(group) > 1 and len(self.or_groups) > 1:
                group_strs.append(f"({and_str})")
            else:
                group_strs.append(and_str)
        return " OR ".join(group_strs)

    def describe_pending(self):
        if self.is_drain_step:
            return "waiting=['[drain to completion]']"
        group_reports = []
        for group in self.or_groups:
            done = [f"[{c.describe()}]" for c in group if c.satisfied]
            waiting = [f"[{c.describe()}]" for c in group if not c.satisfied]
            group_reports.append(f"satisfied={done}, waiting={waiting}")
        return " | OR | ".join(group_reports)

    def to_status_dict(self):
        groups_detail = []
        for g_idx, group in enumerate(self.or_groups):
            clauses_info = [
                {
                    "description": c.describe(),
                    "satisfied": c.satisfied,
                    "satisfied_at_ts": c.satisfied_at_ts,
                }
                for c in group
            ]
            groups_detail.append({
                "group_index": g_idx,
                "all_satisfied": all(c.satisfied for c in group),
                "expression": " AND ".join(f"[{c.describe()}]" for c in group),
                "clauses": clauses_info,
            })

        return {
            "name": self.name,
            "type": "TRIGGER" if self.is_trigger else "STEP",
            "matched": self.matched,
            "trigger_count": (
                self.trigger_count if self.is_trigger else (1 if self.matched else 0)
            ),
            "expression": self.describe_conditions(),
            "winning_group_index": self.winning_group_idx,
            "winning_group": self.winning_group_desc,
            "matched_timestamp": self.matched_timestamp,
            "start_trace_index": self.start_trace_offset,
            "matched_trace_index": self.matched_trace_offset,
            "groups_detail": groups_detail,
        }


class ttDistillerScenario:
    """
    The main test orchestrator. Evaluates sequential steps, persistent triggers,
    per-step timeouts, and inline dasserts without catalyst sync barriers.
    """

    def __init__(self, name, distiller):
        self.name = name
        self.distiller = distiller
        self.steps = []
        self.triggers = []

        self._current_step_idx = 0
        start_offset = getattr(distiller, "_scenario_cursor", 0)
        self._trace_cursor = start_offset
        self._start_trace_idx = start_offset

        self._aborted = False
        self._yield_paused = False
        self._captured_assertion_error = None

        self._step_timer = None
        self._step_timed_out = False
        self._default_step_timeout_sec = None

    def add_step(self, name, timeout_sec=None):
        """
        Creates and appends a sequential test step to the scenario.
        Optional `timeout_sec` sets a dedicated real-time watchdog for this specific step.
        """
        step = ttDistillerScenarioStep(
            name,
            self,
            is_trigger=False,
            timeout_sec=timeout_sec,
        )
        self.steps.append(step)
        return step

    def add_trigger(self, name, once=False, max_triggers=None):
        """
        Creates a non-step background reactive rule (expect -> on_match)
        that remains active throughout the scenario without blocking step progression.
        """
        trigger = ttDistillerScenarioStep(
            name,
            self,
            is_trigger=True,
            once=once,
            max_triggers=max_triggers,
        )
        self.triggers.append(trigger)
        return trigger

    def _arm_step_timer(self, main_catalyst):
        if self._step_timer is not None:
            self._step_timer.cancel()
            self._step_timer = None

        if self._current_step_idx >= len(self.steps):
            return

        current_step = self.steps[self._current_step_idx]
        step_to = (
            current_step.timeout_sec
            if current_step.timeout_sec is not None
            else self._default_step_timeout_sec
        )
        if step_to is None or step_to <= 0:
            return

        watched_idx = self._current_step_idx

        def _on_step_timeout():
            with self.distiller._scenario_lock:
                if (
                    self._current_step_idx == watched_idx
                    and not self._aborted
                    and not self._yield_paused
                ):
                    self._step_timed_out = True
                    if main_catalyst:
                        main_catalyst.request_yield()

        self._step_timer = threading.Timer(step_to, _on_step_timeout)
        self._step_timer.daemon = True
        self._step_timer.start()

    @staticmethod
    def _normalize_action_list(item):
        if isinstance(item, list):
            return item
        return [item]

    def _resolve_step_tonic(self, step, matched_trace):
        ledger = self.distiller.ledger
        t_name = step.last_matched_tonic_name
        if not t_name and matched_trace:
            t_name = matched_trace.get("source")
        if t_name:
            return ledger.get_tonic_by_name(t_name)
        return None

    def _abort_with_error(self, step, exc, label):
        if step is not None:
            step.matched = False
        self._aborted = True
        self._captured_assertion_error = exc
        step_name = step.name if step is not None else self.name
        self.distiller.dlog(
            f"{label} in '{step_name}': {exc}",
            markers=["DASSERT_FAIL"],
            is_note=True,
        )

    def _execute_actions(self, step, main_catalyst=None, matched_trace=None):
        """Executes dassert checks, on_match actions, and abort/yield control."""
        kind_label = "Trigger" if step.is_trigger else "Step"
        cond_desc = step.winning_group_desc or step.describe_conditions()
        self.distiller.dlog(
            f"{kind_label} '{step.name}' matched on {cond_desc}",
            is_note=True,
        )

        tonic_obj = self._resolve_step_tonic(step, matched_trace)
        match_ctx = ttMatchContext(tonic_obj, self.distiller, step, matched_trace)

        ctx = self.distiller.ledger.context

        if "dlog" in step.actions:
            self.distiller.dlog(step.actions["dlog"], is_note=True)

        # 1. Evaluate dassert conditions first (stops test on failure!)
        if "dassert" in step.actions:
            try:
                _evaluate_condition_spec(
                    match_ctx, step.actions["dassert"], is_assert=True
                )
                self.distiller.dlog(
                    f"dassert passed in '{step.name}'",
                    is_note=True,
                )
            except (AssertionError, RuntimeError, ValueError) as exc:
                self._abort_with_error(step, exc, "DASSERT FAILED")
                return

        if "alter_param" in step.actions:
            with ctx.override_caller("Tester"):
                try:
                    for entry in self._normalize_action_list(step.actions["alter_param"]):
                        if not isinstance(entry, tuple) or len(entry) != 2:
                            raise ValueError(
                                f"Invalid alter_param entry: {entry!r}. "
                                "Expected 2-tuple (path_expr, value)."
                            )
                        path_expr, value = entry
                        target_name = _apply_alter_param(match_ctx, path_expr, value)
                        label = (
                            path_expr
                            if str(path_expr).startswith("@")
                            else f"{target_name}.{path_expr}"
                        )
                        self.distiller.dlog(
                            f"Action: Altered '{label}' to {repr(value)}",
                            is_note=True,
                        )
                except (AssertionError, RuntimeError, ValueError) as exc:
                    self._abort_with_error(step, exc, "ALTER_PARAM FAILED")
                    return


        if "trigger_sparkle" in step.actions:
            for target_name, method, args in self._normalize_action_list(
                step.actions["trigger_sparkle"]
            ):
                target_tonic = self.distiller.ledger.get_tonic_by_name(target_name)
                if target_tonic:
                    method_ref = getattr(target_tonic, method, None)
                    if method_ref:
                        args_str = f"({', '.join(repr(a) for a in args)})"
                        self.distiller.dlog(
                            f"Action: Triggered sparkle '{target_name}.{method}{args_str}'",
                            is_note=True,
                        )
                        with ctx.override_caller("Tester"):
                            method_ref(*args)
                    else:
                        self.distiller.dlog(
                            f"Action Failed: Method '{method}' not found on '{target_name}'",
                            is_note=True,
                        )

        if "reply_from_placebo" in step.actions:
            for placebo_name, parent_method, args in self._normalize_action_list(
                step.actions["reply_from_placebo"]
            ):
                placebo_tonic = self.distiller.ledger.get_tonic_by_name(placebo_name)
                if placebo_tonic and hasattr(placebo_tonic, "reply_to_base"):
                    args_str = f"({', '.join(repr(a) for a in args)})"
                    parent_name = getattr(
                        getattr(placebo_tonic, "_tt_parent", None), "name", "Base"
                    )
                    self.distiller.dlog(
                        f"Action: Placebo '{placebo_name}' replied "
                        f"'{parent_name}.{parent_method}{args_str}'",
                        is_note=True,
                    )
                    with ctx.override_caller(placebo_name):
                        placebo_tonic.reply_to_base(parent_method, *args)
                else:
                    self.distiller.dlog(
                        f"Action Failed: Placebo '{placebo_name}' could not reply '{parent_method}'",
                        is_note=True,
                    )

        for fn_key in ("call_func", "callback"):
            if fn_key in step.actions:
                func = step.actions[fn_key]
                if callable(func):
                    with ctx.override_caller("Tester"):
                        try:
                            _invoke_callable(func, match_ctx)
                            self.distiller.dlog(
                                f"Action: Executed {fn_key} '{getattr(func, '__name__', 'lambda')}'",
                                is_note=True,
                            )
                        except (AssertionError, RuntimeError, ValueError) as exc:
                            self._abort_with_error(step, exc, f"ERROR in {fn_key}")
                            return

        if "fast_forward_sec" in step.actions:
            ff_sec = step.actions["fast_forward_sec"]
            target_cat = main_catalyst or self.distiller.ledger.get_catalyst("MainCatalyst")

            def _do_queued_fast_forward(sec=ff_sec):
                ttTime.fast_forward(sec)
                self.distiller.dlog(
                    f"Action: Fast-forwarded time by {sec}s",
                    is_note=True,
                )

            if target_cat is not None and hasattr(target_cat, "queue_fast_forward"):
                target_cat.queue_fast_forward(_do_queued_fast_forward)
            else:
                _do_queued_fast_forward()

        if step.actions.get("abort"):
            self._aborted = True
            self.distiller.dlog(
                f"Action: Scenario aborted at '{step.name}'",
                is_note=True,
            )

        if step.actions.get("yield_to_test"):
            self._yield_paused = True
            self.distiller.dlog(
                f"Action: Scenario yielded to test at '{step.name}'",
                is_note=True,
            )

    def _check_drain_step(self, main_catalyst):
        steps_to_process = len(self.steps)
        if self._current_step_idx >= steps_to_process:
            return False

        current_step = self.steps[self._current_step_idx]
        if not current_step.is_drain_step:
            return False

        if main_catalyst and (
            main_catalyst._in_sparkle
            or main_catalyst._queue
            or main_catalyst._staging_follow_ups
            or getattr(main_catalyst, "_pending_fast_forwards", None)
        ):
            return False

        ledger = self.distiller.ledger
        active_main_tonics = [
            t
            for t in ledger.get_all_tonics()
            if getattr(t, "catalyst", None) is main_catalyst and t.life_cycle.is_in_use()
        ]

        if len(active_main_tonics) == 1:
            last_tonic = active_main_tonics[0]
            if ledger.base_map.get(last_tonic.id) is None:
                last_tonic.ttsc__finish()
                return False

        if not active_main_tonics:
            current_step.matched = True
            current_step.matched_timestamp = ttTime.now()
            current_step.winning_group_idx = 0
            current_step.winning_group_desc = "[drain to completion]"
            current_step.matched_trace_offset = (
                self.distiller.get_test_buffer_len() - self._start_trace_idx - 1
            )
            self._execute_actions(current_step, main_catalyst, matched_trace=None)
            self._current_step_idx += 1
            self._arm_step_timer(main_catalyst)
            return True

        return False

    def _signal_main_catalyst_stop(self, main_catalyst):
        if self._step_timer is not None:
            self._step_timer.cancel()
            self._step_timer = None

        while True:
            tr = self.distiller.get_test_trace(self._trace_cursor)
            if tr is None or tr.get("type") != "dlog":
                break
            self._trace_cursor += 1

        if main_catalyst:
            main_catalyst._scenario_complete_flag = True
            main_catalyst.request_yield()

    def on_sparkle_completed(self, main_catalyst):
        steps_to_process = len(self.steps)
        if (
            (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
            or self._aborted
        ):
            return

        while True:
            current_abs_idx = self._trace_cursor
            trace = self.distiller.get_test_trace(current_abs_idx)
            if trace is None:
                break
            self._trace_cursor += 1

            if trace.get("type") == "dlog":
                continue

            rel_idx = current_abs_idx - self._start_trace_idx

            for trig in self.triggers:
                if trig.max_triggers is not None and trig.trigger_count >= trig.max_triggers:
                    continue
                try:
                    trig_matched = trig.evaluate(trace)
                except (RuntimeError, ValueError) as exc:
                    self._abort_with_error(trig, exc, "EVALUATION ERROR")
                    self._signal_main_catalyst_stop(main_catalyst)
                    return

                if trig_matched:
                    trig.matched = True
                    trig.trigger_count += 1
                    trig.matched_trace_offset = rel_idx
                    self._execute_actions(trig, main_catalyst, matched_trace=trace)
                    trig.reset_groups()
                    if self._aborted or self._yield_paused:
                        self._signal_main_catalyst_stop(main_catalyst)
                        return

            if self._current_step_idx < steps_to_process:
                current_step = self.steps[self._current_step_idx]
                try:
                    step_matched = current_step.evaluate(trace)
                except (RuntimeError, ValueError) as exc:
                    self._abort_with_error(current_step, exc, "EVALUATION ERROR")
                    self._signal_main_catalyst_stop(main_catalyst)
                    return

                if step_matched:
                    current_step.matched = True
                    current_step.matched_trace_offset = rel_idx
                    self._execute_actions(current_step, main_catalyst, matched_trace=trace)
                    if self._aborted:
                        self._signal_main_catalyst_stop(main_catalyst)
                        return

                    self._current_step_idx += 1
                    if self._current_step_idx < steps_to_process:
                        next_rel = self.distiller.get_test_buffer_len() - self._start_trace_idx
                        self.steps[self._current_step_idx].start_trace_offset = next_rel
                        self.steps[self._current_step_idx].step_start_timestamp = trace.get(
                            "timestamp", ttTime.now()
                        )
                        self._arm_step_timer(main_catalyst)

                    if self._yield_paused:
                        self._signal_main_catalyst_stop(main_catalyst)
                        return

            if steps_to_process > 0 and self._current_step_idx >= steps_to_process:
                self._signal_main_catalyst_stop(main_catalyst)
                return

        if self._check_drain_step(main_catalyst):
            if (
                (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
                or self._aborted
                or self._yield_paused
            ):
                self._signal_main_catalyst_stop(main_catalyst)

    def _build_trace_result(self, success):
        raw_data = self.distiller.slice_test_buffer(self._start_trace_idx, self._trace_cursor)
        self._start_trace_idx = self._trace_cursor
        self.distiller._scenario_cursor = self._trace_cursor
        step_results = {s.name: s.matched for s in self.steps}
        step_results.update({t.name: t.matched for t in self.triggers})
        trigger_counts = {t.name: t.trigger_count for t in self.triggers}
        step_reports = [s.to_status_dict() for s in self.steps] + [
            t.to_status_dict() for t in self.triggers
        ]
        return ttDistillerTrace(
            raw_data,
            success=success,
            step_results=step_results,
            trigger_counts=trigger_counts,
            step_reports=step_reports,
            scenario_name=self.name,
        )

    def execute(
        self,
        timeout_sec=5.0,
        step_timeout_sec=None,
        main_catalyst=None,
        raise_on_assert=True,
    ):
        """
        Runs the scenario until completion, abort, yield_to_test, or timeout.
        - `timeout_sec`: Overall real-time safety timeout for the entire scenario run.
        - `step_timeout_sec`: Optional default real-time timeout per individual step
          (can also be overridden per step via `add_step("Name", timeout_sec=...)`).
        """
        if main_catalyst is None:
            main_catalyst = self.distiller.ledger.get_catalyst("MainCatalyst")

        if hasattr(self.distiller, "enable_test_buffer"):
            self.distiller.enable_test_buffer()

        if main_catalyst:
            main_catalyst._scenario_complete_flag = False
            main_catalyst._yield_requested = False

        self._yield_paused = False
        self._step_timed_out = False
        self._default_step_timeout_sec = step_timeout_sec

        steps_to_process = len(self.steps)
        if steps_to_process > 0 and self._current_step_idx == 0 and self._start_trace_idx == 0:
            self.steps[0].start_trace_offset = 0
            self.steps[0].step_start_timestamp = ttTime.now()

        with self.distiller._scenario_lock:
            self.distiller._active_scenario = self
            # 1. Check if already buffered traces satisfy current step(s)
            self.on_sparkle_completed(main_catalyst)
            early_done = (
                    (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
                    or self._aborted
                    or self._yield_paused
            )
            if early_done:
                if self._step_timer is not None:
                    self._step_timer.cancel()
                    self._step_timer = None
                self.distiller._active_scenario = None

        if early_done:
            if raise_on_assert and self._captured_assertion_error is not None:
                raise self._captured_assertion_error
            success = not self._aborted and (
                    self._yield_paused or self._current_step_idx >= steps_to_process
            )
            return self._build_trace_result(success=success)

        # 2. Overall scenario timeout timer + Per-step watchdog timer
        timed_out = False

        def _on_timeout():
            nonlocal timed_out
            timed_out = True
            if main_catalyst:
                main_catalyst.request_yield()

        timer = threading.Timer(timeout_sec, _on_timeout)
        timer.daemon = True
        timer.start()
        self._arm_step_timer(main_catalyst)

        try:
            ttTime.unfreeze()

            for cat in self.distiller.ledger.get_all_catalysts():
                if hasattr(cat, "start") and not getattr(cat, "_sparkling", False):
                    cat.start()
                if hasattr(cat, "wake"):
                    cat.wake()

            if main_catalyst:
                main_catalyst._scenario_complete_flag = False
                main_catalyst._yield_requested = False
                main_catalyst._sparkling = True
                main_catalyst._execution_loop()
        finally:
            timer.cancel()
            if self._step_timer is not None:
                self._step_timer.cancel()
                self._step_timer = None
            ttTime.freeze()
            with self.distiller._scenario_lock:
                if (
                        self._current_step_idx < steps_to_process
                        and not self._aborted
                        and not self._yield_paused
                        and not self._step_timed_out
                ):
                    self.on_sparkle_completed(main_catalyst)
                self.distiller._active_scenario = None

        if raise_on_assert and self._captured_assertion_error is not None:
            raise self._captured_assertion_error

        if self._yield_paused:
            return self._build_trace_result(success=True)

        success = (
            (steps_to_process > 0 and self._current_step_idx >= steps_to_process)
            and not timed_out
            and not self._step_timed_out
            and not self._aborted
        )

        if not success and not self._aborted and self._current_step_idx < steps_to_process:
            pending_step = self.steps[self._current_step_idx]
            if self._step_timed_out:
                eff_to = (
                    pending_step.timeout_sec
                    if pending_step.timeout_sec is not None
                    else self._default_step_timeout_sec
                )
                label = f"STEP TIMEOUT ({eff_to}s)"
            else:
                label = f"SCENARIO TIMEOUT ({timeout_sec}s)"

            self.distiller.dlog(
                f"{label} in '{self.name}' at Step "
                f"{self._current_step_idx + 1}/{steps_to_process} '{pending_step.name}': "
                f"{pending_step.describe_pending()}",
                is_note=True,
            )
            self._trace_cursor = self.distiller.get_test_buffer_len()

        return self._build_trace_result(success=success)
