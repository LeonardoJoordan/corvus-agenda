"""Google Agenda: login, leitura das agendas e a API que a mão dupla usa.

Mão dupla (decisão do usuário, 2026-12-12): as tarefas da agenda vão para uma
agenda própria no Google e voltam de lá (agenda/gtwoway.py). As outras agendas
(principal, feriados…) continuam só leitura, como descrito abaixo.

- Login: OAuth 2.0 de app de desktop (navegador do sistema, retorno em
  http://127.0.0.1:<porta>, PKCE). O cliente OAuth vem embutido no pacote
  (agenda/google_client.json, fora do git; ver BUNDLED_CLIENT); quem quiser usa o
  próprio cliente (google_client.json na pasta de configuração), que tem prioridade.
  A autorização fica em google_token.json, só legível pelo usuário (0600).
  Escopos calendar.readonly e calendar.app.created.
- Leitura: lista de agendas e, das escolhidas, os eventos numa janela (60 dias
  para trás, 400 para a frente), já com as repetições calculadas pelo próprio
  Google (singleEvents=true): "2ª segunda do mês" e exceções vêm exatas. Cada
  sincronização troca a janela inteira (agendas pessoais são pequenas).
- Fuso: os horários vêm no fuso do Google e são guardados e mostrados no horário
  de Brasília (America/Sao_Paulo).
- Na página (place_on_page): a página é o dia do calendário (00:00–24:00). Dia
  inteiro e eventos de 24 h ou mais viram post-its no cabeçalho (AllDayStickers.qml);
  o que atravessa a meia-noite aparece em pedaços, um em cada dia, com o horário
  marcado (off=True) onde foi cortado. O que cai fora da faixa visível (preferência)
  vai para a 1ª ou a última linha, também marcado (agenda/layout.py).

Sem Qt e sem dependências: http é injetável, para testar sem rede.
"""
from __future__ import annotations

import base64
import errno
import hashlib
import http.client
import json
import os
import secrets
import selectors
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

from .session import pc_session

TZ = ZoneInfo("America/Sao_Paulo")          # horário de Brasília (sem horário de verão desde 2019)
READ_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
# criar a agenda própria e mexer só nos eventos dela (não nas outras agendas)
WRITE_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
SCOPE = f"{READ_SCOPE} {WRITE_SCOPE}"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"
WINDOW_PAST_DAYS = 60
WINDOW_FUTURE_DAYS = 400
CLIENT_FILE = "google_client.json"
TOKEN_FILE = "google_token.json"


def bundled_client_path() -> Path | None:
    """Cliente OAuth que vai dentro do pacote (2026-12-12: "instalar e conectar", sem
    cada pessoa criar o próprio no Google Cloud). Fica fora do git (.gitignore) e é
    copiado para o pacote na compilação. AGENDA_GOOGLE_CLIENT troca o caminho; vazio =
    sem cliente embutido (os testes usam isso)."""
    env = os.environ.get("AGENDA_GOOGLE_CLIENT")
    if env is not None:
        return Path(env) if env else None
    return Path(__file__).with_name(CLIENT_FILE)

PAGE_START_H = 0                 # a página é o dia do calendário: 00:00 …
PAGE_MINUTES = 24 * 60           # … até 24:00
LINE_MINUTES = 30


class GoogleError(Exception):
    """Falha ao falar com o Google; a mensagem explica para o usuário."""


class NotConnected(GoogleError):
    pass


class Offline(GoogleError):
    """O pedido não chegou ao Google: não adianta insistir com os outros agora."""


class Busy(GoogleError):
    """Outro processo (o app ou a linha de comando) está sincronizando."""


class FullSyncRequired(GoogleError):
    """O Google invalidou o syncToken (410): recomeçar a leitura do zero."""


class ApiError(GoogleError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------- arquivos

def _write_private(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def parse_client(data: dict) -> dict:
    """O JSON baixado do Google Cloud (cliente "App para computador")."""
    inner = data.get("installed") or data.get("web") or data
    if "client_id" not in inner or "client_secret" not in inner:
        raise GoogleError("Esse arquivo não parece um cliente OAuth do Google (faltam client_id e "
                          "client_secret). Baixe o JSON do cliente do tipo \"App para computador\".")
    if "web" in data:
        raise GoogleError("Esse cliente é do tipo \"Aplicativo da Web\"; crie um do tipo "
                          "\"App para computador\".")
    return {"client_id": inner["client_id"], "client_secret": inner["client_secret"]}


# ---------------------------------------------------------------- http

def _encode(data: dict | None, headers: dict) -> bytes | None:
    if data is None:
        return None
    if headers.get("Content-Type") == "application/json":
        return json.dumps(data).encode()
    headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    return urllib.parse.urlencode(data).encode()


def _offline(e) -> Offline:
    return Offline(f"Sem conexão com o Google ({getattr(e, 'reason', None) or e or type(e).__name__}).")


STAGGER_S = 0.3        # um endereço não respondeu nesse tempo: tenta o próximo sem largar o primeiro
MAX_ADDRESSES = 6
CONNECT_S = 15
IDLE_S = 60            # conexão parada há mais tempo que isso (ou o computador dormiu): abre outra
STALE_READ_S = 10      # numa conexão reaproveitada, silêncio por mais que isso: tenta numa nova


def open_socket(host: str, port: int, timeout: float = CONNECT_S) -> socket.socket:
    """Conecta ao primeiro endereço que responder. O Google tem vários (IPv6 e IPv4), e há redes em
    que os primeiros nunca respondem: tentando um de cada vez, cada pedido esperava 30 s por eles."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    first = [i for i in infos if i[0] == infos[0][0]]
    other = [i for i in infos if i[0] != infos[0][0]]
    order = []
    for k in range(max(len(first), len(other))):        # alterna IPv6 e IPv4
        order += first[k:k + 1] + other[k:k + 1]
    order = order[:MAX_ADDRESSES]
    end = time.monotonic() + timeout
    next_at, last, trying = 0.0, None, set()
    with selectors.DefaultSelector() as sel:
        try:
            while order or trying:
                now = time.monotonic()
                if now >= end:
                    break
                if order and (now >= next_at or not trying):
                    family, kind, proto, _, addr = order.pop(0)
                    next_at = now + STAGGER_S
                    try:
                        s = socket.socket(family, kind, proto)
                    except OSError as e:
                        last = e
                        continue
                    s.setblocking(False)
                    code = s.connect_ex(addr)
                    if code not in (0, errno.EINPROGRESS, errno.EWOULDBLOCK, getattr(errno, "WSAEWOULDBLOCK", 0)):
                        last = OSError(code, os.strerror(code))
                        s.close()
                        continue
                    trying.add(s)
                    sel.register(s, selectors.EVENT_WRITE)
                for key, _ in sel.select(max(0.0, min(end, next_at if order else end) - time.monotonic())):
                    s = key.fileobj
                    sel.unregister(s)
                    trying.discard(s)
                    code = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    if code == 0:
                        s.settimeout(timeout)
                        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        return s
                    last = OSError(code, os.strerror(code))
                    s.close()
                    next_at = 0.0                        # este recusou: o próximo vai já
        finally:
            for s in trying:
                s.close()
    raise last or TimeoutError("tempo esgotado")


_tls: ssl.SSLContext | None = None


def _tls_context() -> ssl.SSLContext:
    global _tls
    if _tls is None:
        _tls = ssl.create_default_context()
        _tls.set_alpn_protocols(["http/1.1"])
    return _tls


class _Conn(http.client.HTTPSConnection):
    def __init__(self, host: str, port: int | None = None):
        super().__init__(host, port, timeout=CONNECT_S, context=_tls_context())

    def connect(self) -> None:
        raw = open_socket(self.host, self.port)
        try:
            self.sock = _tls_context().wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class Http:
    """Os pedidos ao Google, reaproveitando a conexão: abrir uma custa DNS, TCP e TLS, e numa rede lenta
    isso é quase todo o tempo. Quem vai ficar parado chama close(). Um pedido por vez (o ciclo de
    sincronização é um só). Com proxy no sistema, cada pedido vai pelo urllib, que sabe usá-lo."""

    def __init__(self, conn=_Conn):
        self._new = conn
        self._open: dict[str, tuple] = {}           # servidor → (conexão, usada em: monotonic, relógio)
        self.requests = self.connections = 0

    def close(self) -> None:
        for c, *_ in self._open.values():
            c.close()
        self._open.clear()

    def _reuse(self, host: str):
        c, mono, wall = self._open.pop(host, (None, 0, 0))
        if c is None:
            return None
        # os dois relógios: com o computador dormindo, o monotonic do Linux para
        if time.monotonic() - mono > IDLE_S or not 0 <= time.time() - wall <= IDLE_S:
            c.close()
            return None
        return c

    def __call__(self, method: str, url: str, data: dict | None = None, headers: dict | None = None,
                 timeout: float = 30) -> tuple[int, dict]:
        self.requests += 1
        u = urllib.parse.urlsplit(url)
        if u.scheme != "https" or (urllib.request.getproxies().get("https")
                                   and not urllib.request.proxy_bypass(u.hostname)):
            self.connections += 1
            return http_json(method, url, data, headers, timeout)
        headers = {"User-Agent": "Python-urllib/3", **(headers or {})}
        body = _encode(data, headers)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        # repetir é seguro quando não cria nada em dobro (um evento novo leva o id)
        again = method != "POST" or bool(data and data.get("id"))
        c = self._reuse(u.netloc)
        while True:
            used = c is not None
            if not used:
                self.connections += 1
                c = self._new(u.hostname, u.port)
            try:
                if c.sock is None:
                    c.connect()
                c.sock.settimeout(min(STALE_READ_S, timeout) if used and again else timeout)
                c.request(method, path, body, headers)
                r = c.getresponse()
                raw = r.read()
            except (OSError, http.client.HTTPException) as e:
                c.close()
                if used and again:                  # o outro lado já tinha desligado: numa nova
                    c = None
                    continue
                raise _offline(e) from None
            if r.will_close:
                c.close()
            else:
                self._open[u.netloc] = (c, time.monotonic(), time.time())
            return _answer(r.status, raw)


def _answer(status: int, raw: bytes) -> tuple[int, dict]:
    try:
        return status, json.loads(raw) if raw else {}
    except ValueError:
        if status < 400:
            raise Offline("Sem conexão com o Google (resposta que não é dele).") from None
        return status, {"error": raw.decode("utf-8", "replace")[:200]}


def http_json(method: str, url: str, data: dict | None = None, headers: dict | None = None,
              timeout: float = 30) -> tuple[int, dict]:
    """Um pedido avulso, pelo proxy do sistema se houver."""
    headers = dict(headers or {})
    body = _encode(data, headers)
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return _answer(r.status, r.read())
    except urllib.error.HTTPError as e:
        return _answer(e.code, e.read())
    except (OSError, http.client.HTTPException) as e:       # URLError e TimeoutError são OSError
        raise _offline(e) from None


def _err(payload: dict) -> str:
    e = payload.get("error")
    if isinstance(e, dict):
        return e.get("message") or json.dumps(e)[:200]
    return str(payload.get("error_description") or e or payload)[:200]


# ---------------------------------------------------------------- login

class GoogleAuth:
    def __init__(self, config_dir: Path, http=None, clock=time.time):
        self.dir = Path(config_dir)
        self.http = http or Http()
        self.clock = clock
        self._lock = threading.Lock()

    @property
    def client_path(self) -> Path:
        return self.dir / CLIENT_FILE

    @property
    def token_path(self) -> Path:
        return self.dir / TOKEN_FILE

    def _client_file(self) -> Path | None:
        """O próprio (pasta de configuração) antes do embutido: o token só renova com o
        mesmo cliente que o emitiu, e quem já usava um próprio continua com ele."""
        if self.client_path.exists():
            return self.client_path
        b = bundled_client_path()
        return b if b is not None and b.exists() else None

    def client_source(self) -> str:
        """"own" (arquivo do usuário), "bundled" (o do pacote) ou "" (nenhum)."""
        f = self._client_file()
        return "" if f is None else "own" if f == self.client_path else "bundled"

    def configured(self) -> bool:
        return self._client_file() is not None

    def client(self) -> dict:
        f = self._client_file()
        if f is None:
            raise NotConnected("Falta o cliente OAuth do Google: crie um no Google Cloud (tipo \"App para "
                               "computador\") e entregue o JSON com `agendactl google-cliente ARQUIVO`.")
        return parse_client(json.loads(f.read_text(encoding="utf-8")))

    def set_client(self, src: str | Path) -> None:
        data = json.loads(Path(src).read_text(encoding="utf-8"))
        parse_client(data)
        _write_private(self.client_path, data)

    def token(self) -> dict | None:
        try:
            return json.loads(self.token_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def connected(self) -> bool:
        t = self.token()
        return bool(t and t.get("refresh_token"))

    def can_write(self) -> bool:
        """A autorização inclui a agenda própria (as de antes da mão dupla não incluem)."""
        t = self.token() or {}
        return WRITE_SCOPE in (t.get("scope") or "").split()

    # -- fluxo do navegador (loopback + PKCE)
    def authorize(self, open_browser=webbrowser.open, timeout: float = 300, cancel=None) -> dict:
        """Abre o navegador para o usuário autorizar; espera o retorno em 127.0.0.1.
        cancel: threading.Event para desistir da espera (botão "cancelar")."""
        cl = self.client()
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)
        result: dict = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):          # noqa: N802
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if "state" not in q and "code" not in q and "error" not in q:
                    self.send_response(404); self.end_headers()
                    return
                result.update({k: v[0] for k, v in q.items()})
                ok = "code" in q and q.get("state", [""])[0] == state
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                msg = ("Autorizado. Volte para a agenda: ela termina de conectar e conta como foi. Pode fechar esta aba."
                       if ok else "Não deu certo. Volte para a agenda e tente de novo.")
                self.wfile.write(f"<html><body style='font-family:sans-serif;padding:3em'>"
                                 f"<h2>{msg}</h2></body></html>".encode("utf-8"))

            def log_message(self, *a):  # silêncio no terminal
                pass

        # uma thread por conexão: o navegador costuma abrir uma de reserva e não mandar nada por ela;
        # atendendo uma de cada vez, a resposta de verdade ficava esperando a de reserva cair
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.timeout = 0.2
        redirect = f"http://127.0.0.1:{server.server_address[1]}"
        url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": cl["client_id"], "redirect_uri": redirect, "response_type": "code",
            "scope": SCOPE, "code_challenge": challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent", "state": state})
        try:
            open_browser(url)
            deadline = self.clock() + timeout
            while not result and self.clock() < deadline:
                if cancel is not None and cancel.is_set():
                    raise GoogleError("Conexão cancelada.")
                server.handle_request()
        finally:
            server.server_close()
        if not result:
            raise GoogleError("O tempo para autorizar acabou. Tente de novo.")
        if result.get("state") != state:
            raise GoogleError("Resposta do Google não confere (state). Tente de novo.")
        if "error" in result:
            raise GoogleError("Autorização recusada no Google." if result["error"] == "access_denied"
                              else f"O Google recusou: {result['error']}.")
        status, tok = self.http("POST", TOKEN_URL, {
            "code": result["code"], "client_id": cl["client_id"], "client_secret": cl["client_secret"],
            "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier})
        if status != 200 or "access_token" not in tok:
            raise GoogleError(f"Não consegui a autorização: {_err(tok)}")
        self._save(tok)
        return tok

    def _save(self, tok: dict, old: dict | None = None) -> None:
        data = dict(old or {})
        data.update(tok)
        data["expires_at"] = self.clock() + int(tok.get("expires_in", 3600)) - 60
        _write_private(self.token_path, data)

    def access_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            t = self.token()
            if not t or not t.get("refresh_token"):
                raise NotConnected("O Google Agenda não está conectado.")
            if not force_refresh and t.get("access_token") and t.get("expires_at", 0) > self.clock():
                return t["access_token"]
            cl = self.client()
            status, tok = self.http("POST", TOKEN_URL, {
                "client_id": cl["client_id"], "client_secret": cl["client_secret"],
                "refresh_token": t["refresh_token"], "grant_type": "refresh_token"})
            if status != 200 or "access_token" not in tok:
                if tok.get("error") == "invalid_grant":
                    raise NotConnected("A autorização do Google expirou ou foi revogada: conecte de novo. "
                                       "(Se o app do Google Cloud está em \"Teste\", ela dura só 7 dias: "
                                       "publique em \"Produção\".)")
                raise GoogleError(f"Não consegui renovar o acesso ao Google: {_err(tok)}")
            self._save(tok, t)
            return tok["access_token"]

    def disconnect(self) -> None:
        t = self.token()
        if t and (t.get("refresh_token") or t.get("access_token")):
            try:
                self.http("POST", REVOKE_URL, {"token": t.get("refresh_token") or t["access_token"]})
            except GoogleError:
                pass                    # sem rede: apaga mesmo assim
        try:
            self.token_path.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------- leitura

BACKOFF_S = (1, 2, 4)


def _too_fast(status: int, data: dict) -> bool:
    """O Google pediu para ir mais devagar (429, ou 403 com um destes motivos)."""
    if status == 429:
        return True
    e = data.get("error") if status == 403 else None
    return isinstance(e, dict) and any(x.get("reason") in ("rateLimitExceeded", "userRateLimitExceeded")
                                       for x in e.get("errors") or [])


class GoogleCalendarApi:
    def __init__(self, auth: GoogleAuth, http=None, sleep=time.sleep):
        self.auth = auth
        self.http = http or auth.http
        self._sleep = sleep

    def _req(self, method: str, path: str, params: dict | None = None, body: dict | None = None,
             ok: tuple = (200,)) -> tuple[int, dict]:
        """Uma chamada à API; renova o acesso uma vez se o Google disser 401. Status fora
        de ok vira ApiError (com o status, para quem chama decidir: 404, 409, 410…)."""
        url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
        renewed, waits = False, list(BACKOFF_S)
        while True:
            tok = self.auth.access_token(force_refresh=renewed)
            headers = {"Authorization": f"Bearer {tok}"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            status, data = self.http(method, url, body, headers)
            if status == 401 and not renewed:
                renewed = True
                continue
            if waits and _too_fast(status, data):       # muitos seguidos: espera e insiste
                self._sleep(waits.pop(0))
                renewed = False
                continue
            if status not in ok:
                raise ApiError(status, f"O Google respondeu {status}: {_err(data)}")
            return status, data

    def _get(self, path: str, params: dict) -> dict:
        return self._req("GET", path, params)[1]

    @staticmethod
    def _cal(cal_id: str) -> str:
        return urllib.parse.quote(cal_id, safe="")

    # -- escrita (mão dupla: só na agenda própria)
    def create_calendar(self, summary: str, description: str) -> dict:
        return self._req("POST", "/calendars", body={"summary": summary, "description": description,
                                                     "timeZone": "America/Sao_Paulo"})[1]

    def get_event(self, cal_id: str, event_id: str) -> dict:
        return self._req("GET", f"/calendars/{self._cal(cal_id)}/events/{self._cal(event_id)}")[1]

    def insert_event(self, cal_id: str, body: dict) -> dict:
        return self._req("POST", f"/calendars/{self._cal(cal_id)}/events", body=body)[1]

    def patch_event(self, cal_id: str, event_id: str, body: dict) -> dict:
        return self._req("PATCH", f"/calendars/{self._cal(cal_id)}/events/{self._cal(event_id)}",
                         body=body)[1]

    def update_event(self, cal_id: str, event_id: str, body: dict) -> dict:
        return self._req("PUT", f"/calendars/{self._cal(cal_id)}/events/{self._cal(event_id)}",
                         body=body)[1]

    def delete_event(self, cal_id: str, event_id: str) -> None:
        """Apagar o que já não existe (404/410) não é erro."""
        self._req("DELETE", f"/calendars/{self._cal(cal_id)}/events/{self._cal(event_id)}",
                  ok=(200, 204, 404, 410))

    def changes(self, cal_id: str, sync_token: str | None) -> tuple[list[dict], str | None]:
        """Eventos que mudaram desde sync_token (None: todos), com os apagados e as
        exceções de repetição (singleEvents=false). 410 → FullSyncRequired."""
        out, page = [], None
        while True:
            params = {"maxResults": 2500, "singleEvents": "false", "showDeleted": "true"}
            if sync_token:
                params["syncToken"] = sync_token
            if page:
                params["pageToken"] = page
            try:
                data = self._get(f"/calendars/{self._cal(cal_id)}/events", params)
            except ApiError as e:
                if e.status == 410:
                    raise FullSyncRequired(str(e)) from None
                raise
            out += data.get("items", [])
            page = data.get("nextPageToken")
            if not page:
                return out, data.get("nextSyncToken")

    def instances(self, cal_id: str, event_id: str, time_min: datetime, time_max: datetime,
                  show_deleted: bool = False) -> list[dict]:
        out, page = [], None
        while True:
            params = {"timeMin": time_min.isoformat(), "timeMax": time_max.isoformat(),
                      "maxResults": 2500, "showDeleted": "true" if show_deleted else "false",
                      "timeZone": "America/Sao_Paulo"}
            if page:
                params["pageToken"] = page
            data = self._get(f"/calendars/{self._cal(cal_id)}/events/{self._cal(event_id)}/instances",
                             params)
            out += data.get("items", [])
            page = data.get("nextPageToken")
            if not page:
                return out

    def calendars(self) -> list[dict]:
        out, page = [], None
        while True:
            params = {"maxResults": 250, "showHidden": "false"}
            if page:
                params["pageToken"] = page
            data = self._get("/users/me/calendarList", params)
            for c in data.get("items", []):
                out.append({"id": c["id"], "summary": c.get("summaryOverride") or c.get("summary") or c["id"],
                            "color": c.get("backgroundColor"), "primary": bool(c.get("primary")),
                            "access_role": c.get("accessRole"), "description": c.get("description") or ""})
            page = data.get("nextPageToken")
            if not page:
                return out

    def events(self, cal_id: str, time_min: datetime, time_max: datetime) -> list[dict]:
        out, page = [], None
        while True:
            params = {"singleEvents": "true", "timeMin": time_min.isoformat(),
                      "timeMax": time_max.isoformat(), "maxResults": 2500, "showDeleted": "false",
                      "timeZone": "America/Sao_Paulo"}
            if page:
                params["pageToken"] = page
            data = self._get(f"/calendars/{self._cal(cal_id)}/events", params)
            out += data.get("items", [])
            page = data.get("nextPageToken")
            if not page:
                return out


def _local(value: str) -> datetime:
    """dateTime RFC 3339 → horário de Brasília, sem fuso."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ).replace(tzinfo=None, second=0, microsecond=0)


def normalize_event(ev: dict, cal_id: str) -> dict | None:
    """Evento da API → linha de gcal_events (None: não aparece na agenda)."""
    if ev.get("status") == "cancelled" or ev.get("eventType") == "workingLocation":
        return None
    for a in ev.get("attendees") or []:
        if a.get("self") and a.get("responseStatus") == "declined":
            return None
    st, en = ev.get("start") or {}, ev.get("end") or {}
    if "date" in st:
        start, end, all_day = st["date"], en.get("date") or st["date"], True
        if end <= start:
            end = (date.fromisoformat(start) + timedelta(days=1)).isoformat()
    elif "dateTime" in st:
        s = _local(st["dateTime"])
        e = _local(en["dateTime"]) if "dateTime" in en else s
        start, end, all_day = s.strftime("%Y-%m-%dT%H:%M"), max(e, s).strftime("%Y-%m-%dT%H:%M"), False
    else:
        return None
    return {"uid": f"{cal_id}/{ev['id']}", "event_id": ev["id"],
            "summary": (ev.get("summary") or "(sem título)").strip()[:200],
            "all_day": all_day, "start": start, "end": end, "location": ev.get("location"),
            "details": ev.get("description"),
            "html_link": ev.get("htmlLink"), "recurring_id": ev.get("recurringEventId"),
            "updated": ev.get("updated"), "holiday": holiday_kind(ev, cal_id)}


HOLIDAY_CAL = "#holiday@group.v.calendar.google.com"
OBSERVANCE = ("data comemorativa", "observance")


def holiday_kind(ev: dict, cal_id: str) -> int:
    """Agenda de feriados do Google: 1 = feriado, 2 = data comemorativa (o Google diz na
    descrição: "Feriado" / "Data comemorativa…"); 0 = evento comum."""
    if not cal_id.endswith(HOLIDAY_CAL):
        return 0
    desc = (ev.get("description") or "").strip().lower()
    return 2 if desc.startswith(OBSERVANCE) else 1


def task_slot(ev: dict) -> tuple[str, str, str | None] | None:
    """O evento cabe na página como tarefa (mão dupla)? → (dia, início, fim ou None =
    meia hora; fim '00:00' = meia-noite). Não cabe: dia inteiro, sem duração ou passa
    da meia-noite. Esses aparecem pela leitura (post-it, pedaços marcados)."""
    st, en = ev.get("start") or {}, ev.get("end") or {}
    if "dateTime" not in st or "dateTime" not in en:
        return None
    s, e = _local(st["dateTime"]), _local(en["dateTime"])
    pd = page_day(s)
    p0 = datetime.combine(pd, datetime.min.time())
    if e <= s or e > p0 + timedelta(minutes=PAGE_MINUTES):
        return None
    dur = int((e - s).total_seconds() // 60)
    return pd.isoformat(), _hm(s), (None if dur == LINE_MINUTES else _hm(e))


def window(today: date) -> tuple[date, date]:
    return today - timedelta(days=WINDOW_PAST_DAYS), today + timedelta(days=WINDOW_FUTURE_DAYS)


def sync(repo, api: GoogleCalendarApi, today: date, now_iso: str) -> dict:
    """Atualiza a lista de agendas e, das escolhidas, os eventos da janela."""
    repo.gcal_store_calendars(api.calendars())
    first, last = window(today)
    tmin = datetime.combine(first, datetime.min.time(), TZ)
    tmax = datetime.combine(last, datetime.min.time(), TZ)
    total, errors = 0, []
    for c in repo.gcal_calendars():
        if not c["selected"]:
            continue
        try:
            raw = api.events(c["id"], tmin, tmax)
            if c.get("is_own"):          # as tarefas vêm pela mão dupla; aqui, só o que não cabe
                raw = [e for e in raw if task_slot(e) is None]
            rows = [r for r in (normalize_event(e, c["id"]) for e in raw) if r]
        except (NotConnected, Offline):
            raise
        except GoogleError as e:
            repo.gcal_set_error(c["id"], str(e))
            errors.append(f"{c['summary']}: {e}")
            continue
        repo.gcal_replace_window(c["id"], first.isoformat(), last.isoformat(), rows, now_iso)
        total += len(rows)
    return {"events": total, "errors": errors}


@contextmanager
def sync_lock(folder: Path, wait: float = 0.0):
    """Um sincronizando por vez entre o app e a linha de comando (trava de arquivo)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    f = open(folder / "google_sync.lock", "a+")
    deadline = time.monotonic() + wait
    try:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise Busy("Outra sincronização com o Google está em andamento.") from None
                time.sleep(0.2)
        try:
            yield
        finally:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_UN)
    finally:
        f.close()


# ---------------------------------------------------------------- na página

def _dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M")


def page_day(dt: datetime) -> date:
    """A página a que um horário pertence: o próprio dia."""
    return dt.date()


def _hm(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def pages_of(ev: dict) -> list[date]:
    """Em que páginas o evento aparece (para o calendário e as próximas tarefas)."""
    if ev["all_day"]:
        sd, ed = date.fromisoformat(ev["start"][:10]), date.fromisoformat(ev["end"][:10])
        return [sd + timedelta(days=k) for k in range(max(1, (ed - sd).days))]
    s, e = _dt(ev["start"]), _dt(ev["end"])
    ps = page_day(s)
    last = page_day(e - timedelta(minutes=1)) if e > s else ps
    return [ps + timedelta(days=k) for k in range((last - ps).days + 1)]


def place_on_page(ev: dict, iso: str) -> dict | None:
    """Como o evento aparece na página do dia iso, ou None.

    {"kind": "allday", "note": ""|"desde 18:00"|"até 14:00"} — post-it de dia inteiro
    {"kind": "timed", "start": pm, "end": pm, "label": "02:00–03:00", "off": bool}
    pm = minutos desde as 00:00 da página; off = o evento foi cortado na meia-noite
    (o pedaço de um evento que atravessa a virada do dia)."""
    d = date.fromisoformat(iso)
    if ev["all_day"]:
        sd, ed = date.fromisoformat(ev["start"][:10]), date.fromisoformat(ev["end"][:10])
        return {"kind": "allday", "note": ""} if sd <= d < ed else None
    s, e = _dt(ev["start"]), _dt(ev["end"])
    pages = pages_of(ev)
    if not pages[0] <= d <= pages[-1]:
        return None
    dur = (e - s).total_seconds() / 60
    if dur >= 24 * 60:                                  # um dia ou mais: post-it em cada um
        note = f"desde {_hm(s)}" if d == pages[0] else f"até {_hm(e)}" if d == pages[-1] else ""
        return {"kind": "allday", "note": note}
    p0 = datetime.combine(d, datetime.min.time())
    start = max(0, int((s - p0).total_seconds() // 60))
    end = min(PAGE_MINUTES, int((e - p0).total_seconds() // 60))
    off = s < p0 or e > p0 + timedelta(minutes=PAGE_MINUTES)
    if end - start < LINE_MINUTES:                      # sem duração ou pedaço curto: uma linha
        start = min(start, PAGE_MINUTES - LINE_MINUTES)
        end = start + LINE_MINUTES
    label = _hm(s) if dur <= LINE_MINUTES else f"{_hm(s)}–{_hm(e)}"
    return {"kind": "timed", "start": start, "end": end, "label": label, "off": off}


# ---------------------------------------------------------------- estado

def two_way_state(repo, auth: GoogleAuth) -> str:
    """off (sem conta) | reconnect (autorização antiga, só leitura) | choice (juntar ou
    descartar as tarefas daqui) | starting (ainda não ligou a agenda própria) | on."""
    if not auth.connected():
        return "off"
    if not auth.can_write():
        return "reconnect"
    if repo.g_meta("needs_choice"):
        return "choice"
    return "on" if repo.g_meta("own_calendar") else "starting"


STALE_H = 24          # conectada, mas há tanto tempo sem conseguir sincronizar: avisa


def sync_alarm(repo, auth: GoogleAuth, failing: bool = False, now: datetime | None = None) -> str:
    """A sincronização parou e a pessoa precisa saber (o neon da folha, SyncFlag.qml):
    "login"  a autorização caiu (ou não deixa gravar): só entrando na conta de novo;
    "stale"  a última tentativa falhou (failing) e a última que deu certo tem mais de STALE_H;
    "off"    já sincronizou um dia e a pessoa desconectou a conta (last_own fica no banco);
    ""       tudo certo, falha passageira, ou nunca conectou: quem não usa o Google não é
             incomodado."""
    if not auth.connected():
        if repo.g_meta("own_calendar") or repo.gcal_calendars():
            return "login"
        return "off" if repo.g_meta("last_own") else ""
    if not auth.can_write():
        return "login"
    last = repo.g_meta("last_two_way")
    if failing and last:
        try:
            if (now or datetime.now()) - datetime.fromisoformat(last) >= timedelta(hours=STALE_H):
                return "stale"
        except (TypeError, ValueError):
            pass
    return ""


def mute_alarm(repo, on: bool = True) -> None:
    """"manter sem sincronia": para de piscar até o PC ser desligado (ou voltar a sincronizar)."""
    repo.g_set_meta("alarm_muted", pc_session() if on else None)


def alarm_muted(repo) -> bool:
    return repo.g_meta("alarm_muted") == pc_session()


def disconnect(repo, auth: GoogleAuth) -> None:
    """A pessoa desconectou a conta: já sabe que está sem sincronia, então não pisca até o PC
    ser desligado."""
    auth.disconnect()
    repo.gcal_clear()
    mute_alarm(repo)


def status(repo, auth: GoogleAuth) -> dict:
    """O que a tela e a linha de comando mostram: conectado, conta, agendas e erros.
    A "conta" é o id da agenda principal (no Google, o e-mail da conta). A agenda das
    tarefas (mão dupla) fica fora da lista de agendas: ela não se escolhe."""
    all_cals = repo.gcal_calendars()
    own = next((c for c in all_cals if c.get("is_own")), None)
    cals = [c for c in all_cals if not c.get("is_own")]
    primary = next((c for c in cals if c["is_primary"]), None)
    synced = [c["synced_at"] for c in cals if c["selected"] and c["synced_at"]]
    state = two_way_state(repo, auth)
    return {
        "configured": auth.configured(),
        "client_source": auth.client_source(),
        "connected": auth.connected(),
        "account": primary["id"] if primary else "",
        "last_sync": min(synced) if synced else "",
        "two_way": state,
        "sync_alarm": sync_alarm(repo, auth),
        "own_calendar": own["summary"] if own else "",
        "to_send": repo.g_dirty_count() if state == "on" else 0,
        "needs_choice": int(repo.g_meta("needs_choice") or 0),
        "last_two_way": repo.g_meta("last_two_way") or "",
        "calendars": [{"id": c["id"], "summary": c["summary"], "color": c["color"] or "",
                       "primary": bool(c["is_primary"]), "selected": bool(c["selected"]),
                       "in_upcoming": bool(c.get("in_upcoming", 1)),
                       "access_role": c["access_role"] or "", "error": c["last_error"] or ""}
                      for c in cals],
        "errors": [f"{c['summary']}: {c['last_error']}" for c in cals if c["selected"] and c["last_error"]],
    }
