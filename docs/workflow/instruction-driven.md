# 指示出しベースのワークフロー（ユーザー視点）

このページを読むと、Monogatari Coach にチャットで何をどう指示すれば制作が進むかがわかります。

各指示は**一言で動くように内部でルール化**されています。長いテンプレートは「より詳しく指定したいとき」の補足です。

各操作の「**使われるツール**」欄は、Monogatari Coach が内部で呼び出す CLI コマンドです。手動でも実行できます（`※ 自動呼び出し` と書いたものも含む）。

詳細な仕様（`.rulesync/`）を読まなくても、まずはこのページの導線で動かせることを目的にしています。

---

## 操作一覧

**まとめて任せる**:
[goal モードで依頼する](goal-mode.md)

**初回導入**:
[1. 状態確認](#1-状態確認) /
[2. 新規作品を始める](#2-新規作品を一から始める) /
[3. 既存資料を取り込む](#3-既存資料を取り込んで展開する) /
[4. 執筆を再開する](#4-執筆を再開するセッション再開)

**制作フロー**:
[A. 企画・設計](#a-企画設計を固める) /
[A'. チャットモード](#a-チャットモードで始める対話型執筆--trpg) /
[B. 執筆](#b-執筆する) /
[C. 清書・校正](#c-清書文章校正する) /
[C2. 字数合わせ](#c2-既にある本文を目標字数に合わせる規定量調整) /
[D. 下読み](#d-下読き足きり判定する) /
[D2. Editor Score](#d2-完稿推敲後に深掘り採点するeditor-score) /
[D3. Consistency Audit](#d3-設定口調の一貫性を監査するconsistency-audit) /
[D4. 読み進み](#d4-読み進み感想を残すreader-walk) /
[E. 興味判定](#e-一般読者視点で興味を判定する) /
[F. メタ情報更新](#f-メタ情報を更新する) /
[F2. 改訂版の分岐](#f2-改訂版を分岐する作品の改訂枝)

**本編の前（任意）**:
[A2. 登場人物の姿を確認する](#a2-本編を書く前に登場人物の姿を確認する)

**画像生成（任意）**:
[G. キャラタグ作成](#g-キャラクター画像タグを作るtag-mode) /
[H. キャラ画像生成](#h-キャラクター画像を生成する) /
[I. 漫画タグ作成](#i-漫画ページタグを作るmanga-tag-mode) /
[J. 漫画画像生成](#j-漫画画像を生成する) /
[K-1. 挿絵計画](#k-1-挿絵計画を作るillustration-plan-mode) /
[K-2. 挿絵IR作成](#k-2-挿絵表紙の-ir-を作るillustration-tag-mode) /
[L. 挿絵生成](#l-挿絵表紙を生成する) /
[L-2. 表紙合成・題字](#l-2-表紙合成題字ロゴcover-composition) /
[L-3. 出版 proof](#l-3-出版パッケージと-proof-pdf) /
[M. 背景資料生成](#m-背景画像背景資料を生成する)

---

## 初回導入

> **チャットモード（対話型・TRPG）** を使いたい場合は [チャットモード](chat-writing-mode.md) も参照してください。会話しながらゲートを刻んで進めるワークフローと、TRPG セッション形式でパラメータを追跡しながら小説にする方法を説明しています。

### 1. 状態確認

```text
初回導入の設定をしてください。
```

**このように動きます:**
1. リポジトリの初期化状態（`.env`・`rulesync` 生成物の有無）を確認する
2. 不足があれば「次に実行するコマンド」「`.env` に埋めるべきキー」を一覧で提示する
3. 問題がなければそのまま制作の目的確認へ進む

API キーの取得先は [Image Generation](../image-generation/index.md#api-キーの取得先) を参照してください。

**使われるツール:**

```bash
# リポジトリ取得
git clone https://github.com/kavao/monogatari-coach.git
cd monogatari-coach

# Python 依存関係と .venv を作成
uv sync

# 初回セットアップ（_how_to/ と .env を未作成時にコピー）
uv run python howto_init.py

# 初回のみ: 固定版 Rulesync を取得
uv run python tools/install_rulesync.py

# ルール・スキルの生成物を同期
uv run python tools/rulesync.py generate

# .env の不足確認
uv run python tools/env_check.py
```

---

### 2. 新規作品を一から始める

```text
新規作品を始めたいです。
```

**このように動きます:**
1. 作品名・ジャンル・ログライン・主人公について必要最低限の質問をする
2. `novels/NNN_作品名/` フォルダを作成し、`proposal.md` / `design_specification.md` / `config.md` / `character.md` / `world.md` を生成する。METRON / CHRONOS は作成時に確認し、返答がない場合は **「未応答・既定 ON」** として `config.md` に記録する（OFF は明示時のみ。2つは連動し、両方 ON か両方 OFF にする。OFF で下書きした作品は、書き終えた章から ON にして洗練できる）
3. 生成した内容を評価・洗練して、執筆できる状態まで整える
4. 次のステップ（執筆・タグ作成など）を提案する

より詳しく情報を渡したいときは以下のように補足できます。

```text
新規作品を始めたいです。
- 作品名：
- ジャンル／テイスト：
- ログライン（1〜2文）：
- 主人公（仮でOK）：
```

**使われるツール:**

```bash
# novel_code（作品番号）の採番・検証 ※ 自動呼び出し
python tools/novel_code_allocate.py novels/

# 必須ファイルの揃いを確認 ※ 自動呼び出し
python tools/novel_project_check.py novels/NNN_作品名 --check-inspection-layers
```

---

### 3. 既存資料を取り込んで展開する

```text
source_material の資料を元に作品を展開してください。
```

**このように動きます:**
1. `source_material/` または `novels/_import/` 配下のファイルをすべて読む
2. プロット・人物・世界観・本文の下書きを Monogatari Coach の形式（`proposal.md` 等）に対応付ける
3. `novels/NNN_作品名/` に展開し、原資料は `_source_material/` に参照用として退避する
4. 既存の `novels/` に同一作品がある場合はバックアップを作ってから差分更新する

**使われるツール:**

```bash
# novel_code の採番 ※ 自動呼び出し
python tools/novel_code_allocate.py novels/
```

詳しい保存先と原資料の保全ルールは [Source Material Intake](source-material-intake.md) を参照してください。

---

### 4. 執筆を再開する（セッション再開）

```text
作品を再開してください。
```

**このように動きます:**
1. `novels/<作品>/_meta.md` を読んで前回の進捗・未回収の伏線・次のタスクを復元する
2. 現在の状態と「次に何をすべきか」をチャットで報告する
3. そのまま続きの作業へ移行できる

---

## 制作フロー（基本操作）

### A. 企画・設計を固める

```text
企画書と設計書を作ってください。
```

企画ファイルを一つ新しく作りたいときは、次のように指定できます。

```text
proposal.md を作ってください。
```

既存作品の企画を再開するときは作品を指定します。企画の文脈なら「続きを頼む」「企画をそろえて」だけでも不足ファイルを確認します。執筆再開のカードと区別するため、「作品を再開」ではなく企画の再開と明記します。設計の洗練まで頼む場合は、そのことも明示します。

```text
novels/NNN_作品名/ の企画作業を再開してください。
novels/NNN_作品名/ の設計を洗練してください。
```

**このように動きます:**
1. 企画ファイルを一つ新しく作る場合や、指定した既存作品の企画を再開する場合も、明示的に不足確認を頼まれていなくても必須企画ファイルの不足を確認する
2. 新規作品は資料の有無を確認して採番し、必須の企画ファイルと補助ファイルを揃える
3. 既存作品は再採番せず、欠けているファイルだけを補って検査する。既存ファイルの内容を厚くするのは洗練を頼まれた場合に限る。欠けた `config.md` の METRON / CHRONOS は、確認があるまで OFF のままにする
4. 新規企画は Gate A と Gate B まで進める。既存作品の企画開始・再開は、洗練または Gate B の再実施を明示されない限り Gate A で止め、「Gate A 完了・Gate B 未完了」と報告する
5. 設計の洗練や Gate B の再実施を明示された場合は Gate B まで進める
6. チャットの案出しだけでは作品フォルダを作らない。本文の続きや、必要ファイルが揃った作品の指定箇所だけの修正では、企画一式の補完に入らない

**使われるツール:**

```bash
# 必須ファイル・ディレクトリの揃いを確認 ※ 自動呼び出し
uv run python tools/novel_project_check.py novels/NNN_作品名

# Tag Mode 済みも必須にする場合
uv run python tools/novel_project_check.py novels/NNN_作品名 --require-tag

# 漫画フォルダまで揃えたい場合
uv run python tools/novel_project_check.py novels/NNN_作品名 --require-manga-dir
```

企画・設計フェーズの詳しい確認観点は [Planning](planning.md) を参照してください。

---

### A2. 本編を書く前に登場人物の姿を確認する

```text
本編を書く前に、登場人物の姿を確認しておきますか？
```

新規企画の基本設定で一度聞きます。絵またはタグを選ぶと、本編の初稿の前に確認へ進みます。返事がなければ確認は挟みません。すでに本文がある作品では自動では始まりません。

操作の流れとコマンドは [本編起草前の人物プレビュー](character-preview.md) を参照してください。

---

### B. 執筆する

```text
第1章を執筆してください。
```

複数章を指定する場合、Monogatari Coach は指定範囲内を1章ずつ順に処理し、列挙の場合は列挙順に処理します。各章で本文保存・確認・句読点ゲート・ストーリー反映を完了したら、確認を待たず次章へ進み、範囲の最後で停止します（列挙では最後の指定で停止します）。単一章の指示はその章で停止し、途中で失敗・stale・escalatedになった場合は後続章へ進みません。前章が未完了のまま後続章だけを指定した場合は、本文と準備を始めず未完了理由を報告します。

**このように動きます（共通）:**
1. `writer_profile.md` を参照して作家の文体を確認する
2. `proposal.md` / `design_specification.md` / `character.md` / `world.md` を参照する
2a. 章の目標字数（指示に書いた字数か、設計書の章の「分量目安」）があるときは、書く前に章の出来事の数と比べる（`tools/design_density.py`）。1項あたり300〜360字が目安で、出来事が少なすぎる（450字超）ときは、書き足す出来事（子エピソード）の案を出して承認を待つ。承認すると設計書に足してから書く。多すぎるときは統合案だけを出す。以前の帯で作った既存の作品では、Gate B をやり直すか「密度を直して」と頼んだときだけ、足す案や統合案を出す。目標字数が無いときは判定を保留して書き進める

この先は、作品の `config.md` にある METRON / CHRONOS（本文の計測と時系列の検査）の設定で分かれます。

**METRON / CHRONOS が両方 OFF の作品:**

3. `novels/<作品>/_novel_text/novel_text01.md` に本文を書き出す（4000〜8000字目安）
4. 正本を再確認し、句読点ゲートとストーリー反映を終えてから `tools/novel_char_count.py` で文字数を集計して報告する。文字数の集計だけでは完了になりません

**METRON が ON の作品（CHRONOS は ON でも OFF でも）:**

3. `tools/novel_project_check.py --check-inspection-layers` で未計測の章が無いことを確かめる。あれば新しい章を始めず、先に後追いで測る
4. 創作技法の契約を読み直し、`_work/metron/<場面>/` に場面の契約（`contract.yaml`）と Beat（`beats.yaml`）を置く。章の出来事は項数どおりではなく、目的の塊で 5〜8 Beat 程度にまとめる（以前から `_metron/` に場面がある作品では、その場面は `_metron/` のまま使います。場面の置き場は `uv run python tools/work_paths.py resolve novels/NNN_作品名 metron <場面ID>` で確かめられます）
5. 正本へ書けない起草 run を用意し、Beat の目印（マーカー）付きの候補を1回で書いて測る。この時点で `_novel_text` には何も書かない（見出しも置かない）
6. シーンの床（最低字数）に届き、必須の修復が無ければ、正本へ書ける保存用 run で同じ候補を受け直し、句読点ゲート付きの確認（`publish --dry-run`）のあと `_novel_text/novel_text01.md` へ保存する。届かないときは修復してから保存する
7. ストーリー反映を終えてから `tools/novel_char_count.py` で文字数を集計し、完了報告に「計測済み」と書く

ON の作品の run の流れとコマンドを確かめるときは、[Writing bridge の局所修復と本文反映](../architecture/writing-bridge.md) の「第1章など新章の初稿（起草 run から）」とレシピ1を見てください。

正本に載せずに、エージェントと NovelAI で同じ章を書き比べたいときは「第1章を local と NAI で書き比べてください」と入力します（1本だけなら「第1章を NAI で試し書きしてください」）。手順と保存先を確かめるときは [AI 執筆基盤](../tools/ai-writer.md) の「試し書き・書き比べ」を見てください。

章・項を指定する場合は以下のように補足できます。

```text
第2章の前半を執筆してください。
```

METRON / CHRONOS が ON の作品では、第1章の初稿や単一章の依頼でも、これだけで接続が起動します。CHRONOS は休止中で、OFF の作品では観測と C1 の手順を飛ばします。CHRONOS だけ ON（METRON は OFF）の `config.md` は設定エラーとして止まります。Monogatari Coach は執筆接続の run（`_work/writing/`。以前の作品は `_writing/`）を用意し、同じ本文版の検査を重ねません。METRON が OFF の作品では従来どおり `_novel_text` へ直接書きます。通常の起草 run には `--allow-publish` を付けません。

```text
この場面をDeepenしてください。
```

**より詳細に指定したい場合:** Deepen は校正済みモデルの場面修復です。METRON ON の作品では、執筆や Deepen の依頼だけで正本反映まで進みます。止めたいときだけ書いてください。

```text
当該場面は保存しないでください。
```

CLI では保存用に `--allow-publish` の run が必要です。起草用 run に後から権限は付きません。手編集と `publish` は重ねません。操作の確認先は [Writing bridge の局所修復と本文反映](../architecture/writing-bridge.md) です。清書は次の「C. 清書」のままです。

**使われるツール:**

```bash
# 事前確認: 必須ファイルの揃い ※ 自動呼び出し
python tools/novel_project_check.py novels/NNN_作品名

# 執筆後: 文字数の集計（章別・合計） ※ 自動呼び出し
python tools/novel_char_count.py novels/NNN_作品名

# 特定ファイルのみ確認する場合
python tools/novel_char_count.py novels/NNN_作品名/_novel_text/novel_text01.md

# METRON / CHRONOS が ON のとき（起草・検査。正本は書き換えない）
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 --text-path _novel_text/novel_text01.md \
  --request-kind new --dry-run
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 --text-path _novel_text/novel_text01.md \
  --request-kind new
# 標準出力の prepared: .../run-XXXX を以降の --run-id に使う
```

「当該場面を保存してください」と明示したときは、保存用の新しい run です。起草用 run へ `publish` しません。未作成または空の正本は selector なしの `new` です。既存の非空本文では selector、当該場面の scene アンカー、または `append` が必要です。無いと `MISSING_FIELD` になります。inspect の結果は required と advisory に分かれます。引用座標は `locate-quote` で下書きできます（一意の quote だけ。重複は推測しません。候補や正本の版がずれたときは止まります）。保存へ進む案内は、必須の指摘が無いことに加え（床に届かなくても出ます。その分は「清書待ち」として記録されます）、C1 が揃っているか対象外で、修復中でないときだけです。`publish --dry-run` が句読点 fail のときは正本を書きません。dry-run の測定は保存予定の対象ファイル全体です。

```bash
# レシピ1: 未作成または空の正本。selector なし
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 --text-path _novel_text/novel_text01.md \
  --request-kind new --allow-publish --dry-run
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 --text-path _novel_text/novel_text01.md \
  --request-kind new --allow-publish
python tools/writing_bridge_cli.py receive novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --candidate path/to/marked.md
python tools/writing_bridge_cli.py inspect novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --observations path/to/observations.json
python tools/writing_bridge_cli.py publish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --authorization "ユーザー依頼: 当該場面を保存" --dry-run
python tools/writing_bridge_cli.py publish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --authorization "ユーザー依頼: 当該場面を保存"
```

```bash
# レシピ2: 既存の非空本文。heading で当該章だけを置換する
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 --text-path _novel_text/novel_text01.md \
  --request-kind refine --selector-kind heading --selector-value "章タイトル" \
  --allow-publish --dry-run
python tools/writing_bridge_cli.py prepare novels/NNN_作品名 \
  --scene-id ch01-001 --text-path _novel_text/novel_text01.md \
  --request-kind refine --selector-kind heading --selector-value "章タイトル" \
  --allow-publish
python tools/writing_bridge_cli.py receive novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --candidate path/to/marked.md
python tools/writing_bridge_cli.py inspect novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --observations path/to/observations.json
python tools/writing_bridge_cli.py publish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --authorization "ユーザー依頼: 当該場面を保存" --dry-run
python tools/writing_bridge_cli.py publish novels/NNN_作品名 \
  --scene-id ch01-001 --run-id run-XXXX \
  --authorization "ユーザー依頼: 当該場面を保存"
```

---

### C. 清書・文章校正する

```text
第1章を清書してください。
```

**このように動きます:**

下の手順は、Native 入口のとき、または「清書だけ」と頼んだときの動き（引き締め清書）です。既定の Friendly 入口で「清書して」と頼むと、評価と直しのあとでこの清書を行います（下の「頼み方で動きが変わります」）。

1. `_novel_text_backup/` に元ファイルを `novel_text01_v001.md` 形式で退避する
2. `_how_to/rewrite.md` のルールを適用して文章を書き直す。冗長な言い回しや意図しない重複を削るので、多くの場合は字数が減る。減らすのは清書前の字数の 10% までで、それ以上削れる箇所が残っても止めて候補を報告する（「第4章を清書してください。削るのは20%まで」のように割合を指定できる）。初稿から 10% を超えて増えたときだけ理由を報告する。段落の分割や体裁の修正だけでは清書を終えない
   - 物語で起きたこと（出来事・所持品・情報の授受・関係・心境の変化）は足さず、変えず、削らない。意図した繰り返し（段階的な深化・合意の確認・対比）は残す。新しい出来事や転換点を加えたいときは、清書ではなく加筆として依頼する
   - 分量は清書のあとに判定する。場面の床（METRON ON の作品）の 9 割を下回ったままなら清書を完了にしない。章の目標字数は 15% 足りないところまでは完了とし、10% を超えて足りないときは報告に一行書く
   - 下回った分は言い換えで埋め戻さず、全体の深化か指示加筆で足せる位置、または子エピソード（親の場面の中に挟む小さな出来事）の追加案を出して承認を待つ。承認すると設計書に足してから本文に書き足し、その部分を清書する
   - 山場を要約で流している箇所や、相手の反応が無い会話は、清書の中でも一文程度まで書き足すことがある（量を増やすためではない）
3. `novels/<作品>/_novel_text/novel_text01.md` を上書き保存する
4. 校正前後の文字数を比較して報告する

**頼み方で動きが変わります:**

入口によって「清書して」の意味が変わります。既定の Friendly では「清書して」「仕上げて」は評価と直しのあと清書まで通します。「清書だけ」「冗長を減らして」は引き締め清書だけです。詳細は [Friendly 入口と1章の仕上げ](friendly-entry.md) を参照してください。

| 頼み方の例 | Monogatari Coach の動き |
|---|---|
| 「第1章を清書してください」 | Friendly では仕上げ（評価→直し→清書）。Native と「清書だけ」「冗長を減らして」は引き締め清書（上の手順） |
| 「第1章の駅の場面に、母との会話を足して」 | 指示加筆。指示の範囲だけを書き、出来事を足したのかディテールを足したのかを最初に知らせます。書いたあとで設計書と子エピソードの記録に同期します。指示が設計と食い違うときだけ、書く前に確かめます |
| 「第1章が薄いので深めて」「量が足りない」 | 全体の深化。既にある出来事を細かく書き足します。Friendly では足した部分の清書は仕上げの引き締めへ回します。出来事は足しません。目標字数が無ければ、今の字数の 15% 増までで止めます。METRON が ON の作品では加筆の保存までで一度止まり、続きは「仕上げて」です |

どれに当たるか分からない頼み方のときは、Monogatari Coach が一言確かめます。

本文を変更したら、完了をお知らせする前に、設計書の章ごとの出来事、企画書、進捗の「直近の重要イベント」を読み合わせます。たとえば母が娘に手紙を渡す朝食の場面を冒頭に足し、その手紙が後で鍵になるなら、設計書にもその場面を加えます。本文で確定した出来事は、必要な範囲で企画書のあらすじにも反映します。「作品の3つの魅力」を変える場合は必ず文案を一つ示し、承認を待ちます。既稿の章構成を一括で組み直す場合は、企画書の変更が必要と分かった時点で保存前に止めます。誤字や句読点だけの修正で、あらすじを書き換えることはありません。

清書は writing_bridge の `publish` と重ねません。自動の再計測も起動しません。ユーザーが明示した検査 CLI だけを追加実行します。

**使われるツール:**

```bash
# 校正前後の文字数を集計して比較 ※ 自動呼び出し
python tools/novel_char_count.py novels/NNN_作品名
```

---

### C2. 既にある本文を目標字数に合わせる（規定量調整）

```text
第3章を4000字に合わせてください。
```

**このように動きます:**
1. 目標字数と許容帯（既定 ±3%）を確認し、`novel_char_count.py` で今の字数を数える。指定した字数は清書後の仕上がりの目標として扱い、増やす段階では清書で削る分（既定 +8%）を見込んで少し多めに増やす。作品に場面の下限（床）がある場合は、床も満たす範囲にする
2. 時系列イベント（CHRONOS）を登録している場面では、イベント一覧と本文の食い違いを Monogatari Coach が確かめる。食い違いの疑いがあるときだけ相談する
2a. 増やす目標（余地込み）に対して今の本文が10%以上足りないときは、描写を厚くして埋めず、足す出来事（子エピソード）を提案して止まる。承認すると設計書に足してから加筆する。欠けている Beat があるときは、先にそれを埋める
3. 増やすときは、既にある出来事の動作・感覚・心理・相手の反応を細かく書く。減らすときは、冗長な言い回しを削り、寄り道の場面を要約に畳む。出来事そのものは足さず、削らない
4. 増やす候補は、機械の検査を通れば途中で確認を求めずに採用する。削る候補（引き締め・畳み）だけは、消えた文を示して出来事が欠けていないかの確認を求める
5. 許容帯に入ったら止める。届かない場合は不足・超過の字数と区間を報告して止め、出来事を足す加筆（または削る改稿）を提案する。提案を承認したときだけ、その作業へ進む
5b. 増やし終えたら、そのまま清書して、繰り返しの語句や機械的な書き足しを削る。床は割らないところで止める。指定した字数との数%の差は、無理に合わせない
5a. 終わったら主要な変化（字数の流れ、足した文と消えた文、清書で削った文、繰り返しの語句の推移、章末と次章のつながり）を一度だけ報告し、「この内容で保存してよいか」を尋ねる。確認はこの1回だけで、気になる箇所を指摘すればそこだけを直す
6. 採用した本文を保存する。METRON / CHRONOS が OFF の作品は、旧版を `_novel_text_backup/` へ退避してから `_novel_text/` を直接更新する。ON の作品は、writing_bridge の `refine` run で確認済みの候補を検査し、`publish` で反映する（直接は書き換えない）

技法の基準は `_how_to.example/length_ops.md`、出来事を足して増やす技法は `_how_to.example/episode/general/episode_sub_episode.md` です。METRON / CHRONOS が ON の作品では、この流れを writing_bridge の規定量調整（`repair-begin --intent length`）で進めます。操作の確認先は [Writing bridge の規定量調整](../architecture/writing-bridge.md#規定量調整既にある本文を目標字数に合わせる) です。

---

### D. 下読み（足切り判定）する

最小のトリガー文1行で動きます。

```text
第1章を足切り判定してください。
```

段階を指定したい場合は、以下のように書き分けます。

```text
# G1: 冒頭（〜3,000字）だけで速断する
第1章をG1足切りしてください。

# G2: 1章完で判定する
第2章をG2章完足切りで判定してください。

# G3: 全文で判定する
全章をG3全文足切りで判定してください。

# Interest Check と組み合わせる
Interest Check のあと、第1章をG1足切りしてください。
```

**このように動きます:**
1. `config.md`・対象 `_novel_text/*.md`・文字数（`novel_char_count.py`）を確認する
2. `_how_to/reader.md` の6項目100点採点（冒頭の牽引力/キャラクター/プロット期待値/文章力/わかりやすさ/独創性）で評価する
3. 70点以上: 読むべき / 55〜69点: 強い美点1つ以上なら読むべき / 54点以下: 読まなくていい — の閾値で足切りを判定する
4. 結果を `novels/<作品>/_reader/YYYYMMDD_HHMM.md` に保存する
5. チャットには判定・総合点・改善ポイント要約・保存先パスだけを返す

詳しい保存先・閾値・ゲート段階の説明は [Reader Output](reader-output.md) を参照してください。

評価を始める前に章別文字数と既存評価を確認したい場合は、以下のコマンドが使えます。

```bash
# 評価準備情報・frontmatter テンプレを表示する
python tools/novel_evaluation_prepare.py novels/NNN_作品名 --gate G2

# 過去の評価スコア推移を確認する
python tools/novel_evaluation_diff.py novels/NNN_作品名
```

*（評価の採点自体は LLM が直���処理します。CLI ツールは準備・確認用です）*

---

### D2. 完稿・推敲後に深掘り採点する（Editor Score）

足切り通過後の作品を、「どこを直すと何点上がるか」の観点で採点します。

```text
全文をEditor Scoreで採点してください。
```

長文の場合はあらすじを先行させます。

```text
あらすじを作成してから、Editor Scoreで採点してください。
```

**このように動きます:**
1. 足切り済みであることを確認する（`_reader/YYYYMMDD_HHMM.md` の判定が「読むべき」）
2. `config.md`・`character.md`・`world.md`・`design_specification.md` を参照する
3. `_how_to/editor_score.md` の5項目100点（構造/キャラ/文体/世界観/完成度）で採点する
4. 結果を `novels/<作品>/_reader/score_YYYYMMDD_HHMM.md` に保存する
5. チャットには総合点・致命的弱点件数・保存先パスだけを返す

詳しい手順は [Reader Output](reader-output.md) を参照してください。

*（足切り用の reader.md とは別ファイル・別配点です。混同しないでください）*

---

### D3. 設定・口調の一貫性を監査する（Consistency Audit）

設定資料どうしの食い違い（設定監査）や、本文と設定・章どうしの矛盾（本文監査）を洗い出します。足切りをしていない作品でも使えます。

```text
設定資料の一貫性を監査して
```

```text
第1〜3章の本文一貫性を監査して
```

**このように動きます:**
1. 設定監査は `character.md`・`world.md`・`design_specification.md` だけを、本文監査は指定範囲の本文と設定3点を読み直す
2. `_how_to/consistency_audit.md` の観点で、食い違いを矛盾／要確認／軽微に分ける
3. 結果を `novels/<作品>/_reader/consistency_design_YYYYMMDD_HHMM.md`（設定監査）または `consistency_text_YYYYMMDD_HHMM.md`（本文監査）に保存し、`_meta.md` の評価履歴に1行足す
4. チャットには件数の内訳と保存先パス、要確認の一覧だけを返す。設定や本文は書き換えない

企画の Gate B と、Editor Score・本文監査の前（設定が前回の監査のあとに変わっていたとき）には、Monogatari Coach が設定監査を自動で行います。詳しい手順は [Reader Output](reader-output.md) を参照してください。

---

### D4. 読み進み感想を残す（Reader Walk）

最小のトリガー文1行で動きます。未読があれば、そこから最後まで進みます。

```text
第1章から読み進めて
```

範囲だけ読みたいときは、次のように指定します。

```text
プロローグだけ読み進めて
第2章まで読み進めて
```

**このように動きます:**
1. 指定ペルソナ（指定がなければ `readers/000_default/reader_preferences.md`）の一般読者として、指定範囲（なければ対象ペルソナにとって未読の残り全部）を場面ごとに読む
2. 新規セッションではJSTの `YYYYMMDD_HHMM_<persona_id>` 形式でセッションIDを発行し、感想を `novels/<作品>/_reader/walk/<session_id>/journal.md` へ場面ごとに追記する。到達位置は同じセッションディレクトリの `state.md` に残す。セッションIDまたはセッションディレクトリを指定した場合はそのセッションだけを再開し、指定がない場合は対象ペルソナの読了が未の最新セッションを再開する。該当セッションがなければ新規発行し、「新規セッション」「別の読者として」などの明示時も必ず新規発行する
3. チャットには進めた範囲と通しの要約だけを返す

作品評価の点数は付きません。反応定量化を有効にした場合だけ、感想本文の後ろへペルソナ反応の反応行（1行）を記録できます。数値は `journal.md` と生成traceの検証に使い、チャットには出しません。詳しい保存先と形式は [Reader Output](reader-output.md) を参照してください。

---

### E. 一般読者視点で興味を判定する

```text
第1章を一般読者の視点で興味判定してください。
```

**このように動きます:**
1. `_how_to/standard_reader.md` からペルソナを設定する
2. タイトル・冒頭3行・最初の1ページで「読み続けるか・離脱するか」を判定する
3. 結果を `novels/<作品>/_reader/interest_YYYYMMDD.md` に保存する
4. チャットには「継続 / 離脱」の判定と決め手を1〜3行で返す

詳しい保存先と手順は [Reader Output](reader-output.md) を参照してください。

*（このモードは LLM が直接処理するため、CLI ツールは使いません）*

---

### F. メタ情報を更新する

```text
メタ情報を更新してください。
```

**このように動きます:**
1. `_how_to/meta.md` のフォーマットに従い、`novels/<作品>/_meta.md` を更新する
2. 現在の進捗・未回収の伏線・次回タスクを明文化する
3. 外部投稿（カクヨム等）向けの紹介文が必要な場合はそれも生成する

執筆の切り上げ時に「メタを更新してください」と一言入れるだけで引き継ぎ情報が揃います。

**使われるツール:**

```bash
# 査証ログ（セッションの作業記録）を追記 ※ 自動呼び出し
# 作品作業では --novel を付ける。AUDIT_LOG=OFF の抑止は --novel があるときだけ有効
python tools/workspace_audit_log.py append --novel novels/NNN_作品名 "作業内容"

# 横断ナレッジ日記を追記 ※ 自動呼び出し
python tools/workspace_audit_log.py diary append "学びや判断の記録"
```

---

### F2. 改訂版を分岐する（作品の改訂枝）

```text
novels/051_作品名 を改訂版として分岐してください。
```

**このように動きます:**
1. 改訂の理由（時期や状況のどんな変化か）を一言確かめる
2. 写す範囲（骨格 / 骨格と本文 / 全体）と、写すファイル・写さないファイル・概算サイズを見せて止まる
3. 承認後、親を残したまま未使用の枝文字のフォルダを作り、枝と親の `_meta.md` に分岐の記録を残す（無印からなら `051a`、既存の `051a` からなら次の空き文字）

計測の記録（`_work/`）は写しません。既存の改訂枝からも切れます。比較用の分岐、親と枝の差分の見方は [改訂版を分岐する](novel-revision-branch.md) を参照してください。

出来事と結末は変えずに、ある章の演出だけを組み直して書き比べたいときは、再起草を頼めます。

```text
051 の第3章を、出来事はそのままに演出から再起草してください。
```

Monogatari Coach は元の本文を残し、比較用の枝に新稿を書きます。残したい台詞の指定や枝の選び方は [同じ章の演出を書き比べたいときはこちら](novel-revision-branch.md#再起草で同じ章の演出を書き比べる)。

---

## 画像生成（任意）

画像タグ、漫画ページ、挿絵・表紙は、本文が進んだ段階で別モードとして動かせます。本編の前に主要人物のタグや立ち絵だけを揃える場合は [本編起草前の人物プレビュー](character-preview.md) です。画像生成は必ず `--dry-run` で計画を確認し、ユーザーの承認を受けてから本番実行します。

### G. キャラクター画像タグを作る（Tag Mode）

```text
プロフィールからタグを作成してください。
```

これだけ入力しても Monogatari Coach は Tag Mode を開始します。

**正本（必須 ID・汎用／カスタムの分離）:** [ワークフロー詳細仕様](../../.rulesync/rules/workflow-specification.md) の「Tag Mode バリアント階層」「Tag Mode 汎用テンプレートとカスタム要素」「Tag Mode 作品メタ」「Tag Mode テンプレート一式」。**創作技法（任意）:** `_how_to/tag.md`（Danbooru 語彙・`outfit_tags` 混入など）。

**バリアントの3層（主要キャラごと）**

| 帯 | 例 | 漫画で使うか |
|----|-----|----------------|
| `000_base` | 固定外見のみ | いいえ |
| **000番台** | `001_normal`（平服）、治療服、水着 等 | **はい**（`variant_id`） |
| **100番台（汎用）** | `100_intro`、`101_turnaround`、`102_signature_pose` | いいえ（参照画像用。`combines_with` で000番台と合成） |
| **カスタム** | 作品が `_meta.md` に列挙した ID のみ（例: 資料・特殊衣装） | 帯は 000 または 100。共有マニュアルでは具体 ID を固定しない |

000番台だけ作って終わりにせず、**汎用100番台まで YAML に書く**のが標準です。省略するときは理由を `description` または作品 `_meta.md` のキャラタグ方針に残します。

**このように動きます:**
1. `character.md` を読んで外見・服装・固定特徴を把握する（初版は `_how_to/world_wear.md` を参照してよい）
2. `tag/characters/<character_id>.yaml` に YAML IR を作成する（`000_base` → 000番台 → 100番台の順、`combines_with` 付き）
3. `novel_prompt_ir_validate.py` で検証する
4. `tag/<romaji>.md` に **`--novelai-pipe-tags`** 付きで互換 Markdown を出力する（100番台は `資料タグ | 000番台タグ` 形式）

**使われるツール:**

```bash
# 画像保存先フォルダを一括作成 ※ 自動呼び出し
python tools/novel_image_layout.py scaffold novels/NNN_作品名

# YAML IR 検証
python tools/novel_prompt_ir_validate.py novels/NNN_作品名

# YAML IR → 互換 Markdown へエクスポート（100番台のパイプ形式を含む）
python tools/novel_prompt_ir_export_md.py \
  --character novels/NNN_作品名/tag/characters/chara.yaml \
  --output-dir novels/NNN_作品名 \
  --novelai-pipe-tags
```

**テンプレート一式（汎用 ID を AI 判断で省略しない）:**

```text
Tag Mode（テンプレート一式）でお願いします。
```

ワークフロー詳細仕様の「Tag Mode テンプレート一式」に従い、主要キャラごとに次を書きます。**カスタムはテンプレート一式だけでは追加されません**（作品メタに列挙した分のみ）。

| 対象 | 内容 |
|------|------|
| 必ず（汎用） | `000_base`、`100_intro`、`101_turnaround`、`102_signature_pose`（`combines_with` 付き） |
| 000番台 | `_meta.md` §4（漫画 variant 表）の `variant_id` をすべて YAML に揃える |
| カスタム | `_meta.md` **キャラタグ方針**の **カスタム要素** に列挙した ID のみ |

作品ごとに常時テンプレート一式にする場合は、`_meta.md` のキャラタグ方針で **バリアント方針: テンプレート一式** と書く（フィールド定義はワークフロー詳細仕様「Tag Mode 作品メタ」。記載例: `_how_to.example/meta.md` §6）。除外する ID があるときだけチャットで列挙する。

**より詳細に指定したい場合（コピペ用）:**

```text
Tag Mode: novels/NNN_作品名。ワークフロー詳細仕様の汎用テンプレートに従い、
主要キャラ全員で 000_base → 000番台 → 100番台（100_intro, 101_turnaround,
102_signature_pose、combines_with 付き）を tag/characters/*.yaml に作成。
カスタムは _meta.md キャラタグ方針のカスタム要素列挙分のみ。
--novelai-pipe-tags で tag/<romaji>.md を出力。
```

```text
Tag Mode（テンプレート一式）: novels/NNN_作品名。
ワークフロー詳細仕様「Tag Mode テンプレート一式」に従い、汎用 ID と _meta.md §4 の 000番台を
tag/characters/*.yaml に揃え、--novelai-pipe-tags で MD 出力。
カスタムは _meta.md のカスタム要素列挙分のみ。除外 ID だけチャットで列挙。
```

---

### H. キャラクター画像を生成する

```text
キャラクター画像を生成してください。
```

**このように動きます:**
1. `.env` のプロバイダ設定を確認する
2. `--dry-run` でプロバイダ名・ジョブ数・保存先をチャットに提示する
3. ユーザーの「OK」を受けてから本番実行する（承認なしには実行しない）
4. `novels/<作品>/tag/<romaji>/` に画像が保存されたことを確認して報告する

**使われるツール:**

```bash
# 確認（dry-run）— provider・ジョブ数・保存先を表示する
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名 --dry-run

# 本番実行（「OK」を確認してから）
python tools/image_provider_novel_tag_batch.py novels/NNN_作品名
```

---

### I. 漫画ページタグを作る（Manga Tag Mode）

```text
本文から漫画タグを作成してください。
```

**このように動きます:**
1. 本文と `tag/characters/*.yaml` の固定特徴を参照する
2. `manga/pages/manga_XX_pYY.yaml` にページ定義を作成する
3. `tools/novel_prompt_ir_validate.py` で型・品質を検証する
4. 必要なら `manga/manga_XX.md` に互換 Markdown を出力する

詳細は [manga-prompt-ir.md](../image-generation/manga-prompt-ir.md) を参照。

**使われるツール:**

```bash
# キャラ外見をページ YAML に埋め込む ※ 自動呼び出し
python tools/novel_prompt_ir_embed_snapshots.py novels/NNN_作品名

# 型・参照・品質の検証 ※ 自動呼び出し
python tools/novel_prompt_ir_validate.py novels/NNN_作品名 --strict-quality

# YAML IR → 互換 Markdown へエクスポート ※ 自動呼び出し
python tools/novel_prompt_ir_export_md.py \
  --character novels/NNN_作品名/tag/characters/chara.yaml \
  --manga-page novels/NNN_作品名/manga/pages/manga_01_p01.yaml \
  --output-dir novels/NNN_作品名 --manga-stem manga_01 --novelai-pipe-tags

# Step2 の言い換え表を反映してエクスポートする場合
python tools/novel_prompt_ir_export_md.py \
  --character novels/NNN_作品名/tag/characters/chara.yaml \
  --manga-page novels/NNN_作品名/manga/pages/manga_01_p01.yaml \
  --output-dir novels/NNN_作品名 --manga-stem manga_01 --step2-paraphrase

# 漫画画像フォルダを一括作成 ※ 自動呼び出し
python tools/novel_image_layout.py scaffold novels/NNN_作品名 --panels 4
```

---

### J. 漫画画像を生成する

コマ単位（パネルごとに1枚）:

```text
漫画コマを生成してください。
```

ページ単位（1ページ丸ごと1枚）:

```text
漫画ページを生成してください。
```

**このように動きます（いずれも共通）:**
1. `.env` のプロバイダ設定を確認する
2. `--dry-run` でプロバイダ名・ジョブ数・保存先をチャットに提示する
3. ユーザーの「OK」を受けてから本番実行する（承認なしには実行しない）
4. コマは `novels/<作品>/manga/_assets/<manga_XX>/comic/`、ページは同じ章の `pages/` に画像が保存されたことを確認して報告する

**使われるツール:**

```bash
# コマ生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step1-panels --dry-run

# コマ生成（本番）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step1-panels

# ページ生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step2-pages \
  --aspect-ratio manga_b5_portrait --dry-run

# ページ生成（dry-run / Step2 言い換え表を適用）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step2-pages \
  --aspect-ratio manga_b5_portrait --step2-paraphrase --dry-run

# ページ生成（本番）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source step2-pages \
  --aspect-ratio manga_b5_portrait
```

---

### K-1. 挿絵計画を作る（Illustration Plan Mode）

```text
挿絵計画を作成してください。
```

表紙計画を作りたい場合:

```text
表紙計画を作成してください。
```

**このように動きます:**
1. `_meta.md` §3〜§3.2 を読み、章ごとの枚数・位置・優先シーンを確認する
2. 章ごとに候補場面3点を挙げ、採用・本文アンカー・衣装 variant を決める
3. `illustrations/plans/chapter_plan.md`（または `cover_plan.md`）に記録する
4. `_meta.md` §3.2 の「計画」列を `済` にする

詳細は [挿絵 IR](../image-generation/illustration-prompt-ir.md) の「二段パイプラインの概要」を参照。

**使われるツール:**

```bash
# 計画フォルダの作成（自動呼び出し）
python tools/novel_image_layout.py scaffold novels/NNN_作品名
```

---

### K-2. 挿絵・表紙の IR を作る（Illustration Tag Mode）

Step 1（K-1）の計画 MD で採用が確定した章のみ実行します。

```text
本文から挿絵タグを作成してください。
```

表紙を作りたい場合:

```text
この作品の表紙IRを作成してください。
```

**このように動きます:**
1. `_meta.md` §3.2 と `illustrations/plans/chapter_plan.md` を読み、採用済みの IR を確認する
2. 本文と `tag/characters/*.yaml` の固定特徴を参照する
3. 採用分のみ `illustrations/pages/illustration_XX_pYY.yaml` に YAML IR を作成する
4. `meta.intent: illustration` として、漫画ではない一枚絵の作画依頼にする
5. `tools/novel_prompt_ir_validate.py` で型・品質を検証する

詳細は [挿絵 IR](../image-generation/illustration-prompt-ir.md) を参照。

**使われるツール:**

```bash
# 画像保存先フォルダを一括作成 ※ 自動呼び出し
python tools/novel_image_layout.py scaffold novels/NNN_作品名

# 型・参照・品質の検証 ※ 自動呼び出し
python tools/novel_prompt_ir_validate.py novels/NNN_作品名 --strict-quality
```

---

### L. 挿絵・表紙を生成する

```text
挿絵を生成してください。
```

表紙の場合:

```text
表紙を生成してください。
```

**このように動きます:**
1. `.env` の `MONOCRI_ILLUSTRATION_*` 設定を確認する
2. provider 別 prompt formatter でプロンプト形式を整える
3. `--dry-run` でプロバイダ名・プロンプト・保存先をチャットに提示する
4. ユーザーの「OK」を受けてから本番実行する（承認なしには実行しない）
5. `novels/<作品>/illustrations/_assets/<illustration_XX>/` に画像が保存されたことを確認して報告する

Grok / OpenAI / OpenRouter 系では、`negative_prompt` を API に直接渡さず `Do not include:` セクションへ統合します。比較したい場合は `--prompt-formatter` で一時上書きできます。

**使われるツール:**

```bash
# 挿絵・表紙生成（dry-run）
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 --dry-run

# 対象 stem を絞る場合
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 \
  --illustration-stem illustration_01 --dry-run

# formatter を明示して比較する場合
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 \
  --illustration-stem illustration_01 \
  --prompt-formatter natural_sections --dry-run

# 本番実行（「OK」を確認してから）
python tools/image_provider_novel_illustration_batch.py novels/NNN_作品名 \
  --illustration-stem illustration_01
```

---

### L-2. 表紙合成・題字ロゴ（Cover Composition）

```text
題字ロゴを計画してください。
```

または:

```text
表紙合成して proof を出してください。
```

**このように動きます:**
1. `_meta.md` §3.1 の題字方針（`組版` / `logo_asset`）を確認する
2. `logo_asset` なら `cover/title_logo_plan.md` を起こし、dry-run → 承認 → 採用PNG → `cover.yaml` を差し替える
3. `組版` なら `cover.yaml` の title を `type: text` で整える
4. `book_cover_review.py` で確認し、`_meta.md` §3.1／§7 を更新する

詳細は [表紙合成・題字ロゴ](cover-composition.md)。

---

### L-3. 出版パッケージと proof PDF

```text
出版パッケージを点検して lock してください。
```

```text
bunko の reader-proof を出してください。
```

**このように動きます:**
1. `book_review.py --gate export` → `book_lock.py` → `book_diff.py`
2. `book_export.py --profile bunko|jis_b5` で interior / reader-proof を生成する
3. `book_preflight.py` で errors=0 を確認し、`_meta.md` §7 を同期する

詳細は [Publishing Package](publishing-package.md) と [紙書籍 proof PDF](paper-proof-export.md)。

---

### M. 背景画像（背景資料）を生成する

コマ絵・ページ絵を描く前に、場所・光源・構図・物品配置を固めるための背景資料画像を出します。人物を主役にせず、空間設計を先に作ることで、後続のコマ生成やページ生成の参照素材になります。

```text
漫画ページの背景資料を生成してください。
```

**このように動きます:**
1. `manga/pages/*.yaml` の `background_concepts[]` フィールドを読む
2. `.env` の `MONOCRI_MANGA_BACKGROUND_PROVIDER_DEFAULT`（既定: `grok`）を確認する
3. `--dry-run` でプロバイダ名・ジョブ数・保存先をチャットに提示する
4. ユーザーの「OK」を受けてから本番実行する（承認なしには実行しない）
5. `novels/<作品>/manga/_assets/<manga_XX>/backgrounds/` に保存されたことを確認して報告する

生成後は採用した構図・光・小道具を `manga/pages/*.yaml` の `scene` や `render_instruction` に書き戻して、コマ生成・ページ生成に活かします。

**使われるツール:**

```bash
# 背景資料生成（dry-run）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source background-concepts --dry-run

# 背景資料生成（本番）
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --source background-concepts
```

> この操作は [ワークフロー詳細仕様](../../.rulesync/rules/workflow-specification.md) の「生成モード用語」および `docs/image-generation/index.md`「背景資料生成」節に定義があります。

---

---

### A'. チャットモードで始める（対話型執筆 / TRPG）

```text
チャットモードで新規作品を始めたいです。
```

**このように動きます:**
1. Phase 0（作品契約）として読後感・主軸・トーン・尺感・結末の方向・禁止事項の6項目を確認する
2. 合意した内容を `proposal.md` または `_meta.md` の「作品契約」節に保存する
3. Phase 1〜2（あらすじ・執筆前パック）へ進み、軽量な資料を揃える
4. Phase 3〜4（シーンカード → セグメント執筆 → ゲート）を繰り返す

TRPG セッション形式にしたい場合:

```text
TRPGセッション形式で進めたいです。
```

**このように動きます（TRPG）:**
1. `proposal.md` / `world.md` / `character.md` を読んでジャンルを判断する
2. ジャンルに合ったパラメータを選び、`_chat/rulebook.md` を作成してユーザーに確認を求める
3. 承認後に `_chat/state/char_state.md` / `world_state.md` を初期化する
4. GM として物語を語り、イベントごとに `[STATE UPDATE]` ブロックでパラメータを更新する
5. セッション終了後、ログを清書して `_novel_text/` に保存する

詳細は [チャットモード](chat-writing-mode.md) を参照してください。

---

## その他のツール

手動で実行できる全ツールの一覧とコマンド例は [Tools（ツールリファレンス）](../tools/index.md) を参照してください。

---

## 出力の確認ポイント

Monogatari Coach は、チャット欄への書き込みだけでは作業を完了しません。以下のファイルに実際に保存されている状態が正本です。

| 操作 | 保存先 |
|------|--------|
| 小説本文 | `novels/<作品>/_novel_text/novel_text*.md` |
| 清書稿（書き直し後） | 同上（旧版は `_novel_text_backup/` へ退避） |
| 書評（下読み） | `novels/<作品>/_reader/YYYYMMDD_HHMM.md` |
| 興味判定 | `novels/<作品>/_reader/interest_YYYYMMDD.md` |
| キャラタグ（正本） | `novels/<作品>/tag/characters/<id>.yaml` |
| キャラタグ（互換） | `novels/<作品>/tag/<romaji>.md` |
| 漫画ページ（正本） | `novels/<作品>/manga/pages/manga_XX_pYY.yaml` |
| 漫画ページ（互換） | `novels/<作品>/manga/manga_XX.md`（**`novel_prompt_ir_export_md.py` で生成**。手書き・チャットのみは正本扱いにしない） |
| 挿絵・表紙（正本） | `novels/<作品>/illustrations/pages/illustration_XX_pYY.yaml` |
| 生成画像（キャラ） | `novels/<作品>/tag/<romaji>/` |
| 生成画像（漫画コマ） | `novels/<作品>/manga/_assets/<manga_XX>/comic/` |
| 生成画像（漫画ページ） | `novels/<作品>/manga/_assets/<manga_XX>/pages/` |
| 背景資料画像 | `novels/<作品>/manga/_assets/<manga_XX>/backgrounds/` |
| 生成画像（挿絵・表紙） | `novels/<作品>/illustrations/_assets/<illustration_XX>/` |

文字数は `tools/novel_char_count.py` の集計結果を根拠にします。エディタ上の文字数や目視での推定は使いません。

## METRON を使う章を手で直したとき

Monogatari Coach は、洗練や後追い計測の前に、最後に保存した章全文と現在の本文を比較します。差分と重なる修正は採否を確認します。以前の作品で最後の保存稿が分からない場合は、現在の本文を比較の基準にしてよいか確認します。承認後に旧版を退避します。計測だけでは比較の基準は変わりません。
