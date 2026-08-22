from TaskTonic import ttTonic
from .ttL1TcpSockets import ttL1TcpSocketHandler


class ttL2HttpParser(ttTonic):
    """
    L2 Protocol Handler for HTTP traffic.
    Transforms byte streams into structured headers and payload using native states.
    Supports both 'server' (Request parsing) and 'client' (Response parsing) roles.
    Includes WebSocket unframing when upgraded.
    """

    def __init__(self, connection=None, **kwargs):
        super().__init__(**kwargs)
        if connection is None:
            raise ValueError("Connection must be provided")

        self.connection = connection
        self.is_client = (self.connection.get('role') == 'client')

        self.socket = self.tt_mark_crucial(ttL1TcpSocketHandler(connection=self.connection))
        self.request_buffer = b''
        self.max_buffer_size = 8192
        self.current_headers = {}
        self.current_method = ''
        self.current_path = ''
        self.current_status = 0
        self.expected_body_length = 0

        # DataFrame parsing state for WebSockets
        self.ws_opcode = None

        self.to_state('headers')

    def ttse__on_socket_data(self, data):
        """Receives raw byte chunks from the L1 transport layer."""
        if not data:
            return

        self.request_buffer += data

        if len(self.request_buffer) > self.max_buffer_size:
            self.log("Buffer limit exceeded. Closing connection.")
            self.ttse__on_connection_lost()
            self.finish()
            return

        self.ttsc__process_buffer()

    # ==========================================
    # HTTP: HEADERS STATE
    # ==========================================
    def ttse_headers__on_enter(self):
        """Reset header variables upon entering the headers state."""
        self.expected_body_length = 0
        self.current_headers = {}
        self.current_status = 0
        self.current_method = ''
        self.current_path = ''

    def ttsc_headers__process_buffer(self):
        """Processes the buffer state machine for headers."""
        if b'\r\n\r\n' in self.request_buffer:
            headers_raw, remaining_data = self.request_buffer.split(b'\r\n\r\n', 1)
            self.request_buffer = remaining_data

            header_text = headers_raw.decode('utf-8', errors='ignore')
            lines = header_text.split('\r\n')

            if len(lines) == 0:
                return

            request_line = lines[0].split(' ', 2)
            if len(request_line) >= 2:
                if not self.is_client:
                    # Server mode: GET /path HTTP/1.1
                    self.current_method = request_line[0]
                    self.current_path = request_line[1]
                else:
                    # Client mode: HTTP/1.1 200 OK
                    status_str = request_line[1]
                    if status_str.isdigit():
                        self.current_status = int(status_str)
                    else:
                        self.current_status = 0

            for line in lines[1:]:
                if ':' in line:
                    key, value = line.split(':', 1)
                    self.current_headers[key.strip().lower()] = value.strip()

            content_length_str = self.current_headers.get('content-length', '0')
            if content_length_str.isdigit():
                self.expected_body_length = int(content_length_str)
            else:
                self.expected_body_length = 0

            self.to_state('body')
            self.ttsc__process_buffer()

    # ==========================================
    # HTTP: BODY STATE
    # ==========================================
    def ttsc_body__process_buffer(self):
        """Processes the buffer state machine for the payload body."""
        if len(self.request_buffer) >= self.expected_body_length:
            body_data = self.request_buffer[:self.expected_body_length]
            self.request_buffer = self.request_buffer[self.expected_body_length:]

            if not self.is_client:
                # Server routing
                if hasattr(self.base, 'ttse__on_l2_http_request'):
                    self.base.ttse__on_l2_http_request(
                        self.current_method,
                        self.current_path,
                        self.current_headers,
                        body_data
                    )
            else:
                # Client routing
                if hasattr(self.base, 'ttse__on_l2_http_response'):
                    self.base.ttse__on_l2_http_response(
                        self.current_status,
                        self.current_headers,
                        body_data
                    )

            self.to_state('headers')
            self.ttsc__process_buffer()

    # ==========================================
    # WEBSOCKET STATE (Upgraded Protocol)
    # ==========================================
    def ttsc__upgrade_to_web_socket(self):
        """Command called by L3 when the HTTP 101 Handshake is complete."""
        self.to_state('websocket')

    def ttsc_websocket__process_buffer(self):
        """Parses incoming WebSocket frames, handles unmasking, and delivers payload."""
        # A minimal WebSocket frame is 2 bytes long
        while len(self.request_buffer) >= 2:
            # First byte: FIN bit and Opcode
            b1 = self.request_buffer[0]
            fin = b1 & 0x80
            opcode = b1 & 0x0F

            # Second byte: Mask bit and Payload Length
            b2 = self.request_buffer[1]
            masked = b2 & 0x80
            payload_length = b2 & 0x7F

            header_length = 2

            # Determine actual payload length if extended
            if payload_length == 126:
                if len(self.request_buffer) < 4:
                    return  # Wait for more data
                payload_length = int.from_bytes(self.request_buffer[2:4], 'big')
                header_length = 4
            elif payload_length == 127:
                if len(self.request_buffer) < 10:
                    return  # Wait for more data
                payload_length = int.from_bytes(self.request_buffer[2:10], 'big')
                header_length = 10

            # If masking is used, the next 4 bytes are the masking key
            masks = None
            if masked:
                if len(self.request_buffer) < header_length + 4:
                    return  # Wait for more data
                masks = self.request_buffer[header_length:header_length + 4]
                header_length += 4

            # Check if we have the full payload in the buffer
            if len(self.request_buffer) < header_length + payload_length:
                return  # Frame incomplete, wait for more data

            # Extract the raw payload
            raw_payload = self.request_buffer[header_length:header_length + payload_length]

            # Slice the buffer to prepare for the next frame
            self.request_buffer = self.request_buffer[header_length + payload_length:]

            # Close connection opcode (0x8)
            if opcode == 0x8:
                self.ttse__on_connection_lost()
                self.finish()
                return

            # Ping opcode (0x9) -> Send Pong
            if opcode == 0x9:
                pong_frame = bytearray([0x8A, payload_length])
                if payload_length > 0:
                    pong_frame.extend(raw_payload)
                self.ttsc__send_data(bytes(pong_frame))
                continue

            # Unmask the payload if required (client to server MUST be masked)
            decoded = bytearray(payload_length)
            if masked:
                for i in range(payload_length):
                    decoded[i] = raw_payload[i] ^ masks[i % 4]
            else:
                decoded = bytearray(raw_payload)

            # Send text frames (opcode 1) or binary frames (opcode 2) up to L3
            if opcode in (0x1, 0x2):
                if hasattr(self.base, 'ttse__on_l2_ws_data'):
                    # Depending on your L3 implementation, you might want to decode text frames here
                    # But providing the raw bytes/string up to L3 is safest.
                    data_to_send = decoded.decode('utf-8', errors='ignore') if opcode == 0x1 else bytes(decoded)
                    self.base.ttse__on_l2_ws_data(data_to_send)

    # ==========================================
    # CORE L1 COMMUNICATION
    # ==========================================
    def ttsc__send(self, data):
        self.socket.ttsc__send(data)

    def ttsc__send_data(self, data):
        """Alternative naming used by WebSocket L3."""
        self.socket.ttsc__send(data)

    def ttse__on_connected(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def ttse__on_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()
