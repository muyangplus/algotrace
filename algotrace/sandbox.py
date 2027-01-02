"""限时、限内存地运行一个本机程序。

能限制：时间、内存、输出大小、不能再开子进程、只拿到最少的环境变量，超限就结束。
不能限制：联网和读写文件。所以运行前先用 risky() 查一遍代码，有这类调用就不运行。
它挡得住无意的和明显的，挡不住存心绕过的；来历不明的代码不要用这里运行。
"""
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections import namedtuple

WINDOWS = sys.platform == "win32"
Result = namedtuple("Result", "status out ms")      # status: OK TLE MLE RE OLE SE
NEAR = 0.9                                          # 仅用于 Windows：崩溃时内存峰值达到限制的这一比例，视为内存不足
NO_MEMORY = {0xC0000017, 0xC000012D}                # Windows：内存不足、提交内存超过上限
NOT_STARTED = {0xC0000135, 0xC0000142}              # Windows：找不到 DLL、DLL 初始化失败
OUTPUT = 64 << 20                                   # 输出上限，与共用约定相同

RISKY = [
    (r"\b(?:system|_?popen|_?w?exec[lv]p?e?|_?spawn[lv]p?e?|fork|vfork|WinExec|ShellExecute\w*|CreateProcess\w*|LoadLibrary\w*|dlopen|syscall)\s*\(", "启动其他程序"),
    (r"#\s*include\s*<(?:windows|winsock2?|ws2tcpip|wininet|sys/socket|netinet/\w+|arpa/inet|netdb|dlfcn|sys/ptrace)\.h>", "联网或调用系统接口"),
    (r"\b(?:__?asm__?|asm)\b", "内嵌汇编"),
    (r"\b(?:fopen|_?w?fopen_s|freopen(?:_s)?|creat|ifstream|ofstream|fstream|basic_\w*fstream)\b|#\s*include\s*<(?:filesystem|experimental/filesystem|fcntl\.h)>", "读写文件"),
    (r"#\s*include\s*[^<\s]*\"|#\s*include\s*<\s*(?:/|\.|[A-Za-z]:)", "包含本机文件"),
]


def risky(code):
    """返回代码里不该在本机运行的用法，空列表表示可以运行。"""
    code = re.sub(r"\\\n", "", code)
    return [why for pattern, why in RISKY if re.search(pattern, code)]


def _environment():
    keep = ("SYSTEMROOT", "WINDIR") if WINDOWS else ()
    return {k: os.environ[k] for k in keep if k in os.environ}


if WINDOWS:
    import ctypes
    from ctypes import wintypes as w

    class _Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

    class _Extended(ctypes.Structure):
        _fields_ = [("Basic", _Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    _k = ctypes.WinDLL("kernel32", use_last_error=True)
    _k.CreateJobObjectW.restype = w.HANDLE
    _k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    _k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    _k.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
    _k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    _k.CloseHandle.argtypes = [w.HANDLE]
    _resume = ctypes.WinDLL("ntdll").NtResumeProcess
    _resume.argtypes = [w.HANDLE]

    def _job(mb):
        job = _k.CreateJobObjectW(None, None)
        info = _Extended()
        # 内存、进程数为 1、出错不弹窗、句柄关闭即结束
        info.Basic.LimitFlags = 0x100 | 0x8 | 0x400 | 0x2000
        info.Basic.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = mb << 20
        ui = w.DWORD(0xFF)
        if not (job and _k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
                and _k.SetInformationJobObject(job, 4, ctypes.byref(ui), ctypes.sizeof(ui))):
            raise OSError(ctypes.get_last_error(), "无法限制内存，已停止运行")
        return job

    def _start(argv, stdin, cwd, mb, seconds):
        job = _job(mb)
        p = None
        try:
            # 先挂起，放进受限的作业里再开始运行
            p = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                                 env=_environment(), creationflags=0x4 | 0x08000000)
            if not _k.AssignProcessToJobObject(job, int(p._handle)):
                raise OSError(ctypes.get_last_error(), "无法限制内存，已停止运行")
            _resume(int(p._handle))
        except BaseException:
            if p:
                p.kill()
            _k.CloseHandle(job)
            raise
        return p, job

    def _finish(job, mb):
        info = _Extended()
        _k.QueryInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info), None)
        _k.CloseHandle(job)
        return info.PeakProcessMemoryUsed >= (mb << 20) * NEAR
else:
    import resource

    def _start(argv, stdin, cwd, mb, seconds):
        def limit():
            resource.setrlimit(resource.RLIMIT_AS, (mb << 20,) * 2)
            resource.setrlimit(resource.RLIMIT_STACK, (min(mb, 256) << 20,) * 2)
            resource.setrlimit(resource.RLIMIT_CPU, (int(seconds) + 2,) * 2)
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        return subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd,
                                env=_environment(), preexec_fn=limit), None

    def _finish(job, mb):
        # 申请失败的内存不计入峰值，用量接近限制后也可能因其他错误崩溃，所以不按峰值推断
        return False


def _verdict(code, near, err=b""):
    """按退出码判定。near：内存峰值是否接近限制；err：错误输出的末尾。程序自行返回非零时不算内存不足。"""
    if code == 0:
        return "OK"
    if WINDOWS:
        code &= 0xFFFFFFFF
        if code in NOT_STARTED:
            return "SE"
        crashed = code >= 0x80000000 or code == 3       # 3 是 abort
    else:
        crashed = code < 0
    return "MLE" if WINDOWS and code in NO_MEMORY or crashed and (near or b"std::bad_alloc" in err) else "RE"


def run(argv, text="", seconds=2.0, mb=256, cwd=None):
    """运行 argv，text 作为标准输入。"""
    with tempfile.TemporaryFile() as f:
        f.write(text.encode() if isinstance(text, str) else text)
        f.seek(0)
        begin = time.perf_counter()
        p, job = _start([str(a) for a in argv], f, cwd, mb, seconds)
        out, err, over = bytearray(), bytearray(), []

        def read():
            while True:
                part = p.stdout.read1(65536)
                if not part:
                    return
                out.extend(part)
                if len(out) > OUTPUT:
                    over.append(1)
                    p.kill()
                    del out[1 << 20:]       # 只用于显示，不必全部保留
                    return

        def read_errors():
            while True:
                part = p.stderr.read1(65536)
                if not part:
                    return
                err.extend(part)
                del err[:-4096]

        readers = [threading.Thread(target=f, daemon=True) for f in (read, read_errors)]
        for t in readers:
            t.start()
        late = False
        try:
            p.wait(seconds)
        except subprocess.TimeoutExpired:
            late = True
            p.kill()
            p.wait()
        ms = round((time.perf_counter() - begin) * 1000)
        for t in readers:
            t.join(5)
        p.stdout.close()
        p.stderr.close()
        near = _finish(job, mb)
    status = "OLE" if over else "TLE" if late else _verdict(p.returncode, near, err)
    return Result(status, out.decode("utf-8", "replace"), ms)
