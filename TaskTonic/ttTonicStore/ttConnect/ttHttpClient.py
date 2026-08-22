from TaskTonic import ttTonic, ttTimerSingleShot
from .ttL3HttpClientProtocol import ttL3HttpClientProtocol

class _HttpClientBase(ttTonic):
    def __init__(self, host, port, path, headers=None, timeout=3, retries=3, **kwargs):
        super().__init__(**kwargs)
        self.connection = {
            'role': 'client',
            'transport': 'tcp',
            'parser': 'http',
            'host': host,
            'port': port,
        }
        self.session = None
        self.tm = None
        self.timeout = timeout
        self.retries = retries

    def ttse__on_start(self):
        self.ttsc__start_new_session()

    def ttsc__start_new_session(self):
        self.session = ttL3HttpClientProtocol(connection=self.connection)
        self.tm = ttTimerSingleShot(seconds=self.timeout, name='session_timeout')

    def ttse__on_connected(self):
        pass

    def ttse__on_http_response(self, status, headers, body):
        # Determine the logical result based on standard HTTP status codes
        if 200 <= status < 300:
            result_str = 'success'
        else:
            result_str = 'http_error'
        self._notify_base( result_str, status, body)
        self.finish()

    def ttse__on_session_timeout(self, _):
        if self._no_retries_left():
            self.log("HTTP Request timed out.")
            self._notify_base( 'timeout', 408, 'Request timed out')
            self.finish()

    def _ttss__on_infusion_completed(self, infusion):
        if self.session is not None and self.session == infusion:
            if self._no_retries_left():
                self._notify_base( 'failed', 0, 'Session terminated prematurely')
                self.finish()
        super()._ttss__on_infusion_completed(infusion)

    def finish(self):
        self.session=None
        super().finish()

    def _no_retries_left(self):
        self.retries -= 1
        if self.retries > 0:
            self.session.finish()
            self.tm.finish()
            self.session = None
            self.tm = None
            self.ttsc__start_new_session()
            return False
        return True


    def _notify_base(self, result, http_status, data):
        try:
            name = self.name.strip().lower().replace(" ", "_")
            sparkle_back = \
                getattr(self.base, f"ttse__on_{name}_result",
                getattr(self.base, f"ttse__on_req_{name}_result",
                getattr(self.base, "ttse__on_http_req_result",
                None)))
            sparkle_back(self, result, http_status, data)
        except AttributeError:
            raise AttributeError(f"{self.base} does not have a valid sparkle_back for http requests")


class ttHttpGet(_HttpClientBase):
    """One-shot HTTP GET Client."""
    def __init__(self, host, port, path, headers=None, timeout=3, retries=3, **kwargs):
        super().__init__(host, port, path, headers=headers, timeout=timeout, retries=retries, **kwargs)
        self.path = path
        self.headers = headers

    def ttse__on_connected(self):
        self.session.ttsc__send_get_request(self.path, self.headers)


class ttHttpPost(_HttpClientBase):
    """One-shot HTTP POST Client."""
    def __init__(self, host, port, path, payload, headers=None, timeout=3, retries=3, **kwargs):
        super().__init__(host, port, path, headers=headers, timeout=timeout, retries=retries, **kwargs)
        self.path = path
        self.headers = headers
        self.payload = payload

    def ttse__on_connected(self):
        self.session.ttsc__send_post_request(self.path, self.payload, self.headers)


class ttHttpWebSocket(_HttpClientBase):
    """
    Persistent WebSocket Client.
    Overrides standard HTTP completion to maintain an active connection.
    """

    def __init__(self, host, port, path, headers=None, timeout=5, retries=3, **kwargs):
        super().__init__(host, port, path, headers=headers, timeout=timeout, retries=retries, **kwargs)
        self.path = path
        self.headers = headers if headers is not None else {}
        self.is_upgraded = False

    def ttse__on_connected(self):
        # Triggered by _HttpClientBase when the TCP connection is established
        self.log(f"Initiating WebSocket handshake for {self.path}")
        # Assuming the session has a method to format and send the handshake
        self.session.ttsc__send_ws_handshake(self.path, self.headers)

    def ttse__on_http_response(self, status, headers, body):
        # Override the base behavior which expects 200-299 and finishes the liquid
        if status == 101:
            self.is_upgraded = True
            self.log("WebSocket handshake successful. Upgraded to WS.")

            # Stop the initial connection timeout timer
            if self.tm:
                self.tm.finish()
                self.tm = None

            self._notify_ws_event('connected', None)
        else:
            self.log(f"WebSocket handshake failed. Status: {status}")
            self._notify_ws_event('failed', status)
            self.finish()

    def ttse__ws_rcv_data(self, data):
        # Sparkle called by the session when a WebSocket frame is received
        if self.is_upgraded:
            self._notify_ws_event('data', data)

    def ttsc__send_message(self, message):
        # Method for the base to send data out
        if self.is_upgraded:
            if self.session:
                self.session.ttsc__send_ws_frame(message)
        else:
            self.log("Cannot send message: WebSocket is not upgraded.")

    def _notify_ws_event(self, event_type, data):
        """Routes specific WS events to the parent base."""
        try:
            name = self.name.strip().lower().replace(" ", "_")
            sparkle_back = getattr(
                self.base, f"ttse__on_{name}_ws_{event_type}",
                getattr(self.base, f"ttse__on_ws_{event_type}", None)
            )

            if sparkle_back:
                sparkle_back(self, data)

        except AttributeError:
            raise AttributeError(f"{self.base} does not have a valid sparkle for {event_type}")
