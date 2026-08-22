# Changelog

## [0.2.0]
🎉 **First Stable Release of TaskTonic (v0.2.0)**

TaskTonic is a Python framework designed to manage application complexity through a unique concurrency model. It allows you to write highly responsive, concurrent applications (like UIs or IoT controllers) without the race conditions and headaches of traditional multi-threading.

### ✨ Key Features in this release:
* **Sparkling Programming:** You figure it out, cheers!!
* **Non-blocking Timers:** Built-in scheduling components (`ttTimerSingleShot`, `ttTimerEveryDay`, etc.) that never freeze your application.
* **Built-in State Machines:** Easy to use, clears up your code.
* **Testing Concurrency:** Yes, really. Look up the `ttDistiller` and find out.
* **UI Integrations:** Optional, ready-to-use wrappers for PySide6 (ready!!) and Tkinter (under construction) (`ttPyside6Ui`, `ttTkinterUi`).
* **Developer Ready:** I hope. It's just out in the open now, please help out. However, it is tested and compatible with `pytest`.

### 🚀 Getting Started
Full documentation and practical use cases can be found in the `_documents` and `examples` directories. 
*(PyPI package installation via `pip install TaskTonic` will be available shortly!)*

## [0.2.1] - 2026-06-01

Refining api after using it in the first project so everything feels like expected 
and redesign of the `Store` for smart central data and state distribution.

### New
- IP logger support, to use with TaskTonic Visual Logger (https://github.com/208develop/tasktonic-visual-logger), for tracking concurrent tasks.

### Changed
- Store and ttStore
   - `ttStore` is a `ttTonic` now, for active store management.
   - Extended subscribing (/room/sensors/*/temp)
   - `StoreLink`, relative path to a `Store` `Item`. You can reach the same `Item` from multiple paths.
   - Some api updates

## [0.2.2] - 2026-06-29
### New
- New networking module with selectorhandler as base. Now supporting tcp / udp / http
- Introduction of https://tasktonic.dev
- AI Context file for learning TaskTonic to AI (on ai.tasktonic.dev)

### Changed
- ttDistiller
  - Support for multiple tonic test (integrations) with new powerful contracts

### Fixed
- When service where depending on each other locking on finish was possible. A dependency tracing mechanism will prevent this. 
- Documentation cleanup

## [0.2.3] - 2026-07-21
### New
- Networking module: TCP (multiclient server) / UDP / HTTP
- Distiller Markdown generator for tonic documentation.

### Fixed
- The .finish() (ttsc__finish() procedure was not working correctly.

## [0.2.4] - 2026-08-22

### New
- **ttConnect module:** New and updated networking modules, nicely build with layers and clear building rules.
  (now contains http server and sessions, http post/get client)
- [`ttTimer`] You can add a marker to a timer, to identify it in the event sparkle. Use marker as a dict
- **Non-critical Infusions:** Pure liquids like timers (and other configurable background tasks) 
no longer unintentionally keep a parent tonic alive. A parent now finishes automatically and safely 
if only non-critical infusions remain running. Mark a liquid, or tonic as non-critical with 
`_tt_non_critical_infusion=True` (default True for liquid, False for Tonics and above)
- **Crucial Infusions:** Added the `mark_crucial(infusion)` method.
This enforces a strict vertical dependency: if the child stops, the parent stops immediately 
(ideal for the L1/L2/L3 network stack).

### Changed
- Optimised AI integration (see [tasktonic.dev - ai page](http//tasktonic.dev/Integrate%20TaskTonic%20in%20your%20AI.html) )

### Fixed
- [`ttTonic`] In the init fase of the tonic your able to call sparkles. 
If this happens in its own catalyst (thread) this could lead to sparkle execution before `ttse__on_start()`
Also, when the sparkle was called from un other catalyst, this could lead to crashes.
A queue gatekeeper on the tonics catalyst queue prevents this.
- [`ttTonic`] Finishing a tonic brings the tonic to `state = -1` 
to make sure `ttse__on_exit` is called. But on_exit was not called after `finish{}`. This is fixed now.
- [`ttLogger`] marked as `_tt_non_critical_infusion = True`
- [`Store`] When getting the children in a store items are alphabetically sorted.
However, this is a problem when a store list is used (#1,#10,#2, etc). Fixed now.


