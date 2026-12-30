---
name: novel-text-rewrite-lint
description: >-
  _novel_text/*.md の体裁規則（章番号・三点リーダー・セリフ句点・段落インデントなど）を
  tools/novel_text_rewrite_lint.py で機械チェックし、清書完了の判定を補助する。
  執筆直後は --profile grammar --fix で誤打の第一校正（rewrite の代わりにはしない）。
targets: ["*"]
---

## 目的

単一場面のファイルを点検するときは `--scene-contract <場面のcontract.yaml>` で登録した反復を候補から除く。複数場面や章全体では一場面の許可を全体に広げず、候補の文脈を読む。

`_how_to/rewrite.md` の規則のうち**機械判定できる体裁**を自動検出し、清書後の取りこぼしを減らす。LLM が清書ターンの末尾で `--strict` を実行し、exit 0 を確認してから「清書完了」と報告する。

## 使用タイミング

| 場面 | コマンド | 期待 exit |
|------|----------|-----------|
| 執筆直後（誤打の機械校正） | `--profile grammar --fix`（前に `--fix-dry-run`） | 残り warning は人間／rewrite |
| 執筆直後（検出のみ） | `--profile grammar` | warning のみなら 0 |
| 清書前の総合チェック | `--profile full` | warning のみなら 0。`author_note_leak` の error は 1 |
| 清書前（否定だけ） | `--profile negation` | warning のみなら 0。`author_note_leak` の error は 1 |
| OFF の起草後・仕上げ | `--profile layout` | 地の文の長さと句点数を集計。仕上げで警告ごとに分割を検討し、演出上維持する場合は理由を記録 |
| OFF の起草後・清書前後 | `--profile slips` | 指示の漏れ、文の二重書き、敬称、三人称指定時の視点の崩れを info で報告 |
| OFF の清書前後 | `--profile padding` | 反復などの候補を報告 |
| 仕上げの段落末 | `--profile hook` | warning のみなら 0。地の文がある章は 0件でも件数と比率を info。25% 超は warning。散らし判断は 20% 超。`--strict` には入れない |
| 清書完了ゲート | `--strict`（既定 `default`） | 0 でなければ未完了 |
| CI・`novel_project_check.py` 統合 | `--require-text-lint` | error または warning で 1 |

`--strict` 単独で確認するのは既定の章・作者メタ表現、三点リーダー、台詞末の句点です。grammar、否定表現、段落長、段落末、反復、敬称や視点は保証しません。清書では先に `--profile full` で制作指示の混入も確認します。layout と slips は検出専用で、`--fix` や `--strict` を付けずに使います。

作品直下の `novel_text_rewrite_rules.yaml` に `honorific_allowlist: ["麗子さん"]` と書くと、その呼称だけを敬称検査から除外できます。段落長の基準は標準 YAML の `paragraph_length` を参照し、作品ごとの変更は作者の指定時だけ行います。

## 実行コマンド

```bash
# 作品フォルダ全体（_novel_text/*.md を一括）
python tools/novel_text_rewrite_lint.py novels/NNN_作品名

# 清書完了ゲート（warning も失敗扱い）
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --strict

# プロファイル指定
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile grammar
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile full
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile negation
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile hook

# 単一ファイル
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text01.md

# JSON 出力（CI・エージェント向け）
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --json

# novel_project_check.py 経由（清書完了ゲートとして）
python tools/novel_project_check.py novels/NNN_作品名 --require-text-lint
python tools/novel_project_check.py novels/NNN_作品名 --require-text-lint --text-lint-profile full

# 執筆直後の機械校正（profile grammar 必須。未指定の default ではセリフ行頭・半角カンマ等は直らない）
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text03_2.md --profile grammar --fix-dry-run
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text03_2.md --profile grammar --fix
```

## 執筆直後の機械校正（`grammar --fix`）

**目的**: 執筆ターンで `_novel_text` に保存した直後、誤打・体裁の取りこぼしを **安全な置換だけ** 一括で直す。`_how_to/rewrite.md` の文学的な清書（主語・描写・文体）の **代わりにはしない**。

**執筆完了との関係**: スキル **`novel-text-file-output`** の「執筆完了」は **ファイル保存＋Read／`novel_char_count.py`** で判定する。`grammar --fix` はその **直後の推奨ステップ**であり、fix だけでは「清書完了」や「rewrite 済み」と報告しない。

### 推奨手順（章・項ファイル単位でも可）

1. 本文を `_novel_text/novel_text*.md` に保存し、**Read または `novel_char_count.py` で確認**（`novel-text-file-output`）。
2. **（推奨）** 対象ファイルを `_novel_text_backup/<元名>_vNNN.md` に退避（大量変更時。軽微なら `--fix-dry-run` の diff 確認でも可）。
3. `python tools/novel_text_rewrite_lint.py <対象> --profile grammar --fix-dry-run` で変更行数・内容を確認。
4. `python tools/novel_text_rewrite_lint.py <対象> --profile grammar --fix` を実行。
5. `python tools/novel_text_rewrite_lint.py <対象> --profile grammar` で残り warning を確認（句読点連続・空「」・助詞重複などは **自動修正されない**）。
6. **（別フェーズ）** `_how_to/rewrite.md` による清書 → `--profile full` → `--strict`（清書完了ゲート。下記）。

### `--fix` が直せるもの（grammar プロファイル時）

| rule_id | 置換内容 |
|---------|----------|
| `dialogue_leading_indent` | 行頭 `　「` / `　『` → `「` / `『` |
| `ascii_comma_in_prose` | 英数字直後以外の半角 `,` → `、` |
| `ellipsis_ascii` | `..` / `...` → `……` |
| `dialogue_trailing_period` | `。」` → `」` |
| `paragraph_indent` | 地の文行頭に全角スペース 1 字を付与 |

### `--fix` が直せないもの（検出のみ／人間・rewrite）

- `punctuation_consecutive`（`。。` `、、` 等）
- `empty_dialogue`（`「」`）
- `duplicate_particle`（`をを` 等）
- 章メタ（`default` / `full` の A ルール）
- セリフ**文中**の句点（`そうだね。教科書` 等。`。」` のみが `dialogue_trailing_period`）

### 注意

- **`--profile grammar` を必ず付ける**。`--fix` 単体（profile 未指定＝`default`）では、上表の多くは **実行されない**。
- `paragraph_indent` は行頭にスペースを **足す**。dry-run で意図しない行がないか確認する。
- `grammar --fix` 済みでも **清書完了** は `novel-refinement-output` ＋ `--strict`（既定 `default`）で別途確認する。

## プロファイル一覧

| profile | 有効ルール | 用途 |
|---------|-----------|------|
| `default`（未指定時） | A（章メタ）+ B（三点）+ C（セリフ句点） | 通常の清書後 lint |
| `grammar` | C（セリフ行頭インデント）+ D（段落インデント）+ E（句読点重複・空括弧・助詞・全角スペース） | 執筆直後の誤打・書きかけ検出 |
| `full` | default + grammar + slop + status + negation | 清書前の総合チェック。`hook` は入れない |
| `negation` | 否定文末 15% 超・時制混在・制作指示混入・「たまま」40% 超 | 清書前の確認。初稿完了条件にはしない |
| `hook` | 地の文の段落末の引き型。25% 超は warning、それ以外は件数と比率を info（0件含む） | 仕上げの散らし用（判断は 20% 超）。地の文が無いファイルは出さない。`full` と `--strict` には入れない |
| `slop` | G（低品質文の定型句・記号。info のみ） | 起草・清書の前後に定型句の重なりを見る |
| `status` | `status_number_in_prose`（本文に数値のステータス。info のみ） | 章末ステータスの作品で、定義のない数値を見る。章末ブロック・`status:line` の行・作品の `status_display.md` で定義した括弧の中は検査しない |
| `minimal` | B + C | 章メタ未整備の旧稿を体裁のみ確認 |
| `strict_all` | default + D（段落インデント） | 体裁総仕上げ |

## ルール一覧（主要）

### A. 章番号・前章メタ参照（rewrite §9）
- `chapter_meta_label`: `前章` `第X章` など（warning）
- `chapter_meta_compare`: `第X章と同じ` `前の章と同じ` など（warning）
- `author_meta`: `この章では` `プロットどおり` など（warning）

### B. 三点リーダー
- `ellipsis_ascii`: 半角 `...` や `..`（error）
- `ellipsis_wrong_unicode`: 単独 `…`（1個）を使っている（warning）— 正本形は `……`（U+2026×2）

### C. カギ括弧
- `dialogue_trailing_period`: 閉じ括弧直前の句点 `。」`（warning）
- `dialogue_leading_indent`: セリフ行頭の全角スペース `　「`（warning）— §1: `「`/`『` 行はインデント不要

### D. 段落インデント（stateful）
- `paragraph_indent`: 地の文行頭に全角スペースがない（warning）— 見出し直後の第1行も含む。除外は `「`/`『` 行と Markdown 非本文要素のみ

### E. 文法クイックチェック
- `punctuation_consecutive`: 句読点の連続 `。。` `、、`（error）
- `ascii_comma_in_prose`: 英数字以外の直後の半角 `,`（warning）— 例 `うん,そう` → `うん、そう`。`1,000` は除外
- `empty_dialogue`: 空のカギ括弧 `「」`（warning）
- `duplicate_particle`: 助詞の重複 `をを` `がが` `にに`（info）
- `fullwidth_space_double`: 全角スペース連続（info）

### G. 低品質文（スロップ）の候補（すべて info）
- `slop_em_dash`: EM DASH `—`（U+2014）
- `slop_contrast_frame`: 「単なる〜ではなく」「〜ではなく、〜だった。」
- `slop_hedge_close`: 「と言えるでしょう」「ではないでしょうか」など
- `slop_both_sides`: 「どちらが正解というわけで」「一概には言えない」など
- `slop_invitation`: 「ぜひ〜みて」「いかがでしょうか」
- `slop_stock_emotion`: 「胸の奥がじんわり」「言葉にならない」「どこか〜ような」

### H. 否定の復唱・制作指示混入（`negation` / `full`）
- `negation_sentence_end`: 地の文の否定文末がファイル内 15% 超（warning）。比率だけで直さず、意図を確かめ、読みにくい反復だけを扱う。`〜ない → 〜なかった` の時制変換だけでは減らないため、肯定の動作・状態（「その場に何が残ったか」）へ開く
- `negation_tense_mismatch`: 同じ段落に過去形の肯定と現在形の否定（info）
- `author_note_leak`: 「擬音には印を付けない」「執筆注」など制作指示の本文混入（error）。「今回は」「読者」「上限」は単独 error にしない
- `repeat_tamama`: 「たまま」を含む段落が段落数の 40% 超（warning）。否定を避けて静止を繋ぐと増えやすいため、動作の区切りや別感覚の描写へ散らす

### I. 段落末の引き型（`hook` のみ）
- `hook_paragraph_end`: 地の文の段落末が「残る／先に／のまま」等に当たる比率。ファイル内 25% 超は warning。それ以外は件数と比率を info（0件含む。仕上げの 20% 判定用）。地の文が無い（台詞だけ）ファイルは出さない。台詞行は数えない。行内の台詞（`「…」`）も段落末として数えない（台詞で閉じるのは散らしであり偏りではない）。「そのまま」は拾わない（「のまま」型だけ）。数字は手がかり。章末と山場を残し、ほかは動作・事実・台詞渡しへ開く。**`full` と `--strict` には入れない**（`--require-text-lint` が `strict` で warning を error へ昇格させるため）

系列 A（意味破綻）・B（過剰圧縮）は機械で拾えない。`_how_to.example/slop_patterns.md`「出す前の検査」で読む。

## YAML 設定（3層マージ）

ルールは以下の優先順で上書きマージされる。

```
_how_to.example/novel_text_rewrite_rules.yaml  ← 共有雛形（正本）
  ↓ _how_to/novel_text_rewrite_rules.yaml       ← プロジェクト横断の調整（任意）
    ↓ novels/<作品>/novel_text_rewrite_rules.yaml ← 作品別の allowlist 等（任意）
```

作品固有フレーズを allowlist に追加するときは、作品フォルダ直下に YAML を置く:

```yaml
# novels/069_…/novel_text_rewrite_rules.yaml
allowlist_patterns:
  - "二回目の◎"    # 物語内カウンタ（章番号ではない）
  - "三回目の"
```

## 清書完了の報告手順（rewrite 後）

執筆直後の `grammar --fix` とは **別フェーズ**。こちらが「清書完了」のゲート。

1. `_how_to/rewrite.md` に従いリライト。
2. `_novel_text_backup/` に旧版を退避（スキル **`novel-refinement-output`**）。
3. `python tools/novel_text_rewrite_lint.py novels/NNN --strict` を実行。
4. exit 0 を確認してから「清書完了」と報告する。
5. `_meta.md` の執筆フェーズ・ステータス欄に記録する:
   ```
   - **lint**: `--strict` で exit 0 確認済（YYYY-MM-DD、profile: full → strict）
   ```

exit 1 の場合は issues を修正してから再実行する。

## 関連スキル

- 執筆直後のファイル保存・完了判定: **`novel-text-file-output`**
- rewrite 清書・バックアップ: **`novel-refinement-output`**

## 正本

- ルール定義（YAML 雛形）: `_how_to.example/novel_text_rewrite_rules.yaml`
- ツール本体: `tools/novel_text_rewrite_lint.py`
- 清書技法: `_how_to/rewrite.md`（§1 体裁、§9 章番号・前章メタ参照の除去）
- 清書出力先: スキル **`novel-refinement-output`**
- 執筆前チェックへの統合: スキル **`novel-project-readiness`**（`--require-text-lint` オプション）
- 操作説明（詳細コマンド例）: `docs/tools/index.md` の「本文 rewrite lint」節
