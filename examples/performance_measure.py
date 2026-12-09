from TaskTonic import *
import time

class Primary(ttTonic):
    _tt_flavor = {
        # 'catalyst': {'type': ttCatalyst, 'name': 'PriCat'}
    }

    _times = 1_000
    _started = None
    _stopped = None

    def __init__(self, name=None):
        super().__init__(name)
        self.sec = None
        self.times = Primary._times

    def ttse__on_start(self):
        self.sec = Secondary()

    def ttse__on_secondary_rdy(self):
        Primary._started = time.time()
        self.sec.ttsc__process(self.times)

    def ttse__on_processed(self, cnt):
        self.log(f'Result: {cnt}')
        if cnt > 0:
            self.sec.ttsc__process(cnt)
        else:
            Primary._stopped = time.time()
            self.finish()


class Secondary(ttTonic):
    _tt_flavor = {
        'catalyst': {'type': ttCatalyst,'name':'SecCat'}
    }

    def __init__(self, name=None):
        super().__init__(name)

    def ttse__on_start(self):
        self._tt_parent.ttse__on_secondary_rdy()

    def ttsc__process(self, cnt):
        self.log(f'Processing item {cnt}')
        cnt -= 1
        self._tt_parent.ttse__on_processed(cnt)


class myApp(ttFormula):
    _tt_flavor = {
        'log_mode': 'full',
    }
    def creating_formula(self):
        return (
            ('tasktonic/distiller/screen_print', True),
            ('tasktonic/distiller/screen_dump', False),
            ('tasktonic/distiller/slow_sparkle_sec', 0.1),
            ('tasktonic/tonic/default_log_mode', 'stealth'),
        )

    def creating_starting_tonics(self):
        self.mark_crucial(Primary())


if __name__ == '__main__':
    print(40*'-='+'-')
    Primary._times = 10_000
    print(f'BEGIN PERFORMANCE MEASURE (count = {Primary._times})')
    print(40*'-='+'-')

    app = myApp()
    app.sparkle()

    print(40*'-='+'-')
    print(f'END PERFORMANCE MEASURE')
    print(f'count =        {Primary._times}')
    print(f'sparkles =     {Primary._times*2}')
    print(f'duration =     {(Primary._stopped - Primary._started):.3f}')
    print(f'sparkles/sec = {(Primary._times*2)/(Primary._stopped - Primary._started):.2f}')
    print(40*'-='+'-')



