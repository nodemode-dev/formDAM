import re
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Tuple
from xml.parsers import expat

FOREIGN_BOMS = (b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff", b"\xff\xfe\x00\x00", b"\x2b\x2f\x76", b"\xf7\x64\x4c", b"\x0e\xfe\xff")
DECLARED = re.compile(rb"^\s*<\?xml[^>]*\bencoding\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
UTF8_NAMES = {b"utf-8", b"utf8"}
CHUNK = 1 << 16
TEXT_CAP = 8192


class UnsafeXml(ValueError):
    pass


@dataclass
class Node:
    tag: str
    attrs: Dict[str, str] = field(default_factory=dict)
    text: str = ""
    parts: List[str] = field(default_factory=list, repr=False)
    kept: int = 0

    def get(self, key: str, default=None):
        return self.attrs.get(key, default)


def check_prolog(data: bytes) -> bytes:
    body = data[3:] if data[:3] == b"\xef\xbb\xbf" else data
    if body.startswith(FOREIGN_BOMS) or b"\x00" in body[:4]:
        raise UnsafeXml("only UTF-8 XML is read")
    declared = DECLARED.match(body[:200])
    if declared and declared.group(1).lower() not in UTF8_NAMES:
        raise UnsafeXml("only UTF-8 XML is read")
    return body


def _refuse(*_args) -> None:
    raise UnsafeXml("XML with a document type or entity declaration is not read")


def _parser(events: List[Tuple[str, Node]]):
    parser = expat.ParserCreate(encoding="utf-8")
    parser.buffer_text = True
    stack: List[Node] = []
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.UnparsedEntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)

    def start(name: str, attrs: Dict[str, str]) -> None:
        node = Node(name, dict(attrs))
        stack.append(node)
        events.append(("start", node))

    def end(name: str) -> None:
        node = stack.pop() if stack else Node(name)
        node.text = "".join(node.parts)
        node.parts = []
        events.append(("end", node))

    def chars(text: str) -> None:
        if not stack:
            return
        node = stack[-1]
        room = TEXT_CAP - node.kept
        if room > 0:
            node.parts.append(text[:room])
            node.kept += min(len(text), room)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    return parser


def events(data: bytes) -> Iterator[Tuple[str, Node]]:
    body = check_prolog(data)
    pending: List[Tuple[str, Node]] = []
    parser = _parser(pending)
    for at in range(0, len(body), CHUNK):
        try:
            parser.Parse(body[at:at + CHUNK], False)
        except expat.ExpatError:
            yield from pending
            return
        yield from pending
        pending.clear()
    try:
        parser.Parse(b"", True)
    except expat.ExpatError:
        pass
    yield from pending


def check(data: bytes) -> bytes:
    body = check_prolog(data)
    parser = _parser([])
    try:
        parser.Parse(body, True)
    except expat.ExpatError as exc:
        raise UnsafeXml(f"this XML is not well formed: {exc}") from exc
    return body
