"""Local presentation bridge. One session and one extension client."""
import json, secrets, sqlite3
from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebSockets import QWebSocketServer
from .connector import Connector
from .model import Captions


class Overlay:
    def __init__(self, report):
        self.provider = Connector(report)
        self.server = QWebSocketServer("ImmersionCaption", QWebSocketServer.NonSecureMode)
        if not self.server.listen(QHostAddress("127.0.0.1"),0):
            raise OSError(self.server.errorString())
        self.path = "/" + secrets.token_hex(24)
        self.url = f"ws://127.0.0.1:{self.server.serverPort()}{self.path}"
        self.server.newConnection.connect(self.accept)
        self.client = self.rows = self.captions = None
        self.version = 0
        self.timer = QTimer()
        self.timer.timeout.connect(self.refresh)
        self.timer.start(200)

    def accept(self):
        sock = self.server.nextPendingConnection()
        if self.client or sock.requestUrl().path()!=self.path or not sock.origin().startswith("chrome-extension://"):
            sock.close()
            return
        sock.setMaxAllowedIncomingMessageSize(512)
        self.client = sock
        sock.textMessageReceived.connect(self.request)
        sock.disconnected.connect(self.disconnect)
        self.timeline()

    def disconnect(self):
        self.client = None

    def send(self, **data):
        if self.client:
            self.client.sendTextMessage(json.dumps(dict(version=self.version, **data)))

    def timeline(self):
        self.send(times=[[c.start,c.end] for c,_,_ in self.captions.lines] if self.captions else [])

    def refresh(self):
        rows = self.provider.cues
        if self.rows is rows: return
        if self.captions: self.captions.render.cache_clear()
        self.rows = rows
        self.version += 1
        self.captions = Captions(rows) if rows else None
        self.timeline()

    def request(self, data):
        try:
            req = json.loads(data)
            if not self.captions or req["version"] != self.version: return
            i,d = req["index"],req["density"]
            if type(i) is int and type(d) is int and 0<=i<len(self.captions.lines) and 0<=d<=100:
                if type(req.get("save")) is int:
                    try:
                        changed=self.captions.save_word(i,d,req["save"])
                        self.send(notice="Saved" if changed else "Already saved")
                    except (sqlite3.Error, OSError, ValueError):
                        self.send(notice="Could not save")
                    return
                self.send(index=i,density=d,**self.captions.render(i,d))
        except (TypeError, ValueError, KeyError):
            return

    def close(self):
        self.timer.stop()
        if self.client: self.client.abort()
        self.server.close()
        self.provider.close()
        self.refresh()
