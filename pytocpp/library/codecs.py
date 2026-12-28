"""codecs: encode() and decode() with the text encodings of str and bytes, rot13, hex and base64; BOMs; lookup().

Encodings of your own can be built from Codec, charmap_encode and CodecInfo, but not registered.  Stream readers
and writers are only there as base classes: use open(name, encoding=...)."""
import binascii
from typing import Any

BOM_UTF8 = b"\xef\xbb\xbf"
BOM_UTF16_LE = BOM_LE = b"\xff\xfe"
BOM_UTF16_BE = BOM_BE = b"\xfe\xff"
BOM_UTF32_LE = b"\xff\xfe\x00\x00"
BOM_UTF32_BE = b"\x00\x00\xfe\xff"
BOM_UTF16 = BOM = BOM_UTF16_LE
BOM_UTF32 = BOM_UTF32_LE

_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_ROT13 = str.maketrans(_LETTERS, "NOPQRSTUVWXYZABCDEFGHIJKLMnopqrstuvwxyzabcdefghijklm")
_NAMES = {
    "utf_8": "utf-8", "utf8": "utf-8", "u8": "utf-8", "utf": "utf-8", "cp65001": "utf-8", "utf_8_sig": "utf-8-sig",
    "ascii": "ascii", "us_ascii": "ascii", "646": "ascii",
    "latin_1": "iso8859-1", "latin1": "iso8859-1", "latin": "iso8859-1", "l1": "iso8859-1", "iso8859_1": "iso8859-1",
    "iso_8859_1": "iso8859-1", "8859": "iso8859-1", "cp819": "iso8859-1",
    "utf_16": "utf-16", "utf16": "utf-16", "u16": "utf-16", "utf_16_le": "utf-16-le", "utf_16le": "utf-16-le",
    "utf_16_be": "utf-16-be", "utf_16be": "utf-16-be",
    "utf_32": "utf-32", "utf32": "utf-32", "u32": "utf-32", "utf_32_le": "utf-32-le", "utf_32le": "utf-32-le",
    "utf_32_be": "utf-32-be", "utf_32be": "utf-32-be", "punycode": "punycode",
    "rot13": "rot-13", "rot_13": "rot-13", "hex": "hex", "hex_codec": "hex", "base64": "base64", "base_64": "base64",
    "base64_codec": "base64",
    "cp1252": "cp1252", "windows_1252": "cp1252", "1252": "cp1252",
    "unicode_escape": "unicode-escape", "unicodeescape": "unicode-escape",
}


class CodecInfo:
    def __init__(self, encode: Any = None, decode: Any = None, streamreader: Any = None, streamwriter: Any = None,
                 incrementalencoder: Any = None, incrementaldecoder: Any = None, name: Any = None) -> None:
        self.name = name
        self._encode = encode
        self._decode = decode
        self.streamreader = streamreader
        self.streamwriter = streamwriter
        self.incrementalencoder = incrementalencoder
        self.incrementaldecoder = incrementaldecoder

    def encode(self, input: Any, errors: str = "strict") -> Any:
        if self._encode is not None:
            return self._encode(input, errors)
        return encode(input, self.name, errors), len(input)

    def decode(self, input: Any, errors: str = "strict") -> Any:
        if self._decode is not None:
            return self._decode(input, errors)
        return decode(input, self.name, errors), len(input)


class Codec:
    """A base class: a program's own encoding overrides both methods."""

    def encode(self, input: Any, errors: str = "strict") -> Any:
        raise NotImplementedError

    def decode(self, input: Any, errors: str = "strict") -> Any:
        raise NotImplementedError


class IncrementalEncoder:
    def __init__(self, errors: str = "strict") -> None:
        self.errors = errors
        self.buffer: Any = ""

    def encode(self, input: Any, final: bool = False) -> Any:
        raise NotImplementedError

    def reset(self) -> None:
        pass


class IncrementalDecoder:
    def __init__(self, errors: str = "strict") -> None:
        self.errors = errors

    def decode(self, input: Any, final: bool = False) -> Any:
        raise NotImplementedError

    def reset(self) -> None:
        pass


class StreamWriter:
    def __init__(self, stream: Any, errors: str = "strict") -> None:
        raise NotImplementedError("codecs.StreamWriter is not supported by PyToCPP")


class StreamReader:
    def __init__(self, stream: Any, errors: str = "strict") -> None:
        raise NotImplementedError("codecs.StreamReader is not supported by PyToCPP")


def charmap_build(map: str) -> dict[int, int]:
    return {ord(c): i for i, c in enumerate(map) if c != "\ufffe"}


def charmap_encode(input: str, errors: str = "strict", mapping: Any = None) -> tuple[bytes, int]:
    out = bytearray()
    for i, c in enumerate(input):
        code = mapping.get(ord(c))
        if code is not None:
            out.append(code)
        elif errors == "strict":
            stop = i + 1
            while stop < len(input) and mapping.get(ord(input[stop])) is None:
                stop += 1
            raise UnicodeEncodeError("charmap", input, i, stop, "character maps to <undefined>")
        elif errors == "replace":
            out.append(mapping[63])
        elif errors != "ignore":
            raise LookupError(f"errors={errors!r} is not supported by PyToCPP for this encoding")
    return bytes(out), len(input)


def charmap_decode(input: Any, errors: str = "strict", mapping: str = "") -> tuple[str, int]:
    data = bytes(input)
    out = []
    for i, byte in enumerate(data):
        c = mapping[byte] if byte < len(mapping) else "\ufffe"
        if c != "\ufffe":
            out.append(c)
        elif errors == "strict":
            raise UnicodeDecodeError("charmap", data, i, i + 1, "character maps to <undefined>")
        elif errors == "replace":
            out.append("\ufffd")
        elif errors != "ignore":
            raise LookupError(f"errors={errors!r} is not supported by PyToCPP for this encoding")
    return "".join(out), len(data)


_ESCAPES = {"\\": "\\", "'": "'", '"': '"', "a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v",
            "\n": ""}
_HEX = {"x": 2, "u": 4, "U": 8}


def _unescape(data: bytes) -> str:
    """The escapes of string literals, the other bytes as Latin-1."""
    text = data.decode("latin-1")
    out = []
    i, n = 0, len(text)
    while i < n:
        start = i
        c = text[i]
        i += 1
        if c != "\\":
            out.append(c)
            continue
        if i == n:
            raise UnicodeDecodeError("unicodeescape", data, start, n, "\\ at end of string")
        c = text[i]
        i += 1
        if c in _ESCAPES:
            out.append(_ESCAPES[c])
        elif c in "01234567":
            code = int(c)
            while i < n and i < start + 4 and text[i] in "01234567":
                code = code * 8 + int(text[i])
                i += 1
            out.append(chr(code))
        elif c in _HEX:
            size = _HEX[c]
            end = i
            while end < n and end < i + size and text[end] in "0123456789abcdefABCDEF":
                end += 1
            if end < i + size:
                raise UnicodeDecodeError("unicodeescape", data, start, end, f"truncated \\{c}{'X' * size} escape")
            code = int(text[i:end], 16)
            if code > 0x10FFFF:
                raise UnicodeDecodeError("unicodeescape", data, start, end, "illegal Unicode character")
            out.append(chr(code))
            i = end
        elif c == "N":
            raise NotImplementedError("\\N{...} in unicode-escape is not supported by PyToCPP")
        else:
            out.append("\\" + c)
    return "".join(out)


def _key(encoding: str) -> str:
    return encoding.lower().replace("-", "_").replace(" ", "_")


def lookup(encoding: str) -> CodecInfo:
    name = _NAMES.get(_key(encoding))
    if name is None:
        raise LookupError(f"unknown encoding: {encoding}")
    return CodecInfo(name=name)


def _needs_bytes(obj: Any) -> bytes:
    if isinstance(obj, bytes):
        return obj
    if isinstance(obj, bytearray):
        return bytes(obj)
    raise TypeError(f"a bytes-like object is required, not '{type(obj).__name__}'")


def encode(obj: Any, encoding: str = "utf-8", errors: str = "strict") -> Any:
    match _NAMES.get(_key(encoding), ""):
        case "rot-13":
            if not isinstance(obj, str):
                raise TypeError(f"descriptor 'translate' for 'str' objects doesn't apply to a '{type(obj).__name__}' object")
            return obj.translate(_ROT13)
        case "hex":
            return binascii.hexlify(_needs_bytes(obj))
        case "base64":
            data = _needs_bytes(obj)
            return b"".join([binascii.b2a_base64(data[i:i + 57]) for i in range(0, len(data), 57)])
        case "unicode-escape":
            raise LookupError("encoding with unicode-escape is not supported by PyToCPP")
    if not isinstance(obj, str):
        raise TypeError(f"{encoding.lower().replace('-', '_')}_encode() argument 1 must be str, not {type(obj).__name__}")
    return obj.encode(encoding, errors)


def decode(obj: Any, encoding: str = "utf-8", errors: str = "strict") -> Any:
    match _NAMES.get(_key(encoding), ""):
        case "rot-13":
            if not isinstance(obj, str):
                raise TypeError(f"descriptor 'translate' for 'str' objects doesn't apply to a '{type(obj).__name__}' object")
            return obj.translate(_ROT13)
        case "hex":
            return binascii.unhexlify(obj)
        case "base64":
            return binascii.a2b_base64(obj)
        case "unicode-escape":
            if errors != "strict":
                raise LookupError("unicode-escape with errors= is not supported by PyToCPP")
            return _unescape(obj.encode() if isinstance(obj, str) else _needs_bytes(obj))
    return _needs_bytes(obj).decode(encoding, errors)
