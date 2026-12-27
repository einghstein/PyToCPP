"""xml.etree.ElementTree: XML as a tree of elements.

Not here: iterparse(), XMLPullParser, XMLParser and TreeBuilder of your own, canonicalize(), QName, the
methods "html" and "text", entities that contain markup, the tag of a comment, and slices of an element
(`list(e)[1:]` works).
"""
from __future__ import annotations

import sys
from typing import Any, Iterator, Optional

_SYNTAX, _NO_ELEMENT, _INVALID, _UNCLOSED, _MISMATCH, _DUPLICATE, _JUNK = 2, 3, 4, 5, 7, 8, 9
_ENTITY, _BAD_CHARACTER, _DECLARATION, _CDATA, _PREFIX, _BAD_DECLARATION = 11, 14, 17, 20, 27, 30
_MESSAGES = {
    _SYNTAX: "syntax error", _NO_ELEMENT: "no element found", _INVALID: "not well-formed (invalid token)", _UNCLOSED: "unclosed token",
    _MISMATCH: "mismatched tag", _DUPLICATE: "duplicate attribute", _JUNK: "junk after document element",
    _ENTITY: "undefined entity", _BAD_CHARACTER: "reference to invalid character number",
    _BAD_DECLARATION: "XML declaration not well-formed",
    _DECLARATION: "XML or text declaration not at start of entity", _CDATA: "unclosed CDATA section",
    _PREFIX: "unbound prefix",
}
_XML = "http://www.w3.org/XML/1998/namespace"
_prefixes: dict[str, str] = {
    _XML: "xml", "http://www.w3.org/1999/xhtml": "html", "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf",
    "http://schemas.xmlsoap.org/wsdl/": "wsdl", "http://www.w3.org/2001/XMLSchema": "xs",
    "http://www.w3.org/2001/XMLSchema-instance": "xsi", "http://purl.org/dc/elements/1.1/": "dc",
}


class ParseError(SyntaxError):
    def __init__(self, message: str, code: int = 0, line: int = 0, column: int = 0) -> None:
        super().__init__(message)
        self.code = code
        self.position = (line, column)


class Element:
    def __init__(self, tag: str, attrib: dict[str, str] = {}, **extra: str) -> None:
        self._tag = tag
        self.attrib: dict[str, str] = {**attrib, **extra}
        self.text: Optional[str] = None
        self.tail: Optional[str] = None
        self._children: list[Element] = []
        self._kind = ""                                       # "comment" or "pi"; _tag is empty then

    @property
    def tag(self) -> str:
        if self._kind:                                        # a str here, but Python has the function Comment
            raise NotImplementedError("the tag of a comment or processing instruction is not supported")
        return self._tag

    @tag.setter
    def tag(self, tag: str) -> None:
        self._tag, self._kind = tag, ""

    def __repr__(self) -> str:
        shown = repr(self._tag) if not self._kind else "<function Comment>" if self._kind == "comment" else "<function PI>"
        return f"<Element {shown} at {id(self):#x}>"

    def __len__(self) -> int:
        return len(self._children)

    def __getitem__(self, index: int) -> Element:
        try:
            return self._children[index]
        except IndexError:
            raise IndexError("child index out of range") from None

    def __setitem__(self, index: int, element: Element) -> None:
        if not -len(self._children) <= index < len(self._children):
            raise IndexError("child assignment index out of range")
        self._children[index] = element

    def __delitem__(self, index: int) -> None:
        if not -len(self._children) <= index < len(self._children):
            raise IndexError("child assignment index out of range")
        del self._children[index]

    def __iter__(self) -> Iterator[Element]:
        i = 0
        while i < len(self._children):
            yield self._children[i]
            i += 1

    def makeelement(self, tag: str, attrib: dict[str, str]) -> Element:
        return Element(tag, attrib)

    def append(self, subelement: Element) -> None:
        self._children.append(subelement)

    def extend(self, elements: Any) -> None:
        for element in elements:
            self._children.append(element)

    def insert(self, index: int, subelement: Element) -> None:
        self._children.insert(index, subelement)

    def remove(self, subelement: Element) -> None:
        for i, child in enumerate(self._children):
            if child is subelement:
                del self._children[i]
                return
        raise ValueError("list.remove(x): x not in list")

    def clear(self) -> None:
        self.attrib.clear()
        self._children = []
        self.text = self.tail = None

    def get(self, key: str, default: Any = None) -> Any:
        return self.attrib[key] if key in self.attrib else default

    def set(self, key: str, value: str) -> None:
        self.attrib[key] = value

    def keys(self) -> list[str]:
        return list(self.attrib)

    def items(self) -> list[tuple[str, str]]:
        return list(self.attrib.items())

    def iter(self, tag: Optional[str] = None) -> Iterator[Element]:
        wanted = None if tag == "*" else tag
        waiting = [self]
        while waiting:
            element = waiting.pop()
            if wanted is None or not element._kind and element._tag == wanted:
                yield element
            waiting.extend(reversed(element._children))

    def itertext(self) -> Iterator[str]:
        if self._kind:
            return
        if self.text:
            yield self.text
        for child in self._children:
            yield from child.itertext()
            if child.tail:
                yield child.tail

    def find(self, path: str, namespaces: Any = None) -> Optional[Element]:
        for found in _select(self, path, namespaces):
            return found
        return None

    def findtext(self, path: str, default: Any = None, namespaces: Any = None) -> Any:
        found = self.find(path, namespaces)
        return default if found is None else found.text or ""

    def findall(self, path: str, namespaces: Any = None) -> list[Element]:
        return _select(self, path, namespaces)

    def iterfind(self, path: str, namespaces: Any = None) -> Iterator[Element]:
        return iter(_select(self, path, namespaces))


def SubElement(parent: Element, tag: str, attrib: dict[str, str] = {}, **extra: str) -> Element:
    element = Element(tag, attrib, **extra)
    parent.append(element)
    return element


def Comment(text: Optional[str] = None) -> Element:
    element = Element("")
    element._kind = "comment"
    element.text = text
    return element


def ProcessingInstruction(target: str, text: Optional[str] = None) -> Element:
    element = Element("")
    element._kind = "pi"
    element.text = f"{target} {text}" if text else target
    return element


PI = ProcessingInstruction


def iselement(element: Any) -> bool:
    return isinstance(element, Element)


# -- paths ------------------------------------------------------------------
class _Step:
    def __init__(self, kind: str, tag: str = "", key: str = "", value: str = "", number: int = 0, equal: bool = True) -> None:
        self.kind = kind                                      # child, self, below, parent, @, @=, child=, place
        self.tag = tag
        self.key = key
        self.value = value
        self.number = number
        self.equal = equal


def _matches(tag: str, wanted: str) -> bool:
    if wanted in ("*", "{*}*"):
        return True
    if wanted.startswith("{*}"):
        return tag == wanted[3:] or tag.startswith("{") and tag.endswith("}" + wanted[3:])
    if wanted.startswith("{}"):
        return not tag.startswith("{") if wanted == "{}*" else tag == wanted[2:]
    if wanted.endswith("}*"):
        return tag.startswith(wanted[:-1])
    return tag == wanted


def _path_tokens(path: str, namespaces: Any) -> list[tuple[str, str]]:
    """('', name), ("'", text) or (sign, '')"""
    names: dict[str, str] = {} if namespaces is None else {k or "": v for k, v in namespaces.items()}
    tokens: list[tuple[str, str]] = []
    i = 0
    in_predicate = False
    while i < len(path):
        c = path[i]
        if c in "'\"":
            end = path.find(c, i + 1)
            if end < 0:
                raise SyntaxError("invalid predicate")
            tokens.append(("'", path[i + 1:end]))
            i = end + 1
        elif path[i:i + 2] in ("//", "..", "()", "!="):
            tokens.append((path[i:i + 2], ""))
            i += 2
        elif c in "/.*:[]()@=":
            tokens.append((c, ""))
            in_predicate = c == "[" or in_predicate and c != "]"
            i += 1
        elif c.isspace():
            while i < len(path) and path[i].isspace():
                i += 1
            tokens.append((" ", ""))
        else:
            start = i
            if c == "{" and "}" in path[i:]:
                i = path.index("}", i) + 1
                if path[i:i + 1] == "*":
                    i += 1
            while i < len(path) and path[i] not in "/[]()@!=" and not path[i].isspace():
                i += 1
            name = path[start:i]
            attribute = bool(tokens) and tokens[-1][0] == "@"
            if not name.startswith("{"):
                prefix, colon, local = name.partition(":")
                if colon:
                    if prefix not in names:
                        raise SyntaxError(f"prefix {prefix!r} not found in prefix map")
                    name = f"{{{names[prefix]}}}{local}"
                elif names.get("") and not attribute and not (in_predicate and name[:1].isdigit()):
                    name = f"{{{names['']}}}{name}"
            tokens.append(("", name))
    return tokens


def _path_steps(path: str, namespaces: Any) -> list[_Step]:
    if path.endswith("/"):
        path += "*"
    tokens = _path_tokens(path, namespaces)
    if tokens and tokens[0][0] == "/":
        raise SyntaxError("cannot use absolute path on element")
    steps: list[_Step] = []
    i = 0
    while i < len(tokens):
        sign, name = tokens[i]
        i += 1
        if sign == "":
            steps.append(_Step("child", name))
        elif sign == "*":
            steps.append(_Step("child", "*"))
        elif sign == ".":
            steps.append(_Step("self"))
        elif sign == "..":
            steps.append(_Step("parent"))
        elif sign == "//":
            if i == len(tokens) or tokens[i][0] not in ("*", ""):
                raise SyntaxError("invalid descendant")
            steps.append(_Step("below", tokens[i][1] or "*"))
            i += 1
        elif sign == "[":
            inside: list[tuple[str, str]] = []
            while i < len(tokens) and tokens[i][0] != "]":
                if tokens[i][0] != " ":
                    inside.append(tokens[i])
                i += 1
            if i == len(tokens):
                raise SyntaxError("invalid path")
            i += 1
            steps.append(_predicate(inside))
        else:
            raise SyntaxError("invalid path")
        if i < len(tokens) and tokens[i][0] == "/":
            i += 1
            if i == len(tokens):
                raise SyntaxError("invalid path")
    return steps


def _predicate(tokens: list[tuple[str, str]]) -> _Step:
    shape = " ".join(sign or "name" for sign, _ in tokens)
    words = [name for _, name in tokens]
    if shape == "@ name":
        return _Step("@", key=words[1])
    if shape in ("@ name = '", "@ name != '"):
        return _Step("@=", key=words[1], value=words[3], equal=tokens[2][0] == "=")
    if shape in (". = '", ". != '"):
        return _Step("child=", tag=".", value=words[2], equal=tokens[1][0] == "=")
    if shape in ("name = '", "name != '"):
        return _Step("child=", tag=words[0], value=words[2], equal=tokens[1][0] == "=")
    if shape == "name":
        text = words[0]
        if text.isdigit() and int(text) > 0:
            return _Step("place", number=int(text) - 1)
        if text.removeprefix("-").isdigit():
            raise SyntaxError("XPath position >= 1 expected")
        return _Step("child=", tag=text, value="", key="any")
    if shape == "name ()":
        if words[0] != "last":
            raise SyntaxError("unsupported function")
        return _Step("place", number=-1)
    if shape == "name () name" and words[0] == "last":
        if not (words[2][:1] == "-" and words[2][1:].isdigit()):
            raise SyntaxError("unsupported expression")
        number = -1 - int(words[2][1:])
        if number > -2:
            raise SyntaxError("XPath offset from last() must be negative")
        return _Step("place", number=number)
    raise SyntaxError("invalid predicate")


def _select(root: Element, path: str, namespaces: Any) -> list[Element]:
    now = [root] if path else []
    parents: dict[int, Element] = {}
    steps = _path_steps(path, namespaces)
    if any(step.kind in ("parent", "place") for step in steps):
        for element in root.iter():
            for child in element._children:
                parents[id(child)] = element
    for step in steps:
        then: list[Element] = []
        if step.kind == "child":
            for element in now:
                then += [c for c in element._children if (not c._kind or step.tag == "*") and _matches(c._tag, step.tag)]
        elif step.kind == "self":
            then = now
        elif step.kind == "below":
            for element in now:
                then += [e for e in element.iter() if e is not element and (not e._kind or step.tag == "*")
                         and _matches(e._tag, step.tag)]
        elif step.kind == "parent":
            seen: set[int] = set()
            for element in now:
                parent = parents.get(id(element))
                if parent is not None and id(parent) not in seen:
                    seen.add(id(parent))
                    then.append(parent)
        elif step.kind == "@":
            then = [e for e in now if step.key in e.attrib]
        elif step.kind == "@=":
            then = [e for e in now if step.key in e.attrib and (e.attrib[step.key] == step.value) == step.equal]
        elif step.kind == "child=":
            for element in now:
                if step.key == "any":
                    good = any(not c._kind and _matches(c._tag, step.tag) for c in element._children)
                elif step.tag == ".":
                    good = ("".join(element.itertext()) == step.value) == step.equal
                else:
                    good = any(not c._kind and _matches(c._tag, step.tag)
                               and ("".join(c.itertext()) == step.value) == step.equal for c in element._children)
                if good:
                    then.append(element)
        else:                                                 # the n-th of the same name under its parent
            for element in now:
                parent = parents.get(id(element))
                if parent is None:
                    continue
                same = [c for c in parent._children if c._kind == element._kind and c._tag == element._tag]
                if -len(same) <= step.number < len(same) and same[step.number] is element:
                    then.append(element)
        now = then
    return now


# -- reading ----------------------------------------------------------------
def _starts_name(c: str) -> bool:
    if c.isascii():
        return c.isalpha() or c == "_"
    return c.isalpha()


def _in_name(c: str) -> bool:
    return _starts_name(c) or c.isascii() and (c.isdigit() or c in "-.") or c == "\xb7" or not c.isascii() and c.isalnum()


def _is_character(c: str) -> bool:
    return c >= " " and c not in "\ufffe\uffff" or c in "\t\n\r"


def _bad_declaration(text: str, at: int, end: int) -> int:
    """Where `<?xml version="1.0" encoding="utf-8" standalone="yes"?>` is wrong, or -1."""
    known = ["version", "encoding", "standalone"]
    while True:
        start = at
        while at < end and text[at].isspace():
            at += 1
        if at == end:
            return 5 if "version" in known else -1
        name = at
        while at < end and text[at].isascii() and text[at].isalpha():
            at += 1
        word = text[name:at]
        while at < end and text[at].isspace():
            at += 1
        if start == name or at == end or text[at] != "=":
            return at if start != name else name
        at += 1
        while at < end and text[at].isspace():
            at += 1
        quote = text[at:at + 1]
        if quote not in ("'", '"'):
            return at
        value = at + 1
        at = text.find(quote, value, end)
        if at < 0:
            return end
        if word not in known or "version" in known and word != "version":
            return name
        given = text[value:at]
        good = given.startswith("1.") and given[2:].isdigit() if word == "version" else given in ("yes", "no") if word == "standalone" \
            else given[:1].isascii() and given[:1].isalpha()
        if not good or not all([c.isascii() and (c.isalnum() or c in "._-") for c in given]):
            return value
        known = known[known.index(word) + 1:]
        at += 1


class _Reader:
    def __init__(self, text: str) -> None:
        self.text = text.replace("\r\n", "\n").replace("\r", "\n")
        self.at = 0
        self.entities = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "apos": "'"}
        self.spaces: list[dict[str, str]] = [{"xml": _XML}]   # prefix -> uri, for every open element

    def fail(self, code: int, at: int) -> ParseError:
        before = self.text[:at]
        line = before.count("\n") + 1
        column = at - (before.rfind("\n") + 1)
        return ParseError(f"{_MESSAGES[code]}: line {line}, column {column}", code, line, column)

    def document(self) -> Element:
        text = self.text
        if text.startswith("<?xml") and (text[5:6].isspace() or text.startswith("?>", 5)):
            end = text.find("?>")
            if end < 0:
                raise self.fail(_UNCLOSED, 0)
            wrong = _bad_declaration(text, 5, end)
            if wrong >= 0:
                raise self.fail(_BAD_DECLARATION, wrong)
            self.at = end + 2
        root: Optional[Element] = None
        while True:
            while self.at < len(text) and text[self.at].isspace():
                self.at += 1
            if self.at == len(text):
                if root is None:
                    raise self.fail(_NO_ELEMENT, self.at)
                return root
            if self.skipped():
                continue
            if text.startswith("<!DOCTYPE", self.at) and root is None:
                self.doctype()
            elif root is not None:
                if text[self.at] == "<" and self.at + 1 == len(text):
                    raise self.fail(_UNCLOSED, self.at)
                raise self.fail(_JUNK, self.at)
            elif text[self.at] != "<":
                end = self.at
                while end < len(text) and (_in_name(text[end]) or text[end] == ":"):
                    end += 1
                word = end > self.at and (end == len(text) or text[end] in " \t\n>)|,[%")
                raise self.fail(_SYNTAX if word or text[self.at] in "[]>()|,;" else _INVALID, self.at if word else end)
            else:
                root = self.element()

    def skipped(self) -> bool:
        """Comments and processing instructions are left out, as in Python."""
        text, start = self.text, self.at
        if text.startswith("<!--", start):
            end = text.find("--", start + 4)
            if end < 0:
                raise self.fail(_UNCLOSED, start)
            if not text.startswith(">", end + 2):
                raise self.fail(_INVALID if end + 2 < len(text) else _UNCLOSED, end + 2 if end + 2 < len(text) else start)
            self.valid(start + 4, end)
            self.at = end + 3
            return True
        if text.startswith("<?", start):
            if start + 2 < len(text) and not _starts_name(text[start + 2]):
                raise self.fail(_INVALID, start + 2)
            after, end = start + 2, text.find("?>", start)
            while after < len(text) and _in_name(text[after]):       # no ":" here
                after += 1
            stop = text[after:after + 1]
            if stop and stop != "?" and not stop.isspace():
                raise self.fail(_INVALID, after)
            target = text[start + 2:after]
            if stop and target != "xml" and target.lower() == "xml":
                raise self.fail(_INVALID, after)
            if stop == "?" and after != end and after + 1 < len(text):
                raise self.fail(_INVALID, after + 1)
            if end < 0:
                raise self.fail(_UNCLOSED, start)
            if target == "xml":
                raise self.fail(_DECLARATION, start)
            self.at = end + 2
            return True
        return False

    def valid(self, start: int, end: int) -> None:
        for i in range(start, end):
            if not _is_character(self.text[i]):
                raise self.fail(_INVALID, i)

    def doctype(self) -> None:
        text, start = self.text, self.at
        i = start + 9
        depth = 0
        while i < len(text):
            c = text[i]
            if text.startswith("<!--", i):
                end = text.find("-->", i)
                if end < 0:
                    break
                i = end + 3
                continue
            if c in "'\"":
                end = text.find(c, i + 1)
                if end < 0:
                    break
                i = end + 1
                continue
            if text.startswith("<!ENTITY", i):
                i = self.entity(i + 8)
                continue
            if c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
            elif c == ">" and depth == 0:
                self.at = i + 1
                return
            i += 1
        raise self.fail(_UNCLOSED, start)

    def entity(self, i: int) -> int:
        """<!ENTITY name "text">; returns where it ends."""
        text = self.text
        end = text.find(">", i)
        while text[i:i + 1].isspace():
            i += 1
        start = i
        while i < len(text) and _in_name(text[i]):
            i += 1
        name = text[start:i]
        while text[i:i + 1].isspace():
            i += 1
        if name and text[i:i + 1] in ("'", '"') and text.find(text[i], i + 1) > 0:
            close = text.index(text[i], i + 1)
            value = text[i + 1:close]
            if "<" in value or "&" in value or "%" in value:
                raise NotImplementedError("XML entities that contain markup are not supported here")
            self.entities.setdefault(name, value)
            end = text.find(">", close)
        return len(text) if end < 0 else end + 1

    def name(self, start: int) -> str:
        """The name at the position; errors belong to the tag that starts at `start`."""
        text, first = self.text, self.at
        if first == len(text):
            raise self.fail(_UNCLOSED, start)
        if not _starts_name(text[first]):
            raise self.fail(_INVALID, first)
        colon = False
        while self.at < len(text) and (_in_name(text[self.at]) or text[self.at] == ":" and not colon):
            self.at += 1
            if text[self.at - 1] == ":":                      # a prefix and a name, both not empty
                colon = True
                if self.at < len(text) and not _starts_name(text[self.at]):
                    raise self.fail(_INVALID, self.at)
        return text[first:self.at]

    def blanks(self) -> bool:
        first = self.at
        while self.at < len(self.text) and self.text[self.at] in " \t\n":
            self.at += 1
        return self.at > first

    def full_name(self, name: str, start: int, attribute: bool) -> str:
        """'x:tag' as '{uri}tag'"""
        prefix, colon, local = name.partition(":")
        if not colon:
            prefix, local = "", name
            if attribute:
                return name
        for known in reversed(self.spaces):
            if prefix in known:
                return f"{{{known[prefix]}}}{local}" if known[prefix] else local
        if colon:
            raise self.fail(_PREFIX, start)
        return name

    def reference(self, start: int, blame: int) -> str:
        """What &name; or &#number; at `start` stands for; `blame`: where the tag or text begins."""
        text = self.text
        self.at = start + 1
        if text.startswith("#", self.at):
            i = self.at + 1
            hexadecimal = text.startswith("x", i)
            i += hexadecimal
            first = i
            digits = "0123456789abcdefABCDEF" if hexadecimal else "0123456789"
            while i < len(text) and text[i] in digits:
                i += 1
            if i == len(text):
                raise self.fail(_UNCLOSED, blame)
            if i == first or text[i] != ";":
                raise self.fail(_INVALID, i)
            number = int(text[first:i], 16 if hexadecimal else 10) if i - first < 9 else 0
            if not 0 < number < 0x110000 or 0xD800 <= number < 0xE000 or not _is_character(chr(number)):
                raise self.fail(_BAD_CHARACTER, blame)
            self.at = i + 1
            return chr(number)
        name = self.name(blame)
        if self.at == len(text):
            raise self.fail(_UNCLOSED, blame)
        if text[self.at] != ";":
            raise self.fail(_INVALID, self.at)
        self.at += 1
        if name not in self.entities:
            raise self.fail(_ENTITY, blame)
        return self.entities[name]

    def attribute_value(self, start: int) -> str:
        text = self.text
        if self.at == len(text):
            raise self.fail(_UNCLOSED, start)
        quote = text[self.at]
        if quote not in "'\"":
            raise self.fail(_INVALID, self.at)
        self.at += 1
        parts: list[str] = []
        while True:
            first = self.at
            while self.at < len(text) and text[self.at] not in (quote, "<", "&"):
                self.at += 1
            self.valid(first, self.at)
            parts.append(text[first:self.at].replace("\n", " ").replace("\t", " "))
            if self.at == len(text):
                raise self.fail(_UNCLOSED, start)
            if text[self.at] == quote:
                self.at += 1
                return "".join(parts)
            if text[self.at] == "<":
                raise self.fail(_INVALID, self.at)
            parts.append(self.reference(self.at, start))

    def tag(self) -> tuple[Element, str, bool]:
        """<name a="b">; the element, its name as written, and whether it ends right here."""
        text, start = self.text, self.at
        self.at += 1
        name = self.name(start)
        given: list[tuple[str, str, int]] = []
        spaces: dict[str, str] = {}
        closed = False
        while True:
            blank = self.blanks()
            if self.at == len(text):
                raise self.fail(_UNCLOSED, start)
            c = text[self.at]
            if c == ">":
                self.at += 1
                break
            if c == "/":
                if self.at + 1 == len(text):
                    raise self.fail(_UNCLOSED, start)
                if text[self.at + 1] != ">":
                    raise self.fail(_INVALID, self.at + 1)
                self.at += 2
                closed = True
                break
            if not blank:
                raise self.fail(_INVALID, self.at)
            where = self.at
            key = self.name(start)
            self.blanks()
            if self.at == len(text):
                raise self.fail(_UNCLOSED, start)
            if text[self.at] != "=":
                raise self.fail(_INVALID, self.at)
            self.at += 1
            self.blanks()
            value = self.attribute_value(start)
            if any(key == other for other, _, _ in given):
                raise self.fail(_DUPLICATE, where)
            given.append((key, value, where))
            if key == "xmlns":
                spaces[""] = value
            elif key.startswith("xmlns:"):
                spaces[key[6:]] = value
        self.spaces.append(spaces)
        element = Element(self.full_name(name, start, False))
        for key, value, where in given:
            if key != "xmlns" and not key.startswith("xmlns:"):
                full = self.full_name(key, start, True)
                if full in element.attrib:
                    raise self.fail(_DUPLICATE, where)
                element.attrib[full] = value
        return element, name, closed

    def element(self) -> Element:
        text = self.text
        root, name, closed = self.tag()
        if closed:
            return root
        open_ones = [(root, name)]
        parts: list[str] = []
        last: Optional[Element] = None                        # the child that ended just now
        while open_ones:
            first = self.at
            while self.at < len(text) and text[self.at] not in "<&":
                self.at += 1
            bad = text.find("]]>", first, self.at)
            self.valid(first, self.at if bad < 0 else bad)
            if bad >= 0:
                raise self.fail(_INVALID, bad + 2)
            if self.at > first:
                parts.append(text[first:self.at])
            if self.at == len(text):
                raise self.fail(_NO_ELEMENT, self.at)
            if text[self.at] == "&":
                parts.append(self.reference(self.at, self.at))
                continue
            if text.startswith("<![CDATA[", self.at):
                end = text.find("]]>", self.at)
                if end < 0:
                    raise self.fail(_CDATA, len(text))
                self.valid(self.at + 9, end)
                parts.append(text[self.at + 9:end])
                self.at = end + 3
                continue
            if self.skipped():
                continue
            if text.startswith("<!", self.at):
                raise self.fail(_INVALID if self.at + 2 < len(text) else _UNCLOSED,
                                self.at + 2 if self.at + 2 < len(text) else self.at)
            if parts:
                if last is None:
                    open_ones[-1][0].text = "".join(parts)
                else:
                    last.tail = "".join(parts)
                parts = []
            start = self.at
            if text.startswith("</", start):
                self.at += 2
                end_name = self.name(start)
                self.blanks()
                if self.at == len(text):
                    raise self.fail(_UNCLOSED, start)
                if text[self.at] != ">":
                    raise self.fail(_INVALID, self.at)
                self.at += 1
                element, name = open_ones.pop()
                if end_name != name:
                    raise self.fail(_MISMATCH, start + 2)
                self.spaces.pop()
                last = element
                continue
            child, name, closed = self.tag()
            open_ones[-1][0].append(child)
            if closed:
                self.spaces.pop()
                last = child
            else:
                open_ones.append((child, name))
                last = None
        return root


def _decoded(data: Any) -> str:
    if isinstance(data, str):
        return data
    raw = bytes(data)
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    encoding = "utf-8"
    head = raw[:200].decode("latin-1").partition("?>")[0]
    if head.startswith("<?xml") and "encoding" in head:
        rest = head.partition("encoding")[2].lstrip(" =\t")
        if rest[:1] in ("'", '"'):
            encoding = rest[1:].partition(rest[0])[0]
    return raw.decode(encoding)


def fromstring(text: Any, parser: None = None) -> Element:
    return _Reader(_decoded(text)).document()


XML = fromstring


def fromstringlist(sequence: Any, parser: None = None) -> Element:
    return fromstring("".join(sequence))


# -- writing ----------------------------------------------------------------
def register_namespace(prefix: str, uri: str) -> None:
    if prefix.startswith("ns") and prefix[2:].isdigit():
        raise ValueError("Prefix format reserved for internal use")
    for known in [k for k, v in _prefixes.items() if k == uri or v == prefix]:
        del _prefixes[known]
    _prefixes[uri] = prefix


def _escape_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_value(text: str) -> str:
    text = _escape_text(text).replace('"', "&quot;")
    return text.replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#09;")


class _Writer:
    def __init__(self, default_namespace: Optional[str], short_empty: bool) -> None:
        self.default = default_namespace
        self.short_empty = short_empty
        self.used: dict[str, str] = {}                        # uri -> prefix
        self.parts: list[str] = []

    def name(self, full: str) -> str:
        if not isinstance(full, str):
            raise TypeError(f"cannot serialize {full!r} (type {type(full).__name__})")
        if not full.startswith("{"):
            if self.default is not None and full:
                raise ValueError("cannot use non-qualified names with default_namespace option")
            return full
        uri, _, local = full[1:].rpartition("}")
        if uri == self.default:
            return local
        if uri not in self.used:
            prefix = _prefixes.get(uri, f"ns{len(self.used) + (self.default is not None)}")
            if prefix == "xml":
                return "xml:" + local
            self.used[uri] = prefix
        return f"{self.used[uri]}:{local}"

    def collect(self, root: Element) -> None:
        """All prefixes are declared at the root, so they must be known first."""
        for element in root.iter():
            if not element._kind:
                self.name(element._tag)
                for key in element.attrib:
                    self.name(key)

    def write(self, element: Element, root: bool) -> None:
        out = self.parts
        text = element.text
        if element._kind == "comment":
            out.append(f"<!--{text}-->")
        elif element._kind == "pi":
            out.append(f"<?{text}?>")
        else:
            tag = self.name(element._tag)
            out.append("<" + tag)
            if root:
                spaces = list(self.used.items())
                if self.default:
                    spaces.append((self.default, ""))
                for uri, prefix in sorted(spaces, key=lambda pair: pair[1]):
                    out.append(f" xmlns{':' + prefix if prefix else ''}=\"{_escape_value(uri)}\"")
            for key, value in element.attrib.items():
                if not isinstance(value, str):
                    raise TypeError(f"cannot serialize {value!r} (type {type(value).__name__})")
                out.append(f' {self.name(key)}="{_escape_value(value)}"')
            if text or len(element) or not self.short_empty:
                out.append(">")
                if text:
                    out.append(_escape_text(text))
                for child in element._children:
                    self.write(child, False)
                out.append(f"</{tag}>")
            else:
                out.append(" />")
        if element.tail:
            out.append(_escape_text(element.tail))


def _as_text(element: Element, encoding: str, xml_declaration: Optional[bool], default_namespace: Optional[str],
             method: Optional[str], short_empty_elements: bool) -> str:
    if method not in (None, "xml"):
        raise NotImplementedError(f"ElementTree: the method {method!r} is not supported here")
    writer = _Writer(default_namespace, short_empty_elements)
    writer.collect(element)
    if xml_declaration or xml_declaration is None and encoding.lower() not in ("utf-8", "us-ascii", "unicode"):
        writer.parts.append(f"<?xml version='1.0' encoding='{'utf-8' if encoding.lower() == 'unicode' else encoding}'?>\n")
    writer.write(element, True)
    return "".join(writer.parts)


def _encoded(text: str, encoding: str) -> bytes:
    kind = encoding.lower().replace("_", "-")
    if kind not in ("ascii", "us-ascii", "latin-1", "iso-8859-1"):
        return text.encode(encoding)
    limit = 128 if kind in ("ascii", "us-ascii") else 256
    if not text.isascii():
        text = "".join(c if ord(c) < limit else f"&#{ord(c)};" for c in text)
    return text.encode("latin-1")


def tostring(element: Element, encoding: Optional[str] = None, method: Optional[str] = None, *,
             xml_declaration: Optional[bool] = None, default_namespace: Optional[str] = None,
             short_empty_elements: bool = True) -> Any:
    chosen = encoding or "us-ascii"
    text = _as_text(element, chosen, xml_declaration, default_namespace, method, short_empty_elements)
    return text if chosen == "unicode" else _encoded(text, chosen)


def dump(elem: Any) -> None:
    root: Element = elem.getroot() if isinstance(elem, ElementTree) else elem
    sys.stdout.write(_as_text(root, "unicode", None, None, None, True))
    if not root.tail or not root.tail.endswith("\n"):
        sys.stdout.write("\n")


def indent(tree: Any, space: str = "  ", level: int = 0) -> None:
    if level < 0:
        raise ValueError(f"Initial indentation level must be >= 0, got {level}")
    root: Element = tree.getroot() if isinstance(tree, ElementTree) else tree
    if len(root):
        _indent(root, space, "\n" + space * level)


def _indent(element: Element, space: str, outer: str) -> None:
    inner = outer + space
    if not element.text or not element.text.strip():
        element.text = inner
    for child in element._children:
        if len(child):
            _indent(child, space, inner)
        if not child.tail or not child.tail.strip():
            child.tail = inner
    last = element._children[-1]
    if not (last.tail or "").strip():
        last.tail = outer


class ElementTree:
    def __init__(self, element: Optional[Element] = None, file: Any = None) -> None:
        self._root = element
        if file is not None:
            self.parse(file)

    def getroot(self) -> Element:
        return self._root                                     # type: ignore[return-value]

    def _setroot(self, element: Element) -> None:
        self._root = element

    def parse(self, source: Any, parser: None = None) -> Element:
        if hasattr(source, "read"):
            data: Any = source.read()
        else:
            with open(source, "rb") as file:
                data = file.read()
        root = fromstring(data)
        self._root = root
        return root

    def iter(self, tag: Optional[str] = None) -> Iterator[Element]:
        return self.getroot().iter(tag)

    def find(self, path: str, namespaces: Any = None) -> Optional[Element]:
        return self.getroot().find("." + path if path.startswith("/") else path, namespaces)

    def findtext(self, path: str, default: Any = None, namespaces: Any = None) -> Any:
        return self.getroot().findtext("." + path if path.startswith("/") else path, default, namespaces)

    def findall(self, path: str, namespaces: Any = None) -> list[Element]:
        return self.getroot().findall("." + path if path.startswith("/") else path, namespaces)

    def iterfind(self, path: str, namespaces: Any = None) -> Iterator[Element]:
        return iter(self.findall(path, namespaces))

    def write(self, file_or_filename: Any, encoding: Optional[str] = None, xml_declaration: Optional[bool] = None,
              default_namespace: Optional[str] = None, method: Optional[str] = None, *,
              short_empty_elements: bool = True) -> None:
        chosen = encoding or "us-ascii"
        text = _as_text(self.getroot(), chosen, xml_declaration, default_namespace, method, short_empty_elements)
        if hasattr(file_or_filename, "write"):
            if chosen == "unicode":
                file_or_filename.write(text)
            else:
                file_or_filename.write(_encoded(text, chosen))
        else:
            with open(file_or_filename, "wb") as file:
                file.write(_encoded(text, "utf-8" if chosen == "unicode" else chosen))


def parse(source: Any, parser: None = None) -> ElementTree:
    tree = ElementTree()
    tree.parse(source)
    return tree
