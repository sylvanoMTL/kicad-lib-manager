"""Text checks of .github/workflows/release.yml (Phase 21, PKG-05): no YAML library, only the lines that matter."""

import re

from runfixtures import REPO_ROOT

WORKFLOW = REPO_ROOT / ".github" / "workflows" / "release.yml"
CHECK_SCRIPT = REPO_ROOT / "scripts" / "check_installer.py"


def _text() -> str:
    """The workflow without its comment lines: a commented-out line must not satisfy a check."""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def _job(text: str, name: str) -> str:
    """The block of one job: from its `  name:` line to the next job or the end."""
    match = re.search(rf"(?ms)^  {re.escape(name)}:\s*\n(.*?)(?=^  [A-Za-z_-]+:\s*$|\Z)", text)
    assert match, f"job {name!r} not found"
    return match.group(0)


def _position(text: str, needle: str) -> int:
    """Where the needle is; it must occur exactly once, so a second copy cannot stand in for the real step."""
    assert text.count(needle) == 1, f"{needle!r} must occur exactly once, found {text.count(needle)}"
    return text.index(needle)


def _regex_position(text: str, pattern: str) -> int:
    found = list(re.finditer(pattern, text))
    assert len(found) == 1, f"{pattern!r} must match exactly once, found {len(found)}"
    return found[0].start()


def _steps(block: str) -> list[str]:
    """The text of each list item (each step) of a job."""
    return re.split(r"(?m)^\s*- ", block)[1:]


def _step_with(block: str, needle: str) -> str:
    found = [step for step in _steps(block) if needle in step]
    assert len(found) == 1, f"{needle!r} must be in exactly one step, found {len(found)}"
    return found[0]


def test_triggers_are_v_tags_and_manual_runs():
    text = _text()
    assert re.search(r'(?m)^on:\s*\n\s+push:\s*\n\s+tags: \["v\*"\]\s*$', text)
    assert re.search(r"(?m)^\s+workflow_dispatch:\s*$", text)
    for forbidden in ("branches", "pull_request", "pull_request_target", "schedule"):
        assert forbidden not in text, forbidden


def test_only_the_release_job_can_write():
    text = _text()
    assert re.search(r"(?m)^permissions:\s*\n\s+contents: read\s*$", text)
    assert text.count("contents: write") == 1
    assert "contents: write" in _job(text, "release")
    assert "write" not in _job(text, "build")
    assert "write-all" not in text
    assert len(re.findall(r"(?m)^\s*[\w-]+:\s*write\s*$", text)) == 1


def test_actions_are_pinned_by_major_tag():
    text = _text()
    used = []
    for line in text.splitlines():
        if "uses:" in line:
            assert re.search(r"uses: actions/[a-z-]+@v\d+\s*$", line), line
            used.append(line.split("uses:")[1].strip())
    assert sorted(used) == sorted([
        "actions/checkout@v7", "actions/setup-python@v7", "actions/upload-artifact@v7", "actions/download-artifact@v8",
    ])


def test_build_job_has_time_and_no_cache():
    text = _text()
    build = _job(text, "build")
    assert len(re.findall(r"(?m)^\s*timeout-minutes: 45\s*$", build)) == 1
    assert re.search(r"(?m)^\s*runs-on: windows-latest\s*$", build)
    # a restored cache is one more input that could be poisoned: not even the word may appear
    assert "cache" not in text.lower()
    assert "cache:" not in text and "actions/cache" not in text


def test_release_job_runs_only_for_a_pushed_tag():
    release = _job(_text(), "release")
    condition = re.search(r"(?m)^\s*if:\s*(.+)$", release)
    assert condition, "the release job needs an if: line"
    assert "github.event_name == 'push'" in condition.group(1)
    assert "startsWith(github.ref, 'refs/tags/v')" in condition.group(1)
    assert re.search(r"(?m)^\s*needs: build\s*$", release)
    assert re.search(r"(?m)^\s*runs-on: ubuntu-latest\s*$", release)
    assert re.search(r"(?m)^\s*timeout-minutes: 10\s*$", release)
    # the build job has no such condition: a manual run builds and checks but publishes nothing
    assert "if:" not in _job(_text(), "build")


def test_build_job_order():
    build = _job(_text(), "build")
    order = [
        _position(build, "git config --global core.autocrlf false"),
        _position(build, "actions/checkout@"),
        _position(build, "actions/setup-python@"),
        _position(build, "python -m pip install -r requirements-dev.txt"),
        _position(build, "python -m pytest"),
        _position(build, "--print-version"),
        _position(build, "choco install nsis --version=3.13.0"),
        _position(build, "name: Build the installer"),
        _regex_position(build, r"(?m)python scripts/check_installer\.py\s*$"),
        _position(build, "name: Hide Git"),
        _position(build, "python scripts/check_installer.py --git-hidden"),
        _position(build, "actions/upload-artifact@"),
    ]
    assert order == sorted(order), order
    assert re.search(r'(?m)^\s*python-version: "3\.14"\s*$', _step_with(build, "actions/setup-python@"))


def test_tag_must_equal_the_version():
    text = _text()
    build, release = _job(text, "build"), _job(text, "release")
    assert 'python scripts/build_installer.py --expect-tag "$GITHUB_REF_NAME"' in build
    assert "GITHUB_REF_TYPE" in _step_with(build, "name: Build the installer")
    assert _position(release, 'test "$GITHUB_REF_NAME" = "v$VERSION"') < _position(release, "gh release create")
    assert "VERSION: ${{ needs.build.outputs.version }}" in release
    assert "version=$(python scripts/build_installer.py --print-version)" in _step_with(build, "id: version")


def test_checksum_is_checked_before_publishing():
    release = _job(_text(), "release")
    assert _position(release, 'sha256sum -c "KiCad-Library-Manager-$VERSION-setup.exe.sha256"') < _position(release, "gh release create")


def test_existing_release_is_never_replaced():
    text = _text()
    release = _job(text, "release")
    view = _position(release, 'gh release view "$GITHUB_REF_NAME" --repo "$GITHUB_REPOSITORY"')
    create = _position(release, "gh release create")
    assert view < create
    between = release[view:create]
    assert "exit 1" in between
    for forbidden in ("--clobber", "gh release upload", "gh release edit", "gh release delete"):
        assert forbidden not in text, forbidden


def test_publish_uses_verify_tag_and_the_notes():
    step = _step_with(_job(_text(), "release"), "gh release create")
    assert "--verify-tag" in step
    assert "--notes-file release-notes.md" in step
    assert '"KiCad-Library-Manager-$VERSION-setup.exe"' in step
    assert '"KiCad-Library-Manager-$VERSION-setup.exe.sha256"' in step
    assert '--title "KiCad Library Manager $VERSION"' in step
    assert '--repo "$GITHUB_REPOSITORY"' in step


def test_nothing_risky():
    text = _text()
    for forbidden in ("pull_request_target", "secrets.", "write-all"):
        assert forbidden not in text, forbidden
    assert text.count("GH_TOKEN: ${{ github.token }}") == 2  # the check step and the publish step, both of the release job
    release, build = _job(text, "release"), _job(text, "build")
    assert release.count("GH_TOKEN: ${{ github.token }}") == 2
    assert "GH_TOKEN" not in build and "github.token" not in build
    assert "if-no-files-found: error" in _step_with(build, "actions/upload-artifact@")
    upload = _step_with(build, "actions/upload-artifact@")
    for wanted in ("dist/KiCad-Library-Manager-*-setup.exe", "dist/KiCad-Library-Manager-*-setup.exe.sha256", "dist/release-notes.md"):
        assert wanted in upload, wanted


def test_no_bash_after_git_is_hidden():
    build = _job(_text(), "build")
    hidden = build[_position(build, "name: Hide Git"):]
    assert "shell: bash" not in hidden
    assert "shell: pwsh" in _step_with(build, "name: Hide Git")
    # the checks themselves run in the default shell, never in a Git Bash that lives in the hidden folder
    assert "shell:" not in _step_with(build, "python scripts/check_installer.py --git-hidden")


def test_installer_check_script_exists_with_its_flag():
    source = CHECK_SCRIPT.read_text(encoding="utf-8")
    assert re.search(r'add_argument\(\s*"--git-hidden"', source)
