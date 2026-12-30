"""Windows でコピー直後の rename が一時的に拒まれるときのやり直し。"""

from __future__ import annotations

import gc
import os
import time
from pathlib import Path

# ERROR_ACCESS_DENIED / ERROR_SHARING_VIOLATION
_RETRY_WINERRORS = frozenset({5, 32})
_ATTEMPTS = 8


def rename_retry(src: str | Path, dst: str | Path) -> None:
    """`os.rename` を、WinError 5 / 32 のときだけ待ってやり直す。

    ウイルス対策やインデクサが新規ファイルを開いたままだと、フォルダの
    名前変更が Access denied / Sharing violation で落ちる。それ以外の
    OSError（存在しない、既にある、使用中の PermissionError で winerror なし）
    はすぐ上げる。
    """
    delay = 0.05
    last: OSError | None = None
    for attempt in range(_ATTEMPTS):
        try:
            os.rename(src, dst)
            return
        except OSError as error:
            if getattr(error, "winerror", None) not in _RETRY_WINERRORS:
                raise
            last = error
            if attempt == _ATTEMPTS - 1:
                break
            gc.collect()
            time.sleep(delay)
            delay = min(delay * 2, 0.4)
    assert last is not None
    raise last
