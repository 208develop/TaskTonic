# TaskTonic Examples

## `File: examples\main.py`
```python
from TaskTonic import *
from TaskTonic.ttLoggers import ttScreenLogService


class MyService(ttTonic):
    _tt_is_service = "my_service"
    _tt_base_liquid = True

class MyProcess(ttTonic):
    def __init__(self, dup_at=0):
        super().__init__()
        self.dup_at = dup_at

    def ttse__on_start(self):
        self.log('Started')
        self.srv = MyService()
        self._tts__process(0)

    def _tts__process(self, count):
        count += 1
        self.log(f'Processing {count}')
        if count == 10:
            self.finish()
            pass
        else:
            if count == self.dup_at:
                self.log('duplicate')
                MyProcess(dup_at=0)
            self._tts__process(count)

    def ttse__on_finished(self):
        self.log('Finished')
        s = self.ledger.sdump()
        self.log(s)



class MyMachine(ttTonic):
    def ttse__on_start(self):
        self.srv = MyService()
        self.to_state('init')
        self.step_tmr = ttTimerRepeat(.5, name='stepper', sparkle_back=self.ttsc__step)
        self.disp_tmr = ttTimerRepeat(1, name='display', sparkle_back=self.ttsc__disp)

    def _ttss__main_catalyst_finished(self):
        pass # compleets catalyst after main catalyst stopped

    def ttsc__disp(self, timer_info):
        self.log(f'Called by: {ttSparkleStack().source}')

    def ttse__on_enter(self):
        self.log(f'Entering state {self.get_current_state_name()}')

    def ttse__on_exit(self):
        self.log(f'Exiting state {self.get_current_state_name()}')

    def ttsc_init__step(self, timer_info):
        self.log(f'timer info: {timer_info}')
        self.to_state('s1')

    def ttsc_s1__step(self, timer_info):
        self.to_state('s2')
    def ttsc_s2__step(self, timer_info):
        self.to_state('s3')
    def ttsc_s3__step(self, timer_info):
        self.log('Logging in state 4')
        self.to_state('s4')
    def ttsc_s4__step(self, timer_info):
        self.step_tmr.stop()
        self.finish()

    def ttse__on_finished(self):
        self.log('Finished')

class myMixDrink(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'DEMO PROJECT'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_starting_tonics(self):
        p=MyProcess(dup_at=3)
        m=MyMachine()#log_mode='quiet')
#
if __name__ == "__main__":
    myMixDrink()

```

## `File: examples\TrafficLigthSimulationByGemini.py`
```python
# traffic_light_simulation.py

from TaskTonic import *


class TrafficLight(ttTonic):
    """
    A Tonic that simulates a traffic light state machine.
    It cycles through red, green, and yellow states using timers.
    """

    def __init__(self, red_duration=5, green_duration=5, yellow_duration=2):
        # Store the duration for each light state
        self.durations = {
            'red': red_duration,
            'green': green_duration,
            'yellow': yellow_duration
        }
        self.timer = None
        super().__init__()

    def ttse__on_start(self):
        """
        Event sparkle: Called automatically when the Tonic starts.
        We begin the cycle by transitioning to the 'red' state.
        """
        self.log("Traffic light is starting up...")
        self.to_state('red')
        # self.timer = ttTimerPausing(2, sparkle_back=self.ttsc__change_state)

    def ttse__on_enter(self):
        """
        Event sparkle: Called automatically when entering ANY state.
        This is the perfect place to turn the light 'ON' and start the timer for the state's duration.
        """
        current_state = self.get_current_state_name()
        duration = self.durations.get(current_state, 1)  # Default to 1 sec if not found

        self.log(f"Light is now ON: {current_state.upper()}")

        # Create a single-shot timer that will fire when this state should end.
        # Its callback will trigger the state change.
        ttTimerSingleShot(seconds=duration, sparkle_back=self.ttsc__change_state)


    def ttse__on_exit(self):
        """
        Event sparkle: Called automatically when leaving ANY state.
        This is where we turn the light 'OFF'.
        """
        current_state = self.get_current_state_name()
        self.log(f"Light is now OFF: {current_state.upper()}")

    # --- State Transition Sparkles ---
    # These are called by the timer when a state's duration is over.

    def ttsc_red__change_state(self, timer_info):
        """Command sparkle: When in 'red' state, the timer expiration triggers a move to 'green'."""
        self.to_state('green')

    def ttsc_green__change_state(self, timer_info):
        """Command sparkle: When in 'green' state, the timer expiration triggers a move to 'yellow'."""
        self.to_state('yellow')

    def ttsc_yellow__change_state(self, timer_info):
        """Command sparkle: When in 'yellow' state, the timer expiration triggers a move back to 'red'."""
        self.to_state('red')  # Loop back to the beginning
        self.finish()

    def ttse__on_finished(self):
        """Event sparkle: Called automatically when the Tonic is finished."""
        self.log("Traffic light is shutting down.")


class TrafficLightSimulation(ttFormula):
    """
    The Formula to set up and launch the traffic light simulation.
    """

    def creating_formula(self):
        return {
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': 'full',
        }

    # def creating_main_catalyst(self):
    #     pass

    def creating_starting_tonics(self):
        """
        This method is called by the framework to create the initial Tonics.
        We create one instance of our TrafficLight.
        """
        TrafficLight(red_duration=5, green_duration=5, yellow_duration=2)


# --- Main execution block ---
if __name__ == "__main__":
    # This creates an instance of our Formula, which automatically
    # sets up the ledger, creates the catalyst, creates our TrafficLight tonic,
    # and starts the main execution loop.
    TrafficLightSimulation()
```

## `File: examples\py_to_test_stuf_and_trow_away.py`
```python
class AccessDeniedDescriptor:
    """Deze klasse vervangt elk opgeschoond attribuut."""

    def __init__(self, attr_name, object_name):
        self.attr_name = attr_name
        self.object_name = object_name

    def _raise(self):
        raise RuntimeError(
            f"Accessing '{self.attr_name}' in finished liquid '{self.object_name}'"
        )

    def __get__(self, instance, owner):
        self._raise()

    def __set__(self, instance, value):
        self._raise()

    # Deze methodes vangen ook pogingen tot 'data['test']' op
    def __getitem__(self, key):
        self._raise()

    def __setitem__(self, key, value):
        self._raise()


class Nutshell:
    def __init__(self, id, name, parent_callback):
        self.__dict__['_id'] = id
        self.__dict__['_name'] = name
        self.__dict__['_parent_callback'] = parent_callback

    def __getattribute__(self, name):
        # Sta interne toegang toe
        if name in ['id', 'name', '_parent_callback', '__dict__', '_id', '_name']:
            return super().__getattribute__(name)

        # Geef de descriptor terug die direct een fout werpt bij benadering
        return AccessDeniedDescriptor(name, self._name)

    def __setattr__(self, name, value):
        # Vang alle schrijf-pogingen direct af
        raise RuntimeError(f"Accessing '{name}' in finished liquid '{self._name}'")


class Child:
    def __init__(self, id, name, data, parent_callback):
        self.id = id
        self.name = name
        self.data = data
        self.parent_callback = parent_callback

    def detach(self):
        name = self.name
        cb = self.parent_callback

        # Ruim geheugen op
        self.__dict__.clear()

        # Herstel minimale staat
        self.__dict__['_id'] = -1
        self.__dict__['_name'] = name
        self.__dict__['_parent_callback'] = cb

        # Transformeer
        self.__class__ = Nutshell


# --- TEST ---
worker = Child(1, "Worker_01", {"secret": "data"}, print)
worker.detach()

# Test benadering
try:
    print(worker.data)
except RuntimeError as e:
    print(e)

# Test assignment (worker.data['test'] = 1)
try:
    worker.data['test'] = 1
except RuntimeError as e:
    print(e)

worker.data['test'] = 1
```

## `File: examples\binding_demo.py`
```python
from TaskTonic import *
import json


class L(ttLiquid):
    pass

class T(ttTonic):
    def ttse__on_start(self):
        S()
        pass

    def ttsc__bindings_in_row(self, cnt):
        self.log(f'Create {cnt} bindings as row')
        t =T()
        self.log(self.infusions)
        cnt -= 1
        if cnt > 0:
            t.ttsc__bindings_in_row(cnt)

class S(ttTonic):
    _tt_is_service = 'demo_service'
    pass

class Demo(ttTonic):
    def log_ledger(self):
        self.log('== LEDGER ==')
        self.log(json.dumps(self.ledger.records, indent=4))

    def ttse__on_start(self):
        S()
        self.log('== Binding at Tonic level ==')
        self.ttsc__4bindings_in_self()

    def ttsc__4bindings_in_self(self):
        self.log('Create 4 bindings in self')
        for i in range(4):
            T()
        self.log(self.infusions)
        self.ttsc__bindings_in_row(4)

    def ttsc__bindings_in_row(self, cnt):
        self.log(f'Create {cnt} bindings as row')
        t = T()
        t.ttsc__bindings_in_row(cnt-1)
        self.log(self.infusions)
        ttTimerSingleShot(1, sparkle_back=self.ttsc__finish_demo)
        self.log(self.infusions)

    def ttsc__finish_demo(self, timer_info):
        self.log('Finishing demo tonic')
        self.finish()

class MyTonics(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'Binding demo'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_main_catalyst(self):
        super().creating_main_catalyst()

    def creating_starting_tonics(self):
        S()  # starting service
        Demo()

def print_ledger(l):
    print('== LEDGER ==')
    print(json.dumps(l.records, indent=4))



# print('== Binding at Essence level ==')
# l=ttLedger()
# l.update_formula('tasktonic/project/name', 'Binding demo')
#
# e = E()
# print_ledger(l)
#
# print('Create 4 bindings in e')
# for i in range(4):
#
#     e.bind(E)
# print_ledger(l)
# print(e.bindings)
#
# print('Create 4 bindings as row ')
# t = e
# for i in range(4):
#     t = t.bind(E)
# print_ledger(l)
# print(e.bindings)
#
# print('Finish e')
# e.finish()
# print_ledger(l)
# print(e.bindings)


# reset ledger singleton, forcing clean startup
ttLedger._instance = None
ttLedger._singleton_init_done = False

MyTonics()


```

## `File: examples\dut_in_distiller.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttDistiller
import json, time

class DUT(ttTonic):
    def ttse__on_start(self):
        self.log('DUT started')
        self.to_state('init')

    def ttse__on_finished(self):
        self.log('DUT finished')

    def ttse__on_enter(self):
        self.log('generic state enter')

    def ttse_init__on_enter(self):
        self.to_state('paused')

    def ttsc_paused__start_timer(self):
        ttTimerSingleShot(seconds=2)
        self.to_state('wait_on_timer')

    def ttse_wait_on_timer__on_timer(self, info):
        self.to_state('paused')

class TestRecipe(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/log/to': 'off',
            'tasktonic/log/default': 'full',
        }

    def creating_main_catalyst(self):
        self.dist = ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        self.dut = DUT(name='TonicUnderTest')

recipe = TestRecipe()
distiller = recipe.dist
dut = recipe.dut

print(dut._index_to_state)
print(dut.sparkles)

distiller.stat_print(distiller.sparkle( timeout=5, till_state_in='paused'), dut.id)

print('start timer')
dut.ttsc__start_timer()

distiller.stat_print(distiller.sparkle( timeout=5, till_state_in='wait_on_timer'), dut.id)
distiller.stat_print(distiller.sparkle( timeout=5, till_sparkle_in='ttse__on_timer'), dut.id)

dut.finish()
distiller.stat_print(distiller.sparkle( timeout=3))

print('finishing')
distiller.stat_print(distiller.finish_distiller(), 2)

```

## `File: examples\ip_communicatie.py`
```python
import struct

from TaskTonic import ttCatalyst, ttTonic, ttLog, ttSparkleStack
import socket, selectors, errno
import threading, queue, time


'''
Designer Notes: 
The SelectorHandler is designed as a catalyst for both itself and the socket handlers. This ensures 
that all 'sparkles' are executed from the same thread, which is required because Python's selectors 
are not thread-safe by design.

In the sparkling loop, we need to monitor both the catalyst queue and selector events. Since we 
want to avoid polling (busy waiting), a adapted queue is created: MyNotifyingQueue. Putting data now 
also signals a notification channel to trigger a selector event. This wakes up the loop, allowing 
it to process the queue and execute the sparkles.
'''

class SelectorHandler(ttCatalyst):
    _tt_is_service = 'selector_handling_service'
    _tt_root_context = True
    # _tt_force_stealth_logging = True

    def __init__(self, *args, name=None, log_mode=None, **kwargs):
        super().__init__(name, log_mode, dont_start_yet=True)

        self.register_data = {}
        self._queue_filled_notify_channel = None
        self._queue_filled_notify_channel_read = None

        # startup notifier
        self.selector = selectors.DefaultSelector()
        self._queue_filled_notify_channel, self._queue_filled_notify_channel_read = socket.socketpair()
        self._queue_filled_notify_channel.setblocking(False)
        self._queue_filled_notify_channel_read.setblocking(False)
        self.selector.register(self._queue_filled_notify_channel_read, selectors.EVENT_READ,
                               (1, self._handle_queue_filled_notify_channel, None))
        self.start_sparkling()

    def _init_service(self, *args, context=None, **kwargs):
        pass

    def new_catalyst_queue(self):
        class MyNotifyingQueue(queue.SimpleQueue):
            def __init__(self, catalyst, *args, **kwargs):
                super().__init__( *args, **kwargs)
                self.catalyst = catalyst

            def put(self, item):
                super().put(item)
                try:
                    self.catalyst._queue_filled_notify_channel.send(b'1')  # notify: queue filled
                except:
                    pass

        return MyNotifyingQueue(self)

    def sparkle(self):
        """
        The main execution loop of the Catalyst.

        This method continuously pulls work orders (instance, sparkle, args, kwargs)
        from the queue and executes them. It runs until the `self.sparkling` flag
        is set to False.
        """
        self.thread_id = threading.get_ident()
        sp_stck = ttSparkleStack()
        sp_stck.catalyst = self
        self.sparkling = True
        sparkles_in_queue = True

        # The loop continues as long as the Catalyst is in a sparkling state.
        while self.sparkling:
            reference = time.time()
            next_timer_expire = 0.0
            while next_timer_expire == 0.0:
                next_timer_expire = self.timers[0].check_on_expiration(reference) if self.timers else 60.0
            if sparkles_in_queue: next_timer_expire = 0.0
            try:
                events = self.selector.select(timeout=next_timer_expire)
                for key, mask in events:
                    sock = key.fileobj
                    mode, rd_sparkle, wr_sparkle = key.data  # data contains the callback function
                    if mode == 1: # connection rd/wr
                        if mask & selectors.EVENT_READ:
                            try: data = sock.recv(65536)
                            except OSError: data = b''
                            if not data: self.unregister(sock=sock)
                            rd_sparkle(data)
                        if mask & selectors.EVENT_WRITE:
                            wr_sparkle()
                    elif mode == 2: #server accept
                        conn, addr = sock.accept()
                        conn.setblocking(False)
                        rd_sparkle(conn, addr)
            except TimeoutError: pass
            except OSError as e:
                # Op Windows: Check op 'bad file descriptor'
                if getattr(e, 'winerror', 0) == 10038:
                    # Logica om dode sockets op te ruimen
                    pass
                else:
                    raise e
            except Exception: raise

            # handle sparkles if any
            try:
                instance, sparkle, args, kwargs, sp_stck.source = self.catalyst_queue.get_nowait()
                sp_name = sparkle.__name__
                sp_stck.push(instance, sp_name)
                instance._execute_sparkle(sparkle, *args, **kwargs)
                sp_stck.pop()

                sp_stck.source = (instance, sp_name)
                while self.extra_sparkles:
                    instance, sparkle, args, kwargs = self.extra_sparkles.pop(0)
                    sp_stck.push(instance, sparkle.__name__)
                    instance._execute_sparkle(sparkle, *args, **kwargs)
                    sp_stck.pop()
                sparkles_in_queue = True
            except queue.Empty:
                sparkles_in_queue = False

        # clean up notifier channel
        self.selector.unregister(self._queue_filled_notify_channel_read)
        self._queue_filled_notify_channel.close()
        self._queue_filled_notify_channel_read.close()

    def _handle_queue_filled_notify_channel(self, data):
        # data read, but has no meaning.
        pass

    def register(self, sock, context, mode=1, mask=None, rd=None, wr=None, rd_sparkle=None, wr_sparkle=None):
        if sock is None: sock = context.comm_socket
        if mask is None:
            mask = 0
            if rd is not None and rd: mask |= selectors.EVENT_READ
            if wr is not None and wr: mask |= selectors.EVENT_WRITE
            if mask == 0: mask = selectors.EVENT_READ
        if rd_sparkle is None: rd_sparkle = context.ttse__on_socket_rd
        if wr_sparkle is None: wr_sparkle = context.ttse__on_socket_wr
        self.register_data[sock] = {'mask': mask, 'data': (mode, rd_sparkle, wr_sparkle)}
        self.selector.register(sock, mask, (mode, rd_sparkle, wr_sparkle))

    def unregister(self, sock=None):
        try: self.selector.unregister(sock)
        except: pass
        try: self.register_data.pop(sock)
        except: pass

    def modify(self, sock, mask=None, rd=None, wr=None):
        if mask is None:
            mask = self.register_data[sock]['mask']
            if rd is not None: mask = mask & ~selectors.EVENT_READ | (selectors.EVENT_READ if rd else 0)
            if wr is not None: mask = mask & ~selectors.EVENT_WRITE | (selectors.EVENT_WRITE if wr else 0)
        if mask == 0:
            if self.register_data[sock]['mask'] != 0:
                self.selector.unregister(sock)
        else:
            if self.register_data[sock]['mask'] == 0:
                self.selector.register(sock, mask, self.register_data[sock]['data'])
            else:
                self.selector.modify(sock, mask, self.register_data[sock]['data'])
        self.register_data[sock]['mask'] = mask


class SocketHandler(ttTonic):
    _tt_force_stealth_logging = True

    def __init__(self, as_server=None, as_client=None, host=None, port=None, **kwargs):
        # Look for service before calling super init and create if not active

        from TaskTonic import ttLedger
        l = ttLedger()
        srv = l.get_service_by_name('selector_handling_service')
        if not srv:
            srv = SelectorHandler(log=ttLog.QUIET)

        super().__init__(catalyst=srv.catalyst, **kwargs)

        if as_server is not None and as_client is not None:
            raise ValueError('Make up your mind error: cannot specify both as_server and as_client')
        self.as_server = as_server if as_server is not None else not as_client
        self.server_host = host if host is not None else 'localhost'
        self.server_port = port if port is not None else '5555'
        self.server_addr = f'{host}:{port}'

        self.selector_handler = SelectorHandler()
        self.server_socket = None
        self.comm_socket = None
        self.comm_addr = None
        self.rcv_buf = b''
        self.send_buf = b''
        self.buffering_send = False

    def ttse__on_start(self):
        self.log('init_server' if self.as_server else 'init_client')
        self.to_state('init_server' if self.as_server else 'init_client')
        self.ttsc__start_init()

    def ttse__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status(self.get_active_state())

    def ttsc_init_server__start_init(self):
        self.log(f'Init server: {self.server_addr}')
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # Allow reuse of address
        self.server_socket.bind((self.server_host, self.server_port))
        self.server_socket.listen(1)  # Accept 1 connection at a time
        self.server_socket.setblocking(False)
        self.to_state('server_wait_for_connection')
        self.selector_handler.register(self.server_socket, self, rd=1, mode=2, rd_sparkle=self.ttse__on_server_rd)

    def ttse_server_wait_for_connection__on_server_rd(self, conn, addr):
        self.selector_handler.unregister(sock=self.server_socket)
        self.server_socket.close()
        self.server_socket = None

        self.comm_socket = conn  # Store the client socket
        self.comm_addr = addr
        self.to_state('connected')
        self.selector_handler.register(self.comm_socket, self, rd=1)

        if self.base and hasattr(self.base, 'ttse__on_socket_connected'):
            self.base.ttse__on_socket_connected(addr)

    def ttsc_init_client__start_init(self):
        self.log(f'Init client: connect to {self.server_addr}')
        self.comm_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.comm_socket.setblocking(False)

        try:
            self.selector_handler.register(self.comm_socket, self, wr=1)
            self.comm_socket.connect((self.server_host, self.server_port))
        except BlockingIOError as e:
            if e.errno == errno.EINPROGRESS or e.errno == errno.WSAEWOULDBLOCK:
                self.to_state('client_wait_for_connection')
                return
            else: raise e

        self.comm_addr = f'{self.server_host}:{self.server_port}'
        self.to_state('connected')
        self.selector_handler.modify(self.comm_socket, rd=1, wr=0)


    def ttse_client_wait_for_connection__on_socket_wr(self):
        # err = self.connected_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        # if err: raise ConnectionRefusedError(f"Connection failed: {os.strerror(err)}")
        self.comm_addr = f'{self.server_host}:{self.server_port}'
        self.to_state('connected')
        self.selector_handler.modify(self.comm_socket, rd=1, wr=0)

    def ttse_connected__on_enter(self):
        if hasattr(self.base, 'ttse__on_socket_status'):
            self.base.ttse__on_socket_status('connected')
        if hasattr(self.base, 'ttse__on_socket_connected'):
            self.base.ttse__on_socket_connected(self.comm_addr)

    def ttse_connected__on_socket_rd(self, data):
        if data:
            for data in self.rcv_data_conversion(data):
                self.base.ttse__on_socket_data(data)
        else:
            self.comm_socket = None
            self.finish()

    def ttse_connected__on_socket_wr(self):
        # pick up writing if send blocked
        self._send(self.send_buf)

    def ttsc_connected__send_data(self, data):
        bdata = self.send_data_conversion(data)
        if self.buffering_send: self.send_buf += bdata
        else: self._send(bdata)

    def _send(self, bdata):
        try:   sent = self.comm_socket.send(bdata)
        except BlockingIOError: sent = 0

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
        if hasattr(self.base, 'ttse__on_socket_finished'):
            self.base.ttse__on_socket_finished()
            if hasattr(self.base, 'ttse__on_socket_status'):
                self.base.ttse__on_socket_status('finished')
        if self.comm_socket:
            self.selector_handler.unregister(sock=self.comm_socket)
            self.comm_socket.close()
        if self.server_socket:
            self.selector_handler.unregister(sock=self.server_socket)
            self.server_socket.close()

class StrSocketHandler(SocketHandler):
    def send_data_conversion(self, str_data):
        if not isinstance(str_data, str): raise TypeError('Data must be a string')
        return str_data.encode('utf-8')

    def rcv_data_conversion(self, bdata):
        return [bdata.decode('utf-8', errors='replace')]

import pickle
class DictSocketHandler(SocketHandler):
    def send_data_conversion(self, dict_data):
        if not isinstance(dict_data, str): raise TypeError('Data must be a dict')
        pdict = pickle.dumps(dict_data)
        return b'' + struct.pack('!I', len(pdict)) + pdict

    def rcv_data_conversion(self, bdata):
        dicts = []
        self.rcv_buf += bdata
        while len(self.rcv_buf) > 4: # start check if rcv_buf at least hast length (4 bytes) and dict data
            plen = struct.unpack('!I', self.rcv_buf[:4])[0]
            if len(self.rcv_buf) < plen+4: break # not enough data, wait for it
            dicts.append(pickle.loads(self.rcv_buf[4:plen]))
            self.rcv_buf = self.rcv_buf[plen+4:]
        return dicts



# --- Usage Example ---
from TaskTonic import ttTonic, ttFormula, ttTimerRepeat, ttTimerSingleShot


class ChatClient(ttTonic):
    def __init__(self, name=None):
        super().__init__(name=name)
        self.cnt = None
        self.net = None
        self.bulk_cnt = 0

    def ttse__on_start(self):
        self.log("Client starting delay...")
        ttTimerSingleShot(1, sparkle_back=self.ttse__on_delayed_start)

    def ttse__on_delayed_start(self, info):
        self.log("Starting Client...")
        # Bind Service: IpService is now a Catalyst running in its own thread
        self.net = StrSocketHandler(as_client=True, host='localhost', port=9999)
        self.cnt = 0

    def ttse__on_socket_status(self, status, info=None):
        self.log(f"Client Status: {status} - {info}")

    def ttse__on_socket_connected(self, addr):
        self.tmr = ttTimerRepeat(1, name='client_ping_tmr', sparkle_back=self.ttsc__ping)
        self.to_state('ping')

    def ttsc_ping__ping(self, info):
        self.cnt += 1
        self.net.ttsc__send_data(f"Ping {self.cnt}")
        self.log(f"Ping {self.cnt}")

    def ttse_ping__on_socket_data(self, data):
        # This method is called safely by the IpService thread!
        self.log(f"Client received: {data}")
        if 'STOPPED' in data:
            self.to_state('bulk')
            self.tmr.finish()

    def ttse_bulk__on_socket_data(self, data):
        if not hasattr(self, 'start_bulk'): self.start_bulk = time.time()
        self.bulk_cnt += len(data)
        self.log(f"Received: {self.bulk_cnt} bytes total in {(time.time()-self.start_bulk):2.3f} seconds")

    def ttse__on_socket_finished(self):
        self.finish()

class ChatServer(ttTonic):
    def ttse__on_start(self):
        self.log("Starting Server...")
        self.net = StrSocketHandler(as_server=True, host='localhost', port=9999)

    def ttse__on_socket_status(self, status, info=None):
        self.log(f"Server Status: {status} - {info}")

    def ttse__on_socket_data(self, data):
        self.log(f"Server got: {data}")
        # Simple echo (broadcasts to all connections of this tonic inInfusion completed this simple impl)
        self.net.ttsc__send_data(f"Echo: {data}")

        if data == 'Ping 4':
            self.net.ttsc__send_data(f" / STOPPED")
            ttTimerSingleShot(1, name='server_wait_for_sending_bulk', sparkle_back=self.ttsc__start_sending_bulk)

    def ttsc__start_sending_bulk(self, info):
        self.ttsc__send_bulk(100)

    def ttsc__send_bulk(self, cnt):
        if cnt == 0:
            ttTimerSingleShot(5, name='tmr_pause_before_finishing', sparkle_back=self.ttse__on_pause_over)
            return

        self.net.ttsc__send_data('1'*1_000_000)
        self.ttsc__send_bulk(cnt-1)

    def ttse__on_pause_over(self, info):
        self.finish()

    def ttse__on_socket_finished(self):
        self.finish()


class NetworkApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', 'full'),
        )

    def creating_starting_tonics(self):
        ChatServer(name="Server")
        # Give server time to bind (conceptually, though select handles async connect fine)
        ChatClient(name="Client")


if __name__ == "__main__":
    NetworkApp()
```

## `File: examples\ui_main.py`
```python
import sys
from PySide6.QtWidgets import QVBoxLayout, QLabel, QPushButton, QWidget
from PySide6.QtCore import Qt

from TaskTonic import *
from TaskTonic.ttTonicStore import ttPyside6Ui, ttPysideWindow, ttPysideWidget


class TrafficLightWidget(ttPysideWidget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.tm_next = None

    def setup_ui(self):
        self.layout = QVBoxLayout(self)

        self.lbl = QLabel("INIT")
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setStyleSheet("font-size: 30px; font-weight: bold; padding: 20px; background: #333; color: white;")
        self.layout.addWidget(self.lbl)

        # Widget naam: btn_next
        self.btn_next = QPushButton("Next State")
        self.layout.addWidget(self.btn_next)

    # --- Lifecycle ---

    def ttse__on_start(self):
        self.to_state('red')
        self.tm_next = ttTimerPausing(name='tm_next').pause()

    # --- State Machine Event Handling ---

    # Syntax: ttqt_<state>__<widget>__<signal>
    # TaskTonic maakt hiervan automatisch één wrapper 'ttqt__btn_next__clicked'
    # en zorgt dat de juiste methode wordt aangeroepen op basis van de state.

    def set_color(self, color):
        self.lbl.setText(color.upper())
        colors = {'red': '#f00', 'green': '#0f0', 'yellow': '#ff0', 'off': '#222'}
        self.lbl.setStyleSheet(f"font-size: 30px; padding: 20px; background: {colors.get(color)}; color: black;")

    def ttse_red__on_enter(self):
        self.log('COLOR RED')
        self.set_color('red')

    def ttqt_red__btn_next__clicked(self):
        self.to_state('green')

    def ttse_green__on_enter(self):
        self.log('COLOR GREEN')
        self.set_color('green')
        self.tm_next.change_timer(seconds=5).resume()

    def ttqt_green__btn_next__clicked(self):
        self.log("Klik in GROEN -> ga naar GEEL")
        self.to_state('yellow')

    def ttse_green__on_tm_next(self, tinfo):
        self.log('Timeout on status')
        self.to_state('yellow')

    def ttse_yellow__on_enter(self):
        self.log('COLOR YELLOW')
        self.set_color('yellow')
        self.tm_next.change_timer(seconds=2.5).resume()

    def ttqt_yellow__btn_next__clicked(self):
        self.log("Klik in GEEL -> ga naar ROOD")
        self.to_state('red')

    def ttse_yellow__on_tm_next(self, tinfo):
        self.log('Timeout on status')
        self.to_state('red')

    def ttse__on_exit(self):
        # for all states:
        self.tm_next.pause()
        self.log('COLOR OFF')
        self.set_color('off')

    # def ttqt__btn_next__released(self):
    #     self.log('button released')
    #
    # def ttqt_red__btn_next__pressed(self):
    #     self.log('button pressed in state red')

class MainWindow(ttPysideWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.setWindowTitle("TaskTonic + PySide6 Pluggable Syntax")
        self.resize(300, 250)

        self.light = TrafficLightWidget()
        self.setCentralWidget(self.light)

    def ttse__on_start(self):
        self.show()


class TrafficFormula(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': 'full',
        }

    def creating_main_catalyst(self):
        ttPyside6Ui(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        MainWindow()


if __name__ == "__main__":
    TrafficFormula()
```

## `File: examples\demo_data_store.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttStore
import random


class OperatorInterface(ttTonic):

    def __init__(self, name=None, log_mode=None, catalyst=None):
        super().__init__(name, log_mode, catalyst)
        self.twin = DigitalTwin()

    def ttse__on_start(self):
        self.twin.subscribe("sensors", self.ttse__on_sensor_update)
        ttTimerSingleShot(5, name='parm_update')
        ttTimerSingleShot(10, name='end_program')


    def ttse__on_sensor_update(self, updates):
        for path, new, old, source in updates:
            sensor = self.twin.at(path).list_root
            self.log(f"UPDATE OF SENSOR {sensor.v}: {sensor['value'].v:.3f}{sensor.get('unit', '')}")

    def ttse__on_parm_update(self, tmr):
        self.twin['parameters/update_freq'] = .5

    def ttse__on_end_program(self, tmr):
        self.finish()
        self.catalyst.finish() # stop application

class MyProcess(ttTonic):
    def __init__(self, name=None, log_mode=None, catalyst=None):
        super().__init__(name, log_mode, catalyst)
        self.twin = DigitalTwin()
        self.temp_sens = self.twin.at('sensors/#0')
        self.utmr = None

    def ttse__on_start(self):
        self.twin.subscribe("parameters", self.ttse__on_param_update)
        self.utmr = ttTimerRepeat(seconds=self.twin.get('parameters/update_freq', 5),
                                  name='update_timer')

    def ttse__on_param_update(self, updates):
        for path, new, old, source in updates:
            if path == 'parameters/update_freq':
                self.utmr.change_timer(seconds=new).restart()

    def ttse__on_update_timer(self, tmr):
        self.temp_sens['value'].v += random.uniform(-2, 2)
        # self.log('temp update')


class DigitalTwin(ttStore):
    _tt_is_service = "digital_twin"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def _tt_post_init_action(self):
        super()._tt_post_init_action()
        with self.group(notify=False):
            self.set((
                ('parameters/update_freq', 2),
                ('parameters/temp_limit', 10),
                ('sensors/#', 'temp'),
                ('sensors/./value', 15.0),
                ('sensors/./unit', '℃'),
                ('sensors/./high_alarm', False),
                ('sensors/#', 'humidity'),
                ('sensors/./value', -1),
            ))
        self.log(f"Digital Twin is initialized\n{self.dumps()}")


class myApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_main_catalyst(self):
        super().creating_main_catalyst()

    def creating_starting_tonics(self):
        DigitalTwin()
        OperatorInterface()
        MyProcess()




if __name__ == '__main__':
    myApp()
```

## `File: examples\hello_world.py`
```python
from TaskTonic import *

class HelloWorld(ttTonic):
    def __init__(self, name=None, log_mode=None):
        super().__init__(name, log_mode)

    def ttse__on_start(self):
        ttTimerRepeat(seconds=1.5, name='tm_step')
        self.to_state('hello')

    def ttse_hello__on_enter(self):
        self.log('Hello world')

    def ttse_hello__on_tm_step(self, tinfo):
        self.to_state('welcome')

    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.to_state('ending')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.ttsc__finish()


class myApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_starting_tonics(self):
        HelloWorld()


if __name__ == '__main__':
    app = myApp()
    print('DONE')
    print((app.ledger.sdump()))



```

## `File: examples\demo_scheduled_timers.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore.ttTimerScheduled import *

class TimTst(ttTonic):
    def __init__(self, **kwargs):
        super(TimTst, self).__init__(**kwargs)

    def ttse__on_start(self):
        tr = [
            ttTimerEveryYear(month=2, day=3, hour=10),
            ttTimerEveryYear(month="august", day=-1, hour=10),
            ttTimerEveryYear(month="august", day=2, hour=10),
            ttTimerEveryYear(month="february", day="monday", in_week=-1, time_str="9:56:45"),
            ttTimerEveryYear(month="september", day="saturday", in_week=-1, time_str="8:00:00"),
            ttTimerEveryYear(week=1, day="tuesday", hour=8),
            ttTimerEveryYear(week=3, day=6, hour=6),
            ttTimerEveryYear(week=52, day=6, time_str="23:59:59"),
            ttTimerEveryYear(month="december", day=-1, time_str="23:59:59"),

            ttTimerEveryMonth(day="wednesday", in_week=1, hour=10),
            ttTimerEveryMonth(day="wednesday", in_week=2, hour=10),
            ttTimerEveryMonth(day="wednesday", in_week=-1, hour=10),
            ttTimerEveryMonth(day="wednesday", in_week=-6, hour=10),
            ttTimerEveryMonth(day="tuesday", in_week=5, hour=10),
            ttTimerEveryMonth(day="tuesday", in_week=6, hour=10),
            ttTimerEveryMonth(day="monday", in_week=-1, hour=19),
            ttTimerEveryMonth(day=27, time_str="13:00:00"),
            ttTimerEveryMonth(day=-1, time_str="13:00:00"),
            ttTimerEveryMonth(day=-10, time_str="13:00:00"),

            ttTimerEveryWeek(day=0, time_str="23:59:59"),
            ttTimerEveryWeek(day="Tuesday", time_str="23:59:00"),
            ttTimerEveryWeek(day="wednesday", hour=1),
            ttTimerEveryWeek(day="friday", hour=2),
            ttTimerEveryWeek(day="saturday", hour=23),

            ttTimerEveryDay(hour=0),
            ttTimerEveryDay(hour=5),
            ttTimerEveryDay(hour=12),
            ttTimerEveryDay(hour=19),

            ttTimerEveryHour(time_str="59:59", name='tm_start_backup'),

            ttTimerEveryMinute(second=0),
            ttTimerEveryMinute(second=15),
            ttTimerEveryMinute(second=30.8),
            ttTimerEveryMinute(second=45)
        ]

        for t in tr:
            self.log(str(t))

    def ttse__on_timer(self, tinfo):
        self.log(f'{tinfo} >> {self.ledger.get_tonic_by_name(tinfo["name"])}')


class myMixDrink(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'DEMO PROJECT'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        TimTst()

myMixDrink()

```

## `File: examples\dut_in_distiller2.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttDistiller


class MyTonic(ttTonic):
    def __init__(self, name=None, log_mode=None, catalyst=None):
        super().__init__(name, log_mode, catalyst)

    def ttse__on_start(self):
        self.log(self.ledger.sdump())
        ttTimerSingleShot(name='tm_finish', seconds=.5)
        ttTimerSingleShot(name='tm_new', seconds=.2)
        self.log(self.ledger.sdump())

    def ttse__on_tm_finish(self, tinfo):
        self.log(self.ledger.sdump())
        self.finish()

    def ttse__on_tm_new(self, tinfo):
        MyTonic()
        pass

    def ttse__on_finished(self):
        self.log(self.ledger.sdump())


class App(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'TEST PROJECT'),
            ('tasktonic/log/to', 'off'),
            ('tasktonic/log/default', ttLog.FULL),
        )

    def creating_main_catalyst(self):
        self.main = ttDistiller(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        self.dut = MyTonic()


app = App()
distiller = app.main
dut = app.dut

distiller.stat_print(distiller.sparkle(timeout=5, contract={'probes': ['tonics_sparkling', 'infusions', 'life_cycle']}))
print(ttLedger().sdump())

```

## `File: examples\queue_bencmark_the_tasktonic_way.py`
```python
import queue
import time
from TaskTonic import ttTonic, ttFormula, ttCatalyst, ttLog, ttLedger

"""
================================================================================
TaskTonic Architecture Note: Catalyst Queue Optimization
================================================================================

What this benchmark does:
This test evaluates the absolute throughput of the TaskTonic framework's core 
execution loop. It simulates a high-stress environment by firing hundreds of 
thousands of sequential 'sparkles' (atomic work orders) in a continuous chain. 
It measures the total time required for the `ttCatalyst` to process these items 
through its central queue, including the overhead of context switching and 
stack management.

Why this was tested:
As TaskTonic scales to handle heavy concurrent workloads—such as high-frequency 
IoT sensor streams or complex UI state changes—the latency of the Catalyst's 
internal queue becomes a primary performance bottleneck. The goal was to determine 
if rewriting the core execution loop in C++ was necessary to achieve higher 
throughput, or if native Python optimizations could suffice.

The Result & Architectural Decision:
This benchmark compares Python's standard `queue.Queue` against `queue.SimpleQueue`.
The standard `Queue` carries internal locking overhead to support task tracking 
methods like `task_done()` and `join()`. Because the `ttCatalyst` execution 
loop simply relies on continuous `.put()` and `.get()` operations, this extra 
thread-tracking overhead was entirely redundant.

The results proved that `queue.SimpleQueue`—a highly optimized, C-level 
unbounded FIFO queue—processes sparkles significantly faster (yielding a 25% 
to 40% performance increase). 

Conclusion:
The data from this benchmark forced the architectural decision to abandon 
`queue.Queue`. `queue.SimpleQueue` is now the permanent, standard engine for 
all `ttCatalyst` implementations, providing a massive, lock-free performance 
boost without requiring any C++ extensions.
================================================================================
"""


class SimpleQueueCatalyst(ttCatalyst):
    def new_catalyst_queue(self):
        # Override the queue creation to use the faster SimpleQueue
        return queue.SimpleQueue()


class StdQueueCatalyst(ttCatalyst):
    def new_catalyst_queue(self):
        # Explicitly use the standard Queue for comparison
        return queue.Queue()


class BenchTonic(ttTonic):
    def __init__(self, items=100000, **kwargs):
        # Prevent double execution due to potential multiple inheritance
        if getattr(self, '_tt_tonic_init_done', False):
            return

        self._tt_tonic_init_done = True
        super().__init__(**kwargs)
        self.total_items = items
        self.start_time = 0

    def ttse__on_start(self):
        self.start_time = time.perf_counter()
        # Start the chain reaction
        self.tts__chain(self.total_items)

    def tts__chain(self, count):
        if count > 0:
            self.tts__chain(count - 1)
        else:
            end_time = time.perf_counter()
            duration = end_time - self.start_time
            print(f"Processed {self.total_items:,} sparkles in {duration:.4f} seconds.")
            print(f"Speed: {self.total_items / duration:,.0f} sparkles/sec")
            self.finish()


def run_benchmark(catalyst_class, items):
    # Reset the ledger to allow a clean startup for the next formula run
    ttLedger._instance = None
    ttLedger._singleton_init_done = False

    class BenchFormula(ttFormula):
        def creating_formula(self):
            return (
                ('tasktonic/project/name', 'Benchmark'),
                # Turn off logging completely to prevent I/O bottlenecks
                ('tasktonic/log/to', 'off'),
                ('tasktonic/log/default', ttLog.STEALTH),
            )

        def creating_main_catalyst(self):
            # Inject the specific catalyst we want to test
            catalyst_class(name='tt_main_catalyst')

        def creating_starting_tonics(self):
            BenchTonic(items=items)

    # Start the application
    BenchFormula()


if __name__ == "__main__":
    items_to_process = 200_000
    print(f"Benchmarking TaskTonic with {items_to_process:,} sequential sparkles...\n")

    print("Testing with standard queue.Queue...")
    run_benchmark(StdQueueCatalyst, items_to_process)

    print("\nTesting with queue.SimpleQueue...")
    run_benchmark(SimpleQueueCatalyst, items_to_process)
```

## `File: examples\ui_tk_main.py`
```python
import tkinter as tk

from TaskTonic import *
from TaskTonic.ttTonicStore import ttTkinterUi, ttTkinterFrame

class TrafficLightWidget(ttTkinterFrame):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.tm_next = None

    def setup_ui(self):
        # We gebruiken pack in plaats van QVBoxLayout
        self.lbl = tk.Label(self, text="INIT", font=("Arial", 30, "bold"), width=10, bg="#333", fg="white")
        self.lbl.pack(pady=20)

        # Widget naam: btn_next
        self.btn_next = tk.Button(self, text="Next State", font=("Arial", 14))
        self.btn_next.pack(pady=10)

    # --- Lifecycle ---

    def ttse__on_start(self):
        self.to_state('red')
        self.tm_next = ttTimerPausing(name='tm_next').pause()

    # --- State Machine Event Handling ---

    def set_color(self, color):
        colors = {'red': '#f00', 'green': '#0f0', 'yellow': '#ff0', 'off': '#222'}
        self.lbl.config(text=color.upper(), bg=colors.get(color, '#222'), fg="black")

    def ttse_red__on_enter(self):
        self.log('COLOR RED')
        self.set_color('red')

    # Tkinter syntax voor het 'command' attribuut van een button
    def tttk_red__btn_next__command(self):
        self.to_state('green')

    def ttse_green__on_enter(self):
        self.log('COLOR GREEN')
        self.set_color('green')
        self.tm_next.change_timer(seconds=5).resume()

    def tttk_green__btn_next__command(self):
        self.log("Klik in GROEN -> ga naar GEEL")
        self.to_state('yellow')

    def ttse_green__on_tm_next(self, tinfo):
        self.log('Timeout on status')
        self.to_state('yellow')

    def ttse_yellow__on_enter(self):
        self.log('COLOR YELLOW')
        self.set_color('yellow')
        self.tm_next.change_timer(seconds=2.5).resume()

    def tttk_yellow__btn_next__command(self):
        self.log("Klik in GEEL -> ga naar ROOD")
        self.to_state('red')

    def ttse_yellow__on_tm_next(self, tinfo):
        self.log('Timeout on status')
        self.to_state('red')

    def ttse__on_exit(self):
        self.tm_next.pause()
        self.log('COLOR OFF')
        self.set_color('off')


class MainWindow(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # In Tkinter is het root window al aangemaakt door de Catalyst
        self.root = self.base.root
        self.root.title("TaskTonic + Tkinter Pluggable Syntax")
        self.root.geometry("300x250")

        # Voeg de TrafficLightWidget toe aan het hoofdscherm
        self.light = TrafficLightWidget(parent=self.root)
        self.light.pack(expand=True, fill=tk.BOTH)

    def ttse__on_start(self):
        # We vangen het sluiten van het venster af om TaskTonic netjes af te sluiten
        self.root.protocol("WM_DELETE_WINDOW", self.ttsc__finish)

    def ttse__on_finished(self):
        # Als de MainWindow tonic klaar is, sluiten we Tkinter netjes af
        self.root.destroy()


class TrafficFormula(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': 'full',
        }

    def creating_main_catalyst(self):
        ttTkinterUi(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        MainWindow()


if __name__ == "__main__":
    TrafficFormula()
```

## `File: examples\StoreDemo.py`
```python
from rfc3986.validators import host_is_valid

from TaskTonic.internals import Store

s = Store()

s['test'] = 1

s['list/#'] = 'name1' # list root
s['list/./a'] = 1
s['list/./b'] = 2

s['list1/#/name'] = 'name2'
s['list1/./a'] = 1
s['list1/./b'] = 2

i = s['list2'].append()
i.v = 'name3'
i['a'] = 1
i['b'] = 2

i = s['list2'].append()
i.v = 'name4'
i['a'] = 3
ii = i['b/c']
ii.v = 4

s['list2'].append().v = 'name5'

print(i)
l = s.at('list/#')
l['l'] = 10

_session = s.at('session')
store_session = _session.append()
store_session['s'] = 's1'

print("s:"+s.dumps())

print("i:"+i.dumps())
print("i.list_root:"+i.list_root.dumps())
print("i.parent:"+i.parent.dumps())

print("ii:"+ii.dumps())
print("ii.list_root:"+ii.list_root.dumps())
print("ii.list:"+ii.list_root.parent.dumps())

d = i.list_root.pop()
print(f"d: {d}")
print(s.dumps())



i = s['list3'].append()
i['name'].v = 'name31'
i['a'] = 3
ii = i['b/c']
ii.v = 4
i = s['list3'].append()
i['name'].v = 'name32'
i['a'] = 5
ii = i['b/c']
ii.v = 6

print("i:" + i.dumps())
print("i.list_root:" + i.list_root.dumps())
print("i.parent:" + i.parent.dumps())

print("ii:" + ii.dumps())
print("ii.list_root:" + ii.list_root.dumps())
print("ii.list:" + ii.list_root.parent.dumps())

print(s.dumps())
p = i.pop()
print(p)
print(s.dumps())

c = s.get_children_keys(path='')
print(c)
c = s.get_children_keys(path='list2')
print(c)

ic = s['list2'].children()
for c in ic:
    print(c)
    print(c.dumps())

print (s.dump())
```

## `File: examples\networking_udp_with_wiz.py`
```python
import json
from TaskTonic import ttTonic, ttFormula, ttTimerSingleShot, ttLog

# Import our newly created UDP base class
from TaskTonic.ttTonicStore.ttNetworking import UdpSocketHandler


class WizUdpSocketHandler(UdpSocketHandler):
    """
    A specific UDP handler for JSON payloads, perfect for WiZ bulbs.
    Overrides the conversion methods to translate dicts to JSON bytes and vice versa.
    """

    def send_data_conversion(self, dict_data):
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')

        # Convert the dictionary to a JSON string, then encode to bytes
        json_str = json.dumps(dict_data, separators=(',', ':'))
        self.log(f"JSON string to send: '{json_str}'")
        return json_str.encode('utf-8')

    def rcv_data_conversion(self, bdata):
        try:
            # Decode bytes to string, then parse the JSON
            json_str = bdata.decode('utf-8')
            return json.loads(json_str)
        except Exception as e:
            self.log(f"JSON decode error: {e}")
            return None


class WizTestController(ttTonic):
    """
    The orchestrator Tonic that tests the WiZ bulb.
    It turns the bulb on, waits 3 seconds, turns it off, and finishes.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bulb = None
        self.bulb_port = 38899  # Standard WiZ UDP port

    def ttse__on_start(self):
        self.bulb = self.ledger.formula.at('devices/wiz/#0')
        ip = self.bulb['ip'].v
        bulb = self.bulb['name'].v
        self.log(f"Initializing connection to WiZ bulb '{bulb}' @{ip}")

        # Instantiate the UDP handler as a child of this Tonic
        self.udp = WizUdpSocketHandler()

        # Wait a brief moment to ensure the socket is fully registered
        ttTimerSingleShot(seconds=0.5, name='tm_startup_delay')
        self.to_state('startup_delay')

    def ttse_startup_delay__on_tm_startup_delay(self, tinfo):
        self.to_state('turning_on')

    def ttse_turning_on__on_enter(self):
        self.log("Sending command: Turn ON")

        # WiZ JSON payload to turn the bulb on
        payload = {"method": "setPilot", "params": {"state": True}}
        self.udp.ttsc__send_data(payload, (self.bulb['ip'].v, self.bulb_port))

        # Schedule the next step in 3 seconds (Non-blocking!)
        ttTimerSingleShot(seconds=3.0, name='tm_wait')

    def ttse_turning_on__on_tm_wait(self, tinfo):
        self.to_state('turning_off')

    def ttse_turning_off__on_enter(self):
        self.log("Sending command: Turn OFF")

        # WiZ JSON payload to turn the bulb off
        payload = {"method": "setPilot", "params": {"state": False}}
        self.udp.ttsc__send_data(payload, (self.bulb['ip'].v, self.bulb_port))

        # Wait 1 second to catch any final UDP responses before shutting down
        ttTimerSingleShot(seconds=1.0, name='tm_finish')

    def ttse_turning_off__on_tm_finish(self, tinfo):
        self.log("Test sequence complete. Shutting down.")
        self.finish()

    def ttse__on_udp_data(self, data, addr):
        """
        This event is triggered by the JsonUdpSocketHandler whenever a UDP packet arrives.
        """
        self.log(f"Received response from bulb {addr}: {data}")


class WizTestFormula(ttFormula):
    """
    The Formula to bootstrap the WiZ test application.
    """

    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'WiZ UDP Test'),
            # ('tasktonic/log/to', 'screen'),

            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/to/target', 'localhost:1767'),

            ('tasktonic/log/default', ttLog.FULL),

            ('devices/wiz/#/name', "LVD-wiz-001"),
            ('devices/wiz/./ip',   "192.168.30.55"), # REPLACE THIS IP WITH THE ACTUAL IP OF YOUR WIZ BULB!
        )

    def creating_starting_tonics(self):
        WizTestController(name="WizTester")


if __name__ == "__main__":
    WizTestFormula()
```

## `File: examples\networking_udp_ping_pong_tutorial.py`
```python
import json
from TaskTonic import ttTonic, ttFormula, ttTimerSingleShot
from TaskTonic.ttTonicStore.ttNetworking import UdpSocketHandler


# =============================================================================
# 1. THE SOCKET HANDLER
# =============================================================================

class JsonUdpSocketHandler(UdpSocketHandler):
    """
    A specific UDP handler that automatically translates Python dictionaries
    into JSON bytes (for sending) and JSON bytes back into dictionaries (for receiving).
    """

    def send_data_conversion(self, dict_data):
        if not isinstance(dict_data, dict):
            raise TypeError('Data must be a dict')

        # Convert dict to a compact JSON string without spaces, then encode to bytes.
        # Adding \r\n is often helpful for strict external parsers.
        json_str = json.dumps(dict_data, separators=(',', ':')) + "\r\n"
        return json_str.encode('utf-8')

    def rcv_data_conversion(self, bdata):
        try:
            # Decode the incoming bytes to a string and parse the JSON
            json_str = bdata.decode('utf-8').strip()
            return json.loads(json_str)
        except Exception as e:
            self.log(f"JSON decode error: {e}")
            return None


# =============================================================================
# 2. THE SERVER TONIC (LISTENER)
# =============================================================================

class UdpEchoServer(ttTonic):
    """
    This Tonic acts as a UDP Server. It binds to a specific port and listens
    continuously in the background. It is entirely stateless.
    """

    def __init__(self, listen_port, **kwargs):
        super().__init__(**kwargs)
        self.listen_port = listen_port

    def ttse__on_start(self):
        self.log(f"Starting UDP Echo Server on port {self.listen_port}...")

        # Instantiate the handler as a server (as_server=True).
        # This binds the socket strictly to the specified port.
        self.udp = JsonUdpSocketHandler(
            host='0.0.0.0',
            port=self.listen_port,
            as_server=True
        )

    def ttse__on_udp_data(self, data, addr):
        """
        This Sparkle is automatically triggered by the UdpSocketHandler
        whenever a valid JSON payload arrives.

        :param data: The decoded JSON dictionary.
        :param addr: A tuple containing the (IP, Port) of the sender.
        """
        self.log(f"Server received from {addr}: {data}")

        # We can immediately send a reply back to the exact address
        # that sent us the message. This is the beauty of connectionless UDP!
        reply_payload = {
            "status": "success",
            "server_message": "I heard you!",
            "echo": data
        }

        self.log(f"Server sending reply back to {addr}...")
        self.udp.ttsc__send_data(reply_payload, addr)


# =============================================================================
# 3. THE CLIENT TONIC (SENDER)
# =============================================================================

class UdpPingClient(ttTonic):
    """
    This Tonic acts as a client. It grabs a random ephemeral port,
    sends a message to the server, waits for the reply, and then finishes.
    """

    def __init__(self, target_port, **kwargs):
        super().__init__(**kwargs)
        self.target_port = target_port

    def ttse__on_start(self):
        self.log("Initializing UDP Client...")

        # Instantiate the handler as a client (as_server=False).
        # The OS will automatically assign it a random available port.
        self.udp = JsonUdpSocketHandler(as_server=False)

        # We give the server a tiny fraction of a second to fully boot up
        # before we start firing packets at it.
        ttTimerSingleShot(seconds=0.5, name='tm_boot_delay')
        self.to_state('booting')

    def ttse_booting__on_tm_boot_delay(self, tinfo):
        self.to_state('sending_ping')

    def ttse_sending_ping__on_enter(self):
        payload = {
            "client_name": "TaskTonic Tutorial Bot",
            "action": "ping"
        }

        target_address = ('127.0.0.1', self.target_port)
        self.log(f"Client sending ping to {target_address}...")

        # Send the data. We target localhost (127.0.0.1) because the server
        # is running in the exact same application on our own machine.
        self.udp.ttsc__send_data(payload, target_address)

        # We wait 2 seconds. If a reply comes in during this time,
        # it will be caught by ttse__on_udp_data.
        ttTimerSingleShot(seconds=2.0, name='tm_finish')

    def ttse__on_udp_data(self, data, addr):
        """
        Catches the reply from the server. Notice this does not need a state
        prefix (like ttse_sending_ping__), meaning it will catch data
        regardless of what state the client is currently in.
        """
        self.log(f"Client received reply from Server {addr}: {data}")

    def ttse_sending_ping__on_tm_finish(self, tinfo):
        self.log("Client sequence complete. Shutting down client.")

        # Finishing the client will automatically clean up its UdpSocketHandler.
        # Note: The server will keep running in the background until the Distiller shuts down!
        self.finish()


# =============================================================================
# 4. THE FORMULA (BOOTSTRAPPER)
# =============================================================================

class UdpTutorialFormula(ttFormula):
    """
    The Formula brings everything together and starts the application.
    """

    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'UDP Ping Pong Tutorial'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', 'full'),
        )

    def creating_starting_tonics(self):
        # Define the port they will use to communicate
        SHARED_PORT = 55555

        # Start the listener first
        UdpEchoServer(listen_port=SHARED_PORT, name="EchoServer")

        # Start the sender
        UdpPingClient(target_port=SHARED_PORT, name="PingClient")


if __name__ == "__main__":
    UdpTutorialFormula()
```

## `File: examples\networking_tcp_echo.py`
```python
from TaskTonic import ttTonic, ttFormula, ttTimerRepeat, ttTimerSingleShot, ttLog
from TaskTonic.ttTonicStore.ttNetworking import TcpStrSocketHandler
import time


class ChatClient(ttTonic):
    def __init__(self, name=None):
        super().__init__(name=name)
        self.cnt = None
        self.net = None
        self.bulk_cnt = 0

    def ttse__on_start(self):
        self.log("Client starting delay...")
        ttTimerSingleShot(1, sparkle_back=self.ttse__on_delayed_start)

    def ttse__on_delayed_start(self, info):
        self.log("Starting Client...")
        # Bind Service: IpService is now a Catalyst running in its own thread
        self.net = TcpStrSocketHandler(as_client=True, host='localhost', port=9999)
        self.cnt = 0

    def ttse__on_socket_status(self, status, info=None):
        self.log(f"Client Status: {status} - {info}")

    def ttse__on_socket_connected(self, addr):
        self.tmr = ttTimerRepeat(1, name='client_ping_tmr', sparkle_back=self.ttsc__ping)
        self.to_state('ping')

    def ttsc_ping__ping(self, info):
        self.cnt += 1
        self.net.ttsc__send_data(f"Ping {self.cnt}")
        self.log(f"Ping {self.cnt}")

    def ttse_ping__on_socket_data(self, data):
        # This method is called safely by the IpService thread!
        self.log(f"Client received: {data}")
        if 'STOPPED' in data:
            self.to_state('bulk')
            self.tmr.finish()

    def ttse_bulk__on_socket_data(self, data):
        if not hasattr(self, 'start_bulk'): self.start_bulk = time.time()
        self.bulk_cnt += len(data)
        self.log(f"Received: {self.bulk_cnt} bytes total in {(time.time()-self.start_bulk):2.3f} seconds")

    def ttse__on_socket_finished(self):
        self.finish()

class ChatServer(ttTonic):
    def ttse__on_start(self):
        self.log("Starting Server...")
        self.net = TcpStrSocketHandler(as_server=True, host='localhost', port=9999)

    def ttse__on_socket_status(self, status, info=None):
        self.log(f"Server Status: {status} - {info}")

    def ttse__on_socket_data(self, data):
        self.log(f"Server got: {data}")
        # Simple echo (broadcasts to all connections of this tonic inInfusion completed this simple impl)
        self.net.ttsc__send_data(f"Echo: {data}")

        if data == 'Ping 4':
            self.net.ttsc__send_data(f" / STOPPED")
            ttTimerSingleShot(1, name='server_wait_for_sending_bulk', sparkle_back=self.ttsc__start_sending_bulk)

    def ttsc__start_sending_bulk(self, info):
        self.ttsc__send_bulk(100)

    def ttsc__send_bulk(self, cnt):
        if cnt == 0:
            ttTimerSingleShot(5, name='tmr_pause_before_finishing', sparkle_back=self.ttse__on_pause_over)
            return

        self.net.ttsc__send_data('1'*1_000_000)
        self.ttsc__send_bulk(cnt-1)

    def ttse__on_pause_over(self, info):
        self.finish()

    def ttse__on_socket_finished(self):
        self.finish()


class NetworkApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'ip'),
            ('tasktonic/log/default', 'full'),
        )

    def creating_starting_tonics(self):
        ChatServer(name="Server")
        # Give server time to bind (conceptually, though select handles async connect fine)
        ChatClient(name="Client")


if __name__ == "__main__":
    NetworkApp()
```

## `File: examples\https_get_sunset_time.py`
```python
import json
import urllib.request
from TaskTonic import ttTonic, ttCatalyst, ttFormula, ttLog
from TaskTonic.ttTonicStore import ttTimerEveryDay


'''
Demo fetching the sunset en rise time from https://api.sunrise-sunset.org

I doesn't use the networking module because of https
I implements u call from urllib in a separate catalyst that prevents the
main catalyst from blocking in a time consuming operation (you see time DURATION warning in the logs!!)
'''


class ApiWorker(ttCatalyst):
    """
    A dedicated worker catalyst for blocking API calls.
    This prevents the main UI or application from freezing during the HTTPS request.
    """

    def ttsc__fetch_sun_times(self, lat, lng):
        self.log("Fetching data from API (blocking thread...)")
        url = f"https://api.sunrise-sunset.org/json?lat={lat}&lng={lng}&formatted=0"

        try:
            # Create a Request object and spoof a standard browser User-Agent
            # to prevent getting a 403 Forbidden error from the API's bot protection.
            req = urllib.request.Request(
                url,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                }
            )

            # Pass the Request object to urlopen instead of the raw url string
            with urllib.request.urlopen(req, timeout=5.0) as response:
                response_text = response.read().decode('utf-8')
                data = json.loads(response_text)

                if data.get("status") == "OK":
                    self.base.ttse__on_sun_data_received(data['results'])
                else:
                    self.base.ttse__on_api_error(data.get("status"))

        except Exception as e:
            self.base.ttse__on_api_error(str(e))


class SunTracker(ttTonic):
    """
    The main Tonic that orchestrates the daily updates and stores the state.
    """

    def ttse__on_start(self):
        # Coordinates for Den Haag (The Hague)
        self.lat = 52.0705
        self.lng = 4.3007

        # Spawn the dedicated worker for safe HTTPS requests
        self.worker = ApiWorker(name="HttpsWorker")

        # Schedule the update to run every day at 01:00 AM
        ttTimerEveryDay(hour=1, name='daily_fetch')

        # Fetch immediately on startup
        self.ttsc__update_now()

    def ttsc__update_now(self):
        self.to_state('fetching')
        self.worker.ttsc__fetch_sun_times(self.lat, self.lng)

    def ttse_fetching__on_sun_data_received(self, results):
        self.to_state('idle')

        sunrise = results.get('sunrise')
        sunset = results.get('sunset')

        self.log(f"Sunrise in Den Haag: {sunrise}")
        self.log(f"Sunset in Den Haag: {sunset}")

        # Store the data centrally so other Tonics or the UI can react to it
        if self.ledger.formula:
            with self.ledger.formula.group():
                self.ledger.formula.set('weather/den_haag/sunrise', sunrise)
                self.ledger.formula.set('weather/den_haag/sunset', sunset)

    def ttse_fetching__on_api_error(self, error_msg):
        self.to_state('idle')
        self.log(f"Failed to fetch sun data: {error_msg}")

    def ttse_idle__on_tm_daily_fetch(self, info):
        self.log("Daily timer fired, fetching new sun times...")
        self.ttsc__update_now()


class WeatherApp(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/project/name': 'Weather Fetcher',
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': ttLog.FULL,
        }

    def creating_starting_tonics(self):
        SunTracker(name="SunTracker")


if __name__ == "__main__":
    WeatherApp()
```

## `File: examples\networking_http_demo.py`
```python
from TaskTonic import ttTonic, ttFormula, ttLog, ttTimerRepeat
from TaskTonic.ttTonicStore.ttNetworking.ttHttpSockets import HttpServerHandler, HttpClientHandler


class SmartHomeHub(ttTonic):
    """
    The server: Constantly listens for incoming HTTP requests (webhooks).
    """

    def ttse__on_start(self):
        self.log("Starting Smart Home Hub (HTTP Webhook Server) on port 8080...")
        # Start the built-in TaskTonic HTTP Server
        self.server = HttpServerHandler(port=8080)
        self.to_state('listening')

    def ttse__on_socket_data(self, data):
        # The HttpServerHandler has already converted the raw bytes into a dictionary
        self.log(f"Hub received Webhook trigger: {data}")
        # Note: The HttpServerHandler automatically sends a '200 OK' response back to the client!

    def ttse__on_socket_finished(self):
        self.log("Client disconnected. Hub ready for the next webhook.")


class SmartButton(ttTonic):
    """
    The client: Simulates a physical button that sends HTTP GET requests to the hub.
    """

    def ttse__on_start(self):
        self.log("Smart Button ready. Pressing automatically every 4 seconds...")
        self.press_count = 0
        # Simulate a button press every 4 seconds
        self.tmr = ttTimerRepeat(seconds=4.0, sparkle_back=self.ttsc__press_button)

    def ttsc__press_button(self, info):
        self.press_count += 1
        self.log(f"Button PRESSED! (Press #{self.press_count}) - Setting up HTTP Client...")

        # Because the HttpClientHandler uses 'Connection: close', the most robust
        # method is to create a new handler for each 'click'.
        self.client = HttpClientHandler(host='127.0.0.1', port=8080)
        self.to_state('connecting')

    def ttse_connecting__on_socket_connected(self, addr):
        self.log(f"Connected to Hub at {addr}. Sending HTTP GET request...")
        path = f"/scene/movie_night?press={self.press_count}"
        self.client.ttsc_connected__get(path=path)
        self.to_state('waiting_for_reply')

    def ttse_waiting_for_reply__on_socket_data(self, data):
        # Here we catch the '200 OK' returned by the Hub
        self.log(f"Hub replied with: {data}")

        # Close the TCP socket safely now that we have our answer
        self.client.ttsc__finish()
        self.to_state('idle')

    def ttse__on_socket_finished(self):
        self.log("HTTP Client socket closed cleanly.")


class LocalWebhookDemoApp(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/project/name': 'IoT Webhook Demo',
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': ttLog.FULL,
        }

    def creating_starting_tonics(self):
        # Start both systems. They run perfectly alongside each other on the same Catalyst.
        SmartHomeHub(name="HomeHub")
        SmartButton(name="LivingRoomButton")


if __name__ == "__main__":
    LocalWebhookDemoApp()

```

## `File: examples\networking_tcp_shelly_dimmer_control.py`
```python
from TaskTonic import ttTonic, ttFormula, ttLog, ttTimerSingleShot
# Adjust this import to your exact project structure
from TaskTonic.ttTonicStore.ttNetworking.ttHttpSockets import HttpClientHandler


class ShellyController(ttTonic):
    """
    Controls a local Shelly device via HTTP GET requests.
    Turns it ON, waits 1 second asynchronously, and turns it OFF.
    """

    def ttse__on_start(self):
        self.shelly_ip = '192.168.30.50'

        # Note: If your Shelly is configured as a relay instead of a light,
        # change '/light/0' to '/relay/0'.
        self.api_on = "/light/0?turn=on"
        self.api_off = "/light/0?turn=off"

        self.log(f"Starting Shelly control sequence for {self.shelly_ip}")
        self.ttsc__turn_on()

    # --- PHASE 1: TURN ON ---

    def ttsc__turn_on(self):
        self.log("Initiating ON command...")
        self.client = HttpClientHandler(host=self.shelly_ip, port=80, name="ShellyClientON")
        self.to_state('turning_on')

    def ttse_turning_on__on_socket_connected(self, addr):
        self.log("Connected to Shelly. Sending ON request.")
        self.client.ttsc_connected__get(path=self.api_on)
        self.to_state('waiting_on_reply')

    def ttse_waiting_on_reply__on_socket_data(self, data):
        self.log("Shelly turned ON successfully.")

        # Close the socket so we don't hog OS resources
        self.client.ttsc__finish()

        # Start the asynchronous 1-second delay
        self.to_state('delaying')
        self.log("Waiting exactly 1.0 second...")
        ttTimerSingleShot(seconds=1.0, sparkle_back=self.ttsc__turn_off)

    # --- PHASE 2: TURN OFF ---

    def ttsc__turn_off(self, info=None):
        # This method is called automatically by the timer
        self.log("Timer expired! Initiating OFF command...")
        self.client = HttpClientHandler(host=self.shelly_ip, port=80, name="ShellyClientOFF")
        self.to_state('turning_off')

    def ttse_turning_off__on_socket_connected(self, addr):
        self.log("Connected to Shelly again. Sending OFF request.")
        self.client.ttsc_connected__get(path=self.api_off)
        self.to_state('waiting_off_reply')

    def ttse_waiting_off_reply__on_socket_data(self, data):
        self.log("Shelly turned OFF successfully.")
        self.client.ttsc__finish()
        self.log("Sequence complete. Going to idle.")
        self.to_state('idle')

    def ttse__on_socket_finished(self):
        # Optional: Catch the graceful socket closures just to keep the log clean
        pass


class ShellyDemoApp(ttFormula):
    def creating_formula(self):
        return {
            'tasktonic/project/name': 'Shelly Blink Sequence',
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': ttLog.FULL,
        }

    def creating_starting_tonics(self):
        ShellyController(name="LivingRoomShelly")


if __name__ == "__main__":
    ShellyDemoApp()


```

## `File: examples\pyside_hello_world.py`
```python
from PySide6.QtWidgets import QVBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt
from TaskTonic import ttFormula, ttLog
from TaskTonic.ttTonicStore import ttPyside6Ui, ttPysideWindow, ttPysideWidget


class ToggleGreetingWidget(ttPysideWidget):

    def setup_ui(self):
        self.layout = QVBoxLayout(self)

        # Label component named: lbl_text
        self.lbl_text = QLabel("--")
        self.lbl_text.setAlignment(Qt.AlignCenter)
        self.lbl_text.setStyleSheet("font-size: 20px; padding: 25px; background: #222; color: #fff;")
        self.layout.addWidget(self.lbl_text)

        # Button component named: btn_toggle
        self.btn_toggle = QPushButton("Toggle Greeting")
        self.btn_toggle.setStyleSheet("font-size: 16px; padding: 10px;")
        self.layout.addWidget(self.btn_toggle)

    def ttse__on_start(self):
        self.to_state("world")

    # --- STATE: IDLE ---
    def ttse_world__on_enter(self):
        self.log('Set text to Hello World')
        self.lbl_text.setText("Hello World")

    def ttqt_world__btn_toggle__clicked(self):
        self.to_state("tasktonic")

    # --- STATE: GREET ---
    def ttse_tasktonic__on_enter(self):
        self.log('Set text to Hello TaskTonic')
        self.lbl_text.setText("Hello TaskTonic")

    def ttqt_tasktonic__btn_toggle__clicked(self):
        self.to_state("world")


class MainWindow(ttPysideWindow):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.setWindowTitle("TaskTonic PySide6 Hello World")
        self.resize(400, 200)

        self.toggle_widget = ToggleGreetingWidget()
        self.setCentralWidget(self.toggle_widget)

    def ttse__on_start(self):
        self.show()


class HelloPySideFormula(ttFormula):

    def creating_formula(self):
        return {
            'tasktonic/log/to': 'screen',
            'tasktonic/log/default': ttLog.FULL,
        }

    def creating_main_catalyst(self):
        ttPyside6Ui(name='tt_main_catalyst')

    def creating_starting_tonics(self):
        MainWindow()


if __name__ == "__main__":
    HelloPySideFormula()
```

## `File: examples\networking_tcp_server_multi_client.py`
```python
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

```

## `File: examples\life_cycle_demo.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttDistiller
from pprint import pprint

def static_liquid_demo():
    class MyInfusion(ttLiquid):

        def __init__(self, *args, name=None, log_mode=None, **kwargs):
            super().__init__(*args, name=name, log_mode=log_mode, **kwargs)
            self.test = 1234

    class MyBase(ttLiquid):
        _tt_base_liquid = True
        def __init__(self, *args, name=None, log_mode=None, **kwargs):
            super().__init__(*args, name=name, log_mode=log_mode, **kwargs)
            self.la = MyInfusion()
            self.lb = MyInfusion()


    def check(obj, attribute_name=''):
        try:
            # We evaluate the attribute dynamically inside the try-block
            return getattr(obj, attribute_name)
        except AttributeError as error_message:
            return -99

    ledger = ttLedger()
    b = MyBase()
    print(ledger.sdump())
    assert ledger.sdump().startswith( \
        "Ledger dump\n"\
        " - 00[00.MyBase] <MyBase>\n"\
        " |  - 01[01.MyInfusion] <MyInfusion>\n"\
        " |  - 02[02.MyInfusion] <MyInfusion>\n"
    )
    assert check(b, 'id') == 0
    assert check(b.la, 'id') == 1
    assert check(b.la, 'test') == 1234
    assert check(b.lb, 'id') == 2
    assert len(check(b, 'infusions')) == 2

    b.la.finish()
    print(ledger.sdump())
    assert ledger.sdump().startswith( \
        "Ledger dump\n"\
        " - 00[00.MyBase] <MyBase>\n"\
        " |  - 02[02.MyInfusion] <MyInfusion>\n"
    )

    assert check(b.la, 'test') != -99, 'No cleanup yet, test accesable'
    while ledger.cleanup_pending():
        ledger.do_cleanup()
    print(ledger.sdump())

    assert check(b, 'id') == 0
    assert check(b.la, 'id') == -1
    assert check(b.la, 'test') == -99
    assert check(b.lb, 'id') == 2
    assert len(check(b, 'infusions')) == 1

    b.finish()
    print(ledger.sdump())
    assert ledger.sdump().startswith( \
           "Ledger dump\n"
    )

    assert check(b, 'la') != -99
    while ledger.cleanup_pending():
        ledger.do_cleanup()
    print(ledger.sdump())

    assert check(b, 'id') == -1
    assert check(b, 'la') == -99
    assert check(b, 'infusions') == -99

    # reset ledger!!
    ledger._instance = None
    ledger._singleton_init_done = False






static_liquid_demo()
```

## `File: examples\distiller_hello_world.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttDistillerFormula

class HelloWorld(ttTonic):
    def __init__(self, name=None, log_mode=None):
        super().__init__(name, log_mode)
        self.step_cnt = 0
        self.to_state('hello')

    def ttse__on_start(self):
        ttTimerRepeat(seconds=1.5, name='tm_step')

    def ttse_hello__on_enter(self):
        self.log('Hello world')

    def ttse_hello__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.to_state('welcome')

    def ttse_welcome__on_enter(self):
        self.log('Welcome to TaskTonic')

    def ttse_welcome__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.to_state('ending')

    def ttse_ending__on_tm_step(self, tinfo):
        self.step_cnt += 1
        self.ttsc__finish()


class myApp(ttDistillerFormula):
    def creating_formula(self):
        return (
            ('tasktonic/log/to', 'off'),
        )

    def creating_main_catalyst(self):
        self.dist = super().creating_main_catalyst()
        return self.dist

    def creating_starting_tonics(self):
        self.dut = HelloWorld(name='dut')


if __name__ == '__main__':
    app = myApp()

    distiller = app.dist
    dut = app.dut

    # Initialize the Markdown Report
    distiller.md_create(title="DISTILLER HELLO WORLD")

    distiller.md_add_txt("## Single run to finish")
    distiller.md_add_txt("Start app and run to the end. Watch trace for output.")
    distiller.md_add_ledger()

    trc1 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_start'],
            },
        }
    })
    trc2 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_enter'],
            },
        }
    })
    trc3 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_enter'],
            },
        }
    })
    trc4 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics':{
            'dut': {
                'probes': ['step_cnt'],
                'till_sparkle_in': ['ttse__on_enter'],
            },
        }
    })
    trc5 = distiller.sparkle(contract={
        'timeout': 5.0,
        'tonics': {
            'dut': {
                'probes': ['step_cnt']
            },
        }
    })

    trace = (
        ('Initialisation', trc1),
        ('Run till state is "hello"', trc2),
        ('Run till state is "welcome"', trc3),
        ('Run till state is "ending"', trc4),
        ('Finishing', trc5),
    )

    # Process Finish Cycle Results into MD
    distiller.md_add_mermaid_flow(trace)
    distiller.md_add_trace_table(trace)
    distiller.md_add_probe_history(trace)

    print(distiller.md_get_output())
    print()
    print(' ----->>>> Copy app output and paste in markdown editor or https://markdownlivepreview.com/')

    distiller.teardown_test_environment()




```

## `File: examples\demo_life_cycle.py`
```python
from TaskTonic import *
from TaskTonic.ttTonicStore import ttDistiller, ttDistillerFormula
import json, time


# empty infusion class ---------------------------------------------
class INF(ttTonic):
    pass

# test 1: tonic hierarchy create and finish -------------------------
class INFAA(ttTonic):
    def __init__(self,  **kwargs):
        super().__init__(**kwargs)
        self.a = INF()
        self.b = None

    def ttse__on_start(self):
        self.to_state('dummy')
        self.b = INF()

    def ttse_dummy__on_enter(self):
        pass

class DUTA(ttTonic):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.a = INFAA()
        self.b = None

    def ttse__on_start(self):
        self.b = INFAA()
        self.tts__break()

    def tts__break(self):
        pass

    def ttsc__stop(self):
        self.finish()

# test 2: tonic delayed finish -----------------------------------------
class INFB(ttTonic):
    def __init__(self,  **kwargs):
        super().__init__(**kwargs)

    def ttse__on_start(self):
        pass

    def ttse__on_start_finishing(self, calling_tonic):
        # intercept start finish, store the calling tonic and delay finish (now simple timout)
        self.stored_calling_tonic = calling_tonic
        ttTimerSingleShot(.2, name='tm_timout')
        self.base.ttse__on_message('Delaying finish...')

    def ttse__on_tm_timout(self, _=None):
        self.base.ttse__on_message('Resuming finish...')
        super().ttse__on_start_finishing(self.stored_calling_tonic)


class DUTB(ttTonic):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.a = INFB()
        self.b = INF() # add also a normal tonic

    def ttse__on_start(self):
        self.tts__break()

    def ttse__on_message(self, message):
        self.log(message)

    def tts__break(self):
        pass

    def ttsc__stop(self):
        self.finish()

# TEST 3: Service Tonic Finish -----------------------------------------
class SRV(ttTonic):
    _tt_is_service = "DUT_SERVICE"
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.a = INF()

class INFC(ttTonic):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def ttse__on_start(self):
        self.s = SRV()

class DUTC(ttTonic):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.s = None

    def ttse__on_start(self):
        self.s = SRV()
        self.a = INFC()
        self.b = INFC()

        self.ttsc__break()

    def ttsc__break(self):
        pass



class TestApp(ttDistillerFormula):

    def __init__(self, selected_test=1):
        self.selected_test = selected_test
        super().__init__()

    def creating_formula(self):
        return {
            'tasktonic/log/to': 'off',
            'tasktonic/log/default': 'full',
        }

    def creating_main_catalyst(self):
        self.dist = super().creating_main_catalyst()
        return self.dist

    def creating_starting_tonics(self):
        test = self.selected_test

        if test == 1:
            self.dut = DUTA( name='Test 1')

        elif test == 2:
            self.dut = DUTB( name='Test 2')

        elif test == 3:
            self.dut = DUTC( name='Test 3')


if __name__ == '__main__':
    app = TestApp(1)
    distiller = app.dist
    dut = app.dut

    # Initialize the Markdown Report
    distiller.md_create(title="DEMO LIFE CYCLE REPORT")
    distiller.md_add_txt("## TEST 1: Tonic hierarchy create and finish")

    # Initial setup details
    distiller.md_add_txt(f"**Available Sparkles on DUT:** `{dut.sparkles}`")
    distiller.md_add_txt("Formula setup is done, no sparkles executed yet")
    distiller.md_add_ledger()

    # Execute Creation Cycle
    distiller.md_add_txt("## 1. Creation Cycle")
    status_creation = distiller.sparkle(contract={
        'timeout': 1.0,
        # 'probes': ['life_cycle'],
        'stop_match_count': 'all',
        'tonics': {
            'Test 1': {
                'till_sparkle_in': ['tts__break'],
                'probes': ['life_cycle'],
            },
            '03.INFAB': {
                'till_sparkle_in': ['ttse__on_start'],
            },
        }
    })

    # Process Creation Cycle Results into MD
    distiller.md_add_mermaid_flow(status_creation)
    distiller.md_add_trace_table(status_creation)
    distiller.md_add_contract_details(status_creation)
    distiller.md_add_probe_history(status_creation)

    distiller.md_add_txt("### Intermediate Ledger Dump")
    distiller.md_add_ledger()

    # Execute Finish Cycle
    distiller.md_add_txt("## 2. Finish Cycle")
    dut.finish()

    status_finish = distiller.sparkle(contract={
        'timeout': 1.0,
        'probes': ['life_cycle'],
    })

    # Process Finish Cycle Results into MD
    distiller.md_add_mermaid_flow(status_finish)
    distiller.md_add_trace_table(status_finish)
    distiller.md_add_performance_top(status_finish, top_n=3)
    distiller.md_add_probe_history(status_finish)

    distiller.md_add_txt("### Final Ledger Dump")
    distiller.md_add_ledger()

    print(distiller.md_get_output())

    distiller.teardown_test_environment()

    # TEST 2 -------------------------------------------------------------------------------------------

    app = TestApp(2)
    distiller = app.dist
    dut = app.dut

    # Initialize the Markdown Report
    distiller.md_create(title="")
    distiller.md_add_txt("## TEST 2: Tonic delayed finish")

    distiller.md_add_txt("### Initial Ledger Dump\nFormula setup is done, no sparkles executed yet")
    distiller.md_add_ledger()

    # Execute Creation Cycle
    distiller.md_add_txt("## 1. Creation Cycle")
    status_creation = distiller.sparkle(contract={
        'timeout': 1.0,
        'probes': ['life_cycle'],
        'stop_match_count': 'all',
        'tonics': {
            'Test 2': {
                'till_sparkle_in': ['tts__break'],
            },
            '03.INFAB': {
                'till_sparkle_in': ['ttse__on_start'],
            },
        }
    })

    # Process Creation Cycle Results into MD
    distiller.md_add_mermaid_flow(status_creation)
    distiller.md_add_trace_table(status_creation)
    distiller.md_add_contract_details(status_creation)

    distiller.md_add_txt("### Intermediate Ledger Dump")
    distiller.md_add_ledger()

    # Execute Finish Cycle
    distiller.md_add_txt("## 2. Finish Cycle")
    dut.finish()

    status_finish = distiller.sparkle(contract={
        'timeout': 1.0,
        'probes': ['life_cycle'],
    })

    # Process Finish Cycle Results into MD
    distiller.md_add_mermaid_flow(status_finish)
    distiller.md_add_trace_table(status_finish)

    distiller.md_add_txt("### Final Ledger Dump")
    distiller.md_add_ledger()


    distiller.teardown_test_environment()

    distiller.md_add_txt("## TEST 3: Tonic delayed finish")

    # Print the compiled Markdown output to the console
    print(distiller.md_get_output())

    distiller.teardown_test_environment()

    # TEST 3 -------------------------------------------------------------------------------------------

    app = TestApp(3)
    distiller = app.dist
    dut = app.dut

    # Initialize the Markdown Report
    distiller.md_create(title="")
    distiller.md_add_txt("## TEST 3: Service Tonic Finish")

    distiller.md_add_txt("### Initial Ledger Dump\nFormula setup is done, no sparkles executed yet")
    distiller.md_add_ledger()

    # Execute Creation Cycle
    distiller.md_add_txt("## 1. Creation Cycle")
    status_creation = distiller.sparkle(contract={
        'timeout': 1.0,
        'probes': ['life_cycle'],
        'stop_match_count': 'all',
        'tonics': {
            'Test 3': {
                'till_sparkle_in': ['tts__break'],
            },
        }
    })

    # Process Creation Cycle Results into MD
    distiller.md_add_mermaid_flow(status_creation)
    distiller.md_add_trace_table(status_creation)
    distiller.md_add_contract_details(status_creation)

    distiller.md_add_txt("### Intermediate Ledger Dump")
    distiller.md_add_ledger()

    # Execute Finish Cycle
    distiller.md_add_txt("## 2. Finish Cycle")

    dut.a.finish()

    status_finish_a = distiller.sparkle(contract={
        'timeout': 1.0,
        'probes': ['life_cycle'],
        'stop_match_count': 'all',
        'tonics': {
            '04.INFC': {
                'till_sparkle_in': ['tts__break'],
            },
        }
    })

    distiller.md_add_mermaid_flow(status_finish_a)
    distiller.md_add_ledger()

    dut.finish()
    status_finish_b = distiller.sparkle(contract={
        'timeout': 1.0,
        'probes': ['life_cycle'],
    })

    # Process Finish Cycle Results into MD
    distiller.md_add_mermaid_flow(status_finish_b)
    distiller.md_add_trace_table(status_finish_b)

    distiller.md_add_txt("### Final Ledger Dump")
    distiller.md_add_ledger()

    # Print the compiled Markdown output to the console
    print(distiller.md_get_output())

    distiller.teardown_test_environment()


    print(' ----->>>> Copy app output and paste in markdown editor or https://markdownlivepreview.com/')




```

## `File: examples\connect_demo_http_server.py`
```python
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

```

## `File: examples\connect_demo_http_clients.py`
```python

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

```

## `File: examples\connect_demo_chat_server.py`
```python
import json

from TaskTonic import ttCatalyst, ttTonic, ttLog, ttFormula
from TaskTonic.ttTonicStore.ttStore import ttStore
from TaskTonic.ttTonicStore.ttConnect import ttTcpServer, ttTcpSession

# == Frontend Assets ========================================================================================

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>TaskTonic Chat</title>
    <style>
        body { font-family: sans-serif; background: #ece5dd; margin: 0; padding: 20px; }
        .container { background: white; padding: 20px; border-radius: 8px; max-width: 600px; margin: auto; 
                     box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        #chat-screen { display: none; flex-direction: column; height: 75vh; }
        #chat-box { flex-grow: 1; overflow-y: auto; padding: 10px; margin-bottom: 10px; background: #e5ddd5; 
                    border-radius: 4px; display: flex; flex-direction: column; gap: 8px; }
        .msg-row { display: flex; width: 100%; }
        .msg-row.me { justify-content: flex-end; }
        .msg-row.other { justify-content: flex-start; }
        .msg-row.sys { justify-content: center; }
        .msg-bubble { padding: 8px 12px; border-radius: 8px; max-width: 70%; word-wrap: break-word; }
        .me .msg-bubble { background: #dcf8c6; border-bottom-right-radius: 0; }
        .other .msg-bubble { background: #ffffff; border-bottom-left-radius: 0; }
        .sys .msg-bubble { background: transparent; font-style: italic; color: #666; font-size: 0.85em; }
        .name-label { font-weight: bold; font-size: 0.8em; color: #075e54; margin-bottom: 2px; }
        .input-area { display: flex; gap: 10px; }
        input[type="text"] { flex-grow: 1; padding: 10px; border: 1px solid #ccc; border-radius: 4px; }
        button { padding: 10px 20px; background: #075e54; color: white; border: none; border-radius: 4px; 
                 cursor: pointer; }
        button:hover { background: #128c7e; }
    </style>
</head>
<body>
    <div id="login-screen" class="container">
        <h2>Join the TaskTonic Room</h2>
        <div class="input-area">
            <input type="text" id="username" placeholder="Choose a chat name..." onkeypress="handleLoginKey(event)">
            <button onclick="login()">Enter Chat</button>
        </div>
    </div>
    <div id="chat-screen" class="container">
        <h2 style="margin-top: 0;">TaskTonic Chat</h2>
        <div id="chat-box"></div>
        <div class="input-area">
            <input type="text" id="msg-input" placeholder="Type your message (#history for full log)..." onkeypress="handleKey(event)">
            <button onclick="sendMsg()">Send</button>
        </div>
    </div>
    <script src="/app.js"></script>
</body>
</html>
"""

APP_JS = """
let ws;
let myName = "";

function login() {
    const nameInput = document.getElementById('username').value.trim();
    if (!nameInput) {
        alert("Please enter a chat name first!");
        return;
    }
    myName = nameInput;

    document.getElementById('login-screen').style.display = 'none';
    document.getElementById('chat-screen').style.display = 'flex';

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/chat`);

    ws.onopen = () => {
        ws.send(JSON.stringify({type: 'login', name: myName}));
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === 'clear') {
            document.getElementById('chat-box').innerHTML = '';
        } else {
            displayMessage(msg);
        }
    };

    // Redirect when the socket drops
    ws.onclose = () => {
        window.location.href = '/exit.html';
    };
}

function handleLoginKey(e) {
    if (e.key === 'Enter') {
        login();
    }
}

function sendMsg() {
    const input = document.getElementById('msg-input');
    const text = input.value.trim();
    if (!text || !ws) {
        return;
    }

    ws.send(JSON.stringify({type: 'msg', text: text}));
    input.value = '';
}

function handleKey(e) {
    if (e.key === 'Enter') {
        sendMsg();
    }
}

function displayMessage(msg) {
    const box = document.getElementById('chat-box');
    const row = document.createElement('div');
    row.className = 'msg-row';

    if (msg.type === 'system') {
        row.classList.add('sys');
        const bubble = document.createElement('div');
        bubble.className = 'msg-bubble';
        bubble.innerText = msg.text;
        row.appendChild(bubble);
    } else {
        row.classList.add(msg.name === myName ? 'me' : 'other');
        const bubble = document.createElement('div');
        bubble.className = 'msg-bubble';

        if (msg.name !== myName) {
            const nameLabel = document.createElement('div');
            nameLabel.className = 'name-label';
            nameLabel.innerText = msg.name;
            bubble.appendChild(nameLabel);
        }

        const textNode = document.createTextNode(msg.text);
        bubble.appendChild(textNode);
        row.appendChild(bubble);
    }

    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
}
"""

EXIT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Disconnected</title>
    <style>
        body { font-family: sans-serif; background: #ece5dd; display: flex; 
               justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .box { background: white; padding: 40px; border-radius: 8px; text-align: center; 
               box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        a { display: inline-block; margin-top: 20px; padding: 10px 20px; background: #075e54; 
            color: white; text-decoration: none; border-radius: 4px; }
        a:hover { background: #128c7e; }
    </style>
</head>
<body>
    <div class="box">
        <h2>Connection Lost</h2>
        <p>You have been disconnected from the chat server.</p>
        <a href="/">Reconnect to Chat</a>
    </div>
</body>
</html>
"""


# == Store Logic =================================================================================
class AppStore(ttStore):
    _tt_is_service = 'app_store'
    _tt_auto_finish_without_infusions = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        server = self.at('server')
        chat = server.at('chat')
        with self.group(notify=False):
            server['files'] = INDEX_HTML
            server['file_hdrs'] = {'Content-Type': 'text/html'}

            server['files/app.js'] = APP_JS
            server['file_hdrs/app.js'] = {'Content-Type': 'application/javascript'}

            server['files/exit.html'] = EXIT_HTML
            server['file_hdrs/exit.html'] = {'Content-Type': 'text/html'}

            server['files/style.css'] = ''
            server['file_hdrs/style.css'] = {'Content-Type': 'text/css'}

            # Store as JSON string to be consistent with messages
            chat['#'] = json.dumps({"type": "system", "text": "--- chatbox opened ---"})


# == Server & Session Logic =================================================================================

class ChatServer(ttTcpServer):
    """The main TCP server listening for incoming connections."""

    def __init__(self, host=None, port=None, **kwargs):
        super().__init__(
            '0.0.0.0' if host is None else host,
            8080 if port is None else port,
            'http',
            max_clients=-1,
            **kwargs
        )

    def ttse__on_new_session(self, connection):
        ChatSession(connection=connection)


class ChatSession(ttTcpSession):
    """A stateful session that handles both initial HTTP requests and the persistent WebSocket."""

    def __init__(self, connection, **kwargs):
        path_router = {
            'GET': {
                '/': 'ttse__on_http_get_file',
            },
        }
        super().__init__(connection, path_router, **kwargs)

        self.store = AppStore()
        self.files = self.store.at('server/files')
        self.file_hdrs = self.store.at('server/file_hdrs')
        self.chat = self.store.at('server/chat')
        self.username = None

    def ttse__on_start(self):
        self.to_state('static')

    # -- HTTP Handling (Serving the frontend) ---------------------------------------------------------------
    def ttse_static__on_http_get_file(self, method, path, headers):
        if path.startswith('/'): path = path[1:]
        content = self.files.get(path)
        content_headers = self.file_hdrs.get(path)
        if content is not None and content_headers is not None:
            self.ttsc__send(content, status=200, headers=content_headers)
        else:
            self.ttsc__send_error(404)

    # -- WebSocket Handling (The real-time chat) ------------------------------------------------------------
    def ttse_static__ws_connected(self, path):
        self.to_state('socket')

    def ttse_socket__on_enter(self):
        self.log("WebSocket connected")
        self.chat.subscribe('/', self.ttse__on_chat_broadcast, recursive=True)

    def ttse_socket__ws_disconnected(self, path):
        self.finish()

    def ttse_socket__ws_rcv_data(self, path, data):
        self.log(f'RCV: path {path}: {data}')
        try:
            payload = json.loads(data)
            msg_type = payload.get('type')

            if msg_type == 'login':
                self.username = payload.get('name', 'Anonymous')
                self.log(f"User logged in: {self.username}")
                self.chat['#'] = json.dumps({"type": "system", "text": f"{self.username} joined the room!"})

            elif msg_type == 'msg':
                text = payload.get('text', '')
                if self.username and text:
                    line = text.strip().lower()
                    if line  == '#history':
                        # Send clear command ONLY to this specific client session
                        self.ttsc__send(json.dumps({"type": "clear"}))

                        # Dump the whole chat tree and resend it chronologically to this client
                        for _, stored_msg in self.chat.dump():
                            if stored_msg is not None:
                                self.ttsc__send(stored_msg)

                    elif line == '#shutdown':
                        self.base.finish() # shutdown server

                    else:
                        # Normal message, append to store (which auto-broadcasts to all)
                        self.chat['#'] = json.dumps({"type": "chat", "name": self.username, "text": text})

        except json.JSONDecodeError:
            self.log("Received invalid JSON over WebSocket.")

    # -- Store Event (Broadcasting) -------------------------------------------------------------------------
    def ttse_socket__on_chat_broadcast(self, updates):
        self.log(self.chat.dumps())
        for path, new_val, old_val, source in updates:
            self.ttsc__send(new_val)

    # -- Guaranteed Cleanup ---------------------------------------------------------------------------------
    def ttse__on_finished(self):
        """Executed reliably upon Tonic destruction, guaranteeing safe unsubscriptions."""
        self.log(f"Session closing. User: {self.username}")
        self.store.unsubscribe(self)

        if self.username:
            self.chat['#'] = json.dumps({"type": "system", "text": f"{self.username} has left the room."})


class ChatApp(ttFormula):

    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'CONNECT DEMO CHAT SERVER'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        AppStore()
        ChatServer(name='chat_server')


# == Entry Point ============================================================================================
if __name__ == '__main__':
    ChatApp()


```

## `File: examples\connect_demo_http_get.py`
```python
from TaskTonic.ttTonicStore.ttConnect import ttHttpGet
from TaskTonic import ttTonic, ttFormula, ttLog

class MyGetInfoClient(ttTonic):
    def ttse__on_start(self):
        self.log("Fetching info...")
        # Spawns a GET request. The result is returned via Sparkle.
        ttHttpGet(
            name='info_req',
            host='jsonplaceholder.typicode.com',
            port=80,
            path='/todos/1'
        )

    def ttse__on_http_req_result(self, client, result, status, data):
        if result == 'success':
            self.log(f"Info (Status {status}): {data}")
        else:
            self.log("Failed to fetch info.")
        self.finish()

class App(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'CONNECT DEMO Getting info from the web'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        MyGetInfoClient()
#
if __name__ == "__main__":
    App()

```

