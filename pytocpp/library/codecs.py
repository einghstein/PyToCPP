"""codecs: encode() and decode() with the text encodings of str and bytes, rot13, hex and base64; BOMs; lookup().

There are no stream readers and writers, and new encodings cannot be registered: use open(name, encoding=...)."""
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
}


class CodecInfo:
    def __init__(self, name: str) -> None:
        self.name = name

    def encode(self, input: Any, errors: str = "strict") -> tuple[Any, int]:
        return encode(input, self.name, errors), len(input)

    def decode(self, input: Any, errors: str = "strict") -> tuple[Any, int]:
        return decode(input, self.name, errors), len(input)


def _key(encoding: str) -> str:
    return encoding.lower().replace("-", "_").replace(" ", "_")


def lookup(encoding: str) -> CodecInfo:
    name = _NAMES.get(_key(encoding))
    if name is None:
        raise LookupError(f"unknown encoding: {encoding}")
    return CodecInfo(name)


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
    return _needs_bytes(obj).decode(encoding, errors)
