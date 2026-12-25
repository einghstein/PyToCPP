"""urllib.parse: addresses taken apart and put together, percent signs, query strings.

Behaves like Python 3.13 for addresses that are strings; only quote() and unquote_to_bytes()
take bytes, too.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, NamedTuple, Optional

uses_relative = ["", "ftp", "http", "gopher", "nntp", "imap", "wais", "file", "https", "shttp", "mms", "prospero",
                 "rtsp", "rtsps", "rtspu", "sftp", "svn", "svn+ssh", "ws", "wss"]
uses_netloc = ["", "ftp", "http", "gopher", "nntp", "telnet", "imap", "wais", "file", "mms", "https", "shttp",
               "snews", "prospero", "rtsp", "rtsps", "rtspu", "rsync", "svn", "svn+ssh", "sftp", "nfs", "git",
               "git+ssh", "ws", "wss", "itms-services"]
uses_params = ["", "ftp", "hdl", "prospero", "http", "imap", "https", "shttp", "rtsp", "rtsps", "rtspu", "sip",
               "sips", "mms", "sftp", "tel"]

_UNRESERVED = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~")
_SCHEME = re.compile(r"([A-Za-z][A-Za-z0-9+.-]*):")
_ASCII_PART = re.compile(r"[\x00-\x7f]+")
_CONTROL_OR_SPACE = "".join([chr(i) for i in range(33)])
_FUTURE_ADDRESS = re.compile(r"v[a-fA-F0-9]+\..+")
_IPV4 = re.compile(r"(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?:\.(?!$)|$)){4}", re.ASCII)
_GROUP = re.compile(r"[0-9a-fA-F]{1,4}")
_HEX = "0123456789abcdefABCDEF"


# ---- percent signs
def quote_from_bytes(bs: Any, safe: str = "/") -> str:
    if not isinstance(bs, (bytes, bytearray)):
        raise TypeError("quote_from_bytes() expected bytes")
    kept = _UNRESERVED | set(safe.encode("ascii", "ignore"))
    return "".join([chr(b) if b in kept else f"%{b:02X}" for b in bytes(bs)])


def quote(string: Any, safe: str = "/", encoding: Optional[str] = None, errors: Optional[str] = None) -> str:
    if isinstance(string, str):
        return quote_from_bytes(string.encode(encoding or "utf-8", errors or "strict"), safe)
    if encoding is not None:
        raise TypeError("quote() doesn't support 'encoding' for bytes")
    if errors is not None:
        raise TypeError("quote() doesn't support 'errors' for bytes")
    return quote_from_bytes(string, safe)


def quote_plus(string: Any, safe: str = "", encoding: Optional[str] = None, errors: Optional[str] = None) -> str:
    return quote(string, safe + " ", encoding, errors).replace(" ", "+")


def unquote_to_bytes(string: Any) -> bytes:
    data = string.encode("utf-8") if isinstance(string, str) else bytes(string)
    first, *parts = data.split(b"%")
    out = bytearray(first)
    for part in parts:
        code = part[:2].decode("latin-1")
        if len(code) == 2 and code[0] in _HEX and code[1] in _HEX:
            out.append(int(code, 16))
            out += part[2:]
        else:
            out += b"%"
            out += part
    return bytes(out)


def unquote(string: str, encoding: Optional[str] = "utf-8", errors: Optional[str] = "replace") -> str:
    if "%" not in string:
        return string
    code, on_error = encoding or "utf-8", errors or "replace"
    return _ASCII_PART.sub(lambda m: unquote_to_bytes(m.group()).decode(code, on_error), string)


def unquote_plus(string: str, encoding: Optional[str] = "utf-8", errors: Optional[str] = "replace") -> str:
    return unquote(string.replace("+", " "), encoding, errors)


# ---- the parts of an address
def _host_and_port(netloc: str) -> tuple[str, Optional[str]]:
    found = netloc.rpartition("@")[2]
    before, bracket, rest = found.partition("[")
    if bracket:
        host, _, behind = rest.partition("]")
        port = behind.partition(":")[2]
    else:
        host, _, port = found.partition(":")
    return host, port or None


def _user(netloc: str) -> tuple[Optional[str], Optional[str]]:
    user, at, _ = netloc.rpartition("@")
    if not at:
        return None, None
    name, colon, password = user.partition(":")
    return name, password if colon else None


def _host(netloc: str) -> Optional[str]:
    name = _host_and_port(netloc)[0]
    if not name:
        return None
    name, percent, zone = name.partition("%")
    return name.lower() + percent + zone


def _port(netloc: str) -> Optional[int]:
    port = _host_and_port(netloc)[1]
    if port is None:
        return None
    if not (port.isdigit() and port.isascii()):
        raise ValueError(f"Port could not be cast to integer value as {port!r}")
    if len(port.lstrip("0")) > 5 or int(port) > 65535:
        raise ValueError("Port out of range 0-65535")
    return int(port)


class SplitResult(NamedTuple):
    scheme: str
    netloc: str
    path: str
    query: str
    fragment: str

    @property
    def username(self) -> Optional[str]:
        return _user(self.netloc)[0]

    @property
    def password(self) -> Optional[str]:
        return _user(self.netloc)[1]

    @property
    def hostname(self) -> Optional[str]:
        return _host(self.netloc)

    @property
    def port(self) -> Optional[int]:
        return _port(self.netloc)

    def geturl(self) -> str:
        return _joined(self.scheme, self.netloc, self.path, self.query, self.fragment)


class ParseResult(NamedTuple):
    scheme: str
    netloc: str
    path: str
    params: str
    query: str
    fragment: str

    @property
    def username(self) -> Optional[str]:
        return _user(self.netloc)[0]

    @property
    def password(self) -> Optional[str]:
        return _user(self.netloc)[1]

    @property
    def hostname(self) -> Optional[str]:
        return _host(self.netloc)

    @property
    def port(self) -> Optional[int]:
        return _port(self.netloc)

    def geturl(self) -> str:
        return urlunparse(self)


class DefragResult(NamedTuple):
    url: str
    fragment: str

    def geturl(self) -> str:
        return f"{self.url}#{self.fragment}" if self.fragment else self.url


def _is_ipv6(text: str) -> bool:
    address, percent, zone = text.partition("%")
    if percent and (not zone or "%" in zone):
        return False
    groups = address.split(":")
    if "." in groups[-1]:
        if not _IPV4.fullmatch(groups[-1]):
            return False
        groups[-1:] = ["0", "0"]
    if len(groups) < 3 or len(groups) > 9 or address.count("::") > 1 or ":::" in address:
        return False
    if "::" not in address:
        return len(groups) == 8 and all([_GROUP.fullmatch(g) is not None for g in groups])
    if groups[0] == "" and groups[1] != "" or groups[-1] == "" and groups[-2] != "":
        return False
    given = [g for g in groups if g]
    return len(given) < 8 and all([_GROUP.fullmatch(g) is not None for g in given])


def _check_brackets(netloc: str) -> None:
    if ("[" in netloc) != ("]" in netloc):
        raise ValueError("Invalid IPv6 URL")
    if "[" not in netloc:
        return
    before, bracket, rest = netloc.rpartition("@")[2].partition("[")
    host, _, port = rest.partition("]") if bracket else before.partition(":")
    if bracket and (before or port and not port.startswith(":")):
        raise ValueError("Invalid IPv6 URL")
    if host.startswith("v"):
        if not _FUTURE_ADDRESS.fullmatch(host):
            raise ValueError("IPvFuture address is invalid")
    elif _IPV4.fullmatch(host):
        raise ValueError("An IPv4 address cannot be in brackets")
    elif not _is_ipv6(host):
        raise ValueError(f"{host!r} does not appear to be an IPv4 or IPv6 address")


def _without_breaks(text: str) -> str:
    return text.replace("\t", "").replace("\r", "").replace("\n", "")


def urlsplit(url: str, scheme: str = "", allow_fragments: bool = True) -> SplitResult:
    rest = _without_breaks(url.lstrip(_CONTROL_OR_SPACE))
    scheme = _without_breaks(scheme.strip(_CONTROL_OR_SPACE))
    netloc = query = fragment = ""
    if found := _SCHEME.match(rest):
        scheme = found[1].lower()
        rest = rest[found.end():]
    if rest.startswith("//"):
        end = min([i for i in (rest.find(c, 2) for c in "/?#") if i >= 0], default=len(rest))
        netloc, rest = rest[2:end], rest[end:]
        _check_brackets(netloc)
    if allow_fragments:
        rest, _, fragment = rest.partition("#")
    path, _, query = rest.partition("?")
    return SplitResult(scheme, netloc, path, query, fragment)


def _joined(scheme: str, netloc: str, path: str, query: str, fragment: str) -> str:
    if netloc:
        path = f"//{netloc}{'/' if path and not path.startswith('/') else ''}{path}"
    elif path.startswith("//") or scheme and scheme in uses_netloc and (not path or path.startswith("/")):
        path = "//" + path
    if scheme:
        path = f"{scheme}:{path}"
    if query:
        path += "?" + query
    if fragment:
        path += "#" + fragment
    return path


def urlunsplit(components: Iterable[str]) -> str:
    scheme, netloc, path, query, fragment = [part or "" for part in components]
    return _joined(scheme, netloc, path, query, fragment)


def urlparse(url: str, scheme: str = "", allow_fragments: bool = True) -> ParseResult:
    found = urlsplit(url, scheme, allow_fragments)
    path, params = found.path, ""
    if found.scheme in uses_params and ";" in path:
        start = path.find(";", max(path.rfind("/"), 0))       # those of the last part only
        if start >= 0:
            path, params = path[:start], path[start + 1:]
    return ParseResult(found.scheme, found.netloc, path, params, found.query, found.fragment)


def urlunparse(components: Iterable[str]) -> str:
    scheme, netloc, path, params, query, fragment = [part or "" for part in components]
    return _joined(scheme, netloc, f"{path};{params}" if params else path, query, fragment)


def urljoin(base: str, url: str, allow_fragments: bool = True) -> str:
    if not base:
        return url
    if not url:
        return base
    old = urlparse(base, "", allow_fragments)
    new = urlparse(url, old.scheme, allow_fragments)
    if new.scheme != old.scheme or new.scheme not in uses_relative:
        return url
    netloc = new.netloc
    if new.scheme in uses_netloc:
        if netloc:
            return urlunparse(new)
        netloc = old.netloc
    if not new.path and not new.params:
        return urlunparse((new.scheme, netloc, old.path, old.params, new.query or old.query, new.fragment))
    if new.path.startswith("/"):
        segments = new.path.split("/")
    else:
        folder = old.path.split("/")
        if folder[-1]:
            folder.pop()
        segments = folder + new.path.split("/")
        segments = [s for i, s in enumerate(segments) if s or i in (0, len(segments) - 1)]
    out: list[str] = []
    for segment in segments:
        if segment == "..":
            if out:
                out.pop()
        elif segment != ".":
            out.append(segment)
    if segments[-1] in (".", ".."):
        out.append("")
    return urlunparse((new.scheme, netloc, "/".join(out) or "/", new.params, new.query, new.fragment))


def urldefrag(url: str) -> DefragResult:
    if "#" not in url:
        return DefragResult(url, "")
    found = urlparse(url)
    return DefragResult(urlunparse((found.scheme, found.netloc, found.path, found.params, found.query, "")),
                        found.fragment)


# ---- query strings
def parse_qsl(qs: str, keep_blank_values: bool = False, strict_parsing: bool = False,
              encoding: Optional[str] = "utf-8", errors: Optional[str] = "replace",
              max_num_fields: Optional[int] = None, separator: str = "&") -> list[tuple[str, str]]:
    if not separator:
        raise ValueError("Separator must be of type string or bytes.")
    if not qs:
        return []
    if max_num_fields is not None and max_num_fields < 1 + qs.count(separator):
        raise ValueError("Max number of fields exceeded")
    out: list[tuple[str, str]] = []
    for pair in qs.split(separator):
        if not pair and not strict_parsing:
            continue
        name, sign, value = pair.partition("=")
        if not sign and strict_parsing:
            raise ValueError(f"bad query field: {pair!r}")
        if value or keep_blank_values:
            out.append((unquote_plus(name, encoding, errors), unquote_plus(value, encoding, errors)))
    return out


def parse_qs(qs: str, keep_blank_values: bool = False, strict_parsing: bool = False,
             encoding: Optional[str] = "utf-8", errors: Optional[str] = "replace",
             max_num_fields: Optional[int] = None, separator: str = "&") -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for name, value in parse_qsl(qs, keep_blank_values, strict_parsing, encoding, errors, max_num_fields, separator):
        out.setdefault(name, []).append(value)
    return out


def urlencode(query: Any, doseq: bool = False, safe: str = "", encoding: Optional[str] = None,
              errors: Optional[str] = None, quote_via: Any = quote_plus) -> str:
    def text(value: Any) -> str:
        if isinstance(value, bytes):
            return quote_via(value, safe)
        return quote_via(str(value), safe, encoding, errors)

    if hasattr(query, "items"):
        pairs = list(query.items())
    else:
        if isinstance(query, str) and query or not hasattr(query, "__len__"):
            raise TypeError("not a valid non-string sequence or mapping object")
        pairs = list(query)
        if pairs and not isinstance(pairs[0], tuple):
            raise TypeError("not a valid non-string sequence or mapping object")
    out: list[str] = []
    for name, value in pairs:
        name = text(name)
        if doseq and not isinstance(value, (str, bytes)) and hasattr(value, "__len__"):
            out += [f"{name}={text(item)}" for item in value]
        else:
            out.append(f"{name}={text(value)}")
    return "&".join(out)
