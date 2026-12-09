import time
from TaskTonic.ttTonic import ttTonic, ttService
from TaskTonic.ttFormula import ttFormula
from TaskTonic.ttLedger import ttLedger


# --- 1. Demo Services & Tonics ---

class DatabaseService(ttService):
    def ttse__on_start(self):
        print("    [DatabaseService] Started. Connecting to DB...")
        # Automatically attached to PrimaryDB in the Ledger via the current scope
        SocketHandler(name="DbSocket")

    def ttse__on_service_base_added(self, new_client):
        print(f"    [DatabaseService] Welcome new client: {new_client.name}")

    def ttse__on_finished(self):
        print("    [DatabaseService] Shutting down. No clients left.")


class SocketHandler(ttTonic):
    def ttse__on_finished(self):
        print("    [SocketHandler] Socket closed.")


class NormalWidget(ttTonic):
    def ttse__on_finished(self):
        print("    [DashboardWidget] Widget cleaned up.")


class CrucialNetwork(ttTonic):
    def ttse__on_finished(self):
        print("    [NetworkConnection] Crucial Network connection lost (triggering cascade).")


class AppController(ttTonic):
    def ttse__on_start(self):
        self.to_state("init", "wait")

        # Build the component tree
        DatabaseService(name="PrimaryDB")
        NormalWidget(name="DashboardWidget")
        self.mark_crucial(CrucialNetwork(name="NetworkConnection"))

        # Start the work process
        self.ttsc__do_work()

    def ttse_init_wait__on_enter(self):
        print("    [MainController] Entered state (init, wait)")

    def ttsc_init_wait__do_work(self):
        print("    [MainController] Doing specific work while in init/wait.")
        print("\n    >>> Work complete! AppController is initiating self-shutdown...\n")

        # This will trigger the Two-Phase Teardown cascade through the entire Ledger
        self.finish()

    def ttse__on_finished(self):
        print("    [MainController] AppController gracefully shut down.")


# --- 2. The Application Bootstrapper (Ignition Switch) ---

class LocalDemoApp(ttFormula):
    def creating_formula(self):
        """
        Populates the Ledger's Store with configuration data.
        Returns a tuple of key-value pairs.
        """
        return (
            ('tasktonic/project/name', 'TaskTonic V0.3 Automated Demo'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/catalysts', {
                # We define our main execution engine here
                'MainLoop': {'type': 'MainCatalyst', 'auto_start': False, 'is_main': True}
            })
        )

    def creating_starting_tonics(self):
        """
        This is executed cleanly within the execution scope of the Main Catalyst.
        """
        print("\n=== FORMULA IGNITION: BUILDING ROOT TONICS ===")
        AppController(name="MainController")


# --- 3. Main Execution Script ---

if __name__ == "__main__":
    print("=== STARTING TASKTONIC V0.3 ===")

    # 1. Instantiate the formula.
    # This automatically sets up the Ledger, Store, and Catalysts,
    # starts the Root Tonics, and drains the execution queue until empty.
    app = LocalDemoApp()

    # 2. When the script reaches this point, the Catalyst has processed all
    # initializations AND the subsequent teardown cascade, and stopped itself.
    print("\n=== SYSTEM STOPPED ===")

    # Verify that the Ledger is completely clean
    ledger = ttLedger()
    print("Final Ledger State (Should be completely empty):")
    print(ledger.sdump())
