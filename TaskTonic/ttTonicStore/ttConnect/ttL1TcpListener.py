import socket, threading

from TaskTonic import ttTonic, ttLog, ttTimerSingleShot
from .ttL0SelectorService import SelectorService


class ttL1TcpListener(ttTonic):
    def __init__(self, connection=None, on_new_sparkle=None, **kwargs):
        self.selector_service = self.tt_mark_crucial(SelectorService())
        super().__init__(catalyst='networking_selector_service', **kwargs)

        self.connection = connection if connection is not None else {}

        if connection.get('role', '') != 'server':
            raise ValueError("Connection role for ttL1TcpListener must be 'server'")
        if connection.get('transport', '') != 'tcp':
            raise ValueError("Transport for ttL1TcpListener must be 'tcp'")

        addr = connection.get('addr', (None, None))
        self.port = connection.get('port', addr[1])
        self.host = connection.get('host', addr[0])
        if self.port is None or self.host is None:
            raise ValueError("Port and host must be specified for ttL1TcpListener")

        if 'server' not in connection:
            raise ValueError("Server configuration must be specified for ttL1TcpListener")

        server = connection['server']
        self.max_clients = server.get('max_clients')
        self.max_os_listen = server.get('max_os_listen')
        self.close_after_last_socket = server.get('close_after_last_socket', False)

        if self.max_os_listen is None:
            self.max_os_listen = 1 if self.max_clients and self.max_clients == 1 else 511
        self.max_reached = False

        self.server_socket = None
        self.clients = {}
        self.on_new_sparkle = on_new_sparkle

    def ttse__on_start(self):
        self.log(f'Init listener: {self.host}:{self.port}')
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(self.max_os_listen)
        self.server_socket.setblocking(False)
        self.selector_service.register(self.server_socket, self, rd=1, mode=2, rd_sparkle=self.ttse__on_incoming_connection)

    def ttse__on_incoming_connection(self, conn, addr):
        self.log(f'New client {addr[0]}:{addr[1]} connected to listener {self.host}:{self.port}')

        self.clients[addr] = {
            'conn': conn,
        }

        session_connection = {
            'role': 'session',
            'transport': 'tcp',
            'parser': self.connection.get('parser'),
            'host': self.host,
            'port': self.port,
            'addr': (self.host, self.port),
            'session': {
                'addr': addr,
                'listener_id': self.id,
            },
            'timeout': self.connection.get('timeout'),
        }

        if self.on_new_sparkle: self.on_new_sparkle(session_connection)

        if len(self.clients) == self.max_clients:
            self.log(f'Listener {self.host}:{self.port} reached max clients ({self.max_clients})')
            self.selector_service.modify(self.server_socket, rd=0)
            self.max_reached = True

    def ttsc__recheck_max_clients(self):
        client_cnt = len(self.clients)
        if self.close_after_last_socket and client_cnt ==0:
            self.log(f'Listener {self.host}:{self.port} closed after last client')
            self.finish()
            return

        if self.max_reached and client_cnt < self.max_clients:
            self.log(f'Listener {self.host}:{self.port} reopened for new clients')
            self.selector_service.modify(self.server_socket, rd=1)
            self.max_reached = False

    def ttse__on_finished(self):
        self.selector_service.unregister(sock=self.server_socket)
        self.server_socket.close()
        for client in self.clients.values():
            client['conn'].close()

    # == Client admin ======================================================================================
    def release_client(self, addr):
        if self.catalyst.thread_id != threading.get_ident():
            raise RuntimeError("Must be called from L1 tonic in the selector service thread")

        client_admin = self.clients.pop(addr, None)
        if client_admin is None: return

        conn = client_admin['conn']
        conn.close()

        if self.max_reached: self.ttsc__recheck_max_clients()

    def claim_client(self, addr):
        if self.catalyst.thread_id != threading.get_ident():
            raise RuntimeError("Must be called from L1 tonic in the selector service thread")

        client_admin = self.clients.get(addr)
        if client_admin is None: return None
        if client_admin.get('claimed', False): return None
        client_admin['claimed'] = True

        return client_admin['conn']
