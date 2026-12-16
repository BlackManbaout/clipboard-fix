# -*- coding: utf-8 -*-
"""
剪贴板一键修复工具（针对 eNSP / VirtualBox 等程序复制图片后污染剪贴板）

原理：
  eNSP 这类 Qt 程序复制图片时，会向剪贴板写入「延迟渲染」(delayed rendering)
  的数据并长时间持有剪贴板所有权。源程序一旦无法渲染，其他程序再粘贴就会失效，
  常见表现：复制文本没反应 / 粘贴出来的还是旧图片，往往只能重启。
  本工具先 OleFlushClipboard 强制完成延迟渲染并释放数据源，再 EmptyClipboard
  清空所有格式，最后写入一段干净文本重建健康状态 —— 全程无需重启。

用法：
  python clipboard_fix.py --once              立即修复一次（默认）
  python clipboard_fix.py --peek               只查看当前剪贴板状态，不做修改
  python clipboard_fix.py --daemon            常驻后台，按 Ctrl+Alt+C 随时修复
  python clipboard_fix.py --once --kill        抢不到剪贴板时，允许结束占用的
                                               eNSP / VirtualBox 进程（默认关闭）
  python clipboard_fix.py --text "占位文本"    自定义修复后写入的占位文本

依赖：仅 Python 标准库 + ctypes，无需 pip 安装任何东西。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import datetime
import os
import sys
import time

# ---------------------------------------------------------------- Win32 绑定
user32 = ctypes.windll.user32
ole32 = ctypes.windll.ole32
kernel32 = ctypes.windll.kernel32

CF_UNICODETEXT = 13
GHND = 0x0042  # GMEM_MOVEABLE | GMEM_ZEROINIT
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_TERMINATE = 0x0001

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
VK_C = 0x43
WM_HOTKEY = 0x0312
HOTKEY_ID = 1

if getattr(sys, "frozen", False):
    # PyInstaller 打包后：以 exe 所在目录作为工作目录，日志/PID 落这里
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(BASE_DIR, "fix.log")
PID_PATH = os.path.join(BASE_DIR, "hotkey.pid")

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardOwner.restype = wintypes.HWND
user32.GetOpenClipboardWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.CountClipboardFormats.restype = wintypes.UINT
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.GetClipboardFormatNameW.argtypes = [wintypes.UINT, wintypes.LPWSTR, ctypes.c_int]
user32.GetClipboardFormatNameW.restype = ctypes.c_int
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.LONG
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.MessageBeep.argtypes = [wintypes.UINT]

ole32.OleInitialize.argtypes = [wintypes.LPVOID]
ole32.OleInitialize.restype = ctypes.c_long  # HRESULT
ole32.OleFlushClipboard.restype = ctypes.c_long  # HRESULT
ole32.OleUninitialize.restype = None

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HANDLE
kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HANDLE]
kernel32.GlobalFree.restype = wintypes.HANDLE


# ---------------------------------------------------------------- 辅助函数
def _succeeded(hr: int) -> bool:
    return (hr & 0xFFFFFFFF) < 0x80000000


def _pid_name(pid: int) -> str:
    """把 PID 转成进程名"""
    if not pid:
        return "(未知)"
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return f"PID {pid}"
    buf = ctypes.create_unicode_buffer(512)
    size = wintypes.DWORD(512)
    ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
    kernel32.CloseHandle(h)
    return os.path.basename(buf.value) if ok else f"PID {pid}"


def clipboard_holder() -> tuple[str, int]:
    """返回 (进程描述, PID)；PID 为 0 表示无明确持有者"""
    hwnd = user32.GetOpenClipboardWindow()
    if hwnd:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return _pid_name(pid.value), pid.value
    owner = user32.GetClipboardOwner()
    if owner:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(owner, ctypes.byref(pid))
        return _pid_name(pid.value), pid.value
    return "No clear owner (possibly an OLE data source)", 0


def release_holder(holder: str, pid: int) -> str:
    """结束占用剪贴板的进程（仅针对 eNSP / VirtualBox 白名单），返回处理说明"""
    if not pid:
        return "No process to release"
    low = holder.lower()
    if not ("ensp" in low or "vbox" in low or "virtualbox" in low):
        return f"{holder} is not eNSP/VBox; left running (to avoid killing other apps)"
    h = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not h:
        return f"Cannot open {holder} (PID {pid}); insufficient rights or protected"
    ok = kernel32.TerminateProcess(h, 0)
    kernel32.CloseHandle(h)
    time.sleep(0.4)
    return f"Terminated holder {holder} (PID {pid})" if ok else f"Failed to terminate {holder}"


def peek_formats() -> list[tuple[int, str]]:
    """枚举当前剪贴板里的格式"""
    result: list[tuple[int, str]] = []
    if not user32.OpenClipboard(None):
        return result
    try:
        fmt = 0
        builtin = {
            1: "CF_TEXT", 2: "CF_BITMAP", 3: "CF_METAFILEPICT", 4: "CF_SYLK",
            5: "CF_DIF", 6: "CF_TIFF", 7: "CF_OEMTEXT", 8: "CF_DIB",
            9: "CF_PALETTE", 10: "CF_PENDATA", 11: "CF_RIFF", 12: "CF_WAVE",
            13: "CF_UNICODETEXT", 14: "CF_ENHMETAFILE", 15: "CF_HDROP",
            16: "CF_LOCALE", 17: "CF_DIBV5",
        }
        while True:
            fmt = user32.EnumClipboardFormats(fmt)
            if not fmt:
                break
            name = builtin.get(fmt, "")
            if not name:
                buf = ctypes.create_unicode_buffer(256)
                if user32.GetClipboardFormatNameW(fmt, buf, 256):
                    name = buf.value
                else:
                    name = f"format#{fmt}"
            result.append((fmt, name))
    finally:
        user32.CloseClipboard()
    return result


def _set_unicode_text(text: str) -> bool:
    data = (text + "\x00").encode("utf-16-le")
    hmem = kernel32.GlobalAlloc(GHND, len(data))
    if not hmem:
        return False
    ptr = kernel32.GlobalLock(hmem)
    if not ptr:
        kernel32.GlobalFree(hmem)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(hmem)
    # 成功后系统接管 hmem 所有权；失败仍由调用方释放
    if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
        kernel32.GlobalFree(hmem)
        return False
    return True


# ---------------------------------------------------------------- 核心修复
def reset_clipboard(placeholder: str = " ", allow_kill: bool = False) -> tuple[bool, str]:
    notes: list[str] = []

    # 1) 强制完成 OLE 延迟渲染，释放 eNSP 等程序留下的数据源
    hr_init = ole32.OleInitialize(None)
    # S_OK(0) 才需要配对 Uninitialize；S_FALSE(1) 表示本线程已初始化，不重复释放
    com_initialized = _succeeded(hr_init) and hr_init == 0
    if _succeeded(hr_init):
        hr = ole32.OleFlushClipboard()
        notes.append("OLE delayed render flushed" if _succeeded(hr) else f"OLE flush returned 0x{hr & 0xFFFFFFFF:08X}")
    else:
        notes.append("COM init skipped")

    # 2) 尝试打开剪贴板，短暂重试等待持有者自行释放
    def try_open(retries: int = 12) -> bool:
        for _ in range(retries):
            if user32.OpenClipboard(None):
                return True
            time.sleep(0.1)
        return False

    opened = try_open()

    # 3) 抢不到：仅在显式 --kill 时结束白名单内的 eNSP/VBox 进程，再重试一次
    if not opened:
        holder, pid = clipboard_holder()
        notes.append(f"Holder detected: {holder}")
        if allow_kill:
            notes.append(release_holder(holder, pid))
            opened = try_open()
        else:
            notes.append("--kill not set; holder left running. Save eNSP work, close it manually, or retry with --kill")

    if com_initialized:
        ole32.OleUninitialize()

    if not opened:
        holder, _ = clipboard_holder()
        return False, "; ".join(notes + [f"Still cannot acquire clipboard ({holder})"])

    # 4) 清空所有格式并写入干净文本，重建健康状态
    try:
        user32.EmptyClipboard()
        ok = _set_unicode_text(placeholder)
        notes.append("Clipboard cleared and reset" if ok else "Cleared, but text write failed")
        return ok, "; ".join(notes)
    finally:
        user32.CloseClipboard()


# ---------------------------------------------------------------- 运行模式
def log(line: str) -> None:
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {line}\n")
    except OSError:
        pass


def run_once(allow_kill: bool, placeholder: str) -> int:
    before = peek_formats()
    holder, _ = clipboard_holder()
    ok, detail = reset_clipboard(placeholder, allow_kill=allow_kill)
    after = peek_formats()
    print("=" * 56)
    print("Clipboard Fix")
    print("=" * 56)
    print(f"Holder before: {holder}")
    print(f"Formats before ({len(before)}): {[n for _, n in before]}")
    print(f"Result: {'OK' if ok else 'FAILED'}")
    print(f"Detail: {detail}")
    print(f"Formats after ({len(after)}): {[n for _, n in after]}")
    print("=" * 56)
    log(f"[once] holder={holder} ok={ok} kill={allow_kill} detail={detail}")
    return 0 if ok else 1


def run_peek() -> int:
    holder, _ = clipboard_holder()
    fmts = peek_formats()
    print("=" * 56)
    print(f"Holder: {holder}")
    print(f"Formats: {len(fmts)}")
    for fmt, name in fmts:
        print(f"  - {name} ({fmt})")
    print("=" * 56)
    return 0


def _notify(ok: bool) -> None:
    """声音反馈，守护模式下用"""
    try:
        import winsound
        winsound.Beep(1100 if ok else 300, 120)
    except Exception:
        user32.MessageBeep(0 if ok else 0x10)


def run_daemon(allow_kill: bool, placeholder: str) -> int:
    if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT, VK_C):
        print("Failed to register hotkey: Ctrl+Alt+C may be in use by another app.")
        log("[daemon] hotkey register failed")
        return 1

    try:
        with open(PID_PATH, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass

    log(f"[daemon] started, hotkey Ctrl+Alt+C, kill={allow_kill}")
    print("Daemon running. Press Ctrl+Alt+C to fix clipboard. Run stop_daemon.bat to quit.")

    # 注意：启动守护时不主动清空剪贴板，仅在用户按热键时修复。

    msg = wintypes.MSG()
    try:
        while True:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                ok, detail = reset_clipboard(placeholder, allow_kill=allow_kill)
                _notify(ok)
                log(f"[hotkey] ok={ok} detail={detail}")
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
    finally:
        user32.UnregisterHotKey(None, HOTKEY_ID)
        try:
            os.remove(PID_PATH)
        except OSError:
            pass
    return 0


def _parse_args(argv: list[str]) -> tuple[str, bool, str]:
    """返回 (模式, allow_kill, placeholder)"""
    mode = "--once"
    allow_kill = "--kill" in argv
    placeholder = " "
    if "--peek" in argv:
        mode = "--peek"
    elif "--daemon" in argv:
        mode = "--daemon"
    for i, a in enumerate(argv):
        if a == "--text" and i + 1 < len(argv):
            placeholder = argv[i + 1]
    return mode, allow_kill, placeholder


if __name__ == "__main__":
    mode, allow_kill, placeholder = _parse_args(sys.argv[1:])
    if mode == "--peek":
        sys.exit(run_peek())
    if mode == "--daemon":
        sys.exit(run_daemon(allow_kill, placeholder))
    sys.exit(run_once(allow_kill, placeholder))
