import hashlib
import base64
from TaskTonic import ttTonic, ttTimerSingleShot
from .ttL2HttpParser import ttL2HttpParser


class ttL3HttpProtocol(ttTonic):
    """
    L3 Layer handling HTTP protocol, routing, and WebSocket upgrades.
    Communicates upwards to L4 (base) directly via standard ttse__ events.

    Mandatory L4 (Base) API Contract:
    ---------------------------------
    def ttse__on_http_get(self, path, headers): pass
    def ttse__on_http_file(self, path, headers): pass
    def ttse__on_http_post(self, path, headers, body): pass
    def ttse__ws_connected(self, path): pass
    def ttse__ws_disconnected(self, path): pass
    def ttse__ws_rcv_data(self, path, data): pass
    """

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        if connection.get('transport', '') != 'tcp':
            raise ValueError('Connection transport must be tcp')
        if connection.get('parser', '') != 'http':
            raise ValueError('Parser must be http')


        self.parser = self.tt_mark_crucial(ttL2HttpParser(connection))
        self.socket_timeout = connection.get('timeout', (30_000, 5_000))
        self.ws_path = None
        self.timeout_timer = None
        self.upgrade_headers = {}
        self.to_state('http')

    def ttse__on_start(self):
        """Called automatically when the Tonic starts."""
        pass

    def ttse__on_connected(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def ttse__on_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()

    # ==========================================
    # STATE: HTTP
    # ==========================================
    def ttse_http__on_enter(self):
        """Lifecycle hook executed automatically when entering the 'http' state."""
        # Start the timeout timer for HTTP connections.
        # Auto-binds to ttse__on_session_timeout due to the name parameter.
        self.timeout_timer = ttTimerSingleShot(
            seconds=self.socket_timeout[1],
            name='session_timeout'
        )

    def ttse_http__on_l2_http_request(self, method, path, headers, body):
        """Event specific to the 'http' state, triggered by L2."""
        # Restart timer on every received data chunk to prevent timeout
        if self.timeout_timer:
            self.timeout_timer.restart()

        if self._is_websocket_upgrade(headers):
            self.ws_path = path
            self.upgrade_headers = headers
            self.to_state('websocket')
            return

        # Strict API Assumption: self.base implements these
        if hasattr(self.base, 'ttse__on_http_req'):
            self.base.ttse__on_http_req(method, path, headers, body)
        else:
            self.log("Base does not implement ttse__on_http_req")
            self.ttsc_http__send_error(501, "Not Implemented")
            self.finish()

    def ttsc_http__send(self, data, status=200, headers=None):
        """Command specific to sending data while in 'http' state."""
        self._send_as_http_response(data, status, headers)

    def ttsc_http__send_error(self, err_code, err_mess=None, data=None):
        self._send_as_http_error(err_code, err_mess, data)

    def ttse_http__on_session_timeout(self, _):
        """Triggered when the HTTP socket is idle for too long."""
        self.log("Session timed out due to inactivity.")
        self.timeout_timer = None
        self.finish()

    def ttse_http__on_exit(self):
        """Lifecycle hook executed automatically when exiting the 'http' state."""
        if self.timeout_timer:
            self.timeout_timer.finish()

    # ==========================================
    # STATE: WEBSOCKET
    # ==========================================

    def ttse_websocket__on_enter(self):
        """
        Lifecycle hook executed automatically when entering the 'websocket' state.
        Handles the actual upgrade mechanics and disables HTTP timeouts.
        """
        # 1. Inform L2 parser to switch to WebSocket mode via a semantic command
        self.parser.ttsc__upgrade_to_web_socket()

        # 2. Construct and send the HTTP 101 Switching Protocols response
        ws_key = self.upgrade_headers.get('sec-websocket-key', '')
        magic_string = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        accept_hash = hashlib.sha1((ws_key + magic_string).encode('utf-8')).digest()
        accept_key = base64.b64encode(accept_hash).decode('utf-8')

        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept_key}\r\n\r\n"
        )
        self._send_as_http_response(response.encode('utf-8'))

        # 3. Inform L4 base that upgrade is complete
        self.base.ttse__ws_connected(self.ws_path)

    def ttse_websocket__on_l2_ws_data(self, data):
        """Event specific to the 'websocket' state."""
        self.base.ttse__ws_rcv_data(self.ws_path, data)

    def ttsc_websocket__send(self, data, status=200, headers=None):
        """Command specific to sending data while in 'websocket' state."""
        self._send_as_ws_frame(data)

    def ttse_websocket__on_exit(self):
        """Lifecycle hook executed automatically when exiting the 'websocket' state."""
        self.base.ttse__ws_disconnected(self.ws_path)

    # ==========================================
    # HELPERS
    # ==========================================

    def _send_as_http_response(self, data, status=200, headers=None, status_msg=None):
        """Format basic HTTP headers if missing and send to L2."""
        if isinstance(data, str):
            data = data.encode('utf-8')

        if not data.startswith(b"HTTP/"):
            # Use the provided status message, or fall back to a default
            if status_msg is None:
                status_msg = "OK" if status == 200 else "Status"

            header_lines = [
                f"HTTP/1.1 {status} {status_msg}",
                f"Content-Length: {len(data)}"
            ]

            # Add dynamic headers
            if headers and isinstance(headers, dict):
                for key, val in headers.items():
                    header_lines.append(f"{key}: {val}")

            # Closing header
            header_lines.append("\r\n")
            header_str = "\r\n".join(header_lines)

            data = header_str.encode('utf-8') + data

        self.parser.ttsc__send(data)

    def _send_as_http_error(self, err_code, err_mess=None, data=None):
        """Format basic HTTP error response, inject default explanations and send to L2."""
        http_status_codes = {
            400: ("Bad Request", "The server cannot process the request due to a client error."),
            401: ("Unauthorized", "Authentication is required and has failed or not yet been provided."),
            403: ("Forbidden", "The client does not have access rights to the requested content."),
            404: ("Not Found", "The server cannot find the requested resource."),
            405: ("Method Not Allowed", "The request method is known but not supported by the target resource."),
            408: ("Request Timeout", "The server would like to shut down this unused connection."),
            409: ("Conflict", "The request conflicts with the current state of the server."),
            429: ("Too Many Requests", "The client has sent too many requests in a given amount of time."),
            500: ("Internal Server Error", "The server encountered an unexpected condition."),
            501: ("Not Implemented",
                  "The server does not support the functionality required to fulfill the request."),
            502: ("Bad Gateway", "The server received an invalid response from the upstream server."),
            503: ("Service Unavailable", "The server is currently unable to handle the request."),
            504: ("Gateway Timeout", "The server did not receive a timely response from the upstream server.")
        }

        if err_code in http_status_codes:
            default_mess, explanation = http_status_codes[err_code]
        else:
            default_mess = "Error"
            explanation = "Error"

        if err_mess is None:
            err_mess = default_mess

        if data is None:
            # Build a helpful default body containing the explanation
            data = f"{err_code} {err_mess}\n\nDetails: {explanation}"

        # Delegate the actual formatting and packing entirely to _send_as_http_response
        self._send_as_http_response(
            data=data,
            status=err_code,
            headers={'Content-Type': 'text/plain'},
            status_msg=err_mess
        )

    def _send_as_ws_frame(self, data):
        """Format as a basic unmasked WebSocket text frame and send to L2."""
        if isinstance(data, str):
            data = data.encode('utf-8')

        frame = bytearray()
        frame.append(129)  # FIN bit set + Text frame opcode (0x1)

        length = len(data)
        if length <= 125:
            frame.append(length)
        elif length <= 65535:
            frame.append(126)
            frame.extend(length.to_bytes(2, 'big'))
        else:
            frame.append(127)
            frame.extend(length.to_bytes(8, 'big'))

        frame.extend(data)
        self.parser.ttsc__send_data(bytes(frame))

    def _is_websocket_upgrade(self, headers):
        """Check if 'Upgrade' header requests 'websocket'."""
        if headers:
            upgrade_val = headers.get('upgrade', '').lower()
            if upgrade_val == 'websocket':
                return True
        return False



    