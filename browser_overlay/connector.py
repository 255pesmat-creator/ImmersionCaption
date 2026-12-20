"""Experimental read-only asbplayer adapter. No browser startup or persistent state."""
import json, secrets
from collections import Counter
from PySide6.QtCore import QTimer
from PySide6.QtNetwork import QHostAddress
from PySide6.QtWebSockets import QWebSocketServer

class Connector:
    def __init__(self, report):
        self.report = report
        self.server = QWebSocketServer("ImmersionCaption provider", QWebSocketServer.NonSecureMode)
        if not self.server.listen(QHostAddress("127.0.0.1"),0):
            raise OSError(self.server.errorString())
        self.path = "/" + secrets.token_hex(24)
        self.url = f"ws://127.0.0.1:{self.server.serverPort()}{self.path}"
        self.server.newConnection.connect(self.accept)
        self.sock = None
        self.timer = QTimer()
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.poll)
        self.clear()

    def clear(self):
        self.playback = self.key = self.cues = self.pending = self.candidate = None

    def accept(self):
        s = self.server.nextPendingConnection()
        if self.sock or s.requestUrl().path()!=self.path or not s.origin().startswith("chrome-extension://"):
            s.close()
            return
        s.setMaxAllowedIncomingMessageSize(8*1024*1024)
        self.sock = s
        s.textMessageReceived.connect(self.receive)
        s.disconnected.connect(self.reset)
        self.report("connected")
        self.timer.start()

    def close(self):
        self.server.close()
        if self.sock:
            self.sock.disconnected.disconnect(self.reset)
            self.sock.textMessageReceived.disconnect(self.receive)
            self.sock.abort()
        self.reset()

    def reset(self):
        self.timer.stop()
        self.clear()
        self.sock = None
        self.report("disconnected")

    def poll(self):
        self.call("get-bound-media")

    def call(self,method,media=None):
        rid = secrets.token_hex(8)
        self.pending = (rid,method,media)
        params = {} if media is None else {"mediaId":media}
        self.sock.sendTextMessage(json.dumps(dict(jsonrpc="2.0",id=rid,method=method,params=params)))

    def receive(self,data):
        if data=="PING":
            self.sock.sendTextMessage("PONG")
            return
        try:
            msg=json.loads(data)
            if not self.pending or msg.get("id")!=self.pending[0]: return
            _,method,m=self.pending
            self.pending=None
            if "error" in msg:
                self.report("rpc-error",method,msg["error"]["code"])
                self.clear()
                return
            r=msg["result"]
            if method=="get-bound-media":
                items=[v for v in r["media"] if v["type"]=="streaming"]
                if len(items)!=1:
                    self.clear()
                    self.report("media",len(items))
                    return
                item=items[0]
                if self.key and self.key[0]!=item["id"]: self.clear()
                self.report("tracks",len(item["loadedSubtitles"]))
                self.call("get-playback-state",item["id"])
            elif method=="get-playback-state":
                p=r.get("playbackState")
                if not p:
                    self.clear()
                    return
                key=(m,p["subtitlesRevision"])
                self.report("clock",round(p["currentTimeMs"]),p["paused"],p["playbackRate"])
                if key!=self.key:
                    self.clear()
                    self.key=key
                    self.call("get-subtitles",m)
                elif self.candidate is not None:
                    self.cues=self.candidate
                    self.candidate=None
                    self.report("cues",dict(Counter(c["track"] for c in self.cues)))
                self.playback=p
            else:
                self.candidate=r["subtitles"]
                self.call("get-playback-state",m)
        except (ValueError,KeyError,TypeError,AttributeError):
            self.clear()
            self.report("invalid-response")
