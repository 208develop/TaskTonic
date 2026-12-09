<p align="right">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logos/tasktonic-logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/logos/tasktonic-logo-light.svg">
    <img alt="TaskTonic - Refreshing Python Concurrency" src="docs/assets/logos/tasktonic-logo-light.svg" width="520">
  </picture>
</p>

# TaskTonic

TaskTonic is a Python framework designed to manage application complexity through a unique, event-driven concurrency model.

## Philosophy & Metaphor

The core philosophy is based on the **Tonic**. Think of your running application as a glass of tonic. It comes to life through **Sparkles**, the bubbles rising in the liquid.

* **The Flow:** Code is executed in small, atomic units called *Sparkles*.
* **The Fizz:** When these Sparkles flow continuously, the application "fizzes" with activity. It feels like a single, cohesive whole, even though it may be performing multiple logical processes simultaneously.
* **The Rule:** A Sparkle must be short-lived. If one bubble takes too long to rise (blocking code), the flow stops, and the fizz goes flat. In practice, this is rarely an issue, as most software processes are reactive chains of short events.

This architecture allows you to write highly responsive, concurrent applications (like UIs or IoT controllers) without the race conditions and headaches of traditional multi-threading.

## Use Cases

TaskTonic is ideal for any scenario where you need to orchestrate numerous independent components:

* **Responsive User Interfaces:** Keep your UI fluid while performing heavy computations in the background.
* **IoT & Sensor Networks:** Process a continuous stream of events and measurements from thousands of devices.
* **Communication Servers:** Manage thousands of concurrent connections for chat applications, game servers, or data streams.
* **Complex Simulations:** Build simulations (e.g., swarm behavior, traffic models) where each entity acts autonomously.
* **Asynchronous Data Processing:** Create robust data pipelines where information is processed in small, distinct steps.

*...or all of the above, at the same time. That's where the framework's power truly lies.*

## Documentation

We believe that a framework without documentation is no framework at all. 

Please explore the `docs/` directory in this repository to read all about the inner workings, or visit the complete online documentation at:
[https://tasktonic.dev](https://tasktonic.dev)

## TaskTonic Ecosystem

* **[TaskTonic Visual Logger](https://github.com/208develop/tasktonic-visual-logger)** 
  A dedicated visual logging tool for monitoring and debugging your TaskTonic projects in real-time.