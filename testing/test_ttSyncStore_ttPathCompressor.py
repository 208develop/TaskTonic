import pytest
from TaskTonic.ttTonicStore.ttSyncStore.ttPathCompressor import PathCompressor


@pytest.fixture
def compressor():
    """
    Provides a fresh, empty PathCompressor instance for each test.
    """
    return PathCompressor()


def test_initial_state(compressor):
    assert compressor.next_id == 1
    assert len(compressor.path_to_id) == 0
    assert len(compressor.id_to_path) == 0


def test_get_or_create_id_new_path(compressor):
    path = "sensors/living_room/temp"
    path_id, is_new = compressor.get_or_create_id(path)

    assert path_id == 1
    assert is_new is True
    assert compressor.get_path(1) == path
    assert compressor.next_id == 2


def test_get_or_create_id_existing_path(compressor):
    path = "sensors/living_room/temp"

    # First request
    compressor.get_or_create_id(path)

    # Second request should return the exact same ID and flag is_new as False
    path_id, is_new = compressor.get_or_create_id(path)

    assert path_id == 1
    assert is_new is False
    assert compressor.next_id == 2  # next_id should not increment on existing paths


def test_register_path(compressor):
    # Simulating a receiver (Slave) getting a new path definition from the sender (Master)
    received_id = 5
    received_path = "settings/ui/color"

    compressor.register_path(received_id, received_path)

    assert compressor.get_path(5) == received_path

    # Crucial: Ensure the internal ID generator jumps ahead to avoid future collisions
    # if this node ever needs to generate its own IDs.
    assert compressor.next_id == 6


def test_clear_state(compressor):
    compressor.get_or_create_id("temp/path/1")
    compressor.get_or_create_id("temp/path/2")

    assert compressor.next_id == 3
    assert len(compressor.path_to_id) == 2

    # Simulate a connection drop
    compressor.clear()

    assert compressor.next_id == 1
    assert len(compressor.path_to_id) == 0
    assert len(compressor.id_to_path) == 0
    assert compressor.get_path(1) is None