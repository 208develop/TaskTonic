# TaskTonic Examples

## `File: examples/device_client_scenarios.md`
# DeviceClient Live Scenario Report

Auto-generated from live `ttDistillerScenario` runs of `DeviceClient` against `SimulatedDevice`. Every scenario asserts strict FIFO order in `SimulatedDevice.sent`.

---

# Test Report: 1. Simple Connect & Transmit 3x

## Scenario 1: Simple Connect, Transmit 3x & Disconnect

The client connects on the first attempt, enters sub-state `connected.transmitting`, transmits three numbered payloads directly, and closes the simulated device cleanly when `ttsc__disconnect` arrives.

### Device Transmit List

Total open attempts: **1**

Recorded entries in `SimulatedDevice.sent`:

1. `>> OPEN DEVICE`
2. `MSG #1`
3. `MSG #2`
4. `MSG #3`
5. `<< DEVICE CLOSED`

### Scenario Steps

| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |
| :--- | :--- | :---: | :---: | :--- |
| `Step` | **Wait for Transmitting & Send 3 Messages** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connected.transmitting']` |
| `Step` | **All 3 Transmitted -> Disconnect** | `PASS` | 1 | `[tonic='DeviceClient', on_log_marker='TX', check=('tx_count', 3)]` |
| `Step` | **Drain to Clean Shutdown** | `PASS` | 1 | `[drain to completion]` |

### State Diagram (`DeviceClient`)

```mermaid
stateDiagram-v2
    [*] --> connecting: ttse__on_start
    connecting --> connected: _tts__attempt_connect
    state connected {
        state ".transmitting" as connected_transmitting
        [*] --> connected_transmitting: ttse__on_enter
    }
    connected --> disconnected: ttsc__disconnect
    disconnected --> [*]: ttsc__finish
```

### State Sequence (`DeviceClient`)

```mermaid
sequenceDiagram
    participant _start as [*]
    participant connecting as [connecting]
    participant connected as [connected]
    participant connected_transmitting as [.transmitting]
    participant disconnected as [disconnected]
    _start-->>connecting: ttse__on_start @0.001s
    connecting-->>connected: _tts__attempt_connect @0.001s
    rect rgba(78, 201, 176, 0.14)
        connected-->>connected_transmitting: ttse__on_enter @0.001s
        connected_transmitting-->>connected: @0.006s
    end
    connected-->>disconnected: ttsc__disconnect @0.006s (+4ms)
    disconnected-->>_start: ttsc__finish @0.006s
```

### State Timeline (`DeviceClient`)

```mermaid
%%{init: {'gantt': {'leftPadding': 233}}}%%
gantt
    title State Timeline - DeviceClient (Layer 0)
    dateFormat HH:mm:ss.SSS
    axisFormat %S.%L
    section ttse__on_start @0.001s
    connecting :active, 00:00:00.001, 100ms
    section _tts__attempt_connect @0.001s
    connected :active, 00:00:00.101, 100ms
    section ↳ ttse__on_enter @0.001s
    ↳ .transmitting :done, 00:00:00.101, 100ms
    section ttsc__disconnect @0.006s
    disconnected :active, 00:00:00.201, 100ms
```

### Full Sparkle & State Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant DeviceDemoApp
    participant DeviceClient
    actor Tester
    DeviceDemoApp->>DeviceDemoApp: ttse__on_start()
    DeviceDemoApp->>DeviceClient: ttse__on_start()
    Note over DeviceClient: STATE [connecting]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Entering connecting state ['CONNECTING_ENTER']
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Device link connected ['CONNECTED']
    Note over DeviceClient: STATE [connected.transmitting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Wait for Transmitting & Send 3 Messages
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃1 ['TX']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃2 ['TX']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃3 ['TX']
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: All 3 Transmitted → Disconnect
    end
    Tester->>DeviceClient: ttsc__disconnect()
    Note right of DeviceClient: Disconnect requested ['DISCONNECT']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [disconnected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: DeviceClient disconnected ['DISCONNECTED']
    DeviceClient->>DeviceClient: ttsc__finish()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [None]
    DeviceClient->>DeviceClient: ttse__on_finishing()
    DeviceClient->>DeviceClient: ttse__on_finished()
    Tester->>DeviceDemoApp: ttsc__finish()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finishing()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finished()
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Drain to Clean Shutdown
    end
```

---

# Test Report: 2. Connect With 2 Retries

## Scenario 2: Connect With 2 Retries & Backoff

The simulated device rejects the first two `open()` calls with `ConnectionError`. `DeviceClient` catches the error locally, transitions to `reconnecting`, schedules non-blocking retry timers (2.0s, then 4.0s), succeeds on attempt 3, resets `retry_delay` back to 2.0s, enters `connected.transmitting`, transmits 3 messages, and disconnects.

### Device Transmit List

Total open attempts: **3**

Recorded entries in `SimulatedDevice.sent`:

1. `>> OPEN DEVICE`
2. `MSG #1`
3. `MSG #2`
4. `MSG #3`
5. `<< DEVICE CLOSED`

### Scenario Steps

| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |
| :--- | :--- | :---: | :---: | :--- |
| `Step` | **Attempt 1 Fails -> Fast-Forward 2.0s** | `PASS` | 1 | `[tonic='DeviceClient', on_state='reconnecting', check=('retry_delay', 2.0)]` |
| `Step` | **Attempt 2 Fails -> Fast-Forward 4.0s** | `PASS` | 1 | `[tonic='DeviceClient', on_state='reconnecting', check=('retry_delay', 4.0)]` |
| `Step` | **Attempt 3 Succeeds -> Send 3 Messages** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connected.transmitting']` |
| `Step` | **All 3 Transmitted -> Disconnect** | `PASS` | 1 | `[tonic='DeviceClient', on_log_marker='TX', check=('tx_count', 3)]` |
| `Step` | **Drain to Clean Shutdown** | `PASS` | 1 | `[drain to completion]` |

### State Diagram (`DeviceClient`)

```mermaid
stateDiagram-v2
    [*] --> connecting: ttse__on_start
    connecting --> reconnecting: _tts__attempt_connect (2x)
    reconnecting --> connecting: ttse__on_tmr_retry_connect (2x)
    connecting --> connected: _tts__attempt_connect
    state connected {
        state ".transmitting" as connected_transmitting
        [*] --> connected_transmitting: ttse__on_enter
    }
    connected --> disconnected: ttsc__disconnect
    disconnected --> [*]: ttsc__finish
```

### State Sequence (`DeviceClient`)

```mermaid
sequenceDiagram
    participant _start as [*]
    participant connecting as [connecting]
    participant reconnecting as [reconnecting]
    participant connected as [connected]
    participant connected_transmitting as [.transmitting]
    participant disconnected as [disconnected]
    _start-->>connecting: ttse__on_start @0.001s
    connecting-->>reconnecting: _tts__attempt_connect @0.001s (+1ms)
    reconnecting-->>connecting: ttse__on_tmr_retry_connect @2.002s (+2.0s)
    connecting-->>reconnecting: _tts__attempt_connect @2.002s (+1ms)
    reconnecting-->>connecting: ttse__on_tmr_retry_connect @6.003s (+4.0s)
    connecting-->>connected: _tts__attempt_connect @6.003s
    rect rgba(78, 201, 176, 0.14)
        connected-->>connected_transmitting: ttse__on_enter @6.003s
        connected_transmitting-->>connected: @6.005s
    end
    connected-->>disconnected: ttsc__disconnect @6.005s (+1ms)
    disconnected-->>_start: ttsc__finish @6.005s
```

### State Timeline (`DeviceClient`)

```mermaid
%%{init: {'gantt': {'leftPadding': 268}}}%%
gantt
    title State Timeline - DeviceClient (Layer 0)
    dateFormat HH:mm:ss.SSS
    axisFormat %M:%S
    tickInterval 2second
    section ttse__on_start @0.001s
    connecting :active, 00:00:00.001, 180ms
    section _tts__attempt_connect @0.001s
    reconnecting :active, 00:00:00.181, 1821ms
    section ttse__on_tmr_retry_connect @2.002s
    connecting :active, 00:00:02.002, 180ms
    section _tts__attempt_connect @2.002s
    reconnecting :active, 00:00:02.182, 3821ms
    section ttse__on_tmr_retry_connect @6.003s
    connecting :active, 00:00:06.003, 180ms
    section _tts__attempt_connect @6.003s
    connected :active, 00:00:06.183, 180ms
    section ↳ ttse__on_enter @6.003s
    ↳ .transmitting :done, 00:00:06.183, 180ms
    section ttsc__disconnect @6.005s
    disconnected :active, 00:00:06.363, 180ms
```

### Full Sparkle & State Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant DeviceDemoApp
    participant DeviceClient
    actor Tester
    DeviceDemoApp->>DeviceDemoApp: ttse__on_start()
    DeviceDemoApp->>DeviceClient: ttse__on_start()
    Note over DeviceClient: STATE [connecting]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Entering connecting state ['CONNECTING_ENTER']
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    Note right of DeviceClient: Connection failed: Simulated link failure ＃1 on sim://ttyUSB0 ['CONN_ERROR']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [reconnecting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Attempt 1 Fails → Fast-Forward 2.0s
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Retrying in 2.0s (cause: Simulated link failure ＃1 on sim://ttyUSB0) ['RETRY_SCHEDULED']
    DeviceClient->>DeviceClient: ttse__on_tmr_retry_connect()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connecting]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Entering connecting state ['CONNECTING_ENTER']
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    Note right of DeviceClient: Connection failed: Simulated link failure ＃2 on sim://ttyUSB0 ['CONN_ERROR']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [reconnecting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Attempt 2 Fails → Fast-Forward 4.0s
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Retrying in 4.0s (cause: Simulated link failure ＃2 on sim://ttyUSB0) ['RETRY_SCHEDULED']
    DeviceClient->>DeviceClient: ttse__on_tmr_retry_connect()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connecting]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Entering connecting state ['CONNECTING_ENTER']
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Device link connected ['CONNECTED']
    Note over DeviceClient: STATE [connected.transmitting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Attempt 3 Succeeds → Send 3 Messages
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃1 ['TX']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃2 ['TX']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃3 ['TX']
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: All 3 Transmitted → Disconnect
    end
    Tester->>DeviceClient: ttsc__disconnect()
    Note right of DeviceClient: Disconnect requested ['DISCONNECT']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [disconnected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: DeviceClient disconnected ['DISCONNECTED']
    DeviceClient->>DeviceClient: ttsc__finish()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [None]
    DeviceClient->>DeviceClient: ttse__on_finishing()
    DeviceClient->>DeviceClient: ttse__on_finished()
    Tester->>DeviceDemoApp: ttsc__finish()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finishing()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finished()
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Drain to Clean Shutdown
    end
```

---

# Test Report: 3. Direct Transmit 1 (Buffer & Flush)

## Scenario 3: Direct Transmit 1 (Buffered During Connect)

Two messages (`MSG #1`, `MSG #2`) arrive while the client is still in state `connecting` and fall back to `ttsc__tmt`, buffering into `tmt_pending`. As soon as the device opens, `ttse_connected__on_enter` switches to sub-state `connected.flushing`, sends both buffered messages one Sparkle at a time, switches to `connected.transmitting`, and transmits `MSG #3` and `MSG #4` directly.

### Device Transmit List

Total open attempts: **1**

Recorded entries in `SimulatedDevice.sent`:

1. `>> OPEN DEVICE`
2. `MSG #1`
3. `MSG #2`
4. `MSG #3`
5. `MSG #4`
6. `<< DEVICE CLOSED`

### Scenario Steps

| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |
| :--- | :--- | :---: | :---: | :--- |
| `Step` | **Send 2 Messages While Connecting** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connecting']` |
| `Step` | **Enter Flushing Sub-State** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connected.flushing']` |
| `Step` | **Flush Complete -> Send 2 Direct Messages** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connected.transmitting']` |
| `Step` | **All 4 Transmitted -> Disconnect** | `PASS` | 1 | `[tonic='DeviceClient', on_log_marker='TX', check=('tx_count', 4)]` |
| `Step` | **Drain to Clean Shutdown** | `PASS` | 1 | `[drain to completion]` |

### State Diagram (`DeviceClient`)

```mermaid
stateDiagram-v2
    [*] --> connecting: ttse__on_start
    connecting --> connected: _tts__attempt_connect
    state connected {
        state ".flushing" as connected_flushing
        state ".transmitting" as connected_transmitting
        [*] --> connected_flushing: ttse__on_enter
        connected_flushing --> connected_transmitting: _tts__flush
    }
    connected --> disconnected: ttsc__disconnect
    disconnected --> [*]: ttsc__finish
```

### State Sequence (`DeviceClient`)

```mermaid
sequenceDiagram
    participant _start as [*]
    participant connecting as [connecting]
    participant connected as [connected]
    participant connected_flushing as [.flushing]
    participant connected_transmitting as [.transmitting]
    participant disconnected as [disconnected]
    _start-->>connecting: ttse__on_start @0.000s
    connecting-->>connected: _tts__attempt_connect @0.001s (+1ms)
    rect rgba(78, 201, 176, 0.14)
        connected-->>connected_flushing: ttse__on_enter @0.001s
        connected_flushing-->>connected_transmitting: _tts__flush @0.002s
        connected_transmitting-->>connected: @0.002s
    end
    connected-->>disconnected: ttsc__disconnect @0.002s (+1ms)
    disconnected-->>_start: ttsc__finish @0.002s
```

### State Timeline (`DeviceClient`)

```mermaid
%%{init: {'gantt': {'leftPadding': 233}}}%%
gantt
    title State Timeline - DeviceClient (Layer 0)
    dateFormat HH:mm:ss.SSS
    axisFormat %S.%L
    section ttse__on_start @0.000s
    connecting :active, 00:00:00.000, 100ms
    section _tts__attempt_connect @0.001s
    connected :active, 00:00:00.100, 200ms
    section ↳ ttse__on_enter @0.001s
    ↳ .flushing :done, 00:00:00.100, 100ms
    section ↳ _tts__flush @0.002s
    ↳ .transmitting :done, 00:00:00.200, 100ms
    section ttsc__disconnect @0.002s
    disconnected :active, 00:00:00.300, 100ms
```

### Full Sparkle & State Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant DeviceDemoApp
    participant DeviceClient
    actor Tester
    DeviceDemoApp->>DeviceDemoApp: ttse__on_start()
    DeviceDemoApp->>DeviceClient: ttse__on_start()
    Note over DeviceClient: STATE [connecting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Send 2 Messages While Connecting
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Entering connecting state ['CONNECTING_ENTER']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Buffered while offline: MSG ＃1 ['BUFFERED']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Buffered while offline: MSG ＃2 ['BUFFERED']
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Device link connected ['CONNECTED']
    Note over DeviceClient: STATE [connected.flushing]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Enter Flushing Sub-State
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Flushing buffered transmissions ['FLUSHING']
    DeviceClient->>DeviceClient: _tts__flush()
    Note right of DeviceClient: Transmitted: MSG ＃1 ['TX']
    DeviceClient->>DeviceClient: _tts__flush()
    Note right of DeviceClient: Transmitted: MSG ＃2 ['TX']
    Note right of DeviceClient: Pending buffer flushed ['FLUSH_DONE']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connected.transmitting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Flush Complete → Send 2 Direct Messages
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃3 ['TX']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃4 ['TX']
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: All 4 Transmitted → Disconnect
    end
    Tester->>DeviceClient: ttsc__disconnect()
    Note right of DeviceClient: Disconnect requested ['DISCONNECT']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [disconnected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: DeviceClient disconnected ['DISCONNECTED']
    DeviceClient->>DeviceClient: ttsc__finish()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [None]
    DeviceClient->>DeviceClient: ttse__on_finishing()
    DeviceClient->>DeviceClient: ttse__on_finished()
    Tester->>DeviceDemoApp: ttsc__finish()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finishing()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finished()
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Drain to Clean Shutdown
    end
```

---

# Test Report: 4. Direct Transmit 2 (Pre-Switch Race)

## Scenario 4: Direct Transmit 2 (Pre-Switch Queue Race)

Tests the subtle pre-switch queue race: `MSG #1` is queued while in `connecting` (buffered before `_tts__attempt_connect`), and `MSG #2` is queued immediately after `ttse_connecting__on_enter` so it sits right behind `_tts__attempt_connect` in the FIFO deque. When `_tts__attempt_connect` succeeds and calls `to_state('connected')`, priority follow-ups run `ttse_connected__on_enter` and enter `connected.flushing` **before** `MSG #2` pops off the deque. Late state binding therefore routes `MSG #2` into `ttsc_connected_flushing__tmt`, appending it behind `MSG #1`, before transitioning to `connected.transmitting` for `MSG #3` and `MSG #4`.

### Device Transmit List

Total open attempts: **1**

Recorded entries in `SimulatedDevice.sent`:

1. `>> OPEN DEVICE`
2. `MSG #1`
3. `MSG #2`
4. `MSG #3`
5. `MSG #4`
6. `<< DEVICE CLOSED`

### Scenario Steps

| Phase / Type | Name | Status | Triggers / Runs | Winning Condition (DNF) |
| :--- | :--- | :---: | :---: | :--- |
| `Step` | **Queue MSG #1 Before Connect Attempt** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connecting']` |
| `Step` | **Queue MSG #2 Right Behind Connect Attempt** | `PASS` | 1 | `[tonic='DeviceClient', on_log_marker='CONNECTING_ENTER']` |
| `Step` | **Flushing Sub-State Intercepts Queued MSG #2** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connected.flushing']` |
| `Step` | **Flush Complete (MSG #1 & #2) -> Send MSG #3 & #4** | `PASS` | 1 | `[tonic='DeviceClient', on_state='connected.transmitting']` |
| `Step` | **All 4 Transmitted -> Disconnect** | `PASS` | 1 | `[tonic='DeviceClient', on_log_marker='TX', check=('tx_count', 4)]` |
| `Step` | **Drain to Clean Shutdown** | `PASS` | 1 | `[drain to completion]` |

### State Diagram (`DeviceClient`)

```mermaid
stateDiagram-v2
    [*] --> connecting: ttse__on_start
    connecting --> connected: _tts__attempt_connect
    state connected {
        state ".flushing" as connected_flushing
        state ".transmitting" as connected_transmitting
        [*] --> connected_flushing: ttse__on_enter
        connected_flushing --> connected_transmitting: _tts__flush
    }
    connected --> disconnected: ttsc__disconnect
    disconnected --> [*]: ttsc__finish
```

### State Sequence (`DeviceClient`)

```mermaid
sequenceDiagram
    participant _start as [*]
    participant connecting as [connecting]
    participant connected as [connected]
    participant connected_flushing as [.flushing]
    participant connected_transmitting as [.transmitting]
    participant disconnected as [disconnected]
    _start-->>connecting: ttse__on_start @0.000s
    connecting-->>connected: _tts__attempt_connect @0.001s
    rect rgba(78, 201, 176, 0.14)
        connected-->>connected_flushing: ttse__on_enter @0.001s
        connected_flushing-->>connected_transmitting: _tts__flush @0.001s
        connected_transmitting-->>connected: @0.002s
    end
    connected-->>disconnected: ttsc__disconnect @0.002s (+1ms)
    disconnected-->>_start: ttsc__finish @0.002s
```

### State Timeline (`DeviceClient`)

```mermaid
%%{init: {'gantt': {'leftPadding': 233}}}%%
gantt
    title State Timeline - DeviceClient (Layer 0)
    dateFormat HH:mm:ss.SSS
    axisFormat %S.%L
    section ttse__on_start @0.000s
    connecting :active, 00:00:00.000, 100ms
    section _tts__attempt_connect @0.001s
    connected :active, 00:00:00.100, 200ms
    section ↳ ttse__on_enter @0.001s
    ↳ .flushing :done, 00:00:00.100, 100ms
    section ↳ _tts__flush @0.001s
    ↳ .transmitting :done, 00:00:00.200, 100ms
    section ↳ _tts__flusha @0.001s
    ↳ .transmitting :done, 00:00:00.200, 100ms
    section ttsc__disconnect @0.002s
    disconnected :active, 00:00:00.300, 100ms
```

### Full Sparkle & State Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant DeviceDemoApp
    participant DeviceClient
    actor Tester
    DeviceDemoApp->>DeviceDemoApp: ttse__on_start()
    DeviceDemoApp->>DeviceClient: ttse__on_start()
    Note over DeviceClient: STATE [connecting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Queue MSG ＃1 Before Connect Attempt
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Entering connecting state ['CONNECTING_ENTER']
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Queue MSG ＃2 Right Behind Connect Attempt
    end
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Buffered while offline: MSG ＃1 ['BUFFERED']
    DeviceClient->>DeviceClient: _tts__attempt_connect()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Device link connected ['CONNECTED']
    Note over DeviceClient: STATE [connected.flushing]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Flushing Sub-State Intercepts Queued MSG ＃2
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: Flushing buffered transmissions ['FLUSHING']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Buffered while flushing: MSG ＃2 ['BUFFERED']
    DeviceClient->>DeviceClient: _tts__flush()
    Note right of DeviceClient: Transmitted: MSG ＃1 ['TX']
    DeviceClient->>DeviceClient: _tts__flush()
    Note right of DeviceClient: Transmitted: MSG ＃2 ['TX']
    Note right of DeviceClient: Pending buffer flushed ['FLUSH_DONE']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [connected.transmitting]
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Flush Complete (MSG ＃1 & ＃2) → Send MSG ＃3 & ＃4
    end
    DeviceClient->>DeviceClient: ttse__on_enter()
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃3 ['TX']
    Tester->>DeviceClient: ttsc__tmt()
    Note right of DeviceClient: Transmitted: MSG ＃4 ['TX']
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: All 4 Transmitted → Disconnect
    end
    Tester->>DeviceClient: ttsc__disconnect()
    Note right of DeviceClient: Disconnect requested ['DISCONNECT']
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [disconnected]
    DeviceClient->>DeviceClient: ttse__on_enter()
    Note right of DeviceClient: DeviceClient disconnected ['DISCONNECTED']
    DeviceClient->>DeviceClient: ttsc__finish()
    DeviceClient->>DeviceClient: ttse__on_exit()
    Note over DeviceClient: STATE [None]
    DeviceClient->>DeviceClient: ttse__on_finishing()
    DeviceClient->>DeviceClient: ttse__on_finished()
    Tester->>DeviceDemoApp: ttsc__finish()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finishing()
    DeviceDemoApp->>DeviceDemoApp: ttse__on_finished()
    rect rgba(86, 156, 214, 0.14)
    Note over Tester: Step Matched: Drain to Clean Shutdown
    end
```


---

## `File: examples/distiller_coffee_machine.py`
```python
# distiller_coffee_machine.py

from TaskTonic import ttFormula, ttTonic, ttTimerRepeat, ttTimerSingleShot


class ControlPanel(ttTonic):
    def __init__(self, name="Panel"):
        super().__init__(name=name)
        self.status_display = "IDLE"

    def ttse__on_start(self):
        self.to_state("ready")

    def ttse_ready__on_enter(self):
        self.status_display = "READY"
        self.log("Display updated: READY", markers=["DISPLAY"], probes={"status": self.status_display})

    def ttsc_ready__press_espresso(self):
        self.status_display = "GRINDING ESPRESSO"
        self.log("Espresso requested", markers=["BTN_ESPRESSO"], probes={"status": self.status_display})
        if self._tt_parent:
            self._tt_parent.ttsc__start_espresso_cycle()

    def ttsc_ready__press_lungo(self):
        self.status_display = "GRINDING LUNGO"
        self.log("Lungo requested", markers=["BTN_LUNGO"], probes={"status": self.status_display})
        if self._tt_parent:
            self._tt_parent.ttsc__start_lungo_cycle()

    def ttsc__update_display(self, text):
        self.status_display = text
        self.log(f"Display updated: {text}", markers=["DISPLAY"], probes={"status": self.status_display})


class WaterTank(ttTonic):
    def __init__(self, name="Tank"):
        super().__init__(name=name)
        self.water_level_ml = 1000.0

    def ttsc__consume(self, amount_ml):
        self.water_level_ml -= amount_ml
        self.log(f"Water consumed: {amount_ml}ml", probes={"level": self.water_level_ml})


class WaterPump(ttTonic):
    def __init__(self, name="Pump"):
        super().__init__(name=name)
        self.pumping = False

    def ttsc__pump_water(self, amount_ml):
        self.pumping = True
        self.log(f"Pump active for {amount_ml}ml", markers=["PUMP_ON"])
        ttTimerSingleShot(seconds=0.5, name="pump_timer")

    def ttse__on_pump_timer(self, info):
        self.pumping = False
        self.log("Pump stopped", markers=["PUMP_OFF"])
        if self._tt_parent:
            self._tt_parent.ttse__on_water_pumped()


class Boiler(ttTonic):
    def __init__(self, name="Boiler"):
        super().__init__(name=name)
        self.current_temp = 20.0
        self.target_temp = 92.0
        self.heater_on = False

    def ttse__on_start(self):
        self.to_state("idle")

    def ttse_idle__on_enter(self):
        self.log("Boiler idle at room temperature", markers=["BOILER_IDLE"])

    def ttsc_idle__heat_up(self):
        self.heater_on = True
        self.to_state("heating")
        self.log("Boiler heating started", markers=["HEATER_ON"])
        ttTimerRepeat(seconds=1.0, name="thermal_loop")

    def ttse_heating__on_enter(self):
        pass

    def ttse_heating__on_thermal_loop(self, info):
        if self.current_temp < self.target_temp:
            self.current_temp = min(self.target_temp, self.current_temp + 15.0)
            self.log(
                f"Boiler heating: {self.current_temp}°C",
                markers=["HEATING_TICK"],
                probes={"temp": self.current_temp},
            )
        if self.current_temp >= self.target_temp:
            self.heater_on = False
            self.to_state("ready")

    def ttse_ready__on_enter(self):
        self.log("Boiler ready at target temperature", markers=["BOILER_READY"], probes={"temp": self.current_temp})
        if self._tt_parent and hasattr(self._tt_parent, "ttse__on_boiler_ready"):
            self._tt_parent.ttse__on_boiler_ready()


class BeanGrinder(ttTonic):
    def __init__(self, name="Grinder"):
        super().__init__(name=name)
        self.grinding = False

    def ttsc__grind(self, duration_sec=1.0):
        self.grinding = True
        self.log("Grinding beans started", markers=["GRIND_ON"])
        ttTimerSingleShot(seconds=duration_sec, name="grind_timer")

    def ttse__on_grind_timer(self, info):
        self.grinding = False
        self.log("Grinding beans finished", markers=["GRIND_OFF"])
        if self._tt_parent:
            self._tt_parent.ttse__on_grinding_finished()


class BrewUnit(ttTonic):
    def __init__(self, name="BrewUnit"):
        super().__init__(name=name)
        self.brewing = False

    def ttsc__brew(self, duration_sec=1.5):
        self.brewing = True
        self.log("Brewing coffee started", markers=["BREW_ON"])
        ttTimerSingleShot(seconds=duration_sec, name="brew_timer")

    def ttse__on_brew_timer(self, info):
        self.brewing = False
        self.log("Brewing coffee finished", markers=["BREW_OFF"])
        if self._tt_parent:
            self._tt_parent.ttse__on_brewing_finished()


class CoffeeMachineOrchestrator(ttTonic):
    def __init__(self, name="CoffeeMachine"):
        super().__init__(name=name)
        self.current_cycle = None

    def ttse__on_start(self):
        self.panel = ControlPanel(name="Panel")
        self.tank = WaterTank(name="Tank")
        self.pump = WaterPump(name="Pump")
        self.boiler = Boiler(name="Boiler")
        self.grinder = BeanGrinder(name="Grinder")
        self.brew_unit = BrewUnit(name="BrewUnit")
        self.to_state("idle")

    def ttse_idle__on_enter(self):
        self.panel.ttsc__update_display("READY")
        self.log("Coffee machine initialized and ready", markers=["MACHINE_READY"])

    def ttsc_idle__start_espresso_cycle(self):
        self.current_cycle = "ESPRESSO"
        self.to_state("grinding")
        self.panel.ttsc__update_display("GRINDING ESPRESSO")
        self.grinder.ttsc__grind(duration_sec=1.0)

    def ttsc_idle__start_lungo_cycle(self):
        self.current_cycle = "LUNGO"
        self.to_state("grinding")
        self.panel.ttsc__update_display("GRINDING LUNGO")
        self.grinder.ttsc__grind(duration_sec=1.5)

    def ttse__on_grinding_finished(self):
        self.panel.ttsc__update_display("HEATING WATER")
        self.to_state("heating")
        self.boiler.ttsc__heat_up()

    def ttse__on_boiler_ready(self):
        self.panel.ttsc__update_display(f"PUMPING WATER FOR {self.current_cycle}")
        self.to_state("pumping")
        self.tank.ttsc__consume(50.0 if self.current_cycle == "ESPRESSO" else 100.0)
        self.pump.ttsc__pump_water(50.0 if self.current_cycle == "ESPRESSO" else 100.0)

    def ttse__on_water_pumped(self):
        self.panel.ttsc__update_display(f"BREWING {self.current_cycle}")
        self.to_state("brewing")
        self.brew_unit.ttsc__brew(duration_sec=1.5 if self.current_cycle == "ESPRESSO" else 2.5)

    def ttse__on_brewing_finished(self):
        self.panel.ttsc__update_display("COFFEE READY")
        self.to_state("idle")
        self.log("Coffee cycle successfully completed", markers=["COFFEE_READY"])


class CoffeeFormula(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "screen_dump",
        }

    def creating_starting_tonics(self):
        self.machine = CoffeeMachineOrchestrator(name="CoffeeMachine")


def test_01_unit_test_boiler():
    class BoilerTestFormula(ttFormula):
        def creating_formula(self):
            return {"tasktonic/distiller": "testing", "tasktonic/distiller/real_time": False}

        def creating_starting_tonics(self):
            self.boiler = Boiler(name="TestBoiler")

    app = BoilerTestFormula.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Boiler Unit Test")
        .add_step("Wait Idle")
        .expect(tonic="TestBoiler", on_state="idle")
        .on_match(
            dassert=("current_temp", 20.0),
            trigger_sparkle=("TestBoiler", "ttsc__heat_up", ()),
        )
        .end_step()
        .add_step("Start Heating")
        .expect(tonic="TestBoiler", on_state="heating")
        .on_match(
            dassert=("heater_on", True),
            fast_forward_sec=7.0,
        )
        .end_step()
        .add_step("Boiler Reaches Ready")
        .expect(tonic="TestBoiler", on_state="ready")
        .on_match(
            dassert=("current_temp", (" >= ", 92.0)),
        )
        .end_step()
    )

    trace = scenario.execute(timeout_sec=3.0)
    assert trace.result() is True

    doc = trace.create_doc("Boiler Unit Report")
    doc.add_step_summary_table()
    doc.add_sequence_diagram(tonics=["TestBoiler"])
    doc.save("boiler_unit_report.md")

    app.finish_distilling(reset_framework=True)


def test_02_unit_test_machine_with_placebo():
    app = CoffeeFormula.brew()
    distiller = app.distiller

    distiller.substitute(Boiler, name="MockBoiler")

    def _reply_boiler_ready(placebo_tonic, dlog):
        dlog("Placebo MockBoiler simulating heating complete, replying boiler ready")
        placebo_tonic.reply_to_base("ttse__on_boiler_ready", ())

    scenario = (
        distiller.create_scenario("Machine Unit Test with Placebo Boiler")
        .add_step("Wait Idle")
        .expect(tonic="CoffeeMachine", on_state="idle")
        .on_match(trigger_sparkle=("CoffeeMachine.Panel", "ttsc__press_espresso", ()))
        .end_step()
        .add_step("Grind Finished, Boiler Called")
        .expect(tonic="MockBoiler", on_sparkle="ttsc__heat_up")
        .on_match(
            call_func=_reply_boiler_ready,
        )
        .end_step()
        .add_step("Brew Completed")
        .expect(tonic="CoffeeMachine", on_log_marker="COFFEE_READY")
        .end_step()
    )

    trace = scenario.execute(timeout_sec=5.0)
    assert trace.result() is True

    doc = trace.create_doc("Machine Unit Report")
    doc.add_step_summary_table()
    doc.add_sequence_diagram(tonics=["CoffeeMachine", "CoffeeMachine.Panel", "MockBoiler"])
    doc.save("machine_unit_report.md")

    app.finish_distilling(reset_framework=True)


def test_03_integration_test_full_coffee_cycle():
    app = CoffeeFormula.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("Full Coffee Machine Integration Test")
            .add_step("Panel Ready & Press Espresso")
                .expect(tonic="CoffeeMachine.Panel", on_state="ready")
                .on_match(
                    trigger_sparkle=("CoffeeMachine.Panel", "ttsc__press_espresso", ()),
                )
                .end_step()
        .add_step("Grinding Espresso")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "GRINDING ESPRESSO")
        .on_match(fast_forward_sec=1.0)
        .end_step()
        .add_step("Heating Water")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "HEATING WATER")
        .on_match(fast_forward_sec=7.0)
        .end_step()
        .add_step("Brewing Espresso")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "BREWING ESPRESSO")
        .on_match(fast_forward_sec=2.0)
        .end_step()
        .add_step("Espresso Ready")
        .expect(tonic="CoffeeMachine", on_log_marker="COFFEE_READY")
        .on_match(trigger_sparkle=("CoffeeMachine.Panel", "ttsc__press_lungo", ()))
        .end_step()
        .add_step("Brewing Lungo")
        .expect(tonic="CoffeeMachine.Panel", on_state="ready", check=lambda ctx: ctx.status_display == "BREWING LUNGO")
        .on_match(fast_forward_sec=3.0)
        .end_step()
        .add_step("Final Finish")
        .expect(tonic="CoffeeMachine", on_log_marker="COFFEE_READY")
        .end_step()
    )

    trace = scenario.execute(timeout_sec=10.0)
    assert trace.result() is True

    doc = trace.create_doc("Coffee Integration Report")
    doc.add_step_summary_table()
    doc.add_sequence_diagram(tonics=["CoffeeMachine", "CoffeeMachine.Panel", "CoffeeMachine.Boiler", "CoffeeMachine.Grinder", "CoffeeMachine.BrewUnit"])
    doc.save("coffee_integration_report.md")

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_01_unit_test_boiler()
    test_02_unit_test_machine_with_placebo()
    test_03_integration_test_full_coffee_cycle()
    print("All coffee machine distiller tests passed successfully!")
```

## `File: examples/distiller_hello_world.py`
```python
# distiller_hello_world.py
from TaskTonic import ttFormula, ttTonic, ttTimerRepeat


class HelloWorld(ttTonic):
    def __init__(self, name=None):
        super().__init__(name=name)
        self.step_cnt = 0

    def ttse__on_start(self):
        self.to_state("init")
        self.to_state("test", layer=1)

    def ttsc_init__start_demo(self):
        ttTimerRepeat(seconds=1.0, name="tm_step")
        self.to_state("hello")

    def ttsc_1_test__start_demo1(self):
        ttTimerRepeat(seconds=0.5, name="tm_step")
        self.to_state("hello")

    def ttse_hello__on_enter(self, parcel):
        self.log(f"Hello world ({parcel})", probes={"step_cnt": self.step_cnt})

    def ttse_hello__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.to_state("welcome")

    def ttse_hello__on_exit(self):
        pass

    def ttse_welcome__on_enter(self):
        self.log("Welcome to TaskTonic", probes={"step_cnt": self.step_cnt})

    def ttse_welcome__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.to_state("ending")

    def ttse_welcome__on_exit(self):
        pass

    def ttse_ending__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.finish()


class myApp(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "screen_text",
        }

    def creating_starting_tonics(self):
        self.dut = HelloWorld(name="dut")


if __name__ == "__main__":
    app = myApp.brew()
    distiller = app.distiller

    scenario = (
        distiller.create_scenario("DISTILLER HELLO WORLD")
        .add_step("Initialisation")
            .expect(tonic="myApp", on_sparkle="ttse__on_start")
            .end_step()
        .add_step("Wait for DUT init and trigger start_demo")
            .expect(tonic="dut", on_state="init")
            .on_match(
                dlog="DUT initialized, starting demo",
                dassert=("step_cnt", 0),
                trigger_sparkle=("dut", "ttsc__start_demo", ()),
            )
            .end_step()
        .add_step("In 'hello', advance clock to reach 'welcome'")
            .expect(tonic="dut", on_state="hello")
            .on_match(
                dassert=("step_cnt", 0),
                fast_forward_sec=1.5,
            )
            .end_step()
        .add_step("In 'welcome', verify counter and advance clock to 'ending'")
            .expect(tonic="dut", on_state="welcome")
            .on_match(
                dassert=[
                    ("step_cnt", 1),
                    ("step_cnt", ("between", 1, 5)),
                ],
                fast_forward_sec=1.5,
            )
            .end_step()
        .add_step("In 'ending', verify counter and advance clock to finish")
            .expect(tonic="dut", on_state="ending")
            .on_match(
                dassert=("step_cnt", (">=", 2)),
                fast_forward_sec=1.5,
            )
            .end_step()
        .add_step("Finishing")
            .expect(tonic="dut", on_sparkle="ttse__on_finished")
            .end_step()
        .add_step("Run till framework completion")
            .end_step()
    )

    trace = scenario.execute(timeout_sec=15.0, step_timeout_sec=.5)
    app.finish_distilling(reset_framework=True)

    if trace.result():
        print("\n[TaskTonic] Scenario succesvol doorlopen!")
    else:
        print("\n[TaskTonic] Scenario is gefaald of getimed-out!")

    doc = (
        trace.create_doc("DISTILLER HELLO WORLD")
        .add_header("Single run to finish", level=2)
        .add_text("Start app and run to the end. Watch trace for output.")
        .add_list(["first", "second", "third"])
        .add_step_summary_table(title="Testing steps")
        .add_screen_log(title="Testing log", colored=True)
        .add_probe_table("step_cnt", tonic_name="dut")
        .add_probe_chart("step_cnt", tonic_name="dut")
        .add_sequence_diagram(tonics=["myApp", "dut"])
        .add_state_diagram("dut")
        .add_state_diagram("dut", layer=1)
        .add_list(trace.for_tonics("dut").get_sparkles(fmt="full"))
    )

    print("\n--- BEGIN MARKDOWN OUTPUT ---")
    print(doc.render())
    print("--- EINDE MARKDOWN OUTPUT ---")
```

## `File: examples/hello_world.py`
```python
from TaskTonic import *

class HelloWorld(ttTonic):
    def __init__(self, name=None, log_mode=None):
        super().__init__(name, log_mode)

    def ttse__on_start(self):
        ttTimerRepeat(seconds=1.5, name='tm_step')
        self.to_state('hello')

    def ttse_hello__on_enter(self):
        self.log('Hello world')

    def ttse_hello__on_tm_step(self, tinfo):
        self.to_state('welcome')

    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.to_state('ending')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.ttsc__finish()

    def ttse__on_finished(self):
        self.log('Finished')


class myApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', 'full'),
        )

    def creating_starting_tonics(self):
        self.mark_crucial(HelloWorld())


if __name__ == '__main__':
    app = myApp().sparkle()
    print('DONE')
    print((app.ledger.sdump()))


```

## `File: examples/kladblok.py`
```python
from collections import deque
from TaskTonic import ttStateParcel, ttTimerParcel, ttTimerSingleShot, ttTonic


class DeviceClient(ttTonic):
    def __init__(self, endpoint: str):
        super().__init__(name="DeviceClient")
        self.endpoint = endpoint
        self.retry_delay = 2.0
        self.tmt_pending = []

    def ttse__on_start(self):
        self.to_state("connecting")

    def ttse_connecting__on_enter(self):
        self._tts__attempt_connect()

    def _tts_connecting__attempt_connect(self):
        try:
            self._open_device_link(self.endpoint)
        except (ConnectionError, OSError) as err:
            self.log(f"Connection failed: {err}", markers=["CONN_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return

        self.retry_delay = 2.0
        self.to_state("connected")

    def ttse_reconnecting__on_enter(self, parcel: ttStateParcel):
        reason = parcel.payload["reason"]
        self.log(f"Retrying in {self.retry_delay:.1f}s (cause: {reason})")
        ttTimerSingleShot(seconds=self.retry_delay, name="retry_connect")
        self.retry_delay = min(self.retry_delay * 2.0, 30.0)

    def ttse_reconnecting__on_tmr_retry_connect(self, parcel: ttTimerParcel):
        self.to_state("connecting")

    # --- Connected: flush pending queue one Sparkle at a time ----------------
    def ttse_connected__on_enter(self):
        if self.tmt_pending:
            # Priority follow-up: runs BEFORE any already-queued ttsc__tmt
            self.to_sub_state("flushing")

    def ttse_connected_flushing__on_enter(self):
        self._tts__flush()

    def _tts_connected_flushing__flush(self):
        if not self.tmt_pending:
            self.to_sub_state(None)
            return

        # Peek first and pop only after success so mid-flush errors lose nothing
        data = self.tmt_pending[0]
        if not self._send_now(data):
            return

        self.tmt_pending.popleft()
        if self.tmt_pending:
            self._tts__flush()
        else:
            self.to_sub_state(None)

    def ttsc_connected_flushing__tmt(self, data):
        # Overrides ttsc_connected__tmt while flushing to preserve FIFO order
        self.tmt_pending.append(data)

    # --- Connected (sub-state None): direct transmit -------------------------
    def ttsc_connected__tmt(self, data):
        if not self._send_now(data):
            self.tmt_pending.append(data)

    # --- Fallback when connecting or reconnecting ----------------------------
    def ttsc__tmt(self, data):
        self.tmt_pending.append(data)

    def _send_now(self, data) -> bool:
        try:
            self._write_to_device(data)
            return True
        except (ConnectionError, OSError) as err:
            self.log(f"Transmit failed: {err}", markers=["TX_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return False

    def _open_device_link(self, endpoint: str):
        # Replace with real device/network handshake
        pass

    def _write_to_device(self, data):
        # Replace with real device/network write
        pass
```

## `File: examples/performance_measure.py`
```python
from TaskTonic import *
import time

class Primary(ttTonic):
    _tt_flavor = {
        # 'catalyst': {'type': ttCatalyst, 'name': 'PriCat'}
    }

    _times = 1_000
    _started = None
    _stopped = None

    def __init__(self, name=None):
        super().__init__(name)
        self.sec = None
        self.times = Primary._times

    def ttse__on_start(self):
        self.sec = Secondary()

    def ttse__on_secondary_rdy(self):
        Primary._started = time.time()
        self.sec.ttsc__process(self.times)

    def ttse__on_processed(self, cnt):
        self.log(f'Result: {cnt}')
        if cnt > 0:
            self.sec.ttsc__process(cnt)
        else:
            Primary._stopped = time.time()
            self.finish()


class Secondary(ttTonic):
    _tt_flavor = {
        'catalyst': {'type': ttCatalyst,'name':'SecCat'}
    }

    def __init__(self, name=None):
        super().__init__(name)

    def ttse__on_start(self):
        self._tt_parent.ttse__on_secondary_rdy()

    def ttsc__process(self, cnt):
        self.log(f'Processing item {cnt}')
        cnt -= 1
        self._tt_parent.ttse__on_processed(cnt)


class myApp(ttFormula):
    _tt_flavor = {
        'log_mode': 'full',
    }
    def creating_formula(self):
        return (
            ('tasktonic/distiller/screen_print', True),
            ('tasktonic/distiller/screen_dump', False),
            ('tasktonic/distiller/slow_sparkle_sec', 0.1),
            ('tasktonic/tonic/default_log_mode', 'stealth'),
        )

    def creating_starting_tonics(self):
        self.mark_crucial(Primary())


if __name__ == '__main__':
    print(40*'-='+'-')
    Primary._times = 10_000
    print(f'BEGIN PERFORMANCE MEASURE (count = {Primary._times})')
    print(40*'-='+'-')

    app = myApp()
    app.sparkle()

    print(40*'-='+'-')
    print(f'END PERFORMANCE MEASURE')
    print(f'count =        {Primary._times}')
    print(f'sparkles =     {Primary._times*2}')
    print(f'duration =     {(Primary._stopped - Primary._started):.3f}')
    print(f'sparkles/sec = {(Primary._times*2)/(Primary._stopped - Primary._started):.2f}')
    print(40*'-='+'-')



```

## `File: examples/state_aware_device_client_demo.py`
```python
"""TaskTonic Example: Resilient DeviceClient with FIFO Flushing & Retries.

Demonstrates:
1. Simple connect, enter connected.transmitting, 3x transmit, disconnect.
2. Connect with 2 failed attempts (2.0s and 4.0s virtual-time backoff) before success.
3. Direct transmit 1: 2 messages buffered during connecting, flushed in connected.flushing,
   then 2 sent in connected.transmitting.
4. Direct transmit 2: 2nd message queued right behind _tts__attempt_connect (pre-switch race),
   proving that priority state follow-ups enter ('connected', 'flushing') before queued
   commands execute, preserving strict FIFO transmit order.

Outputs live FULL traces to the terminal and writes a combined Markdown report containing
explanations, device transmit lists, all 3 state presentations (State Diagram, State Sequence,
and State Timeline), and full Sparkle sequence diagrams for all scenarios.
"""

from collections import deque
from pathlib import Path
import tempfile

from TaskTonic import (
    ttFormula,
    ttStateParcel,
    ttTimerParcel,
    ttTimerSingleShot,
    ttTonic,
)


# =============================================================================
# 1. EXTERNAL SIMULATED DEVICE (Plain Python class, NOT a ttTonic)
# =============================================================================
class SimulatedDevice:
    """Simulates an external hardware or network device with an observable send log."""

    def __init__(self, fail_open_times: int = 0):
        self.fail_open_times = fail_open_times
        self.open_attempts = 0
        self.is_open = False
        self.sent: list[str] = []

    def open(self, endpoint: str):
        self.open_attempts += 1
        if self.open_attempts <= self.fail_open_times:
            raise ConnectionError(
                f"Simulated link failure #{self.open_attempts} on {endpoint}"
            )
        self.is_open = True
        self.sent.append(">> OPEN DEVICE")

    def transmit(self, data: str):
        if not self.is_open:
            raise ConnectionError("Cannot transmit while device is closed")
        self.sent.append(data)

    def close(self):
        if self.is_open:
            self.is_open = False
            self.sent.append("<< DEVICE CLOSED")


# =============================================================================
# 2. DEVICE CLIENT TONIC (2D Sub-States: flushing -> transmitting + Backoff)
# =============================================================================
class DeviceClient(ttTonic):
    """Manages connection retries, FIFO transmit buffering, and graceful disconnect."""

    def __init__(self, device: SimulatedDevice, endpoint: str = "sim://ttyUSB0"):
        super().__init__(name="DeviceClient")
        self.device = device
        self.endpoint = endpoint
        self.retry_delay = 2.0
        self.tmt_pending: deque[str] = deque()
        self.tx_count = 0

    def ttse__on_start(self):
        self.to_state("connecting")

    def ttse_connecting__on_enter(self):
        self.log("Entering connecting state", markers=["CONNECTING_ENTER"])
        self._tts__attempt_connect()

    def _tts_connecting__attempt_connect(self):
        try:
            self._open_device_link(self.endpoint)
        except (ConnectionError, OSError) as err:
            self.log(f"Connection failed: {err}", markers=["CONN_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return

        self.retry_delay = 2.0
        self.to_state("connected")

    def ttse_reconnecting__on_enter(self, parcel: ttStateParcel):
        reason = parcel.payload["reason"]
        self.log(
            f"Retrying in {self.retry_delay:.1f}s (cause: {reason})",
            markers=["RETRY_SCHEDULED"],
        )
        ttTimerSingleShot(seconds=self.retry_delay, name="retry_connect")
        self.retry_delay = min(self.retry_delay * 2.0, 30.0)

    def ttse_reconnecting__on_tmr_retry_connect(self, parcel: ttTimerParcel):
        self.to_state("connecting")

    # --- Connected: flush pending queue one Sparkle at a time ----------------
    def ttse_connected__on_enter(self):
        self.log("Device link connected", markers=["CONNECTED"])
        if self.tmt_pending:
            # Priority follow-up: runs BEFORE any already-queued ttsc__tmt
            self.to_sub_state("flushing")
        else:
            self.to_sub_state("transmitting")

    def ttse_connected__on_exit(self):
        self._close_device_link()

    def ttse_connected_flushing__on_enter(self):
        self.log("Flushing buffered transmissions", markers=["FLUSHING"])
        self._tts__flush()

    def _tts_connected_flushing__flush(self):
        if not self.tmt_pending:
            self.to_sub_state("transmitting")
            return

        # Peek first and pop only after success so mid-flush errors lose nothing
        data = self.tmt_pending[0]
        if not self._send_now(data):
            return

        self.tmt_pending.popleft()
        if self.tmt_pending:
            self._tts__flush()
        else:
            self.log("Pending buffer flushed", markers=["FLUSH_DONE"])
            self.to_sub_state("transmitting")

    def ttsc_connected_flushing__tmt(self, data: str):
        # Overrides ttsc__tmt while flushing to preserve FIFO order
        self.log(f"Buffered while flushing: {data}", markers=["BUFFERED"])
        self.tmt_pending.append(data)

    # --- Connected (sub-state transmitting): direct transmit -----------------
    def ttsc_connected_transmitting__tmt(self, data: str):
        if not self._send_now(data):
            self.tmt_pending.append(data)

    # --- Fallback when connecting or reconnecting ----------------------------
    def ttsc__tmt(self, data: str):
        self.log(f"Buffered while offline: {data}", markers=["BUFFERED"])
        self.tmt_pending.append(data)

    # --- Disconnect & Teardown -----------------------------------------------
    def ttsc__disconnect(self):
        self.log("Disconnect requested", markers=["DISCONNECT"])
        self.to_state("disconnected")

    def ttse_disconnected__on_enter(self):
        self.log("DeviceClient disconnected", markers=["DISCONNECTED"])
        self.finish()

    def ttse__on_finishing(self):
        self._close_device_link()

    # --- Synchronous Device Helpers ------------------------------------------
    def _send_now(self, data: str) -> bool:
        try:
            self._write_to_device(data)
            self.tx_count += 1
            self.log(
                f"Transmitted: {data}",
                markers=["TX"],
                probes={"tx_count": self.tx_count},
            )
            return True
        except (ConnectionError, OSError) as err:
            self.log(f"Transmit failed: {err}", markers=["TX_ERROR"])
            self.to_state("reconnecting", payload={"reason": str(err)})
            return False

    def _open_device_link(self, endpoint: str):
        self.device.open(endpoint)

    def _write_to_device(self, data: str):
        self.device.transmit(data)

    def _close_device_link(self):
        self.device.close()


# =============================================================================
# 3. FORMULA (Testing Mode with Live FULL Terminal Output)
# =============================================================================
class DeviceDemoFormula(ttFormula):
    """Boots DeviceClient connected to the supplied SimulatedDevice."""

    def __init__(self, device: SimulatedDevice, endpoint: str = "sim://ttyUSB0"):
        super().__init__(name="DeviceDemoApp")
        self.device = device
        self.endpoint = endpoint

    def creating_formula(self):
        return {
            "tasktonic/project/name": "DeviceClientDemo",
            "tasktonic/distiller": "testing",
            "tasktonic/distiller/real_time": False,
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "FULL",
        }

    def creating_starting_tonics(self):
        self.client = DeviceClient(
            device=self.device,
            endpoint=self.endpoint,
        )


# =============================================================================
# 4. MARKDOWN REPORT HELPERS
# =============================================================================
def _render_trace_doc(doc) -> str:
    """Renders a ttDistillerTraceDoc to a Markdown string cleanly."""
    if hasattr(doc, "render"):
        return doc.render()
    if hasattr(doc, "to_markdown"):
        return doc.to_markdown()

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir) / "section.md"
        doc.save(str(tmp_path))
        return tmp_path.read_text(encoding="utf-8")


def _format_device_log_markdown(device: SimulatedDevice) -> str:
    """Formats SimulatedDevice.sent as a clean Markdown numbered list."""
    lines = [
        f"Total open attempts: **{device.open_attempts}**",
        "",
        "Recorded entries in `SimulatedDevice.sent`:",
        "",
    ]
    for index, entry in enumerate(device.sent, start=1):
        lines.append(f"{index}. `{entry}`")
    return "\n".join(lines)


def _build_scenario_markdown(
    title: str,
    explanation: str,
    trace,
    device: SimulatedDevice,
) -> str:
    """Builds the Markdown section for one completed scenario run."""
    doc = (
        trace.create_doc()
        .add_header(title, level=2)
        .add_text(explanation)
        .add_header("Device Transmit List", level=3)
        .add_text(_format_device_log_markdown(device))
        .add_step_summary_table(title="Scenario Steps")
        .add_state_diagram(
            "DeviceClient",
            layer=0,
            title="State Diagram (`DeviceClient`)",
            label_mode="count",
        )
        .add_state_sequence(
            "DeviceClient",
            title="State Sequence (`DeviceClient`)",
        )
        .add_state_timeline(
            "DeviceClient",
            title="State Timeline (`DeviceClient`)",
        )
        .add_sequence_diagram(
            title="Full Sparkle & State Sequence Diagram",
            include_steps=True,
            include_system_sparkles=False,
        )
    )
    return _render_trace_doc(doc).strip()


# =============================================================================
# 5. THE FOUR SCENARIOS
# =============================================================================
def run_scenario_1_simple() -> str:
    """Scenario 1: Connect immediately, transmit 3x in connected.transmitting, disconnect."""
    print("\n" + "=" * 80)
    print("SCENARIO 1: Simple Connect, Transmit 3x & Disconnect")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=0)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("1. Simple Connect & Transmit 3x")
        .add_step("Wait for Transmitting & Send 3 Messages")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dlog="Connected (transmitting)! Fast-forwarding 0.5s and sending MSG #1..#3...",
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #1",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #2",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
            ],
        )
        .end_step()
        .add_step("All 3 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 3),
        )
        .on_match(
            dlog="3 messages sent. Fast-forwarding 1.0s and requesting disconnect...",
            fast_forward_sec=1.0,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        assert device.open_attempts == 1
        explanation = (
            "The client connects on the first attempt, enters sub-state "
            "`connected.transmitting`, transmits three numbered payloads "
            "directly, and closes the simulated device cleanly when "
            "`ttsc__disconnect` arrives."
        )
        return _build_scenario_markdown(
            title="Scenario 1: Simple Connect, Transmit 3x & Disconnect",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


def run_scenario_2_with_retries() -> str:
    """Scenario 2: Fail open 2x with virtual-time backoff (2s, 4s), succeed on 3rd."""
    print("\n" + "=" * 80)
    print("SCENARIO 2: Connect With 2 Failed Attempts & Exponential Backoff")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=2)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("2. Connect With 2 Retries")
        .add_step("Attempt 1 Fails -> Fast-Forward 2.0s")
        .expect(
            tonic="DeviceClient",
            on_state="reconnecting",
            check=("retry_delay", 2.0),
        )
        .on_match(
            dlog="Attempt 1 failed; fast-forwarding 2.0s for retry...",
            fast_forward_sec=2.0,
        )
        .end_step()
        .add_step("Attempt 2 Fails -> Fast-Forward 4.0s")
        .expect(
            tonic="DeviceClient",
            on_state="reconnecting",
            check=("retry_delay", 4.0),
        )
        .on_match(
            dlog="Attempt 2 failed; fast-forwarding 4.0s for retry...",
            fast_forward_sec=4.0,
        )
        .end_step()
        .add_step("Attempt 3 Succeeds -> Send 3 Messages")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dassert=("retry_delay", 2.0),
            dlog="Connected on attempt 3! Sending 3 numbered messages...",
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #1",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #2",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
            ],
        )
        .end_step()
        .add_step("All 3 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 3),
        )
        .on_match(
            dlog="3 messages sent. Fast-forwarding 1.5s and requesting disconnect...",
            fast_forward_sec=1.5,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        assert device.open_attempts == 3
        explanation = (
            "The simulated device rejects the first two `open()` calls with "
            "`ConnectionError`. `DeviceClient` catches the error locally, "
            "transitions to `reconnecting`, schedules non-blocking retry "
            "timers (2.0s, then 4.0s), succeeds on attempt 3, resets "
            "`retry_delay` back to 2.0s, enters `connected.transmitting`, "
            "transmits 3 messages, and disconnects."
        )
        return _build_scenario_markdown(
            title="Scenario 2: Connect With 2 Retries & Backoff",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


def run_scenario_3_direct_tmt_1() -> str:
    """Scenario 3: Send 2x during connecting (buffered), then 2x in transmitting."""
    print("\n" + "=" * 80)
    print("SCENARIO 3: Direct Transmit 1 (2x While Connecting, 2x After Flush)")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=0)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("3. Direct Transmit 1 (Buffer & Flush)")
        .add_step("Send 2 Messages While Connecting")
        .expect(tonic="DeviceClient", on_state="connecting")
        .on_match(
            dlog="Sending MSG #1 and MSG #2 while still connecting...",
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #1",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #2",)),
            ],
        )
        .end_step()
        .add_step("Enter Flushing Sub-State")
        .expect(tonic="DeviceClient", on_state="connected.flushing")
        .on_match(
            dassert=("tx_count", 0),
            dlog="Entered connected.flushing to drain MSG #1 and MSG #2...",
        )
        .end_step()
        .add_step("Flush Complete -> Send 2 Direct Messages")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dassert=("tx_count", 2),
            dlog="Entered connected.transmitting; sending MSG #3 and MSG #4...",
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #4",)),
            ],
        )
        .end_step()
        .add_step("All 4 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 4),
        )
        .on_match(
            dlog="4 messages sent in FIFO order. Fast-forwarding 1.0s and disconnecting...",
            fast_forward_sec=1.0,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "MSG #4",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        explanation = (
            "Two messages (`MSG #1`, `MSG #2`) arrive while the client is "
            "still in state `connecting` and fall back to `ttsc__tmt`, "
            "buffering into `tmt_pending`. As soon as the device opens, "
            "`ttse_connected__on_enter` switches to sub-state "
            "`connected.flushing`, sends both buffered messages one Sparkle "
            "at a time, switches to `connected.transmitting`, and transmits "
            "`MSG #3` and `MSG #4` directly."
        )
        return _build_scenario_markdown(
            title="Scenario 3: Direct Transmit 1 (Buffered During Connect)",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


def run_scenario_4_direct_tmt_2_race() -> str:
    """Scenario 4: 2nd transmit queued right behind _tts__attempt_connect (pre-switch race)."""
    print("\n" + "=" * 80)
    print("SCENARIO 4: Direct Transmit 2 (Pre-Switch Queue Race Protection)")
    print("=" * 80)

    device = SimulatedDevice(fail_open_times=0)
    app = DeviceDemoFormula.brew(device=device)

    scenario = (
        app.distiller.create_scenario("4. Direct Transmit 2 (Pre-Switch Race)")
        .add_step("Queue MSG #1 Before Connect Attempt")
        .expect(tonic="DeviceClient", on_state="connecting")
        .on_match(
            dlog="Queuing MSG #1 while connecting (runs before connect)...",
            trigger_sparkle=("DeviceClient", "ttsc__tmt", ("MSG #1",)),
        )
        .end_step()
        .add_step("Queue MSG #2 Right Behind Connect Attempt")
        .expect(tonic="DeviceClient", on_log_marker="CONNECTING_ENTER")
        .on_match(
            dlog=(
                "Queuing MSG #2 right behind _tts__attempt_connect "
                "(already in FIFO queue when state switches to connected)..."
            ),
            trigger_sparkle=("DeviceClient", "ttsc__tmt", ("MSG #2",)),
        )
        .end_step()
        .add_step("Flushing Sub-State Intercepts Queued MSG #2")
        .expect(tonic="DeviceClient", on_state="connected.flushing")
        .on_match(
            dassert=("tx_count", 0),
            dlog=(
                "Priority follow-up entered connected.flushing BEFORE "
                "already-queued MSG #2 executes!"
            ),
        )
        .end_step()
        .add_step("Flush Complete (MSG #1 & #2) -> Send MSG #3 & #4")
        .expect(tonic="DeviceClient", on_state="connected.transmitting")
        .on_match(
            dassert=("tx_count", 2),
            dlog=(
                "MSG #1 and MSG #2 flushed in strict FIFO order; "
                "sending MSG #3 and MSG #4 in connected.transmitting..."
            ),
            fast_forward_sec=0.5,
            trigger_sparkle=[
                ("DeviceClient", "ttsc__tmt", ("MSG #3",)),
                ("DeviceClient", "ttsc__tmt", ("MSG #4",)),
            ],
        )
        .end_step()
        .add_step("All 4 Transmitted -> Disconnect")
        .expect(
            tonic="DeviceClient",
            on_log_marker="TX",
            check=("tx_count", 4),
        )
        .on_match(
            dlog="All 4 messages sent in strict FIFO order. Fast-forwarding 1.0s and disconnecting...",
            fast_forward_sec=1.0,
            trigger_sparkle=("DeviceClient", "ttsc__disconnect", ()),
        )
        .end_step()
        .add_step("Drain to Clean Shutdown")
        .end_step()
    )

    try:
        trace = scenario.execute(timeout_sec=2.0)
        assert trace.result() is True
        expected = [
            ">> OPEN DEVICE",
            "MSG #1",
            "MSG #2",
            "MSG #3",
            "MSG #4",
            "<< DEVICE CLOSED",
        ]
        assert device.sent == expected, f"Unexpected log: {device.sent}"
        explanation = (
            "Tests the subtle pre-switch queue race: `MSG #1` is queued while "
            "in `connecting` (buffered before `_tts__attempt_connect`), and "
            "`MSG #2` is queued immediately after `ttse_connecting__on_enter` "
            "so it sits right behind `_tts__attempt_connect` in the FIFO "
            "deque. When `_tts__attempt_connect` succeeds and calls "
            "`to_state('connected')`, priority follow-ups run "
            "`ttse_connected__on_enter` and enter `connected.flushing` "
            "**before** `MSG #2` pops off the deque. Late state binding "
            "therefore routes `MSG #2` into `ttsc_connected_flushing__tmt`, "
            "appending it behind `MSG #1`, before transitioning to "
            "`connected.transmitting` for `MSG #3` and `MSG #4`."
        )
        return _build_scenario_markdown(
            title="Scenario 4: Direct Transmit 2 (Pre-Switch Queue Race)",
            explanation=explanation,
            trace=trace,
            device=device,
        )
    finally:
        app.finish_distilling(reset_framework=True)


# =============================================================================
# 6. MAIN ENTRY POINT
# =============================================================================
def main():
    sections = [
        run_scenario_1_simple(),
        run_scenario_2_with_retries(),
        run_scenario_3_direct_tmt_1(),
        run_scenario_4_direct_tmt_2_race(),
    ]

    output_path = Path(__file__).with_name("device_client_scenarios.md")
    intro = (
        "# DeviceClient Live Scenario Report\n\n"
        "Auto-generated from live `ttDistillerScenario` runs of "
        "`DeviceClient` against `SimulatedDevice`. Every scenario asserts "
        "strict FIFO order in `SimulatedDevice.sent`.\n"
    )
    report_text = intro + "\n---\n\n" + "\n\n---\n\n".join(sections) + "\n"
    output_path.write_text(report_text, encoding="utf-8", newline="\n")

    print("\n" + "=" * 80)
    print(f"All 4 scenarios PASSED! Report written to: {output_path.resolve()}")
    print("=" * 80)


if __name__ == "__main__":
    main()
```

## `File: examples/core_demos/demo_distiller.py`
```python
import time
from TaskTonic import *


# ==========================================
# 1. DE CLASSES (Met lichte test-optimalisaties)
# ==========================================

class ParentStub(ttTonic):
    _tt_flavor = {'log_mode': 'FULL'}

    def ttse__on_start(self):
        self.to_state('ready')  # Toegevoegd: Startpunt voor de test

    def ttsc__start_dut(self, dut_class):
        # We geven de DUT expliciet een naam voor de test
        self.dut = self.mark_crucial(dut_class(name="Main_DUT"))

    def ttsc__poke_dut(self, value):
        self.dut.ttsc__poke(value)

    def ttse__dut_reaction(self, value):
        self.log(f"DUT Reaction: {value}")


class DUT(ttTonic):
    _tt_flavor = {'log_mode': 'FULL'}

    def ttse__on_start(self):
        # Toegevoegd: Expliciete namen voor gerichte test-targeting
        self.ch_state = self.mark_crucial(StateChild(name="DUT_State"))
        self.ch_catalyst = self.mark_crucial(CatalystChild(name="DUT_Timer"))

    def ttsc__poke(self, value):
        self.log(f"POKED: {value}")
        # Routeer de poke door naar het state child
        self.ch_state.ttsc__poke(value)

    def ttse__ch_state(self, state):
        self.log(f"Child state changed to: {state}", probes={'ch_state': state})

    def ttse__ch_state_finish(self):
        self.log('ch_state_finish', markers=["STATE_DONE"])  # Toegevoegd marker

    def ttse__ch_catalyst(self):
        self.log("CH Catalyst triggered", markers=["TIMER_FIRED"])  # Toegevoegd marker


class StateChild(ttTonic):
    _tt_flavor = {'log_mode': 'FULL'}

    def ttse__on_start(self):
        self.to_state('init')

    def ttse__on_enter(self):
        self.log(f"Entering state: {self._state_layers[0]}")
        self._tt_parent.ttse__ch_state(self._state_layers[0])

    def ttsc_init__poke(self, value):
        self.log(f"POKED init: {value}")
        self.to_state('active')

    def ttsc_active__poke(self, value):
        self.log(f"POKED active: {value}", probes={'active_value': value})
        if value == 10:
            self.to_state('final')

    def ttsc_final__poke(self, value):
        self.log(f"POKED final: {value}")
        self._tt_parent.ttse__ch_state_finish()
        self.finish()


class CatalystChild(ttTonic):
    _tt_flavor = {
        'catalyst': {
            'name': 'CatalystChild',
            'shutdown_mode': ttShutdownMode.AMBIENT,
        },
        'log_mode': 'FULL',
    }

    def ttse__on_start(self):
        # Start een 1-seconde timer in de achtergrond catalyst
        ttTimerRepeat(1, name="tm_interval")

    def ttse__on_tm_interval(self, info):
        self._tt_parent.ttse__ch_catalyst()


# ==========================================
# 2. DE ROOT FORMULA
# ==========================================

class TestApp(ttFormula):
    """Root applicatie puur voor deze test setup."""

    def creating_formula(self):
        return (
            ('tasktonic/distiller/screen_print', True),
            ('tasktonic/distiller/screen_dump', False),
            ('tasktonic/tonic/default_log_mode', 'FULL'),
        )

    def creating_starting_tonics(self):
        self.stub = self.mark_crucial(ParentStub(name="TestParent"))
        # self.stub.ttsc__start_dut(DUT)


# ==========================================
# 3. HET TEST SCRIPT
# ==========================================

def run_integration_test():
    print("\n" + "=" * 60)
    print("=== STARTING DUT INTEGRATION TEST ===")
    print("=" * 60)

    app = TestApp(distiller=True, real_time=False)

    # Bevries de applicatie in virtuele tijd (00:00:00.000)
    distiller = app.distilling(real_time=False)
    scenario = distiller.create_scenario("DUT Lifecycle & Timer Test")

    # STAP 1: Wacht tot Parent klaar is, injecteer dan het commando om DUT te starten
    scenario.add_step("Boot sequence") \
        .expect(tonic="TestParent", on_state="ready") \
        .on_match(
            trigger_sparkle=("TestParent", "ttsc__start_dut", [DUT]),
            dlog="Parent is ready. Triggering DUT startup."
        )

    # STAP 2: Wacht tot de StateChild de 'init' state heeft bereikt
    # We roepen poke(5) aan om hem naar 'active' te forceren
    scenario.add_step("Initialize DUT") \
        .expect(tonic="DUT_State", on_state="init") \
        .on_match(
            trigger_sparkle=("Main_DUT", "ttsc__poke", [5]),
            dlog="DUT initialized. Poking with 5 to transition to 'active'."
        )

    # STAP 3: Zodra we 'active' zijn, spoelen we de virtuele tijd vooruit
    # Dit forceert de ttTimerRepeat in CatalystChild om onmiddellijk af te gaan!
    scenario.add_step("Time Travel Test") \
        .expect(tonic="DUT_State", on_state="active") \
        .on_match(
            fast_forward_sec=1.5,
            dlog="State is active. Fast-forwarding 1.5s to trigger background timer."
        )

    # STAP 4: Wacht op de timer actie, en stuur dan de final poke (10)
    scenario.add_step("Trigger Final") \
        .expect(tonic="Main_DUT", on_log_marker="TIMER_FIRED") \
        .on_match(
            trigger_sparkle=("Main_DUT", "ttsc__poke", [10]),
            dlog="Timer verified! Poking with 10 to transition to 'final'."
        )

    # STAP 5: Wacht tot het kind in 'final' belandt en stuur de afsluitende poke
    scenario.add_step("Finish Sequence") \
        .expect(tonic="DUT_State", on_state="final") \
        .on_match(
            trigger_sparkle=("Main_DUT", "ttsc__poke", [99]),
            dlog="Sending final poke to shut down the state child."
        )

    # Wacht tot Main_DUT de finish marker van de child doorkrijgt
    scenario.add_step("Verify Shutdown") \
        .expect(tonic="Main_DUT", on_log_marker="STATE_DONE")

    try:
        # Pomp de queue synchroon door tot alle stappen voltooid zijn
        print("\n" + "=" * 60)
        trace = scenario.execute(timeout_sec=2, main_catalyst=app.catalyst)

        if trace.result():
            print("\n" + "=" * 60)
            print(f"✅ TEST PASSED: All {len(scenario.steps)} steps executed successfully!")

            # Post-run verificatie op de opgenomen virtuele data
            probes = trace.get_probes('active_value', tonic_name='DUT_State')
            if probes:
                print(f"📊 Captured probe values for 'active_value': {probes}")
        else:
            print("\n❌ TEST FAILED: Timeout reached before scenario completed.")

    finally:
        app.finish_distilling(timeout_sec=2.0, reset_framework=True)


def free_run():
    app = TestApp()
    # app.stub.ttsc__start_dut()
    app.sparkle()


if __name__ == "__main__":
    run_integration_test()
    # free_run()
```

## `File: examples/core_demos/demo_distiller_placebo.py`
```python
# Voorbeeld: test_placebo_substitution.py
from TaskTonic import ttFormula, ttTonic


# =============================================================================
# 1. PRODUCTIECODE (100% ongewijzigd, weet niets van tests of ttPlacebo!)
# =============================================================================
class NetworkDownloader(ttTonic):
    def __init__(self, endpoint_url, retries=3):
        super().__init__(name="NetDownloader")
        self.endpoint_url = endpoint_url
        self.retries = retries

    def ttsc__fetch_payload(self, version_tag):
        # Echte zware socket-code die we tijdens de unit-test van UpdateManager NIET willen draaien
        raise RuntimeError("Real network should not be called during unit test!")


class UpdateManager(ttTonic):
    def ttse__on_start(self):
        # Maakt gewoon NetworkDownloader aan met eigen constructor-argumenten
        self.downloader = NetworkDownloader("https://api.tasktonic.dev", retries=5)
        self.to_state("idle")

    def ttsc_idle__run_update(self):
        self.to_state("downloading")
        self.downloader.ttsc__fetch_payload("v0.3.0")

    def ttse_downloading__on_download_complete(self, data):
        self.log(f"Update {data['version']} installed!", markers=["INSTALLED"])
        self.to_state("completed")


# =============================================================================
# 2. TESTSCRIPT (Substitueert NetworkDownloader door ttPlacebo)
# =============================================================================
class UpdateTestFormula(ttFormula):
    def creating_starting_tonics(self):
        # Vervang NetworkDownloader transparant door een ttPlacebo!
        self.distiller.substitute(NetworkDownloader, name="MockNet")

        # Start de TUT (Tonic Under Test)
        self.tut = UpdateManager(name="UpdaterTUT")


if __name__ == "__main__":
    app = UpdateTestFormula(real_time=False)
    distiller = app.distilling()

    scenario = distiller.create_scenario("Test TUT with Placebo Infusion")

    # Stap 1: Wacht tot TUT in 'idle' staat en geef het commando om te updaten
    scenario.add_step("Trigger Update").expect(
        tonic="UpdaterTUT",
        on_state="idle",
    ).on_match(
        trigger_sparkle=("UpdaterTUT", "ttsc__run_update", ()),
    )

    # Stap 2: Wacht tot de Placebo 'ttsc__fetch_payload' opvangt, en laat de Placebo
    # direct terugpraten naar zijn parent (UpdaterTUT) via 'reply_from_placebo'!
    scenario.add_step("Placebo Intercepts & Replies").expect(
        tonic="MockNet",
        on_sparkle="ttsc__fetch_payload",
    ).on_match(
        reply_from_placebo=(
            "MockNet",
            "ttse__on_download_complete",
            ({"version": "v0.3.0", "ok": True},),
        ),
    )

    # Stap 3: Controleer of de TUT netjes naar 'completed' gaat
    scenario.add_step("Verify Completed").expect(
        tonic="UpdaterTUT",
        on_state="completed",
    )

    trace = scenario.execute(timeout_sec=1.0)
    assert trace.result() is True

    # Je kunt zowel de constructor-argumenten als de Sparkle-argumenten op de Placebo controleren:
    mock_net = app.ledger.get_tonic_by_name("MockNet")
    assert mock_net.init_args == ("https://api.tasktonic.dev",)
    assert mock_net.init_kwargs == {"retries": 5}
    assert trace.get_probes("call_args", tonic_name="MockNet")[0][1] == ("v0.3.0",)

    app.finish_distilling(reset_framework=True)
```

## `File: examples/core_demos/demo_hierarchy.py`
```python
import time
from TaskTonic.ttTonic import ttTonic, ttService
from TaskTonic.ttFormula import ttFormula
from TaskTonic.ttLedger import ttLedger


# --- 1. Demo Services & Tonics ---

class DatabaseService(ttService):
    def ttse__on_start(self):
        print("    [DatabaseService] Started. Connecting to DB...")
        # Automatically attached to PrimaryDB in the Ledger via the current scope
        SocketHandler(name="DbSocket")

    def ttse__on_service_base_added(self, new_client):
        print(f"    [DatabaseService] Welcome new client: {new_client.name}")

    def ttse__on_finished(self):
        print("    [DatabaseService] Shutting down. No clients left.")


class SocketHandler(ttTonic):
    def ttse__on_finished(self):
        print("    [SocketHandler] Socket closed.")


class NormalWidget(ttTonic):
    def ttse__on_finished(self):
        print("    [DashboardWidget] Widget cleaned up.")


class CrucialNetwork(ttTonic):
    def ttse__on_finished(self):
        print("    [NetworkConnection] Crucial Network connection lost (triggering cascade).")


class AppController(ttTonic):
    def ttse__on_start(self):
        self.to_state("init", "wait")

        # Build the component tree
        DatabaseService(name="PrimaryDB")
        NormalWidget(name="DashboardWidget")
        self.mark_crucial(CrucialNetwork(name="NetworkConnection"))

        # Start the work process
        self.ttsc__do_work()

    def ttse_init_wait__on_enter(self):
        print("    [MainController] Entered state (init, wait)")

    def ttsc_init_wait__do_work(self):
        print("    [MainController] Doing specific work while in init/wait.")
        print("\n    >>> Work complete! AppController is initiating self-shutdown...\n")

        # This will trigger the Two-Phase Teardown cascade through the entire Ledger
        self.finish()

    def ttse__on_finished(self):
        print("    [MainController] AppController gracefully shut down.")


# --- 2. The Application Bootstrapper (Ignition Switch) ---

class LocalDemoApp(ttFormula):
    def creating_formula(self):
        """
        Populates the Ledger's Store with configuration data.
        Returns a tuple of key-value pairs.
        """
        return (
            ('tasktonic/project/name', 'TaskTonic V0.3 Automated Demo'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/catalysts', {
                # We define our main execution engine here
                'MainLoop': {'type': 'MainCatalyst', 'auto_start': False, 'is_main': True}
            })
        )

    def creating_starting_tonics(self):
        """
        This is executed cleanly within the execution scope of the Main Catalyst.
        """
        print("\n=== FORMULA IGNITION: BUILDING ROOT TONICS ===")
        AppController(name="MainController")


# --- 3. Main Execution Script ---

if __name__ == "__main__":
    print("=== STARTING TASKTONIC V0.3 ===")

    # 1. Instantiate the formula.
    # This automatically sets up the Ledger, Store, and Catalysts,
    # starts the Root Tonics, and drains the execution queue until empty.
    app = LocalDemoApp()

    # 2. When the script reaches this point, the Catalyst has processed all
    # initializations AND the subsequent teardown cascade, and stopped itself.
    print("\n=== SYSTEM STOPPED ===")

    # Verify that the Ledger is completely clean
    ledger = ttLedger()
    print("Final Ledger State (Should be completely empty):")
    print(ledger.sdump())
```

## `File: examples/core_demos/settingup_an_app.py`
```python
from TaskTonic import ttFormula, ttTonic

class A(ttTonic):
    def __init__(self):
        ttTonic.__init__(self)
        b=B()
class B(ttTonic):
    def __init__(self):
        ttTonic.__init__(self)
        c=C()
class C(ttTonic):
    def __init__(self):
        ttTonic.__init__(self)

class MyActivity(ttTonic):

    def __init__(self):
        super().__init__(name='MyActivity')
        a=A()
        self.sec_count = 4

    def ttse__on_start(self):
        self.log("MyActivity started")
        self.log(self.ledger.sdump())
        self.ttsc__action()
        self.to_state('init')
        self.ttsc__action()
        self.ttsc__do_something()
        self.ttsc__do_something('after start')
        self.ttsc__do_something(data='after start')
        self.to_state('aa', layer=1)
        self.ttsc__sec_action()

    def ttsc__do_something(self, data=None):
        self.log(f"MyActivity doing something [{data}]")

    def ttsc__action(self):
        self.log("MyActivity action")

    def ttse_init__on_enter(self):
        self.log("MyActivity init")

    def ttsc_init__action(self):
        self.log("MyActivity init action")

    def ttse_init__on_exit(self):
        self.log("MyActivity init exit")

    def ttsc_1_aa__sec_action(self):
        self.sec_count -= 1
        self.log(f"MyActivity[aa] secondary action ({self.sec_count})")
        if self.sec_count:
            self.to_state('bb', layer=1)
            self.ttsc__sec_action()
        else:
            self.finish()

    def ttsc_1_bb__sec_action(self):
        self.log("MyActivity[bb] secondary action")
        self.to_state('aa', layer=1)
        self.ttsc__sec_action()



    def ttse__on_finished(self):
        self.log("MyActivity finished")


class MyTestApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'Mijn Test App v0.3'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/catalysts', {
                'MainLoop': {'type': 'MainCatalyst', 'auto_start': False, 'is_main': True}
            })
        )

    def creating_starting_tonics(self):
        # Hier gaan straks je root tonics gestart worden
        # Bijv: MyRootTonic(name="RootWorker")
        MyActivity()

if __name__ == "__main__":
    app = MyTestApp()
```

## `File: examples/core_demos/simpel_coffee_machine.py`
```python
from TaskTonic import ttTonic, ttFormula, ttTimerRepeat, ttTimerSingleShot

class CoffeeMachine(ttTonic):
    """
    Demonstrates the essence of TaskTonic: Non-blocking, state-driven,
    and event-reactive components using late state binding.
    """
    def __init__(self, coffee_type="Espresso", **kwargs):
        super().__init__(**kwargs)
        self.coffee_type = coffee_type
        self.water_temp = 24
        self.water_level = 100


    def ttse__on_start(self):
        machine_settings = self.ledger.formula.at('module/machine')
        self.to_state('heater_off', layer=1) # run simulation
        ttTimerRepeat(seconds=machine_settings.get('sim_period', 1.0), name='tm_sim_tick')
        ttTimerSingleShot(seconds=2.3, on_trigger=self.ttsc__brew)
        ttTimerSingleShot(seconds=20, on_trigger=self.ttsc__turn_off)
        # Dos: Use on_start for clean initialization and transitioning to a default state.
        self.log(f"Starting Coffee Machine. Ready to brew {self.coffee_type}.")
        self.to_state('idle')

    # --- STATE: IDLE ---
    def ttse_idle__on_enter(self):
        self.log("Machine is IDLE and waiting for commands.")

    def ttsc_idle__brew(self, _=None):
        # Dos: Restrict commands to specific states. This cannot be called while brewing.
        if self.water_level < 20:
            self.log("Not enough water! Please refill.")
            self.to_state('error')
            return

        self.log("Brew command received. Heating water...")
        self.water_level -= 20
        self.to_state('heating')

    # --- STATE: HEATING ---
    def ttse_heating__on_enter(self):
        # Dos: Use Timers instead of time.sleep() to prevent blocking the Catalyst!
        # The naming convention automatically routes expiration to ttse__on_tm_heating_done
        # ttTimerSingleShot(seconds=2.0, name='tm_heating_done')
        self.to_sub_state('on')

    def ttse_heating_on__on_enter(self):
        self.log("Heater on...")
        self.ttsc__heater_on()

    def ttse_heating_on__new_water_temp(self, temp):
        self.log(f"Heating water, now {temp} degrees...")
        if temp >= 80:
            self.to_sub_state('off')

    def ttse_heating_on__on_exit(self):
        self.log("Heater off...")
        self.ttsc__heater_off()

    def ttse_heating_off__new_water_temp(self, temp):
        self.log(f"Heating water, now {temp} degrees...")
        if temp <= 75:
            self.ttse__on_tm_heating_done()

    def ttse_heating__on_tm_heating_done(self, _=None):
        self.log("Water heated to optimal temperature. Starting extraction...")
        self.to_state('brewing')

    # --- STATE: BREWING ---
    def ttse_brewing__on_enter(self):
        ttTimerSingleShot(seconds=3.0, name='tm_brewing_done')

    def ttse_brewing__on_tm_brewing_done(self, timer_info):
        self.log(f"Your {self.coffee_type} is ready! Enjoy.")
        self.to_state('idle')

    # --- STATE: ERROR ---
    def ttse_error__on_enter(self):
        self.log("Machine is in ERROR state. Manual intervention required.")

    def ttsc_error__refill(self):
        self.log("Refilling water tank...")
        self.water_level = 100
        self.to_state('idle')

    # --- GENERIC FALLBACK SPARKLES ---
    def ttsc__turn_off(self, _=None):
        # Generic command available in ALL states (unless overridden by a state-specific sparkle).
        # Dos: Always use ttsc__finish to cleanly shut down the Tonic and free ledger IDs.
        self.log("Shutting down the coffee machine gracefully.")
        self.ttsc__finish()


    # --- SIMULATIE WATER HEATER ---
    # use state layer 1 for simulation
    def ttsc__heater_on(self):
        self.to_state('heater_on', layer=1)

    def ttsc__heater_off(self):
        self.to_state('heater_off', layer=1)

    def ttse_1_heater_on__on_tm_sim_tick(self, _):
        self.water_temp += 5
        self.log(f"HEATING WATER: now {self.water_temp}°C")
        self.ttse__new_water_temp(self.water_temp)

    def ttse_1_heater_off__on_tm_sim_tick(self, _):
        if self.water_temp > 20: self.water_temp -= 2
        self.log(f"WATER: now {self.water_temp}°C", probes={"temp": self.water_temp})
        self.ttse__new_water_temp(self.water_temp)

class CoffeeShopApp(ttFormula):

    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'Coffee Simulator'),
            ('module/machine/sim_period', 0.5),
        )

    def creating_starting_tonics(self):
        # We maken de Barista aan en markeren deze direct als cruciaal
        self.mark_crucial(CoffeeMachine(coffee_type="Cappuccino", name="Barista_01"))


if __name__ == "__main__":
    # Bootstraps the ledger, creates the Main Catalyst, and starts the infinite processing loop.
    CoffeeShopApp().sparkle()
```

## `File: examples/core_demos/simple_machine_demo.py`
```python
import time

from TaskTonic import ttTimerSingleShot
from TaskTonic.ttTonic import ttTonic
from TaskTonic.ttFormula import ttFormula


class CoffeeMachine(ttTonic):
    """A reactive state-machine simulating a coffee maker."""

    _tt_flavor = {
        'log_mode': 'FULL'  # Try setting this to 'STEALTH' to see the logs disappear!
    }

    def ttse__on_start(self):
        self.to_state('idle')
        self.log("Machine is starting up...")
        # time.sleep(0.5)
        self.log("simulate long sparkle..")

    def ttsc__brew(self, coffee_type):
        self.log(f"Incoming order: {coffee_type}", markers=["ORDER"])
        self.coffee_type = coffee_type
        self.to_state('heating')


    def ttse_idle__on_enter(self):
        self.log("Machine is ready for input.")

    def ttse_heating__on_enter(self):
        self.log("Heating water to optimal temperature...", probes={"temp": 20, "pressure": 1.2})
        # Simulate background work by queueing the next state transition
        self.to_sub_state('init')

    def ttse_heating_init__on_enter(self):
        self.log("Starting heating...")
        self.to_sub_state('on')

    def ttse_heating_on__on_enter(self):
        self.log("Water is heating...")
        self.tts__heat(20)

    def tts_heating__heat(self, temp):
        self.log(probes={'temp': temp})
        if temp >= 85:
            self.to_state('brewing')
        else:
            self.tts__heat(temp + 5)

    def ttse_heating__on_exit(self):
        self.log("Water has reached optimal temperature.")
        time.sleep(0.35)
        self.log("simulate long sparkle..")

    def ttse_brewing__on_enter(self):
        self.log(f"Brewing a fresh {self.coffee_type}...", markers=["ACTION"])
        self.to_state('serving')

    def ttse_serving__on_enter(self):
        self.log("Coffee is ready for pickup!", markers=["DONE"])
        self.to_state('idle')
        # We finish the tonic to allow the depleting catalyst to shut down
        self.finish()


class CoffeeShop(ttFormula):
    """The root application formula."""

    def __init__(self, is_testing=False, **kwargs):
        self.is_testing = is_testing
        super().__init__(**kwargs)
        self.machine = None

    def creating_formula(self):
        return(
            ('tasktonic/distiller/screen_print', True),
            ('tasktonic/distiller/screen_dump', False),
            ('tasktonic/distiller/slow_sparkle_sec', 0.1),
            ('tasktonic/tonic/default_log_mode', 'FULL'),
        )

    def creating_starting_tonics(self):
        self.machine = CoffeeMachine(name="Barista_01")
        self.mark_crucial(self.machine)

    def ttse__on_start(self):
        # Simulate a customer pressing the brew button immediately after boot
        if not self.is_testing:
            ttTimerSingleShot(.5, name='stimuli')

    def ttse__on_stimuli(self, _=None):
        # Simulate a customer pressing the brew button immediately after boot
        self.machine.ttsc__brew("Espresso")


def run_production():
    print("\n" + "=" * 60)
    print("=== SCENARIO 1: PRODUCTION RUN (SPARKLING) ===")
    print("=" * 60)

    # 1. Instantiate the formula
    app = CoffeeShop()

    # 2. Sparkle starts the engines, blocks the thread, and handles the teardown automatically
    app.sparkle()

    app.reset_framework() # Reset the framework for the next test

def run_test():
    print("\n" + "=" * 60)
    print("=== SCENARIO 2: TEST RUN (DISTILLING) ===")
    print("=" * 60)

    # 1. Instantiate the formula
    app = CoffeeShop(is_testing=True)

    # 2. Bootstrap the testing engine
    distiller = app.distilling()

    # 3. Create the Fluent Scenario
    scenario = distiller.create_scenario("Flying Espresso Run")

    # 4. Define step 1: Wait for idle state, then inject the brew command
    scenario.add_step("Startup & Order") \
        .expect(tonic="Barista_01", on_state="idle") \
        .on_match(
            trigger_sparkle=("Barista_01", "ttsc__brew", ["Espresso"]),
            dlog="Machine is idle, automatic test-order placed!"
        )

    # 5. Define step 2: Wait for the ORDER marker to confirm processing
    scenario.add_step("Wait for Order") \
        .expect(tonic="Barista_01", on_log_marker="ORDER")

    try:
        # 6. Execute the entire scenario
        trace = scenario.execute(timeout_sec=5.0, main_catalyst=app.catalyst)

        if trace.result():
            app.dlog(
                f"Match found! History contains {len(trace)} traces.\n"
                f"Scenario '{scenario.name}' completed successfully."
            )
            app.dlog(app.ledger.sdump())
        else:
            print("Test failed: Timeout reached.")

    except Exception as e:
        print(f"Test crashed: {e}")

    finally:
        # 7. Graceful shutdown cascade and clean state
        app.finish_distilling(timeout_sec=2.0, reset_framework=True)


if __name__ == "__main__":
    run_production()
    #
    # # Give OS threads a moment to cleanly shut down before starting the test
    # time.sleep(0.5)

    # run_test()
```

## `File: examples/core_demos/stress_test.py`
```python
import time
import threading
from TaskTonic import ttTonic, ttFormula
from TaskTonic.ttCatalyst import ttCatalyst


# --- 1. Stress Test Tonics ---

class DatabaseService(ttTonic):
    _tt_flavor = {
        'scope': 'SERVICE'
    }

    def ttse__on_start(self):
        # We simulate a slow start to maximize the race condition window
        time.sleep(0.1)

    def ttse__on_finished(self):
        pass


class SpamWidget(ttTonic):
    def __init__(self, **kwargs):
        # Define base attributes synchronously to survive extreme async queue spam
        self.counter = 0
        super().__init__(**kwargs)

    def ttse__on_start(self):
        pass

    def ttsc__increment(self):
        # We do some basic math to simulate microscopic load
        self.counter += 1
        _ = 2 ** 10

    def ttse__on_finished(self):
        pass


class DoomedParent(ttTonic):
    def ttse__on_start(self):
        pass

    def ttse__on_finished(self):
        # Hang deliberately in FINISHING to maximize Ghost Child vulnerability
        time.sleep(0.2)


class FragileChild(ttTonic):
    def ttse__on_start(self):
        pass


# --- 2. The Application Bootstrapper ---

class StressTestApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'TaskTonic V0.3 Stress Test & Benchmark'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', 'STEALTH') # STEALTH voorkomt dat console I/O de throughput benchmark vertraagt
        )

    def creating_starting_tonics(self):
        DoomedParent(name="TargetParent")


# --- 3. Attack Vectors (External Threads) ---

def attack_singleton_slam(ledger, engine):
    """Forces multiple threads to simultaneously request the same Service."""
    try:
        # V0.3 Security: External threads MUST declare their target scope!
        with ledger.context.execution_scope(None, engine, "singleton_slam"):
            DatabaseService(name="GlobalDB")
    except Exception as e:
        print(f"    [Thread] Unexpected error in Singleton Slam: {e}")


def attack_spam_and_teardown(ledger, engine, thread_id, iterations):
    """Spams a widget with thousands of sparkles to benchmark the engine."""
    try:
        with ledger.context.execution_scope(None, engine, "external_spam"):
            widget = SpamWidget(name=f"SpamWidget_{thread_id}")

            for _ in range(iterations):
                widget.ttsc__increment()

            widget.finish()
    except Exception as e:
        print(f"    [Thread] Unexpected error in Spam Attack: {e}")


def attack_ghost_children(ledger, engine, parent_id):
    """Attempts to attach children to a parent that is currently tearing down."""
    parent = ledger.get_tonic_by_id(parent_id)
    if not parent:
        return

    try:
        with ledger.context.execution_scope(parent, engine, "ghost_injection"):
            FragileChild(name=f"Ghost_{threading.get_ident()}")
    except RuntimeError:
        # We EXPECT this to fail and be caught by our topological defense!
        print(".", end="", flush=True)
    except Exception as e:
        print(f"\n    [Thread] Unexpected error in Ghost Attack: {e}")


# --- 4. Main Execution ---

if __name__ == "__main__":
    print("=== TASKTONIC V0.3 MULTI-THREAD STRESS TEST & BENCHMARK ===")

    # Bootstrapping the Formula
    app = StressTestApp()
    ledger = app.ledger
    engine = app.catalyst

    # V0.3: Omdat we de test manueel orkestreren (en app.sparkle() niet gebruiken),
    # heffen we de global_freeze handmatig op en starten we de OS thread.
    ttCatalyst._tt_global_freeze = False
    engine.start()

    print("\n[PHASE 1] Executing Singleton Slam (10 threads)...")
    threads = []
    for _ in range(10):
        t = threading.Thread(target=attack_singleton_slam, args=(ledger, engine))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    # Verify Singleton using the updated V0.3 standard method
    db_service = ledger.get_service("GlobalDB")
    if db_service:
        print(f"    SUCCESS: Only one GlobalDB service exists (ID: {db_service.id}).")
    else:
        print("    FAIL: DatabaseService was not created.")

    print("\n[PHASE 2] Executing Throughput Benchmark (10 threads)...")
    SPARKLES_PER_THREAD = 10000
    TOTAL_SPARKLES = 10 * SPARKLES_PER_THREAD

    threads = []
    for i in range(10):
        t = threading.Thread(target=attack_spam_and_teardown, args=(ledger, engine, i, SPARKLES_PER_THREAD))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    print(f"    All {TOTAL_SPARKLES} sparkles have been queued! Engine is processing...")

    print("\n[PHASE 3] Executing Ghost Child Attack (10 threads)...")
    threads = []
    target_parent = ledger.get_tonic_by_name("TargetParent")

    if target_parent:
        target_parent.finish()
        print("    Shield hits: ", end="")
        for _ in range(10):
            t = threading.Thread(target=attack_ghost_children, args=(ledger, engine, target_parent.id))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()
        print("\n    SUCCESS: Ghost child defenses held up against all attacks.")

    # Gracefully finish the GlobalDB service we started in Phase 1
    db_service = ledger.get_service("GlobalDB")
    if db_service:
        db_service.finish()

    print("\n=== INITIATING SYSTEM DRAIN & SPEED TEST ===")
    start_time = time.perf_counter()

    engine.drain_to_completion()

    end_time = time.perf_counter()
    drain_duration = end_time - start_time
    sparkles_per_sec = TOTAL_SPARKLES / drain_duration if drain_duration > 0 else 0

    print("\nFinal Ledger State (Should be completely empty):")
    final_dump = ledger.sdump()
    print(final_dump)

    if "Ledger dump\n" == final_dump.strip() or not ledger.tonics:
        print("\n🏆 STRESS TEST PASSED: 100% CLEAN TEARDOWN UNDER EXTREME LOAD.")
        print(f"🚀 BENCHMARK: Processed ~{TOTAL_SPARKLES} queued sparkles in {drain_duration:.4f} seconds.")
        print(f"⚡ THROUGHPUT: {sparkles_per_sec:.0f} sparkles per second.")
    else:
        print("\n❌ STRESS TEST FAILED: ORPHANS OR ZOMBIES DETECTED IN LEDGER.")
        print(f"🚀 BENCHMARK: Processed ~{TOTAL_SPARKLES} queued sparkles in {drain_duration:.4f} seconds.")
        print(f"⚡ THROUGHPUT: {sparkles_per_sec:.0f} sparkles per second.")
```

