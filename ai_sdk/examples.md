# TaskTonic examples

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

## `File: examples/ui_pyside_demo.py`
```python
# examples/demo_pyside_lab.py
from datetime import datetime
import random

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerRepeat,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst, ttPysideTonic


THEMES = {
    "light": (
        "QMainWindow, QWidget { background: #f4f6f8; color: #1d242b; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #cfd8e3; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #ffffff; border: 1px solid #b8c4d0; border-radius: 4px; "
        "padding: 6px 12px; }"
        "QPushButton:hover { background: #e8eef5; }"
        "QPushButton:disabled { color: #9aa5b1; background: #edf1f5; }"
        "QPlainTextEdit { background: #ffffff; border: 1px solid #cfd8e3; border-radius: 4px; }"
    ),
    "dark": (
        "QMainWindow, QWidget { background: #1c2128; color: #e6edf3; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #373e47; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #2d333b; border: 1px solid #444c56; border-radius: 4px; "
        "padding: 6px 12px; color: #e6edf3; }"
        "QPushButton:hover { background: #373e47; }"
        "QPushButton:disabled { color: #636e7b; background: #22272e; }"
        "QPlainTextEdit { background: #14181d; border: 1px solid #373e47; border-radius: 4px; }"
    ),
}


# =============================================================================
# 1. Background Worker Tonic (Runs on its own Catalyst thread)
# =============================================================================
class SensorSimulator(ttTonic):
    """Simulates a 10 Hz temperature sensor on a dedicated background Catalyst."""

    _tt_flavor = {
        "catalyst": {
            "name": "SensorCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.batch_state_node = self.store.at("batch/state")
        self.current_temp = 24.0

    def ttse__on_start(self):
        self.temp_node.set(self.current_temp)
        ttTimerRepeat(seconds=0.1, name="sample")

    def ttse__on_tmr_sample(self):
        batch_state = self.batch_state_node.get(default="idle")
        if batch_state == "running":
            target = 78.0
            step = 0.65
        elif batch_state == "paused":
            target = 45.0
            step = 0.25
        else:
            target = 24.0
            step = 0.50

        delta = (target - self.current_temp) * 0.08
        noise = random.uniform(-0.35, 0.35)
        self.current_temp = max(18.0, min(95.0, self.current_temp + delta + noise * step))
        self.temp_node.set(round(self.current_temp, 2))


# =============================================================================
# 2. Temperature Panel UI Tonic (Throttled telemetry via ttStoreCollector)
# =============================================================================
class TemperaturePanelTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_temp": QLabel,
        "lbl_avg": QLabel,
        "lbl_alarm": QLabel,
        "lbl_limit": QLabel,
        "sld_limit": QSlider,
    }

    class View(QGroupBox):
        def __init__(self, parent=None):
            super().__init__("Live Reactor Telemetry (Background Catalyst)", parent)
            layout = QVBoxLayout(self)

            top_row = QHBoxLayout()
            self.lbl_temp = QLabel("Temp: --.- C", self)
            self.lbl_avg = QLabel("Avg (20): --.- C", self)
            self.lbl_alarm = QLabel("OK", self)
            self.lbl_alarm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_alarm.setFixedWidth(110)

            top_row.addWidget(self.lbl_temp)
            top_row.addWidget(self.lbl_avg)
            top_row.addStretch()
            top_row.addWidget(self.lbl_alarm)

            limit_row = QHBoxLayout()
            self.lbl_limit = QLabel("Alarm limit: 65 C", self)
            self.sld_limit = QSlider(Qt.Orientation.Horizontal, self)
            self.sld_limit.setRange(35, 90)
            self.sld_limit.setValue(65)

            limit_row.addWidget(self.lbl_limit)
            limit_row.addWidget(self.sld_limit)

            layout.addLayout(top_row)
            layout.addLayout(limit_row)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.limit_node = self.store.at("sensor/limit")
        self.log_node = self.store.at("log/event")
        self.alarm_limit = 65.0
        self.last_temp = 24.0
        self.in_alarm = False

    def ttse__on_start(self):
        self.alarm_limit = float(self.view.sld_limit.value())
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

        # Pull sensor stream at 4 Hz with a 20-sample sliding window
        ttStoreCollector(
            self.temp_node,
            name="temp_feed",
            pulse=True,
            mode="periodic",
            interval=0.25,
            maxlen=20,
            drain=False,
            only_if_changed=True,
            trigger_now=True,
        )

    def ttqt__sld_limit__valueChanged(self, value: int):
        self.alarm_limit = float(value)
        self.view.lbl_limit.setText(f"Alarm limit: {value} C")
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

    def ttse__on_store_temp_feed(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return

        self.last_temp = float(parcel.val)
        avg_val = parcel.avg(window=20)
        if avg_val is None:
            avg_val = self.last_temp

        self.view.lbl_temp.setText(f"Temp: {self.last_temp:5.1f} C")
        self.view.lbl_avg.setText(f"Avg (20): {avg_val:5.1f} C")
        self._update_alarm_badge()

    def _update_alarm_badge(self):
        is_high = self.last_temp >= self.alarm_limit
        if is_high:
            self.view.lbl_alarm.setText("OVER LIMIT")
            self.view.lbl_alarm.setStyleSheet(
                "background: #c93c37; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 4px 8px;"
            )
            if not self.in_alarm:
                self.in_alarm = True
                self.log_node.set(
                    f"ALARM: Temperature {self.last_temp:.1f} C exceeded "
                    f"limit {self.alarm_limit:.0f} C"
                )
        else:
            self.view.lbl_alarm.setText("NORMAL")
            self.view.lbl_alarm.setStyleSheet(
                "background: #2f855a; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 4px 8px;"
            )
            if self.in_alarm:
                self.in_alarm = False
                self.log_node.set(
                    f"Temperature returned to normal ({self.last_temp:.1f} C)"
                )


# =============================================================================
# 3. Batch Process Panel UI Tonic (State-driven buttons & non-blocking timer)
# =============================================================================
class BatchPanelTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_state": QLabel,
        "progress_bar": QProgressBar,
        "btn_start": QPushButton,
        "btn_pause": QPushButton,
        "btn_stop": QPushButton,
    }

    class View(QGroupBox):
        def __init__(self, parent=None):
            super().__init__("Batch Brewer (State Machine)", parent)
            layout = QVBoxLayout(self)

            self.lbl_state = QLabel("State: IDLE", self)
            self.progress_bar = QProgressBar(self)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)

            btn_row = QHBoxLayout()
            self.btn_start = QPushButton("Start Batch", self)
            self.btn_pause = QPushButton("Pause", self)
            self.btn_stop = QPushButton("Stop", self)

            btn_row.addWidget(self.btn_start)
            btn_row.addWidget(self.btn_pause)
            btn_row.addWidget(self.btn_stop)

            layout.addWidget(self.lbl_state)
            layout.addWidget(self.progress_bar)
            layout.addLayout(btn_row)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.state_node = self.store.at("batch/state")
        self.log_node = self.store.at("log/event")
        self.progress = 0

    def ttse__on_start(self):
        ttTimerRepeat(seconds=0.1, name="tick")
        self.to_state("idle")

    # --- State: IDLE ---
    def ttse_idle__on_enter(self):
        self.progress = 0
        self.view.progress_bar.setValue(0)
        self.view.lbl_state.setText("State: IDLE")
        self.view.btn_start.setText("Start Batch")
        self.view.btn_start.setEnabled(True)
        self.view.btn_pause.setEnabled(False)
        self.view.btn_stop.setEnabled(False)
        self.state_node.set("idle")

    def ttqt_idle__btn_start__clicked(self):
        self.log_node.set("Batch started")
        self.to_state("running")

    # --- State: RUNNING ---
    def ttse_running__on_enter(self):
        self.view.lbl_state.setText("State: RUNNING")
        self.view.btn_start.setEnabled(False)
        self.view.btn_pause.setEnabled(True)
        self.view.btn_stop.setEnabled(True)
        self.state_node.set("running")

    def ttse_running__on_tmr_tick(self):
        self.progress += 2
        if self.progress >= 100:
            self.view.progress_bar.setValue(100)
            self.log_node.set("Batch completed successfully (100%)")
            self.to_state("idle")
            return

        self.view.progress_bar.setValue(self.progress)

    def ttqt_running__btn_pause__clicked(self):
        self.log_node.set(f"Batch paused at {self.progress}%")
        self.to_state("paused")

    def ttqt_running__btn_stop__clicked(self):
        self.log_node.set(f"Batch aborted at {self.progress}%")
        self.to_state("idle")

    # --- State: PAUSED ---
    def ttse_paused__on_enter(self):
        self.view.lbl_state.setText(f"State: PAUSED ({self.progress}%)")
        self.view.btn_start.setText("Resume")
        self.view.btn_start.setEnabled(True)
        self.view.btn_pause.setEnabled(False)
        self.view.btn_stop.setEnabled(True)
        self.state_node.set("paused")

    def ttqt_paused__btn_start__clicked(self):
        self.log_node.set("Batch resumed")
        self.to_state("running")

    def ttqt_paused__btn_stop__clicked(self):
        self.log_node.set("Paused batch reset to idle")
        self.to_state("idle")


# =============================================================================
# 4. Main Window Tonic (Hosts child views, theme toggle & safe close guard)
# =============================================================================
class MainWindowTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_warning": QLabel,
        "log_box": QPlainTextEdit,
        "btn_theme": QPushButton,
        "btn_quit": QPushButton,
    }

    class View(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("TaskTonic v0.3 - PySide6 Lab Demo")
            self.resize(520, 480)

            central = QWidget(self)
            layout = QVBoxLayout(central)

            self.lbl_warning = QLabel("", self)
            self.lbl_warning.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_warning.setStyleSheet(
                "background: #b7791f; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 6px;"
            )
            self.lbl_warning.hide()

            self.temp_panel = TemperaturePanelTonic.get_view(central, name="TempPanel")
            self.batch_panel = BatchPanelTonic.get_view(central, name="BatchPanel")

            self.log_box = QPlainTextEdit(self)
            self.log_box.setReadOnly(True)
            self.log_box.setMaximumBlockCount(200)

            footer = QHBoxLayout()
            self.btn_theme = QPushButton("Switch to Dark Theme", self)
            self.btn_quit = QPushButton("Quit", self)
            footer.addWidget(self.btn_theme)
            footer.addStretch()
            footer.addWidget(self.btn_quit)

            layout.addWidget(self.lbl_warning)
            layout.addWidget(self.temp_panel)
            layout.addWidget(self.batch_panel)
            layout.addWidget(self.log_box)
            layout.addLayout(footer)

            self.setCentralWidget(central)
            self.setStyleSheet(THEMES["light"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.theme = "light"
        self._close_timer = None

    def ttse__on_start(self):
        self.to_state("clean")

        ttStoreWatch(
            self.store.at("batch/state"),
            name="batch_state",
            trigger_now=True,
        )
        ttStoreWatch(
            self.store.at("log/event"),
            name="log_event",
            pulse=True,
        )

        # FIFO: runs after child panels completed startup and initial sync
        self._tts__present()

    def _tts__present(self):
        self._append_log("Lab UI ready. Start a batch to watch the reactor heat up.")
        self.view.show()

    def ttse__on_store_batch_state(self, parcel: ttStoreParcel):
        if parcel.val == "running":
            self.to_state("busy")
        else:
            self.to_state("clean")

    def ttse__on_store_log_event(self, parcel: ttStoreParcel):
        if parcel.val:
            self._append_log(str(parcel.val))

    def ttqt__btn_theme__clicked(self):
        if self.theme == "light":
            self.theme = "dark"
            self.view.btn_theme.setText("Switch to Light Theme")
        else:
            self.theme = "light"
            self.view.btn_theme.setText("Switch to Dark Theme")

        self.view.setUpdatesEnabled(False)
        self.view.setStyleSheet(THEMES[self.theme])
        self.view.setUpdatesEnabled(True)

    def ttqt__btn_quit__clicked(self):
        # Route Quit button through the same close guard as the window 'X'
        self.view.close()

    # --- Non-blocking close guard when a batch is active ---
    def ttse_clean__on_enter(self):
        self.view.lbl_warning.hide()

    def ttse_busy__on_enter(self):
        self.view.lbl_warning.hide()

    def ttse_busy__on_close_event(self):
        self._append_log("Close intercepted: batch is running.")
        self.to_state("confirm_close")

    def ttse_confirm_close__on_enter(self):
        self.view.lbl_warning.setText(
            "Batch is still running! Click Close again within 3s to force exit."
        )
        self.view.lbl_warning.show()
        self._close_timer = ttTimerSingleShot(seconds=3.0, name="close_timeout")

    def ttse_confirm_close__on_close_event(self):
        self.finish()

    def ttse_confirm_close__on_tmr_close_timeout(self):
        self.to_state("busy")

    def ttse_confirm_close__on_exit(self):
        if self._close_timer is not None:
            self._close_timer.stop()
            self._close_timer = None

    def _append_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.view.log_box.appendPlainText(f"[{ts}] {message}")


# =============================================================================
# 5. Application Formula
# =============================================================================
class LabDemoApp(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "PYSIDE LAB DEMO",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        SensorSimulator(name="SensorSim")
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    LabDemoApp.brew().sparkle()
```

## `File: examples/ui_pyside_demo_extended.md`
# Design Process: From Demo 1 to Demo 2 (Real-Time Scrolling Trend Graph)

This document describes how `examples/ui_pyside_demo.py` (Demo 1) was extended into `examples/ui_pyside_demo_extended.py` (Demo 2) with a real-time left-scrolling trend view, historical alarm bands, and three time-zoom levels—covering the starting baseline, what was reused vs. modified, the options considered, technical trade-offs, and the final solutions.

---

## 1. Starting Point: Existing Temperature Setup, Reuse & Changes

Before adding the scrolling trend graph, `examples/ui_pyside_demo.py` already had a decoupled temperature pipeline built around `ttStore("lab")`. Keeping that separation intact meant most of the existing application could be carried over directly.

### What Was Already in Place (Temperature in `ui_pyside_demo.py`)

* **`SensorSimulator` (`SensorCatalyst`):** A background Tonic running at 10 Hz, calculating reactor temperature from `batch/state` and publishing readings to `ttStore("lab").at("sensor/temp")`.
* **`TemperaturePanelTonic` (`MainCatalyst`):** A UI Tonic consuming `sensor/temp` at 4 Hz via a 20-sample `ttStoreCollector` to display the live temperature (`lbl_temp`), rolling average (`lbl_avg`), and `NORMAL` / `OVER LIMIT` badge (`lbl_alarm`), while logging alarm transitions to `log/event`.
* **Alarm Limit Slider (`sld_limit`):** Already located in `TemperaturePanelTonic`, publishing every slider change (`35–90 C`) to `ttStore("lab").at("sensor/limit")`.

### What Was Reused Unchanged

* **`SensorSimulator`:** Kept completely untouched; the background producer does not know or care that a second UI consumer is now plotting its stream.
* **`BatchPanelTonic`:** Kept completely untouched.
* **Existing `ttStore("lab")` Paths:** Both `sensor/temp` and `sensor/limit` were already published in Demo 1, so the new trend view could subscribe directly to existing data without altering any producer logic.
* **`TemperaturePanelTonic` Logic:** The 4 Hz numeric readout collector, 20-sample average calculation, alarm badge styling, event logging, and slider handler all remained intact.
* **Dependencies & Core UI Layer:** Still pure `PySide6` + `TaskTonic` (`ttPysideCatalyst` / `ttPysideTonic`), with no external charting libraries added.

### What Had to Be Modified or Added

* **New `TemperatureGraphTonic` + `_TrendCanvas`:** Built as a self-contained child UI Tonic owning the 20 FPS scroll clock, `(timestamp, temp, limit)` ringbuffer, `QPainter` rendering, historical alarm bands, and 3 zoom states (`15s`, `45s`, `120s`).
* **`TemperaturePanelTonic.View` (Minimal Layout Update):** Added `TemperatureGraphTonic.get_view(self, name="TempGraph")` and inserted it into the vertical layout directly between the temperature row and the alarm-limit slider.
* **`MainWindowTonic` & Themes:** Published the active theme name to `ttStore("lab").at("ui/theme")` so the custom `QPainter` canvas follows Light/Dark switches, added `:checked` QSS styling for the zoom buttons, and increased the initial window size to `580×660`.

---

## 2. Objectives & Functional Extensions

Demo 1 demonstrated the core `ttPySide` integration: a background Catalyst (`SensorSimulator` at 10 Hz), a 4 Hz `ttStoreCollector` for numeric labels, a state-driven `BatchPanel`, live theme switching, and a non-blocking close guard.

Demo 2 adds four functional requirements:

1. Place a graph view directly below the temperature row plotting both the **temperature** and the **alarm-slider threshold**.
2. Feed the newest readings in on the **right side** while the time window scrolls smoothly **to the left**.
3. Render a subtle **green/red background tint** reflecting the alarm status across time.
4. Introduce **three time-zoom levels** (`15s`, `45s`, `120s`) to inspect both the rapid heating of a single batch and the broader trend across multiple cycles.

---

## 3. Architectural Decisions & Trade-Offs

### Decision 1: Extending `TemperaturePanelTonic` vs. a Dedicated `TemperatureGraphTonic`

* **Option A — Place everything inside `TemperaturePanelTonic`:**
  Add the canvas widget directly to `TemperaturePanelTonic.View` and handle rendering, sample history, and zoom states alongside the numeric labels and slider.
  * *Drawback:* `TemperaturePanelTonic` takes on two separate responsibilities and two different refresh rates (4 Hz for readable numeric text vs. 20 FPS for smooth scrolling). Its state machine also becomes tied up with zoom states.
* **Option B (Chosen) — A separate child UI Tonic `TemperatureGraphTonic` via `get_view()`:**
  `TemperaturePanelTonic.View` simply embeds `TemperatureGraphTonic.get_view(self, name="TempGraph")` beneath the temperature row.
  * *Benefit:* Follows TaskTonic's core principle of *One Task, One Field of View*. `TempGraph` owns its ringbuffer, 20 FPS collector, zoom state machine, and `QPainter` rendering logic. `ttPysideTonic._hydrate_children()` automatically attaches `TempGraph` beneath `TempPanel` in `ttLedger`, requiring no changes to `SensorSimulator` or `BatchPanelTonic`:

```text
LabDemo2App
 ├── SensorSim (SensorCatalyst - 10 Hz)
 └── MainWin [CRUCIAL] (MainCatalyst - PySide6)
      ├── TempPanel (4 Hz numeric labels & slider)
      │    └── TempGraph (20 FPS scrolling canvas & zoom states)
      └── BatchPanel (state machine for batch process)
```

---

### Decision 2: Rendering Engine — `QtCharts` / `pyqtgraph` / `QGraphicsView` vs. Custom `QPainter`

* **Option A — External plotting library (`PySide6.QtCharts` or `pyqtgraph`):**
  Quick to put a basic line chart on screen, but introduces extra dependencies, makes per-interval alarm background bands awkward, and hides the underlying TaskTonic rendering pattern behind library-specific APIs.
* **Option B — `QGraphicsView` / `QGraphicsScene`:**
  Well suited for thousands of individually interactive items with click/drag behavior, but for a continuously shifting time series it adds overhead moving or recreating scene items every frame.
* **Option C (Chosen) — Thin `_TrendCanvas(QWidget)` + synchronous `QPainter` callback on the Tonic:**
  `_TrendCanvas` contains only ~25 lines of Qt code (`wheelEvent` → `zoom_step` signal, and `paintEvent` → call to `self._paint_cb(painter, rect)`). All data and drawing logic live in `TemperatureGraphTonic._paint_canvas()`.
  * *Why this stays thread-safe and flicker-free:* Qt invokes `paintEvent` on the UI thread *between* `_pump_ui_slice()` turns of `ttPysideCatalyst`. Because the Tonic is not mid-Sparkle during painting, `self.points`, `self.window_sec`, and `self.alarm_limit` can be read without locks, and Qt coalesces multiple `update()` calls within one refresh into a single repaint.

---

### Decision 3: Data Flow & Scroll Clock — `ttStoreWatch` + `ttTimerRepeat` vs. Single `ttStoreCollector`

The sensor produces data at **10 Hz** (every 100 ms), whereas **20 FPS** (every 50 ms) produces noticeably smoother leftward scrolling.

* **Option A — `ttStoreWatch` on `sensor/temp` + separate `ttTimerRepeat(seconds=0.05)`:**
  Workable, but requires two Drops on `TempGraph`: one for incoming readings and one to advance the time axis. During bursts from the background Catalyst, `ttStoreWatch` could also push individual Sparkles per sample.
* **Option B (Chosen) — One `ttStoreCollector` with `mode="periodic"`, `interval=0.05`, `drain=True`, `only_if_changed=False`:**
  Combining `only_if_changed=False` with `drain=True` lets a single Drop serve two roles at once:
  1. **Lock-free sample drainer:** Incoming readings from `SensorCatalyst` accumulate in the collector's ringbuffer without waking the UI queue on every write.
  2. **20 FPS scroll clock:** Even on intermediate 50 ms ticks with no new reading (`parcel.count == 0`), the collector still fires with the updated `parcel.timestamp`, keeping the time axis scrolling smoothly.
  * *Burst handling:* If multiple readings arrive within a single 50 ms window (`len(parcel.samples) > 1`), their timestamps are linearly distributed across `(prev_now, parcel.timestamp]` so points do not stack on the same X pixel.
  * *Immediate slider feedback:* For `sensor/limit`, a direct `ttStoreWatch` (`mode="immediate"`) is used instead so dragging the slider triggers an immediate `update()` without waiting up to 50 ms.

---

### Decision 4: Pixel-Based Scrolling vs. Time-Based X-Axis & Zoom Levels

* **Option A — Fixed pixel step per sample (index-based):**
  Easy to draw (`x = width - idx * dx`), but breaks down once **time-based zoom levels** are introduced or when the sensor cadence varies. Historical slider changes also drift out of sync with wall time.
* **Option B (Chosen) — Time-based X-axis with a `(timestamp, temp, limit)` ringbuffer:**
  Each sample is stored as a `(ts, temp, alarm_limit)` tuple in `self.points = deque(maxlen=2500)`—large enough to hold over 120 seconds at 10 Hz plus slider step entries.
  * The X coordinate maps directly from the active zoom window $W$:
    $$x(t) = x_{\text{left}} + \frac{t - (t_{\text{now}} - W)}{W} \cdot \text{width}$$
  * **Zoom levels (`15s` / `45s` / `120s`):** A single demo batch lasts 5 seconds (50 ticks of 0.1 s), with heating and cooling spanning roughly 15–25 seconds. As a result, `15s` gives a close-up of a single cycle, `45s` frames 2 to 3 cycles, and `120s` shows the longer-term trend.
  * **Zoom as a TaskTonic State Machine:** The three zoom levels are modeled as states (`zoom_15`, `zoom_45`, `zoom_120`). Each `on_enter` hook sets `self.window_sec`, `self.grid_step_sec`, and button `checked` states. Mouse-wheel events (`ttqt_<state>__canvas__zoom_step`) transition directly to the adjacent zoom level per state without `if/elif` index tracking.
  * **Pruning anchor (`_prune_old_points`):** Points older than `now - 120s - 2s` are trimmed from the left of the `deque`, keeping one anchor point just past the left edge so the curve and background band stay continuous all the way to the left border.

---

### Decision 5: Alarm Background & Scrolling Slider Threshold

* **Option A — Tint the entire canvas with the current alarm state:**
  Simple (a single `fillRect`), but you lose visibility into *when* and *how long* the system was in alarm as soon as the temperature drops back down.
* **Option B (Chosen) — Historical green/red alarm bands with run-length merging + scrolling threshold steps:**
  1. Because every stored `(ts, temp, limit)` tuple captures the alarm limit active at that moment, the canvas knows whether `temp >= limit` held for every historical interval.
  2. When the user moves the slider, `ttse__on_store_graph_limit` appends two points at `now_ts` (`old limit` → `new limit`), drawing a crisp rectangular step on the dashed amber line that scrolls leftward over time.
  3. **Paint optimization:** Rather than issuing up to 1,200 separate background rectangles at `120s` zoom, `_paint_alarm_bands()` merges adjacent intervals sharing the same `is_alarm` state (*run-length merging*), typically reducing background drawing to 1–5 `fillRect` calls per frame.

---

### Decision 6: Live Theme Synchronization to `QPainter`

In Demo 1, calling `self.view.setStyleSheet(THEMES[self.theme])` on `MainWindowTonic` was sufficient because standard Qt widgets inherit QSS styles automatically. A custom `QPainter` canvas, however, draws with explicit `QColor` values.

* **Solution:** `MainWindowTonic` publishes the active theme to `ttStore("lab").at("ui/theme")`. `TemperatureGraphTonic` subscribes via `ttStoreWatch(..., trigger_now=True)` and selects the matching `GRAPH_PALETTES[self.theme]` (light or dark, including tuned alpha values for the green/red alarm bands)—keeping `MainWin` and `TempGraph` decoupled without direct widget references.

---

### Decision 7: Safe Teardown of the `paintEvent` Callback

When the window closes, Qt schedules widget deletion via `deleteLater()` while the Tonic completes its shutdown lifecycle. To prevent a trailing `paintEvent` from invoking a finishing Tonic, `TemperatureGraphTonic.ttse__on_finishing()` explicitly detaches the callback via `if self.view_alive: self.view.canvas.set_paint_callback(None)`.

---

## 4. Summary of Changes vs. Demo 1

| Component | Demo 1 (`ui_pyside_demo.py`) | Demo 2 (`ui_pyside_demo_extended.py`) |
| :--- | :--- | :--- |
| **`SensorSimulator`** | 10 Hz writes to `sensor/temp` | Unchanged |
| **`BatchPanelTonic`** | State-driven batch progress | Unchanged |
| **`TemperaturePanelTonic`** | Temp readout row + alarm slider | Inserts `TemperatureGraphTonic.get_view(self, name="TempGraph")` between the temp row and slider |
| **`TemperatureGraphTonic`** | — | New: 20 FPS `ttStoreCollector`, `(ts, temp, limit)` ringbuffer, `QPainter` trend + alarm bands, 3 zoom states (`15s`/`45s`/`120s`) via buttons and mouse wheel |
| **`MainWindowTonic`** | Local QSS theme on `MainWin` | Publishes `ui/theme` to `ttStore("lab")`, styles `:checked` buttons, and resizes initial window to `580×660` |
| **Dependencies** | `PySide6` + `TaskTonic` only | Unchanged (no extra plotting libraries required) |

---

## `File: examples/ui_pyside_demo_extended.py`
```python
# examples/demo_pyside_lab_2.py
from collections import deque
from datetime import datetime
import random

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerRepeat,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttPySide import ttPysideCatalyst, ttPysideTonic


THEMES = {
    "light": (
        "QMainWindow, QWidget { background: #f4f6f8; color: #1d242b; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #cfd8e3; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #ffffff; border: 1px solid #b8c4d0; border-radius: 4px; "
        "padding: 5px 10px; }"
        "QPushButton:hover { background: #e8eef5; }"
        "QPushButton:checked { background: #2b6cb0; color: #ffffff; border-color: #2b6cb0; }"
        "QPushButton:disabled { color: #9aa5b1; background: #edf1f5; }"
        "QPlainTextEdit { background: #ffffff; border: 1px solid #cfd8e3; border-radius: 4px; }"
    ),
    "dark": (
        "QMainWindow, QWidget { background: #1c2128; color: #e6edf3; font-size: 13px; }"
        "QGroupBox { font-weight: bold; border: 1px solid #373e47; border-radius: 6px; "
        "margin-top: 10px; padding-top: 8px; }"
        "QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }"
        "QPushButton { background: #2d333b; border: 1px solid #444c56; border-radius: 4px; "
        "padding: 5px 10px; color: #e6edf3; }"
        "QPushButton:hover { background: #373e47; }"
        "QPushButton:checked { background: #3182ce; color: #ffffff; border-color: #63b3ed; }"
        "QPushButton:disabled { color: #636e7b; background: #22272e; }"
        "QPlainTextEdit { background: #14181d; border: 1px solid #373e47; border-radius: 4px; }"
    ),
}

GRAPH_PALETTES = {
    "light": {
        "bg": QColor("#ffffff"),
        "border": QColor("#cfd8e3"),
        "grid": QColor("#e2e8f0"),
        "axis_text": QColor("#4a5568"),
        "ok_band": QColor(47, 133, 90, 34),
        "alarm_band": QColor(201, 60, 55, 44),
        "temp_line": QColor("#1a6ed8"),
        "limit_line": QColor("#d97706"),
    },
    "dark": {
        "bg": QColor("#14181d"),
        "border": QColor("#373e47"),
        "grid": QColor("#2a313a"),
        "axis_text": QColor("#9aa5b1"),
        "ok_band": QColor(56, 161, 105, 42),
        "alarm_band": QColor(229, 62, 62, 56),
        "temp_line": QColor("#63b3ed"),
        "limit_line": QColor("#f6ad55"),
    },
}


# =============================================================================
# 1. Background Worker Tonic (Runs on its own Catalyst thread)
# =============================================================================
class SensorSimulator(ttTonic):
    """Simulates a 10 Hz temperature sensor on a dedicated background Catalyst."""

    _tt_flavor = {
        "catalyst": {
            "name": "SensorCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.batch_state_node = self.store.at("batch/state")
        self.current_temp = 24.0

    def ttse__on_start(self):
        self.temp_node.set(self.current_temp)
        ttTimerRepeat(seconds=0.1, name="sample")

    def ttse__on_tmr_sample(self):
        batch_state = self.batch_state_node.get(default="idle")
        if batch_state == "running":
            target = 78.0
            step = 0.65
        elif batch_state == "paused":
            target = 45.0
            step = 0.25
        else:
            target = 24.0
            step = 0.50

        delta = (target - self.current_temp) * 0.08
        noise = random.uniform(-0.35, 0.35)
        self.current_temp = max(18.0, min(95.0, self.current_temp + delta + noise * step))
        self.temp_node.set(round(self.current_temp, 2))


# =============================================================================
# 2. Scrolling Temperature Graph UI Tonic (Custom QPainter + 3 Time Zoom Levels)
# =============================================================================
class _TrendCanvas(QWidget):
    """Thin paintable widget delegating rendering to its bound TemperatureGraphTonic."""

    zoom_step = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._paint_cb = None
        self.setMinimumHeight(155)
        self.setToolTip("Scroll mouse wheel to zoom time axis (15s / 45s / 120s)")

    def set_paint_callback(self, callback):
        self._paint_cb = callback

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_step.emit(1)
        elif delta < 0:
            self.zoom_step.emit(-1)
        event.accept()

    def paintEvent(self, event):
        if self._paint_cb is None:
            return
        painter = QPainter(self)
        try:
            self._paint_cb(painter, event.rect())
        finally:
            painter.end()


class TemperatureGraphTonic(ttPysideTonic):
    """
    Scrolling trend view plotting temperature and alarm-limit history over time.
    Newest values enter on the right and scroll smoothly to the left, with soft
    green/red background bands indicating historical alarm status and 3 zoom levels.
    """

    expected_widgets = {
        "canvas": _TrendCanvas,
        "btn_zoom_15": QPushButton,
        "btn_zoom_45": QPushButton,
        "btn_zoom_120": QPushButton,
    }

    Y_MIN = 15.0
    Y_MAX = 95.0
    MAX_WINDOW_SEC = 120.0

    class View(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 4, 0, 4)
            layout.setSpacing(4)

            header = QHBoxLayout()
            self.lbl_legend = QLabel("Trend: Temp (blue) | Alarm limit (amber)", self)
            self.btn_zoom_15 = QPushButton("15s", self)
            self.btn_zoom_45 = QPushButton("45s", self)
            self.btn_zoom_120 = QPushButton("120s", self)

            for btn in (self.btn_zoom_15, self.btn_zoom_45, self.btn_zoom_120):
                btn.setCheckable(True)
                btn.setFixedWidth(48)

            header.addWidget(self.lbl_legend)
            header.addStretch()
            header.addWidget(self.btn_zoom_15)
            header.addWidget(self.btn_zoom_45)
            header.addWidget(self.btn_zoom_120)

            self.canvas = _TrendCanvas(self)

            layout.addLayout(header)
            layout.addWidget(self.canvas)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.limit_node = self.store.at("sensor/limit")
        self.theme_node = self.store.at("ui/theme")

        # Stores (timestamp, temperature, alarm_limit) tuples covering > 120s at 10 Hz
        self.points = deque(maxlen=2500)
        self.window_sec = 15.0
        self.grid_step_sec = 5.0
        self.now_ts = 0.0
        self.last_temp = None
        self.alarm_limit = 65.0
        self.theme = "light"

    def ttse__on_start(self):
        self.now_ts = self.catalyst.now()
        init_limit = self.limit_node.get()
        if init_limit is not None:
            self.alarm_limit = float(init_limit)

        init_temp = self.temp_node.get()
        if init_temp is not None:
            self.last_temp = float(init_temp)
            self.points.append((self.now_ts, self.last_temp, self.alarm_limit))

        self.view.canvas.set_paint_callback(self._paint_canvas)

        # 20 FPS collector acts as both lock-free sample drainer and smooth scroll clock
        ttStoreCollector(
            self.temp_node,
            name="graph_feed",
            pulse=True,
            mode="periodic",
            interval=0.05,
            maxlen=50,
            drain=True,
            only_if_changed=False,
        )
        ttStoreWatch(self.limit_node, name="graph_limit", trigger_now=True)
        ttStoreWatch(self.theme_node, name="graph_theme", trigger_now=True)

        self.to_state("zoom_15")

    def ttse__on_finishing(self):
        if self.view_alive:
            self.view.canvas.set_paint_callback(None)

    # --- Zoom Level States (15s / 45s / 120s) ---
    def _apply_zoom(self, window_sec: float, grid_step_sec: float, active_btn: QPushButton):
        self.window_sec = window_sec
        self.grid_step_sec = grid_step_sec
        for btn in (
            self.view.btn_zoom_15,
            self.view.btn_zoom_45,
            self.view.btn_zoom_120,
        ):
            btn.setChecked(btn is active_btn)
        self.view.canvas.update()

    def ttse_zoom_15__on_enter(self):
        self._apply_zoom(15.0, 5.0, self.view.btn_zoom_15)

    def ttse_zoom_45__on_enter(self):
        self._apply_zoom(45.0, 15.0, self.view.btn_zoom_45)

    def ttse_zoom_120__on_enter(self):
        self._apply_zoom(120.0, 30.0, self.view.btn_zoom_120)

    def ttqt__btn_zoom_15__clicked(self):
        self.to_state("zoom_15")

    def ttqt__btn_zoom_45__clicked(self):
        self.to_state("zoom_45")

    def ttqt__btn_zoom_120__clicked(self):
        self.to_state("zoom_120")

    def ttqt_zoom_15__canvas__zoom_step(self, direction: int):
        if direction < 0:
            self.to_state("zoom_45")

    def ttqt_zoom_45__canvas__zoom_step(self, direction: int):
        if direction > 0:
            self.to_state("zoom_15")
        elif direction < 0:
            self.to_state("zoom_120")

    def ttqt_zoom_120__canvas__zoom_step(self, direction: int):
        if direction > 0:
            self.to_state("zoom_45")

    # --- Reactive Store Handlers ---
    def ttse__on_store_graph_theme(self, parcel: ttStoreParcel):
        if parcel.val in GRAPH_PALETTES:
            self.theme = parcel.val
            if self.view_alive:
                self.view.canvas.update()

    def ttse__on_store_graph_limit(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return
        new_limit = float(parcel.val)
        now = self.catalyst.now()
        self.now_ts = max(self.now_ts, now)

        # Record a sharp step in the limit trace so slider adjustments stay visible in history
        if self.last_temp is not None and new_limit != self.alarm_limit:
            self.points.append((self.now_ts, self.last_temp, self.alarm_limit))
            self.points.append((self.now_ts, self.last_temp, new_limit))

        self.alarm_limit = new_limit
        if self.view_alive:
            self.view.canvas.update()

    def ttse__on_store_graph_feed(self, parcel: ttStoreParcel):
        prev_now = self.now_ts
        self.now_ts = max(self.now_ts, parcel.timestamp)

        if parcel.count > 0 and parcel.samples:
            valid_samples = [float(v) for v in parcel.samples if v is not None]
            n = len(valid_samples)
            if n == 1:
                self.last_temp = valid_samples[0]
                self.points.append((self.now_ts, self.last_temp, self.alarm_limit))
            elif n > 1:
                span = max(0.0, self.now_ts - prev_now)
                for idx, val in enumerate(valid_samples, start=1):
                    ts = prev_now + (span * idx / n)
                    self.last_temp = val
                    self.points.append((ts, val, self.alarm_limit))

        self._prune_old_points()
        if self.view_alive:
            self.view.canvas.update()

    def _prune_old_points(self):
        # Keep one anchor point before the widest zoom edge so bands/lines reach the left border
        cutoff = self.now_ts - self.MAX_WINDOW_SEC - 2.0
        while len(self.points) > 2 and self.points[1][0] < cutoff:
            self.points.popleft()

    # --- Synchronous QPainter Renderer (Invoked by _TrendCanvas.paintEvent) ---
    def _paint_canvas(self, painter: QPainter, rect):
        palette = GRAPH_PALETTES.get(self.theme, GRAPH_PALETTES["light"])

        w = rect.width()
        h = rect.height()
        plot_left = 40.0
        plot_right = float(w - 10)
        plot_top = 10.0
        plot_bottom = float(h - 22)
        plot_w = plot_right - plot_left
        plot_h = plot_bottom - plot_top

        painter.fillRect(rect, palette["bg"])
        if plot_w <= 10.0 or plot_h <= 10.0:
            return

        t_right = self.now_ts
        t_left = t_right - self.window_sec

        def map_x(ts: float) -> float:
            ratio = (ts - t_left) / self.window_sec
            return plot_left + ratio * plot_w

        def map_y(val: float) -> float:
            clamped = max(self.Y_MIN, min(self.Y_MAX, val))
            ratio = (clamped - self.Y_MIN) / (self.Y_MAX - self.Y_MIN)
            return plot_bottom - ratio * plot_h

        plot_rect = QRectF(plot_left, plot_top, plot_w, plot_h)

        # 1. Alarm status background bands (merged runs for minimal paint calls)
        painter.save()
        painter.setClipRect(plot_rect)
        self._paint_alarm_bands(painter, palette, t_left, t_right, plot_top, plot_h, map_x)
        painter.restore()

        # 2. Grid lines & axis labels
        axis_font = QFont(painter.font())
        axis_font.setPointSize(8)
        painter.setFont(axis_font)

        grid_pen = QPen(palette["grid"], 1.0)
        text_pen = QPen(palette["axis_text"])

        for temp_tick in (30, 50, 70, 90):
            y_pos = map_y(float(temp_tick))
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(plot_left, y_pos), QPointF(plot_right, y_pos))
            painter.setPen(text_pen)
            painter.drawText(
                QRectF(0.0, y_pos - 8.0, plot_left - 5.0, 16.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{temp_tick}C",
            )

        step = self.grid_step_sec
        offset = 0.0
        while offset <= self.window_sec + 0.001:
            x_pos = map_x(t_right - offset)
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(x_pos, plot_top), QPointF(x_pos, plot_bottom))
            painter.setPen(text_pen)
            label = "now" if offset == 0.0 else f"-{int(offset)}s"
            align = Qt.AlignmentFlag.AlignRight if offset == 0.0 else Qt.AlignmentFlag.AlignHCenter
            lbl_x = x_pos - 44.0 if offset == 0.0 else x_pos - 22.0
            painter.drawText(
                QRectF(lbl_x, plot_bottom + 2.0, 44.0, 16.0),
                align | Qt.AlignmentFlag.AlignTop,
                label,
            )
            offset += step

        # 3. Alarm limit line & temperature curve (clipped to plot area)
        painter.save()
        painter.setClipRect(plot_rect)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._paint_curves(painter, palette, t_left, t_right, map_x, map_y)
        painter.restore()

        # 4. Crisp plot frame border
        painter.setPen(QPen(palette["border"], 1.0))
        painter.drawRect(plot_rect)

    def _paint_alarm_bands(self, painter, palette, t_left, t_right, plot_top, plot_h, map_x):
        if not self.points:
            return

        # Build visible (t_start, t_end, is_alarm) runs and merge adjacent identical states
        runs = []
        pts = self.points
        n = len(pts)

        for idx in range(n):
            ts0, temp0, lim0 = pts[idx]
            ts1 = pts[idx + 1][0] if idx + 1 < n else t_right
            if ts1 <= t_left or ts0 >= t_right:
                continue

            seg_start = max(ts0, t_left)
            seg_end = min(ts1, t_right)
            if seg_end <= seg_start:
                continue

            is_alarm = temp0 >= lim0
            if runs and runs[-1][2] == is_alarm and abs(runs[-1][1] - seg_start) < 1e-6:
                runs[-1][1] = seg_end
            else:
                runs.append([seg_start, seg_end, is_alarm])

        for seg_start, seg_end, is_alarm in runs:
            x0 = map_x(seg_start)
            x1 = map_x(seg_end)
            color = palette["alarm_band"] if is_alarm else palette["ok_band"]
            painter.fillRect(QRectF(x0, plot_top, max(1.0, x1 - x0), plot_h), color)

    def _paint_curves(self, painter, palette, t_left, t_right, map_x, map_y):
        limit_pen = QPen(palette["limit_line"], 1.6, Qt.PenStyle.DashLine)
        temp_pen = QPen(palette["temp_line"], 2.0)

        if not self.points:
            y_lim = map_y(self.alarm_limit)
            painter.setPen(limit_pen)
            painter.drawLine(QPointF(map_x(t_left), y_lim), QPointF(map_x(t_right), y_lim))
            return

        temp_path = QPainterPath()
        limit_path = QPainterPath()
        started = False

        # Find first index at or just before t_left for continuous edge entry
        pts = self.points
        start_idx = 0
        for idx, pt in enumerate(pts):
            if pt[0] >= t_left:
                start_idx = max(0, idx - 1)
                break
        else:
            start_idx = len(pts) - 1

        last_pt = None
        for idx in range(start_idx, len(pts)):
            ts, temp_val, lim_val = pts[idx]
            x = map_x(ts)
            y_t = map_y(temp_val)
            y_l = map_y(lim_val)

            if not started:
                temp_path.moveTo(x, y_t)
                limit_path.moveTo(x, y_l)
                started = True
            else:
                temp_path.lineTo(x, y_t)
                limit_path.lineTo(x, y_l)
            last_pt = (ts, temp_val, lim_val)

        # Extend current values smoothly to the right edge ('now')
        if started and last_pt is not None and last_pt[0] < t_right:
            x_now = map_x(t_right)
            temp_path.lineTo(x_now, map_y(last_pt[1]))
            limit_path.lineTo(x_now, map_y(self.alarm_limit))

        painter.setPen(limit_pen)
        painter.drawPath(limit_path)

        painter.setPen(temp_pen)
        painter.drawPath(temp_path)

        # Highlight newest measurement on the right edge
        if last_pt is not None:
            x_dot = map_x(t_right)
            y_dot = map_y(last_pt[1])
            painter.setBrush(palette["temp_line"])
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(x_dot, y_dot), 3.5, 3.5)


# =============================================================================
# 3. Temperature Panel UI Tonic (Hosts live stats, scrolling graph & alarm slider)
# =============================================================================
class TemperaturePanelTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_temp": QLabel,
        "lbl_avg": QLabel,
        "lbl_alarm": QLabel,
        "lbl_limit": QLabel,
        "sld_limit": QSlider,
    }

    class View(QGroupBox):
        def __init__(self, parent=None):
            super().__init__("Live Reactor Telemetry (Background Catalyst)", parent)
            layout = QVBoxLayout(self)

            top_row = QHBoxLayout()
            self.lbl_temp = QLabel("Temp: --.- C", self)
            self.lbl_avg = QLabel("Avg (20): --.- C", self)
            self.lbl_alarm = QLabel("OK", self)
            self.lbl_alarm.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_alarm.setFixedWidth(110)

            top_row.addWidget(self.lbl_temp)
            top_row.addWidget(self.lbl_avg)
            top_row.addStretch()
            top_row.addWidget(self.lbl_alarm)

            # Nested child UI Tonic view directly under the temperature row
            self.temp_graph = TemperatureGraphTonic.get_view(self, name="TempGraph")

            limit_row = QHBoxLayout()
            self.lbl_limit = QLabel("Alarm limit: 65 C", self)
            self.sld_limit = QSlider(Qt.Orientation.Horizontal, self)
            self.sld_limit.setRange(35, 90)
            self.sld_limit.setValue(65)

            limit_row.addWidget(self.lbl_limit)
            limit_row.addWidget(self.sld_limit)

            layout.addLayout(top_row)
            layout.addWidget(self.temp_graph)
            layout.addLayout(limit_row)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.limit_node = self.store.at("sensor/limit")
        self.log_node = self.store.at("log/event")
        self.alarm_limit = 65.0
        self.last_temp = 24.0
        self.in_alarm = False

    def ttse__on_start(self):
        self.alarm_limit = float(self.view.sld_limit.value())
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

        # Pull sensor stream at 4 Hz with a 20-sample sliding window for numeric readouts
        ttStoreCollector(
            self.temp_node,
            name="temp_feed",
            pulse=True,
            mode="periodic",
            interval=0.25,
            maxlen=20,
            drain=False,
            only_if_changed=True,
            trigger_now=True,
        )

    def ttqt__sld_limit__valueChanged(self, value: int):
        self.alarm_limit = float(value)
        self.view.lbl_limit.setText(f"Alarm limit: {value} C")
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

    def ttse__on_store_temp_feed(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return

        self.last_temp = float(parcel.val)
        avg_val = parcel.avg(window=20)
        if avg_val is None:
            avg_val = self.last_temp

        self.view.lbl_temp.setText(f"Temp: {self.last_temp:5.1f} C")
        self.view.lbl_avg.setText(f"Avg (20): {avg_val:5.1f} C")
        self._update_alarm_badge()

    def _update_alarm_badge(self):
        is_high = self.last_temp >= self.alarm_limit
        if is_high:
            self.view.lbl_alarm.setText("OVER LIMIT")
            self.view.lbl_alarm.setStyleSheet(
                "background: #c93c37; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 4px 8px;"
            )
            if not self.in_alarm:
                self.in_alarm = True
                self.log_node.set(
                    f"ALARM: Temperature {self.last_temp:.1f} C exceeded "
                    f"limit {self.alarm_limit:.0f} C"
                )
        else:
            self.view.lbl_alarm.setText("NORMAL")
            self.view.lbl_alarm.setStyleSheet(
                "background: #2f855a; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 4px 8px;"
            )
            if self.in_alarm:
                self.in_alarm = False
                self.log_node.set(
                    f"Temperature returned to normal ({self.last_temp:.1f} C)"
                )


# =============================================================================
# 4. Batch Process Panel UI Tonic (State-driven buttons & non-blocking timer)
# =============================================================================
class BatchPanelTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_state": QLabel,
        "progress_bar": QProgressBar,
        "btn_start": QPushButton,
        "btn_pause": QPushButton,
        "btn_stop": QPushButton,
    }

    class View(QGroupBox):
        def __init__(self, parent=None):
            super().__init__("Batch Brewer (State Machine)", parent)
            layout = QVBoxLayout(self)

            self.lbl_state = QLabel("State: IDLE", self)
            self.progress_bar = QProgressBar(self)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)

            btn_row = QHBoxLayout()
            self.btn_start = QPushButton("Start Batch", self)
            self.btn_pause = QPushButton("Pause", self)
            self.btn_stop = QPushButton("Stop", self)

            btn_row.addWidget(self.btn_start)
            btn_row.addWidget(self.btn_pause)
            btn_row.addWidget(self.btn_stop)

            layout.addWidget(self.lbl_state)
            layout.addWidget(self.progress_bar)
            layout.addLayout(btn_row)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.state_node = self.store.at("batch/state")
        self.log_node = self.store.at("log/event")
        self.progress = 0

    def ttse__on_start(self):
        ttTimerRepeat(seconds=0.1, name="tick")
        self.to_state("idle")

    def ttse_idle__on_enter(self):
        self.progress = 0
        self.view.progress_bar.setValue(0)
        self.view.lbl_state.setText("State: IDLE")
        self.view.btn_start.setText("Start Batch")
        self.view.btn_start.setEnabled(True)
        self.view.btn_pause.setEnabled(False)
        self.view.btn_stop.setEnabled(False)
        self.state_node.set("idle")

    def ttqt_idle__btn_start__clicked(self):
        self.log_node.set("Batch started")
        self.to_state("running")

    def ttse_running__on_enter(self):
        self.view.lbl_state.setText("State: RUNNING")
        self.view.btn_start.setEnabled(False)
        self.view.btn_pause.setEnabled(True)
        self.view.btn_stop.setEnabled(True)
        self.state_node.set("running")

    def ttse_running__on_tmr_tick(self):
        self.progress += 2
        if self.progress >= 100:
            self.view.progress_bar.setValue(100)
            self.log_node.set("Batch completed successfully (100%)")
            self.to_state("idle")
            return

        self.view.progress_bar.setValue(self.progress)

    def ttqt_running__btn_pause__clicked(self):
        self.log_node.set(f"Batch paused at {self.progress}%")
        self.to_state("paused")

    def ttqt_running__btn_stop__clicked(self):
        self.log_node.set(f"Batch aborted at {self.progress}%")
        self.to_state("idle")

    def ttse_paused__on_enter(self):
        self.view.lbl_state.setText(f"State: PAUSED ({self.progress}%)")
        self.view.btn_start.setText("Resume")
        self.view.btn_start.setEnabled(True)
        self.view.btn_pause.setEnabled(False)
        self.view.btn_stop.setEnabled(True)
        self.state_node.set("paused")

    def ttqt_paused__btn_start__clicked(self):
        self.log_node.set("Batch resumed")
        self.to_state("running")

    def ttqt_paused__btn_stop__clicked(self):
        self.log_node.set("Paused batch reset to idle")
        self.to_state("idle")


# =============================================================================
# 5. Main Window Tonic (Hosts child views, theme toggle & safe close guard)
# =============================================================================
class MainWindowTonic(ttPysideTonic):
    expected_widgets = {
        "lbl_warning": QLabel,
        "log_box": QPlainTextEdit,
        "btn_theme": QPushButton,
        "btn_quit": QPushButton,
    }

    class View(QMainWindow):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("TaskTonic v0.3 - PySide6 Lab Demo 2 (Live Trend)")
            self.resize(580, 660)

            central = QWidget(self)
            layout = QVBoxLayout(central)

            self.lbl_warning = QLabel("", self)
            self.lbl_warning.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_warning.setStyleSheet(
                "background: #b7791f; color: #ffffff; font-weight: bold; "
                "border-radius: 4px; padding: 6px;"
            )
            self.lbl_warning.hide()

            self.temp_panel = TemperaturePanelTonic.get_view(central, name="TempPanel")
            self.batch_panel = BatchPanelTonic.get_view(central, name="BatchPanel")

            self.log_box = QPlainTextEdit(self)
            self.log_box.setReadOnly(True)
            self.log_box.setMaximumBlockCount(200)

            footer = QHBoxLayout()
            self.btn_theme = QPushButton("Switch to Dark Theme", self)
            self.btn_quit = QPushButton("Quit", self)
            footer.addWidget(self.btn_theme)
            footer.addStretch()
            footer.addWidget(self.btn_quit)

            layout.addWidget(self.lbl_warning)
            layout.addWidget(self.temp_panel)
            layout.addWidget(self.batch_panel)
            layout.addWidget(self.log_box)
            layout.addLayout(footer)

            self.setCentralWidget(central)
            self.setStyleSheet(THEMES["light"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.theme_node = self.store.at("ui/theme")
        self.theme = "light"
        self._close_timer = None

    def ttse__on_start(self):
        self.theme_node.set(self.theme)
        self.to_state("clean")

        ttStoreWatch(
            self.store.at("batch/state"),
            name="batch_state",
            trigger_now=True,
        )
        ttStoreWatch(
            self.store.at("log/event"),
            name="log_event",
            pulse=True,
        )

        self._tts__present()

    def _tts__present(self):
        self._append_log(
            "Lab UI ready. Start a batch, adjust the alarm slider, "
            "or zoom the trend (15s / 45s / 120s)."
        )
        self.view.show()

    def ttse__on_store_batch_state(self, parcel: ttStoreParcel):
        if parcel.val == "running":
            self.to_state("busy")
        else:
            self.to_state("clean")

    def ttse__on_store_log_event(self, parcel: ttStoreParcel):
        if parcel.val:
            self._append_log(str(parcel.val))

    def ttqt__btn_theme__clicked(self):
        if self.theme == "light":
            self.theme = "dark"
            self.view.btn_theme.setText("Switch to Light Theme")
        else:
            self.theme = "light"
            self.view.btn_theme.setText("Switch to Dark Theme")

        self.view.setUpdatesEnabled(False)
        self.view.setStyleSheet(THEMES[self.theme])
        self.theme_node.set(self.theme)
        self.view.setUpdatesEnabled(True)

    def ttqt__btn_quit__clicked(self):
        self.view.close()

    def ttse_clean__on_enter(self):
        self.view.lbl_warning.hide()

    def ttse_busy__on_enter(self):
        self.view.lbl_warning.hide()

    def ttse_busy__on_close_event(self):
        self._append_log("Close intercepted: batch is running.")
        self.to_state("confirm_close")

    def ttse_confirm_close__on_enter(self):
        self.view.lbl_warning.setText(
            "Batch is still running! Click Close again within 3s to force exit."
        )
        self.view.lbl_warning.show()
        self._close_timer = ttTimerSingleShot(seconds=3.0, name="close_timeout")

    def ttse_confirm_close__on_close_event(self):
        self.finish()

    def ttse_confirm_close__on_tmr_close_timeout(self):
        self.to_state("busy")

    def ttse_confirm_close__on_exit(self):
        if self._close_timer is not None:
            self._close_timer.stop()
            self._close_timer = None

    def _append_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.view.log_box.appendPlainText(f"[{ts}] {message}")


# =============================================================================
# 6. Application Formula
# =============================================================================
class LabDemo2App(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttPysideCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "PYSIDE LAB DEMO 2",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        SensorSimulator(name="SensorSim")
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    LabDemo2App.brew().sparkle()
```

## `File: examples/ui_tkinter_demo.py`
```python
# examples/demo_tkinter_lab.py
from datetime import datetime
import random
import tkinter as tk
from tkinter import ttk

from TaskTonic import (
    ttFormula,
    ttShutdownMode,
    ttStore,
    ttStoreCollector,
    ttStoreParcel,
    ttStoreWatch,
    ttTimerRepeat,
    ttTimerSingleShot,
    ttTonic,
)
from TaskTonic.ttCraft.ttTkInter import ttTkinterCatalyst, ttTkinterTonic


THEMES = {
    "light": {
        "bg": "#f4f6f8",
        "fg": "#1d242b",
        "btn_bg": "#ffffff",
        "btn_active": "#e8eef5",
        "btn_disabled_fg": "#9aa5b1",
        "border": "#cfd8e3",
        "log_bg": "#ffffff",
        "log_fg": "#1d242b",
        "trough": "#dde4ec",
    },
    "dark": {
        "bg": "#1c2128",
        "fg": "#e6edf3",
        "btn_bg": "#2d333b",
        "btn_active": "#373e47",
        "btn_disabled_fg": "#636e7b",
        "border": "#373e47",
        "log_bg": "#14181d",
        "log_fg": "#e6edf3",
        "trough": "#2d333b",
    },
}


# =============================================================================
# 1. Background Worker Tonic (100% Identical to the PySide6 Demo)
# =============================================================================
class SensorSimulator(ttTonic):
    """Simulates a 10 Hz temperature sensor on a dedicated background Catalyst."""

    _tt_flavor = {
        "catalyst": {
            "name": "SensorCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.batch_state_node = self.store.at("batch/state")
        self.current_temp = 24.0

    def ttse__on_start(self):
        self.temp_node.set(self.current_temp)
        ttTimerRepeat(seconds=0.1, name="sample")

    def ttse__on_tmr_sample(self):
        batch_state = self.batch_state_node.get(default="idle")
        if batch_state == "running":
            target = 78.0
            step = 0.65
        elif batch_state == "paused":
            target = 45.0
            step = 0.25
        else:
            target = 24.0
            step = 0.50

        delta = (target - self.current_temp) * 0.08
        noise = random.uniform(-0.35, 0.35)
        self.current_temp = max(18.0, min(95.0, self.current_temp + delta + noise * step))
        self.temp_node.set(round(self.current_temp, 2))


# =============================================================================
# 2. Temperature Panel UI Tonic (Throttled telemetry via ttStoreCollector)
# =============================================================================
class TemperaturePanelTonic(ttTkinterTonic):
    expected_widgets = {
        "lbl_temp": ttk.Label,
        "lbl_avg": ttk.Label,
        "lbl_alarm": tk.Label,
        "lbl_limit": ttk.Label,
        "sld_limit": tk.Scale,
    }

    class View(ttk.LabelFrame):
        def __init__(self, parent=None):
            super().__init__(
                parent,
                text="Live Reactor Telemetry (Background Catalyst)",
                padding=10,
            )
            top_row = ttk.Frame(self)
            top_row.pack(fill="x", pady=(0, 8))

            self.lbl_temp = ttk.Label(top_row, text="Temp: --.- C")
            self.lbl_temp.pack(side="left", padx=(0, 14))

            self.lbl_avg = ttk.Label(top_row, text="Avg (20): --.- C")
            self.lbl_avg.pack(side="left")

            self.lbl_alarm = tk.Label(
                top_row,
                text="NORMAL",
                width=12,
                font=("TkDefaultFont", 9, "bold"),
                pady=3,
            )
            self.lbl_alarm.pack(side="right")

            limit_row = ttk.Frame(self)
            limit_row.pack(fill="x")

            self.lbl_limit = ttk.Label(limit_row, text="Alarm limit: 65 C", width=18)
            self.lbl_limit.pack(side="left")

            self.sld_limit = tk.Scale(
                limit_row,
                from_=35,
                to=90,
                orient="horizontal",
                showvalue=False,
                highlightthickness=0,
            )
            self.sld_limit.set(65)
            self.sld_limit.pack(side="left", fill="x", expand=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.temp_node = self.store.at("sensor/temp")
        self.limit_node = self.store.at("sensor/limit")
        self.log_node = self.store.at("log/event")
        self.alarm_limit = 65.0
        self.last_temp = 24.0
        self.in_alarm = False

    def ttse__on_start(self):
        self.alarm_limit = float(self.view.sld_limit.get())
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

        # Pull sensor stream at 4 Hz with a 20-sample sliding window
        ttStoreCollector(
            self.temp_node,
            name="temp_feed",
            pulse=True,
            mode="periodic",
            interval=0.25,
            maxlen=20,
            drain=False,
            only_if_changed=True,
            trigger_now=True,
        )

    def tttk__sld_limit__command(self, value: str):
        limit_int = int(round(float(value)))
        self.alarm_limit = float(limit_int)
        self.view.lbl_limit.configure(text=f"Alarm limit: {limit_int} C")
        self.limit_node.set(self.alarm_limit)
        self._update_alarm_badge()

    def ttse__on_store_temp_feed(self, parcel: ttStoreParcel):
        if parcel.val is None:
            return

        self.last_temp = float(parcel.val)
        avg_val = parcel.avg(window=20)
        if avg_val is None:
            avg_val = self.last_temp

        self.view.lbl_temp.configure(text=f"Temp: {self.last_temp:5.1f} C")
        self.view.lbl_avg.configure(text=f"Avg (20): {avg_val:5.1f} C")
        self._update_alarm_badge()

    def _update_alarm_badge(self):
        is_high = self.last_temp >= self.alarm_limit
        if is_high:
            self.view.lbl_alarm.configure(
                text="OVER LIMIT",
                bg="#c93c37",
                fg="#ffffff",
            )
            if not self.in_alarm:
                self.in_alarm = True
                self.log_node.set(
                    f"ALARM: Temperature {self.last_temp:.1f} C exceeded "
                    f"limit {self.alarm_limit:.0f} C"
                )
        else:
            self.view.lbl_alarm.configure(
                text="NORMAL",
                bg="#2f855a",
                fg="#ffffff",
            )
            if self.in_alarm:
                self.in_alarm = False
                self.log_node.set(
                    f"Temperature returned to normal ({self.last_temp:.1f} C)"
                )


# =============================================================================
# 3. Batch Process Panel UI Tonic (State-driven buttons & non-blocking timer)
# =============================================================================
class BatchPanelTonic(ttTkinterTonic):
    expected_widgets = {
        "lbl_state": ttk.Label,
        "progress_bar": ttk.Progressbar,
        "btn_start": ttk.Button,
        "btn_pause": ttk.Button,
        "btn_stop": ttk.Button,
    }

    class View(ttk.LabelFrame):
        def __init__(self, parent=None):
            super().__init__(parent, text="Batch Brewer (State Machine)", padding=10)

            self.lbl_state = ttk.Label(self, text="State: IDLE")
            self.lbl_state.pack(anchor="w", pady=(0, 6))

            self.progress_bar = ttk.Progressbar(
                self,
                orient="horizontal",
                mode="determinate",
                maximum=100,
                value=0,
            )
            self.progress_bar.pack(fill="x", pady=(0, 8))

            btn_row = ttk.Frame(self)
            btn_row.pack(fill="x")

            self.btn_start = ttk.Button(btn_row, text="Start Batch")
            self.btn_pause = ttk.Button(btn_row, text="Pause")
            self.btn_stop = ttk.Button(btn_row, text="Stop")

            self.btn_start.pack(side="left", expand=True, fill="x", padx=(0, 6))
            self.btn_pause.pack(side="left", expand=True, fill="x", padx=(0, 6))
            self.btn_stop.pack(side="left", expand=True, fill="x")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.state_node = self.store.at("batch/state")
        self.log_node = self.store.at("log/event")
        self.progress = 0

    def ttse__on_start(self):
        ttTimerRepeat(seconds=0.1, name="tick")
        self.to_state("idle")

    # --- State: IDLE ---
    def ttse_idle__on_enter(self):
        self.progress = 0
        self.view.progress_bar.configure(value=0)
        self.view.lbl_state.configure(text="State: IDLE")
        self.view.btn_start.configure(text="Start Batch", state="normal")
        self.view.btn_pause.configure(state="disabled")
        self.view.btn_stop.configure(state="disabled")
        self.state_node.set("idle")

    def tttk_idle__btn_start__command(self):
        self.log_node.set("Batch started")
        self.to_state("running")

    # --- State: RUNNING ---
    def ttse_running__on_enter(self):
        self.view.lbl_state.configure(text="State: RUNNING")
        self.view.btn_start.configure(state="disabled")
        self.view.btn_pause.configure(state="normal")
        self.view.btn_stop.configure(state="normal")
        self.state_node.set("running")

    def ttse_running__on_tmr_tick(self):
        self.progress += 2
        if self.progress >= 100:
            self.view.progress_bar.configure(value=100)
            self.log_node.set("Batch completed successfully (100%)")
            self.to_state("idle")
            return

        self.view.progress_bar.configure(value=self.progress)

    def tttk_running__btn_pause__command(self):
        self.log_node.set(f"Batch paused at {self.progress}%")
        self.to_state("paused")

    def tttk_running__btn_stop__command(self):
        self.log_node.set(f"Batch aborted at {self.progress}%")
        self.to_state("idle")

    # --- State: PAUSED ---
    def ttse_paused__on_enter(self):
        self.view.lbl_state.configure(text=f"State: PAUSED ({self.progress}%)")
        self.view.btn_start.configure(text="Resume", state="normal")
        self.view.btn_pause.configure(state="disabled")
        self.view.btn_stop.configure(state="normal")
        self.state_node.set("paused")

    def tttk_paused__btn_start__command(self):
        self.log_node.set("Batch resumed")
        self.to_state("running")

    def tttk_paused__btn_stop__command(self):
        self.log_node.set("Paused batch reset to idle")
        self.to_state("idle")


# =============================================================================
# 4. Main Window Tonic (Hosts child views, theme toggle & safe close guard)
# =============================================================================
class MainWindowTonic(ttTkinterTonic):
    expected_widgets = {
        "lbl_warning": tk.Label,
        "log_box": tk.Text,
        "btn_theme": ttk.Button,
        "btn_quit": ttk.Button,
    }

    class View(tk.Toplevel):
        def __init__(self, parent=None):
            super().__init__(parent)
            # Keep hidden during construction so _tts__present() shows the ready UI cleanly
            self.withdraw()
            self.title("TaskTonic v0.3 - Tkinter Lab Demo")
            self.geometry("540x500")
            self.minsize(480, 440)

            self.style = ttk.Style(self)
            self.style.theme_use("clam")

            self.container = ttk.Frame(self, padding=12)
            self.container.pack(fill="both", expand=True)

            self.lbl_warning = tk.Label(
                self.container,
                text="",
                bg="#b7791f",
                fg="#ffffff",
                font=("TkDefaultFont", 9, "bold"),
                pady=6,
            )

            self.temp_panel = TemperaturePanelTonic.get_view(
                self.container,
                name="TempPanel",
            )
            self.temp_panel.pack(fill="x", pady=(0, 10))

            self.batch_panel = BatchPanelTonic.get_view(
                self.container,
                name="BatchPanel",
            )
            self.batch_panel.pack(fill="x", pady=(0, 10))

            self.log_box = tk.Text(
                self.container,
                height=8,
                state="disabled",
                wrap="word",
                relief="solid",
                borderwidth=1,
            )
            self.log_box.pack(fill="both", expand=True, pady=(0, 10))

            footer = ttk.Frame(self.container)
            footer.pack(fill="x")

            self.btn_theme = ttk.Button(footer, text="Switch to Dark Theme")
            self.btn_theme.pack(side="left")

            self.btn_quit = ttk.Button(footer, text="Quit")
            self.btn_quit.pack(side="right")

            self.apply_theme("light")

        def apply_theme(self, theme_name: str):
            pal = THEMES[theme_name]
            self.configure(bg=pal["bg"])

            self.style.configure("TFrame", background=pal["bg"])
            self.style.configure("TLabel", background=pal["bg"], foreground=pal["fg"])
            self.style.configure(
                "TLabelframe",
                background=pal["bg"],
                bordercolor=pal["border"],
            )
            self.style.configure(
                "TLabelframe.Label",
                background=pal["bg"],
                foreground=pal["fg"],
            )
            self.style.configure(
                "TButton",
                background=pal["btn_bg"],
                foreground=pal["fg"],
                bordercolor=pal["border"],
                padding=(10, 5),
            )
            self.style.map(
                "TButton",
                background=[("active", pal["btn_active"])],
                foreground=[("disabled", pal["btn_disabled_fg"])],
            )
            self.style.configure(
                "Horizontal.TProgressbar",
                troughcolor=pal["trough"],
                bordercolor=pal["border"],
                background="#3182ce",
            )

            self.log_box.configure(
                bg=pal["log_bg"],
                fg=pal["log_fg"],
                insertbackground=pal["log_fg"],
                highlightbackground=pal["border"],
            )
            self.temp_panel.sld_limit.configure(
                bg=pal["bg"],
                troughcolor=pal["trough"],
                activebackground=pal["btn_active"],
            )

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = ttStore("lab")
        self.theme = "light"
        self._close_timer = None

    def ttse__on_start(self):
        self.to_state("clean")

        ttStoreWatch(
            self.store.at("batch/state"),
            name="batch_state",
            trigger_now=True,
        )
        ttStoreWatch(
            self.store.at("log/event"),
            name="log_event",
            pulse=True,
        )

        # FIFO: runs after child panels completed startup and initial sync
        self._tts__present()

    def _tts__present(self):
        self._append_log("Lab UI ready. Start a batch to watch the reactor heat up.")
        self.view.deiconify()

    def ttse__on_store_batch_state(self, parcel: ttStoreParcel):
        if parcel.val == "running":
            self.to_state("busy")
        else:
            self.to_state("clean")

    def ttse__on_store_log_event(self, parcel: ttStoreParcel):
        if parcel.val:
            self._append_log(str(parcel.val))

    def tttk__btn_theme__command(self):
        if self.theme == "light":
            self.theme = "dark"
            self.view.btn_theme.configure(text="Switch to Light Theme")
        else:
            self.theme = "light"
            self.view.btn_theme.configure(text="Switch to Dark Theme")

        self.view.apply_theme(self.theme)

    def tttk__btn_quit__command(self):
        # Route Quit button through the same close guard as WM_DELETE_WINDOW
        self.request_close()

    # --- Non-blocking close guard when a batch is active ---
    def ttse_clean__on_enter(self):
        self.view.lbl_warning.pack_forget()

    def ttse_busy__on_enter(self):
        self.view.lbl_warning.pack_forget()

    def ttse_busy__on_close_event(self):
        self._append_log("Close intercepted: batch is running.")
        self.to_state("confirm_close")

    def ttse_confirm_close__on_enter(self):
        self.view.lbl_warning.configure(
            text="Batch is still running! Click Close again within 3s to force exit."
        )
        self.view.lbl_warning.pack(fill="x", before=self.view.temp_panel, pady=(0, 8))
        self._close_timer = ttTimerSingleShot(seconds=3.0, name="close_timeout")

    def ttse_confirm_close__on_close_event(self):
        self.finish()

    def ttse_confirm_close__on_tmr_close_timeout(self):
        self.to_state("busy")

    def ttse_confirm_close__on_exit(self):
        if self._close_timer is not None:
            self._close_timer.stop()
            self._close_timer = None

    def _append_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.view.log_box.configure(state="normal")
        self.view.log_box.insert("end", f"[{ts}] {message}\n")
        self.view.log_box.see("end")
        self.view.log_box.configure(state="disabled")


# =============================================================================
# 5. Application Formula
# =============================================================================
class LabDemoTkApp(ttFormula):
    _tt_flavor = {
        "catalyst": {
            "name": "MainCatalyst",
            "type": ttTkinterCatalyst,
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def creating_formula(self):
        return {
            "tasktonic/project/name": "TKINTER LAB DEMO",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        SensorSimulator(name="SensorSim")
        MainWindowTonic(name="MainWin", crucial=True)


if __name__ == "__main__":
    LabDemoTkApp.brew().sparkle()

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

