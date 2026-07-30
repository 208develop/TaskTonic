from TaskTonic import ttLiquid, ttCatalyst, ttFormula, ttLog, ttSparkleStack
import queue, threading, time, copy


class ttDistillerFormula(ttFormula):
    def __init__(self, *args, **kwargs):
        sp_stck = ttSparkleStack()

        # Enable tracing strictly for this specific thread's stack
        sp_stck.trace_sync_calls = True

        # Prepare a buffer for traces occurring before the catalyst is born
        sp_stck.early_sync_traces = []

        super().__init__(*args, **kwargs)

    def creating_main_catalyst(self):
        # 2. Instantiate the Distiller instead of the regular Catalyst
        distiller = ttDistiller(name='tt_main_catalyst')

        # 3. Setup initial status dict so very early sync traces have a place to land
        distiller.active_status = {
            'status': 'starting',
            'start@': time.time(),
            'sparkle_trace': [],
        }
        # Flush the early buffered traces into the newly created Distiller
        return distiller


class ttDistiller(ttCatalyst):
    """
    The TaskTonic Test Harness
       The Distiller is the dedicated testing environment for the TaskTonic framework. Where the Catalyst
       is designed for high-speed, real-time production, the Distiller is its analytical counterpart,
       designed for controlled observation and debugging.
    """
    _tt_force_log_mode = ttLog.STEALTH

    def __init__(self, name='tt_main_catalyst', **kwargs):
        super().__init__(name=name, **kwargs)

    def start_sparkling(self):
        sp_stck = ttSparkleStack()
        sp_stck.catalyst = self

        self.thread_id = threading.get_ident()
        sp_stck.catalyst = self
        self.sparkling = True

    def sparkle(self,
                sparkle_count=None,
                timeout=None,
                till_state_in=None,
                till_sparkle_in=None,
                contract=None):

        status = {}
        sp_stck = ttSparkleStack()
        if self.sparkling:
            if contract is None:
                contract = {}

            def ccheck(item, default, ext=None, force_list=False):
                c = ext if ext is not None else contract.get(item, default)
                if force_list and not isinstance(c, list):
                    c = [c]
                contract[item] = c

            ccheck('timeout', 3600.0, timeout)
            ccheck('till_state_in', [], till_state_in, force_list=True)
            ccheck('till_sparkle_in', [], till_sparkle_in, force_list=True)
            ccheck('probes', [], force_list=True)

            # Always start a fresh status for every sparkle run
            status = {
                'status': 'running',
                'start@': time.time(),
                'sparkle_trace': [],
            }

            # Ingest early buffered sync traces (e.g., from formula initialization) if they exist
            if hasattr(self, 'early_sync_traces') and self.early_sync_traces:
                status['sparkle_trace'].extend(self.early_sync_traces)
                self.early_sync_traces = []

            # Temporarily bind for synchronous injections occurring *during* this loop
            self.active_status = status

            ending_at = time.time() + contract['timeout']

            while self.sparkling and not status.get('stop_condition', False):
                reference = time.time()
                next_timer_expire = 0.0
                while next_timer_expire == 0.0:
                    next_timer_expire = self.timers[0].check_on_expiration(reference) if self.timers else 60.0

                if reference + next_timer_expire > ending_at:
                    next_timer_expire = ending_at - reference
                    if next_timer_expire < 0.0:
                        next_timer_expire = 0.0

                try:
                    item = self.catalyst_queue.get(timeout=next_timer_expire)
                    instance, sparkle, args, kwargs, sp_stck.source = item

                    self.execute_with_testlog(instance, sparkle, args, kwargs, status, contract)

                    # Update the source in the sparkle stack so extra_sparkles (like state changes)
                    # are correctly attributed to the tonic that triggered them.
                    sp_stck.source = (instance, sparkle.__name__)

                    if sparkle_count:
                        sparkle_count -= 1

                    # State transitions must never be interrupted.
                    # Drain the extra_sparkles completely.
                    while self.extra_sparkles:
                        instance_ex, sparkle_ex, args_ex, kwargs_ex = self.extra_sparkles.pop(0)
                        self.execute_with_testlog(instance_ex, sparkle_ex, args_ex, kwargs_ex, status, contract)
                        if sparkle_count:
                            sparkle_count -= 1

                except queue.Empty:
                    pass

                if time.time() >= ending_at:
                    status.setdefault('stop_condition', []).append('timeout')
                if sparkle_count is not None and sparkle_count <= 0:
                    status.setdefault('stop_condition', []).append('sparkle_count')

        if not self.sparkling:
            status.update({'status': 'catalyst finished'})
            status.setdefault('stop_condition', []).append('catalyst finished')

        if hasattr(self, 'active_status'):
            del self.active_status
        status.update({'end@': time.time()})
        return status

    def execute_with_testlog(self, instance, sparkle, args, kwargs, status, contract):
        def _freeze_value(value):
            """
            Creates a static snapshot of a variable.
            Ensures dynamic objects are converted to their string representation.
            """
            type_name = type(value).__name__
            if type_name == 'ttLiquid':
                return str(value)

            if isinstance(value, dict):
                return {k: _freeze_value(v) for k, v in value.items()}

            if isinstance(value, (list, tuple)):
                return [_freeze_value(v) for v in value]

            if isinstance(value, (int, float, bool, str, type(None))):
                return value

            if isinstance(value, ttLiquid):
                return value.__str__()

            try:
                return copy.deepcopy(value)
            except:
                return str(value)

        # 1. Determine requested probes (tonic specific OR global fallback)
        tonic_contract = contract.get('tonics', {}).get(instance.name, {})
        requested_probes = tonic_contract.get('probes', contract.get('probes', []))

        sp_stck = ttSparkleStack()

        # 2. Freeze probes BEFORE sparkle execution
        probes_at_enter = {
            p: _freeze_value(getattr(instance, p))
            for p in requested_probes
            if hasattr(instance, p)
        }

        src = sp_stck.source
        step_status = {
            'id': instance.id,
            'tonic': instance.name,
            'sparkle': sparkle.__name__,
            'args': args,
            'kwargs': kwargs,
            'source': src,
            'source_id': sp_stck.source_tonic_id,
            'source_name': sp_stck.source_tonic_name,
            'source_sparkle': sp_stck.source_sparkle_name,
            'at_enter': {
                '@': time.time(),
                'state': instance.get_current_state_name(),
                'life_cycle': instance.life_cycle.name,
                'probes': probes_at_enter,
            }
        }

        # 3. Execute the Sparkle
        sp_stck.push(instance, sparkle.__name__)
        instance._execute_sparkle(sparkle, *args, **kwargs)
        sp_stck.pop()

        # 4. Freeze probes AFTER sparkle execution
        probes_at_exit = {
            p: _freeze_value(getattr(instance, p))
            for p in requested_probes
            if hasattr(instance, p)
        }

        step_status.update({
            'at_exit': {
                '@': time.time(),
                'state': instance.get_current_state_name(),
                'life_cycle': instance.life_cycle.name,
                'probes': probes_at_exit,
                'sparkling': self.sparkling,
            }
        })
        status['sparkle_trace'].append(step_status)

        # 5. Evaluate stop conditions
        just_executed = {
            'tonic': instance.name,
            'sparkle': sparkle.__name__
        }
        self._evaluate_contract(contract, status, just_executed)

    def _evaluate_contract(self, contract, status, just_executed):
        """
        Evaluates both global legacy conditions and the new per-tonic conditions.
        Applies an OR-logic within a single tonic (any condition met marks it as matched).
        Ensures tonics are only counted once per distiller run.
        """
        if 'contract_met' in status.get('stop_condition', []):
            return True

        # --- Legacy Global Conditions ---
        if just_executed['sparkle'] in contract.get('till_sparkle_in', []):
            status.setdefault('stop_condition', []).append(f"sparkle_trigger: [{just_executed['sparkle']}]")
            return True

        instance = self.ledger.get_tonic_by_name(just_executed['tonic'])
        if instance and instance.get_current_state_name() in contract.get('till_state_in', []):
            status.setdefault('stop_condition', []).append(f"state_trigger: [{instance.get_current_state_name()}]")
            return True

        # --- New Per-Tonic Advanced Conditions ---
        tonics_dict = contract.get('tonics', {})
        if not tonics_dict:
            return False

        # Determine target count
        target_count = contract.get('stop_match_count', 1)
        if target_count == 'all':
            target_count = len(tonics_dict)

        # Retrieve or initialize the persistent details tracking before the loop
        details = status.get('contract_details', {
            'match_count': 0,
            'target_count': target_count,
            'matched_tonics': {}
        })

        new_matches_found = 0

        for tonic_name, rules in tonics_dict.items():
            # Skip if this tonic has already fulfilled its contract in a previous sparkle
            if tonic_name in details['matched_tonics']:
                continue

            tonic = self.ledger.get_tonic_by_name(tonic_name)
            if not tonic:
                continue

            match_reasons = []

            # Condition 1: State Match
            if 'till_state_in' in rules:
                current_state = tonic.get_current_state_name()
                if current_state in rules['till_state_in']:
                    match_reasons.append(f"state: '{current_state}'")

            # Condition 2: Sparkle Match
            if 'till_sparkle_in' in rules:
                if tonic_name == just_executed['tonic'] and just_executed['sparkle'] in rules['till_sparkle_in']:
                    match_reasons.append(f"sparkle: '{just_executed['sparkle']}'")

            # Condition 3: Probe Match
            if 'stop_on_probe' in rules:
                for probe_name, expected_val in rules['stop_on_probe'].items():
                    if hasattr(tonic, probe_name) and getattr(tonic, probe_name) == expected_val:
                        match_reasons.append(f"probe: {probe_name} == {expected_val}")

            # If this tonic hit any of its rules, record it permanently
            if match_reasons:
                details['matched_tonics'][tonic_name] = match_reasons
                new_matches_found += 1

        # Apply the newly found matches to the persistent counter
        details['match_count'] += new_matches_found
        status['contract_details'] = details

        # Did we reach the required number of matched tonics?
        if details['match_count'] >= details['target_count']:
            status.setdefault('stop_condition', []).append('contract_met')
            return True

        return False

    def inject_sync_trace(self, instance, method_name, source):
        """
        Injects a trace entry into the log for synchronous methods like __init__.
        """
        if not hasattr(self, 'active_status'):
            return

        source_id = source[2] if source and len(source) > 2 else -1
        source_name = source[0].name if source and source[0] else 'None'
        source_sparkle = source[1] if source and len(source) > 1 else 'None'

        trace_entry = {
            'id': getattr(instance, 'id', -1),
            'tonic': getattr(instance, 'name', 'Unknown'),
            'sparkle': method_name,
            'source': source,
            'source_id': source_id,
            'source_name': source_name,
            'source_sparkle': source_sparkle,
            'at_enter': {
                '@': time.time(),
                'state': '--',
                'life_cycle': 'ínit',
                'probes': {},
            },
            'at_exit': {
                '@': time.time(),
                'state': '--',
                'life_cycle': 'init',
                'probes': {},
                'sparkling': getattr(self, 'sparkling', False),
            }
        }

        self.active_status.setdefault('sparkle_trace', []).append(trace_entry)

    def finish_distiller(self, timeout=0.5, contract=None):
        for liq in list(self.ledger.tonics.values()):
            if isinstance(liq, ttLiquid):
                liq.finish()
            elif isinstance(liq, self.ledger.Reservation):
                self.ledger.unregister(liq)

        stat = self.sparkle(timeout=timeout, contract=contract)

        # # Forced reset of the ledger to create a new singleton when distiller is restarted.
        # self.ledger._instance = None
        # self.ledger._singleton_init_done = False
        return stat

    def teardown_test_environment(self):
        """
        Officially tears down the TaskTonic environment for unit testing.
        It finishes the distiller, waits for background threads (like the SelectorService)
        to cleanly exit, and performs a hard reset of the ttLedger Singleton.
        """
        import time
        from TaskTonic import ttLedger

        # 1. Initiate standard shutdown
        self.finish_distiller()

        # 2. Force the Ledger reset and wait for dangling threads
        if ttLedger._instance:
            for t in list(ttLedger._instance.tonics.values()):
                if t and hasattr(t, 'sparkling') and t.id > 0:
                    start_t = time.time()
                    while t.sparkling and time.time() - start_t < 1.0:
                        time.sleep(0.01)

            # Clear out the administration
            ttLedger._instance.records = []
            ttLedger._instance.tonics = {}
            ttLedger._instance.formula = None

        # 3. Destroy the Singleton locks
        ttLedger._instance = None
        ttLedger._singleton_init_done = False

    def stat_print(self, statuses, filter=None):
        import time
        print('=== Sparkling ==')

        if isinstance(filter, int):
            filter = [filter]
        elif isinstance(filter, list):
            pass
        elif filter is None:
            pass
        else:
            raise TypeError('filter is not None, a number or a list of numbers')

        named_statuses = self._normalize_statuses(statuses)

        for name, status in named_statuses:
            if name:
                print(f"--- Note: {name} ---")

            for t in status.get('sparkle_trace', []):
                if filter is None or t['id'] in filter:
                    e = t['at_enter']
                    x = t['at_exit']
                    ts = e['@']
                    te = x['@']
                    l_ts = f'{time.strftime("%H%M%S", time.localtime(ts))}.{int((ts - int(ts)) * 1000):03d}'
                    l_te = f'{time.strftime("%H%M%S", time.localtime(te))}.{int((te - int(te)) * 1000):03d}'
                    l_duration = f'{(te - ts):2.3f}'
                    s = t['source']
                    src = (s[0].name if s[0] else 'None') + '.' + s[1]

                    print(
                        f"{t['id']:03d} - {t['tonic']}.{t['sparkle']} ( {t.get('args', [])}, {t.get('kwargs', {})} ) <-- {src}\n"
                        f"   at enter                                 at exit\n"
                        f"   {l_ts}                               {l_te}                               < {l_duration}s\n"
                        f"   {e['state']:.<40} {x['state']:.<40} < state"
                    )
                    pe = e.get('probes', {})
                    px = x.get('probes', {})
                    p = sorted(set(pe.keys()) | set(px.keys()))
                    for key in p:
                        print(f"   {str(pe.get(key, '-')):.<40} {str(px.get(key, '-')):.<40} < {key}")
                    print()

            dur = status.get("end@", 0) - status.get("start@", 0)
            print(
                f'>> stopped : {status.get("stop_condition", [])}, duration {dur:2.03f}s, Catalyst Status {status.get("status", "unknown")}')

    # =========================================================================
    # Markdown Report Generator API
    # =========================================================================

    def _normalize_statuses(self, statuses):
        """
        Normalizes input to a list of tuples: [(name_or_note, status_dict), ...]
        Handles:
        - Single status dictionary
        - List/Tuple of status dictionaries
        - Dictionary mapping names/notes to status dictionaries
        - Single tuple (name_or_note, status_dictionary)
        - List/Tuple of tuples [(name, dict), (name, dict)]
        """
        if isinstance(statuses, dict):
            if 'sparkle_trace' in statuses and 'status' in statuses:
                return [(None, statuses)]
            return list(statuses.items())

        elif isinstance(statuses, (list, tuple)):
            if not statuses:
                return []

            # Check if it is a single (name, trace) tuple directly passed
            if len(statuses) == 2 and (isinstance(statuses[0], str) or statuses[0] is None):
                if isinstance(statuses[1], dict) and 'sparkle_trace' in statuses[1]:
                    return [statuses]

            # Check if it is a sequence of tuples
            if isinstance(statuses[0], tuple):
                return list(statuses)

            # Otherwise, treat as a flat sequence of trace dictionaries
            return [(None, s) for s in statuses]

        return [(None, statuses)]
    def md_create(self, title="TaskTonic Distiller Report"):
        """Initializes a new markdown report."""
        self._md_document = [f"# {title}", ""]

    def md_add_txt(self, text):
        """Appends plain text or custom markdown to the report."""
        self._md_document.extend([text, ""])

    def md_add_ledger(self):
        """Appends the current state of the ledger as a code block."""
        dump = self.ledger.sdump()
        self._md_document.extend(["### Ledger Dump", "````text", dump, "````", ""])

    def md_add_mermaid_flow(self, statuses, test_names=None):
        """
        Generates a Mermaid sequence diagram based on the provided status log(s).
        Allows passing a list of tuples `[(note, status), ...]` to annotate the flow.
        """
        named_statuses = self._normalize_statuses(statuses)
        self._md_document.extend(["### Execution Flow", "````mermaid", "sequenceDiagram", "    autonumber"])

        participants = {}
        for name, status in named_statuses:
            for trace in status.get('sparkle_trace', []):
                participants[trace['id']] = trace['tonic']
                src_obj = trace['source'][0]

                if src_obj:
                    participants[trace['source_id']] = trace['source_name']

        self._md_document.append('    actor Tester as Tester')
        for key in sorted(participants.keys()):
            participant_name = participants[key]
            safe_alias = participant_name.replace(".", "_").replace(" ", "_")
            self._md_document.append(f'    participant {safe_alias} as {participant_name}')

        self._md_document.append("")

        # Create a valid Mermaid span (first actor, last actor) instead of a full list
        all_aliases = ["Tester"]
        for k in sorted(participants.keys()):
            all_aliases.append(participants[k].replace(".", "_").replace(" ", "_"))

        if len(all_aliases) > 1:
            span_str = f"{all_aliases[0]}, {all_aliases[-1]}"
        else:
            span_str = all_aliases[0]

        if test_names:
            if not isinstance(test_names, list):
                test_names = [test_names]
            for test_name in test_names:
                self._md_document.append(f"    Note over {span_str}: {test_name}")
            self._md_document.append("")

        for note_name, status in named_statuses:
            if note_name:
                self._md_document.append(f"    Note over {span_str}: {note_name}")
                self._md_document.append("")

            for trace in status.get('sparkle_trace', []):
                target_alias = trace['tonic'].replace(".", "_").replace(" ", "_")
                src_obj = trace['source'][0]

                if src_obj:
                    src_alias = src_obj.name.replace(".", "_").replace(" ", "_")
                else:
                    src_alias = "Tester"

                sparkle_name = trace['sparkle']
                self._md_document.append(f"    {src_alias}->>{target_alias}: {sparkle_name}")

                note = ""

                state_in = trace['at_enter']['state']
                state_out = trace['at_exit']['state']

                if state_in != state_out:
                    note += f"state: {state_in} -> {state_out}<br>"

                probes_in = trace['at_enter'].get('probes', {})
                probes_out = trace['at_exit'].get('probes', {})
                for probe_key in set(probes_in.keys()).union(probes_out.keys()):
                    val_in = probes_in.get(probe_key)
                    val_out = probes_out.get(probe_key)
                    if val_in != val_out:
                        note += f"{probe_key}: {val_in} -> {val_out}<br>"

                if note:
                    self._md_document.append(f"    note over {target_alias}: {note[:-4]}")

        self._md_document.extend(["````", ""])

    def md_add_trace_table(self, statuses):
        """
        Generates a detailed table of the sparkle trace log from multiple statuses.
        Includes relative execution time and life cycle changes.
        """
        named_statuses = self._normalize_statuses(statuses)
        self._md_document.extend([
            "### Sparkle Trace Log",
            "| Time | ID | Tonic | Sparkle | Source | State (In &rarr; Out) | Life Cycle (In &rarr; Out) | Duration |",
            "|---|---|---|---|---|---|---|---|"
        ])

        start_time = None
        for name, status in named_statuses:
            if start_time is None:
                start_time = self.ledger.formula.get('tasktonic/project/started@', 0)

            for trace in status.get('sparkle_trace', []):
                t_id = f"{trace['id']:03d}"
                tonic = trace['tonic']
                sparkle = trace['sparkle']
                src_obj = trace['source'][0]

                if src_obj:
                    src_str = f"{src_obj.name}.{trace['source'][1]}"
                else:
                    src_str = "TestCode"

                time_in = trace['at_enter']['@']
                relative_time = time_in - start_time
                time_str = f"+{relative_time:.3f}s"

                state_in = trace['at_enter']['state']
                state_out = trace['at_exit']['state']

                lc_in = trace['at_enter'].get('life_cycle', '-')
                lc_out = trace['at_exit'].get('life_cycle', '-')

                duration = trace['at_exit']['@'] - trace['at_enter']['@']

                row = (
                    f"| {time_str} | {t_id} | {tonic} | {sparkle} | {src_str} | "
                    f"{state_in} &rarr; {state_out} | {lc_in} &rarr; {lc_out} | {duration:.4f}s |"
                )
                self._md_document.append(row)

        self._md_document.append("")

        if named_statuses:
            last_status = named_statuses[-1][1]
            stop_conditions = ", ".join(last_status.get('stop_condition', []))
            self._md_document.extend([f"**Stop Conditions Met:** `{stop_conditions}`", ""])

    def md_add_contract_details(self, statuses):
        """Appends a table showing the evaluated contract stop conditions per tonic."""
        named_statuses = self._normalize_statuses(statuses)

        if not named_statuses:
            return

        last_status = named_statuses[-1][1]
        details = last_status.get('contract_details')
        if not details:
            return

        self._md_document.extend([
            "### Contract Evaluation Details",
            f"**Match Count:** {details.get('match_count', 0)} / {details.get('target_count', 'All')}",
            "",
            "| Tonic | Matched Reasons |",
            "|---|---|"
        ])

        for tonic, reasons in details.get('matched_tonics', {}).items():
            reasons_str = ", ".join(reasons)
            self._md_document.append(f"| {tonic} | {reasons_str} |")

        self._md_document.append("")

    def md_add_performance_top(self, statuses, top_n=5):
        """Appends a table of the slowest sparkles across all provided statuses."""
        named_statuses = self._normalize_statuses(statuses)
        timed_traces = []

        for name, status in named_statuses:
            for trace in status.get('sparkle_trace', []):
                duration = trace['at_exit']['@'] - trace['at_enter']['@']
                timed_traces.append((duration, trace))

        if not timed_traces:
            return

        timed_traces.sort(key=lambda x: x[0], reverse=True)
        top_traces = timed_traces[:top_n]

        self._md_document.extend([
            f"### Performance: Top {top_n} Slowest Sparkles",
            "| Duration | Tonic | Sparkle |",
            "|---|---|---|"
        ])

        for duration, trace in top_traces:
            self._md_document.append(f"| {duration:.4f}s | {trace['tonic']} | {trace['sparkle']} |")

        self._md_document.append("")

    def md_add_probe_history(self, statuses, sort_by_tonic=False, filter_tonics=None):
        """
        Appends a table showing the mutations of tracked probes during execution.
        Supports time tracking, sorting, and filtering by tonic name.
        """
        named_statuses = self._normalize_statuses(statuses)
        self._md_document.extend([
            "### Probe Mutations",
            "| Time | Tonic | Sparkle | Probe | Old Value | New Value |",
            "|---|---|---|---|---|---|"
        ])

        if filter_tonics and not isinstance(filter_tonics, list):
            filter_tonics = [filter_tonics]

        mutations = []
        start_time = None

        for name, status in named_statuses:
            if start_time is None:
                start_time = status.get('start@', 0.0)

            for trace in status.get('sparkle_trace', []):
                tonic_name = trace['tonic']

                if filter_tonics:
                    if tonic_name not in filter_tonics:
                        continue

                probes_in = trace['at_enter'].get('probes', {})
                probes_out = trace['at_exit'].get('probes', {})

                time_in = trace['at_enter']['@']
                relative_time = time_in - start_time

                for probe_key in set(probes_in.keys()).union(probes_out.keys()):
                    val_in = probes_in.get(probe_key)
                    val_out = probes_out.get(probe_key)

                    if val_in != val_out:
                        mutations.append({
                            'time': relative_time,
                            'tonic': tonic_name,
                            'sparkle': trace['sparkle'],
                            'probe': probe_key,
                            'val_in': val_in,
                            'val_out': val_out
                        })

        if sort_by_tonic:
            mutations.sort(key=lambda x: (x['tonic'], x['time']))

        if mutations:
            for m in mutations:
                time_str = f"+{m['time']:.3f}s"
                row = (
                    f"| {time_str} | {m['tonic']} | {m['sparkle']} | "
                    f"{m['probe']} | `{m['val_in']}` | `{m['val_out']}` |"
                )
                self._md_document.append(row)
        else:
            self._md_document.append("| - | - | - | No probe mutations detected | - | - |")

        self._md_document.append("")

    def md_get_output(self):
        """Returns the fully compiled markdown document as a string."""
        return "\n".join(getattr(self, '_md_document', ["*No markdown generated.*"]))

    def md_save_to_file(self, filepath):
        """Convenience method to save the markdown directly to a file."""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(self.md_get_output())