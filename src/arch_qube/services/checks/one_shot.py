"""Whether a view model hands a one-shot channel (Channel, SharedFlow, Subject ...) to its view (rule 09).

The same types also serve as work queues inside a view model. Such a queue is not an effect, so the
channel must be declared where the view can reach it, or a visible property must pass it on."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from arch_qube.services.checks.code_text import NestedLine, nested

_ANNOTATION = re.compile(r"^\s*(?:@\w+(?:\([^)]*\))?\s*)+")
_HIDDEN = re.compile(r"^\s*(?:(?:override|static|readonly|final|lateinit)\s+)*"
                     r"(?:(?:(?:file)?private|protected)\b(?!\()|#)")
_NAME = re.compile(r"([\w$]+)\s*(?::[^=]*)?(?:=|\{|$)")
_RETURN_TYPE = re.compile(r"\)\s*(?:async\s+|throws\s+)*(?::|->)\s*([^={]*)")
_FUNCTION = re.compile(r"\bfun\b|\bfunc\b|\bfunction\b|=>")
_PROPERTY = re.compile(
    r"^\s*(?:(?:public|internal|open|final|override|static|readonly|export|lazy|nonisolated)\s+)*"
    r"(?:(?:va[lr]|let|const|get)\s+[\w$]+|[\w$]+\s*(?::[^(]*)?=(?!=)|[\w$]+\s*:)|^\s*public\b[^(]*=>")
_GETTER = re.compile(r"\bget\s*[\w$]*\(\)")
_STREAM_FUNCTION = re.compile(r"\bfunc?\b.*\.(?:receiveAsFlow|consumeAsFlow|asSharedFlow|eraseToAnyPublisher)\(")
_CONTINUED = re.compile(r"^\s*(?:get\s*(?:\(|\{|$)|[.=?)}\]])")
_UNFINISHED = re.compile(r"[=:,(>]\s*$")
_STATE = re.compile(r"\bStateFlow\b|\.stateIn\(|\bLiveData\b|\basLiveData\(|\btoSignal\(")
_NOT_SENDING = r"(?!\s*\??\.\s*(?:next|emit|tryEmit|send|trySend|complete|close)\b)"
_RETURN = re.compile(r"^\s*return\b")


@dataclass
class _Statement:
    """A declaration of the view model with the lines that belong to it; bodies of functions are left out."""
    lines: list[str] = field(default_factory=list)
    in_function: bool = False  # a composable: its constants are private until it returns them

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def hidden(self) -> bool:
        return bool(_HIDDEN.search(self.lines[0])) or (self.in_function and not _RETURN.search(self.lines[0]))

    def declares(self, channel: re.Pattern[str]) -> bool:
        return any(_declared_here(line, channel) for line in self.lines)

    def passes_on(self, names: set[str]) -> bool:
        """Mentions one of the channels, other than to send into it, in a property that is not state."""
        first = self.lines[0]
        if not (_PROPERTY.search(first) or _RETURN.search(first) or _STREAM_FUNCTION.search(first)):
            return False
        value = "\n".join([self._value_on_first_line(), *self.lines[1:]])
        return not _STATE.search(self.text) and any(
            re.search(rf"(?<![\w$]){re.escape(n)}(?![\w$]){_NOT_SENDING}", value) for n in names)

    def _value_on_first_line(self) -> str:
        """What follows `=` or `{`: the name a property has itself is no use of a channel."""
        first = self.lines[0]
        value = first.partition("=")[2] or first.partition("{")[2]
        return value or ("" if _PROPERTY.search(first) else first)

    @property
    def name(self) -> str | None:
        m = _NAME.search(self.lines[0])
        return m.group(1) if m else None


def hands_out_one_shot(name: str, files: list[list[str]], channel: re.Pattern[str]) -> bool:
    """`files`: the view model's own code first, then its companions."""
    statements = [s for i, code in enumerate(files) for s in _statements(name, code, companion=i > 0)]
    if any(s.declares(channel) and not s.hidden for s in statements):
        return True
    names = {s.name for s in statements if s.declares(channel) and s.name}
    for s in statements:  # a composable may rename the channel before it returns it
        if s.in_function and s.hidden and s.name and s.passes_on(names):
            names.add(s.name)
    return any(not s.hidden and s.passes_on(names) for s in statements)


def _declared_here(line: str, channel: re.Pattern[str]) -> bool:
    line = _ANNOTATION.sub("", line)
    found = channel.search(line)
    if not found or "(" not in line[:found.start()]:
        return bool(found)
    # behind a parenthesis it is a parameter or a call, unless it is what the function returns
    returned = _RETURN_TYPE.search(line)
    return bool(returned and channel.search(returned.group(1)))


def _statements(name: str, code: list[str], companion: bool) -> Iterator[_Statement]:
    current: _Statement | None = None
    for line in nested(code):
        depth = _own_block(name, line, companion)
        inner = line.blocks[depth + 1:] if depth is not None else ()
        if depth is None or not line.text.strip() or any("(" in _GETTER.sub("", b) for b in inner):
            continue
        goes_on = current and (inner or _CONTINUED.search(line.text) or _UNFINISHED.search(current.lines[-1]))
        if current and goes_on:
            current.lines.append(line.text)
            continue
        if current:
            yield current
        current = _Statement([line.text], bool(_FUNCTION.search(line.blocks[depth])))
    if current:
        yield current


def _own_block(name: str, line: NestedLine, companion: bool) -> int | None:
    """Index of the block that is the view model itself (or its extension, or its contract)."""
    for i, opener in enumerate(line.blocks):
        # a constructor over several lines leaves only its tail before the brace: `) : ViewModel() {`
        tail = i == 0 and (opener.startswith(")") or "ViewModel" in opener)
        if tail or re.search(rf"\b{re.escape(name)}\b", opener):
            return i
    return 0 if companion and line.blocks else None
