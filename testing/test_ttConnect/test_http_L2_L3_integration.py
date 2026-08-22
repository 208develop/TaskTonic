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
