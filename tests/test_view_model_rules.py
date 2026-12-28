"""Rules 09 (inputs, outputs, effects) and 10 (only `models` is writable), without the AI stage."""
import pytest

from tests.static_rules import judge, state

KOTLIN = """package app
class HomeViewModel @Inject constructor(
    private val service: UserService,
) : ViewModel() {
    sealed interface Input { data object Load : Input }
    data class Output(val name: String = "")
    sealed interface Effect { data object Back : Effect }
    private val _output = MutableStateFlow(Output())
    val output: StateFlow<Output> = _output.asStateFlow()
    private val _effect = Channel<Effect>()
    fun onInput(input: Input) {}
}
"""
# action methods, private(set) state and a subject, with the types in an extension file
SWIFT = """import Combine
@MainActor
final class HomeViewModel: ObservableObject {
    @Published private(set) var output = Output()
    let effect = PassthroughSubject<Effect, Never>()
    func load() async {}
}
"""
SWIFT_TYPES = "extension HomeViewModel {\n  struct Output { var name = \"\" }\n  enum Effect { case back }\n}\n"
ANGULAR = """@Injectable()
export class HomeViewModel {
  private readonly _name = signal('');
  private readonly _effect = new Subject<HomeEffect>();
  private readonly destroy$ = new Subject<void>();
  readonly output = { name: this._name.asReadonly() };
  readonly effect$ = this._effect.asObservable();
  load(): void { this._name.set('a'); }
}
"""
REACT = """export function useHomeViewModel() {
  const [name, setName] = useState('');
  const input = { load: () => setName('a') };
  const output = {
    name,
  };
  const effect$ = effects.asObservable();
  return { input, output, effect$ };
}
"""
VUE = """export interface HomeOutputs {
  name: Readonly<Ref<string>>
}
export function useHomeViewModel() {
  const name = ref('')
  const inputs = { load: () => { name.value = 'a' } }
  const outputs = { name: readonly(name) }
  const effects = createEffectEmitter()
  return { inputs, outputs, effects }
}
"""
CSHARP = """public partial class HomeViewModel : ObservableObject
{
    [RelayCommand]
    private void Load() { }
    public class Output
    {
        public string Name { get; private set; } = "";
    }
    public event EventHandler<HomeEffect>? Raised;
    public sealed record Effect(string Name);
}
"""
RUST = """pub struct State { pub name: String }
pub enum Effect { Back }
pub enum Msg { Load }
pub struct HomeViewModel { state: State }
impl HomeViewModel {
    pub fn update(&mut self, msg: Msg) -> Vec<Effect> { vec![] }
}
"""
GOOD = [("android", {"ui/HomeViewModel.kt": KOTLIN}),
        ("ios", {"Presentation/HomeViewModel.swift": SWIFT, "Presentation/HomeViewModel+Types.swift": SWIFT_TYPES}),
        ("angular", {"presentation/home/home.view-model.ts": ANGULAR}),
        ("react", {"presentation/homeViewModel.ts": REACT}),
        ("vue", {"presentation/home.view-model.ts": VUE}),
        ("windows", {"ViewModels/HomeViewModel.cs": CSHARP}),
        ("rust-desktop", {"crates/arcana-ui/src/pages/home/mod.rs": RUST})]


@pytest.mark.parametrize("framework,files", GOOD)
def test_conventional_view_models_pass_segments(tmp_path, framework, files):
    res = judge(tmp_path, "mvvm-ioe-structure", framework, files)
    assert state(res) == "pass", res.violations or res.reason


@pytest.mark.parametrize("framework,files", GOOD[:-1])
def test_conventional_view_models_expose_read_only_state(tmp_path, framework, files):
    res = judge(tmp_path, "mvvm-ioe-models", framework, files)
    assert state(res) == "pass", res.violations or res.reason


@pytest.mark.parametrize("framework,path,code,missing", [
    ("android", "ui/HomeViewModel.kt",
     "class HomeViewModel : ViewModel() {\n  val name: StateFlow<String> = _n.asStateFlow()\n  fun load() {}\n}\n",
     ["effects"]),
    # a closure is not a channel, and a mention in a comment or a string is not a declaration
    ("ios", "Presentation/HomeViewModel.swift",
     "final class HomeViewModel: ObservableObject {\n  // enum Effect { case back }\n"
     "  @Published private(set) var name = \"enum Effect\"\n  var onDone: (() -> Void)?\n  func load() {}\n}\n",
     ["effects"]),
    # useEffect is React's lifecycle hook, not the Effect segment
    ("react", "presentation/homeViewModel.ts",
     "export function useHomeViewModel() {\n  useEffect(() => {}, []);\n  const output = {\n    name,\n  };\n"
     "  return { output };\n}\n", ["inputs", "effects"]),
    # the unsubscribe subject every Angular class has is not an effect either
    ("angular", "presentation/home.view-model.ts",
     "export class HomeViewModel {\n  private destroy$ = new Subject<void>();\n"
     "  readonly name = this._n.asReadonly();\n  load(): void {\n  }\n}\n", ["effects"]),
    ("android", "ui/HomeViewModel.kt", "class HomeViewModel(private val s: UserService) : ViewModel()\n",
     ["inputs", "outputs", "effects"]),
])
def test_a_missing_segment_is_reported_at_the_declaration(tmp_path, framework, path, code, missing):
    res = judge(tmp_path, "mvvm-ioe-structure", framework, {path: code})
    [v] = res.violations
    assert v.file == path and v.line == code[:code.index("omeViewModel")].count("\n") + 1
    assert v.message.endswith("declares no " + ", no ".join(missing)), v.message


def test_segments_of_a_view_do_not_count_for_its_view_model(tmp_path):
    bare = "class HomeViewModel : ViewModel() {\n  fun load() {}\n}\n"
    res = judge(tmp_path, "mvvm-ioe-structure", "android", {
        "ui/HomeViewModel.kt": bare, "ui/HomeScreen.kt": "sealed interface Effect\ndata class UiState(val a: Int)\n"})
    assert res.violations
    res = judge(tmp_path, "mvvm-ioe-structure", "android",
                {"ui/HomeContract.kt": "sealed interface Effect\ndata class UiState(val a: Int)\n"})
    assert not res.violations


def test_base_classes_and_tests_are_not_view_models(tmp_path):
    res = judge(tmp_path, "mvvm-ioe-structure", "android", {
        "ui/HomeViewModel.kt": KOTLIN, "ui/BaseViewModel.kt": "open class BaseViewModel : ViewModel()\n",
        "ui/PagedViewModel.kt": "abstract class PagedViewModel : ViewModel()\n",
        "src/test/ui/FakeViewModel.kt": "class FakeViewModel : ViewModel()\n"})
    assert state(res) == "pass" and res.files_checked == 1


@pytest.mark.parametrize("framework,path,code,name", [
    ("android", "ui/HomeViewModel.kt",
     "class HomeViewModel : ViewModel() {\n  val name = MutableStateFlow(\"\")\n}\n", "name"),
    ("ios", "Presentation/HomeViewModel.swift",
     "class HomeViewModel: ObservableObject {\n  @Published var name = \"\"\n}\n", "name"),
    ("ios", "Presentation/HomeViewModel.swift",
     "@Observable\nfinal class HomeViewModel {\n  var name = \"\"\n}\n", "name"),
    ("angular", "presentation/home.view-model.ts",
     "export class HomeViewModel {\n  readonly name = signal('');\n}\n", "name"),
    ("angular", "presentation/home.view-model.ts",
     "export class HomeViewModel {\n  private _n = signal('');\n  output = {\n    name: this._n,\n  };\n}\n", "_n"),
    ("vue", "presentation/home.view-model.ts",
     "export function useHomeViewModel() {\n  const name = ref('')\n  return { name }\n}\n", "name"),
    ("react", "presentation/homeViewModel.ts",
     "export function useHomeViewModel() {\n  const [name, setName] = useState('');\n  return { name, setName };\n}\n",
     "setName"),
    ("windows", "ViewModels/HomeViewModel.cs",
     "public class HomeViewModel\n{\n    public class Output\n    {\n        public string Name { get; set; }\n"
     "    }\n}\n", "Name")])
def test_state_the_view_can_write_to_is_a_violation(tmp_path, framework, path, code, name):
    res = judge(tmp_path, "mvvm-ioe-models", framework, {path: code})
    [v] = res.violations
    assert f"'{name}'" in v.message and v.file == path


@pytest.mark.parametrize("framework,path,code", [
    ("android", "ui/HomeViewModel.kt",
     "class HomeViewModel : ViewModel() {\n  val out: StateFlow<Int> = MutableStateFlow(1)\n"
     "  var ui by mutableStateOf(1)\n    private set\n  class Models {\n    val name = MutableStateFlow(\"\")\n  }\n"
     "  fun load() {\n    val local = MutableStateFlow(1)\n  }\n}\n"),
    ("ios", "Presentation/HomeViewModel.swift",
     "@Observable\nfinal class HomeViewModel {\n  private(set) var name = \"\"\n  @ObservationIgnored\n"
     "  var service = 1\n  var title: String { name }\n  var onDone: (() -> Void)?\n  var models = Models()\n}\n"),
    ("angular", "presentation/home.view-model.ts",
     "export class HomeViewModel {\n  models = {\n    name: signal(''),\n  };\n"
     "  readonly output = computed(() => 1);\n}\n")])
def test_models_and_read_only_forms_are_allowed(tmp_path, framework, path, code):
    res = judge(tmp_path, "mvvm-ioe-models", framework, {path: code})
    assert state(res) == "pass", res.violations or res.reason


def test_unrecognised_state_is_not_a_pass(tmp_path):
    res = judge(tmp_path, "mvvm-ioe-models", "rust-desktop", {"crates/arcana-ui/src/pages/home/mod.rs": RUST})
    assert state(res) == "not evaluated" and "pages/home/mod.rs" in res.reason


def test_one_unrecognised_view_model_is_named_in_the_notes(tmp_path):
    res = judge(tmp_path, "mvvm-ioe-models", "android", {
        "ui/HomeViewModel.kt": KOTLIN, "ui/OtherViewModel.kt": "class OtherViewModel : ViewModel()\n"})
    assert state(res) == "pass" and res.files_checked == 1 and "ui/OtherViewModel.kt" in res.notes[0]


# ---------- no view model: not applicable needs proof

@pytest.mark.parametrize("rule", ["mvvm-ioe-structure", "mvvm-ioe-models", "view-no-service"])
def test_a_server_without_screens_is_not_applicable(tmp_path, rule):
    res = judge(tmp_path, rule, "rust", {"src/service/user.rs": "pub struct UserService;\n"})
    assert state(res) == "n/a" and "1 source files" in res.reason


@pytest.mark.parametrize("extra", [
    {"web/src/App.tsx": "export const App = () => null;\n"},
    {"app/AndroidManifest.xml": "<manifest/>\n"},
    {"src/ui.rs": "use egui::Ui;\n"}])
@pytest.mark.parametrize("rule", ["mvvm-ioe-structure", "view-no-service", "cache-4layer", "offline-first"])
def test_choosing_a_backend_profile_does_not_hide_screens(tmp_path, rule, extra):
    res = judge(tmp_path, rule, "rust", {"src/service/user.rs": "pub struct UserService;\n", **extra})
    assert state(res) == "not evaluated"
    assert any(name in res.reason for name in extra)


def test_screens_without_a_view_model_are_not_evaluated(tmp_path):
    res = judge(tmp_path, "mvvm-ioe-structure", "android",
                {"ui/HomeActivity.kt": "class HomeActivity : ComponentActivity() {}\n"})
    assert state(res) == "not evaluated" and "no ViewModel found" in res.reason


def test_an_empty_scan_proves_nothing(tmp_path):
    assert state(judge(tmp_path, "mvvm-ioe-structure", "rust", {"README.md": "x"})) == "not evaluated"


def test_firmware(tmp_path):
    res = judge(tmp_path, "mvvm-ioe-structure", "esp32", {"components/net/mqtt.cpp": "int x;\n"})
    assert state(res) == "n/a"
    res = judge(tmp_path, "mvvm-ioe-structure", "esp32", {"components/ui/HomeView.cpp": "int x;\n"})
    assert state(res) == "not evaluated"


def test_the_views_of_esp32_firmware_are_judged(tmp_path):
    service = {"main/share/service/SensorService.hpp": "class SensorService { public: virtual int read() = 0; };\n"}
    good = {"main/share/view/main/MainView.hpp": '#include "MainViewModel.hpp"\n#include "Ssd1306.hpp"\nclass MainView {};\n',
            "main/share/view/main/MainViewModel.hpp": "class MainViewModel {};\n",
            "main/share/driver/Ssd1306.hpp": "class Ssd1306 {};\n"}
    for rule in ("view-no-service", "layer-direction"):
        assert state(judge(tmp_path / "good", rule, "esp32", service | good)) == "pass"
    bad = good | {"main/share/view/main/MainView.hpp": '#include "SensorService.hpp"\nclass MainView {};\n'}
    assert state(judge(tmp_path / "bad", "view-no-service", "esp32", service | bad)) == "fail"
    upward = good | {"main/share/driver/Ssd1306.hpp": '#include "MainView.hpp"\nclass Ssd1306 {};\n'}
    assert state(judge(tmp_path / "upward", "layer-direction", "esp32", service | upward)) == "fail"
    assert state(judge(tmp_path / "none", "view-no-service", "esp32", service)) == "n/a"


def test_a_toolkit_named_in_documentation_is_not_a_screen(tmp_path):
    code = '"""Counts branches.\n\negui::Ui calls are display code.\n"""\n# and iced::widget too\nX = 1\n'
    res = judge(tmp_path, "mvvm-ioe-structure", "python", {"app/services/a.py": code})
    assert state(res) == "n/a"
    # code after the docstring is still read
    res = judge(tmp_path, "mvvm-ioe-structure", "python", {"app/services/a.py": code + "import tkinter\n"})
    assert state(res) == "not evaluated"


@pytest.mark.parametrize("state_code,missing", [
    ("pub name: String", False), ("name: String", True)])
def test_public_state_is_the_output_of_a_rust_view_model(tmp_path, state_code, missing):
    code = ("pub enum Input { Load }\npub enum Effect { Back }\npub struct ViewModel {\n    " + state_code + ",\n}\n"
            "impl ViewModel {\n    pub fn on(&mut self, i: Input) -> Vec<Effect> { vec![] }\n}\n")
    res = judge(tmp_path, "mvvm-ioe-structure", "rust-desktop", {"crates/arcana-ui/src/pages/home/mod.rs": code})
    assert bool(res.violations) is missing
