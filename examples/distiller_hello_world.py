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



