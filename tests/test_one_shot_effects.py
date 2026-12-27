"""Rule 09, effects: a channel only counts if the view can receive from it."""
import pytest

from tests.static_rules import judge

KT = "class HomeViewModel(\n    private val s: Service,\n) : ViewModel() {\n%s\n    val name: StateFlow<String> = _n.asStateFlow()\n    fun load() {}\n}\n"
SW = "final class HomeViewModel: ObservableObject {\n%s\n  @Published private(set) var name = \"\"\n  func load() {}\n}\n"
NG = "export class HomeViewModel {\n%s\n  readonly name = this._n.asReadonly();\n  load(): void {\n  }\n}\n"
HOOK = ("export function useHomeViewModel() {\n  const input = { load: () => run$.next('a') };\n  const output = {\n"
        "    name,\n  };\n%s\n}\n")
CS = ("public partial class HomeViewModel\n{\n%s\n    public string Name { get; private set; }\n"
      "    public void Load() { }\n}\n")
WHERE = {"android": ("ui/HomeViewModel.kt", KT), "ios": ("Presentation/HomeViewModel.swift", SW),
         "angular": ("presentation/home.view-model.ts", NG), "react": ("presentation/homeViewModel.ts", HOOK),
         "windows": ("ViewModels/HomeViewModel.cs", CS)}


def missing(tmp_path, framework, body, extra=None):
    path, template = WHERE[framework]
    return [v.message for v in judge(tmp_path, "mvvm-ioe-structure", framework,
                                     {path: template % body, **(extra or {})}).violations]


@pytest.mark.parametrize("framework,body", [
    # the work queue of poc-17: filled and drained inside the view model
    ("android", "    private val changes = Channel<List<Change>>(Channel.UNLIMITED)\n"
                "    init { viewModelScope.launch { for (c in changes) merge(c) } }"),
    ("android", "    private val changes = Channel<Change>()\n    init {\n        changes.receiveAsFlow().launchIn(scope)\n    }"),
    ("android", "    private val changes = Channel<Change>()\n    fun add(c: Change) { changes.trySend(c) }\n"
                "    fun addNext(c: Change) =\n        changes.trySend(c)"),
    ("android", "    private suspend fun drain(from: Channel<Change>) {}"),
    ("android", "    fun drain() {\n        val queue = Channel<Change>()\n        use(queue)\n    }"),
    ("android", "    private val queries = MutableSharedFlow<String>()\n"
                "    val results: StateFlow<List<User>> = queries\n        .debounce(300)\n        .stateIn(scope, started, listOf())"),
    ("android", "    private sealed interface Effect { data object Retry : Effect }"),
    ("ios", "  private let search = PassthroughSubject<String, Never>()\n  func find(_ q: String) { search.send(q) }"),
    ("ios", "  private let search = PassthroughSubject<String, Never>()\n  init() {\n    search.sink { _ in }.store(in: &bag)\n  }"),
    ("angular", "  private readonly search$ = new Subject<string>();\n  find(q: string): void {\n    this.search$.next(q);\n  }"),
    ("angular", "  readonly #search = new Subject<string>();"),
    ("react", "  const run$ = new Subject<string>();\n  return { input, output };"),
    ("react", "  const run$ = new Subject<string>();\n  return {\n    input,\n    output,\n    run: () => run$.next('a'),\n  };"),
    ("windows", "    private readonly EffectSubject<string> _queue = new();"),
])
def test_an_internal_channel_is_not_an_effect(tmp_path, framework, body):
    [message] = missing(tmp_path, framework, body)
    assert message.endswith("declares no effects")


@pytest.mark.parametrize("framework,body", [
    ("android", "    private val _nav = Channel<Nav>()\n    val nav = _nav.receiveAsFlow()"),
    ("android", "    private val _nav = Channel<Nav>(Channel.BUFFERED)\n    val nav: Flow<Nav>\n        get() = _nav.receiveAsFlow()"),
    ("android", "    private val _nav = Channel<Nav>()\n    val nav: Flow<Nav> =\n        _nav.receiveAsFlow()"),
    ("android", "    private val _nav = Channel<Nav>()\n    val nav: Flow<Nav>\n        get() {\n            return _nav.receiveAsFlow()\n        }"),
    ("android", "    private val _nav = Channel<Nav>()\n    fun nav(): Flow<Nav> = _nav.receiveAsFlow()"),
    ("android", "    private val _nav = MutableSharedFlow<Nav>()\n    val nav: SharedFlow<Nav> = _nav"),
    ("android", "    val nav = MutableSharedFlow<Nav>(extraBufferCapacity = 1)"),
    ("android", "    override val nav: SharedFlow<Nav> get() = _nav"),
    ("ios", "  private let _nav = PassthroughSubject<Nav, Never>()\n  var nav: AnyPublisher<Nav, Never> { _nav.eraseToAnyPublisher() }"),
    ("ios", "  private let _nav = PassthroughSubject<Nav, Never>()\n  var nav: AnyPublisher<Nav, Never> {\n    _nav.eraseToAnyPublisher()\n  }"),
    ("ios", "  let nav: AsyncStream<Nav>"),
    ("ios", "  func nav() -> AsyncStream<Nav> { stream }"),
    ("angular", "  private readonly _nav = new Subject<Nav>();\n  readonly nav$ = this._nav.asObservable();"),
    ("angular", "  private readonly _nav = new Subject<Nav>();\n  get nav$(): Observable<Nav> {\n    return this._nav.asObservable();\n  }"),
    ("angular", "  @Output() saved = new EventEmitter<User>();"),
    ("angular", "  readonly signals = {\n    closePanel$: new Subject<void>(),\n  };"),
    ("react", "  const nav$ = new Subject<Nav>();\n  return { input, output, nav$ };"),
    ("react", "  const nav$ = new Subject<Nav>();\n  const navigation = nav$.asObservable();\n  return {\n    input,\n    navigation,\n  };"),
    ("windows", "    public EffectSubject<string> ShowError { get; } = new();"),
])
def test_a_one_shot_channel_the_view_can_receive_from_is_an_effect(tmp_path, framework, body):
    assert missing(tmp_path, framework, body) == []


def test_the_channel_may_be_handed_out_in_an_extension_file(tmp_path):
    body = "  let _nav = 1\n  private let nav = PassthroughSubject<Nav, Never>()"
    path = "Presentation/HomeViewModel+Navigation.swift"
    assert missing(tmp_path / "a", "ios", body, {path: "extension HomeViewModel {\n  func go() { nav.send(.back) }\n}\n"})
    assert not missing(tmp_path / "b", "ios", body, {
        path: "extension HomeViewModel {\n  var navigation: AnyPublisher<Nav, Never> { nav.eraseToAnyPublisher() }\n}\n"})
