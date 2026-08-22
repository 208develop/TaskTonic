# TaskTonic Unified API & Documentation Reference

## `File: docs\UnderTheHood\200 - TaskTonic api reference.md`

# TaskTonic API Reference

This document provides a technical overview of the core classes, methods, and framework directives available in the TaskTonic framework.

## Framework Directives (Meta-Flags)

Configuration variables defined at the class level to alter the framework's internal handling of that class are referred to as **Framework Directives** or **Tonic Meta-Flags**. They must be defined directly under the class definition, not inside `__init__`.

### 1. Service & Topology Directives
These flags control how a Liquid/Tonic is instantiated and how it fits into the parent-child (base-infusion) hierarchy.

*   **`_tt_is_service`** (Type: `bool` | `str`)
    *   **Functionality:** Marks the class as a Singleton Service. If set to `True`, it uses the class name (or explicitly passed name). If set to a `str` (e.g., `"networking_selector_service"`), it enforces that specific service name globally. Any subsequent instantiations of this class will return the already running instance from the Ledger.
*   **`_tt_base_liquid`** (Type: `bool`)
    *   **Functionality:** If `True`, the Liquid will act as a root entity. It will *not* adopt the calling Tonic as its parent (`base`). This is extremely useful for detached background services.
*   **`_tt_force_name`** (Type: `str`)
    *   **Functionality:** Forces instances of this class to always use the specified name, completely ignoring any `name` kwargs passed during `__init__`. 

### 2. Lifecycle & Garbage Collection Directives
These flags dictate how Tonics and Catalysts behave when their tasks or dependencies are completed.

*   **`_tt_auto_finish_without_infusions`** (Type: `bool`)
    *   **Functionality:** Determines whether a Catalyst or Tonic should automatically trigger its `finish()` sequence when all its active guest infusions (children/tasks) have completed. Set to `False` for persistent background servers.
*   **`_tt_non_critical_infusion`** (Type: `bool`)
    *   **Functionality:** Marks a Tonic as a background or "daemon" task. If a Catalyst or parent Liquid only has `_tt_non_critical_infusion`s remaining attached to it, the parent will shut down instead of staying alive for them.

### 3. Logging Directives
These flags override the default logging configuration inherited from the application formula or parent base.

*   **`_tt_force_log_mode`** (Type: `ttLog` enum | `str`)
    *   **Functionality:** Hardcodes a specific logging verbosity level for the class (e.g., `ttLog.QUIET` or `'quiet'`). It ensures the Tonic logs at this specific level regardless of global settings.
*   **`_tt_force_stealth_logging`** (Type: `bool`)
    *   **Functionality:** A forceful override to completely silence the Liquid (`ttLog.STEALTH`), suppressing all lifecycle and sparkle logs. Used heavily by high-frequency internal classes (like `ttTimer` or `SelectorService`) to prevent console spam and memory overhead.

---

## Base Architecture

### `ttLiquid`
The foundational class. It manages identity, Ledger registration, lifecycle status, and parent/child (base/infusion) hierarchy.

**Properties:**
*   `id` (int): Unique identifier from the Ledger.
*   `name` (str): Human-readable name.
*   `base` (`ttLiquid`): The parent context that created this liquid.
*   `infusions` (list): Child liquids created by this instance.
*   `life_cycle` (`ttLC`): The current execution state.

**Core Methods:**
*   `finish()`: Initiates the static destruction sequence. Cascades to all infusions.
*   `set_log_mode(log_mode)`: Dynamically changes the logging verbosity (e.g., `ttLog.QUIET`).

---

### `ttTonic`
Inherits from `ttLiquid`. The active worker agent. It adds the Sparkle execution queue, State Machine, and logging capabilities.

**State Machine Methods:**
*   `to_state(state, force_reenter=False)`: Requests a transition to a new state.
*   `reenter_current_state()`: Forces `on_exit` then `on_enter` for the current state.
*   `get_active_state()` / `get_current_state_name()`: Returns the string name of the current state.

**Lifecycle Hooks (To be overridden):**
*   `ttse__on_start(self)`: Fired immediately after creation.
*   `ttse__on_enter(self)`: Fired when entering any state.
*   `ttse__on_exit(self)`: Fired when leaving any state.
*   `ttse__on_finished(self)`: Fired during the shutdown sequence for cleanup.

**Commands:**
*   `ttsc__finish()`: Queues the command to gracefully shut down this Tonic and its children.

---

### `ttCatalyst`
Inherits from `ttTonic`. The engine that owns a thread and a queue, processing Sparkles.

**Core Methods:**
*   `start_sparkling()`: Begins the main execution loop. Blocks if it is the Main Catalyst (id 0); otherwise spawns a background thread.
*   `sparkle()`: The actual continuous `while` loop that fetches and executes queue items.

---

### `ttFormula`
The application entry point. Configures the environment and starts the Main Catalyst.

**Methods (To be overridden):**
*   `creating_formula()`: Return a tuple of configuration settings (e.g., logging rules, project name).
*   `creating_main_catalyst()`: Override to use a custom Main Catalyst (like `ttPyside6Ui` or `ttDistiller`).
*   `creating_starting_tonics()`: Instantiate your initial application Tonics here.

---

## Central Utilities

### `ttLedger`
A thread-safe singleton registry.
*   `update_formula(formula, val=None)`: Injects settings into the global `ttStore`.
*   `get_tonic_by_name(name)`: Retrieves a running Tonic instance.
*   `get_service_by_name(service)`: Retrieves a running Singleton Service.

### `ttSparkleStack`
Thread-local context manager tracking execution flow.
*   `get_tonic()`: Returns the Tonic currently executing a Sparkle.
*   `get_stack()`: Returns the current execution stack payload.

---

## Timers (`TaskTonic.ttTimer`)
All timers are `ttLiquid` instances. They start immediately upon creation.

**Common Methods:**
*   `.start()`: Starts or resumes the timer.
*   `.stop()`: Halts the countdown.
*   `.restart()`: Stops, recalculates expiration, and starts again.
*   `.change_timer(...)`: Modifies the duration without restarting.
*   `.finish()`: Destroys the timer.

**Timer Classes:**
*   `ttTimerSingleShot(seconds, name, sparkle_back)`: Fires once. Useful for timeouts/watchdogs.
*   `ttTimerRepeat(seconds, name, sparkle_back)`: Fires continuously at the set interval.
*   `ttTimerPausing(seconds, name, sparkle_back, start_paused)`: Includes `.pause()` and `.resume()` methods.
*   `ttTimerEveryYear`, `ttTimerEveryMonth`, `ttTimerEveryWeek`, `ttTimerEveryDay`, `ttTimerEveryHour`, `ttTimerEveryMinute`: Absolute scheduled timers (e.g., `ttTimerEveryWeek(day="sunday", hour=2)`).

---

## Data Store (`ttStore` and `Item`)

### `Store` (Accessed via `self.ledger.formula`)
*   `at(path) -> Item`: Generates a cursor for a specific path.
*   `get(path, default=None)`: Quick read.
*   `set(path_or_data, value, notify=True)`: Write data (supports dict batching).
*   `subscribe(path, callback, recursive=False, extract=None, trigger_now=False, ignore_source=None, owner=None)`: Binds a callback to data mutations.
*   `unsubscribe(target)`: Removes a listener (usually pass `self` as the target).
*   `group(source_id=None, notify=True)`: Context manager to batch writes.
*   `source(source_id)`: Context manager to tag writes with an origin ID.

### `Item` (Cursor)
*   `.v`: Property to read/write the value.
*   `.parent`: Returns cursor to parent container.
*   `.list_root`: Returns cursor to nearest array container (`#`).
*   `set(data, value, notify=True)`: Write relative to cursor.
*   `get(key, default=None)`: Read relative child.
*   `append(prefix=None)`: Creates a new auto-incrementing child node.
*   `children(prefix=None)`: Iterator of child `Item` nodes.
*   `link_to(target_path, bubble_events=False)`: Creates a symlink alias to another store path.

---

## Testing (`ttDistiller`)

Replaces `ttCatalyst` for synchronous testing and trace generation.

**Core Methods:**
*   `sparkle(sparkle_count=None, timeout=None, till_state_in=None, till_sparkle_in=None, contract=None)`: Cranks the engine. Returns a `status` dictionary trace.
*   `stat_print(statuses)`: Prints a formatted execution trace to the console.

**Markdown Generator API:**
*   `md_create(title)`: Initializes the document.
*   `md_add_txt(text)`: Appends custom text.
*   `md_add_mermaid_flow(statuses)`: Generates an SVG-style sequence diagram.
*   `md_add_trace_table(statuses)`: Generates a detailed step-by-step table.
*   `md_get_output()`: Returns the compiled Markdown string.

---

# Additional User Documentation & Guides

## `File: docs\documentation.md`



---

## `File: docs\index.md`

# Welcome to TaskTonic 🧪

<img src="assets/tasktonic-impression.png" align="left" width="350" style="margin-right: 20px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Concept">

**A Refreshing Approach to Python Concurrency.**

TaskTonic is designed to eliminate the headaches of traditional Python concurrency. No more wrestling with complex `asyncio` loops, unpredictable threads, or deadlocking locks.

## Philosophy & Metaphor

The core philosophy is based on the **Tonic**. Think of your running application as a glass of tonic. It comes to life through **Sparkles**, the **bubbles** rising in a liquid.

- **The Flow:** Code is executed in small, atomic units called *Sparkles*.
- **The Fizz:** When these Sparkles flow continuously, the application "fizzes" with activity. It feels like a single, cohesive whole, even though it may be performing multiple logical processes simultaneously.
- **The Rule:** A Sparkle must be short-lived. If one bubble takes too long to rise (blocking code), the flow stops, and the fizz goes flat.

<div style="clear: both;"></div>

This architecture allows you to write highly responsive, concurrent applications—like fluid UIs, complex simulations, or heavy IoT controllers—without the race conditions of multi-threading.

---

## 🚀 Quickstart

Get started immediately. Install TaskTonic via pip:

```bash
pip install tasktonic
```

*Tip: TaskTonic comes with a built-in generator. Run `python -m TaskTonic` in your terminal to instantly create a starter file!*

---

## Hello World, the TaskTonic way

TaskTonic uses smart naming conventions (introspection) to automatically route your logic, eliminating complex threading boilerplate. To understand the code below, you only need to know three concepts:

1. **`ttFormula`**: The starting recipe. It boots up the engine, applies configuration, and launches your first workers.
2. **`ttTonic`**: A stateful worker agent. Every Tonic has a built-in state machine.
3. **Sparkles (`ttse__` / `ttsc__`)**: Methods prefixed with `ttse__` (Event) or `ttsc__` (Command) don't run immediately. They are automatically placed on a safe, non-blocking queue.

Notice how clean the state transitions (`to_state`) and timer events (`on_tm_step`) are handled without a single `if/else` block!

```python
from TaskTonic import *

class HelloWorld(ttTonic):
    def __init__(self, interval=1.5):
        super().__init__()
        self.interval = interval

    # ttse_ = TaskTonic Sparkle Event. 
    # 'on_start' is automatically queued when this Tonic is created.
    def ttse__on_start(self):
        # Start a non-blocking background timer named 'tm_step'
        ttTimerRepeat(seconds=self.interval, name='tm_step')
        # Set the active state to "hello"
        self.to_state('hello')

    # Automatically runs when the Tonic enters the 'hello' state,
    # so this sparkle is executed right after ttse__on_start.
    def ttse_hello__on_enter(self):
        self.log('Hello world')
    # Now, the framework waits for a new command or event sparkle.

    # Automatically catches the 'tm_step' timer, ONLY when in the 'hello' state
    def ttse_hello__on_tm_step(self, tinfo):
        self.to_state('welcome')

    # Similar events, but in the "welcome" state with different behavior
    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.to_state('ending')

    def ttse_ending__on_tm_step(self, tinfo):
        # Gracefully shut down this Tonic and clean up timers
        self.ttsc__finish()

# The Formula is the entry point that configures and launches your application
class MyApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'HELLO WORLD'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        # Create our first worker agent
        HelloWorld(1.5)

if __name__ == '__main__':
    MyApp()
```

## 📚 Explore the Examples

Want to see TaskTonic in action across different scenarios? We have a comprehensive collection of examples covering everything from PySide6 UIs and UDP communication to active data stores and state machine simulations.

[**Check out all examples in our GitHub repository ↗**](https://github.tasktonic.dev)

---

## `File: docs\tasting-the-tonic.md`

# 🧪 Tasting The Tonic

<img src="../assets/tasktonic-tasting.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">
Welcome to the Tonic Bar! If you are tired of the traditional `async/await` virus infecting your codebase, or debugging multi-threading race conditions, you are in the right place. 

TaskTonic introduces a paradigm called **Sparkling Programming**. Instead of blocking threads or fighting the Global Interpreter Lock, you break your code down into small, atomic, non-interruptible units of work called **Sparkles**. 

Let's pour our first glass and see how it works!

---

## Step 1: Preparation (The Setup)

Before we start brewing, you need to install the framework and get familiar with the ingredients.

**1. Install TaskTonic:**
Open your terminal and install the package via pip:
```bash
pip install tasktonic
```

2. Read the Manuals:
TaskTonic is powerful, but it requires a slightly different way of thinking. Before building massive applications, we highly recommend reading the core documentation located in the _documents folder of the repository. Understanding the ttCatalyst, the ttLedger, and the State Machine will save you hours of debugging later!
3. Generate the Starter File:
TaskTonic comes with a built-in generator. Run this command in your terminal to instantly create a hello_tasktonic.py file in your current directory:
python -m TaskTonic

## Step 2: The Recipe (Hello World)
If you open the generated hello_tasktonic.py file, you will see the following code. This is a fully functioning, state-driven, concurrent application.
You can run it directly by typing python hello_tasktonic.py.
```python
from TaskTonic import *

class HelloWorld(ttTonic):
    def __init__(self, interval=1.5):
        super().__init__()
        self.interval = interval

    def ttse__on_start(self):
        ttTimerRepeat(seconds=self.interval, name='tm_step')
        self.to_state('hello')

    def ttse_hello__on_enter(self):
        self.log('Hello world')

    def ttse_hello__on_tm_step(self, tinfo):
        self.to_state('welcome')

    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.to_state('ending')

    def ttse_ending__on_tm_step(self, tinfo):
        self.ttsc__finish()


class myApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'HELLO WORLD'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        HelloWorld(1.5)


if __name__ == '__main__':
    myApp()
```

## Step 3: Breaking Down the Magic

How does this actually work without a `while True` loop or `time.sleep()`? Let's break it down concept by concept.

### 1. The Formula and The Catalyst
At the very bottom, we define `myApp(ttFormula)`. The Formula is the entry point of your application. It does three vital things behind the scenes:
1. It configures the system (like setting the logging to screen).
1. It starts the ttCatalyst. The Catalyst is the underlying engine of TaskTonic. It runs a continuous loop in the background, pulling tasks from a queue and executing them sequentially.
1. It creates our first "worker" agent: HelloWorld().

### 2. The Tonic and Sparkle Naming (ttse__)
HelloWorld inherits from `ttTonic`. A Tonic is a stateful worker. It doesn't run code directly; instead, it places work orders (called `Sparkles`) onto the Catalyst's queue. TaskTonic uses smart naming conventions to automatically route these Sparkles:

1. `ttsc__ (Command)`: An external request to do something.
1. `ttse__ (Event)`: A reaction to an internal event, like a timer or a startup sequence.
When our Tonic is created, the framework automatically places the `ttse__on_start` event on the queue.

### 3. State Machines (self.to_state)
Every ttTonic is a built-in state machine. By default, a Tonic has no state (state = -1).
In `ttse__on_start`, we call `self.to_state('hello')`.
When the state changes, the framework looks for a Sparkle named `ttse_[state_name]__on_enter`. That is why `ttse_hello__on_enter` is automatically executed, logging "Hello world" to your screen!

### 4. Timers and Automatic sparkle_back
In TaskTonic, you must never use `time.sleep()`, as it would freeze the Catalyst engine. Instead, we use a `ttTimer` like `ttTimerRepeat`.
Look at this line:
`ttTimerRepeat(seconds=self.interval, name='tm_step')`

Notice that we didn't tell the timer what function to call when it expires! This is TaskTonic's automatic callback routing at work:
1. Because we named the timer tm_step, the framework automatically looks for an event sparkle named `ttse__on_tm_step`.
1. Because our Tonic is currently in the hello state, it specifically looks for `ttse_hello__on_tm_step`.
When the timer fires 1.5 seconds later, it hits `ttse_hello__on_tm_step`, which changes the state to welcome. This triggers `ttse_welcome__on_enter`, logging "Welcome to TaskTonic".

### 5. Finishing Gracefully
Finally, the timer fires again while we are in the ending state. This hits `ttse_ending__on_tm_step`, where we call `self.ttsc__finish()`.
This is the official stop command. It halts the state machine, cleans up any active timers, deregisters the Tonic from the Ledger, and allows the application to shut down cleanly without leaving zombie threads behind.


** Welcome to Sparkling Programming! **




---

## `File: docs\ai_integration.md`

# AI Integration (Cursor, Cline, ChatGPT & Claude)

We use AI daily to write code, and we know many of you do too. However, because Large Language Models are heavily trained on traditional Python concurrency patterns (like `asyncio`, `await`, and `time.sleep()`), they need a little context to understand TaskTonic's unique "Sparkling" event-driven model.

To make this as seamless as possible, we provide a live, pre-compiled AI SDK. Feeding this context to your AI ensures it writes perfect, non-blocking TaskTonic code right out of the gate.

---

## 1. Using AI IDEs (Cursor, Roo-Code, Continue)

To ensure your AI assistant follows TaskTonic's strict formatting and architectural rules automatically within your editor, create a `.clinerules` (for Cline/Roo-Code) or `.cursorrules` (for Cursor) file in the root of your new project. If you use Continue.dev, add this to your `config.json` system prompt.

Copy and paste the following snippet:

```text
# Project Rules
You are building an application using the TaskTonic concurrency framework.

## Framework Knowledge Base
Whenever you need to understand TaskTonic routing, Sparkles, or need implementation examples, 
you MUST fetch and read the raw markdown context from the official TaskTonic AI SDK:
* Core Rules: [https://tasktonic.dev/ai_sdk/rules.md](https://tasktonic.dev/ai_sdk/rules.md)
* API & Architecture: [https://tasktonic.dev/ai_sdk/api.md](https://tasktonic.dev/ai_sdk/api.md)
* Code Examples: [https://tasktonic.dev/ai_sdk/examples.md](https://tasktonic.dev/ai_sdk/examples.md)
* Practical Tests: [https://tasktonic.dev/ai_sdk/tests.md](https://tasktonic.dev/ai_sdk/tests.md)

## Core Directives
* All generated code, variables, and comments MUST be in English.
* Never place execution statements on the same line after an 'if' colon.
* Maximum line length is strictly 120 characters.
```

---

## 2. Using Web-Based AI (ChatGPT, Claude, Gemini)

If you use a web-based AI, you must explicitly provide the framework rules to prevent it from reverting to standard Python concurrency patterns.

### Claude (Anthropic)
Claude excels at coding when using the **Projects** feature.
1. Create a new Project in Claude.
2. In the "Custom Instructions" for the project, paste the text snippet from the IDE section above.
3. Download the four `.md` files from `https://tasktonic.dev/ai_sdk/` and upload them to the Project Knowledge base. Claude will now natively understand TaskTonic.

### ChatGPT (OpenAI)
ChatGPT can browse the web to fetch documentation dynamically.
1. Create a **Custom GPT** or use the **Custom Instructions** setting.
2. Paste the text snippet from the IDE section above. 
3. When asking complex questions, explicitly tell ChatGPT: *"Please read the TaskTonic examples from the URLs in my instructions before generating the code."*

### Gemini (Google)
1. Create a **Gem** (if you have Advanced) or start a new chat.
2. Provide the URLs to the SDK and ask Gemini to analyze them first, or copy-paste the contents of `rules.md` and `api.md` as your first prompt to establish the base knowledge.

---

## What is in the AI SDK?

The `https://tasktonic.dev/ai_sdk/` directory contains raw, unstyled Markdown files. They are not meant for human reading, but are highly optimized (low token count) for Large Language Models.

* **`rules.md`**: The absolute "Constitution" of TaskTonic. It explicitly forbids the AI from using `time.sleep()`, `asyncio`, or thread locks, and forces it to use the FIFO Catalyst queue and `ttTimer` components.
* **`api.md`**: A bundled version of the core component documentation (`ttTonic`, `ttStore`, `ttCatalyst`).
* **`examples.md`**: Real-world examples (like HTTP servers, PySide UIs, and UDP connections) so the AI can mimic the exact syntax.
* **`tests.md`**: The framework's test suite, which provides the AI with flawless, working edge-cases and Distiller contract configurations.

---

## `File: docs\_In the future (or not)\IP communication roadmap.md`

# TaskTonic Future Architecture Roadmap: IP, Protocols & Visual Dashboards

This document serves as the architectural vision and blueprint for expanding the TaskTonic framework into network communications (UDP, HTTP, HTTPS, MQTT) and a declarative, vector-based user interface layer.

---

## 1. Core Principles of the Network Layer

All future network expansions will build upon the existing `SelectorHandler` infrastructure. By hooking the underlying native TCP/UDP sockets directly into the selector engine via `EVENT_READ`, TaskTonic handles multi-device networking **synchronously within a single background thread**, completely avoiding thread-safety issues or overhead from external concurrency engines.

---

## 2. UDP Integration (The Immediate Next Step)

UDP (User Datagram Protocol) is essential for high-speed, low-overhead local smart home automation, specifically for components like **WiZ Bulbs** (which listen natively on UDP port 38899).

### Architectural Changes
* **Connectionless:** No `accept()` or `connect()` handshakes are required. The socket simply listens or throws datagrams.
* **No De-fragmentation:** Unlike TCP, UDP delivers packets atomically. The 4-byte framing header and `rcv_buf` reconstruction logic are obsolete; `recvfrom()` returns the full payload immediately.
* **Source Tracking:** Every incoming datagram returns a `(data, addr)` tuple. The sender's address (`addr`) must be tracked to route replies.

### Code Blueprint: `UdpSocketHandler`

```python
import socket
import pickle


class UdpSocketHandler:
    def __init__(self, host, port, as_server=False):
        self.host = host
        self.port = port
        self.as_server = as_server
        
        # SOCK_DGRAM specifies UDP
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        
        if self.as_server:
            self.sock.bind((self.host, self.port))

    def handle_read(self):
        """Called by the SelectorHandler when a UDP packet arrives."""
        try:
            data, addr = self.sock.recvfrom(65535)
            payload = pickle.loads(data)
            return payload, addr
        except Exception:
            return None, None

    def send_data(self, payload, target_addr):
        """Sends an atomic datagram to a specific target address."""
        try:
            data = pickle.dumps(payload)
            self.sock.sendto(data, target_addr)
        except Exception:
            pass
```

---

## 3. HTTP & HTTPS Integration (Shelly Components)

Shelly components expose a powerful local HTTP REST API. Integrating HTTP expands TaskTonic into a web-aware framework.

### HTTP Implementation Strategies
1. **Client Mode (TaskTonic commands Shelly):** TaskTonic sends a quick, standard HTTP GET request to the Shelly IP (e.g., `http://192.168.1.50/relay/0?turn=toggle`).
2. **Server Mode / Webhooks (Shelly commands TaskTonic):** Instead of continuous "long-polling" requests which hog resources, the Shelly is configured via its web UI to trigger an **I/O Action (Webhook)**. When a physical switch is flipped, Shelly fires an instantaneous HTTP GET to TaskTonic's lightweight HTTP Server (e.g., port 8080). TaskTonic parses the URL and immediately maps it to a Sparkle.

---

### Deep Dive: Is HTTPS a Big Step?

**Yes, transitioning from raw HTTP to HTTPS is a significant technical milestone.** While HTTP is just plain text sent over a standard TCP socket, HTTPS injects a mandatory **SSL/TLS cryptographic layer** right between TCP and HTTP.

```
HTTP:  [ Application (Plain Text) ] ----> [ TCP Socket ]
HTTPS: [ Application (Plain Text) ] ----> [ SSL/TLS Encryption ] ----> [ Secure TCP Socket ]
```

#### The Challenges of HTTPS in a Native Socket Framework:
1. **The TLS Handshake:** Before a single byte of data can be read, a complex multi-step cryptographic handshake must occur to exchange keys and verify identities.
2. **Certificate Management:** * **Server Mode:** If TaskTonic acts as an HTTPS server to receive secure webhooks, you **must** supply an SSL certificate (`.crt`) and a private key (`.key`). Local devices will reject self-signed certificates unless you manually force them to trust your custom Root CA.
   * **Client Mode:** If TaskTonic connects to a secure external server, it needs to verify the remote certificate using a local store of trusted authorities.
3. **Socket Wrapping:** In native Python sockets, you cannot just read/write anymore. You must wrap the raw socket using Python's `ssl` module.

#### Impact on `SelectorHandler`:
Fortunately, once an SSL socket finishes its handshake, it can still be registered with the `SelectorHandler` for `EVENT_READ`. However, the wrapping boilerplate introduces extra complexity:

```python
import socket
import ssl

# Example of wrapping a raw socket for HTTPS Server Mode
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(certfile="server.crt", keyfile="server.key")

raw_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
secure_socket = context.wrap_socket(raw_socket, server_side=True)
```

**Conclusion on HTTPS:** For purely local home automation networks (isolated Wi-Fi), raw HTTP is usually preferred due to zero certificate overhead. If external cloud interaction or absolute local encryption is required, the `ssl` module integration must be implemented.

---

## 4. MQTT Integration (The Unified Smart Home Backbone)

MQTT (Message Queuing Telemetry Transport) introduces a lightweight Pub/Sub architecture via a central agent (e.g., a **Mosquitto Broker**).

### Why MQTT is Superior for Smart Homes
* **Decentralized IPs:** TaskTonic no longer needs to keep track of individual Shelly IP addresses or host an HTTP Webhook server. It opens **one permanent TCP connection** to the Mosquitto Broker and subscribes to relevant topics.
* **1:1 Mapping with Store Paths:** MQTT uses a hierarchical slash-separated topic structure that mirrors TaskTonic's Store Paths perfectly.

### Architectural Harmony
Because an MQTT client library (like `paho-mqtt`) allows you to extract its underlying raw TCP file descriptor, you can effortlessly register the Mosquitto connection straight into the `SelectorHandler`. Incoming MQTT payload updates automatically translate directly to targeted Ledger paths:

```python
def on_mqtt_message(client, userdata, message):
    path = message.topic  # e.g., "tasktonic/store/livingroom/switch_1"
    payload = message.payload.decode('utf-8')
    
    ledger = ttLedger.get_instance()
    tonic = ledger.get_tonic_by_path(path)
    
    if tonic is not None:
        # Automatically direct the external network state to the correct internal Tonic
        tonic.ttse__on_external_update(payload)
```

---

## 5. Declarative SVG Dashboards

The future UI layer allows developers to draw beautiful, responsive dashboards using standard vector design software like **Inkscape**, completely bypassing HTML/CSS layout grid nightmares.

```
+------------------+      Sets ID to:       +------------------------+
| Inkscape Drawing |  ===================>  |  "tt_kitchen_light_1"  |
+------------------+                        +------------------------+
                                                        ||
                                                        || (Auto-Maps)
                                                        \/
                                            +------------------------+
                                            |  TaskTonic Store Path: |
                                            |  "kitchen/light_1"     |
                                            +------------------------+
```

### The Workflow Blueprint
1. **Design:** Draw the UI interface visually in Inkscape. Every interactive component (button, bulb, background panel) is given a specific **Object ID** following a naming convention that maps directly to the TaskTonic Store Paths (e.g., an ID of `tt_kitchen_light_1` maps to path `kitchen/light_1`).
2. **Parse:** Upon startup, TaskTonic's lightweight web server uses an XML parser (`xml.etree.ElementTree`) to scan the SVG file, automatically creating data bindings for every element prefixed with `tt_`.
3. **Stream (WebSockets):** The server serves the SVG to any screen or mobile device. A universal, lightweight embedded JavaScript engine handles bidirectional real-time communication over a persistent WebSocket connection:
   * **User Interaction:** Clicking an SVG element in the browser immediately relays a JSON action object back to TaskTonic over the WebSocket, pushing a Sparkle onto the queue.
   * **State Updates:** When an internal Tonic shifts state (e.g., via a UDP or MQTT event), TaskTonic pushes a state message down the WebSocket. The frontend JavaScript instantly locates the corresponding SVG ID and modifies its visual attributes (e.g., changing CSS `fill` colors to yellow) in real-time.

---

## Summary of Protocol Capabilities

| Protocol | Purpose in TaskTonic | Connection Style | Overhead | Complexity |
| :--- | :--- | :--- | :--- | :--- |
| **UDP** | WiZ Bulbs control | Connectionless Datagram | Lowest | Low |
| **HTTP** | Shelly controls & webhooks | Short-lived TCP per request | Medium | Low |
| **HTTPS** | Encrypted webhooks / external APIs | Secure TCP with TLS handshake | High | High (Certificates) |
| **MQTT** | Unified Shelly / Broker fabric | Single permanent TCP connection | Lowest | Low (via library) |
| **WebSockets**| Real-time SVG UI syncing | Single persistent HTTP Upgrade | Low | Medium |

---

## `File: docs\_In the future (or not)\finish sequence diagram.md`


```mermaid
sequenceDiagram
title: Standard finish sequence for a Tonic

    participant B as Base Tonic
    participant T as Tonic
    participant I as Tonic Infusion
    participant L as Ledger
    participant C as Catalyst
    
    B->>T: finish()
    T->>T: ttsc__finish()
    activate T
        note over T: ttsc__finish()<br>if normal finish:<br>set life_cycle to FNS_MUST
        note over T: Alter sparkle execution:<br>only accept sparkles from infusions<br>and system spakles
        T->>T: ttse__on_start_finishing(caller)
    deactivate T
    activate T
    note over T: ttse__on_start_finishing(caller)<br>--user can prospone finishing with own implementatie--<br>finish all infusions
    rect rgb(72, 143, 156)
        note over T,L: not executed when no infusions present<br>or executed for every infusion
        T->>+I: finish()
        deactivate T
        I->>I: ttsc__finish()
        I->>I: ttse__on_start_finishing()
        note over I: finish infusions if any
        I->>I: _ttss__complete(self)
        I->>I: _ttss__on_completion(self)
        I-->>+T: _ttss__on_infusion_completed
        I->>-L: unregister()
    end

        T->>-T: _ttss__complete()

    
    activate T
        note over T: _ttss__complete:<br> stop statemachine<br>
        T->>T: ttse__on_finished()
        T->>T: _ttss__on_completion()
        T->>B: _ttss__on_infusion_completed(self)
        T->>C: _ttss__remove_tonic_from_catalyst(self.id)
        T->>T: _ttss__on_completion()
    deactivate T
    activate T
        T->>L: unregister()
        note over T:id=-1<br>life_cycle=COMPLETED<br>deactivate callables<br>get ready for garbage collection
    deactivate T
```



``` mermaid
sequenceDiagram
participant A as Systeem A
participant B as Systeem B

rect rgb(194, 240, 242)
    Note right of A: Fase 1 (Licht)
    A->>B: Start proces
end

rect rgb(124, 196, 204)
    Note right of A: Fase 2 (Medium-licht)
    B-->>A: Bevestiging
end

rect rgb(72, 143, 156)
    Note right of A: Fase 3 (Medium-donker)
    A->>B: Data overdracht
end

rect rgb(17, 33, 41)
    Note right of A: Fase 4 (Donker - let op tekstkleur!)
    B-->>A: Voltooid
end
```
```mermaid
sequenceDiagram
    autonumber
    
    participant App as TestApp
    participant C as 00 [Catalyst]
    participant T1 as 01 [TonicUnderTest]
    participant I2 as 02 [02.INF]
    participant I3 as 03 [03.INF]
    participant I4 as 04 [04.INF]
    participant I5 as 05 [05.INF]

    %% --- CREATIE FASE ---
    rect rgb(40, 50, 60)
        Note over App, I5: FASE 1: OPBOUW (Creation Cycle)
        App->>C: Start tt_main_catalyst
        App->>T1: Start TonicUnderTest
        
        Note over T1: Tijdens __init__ van 01
        T1->>I2: Creëert 02.INF (inf_in_init)
        
        Note over T1: Tijdens ttse__on_start van 01
        T1->>I3: Creëert 03.INF (inf_in_start)
        
        Note over I3: Tijdens __init__ van 03
        I3->>I4: Creëert 04.INF (inf_in_init)
        
        Note over I3: Tijdens ttse__on_start van 03
        I3->>I5: Creëert 05.INF (inf_in_start)
    end

    %% --- TOP DOWN CASCADE ---
    rect rgb(60, 60, 60)
        Note over App, I5: FASE 2: TOP-DOWN AFBOUW (Finish Cascade)
        App->>T1: dut.finish()
        T1->>T1: Status: FNS_WAIT_FOR_DEPENDING
        T1->>I2: finish()
        T1->>I3: finish()
        
        I3->>I3: Status: FNS_WAIT_FOR_DEPENDING
        I3->>I4: finish()
        I3->>I5: finish()
    end

    %% --- BOTTOM UP COMPLETION ---
    rect rgb(50, 70, 80)
        Note over App, I5: FASE 3: BOTTOM-UP VOLTOOIING (Completion Cascade)
        
        %% Onafhankelijke bladeren sluiten af
        I2->>I2: Voltooid
        I2-->>T1: _ttss__on_infusion_completed(02)
        
        I4->>I4: Voltooid
        I4-->>I3: _ttss__on_infusion_completed(04)
        
        I5->>I5: Voltooid
        I5-->>I3: _ttss__on_infusion_completed(05)
        
        %% Knooppunt 03 sluit af
        Note over I3: 03 is nu leeg en kan afronden
        I3->>I3: Voltooid
        I3-->>T1: _ttss__on_infusion_completed(03)
        
        %% Hoofdknooppunt sluit af
        Note over T1: 01 is nu leeg en kan afronden
        T1->>T1: Voltooid
        T1-->>C: _ttss__remove_tonic_from_catalyst(01)
    end
    
    %% --- FINAL RESOLUTION ---
    rect rgb(50, 80, 50)
        Note over App, I5: FASE 4: SYSTEEM AFSLUITING
        Note over C: Catalyst herkent dat hij leeg is
        C->>C: ttsc__finish() & complete()
    end
```

---

## `File: docs\_In the future (or not)\distiller_output_sample.md`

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


---

## `File: docs\_In the future (or not)\Future distiller.md`

# TaskTonic Distiller Crucible: The Future of Event-Driven Testing

## Overview
The **Distiller Crucible** is a conceptual expansion of the `ttDistiller` laboratory environment. 
It envisions a completely independent, event-driven testing ecosystem that runs parallel to the 
production catalysts, offering unprecedented control, observation, and manipulation of 
TaskTonic applications.

## Core Features

### 1. The Time Machine (Record & Replay)
A lightweight, silent logger on the production `ttCatalyst` that records only incoming external 
triggers and original states. If a bug occurs, this binary log can be loaded into the 
Distiller Crucible. It acts as a DVR for the framework, replaying the exact sequence of sparkles 
with identical timing and payloads, ensuring 100% reproducibility of asynchronous race conditions.

### 2. The Chaos Catalyst (Chaos Engineering)
A specialized test catalyst designed to break the system rather than assist it. Configured via 
contracts, it randomly drops sparkles from the queue (simulating network loss), delays or 
prematurely fires timers, and injects fuzzed data into probes. This ensures `ttLiquid` tonics 
are robust and fail gracefully into error states rather than freezing.

### 3. Hot-Swapping & State Injection
Moves beyond observation into active manipulation. Using triggers, developers can pause the 
execution queue dynamically. For example, a contract can specify to pause when a tonic enters 
a certain state. Developers can then use a console or test script to live-mutate variables 
(probes). Once resumed, the system's reaction to the injected reality can be immediately observed.

### 4. Auto-Mocking Tonics
To test a single tonic in isolation within a complex chain, the Crucible automatically generates 
"shadow tonics" based on state-machines and `till_sparkle_in` contracts. These hollow shells 
return the exact required sparkles at the right moments without executing the heavy underlying 
logic, isolating the component under test.

### 5. Live Telemetry Dashboard
Replaces static end-of-run Markdown exports with a real-time WebSocket data stream to a local 
web interface. Developers can watch a live-updating Mermaid diagram and state blocks that 
dynamically change color (e.g., green for `ACTIVE`, red for `FNS_MUST`) as the test executes.

## Implementation via ttSparkleStack
The entire Crucible ecosystem can be elegantly implemented by leveraging the `ttSparkleStack`. 
Because every single execution across all catalysts passes through the `push()` and `pop()` 
methods of the stack, it serves as the ultimate, centralized interception point. 

By attaching a static `ttCrucible` listener to the stack:
*   **Recording:** `push()` silently serializes payloads and sources to a file without queue overhead.
*   **Chaos/Mutation:** `push()` checks the Crucible for active contracts before executing the 
    sparkle. If a chaos rule matches, it can modify `args`, overwrite `kwargs`, or deliberately 
    abort the execution.
*   **Hot-Swapping:** `push()` can evaluate a trigger and, if met, block the current thread 
    safely while exposing the instance variables to the testing interface for live injection.

This ensures zero changes are needed in the core `ttCatalyst` logic, keeping production blazing fast.

---

## `File: docs\_In the future (or not)\kladblok.md`

```mermaid
graph TD
    subgraph Scenario 1: Standard Server
        L4_1[L4: ttL4HttpServer Orchestrator] -->|ttConnection type: from_server| L3_1[L3: ttL3HttpSession]
        L3_1 -->|Spawns| L2_1[L2: ttL2HttpParser]
        L2_1 -->|Spawns| L1_1[L1: ttL1TcpSocketHandler]
    end

    subgraph Scenario 2: Simple Server
        L4_2[L4: ttL4SimpleHttpServer Router] -->|ttConnection type: from_server| L3_2[L3: ttL3PassThroughSession]
        L3_2 -->|Spawns| L2_2[L2: ttL2HttpParser]
        L2_2 -->|Spawns| L1_2[L1: ttL1TcpSocketHandler]
    end

    subgraph Scenario 3: HTTP GET
        L4_3[L4: ttL4HttpGet Client] -->|ttConnection type: client| L3_3[L3: ttL3HttpClientSession]
        L3_3 -->|Spawns| L2_3[L2: ttL2HttpParser]
        L2_3 -->|Spawns| L1_3[L1: ttL1TcpSocketHandler Connect]
    end

    subgraph Scenario 4: HTTP POST
        L4_4[L4: ttL4HttpPost Client] -->|ttConnection type: client| L3_4[L3: ttL3HttpClientSession]
        L3_4 -->|Spawns| L2_4[L2: ttL2HttpParser]
        L2_4 -->|Spawns| L1_4[L1: ttL1TcpSocketHandler Connect]
    end

    subgraph Scenario 5: Transparent TCP
        L4_5[L4: ttL4TcpTransparent App] -->|ttConnection type: client/server| L3_5[L3: ttL3TcpPassThroughSession]
        L3_5 -->|Spawns| L2_5[L2: ttL2RawParser No Parsing]
        L2_5 -->|Spawns| L1_5[L1: ttL1TcpSocketHandler]
    end

    subgraph Scenario 6: TCP Dict Exchange
        L4_6[L4: ttL4DictApp Orchestrator] -->|ttConnection type: client/server| L3_6[L3: ttL3DictSession]
        L3_6 -->|Spawns| L2_6[L2: ttL2DictParser Bytes to Dict]
        L2_6 -->|Spawns| L1_6[L1: ttL1TcpSocketHandler]
    end
```

---

## `File: docs\CoreConcepts\10 - TaskTonic  - The introduction.md`

# TaskTonic Framework: Developer Documentation

<img src="../assets/tasktonic-introduction.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">


## 1. Philosophy & Metaphor

TaskTonic is a Python framework designed to manage application complexity through a unique concurrency model.

The core philosophy is based on the **Tonic**. Think of your running application as a glass of tonic. It comes to life through **Sparkles**, the **bubbles** rising in a liquid.

*   **The Flow:** Code is executed in small, atomic units called *Sparkles*.
*   **The Fizz:** When these Sparkles flow continuously, the application "fizzes" with activity. It feels like a single, cohesive whole, even though it may be performing multiple logical processes simultaneously.
*   **The Rule:** A Sparkle must be short-lived. If one bubble takes too long to rise (blocking code), the flow stops, and the fizz goes flat. In practice, this is rarely an issue, as most software processes are reactive chains of short events.

This architecture allows you to write highly responsive, concurrent applications (like UIs or IoT controllers) without the race conditions and headaches of traditional multi-threading.
And as a bonus testing and documenting is integrated the easy way.


---

## 2. Core Architecture

The framework is built on a strict hierarchy of classes.

| Component | Class | Description                                                                                                                                              |
| :--- | :--- |:---------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Liquid** | `ttLiquid` | The base substance. It handles identity, hierarchy (parent/child relationships), and lifecycle management in the `Ledger`. It is the passive foundation. |
| **Tonic** | `ttTonic` | The active ingredient. Inherits from `ttLiquid`. It adds the ability to "sparkle" (execute code), manage state (State Machines), and log activity.       |
| **Catalyst** | `ttCatalyst` | The engine that makes the Tonic fizz. It owns the execution thread and the queue. It pulls Sparkles one by one and executes them.                        |
| **Formula** | `ttFormula` | The recipe. The entry point of your application where you define the initial mix of Tonics and configuration settings.                                   |
| **Distiller** | `ttDistiller` | The test and documentation engine. Write testscripts and know your fizz.                                                                                 |

---

## 3. The Tonic (`ttTonic`)

The `ttTonic` is where you write your application logic. It uses **introspection** to automatically bind your methods to the execution queue based on their names.

### 3.1 Sparkle Naming Convention

You do not register callbacks manually. You simply name your methods using specific prefixes. Every prefix starts with **tts**, it is a TaskTonic Sparkle.

*   **`ttsc__` (Command):** *Public Command.* Call this to request an action from outside the class.
    *   *Example:* `my_tonic.ttsc__start_process()`
*   **`ttse__` (Event):** *Public Event.* Call this to react to an event (like a timer or UI click).
    *   *Example:* `ttse__on_timer(info)`
*   **`tts__` , or `_tts__`(Sparkle):** *Internal.* Private logic chunks used to break up large tasks.
    *   *Example:* `self.tts__step_two()`
*   **`_ttss__` (System):** Reserved for framework lifecycle hooks (startup/shutdown).

> **Important:** When you call a sparkle method (e.g., `self.tts__calculate()`), it does **not** execute immediately. It places a "bubble" (work order) on the Catalyst queue. It will be executed when the Catalyst reaches it in the stream.

### 3.2 State Machines

Every `ttTonic` is a built-in State Machine. You can organize your code by defining which Sparkles are valid in which state.

**Changing State:**
Use `self.to_state('new_state_name')`.

**State-Specific Sparkles:**
You can prefix a Sparkle with a state name: `prefix_state__name`.

*   **Specific:** `ttsc_idle__open()` — Only runs if the Tonic is in the `idle` state.
*   **Generic:** `ttsc__open()` — Runs in any state (unless a specific version exists).
*   **Fallback:** If called in a state where no handler exists, the call is ignored (the bubble pops harmlessly).

### 3.3 Lifecycle & Termination

To ensure proper cleanup and hierarchy management, you must use the framework's lifecycle methods.

*   **`ttsc__finish(self)`**: **The Stop Command.** Call this to stop the Tonic. It initiates the graceful shutdown sequence:
    1.  Stops the State Machine (transitions to `-1`).
    2.  Sets the Tonic to "Finishing Mode" (ignoring new standard sparkles).
    3.  Triggers the `ttse__on_finished` event.
    4.  Cleans up children/infusions and removes the Tonic from the Ledger.
*   **`ttse__on_start(self)`**: Called immediately after the Tonic is created and initialized.
*   **`ttse__on_enter(self)`**: Called whenever entering a new state.
*   **`ttse__on_exit(self)`**: Called whenever leaving a state.
*   **`ttse__on_finished(self)`**: Called *during* the shutdown sequence (triggered by `ttsc__finish`). Use this to close resources like files or sockets before the object is destroyed.

---

## 4. Timers and Flow Control

Since Sparkles must be short to keep the "fizz" alive, you cannot use `time.sleep()`. Instead, use the built-in Timers to handle time-bound logic.

```python
from TaskTonic import ttTonic, ttTimerSingleShot

class MyProcess(ttTonic):
    def ttse__on_start(self):
        self.log("Starting process...")
        # Don't sleep! Schedule a sparkle for later.
        ttTimerSingleShot(seconds=2.5, sparkle_back=self.ttsc__continue)

    def ttsc__continue(self, info):
        self.log("2.5 seconds have passed. Continuing...")
        # Done with work? Stop the tonic.
        self.ttsc__finish()
```

---

## 5. Services (Singletons)

The framework uses the `ttLiquid` metaclass to manage Singleton Services effortlessly. A Service is a Tonic that exists only once but can be accessed from anywhere.

**Defining a Service:**
Set the `_tt_is_service` attribute.

```python
class Database(ttTonic):
    _tt_is_service = "db_service" # Unique ID
    
    def __init__(self, **kwargs):
        # Runs ONLY once (first creation)
        super().__init__(**kwargs)
        self.connect_db()

    def _tt_init_service_base(self, context, **kwargs):
        # Runs EVERY time the service is requested
        self.log(f"Accessed by {base.name}")
```

**Using a Service:**
Simply instantiate it. If it exists, you get the running instance.

```python
# In any other Tonic:
my_db = Database() # Returns the existing Singleton
```
---

## 6. Testing and documentation: the Distiller

No testing, no trusting. And that can be difficult in concurrent coding. Use the Distiller to test your Tonics and generate documentation.
```python
from TaskTonic.ttTonicStore import ttDistillerFormula

class MyTestApp(ttDistillerFormula):
    # ... setup your test tonics ...
    pass

if __name__ == '__main__':
    app = MyTestApp()
    distiller = app.dist

    # Define your contract and run the test
    trace = distiller.sparkle(contract={
        'timeout': 5.0,
        'stop_match_count': 1,
        'tonics': {
            'Device_Fast': {
                'probes': ['cycle_count'],
                'stop_on_probe': {'cycle_count': 1}
            }
        }
    })

    # Initialize the Markdown Report
    distiller.md_create(title="Testing the Tonic")
    distiller.md_add_txt("Start app and run to the end. Watch trace for output.")
    distiller.md_add_trace_table(trace)
    print(distiller.md_get_output())
```
---

## 7. Example: The Traffic Light

This example demonstrates `ttLiquid` hierarchy, Sparkles, and State Machine logic.

```python
from TaskTonic import ttTonic, ttFormula, ttTimerSingleShot, ttLog

class TrafficLight(ttTonic):
    def ttse__on_start(self):
        self.to_state('red')

    # --- State: RED ---
    def ttse_red__on_enter(self):
        self.log("STOP (Red)")
        ttTimerSingleShot(3, sparkle_back=self.ttsc__next)

    def ttsc_red__next(self, info):
        self.to_state('green')

    # --- State: GREEN ---
    def ttse_green__on_enter(self):
        self.log("GO (Green)")
        ttTimerSingleShot(3, sparkle_back=self.ttsc__next)

    def ttsc_green__next(self, info):
        self.to_state('yellow')

    # --- State: YELLOW ---
    def ttse_yellow__on_enter(self):
        self.log("CAUTION (Yellow)")
        ttTimerSingleShot(1, sparkle_back=self.ttsc__next)

    def ttsc_yellow__next(self, info):
        self.to_state('red')

class SimFormula(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'TrafficSim'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_starting_tonics(self):
        TrafficLight()

if __name__ == "__main__":
    SimFormula()
```
---
## 🤖 AI-Assisted Development (ttContext)

TaskTonic is designed with AI-assisted development in mind. To help you prompt Large Language Models (like ChatGPT, Claude, or Gemini) effectively when building Tonics, we maintain a single, unified context file.

This file contains the complete blueprint, strict framework architecture, naming conventions, and the core source code of TaskTonic in one place, ensuring the do's and don'ts of the framework are always perfectly clear to your AI.

There are two ways to provide this context to your AI assistant:

1. **Direct URL (Recommended):** Feed the following URL directly into your AI tool's prompt or knowledge base to instantly provide it with full expert knowledge.
   * **URL:** `http://ai.tasktonic.dev`

2. **Download:** Download the file and attach it to your AI prompt manually.
   * <a href="https://tasktonic.dev/assets/ttContext.md" download="ttContext.md"><strong>Download ttContext.md ↗</strong></a>
   * 

---

## `File: docs\CoreConcepts\60 - TaskTonic - Active data store.md`

# TaskTonic Store for Reactive Data Management

<img src="../assets/tasktonic-store.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">


In complex, asynchronous systems, maintaining a consistent, thread-safe application state is one of the greatest challenges. The TaskTonic Store module provides a centralized, hierarchical, and reactive data engine. The module consists of two complementary core components:

1.  **`Store`**: The pure, functional, thread-safe data core. It handles hierarchical storage, lock management, MQTT-style wildcard pub/sub notifications, and atomic updates.
2.  **`Item`**: A highly powerful, cursor-like view/pointer that references a specific path within the `Store`. This enables relative navigation, local mutations, and isolated subscriptions.

Within the framework, the store is exposed as a Singleton Service via the **`ttStore`** class, accessible in your Tonics via `self.ledger.formula`.

---

## 1. Core API & Data Access

TaskTonic provides multiple ways to interact with data, balancing performance and developer convenience. 
Using the store is a bit like using a python dictionary but with hierarchical paths and strongly optimised for storing
and distributing data in een reactive systems.

### 1.1 Dictionary Syntax (`[]`)
For quick, intuitive access, both the `Store` and `Item` objects fully support standard Python dictionary bracket syntax. Reading missing paths natively returns `None` instead of raising a `KeyError`.

```python
# Writing data
store["machine/status"] = "operational"
store["machine/metrics/temperature"] = 22.5

# Reading data
current_status = store["machine/status"]
```

### 1.2 The `get` and `set` Method
If you want to read a value and provide a fallback if the path doesn't exist, use `.get()`.

```python
# Returns 60 if 'machine/metrics/speed' is not found
speed = store.get("machine/metrics/speed", default=60)
```

Setting data, single line or multipole line, can be done using set.

``` python
        # one item
        self.store.set('setting/ui/background', 'blue')
        
        # multiple items by dict
        self.store.set({
            'setting/ui/font', 'arial',
            'setting/ui/font_size', 10,
        })        
        
        # multiple items by tuple of tuples
        self.store.set((
            ('setting/ui/font', 'arial'),
            ('setting/ui/font_size', 10),
        ))
```

### 1.3 Live Links / Pointers (`Item` Cursors)
If you need to read or write to the same path repeatedly (e.g., inside a rapid timer loop), parsing the path string every time via `store["path"]` is inefficient. Instead, use `.at()` to generate an `Item` cursor. 

Storing this `Item` in a variable creates a **live link** to that location in the store. You can read/write its value directly via the `.v` property, or use it to navigate relatively.

```python
from TaskTonic import ttTonic

class DisplayTonic(ttTonic):
    def ttse__on_start(self):
        # Create a cursor to a specific branch
        self.ui_settings = self.ledger.formula.at('settings/ui')
        
        # Dictionary syntax writes relative to the cursor
        self.ui_settings['background'] = 'blue'
        
        # .v property writes directly to the cursor's path
        self.ui_settings.at('opacity').v = 0.8
```

---

## 2. Hybrid Nodes & Smart Lists

Traditional data structures force a node to be either a value (a leaf, like a string) or a container (a map or folder). The TaskTonic Store breaks this dogma by introducing **Hybrid Nodes**.

Every path in the Store can **simultaneously** hold a direct value and harbor sub-paths (children).

### 2.1 The Auto-Increment (`#`)
If you store a standard Python list in the Store and append to it, the Store *will not know* its contents changed, and subscriptions won't trigger. 

TaskTonic uses **Smart Lists** (Dictionaries with auto-incrementing keys). The `#` symbol instructs the Store to scan the active list, determine the highest numeric index, increment it by 1, and create a brand new item. Because every item gets an absolute path (e.g., `users/#1/name`), retrieving deep data is a direct `O(1)` lookup.

### 2.2 The "Sticky" Index (`.`)
The `.` symbol refers to the **most recently generated index** by that specific cursor. This is essential for adding multiple properties to the exact same newly created list item without looking up its generated index.

### 2.3 Creating Valueless Container Lists
Often, you want to create a list of complex objects where the index itself (e.g., `#0`) doesn't hold a direct value (its `.v` is `None`), but acts purely as a container for children. 

To achieve this, simply **target the child property directly during creation**, rather than assigning a value to the `#`.

```python
class UserManager(ttTonic):
    def ttsc__add_users(self):
        users = self.ledger.formula.at('settings/users')

        # METHOD A: Direct assignment to a sub-property
        # Notice how 'users/#0' has no direct value, but acts as a container for 'name'
        users.set('#/name', 'Bob')     # Creates index #0
        users.set('./role', 'Admin')   # Adds 'role' to #0
        users.set('./age', 32)         # Adds 'age' to #0

        # METHOD B: Atomic batch creation using `set()` and a tuple of tuples
        # This prevents triggering multiple incomplete notifications during setup
        users.set((
           ('emp#', 'New Employee'),   # Creates 'emp#0', where .v = 'New Employee'
           ('./department', 'Sales'),
           ('./salary', 50000),
        ))
```

### 2.4 Custom Prefixes (`prefix#`)
As seen in Method B above, you can segregate different entities within the same tree branch by placing text before the `#` symbol. Each prefix maintains its own independent counter.

```python
users.set('guest#/name', 'Charlie')  # Becomes: users/guest#0/name
users.set('guest#/name', 'Dave')     # Becomes: users/guest#1/name
```

---

## 3. Navigating the Tree (`Item` Methods)

Once you hold an `Item` cursor, you can navigate up, down, and across the data tree efficiently.

* **`.parent`**: Returns a new `Item` pointing exactly one level up to the parent container.
* **`.list_root`**: Recursively navigates up the path tree to identify the nearest list-container (identifiable by the `#` syntax). This is crucial within callbacks to find the surrounding entity of a mutated child property.
* **`.key`**: Returns the last segment of the path (e.g., `#0` or `brightness`).

### 3.1 The `children` Iterator
To loop over elements in a container, use the `.children()` method. This returns a memory-efficient **Iterator** of `Item` cursors (lazy evaluation).

```python
sensor_container = store.at("sensors")

# Efficiently iterate without loading the entire tree into memory
for child_item in sensor_container.children():
    if child_item.get("status") == "critical":
        # Handle critical sensor...
        pass
```

---

## 4. Graph Navigation (`StoreLinks`)

While the strict hierarchical tree is great for data integrity (the "Canonical State"), you often need to view data functionally (as a Graph). TaskTonic provides **Symlinks** to solve this via the `.link_to()` method.

### 4.1 Passive Links (`bubble_events=False`)
A passive link acts as a transparent shortcut. It delegates reads and writes to the target. Events bubble up the target's physical tree, but **do not** bubble up the alias tree (preventing UI event storms).

```python
class HouseController(ttTonic):
    def ttse__on_start(self):
        # Canonical state
        self.ledger.formula.set("devices/lamp#/brightness", 0)  # creating lamp#0

        # Functional grouping (Passive link)
        room_lamp = self.ledger.formula.at("house/living/main_light")
        room_lamp.link_to("devices/lamp#0", bubble_events=False)

        # Writing to the alias automatically routes to devices/lamp_1
        room_lamp["brightness"] = 80 
```

### 4.2 Active Links (`bubble_events=True`)
Active links are two-way connections. If the physical target changes, the Store automatically injects a cloned event into the alias tree. **Use this for sensors** where a room-controller needs to be actively notified of hardware triggers happening deep in the device tree.

```python
sensor_alias = self.ledger.formula.at("security/front_door")
sensor_alias.link_to("devices/motion_1", bubble_events=True)
# Now, if devices/motion_1 triggers, the 'security/front_door' path 
# will also bubble the event to any active subscribers.
```

---

## 5. Batch Iteration (`set_each`)

When updating a collection, doing it item-by-item triggers redundant pub/sub notifications. `.set_each()` iterates over children and updates them inside a single atomic `group()`.

```python
class LightingTonic(ttTonic):
    def ttsc__turn_off_all_lamps(self):
        living_room = self.ledger.formula.at("house/living/lamps")
        
        # Resolves through any StoreLinks and fires ONE batch notification
        living_room.set_each("power", "off", prefix="lamp")
```

---

## 6. Advanced Reactivity & Pub/Sub Patterns

The `subscribe` method is the core of TaskTonic's reactivity. It connects data changes to your Tonic's Sparkles (`ttse__`). 

Your event sparkle will receive a list of updates. Each update is a tuple: `(path, new_val, old_val, source_id)`.

### 6.1 Exact vs. Recursive Subscriptions
* **Exact:** Triggers only on the specific path.
* **Recursive:** Triggers on the path AND any of its nested children.

```python
class ProfileWatcher(ttTonic):
    def ttse__on_start(self):
        profile = self.ledger.formula.at("user/profile")
        
        # Trigger on ANY change inside the profile (name, age, settings)
        profile.subscribe(self.ttse__on_profile_update, recursive=True)
```

### 6.2 MQTT-Style Wildcards (`*` and `**`)
Subscribe to dynamic paths without knowing the exact IDs upfront:
* `*` (Single-level): Matches exactly **one** path segment.
* `**` (Multi-level/Recursive): Matches **all** deeper path segments.

```python
class SensorDashboard(ttTonic):
    def ttse__on_start(self):
        store = self.ledger.formula
        
        # Matches 'sensors/kitchen/temp' but NOT 'sensors/kitchen/temp/calibration'
        store.subscribe("sensors/*/temp", self.ttse__on_temp_change)

        # Matches ANY error deep inside the system tree
        store.subscribe("system/**/error", self.ttse__on_system_error)
```

### 6.3 Atomic Snapshots (`extract` and `trigger_now`)
Instead of receiving raw single-property events (which can cause UI stuttering), request a flat dictionary (snapshot). Use `.` inside the extract list to retrieve the value of the base path itself.

* **`extract`**: A list of relative properties to fetch simultaneously.
* **`trigger_now=True`**: Immediately fires a synthetic `init` event upon subscription. Perfect for rendering UI lists without manually polling the Store first.

```python
class UIRenderer(ttTonic):
    def ttse__on_start(self):
        # Subscribe to all widgets, grab their state instantly, and build snapshots
        self.ledger.formula.subscribe(
            "ui/widgets/*", 
            self.ttse__render_widget, 
            extract=[".", "color", "visible"], 
            recursive=True,
            trigger_now=True
        )

    def ttse__render_widget(self, events):
        for path, snapshot, old_val, source in events:
            # Snapshot is safely pre-assembled: {'.': 'button', 'color': 'red', 'visible': True}
            widget_type = snapshot.get(".")
            color = snapshot.get("color")
            self.log(f"Rendering {widget_type} at {path} in {color}")
```

### 6.4 Lifecycle Management (Safe Unsubscribing)
Subscriptions are automatically linked to their `owner` (the instance that created them). **Never** unsubscribe by path; always unsubscribe by `owner` to safely clean up your component.

```python
    def ttse__on_finished(self):
        # Removes ALL subscriptions globally where this Tonic is the owner
        self.ledger.formula.unsubscribe(self)
```

---

## 7. Context Managers (`group` and `source`)

* **`group(source_id=None, notify=True)`**: Batches multiple updates. Listeners are only notified once the block ends.
* **`source(source_id)`**: Tags updates with an origin ID. Vital for bidirectional UI sync to prevent infinite loops (listeners can use `ignore_source` to drop events they caused themselves).

```python
class VolumeSlider(ttTonic):
    def ttse__on_start(self):
        vol_item = self.ledger.formula.at("audio/volume")
        # Listen to the store, but ignore updates tagged with "my_slider"
        vol_item.subscribe(self.ttse__on_external_change, ignore_source="my_slider")

    def ttse__on_user_drag(self, new_value):
        # Write to the store, tagging the source so we don't trigger ourselves
        with self.ledger.formula.source("my_slider"):
            self.ledger.formula.set("audio/volume", new_value)
```

---

## 8. Store API Reference

### Core Methods on `Store`

#### `at(path: str) -> Item`
Returns an `Item` cursor pointing to the specified absolute path.

#### `set(path_or_data: Union[str, dict, tuple], value: Any = None, notify: bool = True) -> Item`
Writes data to the root level. Supports single strings, dictionaries, or tuples of tuples.
* **Returns:** The `Item` cursor of the root.

#### `get(path: str, default: Any = None) -> Any`
Retrieves a value by its absolute path. Resolves through `StoreLink`s automatically.

#### `subscribe(path: Union[str, List[str]], callback: Callable, ignore_source: str = None, recursive: bool = False, exclude: List[str] = None, extract: List[str] = None, trigger_now: bool = False, owner: object = None)`
Registers a listener.
* **`path`**: String or list of absolute paths. Supports `*` and `**` wildcards.
* **`callback`**: The `ttse__` method to execute.
* **`ignore_source`**: Drops events originating from this `source_id`.
* **`recursive`**: If `True`, catches changes in all descendant paths. (Required if using `extract`).
* **`exclude`**: List of absolute sub-paths to ignore.
* **`extract`**: List of relative child properties to return as a flat snapshot dictionary.
* **`trigger_now`**: Immediately fires an `init` event with current data.
* **`owner`**: The object owning this subscription (auto-detected if a bound method is passed).

#### `unsubscribe(target: Union[Callable, object, List[Any]])`
Removes subscriptions. Pass the specific callback function, or the class instance (`self`) to wipe all subscriptions owned by that instance.

---

### Core Methods on `Item` (Cursor)

#### Properties
* **`.v`**: Property to get/set the value of this path. Writing triggers notifications.
* **`.path`**: Absolute path string.
* **`.parent`**: Returns an `Item` pointing one level up.
* **`.list_root`**: Walks up the path tree to find the nearest ancestor created as an auto-increment list item (`#0`, `user#1`). Returns `None` if not in a list.
* **`.key`**: Returns the last segment of the path (e.g., `#0` or `brightness`).

#### `set(data: Union[str, dict, tuple], value: Any = None, notify: bool = True) -> Item`
Writes data relative to this cursor. Fully supports `#` and `.` smart syntax.
* **Returns:** Itself, for method chaining.

#### `get(key: str, default: Any = None) -> Any`
Dictionary-style lookup for children relative to this cursor.

#### `append(prefix: str = None) -> Item`
Explicitly creates a new auto-incremented child item.
* **Returns:** An `Item` pointing to the newly created element.

#### `extend(data_list: List[Any], prefix: str = None) -> Item`
Appends multiple items to the list. If `data_list` contains tuples of length 2, it builds structures instead of flat values.

#### `pop(subpath: str = None) -> Any`
Removes the node (and all descendants) and returns its base value. Operates relative to the cursor if `subpath` is provided.

#### `remove(subpath: str = None)`
Deletes the node and all descendants without returning the value. Safely handles `StoreLink` cleanup (cascading

---

## `File: docs\CoreConcepts\40 - TaskTonic - Depending on your state.md`

# Mastering State Machines in TaskTonic

<img src="../assets/tasktonic-statemachine.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

When building asynchronous systems, keeping track of "what the system is currently doing" can quickly devolve into a nightmare of boolean flags (`is_connecting`, `has_data`, `is_waiting`). 

TaskTonic eliminates this spaghetti code by building a highly efficient **State Machine** directly into the core `ttTonic` class [1-3].

Here is everything you need to know about why, when, and how to use state machines in your Sparkling Programming journey.

---

## 1. Why and When to Use a State Machine?

A State Machine restricts which actions are valid based on the current "mode" (or state) of the application. 

**When to use one:**
*   **Complex Asynchronous Flows:** Like network communication (e.g., `disconnected` -> `connecting` -> `authenticating` -> `ready`) [4-6].
*   **User Interfaces:** Managing wizard flows, disabled/enabled button states, or traffic light simulations [7, 8].
*   **Hardware Control:** Ensuring a motor can only receive a "move" command if it is in an `idle` state, not if it is in an `error` or `moving` state.

**When NOT to use one:**
State machines are **not mandatory** in TaskTonic [2, 9]. 
If your Tonic is simply a data pipeline (e.g., it receives an event, processes it, and spits it out), or a simple standalone worker, a state machine is overkill. You can just use generic "flat" sparkles (e.g., `ttsc__process_data`) without ever calling `to_state()`. If you never call `to_state()`, the Tonic remains in its default stateless mode (`state = -1`) [10, 11].

---

## 2. How it Works: The State Lifecycle

In TaskTonic, you don't need to define massive dictionary structures to configure states. You simply transition between them using `self.to_state('state_name')` [3, 11, 12].

### The Transition Sequence
A critical concept to grasp is that calling `self.to_state()` **does not immediately change the state and interrupt your current code** [11]. Instead, it queues up a highly specific sequence of events that guarantees data integrity.

If you call `self.to_state('new_state')` inside a Sparkle, the exact sequence of execution is [11, 13]:

1.  **Current Sparkle Finishes:** The rest of the code in your current Sparkle executes to completion [11].
2.  **`on_exit` is Triggered:** TaskTonic automatically executes the exit handler for the *old* state [13].
3.  **State Transition:** The internal state variable is updated to the new state [13, 14].
4.  **`on_enter` is Triggered:** TaskTonic automatically executes the enter handler for the *new* state [13].

Because these transitions are scheduled as rapid `extra_sparkles` behind the scenes, the Catalyst executes the entire block seamlessly before grabbing the next user command from the queue [13, 15].

---

## 3. The Queueing Secret: Late State Binding

This is arguably the most powerful feature of TaskTonic’s architecture, and it is vital for concurrency:

**TaskTonic checks the state when a Sparkle is *executed*, NOT when it is placed on the queue [16, 17].**

Imagine a UI with two fast button clicks:
1.  User clicks "Disconnect" (queues `ttsc__disconnect`).
2.  A millisecond later, user clicks "Send Data" (queues `ttsc__send_data`).

If the "Disconnect" Sparkle changes the state from `connected` to `offline`, what happens to the pending "Send Data" Sparkle already sitting in the queue?

When the Catalyst pulls `ttsc__send_data` from the queue, it dynamically checks the Tonic's state *at that exact moment* [16]. Because the state is now `offline`, TaskTonic looks for `ttsc_offline__send_data`. If you haven't defined that, it safely falls back to a generic handler or silently does nothing (`_noop`) [3, 11, 18, 19]. 

You never have to write `if self.is_connected:` inside your Sparkles. The queue inherently protects you from stale asynchronous calls!

---

## 4. The Syntax for State Sparkles

TaskTonic uses smart naming conventions (introspection) to route your Sparkles. You don't need to register anything manually [20-23].

The general syntax pattern is: `prefix_[state]__name` [3, 21, 24].

### A. The Lifecycle Hooks
These are automatically called during transitions [25, 26].
*   `ttse__on_enter(self)`: Called whenever *any* state is entered [25].
*   `ttse__on_exit(self)`: Called whenever *any* state is exited [25].
*   `ttse_<state>__on_enter(self)`: Called *only* when entering a specific state (e.g., `ttse_waiting__on_enter`) [25, 26].

### B. State-Specific Sparkles
You can restrict a command or event so it behaves differently (or only exists) in a specific state [3, 19, 27].

```python
class SmartDoor(ttTonic):
    def ttse__on_start(self):
        self.to_state('locked') # Initial state [28]

    # --- STATE: LOCKED ---
    def ttse_locked__on_enter(self):
        self.log("The door is now locked.") # [28]
        
    def ttsc_locked__open(self):
        self.log("Cannot open. Door is locked!")
        
    def ttsc_locked__unlock(self):
        self.to_state('unlocked')

    # --- STATE: UNLOCKED ---
    def ttsc_unlocked__open(self):
        self.log("Opening the door...")
        self.to_state('open')
        
    def ttsc_unlocked__lock(self):
        self.to_state('locked')
```

### C. The Fallback Chain
What happens if another Tonic calls `door.ttsc__open()` while the door is in an unknown state? TaskTonic follows a strict resolution order [3, 19, 29]:

1.  **Specific:** It looks for `ttsc_<current_state>__open`.
2.  **Generic (Fallback):** If the specific method doesn't exist, it looks for a stateless fallback: `ttsc__open` [19, 30].
3.  **No-Op:** If neither exists, it safely ignores the command using an internal `_noop` (doing nothing) [11, 19]. 

This allows you to write incredibly clean code. Define the generic behavior once, and only override it with a state-specific `ttsc_<state>__name` when the behavior needs to deviate!

---

## `File: docs\CoreConcepts\20 - TaskTonic - Sparkling Programming.md`

# Sparkling Programming: Escape the Async/Threading Nightmare

<img src="../assets/tastonic-sparkling-prog.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

If you are a seasoned Python programmer, you know the pain of concurrency. You’ve wrestled with the viral spread of `async/await` infecting your entire codebase. You’ve debugged multi-threading race conditions, scattered `Lock()` objects everywhere, and watched in horror as your PyQt UI froze because a background thread didn't marshal its signals correctly. 

**TaskTonic asks you to leave those headaches behind.** 

TaskTonic allows you to build applications that handle a large number of seemingly parallel tasks without the complexity of traditional multi-threading [1]. It introduces a paradigm called **Sparkling Programming**. 

Here is why you need to adopt it, how to think in "Sparkles", and why you will never want to go back.

---

## 1. The Core Paradigm: Atomic Immutability

In standard Python, if two threads call `my_object.calculate()` simultaneously, you have a race condition. You need locks. In `asyncio`, if you `await` a database call, another coroutine can jump in and change your object's state while you are waiting.

TaskTonic solves this by breaking work down into **Sparkles**—the smallest, non-interruptible units of work [2]. When you call a Sparkle (e.g., `self.ttsc__do_work()`), it doesn't run immediately. It is placed as a "work order" on a shared queue [3]. The **Catalyst** (the engine) continuously pulls these orders and executes them one by one [3].

### Why is this revolutionary?
Sparkles can be called from *any* thread, but they are always executed by the *same* Catalyst thread [4]. Because execution is sequential per Catalyst, **a Sparkle is atomic** [2]. 

**While you are inside a Sparkle, the state of your Tonic cannot change.** You never have to think about thread-safe programming or data locks inside your Tonic logic [4]. It is completely safe.

---

## 2. Example A: Fluid UIs without `QThread` Boilerplate

Let's look at a PySide6 window. Normally, waiting for 2 seconds or doing a background task freezes the GUI unless you write boilerplate `QThread` and `QRunnable` classes. With TaskTonic, you just use Sparkles and built-in Timers [5]. 

TaskTonic automatically binds UI signals to your Sparkles using the `ttqt__` prefix [6]. 

```python
from TaskTonic.ttTonicStore import ttPysideWindow
from TaskTonic import ttTimerSingleShot

class AppWindow(ttPysideWindow):
    def setup_ui(self):
        # Imagine we setup a simple UI with a button named 'btn_start'
        # and a label named 'lbl_status'
        pass

    def ttse__on_start(self):
        self.lbl_status.setText("Ready")

    # 1. Automatically bound to self.btn_start.clicked!
    def ttqt__btn_start__clicked(self):
        self.log("Button clicked. Starting fake download.")
        self.lbl_status.setText("Downloading...")
        self.btn_start.setEnabled(False)
        
        # 2. Start a non-blocking timer. No time.sleep()!
        ttTimerSingleShot(seconds=2.0, name='download_done')

    # 3. Executes exactly 2 seconds later. UI never freezes.
    def ttse__on_tm_download_done(self, timer_info):
        self.log("Download complete.")
        self.lbl_status.setText("Done!")
        self.btn_start.setEnabled(True)
```
No threads spawned. No signal/slot complex wiring. Just pure, readable, atomic logic.

---

## 3. Example B: The Chunked Iterator (Processing Big Data)

The first question every senior dev asks: *"If a Sparkle can't be interrupted, won't a heavy loop block the Catalyst and freeze my UI?"*

Yes, it will. If a Sparkle takes 5 seconds, the engine halts for 5 seconds. 
**The Sparkling Solution:** You break the heavy work into small, fast chunks using Python's built-in `iter()` and `next()`. You process a few items, and then explicitly queue the *next* Sparkle to continue the work. This allows the Catalyst to process UI clicks or network events in between your data chunks!

```python
from TaskTonic import ttTonic

class BigDataProcessor(ttTonic):
    def ttse__on_start(self):
        # 1. We load a massive dataset (simulated here)
        massive_list = list(range(1_000_000))
        
        # 2. We create an iterator from our data
        self.data_iterator = iter(massive_list)
        self.chunk_size = 5000 
        
    def ttsc__start_heavy_processing(self):
        self.log("Starting heavy job...")
        self.ttsc__process_chunk() # Queue the first chunk

    def ttsc__process_chunk(self):
        """ This sparkle processes a chunk, then queues itself again. """
        try:
            # 3. Process a chunk of data quickly
            for _ in range(self.chunk_size):
                item = next(self.data_iterator)
                self._do_complex_math(item)
                
            # 4. We are not done yet! Put the instruction to process the 
            # NEXT chunk at the back of the Catalyst queue.
            self.ttsc__process_chunk() 
            
        except StopIteration:
            # 5. The iterator is exhausted. We are done!
            self.log("Finished heavy processing smoothly!")
            self.to_state('done')

    def _do_complex_math(self, item):
        pass # Fast math logic here
```
This is incredibly elegant. If the user clicks "Cancel" in the UI, that `ttqt__` event is placed on the queue and will execute *between* your chunks, allowing you to instantly stop the iterator. No `threading.Event()` checks required!

---

## 4. Example C: Tonic Layering (Clean Architecture)

When your logic grows, your code shouldn't become a monolithic mess. TaskTonic encourages **Tonic Layering**. If a task becomes too large for a single Tonic, you can easily divide the work among sub-agents [7]. 

Because Tonics are hierarchical, when a parent creates a child, it becomes the child's "Context" [8]. The parent orchestrates the high-level flow, while the child handles the gritty details. When the parent is finished, the Ledger cleanly shuts down its entire tree of sub-agents automatically [7]. No zombie threads!

```python
from TaskTonic import ttTonic

# --- LOW LEVEL WORKER ---
class NetworkDownloader(ttTonic):
    def ttsc__fetch_data(self, url):
        self.log(f"Connecting to {url} and doing complex socket stuff...")
        # ... complex IP logic ...
        
        # When done, notify the parent (the base) that created us
        self.base.ttse__on_download_complete("{"data": "success"}")

# --- HIGH LEVEL ORCHESTRATOR ---
class UpdateManager(ttTonic):
    def ttse__on_start(self):
        self.log("Initializing Update Manager.")
        
        # 1. Create the worker child. It automatically binds to this parent!
        self.downloader = NetworkDownloader()
        
    def ttsc__run_update(self):
        self.log("Starting update process...")
        self.to_state('downloading')
        
        # 2. Delegate the gritty details to the child
        self.downloader.ttsc__fetch_data("https://api.example.com/update")

    def ttse_downloading__on_download_complete(self, data):
        self.log(f"Update received: {data}. Applying update...")
        self.to_state('finished')
        
        # 3. Finish the parent. The framework automatically kills 
        # the NetworkDownloader child. No resource leaks!
        self.finish() 
```
Look how clean `UpdateManager` is. It reads like a story. The low-level socket handling is completely hidden away in `NetworkDownloader`.

---

## 5. The Golden Rules & The Distiller

To master Sparkling Programming, you only need to remember two rules:
1. **Never block the thread:** Do not use `time.sleep()` or heavy `while True` loops [5]. Use `ttTimerSingleShot` [9] or the Iterator Chunk pattern.
2. **Trust the Queue:** Don't try to call execution methods directly. Let the Catalyst handle the timing [3].

**Are you still worried about performance and execution times?**
TaskTonic includes the **`ttDistiller`**, a specialized Catalyst built exclusively for testing and profiling [10]. The Distiller executes strictly controlled steps and captures a full trace of every Sparkle, including exactly how many milliseconds it took to execute (`at_enter` and `at_exit` timestamps) [10-12]. If you accidentally write a giant, blocking Sparkle, the Distiller will immediately expose the bottleneck in your unit tests.

Stop fighting the Global Interpreter Lock. Stop littering your code with `await`. Pour yourself a TaskTonic and start Sparkling.

---

## `File: docs\CoreConcepts\90 - TaskTonic - Testing in the ttDistiller.md`

# Testing TaskTonic: Mastering the `ttDistiller`

<img src="../assets/tasktonic-distiller.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

Testing software is fundamental, but testing **concurrent, asynchronous systems** is notoriously difficult. In standard threaded or `asyncio` applications, you are at the mercy of the OS scheduler. A test might pass 99 times and fail on the 100th because a background thread executed a millisecond too late. You cannot easily pause time, inspect the exact state mid-execution, or predict the exact order of operations.

TaskTonic eliminates these threading nightmares through its atomic **Sparkles** and sequential queue. But how do you test an asynchronous queue without relying on messy `time.sleep()` calls in your tests?

Enter the **`ttDistiller`**: a specialized, deterministic test engine and an unparalleled **documentation tool** for TaskTonic.

---

## 1. The Print Statement vs. The Distiller (`self.log` vs `ttDistiller`)

When developing a Tonic, your first instinct is to use `self.log("Doing something...")`. This is excellent for visual debugging. You can watch the execution flow, state changes, and parameter values scroll by in your console.

However, **you cannot write an automated unit test against console output**. 
If someone breaks your Tonic's logic six months from now, `self.log` won't fail a CI/CD pipeline. 

The `ttDistiller` replaces the standard `ttCatalyst` engine during testing. Instead of running a continuous, infinite loop in the background, the Distiller acts as a **manual crank** for the TaskTonic engine. It records every Sparkle, every state change, and every parameter passed, turning your asynchronous application into a completely synchronous, predictable, and heavily inspectable data structure.

---

## 2. Usage: Pytest or Standalone

You don't need a heavy testing framework to use the Distiller, but it integrates perfectly with them.

* **Standalone (Living Documentation & Prototyping):** You can write a simple Python script that instantiates a Distiller and runs your Tonic. This approach is not just for assertions; it is absolutely perfect for generating **living documentation**. When trying to understand or tweak complex asynchronous flows, you can run a standalone script, copy the generated Markdown trace, and paste it into a viewer like [markdownlivepreview.com](https://markdownlivepreview.com/). This gives you instant, visual feedback on the exact consequences of your code changes.
* **Pytest (Automated CI/CD):** You can use `pytest` fixtures to set up your Distiller, run your Tonics through their paces, and assert conditions. The Distiller runs synchronously in the main thread, making your test suite incredibly fast and 100% deterministic.

---

## 3. Controlling Time and Execution: Distiller Functions

Because the Distiller owns the queue, you dictate exactly when and how Sparkles are executed. Every time you crank the engine, the Distiller returns a comprehensive `trace` dictionary of everything that happened.

### Step-by-Step Sparkling
Instead of `start_sparkling()`, you tell the Distiller exactly how many items to process from the queue.

```python
# Process exactly ONE Sparkle on the queue, then pause.
trace = distiller.sparkle(sparkle_count=1) 

# Process 5 Sparkles, then pause.
trace = distiller.sparkle(sparkle_count=5)
```
This allows you to freeze the universe mid-execution and inspect the state of your application.

### Condition Triggers (Single-Tonic vs. Multi-Tonic)
Often, you don't know *exactly* how many Sparkles it takes to finish a complex network handshake. You just want to run the engine until a specific event happens. 

**A. Single-Tonic Tests (Direct Parameters)**
If you are unit testing an isolated Tonic, you can pass stop conditions directly as arguments. The Distiller will pause as soon as *any* active Tonic hits the requirement.

```python
# Run the engine until the Tonic enters the 'finished' state
trace = distiller.sparkle(till_state_in=['finished'])

# Run the engine until a specific Sparkle method is called
trace = distiller.sparkle(till_sparkle_in=['ttse__on_data_received'])
```

**B. Integration Tests (The `contract` Dictionary)**
When testing multiple Tonics interacting (e.g., a Client and a Server), the direct parameters fall short because you often need to wait until *both* systems reach a specific state. For this, you use the declarative `contract` dictionary. 

The contract allows you to define strict **AND/OR logic**, assign independent conditions per Tonic, and "probe" internal variables without polluting the global trace. The Distiller uses a `_freeze_value` mechanism to safely create static snapshots of complex objects precisely before and after every Sparkle.

#### Contract Parameters Overview

| Parameter | Scope | Description |
|---|---|---|
| `timeout` | Global | Maximum time in seconds before forcing a stop condition. Default is a high fallback value. |
| `stop_match_count` | Global | Tonics required to meet conditions to halt execution. Use `'all'` (AND) or `1` (OR). |
| `till_state_in` | Per-Tonic | List of states. The Distiller stops when the Tonic transitions into one of these states. |
| `till_sparkle_in` | Per-Tonic | List of Sparkle methods. The Distiller stops after the specified Sparkle is executed. |
| `probes` | Per-Tonic | Variables to snapshot before and after every Sparkle, storing them in the trace log. |
| `stop_on_probe` | Per-Tonic | A dictionary (e.g., `{'is_ready': True}`). Halts execution if the probe matches this exact value. |

```python
# Tell the Distiller to stop ONLY when the Client is connected 
# AND the Server has registered exactly 1 active connection internally.
integration_contract = {
    'timeout': 5.0,
    'stop_match_count': 'all',  # 'all' = AND logic. Use '1' for OR logic.
    'tonics': {
        'ClientTonic': {
            'till_state_in': ['connected'],
            'probes': ['retry_attempts']  # Snapshot this variable on every sparkle
        },
        'ServerTonic': {
            'probes': ['active_connections'],
            'stop_on_probe': {'active_connections': 1} # Pause when probe hits this value
        }
    }
}

trace = distiller.sparkle(contract=integration_contract)
```

---

## 4. Unpacking the Status Trace (Assertions & Profiling)

Every time `distiller.sparkle()` finishes, it returns a rich status dictionary. This is your primary tool for writing `assert` statements in your tests.

### The Root Trace Elements
The returned dictionary contains metadata about the execution run:

* **`status`**: The final status of the engine (`'running'` or `'catalyst finished'`).
* **`start@` / `end@`**: Absolute timestamps of when the sparkle run started and ended.
* **`stop_condition`**: A list explaining *why* the Distiller paused. 
    * *Values can include:* `'timeout'`, `'sparkle_count'`, `'state_trigger: [state_name]'`, `'sparkle_trigger: [sparkle_name]'`, `'contract_met'`, or `'catalyst finished'`.
* **`contract_details`**: *(Present only when a contract is met)* A rich dictionary containing precise metadata about the matched conditions, including `match_count`, `target_count`, and a `matched_tonics` sub-dictionary detailing exactly which states, sparkles, or probes triggered the success.
* **`sparkle_trace`**: A detailed list of every single Sparkle that was executed.

### The `sparkle_trace` List
Each item in the `sparkle_trace` list is a dictionary describing a single atomic action:

* **`id` / `tonic`**: The ID and name of the Tonic that executed the Sparkle.
* **`sparkle`**: The exact method name (e.g., `ttsc__process_chunk`).
* **`args` / `kwargs`**: The arguments passed into the Sparkle.
* **`source`**: A tuple `(source_tonic, source_sparkle_name, source_id)` indicating who queued this Sparkle.
* **`at_enter` / `at_exit`**: Sub-dictionaries capturing the exact state *before* and *after* the Sparkle. They contain:
    * `@`: The precise timestamp (useful for profiling).
    * `state`: The name of the Tonic's state machine state.
    * `probes`: A dictionary containing the frozen values of any requested probes for this specific Tonic.
    * `sparkling`: (Only in `at_exit`) Boolean indicating if the engine is still running.

### Examples: Writing Assertions with the Trace

**1. Asserting Stop Conditions:**
Ensure your logic stopped because it reached the desired state, not because it timed out.

```python
# Using a contract for an integration test
trace = distiller.sparkle(contract={
    'timeout': 2.0,
    'stop_match_count': 'all',
    'tonics': {'ClientTonic': {'till_state_in': ['authenticated']}}
})

# Check that the distiller stopped successfully
assert 'contract_met' in trace['stop_condition']
assert 'timeout' not in trace['stop_condition']

# Inspect the exact reason the contract was met
details = trace['contract_details']
assert details['match_count'] == 1
assert "state: 'authenticated'" in details['matched_tonics']['ClientTonic']
```

**2. Asserting Probed Data:**
Verify that internal variables were updated correctly during the Sparkle execution.

```python
trace = distiller.sparkle(
    sparkle_count=1, 
    contract={
        'tonics': {
            'ClientTonic': {'probes': ['retry_attempts']}
        }
    }
)

# Grab the last executed sparkle from the trace
last_sparkle = trace['sparkle_trace'][-1]

# Check the probe values before and after the sparkle executed
assert last_sparkle['at_enter']['probes']['retry_attempts'] == 0
assert last_sparkle['at_exit']['probes']['retry_attempts'] == 1
```

**3. Profiling (Finding the "Giant Sparkle"):**
Remember the golden rule of Sparkling Programming: *Never block the Catalyst.*
If you suspect your UI is stuttering, you can check the Distiller's execution times.

```python
trace = distiller.sparkle(till_state_in=['done'])

for action in trace['sparkle_trace']:
    enter_time = action['at_enter']['@']
    exit_time = action['at_exit']['@']
    duration_ms = (exit_time - enter_time) * 1000
    
    # Fail the test if any single Sparkle blocks the thread for more than 50ms!
    assert duration_ms < 50, f"Giant Sparkle detected: {action['sparkle']} took {duration_ms}ms"
```

---

## 5. Mocking Infusions vs. Integration Testing

TaskTonic encourages building hierarchical applications where a Parent Tonic delegates work to Child Tonics (Infusions). The Distiller allows you to test these at multiple levels.

### A. The Unit Test (Mocking Infusions)
If you want to test the Parent's logic independently, you don't want the actual IP connections or databases (the children) to fire. 

1.  **Mock the Infusion:** Override the child Tonic with a mock version.
2.  **Inject Events:** From your test script, you act as the child. You manually queue up events to see how the Parent reacts.

```python
# We are the test. We pretend the child (network socket) received data.
# We inject this directly onto the queue for the parent to process.
parent_tonic.ttse__on_network_data({"status": "ok"})

# Process the injected event
trace = distiller.sparkle(sparkle_count=1)

# Verify the parent handled the mock data correctly
assert parent_tonic.get_current_state_name() == 'processing_data'
```

### B. The Integration Test (Full Hierarchy)
You can also load the parent *and* all its real infusions into the Distiller. 

Because all Tonics in the same Formula share the same Catalyst engine, the Distiller easily manages the master queue for the entire tree. You can trigger a high-level command on the Parent, tell the Distiller to run 50 Sparkles, and watch the entire cascade of commands and events flow down to the children and bubble back up to the parent. It provides a flawless, synchronous integration test of a highly asynchronous system.

---

## 6. Output & Visualization: Status vs. Print vs. Markdown

Once your Distiller has run, you have three primary ways to interact with the execution data, depending on your needs.

### 1. The Raw `status` Dictionary
This is the unadulterated dictionary returned by `distiller.sparkle()`. It contains every timestamp, trace entry, and probe mutation in a structured format. 
* **Best for:** Programmatic evaluation. You use this inside your test files to write `assert` statements and strictly validate logic, state changes, and stop conditions.

### 2. The `stat_print()` Method
A fast, lightweight console reporting tool. When you call `distiller.stat_print(trace)`, it formats the raw status dictionary into a readable CLI output, showing relative execution times, state changes, and source bindings.
* **Best for:** Live debugging during development. When a test suddenly fails, this provides immediate, human-readable terminal feedback to spot what went wrong without leaving your IDE console.

### 3. The Markdown Generator API (`md_document`)
A built-in suite of documentation tools (e.g., `md_create`, `md_add_mermaid_flow`, `md_add_trace_table`) that translates raw status dictionaries into comprehensive, visual Markdown files. By passing single statuses, lists of statuses, or dictionary mappings like `{"Initialization": trace_1, "Failure Simulation": trace_2}`, you can generate detailed reports complete with dynamically drawn Mermaid sequence diagrams, state visualizations, and performance tables.
* **Best for:** Permanent test artifacts, CI/CD pipeline summaries, and team communication. It provides a visual, irrefutable map of exactly how your asynchronous system behaved during a specific run.

---

## 7. Example: End-to-End Test and Markdown Output

Below is an example of a simple standalone script that tests a `HelloWorld` Tonic. By chunking the execution into specific contracts and passing them to the Markdown generator, we create a step-by-step visual storyboard of the application's lifecycle.

### The Python Test Script

```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttDistillerFormula

class HelloWorld(ttTonic):
    def __init__(self, name=None, log_mode=None):
        super().__init__(name, log_mode)
        self.step_cnt = 0
        self.to_state('hello')

    def ttse__on_start(self):
        ttTimerRepeat(seconds=1.5, name='tm_step')

    def ttse_hello__on_enter(self):
        self.log('Hello world')

    def ttse_hello__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.to_state('welcome')

    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.to_state('ending')

    def ttse_ending__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.ttsc__finish()


class myApp(ttDistillerFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_main_catalyst(self):
        self.dist = super().creating_main_catalyst()
        return self.dist

    def creating_starting_tonics(self):
        self.dut = HelloWorld(name='dut')


if __name__ == '__main__':
    app = myApp()

    distiller = app.dist
    dut = app.dut

    # Initialize the Markdown Report
    distiller.md_create(title="DISTILLER HELLO WORLD")

    distiller.md_add_txt("## Single run to finish")
    distiller.md_add_txt("Start app and run to the end. Watch trace for output.")
    distiller.md_add_ledger()

    trc1 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_start'],
            },
        }
    })
    trc2 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_enter'],
            },
        }
    })
    trc3 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_enter'],
            },
        }
    })
    trc4 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_enter'],
            },
        }
    })
    trc5 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics': {
            'dut': {
                'probes': ['step_cnt']
            },
        }
    })

    trace = (
        ('Initialisation', trc1),
        ('Run till state is "hello"', trc2),
        ('Run till state is "welcome"', trc3),
        ('Run till state is "ending"', trc4),
        ('Finishing', trc5),
    )

    # Process Finish Cycle Results into MD
    distiller.md_add_mermaid_flow(trace)

    print(distiller.md_get_output())

    distiller.teardown_test_environment()
```

### The Generated Markdown Output

# DISTILLER HELLO WORLD

## Single run to finish

Start app and run to the end. Watch trace for output.

### Ledger Dump
```text
Ledger dump
 - 00[tt_main_catalyst] <ttDistiller> catalyzing:[] 
 - 01[dut] <HelloWorld>
```

### Execution Flow
```mermaid
sequenceDiagram
    autonumber
    actor Tester as Tester
    participant tt_main_catalyst as tt_main_catalyst
    participant dut as dut
    participant tm_step as tm_step

    Note over Tester, tm_step: Initialisation

    tt_main_catalyst->>tt_main_catalyst: _ttss__tonic_startup
    tt_main_catalyst->>tt_main_catalyst: ttse__on_start
    dut->>tt_main_catalyst: _ttss__add_tonic_to_catalyst
    dut->>dut: _ttss__tonic_startup
    dut->>tm_step: __init__
    dut->>dut: ttse__on_start
    Note over Tester, tm_step: Run till state is "hello"

    dut->>dut: _ttss__init_state
    dut->>dut: _ttinternal_state_change_to
    note over dut: state: -- -> hello
    dut->>dut: ttse__on_enter
    Note over Tester, tm_step: Run till state is "welcome"

    tm_step->>dut: ttse__on_tm_step
    note over dut: step_cnt: 0 -> 1
    dut->>dut: ttse__on_exit
    dut->>dut: _ttinternal_state_change_to
    note over dut: state: hello -> welcome
    dut->>dut: ttse__on_enter
    Note over Tester, tm_step: Run till state is "ending"

    tm_step->>dut: ttse__on_tm_step
    note over dut: step_cnt: 1 -> 2
    dut->>dut: ttse__on_exit
    dut->>dut: _ttinternal_state_change_to
    note over dut: state: welcome -> ending
    dut->>dut: ttse__on_enter
    Note over Tester, tm_step: Finishing

    tm_step->>dut: ttse__on_tm_step
    note over dut: step_cnt: 2 -> 3
    dut->>dut: ttsc__finish
    dut->>dut: ttse__on_start_finishing
    tm_step->>dut: _ttss__on_infusion_completed
    dut->>dut: _ttss__complete
    note over dut: state: ending -> --
    dut->>dut: ttse__on_finished
    dut->>dut: _ttss__on_completion
    dut->>tt_main_catalyst: _ttss__remove_tonic_from_catalyst
    tt_main_catalyst->>tt_main_catalyst: ttsc__finish
    tt_main_catalyst->>tt_main_catalyst: ttse__on_start_finishing
    tt_main_catalyst->>tt_main_catalyst: _ttss__complete
    tt_main_catalyst->>tt_main_catalyst: ttse__on_finished
    tt_main_catalyst->>tt_main_catalyst: _ttss__on_completion
```

---

## `File: docs\CoreConcepts\30 - TaskTonic - Timers without waiting.md`

# TaskTonic: Timers without waiting 

<img src="../assets/tasktonic-timers.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

In TaskTonic, blocking the execution thread is strictly prohibited. You must **never** block execution using methods like `time.sleep()`, as this will freeze the Catalyst and stop your application from processing its queue. Instead, you must use the framework's built-in timers to keep the system running smoothly.

Timers manage time continuously in the background and trigger a callback (a "sparkle") when their duration or schedule is met.

## 1. Using the TaskTonic timers

When using the timers be aware of the basic principles.

- Create the timer and define the moment of expiration, to fire a timer sparkle.

- Timers are liquid and thus part of the TaskTonic life cycle (its a `ttLiquid` object). Finishing your tonic will automatically finish the timer. Or call `.finish()` to stop and finish.

- For timer control you got two base method `.start()` and `.stop()`, starting and stopping the timer. You're able to cascade this methods like `self.tmr = ttTimerRepeat(seconds=1.5).stop()`. Stopping the time wil not remove them from memory. When you start a timer, the expiration time is recalculated. 

A fundamental rule of TaskTonic timers is that **they start immediately upon instantiation**, creating the object is enough to begin the countdown.

When a timer fires, it needs to trigger an action within your Tonic. You define this action using the `sparkle_back` parameter. However, TaskTonic provides powerful, automatic callback generation if you omit this parameter.

### Automatic Callback Routing (Name-Based Fallback)

If no `sparkle_back` is explicitly provided, the framework uses introspection to find the right event handler in the parent Tonic. It determines the method name based on the `name` property of the timer:

1. **Named Timers (Specific Callbacks):** If you give the timer a specific `name`, the framework automatically prepends `ttse__on_` to it. For example, a timer named `tm_lights_off` will automatically launch the sparkle `ttse__on_tm_lights_off`.
2. **Unnamed Timers (Generic Fallback):** If the timer has no name, it falls back to the generic `ttse__on_timer` method.

```python
from TaskTonic import ttTonic, ttTimerSingleShot

class SmartRoom(ttTonic):
    def ttse__on_start(self):
        # 1. Explicit callback (Highest priority)
        ttTimerSingleShot(2.0, sparkle_back=self.ttsc__specific_action)

        # 2. Named Timer (Auto-routes to ttse__on_tm_lights_off)
        ttTimerSingleShot(10.0, name="tm_lights_off")

        # 3. Unnamed Timer (Auto-routes to generic ttse__on_timer)
        ttTimerSingleShot(5.0)

    def ttsc__specific_action(self, timer_info):
        self.log("The explicit 2-second timer fired!")

    # Auto-generated route for the named timer
    def ttse__on_tm_lights_off(self, timer_info):
        self.log("Turning off the lights!")

    # Generic fallback for all unnamed timers without a sparkle_back
    def ttse__on_timer(self, timer_info):
        self.log("The generic 5-second timer fired!")
```

> *Note: The callback method always receives a `timer_info` argument (usually a dictionary), allowing you to identify exactly which timer triggered the event if multiple timers share the generic fallback.*

---

## 2. Periodic Timers: Relative Time

Standard timers deal with relative durations. You set the seconds to elapse from the moment of creation (or minutes, hours, weeks, months for longer periods).

Beside `.start()` and `.stop()` Periodic timers introduce `.restart()`, to stop the timer, recalculate the expiration time and start again. With `.change_period()`  you can change the period time. This doesn't change the expiration moment, but is used when reloading the time. `self.tmr.change_period(seconds=10).restart()`

### 2.1. `ttTimerRepeat` (Periodic Loops)

Fires periodically based on a relative interval. Ideal for continuous background tasks like polling sensors or refreshing UIs.

```python
# Fires every 1.5 seconds indefinitely
self.poll_timer = ttTimerRepeat(seconds=1.5, name="sensor_poll")

def ttse__on_sensor_poll(self, timer_info):
    pass # Read sensor data
```

### 2.2. `ttTimerSingleShot` and The Watchdog Pattern

A `ttTimerSingleShot` fires only once.  Perfect for timeouts and one time events.  However, using its `.restart()` method, it becomes the perfect tool for building a **Watchdog Timer** to monitor continuous data streams (like IP connections or serial ports).



```python
class ConnectionMonitor(ttTonic):
    def ttse__on_start(self):
        # Start a 10-second watchdog
        self.watchdog = ttTimerSingleShot(10.0, name="connection_timeout")
        self.to_state('collect')

    def ttse_collect__on_data_received(self, data):
        self.log("Data packet received.")
        # process the data

        # Restart the running timer to 10 seconds.
        # As long as data flows within 10s, it never hits 0.
        self.watchdog.restart()

    def ttse__on_connection_timeout(self, timer_info):
        # timer did hit 0, timeout error!!!
        self.log("ALARM: Connection timed out!")
        self.to_state('error')
```
> *Note: when a  single shot expires it fires its sparkle_back and gets finished immediately. So an expired `ttTimerSingleShot` can't be used again. You have to make a new one.*

### 2.3. `ttTimerPausing` 

Pausing timers can also be temporarily halted. If your application enters a state where a running timer should stop counting, you can call `.pause()`. Calling `.resume()` will continue the countdown from the exact point it was paused. You can also instantiate a timer in a paused state by passing `paused=True`.

>*Note: a pausing timer that expires will immediately be paused. You have to `.resume()` in your sparkle_back to use it again*

---

## 3. Scheduled Timers: Absolute Time

While standard timers count seconds, **Scheduled Timers** deal with absolute, real-world time (calendar and clock).

`ttTimerScheduled` is the abstract base class and **cannot be used directly**. Instead, TaskTonic provides  subclasses like `ttTimerEveryWeek` to handle any calendar scenario.

The syntax is extremely flexible, allowing integers, strings (`"august"`, `"monday"`), precise time strings (`"23:59:59"`), and even negative indices to target the "last" occurrence (e.g., `day=-1` for the last day of the month).

### `ttTimerEveryYear`

Executes once a year at a highly specific moment.

```python
# Absolute dates
ttTimerEveryYear(month=2, day=3, hour=8, minute=30) # fires every year at 8:30 at februari 3
ttTimerEveryYear(month="august", day=2, hour=10)

# The 'last' day of a month using negative index
ttTimerEveryYear(month="august", day=-1, hour=10)
ttTimerEveryYear(month="december", day=-1, time_str="23:59:59")

# Complex relational dates (e.g., The last Monday of February)
ttTimerEveryYear(month="february", day="monday", in_week=-1, time_str="9:56:45")
ttTimerEveryYear(month="september", day="saturday", in_week=-1, time_str="8:00:00")

# Week-number based
ttTimerEveryYear(week=1, day="tuesday", hour=8)
ttTimerEveryYear(week=3, day=6, hour=6)
ttTimerEveryYear(week=52, day=6, time_str="23:59:59")
```

### `ttTimerEveryMonth`

Executes once a month. Excellent for monthly reports or billing cycles.

```python
# Specific days within specific weeks (e.g., First Wednesday)
ttTimerEveryMonth(day="wednesday", in_week=1, hour=10)
ttTimerEveryMonth(day="wednesday", in_week=2, hour=10)

# Negative indexing for weeks (e.g., Last Wednesday of the month)
ttTimerEveryMonth(day="wednesday", in_week=-1, hour=10)
ttTimerEveryMonth(day="wednesday", in_week=-6, hour=10) # Failsafe negative boundaries

# Overflow/Underflow weeks
ttTimerEveryMonth(day="tuesday", in_week=5, hour=10)
ttTimerEveryMonth(day="tuesday", in_week=6, hour=10)

# Absolute day of the month
ttTimerEveryMonth(day=27, time_str="13:00:00")

# Relative to the end of the month
ttTimerEveryMonth(day=-1, time_str="13:00:00")  # The very last day
ttTimerEveryMonth(day=-10, time_str="13:00:00") # 10 days before the end of the month
```

### `ttTimerEveryWeek`

Executes weekly on a specific day.

```python
# Using string literals (case-insensitive) or integers (0 = Monday)
ttTimerEveryWeek(day=0, time_str="23:59:59")
ttTimerEveryWeek(day="Tuesday", time_str="23:59:00")
ttTimerEveryWeek(day="wednesday", hour=1)
ttTimerEveryWeek(day="friday", hour=2)
ttTimerEveryWeek(day="saturday", hour=23)
```

### `ttTimerEveryDay`

Executes every day exactly when the system clock hits the target time.

```
ttTimerEveryDay(hour=0)
ttTimerEveryDay(hour=5, minute=30,seconds=0)
ttTimerEveryDay(time_str="12:15:00")
ttTimerEveryDay(hour=19)
```

### `ttTimerEveryHour` & `ttTimerEveryMinute`

Instead of full timestamps, these synchronize with the clock rolling over.

```python
# Triggers at exactly 15 minutes and 0 seconds past every hour (e.g., 01:15, 02:15, 03:15)
ttTimerEveryHour(time_str="15:00")
ttTimerEveryHour(minutes=15)

# Triggers at specific seconds within every minute
ttTimerEveryMinute(second=0)  # Exactly at the top of the minute
ttTimerEveryMinute(second=15)
ttTimerEveryMinute(second=30)
ttTimerEveryMinute(second=2.5) # with seconds, floats are allowed 
```

### Example: Implementing a Scheduled Timer

```python
from TaskTonic.ttTonicStore import ttTimerEveryWeek

class BackupService(ttTonic):
    def ttse__on_start(self):
        self.log("Backup service initialized.")

        # Schedule the backup for every Sunday at 02:00 AM using a named timer
        ttTimerEveryWeek(
            day="sunday",
            hour=2,
            name="weekly_backup"
        )

    # Automatically called by the timer named 'weekly_backup'
    def ttse__on_weekly_backup(self, timer_info):
        self.log("Executing weekly database backup...")
        # Place backup logic here
```

---

## `File: docs\CoreConcepts\70 - TaskTonic - Understanding the ttCatalyst.md`

# The Engine of TaskTonic: Understanding the `ttCatalyst`

<img src="../assets/tasktonic-catalyst.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

If a `Tonic` is a specialized worker on an assembly line, the `ttCatalyst` is the powerful engine that drives the conveyor belt. Its primary and most crucial function is to make Tonics "sparkle" by continuously processing a shared task queue. 

To master TaskTonic, you need to understand what happens inside this engine, how to configure it, and when to spawn new ones.

---

## 1. The Basics: A Catalyst *is* a Tonic

An elegant part of the TaskTonic architecture is that `ttCatalyst` inherits directly from `ttTonic`. 
This means a Catalyst is not just a dumb loop; it is a fully-fledged agent. 

* **It has a lifecycle:** It starts up, can have its own state machine, and shuts down gracefully.
* **It can be used as a Tonic:** You can add your own application logic directly to a custom Catalyst.
* **It cleans up after itself:** When the last Tonic registered to a Catalyst finishes, the Catalyst determines its job is done and automatically initiates its own shutdown sequence.

## 2. The Core: `tt_main_catalyst`

Every TaskTonic application requires at least one Catalyst, known as the **Main Catalyst**. 
* It is strictly identified by the name `tt_main_catalyst` and always holds `id = 0`. 
* Unlike other Catalysts, the Main Catalyst runs its loop in the **main application thread**, blocking the standard execution flow to keep your application alive.
* It is defined in your `ttFormula` via the `creating_main_catalyst()` method. By default, the Formula simply spawns a standard `ttCatalyst`.

## 3. Under the Hood: The `sparkle()` Loop

When you call `start_sparkling()`, the Catalyst enters its main `while` loop. Here is exactly what happens in that loop:

1.  **Timer Check:** It looks at the list of registered timers and calculates `next_timer_expire`—the exact amount of time until the nearest timer needs to fire.
2.  **Queue Wait:** It calls `get(timeout=next_timer_expire)` on its master queue (`catalyst_queue`). The thread goes to sleep, consuming 0% CPU, until either a task arrives or the timer expires.
3.  **Execution:** If a task (work order) is pulled from the queue, it unpacks the payload and calls the internal `_execute_sparkle` method on the target Tonic.
4.  **Extra Sparkles:** After executing the main task, it rapidly drains any `extra_sparkles` (like immediate state transitions: `on_exit` -> `on_enter`) before returning to the start of the loop.

### The Catalyst Queue: What exactly is in it?
The `catalyst_queue` is a standard Python `queue.SimpleQueue`. A single "work order" payload placed on this queue contains:
* The `instance` of the target Tonic.
* The `sparkle` method to execute.
* The `args` and `kwargs` (parameters).
* The `source` (who called this sparkle, tracked via the `ttSparkleStack`).

## 4. Trade-offs: Using Multiple Catalysts

Because any Catalyst created *after* the Main Catalyst automatically spawns its own background thread, you can easily distribute workloads. 

**Why you might want to use your own Catalyst:**
* **Thread Independence:** A new Catalyst runs in its own thread. If the `tt_main_catalyst` is heavily bogged down by UI repaints or a busy Tonic, your independent Catalyst remains hyper-responsive. 

**Why you should be careful (The Drawbacks):**
* **The Deepcopy Penalty (Slower):** TaskTonic guarantees data immutability. If Thread A calls a Sparkle on a Tonic managed by Thread B (a different Catalyst), the framework detects the thread crossing. To prevent race conditions, it uses `copy.deepcopy()` on all `args` and `kwargs` before placing them on the queue. *(Framework detail: The engine smartly skips callables like functions and methods during this process, making cross-thread callback routing highly robust!)* This deep copy is completely safe, but it introduces overhead and is slower than running in the same Catalyst.
* **Thread Bloat:** Spawning a new Catalyst for every single Tonic defeats the purpose of the framework. You fall back into the trap of managing a mess of OS threads.

**Best Practice:** Use a separate Catalyst for a self-contained module or Service that manages a whole tree of sub-Tonics (infusions). Do *not* spawn a new Catalyst for a single, lightweight Tonic.

## 5. Advanced: Creating a Custom Catalyst Class

Because `ttCatalyst` is just a class, you can subclass it. Why would you write your own Catalyst engine?

### A. High-Speed Custom Queues & Interfaces (The `SelectorHandler` Pattern)

Standard queues use `time.sleep` or thread locks to wait. For ultra-fast I/O (like IP communication), you want to use OS-level selectors so your application sleeps efficiently until the operating system detects incoming network data. 

The TaskTonic framework allows you to override the `new_catalyst_queue()` method and the `sparkle()` loop to bridge the gap between Python queues and OS sockets. This is exactly how the built-in `SelectorHandler` (found in `TaskTonic.ttTonicStore.ttIpSockets`) operates.

1. **Custom Queue:** It overrides `new_catalyst_queue` with a `MyNotifyingQueue`. Whenever a standard Sparkle is put onto this queue, it also sends a single byte of data to a hidden internal socket pair (`_queue_filled_notify_channel`).
2. **Custom Loop:** The standard `sparkle()` loop is overridden. Instead of blocking on `queue.get()`, it blocks on `selectors.select()`. 
3. **Result:** The Catalyst wakes up instantly if *either* network data arrives on an IP port, *or* if another Tonic drops a Sparkle into the queue.

```python
import queue
import selectors
from TaskTonic import ttCatalyst

class SelectorHandler(ttCatalyst):
    def new_catalyst_queue(self):
        class MyNotifyingQueue(queue.SimpleQueue):
            def __init__(self, catalyst, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.catalyst = catalyst

            def put(self, item):
                super().put(item)
                try:
                    # Wake up the OS selector by writing to an internal socket pair
                    self.catalyst._queue_filled_notify_channel.send(b'1')
                except Exception:
                    pass

        return MyNotifyingQueue(self)

    def sparkle(self):
        self.sparkling = True
        while self.sparkling:
            # Block at the OS level, not the queue level!
            events = self.selector.select(timeout=next_timer_expire)
            
            for key, mask in events:
                # Handle incoming network I/O events...
                pass
            
            # Check the queue for standard TaskTonic sparkles afterwards
            try:
                instance, sparkle, args, kwargs, source = self.catalyst_queue.get_nowait()
                instance._execute_sparkle(sparkle, *args, **kwargs)
            except queue.Empty:
                pass
```

### B. Heavy Data Processing & The Blocking Problem (e.g., NumPy)

A common concern for developers adopting TaskTonic is: *"If sparkles cannot be interrupted, won't heavy data processing freeze my entire application?"*

First, it is crucial to differentiate between *waiting* and *processing*. Much of what we consider "slow code" is simply waiting for I/O, network responses, or disk access. In TaskTonic, you should **never** block a thread for waiting; you solve this elegantly using Timers or non-blocking selectors (as seen above).

However, true CPU-bound tasks—like running massive `numpy` matrix calculations, image analysis, or complex simulations—**will** legitimately block the thread. If you run this on the Main Catalyst, your entire application (and UI) will freeze.

**The Solution: The Dedicated Worker Catalyst**
You solve this by spinning up a custom `ttCatalyst` specifically for the heavy lifting, acting as an infusion or service to your main application. 

1. The parent Tonic sends a command (e.g., `ttsc__crunch_data`) to the dedicated worker Catalyst.
2. The worker Catalyst executes the sparkle and blocks *its own* thread while `numpy` processes the data. 
3. **The Main Catalyst continues to run flawlessly**, keeping your UI and other Tonics highly responsive.
4. When the math is done, the worker Catalyst sends an event sparkle (e.g., `parent.ttse__on_data_ready(result)`) back to the parent.

```python
from TaskTonic import ttCatalyst, ttTonic

class MathWorker(ttCatalyst):
    def ttsc__crunch_numbers(self):
        self.log("Starting heavy NumPy processing...")
        # This blocks THIS Catalyst's thread, but the Main Catalyst stays responsive!
        # import numpy as np ... heavy math here ...
        result = 42 
        
        # Send the result back to the parent that created us
        self.base.ttse__on_math_done(result)

class MainApp(ttTonic):
    def ttse__on_start(self):
        # Spawns the worker in its own dedicated thread!
        self.worker = MathWorker() 
        self.worker.ttsc__crunch_numbers()
        self.log("Worker is busy, but I am still free to react to UI events!")

    def ttse__on_math_done(self, result):
        self.log(f"The heavy lifting is done! Result: {result}")
```

**Handling Giant Data Blocks (Avoiding the Deepcopy Penalty):**
As mentioned earlier, crossing Catalyst boundaries triggers a `deepcopy` on arguments. Passing a 2GB NumPy array through a Sparkle argument will cause a massive performance hit. 
*The Workaround:* Share large datasets using the `ttStore`, or wrap the data in a custom object/callable that tricks or prevents the deepcopy mechanism. 
*Crucial Warning:* If you bypass the deepcopy to share memory across threads, **you are responsible for strict data discipline**. You absolutely must not mutate that shared data in the parent Tonic while the worker Catalyst is processing it!

**The Dask Alternative (Asynchronous Chunking):**
Because a Sparkle cannot be interrupted while executing, a massive C-level NumPy calculation cannot be easily cancelled or split once started. If your application requires cancelling long calculations or keeping memory usage low, you should consider using **Dask** instead of raw NumPy. Dask chunks arrays and dataframes under the hood. This chunking philosophy fits perfectly with TaskTonic's queue-based approach, allowing your Catalyst to process smaller pieces of data sequentially while remaining highly responsive to cancellation sparkles (`ttsc__cancel`) in between the chunks!

---

## `File: docs\CoreConcepts\50 - Tasktonic - At your service.md`

# TaskTonic Services & Singleton Architecture

<img src="../assets/tasktonic-service.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">

When building complex, asynchronous applications, the need often arises for central components that must be shared across multiple subtasks (Tonics) without corrupting each other's data streams or internal states. In traditional concurrency models, this inevitably leads to global variables or complex, manually written Singleton patterns riddled with error-prone thread-locks.

TaskTonic solves this fundamentally through the runtime architecture of the `ttLiquid` metaclass (`__ttLiquidMeta`), which seamlessly integrates the Singleton pattern at the framework level.

---

## 1. What is a Service?

A Service in TaskTonic is a specialized `ttTonic` class that is managed as a strict Singleton. The framework's metaclass guarantees that exactly one instance of the Service exists throughout the entire lifecycle of the application (within the scope of the active `ttLedger`).

When any Tonic attempts to instantiate a Service, the following mechanism is triggered:

1. **First Call (Creation):** The metaclass intercepts the call, constructs the unique instance via `super().__call__()`, executes `__init__()` and `_tt_post_init_action()` exactly once, and registers the Service in the central `ttLedger` under its unique service name.
2. **Subsequent Calls (Access):** The framework intercepts the creation attempt, identifies the already registered instance in the ledger, and immediately returns this existing reference. The `__init__()` constructor is **not** executed again.

---

## 2. Architectural Use Cases

You should use the Service pattern exclusively for central resources that must be unique and shared across the entire application:

- **Database Managers:** A central connection pool (`DatabaseService`).
- **Hardware Interfaces:** A single-point-of-entry for serial ports or USB controllers to prevent data corruption from concurrent writes.
- **Shared State Spaces:** Central storage facilities like a `DigitalTwin` (built on top of `ttStore`).
- **Network/API Sockets:** Shared HTTP/REST clients or TCP/IP handlers that need to centrally manage authentication tokens and rate-limiting.

---

## 3. Implementing a Service

Building a Service requires a strict separation between one-time configuration parameters (prefixed with `srv_`) and per-access parameters (prefixed with `ctxt_`).

### Step 1: Class-level Identification

A Service defines itself by setting the class attribute `_tt_is_service` to a unique string identifier. This is the key the `ttLedger` uses to register and look up the Singleton.

### Step 2: `__init__` (One-time Setup)

The constructor is executed exclusively during the very first instantiation of the Service.

- Capture parameters here that are crucial for the initial setup (e.g., `srv_db_url`).
- **Strict Framework Rule:** You *must* always accept `**kwargs` and pass them through to `super().__init__(**kwargs)` to avoid breaking internal bootstrapping and context routing.

### Step 3: `_tt_init_service_base` (Per-Access Hook)

Unlike the constructor, `_tt_init_service_base` is executed by the metaclass **upon every access** to the Service (including the very first creation). This is the hook where the Service discovers *who* is currently calling it.

- The first positional parameter the framework provides is `base` (the Tonic invoking the Service).
- Capture dynamic parameters here (e.g., `ctxt_access_level`).

### 🚨 Crucial for Thread-Safety: Registration via the Queue

When a Tonic calls the Service, `_tt_init_service_base` is executed *within the thread of the calling component*. If the Service runs on its own Catalyst (and thus its own OS thread), mutating Service attributes directly inside this method is a direct violation of TaskTonic's thread-safety guarantees!

**The Golden Rule:** Use `_tt_init_service_base` exclusively to place an asynchronous Command Sparkle (`ttsc__`) onto the Service's own queue. Let the Service handle the administration in its own thread scope.

## 4. Consuming a Service

A consumer Tonic interacts with a Service by simply instantiating the class. The framework handles the de-duplication behind the scenes.

Python

```
from TaskTonic import ttTonic


class DataAnalyzer(ttTonic):
    def ttse__on_start(self):
        # Request the database. Provide srv_ args in case we are the first.
        # Provide ctxt_ args specific to our own session.
        self.database = SharedDatabaseService(
            srv_db_url="postgresql://localhost:5432/prod",
            ctxt_access_level="write"
        )

    def ttsc__process_measurement(self, measurement_data):
        # Communicate via the service's asynchronous command queue
        self.database.ttsc__write_record(measurement_data)
```

## 5. Advanced Pattern: Decoupling via Service Base Classes

In a clean software architecture, you often want to decouple components from specific implementation details. For example: a Tonic needs a `ConnectionService`, but it shouldn't matter to that Tonic whether this runs via an `IpConnectionService` or a `BluetoothConnectionService`.

TaskTonic supports this by allowing you to define an abstract base class as the Service interface, while you start the concrete implementation under the exact same service name in the `ttFormula`.

### 1. Define the Interface (The Base Class)

Python

```
from TaskTonic import ttCatalyst


class ConnectionService(ttCatalyst):
    """    The universal contract class. Consumers will instantiate this class.    """
    _tt_is_service = "central_connection_service"

    def ttsc__send_packet(self, payload):
        pass
```

### 2. Build the Concrete Implementation

Python

```
class IpConnectionService(ConnectionService):
    """    The actual network implementation.    """
    def __init__(self, srv_host, srv_port, **kwargs):
        super().__init__(**kwargs)
        self.host = srv_host
        self.port = srv_port
        self.to_state("disconnected")

    def ttsc_disconnected__send_packet(self, payload):
        self.log("Error: Cannot send data, socket is closed!")

    def ttsc_connected__send_packet(self, payload):
        # Low-level IP write logic here...
        self.log(f"Data sent to {self.host}: {payload}")
```

### 3. The Binding in the Formula and Consumer

The consumer remains completely decoupled and only requests the base interface. The `ttFormula` determines at startup which concrete variant is loaded into the ledger.

Python

```
class ProductionTonic(ttTonic):
    def ttse__on_start(self):
        # Request the SERVICE via the abstract base class
        self.network = ConnectionService()
        self.network.ttsc__send_packet("Test message")


class MyApplication(ttFormula):
    def creating_starting_tonics(self):
        # 1. Start the CONCRETE service first.
        # This registers itself under 'central_connection_service'
        IpConnectionService(srv_host="10.0.0.15", srv_port=8080)

        # 2. Start the consumers.
        ProductionTonic()
```

## 6. Lifecycle, Dependency Tracing, and Teardown

Services feature a unique, automated cleanup mechanism tied to their active users. However, complex applications often involve Services that use *other* Services (e.g., an IP Logger that uses a Socket Handler, which in turn uses a Selector Service).

### The Circular Dependency Problem

If services blindly wait for their `servicing_bases` (clients) to drop to zero before shutting down, System Services can easily form circular deadlocks. For instance, Service A uses Service B, and Service B uses Service A. Neither will ever reach zero clients, creating "zombies" in the Ledger that prevent the application from shutting down cleanly.

### The Solution: Service Dependency Tracing

To solve this, TaskTonic implements **Service Dependency Tracing** via the `_tt_depending_services` mechanism.

When a Service creates a child Tonic or requests another Service, the framework invisibly tags that child with the name of the parent Service. This creates an execution context "stamboom" (family tree).

### Graceful Top-Down Teardown Flow

Because of this tagging, the framework knows exactly the difference between a "real application client" (like a UI widget or MainApp) and an "internal worker" (like a nested socket).

When a consumer Tonic ends its lifecycle and calls `finish()`, a top-down cascade effect triggers:

1. **Notification:** The finishing consumer notifies the Services it used that it is disconnecting.
  
2. **De-registration:** The Service intercepts this and removes the consumer from its unique `servicing_bases` Set.
  
3. **Smart Teardown Check:** The Service runs the internal system sparkle `_ttss__on_service_base_removed()`. Instead of simply counting the list length, it iterates over the remaining clients and checks their tags.
  
4. **The Decision:** It asks: *"Are the remaining clients real applications, or are they just internal workers marked with my own service name?"*
  
5. **The Closure:** If no *real* clients are left, the Service concludes its job is done. It automatically triggers `self.finish()`, stopping its state machine, deregistering from the Ledger, and firing a `ttsc__finish()` command down to all its internal children/infusions to clean up OS resources.
  

*(Note: If you need to perform custom administration cleanup when a client disconnects, you can still override the optional user-level hook `ttse__on_service_base_removed(self, removed_base_id, bases_left)` in your Service class).*

---

## `File: docs\CoreConcepts\20 - TaskTonic - The Liquid Lifecycle.md`

# TaskTonic Lifecycle Architecture


<img src="../assets/tasktonic-lifecycle.png" align="left" width="350" style="margin-right: 25px; margin-bottom: 20px; border-radius: 8px;" alt="TaskTonic Philosophy">


This document details the lifecycle management, hierarchy, and initialization protocols of the TaskTonic framework. At the core of this architecture is `ttLiquid`, the base class for all active components.

The framework utilizes an explicit state machine (`ttLC` - TaskTonic Life Cycle) to guarantee deterministic initialization, thread-safe service resolution, and secure memory cleanup, even when dealing with complex Multiple Inheritance (MRO) and C++ bindings like PySide.

---

## 1. Core Parameters & Hierarchy

Every TaskTonic component is automatically embedded into the TaskTonic hierarchy by the `ttLiquid` class and receives three fundamental parameters upon creation:

- **`id` (Integer):** A unique identifier guaranteed by the central `ttLedger`.
- **`name` (String):** A human-readable identifier. If not explicitly provided, the framework generates one based on the `id` and class name (e.g., `01.MyComponent`). Names are reserved in the `ttLedger`.
- **`life_cycle` (ttLC Enum):** The current state of the object (e.g., `NEW`, `CREATE`, `STATIC`, `FINISHED`).

### The Hierarchy (Bases and Infusions)

TaskTonic operates on a contextual hierarchy. When a liquid is created, it automatically detects its calling context via the `ttSparkleStack`.

- **`base`:** The parent liquid that instantiated this component.
- **`infusions`:** A list of child components (subjects) created by this liquid. When a base finishes, it cascades the finish command to all its infusions.

---

## 2. Configuration Flags (`_tt_...`)

Developers can control the initialization behavior of a `ttLiquid` declaratively by setting class-level flags. The framework strongly prefers these explicit flags over dynamic parameter injection via `super().__init__()`.

### Service & Hierarchy Flags

- **`_tt_is_service` (bool | str):** Marks the class as a Singleton Service. If `True`, a generic service is created (requires `name` upon instantiation). If a string is provided, the service is rigidly bound to that name.
- **`_tt_base_liquid` (bool):** If `True`, this component refuses to attach to a `base` (parent context) and acts as an independent root liquid in the hierarchy.

### Forcing Attributes (Fail-Fast Configuration)

- **`_tt_force_name` (str):** Hardcodes the name of the component. If a developer attempts to pass a different name during instantiation, the framework raises a `RuntimeError`.
- **`_tt_force_log_mode` (ttLog):** Hardcodes the logging level. Bypasses inherited log modes and prevents modifications via `kwargs`.
- **`_tt_force_stealth_logging` (bool):** A convenience flag to permanently lock the logger to `STEALTH` mode (no output), overriding all other settings.

---

## 3. Phase 1: Creation (`NEW` -> `CREATE` -> `STATIC`)

The creation phase is highly secured by the `__ttLiquidMeta` metaclass and the `_tt_route_init` router. This ensures that the framework infrastructure is fully operational *before* any user code is executed.

1. **Metaclass Interception (`NEW`):** The metaclass captures the instantiation and forces the execution through `_tt_route_init`.
2. **Bootstrap (`CREATE`):** The router executes `_bootstrap()`. This is a one-time operation that:
  - Claims the `name` and `id` from the ledger.
  - Binds the object to its `base`.
  - Initializes the `ttLogger` based on the provided parameters or `_tt_` flags.
  - Inherits service dependencies.
3. **The `__init__` Chain:** The router triggers the Python `super()` chain.
  - *Security:* To protect against C++ MRO quirks (like PySide executing `__init__` multiple times), the router tracks executed initializations in a `_tt_executed_inits` set.
  - *Immutability:* The router monitors `kwargs` (`name` and `log_mode`). If a subclass attempts to alter these core parameters dynamically via a nested `super()` call, a `RuntimeError` is raised.
4. **Finalization (`STATIC`):** The router cleans up temporary tracking variables, logs the creation phase, and transitions the state to `STATIC`.

---

## 4. Phase 2: Services (`STATIC` & `SPARKLING`)

When a developer requests a component flagged with `_tt_is_service`, the `ttLedger` checks if it already exists.

If it exists, the `__new__` method intercepts the creation and returns the existing instance. The router detects that the object is already `STATIC` (or active) and executes `_tt_handle_existing_service()` instead of rebooting the object.

- The existing service registers the calling liquid as a new contextual base (added to `service_bases`).
- It fires the `_tt_init_service_base` hook, allowing the service to react to the new context.

---

## 5. Phase 3 & 4: Finish and Detachment

*(Note: The full cascading finish logic for asynchronous tonics is currently under development. The following applies to the core synchronous liquid destruction).*

When a liquid is done, it calls `finish()`.

1. **Cascading:** The liquid commands all its `infusions` (children) to finish.
2. **Unregistering:** Once all infusions are completed, the liquid detaches from its `base` and unregisters its `id` from the `ttLedger`.
3. **The Shell (`ttFinishedLiquid`):** To prevent dangling references and memory leaks (especially critical for large data or UI components), the object undergoes a forced mutation.

### The `ttFinishedLiquid` Security Shell

Upon completion, the framework replaces the object's class with `ttFinishedLiquid` and clears its internal `__dict__`. The object transitions to the `DETACHED` state.

This has strict consequences:

- **Memory Cleared:** All internal variables (dataframes, widget references) are instantly garbage-collected.
- **Fail-Fast Data Access:** Any attempt to read or write attributes (e.g., `my_liquid.some_data = 5`) raises a hard `AttributeError`.
- **Safe Sparkle Blocking:** If an external system (like an async timer or a UI event) attempts to fire a method registered in the `sparkles` whitelist, the shell intercepts it. Instead of crashing the application, it:
  1. Returns a harmless `_noop` (No Operation).
  2. Logs a `WARNING`.
  3. Safely triggers the `ttse__on_system_error` hook in the calling tonic to gracefully handle the stale event.
- **Idempotency:** Requesting the `id` of a finished liquid will safely and permanently return `-1`.

---

## `File: docs\TheTonicStore\110 - TaskTonic - PySide UI the TaskTonic way.md`

# TaskTonic & PySide6 Integration Guide

Building graphical user interfaces in Python often leads to a common trap: a background calculation or a long-running process freezes the entire application window. Traditionally, developers solve this by wrestling with `QThread`, custom signals, and complex worker classes. 

TaskTonic eliminates this boilerplate entirely. By integrating PySide6 directly into the TaskTonic execution model, your UI components become state-aware, asynchronous agents (Tonics) that never freeze, all without manually spawning a single thread.

## The API Explained: How the Integration Works

To make PySide6 and TaskTonic work together seamlessly, the framework provides three main components: a specialized Catalyst, specialized UI Tonics, and a powerful naming convention for event binding.

### 1. The Qt Engine: `ttPyside6Ui`
In a standard TaskTonic application, the `tt_main_catalyst` runs a continuous `while` loop to process the Sparkle queue. However, a GUI framework like PySide6 requires its own blocking loop (`QApplication.exec()`) to draw the screen and capture mouse clicks. 

The `ttPyside6Ui` class solves this clash. You set this class as your `tt_main_catalyst` inside your `ttFormula`. Under the hood, it creates a specialized queue. Whenever a new Sparkle is placed on the queue, it generates a custom thread-safe `QEvent` and posts it to the Qt event loop. This ensures that every Sparkle affecting the UI is safely executed on the main Qt thread, preserving complete thread safety without freezing the visual interface.

### 2. The UI Tonics: `ttPysideWindow` & `ttPysideWidget`
Instead of inheriting from the standard `ttTonic`, your UI components should inherit from `ttPysideWindow` (for main application windows) or `ttPysideWidget` (for internal panes and components). 

These classes handle the complex metaclass resolution required to blend Python's `QObject` with TaskTonic's `ttLiquid`. They also automatically capture the Qt close events (`closeEvent`) and redirect them to the TaskTonic lifecycle (`self.finish()`), ensuring your application shuts down gracefully without leaving zombie threads behind.

### 3. The Magic Prefix: `ttqt__`
TaskTonic uses introspection to build your application logic. For PySide6, it introduces the `ttqt__` prefix. 

When your UI Tonic initializes, the framework scans your methods. If it finds a method following the pattern `ttqt_[state]__[widget_name]__[signal_name]`, it automatically connects the Qt signal to the Catalyst queue.

For example, if you have a `QPushButton` stored as `self.btn_submit`, and you define a method named `ttqt__btn_submit__clicked(self)`, TaskTonic automatically executes `self.btn_submit.clicked.connect(your_method_wrapper)`. You never have to write `.connect()` manually again. The execution is automatically delegated to the atomic Sparkle queue.

---

## Hello World Example: The State-Driven Toggle Button

This example demonstrates how to build a simple window with a button that toggles a greeting. Notice how the application logic relies entirely on the built-in State Machine, keeping the code clean and free of boolean flags.

```python
from PySide6.QtWidgets import QVBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt
from TaskTonic import ttFormula, ttLog
from TaskTonic.ttTonicStore import ttPyside6Ui, ttPysideWindow, ttPysideWidget


class ToggleGreetingWidget(ttPysideWidget):

    def setup_ui(self):
        self.layout = QVBoxLayout(self)

        # Label component named: lbl_text
        self.lbl_text = QLabel("--")
        self.lbl_text.setAlignment(Qt.AlignCenter)
        self.lbl_text.setStyleSheet("font-size: 20px; padding: 25px; background: #222; color: #fff;")
        self.layout.addWidget(self.lbl_text)

        # Button component named: btn_toggle
        self.btn_toggle = QPushButton("Toggle Greeting")
        self.btn_toggle.setStyleSheet("font-size: 16px; padding: 10px;")
        self.layout.addWidget(self.btn_toggle)

    def ttse__on_start(self):
        self.to_state("world")

    # --- STATE: WORLD ---
    def ttse_world__on_enter(self):
        self.lbl_text.setText("Hello World")

    def ttqt_world__btn_toggle__clicked(self):
        self.to_state("tasktonic")

    # --- STATE: TASKTONIC ---
    def ttse_tasktonic__on_enter(self):
        self.lbl_text.setText("Hello TaskTonic")

    def ttqt_tasktonic__btn_toggle__clicked(self):
        self.to_state("world")


class MainWindow(ttPysideWindow):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setWindowTitle("TaskTonic PySide6 Hello World")
        self.resize(400, 200)

        self.toggle_widget = ToggleGreetingWidget()
        self.setCentralWidget(self.toggle_widget)

    def ttse__on_start(self):
        self.show()


class HelloPySideFormula(ttFormula):

    def creating_formula(self):
        return {
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': 'full',
        }

    def creating_main_catalyst(self):
        ttPyside6Ui(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        MainWindow()


if __name__ == "__main__":
    HelloPySideFormula()
```

---

## Behind the Scenes: How the Example Executes

When you run the code above, a highly orchestrated sequence of events occurs silently:

1. **Initialization:** The `HelloPySideFormula` configures the application. It instantiates the `ttPyside6Ui` as the main engine, handing control over to the Qt event loop, while silently keeping the TaskTonic queues alive in the background.
2. **State Bootstrapping:** When `ToggleGreetingWidget` starts, `self.to_state("world")` transitions the internal state machine. The framework detects this state change and automatically fires the `ttse_world__on_enter` Sparkle, which updates the label to "Hello World".
3. **Late State Binding:** The magic happens when the user clicks the button. The `clicked` signal fires, but instead of executing logic directly, it places a work order on the Catalyst queue. When the engine pulls this order a millisecond later, it checks the *current* state of the Tonic. 
4. **The Toggle:** Because the state is `world`, the framework routes the click strictly to `ttqt_world__btn_toggle__clicked`. This method changes the state to `tasktonic`. The next time the user clicks the button, the framework sees the new state and dynamically routes the execution to `ttqt_tasktonic__btn_toggle__clicked`, creating a perfect toggle loop without a single `if/else` statement evaluating the button's status.

---

## `File: docs\TheTonicStore\120 - TaskTonic - Networking and Sockets.md`

# TaskTonic Networking (`ttNetworking`)

The `ttNetworking` module provides a robust, non-blocking, asynchronous network stack fully integrated into the TaskTonic framework. It allows you to build highly concurrent network applications—like chat servers, IoT brokers, or webhook listeners—without writing a single line of traditional threading or `asyncio` boilerplate.

---

## 1. The Sockets API

For the standard developer, the networking module exposes simple, state-aware handlers for TCP, UDP, and HTTP protocols. These handlers are native `ttTonic` objects and communicate exclusively via Sparkles.

### TCP Communication (`TcpSocketHandler`)
The TCP handler can act as both a client and a server. It automatically manages connection states, buffering, and background reconnection.

**API Reference:**

| Initialization / Sparkle | Description | Type |
| :--- | :--- | :--- |
| `TcpStrSocketHandler(as_server, host, port)` | Instantiates a handler for simple string communication. Can bind as server or connect as client. | Initialization |
| `TcpDictSocketHandler(...)` | Instantiates a handler that safely packs and unpacks Python dictionaries. | Initialization |
| `ttsc__send_data(data)` | Asynchronously transmits the provided data payload. | Command |
| `ttse__on_socket_data(data)` | Event triggered when incoming data has been received (and decoded/unpacked). | Event |
| `ttse__on_socket_connected(addr)` | Event triggered when the connection to the host is successfully established. | Event |

**Example 1: A Simple TCP Echo Server**
```python
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore.ttNetworking import TcpStrSocketHandler

class EchoServer(ttTonic):
    def ttse__on_start(self):
        self.log("Starting Echo Server on port 5555...")
        self.net = TcpStrSocketHandler(as_server=True, host='0.0.0.0', port=5555)
        self.to_state('listening')

    def ttse__on_socket_connected(self, addr):
        self.log(f"Client connected from {addr}")

    def ttse__on_socket_data(self, data):
        self.log(f"Received: {data}")
        # Echo the data back to the client
        self.net.ttsc__send_data(f"ECHO: {data}")
```

**Example 2: TCP Server with Multi-Client Sessions**
For applications handling multiple concurrent clients, you should separate the listener logic from the session logic. A manager creates a `TcpServer` that queues incoming connections, while dedicated session Tonics pick them up using the `use_server` argument.

```python
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore.ttNetworking import TcpServer, TcpStrSocketHandler

class ServerSession(ttTonic):
    """Handles an individual client connection."""
    def ttse__on_start(self):
        self.log("Session started. Binding to server queue...")
        # Attach to the existing server. The server will pair this handler
        # with the next incoming connection in its queue automatically.
        self.net = TcpStrSocketHandler(use_server='MyDemoServer')

    def ttse__on_socket_data(self, data):
        # Respond to the specific client
        self.net.ttsc__send_data(f"Pong: {data}")

    def ttse__on_socket_finished(self):
        self.log("Client disconnected. Cleaning up session.")
        self.finish()

class ServerManager(ttTonic):
    """Manages the main server socket and spawns sessions for incoming clients."""
    def ttse__on_start(self):
        self.log("Starting Server Manager...")
        
        # Start the TCP server and bind new connections to our local sparkle
        self.server = TcpServer(
            port=8888,
            max_clients=20,
            name='MyDemoServer',
            on_new_sparkle=self.ttsc__handle_new_connection
        )

    def ttsc__handle_new_connection(self, addr):
        self.log(f"Manager received new connection from {addr}. Spawning session.")
        # Spawning a new session automatically claims the queued connection
        ServerSession()
```

### UDP Communication (`UdpSocketHandler`)
UDP is connectionless and stateless. It is ideal for high-speed, loss-tolerant streams or simple "Ping-Pong" broadcasts.

**API Reference:**

| Initialization / Sparkle | Description | Type |
| :--- | :--- | :--- |
| `UdpSocketHandler(as_server, host, port)` | Listens on a specific port (if `as_server=True`) or claims an ephemeral OS port (if `as_server=False`). | Initialization |
| `UdpDictSocketHandler(...)` | Automatically handles `pickle` serialization for dictionary objects. | Initialization |
| `ttsc__send_data(data, target_addr)` | Sends a payload to a specific target address (tuple of IP and Port). | Command |
| `ttse__on_udp_data(data, addr)` | Triggered on incoming datagrams, providing both the payload and the sender's address. | Event |

**Example: UDP Ping Client**
```python
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore.ttNetworking import UdpDictSocketHandler

class PingClient(ttTonic):
    def ttse__on_start(self):
        self.udp = UdpDictSocketHandler(as_server=False)
        self.to_state('ready')

    def ttse_ready__on_enter(self):
        # Send a JSON dictionary over UDP
        self.udp.ttsc__send_data({"action": "ping"}, ('127.0.0.1', 55555))

    def ttse__on_udp_data(self, data, addr):
        self.log(f"Received reply from {addr}: {data}")
```

### HTTP Webhooks
TaskTonic includes lightweight, asynchronous HTTP handlers designed specifically for IoT webhooks (like Shelly buttons) or quick REST API calls.

**API Reference:**

| Initialization / Sparkle | Description | Type |
| :--- | :--- | :--- |
| `HttpServerHandler(port)` | Starts a local server that parses incoming GET/POST requests and auto-replies with `200 OK`. | Initialization |
| `HttpClientHandler(host, port)` | Creates an asynchronous client to dispatch HTTP requests. | Initialization |
| `ttsc_connected__get(path)` | Sends an HTTP GET request to the specified path using `Connection: close`. | Command |
| `ttse__on_socket_data(data)` | Returns the parsed HTTP data as a dictionary (e.g., `{'method': 'GET', 'url': '/relay/0?turn=on'}`). | Event |

---

## 2. Extending Sockets (Serialization & Fragmentation)

Network streams (especially TCP) do not guarantee that your data arrives in neat, complete packages. A 10KB JSON payload might arrive in chunks, or two rapid messages might be glued together. 

TaskTonic provides a clean interface to solve this. You do not modify the base `TcpSocketHandler`. Instead, you subclass it and override two specific methods: `send_data_conversion` and `rcv_data_conversion`.

### Example: Building a Dictionary Socket (`TcpDictSocketHandler`)
Here is how you extend a socket to automatically pack and unpack Python dictionaries safely over a TCP stream using `pickle` and a 4-byte length header (to handle fragmentation).

```python
import struct
import pickle
from TaskTonic.ttTonicStore.ttNetworking import TcpSocketHandler

class TcpDictSocketHandler(TcpSocketHandler):
    def send_data_conversion(self, dict_data):
        """Packs a dictionary into bytes with a 4-byte length prefix."""
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')
            
        pdict = pickle.dumps(dict_data)
        # Prefix the payload with its exact length
        return struct.pack('!I', len(pdict)) + pdict

    def rcv_data_conversion(self, bdata):
        """Unpacks the byte stream, resolving TCP fragmentation."""
        dicts = []
        self.rcv_buf += bdata
        
        while len(self.rcv_buf) > 4:
            # Check the expected length of the upcoming payload
            plen = struct.unpack('!I', self.rcv_buf[:4])[0]
            
            if len(self.rcv_buf) < plen + 4:
                # Payload is incomplete (fragmented). Wait for more data.
                break 
                
            # We have a full payload! Extract it and load the dict.
            dicts.append(pickle.loads(self.rcv_buf[4 : plen + 4]))
            
            # Slice the buffer to process the next potential message
            self.rcv_buf = self.rcv_buf[plen + 4 :]
            
        # Return the list of completed dictionaries to the framework
        return dicts
```

---

## 3. Developer Notes: The `SelectorService` Engine

*(This section details the internal mechanics of `ttNetworking`. Standard users do not need to interact with this layer, but understanding it is crucial for framework developers.)*

Under the hood, all socket handlers delegate their raw OS-level operations to the `SelectorService`. This service is a specialized `ttCatalyst` that runs in the background. Its design solves several critical concurrency challenges inherent to Python.

### The Dual-Wait Problem
A standard TaskTonic `ttCatalyst` executes a `while` loop that sleeps efficiently by calling `queue.get(timeout=next_timer)`. It only wakes up when a Sparkle is queued or a timer expires. 

However, network sockets require the application to wait for the Operating System (via `selectors.select()`). Python cannot efficiently block a single thread on *both* a standard Queue and an OS Selector simultaneously without relying on heavy polling (busy-waiting), which burns CPU cycles.

### The Dummy Socket Solution
To solve this, the `SelectorService` overrides the core Catalyst loop to block exclusively on the OS `selector`. To ensure the Catalyst still processes normal TaskTonic Sparkles, it uses a custom `MyNotifyingQueue`. Whenever a Sparkle is put into this queue, it writes a single byte (`b'1'`) to an internal, hidden dummy socket pair (`_queue_filled_notify_channel`). This instantly wakes up the OS selector, allowing the Catalyst to process the Sparkle queue.

### Atomic Concurrency Benefits
A key architectural feature of TaskTonic networking is that **all sockets and their handlers run in the `SelectorService` thread**. By forcing all network I/O and socket handlers into the *same* Catalyst thread, TaskTonic's uninterruptible Sparkle mechanism applies seamlessly to network traffic. There are no race conditions between sending data, disconnecting, and receiving data. Traditional locks (`threading.Lock`) are entirely obsolete because operations are inherently serialized by the Sparkle queue.

### Level-Triggered Events vs. Edge-Triggered
Another crucial architectural decision was made regarding how data is read. OS Selectors in Python are **Level-Triggered** (not Edge-Triggered). This means the OS will constantly scream *"I have data!"* as long as the receive buffer is not empty.

If TaskTonic simply placed a `ttse__on_data_ready` Sparkle on the queue when the selector fired, the selector might fire hundreds of times before the Catalyst actually executes that Sparkle and drains the OS buffer, flooding the queue.

**The Solution:** The `SelectorService` reads the data *immediately* inside the active `select()` loop. This instantly drains the OS buffer, silencing the selector. The raw byte data is then passed directly as a parameter into the Sparkle work order (`rd_sparkle(data)`). 

Because the `SelectorService` Catalyst reads the data and executes the Sparkle within the exact same thread, the data can be passed safely by reference without triggering TaskTonic's cross-thread `copy.deepcopy()` overhead. This results in incredibly fast, memory-efficient networking that respects the framework's reactive philosophy.

---

## `File: docs\TheTonicStore\tt.md`

# TaskTonic Connect (`ttConnect`)

The `ttConnect` module is the beating heart of TaskTonic's network capabilities. It provides a robust, non-blocking, and asynchronous network stack designed around a layered architecture. It allows you to build highly concurrent network applications without writing a single line of traditional threading or `asyncio` boilerplate.

---

## 1. Architecture & Layers

To maximize reusability and protocol support, `ttConnect` is split into distinct abstraction layers. As a user, you typically only interact with the highest layer, but understanding the stack is essential for advanced implementations.

*   **L1 (Transport Layer):** Raw socket handlers (`ttL1TcpListener`, `ttL1TcpSocketHandler`). This layer manages the actual OS-level socket connections, reading/writing bytes, and communicating with the background `SelectorService`.
*   **L2 (Parser Layer):** Protocol decoders (e.g., `ttL2HttpParser`). This layer continuously processes the raw byte streams from L1 and chunks them into structured protocol data (like HTTP Headers and Bodies).
*   **L3 (Session Layer):** Connection state managers (e.g., `ttL3HttpSession`, `ttL3HttpClientSession`). This layer handles protocol states, manages timeouts, and provides the bridge to the user-facing logic.
*   **User Layer:** The friendly APIs (`ttTcpServer`, `ttTcpSimpleSession`, `ttHttpGet`, `ttHttpPost`) where you implement your actual application logic.

> **Roadmap Note:** The current release focuses on HTTP(s) and WebSockets. Upcoming releases will introduce pure TCP String/Dict protocols, as well as comprehensive UDP support (Listeners, Servers, and Clients).

---

## 2. API & How-To Guide

### Making HTTP Requests (Clients)
For quick, stateless external API calls, `ttConnect` provides dedicated short-lived Tonics. They automatically spawn the required L1-L3 layers under the hood.

**API Reference:**
*   `ttHttpGet(name, host, port, path, headers=None, timeout=3, retries=3)`
*   `ttHttpPost(name, host, port, path, payload, headers=None, timeout=3, retries=3)`

When the request is completed, encounters a network error, or exhausts all retries, it fires a Sparkle back to its parent (base) Tonic. 

**Dynamic Result Routing:**
To easily distinguish between multiple concurrent requests, TaskTonic dynamically routes the result based on the `name` parameter of the client. It looks for a matching handler on your base Tonic in this exact order:
1.  `ttse__on_<name>_result`
2.  `ttse__on_req_<name>_result`
3.  `ttse__on_http_req_result` (Default fallback)

**Example:**
```python
from TaskTonic.ttTonicStore.ttConnect import ttHttpGet
from TaskTonic import ttTonic

class MyWeatherClient(ttTonic):
    def ttse__on_start(self):
        self.log("Fetching weather...")
        # Spawns a GET request named 'weather'
        ttHttpGet(name='weather', host='jsonplaceholder.typicode.com', port=80, path='/todos/1')

    # The result is automatically routed here because the request was named 'weather'
    def ttse__on_weather_result(self, client, result, status, data):
        if result == 'success':
            self.log(f"Data (Status {status}): {data}")
        else:
            self.log(f"Failed: {result}")
            
        self.finish()
```

### Hosting a Server (`ttTcpServer`)
To accept incoming connections, you create a server Tonic. The server binds to a port and acts as a gateway for incoming clients.

#### Approach A: The `ttTcpSimpleSession` (Stateless Routing)
By default, if you do not override session handling, the server handles requests by routing them to simple methods on the server itself. This is done using `ttTcpSimpleSession`. The session briefly exists to parse the request, routes it via `_simple_path_router`, calls the target method, and shuts down.

**Example: A Simple HTML Web Server**
```python
from TaskTonic import ttCatalyst
from TaskTonic.ttTonicStore.ttConnect import ttTcpServer

class SimpleHtmlWebServer(ttTcpServer):
    def __init__(self, host, port, **kwargs):
        super().__init__(host=host, port=port, parser='http', **kwargs)
        
        # Route incoming GET requests to specific methods on this class
        self._simple_path_router = {
            'GET': {
                '/': 'ttse__on_get_index',
                '/about': 'ttse__on_get_about',
            }
        }

    def ttse__on_start(self):
        super().ttse__on_start()
        self.log("HTML Web Server is running on [http://127.0.0.1:8080](http://127.0.0.1:8080)")

    def ttse__on_get_index(self, session, path, headers):
        html_content = """<html>
            <head><title>TaskTonic Web Server</title></head>
            <body>
                <h1>Welcome to TaskTonic!</h1>
            </body>
        </html>"""
        
        session.ttsc__send(html_content)
        session.ttsc__finish()

class WebServerProcess(ttCatalyst):
    def ttse__on_start(self):
        SimpleHtmlWebServer(host='127.0.0.1', port=8080)
```

#### Approach B: Custom Sessions (Stateful Connections)
If your connection requires long-term state tracking (like a multi-step authentication handshake, a persistent chat connection, or complex game server logic), a simple router is not enough. 

Instead, you create a dedicated Tonic that inherits from `ttTcpSession` (or builds upon `ttL3HttpSession`) and override the `ttse__on_new_session` method in your server to spawn *that* custom class for every new connection.

**Example:**
```python
from TaskTonic.ttTonicStore.ttConnect import ttTcpServer, ttTcpSession

class MyChatSession(ttTcpSession):
    """A dedicated, long-living session for a single connected client."""
    def ttse__on_start(self):
        super().ttse__on_start()
        self.username = None
        self.log("New stateful client session created.")

    def ttse__on_http_req(self, method, path, headers, data):
        if path == '/login':
            self.username = data.decode()
            self.ttsc__send(f"Welcome to the chat, {self.username}!")
            # We keep the connection alive!
        elif path == '/logout':
            self.ttsc__send("Goodbye!")
            self.ttsc__finish()

class MyChatServer(ttTcpServer):
    def ttse__on_new_session(self, connection):
        # Intercept new connections and spawn our custom stateful session
        MyChatSession(connection=connection)
```

---

## 3. Developer Notes: The `SelectorService` Engine

Under the hood, all socket handlers delegate their raw OS-level operations to the `SelectorService`. This service is a specialized `ttCatalyst` that runs in the background. Its design solves several critical concurrency challenges inherent to Python.

### The Dual-Wait Problem
A standard TaskTonic `ttCatalyst` executes a `while` loop that sleeps efficiently by calling `queue.get(timeout=next_timer)`. It only wakes up when a Sparkle is queued or a timer expires. 

However, network sockets require the application to wait for the Operating System (via `selectors.select()`). Python cannot efficiently block a single thread on *both* a standard Queue and an OS Selector simultaneously without relying on heavy polling (busy-waiting), which burns CPU cycles.

### The Dummy Socket Solution
To solve this, the `SelectorService` overrides the core Catalyst loop to block exclusively on the OS `selector`. To ensure the Catalyst still processes normal TaskTonic Sparkles, it uses a custom `MyNotifyingQueue`. Whenever a Sparkle is put into this queue, it writes a single byte (`b'1'`) to an internal, hidden dummy socket pair (`_queue_filled_notify_channel`). This instantly wakes up the OS selector, allowing the Catalyst to process the Sparkle queue.

### Atomic Concurrency Benefits
A key architectural feature of TaskTonic networking is that **all sockets and their handlers run in the `SelectorService` thread**. By forcing all network I/O and socket handlers into the *same* Catalyst thread, TaskTonic's uninterruptible Sparkle mechanism applies seamlessly to network traffic. There are no race conditions between sending data, disconnecting, and receiving data. Traditional locks (`threading.Lock`) are entirely obsolete because operations are inherently serialized by the Sparkle queue.

### Level-Triggered Events vs. Edge-Triggered
OS Selectors in Python are **Level-Triggered** (not Edge-Triggered). This means the OS will constantly scream *"I have data!"* as long as the receive buffer is not empty.

If TaskTonic simply placed a `ttse__on_data_ready` Sparkle on the queue when the selector fired, the selector might fire hundreds of times before the Catalyst actually executes that Sparkle and drains the OS buffer, flooding the queue.

**The Solution:** The `SelectorService` reads the data *immediately* inside the active `select()` loop. This instantly drains the OS buffer, silencing the selector. The raw byte data is then passed directly as a parameter into the Sparkle work order (`rd_sparkle(data)`). 

Because the `SelectorService` Catalyst reads the data and executes the Sparkle within the exact same thread, the data can be passed safely by reference without triggering TaskTonic's cross-thread `copy.deepcopy()` overhead. This results in incredibly fast, memory-efficient networking that respects the framework's reactive philosophy.

---

## `File: docs\UnderTheHood\210 - TaskTonic Dos and Don'ts.md`

# TaskTonic: Dos and Don'ts

When building applications with TaskTonic, adhering to these core principles will ensure your code remains responsive, thread-safe, and easy to test.

## Execution & Flow

- **DO** think in atomic units of work called "Sparkles". Code within a Sparkle executes sequentially and cannot be interrupted by other Sparkles in the same Catalyst.
  
- **DON'T** use `time.sleep()`. Ever. It will freeze the Catalyst thread, blocking the entire queue and making your application unresponsive.
  
- **DON'T** use heavy, blocking `while True` loops inside a Sparkle.
  
- **DO** use built-in timers (`ttTimerSingleShot`, `ttTimerRepeat`) for delays and periodic tasks. They are non-blocking and automatically schedule Sparkles.
  
- **DO** use the Chunked Iterator pattern (processing small batches and explicitly re-queuing the next batch) when handling massive datasets to keep the queue flowing.
  
- **DON'T** manually manage threads (`threading.Thread`) or thread locks (`Lock()`) for application logic. TaskTonic's single-threaded Catalyst execution provides inherent thread safety per component.
  
- **DO** spin up a separate, dedicated worker Catalyst (`ttCatalyst`) if you absolutely must execute a heavy, CPU-bound calculation (like a massive NumPy matrix operation) to keep the Main Catalyst free for UI and I/O.
  
  ## State Management
  
- **DO** use the built-in State Machine (`self.to_state()`) to manage complex, multi-step asynchronous flows (like network handshakes).
  
- **DON'T** litter your code with boolean flags (e.g., `is_connected`, `is_waiting`). Let the state machine handle the logical mode of your Tonic.
  
- **DO** rely on "Late State Binding". Remember that the state is checked when a Sparkle is *executed* from the queue, not when it is queued. This naturally protects against stale asynchronous calls.
  
- **DON'T** force a state machine if your Tonic is a simple, stateless data pipeline. It's perfectly fine to remain in the default stateless mode (`state = -1`).
  
  ## Data Store (`ttStore`)
  
- **DO** use `.at('path')` to create live `Item` cursors if you access the same path repeatedly (e.g., in a fast timer loop) instead of parsing the path string every time.
  
- **DO** use "Smart Lists" (appending with `#` syntax) when managing lists of entities in the store to ensure Pub/Sub subscriptions trigger correctly.
  
- **DO** use the `extract` and `trigger_now` parameters when subscribing to `ttStore` paths to receive safe, flat dictionary snapshots immediately.
  
- **DON'T** update large collections item-by-item. Use `.set_each()` or the `group()` context manager to batch updates and prevent redundant Pub/Sub notification storms.
  
- **DO** use the `source()` context manager and `ignore_source` in subscriptions when building bidirectional syncing to prevent infinite feedback loops.
  
- **DON'T** unsubscribe by raw path strings. Always unsubscribe by `owner` (e.g., `self.ledger.formula.unsubscribe(self)`) in your `ttse__on_finished` hook to ensure clean garbage collection.
  
  ## Services & Architecture
  
- **DO** use `_tt_is_service` to define Singleton services (like Database Managers or shared API clients).
  
- **DON'T** modify Service attributes directly inside the `_tt_init_service_base` hook if the Service runs on a different Catalyst thread. Use that hook solely to place an asynchronous Command Sparkle (`ttsc__`) onto the Service's queue.
  
- **DO** break large, monolithic logic into a hierarchy of Parent and Child Tonics (Base and Infusions). The Ledger will cleanly handle the teardown cascade automatically.
  
- **DO** use `ttsc__finish()` as the official stop command. Never attempt to manually destroy a Tonic or bypass the lifecycle hooks.
  
  ## Testing & Distiller
  
- **DO** use the `ttDistiller` for unit and integration tests. It turns asynchronous flows into predictable, synchronous, inspectable steps.
  
- **DON'T** rely solely on `self.log()` for testing. Console output cannot fail a CI/CD pipeline.
  
- **DO** use `distiller.sparkle(contract={...})` to write declarative integration tests that pause execution the moment complex, multi-tonic conditions are met.
  
- **DO** use the Distiller's Markdown Generator (`md_create`, `md_add_trace_table`, etc.) to produce living documentation of your test runs.
  

TaskTonic_Dos_and_Donts.md

TaskTonic_Dos_and_Donts.md weergeven.

---

