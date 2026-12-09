# test_07_syntax_and_flavor_validation.py
import pytest
from TaskTonic import ttFormula, ttLC, ttTonic
from TaskTonic.ttTonicSparkleMixin import TaskTonicSyntaxError


def test_legacy_flags_and_flavor_schema_validation():
    with pytest.raises(TaskTonicSyntaxError, match="Legacy Syntax Error"):
        class LegacyFlagTonic(ttTonic):
            _tt_is_service = "old_service"

    with pytest.raises(TaskTonicSyntaxError, match="Unknown key 'invalid_key'"):
        class UnknownFlavorKeyTonic(ttTonic):
            _tt_flavor = {
                "invalid_key": True,
            }

    with pytest.raises(TaskTonicSyntaxError, match="Invalid value 'LOUD'"):
        class InvalidLogModeTonic(ttTonic):
            _tt_flavor = {
                "log_mode": "LOUD",
            }

    with pytest.raises(TaskTonicSyntaxError, match="Invalid value 'GLOBAL'"):
        class InvalidScopeTonic(ttTonic):
            _tt_flavor = {
                "scope": "GLOBAL",
            }

    with pytest.raises(TaskTonicSyntaxError, match="must be of correct type"):
        class InvalidCatalystTypeTonic(ttTonic):
            _tt_flavor = {
                "catalyst": {
                    "name": 12345,
                },
            }


def test_sparkle_method_naming_syntax_validation():
    with pytest.raises(TaskTonicSyntaxError, match="is missing '__'"):
        class MissingDunderTonic(ttTonic):
            def ttsc_do_something(self):
                pass

    with pytest.raises(TaskTonicSyntaxError, match="has multiple '__'"):
        class MultipleDunderTonic(ttTonic):
            def ttsc_idle__sub__action(self):
                pass

    with pytest.raises(TaskTonicSyntaxError, match="uses an unknown TaskTonic prefix"):
        class UnknownPrefixTonic(ttTonic):
            def ttxyz__action(self):
                pass


def test_mro_flavor_inheritance_missing_super_init_and_tt_direct():
    class BaseConfiguredTonic(ttTonic):
        _tt_flavor = {
            "log_mode": "QUIET",
            "name": "BaseName",
        }

        def ttsc__compute_sync(self, x, y):
            return x + y

    class SubConfiguredTonic(BaseConfiguredTonic):
        _tt_flavor = {
            "name": "OverriddenSubName",
        }

        def __init__(self, custom_val):
            # INTENTIONALLY OMIT super().__init__() to test _wrap_subclass_init safety net!
            self.custom_val = custom_val
            self.sync_result = None

        def ttse__on_start(self):
            self.sync_result = self.tt_direct("ttsc__compute_sync", 15, 27)
            self.log("SubTonic started", markers=["SUB_STARTED"])

    class ValidationFormula(ttFormula):
        def creating_formula(self):
            return {
                "tasktonic/distiller": "testing",
                "tasktonic/distiller/real_time": False,
            }

        def creating_starting_tonics(self):
            self.sub = SubConfiguredTonic(custom_val="hello")

    assert SubConfiguredTonic._resolved_flavor["log_mode"] == "QUIET"
    assert SubConfiguredTonic._resolved_flavor["name"] == "OverriddenSubName"

    app = ValidationFormula()
    distiller = app.distiller

    scenario = distiller.create_scenario("Verify Init Safety Net & tt_direct")
    scenario.add_step("Wait Sub Started").expect(
        tonic="OverriddenSubName",
        on_log_marker="SUB_STARTED",
    ).on_match(
        dassert=[
            ("name", "OverriddenSubName"),
            ("custom_val", "hello"),
            ("life_cycle", ttLC.SPARKLING),
            ("sync_result", 42),
        ]
    )

    trace = scenario.execute(timeout_sec=2.0)
    assert trace.result() is True

    # Configured log_mode was QUIET, promoted to FULL in testing mode
    assert app.sub._configured_log_mode == "QUIET"
    assert app.sub._resolved_log_mode == "FULL"

    with pytest.raises(AttributeError, match="not found"):
        app.sub.tt_direct("ttsc__non_existent")

    app.finish_distilling(reset_framework=True)


if __name__ == "__main__":
    test_legacy_flags_and_flavor_schema_validation()
    test_sparkle_method_naming_syntax_validation()
    test_mro_flavor_inheritance_missing_super_init_and_tt_direct()
    print("Test 07 passed successfully!")