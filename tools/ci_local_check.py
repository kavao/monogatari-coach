"""CI と同じ条件の検査を、push する前に手元で実行する。

検査する版（ステージ済みの内容、または指定コミット）の追跡ファイルだけを一時フォルダへ
書き出して検査する。git の追跡対象外のファイル（`_how_to/` など）は CI に無いので検査に入らない。
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# .github/workflows/ci.yml の matrix と合わせる
PYTHON_VERSIONS = ("3.11", "3.14")
PYTEST_SHARDS = 6
CHECKED_PATHS = ("tools", "pyproject.toml", "pyrightconfig.json", "uv.lock")
# 作業フォルダの設定やコードが検査へ混ざる原因になる環境変数
DROPPED_ENV = {"PYTHONPATH", "PYTEST_ADDOPTS", "PYRIGHT_PYTHON_FORCE_VERSION", "VIRTUAL_ENV"}


class CheckError(Exception):
    """検査を実行できなかった。成功扱いにしない。"""


@dataclass
class Result:
    name: str
    ok: bool
    summary: str
    details: list[str] = field(default_factory=list)


@dataclass
class Completed:
    returncode: int
    stdout: str
    stderr: str


def clean_env() -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("GIT_") and key.upper() not in DROPPED_ENV
    }
    env["PYRIGHT_PYTHON_IGNORE_WARNINGS"] = "1"
    return env


def decode(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode(sys.getfilesystemencoding() if os.name != "nt" else "mbcs", errors="replace")


def run(command: Sequence[str], cwd: Path) -> Completed:
    try:
        done = subprocess.run(
            list(command), cwd=cwd, env=clean_env(), stdin=subprocess.DEVNULL, capture_output=True, check=False
        )
    except OSError as error:
        raise CheckError(f"{command[0]} を起動できません: {error}") from error
    return Completed(done.returncode, decode(done.stdout), decode(done.stderr))


def git(root: Path, *args: str) -> str:
    done = run(["git", *args], root)
    if done.returncode:
        raise CheckError(f"git {args[0]} に失敗しました: {done.stderr.strip()}")
    return done.stdout.strip()


def resolve_commit(root: Path, ref: str) -> str:
    return git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")


def venv_python(root: Path) -> str:
    for relative in ("Scripts/python.exe", "bin/python"):
        candidate = root / ".venv" / relative
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def find_uv() -> str | None:
    return os.environ.get("UV") or shutil.which("uv")


# --- 書き出し -----------------------------------------------------------------


def export_tree(root: Path, treeish: str, destination: Path) -> None:
    """改行変換を CI（autocrlf なし）に合わせて、追跡ファイルだけを書き出す。"""
    command = ["git", "-c", "core.autocrlf=false", "archive", "--format=tar", treeish]
    try:
        done = subprocess.run(command, cwd=root, env=clean_env(), capture_output=True, check=False)
    except OSError as error:
        raise CheckError(f"git を起動できません: {error}") from error
    if done.returncode:
        raise CheckError(f"検査対象を書き出せません: {decode(done.stderr).strip()}")
    try:
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
            archive.extractall(destination, filter="data")
    except (tarfile.TarError, OSError) as error:
        raise CheckError(f"検査対象を展開できません: {error}") from error


def remove_tree(path: Path) -> None:
    try:
        shutil.rmtree(path)
        return
    except OSError:
        pass
    # Windows では読み取り専用のファイル（テストが作る git の履歴など）を消せない
    for directory, _, names in os.walk(path):
        for name in names:
            target = Path(directory, name)
            if not target.is_symlink():
                try:
                    target.chmod(stat.S_IREAD | stat.S_IWRITE)
                except OSError:
                    pass
    try:
        shutil.rmtree(path)
    except OSError as error:
        print(f"警告: 一時フォルダを消せませんでした: {path} ({error})", file=sys.stderr)


@contextmanager
def exported(root: Path, treeish: str) -> Iterator[Path]:
    workspace = Path(tempfile.mkdtemp(prefix="monocri-ci-")).resolve()
    try:
        tree = workspace / "tree"
        tree.mkdir()
        export_tree(root, treeish, tree)
        yield tree
    finally:
        remove_tree(workspace)


# --- 検査 ---------------------------------------------------------------------


def check_pyright(tree: Path, python: str, version: str) -> Result:
    name = f"pyright（Python {version}）"
    done = run(
        [
            python, "-m", "pyright", "--outputjson", "--pythonpath", python,
            "--pythonversion", version, "--pythonplatform", "Linux",
        ],
        tree,
    )  # fmt: skip
    try:
        report = json.loads(done.stdout[done.stdout.index("{") :])
        files = int(report["summary"]["filesAnalyzed"])
        errors = int(report["summary"]["errorCount"])
        diagnostics = [item for item in report["generalDiagnostics"] if item["severity"] == "error"]
    except (ValueError, KeyError, TypeError):
        output = (done.stderr + done.stdout).strip().splitlines()
        return Result(name, False, f"結果を読み取れません（終了コード {done.returncode}）", output[-20:])
    details = [format_diagnostic(tree, item) for item in diagnostics]
    if files == 0:
        return Result(name, False, "検査したファイルが0件です。設定を確認してください", details)
    ok = done.returncode == 0 and errors == 0
    return Result(name, ok, f"エラー{errors}件・検査{files}ファイル", details)


def format_diagnostic(tree: Path, item: dict) -> str:
    path = Path(item.get("file", ""))
    try:
        path = path.resolve().relative_to(tree)
    except ValueError:
        pass
    start = item.get("range", {}).get("start", {})
    rule = f" ({item['rule']})" if item.get("rule") else ""
    return f"{path.as_posix()}:{start.get('line', 0) + 1}:{start.get('character', 0) + 1} {item['message']}{rule}"


def check_lock(tree: Path) -> Result:
    name = "uv lock --check"
    uv = find_uv()
    if uv is None:
        return Result(name, False, "uv が見つかりません")
    done = run([uv, "lock", "--check"], tree)
    if done.returncode:
        return Result(name, False, "uv.lock が pyproject.toml と合いません", done.stderr.strip().splitlines()[-10:])
    return Result(name, True, "一致")


def find_test_files(tree: Path) -> list[str]:
    config = tomllib.loads((tree / "pyproject.toml").read_text(encoding="utf-8"))
    roots = config["tool"]["pytest"]["ini_options"]["testpaths"]
    found = {
        path.relative_to(tree).as_posix()
        for root in roots
        for pattern in ("test_*.py", "*_test.py")
        for path in (tree / root).rglob(pattern)
    }
    return sorted(found)


def split_shards(files: Sequence[str], count: int) -> list[list[str]]:
    return [shard for index in range(count) if (shard := list(files[index::count]))]


def check_pytest(tree: Path, python: str, files: Sequence[str], label: str) -> Result:
    basetemp = tree.parent / f"pytest-{label.replace('/', '-')}"
    done = run(
        [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={basetemp}", *files],
        tree,
    )
    lines = done.stdout.strip().splitlines()
    counts = {kind: 0 for kind in ("passed", "skipped", "failed", "error")}
    for number, kind in re.findall(r"(\d+) (passed|skipped|failed|error)", lines[-1] if lines else ""):
        counts[kind] = int(number)
    summary = f"成功{counts['passed']}件・スキップ{counts['skipped']}件・失敗{counts['failed'] + counts['error']}件"
    if done.returncode == 0:
        return Result(f"pytest {label}", True, summary)
    details = [line for line in lines if line.startswith(("FAILED", "ERROR"))]
    return Result(
        f"pytest {label}", False, f"{summary}（終了コード {done.returncode}）",
        details or (lines + done.stderr.strip().splitlines())[-30:],
    )  # fmt: skip


def describe_tools(root: Path, python: str) -> str:
    code = "import platform, importlib.metadata as m; print(m.version('pyright'), platform.python_version())"
    done = run([python, "-c", code], root)
    if done.returncode:
        raise CheckError(f"pyright が {python} の環境にありません。`uv sync` を実行してください")
    pyright, version = done.stdout.split()
    return f"pyright {pyright} ／ 手元の Python {version}"


def environment_warnings(root: Path, tree: Path) -> list[str]:
    warnings = []
    local, target = root / "uv.lock", tree / "uv.lock"
    contents = [path.read_text(encoding="utf-8") if path.is_file() else None for path in (local, target)]
    if contents[0] != contents[1]:
        warnings.append("検査対象と作業フォルダの uv.lock が違います。結果が CI と違うことがあります")
    if (root / ".venv").is_dir() and local.is_file():
        uv = find_uv()
        if uv is None or run([uv, "sync", "--locked", "--check"], root).returncode:
            warnings.append(
                ".venv が uv.lock と合っているか確認できません。結果が CI と違うことがあります（`uv sync` で合わせられます）"
            )
    return warnings


def excluded_changes(root: Path) -> int:
    unstaged = git(root, "diff", "--name-only", "-z", "--", *CHECKED_PATHS)
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", *CHECKED_PATHS)
    return len({name for name in (unstaged + "\0" + untracked).split("\0") if name})


def check_treeish(root: Path, treeish: str, label: str, *, full: bool) -> bool:
    print(f"検査対象: {label}", flush=True)
    python = venv_python(root)
    print(f"使用する版: {describe_tools(root, python)}", flush=True)
    with exported(root, treeish) as tree:
        for warning in environment_warnings(root, tree):
            print(f"警告: {warning}", flush=True)
        jobs: list[Callable[[], Result]] = [
            lambda version=version: check_pyright(tree, python, version) for version in PYTHON_VERSIONS
        ]
        if full:
            shards = split_shards(find_test_files(tree), PYTEST_SHARDS)
            if not shards:
                raise CheckError("テストファイルが見つかりません")
            jobs.append(lambda: check_lock(tree))
            for index, shard in enumerate(shards, 1):
                jobs.append(
                    lambda shard=shard, index=index: check_pytest(tree, python, shard, f"{index}/{len(shards)}")
                )
        workers = min(len(jobs), max(2, os.cpu_count() or 2))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(lambda job: job(), jobs))
    for result in results:
        print(f"[{'OK' if result.ok else 'NG'}] {result.name}: {result.summary}")
        for line in result.details:
            print(f"    {line}")
    return all(result.ok for result in results)


def pushed_commits(root: Path, lines: Iterable[str]) -> list[str]:
    """git が pre-push へ渡す行から、検査するコミットを重複なしで取り出す。"""
    commits: list[str] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            _, local_sha, remote_ref, _ = line.split()
        except ValueError as error:
            raise CheckError(f"push の内容を読み取れません: {line.strip()}") from error
        if not local_sha.strip("0") or remote_ref.startswith("refs/tags/"):
            continue
        commit = resolve_commit(root, local_sha)
        if commit not in commits:
            commits.append(commit)
    return commits


def main(argv: Sequence[str] | None = None, *, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="CI と同じ条件の検査を手元で実行する")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--staged", action="store_true", help="ステージ済みの内容を検査する（既定）")
    target.add_argument("--ref", help="指定したコミットを検査する")
    target.add_argument("--pre-push", action="store_true", help="pre-push フック用。push の内容を標準入力から読む")
    parser.add_argument("--full", action="store_true", help="uv.lock の確認と pytest 全件も実行する")
    args = parser.parse_args(argv)
    try:
        if args.pre_push:
            commits = pushed_commits(root, sys.stdin)
            if not commits:
                print("検査するコミットはありません（ブランチの削除またはタグだけの push）")
                return 0
            outcomes = [check_treeish(root, commit, f"コミット {commit}", full=args.full) for commit in commits]
            ok = all(outcomes)
        elif args.ref is not None:
            commit = resolve_commit(root, args.ref)
            ok = check_treeish(root, commit, f"コミット {commit}", full=args.full)
        else:
            tree = git(root, "write-tree")
            if count := excluded_changes(root):
                print(f"注意: ステージしていない変更が{count}件あります。検査には入りません（`git add` で入ります）")
            ok = check_treeish(root, tree, "ステージ済みの内容", full=args.full)
    except CheckError as error:
        print(f"検査を実行できませんでした: {error}", file=sys.stderr)
        return 1
    print("すべて成功しました" if ok else "失敗した検査があります")
    return 0 if ok else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(main())
