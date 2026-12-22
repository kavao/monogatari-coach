from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import ci_local_check as ci  # noqa: E402

GOOD = "VALUE: int = 1\n"
BAD = 'VALUE: int = "型が違う"\n'
PYPROJECT = '[tool.pytest.ini_options]\ntestpaths = ["tools/tests"]\n'
ZERO = "0" * 40


def _git(repo: Path, *args: str) -> str:
    options = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    done = subprocess.run(
        ["git", *options, *args], cwd=repo, env=ci.clean_env(), capture_output=True, text=True, encoding="utf-8"
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def _write(repo: Path, name: str, text: str) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _commit(repo: Path, text: str) -> str:
    _write(repo, "tools/sample.py", text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "c")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """日本語と空白を含むパスに、小さなリポジトリと一時フォルダの置き場を作る。"""
    temporary = tmp_path / "一時 置き場"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    path = tmp_path / "作品 置き場"
    path.mkdir()
    _git(path, "init", "-q")
    _write(path, "pyproject.toml", PYPROJECT)
    _write(path, "pyrightconfig.json", json.dumps({"include": ["tools"], "exclude": ["tools/tests"]}))
    _commit(path, GOOD)
    return path


def _leftovers() -> list[Path]:
    return list(Path(tempfile.gettempdir()).iterdir())


def _fake_pyright(monkeypatch: pytest.MonkeyPatch, bad_versions: tuple[str, ...] = ci.PYTHON_VERSIONS) -> list[str]:
    """書き出した内容に「型が違う」があれば、指定した版でだけ失敗する。"""
    checked: list[str] = []

    def check(tree: Path, python: str, version: str) -> ci.Result:
        text = (tree / "tools/sample.py").read_text(encoding="utf-8")
        checked.append(text)
        return ci.Result(version, not (text == BAD and version in bad_versions), "")

    monkeypatch.setattr(ci, "check_pyright", check)
    return checked


def _push(repo: Path, monkeypatch: pytest.MonkeyPatch, *lines: str) -> int:
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{line}\n" for line in lines)))
    return ci.main(["--pre-push"], root=repo)


def test_staged_type_error_is_detected_by_real_pyright(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(repo, "tools/sample.py", BAD)
    _git(repo, "add", "-A")
    assert ci.main([], root=repo) == 1
    output = capsys.readouterr().out
    assert "tools/sample.py:1:" in output
    assert output.count("エラー1件・検査1ファイル") == 2
    assert _leftovers() == []


def test_real_pyright_passes_and_cleans_up(repo: Path) -> None:
    assert ci.main(["--ref", "HEAD"], root=repo) == 0
    assert _leftovers() == []


def test_real_pyright_with_no_files_is_failure(repo: Path) -> None:
    (repo / "tools/sample.py").unlink()
    assert not ci.check_pyright(repo, sys.executable, "3.11").ok


def test_staged_side_is_checked_when_worktree_differs(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checked = _fake_pyright(monkeypatch)
    _write(repo, "tools/sample.py", BAD)
    _git(repo, "add", "-A")
    _write(repo, "tools/sample.py", GOOD)
    _write(repo, "tools/new.py", GOOD)
    assert ci.main(["--staged"], root=repo) == 1
    assert checked == [BAD, BAD]
    assert "ステージしていない変更が2件" in capsys.readouterr().out


def test_ref_checks_the_given_commit(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_pyright(monkeypatch)
    bad = _commit(repo, BAD)
    _commit(repo, GOOD)
    assert ci.main(["--ref", bad], root=repo) == 1
    assert ci.main(["--ref", "HEAD"], root=repo) == 0


@pytest.mark.parametrize("version", ci.PYTHON_VERSIONS)
def test_one_failing_version_fails_the_whole(repo: Path, monkeypatch: pytest.MonkeyPatch, version: str) -> None:
    _fake_pyright(monkeypatch, (version,))
    _commit(repo, BAD)
    assert ci.main(["--ref", "HEAD"], root=repo) == 1


@pytest.mark.parametrize(
    ("code", "output"),
    [
        (1, "No module named pyright"),
        (0, ""),
        (0, json.dumps({"summary": {"filesAnalyzed": 0, "errorCount": 0}, "generalDiagnostics": []})),
        (1, json.dumps({"summary": {"filesAnalyzed": 5, "errorCount": 0}, "generalDiagnostics": []})),
    ],
)
def test_broken_pyright_is_not_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code: int, output: str
) -> None:
    monkeypatch.setattr(ci, "run", lambda command, cwd: ci.Completed(code, output, ""))
    assert not ci.check_pyright(tmp_path, "python", "3.11").ok


def test_unlaunchable_command_fails_and_cleans_up(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ci, "describe_tools", lambda root, python: "")
    monkeypatch.setattr(ci, "venv_python", lambda root: str(repo / "存在しない python"))
    assert ci.main([], root=repo) == 1
    assert _leftovers() == []


def test_unknown_ref_is_failure(repo: Path) -> None:
    assert ci.main(["--ref", "no-such-ref"], root=repo) == 1


def test_lock_difference_is_warned(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_pyright(monkeypatch)
    _write(repo, "uv.lock", "version = 1\n")
    assert ci.main(["--ref", "HEAD"], root=repo) == 0
    assert "uv.lock が違います" in capsys.readouterr().out


def test_push_stops_when_one_branch_is_bad(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checked = _fake_pyright(monkeypatch)
    good = _git(repo, "rev-parse", "HEAD")
    bad = _commit(repo, BAD)
    _commit(repo, GOOD)
    lines = [f"refs/heads/a {bad} refs/heads/a {ZERO}", f"refs/heads/b {good} refs/heads/b {ZERO}"]
    assert _push(repo, monkeypatch, *lines) == 1
    assert sorted(checked) == sorted([BAD, BAD, GOOD, GOOD])


def test_push_checks_same_commit_once(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checked = _fake_pyright(monkeypatch)
    head = _git(repo, "rev-parse", "HEAD")
    lines = [f"refs/heads/{name} {head} refs/heads/{name} {ZERO}" for name in ("a", "b")]
    assert _push(repo, monkeypatch, *lines) == 0
    assert len(checked) == len(ci.PYTHON_VERSIONS)


def test_push_skips_deletion_and_tags(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checked = _fake_pyright(monkeypatch)
    bad = _commit(repo, BAD)
    lines = [f"(delete) {ZERO} refs/heads/a {bad}", f"refs/tags/v1 {bad} refs/tags/v1 {ZERO}"]
    assert _push(repo, monkeypatch, *lines) == 0
    assert checked == []


def test_unreadable_push_line_is_failure(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _push(repo, monkeypatch, "壊れた行") == 1


def test_full_runs_pytest_on_exported_code(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _fake_pyright(monkeypatch)
    monkeypatch.setattr(ci, "check_lock", lambda tree: ci.Result("lock", True, ""))
    _write(
        repo,
        "tools/tests/test_sample.py",
        "from pathlib import Path\n\n\ndef test_value():\n"
        "    assert '1' in (Path(__file__).parents[1] / 'sample.py').read_text(encoding='utf-8')\n",
    )
    _commit(repo, "VALUE: int = 2\n")
    _write(repo, "tools/sample.py", GOOD)
    # 作業フォルダでは直っていても、コミットした側の失敗を報告する
    assert ci.main(["--ref", "HEAD", "--full"], root=repo) == 1
    assert "失敗1件" in capsys.readouterr().out
    _git(repo, "add", "-A")
    assert ci.main(["--staged", "--full"], root=repo) == 0
    assert _leftovers() == []


def test_full_without_tests_is_failure(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_pyright(monkeypatch)
    assert ci.main(["--full"], root=repo) == 1


def test_shards_cover_every_test_file_once() -> None:
    files = ci.find_test_files(ROOT)
    shards = ci.split_shards(files, ci.PYTEST_SHARDS)
    assert len(shards) == ci.PYTEST_SHARDS
    assert sorted(name for shard in shards for name in shard) == files
    assert "tools/tests/test_ci_local_check.py" in files
    assert any(name.startswith("tools/manga_prompt_ir/tests/") for name in files)


def test_versions_match_ci_matrix() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    matrix = workflow.split("python-version:", 1)[1].split("steps:", 1)[0]
    assert tuple(line.split('"')[1] for line in matrix.splitlines() if '"' in line) == ci.PYTHON_VERSIONS
