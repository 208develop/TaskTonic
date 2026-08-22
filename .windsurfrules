# TaskTonic Framework - AI Coding Guidelines & System Rules

## 1. Core Framework Identity & Documentation
You are coding in the TaskTonic concurrency framework.
* **Consult the Docs:** For deeper architectural understanding, component details, 
  and syntax, always refer to `api.md` and `code.md`.
* **Consult the Examples:** Before implementing complex logic, always check `examples.md` 
  for reference implementations.

## 2. The "Sparkling" Mental Model (Crucial)
You MUST shift your mindset from traditional procedural or async Python:
* **FIFO Queuing:** Calling a sparkle method (e.g., `self.ttsc__do_work()`) does NOT execute it 
  immediately. It places a work order in a FIFO queue. The Catalyst executes these sequentially.
* **Atomic Execution:** Code is executed in small, atomic, non-interruptible units called "Sparkles". 
  Within the same Catalyst, a Sparkle is NEVER interrupted. 
* **No Locks Needed:** Because execution is atomic and sequential within a Catalyst, `threading.Lock` 
  is completely unnecessary and forbidden. Avoid sharing mutable data across different Catalysts.
* **No traditional Async:** NEVER use `asyncio` or `await` in user application code. 
* **No Sleeping:** NEVER block threads with `time.sleep()` or heavy while-loops. 
  Use `ttTimer` components instead.
* **Heavy CPU Tasks:** Chunk them into smaller Sparkles using iterators, or spawn a dedicated 
  `ttCatalyst` that runs in its own thread.

## 3. Naming Conventions (The Auto-Router)
TaskTonic uses introspection to route methods. You MUST use these exact prefixes:
* `ttsc__<name>`: Command (Public request for an action).
* `ttse__<name>`: Event (Reactive trigger, e.g., timer, network data).
* `tts__<name>`: Internal (Private logic chunking).
* `_ttss__<name>`: System (Lifecycle hooks, do not use for app logic).
* `ttqt__<name>` / `tttk__<name>`: UI binding sparkles.

## 4. The State Machine Paradigm
Every `ttTonic` is a built-in state machine.
* **Transitioning:** Use `self.to_state('state_name')` to change states. 
  NEVER use boolean flags for flow control.
* **State-Bound Sparkles:** Prefix sparkles with the state to isolate logic.
  Format: `ttse_<state>__<name>`.
* **Entry/Exit Events:** Utilize `ttse_<state>__on_enter(self)` and `ttse_<state>__on_exit(self)`.
* **Exception:** Don't use state machines if you strictly don't need them.

## 5. Lifecycle & Timers
* **Startup:** Use `ttse__on_start(self)` as the entry point after initialization.
* **Timers:** Use `ttTimerSingleShot`, `ttTimerRepeat`, etc. NEVER specify a callback manually. 
  Rely on automatic `sparkle_back` routing.
* **Shutdown:** ALWAYS use `self.ttsc__finish()` to stop a Tonic gracefully. 
  Perform cleanup in `ttse__on_finished(self)`.

## 6. Shared Data (The ttStore)
* Use `ttStore` and `Item` objects for reactive, shared state and data.
* Leverage `StoreLink` for alias trees and `*` or `**` for wildcard subscriptions.

## 7. Strict Code Formatting
* **Language:** All code, variables, comments, and logs MUST be in English.
* **Line Length Limit:** Enforce a strict maximum line length of 120 characters.
* **If-Statement Syntax:** NEVER place execution statements on the same line after an 'if' colon. 
  The executed statement MUST be placed on a new, appropriately indented line.
