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
    