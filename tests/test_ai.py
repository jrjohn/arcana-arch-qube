"""Test AI module (response parser, prompt)."""
from arch_qube.mappers.ai_verdict_mapper import _extract_json, parse_ai_response
from arch_qube.services.checks.review_prompt import SYSTEM_PROMPT


def test_parse_compliant_response():
    response = '{"compliant": true, "violations": []}'
    violations = parse_ai_response(response, "test.ts")
    assert len(violations) == 0


def test_parse_violation_response():
    response = '''{
        "compliant": false,
        "violations": [
            {"line": 5, "description": "Bad import", "suggestion": "Fix it"}
        ]
    }'''
    violations = parse_ai_response(response, "test.ts")
    assert len(violations) == 1
    assert violations[0].file == "test.ts"
    assert violations[0].line == 5
    assert "Bad import" in violations[0].message


def test_parse_markdown_wrapped_json():
    response = '''Here is my analysis:
```json
{"compliant": false, "violations": [{"line": 10, "description": "issue"}]}
```
    '''
    violations = parse_ai_response(response, "src/app.ts")
    assert len(violations) == 1
    assert violations[0].line == 10


def test_parse_invalid_json_returns_empty():
    violations = parse_ai_response("this is not json", "test.ts")
    assert len(violations) == 0


def test_extract_json_direct():
    result = _extract_json('{"key": "value"}')
    assert result == {"key": "value"}


def test_extract_json_from_fences():
    result = _extract_json('```json\n{"key": "value"}\n```')
    assert result == {"key": "value"}


def test_system_prompt_has_json_schema():
    assert "compliant" in SYSTEM_PROMPT
    assert "violations" in SYSTEM_PROMPT


# ---- the whole AI stage, with a stand-in for the Claude client

def _project(root):
    (root / "app" / "controllers").mkdir(parents=True)
    (root / "app" / "controllers" / "a.py").write_text("A = 1\n")
    (root / "app" / "controllers" / "big.py").write_text("B = 1\n" * 10_000)  # over the size limit
    (root / "app" / "loose.py").write_text("C = 1\n")  # in no layer
    return root


def _scan(root, reply, monkeypatch):
    from arch_qube.di_container import DIContainer
    from arch_qube.dao.claude_dao import ClaudeDao
    from arch_qube.dto.scan_dto import ScanRequest

    class FakeClaude(ClaudeDao):
        prompts = []

        def connect(self, api_key):
            return True

        def complete(self, model, system, user):
            self.prompts.append(user)
            return reply()

    monkeypatch.chdir(root)  # the verdict cache is kept here
    di = DIContainer()
    di.claude_dao = FakeClaude()
    gate = di.quality_gate_service
    outcome = gate.run(gate.plan(ScanRequest(root, "python", root / "out", [], use_ai=True, api_key="k")))
    return outcome, FakeClaude.prompts


def test_ai_findings_reach_the_report(tmp_path, monkeypatch):
    from arch_qube.dao.claude_dao import ClaudeReply
    bad = '{"compliant": false, "violations": [{"line": 1, "description": "leaks an entity"}]}'
    outcome, prompts = _scan(_project(tmp_path), lambda: ClaudeReply(bad, 10, 5), monkeypatch)
    dto = next(r for r in outcome.report.rules if r.rule_id == "controller-uses-dto")  # an AI-only rule
    assert dto.evaluated and dto.compliance == 0.0
    assert [(v.file, v.message, v.check_type) for v in dto.violations] == [("controllers/a.py", "leaks an entity", "ai")]
    assert outcome.ai_stats.api_calls == len(prompts) > 0
    assert not any("big.py" in p or "loose.py" in p for p in prompts)


def test_a_failing_api_call_skips_the_file_and_not_the_scan(tmp_path, monkeypatch):
    def refuse():
        raise RuntimeError("quota")
    outcome, prompts = _scan(_project(tmp_path), refuse, monkeypatch)
    dto = next(r for r in outcome.report.rules if r.rule_id == "controller-uses-dto")
    assert prompts and not dto.evaluated and outcome.ai_stats.api_calls == 0


def test_a_reply_without_text_is_no_verdict_and_is_not_cached(tmp_path, monkeypatch):
    from arch_qube.dao.claude_dao import ClaudeReply
    outcome, _ = _scan(_project(tmp_path), lambda: ClaudeReply(None, 10, 0), monkeypatch)
    dto = next(r for r in outcome.report.rules if r.rule_id == "controller-uses-dto")
    assert not dto.evaluated and outcome.ai_stats.input_tokens > 0
    assert not (tmp_path / ".arch-qube-cache").exists()
