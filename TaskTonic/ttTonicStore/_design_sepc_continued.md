# TaskTonic Network Architecture Guide

This document outlines the four-layer network stack in the TaskTonic framework. It provides a blueprint for building persistent connections, such as WebSocket clients, and custom data protocols like String, Dict, and JSON.

## The Four-Layer Architecture

TaskTonic uses a strict separation of concerns to maximize code reusability across servers and clients.

### Layer 1 (L1) - Transport
Handles raw OS-level socket I/O using non-blocking selectors. It knows nothing about the data it transmits.
*   **Components:** `ttL1TcpListener` (for accepting server connections), `ttL1TcpSocketHandler` (for active client/server data streams).
*   **Responsibilities:** Reading bytes from the network, writing bytes to the network, and managing connection drops or retries.

### Layer 2 (L2) - Framing & Parsing
The extraction layer. It buffers raw bytes from L1 and slices them into complete, logical messages (frames).
*   **Components:** `ttL2HttpParser`, `ttL2JsonParser`, `ttL2StringParser`.
*   **Responsibilities:** Detecting the start and end of a message to prevent data fragmentation.
*   **Strategies:**
    *   **Delimiter-based:** (Used for String/JSON). Reads until a specific byte is found (e.g., `\n` or `\0`).
    *   **Length-prefixed:** (Used for Binary/Dict/WebSocket). Reads a fixed-size header to determine the exact payload length, then waits for exactly that many bytes.

### Layer 3 (L3) - Protocol
The state machine engine. It enforces protocol rules, handles timeouts, and routes cleanly parsed data to the user application.
*   **Components:** `ttL3HttpProtocol`, `ttL3HttpClientProtocol`, `ttL3WsClientProtocol`.
*   **Responsibilities:** Connection handshakes, keep-alive pings, converting Python objects to L2-compatible bytes (and vice versa), and protocol-specific routing.

### Layer 4 (L4) - User API
The high-level user interface. This is the code the end-user interacts with.
*   **Components:** `ttTcpServer`, `ttWsClient`, `ttTcpClient`.
*   **Responsibilities:** Providing easy-to-use hooks (e.g., `ttse__on_start`, `ttse__ws_rcv_data`) without exposing the underlying socket mechanics.

---

## Implementing Data Protocols (String, JSON, Dict)

To build persistent TCP connections for custom data, you need to pair an L2 Parser with an L3 Protocol.

### 1. The String Protocol
*   **L2 (`ttL2StringParser`):** Uses a delimiter (e.g., `\n`). It buffers bytes until it finds the delimiter, decodes the chunk to UTF-8, and passes the complete string to L3.
*   **L3 (`ttL3StringProtocol`):** Receives the string. It can offer simple routing (e.g., if the string starts with `"CMD:"`, route to a specific command handler in L4).

### 2. The JSON Protocol
*   **L2 (`ttL2JsonParser`):** Similar to the String parser, it uses a delimiter (like `\n` or `\0`) to frame the data. Relying purely on counting `{` and `}` is not recommended due to escape characters.
*   **L3 (`ttL3JsonProtocol`):** Receives the complete JSON string from L2, calls `json.loads()`, and passes the resulting Python dictionary to L4. It catches JSON decoding errors and can send an error response back.

### 3. The Dict Protocol (Binary/Pickle/MessagePack)
*   **L2 (`ttL2DictParser`):** Uses a Length-Prefixed approach. It reads the first 4 bytes to determine the payload size (e.g., an integer representing 512 bytes). It buffers until exactly 512 bytes are received, then passes the binary payload to L3.
*   **L3 (`ttL3DictProtocol`):** Receives the binary payload, deserializes it (using `pickle`, `msgpack`, or similar), and delivers a native Python dictionary to L4.

---

## Blueprint: WebSocket Client

The WebSocket client utilizes the existing TCP connection handler but requires a specific L3 Protocol to manage the handshake and a masking mechanism for outgoing data.

1.  **L1 Transport:** Uses `ttL1TcpSocketHandler` in 'client' mode.
2.  **L3 Protocol (`ttL3WsClientProtocol`):**
    *   Generates a random base64 `Sec-WebSocket-Key`.
    *   Sends an HTTP GET request with `Upgrade: websocket`.
    *   Validates the server's HTTP 101 response.
    *   Instructs the L2 Parser to switch to WebSocket mode.
    *   **Crucial:** Applies a 4-byte mask to all outgoing WebSocket frames before sending them to L2 (as required by RFC 6455 for clients).
3.  **L4 API (`ttWsClient`):** Exposes `ttse__ws_connected`, `ttse__ws_rcv_data`, and `ttsc__send_message` to the developer.

---

## TaskTonic Framework: Dos & Don'ts

*   **Do:** Ensure all code, class names, variables, and comments are written exclusively in English.
*   **Do:** Start all statements inside a control block (like `if`, `for`, `while`) on a new, properly indented line. Never place code on the same line as the colon.
*   **Do:** Enforce a strict maximum line length of 120 characters across the framework to maintain readability.
*   **Do:** Always wrap markdown code blocks in exactly four backticks.
*   **Do:** Use the `Protocol` suffix for all Layer 3 classes to clearly distinguish them from Layer 4 `Session` classes.
*   **Don't:** Mix protocol state logic (L3) with framing logic (L2). Keep the layers strictly isolated.