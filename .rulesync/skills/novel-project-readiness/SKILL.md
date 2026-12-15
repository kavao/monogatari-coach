---
name: novel-project-readiness
description: >-
  執筆開始前に、作品フォルダの必須資料（proposal 等）・必須ディレクトリ
  （_novel_text, _reader）・config とフォルダ名の整合を tools/novel_project_check.py で検証する。
targets: ["*"]
---

## 目的

**本文を書き始める前**に、Monogatari Coach 想定の **資料・フォルダが揃っているか** を曖昧にせず確認する。エージェントは Writing Mode に入る直前、またはユーザーが「執筆して」と言った直後に本スキルに従い **機械チェック**する。

## 必須（機械検証）

リポジトリルートで、対象作品フォルダを渡す:

```bash
# 基本チェック（character.md 構造 lint 含む・既定）
python tools/novel_project_check.py novels/NNN_作品タイトル

# 画像保存フォルダも含めた完全チェック（推奨）
python tools/novel_project_check.py novels/NNN_作品タイトル --check-image-layout --require-tag

# character.md 構造 lint をスキップする場合
python tools/novel_project_check.py novels/NNN_作品タイトル --no-character-structure
```

**改善内容（今後の運用）**:
- **既定で `character.md` 構造 lint**（`plan` profile）。無効化は `--no-character-structure`
- `--check-image-layout`: `novel_image_layout.py` と連携し、`tag/<romaji>/` と `manga/_assets/` の完全性を検証
- 出力が明確化（「=== 結果: OK ===」と「次にすべきことリスト」を自動表示）
- Windows コンソールの文字化け対策（`stdout.reconfigure(utf-8)`）
- 不足項目が一目でわかり、次に何をすべきかが明確に表示される

**使用タイミング**: Writing Mode に入る直前、またはユーザーが「執筆して」と言った直後。終了コード **0** を確認してから本文執筆に入る。

- **必須ファイル**（いずれも一定バイト数以上）: `proposal.md`, `design_specification.md`, `config.md`, `character.md`, `world.md`, `_meta.md`, `_meta.yaml`
- **必須ディレクトリ**（空でよい）: `_novel_text/`, `_reader/`
- **config / フォルダ名**: `tools/novel_code_allocate.py verify` と同じ整合（`novel_ID` 表とフォルダ先頭番号）

終了コード **0** なら「執筆前の必須は満たす」。**1** なら欠けを修正してから執筆する。

- **章末ステータス**: 同じチェックが `config.md` の `CHAPTER_STATUS`（行なしは `SYNOPSIS`）を読む。未知の値・重複・`TEXT` で型なしは設定エラー（終了コード 1）。印の壊れ、値と食い違う章末ブロック、`TEXT` で `status_display.md` が無いことは WARN。印のない旧形式の章末ブロックは INFO で、本文は書き換えず作者に `TEXT` / `experience_log` へ移すか設計へ移すかを尋ねる（`workflow-specification.md`「章末ステータスの表示（CHAPTER_STATUS）」）。

### オプション

| フラグ | 意味 |
|--------|------|
| `--require-tag` | `tag/*.md` が1件以上あることを必須（Tag Mode 済みを求めるとき） |
| `--require-manga-dir` | `manga/` があることを必須 |
| `--min-file-bytes N` | 空ファイル除けのしきい値（既定 48） |
| `--json` | CI やエージェント向け JSON 出力 |
| `--bootstrap` | `_meta.yaml` / `_novel_text/` / `_reader/` / `references/novelai/` を不足分だけ作成してからチェック |
| `--no-character-structure` | `character.md` 構造 lint をスキップ（**既定は実行**） |
| `--require-character-structure` | 構造 lint を明示的に有効化（既定と同じ。後方互換用） |
| `--character-profile NAME` | `character.md` 構造 lint の profile（既定 `plan`） |
| `--character-strict` | 表形式などの移行猶予 WARN を ERROR 扱いにする |
| `--character-suggest` | `--json` 出力に不足項目追記案・表形式変換案を含める |
| `--check-inspection-layers` | `config.md` の METRON / CHRONOS / AUDIT_LOG フラグと保存先、本文がある未計測章を確認（WARN は終了コード 0） |

創作技法契約の実在確認は Gate A に含めません。任意で `python tools/novel_howto_contract_check.py novels/<作品>` を使います。`_meta.md` は書き換えません。`--strict` は selected 欠落（パック展開後を含む）または新形式 `errors` を終了コード 1 にします。

## 比較枝で再起草する前に

元と枝、対象章、旧稿の版を確かめ、枝で基本チェックと `--check-inspection-layers` を行う。分岐は `novel-revision-branch` に従う。元の機械記録は写らない。CHRONOS ON なら分岐前に `--include chronos` の要否を確認し、必要な範囲を dry-run に含める。既存の時系列が必要な枝を空の初期化で済ませない。写した本文が未計測なら先に後追い計測する。元と枝の同じ章番号を取り違えず、比較のために Gate B をやり直さない。

## 不足時の典型対処

- **`_novel_text/` または `_reader/` が無い**: ディレクトリを作成（空でよい。Git 用に `.gitkeep` を置いてもよい）。
- **`tag/<romaji>/` 未作成の WARN**: スキル **`novel-image-layout`**（`tools/novel_image_layout.py scaffold`）で作成。
- **採番 NG**: スキル **`novel-code-allocate`** に従い `config.md` の `| novel_ID |` 表とフォルダ名を揃える。
- **METRON / CHRONOS ON で保存先なし**: `_work/metron/`（以前の作品は `_metron/`）を作り、`python tools/chronos_cli.py init novels/<作品>` する。新規起こしの標準は ON。新規フォルダを作るときは `novel_onboard.py` を入口にし、確認の返答がない場合は `config.md` に「未応答・既定 ON」を記録する（明示 OFF の場合だけ `--metron OFF` / `--chronos OFF`）。
- **CHRONOS だけ ON（METRON は OFF）**: `--check-inspection-layers` が設定エラー（終了コード 1）にする。CHRONOS は休止中で、ON は METRON も ON のときだけ認める。ユーザーに確認して METRON を ON にするか CHRONOS を OFF にする。黙って進めない。METRON だけ ON は正常。
- **METRON ON で METRON の保存先（`_work/metron/`・以前の作品の `_metron/`）が空、または本文のある章に契約・Beat・run がない、または計測後に本文が書き換わった**: `--check-inspection-layers` の WARN に未計測章と欠落項目（計測が古い章は「最新本文の計測」）が列挙される。`METRON_FROM` より前の章は「計測対象外（下書き期）」として出る。契約・Beat を標準値で自動生成せず、章の設計に沿って準備してから `writing_bridge` の `prepare` を実行する。WARN は既にある本文の完了を取り消さないが、新規章・場面追記は単一章でも `prepare` を先に行い、`_novel_text` へ直接追記しない。
- **character.md 構造 NG**: スキル **`novel-character-profile`** に従い、必須ラベルの追加や表形式から `- **ラベル**:` 形式への移行を行う。

## 正本

- ファイル一覧の意味付け: **`.rulesync/rules/workflow-specification.md`** の「小説ファイル (novels/[novel_code]_[novel_title]/)」
- 人物プロフィールの構造 lint: スキル **`novel-character-profile`**
- 本文保存の確認: スキル **`novel-text-file-output`**
- 検査フラグ: `--check-inspection-layers`。METRON / CHRONOS ON の執筆接続は **`.rulesync/rules/workflow-specification.md`** の「執筆接続の起動判定」
