"""Google Agenda na tela: estado da conexão, escolha das agendas e sincronização.

Mão dupla (agenda/gtwoway.py): as tarefas vão e voltam pela agenda própria
(gtwoway.OWN_NAME); as outras agendas são só leitura (agenda/gcal.py).
- ciclo rápido a cada 20 s com a janela à vista (um pedido pequeno) e a cada 2 min com ela
  escondida: só a mão dupla (o que mudou no Google, desde o syncToken, e o que mudou aqui).
  É "quieto": sem novidade não grava, não recarrega a tela nem mostra "sincronizando…". No
  celular o ritmo é outro (2 min): lá, perguntar toda hora manteria o rádio ligado;
- ciclo lento a cada 15 min: também as outras agendas e os dias das repetições que
  só o Google sabe calcular;
- 1 s depois da primeira mudança na tela, sem recomeçar a conta a cada mudança nova;
- ao abrir o app e sempre que a janela aparece (opened).
Se a sincronização para (autorização caída, conta desconectada, ou um dia sem conseguir), `alarm` acende
o neon da folha (qml/SyncFlag.qml), que pisca até a pessoa decidir; "manter sem sincronia" (ou
desconectar a conta) o deixa parado até o PC ser desligado (alarmMuted).
Quem nunca conectou não vê nada disso: na abertura, o post-it qml/ConnectNote.qml pergunta se a pessoa
quer entrar na conta (invite), até ela conectar ou responder "agora não".

A conversa com o Google roda numa thread, com conexão própria ao banco (SQLite em
WAL): a janela não trava esperando a rede nem o navegador do login. Ao terminar,
a tela recarrega (controller.refreshExternal), como quando a linha de comando grava.
Uma trava de arquivo (gcal.sync_lock) impede o app e a linha de comando de
sincronizarem ao mesmo tempo.
"""
from __future__ import annotations

import logging

log = logging.getLogger("agenda.gsync")

import threading
import time
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from . import gcal, gtwoway
from .data import Repository

SEEN_EVERY_MS = 20 * 1000            # mão dupla, com a janela à vista
FAST_EVERY_MS = 2 * 60 * 1000       # mão dupla, com ela escondida
SLOW_EVERY_S = 15 * 60               # + leitura das outras agendas
FIRST_SYNC_MS = 4000                 # logo depois de abrir (sem atrasar o 1º quadro)
PUSH_DELAY_MS = 1000                 # depois da primeira mudança na tela
LOG_SLOW_S = 5                       # um ciclo quieto que demorou mais que isso vai para o registro
PROGRESS_MIN = 4                     # "enviando 3 de 45": com menos que isso, nem dá para ler
OPEN_GAP_S = 30                      # a janela apareceu de novo logo depois: não repete
INVITE_MS = 900                      # abriu sem conta: pergunta depois de a folha aparecer
INVITE_KEY = "invite_answered"       # respondeu "agora não": não pergunta mais


class GoogleSync(QObject):
    stateChanged = Signal()
    lastSyncChanged = Signal()           # à parte: a consulta de rotina muda só a hora, não a aba inteira
    progressChanged = Signal()
    inviteRequested = Signal()           # abriu sem conta nenhuma: perguntar (ConnectNote.qml)
    _finished = Signal(str, str, bool)   # tarefa, erro, desconectou (da thread para a tela)
    _sending = Signal(int, int)          # envio em andamento: feitas, total
    _authorized = Signal()               # a pessoa voltou do navegador; falta trazer as tarefas

    def __init__(self, repo: Repository, db_path: str, config_dir: Path, on_change=None,
                 parent=None, auth: gcal.GoogleAuth | None = None):
        super().__init__(parent)
        self._repo = repo
        self._db_path = db_path
        self._auth = auth or gcal.GoogleAuth(config_dir)
        self._on_change = on_change
        self._busy = ""                  # "" | "connect" | "sync"
        self._quiet = False              # o ciclo de rotina em andamento não aparece na tela
        self._waiting = None             # (tarefa, trabalho) pedido durante um ciclo quieto
        self._then = None                # idem, para o que não é uma tarefa (desconectar)
        self._next_slow = False          # o próximo envio marcado lê também as outras agendas
        self._changed_data = False       # o ciclo que acabou mudou alguma coisa aqui
        self._progress = ""
        self._last_ok = ""               # a última que deu certo (o banco só guarda as com novidade)
        self._error = ""
        self._state: dict = {}
        self._last_slow = float("-inf")
        self._last_try = float("-inf")    # a última completa (ou login) que começou
        self._refusals = 0               # quantas o Google recusou no último ciclo
        self._failing = False            # a última sincronização não deu certo
        self._alarm = ""                 # "" | "login" | "off" | "stale" (gcal.sync_alarm)
        self._muted = False
        self._refused = 0                # o que o último ciclo tentou enviar e continua na fila
        self._cancel: threading.Event | None = None
        self.invites = True              # main.py desliga na demonstração, com --db e nas fotos
        self._finished.connect(self._done)
        self._authorized.connect(self._on_authorized)
        self._timer = QTimer(self)
        self._timer.setInterval(SEEN_EVERY_MS)
        self._timer.timeout.connect(self._tick)
        self._push = QTimer(self)
        self._push.setSingleShot(True)
        self._push.setInterval(PUSH_DELAY_MS)
        self._push.timeout.connect(self._push_due)
        self._sending.connect(self._on_sending)
        self.reload()

    def start(self) -> None:
        self._timer.start()
        if self._auth.connected():
            QTimer.singleShot(FIRST_SYNC_MS, self.opened)
        else:
            QTimer.singleShot(INVITE_MS, self.invite)

    @Slot()
    def opened(self) -> None:
        """A janela apareceu (estava na bandeja, minimizada, ou um lembrete a trouxe): lê e
        envia na hora, sem esperar o ciclo. O começo do app é com o start()."""
        if not self._timer.isActive() or (self._busy and not self._quiet):
            return
        full = time.monotonic() - self._last_try >= OPEN_GAP_S
        self._sync(slow=full, quiet=not full)

    @Slot(bool)
    def setSeen(self, on: bool) -> None:
        """A janela está à vista? Escondida ou minimizada, pergunta ao Google com menos frequência."""
        every = SEEN_EVERY_MS if on else FAST_EVERY_MS
        if self._timer.interval() != every:
            self._timer.setInterval(every)       # recomeça a contagem se já estava ligado

    # ---- convite: entrar na conta na primeira vez -------------------------
    def _invite_due(self) -> bool:
        """Nunca conectou e ainda não respondeu. Quem já conectou um dia tem o marcador laranja; sem
        cliente OAuth não há o que oferecer."""
        return (self.invites and self._timer.isActive() and not self._busy and self._auth.configured()
                and not self._auth.connected() and not self._alarm and not self._repo.g_meta(INVITE_KEY))

    @Slot()
    def invite(self) -> None:
        """A pessoa abriu a agenda: pergunta, se for o caso. Fechar sem responder não é resposta: na
        próxima abertura pergunta de novo."""
        if self._invite_due():
            self.inviteRequested.emit()

    @Slot()
    def declineInvite(self) -> None:
        """"agora não, usar só neste computador". Conectar continua nas preferências."""
        self._repo.g_set_meta(INVITE_KEY, "1")

    @Slot()
    def _on_authorized(self) -> None:
        # o navegador já respondeu: a tela mostra a conta conectada e o que ainda falta
        self._busy = "sync"
        self.reload()

    @Slot(int, int)
    def _on_sending(self, done: int, total: int) -> None:
        self._progress = f"enviando {done + 1} de {total}" if total >= PROGRESS_MIN else ""
        self.progressChanged.emit()

    # ---- estado ---------------------------------------------------------
    # @Slot: sem ele a aba Sincronização chamava reload() e o QML não achava a função
    @Slot()
    def reload(self) -> None:
        self._state = gcal.status(self._repo, self._auth)
        self._alarm = gcal.sync_alarm(self._repo, self._auth, self._failing)
        self._muted = bool(self._alarm) and gcal.alarm_muted(self._repo)
        self.stateChanged.emit()
        self.lastSyncChanged.emit()

    @staticmethod
    def _when(s: str) -> str:
        if not s:
            return ""
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            return s
        day = "hoje" if dt.date() == date.today() else dt.strftime("%d/%m")
        return f"{day} às {dt.strftime('%H:%M')}"

    def _last_sync_label(self) -> str:
        s = self._state
        return self._when(max(s.get("last_sync") or "", s.get("last_two_way") or "",
                              self._last_ok if self._state.get("connected") else ""))

    configured = Property(bool, lambda self: self._state.get("configured", False), notify=stateChanged)
    # de onde vem o cliente OAuth: "bundled" (o do pacote), "own" (arquivo do usuário) ou ""
    clientSource = Property(str, lambda self: self._state.get("client_source", ""), notify=stateChanged)
    connected = Property(bool, lambda self: self._state.get("connected", False), notify=stateChanged)
    account = Property(str, lambda self: self._state.get("account", ""), notify=stateChanged)
    busy = Property(str, lambda self: "" if self._quiet else self._busy, notify=stateChanged)
    # "enviando 12 de 45" (a primeira conexão, ou muita coisa de uma vez); "" se não há o que contar
    progress = Property(str, lambda self: self._progress, notify=progressChanged)
    lastSync = Property(str, _last_sync_label, notify=lastSyncChanged)
    error = Property(str, lambda self: self._error or "; ".join(self._state.get("errors", [])),
                     notify=stateChanged)
    calendars = Property("QVariantList", lambda self: self._state.get("calendars", []), notify=stateChanged)
    # mão dupla: off | reconnect | choice | starting | on
    twoWay = Property(str, lambda self: self._state.get("two_way", "off"), notify=stateChanged)
    ownCalendar = Property(str, lambda self: self._state.get("own_calendar") or gtwoway.OWN_NAME,
                           notify=stateChanged)
    toSend = Property(int, lambda self: self._state.get("to_send", 0), notify=stateChanged)
    needsChoice = Property(int, lambda self: self._state.get("needs_choice", 0), notify=stateChanged)
    # a sincronização parou: "" | "login" (entrar na conta de novo) | "off" (a pessoa
    # desconectou) | "stale" (um dia sem conseguir)
    alarm = Property(str, lambda self: self._alarm, notify=stateChanged)
    alarmMuted = Property(bool, lambda self: self._muted, notify=stateChanged)

    # ---- ações ----------------------------------------------------------
    @Slot(str, result=str)
    def setClientFile(self, path: str) -> str:
        """O JSON do cliente OAuth ("App para computador") baixado do Google Cloud.
        Devolve "" ou a mensagem de erro."""
        if path.startswith("file:"):
            path = QUrl(path).toLocalFile()
        try:
            self._auth.set_client(path)
        except (OSError, ValueError, gcal.GoogleError) as e:
            return f"Não consegui usar esse arquivo: {e}"
        self._error = ""
        self.reload()
        return ""

    @Slot()
    def connectAccount(self) -> None:
        """Abre o navegador para autorizar e, autorizado, sincroniza. Serve também para
        reconectar (autorização antiga, só leitura)."""
        cancel = self._cancel = threading.Event()

        def work(repo):
            self._auth.authorize(cancel=cancel)
            self._authorized.emit()
            return self._cycle(repo, slow=True)
        self._spawn("connect", work)

    @Slot(bool)
    def muteAlarm(self, on: bool) -> None:
        """"manter sem sincronia": o símbolo fica na folha sem piscar, até o PC ser desligado."""
        gcal.mute_alarm(self._repo, on)
        self.reload()

    @Slot()
    def cancelConnect(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    @Slot(str)
    def resolveChoice(self, choice: str) -> None:
        """"merge": junta as tarefas daqui com as do Google; "discard": fica só o que
        está no Google (as daqui são apagadas; há cópia do banco antes)."""
        if choice not in gtwoway.CHOICES:
            return
        self._spawn("sync", lambda repo: self._cycle(repo, slow=True, choice=choice))

    @Slot()
    def disconnectAccount(self) -> None:
        """Revoga a autorização, apaga o token e tira os eventos do Google da agenda.
        As tarefas ficam (só aqui) e não vão mais para o Google."""
        if self._busy:
            if self._quiet:
                self._then = self.disconnectAccount
                self._show()
            return
        gcal.disconnect(self._repo, self._auth)
        self._error = self._last_ok = ""
        self._failing = False
        self._refused = 0
        self._changed()

    @Slot()
    def syncNow(self) -> None:
        if self._quiet:
            self._show()                 # a pessoa apertou o botão: aparece já
        self._sync(slow=True)

    @Slot()
    def localChanged(self) -> None:
        """A tela gravou: envia daqui a pouco (o que mudar até lá vai junto). A conta não recomeça a
        cada mudança: mexendo sem parar, a fila só crescia."""
        if self._state.get("two_way") == "on":
            self._soon()

    def _soon(self, slow: bool = False) -> None:
        self._next_slow = self._next_slow or slow
        if not self._push.isActive():
            self._push.start()

    def _push_due(self) -> None:
        slow, self._next_slow = self._next_slow, False
        self._sync(slow=slow)

    def externalChanged(self) -> None:
        """O banco mudou por fora (linha de comando, MCP, ou a própria sincronização):
        envia se há mais na fila do que o último ciclo deixou para trás. O que ele tentou e não foi
        (o Google recusou, sem internet) espera o próximo ciclo; o que a pessoa escreveu enquanto
        ele rodava vai já."""
        if self._busy or self._state.get("two_way") != "on":
            return
        if self._repo.g_dirty_count() > self._refused:
            self._soon()

    @Slot(str, bool)
    def setCalendarSelected(self, cal_id: str, on: bool) -> None:
        """Escolher traz os eventos (sincroniza); desmarcar os tira na hora."""
        self._repo.gcal_select(cal_id, on)
        self._changed()
        if on:
            self.syncNow()

    @Slot(str, bool)
    def setCalendarUpcoming(self, cal_id: str, on: bool) -> None:
        """A agenda aparece (ou não) no bilhete "Próximas tarefas"."""
        self._repo.gcal_set_upcoming(cal_id, on)
        self._changed()

    # ---- ciclo ----------------------------------------------------------
    def _tick(self) -> None:
        if self._busy:                   # de rotina: se já há um ciclo andando, ele basta
            return
        slow = time.monotonic() - self._last_slow >= SLOW_EVERY_S
        # esperando a pessoa decidir (juntar ou descartar, reconectar), o ciclo rápido não tem o que fazer
        if slow or self._state.get("two_way") in ("on", "starting"):
            self._sync(slow=slow, quiet=True)

    def _sync(self, slow: bool, quiet: bool = False) -> None:
        if not self._auth.connected():
            return
        if self._busy:                   # já sincronizando: tenta de novo logo depois
            self._soon(slow)
            return
        self._spawn("sync", lambda repo: self._cycle(repo, slow=slow), quiet, full=slow)

    def _cycle(self, repo, slow: bool, choice: str | None = None) -> dict:
        http = self._auth.http
        t0, asked, opened = time.monotonic(), getattr(http, "requests", 0), getattr(http, "connections", 0)
        tried: set = set()
        r: dict = {}
        try:
            with gcal.sync_lock(self._auth.dir):
                api = gcal.GoogleCalendarApi(self._auth, http=http)
                r = gtwoway.cycle(repo, self._auth, api, date.today(), _now(), choice=choice, slow=slow,
                                  progress=self._sending.emit, tried=tried)
        finally:
            left = repo.g_dirty_marks()
            # deu erro no meio: nada da fila de antes adianta repetir já
            self._refused = len(left & tried) if r else len(left)
            self._note_cycle(r, time.monotonic() - t0, getattr(http, "requests", 0) - asked,
                             getattr(http, "connections", 0) - opened, len(left), slow)
        if slow:
            self._last_slow = time.monotonic()
        self._last_ok = _now()
        self._changed_data = bool(slow or r["pulled"] or r["pushed"] or r["first"] or r["needs_choice"])
        return r

    def _note_cycle(self, r: dict, took: float, asked: int, opened: int, left: int, slow: bool) -> None:
        """No registro, quanto demorou: sem isto, uma queixa de lentidão não deixava rastro. Só
        números, nenhum título. Ciclo de rotina sem novidade não entra (seriam centenas por dia), nem
        cada nova tentativa sem internet."""
        if self._failing if not r else not (slow or r["pulled"] or r["pushed"] or took >= LOG_SLOW_S):
            return
        log.info("google: %s em %.1f s (%d pedidos, %d conexões; %d recebidas, %d enviadas, %d na fila)",
                 "primeira sincronização" if r.get("first") else "sincronizou" if r else "não completou",
                 took, asked, opened, r.get("pulled", 0), r.get("pushed", 0), left)

    # ---- thread ---------------------------------------------------------
    def _show(self) -> None:
        """O ciclo de rotina em andamento passa a aparecer: a pessoa está esperando por ele."""
        self._quiet = False
        self._error = ""
        self.stateChanged.emit()

    def _spawn(self, kind: str, work, quiet: bool = False, full: bool = True) -> None:
        if self._busy:
            if self._quiet:              # a pessoa pediu algo durante um ciclo de rotina: é o próximo
                self._waiting = (kind, work)
                self._show()
            return
        self._busy = kind
        self._quiet = quiet
        self._progress = ""
        self._changed_data = False
        self._refusals = 0
        if full:
            self._last_try = time.monotonic()
        if not quiet:
            self._error = ""
            self.stateChanged.emit()

        def run():
            err, lost = "", False
            repo = None
            try:
                repo = Repository(self._db_path)
                result = work(repo)
                if isinstance(result, dict) and result.get("errors"):
                    err = "; ".join(result["errors"])
                    self._refusals = len(result["errors"])
            except gcal.Busy:
                err = ""                    # a linha de comando está sincronizando: fica para depois
            except gcal.NotConnected as e:
                err, lost = str(e), True
            except gcal.GoogleError as e:
                err = str(e)
            except Exception as e:          # rede, JSON: não derruba a thread em silêncio
                err = f"Falha inesperada: {e}"
            finally:
                if repo is not None:
                    repo.cx.close()
            self._finished.emit(kind, err, lost)

        threading.Thread(target=run, name=f"google-{kind}", daemon=True).start()

    def _done(self, kind: str, err: str, lost: bool) -> None:
        was_quiet, had = self._quiet, self._error
        self._busy = ""
        self._quiet = False
        self._progress = ""
        if kind == "connect":
            self._cancel = None
        self._error = err
        if lost and self._auth.token():
            # autorização expirada ou revogada: o token não serve mais (conectar de novo)
            self._auth.token_path.unlink(missing_ok=True)
        if err and not (was_quiet and err == had):      # sem internet: uma linha, não uma a cada 20 s
            # as recusas trazem o título da tarefa: no arquivo vai só quantas foram
            log.warning("google: %s", f"{self._refusals} com erro" if self._refusals else err)
            log.debug("google: %s", err)
        if kind == "sync" or not err:            # desistir do login não é falha de sincronização
            self._failing = bool(err)
        if not err:
            if self._repo.g_meta("alarm_muted") is not None:
                gcal.mute_alarm(self._repo, False)      # voltou: se cair de novo, pisca
        if was_quiet and not self._changed_data and err == had:
            self.lastSyncChanged.emit()                  # nada mudou: a folha não é redesenhada
        else:
            self._changed()
        then, self._then = self._then, None
        waiting, self._waiting = self._waiting, None
        if then:
            then()
        elif waiting:
            self._spawn(*waiting)
        else:
            self.externalChanged()       # o que a pessoa escreveu enquanto o ciclo rodava vai já

    def _changed(self) -> None:
        self.reload()
        if self._on_change:
            self._on_change()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
