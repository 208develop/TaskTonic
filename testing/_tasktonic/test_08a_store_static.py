# test_08a_store_static.py
import threading
from typing import List
import pytest

from TaskTonic import ttStore


def test_static_basic_get_set_and_brackets():
    store = ttStore()
    store["machine/status"] = "idle"
    store["machine/temp"] = 21.5

    assert store["machine/status"] == "idle"
    assert store.get("machine/temp") == 21.5
    assert store["machine/unknown"] is None
    assert store.get("machine/unknown", default=99) == 99

    assert "machine/status" in store
    del store["machine/status"]
    assert store["machine/status"] is None


def test_static_node_navigation_and_caching():
    store = ttStore()
    node_a = store.at("devices/motors/motor_1")
    node_b = store.at("/devices/motors/motor_1/")

    assert node_a is node_b
    assert node_a.path == "devices/motors/motor_1"
    assert node_b.path == "devices/motors/motor_1"
    assert node_a.key == "motor_1"
    assert node_a.parent.path == "devices/motors"
    assert store.at("top").parent.path == ""

    node_a.set("active")
    node_a["rpm"] = 1500
    node_a.set("current", 3.2)

    assert node_a.get() == "active"
    assert node_a.get(".") == "active"
    assert node_a["."] == "active"
    assert node_a[""] == "active"
    assert node_a["rpm"] == 1500
    assert node_a.get("current") == 3.2
    assert store["devices/motors/motor_1/rpm"] == 1500

    popped = node_a.pop("current")
    assert popped == 3.2
    assert node_a["current"] is None


def test_static_set_vs_update_and_batches():
    store = ttStore()
    store.set({
        "config/host": "localhost",
        "config/port": 8080,
    })
    store.set((
        ("config/debug", True),
        ("config/retries", 3),
    ))

    assert store["config/host"] == "localhost"
    assert store["config/retries"] == 3

    store.update("config/port", 9090)
    store.update("config/non_existent", "ignored")

    assert store["config/port"] == 9090
    assert "config/non_existent" not in store

    cfg = store.at("config")
    cfg.update({"host": "127.0.0.1", "missing_field": 123})
    assert cfg["host"] == "127.0.0.1"
    assert cfg["missing_field"] is None

    cfg.set({"host": "localhost", "missing_field": 123})
    assert cfg["host"] == "localhost"
    assert cfg["missing_field"] == 123


def test_static_hybrid_nodes_smart_lists_and_dot_value():
    store = ttStore()
    motor = store.at("machine/motor")
    motor.set((
        (".", "Brushless_V2"),
        ("rpm", 3000),
        ("temp", 45.5),
    ))

    assert motor.get() == "Brushless_V2"
    assert motor["."] == "Brushless_V2"
    assert motor[""] == "Brushless_V2"
    assert motor["rpm"] == 3000
    assert motor["temp"] == 45.5

    snap = motor.pick(".", "rpm", "temp").get()
    assert snap == {
        ".": "Brushless_V2",
        "rpm": 3000,
        "temp": 45.5,
    }

    # Verify pick("**") returns full subtree including '.'
    assert motor.pick("**").get() == {
        ".": "Brushless_V2",
        "rpm": 3000,
        "temp": 45.5,
    }
    assert motor.dict() == {
        ".": "Brushless_V2",
        "rpm": 3000,
        "temp": 45.5,
    }

    users = store.at("users")
    users.set("#/name", "Alice")
    users.set("./role", "Admin")
    users.set("#/name", "Bob")
    users.set("./role", "User")

    assert store["users/#0/name"] == "Alice"
    assert store["users/#0/role"] == "Admin"
    assert store["users/#1/name"] == "Bob"

    sensors = store.at("hardware")
    s0 = sensors.append(prefix="sensor", value="PressureSensor")
    s0["unit"] = "bar"
    assert s0.key == "sensor#0"
    assert s0.get() == "PressureSensor"

    # Hybrid dict in append() and extend()
    s_hybrid = sensors.append().set({".": "punt", "leaf": 1})
    assert s_hybrid.get() == "punt"
    assert s_hybrid["leaf"] == 1

    sensors.extend(["Flow1", {".": "Flow2", "leaf": 2}], prefix="flow")
    assert store["hardware/flow#0"] == "Flow1"
    assert store["hardware/flow#1"] == "Flow2"
    assert store["hardware/flow#1/leaf"] == 2

    deep_node = store.at("hardware/sensor#0/calibration/offset")
    assert deep_node.list_root is not None
    assert deep_node.list_root.path == "hardware/sensor#0"

    list_test = store.at("nat_sort")
    for i in range(12):
        list_test.append("item", i)
    keys = list_test.children_keys(prefix="item")
    assert keys[2] == "item#2"
    assert keys[10] == "item#10"


def test_static_refer_aliasing_and_circular_detection():
    store = ttStore()
    store["devices/zigbee/lamp#0/on"] = True
    store["devices/zigbee/lamp#0/bri"] = 75
    store["devices/zigbee/lamp#1/on"] = False
    store["devices/zigbee/lamp#1/bri"] = 20

    kitchen = store.at("rooms/kitchen/light").refer("devices/zigbee/lamp#0")
    assert kitchen["on"] is True
    assert kitchen["bri"] == 75

    # Verify parent subtree dict() and store.dumps(path) expand nested referrals
    rooms_dict = store.at("rooms").dict()
    assert rooms_dict == {
        "kitchen/light/bri": 75,
        "kitchen/light/on": True,
    }
    assert "kitchen/light/bri = 75" in store.dumps("rooms")

    kitchen["bri"] = 90
    assert store["devices/zigbee/lamp#0/bri"] == 90

    kitchen.refer("devices/zigbee/lamp#1")
    assert kitchen["on"] is False
    assert kitchen["bri"] == 20

    store.at("link/a").refer("link/b")
    with pytest.raises(ValueError, match="Circular referral"):
        store.at("link/b").refer("link/a")


def test_static_pick_collections_relative_batches_and_deep_scans():
    store = ttStore()
    lights = store.at("devices/lights")

    lights.append("lamp")
    lights.append("lamp")
    lights.append("lamp")

    # Relative batch write under 'api' across all items in collection
    lights.pick("api").set((
        ("on", True),
        ("brightness", 80),
    ))

    assert store["devices/lights/lamp#0/api/on"] is True
    assert store["devices/lights/lamp#0/api/brightness"] == 80
    assert store["devices/lights/lamp#1/api/brightness"] == 80

    store["devices/lights/lamp#2/api/color"] = "#FF0000"

    # Update only modifies existing paths
    lights.pick("api/color").update("#00FF00")
    assert store["devices/lights/lamp#0/api/color"] is None
    assert store["devices/lights/lamp#2/api/color"] == "#00FF00"

    snap = lights.pick("api/on", "api/color").get(default={"api/color": "white"})
    assert snap["lamp#0"] == {"api/on": True, "api/color": "white"}
    assert snap["lamp#2"] == {"api/on": True, "api/color": "#00FF00"}

    # Root and intermediate deep wildcard scans ('**/ui/**' and '**')
    store["devices/lights/lamp#0/ui/widget"] = "slider"
    store["rooms/living/ui/theme"] = "dark"

    root_ui = store.pick("**/ui/**").get()
    assert root_ui.get("devices/lights/lamp#0/ui/widget") == "slider"
    assert root_ui.get("rooms/living/ui/theme") == "dark"

    dev_scan = store.at("devices").pick("**/ui/**").get()
    assert dev_scan.get("lights/lamp#0/ui/widget") == "slider"
    assert "rooms/living/ui/theme" not in dev_scan

    full_dict = store.pick("**").get()
    assert full_dict == store.dict()
    assert full_dict["rooms/living/ui/theme"] == "dark"


def test_static_thread_safety_concurrent_operations():
    store = ttStore()
    errors: List[Exception] = []

    def worker(worker_id: int):
        try:
            node = store.at(f"concurrent/worker_{worker_id}")
            for i in range(100):
                node[f"key_{i}"] = i
                _ = node.get(f"key_{i}")
                _ = store.at("concurrent").pick("*").get()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(w,)) for w in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(errors) == 0