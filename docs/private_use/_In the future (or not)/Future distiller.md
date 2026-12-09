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