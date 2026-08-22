
from TaskTonic import ttTonic, ttCatalyst, ttFormula, ttLog, ttTimerSingleShot, ttTimerRepeat
from TaskTonic.ttTonicStore.ttConnect import ttTcpServer
from TaskTonic.ttTonicStore.ttConnect import ttHttpPost, ttHttpGet

class DemoServer(ttCatalyst):
    """
    The L5 Web Server running in its own catalyst (process).
    From thre the real _DemoServer is started
    """

    def __init__(self, host, port, **kwargs):
        super().__init__(**kwargs)
        _DemoServer(host, port, **kwargs)

class _DemoServer(ttTcpServer):
    """
    Handles GET, POST and a secure Shutdown command.
    """

    def __init__(self, host, port, **kwargs):
        super().__init__(host=host, port=port, parser='http', **kwargs)
        self._simple_path_router = {
            'GET': {
                '/hello': 'ttse__on_http_get_hello',
            },
            'POST': {
                '/echo': 'ttse__on_http_post_echo',
                '/shutdown': 'ttse__on_http_post_shutdown',
            },
        }

    def ttse__on_start(self):
        super().ttse__on_start()
        self.log(f"DemoServer is now running and listening on {self.connection['host']}:{self.connection['port']}")
        self.log(self.ledger.sdump())

    def ttse__on_http_get_hello(self, session, path, headers):
        self.log("Received GET request on /hello")
        session.ttsc__send("Hello from TaskTonic Server!")
        session.ttsc__finish()

    def ttse__on_http_post_echo(self, session, path, headers, body):
        body_str = body
        if isinstance(body, bytes):
            body_str = body.decode('utf-8', errors='ignore')

        self.log(f"Received POST request on /echo. Body: '{body_str}'")
        session.ttsc__send(f"Echo response: {body_str}")
        session.ttsc__finish()

    def ttse__on_http_post_shutdown(self, session, path, headers, body):
        self.log(self.ledger.sdump())
        body_str = body
        if isinstance(body, bytes):
            body_str = body.decode('utf-8', errors='ignore')

        self.log(f"Received SHUTDOWN request. Payload: '{body_str}'")

        if body_str == "Yes i'm sure!":
            self.log("Shutdown payload verified. Initiating global application shutdown...")
            session.ttsc__send("Goodbye! Shutting down system.")
            session.ttsc__finish()

            # This triggers the graceful breakdown of the entire TaskTonic architecture
            self.finish()
        else:
            self.log("Invalid shutdown payload. Rejecting.")
            session.ttsc__send_error(400, "Bad Request", "Invalid payload")
            session.ttsc__finish()


class DemoGetClient(ttTonic):
    """Client that fires 3 sequential GET requests with a delay."""
    _tt_auto_finish_without_infusions = False

    def __init__(self, name=None, log_mode=None, catalyst=None):
        super().__init__(name, log_mode, catalyst)
        self.count = 0
        self.tm = None
        self.get = None

    def ttse__on_start(self):
        self.log("Starting GET demo sequence...")
        self.tm = ttTimerRepeat(1.5, name='tm_next')
        self.to_state('get_req')

    # == state: waiting ======================================================================================
    def ttse_waiting__on_tm_next(self, _):
        self.to_state('get_req')

    # == state: get_req =====================================================================================
    def ttse_get_req__on_enter(self):
        self.log(f"Sending GET request {self.count}/3...")
        self.get = ttHttpGet(name='get_hello', host='127.0.0.1', port=8080, path='/hello', timeout=1)
        self.count += 1

    def ttse_get_req__on_get_hello_result(self, client, result, status, data):
        data_str = data
        if isinstance(data, bytes):
            data_str = data.decode('utf-8', errors='ignore')

        self.log(f"GET Result -> {result.upper()} | Status: {status} | Data: {data_str}")

        self.get = None

        if self.count >= 3:
            self.log("GET demo sequence completed.")
            if hasattr(self.base, 'ttse__on_demo_completed'):
                self.base.ttse__on_demo_completed('GET')
            self.finish()
        else:
            self.to_state('waiting')

    def ttse_get_req__on_tm_next(self, _):
        self.log('Timed out waiting for HTTP response! Canceling get action.')
        if self.get:
            self.get.finish()

        self.get = None
        self.reenter_current_state()


class DemoPostClient(ttTonic):
    """Client that fires 3 sequential POST requests with a delay."""
    _tt_auto_finish_without_infusions = False

    def __init__(self, name=None, log_mode=None, catalyst=None):
        super().__init__(name, log_mode, catalyst)
        self.count = 0
        self.tm = None
        self.post = None

    def ttse__on_start(self):
        self.log("Starting POST demo sequence...")
        self.tm = ttTimerRepeat(1.5, name='tm_next')
        self.to_state('get_req')

    # == state: waiting ======================================================================================
    def ttse_waiting__on_tm_next(self, _):
        self.to_state('get_req')

    # == state: get_req =====================================================================================
    def ttse_get_req__on_enter(self):
        self.log(f"Sending POST request {self.count}/3...")
        payload_data = f"This is POST number {self.count}"
        self.post = ttHttpPost(name='post_echo', host='127.0.0.1', port=8080, path='/echo', payload=payload_data, timeout=1)
        self.count += 1

    def ttse_get_req__on_post_echo_result(self, client, result, status, data):
        data_str = data
        if isinstance(data, bytes):
            data_str = data.decode('utf-8', errors='ignore')
        self.log(f"POST Result -> {result.upper()} | Status: {status} | Data: {data_str}")

        self.post = None

        if self.count >= 3:
            self.log("POST demo sequence completed.")
            if hasattr(self.base, 'ttse__on_demo_completed'):
                self.base.ttse__on_demo_completed('POST')
            self.finish()
        else:
            self.to_state('waiting')

    def ttse_get_req__on_tm_next(self, _):
        self.log('Timed out waiting for HTTP response! Canceling post action.')
        self.post.finish()
        self.post = None
        self.reenter_current_state()


class DemoOrchestrator(ttTonic):
    """
    Manages the lifecycle of the demo.
    Starts the server, runs the clients, and triggers the shutdown.
    """

    def ttse__on_start(self):
        self.log("Booting Orchestrator...")
        self.completed_demos = 0

        # Start the server on a separate catalyst (simulating an independent process thread)
        self.log("Starting DemoServer on catalyst 'server_process'...")
        self.tt_mark_crucial(DemoServer(host='127.0.0.1', port=8080))

        # Give the server 1 second to bind to the port before unleashing the clients
        ttTimerSingleShot(seconds=1.0, name='tm_start_clients')

    def ttse__on_tm_start_clients(self, _):
        self.log("Server should be ready. Starting client tonics...")
        DemoGetClient()
        DemoPostClient()

    def ttse__on_demo_completed(self, demo_type):
        self.completed_demos += 1
        self.log(f"Received completion signal from {demo_type} demo ({self.completed_demos}/2).")

        if self.completed_demos >= 2:
            self.log("Both demos finished. Sending SHUTDOWN request...")
            ttHttpPost(
                host='127.0.0.1',
                port=8080,
                path='/shutdown',
                payload="Yes i'm sure!",
                name='shutdown'  # This routes the result to ttse__on_shutdown_result
            )

    def ttse__on_shutdown_result(self, client, result, status, data):
        data_str = data
        if isinstance(data, bytes):
            data_str = data.decode('utf-8', errors='ignore')

        self.log(f"Shutdown sequence triggered -> Server responded: {data_str}")
        self.finish()

class myCat(ttCatalyst):
    def ttse__on_start(self):
        ttTimerRepeat(seconds=10, name='tm_dump')

    def ttse__on_tm_dump(self, _):
        l = self.ledger.get_tonic_by_name("tt_log_service")
        if l:
            self.log(self.ledger.sdump())
        else:
            print(">>>>"+self.ledger.sdump())

class DemoApp(ttFormula):
    """The main entry point for the TaskTonic application."""

    def creating_formula(self):
        return {
            'tasktonic/project/name': 'HTTP Client/Server Demo',
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': ttLog.FULL,
        }

    def creating_main_catalyst(self):
        return myCat(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        DemoOrchestrator()


if __name__ == '__main__':
    app = DemoApp()
