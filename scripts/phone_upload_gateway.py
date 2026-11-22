"""Pair one phone to an isolated MenuAR preview on a trusted LAN."""

import argparse
from http.client import HTTPConnection, HTTPException
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic
from urllib.parse import parse_qs, urlsplit


MAX_REQUEST = 6 * 1024 * 1024
RESPONSE_HEADERS = {'content-type', 'content-length', 'content-disposition',
                    'content-range', 'accept-ranges'}


def phone_handler(host, port, upstream_port, entry_code, lifetime):
    authority = f'{host}:{port}'
    origin = f'http://{authority}'
    upstream_origin = f'http://127.0.0.1:{upstream_port}'
    expires = monotonic() + lifetime
    gate = token_urlsafe(32)
    pairing = Lock()
    paired = False

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            self.forward()

        do_HEAD = do_POST = do_GET

        def forward(self):
            nonlocal paired
            if monotonic() >= expires:
                self.send_error(410, 'The phone preview expired')
                return
            if self.headers.get('Host') != authority:
                self.send_error(400)
                return
            target = urlsplit(self.path)
            if target.netloc or target.scheme or not target.path.startswith('/'):
                self.send_error(400)
                return
            if self.command == 'GET' and target.path == '/pair':
                supplied = parse_qs(target.query).get('code', [''])[0]
                with pairing:
                    if paired or not compare_digest(supplied.encode(), entry_code.encode()):
                        self.send_error(403, 'Invalid or already used pairing link')
                        return
                    paired = True
                self.send_response(303)
                self.send_header('Location', '/upload')
                self.send_header('Set-Cookie', f'menuar_phone_gate={gate}; HttpOnly; SameSite=Lax; Path=/; Max-Age={lifetime}')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return
            try:
                cookies = SimpleCookie(self.headers.get('Cookie', ''))
            except CookieError:
                self.send_error(400)
                return
            access = cookies.get('menuar_phone_gate')
            if access is None or not compare_digest(access.value.encode(), gate.encode()):
                self.send_error(403, 'Open the private pairing link on the phone first')
                return
            if self.command == 'POST' and self.headers.get('Origin') != origin:
                self.send_error(403)
                return
            length = self.headers.get('Content-Length', '0')
            if (self.headers.get('Transfer-Encoding') or not length.isdecimal()
                    or int(length) > MAX_REQUEST):
                self.send_error(413)
                return
            headers = {'Host': f'127.0.0.1:{upstream_port}'}
            for name in ('Content-Type', 'X-MenuAR-Action', 'Range', 'Sec-Fetch-Site'):
                if self.headers.get(name):
                    headers[name] = self.headers[name]
            if self.command == 'POST':
                headers['Origin'] = upstream_origin
            session = cookies.get('menuar_preview_session')
            if session:
                headers['Cookie'] = f'menuar_preview_session={session.value}'
            connection = HTTPConnection('127.0.0.1', upstream_port, timeout=20)
            try:
                self.connection.settimeout(20)
                body = self.rfile.read(int(length)) if int(length) else None
                connection.request(self.command, self.path, body=body, headers=headers)
                response = connection.getresponse()
                payload = response.read()
            except (OSError, HTTPException):
                self.send_error(502, 'The local generator is unavailable')
                return
            finally:
                connection.close()
            self.send_response(response.status)
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Cache-Control', 'no-store')
            for name, value in response.getheaders():
                if name.lower() in RESPONSE_HEADERS or (
                        name.lower() == 'set-cookie' and value.startswith('menuar_preview_session=')):
                    self.send_header(name, value)
                elif name.lower() == 'location':
                    self.send_header(name, value.replace(upstream_origin + '/', origin + '/', 1))
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(payload)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', required=True)
    parser.add_argument('--port', type=int, default=8483)
    parser.add_argument('--upstream-port', type=int, default=8487)
    parser.add_argument('--pairing-file', type=Path, required=True)
    args = parser.parse_args()
    address = ipaddress.IPv4Address(args.host)
    if not address.is_private or address.is_unspecified or address.is_loopback:
        parser.error('Use the computer\'s private Wi-Fi IPv4 address')
    code = token_urlsafe(24)
    lifetime = 7200
    handler = phone_handler(args.host, args.port, args.upstream_port, code, lifetime)
    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        args.pairing_file.write_text(f'http://{args.host}:{args.port}/pair?code={code}\n', encoding='utf-8')
        server.timeout = 1
        expires = monotonic() + lifetime
        while monotonic() < expires:
            server.handle_request()


if __name__ == '__main__':
    main()
