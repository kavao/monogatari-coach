---
name: novel-code-allocate
description: >-
  novels/ の novel_code を tools/novel_code_allocate.py で採番（最大+1）し、
  config.md の novel_ID 整合と「資料上の別名」見出しを検証する。
targets: ["*"]
---

## 目的

`.rulesync/rules/workflow-specification.md`（命名・採番ルール）の次を、**推測せず**リポジトリ上のフォルダから機械的に行う。

- **`novel_code`** は `novels/` 直下で使われている番号の **最大 + 1** を基本とする（新規フォルダ名の接頭辞候補）。
- 作品名が資料内で揺れる場合はフォルダ名は暫定でもよいが、**`config.md` に「資料上の別名」をメモ**する — 揺れを扱うときは見出しの存在を `verify --require-alias` で確認できる。

## 採番の定義（このプロジェクトの公式）

- **対象ディレクトリ**: リポジトリルートの `novels/` 直下の**サブフォルダ**。
- **除外**: 名前が `_` で始まるもの（例: `_import`）、`.` で始まる隠しフォルダ。
- **作品フォルダ名のパターン**: `^(\d+)([a-z])?_(.+)$` — 先頭の **非負整数** を `novel_code` とみなす（例: `051_タイトル` → 51、`000_...` → 0）。数字の直後の英小文字1文字は改訂枝（`051a_タイトル` → 51、枝 `a`）。枝は次番号を消費せず、元と同じ番号でも重複に数えない。`051ab_`・`051A_` は `invalid_branch` として別に警告する。作成はスキル `novel-revision-branch`。
- **最大値**: 上記に一致する全エントリの `code` の最大。一致しないフォルダは採番に含めず **unmatched** として警告表示。
- **重複**: 同じ `code` のフォルダが複数あっても **max は全体の最大**（運用上は重複を解消することが望ましい — スクリプトが WARNING を出す）。無印が複数ある番号を親にすると `AMBIGUOUS_TRUNK` で分岐できない。同じ枝文字が複数あると `AMBIGUOUS_PARENT`。枝をパスで指定すれば、無印の重複だけでは止めない。一方を `next` の番号へ振り直し、`config.md` を表形式（`| novel_ID |`）に揃え、旧フォルダ名を「資料上の別名」へ残してから `verify` する。
- **次候補**: `next_code = max_code + 1`（作品が 0 件のときは 1）。表示用ゼロ埋め幅は `max(3, 桁数)`。

## 実行方法

リポジトリルート（`monocri/`）で:

```bash
python tools/novel_code_allocate.py
```

`scan` と同じ（一覧・max・next）:

```bash
python tools/novel_code_allocate.py scan
```

**次の接頭辞だけ**（スクリプト連携用）:

```bash
python tools/novel_code_allocate.py next
```

JSON:

```bash
python tools/novel_code_allocate.py scan --json
```

**config とフォルダ名の検証**（`novel_ID` が表形式でフォルダ先頭番号と一致するか）:

```bash
python tools/novel_code_allocate.py verify novels/051_作品名
```

資料上に別名があり、**見出し「資料上の別名」**を必須にする:

```bash
python tools/novel_code_allocate.py verify novels/051_作品名 --require-alias
```

## config.md の前提（検証用）

- **`novel_ID`**: 表の行として `| novel_ID | 051 |` 形式で記載されていること（スクリプトはこれを読む）。改訂枝でも数字のまま。
- **改訂枝だけ**: `| branch | a |`・`| parent_ID | 051 |` または `| parent_ID | 051a |`・`| branch_reason | revision |`（または `compare`）。`verify` はフォルダの枝との一致、`parent_ID` の形式、直近親フォルダの存在、自己参照・循環を見る。無印の欠落は scan の `orphan_branches` 警告。既存の数字だけの `parent_ID` はそのまま有効。
- **資料上の別名**: Markdown 見出し `## 資料上の別名` または `### 資料上の別名` があると「記載あり」とみなす（本文の自由記述はスクリプトでは検査しない）。

## エージェント向け運用

- 新規作品の **`novel_code` を決める・報告する**ときは、**可能な限り本スクリプト**の `scan` / `next` の結果を正とする（実行不能な環境のみ、その旨を明記して手採番）。
- 資料取り込み後、**フォルダ名と `config.md` の整合**を `verify` で確認する。別名を扱うなら `## 資料上の別名` を追加してから `--require-alias` を通す。

## 関連パス

- スクリプト: `tools/novel_code_allocate.py`
- ルール記述: `.rulesync/rules/workflow-specification.md`（命名・採番ルール）
