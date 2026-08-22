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

