"""Rule 20: handlers name DTOs, never an Entity, in what they take and return."""
import pytest

from tests.static_rules import judge, state

CASES = {
    "springboot": ({"src/main/java/com/a/entity/User.java": "@Entity\npublic class User {}\n"},
                   "src/main/java/com/a/controller/UserController.java",
                   "@RestController\npublic class UserController {\n  @GetMapping\n"
                   "  public ResponseEntity<UserResponse> get(@AuthenticationPrincipal User user, @Valid @RequestBody "
                   "UserRequest r) {\n    return null;\n  }\n}\n",
                   "@RestController\npublic class UserController {\n  @GetMapping\n"
                   "  public ResponseEntity<List<User>> all() {\n    return null;\n  }\n}\n"),
    "rust": ({"src/entity/user.rs": "pub struct User { pub id: i64 }\n"}, "src/handler/user.rs",
             "use axum::Json;\npub async fn get(Json(r): Json<CreateUserRequest>) -> Json<UserResponse> { todo!() }\n",
             "use axum::Json;\npub async fn get() -> Json<User> { todo!() }\n"),
    "go": ({"internal/entity/user.go": "package entity\ntype User struct { ID int }\n"}, "internal/controller/user.go",
           "package controller\nimport \"github.com/gin-gonic/gin\"\nfunc (c *UserController) Get(x *gin.Context) {\n"
           "  x.JSON(200, response.User{})\n}\n",
           "package controller\nimport \"github.com/gin-gonic/gin\"\nfunc (c *UserController) Get(x *gin.Context) {\n"
           "  x.JSON(200, entity.User{})\n}\n"),
    "python": ({"app/models/user.py": "class User(db.Model):\n    id = db.Column(db.Integer)\n"},
               "app/controllers/user.py",
               "from fastapi import APIRouter\n@router.get('/u', response_model=UserResponse)\ndef get(b: UserCreateRequest):\n"
               "    pass\n",
               "from fastapi import APIRouter\n@router.get('/u', response_model=User)\ndef get():\n    pass\n"),
}


@pytest.mark.parametrize("framework", CASES)
def test_dto_passes_and_entity_fails(tmp_path, framework):
    entity, path, good, bad = CASES[framework]
    res = judge(tmp_path, "controller-uses-dto", framework, {**entity, path: good})
    assert state(res) == "pass", res.violations or res.reason
    [v] = judge(tmp_path, "controller-uses-dto", framework, {path: bad}).violations
    assert v.line > 1 and "Entity 'User'" in v.message


def test_neither_dto_nor_entity_is_not_a_pass(tmp_path):
    res = judge(tmp_path, "controller-uses-dto", "rust",
                {"src/handler/h.rs": "use axum::Json;\npub async fn get() -> Json<Value> { todo!() }\n"})
    assert state(res) == "not evaluated" and "h.rs" in res.reason


def test_a_command_line_tool_has_no_handlers(tmp_path):
    files = {"app/controllers/scan.py": "import click\n@click.command()\ndef scan():\n    pass\n",
             "app/services/scan.py": "def run():\n    pass\n"}
    assert state(judge(tmp_path, "controller-uses-dto", "python", files)) == "n/a"
    # a tool that looks for axum handlers mentions axum without using it
    files["app/services/find.py"] = 'PATTERN = r"axum::extract::Path"\n'
    assert state(judge(tmp_path, "controller-uses-dto", "python", files)) == "n/a"
    # one web import and the claim is gone
    files["app/services/web.py"] = "from flask import Flask\n"
    assert state(judge(tmp_path, "controller-uses-dto", "python", files)) == "not evaluated"


def test_a_plugin_that_only_answers_its_host_has_no_handlers(tmp_path):
    plugin = {"src/main/java/com/a/controller/CodeAuthenticator.java":
              "import jakarta.ws.rs.core.Response;\npublic class CodeAuthenticator implements Authenticator {\n"
              "  public void action(AuthenticationFlowContext context) {\n    context.challenge(form());\n  }\n}\n"}
    assert state(judge(tmp_path, "controller-uses-dto", "springboot", plugin)) == "n/a"


@pytest.mark.parametrize("framework_import", [
    "jakarta.ws.rs.GET", "jakarta.ws.rs.*", "javax.ws.rs.Path", "jakarta.servlet.http.HttpServlet",
    "org.springframework.web.bind.annotation.GetMapping"])
def test_one_endpoint_and_the_plugin_must_be_judged(tmp_path, framework_import):
    files = {"src/main/java/com/a/controller/Codes.java":
             f"import {framework_import};\npublic class Codes {{\n  public Map all(Context c) {{\n    return null;\n  }}\n}}\n"}
    assert state(judge(tmp_path, "controller-uses-dto", "springboot", files)) == "not evaluated"
