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



