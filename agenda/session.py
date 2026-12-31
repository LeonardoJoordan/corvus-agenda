"""Em que "ligada" do computador estamos: um texto que é o mesmo enquanto o PC não for desligado
(fechar e abrir a agenda não muda) e outro depois. Serve ao "manter sem sincronia", que vale só
até desligar (gcal.alarm_muted).

Linux: o boot_id do núcleo. Windows: a hora em que a pessoa entrou na sessão. Lá o "desligar" de
fábrica (inicialização rápida) hiberna o núcleo, e o tempo ligado não zera; mas os usuários são
sempre desconectados. Suspender e bloquear a tela não contam como desligar, nos dois."""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def pc_session() -> str:
    """Sem conseguir saber, vale enquanto este processo viver (o aviso volta a cada abertura)."""
    return (_windows_logon() if sys.platform == "win32" else _linux_boot()) or f"app-{os.getpid()}"


def _linux_boot() -> str:
    try:
        return "boot-" + Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    except OSError:
        return ""


def _windows_logon() -> str:
    try:
        import ctypes
        from ctypes import wintypes

        class WTSINFOW(ctypes.Structure):
            _fields_ = [("State", ctypes.c_int), ("SessionId", wintypes.DWORD),
                        ("Traffic", wintypes.DWORD * 6), ("WinStationName", wintypes.WCHAR * 32),
                        ("Domain", wintypes.WCHAR * 17), ("UserName", wintypes.WCHAR * 21),
                        ("ConnectTime", ctypes.c_int64), ("DisconnectTime", ctypes.c_int64),
                        ("LastInputTime", ctypes.c_int64), ("LogonTime", ctypes.c_int64),
                        ("CurrentTime", ctypes.c_int64)]

        wts = ctypes.WinDLL("wtsapi32")
        wts.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int,
                                                    ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD)]
        wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
        buf, size = ctypes.c_void_p(), wintypes.DWORD(0)
        # servidor local (nulo), sessão atual (-1), WTSSessionInfo (24)
        if not wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 24, ctypes.byref(buf), ctypes.byref(size)):
            return ""
        try:
            if size.value < ctypes.sizeof(WTSINFOW):
                return ""
            logon = ctypes.cast(buf, ctypes.POINTER(WTSINFOW)).contents.LogonTime
        finally:
            wts.WTSFreeMemory(buf)
        return f"logon-{logon}" if logon else ""
    except (OSError, AttributeError):
        return ""
