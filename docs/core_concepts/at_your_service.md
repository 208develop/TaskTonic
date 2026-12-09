# Singletons & Services:</br> Shared Ingredients in the Lab

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![TaskTonic Service](../assets/tasktonic-service.png)

</div>
<div class="tt-split-text" markdown="1">

As an application grows, several independent Tonics inevitably need access to the same shared ingredient—a serial bus, a database pool, a receipt printer, or a central hardware bridge. Duplicating connections invites chaos, while passing global references through ten layers of constructors turns clean architecture into spaghetti.

TaskTonic solves shared resources declaratively through **`scope`** in `_tt_flavor`. Any Tonic simply instantiates the Service class inside `ttse__on_start()`, and `ttLedger` takes care of the rest: atomic instance lookup, structured `ttServiceParcel` lifecycle events, and clean automatic teardown the moment the last client Tonic finishes.

</div>
</div>


<details class="tt-tech" markdown="1">
<summary>From Tonic to Tech <span class="tt-tech-hint">— Architecture &amp; CS terminology</span></summary>

* **`scope: "SINGLETON"`:** A *Global Managed Actor Instance* registered in `ttLedger` without parent-child ownership.
* **`scope: "SERVICE"`:** A *Reference-Counted Shared Actor* that tracks active client Tonics atomically in `ttLedger`, maintains ordered client accounting on the Service's own Catalyst, and automatically shuts itself down when its last client finishes (*Atomic Orphaned Service Collection*).
* **`ttServiceParcel`:** A frozen, `__slots__`-backed event payload delivered to `ttse__on_service_base_added` and `ttse__on_remove_service_base` carrying `client`, caller `args`/`kwargs`, `client_count`, `is_new_client`, `is_first`, and `is_last`.
* **Abstract Service Base Pattern:** *Dependency Inversion / Service Locator Binding* via shared `_tt_flavor["name"]`.

</details>


## 1. `SINGLETON` vs. `SERVICE`: Choosing the Right Scope

Both shared scopes guarantee that only **one active instance** with a given name exists in `ttLedger`, and that `__init__()` and `ttse__on_start()` run **only once** upon initial creation.

The difference is **who keeps the component fizzing**:

| Feature | `"scope": "SINGLETON"` | `"scope": "SERVICE"` |
| :--- | :--- | :--- |
| **Instantiation** | Returns the existing active instance if already created. | Atomically retrieves the existing active instance and binds the caller as a client. |
| **Topology Parent (`base`)** | `None` (Root entity in `ttLedger`). | `None` (Root entity in `ttLedger`). |
| **Client Tracking** | Does **not** track which Tonics access it. | Automatically binds every calling Tonic in `ledger.service_clients`. |
| **Client Lifecycle Events** | None. | Fires `ttse__on_service_base_added(self, parcel: ttServiceParcel)` on connect and `ttse__on_remove_service_base(self, parcel: ttServiceParcel)` on disconnect. |
| **Automatic Teardown** | Stays alive until explicitly finished or application shutdown. | **Atomically re-verifies zero clients** (`_ttss__finish_if_orphaned`) and shuts down automatically when its last client finishes. |
| **Replacement While Finishing** | Evicted from lookup immediately upon `FINISHING`; new callers receive a fresh instance. | Evicted from lookup immediately upon `FINISHING`; new callers never attach to a dying Service. |
| **Typical Use Case** | Global loggers (`GlobalDistiller`), permanent monitors. | Shared hardware buses (I2C/Serial), socket pools, on-demand worker services. |

*(Tip: When you only need shared hierarchical data rather than an active hardware or protocol actor, prefer a named `ttStore("name")` with `ttStoreWatch` or `ttStoreCollector` Drops—see [6. Store, Collectors & Processors](active_data_store.md).)*

---

## 2. Implementing and Consuming a Service (`ttServiceParcel`)

### 2.1 Defining the Service
Declare `"scope": "SERVICE"` in `_tt_flavor`. Whenever a client Tonic instantiates the Service inside `ttse__on_start()` (or any Sparkle):

1. **First Client:** Pure Python `__init__()` executes once, `ttse__on_start()` runs once, and `_ttss__on_service_client_added` updates client accounting strictly on the Service's own Catalyst before dispatching `ttse__on_service_base_added(self, parcel: ttServiceParcel)` as an immediate follow-up event.
2. **Subsequent Clients:** `__init__()` is skipped, the running instance is returned immediately, the calling Tonic is atomically bound in `ledger.service_clients`, and `ttse__on_service_base_added(self, parcel)` is queued with that client's own `args` and `kwargs` (safely copied across Catalyst boundaries).

**`ttServiceParcel` Attributes & Helpers:**

* **`parcel.client`:** Reference to the connecting or disconnecting client Tonic.
* **`parcel.args` / `parcel.kwargs`:** Positional and keyword arguments passed by that client when instantiating `MyService(...)` (empty on disconnect). Supports dict lookups directly via `parcel.get("key", default)`, `parcel["key"]`, and `"key" in parcel`.
* **`parcel.client_count`:** Exact count of active clients computed on the Service's own Catalyst (100% free of out-of-order races across Catalysts).
* **`parcel.is_new_client`:** `True` on the first connection from this client, `False` if the same client calls `MyService()` again.
* **`parcel.is_first` / `parcel.is_last`:** `True` when `client_count == 1` (first active client) or `client_count == 0` (last client disconnected).

```python
from TaskTonic import ttServiceParcel, ttShutdownMode, ttTonic


class SerialPortService(ttTonic):
    _tt_flavor = {
        "name": "RS485_Bus",
        "scope": "SERVICE",
        "catalyst": {
            "name": "SerialBusCatalyst",
            "shutdown_mode": ttShutdownMode.DEPLETING,
        },
    }

    def __init__(self, port="/dev/ttyUSB0", baudrate=115200, **kwargs):
        # Pure Python __init__ — runs ONLY ONCE on first creation
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.client_addresses = {}

    def ttse__on_start(self):
        self.log(f"Opening serial bus on {self.port} at {self.baudrate} baud.")
        self.to_state("online")

    def ttse__on_service_base_added(self, parcel: ttServiceParcel):
        # Runs strictly on SerialBusCatalyst for EVERY connecting client
        slave_addr = parcel.get("slave_addr")
        self.client_addresses[parcel.client.id] = slave_addr
        self.log(
            f"Client registered: {parcel.client.name} (addr={slave_addr}, "
            f"count={parcel.client_count}, first={parcel.is_first})"
        )

    def ttse__on_remove_service_base(self, parcel: ttServiceParcel):
        # Triggered automatically whenever a bound client Tonic finishes
        self.client_addresses.pop(parcel.client.id, None)
        self.log(
            f"Client disconnected: {parcel.client.name} "
            f"(remaining={parcel.client_count}, last={parcel.is_last})"
        )

    def ttsc_online__send_frame(self, hex_frame: str):
        self.log(f"TX -> {hex_frame}")

    def ttse__on_finishing(self):
        self.log(f"All clients finished! Closing serial port {self.port}.")
```

### 2.2 Consuming the Service
Any Tonic acquires the Service inside `ttse__on_start()` (or any Sparkle) by simply instantiating `SerialPortService(...)`—passing per-client metadata via keyword arguments that arrive inside `ttse__on_service_base_added(self, parcel)`:

```python
from TaskTonic import ttTonic


class ModbusSensor(ttTonic):
    def __init__(self, name: str, slave_addr: int):
        super().__init__(name=name)
        self.slave_addr = slave_addr
        self.bus = None

    def ttse__on_start(self):
        # Acquires the running 'RS485_Bus' (or creates it if first)
        # and delivers slave_addr via ttServiceParcel to ttse__on_service_base_added
        self.bus = SerialPortService(slave_addr=self.slave_addr)
        self.bus.ttsc__send_frame("01 03 00 00 00 02")
```

---

## 3. Atomic Orphaned Service Teardown & Race-Free Replacement

Two notorious pitfalls in concurrent systems are **zombie services** (background services that refuse to exit at shutdown) and **orphan ping-pong races** (a new client connecting at the exact microsecond the last old client disconnects).

TaskTonic eliminates both atomically through `ttLedger`:

1. Suppose `Sensor_A` and `Sensor_B` both instantiate `SerialPortService()`. `ttLedger` records `service_clients = {Sensor_A.id, Sensor_B.id}`.
2. When `Sensor_A` finishes, `ttLedger.unregister_tonic()` removes `Sensor_A.id` and queues `_ttss__on_service_client_removed(Sensor_A)` on `SerialPortService`, delivering `ttse__on_remove_service_base(parcel)` (`parcel.client_count == 1`, `parcel.is_last == False`). `SerialPortService` stays online.
3. When `Sensor_B` finishes, `ttLedger` queues `_ttss__on_service_client_removed(Sensor_B)` (`parcel.client_count == 0`, `parcel.is_last == True`) followed by `_ttss__finish_if_orphaned()`.
4. On `SerialPortService`'s own Catalyst, `_ttss__finish_if_orphaned()` atomically runs `try_mark_service_finishing_if_orphaned()`:
   * If a brand-new `Sensor_C` connected in the meantime, `len(clients) > 0` and teardown is **aborted**—the Service keeps running seamlessly.
   * If `len(clients) == 0`, the Service is **atomically marked `FINISHING` and evicted** from `ledger.services`. Any `Sensor_C` arriving a microsecond later instantiates a clean fresh Service, and identity checks during unregistration ensure the retiring instance never overwrites its successor.

---

## 4. Advanced Pattern: Interface Decoupling (Hardware vs. Mock)

Because `ttLedger` resolves Services by their **`_tt_flavor["name"]`**, you can declare a clean abstract Service contract, boot the concrete implementation in your `ttFormula` (or swap it via `distiller.substitute(...)` in tests), and keep every consumer decoupled from hardware specifics:

```python
from TaskTonic import ttFormula, ttTonic


# 1. Abstract Service Contract (Defines the shared Service name)
class ThermalPrinterService(ttTonic):
    _tt_flavor = {
        "name": "ReceiptPrinter",
        "scope": "SERVICE",
    }

    def ttsc__print_line(self, text: str):
        pass


# 2. Concrete Implementation A: Real USB Hardware
class UsbPrinterService(ThermalPrinterService):
    def __init__(self, usb_vendor_id: str = "0x04b8"):
        super().__init__()
        self.vendor_id = usb_vendor_id

    def ttsc__print_line(self, text: str):
        self.log(f"[USB {self.vendor_id}] Printing: {text}")


# 3. Concrete Implementation B: Virtual Test Printer
class MockPrinterService(ThermalPrinterService):
    def ttsc__print_line(self, text: str):
        self.log(f"[MOCK PRINTER] {text}", markers=["PRINTED"])


# 4. Consumer Tonic (Imports and instantiates only the base contract!)
class CheckoutTerminal(ttTonic):
    def ttse__on_start(self):
        # Resolves 'ReceiptPrinter' in ttLedger to whichever concrete class was booted
        self.printer = ThermalPrinterService()
        self.printer.ttsc__print_line("Total: EUR 42.50")


# 5. Bind the concrete implementation in your Formula
class PosAppFormula(ttFormula):
    def creating_starting_tonics(self):
        # Boot the concrete implementation first (registers 'ReceiptPrinter')
        UsbPrinterService(usb_vendor_id="0x04b8")
        # Now start the consumers
        CheckoutTerminal(name="Checkout_1")
```

---

## 5. Do's, Don'ts & Pitfalls

* **DO acquire Singletons and Services in `ttse__on_start()` (NEVER in `__init__`):** Under the Pure Python `__init__` contract, instantiating another Tonic (including a Singleton or Service) inside `__init__` raises `RuntimeError: Pure Python __init__ Violation`. Acquiring circular peer Singletons (`A` $\leftrightarrow$ `B`) inside `ttse__on_start()` is completely safe and deadlock-free.
* **DO use `ttServiceParcel` for per-client arguments:** Because `__init__` executes only on the *first* creation, hardware-wide defaults (such as `baudrate=115200`) belong on initial startup, while per-client connection parameters (`slave_addr=4`, `channel="A"`) arrive cleanly in `ttse__on_service_base_added(self, parcel)` for *every* client via `parcel.args` and `parcel.kwargs`.
* **DON'T use `"scope": "SERVICE"` when a component must stay alive with zero clients:** A `SERVICE` automatically shuts down once its client count hits `0`. If a component should persist independently of active consumers, use `"scope": "SINGLETON"` instead.

---

## 6. Quick API Reference

*(For every parameter and class in the framework, see the full [API Reference](../api_reference.md).)*

### Scope Declaration & Service Events

| Member / Key | Purpose |
| :--- | :--- |
| `_tt_flavor = {"name": "...", "scope": "SINGLETON"}` | Declares a global managed Singleton registered under `"name"`. |
| `_tt_flavor = {"name": "...", "scope": "SERVICE"}` | Declares a reference-counted Service with client lifecycle events and automatic orphan teardown. |
| `ttse__on_service_base_added(self, parcel: ttServiceParcel)` | Event Sparkle triggered on the Service whenever a client Tonic binds to it. |
| `ttse__on_remove_service_base(self, parcel: ttServiceParcel)` | Event Sparkle triggered on the Service whenever a bound client Tonic finishes. |

### `ttServiceParcel` Attributes

| Attribute / Helper | Description |
| :--- | :--- |
| `parcel.client` | Reference to the connecting or disconnecting client Tonic. |
| `parcel.args` / `parcel.kwargs` | Arguments passed by the client when instantiating the Service (empty on disconnect). |
| `parcel[key]` / `parcel.get(key, default)` / `key in parcel` | Direct lookup helpers over `parcel.kwargs`. |
| `parcel.client_count` | Active client count computed on the Service's own Catalyst. |
| `parcel.is_new_client` | `True` on the client's first registration; `False` on repeat bindings by the same client. |
| `parcel.is_first` / `parcel.is_last` | `True` when `client_count == 1` (first client) or `client_count == 0` (final client left). |

---

## 7. Next Steps & Living Blueprints

* **Continue Learning:** [6. Store, Collectors & Processors](active_data_store.md)
* **Under the Hood:** [Lifecycle & Initialization Internals](../under_the_hood/lifecycle_initialization.md)
* **Living Architecture Blueprints:** [03. Multi-Client SERVICE & Atomic Orphan Teardown](../under_the_hood/traces/03_service_lifecycle.md)
