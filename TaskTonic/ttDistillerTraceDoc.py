# ttDistillerTraceDoc.py
from datetime import datetime
import html
import re
from .ttLedger import ttTime


class ttDistillerTraceDoc:
    """
    Fluent Markdown, Mermaid & Screen-Log document generator for one or more ttDistillerTrace objects.
    Assembles rich test reports, storyboard summaries, sequence diagrams with embedded test steps,
    state diagrams, state sequences, state timelines, probe tables, and formatted screen logs.
    """

    # Known TaskTonic Sparkle method prefixes (longest first to avoid partial matches)
    _SPARKLE_PREFIXES = (
        "_ttss",
        "_tts",
        "ttsc",
        "ttse",
        "tts",
        "ttqt",
        "tttk",
        "scoop",
    )

    # Prefix color palette matching VS Code / terminal trace themes
    _HTML_COLORS = {
        "BLUE": "#569cd6",
        "DIM": "#858585",
        "RESET": "#d4d4d4",
        "GREEN": "#6a9955",
        "CYAN": "#4ec9b0",
        "ORANGE": "#ce9178",
        "RED": "#f44747",
    }

    # Theme-safe translucent fills for multi-layer boxes (no spaces inside rgba())
    _LAYER_BOX_COLORS = (
        "rgba(86,156,214,0.12)",
        "rgba(176,120,220,0.12)",
        "rgba(106,153,85,0.12)",
        "rgba(206,145,120,0.12)",
    )

    # Theme-safe translucent fills for sequenceDiagram rect highlight blocks
    _SUBSTATE_RECT_COLOR = "rgba(78, 201, 176, 0.14)"
    _STEP_RECT_COLOR = "rgba(86, 156, 214, 0.14)"

    # Unicode replacements avoid Mermaid's internal encodeEntities() placeholders
    _MERMAID_SEQ_TRANS = str.maketrans({
        "#": "\uFF03",
        ";": "\u037E",
        "<": "\u2039",
        ">": "\u203A",
        '"': "'",
        "\r": "",
        "\n": "<br/>",
    })

    _MERMAID_STATE_TRANS = str.maketrans({
        "#": "\uFF03",
        ";": "\u037E",
        ":": "\uFF1A",
        "<": "\u2039",
        ">": "\u203A",
        "\r": "",
        "\n": " ",
    })

    _MERMAID_GANTT_TRANS = str.maketrans({
        "#": "\uFF03",
        ";": "\u037E",
        ":": "\uFF1A",
        ",": "\uFF0C",
        '"': "'",
        "\r": "",
        "\n": " ",
    })

    _MERMAID_QUOTED_TRANS = str.maketrans({
        '"': "'",
        "\r": "",
        "\n": " ",
    })

    def __init__(self, trace=None, title=None):
        self.trace = trace
        self.sections = []
        if title:
            self.add_header(title, level=1)

    def use_trace(self, trace):
        self.trace = trace
        return self

    def _resolve_trace(self, trace=None):
        active = trace if trace is not None else self.trace
        if active is None:
            raise ValueError("No ttDistillerTrace bound to ttDistillerTraceDoc.")
        return active

    @classmethod
    def _sanitize_mermaid_sequence(cls, text):
        """Escapes characters that break or truncate Mermaid sequenceDiagram text."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        text_str = text_str.replace("->", "\u2192").replace("<-", "\u2190")
        sanitized = text_str.translate(cls._MERMAID_SEQ_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _sanitize_mermaid_state_label(cls, text):
        """Escapes characters that break Mermaid stateDiagram-v2 transition labels."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        text_str = text_str.replace("->", "\u2192").replace("<-", "\u2190")
        sanitized = text_str.translate(cls._MERMAID_STATE_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _sanitize_mermaid_gantt(cls, text):
        """Escapes characters that break Mermaid gantt section or task labels."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        text_str = text_str.replace("->", "\u2192").replace("<-", "\u2190")
        sanitized = text_str.translate(cls._MERMAID_GANTT_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _sanitize_mermaid_quoted(cls, text):
        """Sanitizes text placed inside double-quoted Mermaid strings."""
        if text is None:
            return ""
        text_str = str(text)
        if not text_str:
            return ""
        sanitized = text_str.translate(cls._MERMAID_QUOTED_TRANS)
        return sanitized.replace("%%", "% %")

    @classmethod
    def _make_mermaid_id(cls, raw):
        """Builds a clean Mermaid identifier from an arbitrary state or layer name."""
        cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(raw))
        if not cleaned or cleaned[0].isdigit():
            return f"s_{cleaned}"
        return cleaned

    @classmethod
    def _extract_handler_state_part(cls, raw_name):
        """Extracts the bound state suffix from a raw Sparkle method name, or '' if generic."""
        if not raw_name or "__" not in raw_name:
            return ""
        left, _ = raw_name.split("__", 1)
        for prefix in cls._SPARKLE_PREFIXES:
            if left.startswith(prefix + "_") and left != prefix:
                return left[len(prefix) + 1:]
        return ""

    @classmethod
    def _is_substate_handler(cls, raw_name, prim, sec, layer=0):
        """Returns True only when raw_name explicitly binds to the given (prim, sec) sub-state."""
        if not prim or not sec:
            return False
        state_part = cls._extract_handler_state_part(raw_name)
        if not state_part:
            return False
        expected = f"{prim}_{sec}"
        if state_part == expected:
            return True
        if layer > 0 and state_part in (f"L{layer}_{expected}", f"l{layer}_{expected}"):
            return True
        return False

    @classmethod
    def _state_part_matches_state(cls, state_part, prim, sec, layer):
        """Returns True if state_part corresponds to the given (prim, sec) on layer."""
        if not state_part or prim is None:
            return False
        candidates = {prim}
        if layer > 0:
            candidates.add(f"L{layer}_{prim}")
            candidates.add(f"l{layer}_{prim}")
        if sec is not None:
            candidates.add(f"{prim}_{sec}")
            if layer > 0:
                candidates.add(f"L{layer}_{prim}_{sec}")
                candidates.add(f"l{layer}_{prim}_{sec}")
        return state_part in candidates

    @classmethod
    def _format_transition_trigger(
            cls,
            raw_trigger,
            from_prim,
            from_sec,
            to_prim,
            to_sec,
            layer,
            substate_lookup,
    ):
        """Formats a trigger Sparkle, prefixing [state]. when triggered cross-layer."""
        base_label = cls._display_sparkle_name(raw_trigger)
        state_part = cls._extract_handler_state_part(raw_trigger)
        if not state_part:
            return base_label
        if cls._state_part_matches_state(state_part, from_prim, from_sec, layer):
            return base_label
        if cls._state_part_matches_state(state_part, to_prim, to_sec, layer):
            return base_label
        display_state = substate_lookup.get(state_part, state_part)
        return f"[{display_state}].{base_label}"

    @classmethod
    def _format_duration_short(cls, seconds):
        """Formats an elapsed duration compactly (e.g. 250ms, 2.0s, 1m5.5s)."""
        if seconds >= 60.0:
            minutes, secs = divmod(seconds, 60.0)
            return f"{int(minutes)}m{secs:.1f}s"
        if seconds >= 1.0:
            return f"{seconds:.1f}s"
        ms = int(round(seconds * 1000.0))
        return f"{ms}ms"

    @classmethod
    def _format_hhmmss_ms(cls, seconds):
        """Formats relative seconds as HH:mm:ss.SSS for Mermaid gantt charts."""
        total_ms = max(0, int(round(seconds * 1000.0)))
        hours, rem_ms = divmod(total_ms, 3600000)
        minutes, rem_ms = divmod(rem_ms, 60000)
        secs, ms = divmod(rem_ms, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"

    @classmethod
    def _choose_gantt_axis(cls, total_span_sec):
        """Selects an uncluttered axisFormat and optional tickInterval for a gantt chart."""
        if total_span_sec < 2.0:
            return "%S.%L", None
        if total_span_sec < 120.0:
            candidates = (1, 2, 3, 5, 10, 15, 20, 30)
            chosen = candidates[-1]
            for step in candidates:
                if total_span_sec / step <= 5.5:
                    chosen = step
                    break
            return "%M:%S", f"{chosen}second"
        candidates = (1, 2, 5, 10, 15, 30, 60)
        chosen = candidates[-1]
        for step in candidates:
            if (total_span_sec / 60.0) / step <= 5.5:
                chosen = step
                break
        return "%H:%M:%S", f"{chosen}minute"

    @classmethod
    def _resolve_layers_arg(cls, layers=None, layer=None):
        """Normalizes layers/layer arguments into a list of layer indices or None."""
        if layer is not None:
            return [layer]
        if isinstance(layers, int):
            return [layers]
        if layers is not None:
            return list(layers)
        return None

    @classmethod
    def _extract_state_transitions(cls, trace_obj, tonic_name, layers=None):
        """Extracts normalized state transitions and relative trace timing for one Tonic."""
        layer_filter = set(layers) if layers is not None else None
        active_raw_sparkle = "init"
        current_raw_sparkle = "init"
        sparkle_by_tag = {}
        pending_layer_triggers = {}
        known_substates = set()
        raw_transitions = []
        first_ts = None
        last_ts = None

        for event in trace_obj._iter_unpacked_events():
            ev_ts = event.get("timestamp")
            if isinstance(ev_ts, (int, float)):
                if first_ts is None:
                    first_ts = ev_ts
                last_ts = ev_ts

            if event.get("source") != tonic_name:
                continue

            t_type = event.get("type")
            if t_type in ("sparkle_start", "sparkle_packed"):
                raw_sp = event.get("sparkle", "sparkle")
                current_raw_sparkle = raw_sp
                tag = event.get("log_tag")
                if tag is not None:
                    sparkle_by_tag[tag] = raw_sp
                sp = cls._display_sparkle_name(raw_sp)
                if sp not in ("ttse__on_exit", "ttse__on_enter"):
                    active_raw_sparkle = raw_sp

            elif t_type == "system" and event.get("system") == "commit_state_transitions":
                for tr_layer in (event.get("transitions") or {}).keys():
                    pending_layer_triggers[tr_layer] = current_raw_sparkle

            elif t_type == "system" and event.get("system") == "state_changed":
                layer = event.get("layer", 0)
                prim, sec = event.get("state", (None, None))
                if prim is not None and sec is not None:
                    known_substates.add((prim, sec))

                pending_sp = pending_layer_triggers.pop(layer, None)
                if layer_filter is not None and layer not in layer_filter:
                    continue

                tag = event.get("log_tag")
                tag_sp = sparkle_by_tag.get(tag) if tag is not None else None
                ev_sp = event.get("trigger_sparkle")

                if ev_sp:
                    ev_base = cls._display_sparkle_name(ev_sp)
                    if cls._extract_handler_state_part(ev_sp):
                        raw_trigger = ev_sp
                    elif tag_sp and cls._display_sparkle_name(tag_sp) == ev_base:
                        raw_trigger = tag_sp
                    elif pending_sp and cls._display_sparkle_name(pending_sp) == ev_base:
                        raw_trigger = pending_sp
                    else:
                        raw_trigger = ev_sp
                elif tag_sp:
                    raw_trigger = tag_sp
                elif pending_sp:
                    raw_trigger = pending_sp
                else:
                    raw_trigger = active_raw_sparkle

                ts_val = ev_ts if isinstance(ev_ts, (int, float)) else (last_ts or 0.0)
                raw_transitions.append({
                    "layer": layer,
                    "prim": prim,
                    "sec": sec,
                    "raw_trigger": raw_trigger,
                    "ts": ts_val,
                })

        if first_ts is None or first_ts < 315360000:
            base_ts = 0.0
        else:
            base_ts = first_ts

        substate_lookup = {f"{p}_{s}": f"{p}.{s}" for p, s in known_substates}
        cur_state_by_layer = {}

        for item in raw_transitions:
            layer = item["layer"]
            from_prim, from_sec = cur_state_by_layer.get(layer, (None, None))
            to_prim, to_sec = item["prim"], item["sec"]
            item["rel_ts"] = max(0.0, item["ts"] - base_ts)
            item["trigger"] = cls._format_transition_trigger(
                item["raw_trigger"],
                from_prim,
                from_sec,
                to_prim,
                to_sec,
                layer,
                substate_lookup,
            )
            cur_state_by_layer[layer] = (to_prim, to_sec)

        trace_end_rel = max(0.0, (last_ts - base_ts)) if last_ts is not None else 0.0
        return raw_transitions, trace_end_rel

    def add_header(self, text, level=2):
        hashes = "#" * max(1, min(6, int(level)))
        self.sections.append(f"{hashes} {text}\n")
        return self

    def add_text(self, text):
        self.sections.append(f"{text}\n")
        return self

    def add_list(self, items, ordered=False):
        lines = []
        for idx, item in enumerate(items, start=1):
            prefix = f"{idx}." if ordered else "-"
            lines.append(f"{prefix} {item}")
        self.sections.append("\n".join(lines) + "\n")
        return self

    def add_step_summary_table(self, title="Scenario Step & Trigger Analysis", trace=None):
        if title:
            self.add_header(title, level=3)

        base_trace = self._resolve_trace(trace)
        statuses = base_trace.get_step_statuses()
        if not statuses:
            self.add_text("_No steps or triggers recorded._")
            return self

        lines = [
            "| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |",
            "| :--- | :--- | :---: | :---: | :--- |",
        ]
        for st in statuses:
            badge = "PASS" if st["matched"] else "FAIL"
            win = st["winning_group"] or st["expression"]
            phase_label = "Trigger" if st["type"] == "TRIGGER" else "Step"
            lines.append(
                f"| `{phase_label}` | **{st['name']}** | `{badge}` | "
                f"{st['trigger_count']} | `{win}` |"
            )
        self.sections.append("\n".join(lines) + "\n")
        return self

    def add_probe_table(self, *probe_names, tonic_name=None, title="Recorded Probes", trace=None):
        if title:
            self.add_header(title, level=3)

        base_trace = self._resolve_trace(trace)
        rows = []
        for p_name in probe_names:
            for ts, val in base_trace.get_probes(p_name, tonic_name=tonic_name):
                rows.append((ts, p_name, val))

        rows.sort(key=lambda r: r[0])
        if not rows:
            self.add_text("_No matching probes recorded._")
            return self

        lines = [
            "| Timestamp (s) | Probe | Value |",
            "| :--- | :--- | :--- |",
        ]
        for ts, p_name, val in rows:
            lines.append(f"| `{ts:.3f}` | `{p_name}` | `{repr(val)}` |")
        self.sections.append("\n".join(lines) + "\n")
        return self

    def add_screen_log(
            self,
            title="Complete Execution Trace Log",
            colored=True,
            font_size=8,
            trace=None,
    ):
        """Adds a formatted screen trace log block to the document."""
        if title:
            self.add_header(title, level=3)

        base_trace = self._resolve_trace(trace)
        log_block = self.format_screen_log(
            base_trace,
            colored=colored,
            font_size=font_size,
        )
        if not colored:
            self.sections.append(f"```text\n{log_block}\n```\n")
        else:
            self.sections.append(log_block + "\n")
        return self

    @classmethod
    def format_screen_log(cls, trace_obj, colored=False, font_size=8):
        entries = []
        for t in trace_obj._traces:
            cls._format_trace_entry(t, entries)

        if not colored:
            return "\n".join(text for _, text in entries)

        html_lines = [
            f'<pre style="background-color: #1e1e1e; color: #d4d4d4; padding: 12px; '
            f'border-radius: 6px; font-family: Consolas, monospace; '
            f'font-size: {font_size}px; line-height: 1.35; overflow-x: auto;">'
        ]
        for color_key, text in entries:
            hex_color = cls._HTML_COLORS.get(color_key, "#d4d4d4")
            escaped = html.escape(text)
            if "!!]" in escaped and color_key == "DIM":
                escaped = escaped.replace(
                    "[in ",
                    f'<span style="color: {cls._HTML_COLORS["RED"]}; font-weight: bold;">[in ',
                ).replace("!!]", "!!]</span>")
            html_lines.append(f'<span style="color: {hex_color};">{escaped}</span>')
        html_lines.append("</pre>")
        return "\n".join(html_lines)

    @classmethod
    def _format_time(cls, ts):
        if ts < 315360000:
            hours, remainder = divmod(ts, 3600)
            minutes, seconds = divmod(remainder, 60)
            milliseconds = int((ts % 1) * 1000)
            return f"{int(hours):02d}:{int(minutes):02d}:{int(seconds):02d}.{milliseconds:03d}"
        return datetime.fromtimestamp(ts).strftime("%H:%M:%S.%f")[:-3]

    @classmethod
    def _display_sparkle_name(cls, name):
        display_name = name
        if "__" in display_name:
            left, right = display_name.split("__", 1)
            for prefix in cls._SPARKLE_PREFIXES:
                if left.startswith(prefix + "_") and left != prefix:
                    return f"{prefix}__{right}"
        return display_name

    @classmethod
    def _format_states(cls, states_dict):
        if not states_dict or 0 not in states_dict:
            return ""
        prim, sec = states_dict[0]
        if not prim:
            return ""
        return f"[{prim}.{sec}]" if sec else f"[{prim}]"

    @classmethod
    def _resolve_state_str(cls, t):
        if "state_label" in t:
            return t["state_label"] or ""
        return cls._format_states(t.get("states", {}))

    @classmethod
    def _build_prefix(cls, ty, ts_val, tag_val, id_val):
        ts = cls._format_time(ts_val)
        tag = str(tag_val).zfill(4) if tag_val is not None else "----"
        if isinstance(id_val, int):
            tid = str(id_val).zfill(2)
        elif id_val is None:
            tid = "??"
        else:
            tid = "--"
        return f"{ty} [{ts}-{tag}] {tid} - "

    @classmethod
    def _append_padded(cls, entries, color_key, prefix, main_text, info_dict=None):
        if info_dict:
            padding = max(1, 55 - len(main_text))
            main_text = f"{main_text}{'.' * padding} {info_dict}"
        entries.append((color_key, f"{prefix}{main_text}"))

    @classmethod
    def _format_trace_entry(cls, t, entries, ty_override=None):
        t_type = t.get("type")
        ts = t.get("timestamp", ttTime.now())

        if t_type == "lifecycle":
            entity = str(t.get("entity", "")).lower()
            action = str(t.get("action", "")).lower()
            name = t.get("name", "Unknown")
            t_id = t.get("id")

            if entity == "tonic" and action == "register":
                real_type = t.get("class_type", "ttTonic")
                cat_name = t.get("catalyst", "Unknown")
                prefix = cls._build_prefix("FL", ts, None, t_id)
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
                cls._append_padded(entries, "BLUE", prefix, main_text, info_dict)

            elif entity == "tonic" and action == "unregister":
                prefix = cls._build_prefix("FL", ts, None, t_id)
                main_text = f"{name} (DESTROYED)"
                info_dict = {"lifecycle": {"phase": "destruction", "id": t_id, "name": name}}
                cls._append_padded(entries, "BLUE", prefix, main_text, info_dict)

            elif entity == "catalyst":
                prefix = cls._build_prefix("FC", ts, None, t_id)
                mode = t.get("mode", "Unknown")
                if action == "start":
                    main_text = f"{name} (STARTED: Catalyst [{mode}])"
                elif action == "unregister":
                    main_text = f"{name} (STOPPED: Catalyst)"
                else:
                    main_text = f"{name} ({action.upper()}: Catalyst)"
                info_dict = {"lifecycle": {"phase": action, "name": name, "mode": mode}}
                cls._append_padded(entries, "BLUE", prefix, main_text, info_dict)

            elif entity == "app":
                ts_str = cls._format_time(ts)
                if action in ("start", "start_test"):
                    entries.append(("BLUE", "=" * 60))
                    entries.append(("BLUE", f"=== Scenario Started: '{name}' at {ts_str} ==="))
                    entries.append(("BLUE", "=" * 60))
                elif action == "finish":
                    dur = t.get("duration_sec", 0)
                    entries.append(("BLUE", "-" * 60))
                    entries.append((
                        "BLUE",
                        f"FA [{ts_str}-----] -- - Logging finished. App duration: {dur:.3f}s",
                    ))
                    entries.append(("BLUE", "=" * 60))

        elif t_type == "sparkle_queued":
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            caller = t.get("caller", "System")
            sparkle = cls._display_sparkle_name(t.get("sparkle", "Unknown"))
            t_id = t.get("id")
            prefix = cls._build_prefix("SC", ts, log_tag, t_id)
            state_str = cls._resolve_state_str(t)
            main_text = f"{t_name}{state_str} <--- {sparkle} (from: {caller})"
            cls._append_padded(entries, "DIM", prefix, main_text)

        elif t_type in ("sparkle_start", "sparkle_end") or ty_override in ("SS", "SE", "SP"):
            ty = ty_override or ("SS" if t_type == "sparkle_start" else "SE")
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            sparkle = cls._display_sparkle_name(t.get("sparkle", "Unknown"))
            t_id = t.get("id")
            color_key = "RESET" if ty == "SP" else "DIM"
            prefix = cls._build_prefix(ty, ts, log_tag, t_id)
            state_str = cls._resolve_state_str(t)

            if ty in ("SS", "SP"):
                main_text = f"{t_name}{state_str}.{sparkle}()"
                info_dict = {}
                if t.get("args"):
                    info_dict["args"] = t.get("args")
                if t.get("kwargs"):
                    info_dict["kwargs"] = t.get("kwargs")
                cls._append_padded(entries, color_key, prefix, main_text, info_dict or None)
            else:
                dur = t.get("duration", 0.0)
                dur_str = f"[in {dur:.3f}s!!]" if dur > 0.3 else f"[in {dur:.3f}s]"
                main_text = f"{t_name}{state_str}.{sparkle} {dur_str}"
                cls._append_padded(entries, color_key, prefix, main_text)

        elif t_type == "sparkle_packed":
            cls._format_trace_entry(t, entries, ty_override="SP")
            for event in t.get("events", []):
                cls._format_trace_entry(event, entries)
            cls._format_trace_entry(t, entries, ty_override="SE")

        elif t_type == "system":
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            t_id = t.get("id")
            prefix = cls._build_prefix("FS", ts, log_tag, t_id)
            sys_action = t.get("system", "")

            if sys_action == "commit_state_transitions":
                main_text = f"{t_name} -> COMMIT PENDING"
                info_dict = {"transitions": t.get("transitions", {})}
                cls._append_padded(entries, "GREEN", prefix, main_text, info_dict)
            elif sys_action == "state_changed":
                prim, sec = t.get("state", (None, None))
                state_str = f"{prim}.{sec}" if sec else str(prim)
                layer = t.get("layer", 0)
                layer_str = f" (layer {layer})" if layer > 0 else ""
                main_text = f"{t_name} -> TO STATE [{state_str}]{layer_str}"
                cls._append_padded(entries, "GREEN", prefix, main_text)
            else:
                main_text = f"{t_name} -> {sys_action}"
                cls._append_padded(entries, "GREEN", prefix, main_text)

        elif t_type == "log":
            t_name = t.get("source", "Unknown")
            log_tag = t.get("log_tag")
            t_id = t.get("id")
            prefix = cls._build_prefix("SL", ts, log_tag, t_id)
            msg = str(t.get("message", ""))
            markers = t.get("markers", [])
            probes = t.get("probes", {})

            if "STATE" in markers and "TO STATE:" in msg:
                state_val = msg.split("TO STATE:")[1].strip().replace("_", ".")
                fs_prefix = cls._build_prefix("FS", ts, log_tag, t_id)
                cls._append_padded(
                    entries,
                    "GREEN",
                    fs_prefix,
                    f"{t_name} -> TO STATE [{state_val}]",
                )
                return

            if msg == "None":
                msg = ""

            probe_str = f"| probes: {probes}" if probes else ""
            marker_str = f" {markers}" if markers else ""
            content = f"{msg}{marker_str} {probe_str}".strip()
            if content.startswith("| "):
                content = content[2:]
            if content:
                content = content.replace("\n", "\n" + " " * 28)
                entries.append(("CYAN", f"{prefix}{content}"))

        elif t_type == "dlog":
            source = t.get("source", "Tester")
            dlog_type = t.get("dlog_type", "DL")
            msg = str(t.get("message", ""))
            markers = t.get("markers", [])
            probes = t.get("probes", {})
            prefix = cls._build_prefix(dlog_type, ts, None, None)

            extras = ""
            if probes:
                extras += f" | probes: {probes}"
            if markers:
                extras += f" {markers}"

            msg_lines = msg.split("\n")
            entries.append(("ORANGE", f"{prefix}{source} - {msg_lines[0]}{extras}"))
            indent = " " * (28 + len(source) + 3)
            for l_str in msg_lines[1:]:
                entries.append(("ORANGE", f"{indent}{l_str}"))

    def add_sequence_diagram(
            self,
            title="Sparkle & State Sequence Diagram",
            tonics=None,
            tonic_order=None,
            include_states=True,
            include_logs=True,
            include_probes=False,
            include_steps=True,
            include_system_sparkles=False,
            trace=None,
    ):
        """Adds a Sparkle & State sequence diagram with optional participant ordering."""
        if title:
            self.add_header(title, level=3)
        base_trace = self._resolve_trace(trace)
        target_trace = base_trace.for_tonics(*tonics) if tonics else base_trace
        mermaid_block = self.format_mermaid_sequence(
            target_trace,
            tonics=tonics,
            tonic_order=tonic_order,
            include_states=include_states,
            include_logs=include_logs,
            include_probes=include_probes,
            include_steps=include_steps,
            include_system_sparkles=include_system_sparkles,
            step_reports=base_trace._step_reports,
        )
        self.sections.append(mermaid_block + "\n")
        return self

    def add_state_diagram(
            self,
            tonic_name,
            layers=None,
            layer=None,
            separate_layers=False,
            title=None,
            label_mode="count",
            max_numbers=6,
            trace=None,
    ):
        """Adds a deduplicated stateDiagram-v2 with composite sub-state and multi-layer blocks."""
        resolved_layers = self._resolve_layers_arg(layers=layers, layer=layer)
        if title is None:
            if resolved_layers is not None and len(resolved_layers) == 1:
                header = f"State Machine Flow: `{tonic_name}` (Layer {resolved_layers[0]})"
            else:
                header = f"State Machine Flow: `{tonic_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)

        base_trace = self._resolve_trace(trace)
        diagram = self.format_mermaid_states(
            base_trace,
            tonic_name,
            layers=resolved_layers,
            separate_layers=separate_layers,
            label_mode=label_mode,
            max_numbers=max_numbers,
        )
        self.sections.append(diagram + "\n")
        return self

    def add_state_sequence(
            self,
            tonic_name,
            layers=None,
            separate_layers=False,
            numbered=False,
            title=None,
            trace=None,
    ):
        """Adds a chronological state sequence diagram with timestamps and sub-state blocks."""
        resolved_layers = self._resolve_layers_arg(layers=layers)
        if title is None:
            header = f"State Sequence: `{tonic_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)

        base_trace = self._resolve_trace(trace)
        diagram = self.format_mermaid_state_sequence(
            base_trace,
            tonic_name,
            layers=resolved_layers,
            separate_layers=separate_layers,
            numbered=numbered,
        )
        self.sections.append(diagram + "\n")
        return self

    def add_state_timeline(
            self,
            tonic_name,
            layers=None,
            title=None,
            fallback_to_sequence=False,
            numbered=False,
            trace=None,
    ):
        """Adds a non-overlapping Gantt state timeline across one or more layers."""
        resolved_layers = self._resolve_layers_arg(layers=layers)
        if title is None:
            header = f"State Timeline: `{tonic_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)

        base_trace = self._resolve_trace(trace)
        diagram = self.format_mermaid_state_timeline(
            base_trace,
            tonic_name,
            layers=resolved_layers,
            fallback_to_sequence=fallback_to_sequence,
            numbered=numbered,
        )
        self.sections.append(diagram + "\n")
        return self

    def add_probe_chart(self, probe_name, tonic_name=None, title=None, trace=None):
        if title is None:
            header = f"Probe Timeline: `{probe_name}`"
        else:
            header = title
        if header:
            self.add_header(header, level=3)
        base_trace = self._resolve_trace(trace)
        self.sections.append(
            self.format_mermaid_timeline(base_trace, probe_name, tonic_name=tonic_name) + "\n"
        )
        return self

    @classmethod
    def format_mermaid_sequence(
            cls,
            trace_obj,
            tonics=None,
            tonic_order=None,
            include_states=True,
            include_logs=True,
            include_probes=False,
            include_steps=True,
            include_system_sparkles=False,
            step_reports=None,
    ):
        """Formats a Sparkle & State sequenceDiagram with configurable participant ordering."""
        body_lines = []
        queued_callers = {}
        appeared_order = []
        appeared_set = set()

        def _note_participant(name):
            if name and name not in appeared_set:
                appeared_set.add(name)
                appeared_order.append(name)

        step_markers_map = {}
        if include_steps and step_reports:
            for rep in step_reports:
                m_idx = rep.get("matched_trace_index")
                if m_idx is not None:
                    step_markers_map.setdefault(m_idx, []).append(rep["name"])

        for idx, event in enumerate(trace_obj._iter_unpacked_events()):
            t_type = event.get("type")
            src = event.get("source")

            if t_type == "sparkle_queued":
                tag = event.get("log_tag")
                if tag is not None:
                    queued_callers[tag] = event.get("caller", "System")

            elif t_type in ("sparkle_start", "sparkle_packed"):
                sp = cls._display_sparkle_name(event.get("sparkle", ""))
                if include_system_sparkles or not sp.startswith("_ttss__"):
                    tag = event.get("log_tag")
                    caller = queued_callers.get(tag, "System")
                    if caller == "System" and src:
                        caller = src
                    _note_participant(caller)
                    _note_participant(src)
                    safe_sp = cls._sanitize_mermaid_sequence(sp)
                    body_lines.append(f"    {caller}->>{src}: {safe_sp}()")

            elif (
                include_states
                and t_type == "system"
                and event.get("system") == "state_changed"
            ):
                prim, sec = event.get("state", (None, None))
                st_str = f"{prim}.{sec}" if sec else str(prim)
                layer = event.get("layer", 0)
                l_str = f" (L{layer})" if layer > 0 else ""
                _note_participant(src)
                safe_state = cls._sanitize_mermaid_sequence(st_str)
                body_lines.append(f"    Note over {src}: STATE [{safe_state}]{l_str}")

            elif include_logs and t_type == "log":
                msg = event.get("message") or ""
                markers = event.get("markers", [])
                probes = event.get("probes", {})
                m_str = f" {markers}" if markers else ""
                p_str = f" {probes}" if (include_probes and probes) else ""
                raw_note = f"{msg}{m_str}{p_str}".strip()
                clean_note = cls._sanitize_mermaid_sequence(raw_note)
                if clean_note:
                    _note_participant(src)
                    body_lines.append(f"    Note right of {src}: {clean_note}")

            # Emit step match banner immediately after the triggering event
            if idx in step_markers_map:
                _note_participant("Tester")
                for s_name in step_markers_map[idx]:
                    safe_step = cls._sanitize_mermaid_sequence(s_name)
                    body_lines.append(f"    rect {cls._STEP_RECT_COLOR}")
                    body_lines.append(f"    Note over Tester: Step Matched: {safe_step}")
                    body_lines.append("    end")

        if tonic_order is not None:
            preferred = list(tonic_order)
        elif tonics is not None:
            preferred = list(tonics)
        else:
            preferred = []

        explicit_tonics = set(tonics or [])
        ordered_participants = []
        seen_participants = set()

        for name in preferred:
            if name in seen_participants:
                continue
            if name in appeared_set or name in explicit_tonics:
                ordered_participants.append(name)
                seen_participants.add(name)

        for name in appeared_order:
            if name not in seen_participants:
                ordered_participants.append(name)
                seen_participants.add(name)

        header_lines = ["```mermaid", "sequenceDiagram", "    autonumber"]
        for name in ordered_participants:
            if name == "Tester":
                header_lines.append("    actor Tester")
            else:
                header_lines.append(f"    participant {name}")

        lines = header_lines + body_lines + ["```"]
        return "\n".join(lines)

    @classmethod
    def _format_state_edge_label(cls, base_label, steps, label_mode, max_numbers):
        """Formats a deduplicated stateDiagram-v2 transition label according to label_mode."""
        if not base_label:
            return ""
        if label_mode == "plain":
            return base_label
        if label_mode == "numbered":
            if len(steps) > max_numbers:
                shown = ", ".join(f"\uFF03{n}" for n in steps[:max_numbers])
                return f"{base_label} ({shown}, ... {len(steps)}x)"
            shown = ", ".join(f"\uFF03{n}" for n in steps)
            return f"{base_label} ({shown})"
        if len(steps) > 1:
            return f"{base_label} ({len(steps)}x)"
        return base_label

    @classmethod
    def _build_state_diagram_layer_lines(
            cls,
            layer_transitions,
            layer,
            label_mode,
            max_numbers,
            id_prefix="",
            indent="    ",
    ):
        """Builds Mermaid stateDiagram-v2 lines for a single layer."""
        lines = []
        if not layer_transitions:
            return lines

        def _prim_id(prim_name):
            return cls._make_mermaid_id(f"{id_prefix}{prim_name}")

        def _sub_id(prim_name, sec_name):
            return cls._make_mermaid_id(f"{id_prefix}{prim_name}_{sec_name}")

        composite_prims = {}
        substate_parent_map = {}
        simple_prim_aliases = {}

        for item in layer_transitions:
            prim = item["prim"]
            sec = item["sec"]
            if prim is None:
                continue
            pid = _prim_id(prim)
            if sec is not None:
                sid = _sub_id(prim, sec)
                if pid not in composite_prims:
                    composite_prims[pid] = {
                        "prim": prim,
                        "subs": [],
                        "edge_order": [],
                        "edge_steps": {},
                    }
                sub_entry = (sid, sec)
                if sub_entry not in composite_prims[pid]["subs"]:
                    composite_prims[pid]["subs"].append(sub_entry)
                substate_parent_map[sid] = pid
            elif pid not in simple_prim_aliases:
                simple_prim_aliases[pid] = prim

        outer_order = []
        outer_steps = {}

        def _record_outer(src_id, dst_id, lbl, step_num):
            key = (src_id, dst_id, lbl)
            if key not in outer_steps:
                outer_order.append(key)
                outer_steps[key] = []
            outer_steps[key].append(step_num)

        def _record_inner(pid, src_id, dst_id, lbl, step_num):
            comp = composite_prims[pid]
            key = (src_id, dst_id, lbl)
            if key not in comp["edge_steps"]:
                comp["edge_order"].append(key)
                comp["edge_steps"][key] = []
            comp["edge_steps"][key].append(step_num)

        cur_prim = None
        cur_sec = None

        for step_num, item in enumerate(layer_transitions, start=1):
            to_prim = item["prim"]
            to_sec = item["sec"]
            label = cls._sanitize_mermaid_state_label(item["trigger"])
            raw_trigger = item.get("raw_trigger", "")

            cur_pid = _prim_id(cur_prim) if cur_prim is not None else None
            to_pid = _prim_id(to_prim) if to_prim is not None else None

            # Case 1: Intra-composite transition (staying inside the same primary state)
            if (
                cur_prim is not None
                and cur_prim == to_prim
                and cur_pid in composite_prims
                and (cur_sec is not None or to_sec is not None)
            ):
                src_inner = _sub_id(cur_prim, cur_sec) if cur_sec is not None else "[*]"
                dst_inner = _sub_id(to_prim, to_sec) if to_sec is not None else "[*]"
                _record_inner(cur_pid, src_inner, dst_inner, label, step_num)
                cur_prim, cur_sec = to_prim, to_sec
                continue

            # Resolve outer source node (Variant A vs Variant B when leaving a composite)
            if cur_prim is None:
                src_outer = "[*]"
            elif (
                cur_pid in composite_prims
                and cur_sec is not None
                and cls._is_substate_handler(raw_trigger, cur_prim, cur_sec, layer=layer)
            ):
                src_outer = _sub_id(cur_prim, cur_sec)
            else:
                src_outer = cur_pid

            dst_outer = "[*]" if to_prim is None else to_pid
            _record_outer(src_outer, dst_outer, label, step_num)

            # Direct jump into a sub-state from another primary state: record internal entry
            if to_pid in composite_prims and to_sec is not None:
                _record_inner(to_pid, "[*]", _sub_id(to_prim, to_sec), "", step_num)

            cur_prim, cur_sec = to_prim, to_sec

        # Declare clean display labels whenever prefixed IDs are used for non-composite states
        if id_prefix:
            for pid, prim_label in simple_prim_aliases.items():
                if pid in composite_prims:
                    continue
                safe_prim = cls._sanitize_mermaid_quoted(prim_label)
                lines.append(f'{indent}state "{safe_prim}" as {pid}')

        emitted_composites = set()
        inner_indent = indent + "    "

        def _emit_composite(pid):
            if pid in emitted_composites or pid not in composite_prims:
                return
            emitted_composites.add(pid)
            comp = composite_prims[pid]
            safe_prim = cls._sanitize_mermaid_quoted(comp["prim"])
            if safe_prim == pid:
                lines.append(f"{indent}state {pid} {{")
            else:
                lines.append(f'{indent}state "{safe_prim}" as {pid} {{')
            for sid, sec_name in comp["subs"]:
                safe_sec = cls._sanitize_mermaid_quoted(f".{sec_name}")
                lines.append(f'{inner_indent}state "{safe_sec}" as {sid}')
            for inner_key in comp["edge_order"]:
                i_src, i_dst, i_base = inner_key
                i_steps = comp["edge_steps"][inner_key]
                i_label = cls._format_state_edge_label(
                    i_base,
                    i_steps,
                    label_mode,
                    max_numbers,
                )
                if i_label:
                    lines.append(f"{inner_indent}{i_src} --> {i_dst}: {i_label}")
                else:
                    lines.append(f"{inner_indent}{i_src} --> {i_dst}")
            lines.append(f"{indent}}}")

        for outer_key in outer_order:
            src_state, dst_state, base_label = outer_key
            if src_state in substate_parent_map:
                _emit_composite(substate_parent_map[src_state])

            steps = outer_steps[outer_key]
            full_label = cls._format_state_edge_label(
                base_label,
                steps,
                label_mode,
                max_numbers,
            )
            lines.append(f"{indent}{src_state} --> {dst_state}: {full_label}")

            if dst_state in composite_prims:
                _emit_composite(dst_state)

        for pid in composite_prims:
            _emit_composite(pid)

        return lines

    @classmethod
    def format_mermaid_states(
            cls,
            trace_obj,
            tonic_name,
            layers=None,
            layer=None,
            separate_layers=False,
            label_mode="count",
            max_numbers=6,
    ):
        """Formats a deduplicated stateDiagram-v2 across one or more layers.

        Uses Variant A (exit directly from sub-state node) when the transition was
        triggered by a sub-state-specific handler, and Variant B (exit from the
        composite primary state border) for primary or generic fallback handlers.
        """
        resolved_layers = cls._resolve_layers_arg(layers=layers, layer=layer)
        transitions, _ = cls._extract_state_transitions(
            trace_obj,
            tonic_name,
            layers=resolved_layers,
        )
        if not transitions:
            return "_No state transitions recorded._"

        active_layers = sorted({item["layer"] for item in transitions})

        if len(active_layers) == 1:
            only_layer = active_layers[0]
            body = cls._build_state_diagram_layer_lines(
                transitions,
                only_layer,
                label_mode,
                max_numbers,
                id_prefix="",
                indent="    ",
            )
            return "\n".join(["```mermaid", "stateDiagram-v2"] + body + ["```"])

        if separate_layers:
            blocks = []
            for lyr in active_layers:
                lyr_items = [item for item in transitions if item["layer"] == lyr]
                body = cls._build_state_diagram_layer_lines(
                    lyr_items,
                    lyr,
                    label_mode,
                    max_numbers,
                    id_prefix="",
                    indent="    ",
                )
                blocks.append(f"#### Layer {lyr}\n")
                blocks.append("\n".join(["```mermaid", "stateDiagram-v2"] + body + ["```"]))
            return "\n".join(blocks)

        lines = ["```mermaid", "stateDiagram-v2"]
        for idx, lyr in enumerate(active_layers):
            if idx > 0:
                lines.append("")
            lyr_items = [item for item in transitions if item["layer"] == lyr]
            lines.append(f'    state "Layer {lyr}" as L{lyr} {{')
            lines.extend(
                cls._build_state_diagram_layer_lines(
                    lyr_items,
                    lyr,
                    label_mode,
                    max_numbers,
                    id_prefix=f"L{lyr}_",
                    indent="        ",
                )
            )
            lines.append("    }")
        lines.append("```")
        return "\n".join(lines)

    @classmethod
    def _build_state_sequence_block(cls, transitions, active_layers, numbered=False):
        """Builds one Mermaid sequenceDiagram block representing state transitions."""
        multi_layer = len(active_layers) > 1

        # Group participants per layer; primary states with sub-states always keep a hub column
        layer_groups = {layer: [] for layer in active_layers}
        layer_group_map = {layer: {} for layer in active_layers}
        for item in transitions:
            layer = item["layer"]
            prim = item["prim"]
            sec = item["sec"]
            if prim is None:
                continue
            groups = layer_group_map[layer]
            if prim not in groups:
                entry = {"prim": prim, "has_bare": False, "subs": []}
                groups[prim] = entry
                layer_groups[layer].append(entry)
            entry = groups[prim]
            if sec is None:
                entry["has_bare"] = True
            elif sec not in entry["subs"]:
                entry["subs"].append(sec)

        def _pid(layer, prim, sec):
            prefix = f"L{layer}_" if multi_layer else ""
            if prim is None:
                return f"{prefix}_start"
            if sec is None:
                return cls._make_mermaid_id(f"{prefix}{prim}")
            return cls._make_mermaid_id(f"{prefix}{prim}_{sec}")

        lines = ["```mermaid", "sequenceDiagram"]
        if numbered:
            lines.append("    autonumber")

        for idx, layer in enumerate(active_layers):
            indent = "    "
            if multi_layer:
                color = cls._LAYER_BOX_COLORS[idx % len(cls._LAYER_BOX_COLORS)]
                lines.append(f"    box {color} Layer {layer}")
                indent = "        "

            start_id = _pid(layer, None, None)
            lines.append(f"{indent}participant {start_id} as [*]")

            for entry in layer_groups[layer]:
                prim = entry["prim"]
                safe_prim = cls._sanitize_mermaid_sequence(prim)
                prim_id = _pid(layer, prim, None)
                lines.append(f"{indent}participant {prim_id} as [{safe_prim}]")
                for sec in entry["subs"]:
                    sub_id = _pid(layer, prim, sec)
                    safe_sec = cls._sanitize_mermaid_sequence(sec)
                    lines.append(f"{indent}participant {sub_id} as [.{safe_sec}]")

            if multi_layer:
                lines.append("    end")

        current_state = {layer: (None, None) for layer in active_layers}
        last_ts = {layer: None for layer in active_layers}
        in_sub_rect = False
        rect_context = None

        for item in transitions:
            layer = item["layer"]
            to_prim = item["prim"]
            to_sec = item["sec"]
            from_prim, from_sec = current_state[layer]

            safe_trigger = cls._sanitize_mermaid_sequence(item["trigger"])
            rel_ts = item["rel_ts"]
            prev_ts = last_ts[layer]
            if prev_ts is not None and (rel_ts - prev_ts) >= 0.0005:
                dt_str = cls._format_duration_short(rel_ts - prev_ts)
                time_tag = f"@{rel_ts:.3f}s (+{dt_str})"
            else:
                time_tag = f"@{rel_ts:.3f}s"

            is_intra_sub = (
                from_prim is not None
                and from_prim == to_prim
                and (from_sec is not None or to_sec is not None)
            )

            # Case 1: Staying inside the same primary state (entering, switching, or exiting sub-state)
            if is_intra_sub:
                cur_context = (layer, from_prim)
                if in_sub_rect and rect_context != cur_context:
                    lines.append("    end")
                    in_sub_rect = False
                    rect_context = None

                if not in_sub_rect:
                    lines.append(f"    rect {cls._SUBSTATE_RECT_COLOR}")
                    in_sub_rect = True
                    rect_context = cur_context

                from_id = _pid(layer, from_prim, from_sec)
                to_id = _pid(layer, to_prim, to_sec)
                lines.append(f"        {from_id}-->>{to_id}: {safe_trigger} {time_tag}")

                # Explicit return to bare primary state closes the sub-state block immediately
                if to_sec is None:
                    lines.append("    end")
                    in_sub_rect = False
                    rect_context = None

                current_state[layer] = (to_prim, to_sec)
                last_ts[layer] = rel_ts
                continue

            # Case 2: Leaving a primary state while still in a sub-state -> collapse back to [prim]
            if from_sec is not None:
                from_sub_id = _pid(layer, from_prim, from_sec)
                from_prim_id = _pid(layer, from_prim, None)
                if not in_sub_rect or rect_context != (layer, from_prim):
                    if in_sub_rect:
                        lines.append("    end")
                    lines.append(f"    rect {cls._SUBSTATE_RECT_COLOR}")
                    in_sub_rect = True
                    rect_context = (layer, from_prim)
                lines.append(f"        {from_sub_id}-->>{from_prim_id}: @{rel_ts:.3f}s")
                lines.append("    end")
                in_sub_rect = False
                rect_context = None
                from_id = from_prim_id
            else:
                if in_sub_rect:
                    lines.append("    end")
                    in_sub_rect = False
                    rect_context = None
                from_id = _pid(layer, from_prim, None)

            # Case 3: Direct jump into a sub-state of a new primary state -> land on [prim], enter rect
            if to_prim is not None and to_sec is not None:
                to_prim_id = _pid(layer, to_prim, None)
                to_sub_id = _pid(layer, to_prim, to_sec)
                lines.append(f"    {from_id}-->>{to_prim_id}: {safe_trigger} {time_tag}")
                lines.append(f"    rect {cls._SUBSTATE_RECT_COLOR}")
                lines.append(f"        {to_prim_id}-->>{to_sub_id}: @{rel_ts:.3f}s")
                in_sub_rect = True
                rect_context = (layer, to_prim)
            else:
                to_id = _pid(layer, to_prim, None)
                lines.append(f"    {from_id}-->>{to_id}: {safe_trigger} {time_tag}")

            current_state[layer] = (to_prim, to_sec)
            last_ts[layer] = rel_ts

        if in_sub_rect:
            lines.append("    end")

        lines.append("```")
        return "\n".join(lines)

    @classmethod
    def format_mermaid_state_sequence(
            cls,
            trace_obj,
            tonic_name,
            layers=None,
            separate_layers=False,
            numbered=False,
    ):
        """Formats one or more chronological Mermaid state sequence diagrams."""
        resolved_layers = cls._resolve_layers_arg(layers=layers)
        transitions, _ = cls._extract_state_transitions(
            trace_obj,
            tonic_name,
            layers=resolved_layers,
        )
        if not transitions:
            return "_No state transitions recorded._"

        active_layers = sorted({item["layer"] for item in transitions})
        if separate_layers and len(active_layers) > 1:
            blocks = []
            for layer in active_layers:
                layer_items = [item for item in transitions if item["layer"] == layer]
                blocks.append(f"#### Layer {layer}\n")
                blocks.append(
                    cls._build_state_sequence_block(
                        layer_items,
                        [layer],
                        numbered=numbered,
                    )
                )
            return "\n".join(blocks)

        return cls._build_state_sequence_block(
            transitions,
            active_layers,
            numbered=numbered,
        )

    @classmethod
    def _allocate_gantt_spans(cls, transitions, active_layers, trace_end_rel, min_slice_sec):
        """Allocates non-overlapping, cross-layer-aligned visual spans in chronological order."""
        layer_spans = {layer: [] for layer in active_layers}
        active_primary = {layer: None for layer in active_layers}
        active_sub = {layer: None for layer in active_layers}
        global_clock = 0.0

        def _close_sub(layer, real_ts):
            nonlocal global_clock
            sub = active_sub[layer]
            if sub is None:
                return
            end_t = max(real_ts, global_clock, sub["vis_start"] + min_slice_sec)
            sub["vis_end"] = end_t
            global_clock = max(global_clock, end_t)
            active_sub[layer] = None

        def _close_primary(layer, real_ts):
            nonlocal global_clock
            _close_sub(layer, real_ts)
            span = active_primary[layer]
            if span is None:
                return
            end_t = max(real_ts, global_clock, span["vis_start"] + min_slice_sec)
            span["vis_end"] = end_t
            global_clock = max(global_clock, end_t)
            active_primary[layer] = None

        for item in transitions:
            layer = item["layer"]
            ts = item["rel_ts"]
            prim = item["prim"]
            sec = item["sec"]
            trigger = item["trigger"]

            if prim is None:
                _close_primary(layer, ts)
                continue

            cur_prim = active_primary[layer]
            if cur_prim is not None and prim == cur_prim["prim"]:
                cur_sub = active_sub[layer]
                if cur_sub is not None and cur_sub["sec"] != sec:
                    _close_sub(layer, ts)
                if sec is not None and (active_sub[layer] is None or active_sub[layer]["sec"] != sec):
                    start_t = max(ts, global_clock, cur_prim["vis_start"])
                    new_sub = {
                        "sec": sec,
                        "real_start": ts,
                        "vis_start": start_t,
                        "vis_end": None,
                        "trigger": trigger,
                    }
                    cur_prim["sub_spans"].append(new_sub)
                    active_sub[layer] = new_sub
                continue

            _close_primary(layer, ts)
            start_t = max(ts, global_clock)
            new_prim = {
                "prim": prim,
                "real_start": ts,
                "vis_start": start_t,
                "vis_end": None,
                "trigger": trigger,
                "sub_spans": [],
            }
            layer_spans[layer].append(new_prim)
            active_primary[layer] = new_prim

            if sec is not None:
                new_sub = {
                    "sec": sec,
                    "real_start": ts,
                    "vis_start": start_t,
                    "vis_end": None,
                    "trigger": trigger,
                }
                new_prim["sub_spans"].append(new_sub)
                active_sub[layer] = new_sub

        for layer in active_layers:
            _close_primary(layer, trace_end_rel)

        return layer_spans

    @classmethod
    def format_mermaid_state_timeline(
            cls,
            trace_obj,
            tonic_name,
            layers=None,
            fallback_to_sequence=False,
            numbered=False,
    ):
        """Formats a non-overlapping Mermaid Gantt state timeline across one or more layers."""
        resolved_layers = cls._resolve_layers_arg(layers=layers)
        transitions, trace_end_rel = cls._extract_state_transitions(
            trace_obj,
            tonic_name,
            layers=resolved_layers,
        )
        if not transitions:
            return "_No state transitions recorded._"

        active_layers = sorted({item["layer"] for item in transitions})

        # Compute real span strictly over this Tonic's transitions (and open tail if any)
        has_open_tail = False
        for layer in active_layers:
            layer_items = [item for item in transitions if item["layer"] == layer]
            if layer_items and layer_items[-1]["prim"] is not None:
                has_open_tail = True
                break

        real_starts = [item["rel_ts"] for item in transitions if item["prim"] is not None]
        if not real_starts:
            return "_No state transitions recorded._"

        real_ends = [item["rel_ts"] for item in transitions]
        if has_open_tail:
            real_ends.append(trace_end_rel)

        total_real_span = max(0.0, max(real_ends) - min(real_starts))
        if total_real_span < 0.001 and fallback_to_sequence:
            note = (
                "_All state transitions occurred at `0.000s` (frozen virtual time) "
                "— rendered as State Sequence._\n\n"
            )
            seq_block = cls._build_state_sequence_block(
                transitions,
                active_layers,
                numbered=numbered,
            )
            return note + seq_block

        if total_real_span < 0.05:
            min_slice_sec = 0.100
        else:
            min_slice_sec = max(0.050, total_real_span * 0.03)

        layer_spans = cls._allocate_gantt_spans(
            transitions,
            active_layers,
            trace_end_rel,
            min_slice_sec,
        )

        vis_starts = []
        vis_ends = []
        for layer in active_layers:
            for span in layer_spans[layer]:
                vis_starts.append(span["vis_start"])
                vis_ends.append(span["vis_end"])

        if not vis_starts:
            return "_No state transitions recorded._"

        global_min_vis = min(vis_starts)
        total_vis_span = max(0.0, max(vis_ends) - global_min_vis)
        axis_fmt, tick_interval = cls._choose_gantt_axis(total_vis_span)

        show_layer_headers = len(active_layers) > 1 or active_layers[0] != 0
        dummy_start_str = cls._format_hhmmss_ms(global_min_vis)
        rows = []

        for layer in active_layers:
            spans = layer_spans[layer]
            if not spans:
                continue
            if show_layer_headers:
                rows.append((f"< LAYER {layer} >", "\u2800", "done", dummy_start_str, 0))

            for span in spans:
                safe_trigger = cls._sanitize_mermaid_gantt(span["trigger"])
                sec_label = f"{safe_trigger} @{span['real_start']:.3f}s"
                safe_prim = cls._sanitize_mermaid_gantt(span["prim"])
                start_str = cls._format_hhmmss_ms(span["vis_start"])
                vis_ms = max(1, int(round((span["vis_end"] - span["vis_start"]) * 1000.0)))
                rows.append((sec_label, safe_prim, "active", start_str, vis_ms))

                for sub in span["sub_spans"]:
                    safe_sub_trig = cls._sanitize_mermaid_gantt(sub["trigger"])
                    sub_sec_label = f"\u21B3 {safe_sub_trig} @{sub['real_start']:.3f}s"
                    safe_sub = cls._sanitize_mermaid_gantt(sub["sec"])
                    sub_bar_label = f"\u21B3 .{safe_sub}"
                    sub_start_str = cls._format_hhmmss_ms(sub["vis_start"])
                    sub_vis_ms = max(1, int(round((sub["vis_end"] - sub["vis_start"]) * 1000.0)))
                    rows.append((sub_sec_label, sub_bar_label, "done", sub_start_str, sub_vis_ms))

        if not rows:
            return "_No state transitions recorded._"

        max_section_len = max(len(row[0]) for row in rows)
        left_padding = max(140, min(380, max_section_len * 7 + 30))

        multi_layer = len(active_layers) > 1
        safe_title = cls._sanitize_mermaid_gantt(
            f"State Timeline - {tonic_name}"
            if multi_layer
            else f"State Timeline - {tonic_name} (Layer {active_layers[0]})"
        )

        lines = [
            "```mermaid",
            f"%%{{init: {{'gantt': {{'leftPadding': {left_padding}}}}}}}%%",
            "gantt",
            f"    title {safe_title}",
            "    dateFormat HH:mm:ss.SSS",
            f"    axisFormat {axis_fmt}",
        ]
        if tick_interval is not None:
            lines.append(f"    tickInterval {tick_interval}")

        for sec_label, bar_label, style_tag, start_str, visual_ms in rows:
            lines.append(f"    section {sec_label}")
            lines.append(f"    {bar_label} :{style_tag}, {start_str}, {visual_ms}ms")

        lines.append("```")
        return "\n".join(lines)

    @classmethod
    def format_mermaid_timeline(cls, trace_obj, probe_name, tonic_name=None):
        pts = trace_obj.get_probes(probe_name, tonic_name=tonic_name)
        x_vals = [f'"{ts:.2f}s"' for ts, _ in pts]
        y_vals = [str(val) for _, val in pts]
        safe_title = cls._sanitize_mermaid_quoted(probe_name)

        lines = [
            "```mermaid",
            "xychart-beta",
            f'    title "Probe: {safe_title}"',
            f"    x-axis [{', '.join(x_vals)}]" if x_vals else '    x-axis ["0.00s"]',
            f"    line [{', '.join(y_vals)}]" if y_vals else "    line [0]",
            "```",
        ]
        return "\n".join(lines)

    def render(self):
        return "\n".join(self.sections).strip() + "\n"

    def save(self, file_path):
        content = self.render()
        with open(file_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        return content