#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import fs_retry  # noqa: E402


def test_rename_retry_retries_winerror_5_then_succeeds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fs_retry.time, "sleep", lambda _delay: None)
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.mkdir()
    real = fs_retry.os.rename
    calls = {"n": 0}

    def flaky(source: object, target: object) -> None:
        calls["n"] += 1
        if calls["n"] < 3:
            error = PermissionError(13, "Access is denied")
            error.winerror = 5
            raise error
        real(source, target)

    monkeypatch.setattr(fs_retry.os, "rename", flaky)
    fs_retry.rename_retry(src, dst)
    assert calls["n"] == 3
    assert dst.is_dir() and not src.exists()


def test_rename_retry_does_not_retry_permission_without_winerror(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "a"
    dst = tmp_path / "b"
    src.mkdir()
    calls = {"n": 0}

    def refuse(source: object, target: object) -> None:
        calls["n"] += 1
        raise PermissionError("in use")

    monkeypatch.setattr(fs_retry.os, "rename", refuse)
    with pytest.raises(PermissionError, match="in use"):
        fs_retry.rename_retry(src, dst)
    assert calls["n"] == 1
    assert src.is_dir()


def test_rename_retry_does_not_retry_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        fs_retry.rename_retry(tmp_path / "missing", tmp_path / "dest")
