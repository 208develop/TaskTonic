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
    