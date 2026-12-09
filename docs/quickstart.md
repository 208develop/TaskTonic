# Quickstart: Tasting the Tonic

<div class="tt-split" markdown="1">
<div class="tt-split-media" markdown="1">

![Tasting TaskTonic](assets/tasktonic-tasting.png)

</div>
<div class="tt-split-text" markdown="1">

Pull up a stool at the lab bar, pour your first Tonic, and let the framework do the heavy lifting. Once your Tonics are brewed, the Catalyst quietly orchestrates the queues, timers, state transitions, and cleanup behind the scenes—so you can sit back, keep your code calm, and enjoy the fizz.

If you have seen the Hello World app on the home page and want to start building right away, this page gives you the installation commands, the **five core rules** of TaskTonic, and a compact cheat sheet of every built-in `ttParcel` event payload.

</div>
</div>

---

## 1. Install & Scaffold

Install TaskTonic from PyPI:

```bash
pip install tasktonic
```

Generate a runnable starter script (`hellotasktonic.py`) in your working directory:

```bash
python -m TaskTonic
python hellotasktonic.py
```

---

## 2. The Five-Rule Mental Model

1. **Pure Python `__init__`:** Only assign plain attributes, call `super().__init__(...)`, and optionally bind thread-safe `ttStore("name").at(...)` cursors inside `__init__`. All framework actions—spawning children, creating timers or Store Drops, setting state, and calling Sparkles—belong in **`ttse__on_start()`**.
2. **FIFO Run-to-Completion Sparkles:** Calling `target.ttsc__do_work(arg)` never runs immediately—it pushes a work order onto the target Tonic's Catalyst deque and returns `None`. Every Sparkle runs atomically to completion on its Catalyst thread, so user Tonics never need `threading.Lock` or `async/await`.
3. **Never Block a Catalyst:** Never call `time.sleep()` or spin-wait inside a Sparkle. Schedule delays with `ttTimerSingleShot` / `ttTimerRepeat`, split long CPU loops with cooperative internal Sparkles (`self._tts__next_chunk()`), or offload blocking I/O / C-bound work to a dedicated background Catalyst via `_tt_flavor["catalyst"]`.
4. **Private State & Late Binding:** Transition state exclusively from inside the Tonic with `self.to_state(...)` / `self.to_sub_state(...)`. State handlers (`ttsc_active__stop`, `ttse_active_heating__on_enter`) are resolved at *execution time*, not when the Sparkle was queued.
5. **Supervision & Reactive Data:** Child Tonics inherit their parent's Catalyst and tear down automatically with their parent (set `crucial=True` to cascade upward too). Share state across unrelated branches via named **`ttStore("name")`** instances, **`ttStoreWatch`** / **`ttStoreCollector`** Drops, and **`ttStoreProcessor`** actors.

---

## 3. Standardized `ttParcel` Payloads at a Glance

Framework hooks deliver frozen, `__slots__`-backed `ttParcel` objects. Thanks to FastCall arity detection, you only need to accept `parcel` when you actually inspect it (`def ttse__on_start(self):` and `def ttse__on_start(self, parcel: ttStartParcel):` are both valid):

| Parcel Class | Delivered To | Key Attributes |
| :--- | :--- | :--- |
| **`ttStartParcel`** | `ttse__on_start` *(lazy)* | `args`, `kwargs`, `payload` (`val`), `get(k, default)` |
| **`ttStateParcel`** | `ttse_<state>__on_enter` / `on_exit` *(lazy)* | `old_state`, `new_state`, `old_primary`, `old_sub`, `new_primary`, `new_sub`, `layer`, `payload` (`val`) |
| **`ttTimerParcel`** | `ttse__on_tmr_<name>` / `on_trigger` | `name`, `payload` (`val`), `trigger_at` |
| **`ttStoreParcel`** | `ttse__on_store_<name>` / `on_trigger` | `val`, `prev`, `prev_notified`, `samples`, `count`, `dropped`, `history(n)`, `avg()`, `min()`, `max()`, `sum()`, `dt`, `path`, `reason` |
| **`ttServiceParcel`** | `ttse__on_service_base_added` / `on_remove_service_base` | `client`, `args`, `kwargs`, `client_count`, `is_new_client`, `is_first`, `is_last`, `get(k, default)` |
| **`ttInfusionParcel`** | `ttse__on_infusion_finished` *(non-crucial child)* | `infusion` (`tonic`), `name`, `id`, `life_cycle` |

---

## 4. Recommended Reading Path

* **Core Concepts (`10`–`90`):** Read in order—each guide builds cleanly on the previous one.
* **API Reference:** Jump straight to the top-level **API Reference** whenever you need exact method signatures or `_tt_flavor` options.
* **Under the Hood & Living Blueprints:** Inspect internal locking, scheduling mechanics, and auto-generated Mermaid sequence traces from real v0.3 executions.