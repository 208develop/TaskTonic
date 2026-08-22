# TaskTonic Testing

## `File: testing\test_core.py`
```python
# test_core.py
import pytest
from TaskTonic import ttLiquid, ttFormula


# --- Mock Classes ---
class SimpleLiquid(ttLiquid):
    def __init__(self, create_child=False, **kwargs):
        super().__init__(**kwargs)
        self.se = SimpleLiquid() if create_child else None

    def get_child_essence(self):
            return self.se

class LiquidWithService(ttLiquid):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.srv = MockService()


class MockService(ttLiquid):
    _tt_is_service = "MySingletonService"
    _tt_base_liquid = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.init_count = 1
        self.access_count = 0

    def _tt_init_service_base(self, base, **kwargs):
        self.access_count += 1


class CoreFormula(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/testing/dont_start_catalysts', True),
            ('tasktonic/log/to', 'off'),
            ('tasktonic/log/default', 'stealth'),
        )

    def creating_starting_tonics(self):
        pass


# --- Tests ---

def test_ledger_registration():
    """Test of essences correct een ID krijgen en in de ledger komen."""
    f = CoreFormula()

    # check creating of main catalyst
    main_catalyst = f.ledger.get_tonic_by_name('tt_main_catalyst')
    assert main_catalyst.id == 0
    assert main_catalyst.name == 'tt_main_catalyst'
    assert main_catalyst.base is None

    t1 = SimpleLiquid(name="Ess1")
    assert t1.id == 1
    assert t1.name == "Ess1"


    t2 = SimpleLiquid(name="Ess2")
    assert t2.id == 2
    assert t2.name == "Ess2"

    assert t1.id != t2.id

    # Check ledger lookup
    retrieved = f.ledger.get_tonic_by_name("Ess1")
    assert retrieved == t1


def test_parent_child_binding():
    """Test parent-child relaties en automatische cleanup."""
    f = CoreFormula()
    parent = SimpleLiquid(create_child=True)

    # get the bound child
    child = parent.get_child_essence()

    assert child.base == parent
    assert child in parent.infusions

    # Finish parent -> must also finish child
    parent.finish()

    # both must be 'finished' (id -1 after unregister)
    assert parent.id == -1
    assert child.id == -1



```

## `File: testing\conftest.py`
```python
# conftest.py
import pytest
from TaskTonic import ttLedger


@pytest.fixture(autouse=True)
def reset_ledger():
    """
    Reset de Singleton Ledger voor en na elke test.
    Dit voorkomt dat IDs oplopen en essences uit vorige tests blijven hangen.
    """
    # Setup: Zorg dat we schoon beginnen
    ttLedger._instance = None
    ttLedger._singleton_init_done = False

    yield

    # Teardown: Ruim op na de test
    if ttLedger._instance:
        # Forceer een clear van de interne lijsten indien nodig
        ttLedger._instance.records = []
        ttLedger._instance.tonics = []
        ttLedger._instance.formula = None

    ttLedger._instance = None
    ttLedger._singleton_init_done = False
```

## `File: testing\test_distiller.py`
```python
import pytest
import time
from TaskTonic import ttTonic, ttFormula, ttTimerSingleShot, ttLedger
from TaskTonic.ttTonicStore.ttDistiller import ttDistiller


# ==============================================================================
# FIXTURES
# ==============================================================================

@pytest.fixture(autouse=True)
def reset_ledger():
    """Zorgt voor een schone lei voor elke test en wacht op background threads."""
    ttLedger._instance = None
    ttLedger._singleton_init_done = False

    yield

    if ttLedger._instance:
        for t in ttLedger._instance.tonics:
            if t and hasattr(t, 'sparkling') and t.id > 0:
                start_t = time.time()
                while t.sparkling and time.time() - start_t < 1.0:
                    time.sleep(0.01)

        ttLedger._instance.records = []
        ttLedger._instance.tonics = []
        ttLedger._instance.formula = None

    ttLedger._instance = None
    ttLedger._singleton_init_done = False


# ==============================================================================
# TONICS VOOR TESTS
# ==============================================================================

class DUT(ttTonic):
    def __init__(self, catalyst=None, **kwargs):
        super().__init__(catalyst=catalyst, **kwargs)
        self.tm = None
        self.cycle_count = 0  # Toegevoegd voor de stop_on_probe test

    def ttse__on_start(self):
        self.to_state('init')

    def ttse_init__on_enter(self):
        self.to_state('paused')

    def ttsc_paused__start_timer(self, delay=2.0):
        # Start een timer, variabel gemaakt voor de OR-logica test
        self.tm = ttTimerSingleShot(seconds=delay)
        self.to_state('wait_on_timer')

    def ttse_wait_on_timer__on_timer(self, info):
        # Wordt aangeroepen als de timer afloopt
        self.cycle_count += 1
        self.to_state('finished_cycle')

    def ttse_finished_cycle__on_enter(self):
        pass  # empty state

    def ttsc__dut_finish(self):
        self.ttsc__finish()


class TestRecipe(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/log/to': 'off',  # Geen output tijdens tests
            'tasktonic/log/default': 'stealth',
        }

    def creating_main_catalyst(self):
        # We gebruiken de Distiller in plaats van de standaard Catalyst
        self.distiller = ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        DUT(name="MyDevice")


# ==============================================================================
# TEST 1: BACKWARDS COMPATIBILITY (Legacy Syntax)
# ==============================================================================

def test_dut_flow_with_timer():
    recipe = TestRecipe()
    ledger = recipe.ledger
    distiller = recipe.distiller
    dut = ledger.get_tonic_by_name("MyDevice")

    assert isinstance(distiller, ttDistiller)
    assert dut is not None
    assert set(dut._index_to_state) == {'init', 'paused', 'wait_on_timer', 'finished_cycle'}

    # STAP 1: Oude platte syntax
    status = distiller.sparkle(timeout=1.0, till_state_in=['paused'])
    assert 'state_trigger: [paused]' in status.get('stop_condition', [])
    assert dut.get_current_state_name() == 'paused'

    # STAP 2: Vuur handmatig een commando af
    dut.ttsc__start_timer(delay=2.0)
    status = distiller.sparkle(timeout=1.0, till_state_in=['wait_on_timer'])
    assert dut.get_current_state_name() == 'wait_on_timer'

    # STAP 3: Wacht op de timer via de oude global sparkle_in check
    status = distiller.sparkle(timeout=5.0, till_sparkle_in=['ttse__on_timer'])
    assert 'sparkle_trigger: [ttse__on_timer]' in status.get('stop_condition', [])
    assert dut.get_current_state_name() == 'finished_cycle'

    # Finish
    dut.ttsc__dut_finish()
    status = distiller.sparkle(timeout=0.5)
    print(ledger.sdump())
    print(distiller.stat_print(status))

    assert 'catalyst finished' in status['stop_condition']


    distiller.teardown_test_environment()


# ==============================================================================
# TEST 2: ADVANCED CONTRACTS (Multi-Tonic, AND/OR logic, Probes)
# ==============================================================================

class MultiDeviceRecipe(TestRecipe):
    def creating_starting_tonics(self):
        # We spawnen er nu TWEE om AND/OR logica te testen
        DUT(name="Device_Fast")
        DUT(name="Device_Slow")


def test_advanced_distiller_contracts():
    recipe = MultiDeviceRecipe()
    ledger = recipe.ledger
    distiller = recipe.distiller
    dev_fast = ledger.get_tonic_by_name("Device_Fast")
    dev_slow = ledger.get_tonic_by_name("Device_Slow")

    # --- DEEL 1: De 'AND' Conditie (stop_match_count: 'all') ---
    # We wachten expliciet tot BEIDE devices gepauzeerd zijn
    trace1 = distiller.sparkle(contract={
        'timeout': 2.0,
        'stop_match_count': 'all',
        'tonics': {
            'Device_Fast': {'till_state_in': ['paused']},
            'Device_Slow': {'till_state_in': ['paused']}
        }
    })

    print(distiller.stat_print(trace1))
    print(trace1['contract_details'])


    assert 'contract_met' in trace1['stop_condition']
    assert trace1['contract_details']['match_count'] == 2
    assert trace1['contract_details']['target_count'] == 2
    assert trace1['contract_details']['matched_tonics'] ==  {'Device_Fast': ["state: 'paused'"], 'Device_Slow': ["state: 'paused'"]}

    assert dev_fast.get_current_state_name() == 'paused'
    assert dev_slow.get_current_state_name() == 'paused'

    # --- DEEL 2: De 'OR' Conditie met Probes (stop_match_count: 1) ---
    # We geven ze ongelijke timers
    dev_fast.ttsc__start_timer(delay=0.5)
    dev_slow.ttsc__start_timer(delay=2.5)

    # We vertellen de Distiller te stoppen zodra de ALLEREERSTE Tonic klaar is.
    # We checken dit puur op basis van de interne variabele via 'stop_on_probe'.
    trace2 = distiller.sparkle(contract={
        'timeout': 5.0,
        'stop_match_count': 1,  # Stop als er 1 matcht!
        'tonics': {
            'Device_Fast': {
                'probes': ['cycle_count'],
                'stop_on_probe': {'cycle_count': 1}
            },
            'Device_Slow': {
                'probes': ['cycle_count'],
                'stop_on_probe': {'cycle_count': 1}
            }
        }
    })

    assert 'contract_met' in trace2['stop_condition']
    assert dev_fast.cycle_count == 1
    assert dev_fast.get_current_state_name() == 'finished_cycle'

    # Device_Slow is trager en moet nog steeds wachten
    assert dev_slow.cycle_count == 0
    assert dev_slow.get_current_state_name() == 'wait_on_timer'

    # --- DEEL 3: Wacht op de trage ---
    trace3=distiller.sparkle(contract={
        'timeout': 5.0,
        'stop_match_count': 1,
        'tonics': {
            'Device_Slow': {'till_state_in': ['finished_cycle']}
        }
    })

    assert 'contract_met' in trace3['stop_condition']
    assert dev_slow.cycle_count == 1

    # Cleanup
    dev_fast.ttsc__dut_finish()
    dev_slow.ttsc__dut_finish()
    distiller.teardown_test_environment()
```

## `File: testing\test_store.py`
```python
import pytest
import threading
import time
from typing import List, Tuple, Any

# Adjust the import below to match your actual project structure
# from TaskTonic.ttTonicStore import Store, Item, ttStore
# For this example, assuming they are available in the context:
from TaskTonic.ttTonicStore import ttStore
from TaskTonic.internals.Store import Store, Item


# ======================================================================================================================
# PART 1: Core Data & Structure Tests (Store & Item)
# ======================================================================================================================
class TestStoreCore:
    """
    Tests for the foundational Store and Item classes.
    Focuses on path manipulation, data retrieval, syntax support, and hierarchical navigation.
    """

    @pytest.fixture
    def store(self):
        """
        Fixture to provide a clean Store instance for every test method.
        """
        return Store()

    def test_basic_set_and_get(self, store):
        """
        Test simple key-value setting and retrieval using absolute paths.
        """
        store.set([
            ('config/version', '1.0.0'),
            ('config/debug', True)
        ])

        assert store.get('config/version') == '1.0.0'
        assert store.get('config/debug') is True
        # Test default value for missing key
        assert store.get('config/missing', 'default') == 'default'

    def test_iterable_types_in_set(self, store):
        """
        Test that .set() accepts both lists and tuples (Iterable check).
        This validates the fix for the PyCharm warning/static analysis.
        """
        # Case 1: List of tuples (Standard)
        store.set([('a', 1)])
        assert store.get('a') == 1

        # Case 2: Tuple of tuples (The specific requested fix)
        # This ensures ((k,v), (k,v)) is valid runtime syntax
        store.set((
            ('b', 2),
            ('c', 3)
        ))
        assert store.get('b') == 2
        assert store.get('c') == 3

    def test_children_filtering(self, store):
        """
        Test the .children() iterator with and without prefix filtering.
        Verifies that:
        - No argument returns ALL children (lists and properties).
        - prefix='' returns only standard list items (created with '#').
        - prefix='name' returns only specific list items (created with 'name#').
        """
        # Define complex data structure as requested
        data = [
            ('sensors/#', 'temp_sensor_1'),  # Creates index 0 (e.g., sensors/#0)
            ('sensors/./unit', 'C'),
            ('sensors/./val', 25.5),

            ('sensors/#', 'hum_sensor'),  # Creates index 1 (e.g., sensors/#1)
            ('sensors/./unit', '%'),
            ('sensors/./val', 60),

            ('sensors/extra', 33),  # A standard property (not a list item)

            ('sensors/sens#', 'temp_sensor_2'),  # Creates named list index 0 (e.g., sensors/sens#0)
            ('sensors/sens./unit', 'C'),
            ('sensors/sens./val', 25.5),
        ]
        store.set(data)

        # 1. Test .children() WITHOUT arguments -> Should return EVERYTHING (4 items)
        # Expected keys: #0, #1, extra, sens#0
        sensors_node = store.at('sensors')
        all_children = list(sensors_node.children())

        assert len(all_children) == 4

        # Verify that 'extra' is among them
        # We look for the item where the value is 33
        has_extra = any(item.v == 33 for item in all_children)
        assert has_extra is True

        # 2. Test .children(prefix='') -> Should return only standard list items (2 items)
        # Expected: #0 (temp_sensor_1) and #1 (hum_sensor)
        # It should EXCLUDE 'extra' and 'sens#0'
        standard_list_items = list(sensors_node.children(prefix=''))

        assert len(standard_list_items) == 2
        assert standard_list_items[0].v == 'temp_sensor_1'
        assert standard_list_items[1].v == 'hum_sensor'

        # 3. Test .children(prefix='sens') -> Should return only 'sens#' items (1 item)
        # Expected: sens#0 (temp_sensor_2)
        sens_list_items = list(sensors_node.children(prefix='sens'))

        assert len(sens_list_items) == 1
        assert sens_list_items[0].v == 'temp_sensor_2'
        assert sens_list_items[0]['unit'].v == 'C'

    def test_item_navigation_and_value(self, store):
        """
        Test the Item object (cursor) functionality: .v property and navigation via [].
        """
        store.set([('machine/settings/speed', 100)])

        # Get an Item pointer
        speed_item = store.at('machine/settings/speed')

        assert isinstance(speed_item, Item)
        assert speed_item.v == 100

        # Change value via Item
        speed_item.v = 150
        assert store.get('machine/settings/speed') == 150

    def test_item_parent_navigation(self, store):
        """
        Test navigating up the tree using .parent.

        This test covers two scenarios:
        1. Hierarchy where every level has an explicit value.
        2. Hierarchy where intermediate levels are just containers (value is None),
           verified by checking their children.
        """
        # --- Scenario 1: Explicit values at every level ---
        store.set([
            ('grandparent', 100),
            ('grandparent/parent', 200),
            ('grandparent/parent/child', 300)
        ])

        item_child = store.at('grandparent/parent/child')
        item_parent = item_child.parent
        item_gp = item_parent.parent

        # Verify values to ensure .parent returned the correct node
        assert item_child.v == 300
        assert item_parent.v == 200
        assert item_gp.v == 100

        # Verify that root parent is None (or handles gracefully)
        # Assuming 'grandparent' is at root level:
        assert item_gp.parent is None or item_gp.parent.path == ''

        # --- Scenario 2: Container nodes (folders without values) ---
        store.set([
            ('folder/doc_a', 'content_a'),
            ('folder/doc_b', 'content_b')
        ])

        item_doc_a = store.at('folder/doc_a')
        item_folder = item_doc_a.parent

        # The folder itself was never assigned a value, so it should be None
        assert item_folder.v is None

        # However, it acts as a parent container, so we verify via children()
        # We expect 'doc_a' and 'doc_b' to be children of 'folder'
        folder_contents = list(item_folder.children())

        assert len(folder_contents) == 2

        # Extract values from children to verify content
        child_values = [child.v for child in folder_contents]
        assert 'content_a' in child_values
        assert 'content_b' in child_values

    def test_item_list_root(self, store):
        """
        Test .list_root functionality.
        This should find the list item itself, even when deep inside that item's properties.
        """
        store.set([
            ('users/#', 'alice'),
            ('users/./profile/age', 30)
        ])

        # We are deep inside the structure: users -> #0 -> profile -> age
        age_item = store.at('users/#0/profile/age')

        # list_root should return the item at 'users/#0'
        root_item = age_item.list_root

        assert root_item.v == 'alice'

    def test_dict_set_input(self, store):
        """
        Test that .set() also handles standard dictionaries correctly.
        """
        store.set({
            'direct/path': 123,
            'another/path': 'abc'
        })
        assert store.get('direct/path') == 123

    def test_complex_nested_updates(self, store):
        """
        Test updating an existing structure without wiping siblings.
        """
        # Initial setup
        store.set([
            ('grp/a', 1),
            ('grp/b', 2)
        ])

        # Update only 'a'
        store.set([('grp/a', 99)])

        assert store.get('grp/a') == 99
        assert store.get('grp/b') == 2  # Should still exist


# ======================================================================================================================
# PART 2: Advanced ttStore Features (Events, Locking, Concurrency)
# ======================================================================================================================

class MockStore(ttStore):
    """
    Minimal subclass of ttStore to test service functionalities in isolation.
    """
    _tt_is_service = "mock_store"

class TestTTStoreFeatures:
    """
    Tests for ttStore specific features: Subscriptions, Event Callbacks, and Thread Safety.
    """

    @pytest.fixture
    def store(self):
        # return MockStore()
        return Store()

    def test_subscribe_and_callback(self, store):
        """
        Test if subscribers receive the correct updates.
        """
        received_updates = []

        def on_update(updates):
            # updates is expected to be a list of tuples: (path, new, old, source)
            received_updates.extend(updates)

        # Subscribe to the 'sensors' path
        store.subscribe('sensors', on_update, recursive=True)

        # Perform a set action inside a group
        with store.group():
            store.set([
                ('sensors/temp', 20),
                ('other/param', 5)  # Should NOT trigger the callback
            ])

        # Assertions
        # 1. We expect only 1 update (for sensors/temp), not for other/param
        assert len(received_updates) == 1

        path, new_val, old_val, source = received_updates[0]
        assert path == 'sensors/temp'
        assert new_val == 20

    def test_wildcard_subscription(self, store):
        """
        Test if subscribing to a parent path catches changes in children.
        """
        updates_received = 0

        def callback(updates):
            nonlocal updates_received
            updates_received += len(updates)

        store.subscribe('config', callback, recursive=True)

        with store.group():
            store.set([
                ('config/a', 1),
                ('config/nested/b', 2),  # Should also trigger 'config' (no recursive set)
                ('config/nested', 3),
                ('outside', 4)
            ])

        assert updates_received == 3

    def test_multithreading_locking_integrity(self, store):
        """
        STRESS TEST: Thread Safety.

        Scenario: 10 threads running simultaneously.
        Each thread appends 100 items to the SAME list in the store ('logs/#').

        Expected Result: The list 'logs' must contain exactly 1000 items.
        Failure Mode: Race conditions cause items to be overwritten or RuntimeErrors.
        """
        num_threads = 10
        items_per_thread = 100
        total_expected = num_threads * items_per_thread

        def worker(thread_id):
            for i in range(items_per_thread):
                # Using '#' syntax forces a read-modify-write operation (get len, add item).
                # This requires robust locking inside the Store implementation.
                store.set([
                    ('logs/#', f"t{thread_id}-{i}"),
                    ('logs/./val', i)
                ])
                # Tiny sleep to encourage context switching to provoke race conditions
                time.sleep(0.0001)

        threads = []
        for i in range(num_threads):
            t = threading.Thread(target=worker, args=(i,))
            threads.append(t)

        for t in threads:
            t.start()

        for t in threads:
            t.join()

        # Check results
        # We cannot use store.get('logs') as it returns None for containers.
        # Instead, we use .children() to count the created items.
        logs_container = store.at('logs')
        all_logs = list(logs_container.children())

        assert len(all_logs) == total_expected, \
            f"Race condition detected! Expected {total_expected} items, found {len(all_logs)}."

        # Optional: Verify data integrity of the last item
        # This confirms that the values were stored correctly associated with the list items
        last_item = all_logs[-1]
        assert 't' in str(last_item.v)
        assert isinstance(last_item['val'].v, int)

    def test_read_write_concurrency(self, store):
        """
        Test stability when one thread reads continuously while another writes continuously.
        Ensures no RuntimeError (dictionary changed size during iteration) occurs.
        """
        stop_event = threading.Event()

        def writer():
            idx = 0
            while not stop_event.is_set():
                store.set([('status/heartbeat', idx)])
                idx += 1
                time.sleep(0.001)

        def reader():
            reads = 0
            while not stop_event.is_set():
                val = store.get('status/heartbeat')
                reads += 1
                time.sleep(0.001)
            return reads

        w_thread = threading.Thread(target=writer)
        r_thread = threading.Thread(target=reader)

        w_thread.start()
        r_thread.start()

        # Let them run concurrently for 1 second
        time.sleep(1)

        stop_event.set()
        w_thread.join()
        r_thread.join()

        # If we reached here without an exception, the test passed.
        assert store.get('status/heartbeat') > 0


class TestStoreNewFeatures:
    """
    Tests for the newly added advanced subscription features:
    - MQTT-style wildcards (* and **)
    - Atomic Snapshots (extract)
    - Self-reference in Snapshots (.)
    - Immediate Initialization (trigger_now)
    - Subscribing via Items
    """

    @pytest.fixture
    def store(self):
        return Store()

    def test_wildcard_single_level(self, store):
        """
        Test the single-level wildcard (*).
        It should match exactly one path segment.
        """
        events = []

        def callback(e):
            events.extend(e)

        # Subscribe to any view under ui/
        store.subscribe("ui/*/view", callback)

        with store.group():
            store.set("ui/dashboard/view", "active")  # Should match
            store.set("ui/settings/view", "hidden")  # Should match
            store.set("ui/dashboard/other", 123)  # Should NOT match (wrong suffix)
            store.set("backend/dashboard/view", 1)  # Should NOT match (wrong prefix)

        assert len(events) == 2

        paths = [e[0] for e in events]
        assert "ui/dashboard/view" in paths
        assert "ui/settings/view" in paths

    def test_wildcard_recursive_level(self, store):
        """
        Test the recursive wildcard (**).
        It should match across multiple path segments.
        """
        events = []

        def callback(e):
            events.extend(e)

        store.subscribe("system/**/status", callback)

        with store.group():
            # Should match (one level deep)
            store.set("system/network/status", "ok")
            # Should match (two levels deep)
            store.set("system/cpu/core_1/status", "high")
            # Should NOT match (doesn't end with status)
            store.set("system/cpu/core_1/usage", 99)

        assert len(events) == 2

        paths = [e[0] for e in events]
        assert "system/network/status" in paths
        assert "system/cpu/core_1/status" in paths

    def test_atomic_snapshots_with_extract_and_self(self, store):
        """
        Test extracting specific fields into a flat dictionary,
        including the self-reference (.).
        """
        events = []

        def callback(e):
            events.extend(e)

        # Initial state setup
        store.set([
            ("sensor/temp", 25.0),
            ("sensor/temp/unit", "Celsius"),
            ("sensor/temp/battery", 80)
        ])

        # Subscribe to the temp sensor, but only extract the value itself and the unit
        # We explicitly exclude battery by not listing it
        store.subscribe(
            "sensor/temp",
            callback,
            extract=[".", "unit"],
            recursive=False
        )

        # Trigger a change on the base path
        store.set("sensor/temp", 26.5)

        assert len(events) == 1

        path, snapshot, old_val, source = events[0]
        assert path == "sensor/temp"

        # Verify the snapshot dictionary
        assert isinstance(snapshot, dict)
        assert snapshot["."] == 26.5
        assert snapshot["unit"] == "Celsius"

        # Verify unrequested fields are not in the snapshot
        assert "battery" not in snapshot

    def test_trigger_now(self, store):
        """
        Test if trigger_now=True immediately fires the callback with the current state.
        """
        events = []

        def callback(e):
            events.extend(e)

        store.set("app/ready", True)

        # Subscribe with trigger_now, it should fire immediately during the function call
        store.subscribe("app/ready", callback, trigger_now=True)

        assert len(events) == 1

        path, val, old_val, source = events[0]
        assert path == "app/ready"
        assert val is True
        assert old_val is None
        assert source == "init"

    def test_trigger_now_with_extract(self, store):
        """
        Test if trigger_now=True works correctly in combination with extract snapshots.
        """
        events = []

        def callback(e):
            events.extend(e)

        store.set([
            ("ui/button", "submit"),
            ("ui/button/color", "blue")
        ])

        # This should immediately return a snapshot of the current state
        store.subscribe("ui/button", callback, extract=[".", "color"], trigger_now=True)

        assert len(events) == 1

        path, snapshot, old_val, source = events[0]
        assert path == "ui/button"
        assert snapshot["."] == "submit"
        assert snapshot["color"] == "blue"

    def test_item_subscribe(self, store):
        """
        Test if subscribing directly via an Item object works identically
        to calling subscribe on the store.
        """
        events = []

        def callback(e):
            events.extend(e)

        # Get the cursor
        btn_item = store.at("ui/dialog/btn_ok")

        # Subscribe via the item
        btn_item.subscribe(callback)

        # Trigger an update using the item's .v setter
        btn_item.v = "clicked"

        assert len(events) == 1
        assert events[0][0] == "ui/dialog/btn_ok"
        assert events[0][1] == "clicked"

    def test_wildcard_combined_with_snapshot(self, store):
        """
        Test combining single-level wildcards (*) with atomic snapshots (extract).
        Scenario: A list of UI parameters where modifying any ID triggers a snapshot
        of that specific ID's properties (color and active state).
        """
        events = []

        def callback(e):
            events.extend(e)

        # 1. Initial setup: Two UI buttons with their own state
        store.set([
            ("ui/items/btn_save/color", "blue"),
            ("ui/items/btn_save/active", True),
            ("ui/items/btn_cancel/color", "red"),
            ("ui/items/btn_cancel/active", False)
        ])

        # 2. Subscribe to ANY item under ui/items/
        # We want to extract 'color' and 'active' relative to the matched item.
        store.subscribe(
            "ui/items/*",
            callback,
            extract=["color", "active"],
            recursive=True
        )

        # 3. Action: Modify the color of btn_cancel
        store.set("ui/items/btn_cancel/color", "grey")

        # 4. Assertions for the first action
        assert len(events) == 1

        path, snapshot, old_val, source = events[0]

        # It should trigger exactly on the modified item's root path
        assert path == "ui/items/btn_cancel"

        # The snapshot must contain the new color, AND the unchanged active state
        assert isinstance(snapshot, dict)
        assert snapshot["color"] == "grey"
        assert snapshot["active"] is False

        # 5. Action: Modify the other button
        events.clear()
        store.set("ui/items/btn_save/active", False)

        # 6. Assertions for the second action
        assert len(events) == 1
        assert events[0][0] == "ui/items/btn_save"
        assert events[0][1]["color"] == "blue"  # Fetched the unchanged color
        assert events[0][1]["active"] is False  # The newly set active state

    def test_trigger_now_basic_value(self, store):
        """
        Test of trigger_now direct de huidige state afvuurt als een 'init' event.
        """
        events = []

        def callback(e):
            events.extend(e)

        # Zet een initiële waarde in de store
        store.set("system/status", "online")

        # Abonneer met trigger_now=True
        store.subscribe("system/status", callback, trigger_now=True)

        # De callback moet onmiddellijk afgevuurd zijn, zonder dat er een nieuwe set() is gedaan
        assert len(events) == 1

        path, val, old_val, source = events[0]
        assert path == "system/status"
        assert val == "online"
        assert old_val is None  # Bij een init is er conceptueel geen old_val
        assert source == "init"  # Dit bewijst dat het door de trigger_now logica komt

    def test_trigger_now_empty_path(self, store):
        """
        Test of trigger_now netjes omgaat met paden waar nog geen data in zit.
        """
        events = []

        def callback(e):
            events.extend(e)

        # Abonneer op een pad dat nog niet bestaat
        store.subscribe("ghost/path", callback, trigger_now=True)

        assert len(events) == 1

        path, val, old_val, source = events[0]
        assert path == "ghost/path"
        assert val is None  # Moet veilig None teruggeven
        assert source == "init"

    def test_trigger_now_with_extract_snapshot(self, store):
        """
        Test of trigger_now correct een atomische snapshot (dictionary) opbouwt
        als dit gecombineerd wordt met de extract parameter.
        """
        events = []

        def callback(e):
            events.extend(e)

        # Zet een complexe structuur op
        store.set([
            ("ui/widget_1", "active"),
            ("ui/widget_1/color", "blue"),
            ("ui/widget_1/size", 100),
            ("ui/widget_1/hidden", False)
        ])

        # Abonneer met zowel trigger_now als extract
        store.subscribe(
            "ui/widget_1",
            callback,
            extract=[".", "color", "size"],
            trigger_now=True
        )

        assert len(events) == 1

        path, snapshot, old_val, source = events[0]

        assert path == "ui/widget_1"
        assert source == "init"

        # Verifieer dat de snapshot een correct opgebouwde dictionary is
        assert isinstance(snapshot, dict)
        assert snapshot["."] == "active"
        assert snapshot["color"] == "blue"
        assert snapshot["size"] == 100

        # Het veld 'hidden' mag niet in de snapshot zitten, want het zat niet in de extract lijst
        assert "hidden" not in snapshot

    def test_trigger_now_with_wildcard_and_snapshot(self, store):
        """
        Test if trigger_now correctly fetches a list of items using a wildcard,
        builds snapshots for ALL existing matches, and returns them in one initial batch.
        Crucial for initial UI rendering of lists.
        """
        events = []

        def callback(e):
            events.extend(e)

        # 1. Pre-fill the store with multiple items
        store.set([
            ("ui/list/item_1/color", "red"),
            ("ui/list/item_1/active", True),
            ("ui/list/item_2/color", "blue"),
            ("ui/list/item_2/active", False),
            ("ui/other_stuff/color", "green")  # Should be ignored
        ])

        # 2. Subscribe with trigger_now, wildcard, AND extract
        store.subscribe(
            "ui/list/*",
            callback,
            extract=["color", "active"],
            recursive=True,
            trigger_now=True
        )

        # 3. Assertions
        assert len(events) == 2

        # Extract paths and snapshots for easy checking
        results = {e[0]: e[1] for e in events}

        assert "ui/list/item_1" in results
        assert "ui/list/item_2" in results

        assert results["ui/list/item_1"]["color"] == "red"
        assert results["ui/list/item_1"]["active"] is True

        assert results["ui/list/item_2"]["color"] == "blue"
        assert results["ui/list/item_2"]["active"] is False

    def test_unsubscribe_by_instance(self, store):
        """Test if unsubscribing via an instance (owner) removes all linked callbacks."""

        class MockWidget:
            def __init__(self):
                self.count = 0

            def on_change(self, events):
                self.count += 1

        widget = MockWidget()
        # Automatically detects 'widget' as owner because on_change is a bound method
        store.subscribe("ui/theme", widget.on_change)

        # Update 1: Should trigger
        store.set("ui/theme", "dark")
        assert widget.count == 1

        # Unsubscribe using the instance
        store.unsubscribe(widget)

        # Update 2: Should NOT trigger
        store.set("ui/theme", "light")
        assert widget.count == 1

    def test_unsubscribe_lambda_with_owner(self, store):
        """Test if a lambda linked to an owner is correctly removed."""
        results = []

        class Owner: pass

        my_owner = Owner()

        # Subscribe a lambda and manually link it to my_owner
        store.subscribe("data/val", lambda e: results.append(e), owner=my_owner)

        # Update 1: Should trigger
        store.set("data/val", 100)
        assert len(results) == 1

        # Unsubscribe the owner
        store.unsubscribe(my_owner)

        # Update 2: Should NOT trigger
        store.set("data/val", 200)
        assert len(results) == 1

    def test_unsubscribe_by_callback_function(self, store):
        """Test if unsubscribing via the function itself works."""
        self.call_count = 0

        def my_callback(events):
            self.call_count += 1

        store.subscribe("system/status", my_callback)

        store.set("system/status", "online")
        assert self.call_count == 1

        # Unsubscribe using the function reference
        store.unsubscribe(my_callback)

        store.set("system/status", "offline")
        assert self.call_count == 1

    def test_item_unsubscribe_all_on_path(self, store):
        """Test if item.unsubscribe() without args clears the entire path."""
        count_a = 0
        count_b = 0

        def cb_a(e): nonlocal count_a; count_a += 1

        def cb_b(e): nonlocal count_b; count_b += 1

        item = store.at("ui/sidebar")
        item.subscribe(cb_a, owner=self) # use owner, because internal function, no class method
        item.subscribe(cb_b, owner=self)

        item.v = "open"
        assert count_a == 1
        assert count_b == 1

        # Remove ALL listeners for this path
        item.unsubscribe(self)

        item.v = "closed"
        assert count_a == 1
        assert count_b == 1


# ======================================================================================================================
# PART 3: Proxy Nodes (StoreLink) & Batch Iteration (set_each)
# ======================================================================================================================

class TestStoreLinkAndSetEach:
    """
    Tests for the StoreLink proxy pattern (aliasing) via the .link_to() method
    and the set_each batching method.
    """

    @pytest.fixture
    def store(self):
        """Fixture to provide a clean Store instance for every test method."""
        return Store()

    def test_storelink_passive_read_write(self, store):
        """
        Test if a passive link (bubble_events=False) correctly redirects basic reads
        and writes to the canonical target path.
        """
        # 1. Setup canonical data
        store.set("devices/lamp_1", {"state": "off", "brightness": 0})

        # 2. Create a passive link via Item method
        store.at("house/living/main_light").link_to("devices/lamp_1", bubble_events=False)

        # 3. Test reading via alias
        alias_item = store.at("house/living/main_light")
        assert alias_item.v["state"] == "off"

        # 4. Test writing via alias
        alias_item.set("brightness", 100)

        # 5. Verify the canonical path was updated
        assert store.get("devices/lamp_1/brightness") == 100

    def test_storelink_deep_path_resolution(self, store):
        """
        Test if the Store correctly resolves paths segment by segment when
        writing to or reading from a sub-property of a link.
        """
        store.set("devices/thermostat_1/temperature", 21.5)

        store.at("rooms/kitchen/climate").link_to("devices/thermostat_1", bubble_events=False)

        # Access deep property through the link
        deep_item = store.at("rooms/kitchen/climate/temperature")
        assert deep_item.v == 21.5

        # Modify deep property through the link
        deep_item.v = 22.0

        # Verify the physical device was updated
        assert store.get("devices/thermostat_1/temperature") == 22.0

    def test_storelink_active_event_bubbling(self, store):
        """
        Test if an active link (bubble_events=True) intercepts changes from the canonical path
        and injects an event into its own alias path so subscribers are notified.
        """
        events = []

        def callback(e):
            events.extend(e)

        store.set("devices/sensor_1/motion", False)

        store.at("security/zones/front_door").link_to("devices/sensor_1", bubble_events=True)

        # Subscribe to the alias path sub-property
        store.subscribe("security/zones/front_door/motion", callback)

        # Change the canonical path
        store.set("devices/sensor_1/motion", True)

        # The active link should have injected an event for the alias
        assert len(events) == 1
        path, new_val, old_val, source = events[0]
        assert path == "security/zones/front_door/motion"
        assert new_val is True

    def test_storelink_cascading_delete(self, store):
        """
        Test if deleting a canonical item automatically destroys the link
        and propagates a 'None' event to alias subscribers.
        """
        events = []

        def callback(e):
            events.extend(e)

        store.set("system/users/u1", {"name": "Alice"})

        store.at("ui/current_user").link_to("system/users/u1", bubble_events=True)
        store.subscribe("ui/current_user", callback)

        # Remove canonical item
        store.remove_item("system/users/u1")

        # Link should be destroyed and None propagated to alias
        assert store.get("ui/current_user") is None

        # Check the events. One should be the removal of the alias.
        removal_events = [e for e in events if e[0] == "ui/current_user" and e[1] is None]
        assert len(removal_events) == 1

    def test_storelink_circular_prevention(self, store):
        """
        Test if the deep path resolution catches circular links and raises
        a ValueError to prevent infinite recursion/loops.
        """
        store.at("folder_a").link_to("folder_b")
        store.at("folder_b").link_to("folder_a")

        with pytest.raises(ValueError) as excinfo:
            store.get("folder_a/prop")

        assert "Circular StoreLink detected" in str(excinfo.value)

    def test_storelink_dump_format(self, store):
        """
        Test if links are serialized correctly during a store dump,
        allowing them to be restored later.
        """
        store.set("devices/dummy", 123)
        store.at("alias/dummy").link_to("devices/dummy", bubble_events=True)

        dump_data = dict(store.dump())

        assert dump_data["devices/dummy"] == 123

        alias_dump = dump_data["alias/dummy"]
        assert isinstance(alias_dump, dict)
        assert alias_dump["$link"] == "devices/dummy"
        assert alias_dump["bubble_events"] is True

    def test_item_set_each_with_prefix(self, store):
        """
        Test the set_each method with a prefix filter.
        It should update matching children and ignore others.
        """
        store.set([
            ("room/lamp#0/brightness", 0),
            ("room/lamp#1/brightness", 0),
            ("room/fan#0/speed", 0)
        ])

        room = store.at("room")

        # Use set_each with a prefix to target only lamps
        room.set_each("brightness", 100, prefix="lamp")

        assert store.get("room/lamp#0/brightness") == 100
        assert store.get("room/lamp#1/brightness") == 100

        # Fan should remain unaffected and not have a brightness property
        assert store.get("room/fan#0/speed") == 0
        assert store.get("room/fan#0/brightness") is None

    def test_item_set_each_without_prefix(self, store):
        """
        Test the set_each method without a prefix filter.
        It should update all immediate children.
        """
        store.set([
            ("ui/widgets/#/disabled", False),
            ("ui/widgets/#/disabled", False),
            ("ui/widgets/#/disabled", False)
        ])

        assert store.get("ui/widgets/#0/disabled") is False
        assert store.get("ui/widgets/#1/disabled") is False
        assert store.get("ui/widgets/#2/disabled") is False

        widgets = store.at("ui/widgets")

        # Apply to all children
        widgets.set_each("disabled", True)

        assert store.get("ui/widgets/#0/disabled") is True
        assert store.get("ui/widgets/#1/disabled") is True
        assert store.get("ui/widgets/#2/disabled") is True

    def test_set_each_through_storelink(self, store):
        """
        Complex scenario: Test if set_each works correctly when the children
        it iterates over are actually links pointing elsewhere.
        """
        store.set("devices/l1/power", "off")
        store.set("devices/l2/power", "off")

        store.at("house/lamps/l1").link_to("devices/l1")
        store.at("house/lamps/l2").link_to("devices/l2")

        # Perform set_each on the alias folder
        store.at("house/lamps").set_each("power", "on")

        # Check if canonical devices were updated via deep resolution
        assert store.get("devices/l1/power") == "on"
        assert store.get("devices/l2/power") == "on"


# ======================================================================================================================
# PART 4: Event Routing Scenarios
# ======================================================================================================================

class TestEventRoutingScenarios:

    @pytest.fixture
    def store(self):
        return Store()

    def test_event_routing_passive_link(self, store):
        """
        Scenario 1: Passive Link (bubble_events=False)
        Proves that a physical change ONLY bubbles up the physical tree,
        and leaves the alias tree completely silent (no event storms).
        """
        store.set("devices/l1/power", "off")
        store.at("house/lamps/l1").link_to("devices/l1", bubble_events=False)

        device_events = []
        house_events = []

        store.subscribe("devices", lambda e: device_events.extend(e), recursive=True, owner=self)
        store.subscribe("house/lamps", lambda e: house_events.extend(e), recursive=True, owner=self)

        store.set("devices/l1/power", "on")

        assert len(device_events) == 1, "The physical tree should receive the event."
        assert device_events[0][0] == "devices/l1/power"

        assert len(house_events) == 0, "A passive link should NOT bubble events to its alias tree."

    def test_event_routing_active_link(self, store):
        """
        Scenario 2: Active Link (bubble_events=True)
        Proves that a physical change bubbles up the physical tree,
        AND is actively injected into the alias tree so context-listeners are notified.
        """
        store.set("devices/motion_1/detected", False)
        store.at("house/living/motion").link_to("devices/motion_1", bubble_events=True)

        device_events = []
        house_events = []

        store.subscribe("devices", lambda e: device_events.extend(e), recursive=True, owner=self)
        store.subscribe("house/living", lambda e: house_events.extend(e), recursive=True, owner=self)

        store.set("devices/motion_1/detected", True)

        assert len(device_events) == 1, "The physical tree should receive the event."
        assert device_events[0][0] == "devices/motion_1/detected"

        assert len(house_events) == 1, "An active link MUST bubble events to its alias tree."
        assert house_events[0][0] == "house/living/motion/detected"
        assert house_events[0][1] is True

    def test_wildcard_combined_with_active_storelink(self, store):
        """
        Scenario 3: Wildcards over Active Links
        Proves that a wildcard subscription on an alias folder correctly catches
        injected events from multiple active StoreLinks inside that folder.
        """
        # 1. Setup physical devices
        store["devices/sw_1/state"] = "off"
        store["devices/sw_2/state"] = "off"
        store["devices/sensor/temp"] = 20   # Unrelated device

        # 2. Setup the functional room layout with active links
        # We explicitly want to hear about changes to these switches in this room
        store.at("house/living/switches/main").link_to("devices/sw_1", bubble_events=True)
        store.at("house/living/switches/reading").link_to("devices/sw_2", bubble_events=True)

        events_caught = []

        def callback(e):
            events_caught.extend(e)

        # 3. Subscribe to ALL switches in the living room
        # Using recursive=True so we also catch the '/state' sub-property
        store.subscribe("house/living/switches/*", callback, recursive=True, owner=self)

        # 4. Trigger changes on the physical devices
        store.set("devices/sw_1/state", "on")
        store.set("devices/sensor/temp", 21)  # Should NOT trigger the wildcard
        store.set("devices/sw_2/state", "on")

        # 5. Assertions
        # We expect exactly 2 events (the two switches). The temp sensor is ignored.
        assert len(events_caught) == 2, "Wildcard should have caught exactly 2 injected alias events."

        # Verify the paths were correctly translated to the alias paths
        paths_caught = [e[0] for e in events_caught]
        assert "house/living/switches/main/state" in paths_caught
        assert "house/living/switches/reading/state" in paths_caught

        # Verify the values
        assert events_caught[0][1] == "on"
        assert events_caught[1][1] == "on"
```

## `File: testing\test_ttTonic.py`
```python
import pytest
import threading
from TaskTonic import ttTonic, ttFormula
from TaskTonic.ttTonicStore import ttDistiller, ttDistillerFormula


# --- Definition of a child Tonic to test infusions ---
class MockInfusion(ttTonic):
    def __init__(self):
        super().__init__()
        self.is_running = False
        self.is_finished = False

    def ttse__on_start(self):
        self.is_running = True
        self.is_finished = False

    def ttse__on_finished(self):
        self.is_running = False
        self.is_finished = True


# --- Definition of the Device Under Test (DUT) ---
class StateMachineTestTonic(ttTonic):
    def __init__(self, name=None, log_mode=None, catalyst=None):
        super().__init__(name, log_mode, catalyst)
        self.action_log = []
        self.received_list_id = None
        self.child = None

    # --- TEST INTERFACE --------------------------------------------------------
    def ttsc__reenter_current_state(self):
        self.reenter_current_state()
    def ttsc__start_up_infusion(self):
        self.child = MockInfusion()
    # ---------------------------------------------------------------------------

    def ttse__on_start(self):
        self.action_log.append("on_start")
        self.to_state('idle')

    def ttse__on_finished(self):
        self.action_log.append("on_finished")

    def ttsc__test_state(self, state):
        self.to_state(state)

    # --- State Machine Handlers ---
    def ttse_idle__on_enter(self):
        self.action_log.append("enter_idle")

    def ttse_idle__on_exit(self):
        self.action_log.append("exit_idle")

    def ttse_active__on_enter(self):
        self.action_log.append("enter_active")

    def ttse_active__on_exit(self):
        self.action_log.append("exit_active")

    # --- Sparkles with Parameters ---
    def ttsc__receive_data(self, data_list, data_dict):
        self.action_log.append("receive_data")
        self.received_list_id = id(data_list)

    # --- State-bound Sparkles ---
    def ttsc_active__process_task(self):
        self.action_log.append("process_active")

    def ttsc__process_task(self):
        self.action_log.append("process_default")

    def ttsc__dut_finish(self):
        self.ttsc__finish()


# --- Definition of the Test Formula ---
class TestRecipe(ttDistillerFormula):
    def creating_formula(self):
        return {
            'tasktonic/log/to': 'off',
            'tasktonic/log/default': 'full',
        }

    def creating_starting_tonics(self):
        StateMachineTestTonic(name="TestDevice")


# --- Pytest Fixtures ---
@pytest.fixture
def setup_distiller():
    """Fixture to set up and tear down the Distiller and DUT for each test."""
    recipe = TestRecipe()
    ledger = recipe.ledger
    distiller = ledger.get_tonic_by_name('tt_main_catalyst')
    dut = ledger.get_tonic_by_name("TestDevice")

    yield distiller, dut

    # Teardown
    distiller.teardown_test_environment()


# --- Test Cases ---
def test_thread_safety_and_parameter_copying(setup_distiller):
    distiller, dut = setup_distiller

    # Wait for the device to reach the idle state
    distiller.sparkle(timeout=1.0, till_state_in=['idle'])
    assert "enter_idle" in dut.action_log

    original_list = [9, 8, 7]
    original_dict = {"status": "testing"}
    original_list_id = id(original_list)

    # Simulate an external event coming from a different thread (e.g. UI or Network)
    def background_worker():
        dut.ttsc__receive_data(original_list, original_dict)

    thread = threading.Thread(target=background_worker)
    thread.start()
    thread.join()

    # Wait for the catalyst to process the specific sparkle
    distiller.sparkle(timeout=1.0, till_sparkle_in=['ttsc__receive_data'])

    assert "receive_data" in dut.action_log

    if dut.received_list_id == original_list_id:
        pytest.fail("Mutable parameters were not copied across threads!")


def test_state_machine_transitions(setup_distiller):
    distiller, dut = setup_distiller

    # INIT
    status = distiller.sparkle(timeout=1.0, till_state_in=['idle'])
    assert 'state_trigger: [idle]' in status.get('stop_condition', [])
    dut.action_log.clear()


    # STAP 1: Normal transition to 'active'
    dut.ttsc__to_state('active')
    status = distiller.sparkle(timeout=1.0, till_state_in=['active'])

    assert 'state_trigger: [active]' in status.get('stop_condition', [])
    assert "exit_idle" in dut.action_log
    assert "enter_active" in dut.action_log

    dut.action_log.clear()

    # STAP 2: Idempotent transition (should do nothing)
    dut.ttsc__to_state('active')
    distiller.sparkle(timeout=0.2)  # Process queue, no trigger expected

    assert "exit_active" not in dut.action_log
    assert "enter_active" not in dut.action_log

    # STAP 3: Forced re-entry of the current state
    dut.ttsc__reenter_current_state()
    # Or explicitly: dut.to_state('active', force_reenter=True)
    distiller.sparkle(timeout=0.2)

    assert "exit_active" in dut.action_log
    assert "enter_active" in dut.action_log


def test_state_bound_sparkles(setup_distiller):
    distiller, dut = setup_distiller

    distiller.sparkle(timeout=1.0, till_state_in=['idle'])

    # Calling process_task in 'idle' should hit the default handler
    dut.ttsc__process_task()
    distiller.sparkle(timeout=0.5)

    assert "process_default" in dut.action_log
    assert "process_active" not in dut.action_log

    dut.action_log.clear()

    # Move to 'active' state
    dut.ttsc__to_state('active')
    distiller.sparkle(timeout=1.0, till_state_in=['active'])

    # Calling process_task in 'active' should hit the state-bound handler
    dut.ttsc__process_task()
    distiller.sparkle(timeout=0.5, till_sparkle_in=['ttsc_active__process_task'])

    assert "process_active" in dut.action_log
    assert "process_default" not in dut.action_log


def test_cleanup_infusions_on_finish(setup_distiller):
    distiller, dut = setup_distiller
    distiller.md_create('test_cleanup_infusions_on_finish')
    distiller.md_add_ledger()

    dut.ttsc__start_up_infusion()
    trace = distiller.sparkle(contract={
        'timeout': 0.5,
        'tonics': {
            '02.MockInfusion':{
                'probes': ['is_running', 'is_finished'],
                'stop_on_probe': {'is_running': True}
            },
        },
    })

    assert 'contract_met' in trace['stop_condition']
    distiller.md_add_mermaid_flow(trace)
    distiller.md_add_ledger()

    child_tonic = distiller.ledger.get_tonic_by_name('02.MockInfusion')
    assert child_tonic is not None

    if not child_tonic.is_running:
        pytest.fail("Child infusion did not start.")

    # Finish the parent DUT
    dut.ttsc__dut_finish()

    # Wait until the catalyst runs out of things to do or the DUT finishes
    trace = distiller.sparkle(contract={
        'timeout': 0.5,
        'tonics': {
            '02.MockInfusion': {
                'probes': ['is_running', 'is_finished'],
            },
        },
    })

    distiller.md_add_mermaid_flow(trace)
    distiller.md_add_ledger()

    print(distiller.md_get_output())

    if not child_tonic.is_finished:
        pytest.fail("Child infusion was not finished when the parent finished.")


```

## `File: testing\test_ttNetworking_ttSelectorService.py`
```python
import socket
from TaskTonic import ttTonic, ttFormula
from TaskTonic.ttTonicStore import ttDistiller
from TaskTonic.ttTonicStore.ttNetworking import SelectorService


class DummySocketTonic(ttTonic):
    """
    A simple Tonic to test if the SelectorService can register sockets
    without crashing or causing infinite loops.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.dummy_sock = None
        self.selector = None

    def _tt_post_init_action(self):
        from TaskTonic import ttLedger
        ledger = ttLedger()

        self.selector = ledger.get_service_by_name('selector_handling_service')
        if not self.selector:
            self.selector = SelectorService()

        super()._tt_post_init_action()

    def ttse__on_start(self):
        self.dummy_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.dummy_sock.setblocking(False)

        self.selector.register(
            sock=self.dummy_sock,
            context=self,
            rd_sparkle=self.ttse__on_dummy_data,
            wr_sparkle=self.ttse__on_dummy_data
        )


    def ttse__on_dummy_data(self, data=None):
        pass

    def ttse__on_finished(self):
        if self.dummy_sock and self.selector:
            self.selector.unregister(sock=self.dummy_sock)
            self.dummy_sock.close()


class EngineTestFormula(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
            ('tasktonic/log/default', 'stealth')
        )

    def creating_main_catalyst(self):
        ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        self.dummy = DummySocketTonic(name="DummyTonic")


def test_selector_service_registration():
    """
    Validates that the base OS-level engine boots up and accepts socket registrations.
    """
    app = EngineTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    dist.start_sparkling()

    contract = {
        'timeout': 2.0,
        'stop_match_count': 1,
        'tonics': {
            'DummyTonic': {
                'till_sparkle_in': ['ttse__on_start']
            }
        }
    }

    try:
        trace = dist.sparkle(contract=contract)
        assert 'contract_met' in trace['stop_condition']
    finally:
        dist.finish_distiller()

```

## `File: testing\test_ttNetworking_ttTcpSockets.py`
```python
import socket
from TaskTonic import ttTonic, ttFormula
from TaskTonic.ttTonicStore import ttDistiller
from TaskTonic.ttTonicStore.ttNetworking import TcpDictSocketHandler


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('localhost', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class TcpMockServer(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.received_data = []
        self.client_connected = False

    def ttse__on_start(self):
        self.net = TcpDictSocketHandler(as_server=True, host='127.0.0.1', port=self.port)
        self.to_state('waiting')

    def ttse__on_socket_connected(self, addr):
        self.client_connected = True
        self.to_state('connected')

    def ttse__on_socket_data(self, data):
        self.received_data.append(data)
        data['echo'] = True
        self.net.ttsc__send_data(data)


class TcpMockClient(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.received_data = []

    def ttse__on_start(self):
        self.net = TcpDictSocketHandler(as_client=True, host='127.0.0.1', port=self.port)
        self.to_state('connecting')

    def ttse__on_socket_connected(self, addr):
        self.to_state('connected')

    def ttsc_connected__send_test(self, payload):
        self.net.ttsc__send_data(payload)

    def ttse__on_socket_data(self, data):
        self.received_data.append(data)


class TcpTestFormula(ttFormula):
    def __init__(self, port):
        self.port = port
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_main_catalyst(self):
        self.distiller = ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        self.server = TcpMockServer(port=self.port, name="ServerTonic")
        self.client = TcpMockClient(port=self.port, name="ClientTonic")


def test_tcp_socket_flow():
    """Tests the connection, transmission, and teardown of a TCP stream."""
    port = get_free_port()
    app = TcpTestFormula(port)
    dist = app.distiller

    # 1. Wait for connection
    connect_contract = {
        'timeout': 3.0,
        'stop_match_count': 'all',
        'tonics': {
            'ClientTonic': {
                'till_state_in': ['connected']
            },
            'ServerTonic': {
                'probes': ['client_connected'],
                'stop_on_probe': {'client_connected': True}
            }
        }
    }

    dist.sparkle(contract=connect_contract)

    assert app.client.get_current_state_name() == 'connected'
    assert app.server.client_connected is True

    # 2. Send and receive data
    app.client.ttsc_connected__send_test({"msg": "Hello"})

    echo_contract = {
        'timeout': 3.0,
        'stop_match_count': 1,
        'tonics': {
            'ClientTonic': {
                'till_sparkle_in': ['ttse__on_socket_data']
            }
        }
    }

    dist.sparkle(contract=echo_contract)

    assert len(app.server.received_data) == 1
    assert app.server.received_data[0]["msg"] == "Hello"
    assert app.client.received_data[0]["echo"] is True

    dist.teardown_test_environment()

```

## `File: testing\test_ttNetworking_ttUdpSockets.py`
```python
import socket
from TaskTonic import ttTonic, ttFormula
from TaskTonic.ttTonicStore import ttDistiller
from TaskTonic.ttTonicStore.ttNetworking import UdpDictSocketHandler


def get_free_port():
    """Finds a free port to prevent 'Address already in use' errors."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('localhost', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class UdpEchoServer(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.received_data = None

    def ttse__on_start(self):
        self.udp = UdpDictSocketHandler(host='127.0.0.1', port=self.port, as_server=True)

    def ttse__on_udp_data(self, data, addr):
        self.received_data = data
        data['echo'] = True
        self.udp.ttsc__send_data(data, addr)


class UdpPingClient(ttTonic):
    def __init__(self, target_port, **kwargs):
        super().__init__(**kwargs)
        self.target_port = target_port
        self.received_reply = None

    def ttse__on_start(self):
        self.udp = UdpDictSocketHandler(as_server=False)
        self.to_state('sending')

    def ttse_sending__on_enter(self):
        payload = {"action": "ping"}
        self.udp.ttsc__send_data(payload, ('127.0.0.1', self.target_port))

    def ttse__on_udp_data(self, data, addr):
        self.received_reply = data


class UdpTestFormula(ttFormula):
    def __init__(self, port):
        self.port = port
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_main_catalyst(self):
        self.distiller = ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        self.server = UdpEchoServer(port=self.port, name="Server")
        self.client = UdpPingClient(target_port=self.port, name="Client")


def test_udp_ping_pong():
    """Tests if a UDP client can successfully ping a server and receive an echo."""
    port = get_free_port()
    app = UdpTestFormula(port)
    dist = app.distiller

    contract = {
        'timeout': 2.0,
        'stop_match_count': 1,
        'tonics': {
            'Client': {
                'till_sparkle_in': ['ttse__on_udp_data']
            }
        }
    }

    trace = dist.sparkle(contract=contract)

    assert 'contract_met' in trace['stop_condition']
    assert app.server.received_data['action'] == 'ping'
    assert app.client.received_reply['echo'] is True

    dist.teardown_test_environment()

```

## `File: testing\test_ttNetworking_ttHttpSockets.py`
```python
import socket
from TaskTonic import ttTonic, ttFormula
from TaskTonic.ttTonicStore import ttDistiller
from TaskTonic.ttTonicStore.ttNetworking import HttpServerHandler, HttpClientHandler


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(('localhost', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class WebhookServerTonic(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.received_webhook = None

    def ttse__on_start(self):
        self.server = HttpServerHandler(port=self.port)

    def ttse__on_socket_data(self, request_data):
        self.received_webhook = request_data


class WebhookClientTonic(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.received_response = None

    def ttse__on_start(self):
        self.client = HttpClientHandler(host='127.0.0.1', port=self.port)
        # self.to_state('connecting')

    def ttse__on_socket_connected(self, addr):
        # Fire the HTTP GET request as soon as the TCP connection is established
        self.client.ttsc_connected__get(path="/test_webhook")

    def ttse__on_socket_data(self, response_data):
        self.received_response = response_data


class HttpTestFormula(ttFormula):
    def __init__(self, port):
        self.port = port
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_main_catalyst(self):
        self.distiller = ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        self.server = WebhookServerTonic(port=self.port, name="Server")
        self.client = WebhookClientTonic(port=self.port, name="Client")


def test_http_webhook_flow():
    """Tests if the HTTP Server can receive a GET request and send a 200 OK back."""
    port = get_free_port()
    app = HttpTestFormula(port)
    dist = app.distiller

    # Wait until BOTH tonics have received their data
    contract = {
        'timeout': 3.0,
        'stop_match_count': 'all',
        'tonics': {
            # 'Server': {
            #     'till_sparkle_in': ['ttse__on_socket_data']
            # },
            'Client': {
                'till_sparkle_in': ['ttse__on_socket_data']
            }
        }
    }

    trace = dist.sparkle(contract=contract)

    assert 'contract_met' in trace['stop_condition']
    assert app.server.received_webhook['url'] == '/test_webhook'
    assert '200 OK' in app.client.received_response['body']

    dist.teardown_test_environment()

```

## `File: testing\test_ttConnect\test_ttL2HttpParser.py`
```python
# =================================================================================================
# Test 2: L2 Parser Test (test_ttL2HttpParser.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser import ttL2HttpParser


class MockL1Socket(ttTonic):
    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_bytes = bytearray()

    def ttsc__send(self, data):
        self.sent_bytes.extend(data)


class MockL3Protocol(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.received_requests = []
        self.received_ws_data = []
        self.request_count = 0
        self.error_count = 0
        self.ws_data_count = 0

        conn = {
            'role': 'server',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 8080
        }
        self.parser = ttL2HttpParser(connection=conn)

    def ttse__on_l2_http_request(self, method, path, headers, body):
        self.received_requests.append({
            'method': method,
            'path': path,
            'headers': headers,
            'body': body
        })
        self.request_count += 1

    def ttse__on_l2_ws_data(self, data):
        self.received_ws_data.append(data)
        self.ws_data_count += 1

    def ttse__on_connection_lost(self):
        self.error_count += 1


class HttpParserTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.protocol = MockL3Protocol(name="MockL3Protocol")
        self.dut = self.protocol.parser


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_http_parser_flow():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttse__on_socket_data(b"POST /api/test HTTP/1.1\r\nHost: local")

    payload = b"host\r\nContent-Length: 4\r\n\r\nData"
    pipelined_request = b"GET /api/next HTTP/1.1\r\n\r\n"

    app.dut.ttse__on_socket_data(payload + pipelined_request)

    parse_contract = {
        'timeout': 1.0,
        'stop_match_count': 1,
        'tonics': {
            'MockL3Protocol': {
                'probes': ['request_count'],
                'stop_on_probe': {'request_count': 2}
            }
        }
    }

    dist.sparkle(contract=parse_contract)

    assert len(app.protocol.received_requests) == 2
    assert app.protocol.received_requests[0]['body'] == b'Data'

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_ws_masked_frame_parsing():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttsc__upgrade_to_web_socket()

    # Raw WebSocket frame: FIN + Text (0x81), Masked + Length 5 (0x85)
    # Masking key: [0x37, 0xfa, 0x21, 0x3d]
    # Payload for "Hello"
    raw_ws_frame = bytes([
        0x81, 0x85,
        0x37, 0xfa, 0x21, 0x3d,
        0x7f, 0x9f, 0x4d, 0x51, 0x58
    ])

    app.dut.ttse__on_socket_data(raw_ws_frame)

    parse_contract = {
        'timeout': 1.0,
        'stop_match_count': 1,
        'tonics': {
            'MockL3Protocol': {
                'probes': ['ws_data_count'],
                'stop_on_probe': {'ws_data_count': 1}
            }
        }
    }

    dist.sparkle(contract=parse_contract)

    assert len(app.protocol.received_ws_data) > 0
    assert app.protocol.received_ws_data[0] == "Hello"

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_ws_ping_frame():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttsc__upgrade_to_web_socket()

    # Ping frame (Opcode 0x89), Unmasked, Length 4, Payload: "ping"
    raw_ping = bytes([0x89, 0x04, 0x70, 0x69, 0x6e, 0x67])
    app.dut.ttse__on_socket_data(raw_ping)

    # Trigger the framework to process the buffer and generate the Pong
    ping_contract = {
        'timeout': 1.0,
        'tonics': {
            app.dut.socket.name: {
                'till_sparkle_in': ['ttsc__send']
            }
        }
    }

    dist.sparkle(contract=ping_contract)

    # Pong frame expected: Opcode 0x8A, Unmasked, Length 4, Payload: "ping"
    expected_pong = bytes([0x8A, 0x04, 0x70, 0x69, 0x6e, 0x67])

    l1_socket = app.dut.socket
    assert expected_pong in l1_socket.sent_bytes

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_ws_close_frame():
    app = HttpParserTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.dut.ttsc__upgrade_to_web_socket()

    # Close frame (Opcode 0x88)
    raw_close = bytes([0x88, 0x00])
    app.dut.ttse__on_socket_data(raw_close)

    parse_contract = {
        'timeout': 1.0,
        'tonics': {
            'MockL3Protocol': {
                'probes': ['error_count'],
                'stop_on_probe': {'error_count': 1}
            }
        }
    }

    dist.sparkle(contract=parse_contract)

    assert app.protocol.error_count == 1
    dist.teardown_test_environment()


if __name__ == "__main__":
    test_http_parser_flow()
    test_ws_masked_frame_parsing()
    test_ws_ping_frame()
    test_ws_close_frame()


```

## `File: testing\test_ttConnect\test_ttL3HttpProtocol.py`
```python
# =================================================================================================
# Test 3: L3 Protocol Architecture Test (test_ttL3HttpProtocol.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol import ttL3HttpProtocol


class MockL2HttpParser(ttTonic):
    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_data = []
        self.ws_upgraded = False

    def ttsc__simulate_request(self, method, path, headers, body):
        self.base.ttse_http__on_l2_http_request(method, path, headers, body)

    def ttsc__simulate_ws_data(self, data):
        self.base.ttse_websocket__on_l2_ws_data(data)

    def ttsc__send(self, data):
        self.sent_data.append(data)

    def ttsc__send_data(self, data):
        self.sent_data.append(data)

    def ttsc__upgrade_to_web_socket(self):
        self.ws_upgraded = True


class L4TestServer(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_count = 0
        self.ws_connected = False
        self.ws_rcv_data = None
        self.error_triggered = 0

        conn = {
            'role': 'server',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 8080
        }
        self.dut = ttL3HttpProtocol(connection=conn, name="DUT_L3")
        self.dut.socket_timeout = (0.5, 0.5)

    def ttsc__trigger_404_error(self):
        self.error_triggered += 1
        self.dut.ttsc_http__send_error(404)

    def ttse__on_http_req(self, method, path, headers, body):
        self.response_count += 1
        self.dut.ttsc_http__send(b"Hello via L4")

    def ttse__ws_connected(self, path):
        self.ws_connected = True

    def ttse__ws_disconnected(self, path):
        self.ws_connected = False

    def ttse__ws_rcv_data(self, path, data):
        self.ws_rcv_data = data
        self.dut.ttsc_websocket__send(b"ECHO: " + data)


class HttpProtocolTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.l4_server = L4TestServer(name="L4Server")


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol.ttL2HttpParser', new=MockL2HttpParser)
def test_l3_http_protocol_architectural():
    app = HttpProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    parser = app.l4_server.dut.parser

    # TEST 1: HTTP GET ROUTING
    parser.ttsc__simulate_request(
        method="GET",
        path="/api/hello",
        headers={"host": "localhost"},
        body=b""
    )

    contract_get = {
        'timeout': 1.0,
        'stop_match_count': 'all',
        'tonics': {
            'L4Server': {
                'probes': ['response_count'],
                'stop_on_probe': {'response_count': 1},
            },
            parser.name: {
                'till_sparkle_in': ['ttsc__send'],
            },
        }
    }

    trace = dist.sparkle(contract=contract_get)
    assert 'contract_met' in trace['stop_condition']

    assert app.l4_server.response_count == 1
    assert len(parser.sent_data) > 0
    print("Test 1 (HTTP GET) passed.")

    # TEST 2: WEBSOCKET UPGRADE
    ws_headers = {
        "upgrade": "websocket",
        "sec-websocket-key": "dGhlIHNhbXBsZSBub25jZQ=="
    }

    parser.ttsc__simulate_request(
        method="GET",
        path="/ws",
        headers=ws_headers,
        body=b""
    )

    contract_ws_upg = {
        'timeout': 1.0,
        'tonics': {
            'L4Server': {
                'probes': ['ws_connected'],
                'stop_on_probe': {'ws_connected': True}
            }
        }
    }

    dist.sparkle(contract=contract_ws_upg)

    assert parser.ws_upgraded is True
    assert app.l4_server.ws_connected is True
    print("Test 2 (WebSocket Upgrade) passed.")

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol.ttL2HttpParser', new=MockL2HttpParser)
def test_http_error_generation():
    app = HttpProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    app.l4_server.ttsc__trigger_404_error()
    parser = app.l4_server.dut.parser

    # We change the contract to wait until the parser ACTUALLY receives the data
    contract_error = {
        'timeout': 1.0,
        'tonics': {
            parser.name: {
                'till_sparkle_in': ['ttsc__send']
            }
        }
    }

    dist.sparkle(contract=contract_error)

    assert len(parser.sent_data) > 0
    assert b"404 Not Found" in parser.sent_data[-1]

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_l3_http_protocol_architectural()
    test_http_error_generation()
    
```

## `File: testing\test_ttConnect\test_http_L2_L3_integration.py`
```python
# =================================================================================================
# Test 1: L1-L4 Integration Test (test_http_L2_L3_integration.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL3HttpProtocol import ttL3HttpProtocol


class MockL1Socket(ttTonic):
    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_bytes = bytearray()

    def simulate_incoming_network_data(self, raw_bytes):
        if self.base is not None:
            if hasattr(self.base, 'ttse__on_socket_data'):
                self.base.ttse__on_socket_data(raw_bytes)

    def ttsc__send(self, data):
        self.sent_bytes.extend(data)


class L4IntegrationServer(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_count = 0
        self.post_count = 0
        self.post_body = b""

        conn_config = {
            'role': 'server',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 8080
        }

        self.l3_protocol = ttL3HttpProtocol(connection=conn_config, name="Integration_L3")
        self.l3_protocol.socket_timeout = (0.5, 0.5)

    def ttse__on_http_req(self, method, path, headers, body):
        if method == 'GET':
            self.response_count += 1
            self.l3_protocol.ttsc_http__send(b"Integration Hello")

        if method == 'POST':
            self.post_count += 1
            self.post_body = body
            self.l3_protocol.ttsc_http__send(b"Post Received")

    def ttse__ws_connected(self, path):
        pass

    def ttse__ws_disconnected(self, path):
        pass

    def ttse__ws_rcv_data(self, path, data):
        pass


class IntegrationTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.l4_server = L4IntegrationServer(name="L4Server")


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_l2_l3_integration_http_get_flow():
    app = IntegrationTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    l2_parser = app.l4_server.l3_protocol.parser
    l1_socket = l2_parser.socket

    raw_http_request = b"GET /api/hello HTTP/1.1\r\nHost: localhost\r\n\r\n"
    l1_socket.simulate_incoming_network_data(raw_http_request)

    contract_get = {
        'timeout': 1.0,
        'tonics': {
            'L4Server': {
                'probes': ['response_count'],
                'stop_on_probe': {'response_count': 1}
            }
        }
    }

    dist.sparkle(contract=contract_get)

    assert app.l4_server.response_count == 1
    print("Integration HTTP GET flow passed.")
    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL2HttpParser.ttL1TcpSocketHandler', new=MockL1Socket)
def test_l2_l3_integration_http_post_flow():
    app = IntegrationTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    l2_parser = app.l4_server.l3_protocol.parser
    l1_socket = l2_parser.socket

    payload = b'{"user": "test"}'
    length = len(payload)

    raw_http_request = (
                           f"POST /api/data HTTP/1.1\r\n"
                           f"Host: localhost\r\n"
                           f"Content-Length: {length}\r\n\r\n"
                       ).encode('utf-8') + payload

    l1_socket.simulate_incoming_network_data(raw_http_request)

    contract_post = {
        'timeout': 1.0,
        'tonics': {
            'L4Server': {
                'probes': ['post_count'],
                'stop_on_probe': {'post_count': 1}
            }
        }
    }

    dist.sparkle(contract=contract_post)

    assert app.l4_server.post_count == 1
    assert app.l4_server.post_body == payload
    print("Integration HTTP POST flow passed.")
    dist.teardown_test_environment()


if __name__ == "__main__":
    test_l2_l3_integration_http_get_flow()
    test_l2_l3_integration_http_post_flow()

```

## `File: testing\test_ttConnect\test_end-to-end.py`
```python
# =================================================================================================
# Test 4: End-to-End Network Stack Test (test_end-to-end.py)
# =================================================================================================
import socket
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttTcpServer import ttTcpServer
from TaskTonic.ttTonicStore.ttConnect.ttHttpClient import ttHttpGet, ttHttpPost


def get_free_port():
    """
    Dynamically allocates a free port from the OS to prevent 'Address in use' CI/CD errors.
    Binds strictly to localhost to match the E2E setup.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class E2EServer(ttTcpServer):
    def __init__(self, port, **kwargs):
        super().__init__(host='127.0.0.1', port=port, parser='http', **kwargs)

        self._simple_path_router = {
            'GET': {'/api/data': 'ttse__on_http_get_data'},
            'POST': {'/api/data': 'ttse__on_http_post_data'}
        }

        self.get_hit = 0
        self.post_hit = 0
        self.post_data = b""

    def ttse__on_http_get_data(self, session, path, headers):
        self.get_hit += 1
        session.ttsc__send(b"Hello GET")

    def ttse__on_http_post_data(self, session, path, headers, data):
        self.post_hit += 1
        self.post_data = data
        session.ttsc__send(b"Hello POST")


class E2EClient(ttTonic):
    def __init__(self, port, **kwargs):
        super().__init__(**kwargs)
        self.port = port
        self.get_result = None
        self.post_result = None
        self.active_client = None

    def ttsc__start_get(self):
        self.active_client = ttHttpGet(
            host='127.0.0.1',
            port=self.port,
            path='/api/data',
            name='get_test'
        )

    def ttse__on_get_test_result(self, client, result, status, data):
        self.get_result = data

    def ttsc__start_post(self):
        self.active_client = ttHttpPost(
            host='127.0.0.1',
            port=self.port,
            path='/api/data',
            payload='{"key": "value"}',
            name='post_test'
        )

    def ttse__on_post_test_result(self, client, result, status, data):
        self.post_result = data


class E2ETestFormula(ttDistillerFormula):
    def __init__(self):
        self.test_port = get_free_port()
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.server = E2EServer(port=self.test_port, name="TestServer")
        self.client = E2EClient(port=self.test_port, name="TestClient")


def test_end_to_end_http_communication():
    """
    Tests the complete L0 to L4 stack by spinning up a real server and client
    in the same Distiller environment.
    """
    app = E2ETestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    # Allow the server a fraction of a second to bind its listener socket
    dist.sparkle(timeout=0.5)

    # ==========================================
    # PHASE 1: HTTP GET E2E
    # ==========================================
    app.client.ttsc__start_get()

    # Timeout increased to 5.0s to allow for real OS TCP handshakes and potential retries
    contract_get = {
        'timeout': 5.0,
        'tonics': {
            'TestClient': {
                'probes': ['get_result'],
                'stop_on_probe': {'get_result': b"Hello GET"}
            }
        }
    }

    dist.sparkle(contract=contract_get)

    assert app.server.get_hit == 1
    assert app.client.get_result == b"Hello GET"
    print("E2E HTTP GET flow passed.")

    # ==========================================
    # PHASE 2: HTTP POST E2E
    # ==========================================
    app.client.ttsc__start_post()

    contract_post = {
        'timeout': 5.0,
        'tonics': {
            'TestClient': {
                'probes': ['post_result'],
                'stop_on_probe': {'post_result': b"Hello POST"}
            }
        }
    }

    dist.sparkle(contract=contract_post)

    assert app.server.post_hit == 1
    assert app.server.post_data == b'{"key": "value"}'
    assert app.client.post_result == b"Hello POST"
    print("E2E HTTP POST flow passed.")

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_end_to_end_http_communication()


```

## `File: testing\test_ttConnect\test_ttL3HttpClientProtocol.py`
```python
# =================================================================================================
# Test 5: L3 HTTP Client Protocol Test (test_ttL3HttpClientProtocol.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttL3HttpClientProtocol import ttL3HttpClientProtocol


class MockL2ClientParser(ttTonic):
    """Mocks the L2 parser to isolate the L3 HTTP Client Protocol."""

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.sent_data = []

    def ttsc__send(self, data):
        self.sent_data.append(data)

    def ttsc__simulate_response(self, status, headers, body):
        self.base.ttse__on_l2_http_response(status, headers, body)


class L4MockClientApp(ttTonic):
    """Acts as the L4 user API injecting requests into L3."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_status = 0
        self.response_body = b""

        conn = {
            'role': 'client',
            'transport': 'tcp',
            'parser': 'http',
            'host': 'localhost',
            'port': 80
        }
        self.dut = ttL3HttpClientProtocol(connection=conn, name="DUT_L3_Client")

    def ttse__on_http_response(self, status, headers, body):
        self.response_status = status
        self.response_body = body


class HttpClientProtocolTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.l4_client = L4MockClientApp(name="L4Client")


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpClientProtocol.ttL2HttpParser', new=MockL2ClientParser)
def test_l3_client_protocol_get_formatting():
    app = HttpClientProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    parser = app.l4_client.dut.parser

    # 1. Trigger the DUT to format and send a GET request
    app.l4_client.dut.ttsc__send_get_request(path="/api/test")

    # 2. Simulate the parser receiving a valid HTTP 200 response
    parser.ttsc__simulate_response(200, {}, b"Success")

    contract = {
        'timeout': 1.0,
        'tonics': {
            'L4Client': {
                'probes': ['response_status'],
                'stop_on_probe': {'response_status': 200}
            }
        }
    }

    dist.sparkle(contract=contract)

    # Verify L4 received the correct data
    assert app.l4_client.response_status == 200
    assert app.l4_client.response_body == b"Success"

    # Verify L3 correctly formatted the HTTP string for L2
    assert len(parser.sent_data) > 0
    assert b"GET /api/test HTTP/1.1\r\n" in parser.sent_data[0]
    assert b"Host: localhost\r\n" in parser.sent_data[0]

    dist.teardown_test_environment()


@patch('TaskTonic.ttTonicStore.ttConnect.ttL3HttpClientProtocol.ttL2HttpParser', new=MockL2ClientParser)
def test_l3_client_protocol_post_formatting():
    app = HttpClientProtocolTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    parser = app.l4_client.dut.parser

    app.l4_client.dut.ttsc__send_post_request(path="/api/submit", payload='{"id": 1}')

    parser.ttsc__simulate_response(201, {}, b"Created")

    contract = {
        'timeout': 1.0,
        'tonics': {
            'L4Client': {
                'probes': ['response_status'],
                'stop_on_probe': {'response_status': 201}
            }
        }
    }

    dist.sparkle(contract=contract)

    assert app.l4_client.response_status == 201

    # Verify POST specific headers were generated correctly
    sent_request = parser.sent_data[0]
    assert b"POST /api/submit HTTP/1.1\r\n" in sent_request
    assert b"Content-Length: 9\r\n" in sent_request
    assert b'{"id": 1}' in sent_request

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_l3_client_protocol_get_formatting()
    test_l3_client_protocol_post_formatting()
    
```

## `File: testing\test_ttConnect\test_ttHttpClient.py`
```python
# =================================================================================================
# Test 6: L4 HTTP Client API Test (test_ttHttpClient.py)
# =================================================================================================
from unittest.mock import patch
from TaskTonic import ttTonic
from TaskTonic.ttTonicStore import ttDistillerFormula
from TaskTonic.ttTonicStore.ttConnect.ttHttpClient import ttHttpGet


class MockL3ClientProtocol(ttTonic):
    """Mocks the L3 protocol to isolate the user-facing L4 HTTP clients."""

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        self.get_requests = []

    def ttsc__send_get_request(self, path, extra_headers=None):
        self.get_requests.append(path)
        # Directly simulate a successful HTTP 200 response back to the L4 Client
        self.base.ttse__on_http_response(200, {}, b"Mock Data")


class MockCallerApp(ttTonic):
    """Simulates a user application starting an HTTP GET request."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.result_status = 0
        self.result_data = None
        self.client = None

    def ttse__on_start(self):
        # By instantiating ttHttpGet inside a sparkle of this tonic,
        # TaskTonic automatically assigns MockCallerApp as its base.
        self.client = ttHttpGet(
            host="localhost",
            port=80,
            path="/test",
            name="http_get_client"
        )

    def ttse__on_http_get_client_result(self, client, result, status, data):
        self.result_status = status
        self.result_data = data


class HttpClientTestFormula(ttDistillerFormula):
    def __init__(self):
        super().__init__()

    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_starting_tonics(self):
        self.caller = MockCallerApp(name="Caller")


@patch('TaskTonic.ttTonicStore.ttConnect.ttHttpClient.ttL3HttpClientProtocol', new=MockL3ClientProtocol)
def test_http_get_client_api_routing():
    app = HttpClientTestFormula()
    dist = app.ledger.get_tonic_by_name('tt_main_catalyst')

    # Process the queue so the client gets instantiated inside ttse__on_start
    dist.sparkle(timeout=0.2)

    # Trigger the connection success to mimic L1/L3 behavior
    app.caller.client.ttse__on_connected()

    contract = {
        'timeout': 2.0,
        'tonics': {
            'Caller': {
                'probes': ['result_status'],
                'stop_on_probe': {'result_status': 200}
            }
        }
    }

    dist.sparkle(contract=contract)

    assert app.caller.result_status == 200
    assert app.caller.result_data == b"Mock Data"

    dist.teardown_test_environment()


if __name__ == "__main__":
    test_http_get_client_api_routing()
    
```

