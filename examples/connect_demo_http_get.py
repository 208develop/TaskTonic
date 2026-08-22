from TaskTonic.ttTonicStore.ttConnect import ttHttpGet
from TaskTonic import ttTonic, ttFormula, ttLog

class MyGetInfoClient(ttTonic):
    def ttse__on_start(self):
        self.log("Fetching info...")
        # Spawns a GET request. The result is returned via Sparkle.
        ttHttpGet(
            name='info_req',
            host='jsonplaceholder.typicode.com',
            port=80,
            path='/todos/1'
        )

    def ttse__on_http_req_result(self, client, result, status, data):
        if result == 'success':
            self.log(f"Info (Status {status}): {data}")
        else:
            self.log("Failed to fetch info.")
        self.finish()

class App(ttFormula):
    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'CONNECT DEMO Getting info from the web'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        MyGetInfoClient()
#
if __name__ == "__main__":
    App()
