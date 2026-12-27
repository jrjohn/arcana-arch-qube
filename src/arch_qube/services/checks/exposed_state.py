"""State a view model lets its view write to outside a `models` segment (rule 10).

Two-way binding is allowed, but only through state the view model declares as such: a block or
property named `models`. Everything else it exposes must be read-only."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from arch_qube.services.checks.code_text import NestedLine, nested
from arch_qube.services.checks.view_models import ViewModelFile

_MODELS = re.compile(r"(?<![A-Za-z])[mM]odels?\b|Models\b")
_OUTPUTS = re.compile(r"\b[oO]utputs?\b")
_OUTPUTS_TYPE = re.compile(r"\b(?:interface|type)\s+\w*Outputs?\b")


@dataclass
class ExposedState:
    writable: list[tuple[int, str]] = field(default_factory=list)  # (line, name)
    read_only: bool = False  # some state is exposed the right way

    @property
    def recognised(self) -> bool:
        return self.read_only or bool(self.writable)


def exposed_state(vm: ViewModelFile) -> ExposedState:
    """Nothing recognised (another way of holding state, a language not listed) is not a pass."""
    reader = {".kt": _kotlin, ".swift": _swift, ".cs": _csharp, ".ts": _script, ".tsx": _script,
              ".vue": _script, ".js": _script}.get(vm.suffix)
    return reader(vm) if reader else ExposedState()


def _in_models(line: NestedLine) -> bool:
    return any(_MODELS.search(b) for b in line.blocks) or bool(re.match(r"\s*(\w+\s+)*models?\s*[:=]", line.text))


# ---------- Kotlin

_KT_MUTABLE = re.compile(
    r"^\s*(?:(?:override|public|open|final)\s+)*va[lr]\s+(\w+)\s*"
    r"(?!:\s*(?:StateFlow|SharedFlow|Flow|LiveData|State)\b)(?::[^=]+?)?(?:=|\bby)\s*"
    r"(?:MutableStateFlow|MutableLiveData|mutable\w*StateOf|mutableStateListOf|mutableStateMapOf)\b")
_KT_READ_ONLY = re.compile(r":\s*(?:StateFlow|LiveData|State)<|\.asStateFlow\(\)|\.stateIn\(|^\s*private\s+set\b")
_KT_HIDDEN_SETTER = re.compile(r"^\s*(?:private|protected|internal)\s+set\b")


def _kotlin(vm: ViewModelFile) -> ExposedState:
    state = ExposedState()
    lines = [l for l in nested(vm.code) if l.text.strip()]
    for line, after in zip(lines, [*lines[1:], None]):
        m = _KT_MUTABLE.search(line.text)
        hidden = after is not None and _KT_HIDDEN_SETTER.search(after.text) or "private set" in line.text
        inside_function = any(re.search(r"\bfun\b", b) for b in line.blocks)
        if m and not hidden and not inside_function and not _in_models(line):
            state.writable.append((line.number, m.group(1)))
        state.read_only |= bool(_KT_READ_ONLY.search(line.text))
    return state


# ---------- Swift

_SW_PUBLISHED = re.compile(r"^\s*@Published\s+(?:(?:public|open|internal)\s+)*var\s+(\w+)")
_SW_READ_ONLY = re.compile(r"\bprivate\(set\)\s+var\b")
# In an @Observable class every stored `var` is observed. Computed properties open a brace, callbacks
# have an arrow, and an attribute (@ObservationIgnored, @Dependency) marks something else.
_SW_STORED = re.compile(r"^\s*(?:(?:public|open|internal)\s+)*var\s+(\w+)\s*(?::(?:(?!->)[^={])+)?(?:=.*)?$")


def _swift(vm: ViewModelFile) -> ExposedState:
    state = ExposedState()
    observable = any(re.match(r"\s*@Observable\b", l) for l in vm.code)
    before = ""
    for line in nested(vm.code):
        in_class = len(line.blocks) == 1 and vm.name in line.blocks[0]
        m = _SW_PUBLISHED.search(line.text)
        if not m and observable and in_class and not before.startswith("@"):
            m = _SW_STORED.search(line.text)
        if m and not _in_models(line):
            state.writable.append((line.number, m.group(1)))
        state.read_only |= bool(_SW_READ_ONLY.search(line.text))
        before = line.text.strip() or before
    return state


# ---------- C#: only a nested Output class says what is meant to be read-only

_CS_SETTER = re.compile(r"\bpublic\b[^;=(]*?(\w+)\s*\{\s*get;\s*set;")
_CS_READ_ONLY = re.compile(r"\bpublic\b.*(?:\{\s*get;\s*(?:(?:private|protected|internal)\s+set;|init;)?\s*\}|=>)")


def _csharp(vm: ViewModelFile) -> ExposedState:
    state = ExposedState()
    for line in nested(vm.code):
        if not any(re.search(r"\bclass\s+\w*Output\b", b) for b in line.blocks) or _in_models(line):
            continue
        m = _CS_SETTER.search(line.text)
        if m:
            state.writable.append((line.number, m.group(1)))
        state.read_only |= bool(_CS_READ_ONLY.search(line.text))
    return state


# ---------- TypeScript / Vue: Angular classes, Vue and React composables

_TS_HOLDER = r"(?:signal|ref|shallowRef|reactive|new\s+BehaviorSubject)\s*[<(]"
_TS_MEMBER = re.compile(rf"^\s*(?:(?:public|readonly|override)\s+)*(\w+)\s*(?::(?!\s*Signal<)[^=]+)?=\s*{_TS_HOLDER}")
_TS_HIDDEN = re.compile(rf"^\s*(?:(?:private|protected|readonly)\s+)*#?(\w+)\s*(?::[^=]+)?=\s*{_TS_HOLDER}")
_TS_LOCAL = re.compile(rf"^\s*const\s+(\w+)\s*(?::[^=]+)?=\s*{_TS_HOLDER}")
_TS_SETTER = re.compile(r"\bconst\s+\[\s*\w*\s*,\s*(\w+)\s*\]\s*(?::[^=]+)?=\s*(?:React\.)?useState\b")
_TS_ENTRY = re.compile(r"(?:^\s*|[{,]\s*)(?:\w+\s*:\s*)?(?:this\.#?)?(\w+)\s*(?=,|\}|$)")
_TS_READ_ONLY = re.compile(r"\.asReadonly\(\)|\bcomputed\s*[<(]|\breadonly\(|\.asObservable\(\)|\btoSignal\(|"
                           r":\s*(?:ComputedRef|DeepReadonly|Readonly)<")
_TS_WRITABLE_TYPE = re.compile(r"^\s*(?:readonly\s+)?(\w+)\s*:\s*(?:Ref|ShallowRef|WritableSignal)<")
_TS_RETURNED = re.compile(r"\breturn\b|\boutputs?\b")


def _script(vm: ViewModelFile) -> ExposedState:
    state = ExposedState()
    lines = list(nested(vm.code))
    hidden = {m.group(1) for l in lines for p in (_TS_HIDDEN, _TS_LOCAL, _TS_SETTER)
              if (m := p.search(l.text))}
    react = any("useState" in l.text or "useReducer" in l.text for l in lines)
    for line in lines:
        state.read_only |= bool(_TS_READ_ONLY.search(line.text))
        # React hands out snapshots, which nobody can write to; only a leaked setter breaks the rule
        state.read_only |= react and any(_OUTPUTS.search(b) for b in line.blocks)
        in_class = len(line.blocks) == 1 and re.search(r"\bclass\b", line.blocks[0])
        member = _TS_MEMBER.search(line.text) if in_class else None
        if member and not _in_models(line):
            state.writable.append((line.number, member.group(1)))
        # an Outputs type that promises a writable Ref hands the view a writable Ref
        declared = _TS_WRITABLE_TYPE.search(line.text)
        if declared and any(_OUTPUTS_TYPE.search(b) for b in line.blocks) and not _in_models(line):
            state.writable.append((line.number, declared.group(1)))
        for name in _published_names(line):
            if name in hidden and not _in_models(line):
                state.writable.append((line.number, name))
    return state


def _published_names(line: NestedLine) -> list[str]:
    """Names handed to the view on this line: entries of an `output` object or of a returned one."""
    inline = re.search(r"(?:\breturn|\boutputs?\s*[:=])\s*\{(.*)", line.text)
    if inline:
        return _TS_ENTRY.findall("{" + inline.group(1))
    if line.blocks and _TS_RETURNED.search(line.blocks[-1]):
        return _TS_ENTRY.findall(line.text)
    return []
