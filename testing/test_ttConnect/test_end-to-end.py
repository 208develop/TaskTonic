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

