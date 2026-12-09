# Voorbeeld: test_placebo_substitution.py
from TaskTonic import ttFormula, ttTonic


# =============================================================================
# 1. PRODUCTIECODE (100% ongewijzigd, weet niets van tests of ttPlacebo!)
# =============================================================================
class NetworkDownloader(ttTonic):
    def __init__(self, endpoint_url, retries=3):
        super().__init__(name="NetDownloader")
        self.endpoint_url = endpoint_url
        self.retries = retries

    def ttsc__fetch_payload(self, version_tag):
        # Echte zware socket-code die we tijdens de unit-test van UpdateManager NIET willen draaien
        raise RuntimeError("Real network should not be called during unit test!")


class UpdateManager(ttTonic):
    def ttse__on_start(self):
        # Maakt gewoon NetworkDownloader aan met eigen constructor-argumenten
        self.downloader = NetworkDownloader("https://api.tasktonic.dev", retries=5)
        self.to_state("idle")

    def ttsc_idle__run_update(self):
        self.to_state("downloading")
        self.downloader.ttsc__fetch_payload("v0.3.0")

    def ttse_downloading__on_download_complete(self, data):
        self.log(f"Update {data['version']} installed!", markers=["INSTALLED"])
        self.to_state("completed")


# =============================================================================
# 2. TESTSCRIPT (Substitueert NetworkDownloader door ttPlacebo)
# =============================================================================
class UpdateTestFormula(ttFormula):
    def creating_starting_tonics(self):
        # Vervang NetworkDownloader transparant door een ttPlacebo!
        self.distiller.substitute(NetworkDownloader, name="MockNet")

        # Start de TUT (Tonic Under Test)
        self.tut = UpdateManager(name="UpdaterTUT")


if __name__ == "__main__":
    app = UpdateTestFormula(real_time=False)
    distiller = app.distilling()

    scenario = distiller.create_scenario("Test TUT with Placebo Infusion")

    # Stap 1: Wacht tot TUT in 'idle' staat en geef het commando om te updaten
    scenario.add_step("Trigger Update").expect(
        tonic="UpdaterTUT",
        on_state="idle",
    ).on_match(
        trigger_sparkle=("UpdaterTUT", "ttsc__run_update", ()),
    )

    # Stap 2: Wacht tot de Placebo 'ttsc__fetch_payload' opvangt, en laat de Placebo
    # direct terugpraten naar zijn parent (UpdaterTUT) via 'reply_from_placebo'!
    scenario.add_step("Placebo Intercepts & Replies").expect(
        tonic="MockNet",
        on_sparkle="ttsc__fetch_payload",
    ).on_match(
        reply_from_placebo=(
            "MockNet",
            "ttse__on_download_complete",
            ({"version": "v0.3.0", "ok": True},),
        ),
    )

    # Stap 3: Controleer of de TUT netjes naar 'completed' gaat
    scenario.add_step("Verify Completed").expect(
        tonic="UpdaterTUT",
        on_state="completed",
    )

    trace = scenario.execute(timeout_sec=1.0)
    assert trace.result() is True

    # Je kunt zowel de constructor-argumenten als de Sparkle-argumenten op de Placebo controleren:
    mock_net = app.ledger.get_tonic_by_name("MockNet")
    assert mock_net.init_args == ("https://api.tasktonic.dev",)
    assert mock_net.init_kwargs == {"retries": 5}
    assert trace.get_probes("call_args", tonic_name="MockNet")[0][1] == ("v0.3.0",)

    app.finish_distilling(reset_framework=True)