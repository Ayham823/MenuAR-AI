"""Serve the MenuAR gallery and its authenticated control snapshot."""

import argparse
from base64 import b64decode
from binascii import Error as Base64Error
from functools import partial
from hmac import compare_digest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


class ShowcaseHandler(SimpleHTTPRequestHandler):
    extensions_map = SimpleHTTPRequestHandler.extensions_map | {
        '.usdz': 'model/vnd.usdz+zip',
        '.glb': 'model/gltf-binary',
    }

    def __init__(self, *args, control, key, **kwargs):
        self.control = control
        self.credential = f'menuar:{key}'.encode()
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if urlsplit(self.path).path in ('/control', '/control/'):
            self.send_control(include_body=True)
        else:
            super().do_GET()

    def do_HEAD(self):
        if urlsplit(self.path).path in ('/control', '/control/'):
            self.send_control(include_body=False)
        else:
            super().do_HEAD()

    def list_directory(self, _path):
        self.send_error(404)
        return None

    def authenticated(self):
        scheme, _, value = self.headers.get('Authorization', '').partition(' ')
        try:
            supplied = b64decode(value, validate=True) if scheme.lower() == 'basic' else b''
        except (Base64Error, ValueError):
            supplied = b''
        return compare_digest(supplied, self.credential)

    def send_control(self, *, include_body):
        if not self.authenticated():
            self.send_response(401)
            self.send_header('WWW-Authenticate', 'Basic realm="MenuAR Control Center"')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        data = self.control.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if include_body:
            self.wfile.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gallery', required=True, type=Path)
    parser.add_argument('--control', required=True, type=Path)
    parser.add_argument('--control-key-file', required=True, type=Path)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', default=8472, type=int)
    args = parser.parse_args()
    key = args.control_key_file.read_text(encoding='utf-8').strip()
    if len(key) < 32 or not key.isascii() or ':' in key:
        parser.error('Use a random ASCII control center key of at least 32 characters')
    if not (args.gallery / 'index.html').is_file() or not args.control.is_file():
        parser.error('Build the gallery and control snapshot before starting the site')
    if any(path.resolve().is_relative_to(args.gallery.resolve()) for path in (args.control, args.control_key_file)):
        parser.error('Keep the dashboard and its credential outside the gallery directory')
    handler = partial(ShowcaseHandler, directory=args.gallery, control=args.control, key=key)
    with ThreadingHTTPServer((args.bind, args.port), handler) as server:
        server.serve_forever()


if __name__ == '__main__':
    main()
