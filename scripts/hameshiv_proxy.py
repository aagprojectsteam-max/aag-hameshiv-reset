#!/usr/bin/env python3
"""פרוקסי מקומי בשביל "המשיב" (hameshiv.com).

מכסת 10 השאלות החינמיות נספרת בשרת לפי כתובת ה-IP של הלקוח, ולא לפי
ה-guestId שב-localStorage. לכן כשה-IP של הרשת ניצל את המכסה, איפוס
ה-localStorage לא עוזר — צריך פשוט לצאת לרשת מכתובת אחרת.

הפרוקסי הזה מאזין על 127.0.0.1 ומעביר *רק* את hameshiv.com דרך מנהרת
SOCKS לשרת (aag-server-smart). כל שאר התעבורה של אוצריא ממשיכה ישירות,
כך שהורדות ספרים וכדומה לא עוברות דרך השרת.

שימוש:
  hameshiv_proxy.py ensure   # מפעיל מנהרה + פרוקסי, ומדפיס export לשימוש ב-eval
  hameshiv_proxy.py status
  hameshiv_proxy.py stop
  hameshiv_proxy.py serve    # הפרוקסי עצמו (לא לקרוא ידנית)
"""
import os
import socket
import socketserver
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, urlunsplit

SOCKS_HOST = '127.0.0.1'
SOCKS_PORT = 11080
SSH_TARGET = 'aag-server-smart'

LISTEN_HOST = '127.0.0.1'
LISTEN_PORT = 11090

# רק היעדים האלה עוברים דרך המנהרה.
PROXY_HOSTS = ('hameshiv.com',)

CACHE = os.path.expanduser('~/.cache/hameshiv')
SOCKS_PID = os.path.join(CACHE, 'socks.pid')
PROXY_PID = os.path.join(CACHE, 'proxy.pid')


def _port_open(host, port, timeout=0.4):
    try:
        with socket.create_connection((host, port), timeout):
            return True
    except OSError:
        return False


def _read_pid(path):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except Exception:
        return None


def _alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _write_pid(path, pid):
    os.makedirs(CACHE, exist_ok=True)
    with open(path, 'w') as f:
        f.write(str(pid))


def _wait_for(host, port, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if _port_open(host, port):
            return True
        time.sleep(0.2)
    return False


def start_tunnel(wait=20):
    """פותח מנהרת SOCKS לשרת, אם היא עוד לא פתוחה."""
    if _port_open(SOCKS_HOST, SOCKS_PORT):
        return True
    proc = subprocess.Popen(
        ['ssh', '-N', '-D', '%s:%d' % (SOCKS_HOST, SOCKS_PORT), SSH_TARGET],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    if wait and _wait_for(SOCKS_HOST, SOCKS_PORT, wait):
        _write_pid(SOCKS_PID, proc.pid)
        return True
    if not wait:
        _write_pid(SOCKS_PID, proc.pid)
        return True
    proc.terminate()
    return False


_TUNNEL_LOCK = threading.Lock()


def ensure_tunnel(wait=8):
    """מנהרה בוודאות פתוחה — נקרא מהפרוקסי לפני שמנסים לעבור דרכה."""
    if _port_open(SOCKS_HOST, SOCKS_PORT):
        return True
    with _TUNNEL_LOCK:
        if _port_open(SOCKS_HOST, SOCKS_PORT):
            return True
        return start_tunnel(wait=wait)


def start_proxy():
    if _port_open(LISTEN_HOST, LISTEN_PORT):
        return True
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), 'serve'],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    if _wait_for(LISTEN_HOST, LISTEN_PORT, 10):
        _write_pid(PROXY_PID, proc.pid)
        return True
    proc.terminate()
    return False


def _recvn(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise OSError('short read')
        buf += chunk
    return buf


def socks_connect(host, port, timeout=20):
    """SOCKS5 CONNECT (ללא אימות) דרך המנהרה."""
    s = socket.create_connection((SOCKS_HOST, SOCKS_PORT), timeout)
    try:
        s.sendall(b'\x05\x01\x00')
        if _recvn(s, 2) != b'\x05\x00':
            raise OSError('socks auth rejected')
        name = host.encode('idna')
        s.sendall(b'\x05\x01\x00\x03' + bytes([len(name)]) + name + port.to_bytes(2, 'big'))
        rep = _recvn(s, 4)
        if rep[1] != 0:
            raise OSError('socks connect failed (%d)' % rep[1])
        atyp = rep[3]
        if atyp == 1:
            _recvn(s, 4)
        elif atyp == 3:
            _recvn(s, _recvn(s, 1)[0])
        elif atyp == 4:
            _recvn(s, 16)
        _recvn(s, 2)
        return s
    except Exception:
        s.close()
        raise


def _wants_proxy(host):
    host = (host or '').lower().rstrip('.')
    return any(host == h or host.endswith('.' + h) for h in PROXY_HOSTS)


LOG = os.environ.get('AAG_HAMESHIV_PROXY_LOG')


def _log(msg):
    if not LOG:
        return
    try:
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%H:%M:%S'), msg))
    except OSError:
        pass


def _pump(a, b):
    def copy(src, dst):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass

    t = threading.Thread(target=copy, args=(b, a), daemon=True)
    t.start()
    copy(a, b)
    t.join(timeout=30)


class Handler(socketserver.BaseRequestHandler):
    def _upstream(self, host, port):
        if _wants_proxy(host):
            if ensure_tunnel():
                try:
                    _log('tunnel %s:%d' % (host, port))
                    return socks_connect(host, port)
                except OSError as e:
                    _log('tunnel failed %s:%d %s' % (host, port, e))
            else:
                _log('no tunnel for %s:%d' % (host, port))
        else:
            _log('direct %s:%d' % (host, port))
        return socket.create_connection((host, port), 20)

    def handle(self):
        sock = self.request
        # Timeout only while reading the request head; the tunnel itself must be
        # able to sit idle (SSE answer streams pause for a long time).
        sock.settimeout(60)
        buf = b''
        while b'\r\n\r\n' not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                return
            buf += chunk
            if len(buf) > 65536:
                return
        head, _, rest = buf.partition(b'\r\n\r\n')
        lines = head.split(b'\r\n')
        try:
            method, target, version = lines[0].decode('latin-1').split()
        except ValueError:
            return
        headers = [ln for ln in lines[1:] if ln]

        try:
            if method.upper() == 'CONNECT':
                host, _, port = target.rpartition(':')
                upstream = self._upstream(host.strip('[]'), int(port or 443))
                sock.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                if rest:
                    upstream.sendall(rest)
            else:
                parts = urlsplit(target)
                host = parts.hostname or ''
                port = parts.port or 80
                path = urlunsplit(('', '', parts.path or '/', parts.query, ''))
                upstream = self._upstream(host, port)
                out = ['%s %s %s' % (method, path, version).encode('latin-1')]
                out += [ln for ln in headers if not ln.lower().startswith(b'proxy-')]
                out.append(b'Connection: close')
                upstream.sendall(b'\r\n'.join(out) + b'\r\n\r\n' + rest)
        except OSError:
            try:
                sock.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n')
            except OSError:
                pass
            return

        sock.settimeout(None)
        upstream.settimeout(None)
        try:
            _pump(sock, upstream)
        finally:
            upstream.close()


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve():
    with Server((LISTEN_HOST, LISTEN_PORT), Handler) as srv:
        srv.serve_forever()


def cmd_ensure():
    # המנהרה נפתחת ברקע; הפרוקסי ידאג לפתוח אותה בעצמו אם צריך.
    start_tunnel(wait=0)
    if not start_proxy():
        sys.exit('לא ניתן להפעיל את הפרוקסי המקומי')
    print('export GIO_USE_PROXY_RESOLVER=libproxy')
    print('export http_proxy=http://%s:%d' % (LISTEN_HOST, LISTEN_PORT))
    print('export https_proxy=http://%s:%d' % (LISTEN_HOST, LISTEN_PORT))
    print('export no_proxy=localhost,127.0.0.1,::1')


def cmd_status():
    print('socks  %s:%d  %s' % (SOCKS_HOST, SOCKS_PORT,
                                'up' if _port_open(SOCKS_HOST, SOCKS_PORT) else 'down'))
    print('proxy  %s:%d  %s' % (LISTEN_HOST, LISTEN_PORT,
                                'up' if _port_open(LISTEN_HOST, LISTEN_PORT) else 'down'))


def cmd_stop():
    for path in (PROXY_PID, SOCKS_PID):
        pid = _read_pid(path)
        if _alive(pid):
            try:
                os.kill(pid, 15)
            except OSError:
                pass
        try:
            os.unlink(path)
        except OSError:
            pass


def main():
    action = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if action == 'ensure':
        cmd_ensure()
    elif action == 'status':
        cmd_status()
    elif action == 'stop':
        cmd_stop()
    elif action == 'serve':
        serve()
    else:
        sys.exit('שימוש: %s {ensure|status|stop|serve}' % os.path.basename(__file__))


if __name__ == '__main__':
    main()
