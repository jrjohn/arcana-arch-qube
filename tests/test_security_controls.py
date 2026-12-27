"""Rule 07: each defect is caught, and the correct way of writing the same thing is not."""
import pytest

from tests.static_rules import judge, state

DEFECTS = [
    ("rust", "src/a.rs", "let c = b.danger_accept_invalid_certs(true);", "let c = b.danger_accept_invalid_certs(false);"),
    ("python", "app/a.py", "requests.get(u, verify=False)", "requests.get(u, verify=ca_path)"),
    ("go", "internal/a.go", "tls.Config{InsecureSkipVerify: true}", "tls.Config{MinVersion: tls.VersionTLS13}"),
    ("nodejs", "src/a.ts", "new Agent({ rejectUnauthorized: false })", "new Agent({ rejectUnauthorized: true })"),
    ("android", "data/a.kt", "override fun checkServerTrusted(c: Array<X509Certificate>, a: String) {}",
     "override fun checkServerTrusted(c: Array<X509Certificate>, a: String) { tm.checkServerTrusted(c, a) }"),
    ("ios", "swift/a.swift", "done(.useCredential, URLCredential(trust: t))",
     "if SecTrustEvaluateWithError(t, nil) { done(.useCredential, URLCredential(trust: t)) }"),
    ("android", "data/a.kt", 'val u = "http://api.acme.com/v1"', 'val u = "https://api.acme.com/v1"'),
    ("android", "AndroidManifest.xml", '<application android:usesCleartextTraffic="true"/>',
     '<application android:usesCleartextTraffic="false"/>'),
    ("ios", "ios/Info.plist", "<key>NSAllowsArbitraryLoads</key>\n<true/>", "<key>NSAllowsLocalNetworking</key>\n<true/>"),
    ("react", "presentation/a.tsx", "<p dangerouslySetInnerHTML={{ __html: x }} />",
     "<p dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(x) }} />"),
    ("springboot", "src/main/java/S.java", "http.csrf(c -> c.disable());",
     "http.csrf(c -> c.disable()).sessionManagement(s -> s.sessionCreationPolicy(STATELESS));"),
    ("go", "internal/a.go", 'C{AllowOrigins: []string{"*"}, AllowCredentials: true}',
     'C{AllowOrigins: []string{"*"}, AllowCredentials: false}'),
    ("python", "app/a.py", "h = hashlib.md5(password.encode())", "h = hashlib.md5(file_bytes)  # etag, not a password"),
]


@pytest.mark.parametrize("framework,path,bad,good", DEFECTS)
def test_defect_and_its_correct_form(tmp_path, framework, path, bad, good):
    # a source file next to the config files, so the scan is never empty
    base = {"src/z.rs": "", "app/z.py": "", "kt/z.kt": "class Z\n", "swift/z.swift": "struct Z {}\n"}
    res = judge(tmp_path, "security-defense-in-depth", framework, {**base, path: bad + "\n"})
    assert [(v.file, v.line) for v in res.violations] == [(path, 1)]
    res = judge(tmp_path, "security-defense-in-depth", framework, {path: good + "\n"})
    assert state(res) == "pass", res.violations


@pytest.mark.parametrize("line", [
    'let a = "http://127.0.0.1:8080";', 'let a = "http://localhost/x";', 'let a = "http://redis:6379";',
    'let ns = "http://www.w3.org/2000/svg";', 'let ok = u.starts_with("http://");',
    'let u = format!("http://{}:{}", h, p);', '// see "http://old.acme.com/doc"', 'let a = 1; // verify=False'])
def test_ordinary_code_is_not_a_defect(tmp_path, line):
    assert state(judge(tmp_path, "security-defense-in-depth", "rust", {"src/a.rs": line + "\n"})) == "pass"


def test_test_code_may_talk_to_a_self_signed_server(tmp_path):
    res = judge(tmp_path, "security-defense-in-depth", "rust", {
        "src/a.rs": "struct A;\n", "tests/e2e.rs": "b.danger_accept_invalid_certs(true);\n"})
    assert state(res) == "pass"


def test_a_server_needs_authentication_and_validation(tmp_path):
    handler = "let r = Router::new();\nasync fn add(Json(b): Json<AddRequest>) {}\n"
    res = judge(tmp_path, "security-defense-in-depth", "rust", {"src/controller/a.rs": handler})
    assert [v.message[:10] for v in res.violations] == ["No authent", "No input v"]
    res = judge(tmp_path, "security-defense-in-depth", "rust", {
        "src/middleware/auth.rs": "fn authenticate(jwt: &str) {}\n",
        "src/dto/a.rs": "#[derive(Validate)]\nstruct AddRequest;\nfn f(a: AddRequest) { a.validate(); }\n"})
    assert state(res) == "pass"


def test_the_result_says_what_was_not_checked(tmp_path):
    res = judge(tmp_path, "security-defense-in-depth", "rust", {"src/a.rs": "struct A;\n"})
    assert any(n.startswith("checked: TLS") for n in res.notes)
    assert any("does not arise" in n for n in res.notes)
    assert res.notes[-1].startswith("NOT checked:") and "hard-coded secrets" in res.notes[-1]


PLIST = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"\n'
         '  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>\n%s\n</dict></plist>\n')
MANIFEST = ('<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
            '    xmlns:acme="http://acme.com/apk/res"\n'
            "    xsi:schemaLocation='http://maven.acme.com/a http://maven.acme.com/a.xsd'>\n%s\n</manifest>\n")
CONFIGS = [("ios", "ios/Info.plist", PLIST), ("android", "AndroidManifest.xml", MANIFEST)]


@pytest.mark.parametrize("framework,path,text", CONFIGS)
def test_an_address_that_only_names_a_format_is_not_a_connection(tmp_path, framework, path, text):
    res = judge(tmp_path, "security-defense-in-depth", framework,
                {"kt/z.kt": "class Z\n", path: text % ""} if framework == "android" else
                {"swift/z.swift": "struct Z {}\n", path: text % ""})
    assert res.files_checked == 2 and state(res) == "pass", res.violations


@pytest.mark.parametrize("framework,path,text,line", [
    ("ios", "ios/Info.plist", PLIST, "<key>API</key><string>http://api.acme.com/v1</string>"),
    ("ios", "ios/Info.plist", PLIST, "<key>NSAllowsArbitraryLoads</key><true/>"),
    ("ios", "ios/Info.plist", PLIST, "<key>A</key><string>http://www.apple.com/feed</string>"),
    ("android", "AndroidManifest.xml", MANIFEST, '<meta-data android:value="http://api.acme.com/v1"/>'),
    ("android", "AndroidManifest.xml", MANIFEST, '<application android:usesCleartextTraffic="true"/>'),
])
def test_a_real_defect_after_the_format_names_is_still_found(tmp_path, framework, path, text, line):
    res = judge(tmp_path, "security-defense-in-depth", framework,
                {"kt/z.kt": "class Z\n", "swift/z.swift": "struct Z {}\n", path: text % line})
    whole = text % line
    assert [(v.file, v.line) for v in res.violations] == [(path, whole[:whole.index(line)].count("\n") + 1)]


def test_an_external_entity_in_a_doctype_is_still_an_address(tmp_path):
    xml = '<!DOCTYPE r [\n<!ENTITY x SYSTEM "http://files.acme.com/x">\n]>\n<r/>\n'
    res = judge(tmp_path, "security-defense-in-depth", "ios", {"swift/z.swift": "struct Z {}\n", "ios/Info.plist": xml})
    assert [v.line for v in res.violations] == [2]
