# Getting Started

このガイドを読むと、Monogatari Coach をローカル環境で動かすための初期設定が完了します。所要時間は 10〜15 分が目安です。

Monogatari Coach は、チャットへの指示だけで小説の企画・執筆・画像生成までを進めるフレームワークです。AI が作業を担い、ユーザーは「何を作るか」の判断に集中できます。

## 1. リポジトリを clone する

Monogatari Coach のリポジトリを取得し、以降のコマンドを実行する場所へ移動します。

```bash
git clone https://github.com/kavao/monogatari-coach.git
cd monogatari-coach
```

このガイドのコマンドは、すべて `monogatari-coach` のリポジトリルートで実行します。`.env.example`、`howto_init.py`、`tools/` が見える場所です。

## 2. uv を入れる

Python スクリプト運用は `uv` 推奨です。

- uv 公式:
  https://docs.astral.sh/uv/

Windows PowerShell:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

## 3. Python 環境を整える

依存関係と `.venv` を作ります。このリポジトリは uv が管理する CPython だけを使うため、Windows に入っている Microsoft Store の `python` は使いません。

```bash
uv sync
```

以降のツール実行は、素の `python` ではなく `uv run python` を使います。Windows では `python` がストア用スタブ（0 バイトの `WindowsApps\python.exe`）に当たり、何も起動しないことがあります。

`.venv` が使えているかだけ確認したい場合は、次を実行します。

```powershell
uv run python -c "import pydantic; print(pydantic.__version__)"
```

エディタで `インポート "pydantic" を解決できませんでした` のような警告が残る場合は、次の初回セットアップのあと、コマンドパレットで `Developer: Reload Window` を実行します。

## 4. 初回セットアップ

プロジェクトルートで実行します。`uv run` は必要なら先に `uv sync` 相当も行います。

```bash
uv run python howto_init.py
```

Windows では `init.bat` をダブルクリックしても同じ処理です。

この処理で次が整います。

- `_how_to.example/` から `_how_to/` を、サブフォルダ込みで未作成時にコピー
- `.env.example` から `.env` を未作成時にコピー
- Cursor / VS Code が `.venv` の Python を使うよう、未設定キーだけ `.vscode/settings.json` へ足す

既に `_how_to/` の同名ファイルや `.env`、既存のインタープリタ設定がある場合は上書きしません。`.env.example` がない場所で実行した場合、`.env` は作れません。

`.env.example` / `.env` が見つからない場合は、まず作業場所を確認します。

```powershell
Get-Location
Test-Path .env.example
Test-Path .env
Get-ChildItem -Force .env*
git status --short
```

`Test-Path .env.example` が `False` の場合は、clone したフォルダとは別の場所で実行しているか、取得した配布物に `.env.example` が含まれていない可能性があります。

## 5. ルールを再生成する

`.rulesync/` のルール・スキルから、AI ツールごとの入口ファイルを生成します。固定版 Rulesync 43.18.2 の単体バイナリを使うため、Node.js・pnpm・グローバル npm は不要です（詳細は [Rulesync](../rulesync.md)）。

```powershell
uv run python tools/install_rulesync.py
uv run python tools/rulesync.py generate --dry-run
uv run python tools/rulesync.py generate
uv run python tools/rulesync.py generate --check
```

## 6. `.env` を埋める

最低限、使う画像プロバイダに応じてトークンを設定します。挿絵・表紙の標準は NovelAI 5 なので、挿絵を出す場合は `NOVELAI_ACCESS_TOKEN` を入れます。

```dotenv
MONOCRI_ENV_VERSION=2026-12-27
NOVELAI_ACCESS_TOKEN=
XAI_API_KEY=
OPENAI_API_KEY=
OPENROUTER_API_KEY=
MONOCRI_CHARACTER_TAG_PROVIDER_DEFAULT=novelai
MONOCRI_MANGA_STEP1_PROVIDER_DEFAULT=novelai
MONOCRI_MANGA_STEP1_PAGES_PROVIDER_DEFAULT=grok_pro
MONOCRI_MANGA_STEP2_PROVIDER_DEFAULT=grok_pro
MONOCRI_MANGA_BACKGROUND_PROVIDER_DEFAULT=grok
MONOCRI_FORGE_MODEL_FAMILY_DEFAULT=
MONOCRI_MANGA_GROK_PRO_DEFAULT_ASPECT_RATIO=manga_b5_portrait
MONOCRI_ILLUSTRATION_PROVIDER_DEFAULT=novelai
MONOCRI_ILLUSTRATION_MODEL_DEFAULT=v5
MONOCRI_ILLUSTRATION_ASPECT_RATIO_DEFAULT=book_cover
MONOCRI_ILLUSTRATION_RESOLUTION_DEFAULT=2k
```

`.env` の各既定値、`NOVELAI_ACCESS_TOKEN` / `XAI_API_KEY` の取得先、provider の使い分けは [Image Generation](../image-generation/index.md) を参照してください。

テンプレート更新後の不足確認:

```bash
uv run python tools/env_check.py
```

## 7. 最小成功チェック

初回導入は、次が通ればひとまず成功です。

```bash
uv sync
uv run python howto_init.py
uv run python tools/install_rulesync.py
uv run python tools/rulesync.py generate
uv run python tools/env_check.py
```

`env_check.py` が API キー不足を出す場合でも、まだ画像生成をしないなら設定待ちとして扱えます。使う provider が決まったら `.env` にキーを入れて再実行します。

## 8. よく使うコマンド

初回化:

```bash
uv run python howto_init.py
```

ルール再生成:

```powershell
uv run python tools/rulesync.py generate --dry-run
uv run python tools/rulesync.py generate
uv run python tools/rulesync.py generate --check
```

`.rulesync/` のルール・スキルを更新したあとに実行します。生成後は `AGENTS.md` / `CLAUDE.md` の差分を確認し、入口ファイルに意図しない肥大化や欠落がないか見ます。

文字数確認:

```bash
uv run python tools/novel_char_count.py novels/NNN_作品タイトル
```

## 9. 新規作品を始める

初期設定が終わったら、1コマンドで新規作品フォルダを準備できます。

```bash
# 作品名を渡すと採番→フォルダ作成→scaffold→状態確認まで一括実行
uv run python tools/novel_onboard.py "作品タイトル"

# 実行前にフォルダパスと採番だけ確認する
uv run python tools/novel_onboard.py "作品タイトル" --dry-run
```

新規作成では METRON が標準 ON、CHRONOS が標準 OFF です（CHRONOS は休止中で、再設計を予定しています）。METRON は確認への返答がない場合も、`config.md` に **「未応答・既定 ON」** と記録して進み、`_work/metron/` を用意します。OFF で下書きしたい場合だけ `--metron OFF` を指定します。CHRONOS を ON にできるのは METRON も ON のときだけで、CHRONOS だけ ON にはできません。すでに CHRONOS が ON の作品は、そのまま使えます。行が無い既存作品は従来どおり OFF のままです。（以前から `_metron/` に場面がある作品では、その場面は `_metron/` のまま使います。場面の置き場は `uv run python tools/work_paths.py resolve novels/NNN_作品名 metron <場面ID>` で確かめられます）

実行後に `[Plan Mode] → 企画書を作成してください（proposal.md から）` と出たら、チャットで「企画書を作成してください」と伝えるだけで制作が始まります。

---

## 次に読む

- チャットからどう指示するか知りたい → [ワークフロー（指示テンプレ付き）](../workflow/instruction-driven.md)
- どちらの進め方が合うか確認したい → [ワークフロー入口（資料先出し vs 対話先出し）](../workflow/index.md)
- ルール変更後の確認やコミット前ゲート → [開発者向け検証コマンド](../developer-verification.md)
- 詰まったとき → [トラブルシューティング](../workflow/troubleshooting.md)
- 画像生成の設定を行いたい → [Image Generation](../image-generation/index.md)
- リポジトリ構成を把握したい → [Project Structure](../project-structure/index.md)
