import json

from TaskTonic import ttCatalyst, ttTonic, ttLog, ttFormula
from TaskTonic.ttTonicStore.ttStore import ttStore
from TaskTonic.ttTonicStore.ttConnect import ttTcpServer, ttTcpSession

# == Frontend Assets ========================================================================================

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>TaskTonic Chat</title>
    <style>
        body { font-family: sans-serif; background: #ece5dd; margin: 0; padding: 20px; }
        .container { background: white; padding: 20px; border-radius: 8px; max-width: 600px; margin: auto; 
                     box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        #chat-screen { display: none; flex-direction: column; height: 75vh; }
        #chat-box { flex-grow: 1; overflow-y: auto; padding: 10px; margin-bottom: 10px; background: #e5ddd5; 
                    border-radius: 4px; display: flex; flex-direction: column; gap: 8px; }
        .msg-row { display: flex; width: 100%; }
        .msg-row.me { justify-content: flex-end; }
        .msg-row.other { justify-content: flex-start; }
        .msg-row.sys { justify-content: center; }
        .msg-bubble { padding: 8px 12px; border-radius: 8px; max-width: 70%; word-wrap: break-word; }
        .me .msg-bubble { background: #dcf8c6; border-bottom-right-radius: 0; }
        .other .msg-bubble { background: #ffffff; border-bottom-left-radius: 0; }
        .sys .msg-bubble { background: transparent; font-style: italic; color: #666; font-size: 0.85em; }
        .name-label { font-weight: bold; font-size: 0.8em; color: #075e54; margin-bottom: 2px; }
        .input-area { display: flex; gap: 10px; }
        input[type="text"] { flex-grow: 1; padding: 10px; border: 1px solid #ccc; border-radius: 4px; }
        button { padding: 10px 20px; background: #075e54; color: white; border: none; border-radius: 4px; 
                 cursor: pointer; }
        button:hover { background: #128c7e; }
    </style>
</head>
<body>
    <div id="login-screen" class="container">
        <h2>Join the TaskTonic Room</h2>
        <div class="input-area">
            <input type="text" id="username" placeholder="Choose a chat name..." onkeypress="handleLoginKey(event)">
            <button onclick="login()">Enter Chat</button>
        </div>
    </div>
    <div id="chat-screen" class="container">
        <h2 style="margin-top: 0;">TaskTonic Chat</h2>
        <div id="chat-box"></div>
        <div class="input-area">
            <input type="text" id="msg-input" placeholder="Type your message (#history for full log)..." onkeypress="handleKey(event)">
            <button onclick="sendMsg()">Send</button>
        </div>
    </div>
    <script src="/app.js"></script>
</body>
</html>
"""

APP_JS = """
let ws;
let myName = "";

function login() {
    const nameInput = document.getElementById('username').value.trim();
    if (!nameInput) {
        alert("Please enter a chat name first!");
        return;
    }
    myName = nameInput;

    document.getElementById('login-screen').style.display = 'none';
    document.getElementById('chat-screen').style.display = 'flex';

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    ws = new WebSocket(`${protocol}//${window.location.host}/chat`);

    ws.onopen = () => {
        ws.send(JSON.stringify({type: 'login', name: myName}));
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === 'clear') {
            document.getElementById('chat-box').innerHTML = '';
        } else {
            displayMessage(msg);
        }
    };

    // Redirect when the socket drops
    ws.onclose = () => {
        window.location.href = '/exit.html';
    };
}

function handleLoginKey(e) {
    if (e.key === 'Enter') {
        login();
    }
}

function sendMsg() {
    const input = document.getElementById('msg-input');
    const text = input.value.trim();
    if (!text || !ws) {
        return;
    }

    ws.send(JSON.stringify({type: 'msg', text: text}));
    input.value = '';
}

function handleKey(e) {
    if (e.key === 'Enter') {
        sendMsg();
    }
}

function displayMessage(msg) {
    const box = document.getElementById('chat-box');
    const row = document.createElement('div');
    row.className = 'msg-row';

    if (msg.type === 'system') {
        row.classList.add('sys');
        const bubble = document.createElement('div');
        bubble.className = 'msg-bubble';
        bubble.innerText = msg.text;
        row.appendChild(bubble);
    } else {
        row.classList.add(msg.name === myName ? 'me' : 'other');
        const bubble = document.createElement('div');
        bubble.className = 'msg-bubble';

        if (msg.name !== myName) {
            const nameLabel = document.createElement('div');
            nameLabel.className = 'name-label';
            nameLabel.innerText = msg.name;
            bubble.appendChild(nameLabel);
        }

        const textNode = document.createTextNode(msg.text);
        bubble.appendChild(textNode);
        row.appendChild(bubble);
    }

    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
}
"""

EXIT_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Disconnected</title>
    <style>
        body { font-family: sans-serif; background: #ece5dd; display: flex; 
               justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .box { background: white; padding: 40px; border-radius: 8px; text-align: center; 
               box-shadow: 0 4px 6px rgba(0,0,0,0.1); }
        a { display: inline-block; margin-top: 20px; padding: 10px 20px; background: #075e54; 
            color: white; text-decoration: none; border-radius: 4px; }
        a:hover { background: #128c7e; }
    </style>
</head>
<body>
    <div class="box">
        <h2>Connection Lost</h2>
        <p>You have been disconnected from the chat server.</p>
        <a href="/">Reconnect to Chat</a>
    </div>
</body>
</html>
"""


# == Store Logic =================================================================================
class AppStore(ttStore):
    _tt_is_service = 'app_store'
    _tt_auto_finish_without_infusions = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        server = self.at('server')
        chat = server.at('chat')
        with self.group(notify=False):
            server['files'] = INDEX_HTML
            server['file_hdrs'] = {'Content-Type': 'text/html'}

            server['files/app.js'] = APP_JS
            server['file_hdrs/app.js'] = {'Content-Type': 'application/javascript'}

            server['files/exit.html'] = EXIT_HTML
            server['file_hdrs/exit.html'] = {'Content-Type': 'text/html'}

            server['files/style.css'] = ''
            server['file_hdrs/style.css'] = {'Content-Type': 'text/css'}

            # Store as JSON string to be consistent with messages
            chat['#'] = json.dumps({"type": "system", "text": "--- chatbox opened ---"})


# == Server & Session Logic =================================================================================

class ChatServer(ttTcpServer):
    """The main TCP server listening for incoming connections."""

    def __init__(self, host=None, port=None, **kwargs):
        super().__init__(
            '0.0.0.0' if host is None else host,
            8080 if port is None else port,
            'http',
            max_clients=-1,
            **kwargs
        )

    def ttse__on_new_session(self, connection):
        ChatSession(connection=connection)


class ChatSession(ttTcpSession):
    """A stateful session that handles both initial HTTP requests and the persistent WebSocket."""

    def __init__(self, connection, **kwargs):
        path_router = {
            'GET': {
                '/': 'ttse__on_http_get_file',
            },
        }
        super().__init__(connection, path_router, **kwargs)

        self.store = AppStore()
        self.files = self.store.at('server/files')
        self.file_hdrs = self.store.at('server/file_hdrs')
        self.chat = self.store.at('server/chat')
        self.username = None

    def ttse__on_start(self):
        self.to_state('static')

    # -- HTTP Handling (Serving the frontend) ---------------------------------------------------------------
    def ttse_static__on_http_get_file(self, method, path, headers):
        if path.startswith('/'): path = path[1:]
        content = self.files.get(path)
        content_headers = self.file_hdrs.get(path)
        if content is not None and content_headers is not None:
            self.ttsc__send(content, status=200, headers=content_headers)
        else:
            self.ttsc__send_error(404)

    # -- WebSocket Handling (The real-time chat) ------------------------------------------------------------
    def ttse_static__ws_connected(self, path):
        self.to_state('socket')

    def ttse_socket__on_enter(self):
        self.log("WebSocket connected")
        self.chat.subscribe('/', self.ttse__on_chat_broadcast, recursive=True)

    def ttse_socket__ws_disconnected(self, path):
        self.finish()

    def ttse_socket__ws_rcv_data(self, path, data):
        self.log(f'RCV: path {path}: {data}')
        try:
            payload = json.loads(data)
            msg_type = payload.get('type')

            if msg_type == 'login':
                self.username = payload.get('name', 'Anonymous')
                self.log(f"User logged in: {self.username}")
                self.chat['#'] = json.dumps({"type": "system", "text": f"{self.username} joined the room!"})

            elif msg_type == 'msg':
                text = payload.get('text', '')
                if self.username and text:
                    line = text.strip().lower()
                    if line  == '#history':
                        # Send clear command ONLY to this specific client session
                        self.ttsc__send(json.dumps({"type": "clear"}))

                        # Dump the whole chat tree and resend it chronologically to this client
                        for _, stored_msg in self.chat.dump():
                            if stored_msg is not None:
                                self.ttsc__send(stored_msg)

                    elif line == '#shutdown':
                        self.base.finish() # shutdown server

                    else:
                        # Normal message, append to store (which auto-broadcasts to all)
                        self.chat['#'] = json.dumps({"type": "chat", "name": self.username, "text": text})

        except json.JSONDecodeError:
            self.log("Received invalid JSON over WebSocket.")

    # -- Store Event (Broadcasting) -------------------------------------------------------------------------
    def ttse_socket__on_chat_broadcast(self, updates):
        self.log(self.chat.dumps())
        for path, new_val, old_val, source in updates:
            self.ttsc__send(new_val)

    # -- Guaranteed Cleanup ---------------------------------------------------------------------------------
    def ttse__on_finished(self):
        """Executed reliably upon Tonic destruction, guaranteeing safe unsubscriptions."""
        self.log(f"Session closing. User: {self.username}")
        self.store.unsubscribe(self)

        if self.username:
            self.chat['#'] = json.dumps({"type": "system", "text": f"{self.username} has left the room."})


class ChatApp(ttFormula):

    def creating_formula(self):
        return (
            ('tasktonic/project/name', 'CONNECT DEMO CHAT SERVER'),
            ('tasktonic/log/to', 'screen'),
            ('tasktonic/log/default', ttLog.QUIET),
        )

    def creating_starting_tonics(self):
        AppStore()
        ChatServer(name='chat_server')


# == Entry Point ============================================================================================
if __name__ == '__main__':
    ChatApp()

