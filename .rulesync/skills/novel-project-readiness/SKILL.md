---
name: novel-project-readiness
description: >-
  執筆開始前に、作品フォルダの必須資料（proposal 等）・必須ディレクトリ
  （_novel_text, _reader）・config とフォルダ名の整合を tools/novel_project_check.py で検証する。
  古い形式の既存作・改訂枝を現行の基本設計へ揃えるときは「既存作の現行化」を使う。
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

- **必須ファイル**（いずれも一定バイト数以上）: `proposal.md`, `design_specification.md`, `config.md`, `character.md`, `world.md`, `_meta.md`
- **必須ディレクトリ**（空でよい）: `_novel_text/`, `_reader/`
- **config / フォルダ名**: `tools/novel_code_allocate.py verify` と同じ整合（`novel_ID` 表とフォルダ先頭番号）
- **`_meta.yaml`**: 画像・バッチ用の機械可読メタ。通常の Gate A では必須にしない（「なし」表示のみ。必須にするのは `--require-meta-yaml`）。現行化診断では不足。無いときの作成は `python tools/novel_scaffold.py novels/<作品> --meta-only`（`--bootstrap` はディレクトリも作るので yaml 専用には使わない）。`META_FORM | REQUIRED` は `_meta.md` の見出し形であり、yaml と連動させない。METRON の ON/OFF とは別。168b などの中身は見本にしない

終了コード **0** なら「執筆前の必須は満たす」。**1** なら欠けを修正してから執筆する。

- **章末ステータス**: 同じチェックが `config.md` の `CHAPTER_STATUS`（行なしは `SYNOPSIS`）を読む。未知の値・重複・`TEXT` で型なしは設定エラー（終了コード 1）。印の壊れ、値と食い違う章末ブロック、`TEXT` で `status_display.md` が無いことは WARN。印のない旧形式の章末ブロックは INFO で、本文は書き換えず作者に `TEXT` / `experience_log` へ移すか設計へ移すかを尋ねる（`workflow-specification.md`「章末ステータスの表示（CHAPTER_STATUS）」）。

### オプション

| フラグ | 意味 |
|--------|------|
| `--require-tag` | `tag/*.md` が1件以上あることを必須（Tag Mode 済みを求めるとき） |
| `--require-manga-dir` | `manga/` があることを必須 |
| `--min-file-bytes N` | 空ファイル除けのしきい値（既定 48） |
| `--json` | CI やエージェント向け JSON 出力 |
| `--bootstrap` | `_meta.yaml` / `_novel_text/` / `_reader/` / `references/novelai/` を不足分だけ作成してからチェック（yaml だけなら `novel_scaffold.py --meta-only`） |
| `--require-meta-yaml` | `_meta.yaml` を必須にする（画像生成・ポーション運用時） |
| `--no-character-structure` | `character.md` 構造 lint をスキップ（**既定は実行**） |
| `--require-character-structure` | 構造 lint を明示的に有効化（既定と同じ。後方互換用） |
| `--character-profile NAME` | `character.md` 構造 lint の profile（既定 `plan`） |
| `--character-strict` | 表形式などの移行猶予 WARN を ERROR 扱いにする |
| `--character-suggest` | `--json` 出力に不足項目追記案・表形式変換案を含める |
| `--check-inspection-layers` | `config.md` の METRON / CHRONOS / AUDIT_LOG フラグと保存先、本文がある未計測章を確認（WARN は終了コード 0） |

創作技法契約の実在確認は Gate A に含めません。任意で `python tools/novel_howto_contract_check.py novels/<作品>` を使います。`_meta.md` は書き換えません。`--strict` は selected 欠落（パック展開後を含む）または新形式 `errors` を終了コード 1 にします。

## 比較枝で再起草する前に

元と枝、対象章、旧稿の版を確かめ、枝で基本チェックと `--check-inspection-layers` を行う。分岐は `novel-revision-branch` に従う。元の機械記録は写らない。CHRONOS ON なら分岐前に `--include chronos` の要否を確認し、必要な範囲を dry-run に含める。既存の時系列が必要な枝を空の初期化で済ませない。写した本文が未計測なら先に後追い計測する。元と枝の同じ章番号を取り違えず、比較のために Gate B をやり直さない。

## 作品フォーマットの版と差分

1.1 の読者の期待は旧作では任意。空枠を一括追加しない。導入を依頼されたら `novel-planning` B3 で作者と確認し、企画書のみなら `expectation` の部分更新、設計書の `payoff` まで揃ったら両欄を照合する。

- 単作は `uv run python tools/novel_work_format.py novels/<作品>`、全作は `--scan-all`（作品引数なし）。作成・記録・実態・最新と不足／要確認／任意を分けて返す。版ごとの進捗と最新版への適合を区別し、単作では指摘ごとに本文への影響を伝える。詳しい版別判定は `--json` の `history` で確認する。版の記録がない作品の作成時期を推定しない。診断は読み取りだけで止め、通常の執筆・Gate A・Gate B の条件にしない。
- 版履歴は `_how_to.example/work_format.yaml`。プロファイル固有の欄は既存の `format_manifest.yaml` を使う。新規 onboard だけが作成版を記録する。旧作へのメタ補完や枝作成で現在の版を作成版にしない。
- 版記録を保存する依頼では対象作品に `--dry-run` で予定を示す。下の現行化を行った場合は、実際に直した項目ごとに `--updated <項目ID>` を付ける。承認範囲に限り同じ引数の `--dry-run` を `--apply` に替える。再診断結果と `_meta.md` の「作品フォーマット情報」を照合する。適合確認済みの版と残る差分を併記し、診断日だけの更新と現行化を区別する。既存の版記録は手で作り直さない。

## 既存作の現行化

古い形式の作品を今の基本設計へ揃える作業。番号の振り直し・改訂枝・書式＋契約は別作業であり、混ぜない。168b などの個別作品は見本にしない。標準に無い欄は不足のまま残し、他作品から埋めない。

見本の実効パスは、自己完結した `_how_to/` の葉があればそれ、無いか調整メモなら `_how_to.example/`（Gate B の `effective_path` と同じ。公式ルールの根拠は `_how_to.example/`）。

診断は `uv run python tools/novel_migration_audit.py novels/<作品>`（読み取り専用。Gate A に混ぜない）。全作品の読み取り専用一覧は `--scan-all`。一覧を見せて止まる。

プロファイル任意欄の定義は `_how_to/format_manifest.yaml`（無ければ `_how_to.example/format_manifest.yaml`）に置き、ツール側に作業固有の欄名を持たない。どちらも無いときは情報 `format_manifest_missing`（「定義がないため未検査」）。欄は **欄なし / 未記入 / 記入済み** の3状態で出す。空枠を入れただけの未記入は `*_blank` として要確認に残る。`bound_at`（葉を選んだ日）とマニフェストの `updated_at` は新旧判定に使わない。

欠けている欄の空枠だけを差し込むときは `uv run python tools/novel_format_sync.py novels/<作品>`（既定は差分表示のみ）。承認後の書込みは `--apply` を付けたときだけ行い、`_novel_text_backup/` へ退避する。ストーリー反映の lock または未完了（`prepared` / `replaced` / `verified`）があるあいだは `--apply` を拒否する。深度など `chapter_fields` が未決の章には `chapter_extra_fields` を入れない（2段階）。章欄ガードは `chapter_fields` の未記入（空値・filler）と欄なしで執筆前に止める（`writing_bridge` の `prepare` の new/append/local_expand と `novel_beat_draft.py`。通常執筆は `check-fields`）。推奨欄（`chapter_extra_fields`）の未記入行は除いて渡す。

0. 作業の前に `uv run python tools/novel_work_migrate.py novels/<作品> --advise edit` に従う。機械の記録は `novel_work_migrate.py --dry-run`、`_meta.md` の形は `novel_meta_check.py migrate --dry-run`。承認後に移す。手で `_meta.md` を一から書かない。
1. 作業を分ける。番号が重複していれば先に `novel-code-allocate`。枝が要るなら `novel-revision-branch`（dry-run で止まり、Gate B は再実施しない）。比較用の枝にだけ契約を入れると、元との比較条件が変わる。確認時にその旨を伝える。
2. 下の表で欠けを不足一覧として見せて止まる。承認を得る。承認後、更新するファイルを `_novel_text_backup/<元ファイル名>_vNNN.md` へ退避してから揃える（`_meta.md` は `novel_meta_check.py migrate` の `_meta_vNNN.md`）。プロットの見直しは範囲外。
3. 契約の欠けは `selected` だけではない。見せ方軸（§3.7）または表現ミックス（§3.8）が無ければ欠け。欠けがあれば本文の前に Gate B を入れるかを確認する。確認せずに書かない。入れると決まったら `novel-planning` の Gate B（B4.5 を含む。ミックス衝突は custom、調整メモ葉は `working_path` に書かない）。断ったら `_meta.md` §3.5 に `- **現行化**: 契約見送り（YYYY-MM-DD）` を残す（太字・行頭記号の有無は問わない）。見送りがある作品では同じ確認を繰り返さない。
4. Gate B を入れなかったときだけ、設定監査（design）をするか確認する。入れたときは B4.5 済みなので重ねない。本文がある作品では指摘を返し、資料を黙って直さない。
5. 執筆はスキル `novel-text-file-output`。

| ファイル | 現行の目印 | 旧形式でありがちな欠け（診断） |
|---|---|---|
| `config.md` | 表形式の `\| novel_ID \|`（`novel-code-allocate`）。`CHAPTER_STATUS` は `workflow-specification.md`（行なしは `SYNOPSIS`。既存の行は書き換えない）。検査レイヤ行（`METRON` / `CHRONOS` / `AUDIT_LOG`）は `inspection_flags.py`（行なしは暗黙 OFF/OFF/ON） | **不足** `config_table`: 行形式、`novel_ID` なし、番号とフォルダの不一致。**情報** `config_chapter_status`: `CHAPTER_STATUS` 行なし。**要確認** `inspection_flags`: 検査レイヤ行なし（書くかは確認。新規の既定 ON は当てない。保存先の WARN は `--check-inspection-layers`） |
| `character.md` | `- **ラベル**:`。実効パスの `character.md.example` と `character_checklist.yaml` | **不足** / **要確認** `character_structure`: 表形式、必須ラベル不足 |
| `_meta.md` | 4部構成。§3.5 selected、§3.7 見せ方軸、§3.8 表現ミックス（実効パスの `meta.md`）。形は `novel_meta_check.py migrate` | **不足** `meta_form`: 旧1部など new でない形。**要確認** `contract_selected` / `contract_showing` / `contract_mix`: selected・見せ方軸・表現ミックスなし。**情報** `contract_declined`: §3.5 の現行化見送り行 |
| `world.md` | `## 用語`（実効パスの `world_glossary.md`） | **不足** `world_glossary`: 用語節なし。**要確認**: 旧形式用語集、定型句「若妖精少数」（`leftover_phrase`） |
| `design_specification.md` | 分量目安は `synopsis_presentation.md` の欄名。状態変化は `workflow-specification.md` の `CHAPTER_STATUS` が `SYNOPSIS` のときの欄（診断は設定値を見ないので `OFF` にも要確認が出る）。ジャンル葉の作品資料表は例 `_how_to.example/genre/human_drama.md`（調整メモは使わない。装置名は検査しない） | **要確認** `design_outline` / `design_chapter_fields` / `design_volume` / `design_state` / `design_chapter_dup`: 章構成なし、第N章なし、分量目安・状態変化なし、同じ章見出しの重複。スケジュールは `schedule_*`（未執筆、記載なし、表で読めない） |
| `proposal.md` | ターゲット層・あらすじは `synopsis_presentation.md`。魅力は `workflow-specification.md` の「作品の3つの魅力」（見出しに「魅力」があれば記載あり） | **要確認** `proposal_target` / `proposal_synopsis` / `proposal_appeal`: ターゲット層・あらすじなし、魅力の見出しなし |
| `_meta.yaml` | 画像生成の機械可読設定。雛形は `_how_to.example/_meta.yaml.example`。METRON の有無とは別 | **不足** `meta_yaml`: ファイルなし（`novel_scaffold.py --meta-only` で作成可能）。**要確認**: 旧名 `_meta.yml` のみ |

プロファイル任意欄は **要確認** だけ（不足にしない。Gate A に混ぜない）。`_meta.md` の selected にある葉の、欄名として書ける項目だけを見る。契約が無い作品と、ヒューマンドラマだけの旧作には出さない。物語圧・装置 A〜G など欄名でない項目は検査しない。標準側に無い作業用葉の欄は公式の必須にしない。

| selected の葉 | 任意欄（要確認） | 根拠 |
|---|---|---|
| `genre/human_drama.md` | 機械で拾える欄名は無い | `_how_to.example/genre/human_drama.md` の作品資料表 |
| `genre/body_therapy.md`（作業用。標準側に無い） | マニフェスト（`format_manifest.yaml`）の `body_therapy` で定義。発火は selected の `genre/body_therapy.md` または `episode/mature/epsode_mature_progression.md`、設計の深度行、`config.md` の `## 基本情報` 表のジャンル英語ID（`body_therapy`）のいずれか。`現行化: 契約見送り` がある作品は診断・執筆ガードともスキップ。要確認は `profile_config` / `profile_chapter` / `profile_chapter_extra` と各 `*_blank`。`config.md` の治療深度・妊娠は表の行名だけで判定。深度が欄なし／未記入の章、または数値がすべて0の章では推奨欄を見ない | 発火したときだけ。Gate A には混ぜない |
| `genre/romcom.md` / `genre/akuyaku_reijo.md` ほか | 未対応（指摘なしは「欠けがない」ではない） | 欄名検査は足していない |

スケジュールに本文がある章を「未執筆」「未着手」のまま残さない。`novel_project_check.py --check-story-sync` が WARNING にする。診断の id は `tools/novel_migration_audit.py`。

## 不足時の典型対処

- **`_novel_text/` または `_reader/` が無い**: ディレクトリを作成（空でよい。Git 用に `.gitkeep` を置いてもよい）。
- **`_meta.yaml` が無い**（現行化・改訂枝）: `python tools/novel_scaffold.py novels/<作品> --meta-only`。既存ファイルは上書きしない。`--bootstrap` は使わない。168b などの個別作品の中身は見本にしない。通常の `novel_project_check.py` は必須にしない。
- **検査レイヤ行が無い**（`METRON` / `CHRONOS` / `AUDIT_LOG`）: 現行化診断の要確認。承認後にだけ表へ `OFF` / `OFF` / `ON` を書く。黙って ON にしない。新規 `--bootstrap` の既定 ON を旧作へ当てない。一括では書かない。`--check-inspection-layers` は行がある前提の保存先確認であり、行そのものの欠けとは別。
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
