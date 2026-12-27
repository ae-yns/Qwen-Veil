"""A short SSE event must reach the client before the next event exists."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chat.strict_proxy import start_server


def test_sse_passthrough():
    host = '127.0.0.1'
    release = threading.Event()
    first = b'data: {"choices":[{"delta":{"reasoning_content":"first"}}]}\n\n'
    last = b'data: {"choices":[{"delta":{"content":"second"}}]}\n\ndata: [DONE]\n\n'

    class Feed(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            self.wfile.write(first)
            self.wfile.flush()
            release.wait(10)
            self.wfile.write(last)

    with tempfile.TemporaryDirectory() as directory, ThreadingHTTPServer((host, 0), Feed) as feed:
        flag = Path(directory) / 'STRICT_TOOLS'
        flag.write_text('off')
        proxy, _ = start_server(host, 0, f'http://{host}:{feed.server_port}', flag)
        with proxy:
            for server in (feed, proxy):
                threading.Thread(target=server.serve_forever, daemon=True).start()
            client = http.client.HTTPConnection(host, proxy.server_port, timeout=3)
            try:
                body = json.dumps(dict(model='test', stream=True, messages=[dict(role='user', content='test')]))
                client.request('POST', '/v1/chat/completions', body, {'Content-Type': 'application/json'})
                response = client.getresponse()
                assert response.status == 200
                assert response.read(len(first)) == first
                release.set()
                assert response.read() == last
            finally:
                release.set()
                client.close()
                proxy.shutdown()
                feed.shutdown()


if __name__ == '__main__':
    test_sse_passthrough()
    print('PASS incremental SSE')
