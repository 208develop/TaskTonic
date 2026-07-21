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