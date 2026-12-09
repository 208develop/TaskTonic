# __main__.py
import os

START_CODE = """\
from TaskTonic import ttFormula, ttTimerParcel, ttTimerRepeat, ttTonic

\"\"\"
Welcome to TaskTonic v0.3!

This is Hello World, the TaskTonic way.
Run this file directly to see Sparkles, states, and non-blocking timers in action.
\"\"\"


class HelloWorld(ttTonic):
    def __init__(self, interval=1.5):
        super().__init__(name="HelloWorld")
        self.interval = interval

    def ttse__on_start(self):
        ttTimerRepeat(seconds=self.interval, name="step")
        self.to_state("hello")

    def ttse_hello__on_enter(self):
        self.log("Hello world")

    def ttse_hello__on_tmr_step(self, parcel: ttTimerParcel):
        self.to_state("welcome")

    def ttse_welcome__on_enter(self):
        self.log("Welcome to TaskTonic")

    def ttse_welcome__on_tmr_step(self, parcel: ttTimerParcel):
        self.to_state("ending")

    def ttse_ending__on_tmr_step(self, parcel: ttTimerParcel):
        self.finish()


class HelloWorldApp(ttFormula):
    def creating_formula(self):
        return {
            "tasktonic/project/name": "HELLO WORLD",
            "tasktonic/distiller": "logging",
            "tasktonic/distiller/output": "screen_text",
            "tasktonic/distiller/log_default": "QUIET",
        }

    def creating_starting_tonics(self):
        HelloWorld(interval=1.5)


if __name__ == "__main__":
    HelloWorldApp.brew().sparkle()
"""


def generate_starter_file():
    filename = "hellotasktonic.py"

    print("Welcome to TaskTonic!")

    if os.path.exists(filename):
        print(f"Starter file '{filename}' already exists in this directory.")
        return

    with open(filename, "w", encoding="utf-8") as f:
        f.write(START_CODE)

    print(f"Created starter file: {filename}")
    print(f"Run it directly with: python {filename}")


if __name__ == "__main__":
    generate_starter_file()