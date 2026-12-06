# Minimal pure-Python MD5-crypt implementation (Apache $1$ format).
import hashlib

ITOA64 = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

def _to64(value, length):
    out = ""
    while length > 0:
        out += ITOA64[value & 0x3f]
        value >>= 6
        length -= 1
    return out

def md5crypt(password, salt):
    if isinstance(password, str): password = password.encode("utf-8")
    if isinstance(salt, str): salt = salt.encode("utf-8")
    salt = salt.split(b"$")[0][:8]
    magic = b"$1$"
    ctx = hashlib.md5()
    ctx.update(password + magic + salt)
    alt = hashlib.md5(password + salt + password).digest()
    plen = len(password)
    while plen > 0:
        ctx.update(alt[:min(16, plen)])
        plen -= 16
    i = len(password)
    while i:
        if i & 1: ctx.update(b"\x00")
        else: ctx.update(password[:1])
        i >>= 1
    final = ctx.digest()
    for i in range(1000):
        c = hashlib.md5()
        if i & 1: c.update(password)
        else: c.update(final)
        if i % 3: c.update(salt)
        if i % 7: c.update(password)
        if i & 1: c.update(final)
        else: c.update(password)
        final = c.digest()
    rearranged = (
        ((final[0] << 16) | (final[6] << 8) | final[12], 4),
        ((final[1] << 16) | (final[7] << 8) | final[13], 4),
        ((final[2] << 16) | (final[8] << 8) | final[14], 4),
        ((final[3] << 16) | (final[9] << 8) | final[15], 4),
        ((final[4] << 16) | (final[10] << 8) | final[5], 4),
        (final[11], 2),
    )
    encoded = "".join(_to64(v, n) for v, n in rearranged)
    return (magic + salt + b"$" + encoded.encode("ascii")).decode("ascii")
