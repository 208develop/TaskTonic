"G:\Mijn Drive\python projects\TaskTonic\.venv\Scripts\python.exe" "G:\Mijn Drive\python projects\TaskTonic\examples\demo_life_cycle.py" 
Tonic 2 has been removed from Catalyst. (left [1, 4, 3, 5])
Tonic 4 has been removed from Catalyst. (left [1, 3, 5])
Tonic 5 has been removed from Catalyst. (left [1, 3])
Tonic 3 has been removed from Catalyst. (left [1])
Tonic 1 has been removed from Catalyst. (left [])
Catalyst[tt_main_catalyst] completed
# DEMO LIFE CYCLE REPORT

**Available Sparkles on DUT:** `['_ttss__complete', '_ttss__on_completion', '_ttss__on_service_base_removed', '_ttss__on_start', '_ttss__remove_service_base', 'ttsc__finish', 'ttsc__stop', 'ttsc__to_state', 'ttse__on_enter', 'ttse__on_exit', 'ttse__on_finished', 'ttse__on_remove_service_base', 'ttse__on_start', 'ttse__on_start_finishing']`

### Initial Ledger Dump

### Ledger Dump
```text
Ledger dump
 - 00[tt_main_catalyst] <ttDistiller> catalyzing:[] 
 |  - 01[TonicUnderTest] <DUT>
 |  |  - 02[02.INF] <INF>
> freed ids set()
> next id 3
> cleanup queue []

```

## 1. Creation Cycle

### Execution Flow
```mermaid
sequenceDiagram
    autonumber
    participant TestCode as TestCode
    participant tt_main_catalyst as tt_main_catalyst
    participant 02_INF as 02.INF
    participant TonicUnderTest as TonicUnderTest
    participant 04_INF as 04.INF
    participant 03_INF as 03.INF
    participant 05_INF as 05.INF

    tt_main_catalyst->>tt_main_catalyst: _ttss__on_start
    tt_main_catalyst->>tt_main_catalyst: ttse__on_start
    02_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    02_INF->>02_INF: _ttss__on_start
    02_INF->>02_INF: ttse__on_start
    TonicUnderTest->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    TonicUnderTest->>TonicUnderTest: _ttss__on_start
    TonicUnderTest->>TonicUnderTest: ttse__on_start
    04_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    04_INF->>04_INF: _ttss__on_start
    04_INF->>04_INF: ttse__on_start
    03_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    03_INF->>03_INF: _ttss__on_start
    03_INF->>03_INF: ttse__on_start
    05_INF->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    05_INF->>05_INF: _ttss__on_start
    05_INF->>05_INF: ttse__on_start
```

### Sparkle Trace Log
| ID | Tonic | Sparkle | Source | State (In &rarr; Out) | Duration |
|---|---|---|---|---|---|
| 000 | tt_main_catalyst | _ttss__on_start | tt_main_catalyst.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttse__on_start | tt_main_catalyst.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 02.INF.__init__ | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | _ttss__on_start | 02.INF.__init__ | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttse__on_start | 02.INF.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | TonicUnderTest.__init__ | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | _ttss__on_start | TonicUnderTest.__init__ | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | ttse__on_start | TonicUnderTest.__init__ | -- &rarr; -- | 0.0003s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 04.INF.__init__ | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | _ttss__on_start | 04.INF.__init__ | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttse__on_start | 04.INF.__init__ | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 03.INF.__init__ | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | _ttss__on_start | 03.INF.__init__ | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttse__on_start | 03.INF.__init__ | -- &rarr; -- | 0.0001s |
| 000 | tt_main_catalyst | _ttss__add_tonic_to_catalyst | 05.INF.__init__ | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | _ttss__on_start | 05.INF.__init__ | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttse__on_start | 05.INF.__init__ | -- &rarr; -- | 0.0000s |

**Stop Conditions Met:** `timeout`

### Probe Mutations
| Tonic | Sparkle | Probe | Old Value | New Value |
|---|---|---|---|---|
| tt_main_catalyst | _ttss__on_start | life_cycle | `10` | `11` |
| 02.INF | _ttss__on_start | life_cycle | `10` | `11` |
| TonicUnderTest | _ttss__on_start | life_cycle | `10` | `11` |
| 04.INF | _ttss__on_start | life_cycle | `10` | `11` |
| 03.INF | _ttss__on_start | life_cycle | `10` | `11` |
| 05.INF | _ttss__on_start | life_cycle | `10` | `11` |

### Intermediate Ledger Dump

### Ledger Dump
```text
Ledger dump
 - 00[tt_main_catalyst] <ttDistiller> catalyzing:[2, 1, 4, 3, 5] 
 |  - 01[TonicUnderTest] <DUT>
 |  |  - 02[02.INF] <INF>
 |  |  - 03[03.INF] <INF>
 |  |  |  - 04[04.INF] <INF>
 |  |  |  - 05[05.INF] <INF>
> freed ids set()
> next id 6
> cleanup queue []

```

## 2. Finish Cycle

### Execution Flow
```mermaid
sequenceDiagram
    autonumber
    participant TestCode as TestCode
    participant TonicUnderTest as TonicUnderTest
    participant 02_INF as 02.INF
    participant 03_INF as 03.INF
    participant 04_INF as 04.INF
    participant 05_INF as 05.INF
    participant tt_main_catalyst as tt_main_catalyst

    TestCode->>TonicUnderTest: ttsc__finish
    TonicUnderTest->>TonicUnderTest: ttse__on_start_finishing
    TonicUnderTest->>02_INF: ttsc__finish
    TonicUnderTest->>03_INF: ttsc__finish
    02_INF->>02_INF: ttse__on_start_finishing
    03_INF->>03_INF: ttse__on_start_finishing
    02_INF->>02_INF: _ttss__complete
    03_INF->>04_INF: ttsc__finish
    03_INF->>05_INF: ttsc__finish
    02_INF->>02_INF: ttse__on_finished
    02_INF->>02_INF: _ttss__on_completion
    02_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    04_INF->>04_INF: ttse__on_start_finishing
    05_INF->>05_INF: ttse__on_start_finishing
    04_INF->>04_INF: _ttss__complete
    05_INF->>05_INF: _ttss__complete
    04_INF->>04_INF: ttse__on_finished
    04_INF->>04_INF: _ttss__on_completion
    04_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    05_INF->>05_INF: ttse__on_finished
    05_INF->>05_INF: _ttss__on_completion
    05_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    05_INF->>03_INF: _ttss__complete
    03_INF->>03_INF: ttse__on_finished
    03_INF->>03_INF: _ttss__on_completion
    03_INF->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    03_INF->>TonicUnderTest: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttsc__finish
    TonicUnderTest->>TonicUnderTest: ttse__on_finished
    TonicUnderTest->>TonicUnderTest: _ttss__on_completion
    TonicUnderTest->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    tt_main_catalyst->>tt_main_catalyst: ttse__on_start_finishing
    TonicUnderTest->>tt_main_catalyst: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttsc__finish
    tt_main_catalyst->>tt_main_catalyst: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttse__on_finished
    tt_main_catalyst->>tt_main_catalyst: _ttss__on_completion
```

### Sparkle Trace Log
| ID | Tonic | Sparkle | Source | State (In &rarr; Out) | Duration |
|---|---|---|---|---|---|
| 001 | TonicUnderTest | ttsc__finish | TestCode | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | ttse__on_start_finishing | TonicUnderTest.ttsc__finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttsc__finish | TonicUnderTest.finish | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttsc__finish | TonicUnderTest.finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttse__on_start_finishing | 02.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttse__on_start_finishing | 03.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | _ttss__complete | 02.INF.finish | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttsc__finish | 03.INF.finish | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttsc__finish | 03.INF.finish | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | ttse__on_finished | 02.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 002 | 02.INF | _ttss__on_completion | 02.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 02.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttse__on_start_finishing | 04.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttse__on_start_finishing | 05.INF.ttsc__finish | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | _ttss__complete | 04.INF.finish | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | _ttss__complete | 05.INF.finish | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | ttse__on_finished | 04.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 004 | 04.INF | _ttss__on_completion | 04.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 04.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | ttse__on_finished | 05.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 005 | 05.INF | _ttss__on_completion | 05.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 05.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | _ttss__complete | 05.INF._ttss__on_completion | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | ttse__on_finished | 03.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 003 | 03.INF | _ttss__on_completion | 03.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | 03.INF._ttss__complete | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | _ttss__complete | 03.INF._ttss__on_completion | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttsc__finish | tt_main_catalyst._ttss__remove_tonic_from_catalyst | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | ttse__on_finished | TonicUnderTest._ttss__complete | -- &rarr; -- | 0.0000s |
| 001 | TonicUnderTest | _ttss__on_completion | TonicUnderTest._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__remove_tonic_from_catalyst | TonicUnderTest._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttse__on_start_finishing | tt_main_catalyst.ttsc__finish | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__complete | TonicUnderTest._ttss__on_completion | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttsc__finish | tt_main_catalyst._ttss__remove_tonic_from_catalyst | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__complete | tt_main_catalyst.finish | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | ttse__on_finished | tt_main_catalyst._ttss__complete | -- &rarr; -- | 0.0000s |
| 000 | tt_main_catalyst | _ttss__on_completion | tt_main_catalyst._ttss__complete | -- &rarr; -- | 0.0000s |

**Stop Conditions Met:** `catalyst finished`

### Performance: Top 3 Slowest Sparkles
| Duration | Tonic | Sparkle |
|---|---|---|
| 0.0000s | 02.INF | _ttss__on_completion |
| 0.0000s | tt_main_catalyst | _ttss__remove_tonic_from_catalyst |
| 0.0000s | TonicUnderTest | ttsc__finish |

### Probe Mutations
| Tonic | Sparkle | Probe | Old Value | New Value |
|---|---|---|---|---|
| TonicUnderTest | ttsc__finish | life_cycle | `11` | `21` |
| TonicUnderTest | ttse__on_start_finishing | life_cycle | `21` | `23` |
| 02.INF | ttsc__finish | life_cycle | `11` | `21` |
| 03.INF | ttsc__finish | life_cycle | `11` | `21` |
| 02.INF | ttse__on_start_finishing | life_cycle | `21` | `22` |
| 03.INF | ttse__on_start_finishing | life_cycle | `21` | `23` |
| 04.INF | ttsc__finish | life_cycle | `11` | `21` |
| 05.INF | ttsc__finish | life_cycle | `11` | `21` |
| 02.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| 04.INF | ttse__on_start_finishing | life_cycle | `21` | `22` |
| 05.INF | ttse__on_start_finishing | life_cycle | `21` | `22` |
| 04.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| 05.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| 03.INF | _ttss__on_completion | life_cycle | `22` | `30` |
| tt_main_catalyst | ttsc__finish | life_cycle | `11` | `21` |
| TonicUnderTest | _ttss__on_completion | life_cycle | `22` | `30` |
| tt_main_catalyst | _ttss__on_completion | life_cycle | `22` | `30` |

### Final Ledger Dump

### Ledger Dump
```text
Ledger dump
> freed ids {0, 1, 2, 3, 4, 5}
> next id 6
> cleanup queue [<ID[-1]EOL INF 02.INF>, <ID[-1]EOL INF 04.INF>, <ID[-1]EOL INF 05.INF>, <ID[-1]EOL INF 03.INF>, <ID[-1]EOL DUT TonicUnderTest>, <ID[-1]EOL ttDistiller tt_main_catalyst>]

```


Process finished with exit code 0
