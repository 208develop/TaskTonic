'''
Deprecated!!!

Replace modules from this directory to ttCraft (finals) or ttLab (experimentals)
'''



from .ttTimerScheduled import (ttTimerEveryYear, ttTimerEveryMonth, ttTimerEveryWeek, ttTimerEveryDay,
                               ttTimerEveryHour, ttTimerEveryMinute)

# Optional imports for PySide6
try:
    from .ttPyside6Ui import ttPyside6Ui
    from .ttPysideWidget import ttPysideWindow, ttPysideWidget
except ImportError:
    pass

# Optional imports for Tkinter
try:
    from .ttTkinterUi import ttTkinterUi
    from .ttTkinterWidget import ttTkinterFrame
except ImportError:
    pass