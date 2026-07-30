import socket
import errno
import struct
import pickle
from TaskTonic import ttTonic, ttLog, ttTimerSingleShot
from .ttSelectorService import SelectorService

def _get_networking_selector_service():
    from TaskTonic import ttLedger
    ledger = ttLedger()
    nss = ledger.get_service_by_name('networking_selector_service')
    if not nss:
        nss = SelectorService(catalyst=-1, log_mode=ttLog.QUIET)
    return nss

class TcpServer:
    # Launching class for a TCP server
    #   select the service depending on de host and port
    def __new__(cls, port=-1, host='0.0.0.0', name=None, max_clients=1, on_new_sparkle=None, **kwargs):
        if name is None:
            name = f"tcp_server_{host.replace('.', '_').replace(':', '_')}:{port}"
        return _TcpServer(port=port, host=host, name=name, max_clients=max_clients, on_new_sparkle=on_new_sparkle, **kwargs)

    def __init__(self, port=-1, host='0.0.0.0', name=None, max_clients=1, on_new_sparkle=None, **kwargs):
        pass


class _TcpServer(ttTonic):
    _tt_is_service = True

    def __init__(self, port=-1, host='0.0.0.0', name=None, max_clients=1, on_new_sparkle=None, **kwargs):
        nss = _get_networking_selector_service()
        super().__init__(name=name, catalyst=nss.catalyst, **kwargs)

        if port == -1:
            raise ValueError("Port must be specified for server")

        self.port = port
        self.host = host
        self.max_clients = max_clients
        self.server_socket = None
        self.socket_queue = []
        self.socket_handler_queue = []
        self.on_new_sparkle = on_new_sparkle

    def _tt_post_init_action(self):
        super()._tt_post_init_action()
        self.selector_handler = SelectorService()

    def _tt_init_service_base(self, base, *args, on_new_sparkle=None, **kwargs):
        if isinstance(base, TcpSocketHandler):
            self.ttse__on_new_socket_handler(base, on_new_sparkle)

    def ttse__on_start(self):
        self.log(f'Init server: {self.host}:{self.port}')
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(self.max_clients)
        self.server_socket.setblocking(False)
        self.to_state('server_wait_for_connection')
        self.selector_handler.register(self.server_socket, self, rd=1, mode=2, rd_sparkle=self.ttse__on_new_connection)

    def ttse__on_new_connection(self, conn, addr):
        # check is base (ie a session manager) wants a notification on new connection
        if self.on_new_sparkle: self.on_new_sparkle(addr)
        if self.socket_handler_queue:
            sh, on_new_sparkle = self.socket_handler_queue.pop(0)
            self.log(f'New connection for {self.name}: {addr} to {sh.name}')
            on_new_sparkle(conn, addr)
        else:
            self.log(f'New connection for {self.name}: {addr} in queue')
            self.socket_queue.append((conn, addr))

    def ttse__on_new_socket_handler(self, sh, on_new_sparkle=None):
        if on_new_sparkle is None:
            on_new_sparkle = getattr(sh, 'ttse__on_new_server_connection', None)
            if on_new_sparkle is None:
                on_new_sparkle = getattr(sh, f'ttse__on_new_{self.name}_connection', None)
                if on_new_sparkle is None:
                    raise RuntimeError(f'Handler {sh.name} does not have a sparkle to handle new server connection')

        if self.socket_queue:
            conn, addr = self.socket_queue.pop(0)
            self.log(f'Queued connection for {self.name}: {addr} to {sh.name}')
            on_new_sparkle(conn, addr)
        else:
            self.log(f'Queued socket handler for {self.name}: {sh.name}')
            self.socket_handler_queue.append((sh, on_new_sparkle))

    def ttse__on_finished(self):
        self.selector_handler.unregister(sock=self.server_socket)
        self.server_socket.close()
        for conn, _ in self.socket_queue: conn.close()



class TcpSocketHandler(ttTonic):
    def __init__(self, as_server=None, as_client=None, use_server=None,
                 host=None, port=None, **kwargs):

        nss = _get_networking_selector_service()
        super().__init__(catalyst=nss.catalyst, **kwargs)

        self.comm_socket = None
        self.comm_addr = None
        self.retry = 0
        self.rcv_buf = b''
        self.send_buf = b''
        self.buffering_send = False

        self.host = host
        self.port = port

        self.server = None
        if use_server is not None:
            self.server = TcpServer(name=use_server)
            self.as_server = True
        elif as_server is not None and as_server:
            if host is None or port is None:
                raise ValueError('host and port must be specified when as_server is True')
            self.server = TcpServer(host=host, port=port, max_clients=1)
            self.as_server = True
        elif as_client is not None and as_client:
            self.as_server = False
        else:
            raise ValueError('Wrong configuration of as_server, as_client and use_server')

    def _tt_post_init_action(self):
        super()._tt_post_init_action()
        self.selector_handler = SelectorService()

    def ttse__on_start(self):
        st_init = 'server_wait_for_connection' if self.as_server else 'init_client'
        self.log(st_init)
        self.to_state(st_init)
        self.ttsc__start_init()

    def ttse__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status(self.get_active_state())

    def ttse_server_wait_for_connection__on_new_server_connection(self, conn, addr):
        self.comm_socket = conn
        self.comm_addr = addr
        self.to_state('connected')
        self.selector_handler.register(self.comm_socket, self, rd=1)


    def ttsc_init_client__start_init(self):
        self.log(f'Init client: connect to {self.host}:{self.port}')
        self.comm_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.comm_socket.setblocking(False)

        try:
            self.selector_handler.register(self.comm_socket, self, wr=1)
            self.comm_socket.connect((self.host, self.port))
        except BlockingIOError as e:
            if e.errno == errno.EINPROGRESS or e.errno == errno.WSAEWOULDBLOCK:
                self.to_state('client_wait_for_connection')
                return
            else:
                raise e

        self.comm_addr = f'{self.host}:{self.port}'
        self.to_state('connected')
        self.selector_handler.modify(self.comm_socket, rd=1, wr=0)

    def ttse_client_wait_for_connection__on_socket_wr(self):
        err = self.comm_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if err:
            import os
            self.log(f"Connection failed: {os.strerror(err)}")
            self.selector_handler.unregister(self.comm_socket)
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
        self.selector_handler.modify(self.comm_socket, rd=1, wr=0)

    def ttse_wait_for_retry__on_enter(self):
        self.log("Scheduling connection retry in 2 seconds...")
        ttTimerSingleShot(seconds=2, name='tm_retry')

    def ttse_wait_for_retry__on_tm_retry(self, _):
        self.log("Attempting to reconnect to the server...")
        self.to_state('init_client')
        self.ttsc__start_init()

    def ttse_connected__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('connected')
        if hasattr(self.base, 'ttse__on_socket_connected'):
            self.base.ttse__on_socket_connected(self.comm_addr)

    def ttse_connected__on_socket_rd(self, data):
        if data:
            for d in self.rcv_data_conversion(data):
                self.base.ttse__on_socket_data(d)
        else:
            self.comm_socket = None
            if hasattr(self.base, 'ttse__on_socket_status'):
                self.base.ttse__on_socket_status('disconnected')

            if hasattr(self.base, 'ttse__on_disconnected'):
                self.base.ttse__on_disconnected()

            self.finish()

    def ttse_connected__on_socket_wr(self):
        self._send(self.send_buf)

    def ttsc_connected__send_data(self, data):
        bdata = self.send_data_conversion(data)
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
            self.selector_handler.modify(self.comm_socket, wr=0)
        else:
            self.send_buf = bdata[sent:]
            self.buffering_send = True
            self.selector_handler.modify(self.comm_socket, wr=1)

    def ttse_connected__on_exit(self):
        self.log(f'Disconnected from {self.comm_addr}')

    def send_data_conversion(self, bdata):
        return bdata

    def rcv_data_conversion(self, bdata):
        return [bdata]

    def ttse__on_finished(self):
        """Cleanup socket resources before allowing the tonic to complete."""
        if hasattr(self.base, 'ttse__on_socket_finished'):
            self.base.ttse__on_socket_finished()

        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('finished')

        if self.comm_socket:
            self.selector_handler.unregister(sock=self.comm_socket)
            self.comm_socket.close()
            self.comm_socket = None


class TcpStrSocketHandler(TcpSocketHandler):
    def send_data_conversion(self, str_data):
        if not isinstance(str_data, str):
            raise TypeError('Data must be a string')
        return str_data.encode('utf-8')

    def rcv_data_conversion(self, bdata):
        return [bdata.decode('utf-8', errors='replace')]


class TcpDictSocketHandler(TcpSocketHandler):
    def send_data_conversion(self, dict_data):
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')
        pdict = pickle.dumps(dict_data)
        return b'' + struct.pack('!I', len(pdict)) + pdict

    def rcv_data_conversion(self, bdata):
        dicts = []
        self.rcv_buf += bdata
        while len(self.rcv_buf) > 4:
            plen = struct.unpack('!I', self.rcv_buf[:4])[0]
            if len(self.rcv_buf) < plen + 4:
                break
            dicts.append(pickle.loads(self.rcv_buf[4:plen + 4]))
            self.rcv_buf = self.rcv_buf[plen + 4:]
        return dicts
