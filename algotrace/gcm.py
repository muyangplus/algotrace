"""AES-256-GCM，调用系统或 Python 自带的加密库，不自行实现算法，也不需要安装第三方库。

Windows 使用系统的 CNG（bcrypt.dll），其他系统使用 OpenSSL 的 libcrypto。找不到时 READY 为 False，不能保存密码，其他功能不受影响。
密文的格式：12 字节随机数 + 密文 + 16 字节校验值。
"""
import ctypes
import ctypes.util
import os
import sys
from ctypes import POINTER, byref, c_char_p, c_int, c_ubyte, c_ulong, c_ulonglong, c_void_p, c_wchar_p

NONCE, TAG = 12, 16


class Broken(Exception):
    """密钥不对，或密文被改动过。"""


if os.name == "nt":
    class Info(ctypes.Structure):       # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO
        _fields_ = [("size", c_ulong), ("version", c_ulong), ("nonce", c_char_p), ("nonce_size", c_ulong), ("extra", c_char_p), ("extra_size", c_ulong),
                    ("tag", c_void_p), ("tag_size", c_ulong), ("mac", c_void_p), ("mac_size", c_ulong), ("aad_size", c_ulong), ("data_size", c_ulonglong),
                    ("flags", c_ulong)]

    def connect():
        lib, handle = ctypes.WinDLL("bcrypt"), c_void_p()
        crypt = [c_void_p, c_char_p, c_ulong, POINTER(Info), c_void_p, c_ulong, c_void_p, c_ulong, POINTER(c_ulong), c_ulong]
        for name, kinds in (("BCryptOpenAlgorithmProvider", [POINTER(c_void_p), c_wchar_p, c_wchar_p, c_ulong]),
                            ("BCryptSetProperty", [c_void_p, c_wchar_p, c_void_p, c_ulong, c_ulong]),
                            ("BCryptGenerateSymmetricKey", [c_void_p, POINTER(c_void_p), c_void_p, c_ulong, c_char_p, c_ulong, c_ulong]),
                            ("BCryptDestroyKey", [c_void_p]), ("BCryptEncrypt", crypt), ("BCryptDecrypt", crypt)):
            f = getattr(lib, name)
            f.argtypes, f.restype = kinds, c_ulong
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        if lib.BCryptOpenAlgorithmProvider(byref(handle), "AES", None, 0) or lib.BCryptSetProperty(handle, "ChainingMode", mode, ctypes.sizeof(mode), 0):
            raise OSError("bcrypt")
        return lib, handle

    def run(key, nonce, data, extra, tag=None):
        lib, algorithm = LIB
        mac, out = ctypes.create_string_buffer(tag or b"", TAG), ctypes.create_string_buffer(max(1, len(data)))
        info = Info(ctypes.sizeof(Info), 1, nonce, len(nonce), extra, len(extra), ctypes.cast(mac, c_void_p), TAG)
        handle, size = c_void_p(), c_ulong()
        if lib.BCryptGenerateSymmetricKey(algorithm, byref(handle), None, 0, key, len(key), 0):
            raise OSError("bcrypt")
        try:
            f = lib.BCryptDecrypt if tag else lib.BCryptEncrypt
            if f(handle, data, len(data), byref(info), None, 0, out, len(data), byref(size), 0) or size.value != len(data):
                raise Broken
        finally:
            lib.BCryptDestroyKey(handle)
        return out.raw[:len(data)], mac.raw
else:
    def connect():
        import _ssl
        # Python 自己用的那份优先。macOS 不允许直接加载系统的 libcrypto，强行加载会使程序中止，所以不去找
        names = [getattr(_ssl, "__file__", None), None if sys.platform == "darwin" else ctypes.util.find_library("crypto")]
        for name in filter(None, names):
            try:
                lib = ctypes.CDLL(name)
                for f, result, kinds in (
                        ("EVP_CIPHER_CTX_new", c_void_p, []), ("EVP_CIPHER_CTX_free", None, [c_void_p]), ("EVP_aes_256_gcm", c_void_p, []),
                        ("EVP_CIPHER_CTX_ctrl", c_int, [c_void_p, c_int, c_int, c_void_p]),
                        ("EVP_CipherInit_ex", c_int, [c_void_p, c_void_p, c_void_p, c_char_p, c_char_p, c_int]),
                        ("EVP_CipherUpdate", c_int, [c_void_p, c_void_p, POINTER(c_int), c_char_p, c_int]),
                        ("EVP_CipherFinal_ex", c_int, [c_void_p, c_void_p, POINTER(c_int)])):
                    getattr(lib, f).restype, getattr(lib, f).argtypes = result, kinds
                return lib
            except (OSError, AttributeError):
                continue
        raise OSError("libcrypto")

    def run(key, nonce, data, extra, tag=None):
        lib, size = LIB, c_int()
        out, mac = ctypes.create_string_buffer(len(data) + TAG), ctypes.create_string_buffer(tag or b"", TAG)
        context = lib.EVP_CIPHER_CTX_new()
        if not context:
            raise OSError("libcrypto")
        try:
            # 随机数为 12 字节，是 GCM 的默认长度，不需要另外设置；0x10、0x11 是取得和设置校验值
            ok = lib.EVP_CipherInit_ex(context, lib.EVP_aes_256_gcm(), None, key, nonce, 0 if tag else 1) == 1
            ok = ok and (not extra or lib.EVP_CipherUpdate(context, None, byref(size), extra, len(extra)) == 1)
            ok = ok and lib.EVP_CipherUpdate(context, out, byref(size), data, len(data)) == 1 and size.value == len(data)
            ok = ok and (not tag or lib.EVP_CIPHER_CTX_ctrl(context, 0x11, TAG, mac) == 1)
            ok = ok and lib.EVP_CipherFinal_ex(context, (c_ubyte * TAG)(), byref(size)) == 1
            ok = ok and (bool(tag) or lib.EVP_CIPHER_CTX_ctrl(context, 0x10, TAG, mac) == 1)
            if not ok:
                raise Broken
        finally:
            lib.EVP_CIPHER_CTX_free(context)
        return out.raw[:len(data)], mac.raw

try:
    LIB = connect()
    READY = True
except (OSError, AttributeError, ImportError):
    LIB, READY = None, False


def seal(key, data, extra):
    """extra 不加密，但解密时必须相同。"""
    nonce = os.urandom(NONCE)
    out, tag = run(key, nonce, data, extra)
    return nonce + out + tag


def unseal(key, blob, extra):
    if len(blob) < NONCE + TAG:
        raise Broken
    return run(key, blob[:NONCE], blob[NONCE:-TAG], extra, blob[-TAG:])[0]
