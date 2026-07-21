import random
from TaskTonic import ttTonic, ttFormula, ttLog, ttTimerRepeat, ttTimerSingleShot
from TaskTonic.ttTonicStore.ttNetworking import TcpServer, TcpStrSocketHandler
from TaskTonic.ttTonicStore import ttDistiller, ttDistillerFormula



class ServerSession(ttTonic):
    """
    Handles an individual client connection.
    """

    def ttse__on_start(self):
        self.log("Session started. Binding to server queue...")
        # Attach to the existing server. The server will pair this handler
        # with the next incoming connection in its queue automatically.
        self.net = TcpStrSocketHandler(use_server='MyDemoServer')

    def ttse__on_socket_data(self, data):
        self.net.ttsc__send_data(f"Pong: {data}")

    def ttse__on_socket_finished(self):
        self.log("Client disconnected. Cleaning up session.")
        self.finish()


class ServerManager(ttTonic):
    """
    Manages the main server socket and spawns sessions for incoming clients.
    Also handles the 1-minute hard stop.
    """

    def ttse__on_start(self):
        self.log("Starting Server Manager...")

        # Start the TCP server and bind new connections to our local sparkle
        self.server = TcpServer(
            port=8888,
            max_clients=20,
            name='MyDemoServer',
            on_new_sparkle=self.ttsc__handle_new_connection
        )

        # Set the 60-second absolute deadline
        ttTimerSingleShot(seconds=20.0, name='tm_shutdown')

    def ttsc__handle_new_connection(self, addr):
        self.log(f"Manager received new connection from {addr}. Spawning session.")
        ServerSession()

    def ttse__on_tm_shutdown(self, info):
        self.log("Timeout reached. Shutting down entire demo.")
        self.log(self.ledger.sdump())
        self.finish()


class DemoClient(ttTonic):
    """
    A client that connects, ping-pongs, and drops off randomly.
    """

    def __init__(self, client_id, **kwargs):
        super().__init__(**kwargs)
        self.client_id = client_id
        self.ping_count = 0

    def ttse__on_start(self):
        self.log(f"Client {self.client_id} starting...")
        self.net = TcpStrSocketHandler(as_client=True, host='127.0.0.1', port=8888)

    def ttse__on_socket_connected(self, addr):
        self.log(f"Client {self.client_id} connected successfully.")
        self.to_state('active')

    def ttse_active__on_enter(self):
        # Ping the server every 1 second
        self.ping_tmr = ttTimerRepeat(seconds=1.0, name='tm_ping', sparkle_back=self.ttsc__ping)

        # Calculate random disconnect time between 5 and 15 seconds
        delay = random.uniform(5.0, 15.0)
        self.log(f"Client {self.client_id} will disconnect in {delay:.1f} seconds.")

        ttTimerSingleShot(seconds=delay, name='tm_disconnect', sparkle_back=self.ttsc__disconnect)

    def ttsc_active__ping(self, info):
        self.ping_count += 1
        self.net.ttsc__send_data(f"Ping {self.ping_count}")

    def ttse_active__on_socket_data(self, data):
        self.log(f"Client {self.client_id} received: {data}")

    def ttsc_active__disconnect(self, info):
        self.log(f"Client {self.client_id} execution time reached. Disconnecting.")
        self.ping_tmr.finish()

        # Calling finish on the network handler gracefully closes the socket
        self.net.ttsc__finish()
        self.finish()

    def ttse__on_socket_finished(self):
        self.finish()


class StressTestFormula(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', '10 Client Stress Test'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_starting_tonics(self):
        ServerManager(name="Manager")

        # Queue 10 clients. When the catalyst starts the loop,
        # they will instantly fire 10 simultaneous connection requests to the OS.
        for i in range(1):
            DemoClient(client_id=i + 1, name=f"Client_{i + 1}")

class DistStressTestFormula(StressTestFormula, ttDistillerFormula):
    pass


if __name__ == "__main__":
    _std_app = False

    if _std_app:
        app = StressTestFormula()

        print(f"After app ledger dump -> {app.ledger.sdump()}")

    else:
        app = DistStressTestFormula()
        distiller = app.ledger.get_tonic_by_name('tt_main_catalyst')

        trace = distiller.sparkle(contract = {
            'timeout': 100,
        })

        # Initialize the Markdown Report
        distiller.md_create(title="Networking tcp server multi client")

        distiller.md_add_txt("## Single run to finish")
        distiller.md_add_txt("Start app and run to the end. Watch trace for output."
                             "Only main catalyst is distilled. Network catalyst is not.")


        distiller.md_add_mermaid_flow(trace)
        distiller.md_add_trace_table(trace)
        distiller.md_add_probe_history(trace)

        print(distiller.md_get_output())
        print()
        print(' ----->>>> Copy app output and paste in markdown editor or https://markdownlivepreview.com/')

        distiller.teardown_test_environment()
