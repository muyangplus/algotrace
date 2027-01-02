"""核对 npm 对算迹安装包的签名。镜像、加速源和官网提供的版本信息都以此判断真伪，做法与算砚相同。

npm 对“包名@版本:摘要”签名（ECDSA P-256），摘要是安装包的 SHA-512。标准库没有这种算法，此处只实现核对，不涉及密钥的保密。
"""
import base64
import hashlib
import re

PACKAGE = "@muyangplus/algotrace"
# https://registry.npmjs.org/-/npm/v1/keys 。npm 更换公钥后，须先用旧公钥能核对的版本加入新公钥，见 docs/releasing.md
KEYS = {"SHA256:DhQ8wR5APBvFHLF/+Tc+AYvPOdTpcIDqOhxsBHRwC7U":
        "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEY6Ya7W++7aUPzvMTrezH6Ycx3c+HOKYCcNGybJZSCJq/fd7Qa8uuAKtdIkUQtQiEKERhAmE5lMMJhP8OkDOa2g=="}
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
    """key 是公钥（SPKI，Base64），sig 是签名（DER，Base64）。"""
    try:
        raw = base64.b64decode(key)[-64:]
        r, s = numbers(base64.b64decode(sig, validate=True))
    except (ValueError, IndexError, TypeError):
        return False
    w, z = pow(s, -1, N), int.from_bytes(hashlib.sha256(text.encode()).digest(), "big")
    at = add(times(z * w % N, G), times(r * w % N, (int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))))
    return bool(at) and at[0] % N == r


def signed(version, integrity, signatures, package=PACKAGE):
    """版本和摘要是否确由 npm 签名。"""
    return isinstance(signatures, list) and any(isinstance(x, dict) and x.get("keyid") in KEYS and isinstance(x.get("sig"), str)
                                               and verify(KEYS[x["keyid"]], f"{package}@{version}:{integrity}", x["sig"]) for x in signatures[:10])


def matches(data, integrity):
    """内容是否与摘要一致。"""
    return bool(re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", integrity or "")) and base64.b64encode(hashlib.sha512(data).digest()).decode() == integrity[7:]
