import json, os, shutil, subprocess, tempfile, webbrowser, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

host = '127.0.0.1:18763'
commands = {}
if codex := shutil.which('codex.exe'):
    commands['Codex'] = [codex, 'exec', '--skip-git-repo-check', '--sandbox', 'read-only', '-']
claude = Path(os.environ['APPDATA']) / 'npm/node_modules/@anthropic-ai/claude-code/cli.js'
if claude.exists() and shutil.which('node'):
    commands['Claude'] = [shutil.which('node'), str(claude), '-p', '--tools', '', '--no-session-persistence']

class Handler(BaseHTTPRequestHandler):
    def reply(self, obj, status=200):
        html = isinstance(obj, bytes)
        data = obj if html else json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type', ('text/html' if html else 'application/json') + '; charset=utf-8')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') != host:
            return self.send_error(403)
        if self.path == '/':
            return self.reply(Path(__file__).with_name('index.html').read_bytes())
        if self.path == '/agents':
            return self.reply(list(commands))
        self.send_error(404)

    def do_POST(self):
        if (self.path != '/run' or self.headers.get('Host') != host or
            self.headers.get('Origin') != 'http://' + host or
            self.headers.get('Content-Type') != 'application/json'):
            return self.send_error(403)
        try:
            size = int(self.headers['Content-Length'])
            if not 0 < size <= 65536:
                raise ValueError('任务过长')
            body = json.loads(self.rfile.read(size))
            cmd = commands[body['n']]
            prompt = '仅根据以下任务文字回复，禁止调用工具或访问文件。\n' + body['t']
            with tempfile.TemporaryDirectory() as folder:
                out = subprocess.run(cmd, input=prompt, cwd=folder, capture_output=True,
                                     encoding='utf-8', errors='replace', timeout=180)
            if out.returncode or not out.stdout.strip():
                return self.reply({'error':'CLI 未返回有效结果，请检查登录状态及额度'}, 502)
            self.reply({'result':out.stdout.strip()})
        except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
            self.reply({'error':type(exc).__name__}, 400)

if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', 18763), Handler)
    if '--open' in sys.argv:
        webbrowser.open('http://' + host)
    server.serve_forever()
