"""Custom binary serialization protocol (CRDM v1).

Value encoding: 1 tag byte + payload. Integers use zigzag LEB128 varints.
Frame: MAGIC(4) VER(1) TYPE(1) LEN(u32) CRC32(u32) BODY.
"""
import struct
import zlib

MAGIC = b"CRDM"
VERSION = 1
T_NONE, T_FALSE, T_TRUE, T_INT, T_FLOAT, T_STR, T_BYTES, T_LIST, T_DICT = range(9)
MSG_SYNC, MSG_BEACON = 1, 2


class CodecError(ValueError):
    pass


def _put_uvarint(out, n):
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return


def _get_uvarint(buf, pos):
    shift = result = 0
    while True:
        if pos >= len(buf):
            raise CodecError("truncated varint")
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7
        if shift > 140:
            raise CodecError("varint too long")


def _encode(v, out):
    if v is None:
        out.append(T_NONE)
    elif v is True:
        out.append(T_TRUE)
    elif v is False:
        out.append(T_FALSE)
    elif isinstance(v, int):
        out.append(T_INT)
        _put_uvarint(out, v * 2 if v >= 0 else -v * 2 - 1)
    elif isinstance(v, float):
        out.append(T_FLOAT)
        out += struct.pack(">d", v)
    elif isinstance(v, str):
        b = v.encode("utf-8")
        out.append(T_STR)
        _put_uvarint(out, len(b))
        out += b
    elif isinstance(v, (bytes, bytearray)):
        out.append(T_BYTES)
        _put_uvarint(out, len(v))
        out += v
    elif isinstance(v, (list, tuple)):
        out.append(T_LIST)
        _put_uvarint(out, len(v))
        for x in v:
            _encode(x, out)
    elif isinstance(v, dict):
        out.append(T_DICT)
        _put_uvarint(out, len(v))
        for k in sorted(v, key=str):
            _encode(str(k), out)
            _encode(v[k], out)
    else:
        raise CodecError("unsupported type %r" % type(v))


def _decode(buf, pos, depth=0):
    if depth > 64:
        raise CodecError("nesting too deep")
    if pos >= len(buf):
        raise CodecError("truncated value")
    t = buf[pos]
    pos += 1
    if t == T_NONE:
        return None, pos
    if t == T_FALSE:
        return False, pos
    if t == T_TRUE:
        return True, pos
    if t == T_INT:
        z, pos = _get_uvarint(buf, pos)
        return (z >> 1) if not z & 1 else -((z + 1) >> 1), pos
    if t == T_FLOAT:
        if pos + 8 > len(buf):
            raise CodecError("truncated float")
        return struct.unpack(">d", buf[pos:pos + 8])[0], pos + 8
    if t in (T_STR, T_BYTES):
        n, pos = _get_uvarint(buf, pos)
        if pos + n > len(buf):
            raise CodecError("truncated blob")
        raw = bytes(buf[pos:pos + n])
        return (raw.decode("utf-8") if t == T_STR else raw), pos + n
    if t == T_LIST:
        n, pos = _get_uvarint(buf, pos)
        items = []
        for _ in range(n):
            x, pos = _decode(buf, pos, depth + 1)
            items.append(x)
        return items, pos
    if t == T_DICT:
        n, pos = _get_uvarint(buf, pos)
        d = {}
        for _ in range(n):
            k, pos = _decode(buf, pos, depth + 1)
            d[k], pos = _decode(buf, pos, depth + 1)
        return d, pos
    raise CodecError("unknown tag %d" % t)


def dumps(obj):
    out = bytearray()
    _encode(obj, out)
    return bytes(out)


def loads(data):
    obj, pos = _decode(data, 0)
    if pos != len(data):
        raise CodecError("trailing bytes")
    return obj


def pack_frame(mtype, obj):
    body = dumps(obj)
    return MAGIC + bytes([VERSION, mtype]) + struct.pack(">II", len(body), zlib.crc32(body)) + body


def unpack_frame(data):
    if len(data) < 14 or data[:4] != MAGIC:
        raise CodecError("bad magic")
    ver, mtype = data[4], data[5]
    if ver != VERSION:
        raise CodecError("unsupported version %d" % ver)
    n, crc = struct.unpack(">II", data[6:14])
    body = data[14:]
    if len(body) != n or zlib.crc32(body) != crc:
        raise CodecError("corrupt frame")
    return mtype, loads(body)
