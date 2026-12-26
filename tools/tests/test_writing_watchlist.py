import sys
import subprocess
import shutil
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import writing_watchlist as wl
import novel_meta_check as meta
import story_reflection_op as op


@pytest.fixture
def work(tmp_path, monkeypatch):
    monkeypatch.setattr(wl, "ROOT", tmp_path)
    novel = tmp_path / "novels" / "999_test"
    novel.mkdir(parents=True)
    (novel / "_meta.md").write_text(meta.init_text(), encoding="utf-8")
    return novel


def put(cue, level="多用注意", extra=()):
    wl.main(["put", "--cue", cue, "--level", level, "--condition", "連続する", *extra])


def test_lifecycle(work, capsys):
    args = ["--work", str(work)]
    put("間の説明")
    put("間の説明")
    put("置く", "文脈確認")
    put("候補語", "禁止", ["--state", "候補"])
    put("観察語", "観察中")
    put("W01", "例外", args + ["--scope", "妹の台詞"])
    assert len(wl.read_rules(work)) == 5
    assert "妹の台詞" in wl.draft_notes(work)[0]
    assert "妹の台詞" not in wl.draft_notes(None)[0]
    capsys.readouterr()
    wl.main(["draft", *args])
    output = capsys.readouterr().out
    assert "W01" in output and not any(x in output for x in ("置く", "候補語", "観察語"))
    assert len(list(wl.instructions(wl.read_rules(work), True))) == 2
    wl.main(["disable", "--id", "P01", *args])
    assert "妹の台詞" not in wl.draft_notes(work)[0]
    wl.main(["disable", "--id", "W01"])
    assert not wl.draft_notes(work)
    wl.main(["enable", "--id", "W01"])
    put("新しい注意", "禁止", ["--id", "W01"])
    assert "間の説明" not in wl.draft_notes(work)[0]
    assert "間の説明" in (wl.ROOT / "_how_to/writing_watchlist.md.watchlist.bak").read_text(encoding="utf-8")


def test_put_preserves_state_and_fields(work):
    put("間", extra=["--state", "候補", "--scope", "独白", "--action", "短く", "--keep", "意図した間"])
    initial = wl.read_rules()["W01"]
    put("間")
    assert wl.read_rules()["W01"] == initial
    wl.main(["put", "--id", "W01", "--condition", "連続して出る"])
    updated = wl.read_rules()["W01"]
    assert updated == wl.replace(initial, condition="連続して出る")
    assert not wl.draft_notes(work)
    with pytest.raises(ValueError, match="enable"):
        wl.main(["put", "--id", "W01", "--state", "有効"])
    wl.main(["enable", "--id", "W01"])
    wl.main(["disable", "--id", "W01"])
    wl.main(["put", "--cue", "間", "--condition", "連続して出る"])
    assert wl.read_rules()["W01"].state == "無効"


def test_similar_and_lock(work):
    put("間")
    with pytest.raises(ValueError, match="W01"):
        put("間", extra=["--condition", "連続して出る"])
    put("間", extra=["--condition", "連続して出る", "--separate"])
    assert len(wl.read_rules()) == 2
    lock = wl.ROOT / "_how_to/writing_watchlist.lock"
    lock.write_text("PC PID=123", encoding="utf-8")
    with pytest.raises(ValueError, match="PID=123"):
        put("別の注意")
    assert lock.exists()


def test_meta_roundtrip(work):
    path = work / "_meta.md"
    before = path.read_bytes()
    put("作中限定", "原則回避", ["--work", str(work)])
    assert path.with_suffix(".md.watchlist.bak").read_bytes() == before
    current = path.read_text(encoding="utf-8")
    assert meta.create_initial_meta(work)[1] == "exists"
    assert path.read_text(encoding="utf-8") == current
    assert wl.section(current)
    assert wl.section(meta.migrate_text(current).text) == wl.section(current)
    assert wl.section(meta.ensure_section_text(current, "I.3.7")) == wl.section(current)
    with pytest.raises(op.OpError):
        op.check_watchlist(path, before)
    with pytest.raises(op.OpError, match="watchlist.bak"):
        op.check_watchlist(path, current.replace(wl.END, "").encode())
    op.check_watchlist(path, path.read_bytes() + b"\n")


def test_invalid_is_not_overwritten(work):
    assert not wl.draft_notes(work)
    put("初回")
    path = wl.ROOT / "_how_to/writing_watchlist.md"
    broken = path.read_bytes().replace(b"<!-- writing-watchlist:end -->", b"")
    path.write_bytes(broken)
    assert not wl.draft_notes(work)
    with pytest.raises(ValueError):
        put("追加")
    assert path.read_bytes() == broken
    with pytest.raises(ValueError):
        wl.main(["disable", "--id", "W01", "--work", str(work)])
    put("作品だけ", "禁止", ["--work", str(work)])
    assert "作品だけ" in wl.draft_notes(work)[0]


def test_cli_across_processes_and_init(work, tmp_path):
    import howto_init
    script = tmp_path / "tools/writing_watchlist.py"
    script.parent.mkdir()
    shutil.copyfile(wl.__file__, script)

    def call(*args):
        return subprocess.check_output([sys.executable, "-X", "utf8", str(script), *args],
                                       encoding="utf-8").strip()

    assert call("draft", "--work", work) == ""
    assert call("put", "--cue", "間の説明", "--level", "多用注意", "--condition", "連続") == "W01"
    howto_init.copy_if_missing(script, tmp_path / "_how_to/writing_watchlist.md")
    assert "間の説明" in call("draft", "--work", work)
    put("W01", "例外", ["--work", str(work), "--scope", "人物A"])
    assert "人物A" in call("draft", "--work", work)
    wl.main(["disable", "--id", "P01", "--work", str(work)])
    assert "人物A" not in call("draft", "--work", work)
    call("disable", "--id", "W01")
    assert call("draft", "--work", work) == ""
