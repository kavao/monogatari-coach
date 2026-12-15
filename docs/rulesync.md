# Rulesync の固定運用

このガイドを読むと、Monogatari Coach のルールを固定版 Rulesync 43.18.2 で安全に生成・確認できます。Windows x64 の単体バイナリを使うため、グローバル npm や Node.js の版に日常運用は依存しません。

## 初回取得

リポジトリのルートで、検証付きの単体バイナリを取得します。ダウンロード先は Git 管理外の `.tools/` です。

```powershell
uv run python tools/install_rulesync.py
```

この処理は固定 URL から `rulesync-windows-x64.exe` を取得し、SHA-256 と `rulesync --version` が 43.18.2 と一致したときだけ配置します。管理者権限や PATH の変更は不要です。

## ルールの生成

`.rulesync/` の正本を変更した後は、まず変更予定を確認します。

```powershell
# 確認: 更新される生成物だけを表示する
uv run python tools/rulesync.py generate --dry-run

# 本番: 生成物を同期する
uv run python tools/rulesync.py generate

# 確認: 生成物が正本と一致していることを検査する
uv run python tools/rulesync.py generate --check
```

生成物の `AGENTS.md`、`CLAUDE.md`、各ツール設定は直接編集しません。内容を変えるときは `.rulesync/rules/` または `.rulesync/skills/` を編集してから再生成します。通常の generate は削除を実行しません。不要な生成物を消す作業は、対象を確認した別作業として扱います。

### Codex で同じスキルが二つ表示される場合

現行の生成先は `.agents/skills/` です。以前の `.codex/skills/` に同じ名前のスキルが残っていると、Codex が両方を読み込むことがあります。

`tools/rulesync.py generate` は両方の `SKILL.md` の `name` を比較し、重複した場合は `Duplicate Codex skill` と両方のパスを表示します。`generate --check` は生成物が最新でも重複があれば失敗します。検査はローカルのスキルを削除しません。

表示されたファイルを比較し、独自の変更を保護したうえで、旧版と確認できたフォルダだけをスキルの探索対象外へ退避してください。上の確認コマンドを再実行し、新しい Codex セッションで同名のスキルが一つだけ表示されることを確認します。

### `agentsmd` の既知通知

Monocri は `agentsmd` を `AGENTS.md` の所有 target として使います。この target は skills・subagents・MCP を直接出力できませんが、他の target にはそれらが必要です。また、`codexcli` も `AGENTS.md` を書きますが、設定で最後に並ぶ `agentsmd` が上書きするため、`AGENTS.md` にはルートのルール（軽量ルーター）と参照リストだけが残ります。これは Codex の 32 KiB の上限に収めるための意図した動きです。`codexcli` が畳み込んだ版（書き出されない版）について Rulesync が出す 32 KiB 超えの警告は、`tools/rulesync.py` が表示しません。実際に書き出された `AGENTS.md` の大きさは下のテストが確かめます。ルーターの冒頭には、概念正本（`concepts.md`）が会話に載っていなければ作業の前に読む、という1行があります。参照リストのファイルは自動では読み込まれないためです。

したがって `tools/rulesync.py` は、次の意図された動きを知らせる4行だけを非表示にします。

- `agentsmd` が skills を出力しないこと
- `agentsmd` が subagents を出力しないこと
- `agentsmd` が MCP を出力しないこと
- `agentsmd` が `codexcli` の `AGENTS.md` を上書きすること（Rulesync 43 以降で表示されるようになった通知）

`--simulate-skills` や `--simulate-subagents` は有効にしません。疑似定義が `AGENTS.md` を膨らませ、軽量ルーター化の目的に反するためです。これ以外の出力、未知の警告、エラー、終了コードはそのまま表示・返却されます。

### 入口ファイルの大きさ

Codex CLI は `AGENTS.md` を既定で 32 KiB まで読み、超えた分を警告なしで切り捨てます。`AGENTS.md` に本文が入るのは root ルール（`overview.md`）だけで、他のルールは参照リストとして載ります。`tools/tests/test_rulesync_router_contract.py` は、正本から見積もった `AGENTS.md` が 24 KiB 以内であること、`concepts.md` が UTF-8 で 24 KiB 以内であることを確認します。生成済みの `AGENTS.md` が手元にあれば、その実サイズも確認します。

### Kilo で常時読み込まれるルール

Kilo は、`kilo.jsonc` の `instructions` に並んだファイルを glob に関係なく毎回読み込みます。そのため、大きな `workflow-specification.md` と、ルールや docs を編集するときだけ使う `docs-writing.md`・`rule-authoring.md` は、`targets` から `kilo` を外しています。Kilo でも `AGENTS.md` の参照リストから、必要なときだけ読めます。

Rulesync は `kilo.jsonc` の `instructions` を既存の値とマージし、通常の generate は削除も行いません。以前に生成した環境では、再生成後に次のものを手で消してください。

```text
kilo.jsonc の instructions にある次の3行
  ".kilo/rules/workflow-specification.md"
  ".kilo/rules/docs-writing.md"
  ".kilo/rules/rule-authoring.md"
.kilo/rules/ にある同名の3ファイル
```

## 互換コマンド

以前のコマンドを使う環境では、次も同じ固定バイナリで全 target を生成します。

```powershell
uv run python sync_rules.py
```

## 故障時

取得物が壊れた、または再取得したいときは、次を実行します。

```powershell
uv run python tools/install_rulesync.py --force
```

`rulesync update` や `latest` URL は使いません。Rulesync の版を更新するときは、次の「固定版の上げ方」に従います。

## 固定版の上げ方

Monogatari Coach は Rulesync の版を固定して使います。据え置く期間が長いと新しい版との差が大きくなり、生成物を比べる手間が重くなります。そのため、次の間隔で新しい版を確かめます。

- **確認の間隔**: 四半期に一度、その月の月次計画（`_workingspace/plans/YYYYMM.md`）に「Rulesync の新版を確認」を一行置きます。
- **上げる先の選び方**: 確認した日に、公開から 2 週間以上たった版のうち最も新しいものを選びます。出たばかりの版の不具合を避けるためです。
- **上げない判断**: 変更履歴に、使っている target（`copilot`・`cursor`・`claudecode`・`codexcli`・`kilo`・`agentsmd`）への影響も、入口ファイルの不具合の修正も無ければ、上げずに「確認済み・据え置き」と月次計画に書いて終えます。

上げると決めたら、版ごとに作業計画（`_workingspace/plans/YYYYMMDD_rulesync-<版>-upgrade.md`）を置きます。流れは次のとおりです。

1. 今の固定版からの変更履歴を読み、使っている target と `rulesync.jsonc` への影響を確かめます。
2. 本体の外に git worktree を作り、今の生成物と手書きの設定を写します。生成物は Git 管理外なので、ブランチを切り替えても戻らないためです。
3. worktree で旧版と新版の生成結果を保存し、ファイル一覧と内容を比べます。`generate --dry-run` は書き込み先しか表示しないため、差分の確認には使えません。
4. 新しい版の SHA-256 は、GitHub Releases に載っている公式の値を設定に書き、取得したファイルがそれと一致することを確かめます。
5. 差分が想定どおりなら、版を確かめるテストと docs を先にそろえてから、本体で生成・検査・テストを通します。想定外なら worktree を消し、今の版のまま閉じます。

最初の例は [Rulesync 43.18.2 への版上げの計画](../_workingspace/plans/20261203_rulesync-stable-upgrade.md) です。手順の細部と、やめるときの戻し方はこの計画を見てください。

変更後の確認コマンド、コミット前の総合ゲート、実クライアント向けの代表プロンプトは [開発者向け検証コマンド](developer-verification.md) を参照してください。
