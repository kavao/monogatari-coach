from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_DIR = Path(__file__).resolve().parent.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from novel_char_count import calc_genko_pages  # noqa: E402


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(TOOLS_DIR / "novel_char_count.py"), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_calc_genko_pages_basic() -> None:
    assert calc_genko_pages(0) == 0.0
    assert calc_genko_pages(400) == 1.0
    assert calc_genko_pages(401) == pytest.approx(1.0025)
    assert calc_genko_pages(600, 200) == 3.0


@pytest.mark.parametrize("bad", [0, -1, -400])
def test_calc_genko_pages_rejects_non_positive(bad: int) -> None:
    with pytest.raises(ValueError):
        calc_genko_pages(100, bad)


def test_cli_default_output_unchanged(tmp_path: Path) -> None:
    f1 = tmp_path / "novel_text01.md"
    f1.write_text("あ" * 400, encoding="utf-8")

    res = _run_cli(str(f1))
    assert res.returncode == 0
    assert "枚" not in res.stdout
    assert "400" in res.stdout
    assert "合計 (1 ファイル)" in res.stdout


def test_cli_genko_default_400(tmp_path: Path) -> None:
    f1 = tmp_path / "novel_text01.md"
    f2 = tmp_path / "novel_text02.md"
    f1.write_text("あ" * 400, encoding="utf-8")
    f2.write_text("い" * 200, encoding="utf-8")

    res = _run_cli("--genko", str(f1), str(f2))
    assert res.returncode == 0
    assert "   400     1.0枚" in res.stdout
    assert "   200     0.5枚" in res.stdout
    assert "   600     1.5枚  合計 (2 ファイル) [400字詰め換算]" in res.stdout


def test_cli_genko_chars_implies_genko(tmp_path: Path) -> None:
    f1 = tmp_path / "novel_text01.md"
    f1.write_text("あ" * 500, encoding="utf-8")

    res = _run_cli("--genko-chars", "200", str(f1))
    assert res.returncode == 0
    assert "   500     2.5枚" in res.stdout
    assert "[200字詰め換算]" in res.stdout


@pytest.mark.parametrize("bad", ["0", "-10", "abc"])
def test_cli_genko_chars_rejects_invalid(bad: str) -> None:
    res = _run_cli("--genko-chars", bad)
    assert res.returncode == 2


def test_cli_genko_and_genko_chars_together(tmp_path: Path) -> None:
    f1 = tmp_path / "novel_text01.md"
    f1.write_text("あ" * 600, encoding="utf-8")

    res = _run_cli("--genko", "--genko-chars", "200", str(f1))
    assert res.returncode == 0
    assert "   600     3.0枚" in res.stdout
    assert "[200字詰め換算]" in res.stdout


def test_cli_genko_rounding_display(tmp_path: Path) -> None:
    f1 = tmp_path / "novel_text01.md"
    f2 = tmp_path / "novel_text02.md"
    f1.write_text("あ" * 401, encoding="utf-8")
    f2.write_text("い" * 33597, encoding="utf-8")

    res = _run_cli("--genko", str(f1), str(f2))
    assert res.returncode == 0
    assert "   401     1.0枚" in res.stdout
    assert " 33597    84.0枚" in res.stdout
