# Monogatari Coach

Monogatari Coach は、小説執筆の企画、設計、執筆、推敲、評価、画像生成、漫画展開までを一貫して支援するリポジトリです。ルートの `README.md` は最短の入口に絞り、詳しい説明は `docs/` 配下へ整理しています。

## Docs

- [Docs Index](docs/index.md)
- [Getting Started](docs/getting-started/index.md)
- [●指示出しベースのワークフロー（コピペ用）](docs/workflow/instruction-driven.md)
- [goal モードで依頼する](docs/workflow/goal-mode.md)
- [Image Generation](docs/image-generation/index.md)
- [Manga prompt IR（YAML・検証・バッチ）](docs/image-generation/manga-prompt-ir.md)
- [Manga tag generation（互換 Step1/Step2・テンプレ）](docs/image-generation/manga-tag-generation.md)
- [Workflow](docs/workflow/index.md)
- [Project Structure](docs/project-structure/index.md)
- [Community](docs/community/index.md)
- [Rulesync の固定運用](docs/rulesync.md)

## Quick Start

以降のコマンドは、clone したリポジトリのルートで実行します。

1. リポジトリを取得

```bash
git clone https://github.com/kavao/monogatari-coach.git
cd monogatari-coach
```

2. `uv` を導入して初回セットアップ

```bash
uv sync
uv run python howto_init.py
```

3. Rulesync を取得してルールを再生成

```bash
# 初回のみ: 固定版 15.0.1 の検証済み単体バイナリを取得
uv run python tools/install_rulesync.py

# 生成前の確認
uv run python tools/rulesync.py generate --dry-run

# 生成と整合確認
uv run python tools/rulesync.py generate
uv run python tools/rulesync.py generate --check
```

4. `.env` を整える

`howto_init.py` が `.env.example` から `.env` を未作成時にコピーし、`_how_to.example/` をサブフォルダ込みで `_how_to/` へ足します。画像生成を使う場合は、使う provider に応じて `.env` に API キーを入れます。ツール実行は素の `python` ではなく `uv run python` を使います。

```dotenv
NOVELAI_ACCESS_TOKEN=
XAI_API_KEY=
```

`NOVELAI_ACCESS_TOKEN` / `XAI_API_KEY` の取得方法と provider 別の設定は [Image Generation](docs/image-generation/index.md) を参照してください。

不足確認:

```bash
uv run python tools/env_check.py
```

`.env.example` が見つからない場合は、別フォルダで実行していないか確認します。

```powershell
Get-Location
Get-ChildItem -Force .env*
git status --short
```

## 主要パス

- ルールの正本:
  [`.rulesync/rules/overview.md`](.rulesync/rules/overview.md)
- 横断概念の正本:
  [`.rulesync/rules/concepts.md`](.rulesync/rules/concepts.md)
- ルール作成規約:
  [`.rulesync/rules/rule-authoring.md`](.rulesync/rules/rule-authoring.md)
- スキルの正本:
  [`.rulesync/skills/`](.rulesync/skills/)
- 人物命名の入口:
  [`.rulesync/skills/character-naming/SKILL.md`](.rulesync/skills/character-naming/SKILL.md)
- 創作技法テンプレートの正本:
  [`_how_to.example/`](_how_to.example/)
- ローカル試行:
  [`tools_temp/README.md`](tools_temp/README.md)
- ユーザ用 Python（`_how_to/skills/` 付随）:
  [`_how_to/tools/README.md`](_how_to/tools/README.md)
- ユーザスキル（プラグイン相当）:
  [docs/workflow/user-skills.md](docs/workflow/user-skills.md)
- 選定レジストリ（Pick Registry）セットアップ:
  [`_how_to.example/pick_registry/README.md`](_how_to.example/pick_registry/README.md)

## novels/ の git 管理

`novels/` は親リポジトリの `.gitignore` で除外されており、作品本文・タグ・漫画データは親リポジトリの履歴に含まれません（例外: `novels/000_old_man_next_door's_cake/` は親リポジトリで追跡）。

`novels/` を独立した git リポジトリとして管理するには、以下を実行します。

```bash
cd novels
git init
git add .
git commit -m "initial: novels ディレクトリを独立リポジトリとして初期化"
```

`novels/.gitignore`（親リポジトリで追跡）は、生成画像・アセットを除外済みです。

| 除外対象 | パターン |
|----------|----------|
| 漫画コマ/ページ画像 + 隣接 JSON | `**/manga/_assets/` |
| 漫画の画像 zip | `**/manga/**/*.zip` |
| 挿絵・表紙画像 + 隣接 JSON | `**/illustrations/_assets/` |
| 挿絵の画像 zip | `**/illustrations/**/*.zip` |
| キャラクター生成画像 | `**/tag/**/*.png` 等 |
| キャラの画像 zip | `**/tag/**/*.zip` |
| その他 zip | `**/*.zip` |

`tag/*.md`・`tag/characters/*.yaml`・`manga/pages/*.yaml`・`illustrations/pages/*.yaml`・`illustrations/plans/*.md` などのテキスト資料は追跡対象です。

## 日常運用でよく使うコマンド

初回化:

```bash
uv run python howto_init.py
```

ルール再生成:

```bash
uv run python tools/rulesync.py generate --dry-run
uv run python tools/rulesync.py generate
uv run python tools/rulesync.py generate --check
```

`.rulesync/` 側の正本を更新したあとに実行します。初回取得・再取得・固定版の詳細は [Rulesync の固定運用](docs/rulesync.md) を参照してください。

文字数確認:

```bash
uv run python tools/novel_char_count.py novels/NNN_作品タイトル
```

Grok dry-run:

```bash
uv run python tools/image_provider_generate.py --provider grok --params tools/fixtures/grok_params.tier_test.example.json --dry-run
```

## ライセンス

MIT License
