# tasktonic/conftest.py
import pytest
from TaskTonic import ttLedger, ttTime

# Ignore specific subfolders relative to this conftest.py
collect_ignore = ["test_ttConnect", ]

@pytest.fixture(autouse=True)
def auto_reset_tasktonic_framework():
    """
    Guarantees a clean slate before and after every single test function,
    even if an assertion fails mid-test.
    """
    yield
    ledger = ttLedger()
    for cat in ledger.get_all_catalysts():
        if getattr(cat, "_sparkling", False):
            cat.stop()
    ttLedger._reset_framework()
    ttTime.reset()