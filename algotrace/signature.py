"""核对更新包的签名。官网、GitHub 和加速源提供的版本信息都以此判断真伪。

发版流程用私钥对“algotrace 版本 摘要”签名（ECDSA P-256，SHA-256），摘要是更新包的 SHA-512，见 docs/releasing.md。
私钥由仓库所有者保管。标准库没有这种算法，此处只实现核对，不涉及密钥的保密。
"""
import base64
import hashlib
import re

# 公钥，即 ssh-keygen 生成的 .pub 文件中间的一段。更换密钥时先加入新公钥并发版，再停用旧密钥
KEYS = ["AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBGCXNqVbRWcOODEE031PEPOgcFGF2P9nXt4hlDqSsP99cBxmkmyG3xtNfyZrTLjcNegCv4eAQ3c/pU7biqOFKjc="]
P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296, 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def add(a, b):
    if not a or not b:
        return a or b
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        k = 3 * (a[0] * a[0] - 1) * pow(2 * a[1], -1, P)
    else:
        k = (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
    x = (k * k - a[0] - b[0]) % P
    return x, (k * (a[0] - x) - a[1]) % P


def times(k, point):
    out = None
    while k:
        if k & 1:
            out = add(out, point)
        point, k = add(point, point), k >> 1
    return out


def numbers(sig):
    """DER 格式的签名 -> (r, s)"""
    out, rest = [], sig[2:]
    if len(sig) < 8 or sig[0] != 0x30 or sig[1] != len(rest):
        raise ValueError
    while rest:
        size = rest[1]
        if rest[0] != 2 or not 0 < size <= 33 or len(rest) < 2 + size:
            raise ValueError
        out.append(int.from_bytes(rest[2:2 + size], "big"))
        rest = rest[2 + size:]
    r, s = out
    if not (0 < r < N and 0 < s < N):
        raise ValueError
    return r, s


def verify(key, text, sig):
    """key 是公钥（Base64，末尾 64 字节为坐标），sig 是签名（DER，Base64）。"""
    try:
        raw = base64.b64decode(key)[-64:]
        r, s = numbers(base64.b64decode(sig, validate=True))
    except (ValueError, IndexError, TypeError):
        return False
    w, z = pow(s, -1, N), int.from_bytes(hashlib.sha256(text.encode()).digest(), "big")
    at = add(times(z * w % N, G), times(r * w % N, (int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))))
    return bool(at) and at[0] % N == r


def message(version, integrity):
    return f"algotrace {version} {integrity}"


def signed(version, integrity, sig):
    """版本和摘要是否确由算迹的密钥签名。"""
    return isinstance(sig, str) and any(verify(key, message(version, integrity), sig) for key in KEYS)


def matches(data, integrity):
    """内容是否与摘要一致。"""
    return bool(re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity or "")) and base64.b64encode(hashlib.sha512(data).digest()).decode() == integrity[7:]
