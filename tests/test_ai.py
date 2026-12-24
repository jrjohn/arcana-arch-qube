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
