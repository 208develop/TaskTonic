# Design Specification: ttConnect Module

## 1. Goal and Philosophy
The `ttConnect` module is the central network and communication interface for the TaskTonic framework. The design is asynchronous, non-blocking, and strictly layered. The module prevents application logic from getting entangled in bit-masking, byte-buffering, or OS-level socket I/O.

### Architectural Model
This flowchart shows how responsibilities are strictly separated from top (abstract app logic) to bottom (raw I/O bytes).

```mermaid
flowchart TD
    subgraph L4 [L4: Application Layer]
        DashboardServer[DashboardServer]
        StateSync[ttStateSync]
        HttpFetch[ttHttpFetch]
    end

    subgraph L3 [L3: Session & Routing Layer]
        HttpSession[ttHttpSession]
        TcpServer[ttTcpServer]
    end

    subgraph L2 [L2: Protocol Layer]
        HttpHandler[HttpProtocolHandler]
        WsHandler[WsProtocolHandler]
    end

    subgraph L1 [L1: Core Transport Layer]
        Selector[SelectorService]
        TcpSocket[TcpSocketHandler]
        UdpSocket[UdpSocketHandler]
    end

    %% Connections L4 <-> L3
    DashboardServer -->|Spawns| HttpSession
    
    %% Connections L4 <-> L2 (Single Shot)
    HttpFetch -->|Creates| HttpHandler
    
    %% Connections L3 <-> L2
    HttpSession -->|Reads/Writes| HttpHandler
    HttpSession -->|Upgrades to| WsHandler

    %% Connections L2 <-> L1
    HttpHandler -->|Parses Bytes| TcpSocket
    WsHandler -->|Parses Frames| TcpSocket
    
    %% Connections L1 internal
    TcpServer -->|Listens via| Selector
    TcpSocket -->|Registers in| Selector
    UdpSocket -->|Registers in| Selector
```

---

## 2. The 4 Network Layers

*   **L1: Core Transport (OS I/O)**
    *   **Responsibility:** Managing physical sockets and asynchronous OS events.
    *   **Components:** `SelectorService`[cite: 1], `TcpSocketHandler`[cite: 2], `UdpSocketHandler`[cite: 4].
    *   **Output:** Fires raw byte streams (e.g., `ttse__on_socket_rd(b'data')`).

*   **L2: Protocol & Serialization**
    *   **Responsibility:** Structuring fragmented bytes into meaningful data blocks and vice versa.
    *   **Components:** `HttpProtocolHandler`, `WsProtocolHandler`, `DictSerializer`.
    *   **Output:** Fires parsed sets to the application layer (e.g., `ttse__on_http_request(headers_dict, body_bytes)`). Manages internal buffers until a message is complete.

*   **L3: Session & Routing**
    *   **Responsibility:** Managing logical connections, authentication, and protocol upgrades.
    *   **Components:** `ttHttpSession`, `ttTcpServer`[cite: 2], URL Router.
    *   **Output:** Decides whether an incoming request is a static file, a webhook, or a protocol upgrade[cite: 5].

*   **L4: Application Toolbox (App Level)**
    *   **Responsibility:** Executing specific, high-level network tasks.
    *   **Components:** `ttHttpFetch` (Single-Shot), `ttStateSync` (Debouncer).

---

## 3. L4 Components & State Sync Flow

### 3.1. ttHttpFetch (Single-Shot Client)
An autonomous *fire-and-forget* client for REST or webhook calls. Utilizes `ttTimerSingleShot` to terminate hanging connections[cite: 5].

### 3.2. ttStateSync (The "Dimmer" Solution)
A state synchronization proxy to prevent network overload during rapid data updates (debouncing).

```mermaid
sequenceDiagram
    participant Store as Data Store
    participant Sync as ttStateSync (L4)
    participant Fetch as ttHttpFetch (L4)
    participant Net as ttConnect (L1-L2)
    
    Store->>Sync: Update (Target=10%)
    Sync->>Sync: Start Debounce Timer (100ms)
    
    Store->>Sync: Update (Target=40%)
    Note over Sync: Overwrites internal target (40%),<br/>timer continues.
    
    Store->>Sync: Update (Target=100%)
    Note over Sync: Overwrites internal target (100%),<br/>timer continues.
    
    Sync-->>Sync: Timer Expired (100ms)
    Note over Sync: Network is idle.
    
    Sync->>Fetch: Fire Fetch (Target=100%)
    Note right of Sync: Status = BUSY
    
    Fetch->>Net: Send HTTP Request (100%)
    
    Store->>Sync: Update (Target=80%)
    Note over Sync: Overwrites target (80%).<br/>Starts new timer.
    
    Sync-->>Sync: Timer Expired (100ms)
    Note over Sync: Network is BUSY.<br/>Does nothing, waits.
    
    Net-->>Fetch: HTTP 200 OK
    Fetch-->>Sync: Reply Sparkle (Success)
    
    Note right of Sync: Status = IDLE.<br/>Last sent = 100%.
    
    Note over Sync: Check: 80% != 100%.<br/>Restarts process immediately!
    Sync->>Fetch: Fire Fetch (Target=80%)
```

---

## 4. Testing Strategy (The Distiller)

*   **Testing L2 (Protocol Handlers):** The `SelectorService` (L1) is **not** started in the distiller. Instead, we instantiate the L2 Protocol Handler and feed it directly via the distiller with mock bytes through its incoming Sparkle.
    *   *Test 1 (Fragmentation):* Send `b'GET / HTTP/1.1\r\n'` in tick 1, and `b'Host: local\r\n\r\n'` in tick 2. Verify that the Handler only fires the parsed sparkle in tick 2.
    *   *Test 2 (Garbage):* Send random binary data. Verify that the Handler outputs the status `invalid_protocol` via `ttse__on_socket_status`[cite: 2].
*   **Testing L3/L4:** Here we mock L2. We send parsed *dicts* directly to the session or sync component to verify if routing and timers respond correctly[cite: 5].

---

## 5. Architecture & Code Requirements

1.  **Parsed Data:** Always send fully parsed, structured elements (dicts, lists, tuples) from L2 to L3. Never send fragmented bytes into the application layer.
2.  **Lifecycle Management:** Use the `ttse__on_socket_status` sparkle consistently across all layers to pass connection statuses ('ready', 'connected', 'error', 'finished')[cite: 2, 4].
3.  **Language:** Write all code (including variables, class names, strings in print statements, and comments) strictly in English.
4.  **If-statements:** Always break statements after a colon (`:`) in an `if`-statement onto a new line.
5.  **Line Length:** Lines of code must not exceed 120 characters.
6.  **Separation of Concerns:** Strictly isolate data debouncing/syncing (`ttStateSync`) from network protocols (`ttHttpFetch`). The network client must always remain "dumb" and send exactly what it is instructed to.
7.  **Buffer Limits:** Implement hard limits on buffers in L2 handlers (e.g., max 8KB for HTTP headers). Close the socket immediately (fail-fast) upon exceedance to prevent memory leaks.
8.  **Test Isolation:** Do not start I/O OS-loops (like the `SelectorService`) or real sockets during unit tests in the distiller. Feed the L2 handlers exclusively with mock events.
9.  **No Queues for Status:** Never place network requests for current device statuses (like dimmers) in a traditional queue. Always use the latest overwritten status via the state-sync principle.

---

## 6. Code Structure Example

```python
from TaskTonic import ttTonic, ttTimerSingleShot

class StateSync(ttTonic):
    def __init__(self, target_ip, **kwargs):
        super().__init__(**kwargs)
        self.target_ip = target_ip
        self.target_state = None
        self.last_sent_state = None
        self.network_busy = False
        self.debounce_timer = None

    def ttse__on_store_update(self, new_state):
        self.target_state = new_state
        if not self.debounce_timer:
            self.debounce_timer = ttTimerSingleShot(0.1, name='debounce')

    def ttse__on_debounce(self, _):
        self.debounce_timer = None
        
        if not self.network_busy and self.target_state != self.last_sent_state:
            self.network_busy = True
            
            # Spawn single-shot fetch
            HttpFetch(
                ip=self.target_ip, 
                payload=self.target_state, 
                reply_sparkle=self.ttsc__on_fetch_reply
            )

    def ttsc__on_fetch_reply(self, success):
        self.network_busy = False
        
        if success:
            self.last_sent_state = self.target_state
        
        # Check if state changed during network operation
        if self.target_state != self.last_sent_state:
            self.debounce_timer = ttTimerSingleShot(0.01, name='debounce')
```

---

## 7. Extensions: RS-232, IPC, and MQTT

These three forms of communication integrate seamlessly into the layered `ttConnect` model. The principle of moving bytes (L1) and interpreting bytes (L2) is universal, allowing you to add new transport layers or protocols without breaking the application layer.

### 7.1. RS-232 (Serial Communication)
RS-232 falls entirely within this architecture. Instead of a network socket over ethernet or Wi-Fi, you manage a physical communication port (for example, via the `pyserial` library).
*   **L1 (Transport):** A `SerialPortHandler` is added to the `SelectorService`. It reads and writes raw bytes to and from the physical COM port (TX/RX).
*   **L2 (Protocol):** A specific parser, such as a `ModbusProtocolHandler` or a custom device parser, turns the incoming byte stream into a usable set or dictionary.

### 7.2. Inter-Process Communication (IPC)
For communication between different independent Python processes on the same server, you use the exact same layered setup, but with a more efficient transport mechanism.
*   **L1 (Transport):** You can use Unix Domain Sockets (`UnixSocketHandler`) for blazing-fast local I/O, or simply deploy the existing `TcpSocketHandler` on `localhost` (127.0.0.1).
*   **L2 (Protocol):** The `DictSerializer` is perfect for this. It packs Python dicts, wraps them in bytes, and sends them over the local connection.

### 7.3. MQTT (Message Queuing Telemetry Transport)
MQTT is a standard IoT protocol and runs over a TCP connection. Because it is a connection-oriented protocol with its own rules (like ping-timeouts and subscriptions), it requires logic across multiple layers.
*   **L1 (Transport):** Uses the standard `TcpSocketHandler` to connect to an MQTT broker on port 1883.
*   **L2 (Protocol):** An `MqttProtocolHandler` translates incoming binary MQTT packets into abstract actions (such as `PUBLISH`, `SUBSCRIBE`, `PINGREQ`) and unpacks the payloads.
*   **L3 (Session):** An `MqttSession` (Tonic) manages the connection state. It monitors the `keep-alive` timer, handles the *Quality of Service* (QoS), and performs retries if the broker is temporarily unreachable.
*   **L4 (Application):** Your app layer does not need to know anything about packets or timeouts; it simply calls: `ttMqttClient.publish(topic, payload)`.

### Architectural Model for Extensions

```mermaid
flowchart TD
    subgraph L4 [L4: Application Layer]
        App[Application Logic]
        MqttClient[ttMqttClient]
    end

    subgraph L3 [L3: Session & Routing Layer]
        MqttSession[MqttSession]
        IpcSession[IpcSessionManager]
    end

    subgraph L2 [L2: Protocol Layer]
        MqttHandler[MqttProtocolHandler]
        ModbusHandler[ModbusProtocolHandler]
        DictHandler[DictSerializer]
    end

    subgraph L1 [L1: Core Transport Layer]
        TcpSocket[TcpSocketHandler]
        SerialPort[SerialPortHandler]
        UnixSocket[UnixSocketHandler]
    end

    %% MQTT Flow
    MqttClient -->|Pub/Sub| MqttSession
    MqttSession -->|Manages state| MqttHandler
    MqttHandler -->|MQTT Packets| TcpSocket

    %% RS-232 Flow
    App -->|Reads/Writes| ModbusHandler
    ModbusHandler -->|Raw Bytes| SerialPort

    %% IPC Flow
    App -->|Dicts| IpcSession
    IpcSession -->|Routes| DictHandler
    DictHandler -->|Serialized Bytes| UnixSocket
```

### Requirements for Extensions
*   **Transport Isolation:** An L2 handler (like the `MqttProtocolHandler`) must never assume that data is arriving directly via a TCP socket. The handler exclusively receives bytes and returns bytes. This ensures MQTT can effortlessly run over WebSockets (WSS) or even a serial port in the future.
*   **Non-Blocking I/O in L1:** Local serial ports (`SerialPortHandler`) or IPC pipes must also be read asynchronously and non-blocking within the `SelectorService`, to prevent the main communication loop from stalling.
*   **Autonomous Recovery in L3:** For protocols like MQTT or persistent IPC connections, the L3 component must autonomously detect network loss, execute retries, and restore subscriptions. The L4 application should not manage these details and must simply rely on data flowing as long as the L3 status indicates 'connected'.

---

## 7.4. Store Sync (Distributed Data Store)

Store Sync functions as the ultimate interface between independent applications (IPC or over the network). In this architecture, applications (L4) do not communicate directly with each other, but exclusively with their own local data store. The `ttConnect` module handles the synchronization invisibly.

*   **L1 (Transport):** Uses a transparent `TcpSocketHandler` (for network) or a `UnixSocketHandler` (for IPC) to connect between nodes.
*   **L2 (Protocol):** Uses the `DictSerializer` to efficiently pack store updates (such as `path`, `new_value`, `old_value`, `source`) into bytes (e.g., via Pickle or JSON) and unpack them.
*   **L3 (Session):** A specific `StoreSyncSession`. This Tonic recursively subscribes to the local store. As soon as there is a local change, it sends it via L2 to the other node. Conversely, it receives parsed dicts from L2 and overwrites (sets) the local store with them.
*   **L4 (Application):** Completely decoupled. The application reads and writes to the local `ttTonicStore` as if it were standalone.

### Architectural Flow: Store Sync

```mermaid
flowchart TD
    subgraph Node A [Application A]
        AppA[App Logic A]
        StoreA[(Local Store A)]
        SyncSessionA[StoreSyncSession]
        DictHandlerA[DictSerializer]
        TcpA[TcpSocketHandler]
        
        AppA <-->|Get/Set| StoreA
        StoreA -->|Subscribe Events| SyncSessionA
        SyncSessionA -->|Update Dicts| DictHandlerA
        DictHandlerA -->|Bytes| TcpA
    end

    subgraph Node B [Application B]
        TcpB[TcpSocketHandler]
        DictHandlerB[DictSerializer]
        SyncSessionB[StoreSyncSession]
        StoreB[(Local Store B)]
        AppB[App Logic B]
        
        TcpA <-->|Network / IPC| TcpB
        
        TcpB -->|Bytes| DictHandlerB
        DictHandlerB -->|Update Dicts| SyncSessionB
        SyncSessionB -->|Set| StoreB
        StoreB -->|Trigger Events| AppB
    end
```

---

## 8. Design Requirements

To guarantee the stability and reusability of your code framework, the following design requirements apply strictly to the entire `ttConnect` module.

### Structure & Responsibilities Requirements
*   Always send fully parsed, structured elements (dicts, lists, tuples) from L2 to L3. Never send fragmented bytes.
*   Consistently use the `ttse__on_socket_status` sparkle across all layers for lifecycle management ('ready', 'connected', 'error', 'finished').
*   Strictly isolate data debouncing/syncing (`ttStateSync`) from network protocols (`ttHttpFetch`). The network client must always remain "dumb".
*   Do not use infinitely growing buffers in L2 handlers. Enforce hard limits (e.g., 8KB for headers) and close the socket immediately (fail-fast) upon exceedance.
*   Do not start I/O OS-loops or real sockets during unit tests in the distiller. Feed L2 handlers purely with mocked events.
*   Never place network requests for device statuses (like dimmers) in a traditional queue; always use the latest overwritten status.

### Store Sync Requirements
*   Always filter in the `StoreSyncSession` (L3) based on the `source` of the store update to prevent infinite loops (ping-pong effects) between synchronized stores. Only send an update over the network if the local change did not originate from the sync session itself.
*   The application layer (L4) must not handle network statuses during a Store Sync. If the connection drops, L4 simply continues writing to the local store. It is the responsibility of L3 to buffer changes or perform a resync once the connection is restored.

### Code Standards Requirements
1.  **Language:** Code (including variables, function names, comments, and strings in print statements) MUST strictly be written in English.
2.  **Line Length:** Lines of code must never exceed 120 characters.
3.  **If-statements:** Code executed after an `if` statement's colon (`:`) must strictly be placed on a new line. Never use single-line `if` statements.

### Code Structure Example: StoreSyncSession

```python
from TaskTonic import ttTonic

class StoreSyncSession(ttTonic):
    def __init__(self, target_store, sync_path, **kwargs):
        super().__init__(**kwargs)
        self.target_store = target_store
        self.sync_path = sync_path

    def ttse__on_start(self):
        # Subscribe to local changes to forward them over the network
        self.target_store.subscribe(
            self.sync_path + '/**',
            self.ttse__on_local_store_update,
            recursive=True
        )

    def ttse__on_local_store_update(self, updates):
        for path, new_value, old_value, source in updates:
            # Prevent infinite sync loops: only forward if WE didn't cause the update
            if source != self.id:
                sync_payload = {
                    'action': 'set',
                    'path': path,
                    'value': new_value
                }
                
                if hasattr(self.base, 'ttsc__send_data'):
                    self.base.ttsc__send_data(sync_payload)

    def ttse__on_remote_sync_data(self, payload):
        if not isinstance(payload, dict):
            return
            
        action = payload.get('action')
        if action == 'set':
            path = payload.get('path')
            value = payload.get('value')
            
            # Apply remote changes to local store, using our ID as the source
            with self.target_store.source(self.id):
                self.target_store.set(path, value)
```

# 9. Naming

### Internal Components (L1 till L3)
*   **Layer 1 (Core Transport)**
    *   `ttL1SelectorService`
    *   `ttL1TcpSocketHandler`
    *   `ttL1UdpSocketHandler`
*   **Layer 2 (Protocol & Serialization)**
    *   `ttL2HttpParser`
    *   `ttL2WsParser`
    *   `ttL2DictSerializer`
*   **Layer 3 (Session & Routing)**
    *   `ttL3HttpSession`
    *   `ttL3TcpListener`
    *   `ttL3StoreSyncNode`

### Publc App-Tools (L4 - No layer id)
*   `ttFetch`
*   `ttSmartSync`
*   `ttWebhookTrigger`

# 10. connection dict

Every layer has to be initialysed. In stead of repeat all parameters we use a connection dict. 
Every can parse en check this in `__init__`. It is defined as:
```python
connection_dict = {
    # Layer 1 definition
    'transport': 'tcp',      # tcp | udp | rs232
    
    # Layer 2 definition
    'parser': 'json',        # transparent | http | str | json
    
    # Operating mode
    'role': 'server',        # client | server | session
    
    # Addressing
    'host': 'localhost',
    'port': 8080,            
    'addr': ('127.0.0.1', 8080), # Standard socket tuple
    
    # Role-specific configurations
    'server': {
        'max_clients': 1,
        'max_os_listen': 1, #default 1, or 511 when max_clients > 1
        'close_after_last_socket': False
    },
    
    'session': {
        'addr': None,        # To be generated/assigned
        'listener_id': None, # Links back to the parent server
    },
    
    # Timeouts in milliseconds
    'timeout': (5000, 30000) # (connect_timeout, data_timeout)
        or
    'timeout': 30000 # both data and connection timeout
}
```