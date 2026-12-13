"""Run the repository's verified, fixed-version Rulesync binary."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "rulesync_toolchain.json"
AGENTSMD_COMPATIBILITY_NOTICES = frozenset(
    {
        "Target 'agentsmd' only supports simulated 'skills'. Use '--simulate-skills' to enable it. Skipping.",
        "Target 'agentsmd' only supports simulated 'subagents'. Use '--simulate-subagents' to enable it. Skipping.",
        "Target 'agentsmd' does not support the feature 'mcp'. Skipping.",
        # 43.x 以降。agentsmd に AGENTS.md を持たせ、codexcli の畳み込みを上書きするのは意図どおり。
        "Target 'agentsmd' overwrites AGENTS.md, the file target 'codexcli' folds every non-root rule (and any appended localRoot body) into, so 'codexcli' is left with the root rule only. The last target in config order wins a shared file: list 'codexcli' after 'agentsmd' to keep the folded content (see \"Target Order and File Conflicts\" in the configuration guide).",
    }
)
# codexcli が畳み込んだ版の大きさの警告。その版は agentsmd が上書きするので書き出されない。
# 書き出された AGENTS.md の実サイズは test_rulesync_router_contract.py が確かめる。
CODEXCLI_FOLDED_SIZE_NOTICE = re.compile(
    r"The generated codexcli root instruction file \(AGENTS\.md\) is \d+ bytes, over the 32768-byte default limit\. "
)


def is_expected_agentsmd_notice(line: str) -> bool:
    """Return whether a line is an intentional agentsmd compatibility notice."""
    stripped = line.rstrip("\r\n")
    return stripped in AGENTSMD_COMPATIBILITY_NOTICES or CODEXCLI_FOLDED_SIZE_NOTICE.match(stripped) is not None


def main() -> int:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    binary = ROOT / config["cache_path"]
    if not binary.is_file():
        print("Rulesync is not installed. Run: python tools/install_rulesync.py", file=sys.stderr)
        return 2
    process = subprocess.Popen(
        [str(binary), *sys.argv[1:]],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    assert process.stdout is not None
    for line in process.stdout:
        decoded_line = line.decode("utf-8", errors="replace")
        if not is_expected_agentsmd_notice(decoded_line):
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()
    return process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
