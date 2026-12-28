
import socket
import hashlib
import os
import uuid
import threading
from datetime import datetime
from urllib.parse import unquote_plus

HOST, PORT = "127.0.0.1", 8099


sessions = {}
sessions_lock = threading.Lock()


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()


def save_user(u: str, p: str) -> bool:

    if os.path.exists("data.txt"):
        with open("data.txt", "r", encoding="utf-8") as f:
            for line in f:
                if line.strip() and line.split(":")[0] == u:
                    return False

    with open("data.txt", "a", encoding="utf-8") as f:
        f.write(f"{u}:{hash_pw(p)}\n")
    return True


def check_login(u: str, p: str) -> bool:
    if not os.path.exists("data.txt"):
        return False

    hp = hash_pw(p)
    with open("data.txt", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or ":" not in line:
                continue
            usr, pw = line.split(":", 1)
            if usr == u and pw == hp:
                return True
    return False


def get_session_id_from_cookie(req_headers: str) -> str | None:
    for line in req_headers.split("\r\n"):
        if line.lower().startswith("cookie:"):
            cookies = line.split(":", 1)[1].split(";")
            for c in cookies:
                c = c.strip()
                if c.startswith("session_id="):
                    return c.split("=", 1)[1].strip()
    return None


def parse_form(body: str) -> dict:

    d = {}
    for pair in body.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            d[k] = unquote_plus(v)
    return d


def get_type(p: str) -> str:
    p = p.lower()
    if p.endswith(".html"):
        return "text/html"
    if p.endswith(".css"):
        return "text/css"
    if p.endswith(".png"):
        return "image/png"
    if p.endswith(".jpg") or p.endswith(".jpeg"):
        return "image/jpeg"
    return "application/octet-stream"


def res(code: int, ctype: str, body, extra_headers: str = "") -> bytes:
    reason = {
        200: "OK",
        303: "See Other",
        307: "Temporary Redirect",
        400: "Bad Request",
        401: "Unauthorized",
        404: "Not Found",
        405: "Method Not Allowed",
    }.get(code, "OK")

    if isinstance(body, bytes):
        headers = (
            f"HTTP/1.1 {code} {reason}\r\n"
            f"Content-Type: {ctype}\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"{extra_headers}"
            f"Connection: close\r\n\r\n"
        )
        return headers.encode("utf-8") + body

    body_bytes = str(body).encode("utf-8")
    headers = (
        f"HTTP/1.1 {code} {reason}\r\n"
        f"Content-Type: {ctype}; charset=utf-8\r\n"
        f"Content-Length: {len(body_bytes)}\r\n"
        f"{extra_headers}"
        f"Connection: close\r\n\r\n"
    )
    return headers.encode("utf-8") + body_bytes


def redirect_to(url: str, code: int = 307) -> bytes:

    body = f"<html><body>Redirecting to {url}</body></html>"
    headers = (
        f"Location: {url}\r\n"
        f"Content-Length: {len(body.encode('utf-8'))}\r\n"
    )
    return (
        f"HTTP/1.1 {code} "
        f"{'See Other' if code == 303 else 'Temporary Redirect'}\r\n"
        f"{headers}"
        f"Connection: close\r\n\r\n"
        f"{body}"
    ).encode("utf-8")


def page_404(ip: str, port: int) -> bytes:
    html = f"""<!DOCTYPE html>
<html>
<head>
  <title>Error 404</title>
</head>
<body style="font-family: Arial; text-align: center; padding: 50px;">
  <h1 style="color: red; font-size: 48px;">The file is not found</h1>
  <hr>
  <hr>
  <p>Client IP: {ip}</p>
  <p>Client Port: {port}</p>
  <br>
  <a href="/en">Back to Home</a>
</body>
</html>"""
    return res(404, "text/html", html)


def page_message(title: str, msg: str, back_href: str = "/en") -> bytes:
   
    html = f"""<!DOCTYPE html>
<html>
<head><title>{title}</title></head>
<body style="font-family: Arial; text-align:center; padding: 50px;">
  <h2>{title}</h2>
  <p>{msg}</p>
  <a href="{back_href}">Back</a>
</body>
</html>"""
    return res(200, "text/html", html)


def recv_http_request(client: socket.socket) -> tuple[str, str]:
    """
    Returns (headers_text, body_text)
    Reads until headers complete, then reads body if Content-Length exists.
    """
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = client.recv(4096)
        if not chunk:
            break
        data += chunk
        if len(data) > 200_000:
            break

    headers_bytes, _, rest = data.partition(b"\r\n\r\n")
    headers_text = headers_bytes.decode("utf-8", errors="ignore")

    content_length = 0
    for line in headers_text.split("\r\n"):
        if line.lower().startswith("content-length:"):
            try:
                content_length = int(line.split(":", 1)[1].strip())
            except:
                content_length = 0
            break

    body_bytes = rest
    while content_length and len(body_bytes) < content_length:
        chunk = client.recv(4096)
        if not chunk:
            break
        body_bytes += chunk

    body_text = body_bytes[:content_length].decode("utf-8", errors="ignore") if content_length else ""
    return headers_text, body_text


def serve_file(path: str) -> bytes | None:
    """
    Serve a local file (relative path, no leading '/').
    Returns response bytes or None if file not found.
    """
    if not os.path.exists(path) or not os.path.isfile(path):
        return None

    ctype = get_type(path)
    if ctype.startswith("image/") or ctype == "application/octet-stream":
        with open(path, "rb") as f:
            return res(200, ctype, f.read())
    else:
        with open(path, "r", encoding="utf-8") as f:
            return res(200, ctype, f.read())


def is_authenticated(headers_text: str) -> bool:
    sid = get_session_id_from_cookie(headers_text)
    if not sid:
        return False
    with sessions_lock:
        return sid in sessions


def handle(client: socket.socket, addr):
    ip, client_port = addr
    status = 200
    path = "-"
    method = "-"
    ctype = "-"

    try:
        headers_text, body_text = recv_http_request(client)
        if not headers_text:
            return

        request_line = headers_text.split("\r\n")[0]
        parts = request_line.split()
        if len(parts) < 2:
            r = res(400, "text/html", "Bad Request")
            status = 400
            ctype = "text/html"
            client.sendall(r)
            return

        method = parts[0].upper()
        raw_path = parts[1]
        path = raw_path.split("?", 1)[0]  


        if method == "GET" and path in ("/", "/index.html", "/en", "/main_en.html"):
            ctype = "text/html"
            r = serve_file("main_en.html")
            if r is None:
                r, status = page_404(ip, client_port), 404
                ctype = "text/html"
            else:
                status = 200

        elif method == "GET" and path in ("/ar", "/main_ar.html"):
            ctype = "text/html"
            r = serve_file("main_ar.html")
            if r is None:
                r, status = page_404(ip, client_port), 404
                ctype = "text/html"
            else:
                status = 200

   
        elif method == "GET" and path == "/chat":
            ctype = "text/html"
            r, status = redirect_to("https://chat.openai.com/", 307), 307

        elif method == "GET" and path == "/cf":
            ctype = "text/html"
            r, status = redirect_to("https://www.cloudflare.com/", 307), 307

        elif method == "GET" and path == "/rt":
            ctype = "text/html"
            r, status = redirect_to("https://ritaj.birzeit.edu/", 307), 307

        # ---------- AUTH PAGES ----------
        elif method == "GET" and path in ("/register", "/register.html"):
            ctype = "text/html"
            r = serve_file("register.html")
            if r is None:
                r, status = page_404(ip, client_port), 404
                ctype = "text/html"
            else:
                status = 200

        elif method == "POST" and path == "/register":
            form = parse_form(body_text)
            u = form.get("username") or form.get("user") or form.get("uname") or ""
            p = form.get("password") or form.get("pass") or form.get("pw") or ""
            u = u.strip()

            ctype = "text/html"
            if not u or not p:
                r, status = page_message("Register", "Please enter username and password.", "/register"), 200
            else:
                ok = save_user(u, p)
                if ok:
                   
                    r, status = redirect_to("/login", 303), 303
                else:
                    r, status = page_message("Register", "Username already exists. Try another one.", "/register"), 200

        elif method == "GET" and path in ("/login", "/login.html"):
            ctype = "text/html"
            r = serve_file("login.html")
            if r is None:
                r, status = page_404(ip, client_port), 404
                ctype = "text/html"
            else:
                status = 200

        elif method == "POST" and path == "/login":
            form = parse_form(body_text)
            u = form.get("username") or form.get("user") or form.get("uname") or ""
            p = form.get("password") or form.get("pass") or form.get("pw") or ""
            u = u.strip()

            ctype = "text/html"
            if not u or not p:
                r, status = page_message("Login", "Please enter username and password.", "/login"), 200
            else:
                ok = check_login(u, p)
                if not ok:
                    r, status = page_message("Login", "Invalid username/password.", "/login"), 200
                else:
                    sid = uuid.uuid4().hex
                    with sessions_lock:
                        sessions[sid] = u

                   
                    protected = serve_file("protected.html")
                    if protected is None:
                      
                        body = f"<html><body><h2>Welcome, {u}</h2><a href='/logout'>Logout</a></body></html>"
                        extra = f"Set-Cookie: session_id={sid}; Path=/; HttpOnly\r\n"
                        r = res(200, "text/html", body, extra_headers=extra)
                    else:
                    
                        extra = f"Set-Cookie: session_id={sid}; Path=/; HttpOnly\r\n"
                        with open("protected.html", "r", encoding="utf-8") as f:
                            body = f.read()
                        r = res(200, "text/html", body, extra_headers=extra)
                    status = 200

        elif method == "GET" and path == "/logout":
            ctype = "text/html"
            sid = get_session_id_from_cookie(headers_text)
            if sid:
                with sessions_lock:
                    sessions.pop(sid, None)

            extra = "Set-Cookie: session_id=deleted; Path=/; Max-Age=0\r\n"
            r = res(200, "text/html", "<html><body>Logged out. <a href='/en'>Home</a></body></html>", extra_headers=extra)
            status = 200

        elif method == "GET" and path in ("/protected", "/protected.html"):
            ctype = "text/html"
            if not is_authenticated(headers_text):
                r, status = redirect_to("/login", 307), 307
            else:
                r = serve_file("protected.html")
                if r is None:
                    r, status = page_404(ip, client_port), 404
                    ctype = "text/html"
                else:
                    status = 200

      
        elif method == "GET" and path.endswith((".css", ".png", ".jpg", ".jpeg", ".html")):
            fp = path.lstrip("/")
            ctype = get_type(fp)
            r = serve_file(fp)
            if r is None:
                r, status = page_404(ip, client_port), 404
                ctype = "text/html"
            else:
                status = 200

        else:
            r, status = page_404(ip, client_port), 404
            ctype = "text/html"

        client.sendall(r)

    finally:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print("------------------------------------")
        print("HTTP REQUEST")
        print(f"TIME: {now}")
        print(f"IP: {ip}")
        print(f"PORT: {client_port}")
        print(f"METHOD: {method}")
        print(f"REQUEST: {path}")
        print(f"TYPE: {ctype}")
        if status == 200:
            print("STATUS: 200 OK")
        elif status == 404:
            print("STATUS: 404 Not Found")
        elif status == 307:
            print("STATUS: 307 Redirect")
        elif status == 303:
            print("STATUS: 303 See Other")
        else:
            print(f"STATUS: {status}")
        print("------------------------------------", flush=True)
        try:
            client.close()
        except:
            pass


def start():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((HOST, PORT))
    s.listen(5)
    print(f"Server running on http://localhost:{PORT}", flush=True)

    while True:
        c, addr = s.accept()
        threading.Thread(target=handle, args=(c, addr), daemon=True).start()


if __name__ == "__main__":
    start()
