from TaskTonic import ttTonic, ttLog
from .ttL1TcpListener import ttL1TcpListener


class ttTcpServer(ttTonic):
    _tt_auto_finish_without_infusions = False
    _simple_path_router = None

    def __init__(
        self,
        host, port,
        parser='http',
        max_clients=-1, # no limit
        max_os_listen=None, # None creates default 1 when max_clients == 1, else 511
        timeout=None,
        close_after_last_socket = False,
        **kwargs
    ):
        super().__init__(**kwargs)

        if isinstance(timeout, int):
            timeout = (timeout, timeout)
        elif isinstance(timeout, (tuple, list)):
            timeout = (timeout[0], timeout[1])
        else:
            timeout = (30, 30)

        self.connection = {
            'role': 'server',
            'transport': 'tcp',
            'parser': parser,
            'host': host,
            'port': port,
            'addr': (host, port),
            'server': {
                'max_clients': max_clients,
                'max_os_listen': max_os_listen if max_os_listen is not None else 1 if max_clients == 1 else 511,
                'close_after_last_socket': close_after_last_socket
            },
            'timeout': timeout,
        }
        self.listener = None

    def ttse__on_start(self):
        self.log(f"Init {self.connection['role']} server: {self.connection['host']}:{self.connection['port']}")
        self.listener = ttL1TcpListener(connection=self.connection, on_new_sparkle=self.ttse__on_new_session)

    def ttse__on_new_session(self, connection):
        if hasattr(self.base, 'ttse__on_new_session'): # delegate to base server
            self.base.ttse__on_new_session(connection)
        else: # simple server, handles sessions events by itself
            ttTcpSimpleSession(connection=connection, path_router=self._simple_path_router)


class ttTcpSession(ttTonic):
    def __init__(self, connection, path_router=None, **kwargs):
        super().__init__(**kwargs)
        self.connection = connection
        if path_router is None and self.connection['parser'] == 'http':
            self.path_router = {
                'GET': {
                    '/': 'ttse__on_http_get_file',
                },
            }
        else:
            self.path_router = path_router

    def _ttss__tonic_startup(self):
        super()._ttss__tonic_startup()

        # add to system sparkle, this hold on_start clean
        addr = self.connection['session']['addr']
        self.log(f'New session {addr[0]}:{addr[1]}')
        self.session = self.tt_mark_crucial(self._start_new_session(connection=self.connection))

    def ttse__on_start(self):
        pass

    # == Session commands ===============================================================================
    def ttsc__send(self, data, status=200, headers=None):
        self.session.ttsc__send(data, status=status, headers=headers)

    def ttsc__send_error(self, err_code, err_mess=None, data=None):
        self.session.ttsc__send_error(err_code, err_mess, data)

    # == Session api to handle ==========================================================================
    # def ttse__on_http_get(self, path, headers): pass
    # def ttse__on_http_post(self, path, headers, body): pass
    # def ttse__ws_connected(self, path): pass
    # def ttse__ws_disconnected(self, path): pass
    # def ttse__ws_rcv_data(self, path, data): pass

    # == Path router ====================================================================================
    def ttse__on_http_req(self, method, path, headers, data):
        if method not in self.path_router:
            self.log(f'HTTP {method} not implemented')
            self.ttsc__send_error(405)
            self.ttsc__finish()
            return

        path_router = self.path_router[method]

        # Scan the router for a matching prefix
        for prefix, handler_name in path_router.items():
            if path.startswith(prefix):
                # Safely get the method from the base (MyServer)
                handler_method = getattr(self, handler_name, getattr(self.base, handler_name, None))

                if handler_method:
                    self.log(f'HTTP {method} {path} -> {handler_name}')
                    # Pass the method along so _routed_sparkle knows the exact signature required
                    self._routed_sparkle(handler_method, method, path, headers, data)
                    return

        # No valid path found for method
        self.log(f'HTTP {method} {path} not found')
        self.ttsc__send_error(404)
        self.ttsc__finish()

    def _routed_sparkle(self, handler_method, method, path, headers, data):
        # We explicitly check the HTTP method, NOT whether 'data' contains bytes
        if method in ['POST', 'PUT', 'PATCH']:
            handler_method(self, path, headers, data)
        else:
            handler_method(self, path, headers)


    # == Helpers =====================================================================================
    def _start_new_session(self, *args, **kwargs):
        from .ttL3HttpProtocol import ttL3HttpProtocol
        sessions = {
            'http': ttL3HttpProtocol,
            'transparent': None,
            'str': None,
            'dict': None,
        }
        session_type = sessions[self.connection['parser']]
        return session_type(*args, **kwargs)


class ttTcpSimpleSession(ttTcpSession):
    # == Session api to handle ==========================================================================
    #  adds session to api, to send back data

    def ttse__ws_connected(self, path):
        raise NotImplementedError('Simple server does not support WebSocket')

    def ttse__ws_disconnected(self, path):
        raise NotImplementedError('Simple server does not support WebSocket')

    def ttse__ws_rcv_data(self, path, data):
        raise NotImplementedError('Simple server does not support WebSocket')