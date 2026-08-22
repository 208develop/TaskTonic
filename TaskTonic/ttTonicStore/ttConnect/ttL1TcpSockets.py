import socket, errno

from TaskTonic import ttTonic, ttLog, ttTimerSingleShot
from .ttL0SelectorService import SelectorService

class ttL1TcpSocketHandler(ttTonic):
    def __init__(self, connection=None, **kwargs):

        self.selector_service = self.tt_mark_crucial(SelectorService())
        super().__init__(catalyst='networking_selector_service', **kwargs)

        if connection is None:
            raise ValueError('Connection must be specified')
        self.connection = connection

        # connection check and init
        if connection.get('transport', '') != 'tcp':
            raise ValueError('Connection transport must be tcp')

        # init
        self.comm_socket = None
        self.comm_addr = None
        self.retry = 0
        self.rcv_buf = b''
        self.send_buf = b''
        self.buffering_send = False

        self.host = connection['host']
        self.port = connection['port']

        conn_role = connection.get('role', '')

        if conn_role == 'server':
            raise ValueError('Server configuration not supported, use Server class instead')

        elif conn_role == 'client':
            self.to_state('init_client')

        elif conn_role == 'session':
            self.to_state('init_session')
        else:
            raise ValueError('Error in connection dict, unknown role')

    def ttse__on_start(self):
        pass

    def ttse_init_session__on_enter(self):
        listener = self.ledger.get_tonic_by_id(self.connection['session']['listener_id'])
        self.comm_addr = self.connection['session']['addr']
        self.comm_socket = listener.claim_client(self.comm_addr)
        self.selector_service.register(self.comm_socket, self)
        self.to_state('connected')

    def ttse_init_client__on_enter(self):
        self.log(f'Init client: connect to {self.host}:{self.port}')
        self.comm_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.comm_socket.setblocking(False)

        try:
            self.selector_service.register(self.comm_socket, self, wr=1)
            self.comm_socket.connect((self.host, self.port))
        except BlockingIOError as e:
            # Dit is het verwachte asynchrone gedrag: de verbinding is 'in progress'
            if e.errno == errno.EINPROGRESS or e.errno == errno.WSAEWOULDBLOCK:
                self.to_state('client_wait_for_connection')
            else:
                self.log(f"Blocking connection error: {e}")
                self.finish()
            return
        except Exception as e:
            # Vangt socket.gaierror (DNS fouten), ConnectionRefusedError, etc. af
            self.log(f"Connection failed (Network/DNS error): {e}")
            self.finish()
            return

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')

    def ttse_client_wait_for_connection__on_socket_wr(self):
        err = self.comm_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if err:
            import os
            self.log(f"Connection failed: {os.strerror(err)}")
            self.selector_service.unregister(self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None

            if self.retry > 3:
                self.finish()
            else:
                self.retry += 1
                self.to_state('wait_for_retry')
            return

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')

    def ttse_wait_for_retry__on_enter(self):
        self.log("Scheduling connection retry in 2 seconds...")
        ttTimerSingleShot(seconds=2, name='tm_retry')

    def ttse_wait_for_retry__on_tm_retry(self, _):
        self.log("Attempting to reconnect to the server...")
        self.to_state('init_client')

    def ttse_connected__on_enter(self):
        self.selector_service.modify(self.comm_socket, rd=1, wr=0)
        self._update_connection_active()

    def ttse_connected__on_socket_rd(self, data):
        if data:
            self.base.ttse__on_socket_data(data)
        else:
            self.finish()

    def ttse_connected__on_socket_wr(self):
        self._send(self.send_buf)

    def ttsc_connected__send(self, data):
        self._send(data)

    def ttsc_connected__send_data(self, bdata):
        if self.buffering_send:
            self.send_buf += bdata
        else:
            self._send(bdata)

    def _send(self, bdata):
        try:
            sent = self.comm_socket.send(bdata)
        except BlockingIOError:
            sent = 0

        if sent == len(bdata):
            self.send_buf = b''
            self.buffering_send = False
            self.selector_service.modify(self.comm_socket, wr=0)
        else:
            self.send_buf = bdata[sent:]
            self.buffering_send = True
            self.selector_service.modify(self.comm_socket, wr=1)

    def ttse_connected__on_exit(self):
        self.log(f'Disconnected from {self.comm_addr}')
        self._update_connection_lost()

    def ttse__on_finished(self):
        """Cleanup socket resources before allowing the tonic to complete."""
        if hasattr(self.base, 'ttse__on_socket_finished'):
            self.base.ttse__on_socket_finished()

        if self.comm_socket:
            self.selector_service.unregister(sock=self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None
            if self.connection['role'] == 'session':
                listener = self.ledger.get_tonic_by_id(self.connection['session']['listener_id'])
                if listener:
                    listener.release_client(self.comm_addr)

    #== Helper methods ===========================================================================================
    def _update_connection_active(self):
        if hasattr(self.base, 'ttse__on_connected'):
            self.base.ttse__on_connected()

    def _update_connection_lost(self):
        if hasattr(self.base, 'ttse__on_connection_lost'):
            self.base.ttse__on_connection_lost()
