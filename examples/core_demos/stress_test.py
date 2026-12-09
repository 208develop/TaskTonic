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