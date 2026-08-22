from TaskTonic import *
from TaskTonic.ttTonicStore.ttConnect import ttTcpServer

class MyServer(ttTcpServer):

    def __init__(self,
                 host, port,
                 parser='http',
                 max_clients=-1, max_os_listen=None,
                 timeout=None,
                 close_after_last_socket=False, **kwargs):
        super().__init__(host, port, parser, max_clients, max_os_listen, timeout, close_after_last_socket, **kwargs)

        self._simple_path_router = {
            'GET': {
                '/hello': 'ttse__on_http_get_hello',
                '/ledger': 'ttse__on_http_get_ledger',
                '/': 'ttse__on_http_get_file',
            },
        }

    def ttse__on_http_get_hello(self, session, path, headers):
        self.log(f'HTTP GET HELLO')
        session.ttsc__send('Hello World!!')

    def ttse__on_http_get_ledger(self, session, path, headers):
        self.log(f'HTTP GET LEDGER')
        session.ttsc__send(self.ledger.sdump())

    def ttse__on_http_get_file(self, session, path, headers):
        self.log(f'HTTP FILE {path}')
        s= path.rsplit('.', 1)
        ext = '' if len(s)==1 else s[1]
        if ext == 'html':
            session.ttsc__send('<html><head></head><body>SOME HTML</body></html>')
        else:
            session.ttsc__send_error(404)

    def ttse__on_http_post(self, session, path, headers, body):
        self.log(f'HTTP POST {path}')
        session.ttsc__send('Hello, World!')




class App(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/project/name': 'ttConnect Http Server',
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': ttLog.FULL,
        }

    def creating_starting_tonics(self):
        # Start both systems. They run perfectly alongside each other on the same Catalyst.
        MyServer(host='0.0.0.0', port=8080)

app = App()
