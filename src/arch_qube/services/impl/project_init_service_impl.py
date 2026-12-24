from __future__ import annotations

from arch_qube.dto.init_dto import Change, InitRequest, InitResult
from arch_qube.repositories.workspace_repository import WorkspaceRepository
from arch_qube.services.project_init_service import ProjectInitService

_PRE_COMMIT_HOOK = """\
#!/bin/sh
# Architecture Qube pre-commit hook
arch-qube scan . --framework {framework} --no-ai --ci --diff-only
"""

_ARCH_QUBE_CONFIG = """\
# arch-qube.yaml — project-level configuration
framework: {framework}
threshold: 95
# rules_dir: ./custom-rules    # uncomment to add custom rules
# no_ai: true                  # uncomment to disable AI analysis
"""

_IGNORED = "arch-qube-reports/\n.arch-qube-cache/\n"


class ProjectInitServiceImpl(ProjectInitService):
    def __init__(self, workspace: WorkspaceRepository) -> None:
        self._workspace = workspace

    def initialize(self, request: InitRequest) -> InitResult:
        config = self._workspace.save_config(
            request.project, _ARCH_QUBE_CONFIG.format(framework=request.framework))
        return InitResult(config, self._ignore_outputs(request), self._install_hook(request))

    def _ignore_outputs(self, request: InitRequest) -> Change:
        current = self._workspace.read_gitignore(request.project)
        if current is None:
            self._workspace.add_to_gitignore(request.project, _IGNORED)
            return Change.CREATED
        if "arch-qube-reports" in current:
            return Change.UNCHANGED
        self._workspace.add_to_gitignore(request.project, "\n# Architecture Qube\n" + _IGNORED)
        return Change.UPDATED

    def _install_hook(self, request: InitRequest) -> bool | None:
        if not request.install_hook:
            return None
        return self._workspace.save_pre_commit_hook(
            request.project, _PRE_COMMIT_HOOK.format(framework=request.framework))
