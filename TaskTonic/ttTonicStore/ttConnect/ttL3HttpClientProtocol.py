from TaskTonic import ttTonic
from .ttL2HttpParser import ttL2HttpParser

class ttL3HttpClientProtocol(ttTonic):
    """
    L3 Protocol Session for outgoing HTTP client connections.
    Builds the HTTP request strings and delegates parsed responses upward.
    """

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)

        if connection is None:
            raise ValueError("Connection must be provided")

        self.connection = connection
        self.parser = self.tt_mark_crucial(ttL2HttpParser(connection=self.connection))

    def ttse__on_start(self):
        self.log("L3 HTTP Client Session started.")

    def ttse__on_connected(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def ttse__on_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()


    def ttsc__send_get_request(self, path, extra_headers=None):
        host = self.connection.get('host', 'localhost')
        headers = f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n"

        if extra_headers:
            for key, value in extra_headers.items():
                headers += f"{key}: {value}\r\n"

        headers += "\r\n"
        self.parser.ttsc__send(headers.encode('utf-8'))

    def ttsc__send_post_request(self, path, payload, extra_headers=None):
        host = self.connection.get('host', 'localhost')
        payload_bytes = payload.encode('utf-8')
        content_length = len(payload_bytes)

        headers = (
            f"POST {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            f"Content-Length: {content_length}\r\n"
            f"Connection: close\r\n"
        )

        if extra_headers:
            for key, value in extra_headers.items():
                headers += f"{key}: {value}\r\n"

        headers += "\r\n"

        full_request = headers.encode('utf-8') + payload_bytes
        self.parser.ttsc__send(full_request)

    def ttse__on_l2_http_response(self, status, headers, body):
        if hasattr(self.base, 'ttse__on_http_response'):
            self.base.ttse__on_http_response(status, headers, body)
