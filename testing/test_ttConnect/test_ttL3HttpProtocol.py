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
    