# TaskTonic/ttCraft/ttTkInter/ttTkinterCatalyst.py
import atexit
import os
import sys
import time
import tkinter as tk

from ..ttUiCatalyst import ttUiCatalyst


def _ensure_tcl_tk_env():
    """Resolves TCL_LIBRARY / TK_LIBRARY in Windows venvs (Python 3.13 lookup bug)."""
    if sys.platform != "win32":
        return

    tcl_env = os.environ.get("TCL_LIBRARY", "")
    tk_env = os.environ.get("TK_LIBRARY", "")
    tcl_ok = bool(tcl_env) and os.path.isdir(tcl_env)
    tk_ok = bool(tk_env) and os.path.isdir(tk_env)
    if tcl_ok and tk_ok:
        return

    candidate_roots = (
        os.path.join(sys.base_prefix, "tcl"),
        os.path.join(sys.prefix, "tcl"),
    )
    for tcl_root in candidate_roots:
        if not os.path.isdir(tcl_root):
            continue

        entries = sorted(os.listdir(tcl_root))
        if not tcl_ok:
            for entry in entries:
                if entry.startswith("tcl"):
                    full = os.path.join(tcl_root, entry)
                    if os.path.isfile(os.path.join(full, "init.tcl")):
                        os.environ["TCL_LIBRARY"] = full
                        tcl_ok = True
                        break

        if not tk_ok:
            for entry in entries:
                if entry.startswith("tk"):
                    full = os.path.join(tcl_root, entry)
                    if os.path.isfile(os.path.join(full, "tk.tcl")):
                        os.environ["TK_LIBRARY"] = full
                        tk_ok = True
                        break

        if tcl_ok and tk_ok:
            return


def _create_hidden_tk_root() -> tk.Tk:
    """Creates a hidden tk.Tk() root with retry for the transient Windows Tcl init.tcl glitch."""
    _ensure_tcl_tk_env()
    last_exc = None
    for attempt in range(3):
        try:
            root = tk.Tk()
            root.withdraw()
            return root
        except tk.TclError as exc:
            last_exc = exc
            if "init.tcl" not in str(exc) or attempt == 2:
                raise
            time.sleep(0.02 * (attempt + 1))

    raise last_exc


class ttTkinterCatalyst(ttUiCatalyst):
    """
    Tkinter-backed MainCatalyst for TaskTonic v0.3.
    Reuses a single hidden tk.Tk() root per process (analogous to QApplication.instance()),
    cleans up child widgets on loop exit, and destroys the Tcl interpreter at process exit.
    """

    _shared_tk_root = None
    _atexit_registered = False

    @classmethod
    def _acquire_shared_root(cls) -> tk.Tk:
        root = cls._shared_tk_root
        if root is not None:
            try:
                if root.winfo_exists():
                    root.withdraw()
                    return root
            except tk.TclError:
                pass
            cls._shared_tk_root = None

        root = _create_hidden_tk_root()
        cls._shared_tk_root = root
        if not cls._atexit_registered:
            atexit.register(cls._destroy_shared_root)
            cls._atexit_registered = True
        return root

    @classmethod
    def _destroy_shared_root(cls):
        root = cls._shared_tk_root
        cls._shared_tk_root = None
        if root is not None:
            try:
                if root.winfo_exists():
                    root.destroy()
            except tk.TclError:
                pass

    def _init_ui_backend(self):
        self._bg_poll_ms = max(
            1,
            int(self.ledger.formula.get("tasktonic/ui/tk_poll_ms", 10)),
        )
        self._tk_root = self._acquire_shared_root()
        self._wake_after_id = None
        self._timer_after_id = None

    @property
    def tk_root(self):
        """Returns the hidden root tk.Tk instance driving the Tcl/Tk event loop."""
        return self._tk_root

    def _post_ui_wake(self):
        root = self._tk_root
        if root is None:
            return

        # Tcl/Tk is single-threaded: only call root.after() from the UI thread.
        # Background threads rely on _wake_pending + the bounded idle timer in _arm_ui_timer().
        if not self.is_current_thread():
            return

        if self._wake_after_id is not None:
            return

        try:
            self._wake_after_id = root.after(0, self._on_tk_wake)
        except tk.TclError:
            self._wake_after_id = None

    def _on_tk_wake(self):
        self._wake_after_id = None
        self._pump_ui_slice()

    def _on_tk_timer(self):
        self._timer_after_id = None
        self._pump_ui_slice()

    def _arm_ui_timer(self, delay_ms: int):
        root = self._tk_root
        if root is None:
            return

        self._cancel_ui_timer()
        with self._wake_lock:
            if self._wake_pending:
                effective_ms = 0
            else:
                effective_ms = min(delay_ms, self._bg_poll_ms)

        try:
            self._timer_after_id = root.after(effective_ms, self._on_tk_timer)
        except tk.TclError:
            self._timer_after_id = None

    def _cancel_ui_timer(self):
        root = self._tk_root
        timer_id = self._timer_after_id
        self._timer_after_id = None
        if root is not None and timer_id is not None:
            try:
                root.after_cancel(timer_id)
            except tk.TclError:
                pass

    def _cancel_ui_wake(self):
        root = self._tk_root
        wake_id = self._wake_after_id
        self._wake_after_id = None
        if root is not None and wake_id is not None:
            try:
                root.after_cancel(wake_id)
            except tk.TclError:
                pass

    def _run_ui_loop(self):
        root = self._tk_root
        if root is None:
            return
        root.mainloop()

    def _quit_ui_loop(self):
        root = self._tk_root
        if root is None:
            return
        try:
            root.quit()
        except tk.TclError:
            pass

    def _on_loop_exit(self):
        self._cancel_ui_timer()
        self._cancel_ui_wake()

        root = self._tk_root
        self._tk_root = None
        if root is not None:
            try:
                if root.winfo_exists():
                    for child in list(root.winfo_children()):
                        try:
                            child.destroy()
                        except tk.TclError:
                            pass
            except tk.TclError:
                pass