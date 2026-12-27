# ツールリファレンス

`tools/` 配下のスクリプトとシステム管理コマンドの一覧です。Monogatari Coach が内部で自動呼び出しするものと、ユーザーが手動でも実行できるものの両方を掲載しています。

コマンド例の `python` は、実行時には `uv run python` とします。Windows では素の `python` が Microsoft Store のスタブに当たることがあります。

チャット指示とセットで動く操作フローは [指示出しベースのワークフロー](../workflow/instruction-driven.md) を参照してください。

---

## テキスト・プロジェクト管理

### `metron_cli.py` — METRON V0/V1 の計測と局所修復計画

METRON は Scene を Beat に分け、本文の構造予算を計測してレポートします。V1 の判定・修復処理は provider 呼び出しを直接行わず、注入可能な生成境界として提供します。

まず契約と BeatPlan を検証します。

```bash
python tools/metron_cli.py validate \
  --contract novels/NNN_作品名/_work/metron/ch03-002/contract.yaml \
  --beats novels/NNN_作品名/_work/metron/ch03-002/beats.yaml
```

マーカー付き draft を解析し、run ごとの `draft.NNN.md`、`spans.NNN.yaml`、`metrics.NNN.yaml`、`regression.NNN.yaml` を保存します。既存 run のファイルは上書きしません。

```bash
python tools/metron_cli.py analyze \
  --contract novels/NNN_作品名/_work/metron/ch03-002/contract.yaml \
  --beats novels/NNN_作品名/_work/metron/ch03-002/beats.yaml \
  --draft novels/NNN_作品名/_work/metron/ch03-002/marked.md \
  --output-dir novels/NNN_作品名/_work/metron/ch03-002 \
  --run 1 --model <model-id>
```

解析結果から著者向けレポートを作成します。

```bash
python tools/metron_cli.py report \
  --metrics novels/NNN_作品名/_work/metron/ch03-002/metrics.001.yaml \
  --beats novels/NNN_作品名/_work/metron/ch03-002/beats.yaml \
  --output novels/NNN_作品名/_work/metron/ch03-002/report.001.md
```

キャリブレーションは、課金や外部生成を伴わない dry-run を先に確認します。dry-run は計画だけを表示し、本番生成を行いません。

```bash
python tools/metron_cli.py calibrate --model <model-id> --dry-run
```

承認済みのローカル fixture を集計するときは `--samples` を指定します。`--write` を付けた場合だけ `config/metron_models.yaml` を更新します。

```bash
python tools/metron_cli.py calibrate --model <model-id> \
  --samples _metron-fixtures/calibration.yaml \
  --config config/metron_models.yaml \
  --expand-retention-threshold 0.8 --approve --write
```

`--expand-retention-threshold` は、Expand 候補に残す元文の最低残存率を設定します。`--approve` は、承認済みの本番キャリブレーション結果を反映するときだけ指定します。承認なしの集計出力・書込みでは、モデル設定の `calibrated: false` を変更しません。`cursor-direct` の数値は `config/calibration_samples.yaml` の現行13件を再集計した未承認値です。V1 判定には使いません。

キャリブレーション済みモデルの V1 判定と生成単位計画を確認できます。

```bash
python tools/metron_cli.py classify \
  --metrics novels/NNN_作品名/_work/metron/ch03-002/metrics.001.yaml \
  --beats novels/NNN_作品名/_work/metron/ch03-002/beats.yaml \
  --spans novels/NNN_作品名/_work/metron/ch03-002/spans.001.yaml \
  --config config/metron_models.yaml --model <model-id>

python tools/metron_cli.py plan \
  --beats novels/NNN_作品名/_work/metron/ch03-002/beats.yaml \
  --config config/metron_models.yaml --model <model-id>
```

判定で修復対象になった場合の provider 呼び出しは、アプリケーション側から `repair_scene()` のコールバックへ接続します。採用稿を保存するときは、Beat / fact コメントを除去してから `FINAL.md` へ書き出します。

```bash
python tools/metron_cli.py finalize \
  --draft novels/NNN_作品名/_work/metron/ch03-002/draft.002.md \
  --output novels/NNN_作品名/_work/metron/ch03-002/FINAL.md
```

### `chronos_cli.py` — CHRONOS の順序検査と人物状態

CHRONOS は物語内部の出来事順を YAML で持ち、循環を機械的に検出します。日付は省略できます。作品が `character_state.dimensions` を書いたときだけ、人物の次元値も畳み込み検査します。外部 provider は呼びません。

作品フォルダへ `chronos/` 雛形を置く前に、作成予定パスを確認します。`--dry-run` ではファイルを書きません。雛形は次元なしです。

```bash
# 確認（dry-run）— 作成予定のパスを表示する
python tools/chronos_cli.py init novels/NNN_作品名 --dry-run

# 本番 — 空の chronos/ を作成する
python tools/chronos_cli.py init novels/NNN_作品名
```

実行後、`novels/NNN_作品名/chronos/` に設定と空のイベントファイルができます。既にある場合は失敗します。

順序の矛盾を検査します。問題がなければ `ok`、循環があれば `CHR001` とイベント ID が出ます。状態を使う作品では CHR010〜013 も出ます。warning だけのときは終了コード 0、error は 1、入力エラーは 2 です。

```bash
python tools/chronos_cli.py check novels/NNN_作品名
python tools/chronos_cli.py view novels/NNN_作品名 --actor CHR-protagonist
```

`view` で循環があるときは CHR001 を標準エラーへ出し、終了コードは 1 です。表示順は制約順として信用しません。`--actor` かつ状態ありの作品では、各イベントの before / after を表示します。

技術背景は [CHRONOS 技術詳細](../architecture/chronos.md) を参照してください。

### `writing_bridge_cli.py` — METRON / CHRONOS の執筆接続

Monogatari Coach は、フラグが ON の作品で執筆前後の文脈と検査を `_work/writing/<scene_id>/<run_id>/` に残します（以前から `_writing/<scene_id>/` がある場面は、そのまま `_writing/` に残します）。LLM も起動しません。`prepare` だけでは本文正本を書き換えません。`--allow-publish` 付きの run で `publish` したときだけ `_novel_text` を場面単位で更新します。正本では Beat マーカーを除き、単位の境に残った連続空行を段落1つ分まで畳みます。

両方 OFF のときは run を作りません。契約とマーカー稿は METRON の場面フォルダ（`_work/metron/<場面>/`）に置きます。（以前から `_metron/` に場面がある作品では、その場面は `_metron/` のまま使います。場面の置き場は `uv run python tools/work_paths.py resolve novels/NNN_作品名 metron <場面ID>` で確かめられます）

接続の対象パスを確認します。`--dry-run` では run も `request.yaml` も作りません。

```bash
# 確認（dry-run）— 作成予定の run パスだけを表示する。未作成の新章は selector なし
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 \
  --text-path _novel_text/novel_text01.md \
  --request-kind new \
  --dry-run

# 本番 — request.yaml を作り、標準出力の run_id を以降で使う
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 \
  --text-path _novel_text/novel_text01.md \
  --request-kind new
```

実行後、`_work/writing/ch01-001/run-0001/`（以前から `_writing/ch01-001/` がある場面では `_writing/ch01-001/run-0001/`）などができます。次の `--run-id` は、標準出力の `prepared: .../run-XXXX` に合わせて置き換えます。dry-run の直後に `receive` すると `request.yaml` が無く失敗します。

候補を受領し、同じ本文版を検査します。このレシピは正本を書きません。

```bash
python tools/writing_bridge_cli.py receive novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001 \
  --candidate path/to/marked.md

python tools/writing_bridge_cli.py inspect novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001 \
  --observations path/to/observations.json

python tools/writing_bridge_cli.py status novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001

# C1 座標の下書き — 一意の quote だけ。重複は推測しない。版ずれは STALE_EVIDENCE
python tools/writing_bridge_cli.py locate-quote novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001 --quote "旅行用の上着"

# 校正済みモデルの局所修復（本文正本は更新しない）
python tools/writing_bridge_cli.py repair-begin novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001 --model MODEL_ID \
  --authorization "ユーザー依頼: 当該場面をDeepen"
python tools/writing_bridge_cli.py repair-next novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001
python tools/writing_bridge_cli.py repair-finish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-0001 --reason floor_met \
  --authorization "ユーザー依頼: Deepenを止める"
```

正本へ書くときは `--allow-publish` 付きの run が必要です。METRON ON の場面作業では、執筆や Deepen の依頼だけで保存用 run まで進みます。起草用 run に後から権限は付きません。上の起草レシピを実行済みなら、保存用 `prepare` は別の `run_id` を返します。その id で `receive` / `inspect` をやり直してから `publish` します。起草用の `run-0001` へ `publish` すると `PERMISSION_DENIED` です。実行後の `prepared: .../run-XXXX` を、次の `--run-id` に使います。候補が無い保存用 run へ `publish` すると失敗します。

未作成または空の正本へ新章を保存するときは selector を付けません。既存の非空本文を差し替えるときだけ heading などを付けます。

```bash
# レシピ1: 未作成または空の正本。selector なし
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 \
  --text-path _novel_text/novel_text01.md \
  --request-kind new \
  --allow-publish \
  --dry-run
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 \
  --text-path _novel_text/novel_text01.md \
  --request-kind new \
  --allow-publish

# レシピ2: 既存の非空本文。heading で当該章だけを置換する
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 \
  --text-path _novel_text/novel_text01.md \
  --request-kind refine \
  --selector-kind heading \
  --selector-value "章タイトル" \
  --allow-publish \
  --dry-run
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 \
  --text-path _novel_text/novel_text01.md \
  --request-kind refine \
  --selector-kind heading \
  --selector-value "章タイトル" \
  --allow-publish

# 以降は両レシピ共通。同じ run-XXXX で receive → inspect → publish
python tools/writing_bridge_cli.py receive novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --candidate path/to/marked.md

python tools/writing_bridge_cli.py inspect novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --observations path/to/observations.json

# 確認（dry-run）— 正本は書き換えず、保存予定の対象ファイル全体へ句読点予検する。fail なら本番へ進まない。本番後の記録も結合後全文
python tools/writing_bridge_cli.py publish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --authorization "ユーザー依頼: 当該場面を保存" --dry-run

# 本番 — 旧稿を退避し、対象場面だけを _novel_text へ書く
python tools/writing_bridge_cli.py publish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --authorization "ユーザー依頼: 当該場面を保存"
```

inspect は受領済み候補へ METRON と C1 を同じ本文版でかけます。`--marked` は受領候補と同じ内容のパスだけを指定できます。別内容なら `STALE_EVIDENCE` です。候補が無いときだけ既存の `_novel_text` を見ます。未作成の新章は先に receive が必要です。人物初期値や links など状態解決の入力が変わると context を作り直し、links と CHRONOS の整合も再確認します。受領済みの最新候補を後から書き換えた場合は再受領が必要です。破損した旧版は履歴に残し、新しい受領で差し替えられます。receive は版別に残し、同じハッシュの再受領は既存版を使います。`CHRONOS_NO_SCENE_EVENTS` は対象場面にイベントが未登録だったことを示す非ブロッキング警告で、`status` の `chronos_findings` と `report.md` の other で確認します。これは `chronos_registered: success` やイベント検査済みを意味しません。契約の正本は `tools/fixtures/writing_bridge/SCHEMA.md` です。

Phase 3の `repair-begin / repair-next / repair-submit / repair-finish` は、校正済みモデルの局所修復をファイル受け渡しで進めます。試行履歴を保持し、修復後の本文を再計測・C1照合します。結合校正の provider 呼び出しは出さず、マーカー異常は機械検証で止めます。生成打切り（`finish_reason`）は候補本文のハッシュが一致する版だけへ引き継ぎ、欠落Beatがあっても自動修復しません。ジョブを出せない必須は `escalated` になり、新しい `prepare` へ切り替えます。`--scope beats` は指定した Beat だけを直します。発行済みジョブ記録が消えているときは止めます。シーン床に届き必須修復も無いときは `repair-begin` を始めず保存へ進みます。明示 Deepen は `--intent explicit_deepen`、未提出 job の破棄は `repair-finish` です。始め方と止め方は [Writing bridge の速度のための運用](../architecture/writing-bridge.md#速度のための運用2026-09-12) を見てください。

正本へ書くときは、先に `--allow-publish` で保存用 run を用意し、その `run_id` で `receive` → `inspect` → `publish --dry-run` → `publish` します。起草用 run へは書けません。[局所修復と本文反映の操作手順](../architecture/writing-bridge.md)を参照してください。

### `book_review.py` / `book_lock.py` / `book_diff.py` — 出版パッケージ Phase 1

作品フォルダ内の `book.yaml` と `rights.yaml` を基に、本文・付属原稿・挿絵・権利・奥付を検証し、入稿用入力一式を lockfile で管理します。PDF / EPUB の組版は行いません。

```bash
# 執筆中の参照チェック
python tools/book_review.py novels/NNN_作品名 --gate writing

# 入稿対象ごとの厳密チェック
python tools/book_review.py novels/NNN_作品名 --gate export --target paper

# error 0 件の入力一式を凍結し、後続変更を確認
python tools/book_lock.py novels/NNN_作品名 --target paper
python tools/book_diff.py novels/NNN_作品名 --against lock

# 手仕上げ稿（_novel_text_re）を使う場合は review / lock / diff で同じフラグを付ける
python tools/book_review.py novels/NNN_作品名 --gate export --target paper --manuscript-source novel_text_re
python tools/book_lock.py novels/NNN_作品名 --target paper --manuscript-source novel_text_re
python tools/book_diff.py novels/NNN_作品名 --against lock --manuscript-source novel_text_re
```

`book.lock.yaml` は生成物のため手編集しません。読者向けの「登場人物」原稿を含む導入手順は [Publishing Package](../workflow/publishing-package.md) を参照してください。

### `book_cover_review.py` / `book_cover_export.py` — 表紙合成（Phase 1.5）

`cover.yaml` のレイアウト・base art・書体・権利を検査します。題字は組版（`type: text`）または題字ロゴ（`type: logo_asset`）です。ebook 前面 PDF の単体出力は `book_cover_export.py`（paper wrap は printer profile 未確定のため停止し得ます）。

```bash
# 表紙構成の確認（writing ゲート）
python tools/book_cover_review.py novels/NNN_作品名 --target reader --gate writing

# 公開・販売前の厳格ゲート
python tools/book_cover_review.py novels/NNN_作品名 --target reader --gate export
```

手順と題字方針の分岐は [表紙合成・題字ロゴ](../workflow/cover-composition.md) を参照してください。

### `book_export.py` / `book_preflight.py` — 紙書籍 proof PDF（Phase 2A）

paper 用に lock した出版入力から、縦書き `interior.pdf` と、表紙を先頭に付けた `reader-proof.pdf` を組版し、ページ寸法・フォント埋め込み・挿絵配置・開始ページを検査します。プロファイルは `bunko`（文庫 / ISO A6・105×148mm）または `jis_b5`（182×257mm）。生成先は作品フォルダ内の `_publication_output/<build-id>/` です。`cover.yaml` がある作品では reader-proof の1ページ目が layered cover になります。

```bash
# 文庫サイズ（ISO A6）で proof を生成
python tools/book_export.py novels/NNN_作品名 --target paper --profile bunko

# JIS B5 で生成する場合
python tools/book_export.py novels/NNN_作品名 --target paper --profile jis_b5

# 手仕上げ稿で proof（lock 時と同じ --manuscript-source を指定）
python tools/book_export.py novels/NNN_作品名 --profile bunko --manuscript-source novel_text_re

# 生成済みproofを再検査
python tools/book_preflight.py novels/NNN_作品名/_publication_output/<build-id> --target paper
```

`reader-proof.pdf` は閲覧・PDF配布確認用です。印刷所固有のPDF/X・CMYK・表1・背・表4を一体化した `cover.pdf` は、仕様確定後の別工程です。詳細は [紙書籍 proof PDF](../workflow/paper-proof-export.md) を参照してください。

---

### `novel_onboard.py` — 新規作品オンボーディング

新規作品を1コマンドで準備します。作品名を渡すと採番・フォルダ作成・scaffold・プロジェクト確認・次の一言まで一括で実行します。

```bash
# 作品名を渡す（コードを自動採番）
python tools/novel_onboard.py "作品タイトル"

# フルパスを指定（コードはパスから取得）
python tools/novel_onboard.py novels/067_作品タイトル

# 実行前に採番とフォルダパスだけ確認する
python tools/novel_onboard.py "作品タイトル" --dry-run

# 検査レイヤを明示的に止める場合（新規作成時のみ）
python tools/novel_onboard.py "作品タイトル" --metron OFF --chronos OFF

# 本編前に主要人物の立ち絵確認を付ける場合
python tools/novel_onboard.py "作品タイトル" --character-preview IMAGE --character-preview-scope MAIN
```

新規フォルダでは `config.md` に METRON / CHRONOS の行を作り、ON の場合は `_work/metron/` と `chronos/` も準備します。作成時の確認に返答がない場合は **「未応答・既定 ON」** として `config.md` のコメントへ記録されます。OFF は明示オプション（`--metron OFF --chronos OFF`）を付けた場合だけです。本編起草前の人物プレビュー（`CHARACTER_PREVIEW`）の未応答は **「未応答・既定 OFF」** です。IMAGE / TAG のときだけ範囲行を書きます。既存フォルダを指定した場合、既存の `config.md` とフラグは変更しません。`--dry-run` は予定フラグと保存先を表示するだけです。

実行後は `[Plan Mode]` または `[チャットモード開始]` の案内に従って制作を始めます。

---

### `novel_status.py` — 作品ダッシュボード

作品フォルダの状態を1コマンドで一覧表示します。プロジェクト状態・本文文字数・漫画 IR 件数・最新生成画像・`_meta.yaml` 設定を一画面に集約します。セッション再開時や「今どこまで進んでいるか」を確認したいときに使います。

```bash
# 作品の状態を確認する
python tools/novel_status.py novels/NNN_作品名

# 漫画 IR の検証も同時に行う
python tools/novel_status.py novels/NNN_作品名 --validate

# 次にすべきことだけを1行で確認する（状態機械による判定）
python tools/novel_status.py novels/NNN_作品名 --next
```

`--next` は「ファイルが何も揃っていない→Plan Mode」「本文はあるがタグがない→Tag Mode」など、ファイルシステムの状態から次のステップを自動判定します。チャットモード作品（`_meta.md` に「執筆モード: チャットモード」がある）は「次のセグメントを執筆してください」を返します。

ダッシュボードの「goal の状況」欄には、章ごとの状態と `_meta.md` の「次回のタスク」との突合が出ます（詳細は次項）。

詰まったときは [トラブルシューティング](../workflow/troubleshooting.md) を参照してください。

---

### `goal_status.py` — goal の状況と達成判定

場面ごとに「できている／作っている／保留／未着手」を判定して章にまとめ、`_meta.md` に反映します。goal モードで依頼したあとに「どこまで進んだか」を確かめたいときや、会話が要約されたあとに再開するときに使います。読み取り専用で、`--write-meta` を付けたときだけ `_meta.md` の自動生成ブロックを書き換えます。

```bash
# 確認: 章ごとの状態と、次回のタスクとの突合を表示する
uv run python tools/goal_status.py novels/NNN_作品名

# 達成判定: 第3章が保存済みで 4000字±3% に入っているか（未達があれば終了コード 1）
uv run python tools/goal_status.py novels/NNN_作品名 --chapter 3 --chars 4000

# 反映: _meta.md の「goal の状況」枠を更新する
uv run python tools/goal_status.py novels/NNN_作品名 --write-meta
```

[完了後に章構成の比較を依頼した場合](../workflow/goal-mode.md#書き終わってから章の区切りを相談する)に限り、次の操作で依頼を管理できます。数字は執筆する章の範囲です。比較したい箇所は `--review-focus` で指定します。

```powershell
uv run python tools/goal_status.py novels/NNN_作品名 --review-request 3 5 --review-focus "第4章と第5章の境目" --write-meta
uv run python tools/goal_status.py novels/NNN_作品名 --review-check <登録時のID>
```

登録時に `--require-fair-copy` や `--chars` を付けると、各章に同じ条件を適用します。清書済みかどうかは現在の章の記録と「章別文字数」表で確認します。表では旧作の「清書」も「清書済」として扱います。「清書中」は未達です。過去の章で表や状態が欠けると終了コード2で `record_issues` に対象章を示します。清書の実績を確認し、章別文字数表に状態を記録してから再確認してください。`--review-check` は読み取り専用です。終了コード0は対象章の機械確認に成功、1は未達・判定不能・途中作業あり、2は依頼IDや記録などの確認が必要です。評価結果など依頼固有の条件は別に確かめます。対象章の問題は `blockers`、作品全体の検査や作業の問題は `project_blockers` に分けて表示します。設計の最終章が読める場合は、その章まで登録できます。新規登録時に前回の提示済み・取消済みの依頼を履歴に残します。比較の提示時は `--review-done <ID> --write-meta`、取消時は `--review-cancel <ID> --write-meta` を使います。各操作で本文や設計書は変更しません。

状態の定義と読み方は [goal モードで依頼する](../workflow/goal-mode.md#状況を確認するgoal_status) を参照してください。

---

### `novel_finish_next.py` — 章の仕上げの続き

「仕上げて」と頼んだ章で、どの作業から再開するかを確認します。本文や採否表は変更しません。未返答の案や保存途中の作業があるときは、先にその続きが分かります。

```powershell
uv run python tools/novel_finish_next.py novels/NNN_作品名 --chapter 3 --json
```

通常の評価ループと goal の両方で、対象章の完了記録を探します。同日の記録が食い違う場合は版の確認を求めます。仕上げ済みの版と現在の本文が同じなら、もう一度清書する必要はありません。古い記録で版を確かめられない場合は、前回の記録と本文を照合してください。

### `novel_chapter_arrange.py` — 章割り案の照合

[採用した章割りを反映する前](../workflow/friendly-entry.md#選んだ章割りを設計に反映する)に、現在の設計書と変更案の全文を照合します。次の例は変更前の第2〜3章を対象にします。

```powershell
uv run python tools/novel_chapter_arrange.py novels/NNN_作品名 candidate.md --first 2 --last 3
```

第1章から連番の設計書で、`1. 出来事` 形式の章項とその継続行を比較します。元の章項は字下げや番号の飛びを許容し、変更案の対象章・改番する後続章は1からの連番で確認します。番号のない旧作では比較で止め、現行化を別途相談できます。章数が変わるときは後続章の改番も表に含めます。既稿への影響や章項の欠落、順序・文言の変更などを検出すると終了コード1を返します。ツールは対応表と原文差分を表示し、ファイルを変更しません。終了コード0でも「要確認」にある章参照や必須条件の増減、話者、回収先、章末の状態を確認してください。

#### 採用した展開の変更を照合する

章項の順序を変える場合や場面を追加・削除する場合に限り、上のコマンドに `--changes changes.json` を加えます。次は旧第3章の最初の出来事を新第2章の冒頭へ移し、旧第2章の第2項を削除して、新第2章の第4項に別の出来事を足す例です。

```json
[
  {"old": "3.1", "new": "2.1", "text": "娘が手紙を見つける。"},
  {"old": "2.2", "new": null, "text": "娘が駅で列車を待つ。"},
  {"old": null, "new": "2.4", "text": "娘が封筒の住所を母に見せる。"}
]
```

章を丸ごと削る場合は、残す隣章を含めた範囲を作者と確認し、`--first` と `--last` で指定してください。たとえば第2章を削って第3章を繰り上げる場合は `--first 2 --last 3` です。旧位置と新位置が同じ項は移動一覧に含めません。

章参照の番号だけを直した場合は、章数が同じでも「参照変更」として表示します。参照先が正しいかは対応表と原文差分で確認してください。確定台詞は場面ごと移せます。台詞自体の書き換えや削除はできません。

`text` には章項の番号を除いた原文（移動時は変更前の文）を入れます。続きの行は `\n` でつなぎます。照合では指定した章項を一度ずつ突き合わせ、残りの章項の順序と文言が変わっていないことを確かめます。対応表には「移動」「削除」「追加」が表示されます。作者の承認内容や前後の因果は別に確認します。

### `novel_chapter_batch.py` — 既稿の再構成と復旧

[既稿の章境界を変更する](../workflow/friendly-entry.md#書き終えた章の境目を移す)ときに使います。通常は Monogatari Coach が操作します。以下は旧第1〜2章で切る位置を変える例です。

```powershell
uv run python tools/novel_chapter_batch.py inspect novels/NNN_作品名
uv run python tools/novel_chapter_batch.py prepare novels/NNN_作品名 move01 --first 1 --last 2
```

`inspect` は本文、途中作業、検査設定、場面ごとの最新の実行状況と資料を読み取ります。`prepare` は承認後に実行します。旧章の対象範囲は連続する既稿で指定します。分割・統合による後続章の改番も照合に含めます。作業名は半角英数字で始まる64文字以内で、英数字・ハイフン・下線を使えます。

作品の `_work/chapter_arrange/move01/` にある `before/` は退避用です。`after/` の本文、設計書、`_meta.md` だけを編集します。章別文字数表は `uv run python tools/novel_meta_char_table.py render novels/NNN_作品名/_work/chapter_arrange/move01/after` で再計測します。出来事同期の一行に対象章と `op=move01` を含め、`mapping.md` に `承認範囲:` と `照合済み:` の行を加えて照合した内容を記録します。

```powershell
uv run python tools/novel_chapter_batch.py check novels/NNN_作品名 move01
```

`check` は先頭の `# 第2章　章題` などの章番号と本文ファイル名を照合します。章見出し・空行・前付け・章末表示を除いた本文行について、一致と順序を確認します。`transfers` の行番号もこの本文行を数えます。「要確認」には見出しの変更・追加・削除、前付け、空行位置、設計書と `_meta.md` の差分を表示します。空行位置は前付けと章見出しを外したファイル内の行番号です。

対象章の番号付き章項・継続行、確定台詞、章・項の解決、章別文字数と合計も照合します。章項の修正が必要な場合は、承認を得てから前節の形式で `mapping.md` の隣に `changes.json` を置きます。番号のない章は比較までです。出来事の意味、話者、章末の状態値は本文と設計を読み比べます。ファイル一覧には統合で削除する本文も含まれます。

```powershell
# 検査した差分と作者の承認範囲が一致したときだけ実行します
uv run python tools/novel_chapter_batch.py apply novels/NNN_作品名 move01 --approved <checkで得たapproval>
```

検査値は変更案を特定するための値です。作者の承認は別に確認します。`apply` は同じ作品のストーリー反映を排他制御し、本文、設計、進捗の順に保存します。各章・項の新旧の照合記録は `batch.json` に残ります。複数ファイルの保存中には一時的に新旧が混在するため、その間は作品を編集しないでください。

保存エラー時には変更前の内容に戻します。強制終了で未完了のまま残ったときは次の操作で旧版を復元します。他の編集や別作業のロックがあれば停止します。復旧後は新しい作業名で準備します。退避が完了する前に準備が止まった場合も別名で再試行できます。旧手順で準備中の記録だけが残った場合は `recover` で取り消せます。

```powershell
uv run python tools/novel_chapter_batch.py recover novels/NNN_作品名 move01
```

### `novel_pending_work.py` — 途中の作業の一覧

章構成の反映が準備中・未完了の場合は、作品の途中の作業に対応表の場所が表示されます。「続きを」と頼んだときも、変更前の控えや変更案と保存状態を照合してから先に進みます。

作品に途中で止まっている作業が残っていないかを一覧にします。Monogatari Coach は「続きを」「お任せで最後まで書いて」「小説全体の会話を自然な流れにできますか」などを受けたとき、始める前にこれを実行します。読み取り専用で、ファイルは書き換えません。

集めるのは次の5種類です。日付の古い記録や、古い置き場の記録も含めます。

- 未完了の評価ループ（評価2を別の AI に頼んで待っているものを含む）
- goal の採否表と、途中で止まっている評価ループの採否表で、まだ答えていない確認待ち（完了したループの採否表は見ません）
- お任せで採った直しと、作者が承認した直しのうち、反映の途中で止まったもの（子エピソードは、設計を直す前・保存の前・検証の前・同期の前のどこで止まったかを出します）
- 全体の会話の見直しで、途中か、案への返答待ちのもの
- 本編起草前の人物プレビューで、確認完了・タグ作成済み（タグだけ）・明示スキップになっていないもの（記録が無ければ設定から未着手。読めない記録はエラー）

```bash
# 確認: 章ごとの途中の作業と、作品全体の途中の作業を表示する
uv run python tools/novel_pending_work.py novels/NNN_作品名

# 同じ内容を JSON で出す
uv run python tools/novel_pending_work.py novels/NNN_作品名 --json
```

記録の置き場が新旧で重なっている、ファイルが読めないなどで確かめられないときは、終了コード 2 を返します。このときは「途中の作業なし」ではありません。人物プレビューの設定や進行記録が読めないときも同じです。

---

### `chapter_baseline.py` — METRON の保存稿と現行稿の比較

`compare` で章の差分と保護中の行を調べます。改行コードだけの違いは差分に含めません。保存直前の照合にはファイル全体のハッシュ `current` を使います。比較元が不明なら、作者の承認後に限り `adopt` で現行稿を退避し登録します。`--run` で指定した旧 publish は参考比較だけに使います。

```powershell
uv run python tools/chapter_baseline.py compare novels/NNN_作品名/_novel_text/novel_text01.md
```

直接保存は `save <章正本> --expected <current> --candidate <作業稿>` で行い、退避先 `backup` と新しい `current` が返ります。手直しと重なる変更は停止します。作者が該当案を採用した場合だけ `--approved-overlap` を使います。仕上げの全段が終わったら `finish <章正本> --expected <最終保存時のcurrent>` で保護を閉じます。

### `character_preview.py` — 本編起草前の人物プレビュー

`offer` は未応答や行なしの作品で、初稿前の案内が必要かを返します。改訂枝は対象外です。案内後に末尾へ `shown` を、設定変更後には `TAG`・`IMAGE`・`OFF` のいずれかを付けると履歴を記録します。

作品の `CHARACTER_PREVIEW` 設定と、進行記録（`_work/character_preview/state.json`）を読みます。画像生成の成功判定（接頭辞のスナップショットと今回の1枚）もここです。操作の流れは [本編起草前の人物プレビュー](../workflow/character-preview.md) を参照してください。

```bash
# 設定と進行を表示する
uv run python tools/character_preview.py offer novels/NNN_作品名
uv run python tools/character_preview.py load novels/NNN_作品名

# 未完了なら途中作業として出す
uv run python tools/character_preview.py pending novels/NNN_作品名

# 生成直前の既存画像ハッシュ
uv run python tools/character_preview.py snapshot --output-dir novels/NNN_作品名/tag/yuzuha --prefix yuzuha_001_normal
```

採否表は、行の区分（`保留（…）`・`承認（…）`・`反映（お任せ採用）`・`反映（goal 自動採用）` など）と `[段]`・`[反映済み]` の印だけで判定します。印が無い・成功を示していない行や、答えたかどうかが古い書き方で読み取りにくい行は「確かめる」として出すので、Monogatari Coach が元の記録を確かめて印を足します。答えた判断を決め直すことはしません。

---

### `novel_char_count.py` — 文字数集計

小説本文（`_novel_text/*.md`）の文字数を Unicode NFC コードポイントで集計します。エディタの文字数カウントではなく、このスクリプトの結果を公式数値として扱います。

```bash
# 作品フォルダ全体（章別 + 合計）
python tools/novel_char_count.py novels/NNN_作品名

# 特定ファイルのみ
python tools/novel_char_count.py novels/NNN_作品名/_novel_text/novel_text01.md

# 原稿用紙換算も併記（既定 400 字詰め、--genko-chars で変更可）
python tools/novel_char_count.py --genko novels/NNN_作品名
python tools/novel_char_count.py --genko-chars 200 novels/NNN_作品名
```

章末ステータスのブロック（`<!-- status:begin -->`〜`end`）と通知の行（`<!-- status:line -->`）は既定で数えません。含めて数えるときは `--include-status-block` を付けます。

`--genko` は「実文字数 ÷ 1枚あたり文字数」の簡易換算を小数第1位で表示します（四捨五入表示のため、例: `401` 字は `1.0枚`、`33,597` 字は `84.0枚`）。改行・見出し・Markdown 記号を含む実文字数ベースの換算であり、20字×20行の厳密な組版枚数ではありません。`--genko-chars` は 1 以上の整数を受け付け、指定すると `--genko` を暗黙に有効にします。未指定時の出力形式は従来どおりです。

---

### `novel_status_display.py` / `novel_web_export.py` — 章末ステータス

作品の `status_display.md` を作り（`init`）、章末ブロックを検査・書込み・移動（`check` / `write` / `move`）します。`novel_web_export.py` は印だけを外した Web 投稿稿を `_novel_text_re/` に書き出します。使い方は [章末ステータスと本文内の通知](../workflow/chapter-status.md) を参照してください。

```bash
# 作品の status_display.md を作る（既存は上書きしない）
uv run python tools/novel_status_display.py init novels/NNN_作品名 --style notice_log

# 完成した第3章の章末ブロックを確かめる
uv run python tools/novel_status_display.py check novels/NNN_作品名 --completed-chapter 3

# Web 投稿稿を書き出す（まず --dry-run で対象を確認）
uv run python tools/novel_web_export.py novels/NNN_作品名 --dry-run
uv run python tools/novel_web_export.py novels/NNN_作品名
```

---

### `design_density.py` — 章の設計密度

`design_specification.md` の章ごとに、番号付きの出来事の件数と章の目標字数から、1項あたりの見込み字数を出します。設計書も本文も書き換えません。目標は、`--target` で渡した字数か、章の「**分量目安**：」の書き出しの字数だけを使います（同じ行の「初稿は 7,983字」のような実測は使いません）。どちらも無い章は「保留」です。出来事として数えるのは、章見出しの下で行頭（字下げなし）から始まる番号付き項目だけです。字下げした入れ子の補足と、コードブロックの中は数えません。

```bash
# 全章
uv run python tools/design_density.py novels/NNN_作品名

# 第3章を、伝えられた目標 4000字で判定する
uv run python tools/design_density.py novels/NNN_作品名 --chapter 3 --target 4000
```

判定は、300〜360字/項が推奨帯、450字超が少なすぎ（企画段階で子エピソードを検討）、250字未満が多すぎ（統合を提案）、それ以外（250字以上300字未満、360字超450字以下）が帯の外だが許容です。推奨件数の列は目標 ÷ 360 〜 目標 ÷ 300 です（4000字なら12〜13項）。以前の帯（500〜800字）で作った既存の作品は少なすぎや多すぎと出ることがありますが、Gate B をやり直すか「密度を直して」と頼まない限り、Monogatari Coach は判定だけを理由に項を足したり統合したりしません。基準は `_how_to.example/length_ops.md` §4.7 にあります。

---

### `novel_length_judge.py` — 清書のあとの章の分量の判定

清書を終えた章の合計字数を、章の目標字数と場面の床で判定します。本文も設計書も書き換えません。章末ステータスのブロックと通知の行は数えません。

- **章の分量**は今回の指定、設計書の該当章の `**必須字数**：6000字`、`**分量目安**：6000字` の順に読みます。範囲は下限を使います。必須下限は一字でも不足すれば未完了です。読めない必須下限は保留し、読めない目安は場面の床があれば床で判定します。
- **分量目安**は10%を超える不足を報告します。15%を超える不足（`below`）でも章項を照合し、必要な場面とほかの条件が揃えば完了できます。完了は `complete` で確認します。明示の調整（`--target`）は15%不足まで許容します。
- **場面の床**: METRON を使う作品では、その章の場面の床 × 0.9 の合計と比べます。清書のあとの本文には場面の境目の印が無いので、場面ごとの判定は後追い計測で見ます。

```bash
# 第3章を判定する（終了コード 0 = 完了、1 = 未完了、3 = 保留。目標も場面の床も無い章は保留になる）
uv run python tools/novel_length_judge.py novels/NNN_作品名 --chapter 3

# 伝えられた目標 8000字で判定する。JSON で受け取る
uv run python tools/novel_length_judge.py novels/NNN_作品名 --chapter 3 --target 8000 --json

# 今回だけ下限を厳守する
uv run python tools/novel_length_judge.py novels/NNN_作品名 --chapter 3 --required 6000 --json
```

既稿の仕上げ・補修・深化では、句読点検査後も `--draft` は不要です。METRON OFF の初稿を保存するときは、作業フォルダの `loop.md` と依頼IDを指定します。句読点の検査前に `--begin --draft first`、全項の検査通過後に `--draft checked` を使います。各版は作業フォルダの `drafts/` に保存されます。異なる本文で同じ版を上書きできません。退避に失敗したら修正を始めず、保存先を確認してください。

評価2と最終通読では、次のコマンドで章を冒頭から読みます。表示末の「次」に続く引数を同じコマンドに付け、末尾まで繰り返します。途中で本文が変わると停止するので、先頭から読み直してください。

```bash
uv run python tools/novel_chapter_read.py novels/NNN_作品名 --chapter 3
```

表示した版と範囲の確認には、同じコマンドに `--sha256` と `--verify` を付けます。例えば表示が `[0,1600)` と `[1600,2800)` の2回なら、表示時のハッシュ値と `--verify 0:1600 1600:2800` を渡します。本文を変更した場合は字数が同じでも先頭から読み直します。照合で確認できるのは入力した範囲の連続性と版の一致までです。

数値の正は `tools/metron/length.py`、基準は `_how_to.example/length_ops.md` §4.1 です。

---

### `novel_sub_episode_need.py` — 短い章に出す「足せる出来事」の件数と置き場所

既稿に足す出来事の候補数を調べるときは、追加分を `--add-chars 1000`、仕上がりの合計を `--expand-to 5000` で指定できます。どちらも章全体が対象です。追加後は最初に出た `chapter_target` を `--expand-to` で指定して残りを確認します。採否表に区分 `増量開始（子エピソード）` の行があると、提案の回数はそこから数え直します（「足さない」は解けません）。 同日にお任せと通常の作業を切り替えても回数がずれないよう、依頼の最初に一度だけ、行を足す前の `--json` の `triage.max_round` をメモ欄に `開始前の最大提案番号: 2` のように記録します。

分量目安の不足だけでは案を出しません。METRON ON は場面の床、OFF は必須下限や明示した調整の許容下限を使って提案の要否を判定します。描写の改善だけでは伝わらず人物の行動が必要な場合は、`--story-reason` に理由を渡して一案を検討します。保存した記録を読み、場面ごとの不足字数・不足率・必要な案の件数・置く Beat の順を出します。案の中身は作らず、ファイルも書き換えません。

```bash
# 第3章で案を出すか、何件・どこへかを表示する
uv run python tools/novel_sub_episode_need.py novels/NNN_作品名 --chapter 3

# 同じ内容を JSON で出す（OFF の作品で目標字数を指定するときは --target）
uv run python tools/novel_sub_episode_need.py novels/NNN_作品名 --chapter 3 --target 5000 --json
```

結果は「案を出す」「案なし」「保留」「止める」のどれかです。今の本文と保存の記録の版が合わない、記録が読めないときは「保留」で、案は出しません。採否表で「足さない」と答えた章や、案を2回出した章は「止める」です。

終わりが駆け足のまま残る章では、案を章の山より後に置く順で並べます。山は、Monogatari Coach が書く前に作る場面表で決め、`beats.yaml` の章項の注に `# 章項9（章の山）` のように残します。この印が無い古い記録では、重みが heavy の最後の Beat を山とみなします。その Beat が場面の最後にあるときは「山を確かめる」と注記されます。

### `novel_sub_episode_sync_check.py` — 足した出来事の同期の確認

足せる出来事を承認したあと、設計の章の項・場面の記録（`beats.yaml`・`episodes.yaml`）・保存した本文がそろっているかを確かめます。読み取り専用です。

```bash
# 第3章の同期を確かめる（途中でも食い違いが無ければ終了コード 0）
uv run python tools/novel_sub_episode_sync_check.py novels/NNN_作品名 --chapter 3

# 足した子エピソードの同期が終わったかを確かめる（終わっていなければ終了コード 2）
uv run python tools/novel_sub_episode_sync_check.py novels/NNN_作品名 --chapter 3 --episode ep-eliza-cloth --require-complete --expect-eol design_specification.md=crlf
```

項の番号の切れ・同じ項の二重の追加、場面の注の章項番号、子エピソードの範囲の引用（保存したときの稿で確かめます）、改行の混ざりを見ます。`--expect-eol` で編集前の改行の種類を渡すと、全行の改行が変わったことも見つけます。

---

### `novel_deepen_candidates.py` — 深める箇所の候補の目印

清書や「深めて」の依頼のときに、Monogatari Coach が深める箇所を選ぶ参考として使う道具です。章の本文を読み、本文にそのままある文を引用して候補を出します。本文・設計・機械の記録は書き換えません。

```bash
# 第4章の候補を出す（既定 8 件まで）
uv run python tools/novel_deepen_candidates.py novels/NNN_作品名 --chapter 4

# 件数を絞り、機械可読で出す
uv run python tools/novel_deepen_candidates.py novels/NNN_作品名 --chapter 4 --limit 5 --json
```

出る候補は次の4種類で、それぞれに増やし方（「その出来事の動作と、相手の反応を書く」など）が付きます。

- 要約で流した箇所（「やがて」「その後」などの語を含む地の文の文。「その後の欄」のような順番・位置の言い方と、文の途中の「それから」は数えません）
- 山場の地の文に台詞が無い（重い Beat で、会話の往復が計画の下限に届かない）
- 会話が骨だけ（地の文を挟まずに台詞が3つ以上続く。Beat が分かるときは重い Beat だけ）
- 終盤を急いでいる（目安。最後の Beat が、ほかの Beat に比べて計画より大きく短い）

METRON の作品では、本文と同じ印つきの稿があれば Beat ID を付けます。無いとき（清書で本文が変わったとき）や METRON の無い作品では「Beat 不明」で出します。動機の見えない判断は出しません（設計の因果検査で拾います）。

候補は参考の目印で、深める箇所の決め手にはしません。これまでの清書で書き足された所と比べたところ、候補の近くに入った書き足しは、でたらめに置いたときより少なかったためです。採るかどうかは、引用を読んで決めます。

---

### `novel_instructed_addition.py` — 指示加筆の同期の記録

「この場面に〇〇を足して」と頼んだあと、Monogatari Coach は本文を書いてから、設計書・`_meta.md`・子エピソード・Beat・イベントへ順に同期します。このコマンドは、その段がどこまで進んだかを `_work/additions/` に残します。本文も設計書も書き換えません。途中で止まっても、最初の未完了の段から続けられます。

- 段は、本文の保存 → 設計書と `_meta.md` → 子エピソードの登録（出来事を足したとき）→ Beat の直し（METRON を使う作品）→ イベント（CHRONOS を使う作品）の順です。順番を飛ばすと止まります。
- 子エピソードの段では、`episodes.yaml` に範囲（`span` の開始・終了の引用）が入り、`span_pending` が外れていることを確かめます。
- Beat とイベントの段は、直す必要が無ければ理由を付けて飛ばせます。本文の保存・設計書の同期・子エピソードの登録は飛ばせません。

```bash
# 記録を始める（kind は event＝出来事を足す、detail＝ディテールを足す）
uv run python tools/novel_instructed_addition.py start novels/NNN_作品名 --chapter 3 --kind event --instruction "駅の場面に母との会話を足す"

# 段を済ませる（ID は start が表示する）
uv run python tools/novel_instructed_addition.py mark novels/NNN_作品名 ch03-20261122T101500 --step text_saved
uv run python tools/novel_instructed_addition.py mark novels/NNN_作品名 ch03-20261122T101500 --step episodes --scene-id ch03-001 --episode-id ep_mother
uv run python tools/novel_instructed_addition.py mark novels/NNN_作品名 ch03-20261122T101500 --step beats --skip --reason "今の intent に収まる"

# 進み具合を見る（終了コード 0 = 完了、3 = 未完了）
uv run python tools/novel_instructed_addition.py status novels/NNN_作品名 ch03-20261122T101500
```

---

### `novel_meta_char_table.py` — 章別文字数表の生成と照合

`_meta.md` I.1 の「章別文字数」表を、`novel_char_count.py` と同じ数え方で生成・照合します。このコマンドは `_meta.md` を書き換えません。表がある作品だけ在庫の正本として使い、無い作品へは自動では足しません。

章別の在庫を表へ写したいとき、ユーザーが作品フォルダを指定すると、Monogatari Coach は `render` で Markdown 表を出し、ストーリー反映経由で `_meta.md` へ写します。数字が表と本文でずれていないかは `check` で確認できます。

```bash
# 表を標準出力する（状態列は既存表を引き継ぐ。新規行は初稿）
python tools/novel_meta_char_table.py render novels/NNN_作品名

# 表と集計が一致するか確認する（表が無ければ終了コード 0）
python tools/novel_meta_char_table.py check novels/NNN_作品名

# 原稿用紙換算の注記行の欠けも失敗にする（CI・点検用）
python tools/novel_meta_char_table.py check novels/NNN_作品名 --require-genko
```

状態列は、`初稿`（清書をまだ当てていない章）、`清書済`（最後の本文変更が清書だった章）、`清書中`（清書のあとに加筆・手直しをした章。もう一度清書するかはユーザーが決めます。「深めて」のあとに「仕上げて」を待つ章は、この知らせの対象外です）の3つです。`render` は今の表の状態を引き継ぐだけで、`清書済` へは自動で変えません。

`render` の出力をコピーして、意図した `_meta.md` の同節へ貼れます。合計行の下には、`calc_genko_pages()` による400字詰め簡易換算の注記行（小数第1位、例: `- 原稿用紙換算（400字詰め簡易）: 84.0枚`）が1行付きます（表の5列構造は変えず、既存作品との互換を保ちます）。

原稿用紙換算の注記行は、**新しく表を作るとき・表を更新するときの標準**です。`check` は注記行が無ければ WARN を出し、注記の枚数が本文の集計とずれていれば終了コード 1 にします。`--require-genko` を付けると、注記行の欠けも終了コード 1 にします。`check` が終了コード 1 のときは、表の数字か注記の枚数が本文の集計とずれています。設計書の想定総文字数は目標であり、この表の在庫とは混ぜません。

---

### `novel_punctuation_metrics.py` — 句読点指標の集計と任意ゲート

本文の読点密度・一文あたり読点数・平均文長・接続助詞後読点率・句点誤配置を集計します。地の文と会話文はカギ括弧で分離します。付けない場合は計測だけで、終了コードは 0 です。

ユーザーが作品フォルダや `--all` を指定すると、Monogatari Coach は章ファイルを読み、指標表と要約を表示します。`--json` を付けると、比較や回帰用の JSON が標準出力に出ます。

執筆の初稿・場面追記では、同じスクリプトに `--gate` を付けて合否を確認できます。地の文の読点密度が高く、かつ平均文長が短いとき、通常の判定では終了コード 1 になります。片方だけの逸脱は通ります。閾値はスクリプト内の定数です。

<a id="punctuation-exception"></a>

**演出のために句点を残す場合**　METRON と CHRONOS が OFF の作品で、文をつなぐと動作が止まる瞬間や余韻が消える場合に限り、担当者が前後を読み比べて例外を記録します。通常の検査で短文が続いただけでは適用しません。

```powershell
uv run python tools/novel_punctuation_metrics.py novels/NNN_作品名/_novel_text/novel_text01.md --gate --json
uv run python tools/novel_punctuation_metrics.py novels/NNN_作品名/_novel_text/novel_text01.md --gate --json --exception-file punctuation.json
```

2回目に渡す JSON には初回結果の `files[0].path` を `path`、`gate.sha256` を `sha256` として写し、本文の行番号 `line`（整数）、維持理由 `reason`、比較所見 `comparison`、判断者 `reviewer` を記入します。検査結果は `gate.status=fail` のまま、例外が適用されると `gate.decision=accepted_exception` で終了コードは 0 です。別の章や変更後の稿には転用できません。通常の合格に例外記録は不要です。

セリフ内の句点は表示のみで、会話比率も合否に影響しません。沈黙や所作で伝える場面では、会話比率が低くても欠陥とは限りません。

```bash
# 1作品（章別 + 要約）
python tools/novel_punctuation_metrics.py novels/NNN_作品名

# 全作品を作品単位で比較する
python tools/novel_punctuation_metrics.py --all --by-novel

# JSON（比較・回帰用）
python tools/novel_punctuation_metrics.py novels/NNN_作品名 --json

# 執筆完了前の合否（短文かつ高密度なら終了コード 1）
python tools/novel_punctuation_metrics.py novels/NNN_作品名/_novel_text/novel_text01.md --gate
```

実行後、コンソールに読点密度（地の文1000字あたり）と一文あたり読点の分布が出ます。`--gate` を付けたときは、続けて各ファイルの pass / fail / skip が出ます。

要約と同時に、「の」の連鎖の助言も出ます。地の文で「の」を5個以上含む文の割合が、章ごとに15%を超えると `advise` と表示されます。読点を打たずに「の」で語をつなぐと、ゲートは通っても読みにくい文になるためです。助言は合否と終了コードに使いません。`--json` では `no_chain_advisory` に出ます。

---

<a id="work-format"></a>

### `novel_work_format.py` — 作品フォーマットの版と差分

1.1 では[読者の期待と回収計画](../workflow/planning.md#読者が何を待ちどこで応えるかを考える)を確認します。`--json` の `passed` で企画書の `expectation` と設計書の `payoff` を確認できます。旧作では両方とも任意です。1.0 相当の作品で企画書だけを記録すると「部分更新」と表示します。表の期待と章番号は機械で照合し、作者の合意や場面の効果は人が確かめます。

「この作品は今の形式に合っている？」「作品の版を一覧にして」と頼むと、Monogatari Coach は作成時の版、前回確認した版、現在のファイルから判定した版、最新版を並べます。診断だけではどの作品も変更しません。

```powershell
# 1作品の差分を確認します
uv run python tools/novel_work_format.py novels/NNN_作品名

# 全作品を読み取り専用で比べます。--json を付けると集計用の配列になります
uv run python tools/novel_work_format.py --scan-all

# 診断結果を保存する前に、記録内容を確認します
uv run python tools/novel_work_format.py novels/NNN_作品名 --dry-run

# 内容を確認した後、この作品の _meta.md に診断結果を保存します
uv run python tools/novel_work_format.py novels/NNN_作品名 --apply
```

| 表示 | 読み方 |
|---|---|
| 作成 | 新規作成時に使った版です。以前の記録がない場合は「不明」のままです。 |
| 記録 | 前回保存した診断で適合を確認できた版です。未確認なら「—」です。 |
| 実態 | 今のファイルで条件を満たす最も新しい版です。記録した版の条件を満たさなくなった場合は「記録要確認」と表示します。 |
| 最新 | [版履歴](../../_how_to.example/work_format.yaml)の最新版です。初版は 1.0 です。 |

単作の診断では、各項目に「本文への直接的な影響なし」「今後の執筆に影響」「既稿との照合が必要」「作者判断が必要」のいずれかを表示します。本文がない作品では、既稿の照合に代えて今後の執筆への影響を示します。

版ごとに、その版で追加・変更した項目の適用数と、以前の版から引き継いだ条件も含む適合判定を表示します。過去に現行化した日付だけで「部分更新」にはなりません。`--json` の `history` で各版の適用・未解決・廃止項目を確認できます。`--apply` は版や日付、適用項目と残る差分の要約を `_meta.md` に保存します。詳細レポートは自動保存しません。

初版では企画書、設計書、設定、人物、世界観、内部メタ、画像用メタを調べます。執筆済みの章にはスケジュール、選択中のプロファイルには該当する設定・章の欄も確認します。プロファイル定義の `working` は作業用、`standard` は標準です。推奨欄や章末表示の任意項目は欠けても適合を妨げません。内容の妥当性や企画完了は別途確認してください。

「不足」「要確認」の内容を読み、[現行化の手順](../workflow/novel-revision-branch.md#古い形式を今の形にするとき)で必要な箇所だけを整えます。たとえば用語節を更新した後は、上の `--dry-run` と `--apply` の両方に `--updated world` を追加します。複数項目なら `--updated` を繰り返します。未確認の項目は指定できません。

保存時に対象作品を再診断し、適用項目・残る差分・診断日を記録します。`--updated` を指定した場合だけ現行化日も更新します。変更前のメタは `_novel_text_backup/` に保存します。設計や本文の書き換え、Gate B の再実施、全作一括保存は行いません。終了コード 0 は処理成功を表し、適合は「実態」と差分で判断できます。

---

### `novel_migration_audit.py` — 旧形式の現行化診断

古い基本設計を今の形へ揃える前に、欠けと要確認を読み取り専用で一覧します。Gate A（`novel_project_check`）の合否には使いません。作品ファイルは変わりません。

全作共通の欄（6ファイル、`CHAPTER_STATUS`、あらすじ、分量目安、状態変化、契約）に加え、画像用の `_meta.yaml` の有無を不足にします。無いときは `novel_scaffold.py --meta-only` で足せます。METRON の ON/OFF とは別です。`config.md` の検査レイヤ行（METRON / CHRONOS / AUDIT_LOG）が無ければ要確認にします。行なしは暗黙で OFF / OFF / ON です。書くかは確認のあとです。新規作成の既定 ON は当てません。プロファイル任意欄（例: 治療深度・越え方）は、`_meta.md` で選んだ葉、設計書の深度行、`config.md` のジャンルのいずれかで発火したときだけ要確認にします。発火していない作品には出しません。執筆の本線（`prepare` の new など）では同じ発火で必須の章欄が無ければ止まります。Gate A の必須ファイル確認には混ぜません。

```bash
# 確認（読み取り専用）— 不足・要確認・情報を表示する
uv run python tools/novel_migration_audit.py novels/NNN_作品名

# 全作品を一覧（読み取り専用）— 欄なし・未記入・対象外をまとめて見る
uv run python tools/novel_migration_audit.py --scan-all

# JSON で出す
uv run python tools/novel_migration_audit.py novels/NNN_作品名 --json
```

実行後、不足と要確認が一覧になります。プロファイル任意欄の定義は `_how_to/format_manifest.yaml`（無ければ `_how_to.example/format_manifest.yaml`）から読み、欄なし・未記入・記入済みの3状態で表示します。直す作業は承認のあとです。手順は [古い形式を今の形にするとき](../workflow/novel-revision-branch.md#古い形式を今の形にするとき) です。

---

### `novel_format_sync.py` — 欠けているフォーマット欄の空枠を差し込む

マニフェスト（`format_manifest.yaml`）だけを根拠に、`config.md` の表の行や `design_specification.md` の章欄で「欄なし」になっている箇所へ空枠（例: `（未記入・要確認）`）を差し込みます。既定は差分表示のみで、ファイルは変わりません。

```bash
# 確認（表示のみ）— 差し込む空枠と差分を確認する
uv run python tools/novel_format_sync.py novels/NNN_作品名

# 書き込み（差分を確認してから）— _novel_text_backup/ へ退避してから置き換える
uv run python tools/novel_format_sync.py novels/NNN_作品名 --apply
```

`--apply` 実行時は、ストーリー反映の途中や排他中であれば中止します。深度など必須の章欄が未決の章には、推奨欄の空枠を入れません（2段階）。既存の記入済み欄・未記入行・BOM・改行コードは変更しません。

---

### `novel_project_check.py` — 必須ファイル確認

執筆開始前に、作品フォルダの必須ファイル・ディレクトリが揃っているかを確認します。終了コード 0 で「問題なし」です。**既定で `character.md` の構造 lint（`plan` profile）も実行**されます。

```bash
# 基本確認（character.md 構造 lint 含む）
python tools/novel_project_check.py novels/NNN_作品名

# character.md 構造 lint をスキップ
python tools/novel_project_check.py novels/NNN_作品名 --no-character-structure

# Tag Mode 済みを必須にする場合
python tools/novel_project_check.py novels/NNN_作品名 --require-tag

# 漫画フォルダまで揃えたい場合
python tools/novel_project_check.py novels/NNN_作品名 --require-manga-dir

# G3 足切り通過を必須にする場合（_meta.md または最新 _reader/*.md を確認）
python tools/novel_project_check.py novels/NNN_作品名 --require-slush-g3

# 本文と設計書（執筆スケジュール・章分割）のズレを警告表示
python tools/novel_project_check.py novels/NNN_作品名 --check-story-sync

# ズレを NG（失敗）扱いにしたい場合
python tools/novel_project_check.py novels/NNN_作品名 --strict-story-sync

# METRON / CHRONOS のフラグと成果物の対応を確認（欠落は WARN）
python tools/novel_project_check.py novels/NNN_作品名 --check-inspection-layers

# _meta.yaml 等を不足分だけ作成してからチェック
python tools/novel_project_check.py novels/NNN_作品名 --bootstrap

# 未作成の NNN_タイトル を --bootstrap する場合の明示 OFF
python tools/novel_project_check.py novels/NNN_作品名 --bootstrap --metron OFF --chronos OFF
```

`--require-slush-g3` は、`_meta.md` に「足切りステータス: G3合格」が記録されているか、または最新の `_reader/YYYYMMDD_HHMM.md` に「スコア ≥ 55 かつ読むべき」が記録されているかを確認します。投稿前のゲートや校正着手前の確認に使います。

`--check-story-sync` は、`_novel_text/novel_text*.md`（本文の実在状況）と `design_specification.md` の「執筆スケジュール」節を照合し、次のような形式的なズレを警告します。既定では警告表示のみで終了コードは変えません（`--strict-story-sync` を付けると NG 扱い）。

- ある章の本文ファイルがあるのに、執筆スケジュールがその章を「未着手」等のままにしている。
- 前半・後半（項）に分割した本文ファイル（例: `novel_text01_1.md`）があるのに、設計書側に分割の記載が見当たらない。

本文の意味内容までは判定せず、章番号・ファイル存在・スケジュール表記の食い違いだけを見ます。出来事リストの意味一致は検査しません。執筆後の設計書同期（スキル `novel-story-reflection`）の補助として、`dry-run` 的に警告を確認する用途で使います。確定出来事の同期と lock / journal 操作は `story_reflection_op.py` を使います。

`--check-inspection-layers` は `config.md` の「## 基本情報」表にある `METRON` / `CHRONOS` / `AUDIT_LOG` を読みます。`METRON` / `CHRONOS` は行なしまたは `OFF` が対象外、`ON` なのに `_work/metron/` または `chronos/` が無い場合は WARN（終了コード 0）です。METRON が ON のときは、空の `_work/metron/` と、本文がある章で対応する `contract.yaml` / `beats.yaml` / run が欠けている未計測章も WARN に列挙します。これらの WARN で本文保存の完了を取り消しません。`AUDIT_LOG` は行なしが ON、`OFF` のときだけ査証ログの自動追記を止めます。未知値・重複キー・既存 `config.md` の読込失敗は設定エラー（終了コード 1）です。個別の `metron_cli.py` / `chronos_cli.py` はこのフラグを読みません。

未作成フォルダを `--bootstrap` するときは、`--metron` / `--chronos` の既定も ON です。作成時の確認に返答がない場合は「未応答・既定 ON」を `config.md` に記録します。

`--check-inspection-layers` は、METRON が ON の作品で、本文のある章ごとに契約・Beat・run の有無と、run が測った本文と今の本文が一致するかを確かめます。計測のあとに清書などで書き換えた章は「計測が古い」と表示され、次の章へ進む前の後追い計測の対象になります。`config.md` の基本情報表に `| METRON_FROM | 5 |` のように書くと、第5章より前は「計測対象外（下書き期）」として扱われます。既存フォルダの `--bootstrap` は設定行や値を変更しません。

---

### `novel_howto_contract_check.py` — 創作技法契約の実在確認

`_meta.md` の Gate B 契約を読み取り専用で確認します。ファイルは書き換えません。Gate A（`novel_project_check`）の必須ではありません。記録パスは `_how_to/` と `_how_to.example/` だけを許可し、`..`・絶対パス・`relative_id` 不一致はエラーにします。新形式で selected に索引・雛形が混ざるとエラーで、葉件数からも外します。旧形式の索引混在は grandfather の WARN です。任意の `pack_id` があるときは `_how_to.example/howto_packs/`（作業用があれば `_how_to/howto_packs/`）を展開し、`pack_add` / `pack_exclude` を加味します。既存作品へパックは自動では付きません。パック展開後に再読するときは、先に `--strict` で終了コードを確認します。0 以外なら欠落または YAML エラーです。`--json` の `present` だけを見ると欠落葉が抜けます。欠落や新形式エラーを失敗にしたいときだけ `--strict` を付けます。

```bash
python tools/novel_howto_contract_check.py novels/NNN_作品名
python tools/novel_howto_contract_check.py novels/NNN_作品名 --json
python tools/novel_howto_contract_check.py novels/NNN_作品名 --strict
```

---

### `story_reflection_op.py` — ストーリー反映の lock / journal

本文保存後に `design_specification.md` の確定出来事と `_meta.md` を同期するときの、排他ロックと operation journal を扱います。エージェントが手で lock や journal を書き換えないための機械操作です。終了コード 0 が成功、2 が未完了です。

```bash
python tools/story_reflection_op.py inspect novels/NNN_作品名
python tools/story_reflection_op.py resolve novels/NNN_作品名 --text novel_text18.md
python tools/story_reflection_op.py hash novels/NNN_作品名/design_specification.md
python tools/story_reflection_op.py evidence novels/NNN_作品名 --text novel_text18.md --intended-design intended_design.md --intended-meta intended_meta.md --out evidence.json
python tools/story_reflection_op.py begin novels/NNN_作品名 --evidence evidence.json
python tools/story_reflection_op.py apply-design novels/NNN_作品名 --file intended_design.md
python tools/story_reflection_op.py apply-meta novels/NNN_作品名 --file intended_meta.md
python tools/story_reflection_op.py lock-inspect novels/NNN_作品名
python tools/story_reflection_op.py lock-release novels/NNN_作品名
```

`evidence` は `begin` に渡す材料（今の設計書・`_meta.md`・同じ章の本文ファイル全部と、意図した全文の hash）を作ります。作品のファイルは書かず、`--out` に既にファイルがあれば上書きせずに止まります。`lock-inspect` は lock と現行 operation を表示するだけで、ファイルは消しません。`begin` / `apply-design` / `apply-meta` / `fail` / `resume` / `close-orphan` / `lock-release` は、読込から全書込みまで OS 排他を保持します。同じ作品へ同時に走らせると、一方だけが成功し、他方は終了コード 2（`LOCK_HELD`）になります。正式名への公開は既存 lock を上書きしません。解除は正式名が消えるまで排他を保持します。削除に失敗したときは正式名を動かさず、終了コード 2（`LOCK_HELD`）になります。`lock-release` は current と最後の状態遷移が `done` / `failed` で完全一致しているときだけ lock を消します。`lock_released` は削除成功後だけ journal に残します。削除失敗では成功イベントを書きません。進行中や孤児の lock は解除しません。チャットで「ロックを消して」とだけ言われても、Monogatari Coach はこのコマンドの判定を通さずに消しません。`close-orphan` は active の孤児だけを `failed` にできます。`done` / `failed` の terminal は変えません。`resume` も terminal は対象外です。

完了報告の見方は `_meta.md` の `出来事同期` 1行です。`第N章出来事（更新|差分なし|未完了）` が残っているかを後続セッションが参照します。`--check-story-sync` は形式検査だけなので、この1行の代わりにはなりません。

---

### `novel_work_migrate.py` — 作品フォルダを新しい構成へ移す

以前の作品では、機械が書く記録（ストーリー反映の状態、執筆接続の run、METRON の場面、評価の中間）が作品フォルダの直下や `_writing/`・`_metron/`・`_reader/_work/` に置かれています。このツールは、それらを場面などの単位ごとに `_work/` の下へ移し、作品フォルダの直下には読む・直すファイルだけが並ぶようにします。移さなくても、以前の作品はそのまま読めます。

### このツールを使う場面

| 場面 | 使い方 |
|------|--------|
| 以前の作品の作品フォルダを整理したい | `--dry-run` で確かめてから移す |
| 古い構成が残っているかを見たい | `novel_project_check.py --check-layout` |
| 移行が途中で止まった（電源が落ちた、強制終了した） | `--recover` |

### チャットへの指示文

これだけ入力すれば動きます。

```text
novels/NNN_作品名 の作品フォルダを新しい構成へ移してください。
```

と入力すると、Monogatari Coach は次のように進めます。

1. `--dry-run` で、何をどこへ移すかを表示し、移してよいかを確かめます。`_meta.md` が以前の形なら、`novel_meta_check.py migrate --dry-run` の要約も一緒に見せます。
2. 承認されたら移します。修復や保存（publish）が途中の場面、ストーリー反映の操作が途中の作品は移さず、その理由を報告します。
3. 移したあとに、`novel_project_check.py --check-layout` で古い構成の印が残っていないかを確かめます。

### 以前の作品を編集するとき

以前の構成のままの作品について「続きを書いて」「清書して」などを頼むと、Monogatari Coach は作業の前に一度だけ「先に新しい構成へ移しますか」と聞きます。

- 移すと答えると、移してから頼まれた作業に入ります。
- 移さないと答えると、その作品では同じことを聞きません（`_work/migration.json` に記録します）。作業は以前の構成のまま進みます。
- 用語照合・一貫性監査・下読み・質問への回答では聞きません。
- 修復や保存が途中の作品では聞きません。

判定は次のコマンドで確かめられます。何も書きません。

```bash
# 依頼の種類（edit / evaluate / read）ごとに、移行を勧めるかと、_meta.md に足す節を表示する
uv run python tools/novel_work_migrate.py novels/NNN_作品名 --advise edit

# 移行を断ったことを記録する（以後は勧めない）
uv run python tools/novel_work_migrate.py novels/NNN_作品名 --decline
```

### コマンド

まず `--dry-run` で、移す単位とファイル数を確認します。ファイルは何も変わりません。

```bash
# 確認（dry-run）— 移す単位とファイル数を表示する
uv run python tools/novel_work_migrate.py novels/NNN_作品名 --dry-run

# 本番（確認してから）— 単位ごとに移す
uv run python tools/novel_work_migrate.py novels/NNN_作品名

# 種類を絞る（story_reflection / writing / metron / reader）
uv run python tools/novel_work_migrate.py novels/NNN_作品名 --kind writing --dry-run
```

実行後、`novels/NNN_作品名/_work/` の下に `story_reflection/`・`writing/<場面>/`・`metron/<場面>/`・`reader/<日付>/` ができます。空になった `_writing/`・`_metron/`・`_reader/_work/` は消えます。ファイルが残っているフォルダは消しません。

移行が途中で止まったときは、次のコマンドで、移行前か移行後のどちらか一方の完全な形に戻ります。止まった単位があると、通常の移行は `--recover` を求めて止まります。

```bash
# 中断した移行を復旧する
uv run python tools/novel_work_migrate.py novels/NNN_作品名 --recover
```

### 仕組み

- 単位（ストーリー反映の3ファイル、執筆接続の場面、METRON の場面、評価の1日分）ごとに、いったん `_work/.migrating/` へ写し、ハッシュを照らしてから名前の変更で切り替えます。移している間、その単位は各ツールが「移行中」として使いません。
- 以前の置き場のファイルを直接消す手順はありません。退けるのは名前の変更だけなので、途中で止まっても `--recover` で戻せます。
- Windows で、誰かが場面のファイルを開いているときなど、以前の置き場を動かせない場合は、何も変えずに `IN_USE` で止まります。ファイルを閉じてからもう一度実行してください。
- 保存済みの記録の中のパス（`_writing/…`・`_metron/…`）は書き換えません。各ツールが読むときに、移した先を解決します。
- 置き場の決め方の詳細は [`work_paths.py`](../../tools/work_paths.py) と、計画 `_workingspace/plans/20261024_work-folder-layout.md` にあります。場面の置き場は `uv run python tools/work_paths.py resolve novels/NNN_作品名 metron <場面ID>` で確かめられます。

---

### `novel_meta_check.py` — `_meta.md` の形の判定と移行

作品の `_meta.md` が、雛形（`_how_to.example/meta.md`）の4部構成（内部メタ・外部メタ・画像と漫画の設定・評価履歴）になっているかを判定し、以前の形の `_meta.md` を雛形の並びへ移します。移すときは、本文の段落・表・コードブロックを節ごとにそのまま並べ替え、見出しだけを雛形の見出しに変えます。対応の決まらない節は末尾の「移行前の節（未分類）」にそのまま置きます。

```bash
# 形を判定する（new / partial / legacy）。書かない
uv run python tools/novel_meta_check.py check novels/NNN_作品名

# 確認（dry-run）— 見出しの変換・足す節・未分類に置く節と差分を表示する
uv run python tools/novel_meta_check.py migrate novels/NNN_作品名 --dry-run

# 本番（確認してから）— 旧版を _novel_text_backup/_meta_vNNN.md に退避して書く
uv run python tools/novel_meta_check.py migrate novels/NNN_作品名

# 必要な節だけ足す（ほかの行は動かさない）
uv run python tools/novel_meta_check.py ensure-section novels/NNN_作品名 evaluation-history

# 新規作品の _meta.md を作る（既にあれば書き換えず、EXISTS と終了コード 3）
uv run python tools/novel_meta_check.py init novels/NNN_作品名
```

- `init` は雛形の説明文を写さず、必須の見出しと空欄の決まり文句だけで作ります。表現ミックスは `- **状態**: OFF` の一行なので、企画の Gate B でそのまま既定の重みを書き込めます。`novel_onboard.py` は新規フォルダでこれを自動で実行します。

- 移す前に、次の3つを確かめます。どれかが満たせなければ、書かずに止まります。
  - 機械が読む記録（次回のタスク・章別文字数の表・評価履歴の表・出来事同期・goal の自動生成ブロック）が、移したあとも同じに取れる。
  - 本文の行が失われない。
  - もう一度移しても差分が出ない。
- 「章別文字数」の表は、雛形の決まりに従って自動では足しません。
- `ensure-section` で足せる節は `phase-status`・`goal-status`・`context`・`evaluation-history`・`inspection-plan`・`gate-b`・`showing-axes`・`expression-mix` です。`showing-axes` と `expression-mix` は移行では自動追加しません。

---

### `novel_character_md_check.py` — character.md 構造 lint

`character.md` の見出し・必須フィールド・表形式を、`_how_to` のチェックリスト YAML（既定: `_how_to.example/character_checklist.yaml`）に基づいて検証します。Tag Mode 前の Plan 段階で書き漏れを検出する用途です（外見の機械正本は `tag/characters/*.yaml`）。`visual` / `plan` profile では **外見の個性** を子項目3件以上で必須とします。

```bash
# 作品フォルダ全体の character.md を検証
python tools/novel_character_md_check.py novels/NNN_作品名

# 厳格モード（移行猶予の WARN も ERROR）
python tools/novel_character_md_check.py novels/NNN_作品名 --strict

# 不足項目の追記案を表示
python tools/novel_character_md_check.py novels/NNN_作品名 --suggest
```

---

### `novel_scaffold.py` — 新規作品の `_meta.yaml` 雛形

Plan Mode で作品フォルダを作った直後に実行します。`_meta.yaml`（雛形: `_how_to.example/_meta.yaml.example`）、`references/novelai/README.md`、`_novel_text/`、`_reader/` を作成します。既存の `_meta.yml` は `_meta.yaml` にリネームします。改訂枝や現行化で yaml だけ足りないときは `--meta-only` を使います（ディレクトリは作りません。既存の yaml は上書きしません）。`--bootstrap` はフォルダも作るので、yaml 専用には使いません。他作品の `_meta.yaml` の中身は見本にしません。

```bash
# yaml だけ作成する（既存があれば上書きしない）
uv run python tools/novel_scaffold.py novels/NNN_作品名 --meta-only

# 新規フォルダ一式（ディレクトリと README も作る）
uv run python tools/novel_scaffold.py novels/NNN_作品名
```

実行後、作品フォルダに `_meta.yaml` があることを確認します。

---

### `novel_code_allocate.py` — 作品番号採番

`novels/` 内の最大番号 +1 で `novel_code` を採番し、`config.md` との整合を検証します。

```bash
python tools/novel_code_allocate.py novels/
```

---

### `novel_text_rewrite_lint.py` — 本文 rewrite 機械 lint

`_novel_text/*.md` を `rewrite.md`（§1・§9）の体裁規則に基づいて検査し、行番号付きで問題を報告します。清書後の取りこぼし確認と、清書完了ゲートに使います。

ルール定義は `_how_to.example/novel_text_rewrite_rules.yaml`（作品単位の上書きは `novels/<作品>/novel_text_rewrite_rules.yaml`）で管理します。

**検出するルール（既定プロファイル `default`）**:

プロファイルによって検出内容を切り替えます。

| `--profile` | 対象ルール | 主な用途 |
|-------------|-----------|---------|
| `default`（既定） | 章メタ・三点リーダー・`。」` | 清書後の取りこぼし確認 |
| `grammar` | セリフ行頭・段落インデント・句読点連続・半角カンマ・空括弧・助詞重複・全角スペース | **執筆直後**のクイックチェック／`--fix` |
| `full` | `default` + `grammar` + `slop` + `negation` の全ルール | 清書前の総合チェック |
| `negation` | 否定文末の比率・時制混在・制作指示混入・「たまま」過多 | 清書前の確認。初稿完了条件にはしない |
| `minimal` | 三点リーダー・`。」` のみ | 旧稿を句読点から直したいとき |
| `padding` | 冗長化の候補（迂言・メタ前置き・抽象への逃げ・重複語）。すべて info | 清書・字数合わせの前に、削る候補を見る |
| `slop` | 低品質文（スロップ）の定型句・記号の候補。すべて info | 起草・清書の前後に、AI が多用する言い回しの重なりを見る |

**検出ルール一覧**:

| rule_id | 内容 | レベル | profile |
|---------|------|--------|---------|
| `chapter_meta_label` | 「第○章」「前章」「次章」などの章番号・ラベル | warning | default/full |
| `chapter_meta_compare` | 「第○章と同じ」等の前章比較 | warning | default/full |
| `author_meta` | 「この章では」「プロットどおり」等の執筆者目線 | warning | default/full |
| `ellipsis_ascii` | 半角 ASCII `...` の連続 | **error** | default/full |
| `ellipsis_wrong_unicode` | 単独「…」（U+2026 × 1） | warning | default/full |
| `dialogue_trailing_period` | 閉じカギ括弧直前の句点（`。」`） | warning | default/full |
| `dialogue_leading_indent` | セリフ行頭の全角スペース（`　「`） | warning | grammar/full |
| `paragraph_indent` | 地の文の行頭インデント不足（見出し直後の第1行も含む） | warning | grammar/full |
| `punctuation_consecutive` | `。。` `、、` など句読点の連続 | **error** | grammar/full |
| `ascii_comma_in_prose` | 英数字以外の直後の半角 `,`（`うん,そう` 等） | warning | grammar/full |
| `empty_dialogue` | 空のカギ括弧 `「」` | warning | grammar/full |
| `duplicate_particle` | `をを` `がが` など助詞の重複 | info | grammar/full |
| `fullwidth_space_double` | 全角スペースの連続 `　　` | info | grammar/full |
| `padding_circumlocution` | 「〜ことができた」「〜という状況になった」などの迂言 | info | padding |
| `padding_meta_preface` | 「言うまでもなく」「ここで少し説明」などのメタ前置き | info | padding |
| `padding_abstract` | 「言葉にできないほど」などの抽象への逃げ | info | padding |
| `padding_redundant_modifier` | 「まず最初に」「非常にとても」などの重複語 | info | padding |
| `padding_measurement` | 「数十センチもない」などの数値による計測 | info | padding |
| `padding_repeated_phrase` | 同じ10字の語句がファイル内で3回以上（3回目の行に1件） | info | padding |
| `slop_em_dash` | EM DASH `—`（U+2014）。日本語のダッシュは `――` | info | slop/full |
| `slop_contrast_frame` | 「単なる〜ではなく」「単なる〜ではありません」「単なる〜を超えて」などの対比の定型 | info | slop/full |
| `slop_hedge_close` | 「と言えるでしょう」「ではないでしょうか」などの締め | info | slop/full |
| `slop_both_sides` | 「どちらが正解というわけでは」「場合によります」「ケースバイケースです」などの両論併記・判断保留 | info | slop/full |
| `slop_invitation` | 「ぜひ〜してみて」「いかがでしょうか」などの呼びかけ | info | slop/full |
| `slop_stock_emotion` | 「胸の奥がじんわり」「どこか〜ような」などの感情の定型 | info | slop/full |
| `negation_sentence_end` | 地の文の否定文末がファイル内 15% 超 | warning | negation/full |
| `negation_tense_mismatch` | 同じ段落に過去形の肯定と現在形の否定が混在 | info | negation/full |
| `author_note_leak` | 「擬音には印を付けない」「執筆注」などの制作指示が本文に混入 | **error** | negation/full |
| `repeat_tamama` | 「たまま」を含む段落が段落数の 40% 超 | warning | negation/full |

`slop` の結果も候補です。一度なら問題のない言い回しも拾うので、同じ場面で重なっていないかを見ます。字義どおり読むと崩れる文（意味破綻）や、省きすぎた見出し（過剰圧縮）は機械では拾えません。系列と文例は `_how_to.example/slop_patterns.md` を参照してください。

作業用の `_how_to/novel_text_rewrite_rules.yaml` がある環境では、ツールはその設定を雛形より優先して読み込みます。既存の調整を残して slop を有効にするには、雛形の `_how_to.example/novel_text_rewrite_rules.yaml` から次の定義を反映します。

1. `rules` に、6件の `slop_*` ルール定義を追加します。同じ ID の定義がある場合は、その `patterns` と `message` に雛形の更新を反映します。独自の調整があれば保持します。
2. `profiles.slop` を追加します。
3. 既存の `profiles.full.rules` に、`slop_em_dash`、`slop_contrast_frame`、`slop_hedge_close`、`slop_both_sides`、`slop_invitation`、`slop_stock_emotion` を追加します。既存のルール一覧と `extends` は保持します。

手順3を省くと、`--profile slop` は使えても、`--profile full` では slop を検査しません。有効化の確認には、作品を対象に次のコマンドを実行します。

```bash
uv run python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile full --verbose
```

出力の有効ルール一覧に、上記6件の `slop_*` が含まれることを確認してください。

`padding` の結果は候補です。焦りや強調のための繰り返し、語り口として意図した前置きは残してかまいません。`--strict` でも終了コードは変わりません。

作業用の `_how_to/novel_text_rewrite_rules.yaml` がある環境で padding を有効にするには、雛形から次の定義を反映します。`padding` は `full` に含まれないため、`profiles.full` は変えません。

1. `rules` に、6件の `padding_*` ルール定義を追加します。同じ ID の定義がある場合は、雛形の更新を反映し、独自の調整があれば保持します。
2. `profiles.padding` を追加します。

有効化の確認には、`--profile padding --verbose` で実行し、出力の有効ルール一覧に6件の `padding_*` が含まれることを確認してください。

作業用の `_how_to/novel_text_rewrite_rules.yaml` がある環境で negation を有効にするには、雛形から次の定義を反映します。`negation` は `full` に含めます。

1. `rules` に、`negation_sentence_end`、`negation_tense_mismatch`、`author_note_leak`、`repeat_tamama` を追加します。
2. `profiles.negation` を追加します。
3. 既存の `profiles.full.rules` に、上記4件を追加します。既存のルール一覧と `extends` は保持します。

`author_note_leak` は error です。「今回は」「読者」「上限」など一般の小説でも使われうる語は単独では検出しません。否定文末 15% 超と「たまま」40% 超は warning で、初稿の完了条件にはしません。

作業用の `_how_to/novel_text_rewrite_rules.yaml` がある環境で hook を有効にするには、雛形から次の定義を反映します。`hook` は `full` に入れません（`--require-text-lint` が `strict` を付けるため、warning が error に昇格して既存作品の執筆前チェックが落ちます）。

1. `rules` に `hook_paragraph_end` を追加します。
2. `profiles.hook` を追加します。
3. `profiles.full.rules` へは追加しません。

段落末の引き型 25% 超は warning です。25% 以下（0件を含む）でも件数と比率は info で出ます。地の文が無いファイルは出ません。仕上げで散らす判断は 20% 超です。数字は手がかりで、章末と山場を残す判断は読んで決めます。

**推奨ワークフロー（全体）**:

| 段階 | コマンド | 意味 |
|------|----------|------|
| 執筆直後 | `grammar --fix-dry-run` → `grammar --fix` → `grammar` | 誤打の機械校正（**清書の代わりではない**） |
| 清書前 | `--profile full` | A〜E・スロップ・否定の総合チェック（hook は含まない） |
| 清書前（否定だけ） | `--profile negation` | 否定文末比率・時制混在・制作指示混入 |
| OFF の起草後・仕上げ | `--profile layout` | 地の文の長さと句点数を集計。仕上げで警告ごとに分割を検討し、演出上維持する場合は理由を記録 |
| OFF の起草後・清書前後 | `--profile slips` | 指示の漏れ、文の二重書き、敬称、三人称指定時の視点の崩れを info で報告 |
| OFF の清書前後 | `--profile padding` | 反復などの候補を報告 |
| 仕上げ（段落末） | `--profile hook` | 地の文の段落末の引き型。25% 超は warning、件数と比率は info。散らし判断は 20% 超。`full` と `--strict` には入れない |
| 清書後 | `--strict`（既定 `default`） | 清書完了ゲート |

`--strict` 単独で確認するのは既定の章・作者メタ表現、三点リーダー、台詞末の句点です。grammar、否定表現、段落長、段落末、反復、敬称や視点は保証しません。清書では先に `--profile full` で制作指示の混入も確認します。layout と slips は検出専用で、`--fix` や `--strict` を付けずに使います。

`layout` は地の文の1行を1段落として扱います。空行がなくても改行で区切り、両端の空白を除いて字数を測ります。文数には句点「。」だけを数え、「！」「？」は含めません。

`MONOCRI_TEXT_REWRITE_RULES` で独自の YAML を指定すると、標準設定からの自動補完はありません。`layout` を使う場合は標準 YAML のプロファイル、対応するルール、`paragraph_length` の4項目をそろえてください。

作品直下の `novel_text_rewrite_rules.yaml` に `honorific_allowlist: ["麗子さん"]` と書くと、その呼称だけを敬称検査から除外できます。段落長の基準は標準 YAML の `paragraph_length` を参照し、作品ごとの変更は作者の指定時だけ行います。

```bash
# 0. 執筆直後 — 誤打・体裁を機械校正（profile grammar 必須）
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text03_2.md --profile grammar --fix-dry-run
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text03_2.md --profile grammar --fix
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text03_2.md --profile grammar

# 1. 清書前 — rewrite ルールと文法を総合チェックする
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile full

# 2. rewrite.md に従って清書（_novel_text_backup/ に退避してから _novel_text/ を更新）

# 3. 清書完了ゲート — warning も exit 1 にして残りがないことを確認する
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --strict
```

`--fix` で自動置換できる rule_id: `dialogue_leading_indent` `ascii_comma_in_prose` `ellipsis_ascii` `dialogue_trailing_period` `paragraph_indent`（いずれも **grammar プロファイル有効時**）。句読点連続・空「」・助詞重複は検出のみ。

```bash
# 単一ファイルを確認する
python tools/novel_text_rewrite_lint.py novels/NNN_作品名/_novel_text/novel_text03_2.md

# CI・エージェント向けに JSON で出力する
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --json

# 設定ファイルパスと有効ルールを表示する
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --verbose
```

スキル: 執筆直後は **`novel-text-file-output`** → **`novel-text-rewrite-lint`**（`grammar --fix`）。清書は **`novel-refinement-output`**。

清書が完了したら `--strict` で exit 0 を確認してから「清書完了」と報告します（`novel-refinement-output` スキルと連動）。

物語内カウンタ（「二回目の◎」など）を誤検知する場合は、`novels/<作品>/novel_text_rewrite_rules.yaml` の `allowlist_patterns` に追加します。

#### novel-refinement-output との連携（推奨手順）

`novel-refinement-output` スキルの手順6（確認）のあとに lint を実行するのが推奨ワークフローです。

```bash
# ① 清書前: 全体チェック（A〜E 全ルール）
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --profile full

# ② rewrite.md に従って清書する（旧版を _novel_text_backup/ に退避してから更新）

# ③ 清書後ゲート: --strict で warning も 0 を確認してから完了報告する
python tools/novel_text_rewrite_lint.py novels/NNN_作品名 --strict
```

ステップ③で exit 0 が出たら、`_meta.md` の進捗節に以下の形式でメモを残します。

```
- lint: --strict で exit 0 確認（YYYY-MM-DD、profile: full → strict）
```

この1行が「清書完了」の機械的根拠として機能します。査証ログ（`_workingspace/log/YYYYMM.md`）にも同内容を追記してください。

---

---

## 評価・下読み

下読み・Editor Score・一貫性監査の前後に使うツール群です。チャットで評価を依頼するときの準備と結果確認をサポートします。

詳しい評価フローは [Reader Output](../workflow/reader-output.md) を参照してください。

### `novel_reader_walk_check.py` — Reader Walk 反応行検証・山谷trace生成

Reader Walk のセッションディレクトリにある `journal.md` の反応メタデータ（冒頭ヘッダの `persona_id`/`session_id` と場面ごとの反応行）を、必須項目・固定順・値域・タグ語彙・`scene_id` 重複・セッション境界について検証します。`scene_id` は本文アンカー形式 `chNN-MMM` またはアンカー無しの決定的形式 `source_file_stem-sNNN` に限定します。検証を通過した既読範囲から、同じ `session_id`・`persona_id` 内の `rising` / `falling` / `flat` / `peak` を生成できます。作品評価の採点には使いません。

```bash
# セッションディレクトリを検証する
python tools/novel_reader_walk_check.py novels/NNN_作品名/_reader/walk/<session_id>

# 検証済みのtraceを同じセッションディレクトリへ生成する
python tools/novel_reader_walk_check.py novels/NNN_作品名/_reader/walk/<session_id> \
  --trace-output novels/NNN_作品名/_reader/walk/<session_id>/reaction_trace.json

# 定量化前の既存エントリをWARNINGとして許容する
python tools/novel_reader_walk_check.py novels/NNN_作品名/_reader/walk/<session_id> --allow-missing-reaction

# 移行前のルート直下journalを一時的に検証する
python tools/novel_reader_walk_check.py novels/NNN_作品名/_reader/walk \
  --legacy-root --allow-missing-reaction
```

`<session_id>/journal.md` が正本で、`<session_id>/reaction_trace.json` は生成物です。終了コードは 0（OK）/ 1（ERROR）/ 2（WARNING）/ 3（対象なし）です。`walk/` を指定して複数セッションを一つのtraceへ統合することはできません。

### `novel_evaluation_prepare.py` — 評価セッション準備

評価を始める前に、章別文字数・既存評価ファイルの一覧・frontmatter テンプレートを表示します。

```bash
# First Reader 用の準備情報を表示する（既定: --mode first-reader --gate G3）
python tools/novel_evaluation_prepare.py novels/NNN_作品名

# G2 足切り用
python tools/novel_evaluation_prepare.py novels/NNN_作品名 --gate G2

# Editor Score 用（あらすじ・スコア参照先を含む frontmatter テンプレを表示）
python tools/novel_evaluation_prepare.py novels/NNN_作品名 --mode editor-score
```

章グループ（`ch01`〜`chNN`）ごとの文字数と合計・プロローグの別途カウント・`_reader/` に存在する評価ファイルとスコアを一覧表示します。コピー用の frontmatter テンプレートも出力します。

---

### `novel_evaluation_diff.py` — 評価スコア推移

`_reader/` 内の評価ファイルを時系列で並べ、スコアの変化を表示します。清書前後の点差確認や、複数回の G1→G2→G3 評価の推移を追うときに使います。

```bash
# スコアが付いたファイルのみ表示（First Reader・Editor Score）
python tools/novel_evaluation_diff.py novels/NNN_作品名

# Synopsis・Interest Check も含めて全ファイルを表示
python tools/novel_evaluation_diff.py novels/NNN_作品名 --all
```

フロントマターをスキップして本文スコアを正確に抽出します。旧形式（5段階・`4.5 / 5.0`）のファイルは「旧形式」として識別します。一貫性監査は `Consistency Audit (design)` / `(text)` として並び、日付だけの旧 `consistency_YYYYMMDD.md` は「旧形式」と表示されます。

---

### `novel_audit_freshness.py` — 設定監査の鮮度チェック

設定の内容を変更する前に `hash <作品> --json` の出力を UTF-8 で保存します。全保存後に `revision <作品> --before <保存したJSON> --direct character.md world.md` のように、直接変更した資料だけを指定します。終了コード 0 は不要、1 は設定監査を一度実施、2 は判定不可です。

設定3点（`character.md`・`world.md`・`design_specification.md`）が、最新の設定監査（`_reader/consistency_design_YYYYMMDD_HHMM.md`）のあとに変わったかを確かめます。Monogatari Coach は Editor Score と本文監査の前にこのツールを使い、変わっていれば先に設定監査を行います。LLM は呼ばず、作品ファイルも書き換えません。

設定監査ファイルの冒頭に貼るハッシュ行を出します。

```powershell
uv run python tools/novel_audit_freshness.py hash novels/NNN_作品名
```

最新の設定監査と、いまの設定3点を比べます。

```powershell
# 結果を文章で表示する
uv run python tools/novel_audit_freshness.py check novels/NNN_作品名

# 結果を JSON で表示する
uv run python tools/novel_audit_freshness.py check novels/NNN_作品名 --json
```

終了コードが 0 なら監査済み、1 なら未監査（設定監査がない、または設定が変わった）、2 なら作品フォルダや設定3点が見つかりません。改行コードの違い（CRLF / LF）だけでは変更とみなしません。

---

### `novel_consistency_audit_lint.py` — 一貫性監査ファイルの体裁チェック

一貫性監査ファイル（`_reader/consistency_<design|text>_YYYYMMDD_HHMM.md`）の冒頭に書いた件数が、中の指摘表の行数と合っているかを確かめます。Monogatari Coach は監査ファイルを保存するたびにこのツールを使い、合格するまで完了を報告しません。LLM は呼ばず、ファイルも書き換えません。

作品フォルダを指定すると、新しい形式の監査ファイルをすべて検査します。

```powershell
uv run python tools/novel_consistency_audit_lint.py novels/NNN_作品名
```

ファイルを1つだけ指定することもできます。

```powershell
uv run python tools/novel_consistency_audit_lint.py novels/NNN_作品名/_reader/consistency_text_20261004_0153.md
```

確かめる内容は、ファイル名と冒頭の scope の一致、冒頭の件数と指摘表の行数の一致、「確認した組み合わせ」の指摘数の合計、設定監査の設定ハッシュの有無です。終了コードは 0 が合格、1 が不一致あり、2 がファイルを読めないときです。

---

### `novel_proper_noun_lint.py` — 固有名詞の機械照合

設計書と企画書に出る人物名・地名の候補が、`character.md` と `world.md` に定義されているかを照合します。Monogatari Coach は設定監査の任意前処理として使います。Gate A の必須検査にはしません。LLM は呼ばず、作品ファイルも書き換えません。地の文の一語は拾わず、見出し・Mermaid・読み付き・姓名の分かちだけを候補にします。

作品フォルダを指定して照合します。

```powershell
# 設計書と企画書を照合する
uv run python tools/novel_proper_noun_lint.py novels/NNN_作品名

# 結果を JSON で表示する
uv run python tools/novel_proper_noun_lint.py novels/NNN_作品名 --json
```

終了コードが 0 なら未定義の候補はありません。1 なら未定義があり、2 なら作品フォルダや定義資料がありません。終了コード 1 でも設定監査は止めません。

`world.md` の用語集は `novel_glossary.py` と同じ読み方で読みます。`## 用語（承認待ち）` の語は定義済みに数えません。

---

### `novel_glossary.py` — 用語集の構造と表記の照合

`world.md` の用語集（`## 用語` / `## 用語（承認待ち）`）を読み、構造（必須の列、ID の重複、名前と許容表記の衝突、種別の値）と、設定・企画書・本文に出る正式名称・許容表記・避ける表記を照合します。Monogatari Coach は用語照合の最初の手順として使います。LLM は呼ばず、作品ファイルも書き換えません。

作品フォルダを指定して照合します。

```powershell
# 用語集の構造と表記を照合する
uv run python tools/novel_glossary.py novels/NNN_作品名

# 本文のカタカナの未登録候補も出す（確度は低い）
uv run python tools/novel_glossary.py novels/NNN_作品名 --katakana

# 避ける表記の出現も終了コード 1 にする
uv run python tools/novel_glossary.py novels/NNN_作品名 --strict

# 結果を JSON で表示する（報告に写すハッシュを含む）
uv run python tools/novel_glossary.py novels/NNN_作品名 --json
```

用語の備考に初出の章（`初出: 第2章` または `第2章で初出`）を書いておくと、その章より前の章の本文に正式名称が出た箇所も「初出の章より前の出現（助言）」として表示されます。許容表記は一般の語（「村」「林」など）を含むので照合しません。この助言は終了コードを変えません。

起草の前に、その章で使ってよい語と、まだ使わない語の一覧を出せます。

```powershell
# 第2章で使ってよい語と、まだ使わない語を表示する（初出の章を書いた語だけ）
uv run python tools/novel_glossary.py novels/NNN_作品名 --chapter 2
```

終了コードが 0 なら構造のエラーはありません。1 なら構造のエラー（`--strict` では避ける表記の出現も）があり、2 なら作品フォルダや `world.md` がありません。用語集が無い作品は「未整備」と表示され、照合は行いません。`## 用語集` や箇条書きで書いた既存の用語集は「旧形式（読取互換）」として名前と定義だけを読みます。

この照合が 0 件でも、造語や名前のない決まりごとが無いとは限りません。文脈を読む照合の依頼方法は [作品固有の用語と用語照合](../workflow/terminology-audit.md) を参照してください。

---

### `novel_beat_intent_check.py` — Beat の意図の認識の動詞（助言）と括弧検査

METRON の場面ごとの `beats.yaml` を読み、Beat の `intent`（その Beat で起きること）が「知る」「気づく」「認める」「分かる」「口にする」「理解する」「悟る」で結果をまとめていないかを調べます。intent の「〜と知る」は、本文の「〜と知った」という説明の文に写りやすいためです。LLM は呼ばず、作品ファイルも書き換えません。場面の置き場は `tools/work_paths.py` で解決します。

Beat を書いたあと、`prepare` の前に実行します。`--paren-check` を付けると、丸括弧や欠如の動詞（ない／せず／しない／なかった／ず。台詞の引用内と「うなずく」「少ない」等の除外語は対象外）が `intent` に残っていないか、`contract.yaml` の `forbidden` が定型（「〜を描かない」「〜という語を書くこと／書かない」等）かを調べます。設計書の項数と Beat 数の一致は見ません。場面 ID から章番号が取れるときだけ、設計書の執筆注括弧が `intent` へ漏れていないかを任意照合します。括弧検査の error があると終了コードは 1 で、`prepare` の前条件を満たしません。

`--design-check` は `design_specification.md` の章項・深度行・必須構成要素を読み、丸括弧と台詞の外に残っている欠如を一覧します。核の拒否と約束の区別は人がします。助言なので、件数があっても終了コードは 0 です。章出来事を書いたあと、beats を起こす前に使います。

```powershell
# METRON の全場面の intent を調べる
uv run python tools/novel_beat_intent_check.py novels/NNN_作品名

# 場面を絞る
uv run python tools/novel_beat_intent_check.py novels/NNN_作品名 --scene ch01-001

# 意図して使う Beat を外す（beat_id または scene_id/beat_id）
uv run python tools/novel_beat_intent_check.py novels/NNN_作品名 --ignore ch02-001/bucket_shortage_bath_gap

# prepare の前条件（括弧・欠如動詞・forbidden 定型）
uv run python tools/novel_beat_intent_check.py novels/NNN_作品名 --scene ch01-001 --paren-check

# 設計書の章項で、括弧の外に残る欠如を一覧する（助言）
uv run python tools/novel_beat_intent_check.py novels/NNN_作品名 --design-check
```

実行後、見つかった Beat と語、intent の全文、直し方（何を見て・数えて・触って知るのかを書く。口にするなら台詞の中身を書く）が表示されます。認識の動詞と `--design-check` は助言なので、これだけでは終了コードは 0 です。`--paren-check` の error があるときは 1、作品フォルダが無いときや `--design-check` で設計書が無いときは 2 です。

---

### `local_writer_cli.py` — ローカルの書き手（strata など）を呼ぶ

パソコンの中で動く OpenAI 互換のサーバー（strata など）に、用意したプロンプトのファイルを送り、書き手の出力をファイルに保存します。Kilo Code を手で操作せずに、Monogatari Coach から書き手だけをローカルのモデルに任せるときに使います。送り先はパソコンの中のサーバーだけで、外部への送信や課金はありません。

送り先とモデルは、環境変数で変えられます（どれも任意）。

- `MONOCRI_LOCAL_LLM_BASE_URL`：既定は `http://127.0.0.1:47831/v1`（strata の接続先）
- `MONOCRI_LOCAL_LLM_MODEL`：既定は `gyro-gyro-s`
- `MONOCRI_LOCAL_LLM_API_KEY`：サーバーがキーを求めるときだけ設定します。strata は不要です

まず、サーバーが読み込んでいるモデルを確認します。

```powershell
# サーバーのモデル一覧（ID・表示名・別名）を表示する
uv run python tools/local_writer_cli.py models
```

プロンプトを送って、出力を保存します。

```powershell
# prompt.md を送り、out.md に保存する（--condition は比較の条件名で、記録に残る）
uv run python tools/local_writer_cli.py generate --prompt prompt.md --out out.md --condition tier0

# 思考（reasoning）を有効にし、思考の文も残す
uv run python tools/local_writer_cli.py generate --prompt prompt.md --out out.md --thinking --keep-reasoning
```

実行後、`out.md` に本文が、同じ名前の `out.json` に記録（サーバーが返すモデル名、プロンプトのハッシュ、生成の設定、トークン数、かかった時間）が保存されます。思考は既定で無効です。`_novel_text/` の下には書き込めません。本文の正本へは、執筆接続（writing_bridge）の `receive` → `inspect` → `publish` で反映します。

---

### `novel_beat_draft.py` — 低コンテキストの書き手で、Beat ごとに書いて候補から選ぶ

ローカルの LLM のように、渡した資料や自分の前の文を地の文へ写しやすい書き手（低コンテキストの書き手）で章を書くときに使います。章を一度に書かせず、Beat（場面の中の出来事の単位）ごとに続きを書かせ、候補を3本ずつ出させて、Monogatari Coach がスクリプトで1本を選びます。選ぶのはスクリプトで、モデルに判断させません。

#### このツールを使う場面

- 作品の書き手に、`config/writer_profiles.yaml` で `tier: low_context` と登録されたモデルを指定したとき（今はローカルの strata Qwen3.8 の `strata-qwen3.8` と、`grok-4.6` が該当します）。
- METRON が ON の作品で、執筆接続の `prepare` に `--model <書き手の名前>` を付けて run（執筆の作業単位）を作ったあと。

「strata で第2章の続きを書いて」のように低コンテキストの書き手を指定して執筆を頼むと、Monogatari Coach はこの節の手順を自動で使います（スキル `novel-text-file-output` の「書き手が低コンテキストの段のとき」）。コマンドを自分で打つ必要はありません。書き手を指定しない執筆依頼では、これまでどおり章を一度に書きます。

`prepare` は `--model` を省くと `local-writer` を記録します。これは既定の名前で、どの書き手で書いても同じになるため、段の表には載せられません。`novel_beat_draft.py` も `local-writer` の run では止まり、`--model` を付けて run を作り直すよう表示します。

段（`low_context` / `standard`）はモデル名から自動で決まりません。作者が決めた値だけを `config/writer_profiles.yaml` に書きます。`grok-4.6` も `low_context` で登録してありますが、Grok CLI は外部への送信になるため、このツールからはまだ呼べません。

#### Monogatari Coach が行うこと

1. run の `request.yaml` の書き手で `config/writer_profiles.yaml` を引き、`low_context` でなければ止まります。
2. 資料を章に要る量で組みます（禁止事項、執筆方針、設計書のテーマ・コンセプトと当該章、人物資料、当該章までの用語）。人物の外見の行は、その人物が初めて出る Beat にだけ入れます。見せ方軸は渡しません（書き手が見せ方軸の言い回しを地の文へ写すためです）。
3. Beat ごとに、これまでの本文の全文と、次に書く出来事の一文と、字数の指示目標を添えて、候補を3本書かせます。
4. 次の候補を外し、残りから写しの少ない候補を選びます。
   - これまでの本文と12字以上同じ文を含む候補
   - すでに出た人物の外見を描き直した候補
   - 後の Beat の出来事を先に書いた候補（後の Beat の出来事の文と8字以上同じで、今の Beat の出来事には無い言い回しを含むもの）。設計の一つの項目を何 Beat かに分けたとき、書き手が最初の Beat で項目の残りまで書いてしまうのを防ぎます。
   - 場面の決まり（`contract.yaml` の `forbidden`）で「〇〇という語を書くこと」と禁じた語を含む候補
   - 同じ形の台詞が、場面で3回目以上になる候補（口癖の繰り返し）。同じ形とは、同じ台詞の丸写し（前に呼びかけが付いた形を含む）と、頭の3字と結びの4字が同じ型（「別に、見ただけです」と「別に、布を折っただけです」）です。人物の口調の例は毎回の資料に入るので、書き手は各 Beat の締めに同じ口癖を使いがちです。2回目までは残します。
   - 会話の行の頭に付いた空白は、選ぶ前に外します（字は変えません）。依頼文でも、会話の行は空白を付けずに「から始めるよう伝えます。
5. 3本とも外れたとき（全落ち）は、外れの理由の少ない候補を採り、その文だけで理由に当たる文（台詞は「」の一続き）を削ります。削って足りなくなった字数は、言い換えで埋めません。字数より読める文を優先するためです。
6. Beat マーカー付きの作業稿を組み立て、床（場面と Beat の最低字数）までの不足を画面と記録に出します。本文の正本（`_novel_text/`）には書きません。
7. 指示目標（床に余地を足した、書き手に渡した字数）に対して、場面か Beat が10%以上足りないときは、`DESIGN_DENSITY` と表示します。知らせるだけで、設計も本文も変えません。起草の段では Deepen でも子エピソードでも埋めず、分量は清書の段で判定します。清書のあとも足りなければ、章に出来事（子エピソード）を足す案を作者へ出します。表示には、その手順の参照先が続きます。
   - 足りない Beat を親として「目的・障害・結果・変化」に分け、薄いところにだけ子エピソードを挿します。挿し方は [子エピソードによる増量](../../_how_to.example/episode/general/episode_sub_episode.md) の §2〜§3 です（`A → B` を `A → a1 → a2 → B` にする考え方）。
   - 案は、状態の変化・親とのつながり・後で使うものか具体的な効果があるかを確かめてから作者へ出します（METRON の子エピソード契約と同じ条件です）。
   - 承認されたら、設計と `episodes.yaml` へ足してから、その Beat を書き直します（[文章の伸縮操作規定](../../_how_to.example/length_ops.md) §4.7「設計追加の手順」）。

```mermaid
flowchart LR
  P[prepare で run を作る] --> B[Beat ごとに候補3本]
  B --> S[スクリプトが1本を選ぶ]
  S --> B
  S --> D[beat_draft/draft.md]
  D --> R[receive → inspect → publish]
```

#### コマンド

通常執筆の起草前に、必須の章欄（未記入と欄なし）だけを確かめます。run は不要です。終了コード 0 以外なら本文を書きません。

```powershell
# 第1章の必須章欄だけを確認する（書き手は呼ばない）
uv run python tools/novel_beat_draft.py check-fields novels/NNN_作品名 --scene-id ch01-001
```

まず、書き手を呼ばずに、資料の量と Beat ごとの外見の渡し方を確認します。

```powershell
# 資料の字数、Beat ごとの字数の指示と、外見を渡す人物を表示する（書き手は呼ばない）
uv run python tools/novel_beat_draft.py plan novels/NNN_作品名 --scene-id ch01-001 --run-id run-0001
```

確認できたら、候補を書かせて作業稿を組み立てます。

```powershell
# Beat ごとに候補3本を書かせ、選んで組み立てる（--leaf は起草で渡す葉。複数可）
uv run python tools/novel_beat_draft.py run novels/NNN_作品名 --scene-id ch01-001 --run-id run-0001 --leaf _how_to.example/genre/isekai_craft.md
```

実行後、run のフォルダ（`_work/writing/<場面>/<run>/beat_draft/`）に次のファイルができます。

- `draft.md`：組み立てた作業稿（Beat マーカー付き）
- `selection.json`：Beat ごとに、どの候補を採ったか、外した理由、指標の値、全落ちの Beat と削った文、床までの不足（`shortfall`）、指示目標に対する不足率（`design_density`）
- `beatN.prompt.md`・`beatN.cK.md`・`beatN.cK.json`：Beat ごとのプロンプト、候補、書き手の記録

画面の最後に、続けて実行する `receive` のコマンドが表示されます。本文の正本へは、執筆接続の `receive` → `inspect` → `publish` で反映します。床に届かない分は「清書待ち」として記録され、保存は止まりません。分量は清書の段で判定し、足りなければ全体の深化（既にある出来事を細かく書く）か、出来事を足す加筆工程（作者の承認が要ります）で足します。途中で止まったときは、同じコマンドをもう一度実行すると、保存済みの候補を使って続きから進みます。

#### Cursor など別の道具で候補を作る（`--relay`）

ツールから呼べない書き手（たとえば Cursor で動かす Grok 4.6）を使うときは、`--relay` を付けます。Monogatari Coach は書き手を呼ばず、外部へも送りません。

1. ユーザーが `prepare` の `--model` に書き手の ID（`grok-4.6` など。`config/writer_profiles.yaml` に登録したもの）を付けて run を作ります。
2. `--relay` 付きで `run` を実行すると、Monogatari Coach は次の Beat のプロンプト（`beatN.prompt.md`）を書き、候補の置き場（`beatN.c1.md` など）を表示して止まります（終了コード 3）。
3. ユーザーが、候補1本ごとに新しい会話でプロンプトの全文だけを渡し、返った本文だけを置き場のファイルへ保存します。
4. 同じコマンドをもう一度実行すると、候補を選んで次の Beat のプロンプトを書き、また止まります。最後の Beat まで進むと `draft.md` ができます。

```powershell
# 候補待ちで止まるたびに、候補を置いてから同じコマンドを再実行する
uv run python tools/novel_beat_draft.py run novels/NNN_作品名 --scene-id ch01-001 --run-id run-0007 --relay
```

候補を1本ごとに新しい会話で作るのは、前の候補や前の Beat のやりとりが書き手に見えると、候補どうしが似て選ぶ意味が薄れるためです。Cursor でこの作品のフォルダを開いた会話では、プロジェクトのルールも書き手へ渡ります。書き手に渡す資料をプロンプトだけにするには、空のフォルダを開いた別のウィンドウで書かせます。

判定の閾値（12字・6字）と選び方の重みは、試験作品の第1章で決めた仮の値です。背景と試行の記録は `_workingspace/plans/20261114_model-adaptive-writing-support.md` の §21〜§24 にあります。

---

### `novel_slush_gate_lint.py` — 評価ファイル必須項目チェック

First Reader 評価ファイル（`_reader/YYYYMMDD_HHMM.md`）に必須の12項目（判定・総合点/100・ゲート段階・6評価項目・判定理由・足切り理由・改善点）が揃っているかを機械確認します。

```bash
# 特定ファイルをチェックする
python tools/novel_slush_gate_lint.py novels/NNN_作品名/_reader/YYYYMMDD_HHMM.md

# 作品フォルダを指定すると最新 YYYYMMDD_HHMM.md を自動選択する
python tools/novel_slush_gate_lint.py novels/NNN_作品名

# WARN も ERROR 扱いにする（厳格モード）
python tools/novel_slush_gate_lint.py novels/NNN_作品名 --strict

# JSON で出力する（CI 向け）
python tools/novel_slush_gate_lint.py novels/NNN_作品名 --json
```

終了コード: 0（全通過）/ 1（ERROR あり）/ 2（WARN あり）/ 3（ファイルなし）

旧形式ファイル（`reader_YYYYMMDD_HHMM.md`）には `総合点/100` 項目が存在しないため、ERROR になります。旧形式の評価は参考記録として残し、新形式で再評価することを推奨します。

---

## IR（中間表現）関連

漫画ページ・キャラクタータグを YAML IR（構造化定義ファイル）として管理するためのツール群です。IR の概要は [manga-prompt-ir.md](../image-generation/manga-prompt-ir.md) を参照してください。

### `novel_prompt_ir_validate.py` — YAML IR 検証

`manga/pages/*.yaml` および `tag/characters/*.yaml` の型・参照・品質を検証します。本番生成前に必ず実行します。

```bash
# 型・参照の基本検証
python tools/novel_prompt_ir_validate.py novels/NNN_作品名

# 品質警告も失敗扱いにする（本番前推奨）
python tools/novel_prompt_ir_validate.py novels/NNN_作品名 --strict-quality
```

---

### `novel_prompt_ir_embed_snapshots.py` — スナップショット埋め込み

`tag/characters/*.yaml` のキャラクター外見情報を、各ページ YAML の `character_snapshots[]` に埋め込みます。ページ YAML 単体で外見が確定した状態になります。

```bash
python tools/novel_prompt_ir_embed_snapshots.py novels/NNN_作品名
```

---

### `novel_prompt_ir_export_md.py` — YAML IR → 互換 Markdown エクスポート

YAML IR から `tag/<romaji>.md`（キャラタグ）または `manga/manga_XX.md`（漫画ページ）の互換 Markdown を出力します。バッチ生成ツールや手作業でのタグ確認に使います。

```bash
# キャラクタータグの Markdown 出力
python tools/novel_prompt_ir_export_md.py \
  --character novels/NNN_作品名/tag/characters/chara.yaml \
  --output-dir novels/NNN_作品名

# 漫画ページの Markdown 出力（NovelAI パイプタグ付き）
python tools/novel_prompt_ir_export_md.py \
  --character novels/NNN_作品名/tag/characters/chara.yaml \
  --manga-page novels/NNN_作品名/manga/pages/manga_01_p01.yaml \
  --output-dir novels/NNN_作品名 --manga-stem manga_01 --novelai-pipe-tags

# ヘルプを見る
python tools/novel_prompt_ir_export_md.py --help
```

---

### `novel_prompt_ir_migrate_character_tags.py` — レガシー `character_tags` の移行

旧形式のルート `character_tags` を `000_base.danbooru_tags` へ移し、レガシーキーを削除します。YAML IR 刷新時の一括移行向けです。

```bash
# 1作品を dry-run で確認
python tools/novel_prompt_ir_migrate_character_tags.py novels/NNN_作品名 --dry-run

# 本番移行
python tools/novel_prompt_ir_migrate_character_tags.py novels/NNN_作品名

# novels/ 配下を一括（露出タグ検出時は --strict で停止）
python tools/novel_prompt_ir_migrate_character_tags.py --all-novels --dry-run
```

---

### `novel_manga_panel_summary_en.py` — コマ要約の英訳（`summary_en`・任意）

`manga/pages/*.yaml` の `panels[].summary` を Chat API で英訳し、`summary_en` / `summary_en_source` を書き込みます。**Manga Tag Mode の主経路はエージェント同時翻訳＋`novel_prompt_ir_validate.py --strict-quality`**（[ワークフロー詳細仕様](../../.rulesync/rules/workflow-specification.md)「Manga `summary_en` の翻訳経路」）。本ツールはエージェントなし編集・一括再翻訳向けの**任意**経路です。provider は `.env` の `MONOCRI_SUMMARY_EN_*` を参照します。

```bash
# 作品フォルダ内の全ページを処理（要 API キー）
python tools/novel_manga_panel_summary_en.py novels/NNN_作品名

# 単一ページのみ（dry-run で対象確認）
python tools/novel_manga_panel_summary_en.py novels/NNN_作品名 \
  --manga-page novels/NNN_作品名/manga/pages/manga_01_p01.yaml --dry-run

# 主経路の完了確認（翻訳ツールの有無に関わらず推奨）
python tools/novel_prompt_ir_validate.py novels/NNN_作品名 --strict-quality
```

---

### `novel_meta_yaml.py` — `_meta.yaml` 読み込み（内部モジュール）

作品 `_meta.yaml` の読み込み・`novelai.portions` 解決・`character_tag_batch` 参照・`manga_lettering`（後載せ写植の有無）を提供する Python モジュールです。**単独の公開 CLI ではありません。** `image_provider_novel_*_batch.py`・`novel_status.py` などから import されます。雛形は `_how_to.example/_meta.yaml.example`、運用説明は [Image Generation — 名前付きレシピ](../image-generation/index.md#名前付きレシピworkflows) を参照してください。

---

### `novel_manga_apply_tag_defaults.py` — §5 漫画タグ層の自動転記

`_meta.md` の §5「漫画タグ層（区間・常時上乗せ）」テーブルを読み取り、対応するページ YAML（`manga/pages/*.yaml`）の `render_instruction.user_directives.defaults` へ転記します。§5 を手動でページ YAML に書き写す作業を省き、書き忘れ・書き間違いを防ぎます。

**固定手順（MD 表を編集 → YAML 反映 → 画像生成へ）**:

```bash
# 1. _meta.md §5 テーブルを編集したあと、転記内容を確認する（dry-run・既定）
python tools/novel_manga_apply_tag_defaults.py novels/NNN_作品名

# 2. 問題なければ実際にページ YAML へ書き込む
python tools/novel_manga_apply_tag_defaults.py novels/NNN_作品名 --apply

# 3. IR を検証する（本番生成前推奨）
python tools/novel_prompt_ir_validate.py novels/NNN_作品名

# 4. 必要なら互換 Markdown を再エクスポートして画像生成 dry-run へ進む
python tools/novel_prompt_ir_export_md.py \
  --character novels/NNN_作品名/tag/characters/chara.yaml \
  --manga-page novels/NNN_作品名/manga/pages/manga_01_p01.yaml \
  --output-dir novels/NNN_作品名 --manga-stem manga_01 --novelai-pipe-tags
```

`--apply` で書き換わる場所:
- `manga/pages/<ページ>.yaml` の `render_instruction.user_directives.defaults.required_prompt_tags`
- `manga/pages/<ページ>.yaml` の `render_instruction.user_directives.defaults.omit_prompt_tags`
- 追跡用の `page_notes` エントリ（`--no-note` で省略可）

**§5 テーブルの書き方（`_meta.md` 内）**:

| 区間 | 本文参照 | required | omit | メモ |
|------|---------|----------|------|------|
| manga_01_p01 | novel_text01 浴室 | steam, bathroom, bathtub | outdoor, sky | — |
| manga_01_p02–p04 | 同シーン継続 | steam, bathtub, upright_straddle | outdoor, sky | |

区間には単一ページ（`manga_01_p01`）と範囲指定（`manga_01_p01–p04`、em dash / en dash / ハイフンのいずれも可）が使えます。

```bash
# _meta.md のパスを直接指定する場合
python tools/novel_manga_apply_tag_defaults.py novels/NNN_作品名 \
  --meta path/to/_meta.md --apply

# page_notes への追記を省略する場合
python tools/novel_manga_apply_tag_defaults.py novels/NNN_作品名 --apply --no-note
```

---

### `novel_manga_layout_apply.py` — コマ割りの型から矩形を起こす

漫画ページ YAML の各コマの `weight` / `beat_type` から、最も重いコマが最大の枠になるコマ割りの型（`tools/manga_prompt_ir/data/panel_layout_templates.yaml`、1〜5コマ・20型）を選び、`layout_geometry`・`manga.layout_template_id`・コマ割りの文章（`manga.panel_layout` と各コマの `composition.layout` / `layout_en`）を書き込みます。同じ章の直前のページと同じ型は避けます。既定は提案の表示だけです。そういう型が無いページは書き込みません（`--allow-mismatch` で当てる）。

```bash
# 提案を表示する（YAML は書き換えない）。作業IDは実際の日時・作品コード・用途に置き換える
python tools/novel_manga_layout_apply.py novels/NNN_作品名 --manga-stem manga_01 \
  --name-dir _workingspace/tmp/runs/20261122_0947_123_manga_ir/name_check

# 問題なければ書き込む（既に layout_geometry があるページは --overwrite なしでは触らない）
python tools/novel_manga_layout_apply.py novels/NNN_作品名 --manga-stem manga_01 --apply
```

schema 1.0 のページと 6コマ以上のページは対象外です。選び方と注意点は [漫画ページ IR の「コマ割りの型から矩形を起こす」](../image-generation/manga-prompt-ir.md#コマ割りの型から矩形を起こすnovel_manga_layout_applypy) を参照してください。

---

## AI 執筆（NovelAI テキスト生成）

NovelAI のテキストモデルで本文の続き・指定つきの続き・挿入を生成し、候補として保存する仕組みです（Phase 1、試作段階）。生成した文は作品の本文へ自動では書き込みません。接続の確認、3 操作の試し方、Benchmark と比較実験のコマンドは [AI 執筆基盤のガイド](ai-writer.md) にまとめています。

| コマンド | 用途 |
| --- | --- |
| `ai_writer_provider_cli.py` | NovelAI との接続と途中停止の確認 |
| `ai_writer_writer_cli.py` | Continue / Directed Continue / Expand の 3 操作の確認 |
| `ai_writer_bench_cli.py` | 日本語 Benchmark（生成・採点シート・独立採点・照合・集計） |
| `ai_writer_length_cli.py` | Directed Continue の字数不足への対処の比較 |
| `ai_writer_validator_fixture_cli.py` | Validator Fixture の検査と採点（送信しない） |
| `ai_writer_creative_cli.py` | 別の展開を見る（試作）: 同じ出発点から明示したモデルで複数の案を作り、読み比べ用に保存・停止・再開 |
| `ai_writer_creative_bench_cli.py` | 別の展開を見る 実験A: 6 課題 × 2 モデル × 3 案を作り、モデル名を伏せた採点シートで比べる |

どのコマンドも `--execute` を付けない限り送信しません。

---

## 画像生成関連

画像生成の設定・プロバイダ選択・dry-run の詳細は [Image Generation](../image-generation/index.md) を参照してください。

### `image_provider_generate.py` — 単体画像生成

バッチではなく1枚だけ手動で試作するときや、プロバイダの疎通確認に使います。

```bash
# Forge の疎通確認
python tools/image_provider_generate.py --probe --provider forge

# params ファイルを使った dry-run
python tools/image_provider_generate.py \
  --params tools/fixtures/grok_params.tier_test.example.json --dry-run
```

---

### `image_provider_novel_tag_batch.py` — キャラタグ一括生成

`tag/<romaji>.md` を参照してキャラクター画像を一括生成します。

```bash
# 確認（dry-run）
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名 --dry-run

# 本番実行
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名

# provider を明示する場合
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名 --provider novelai

# 全ジョブの positive 先頭へタグを追加（試行・一時運用向け）
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名 \
  --prepend-tags solo simple_background --dry-run
```

**プロンプトのタグ順**（positive）: 品質プリフィックス → `prepend_tags` → 固定タグ（YAML）→ バリアント `danbooru_tags` → `append_tags` → **マスク**（`replace_tags` → `omit_tags`）。

| 指定場所 | キー / フラグ |
|----------|----------------|
| 作品 `_meta.yaml` | `character_tag_batch.prepend_tags` / `append_tags` / `omit_tags` / `replace_tags` など |
| `tag/characters/<id>.yaml` | `tag_batch` の prepend / append 系（任意） |
| CLI（その実行のみ） | `--prepend-tags` / `--append-tags` / `--omit-tags` / `--replace-tag OLD=NEW` / negative 系 |

negative は作品の `character_tag_batch.omit_negative_tags` と CLI `--omit-negative-tags child loli` を合算し、prepend・既定または CLI・キャラ YAML・append の合成後に除外できます。dry-run の `negative omitted` に実際に除外された語がジョブごとに表示されます。NovelAI の UC プリセットは対象外です。

マスクは **生成時のみ** 適用し、`tag/characters/*.yaml` の正本は書き換えません。dry-run では適用した置換・除外をジョブごとに表示します。

```bash
# 生成時マスクの確認例
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名 \
  --replace-tag old_token=new_token --omit-tags unwanted --dry-run
```

生成画像の保存先: `novels/<作品>/tag/<romaji>/`

---

### `image_provider_novel_manga_batch.py` — 漫画ページ・コマ一括生成

`manga/pages/*.yaml`（または互換 Markdown）を参照して漫画画像を一括生成します。

```bash
# コマ生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step1-panels --dry-run

# コマ生成（本番）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step1-panels

# 生成時マスク確認（step1-panels。_meta.yaml の manga_tag_batch / character_tag_batch も可）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step1-panels \
  --replace-tag childlike_mature=toddler --omit-tags fairy --dry-run

# 精密ページ生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step1-pages \
  --aspect-ratio manga_b5_portrait --dry-run

# ページ生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step2-pages \
  --aspect-ratio manga_b5_portrait --dry-run

# 背景資料生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source background-concepts --dry-run
```

**生成時マスク（step1-panels）**: YAML IR は変えず、組み立て後のタグ列に `replace_tags` → `omit_tags` を適用します。設定は作品 `_meta.yaml` の `manga_tag_batch`（無ければ `character_tag_batch` の omit/replace を下敷き）と CLI `--replace-tag` / `--omit-tags`。

YAML のコマ生成では `character_tag_batch.omit_negative_tags`、`manga_tag_batch.omit_negative_tags`、CLI `--omit-negative-tags` も合算し、コマ追加分を含む negative から除外できます。その他の入力では指定は無視され、警告が出ます。

生成モードの詳細は [Image Generation](../image-generation/index.md) の「生成モードとプロバイダの対応」テーブルを参照。

生成画像の保存先:
- コマ（`step1-panels`）: `novels/<作品>/manga/_assets/<manga_XX>/comic/`
- ページ（`step1-pages` / `step2-pages`）: `novels/<作品>/manga/_assets/<manga_XX>/pages/`
- 背景資料: `novels/<作品>/manga/_assets/<manga_XX>/backgrounds/`

---

### `image_provider_novel_illustration_batch.py` — 挿絵・表紙一括生成

`illustrations/pages/*.yaml` を参照して、挿絵・章扉・表紙画像を一括生成します。まず dry-run でプロンプト、provider、保存先を確認します。

```bash
# 挿絵・表紙生成（dry-run）
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 --dry-run

# 対象 stem を絞る場合
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 \
  --illustration-stem illustration_01 --dry-run

# prompt formatter を明示する場合
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 \
  --illustration-stem illustration_01 \
  --prompt-formatter natural_sections --dry-run

# 生成時マスク確認（_meta.yaml の illustration_tag_batch / character_tag_batch も可）
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 \
  --omit-tags "pointed ears" --replace-tag "childlike_mature=toddler" --dry-run
```

**生成時マスク**: YAML IR は変えず、タグ組み立て後に `replace_tags` → `omit_tags` を適用します。設定は作品 `_meta.yaml` の `illustration_tag_batch`（無ければ `character_tag_batch` の omit/replace を下敷き）と CLI `--replace-tag` / `--omit-tags`。

negative の除外には `character_tag_batch.omit_negative_tags` と `illustration_tag_batch.omit_negative_tags`、CLI `--omit-negative-tags` を合算して使えます。dry-run では実際に除外された語を確認できます。

生成画像の保存先: `novels/<作品>/illustrations/_assets/<illustration_XX>/`

---

## レイアウト・フォルダ管理

### 一時作業の一覧と整理

一時作業の整理候補、保留中の作業、退避した項目を確認できます。新しい中間物は `_workingspace/tmp/runs/<作業ID>/` に置きます。作業ID は `YYYYMMDD_HHMM_<作品コード>_<用途>` で、作品横断の作業には作品コードの代わりに `global` を使います。

一時物の一覧を表示します。JSON 形式では、退避操作に使う `path` と `fingerprint`、確認用の `modified` を確認できます。

```powershell
uv run python tools/workspace_temp_inventory.py --json
```

一覧は日本時間で更新日時と期限を表示します。`runs/` の中では、最新更新から30日を経過したものが期限切れになります。旧配置は用途の確認が必要なものとして表示されます。作品フォルダや画像の出力先は一覧対象に含まれません。

継続する作業を保留し、再開後に保留を解除できます。次の作業IDは例なので、実際の名前に置き換えてください。

```powershell
uv run python tools/workspace_temp_hold.py 20261122_0947_110_ch02_refine --reason "作業を再開する"
uv run python tools/workspace_temp_hold.py 20261122_0947_110_ch02_refine --release
```

保留中の理由と経過日数も一覧に表示されます。保留情報の作成や変更で親フォルダの更新日時が変わると、解除後の期限が延びます。

退避するときは一覧で対象を確認し、表示された値を使って一項目ずつ指定します。PowerShell で JSON を読み取る場合は、日時の文字列を維持するため `ConvertFrom-Json -DateKind String` を使います。次の `一覧のpath` は確認した対象に置き換えてください。

```powershell
$items = @(uv run python tools/workspace_temp_inventory.py --json | ConvertFrom-Json -DateKind String)
$target = @($items | Where-Object { $_.path -eq '一覧のpath' })
if ($target.Count -ne 1) { throw '対象を一意に確認できません' }
$target[0] | Format-List
```

対象を確認して承認した後、同じ一覧から取得した `fingerprint` を指定して退避します。`--modified` は任意で、指定すると更新日時も照合します。

```powershell
uv run python tools/workspace_temp_quarantine.py quarantine ($target[0].path) --fingerprint ($target[0].fingerprint)
if ($LASTEXITCODE -ne 0) { throw '退避に失敗しました' }
uv run python tools/workspace_temp_quarantine.py list
```

最初のコマンドが退避IDを表示し、次のコマンドが `_workingspace/tmp/_quarantine/` 内の記録と削除可能日時を表示します。保留、リンク、保護対象、一覧後に変更を検出した項目は退避できません。変更検出値はファイル名・サイズ・更新日時などの属性から作るため、属性を元に戻した変更を検出できない場合があります。旧配置は内容と参照先を確認してから選びます。

退避したものはIDを指定して復元できます。14日が過ぎた項目は完全削除できます。

```powershell
uv run python tools/workspace_temp_quarantine.py restore '退避ID'
uv run python tools/workspace_temp_quarantine.py delete '退避ID'
```

フォルダは元の場所へ保留付きで戻ります。単独ファイルは `runs/restored_<退避ID>/` に保留付きで戻ります。退避後に属性の変更を検出した内容やリンクを含む内容は完全削除できません。退避の移動直後に停止した場合は `recover-move '退避ID'` で記録を確認できます。削除途中で停止し内容が残った場合は、その内容と記録を確認してください。

削除が失敗して `delete_failed` になった場合は、次の一覧でエラーと残ったファイルの件数・容量・`remaining_fingerprint` を確認します。件数と容量には保留情報の `.run.json` を含めません。削除途中に一部が消えている場合があるため、退避先の `payload/` に残った内容も確認してください。

```powershell
uv run python tools/workspace_temp_quarantine.py list
```

残存物の削除を承認した後に、一覧の値を指定して再試行できます。退避から14日が経過していない場合、リンクがある場合、一覧の確認後に内容の属性が変わった場合は停止します。

```powershell
uv run python tools/workspace_temp_quarantine.py retry-delete '退避ID' --fingerprint '一覧のremaining_fingerprint'
```

残存物がない場合は一覧に `remaining_fingerprint` として `missing` が表示されます。内容が残っていないことを確認したうえで `--fingerprint 'missing'` と指定すると記録を完了にできます。リンクや読み取りエラーがある場合は `remaining_error` が表示され、原因を解消するまで再試行できません。

手動で整理した場合は、件数と記録先を査証ログに記録します。

#### 自動整理の有効化と停止

自動整理は初期状態では無効です。手動の退避・復元・完全削除を試し、動作を確認した後に、作者が `_workingspace/tmp/retention.json` を作成して次の内容を保存すると有効になります。

```json
{"auto": true}
```

有効な場合、査証ログの `append` の後、前回の自動整理から24時間以上経過していれば実行します。`runs/` の30日を過ぎた項目を退避し、`runs/` から退避して14日を過ぎた項目を完全削除します。旧配置、作品フォルダ、保留、要確認、リンクを含む項目には触れません。査証ログの `--dry-run` では整理を実行しません。退避した項目は14日の間に上の `restore` で戻せます。

整理の実施内容と失敗は `_workingspace/tmp/_quarantine/.maintenance.jsonl` に記録します。査証ログには処理または失敗があった場合だけ件数を追記します。`AUDIT_LOG` が `OFF` の作品では査証ログを追記せず、整理側の記録に残します。整理が失敗した場合や時間上限に達した場合でも、元の査証ログは追記されます。

停止するときは、同じファイルの `auto` を `false` に変更します。ファイルがない、読めない、不正な場合も自動整理は行われません。

```json
{"auto": false}
```

自動整理を単独で実行する場合も、同じ設定と24時間の間隔が適用されます。

```powershell
uv run python tools/workspace_temp_maintain.py
```

### `novel_image_layout.py` — 画像フォルダの一括作成

キャラクター画像・漫画コマ画像・背景資料・挿絵/表紙の保存フォルダを一括で作成します。

```bash
# 作品フォルダ内の画像フォルダを一括作成
python tools/novel_image_layout.py scaffold novels/NNN_作品名

# コマ用スロットフォルダを指定枚数作成（任意）
python tools/novel_image_layout.py scaffold novels/NNN_作品名 --panels 4
```

---

## ログ・記録

### `workspace_audit_log.py` — 査証ログ・日記の追記

`_workingspace/log/(YYYYMM).md` にセッションの作業記録を、`_workingspace/diary/(YYYYMM).md` に横断ナレッジを追記します。既存行の上書き・削除は行いません。

```bash
# 査証ログに追記（作品の AUDIT_LOG=OFF ならスキップ）
python tools/workspace_audit_log.py append --novel novels/NNN_作品名 "作業内容の説明"

# AUDIT_LOG=OFF でも明示的に追記する
python tools/workspace_audit_log.py append --novel novels/NNN_作品名 --force "作業内容の説明"

# 日記（横断ナレッジ）に追記
python tools/workspace_audit_log.py diary append "学びや判断の記録"

# 当月ファイルのパスを確認
python tools/workspace_audit_log.py path
python tools/workspace_audit_log.py diary path

# 整合性の検証（新規追記は UTF-8。既存月が UTF-8 でないときは WARN して読み、履歴は直しません）
python tools/workspace_audit_log.py verify
python tools/workspace_audit_log.py diary verify
```

査証ログは「何をしたか」の事実、日記は「なぜそうするか・次回以降も使う判断理由」を残す場所です。Monogatari Coach は、ファイルを変えたセッションでだけ査証ログを自動で追記します。質問・読み取り・書き込み前に止まる dry-run だけの会話では追記しません。残したいときは「査証ログを書いて」と頼みます。作品の `config.md` に `AUDIT_LOG | OFF` があるときは、`--novel` 付きの自動追記をスキップします。`--novel` を付けない従来形式は、対象作品がない横断作業向けで、引き続き追記します。`config.md` が未作成の作品は既定 ON として追記します。日記はこのフラグの対象外です。

---

## ユーティリティ

### `json_weighted_pick.py` — 確率付き乱数選択

JSON リストから均等または確率フィールドに基づいて要素を選びます。キャラクター命名（`_how_to/name_creature.json`）などで使います。registry 経由の抽選は **`novel_pick_registry.py`** を優先する（スキル **content-pick-registry**）。

```bash
python tools/json_weighted_pick.py _how_to/name_creature.json
```

---

### `novel_pick_registry.py` — 選定レジストリ（Pick Registry）

`_how_to.example/pick_registry/` と `_how_to/pick_registry/` の YAML フラグメントをマージし、`list_id` から source / path を解決して抽選する。命名・プロフィール補助・エピソードトロープの入口を宣言的に登録する。

```bash
# 登録一覧（public のみ）
python tools/novel_pick_registry.py list --visibility public

# list_id の詳細
python tools/novel_pick_registry.py show naming_japanese_female_heisei

# 抽選
python tools/novel_pick_registry.py pick episode_hook_general

# 全 fragment の source / path 検証
python tools/novel_pick_registry.py validate

# user fragment（mature.yaml 配置後）
python tools/novel_pick_registry.py list --visibility user
python tools/novel_pick_registry.py list --prefix mature_
```

`--novel novels/NNN_作品名` で作品別 `pick_registry/` を merge に載せられる（任意。サブコマンドより前に置く: `python tools/novel_pick_registry.py --novel novels/NNN_作品名 show <list_id>`）。作品別の定義は、標準・作業用の同じ `list_id` より後勝ちになる。

---

### `novel_expression_mix.py` — 表現ミックス（文章のウェイト）

通常小説で、動作・五感・内面・会話などの相対重みをジャンルと作品から解決します。核カタログは `_how_to.example/expression/`、作業用 `_how_to/expression/` に同名があればその1ファイルだけを使います（合成しません）。完了ゲートではありません。既存の `beats.yaml` は書き換えません。

```bash
# カタログとプロファイルを検証する（作品フォルダは不要）
uv run python tools/novel_expression_mix.py validate

# 作品の実効ミックスと、新規 beats.yaml 向けの既定を表示する
uv run python tools/novel_expression_mix.py novels/NNN_作品名 resolve

# 検証したうえで実効値も出す
uv run python tools/novel_expression_mix.py novels/NNN_作品名 validate
```

新規企画では、ジャンルの既定の重みで **状態: ON** に凍結します（既定 ON）。`novel_meta_check.py ensure-section … expression-mix` で足したばかりの節（状態 OFF の1行だけ）を書き換えます。まず `--dry-run` で書く予定の節を確かめ、そのあと書きます。

```bash
# 書かずに、書く予定の節を表示する
uv run python tools/novel_expression_mix.py novels/NNN_作品名 freeze --dry-run

# 状態 ON・指定 ジャンル既定・カタログ全カテゴリの重みを書く（旧版は _novel_text_backup/ へ退避）
uv run python tools/novel_expression_mix.py novels/NNN_作品名 freeze
```

書いたあとは `_meta.md` の「表現ミックス」節で確かめられます。作者が書いた節（`NOT_FILLER`）、すでに状態 ON の節（`ALREADY_ON`）、節が無い作品（`NO_SECTION`）、複数ジャンルの重みが食い違う作品（`CONFLICT`）では、書き換えずに終了コード 1 で止まります。

`--json` で機械可読に出せます（`flag` は `ON` / `OFF`、`enabled` は起草に使うか）。作品の `_meta.md`「表現ミックス」節の **状態** が行全体として `ON` と `OFF` 以外、未知のカテゴリ ID、負の重みや数でない重み・空欄、状態 ON なのにカタログの重みが欠けている、写し先の欠落では終了コード 1 です。節が無い作品は `OFF`（implicit）です。指定欄だけでは ON になりません。状態 ON のときは節の重みだけを採用時の値として使い、いまのプロファイルで補いません。使い方は [企画・設計](../workflow/planning.md#文章の厚みを決める表現ミックス) です。

---

### `novel_structure_draw.py` — 構造方針 rolled の抽選（プロットのアレンジ）

「平板なのでアレンジして」と頼んだときに、Monogatari Coach がスキル **novel-plot-arrange** の中で使う道具です。章ごとの診断の表（JSON）を受け取り、壊しどころの条件で確率を補正して転を振り、振るたびに `novels/<作品>/_work/structure/draws.jsonl` へ記録します。設計書・本文・`_meta.md` は書き換えません。

まず記録へ書かずに結果だけを確かめ、そのあと記録します（同じシードなので結果は同じです）。

```bash
# 確認（記録へ書かない）
uv run python tools/novel_structure_draw.py novels/NNN_作品名 novels/NNN_作品名/_work/structure/diagnosis_20261025_1200.json --dry-run

# 抽選して記録する（--reader-trace は読み進みの推移を平坦の判定に加えるとき）
uv run python tools/novel_structure_draw.py novels/NNN_作品名 novels/NNN_作品名/_work/structure/diagnosis_20261025_1200.json
```

実行後、`draws.jsonl` に1抽選1行が追記され、標準出力に章ごとの結果と、転の回数が下限に足りないときの理由が出ます。診断の表の形と手順はスキル **novel-plot-arrange** の手順6、使い方は [プロットのアレンジ](../workflow/plot-arrange.md) を参照してください。

mature / body 向け user list_id の有効化手順は **`_how_to.example/pick_registry/README.md`** を正とする（公式 docs には具体 path を載せない）。

---

### `codex_builtin_image_archive.py` — Codex 内蔵画像のアーカイブ

Codex の会話内蔵 `image_gen` で生成した画像（`C:\Users\Owner\.codex\generated_images\...`）を作品フォルダへコピーします。

```bash
python tools/codex_builtin_image_archive.py --help
```

---

## システム管理

### `rulesync` — ルール・スキルの同期

`.rulesync/rules/` / `.rulesync/skills/` を編集したあと、各 AI ツールの設定フォルダ（`.codex/`、`.kilocode/` 等）へ生成物を同期します。

```powershell
python tools/rulesync.py generate --dry-run
python tools/rulesync.py generate
python tools/rulesync.py generate --check
```

初回のみ `python tools/install_rulesync.py` で固定版バイナリを取得します。Node.js・pnpm・グローバル npm は不要です（詳細は [Rulesync](../rulesync.md)）。ルール変更後の確認コマンドやコミット前ゲートは [開発者向け検証コマンド](../developer-verification.md) を参照してください。

主編集先: `.rulesync/rules/*.md` / `.rulesync/skills/*/SKILL.md` / `.rulesync/mcp.json` / `.rulesync/hooks.json`

---

### `howto_init.py` — 初回セットアップ

`_how_to.example/` から `_how_to/` をサブフォルダ込みで、`.env.example` から `.env` を、未作成時にコピーします。あわせて Cursor / VS Code が `.venv` を使うよう、未設定の Python インタープリタキーだけ `.vscode/settings.json` へ足します。

```bash
uv run python howto_init.py
```

既に `_how_to/` や `.env` がある場合は上書きしません。`.env.example` がない場所で実行した場合、`.env` は作れません。

作業場所が正しいか確認するには、次を実行します。

```powershell
Get-Location
Test-Path .env.example
Test-Path .env
Get-ChildItem -Force .env*
git status --short
```

---

### `env_check.py` — `.env` 不足確認

`.env.example` の版、`.env` の不足キー、選択中 provider に必要な API キー不足を確認します。

```bash
python tools/env_check.py
```

---

### `tools_temp/` — ローカル試行領域

`tools/` の正規スクリプトを直接編集せず、コピーして試行錯誤するための一時領域です。Git 管理外（`README.md` のみ追跡）。

```bash
# 例: 正規スクリプトをコピーしてから編集
cp tools/novel_prompt_ir_export_md.py tools_temp/my_test.py
```

詳細は [`/tools_temp/README.md`](../../tools_temp/README.md) を参照。
