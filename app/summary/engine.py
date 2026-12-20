"""On-demand CPU inference. A single worker owns startup and inference."""
import http.client
import json
import secrets
import socket
import subprocess
from threading import Lock
from time import monotonic

from . import component
from .context import unanswered


class Engine:
    def __init__(self, root=None):
        self.root = root
        self._lock = Lock()
        self._child = None

    @property
    def loaded(self):
        return self._child is not None and self._child.poll() is None

    def stop(self):
        with self._lock:
            child, self._child = self._child, None
        if child is not None and child.poll() is None:
            child.terminate()
            child.wait(timeout=3)

    def _request(self, route, data=None):
        # Direct loopback only. No system proxy or redirects for private captions.
        conn = http.client.HTTPConnection('127.0.0.1', self._port, timeout=45 if data else 1)
        try:
            body = json.dumps(data).encode() if data else None
            conn.request('POST' if data else 'GET', route, body, headers={
                'Authorization': 'Bearer ' + self._token, 'Content-Type': 'application/json'})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f'Local engine returned HTTP {response.status}.')
            return json.loads(response.read(1024 * 1024))
        finally:
            conn.close()

    def _start(self, cancel):
        if not (component.installed(self.root) if self.root else component.installed()):
            raise RuntimeError('Install the summary component first.')
        root = (self.root or component.folder()).resolve()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            self._port = sock.getsockname()[1]
        self._token = secrets.token_hex(32)
        args = [str(root / component.SERVER), '-m', str(root / component.MODEL.name),
                '-ngl', '0', '-t', '2', '-tb', '2', '-np', '1', '-c', '2048',
                '--no-repack', '--reasoning', 'off', '--host', '127.0.0.1',
                '--port', str(self._port), '--api-key', self._token]
        with self._lock:
            if cancel.is_set():
                raise InterruptedError
            self._child = subprocess.Popen(
                args, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW |
                subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        deadline = monotonic() + 45
        while not cancel.wait(.1):
            if not self.loaded:
                raise RuntimeError('The CPU engine exited during startup. Try reinstalling it.')
            if monotonic() > deadline:
                raise TimeoutError('The CPU engine did not become ready.')
            try:
                if self._request('/health').get('status') == 'ok':
                    return
            except (OSError, RuntimeError, http.client.HTTPException):
                continue
        raise InterruptedError

    def generate(self, text, pack, cancel):
        try:
            if not self.loaded:
                self._start(cancel)
            instruction = pack.question_instruction if unanswered(text) else ""
            prompt = (instruction or pack.summary_instruction) + '\n\n' + text
            tokens = self._request('/tokenize', {'content': prompt})['tokens']
            if len(tokens) > 1800:
                raise ValueError('This caption selection is too long.')
            if cancel.is_set() or not self.loaded:
                raise InterruptedError
            answer = self._request('/v1/chat/completions', {
                'messages': [{'role': 'user', 'content': prompt}], 'temperature': 0,
                'max_tokens': 96, 'seed': 42, 'stream': False, 'cache_prompt': False})
            choice = answer['choices'][0]
            return choice['message']['content'].strip(), choice['finish_reason']
        except Exception:
            self.stop()
            raise

