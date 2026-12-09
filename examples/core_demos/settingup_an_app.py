from TaskTonic import ttFormula, ttTonic

class A(ttTonic):
    def __init__(self):
        ttTonic.__init__(self)
        b=B()
class B(ttTonic):
    def __init__(self):
        ttTonic.__init__(self)
        c=C()
class C(ttTonic):
    def __init__(self):
        ttTonic.__init__(self)

class MyActivity(ttTonic):

    def __init__(self):
        super().__init__(name='MyActivity')
        a=A()
        self.sec_count = 4

    def ttse__on_start(self):
        self.log("MyActivity started")
        self.log(self.ledger.sdump())
        self.ttsc__action()
        self.to_state('init')
        self.ttsc__action()
        self.ttsc__do_something()
        self.ttsc__do_something('after start')
        self.ttsc__do_something(data='after start')
        self.to_state('aa', layer=1)
        self.ttsc__sec_action()

    def ttsc__do_something(self, data=None):
        self.log(f"MyActivity doing something [{data}]")

    def ttsc__action(self):
        self.log("MyActivity action")

    def ttse_init__on_enter(self):
        self.log("MyActivity init")

    def ttsc_init__action(self):
        self.log("MyActivity init action")

    def ttse_init__on_exit(self):
        self.log("MyActivity init exit")

    def ttsc_1_aa__sec_action(self):
        self.sec_count -= 1
        self.log(f"MyActivity[aa] secondary action ({self.sec_count})")
        if self.sec_count:
            self.to_state('bb', layer=1)
            self.ttsc__sec_action()
        else:
            self.finish()

    def ttsc_1_bb__sec_action(self):
        self.log("MyActivity[bb] secondary action")
        self.to_state('aa', layer=1)
        self.ttsc__sec_action()



    def ttse__on_finished(self):
        self.log("MyActivity finished")


class MyTestApp(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'Mijn Test App v0.3'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/catalysts', {
                'MainLoop': {'type': 'MainCatalyst', 'auto_start': False, 'is_main': True}
            })
        )

    def creating_starting_tonics(self):
        # Hier gaan straks je root tonics gestart worden
        # Bijv: MyRootTonic(name="RootWorker")
        MyActivity()

if __name__ == "__main__":
    app = MyTestApp()
