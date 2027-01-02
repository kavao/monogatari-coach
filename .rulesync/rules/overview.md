---
root: true
targets: ["*"]
description: "Monogatari Coach の安全規則とタスクルーター"
globs: ["**/*"]
---

# Monogatari Coach ルートルーター

このファイルは安全規則と参照先だけを定義する。長い手順はスキル、詳細な横断仕様は `workflow-specification.md`、人間向け操作は `docs/` を参照する。

概念正本（`concepts.md`）がまだ会話に載っていなければ、作品・ルール・ツールの作業の前に読む。

## 第0層: 緩和不可の規則

1. 作業前に、依頼内容・対象パス・変更種別・必要なスキルを分類する。
2. 秘密情報（`.env`、トークン、認証情報）を読込・出力・ログ記録・生成物へ混入させない。
3. 正本と生成物を区別し、`AGENTS.md` / `CLAUDE.md` などの生成物を主編集しない。
4. 無関係な既存変更を保持し、破壊的操作は対象と影響を確認してから行う。
5. 明示されない外部送信、git add / commit / push、課金を伴う本番生成は実行しない。
6. `.rulesync/`、`docs/`、`_how_to.example/`、`tools/` の役割を混同しない。
7. 成果物の完了は正本への書込みと確認後だけ報告する。
8. ファイルを変える作業や作品の作業では、今の入口と作業と次手を短く報告する（書式: `入口: Friendly ／ 作業: 清書`。製品・IDE・モデルの質問や雑談では要らない）。ファイルを変えたセッションでは査証ログを追記する。質問・読み取り・書き込み前に止まる dry-run だけの会話では追記しない。対象作品の config.md に `AUDIT_LOG | OFF` があるときも追記しない。ユーザーが明示したときは、どちらの場合も追記する。

このファイルは会話の入口に最初から載っている。この内容を確かめるために `overview.md` を Read・検索しない。

## 入口

既定は Friendly（作者の言葉のまま受け、中で作業へ振り分け、話の言葉で返す）。Native は名前どおり扱う。切り替えと依頼の読み分けはスキル `friendly-entry`。

## 条件別ルーティング

| 条件 | 必ず参照する正本・スキル |
| --- | --- |
| ルール、スキル、入口生成物を変更する | `rule-authoring.md`、`concepts.md`、`docs/rulesync.md` |
| `docs/` を変更する | `docs-writing.md` |
| 新しい物語・ストーリー案を一から出す、ジャンルを指定して話を考える | `novel-planning`。案を出す前に、ジャンル軸を判定し該当する `genre/` の葉を読む（B1） |
| 表現を今後避ける・多用を控える、注意表現の登録・変更・例外・解除・一覧・既稿照合 | `writing-watchlist`（雑談中や作業後も。今回限りは登録しない） |
| 企画、設定、人物、世界観を整える | `novel-planning`、`novel-character-profile` |
| あらすじを作る・改善する、章を追加する、章の入りや締めが似ている | `novel-planning`「あらすじの作成・改善」を読む。一章だけの改善案も全章の入り同士・締め同士で比較。章をまたぐ一続きの出来事は除く。意図しない同型が残り、隣章との区切りで解けるなら、重なる章と、どこで切り何を何章へ移せるかを一言添える。限定依頼は指定作業だけ |
| 章の区切り・前倒し・統合・分割・全体の章構成を相談する、採用した章割りを反映する | `novel-chapter-arrange`（相談は比較まで。既稿は本文と設計を共に承認した場合のみ「既稿の再構成」へ。事件や転の新設が主なら `novel-plot-arrange`） |
| 「プロットを深めたい」「人物の動機から掘り下げて」など望みから行動を考え直す | `novel-motive-deepen`。既知の動機を見せるだけなら因果検査。「深めて」だけなら本文の深化 |
| プロットが平板・先が読めるのでアレンジしたい、展開を変えたい | `novel-plot-arrange`（構造論と流れ破壊の葉を工程正本として読む。黄金律は型を指定されたときだけ。清書では転を足さない） |
| 原資料を作品形式へ展開する | `source-material-intake`、`novel-code-allocate` |
| 古い形式の作品を今の形にして、基本設計のフォーマットに準拠する | `novel-project-readiness`「既存作の現行化」。見本は実効パス（自己完結の作業葉、無ければ標準）。番号重複は先に `novel-code-allocate`。枝が要るなら `novel-revision-branch`。契約の欠けがあれば本文の前に Gate B を入れるか確認（自動では再実施しない） |
| 時期が過ぎた・状況が変わった作品を改訂版として分岐する、比較用に分岐する、元と枝を比べる | `novel-revision-branch`（親は残し兄弟に切る。無印でも `051a_` からでも可。dry-run で範囲を見せて止まる。Gate B は再実施しない。契約が無ければ執筆前に入れるか確認） |
| 既存の章を「再起草」「出来事を保って演出から書き直す」 | `novel-revision-branch`、`novel-project-readiness`、`novel-text-file-output` の再起草（比較用の枝で旧稿を残す） |
| 本編起草前に登場人物の姿・タグを確認する | `character-preview`（Gate A∧B のあと、初稿の前。章の途中作業が先。OFF・既稿は通常の執筆前確認） |
| 小説本文を書き、追記し、清書する | `novel-project-readiness`、`novel-text-file-output`、必要に応じ `novel-refinement-output` |
| 本文を「清書して」「冗長を減らして」と頼まれる | 入口で読む。Friendly の「清書して」は `friendly-entry`（評価ループ）。Native と「清書だけ」「冗長を減らして」は `novel-refinement-output`（引き締め清書。会話の自然化が未実施なら先に通す） |
| 本文の会話を「自然な日本語に」と頼まれる | `novel-refinement-output`（会話の自然化。清書ではない。章項の口語化ではない。全章なら全体の会話の見直し） |
| 本文に「〇〇を足して」と指示される | `novel-refinement-output`（指示加筆。指示を承認とみなし、書いたあとで `novel-story-reflection` で設計へ同期） |
| 本文が「薄い」「量が足りない」「深めて」と頼まれる | `novel-refinement-output`（全体の深化。増やしてから、足した部分を清書）。Friendly の仕上げがあるときは清書は仕上げの引き締めへ（`novel-review-loop`）。METRON ON は goal の外では `publish` のあとターンを分け、仕上げは次の「仕上げて」（`friendly-entry`） |
| 設計の章出来事を「どうしてがわかるように」「動機が見えるように」直す | `novel-planning`（因果検査の単独起動。Gate B は再実施しない）。設計か本文かが取れないときは一言確かめる |
| 設計の章出来事・あらすじの抽象を「誰が何をしたか分かる文に」直す | `novel-planning` の口語化（概念比喩検査と台詞検査。Gate B は再実施しない） |
| 設計の章項の「しない」を括弧に分ける | `novel-planning`（執筆注の括弧分け。Gate B は再実施しない） |
| 章項に人物の考え・推理・伏線の意味を括弧で書き手へ渡す | `novel-planning`（章項の裏の注。`_meta.md` に「裏の注: 使う」がある作品だけ。Gate B は再実施しない） |
| 人物の性格欄を「ほぐして」「圧縮された性格を解釈して」直す | `novel-character-profile` の層分け（気質だけを性格に残し、出来事は設計の章項へ戻す。Gate B は再実施しない） |
| 本文を「わかりやすく」「読みやすく」直す | `novel-refinement-output`（清書として扱い、`world_glossary.md` の規則5・6を読み直す） |
| 章を仕上げる・評価して直す | `novel-review-loop`（Friendly の1章一回り。章番号が無いときの章の決め方は `friendly-entry`。Native の「清書だけ」は `novel-refinement-output`） |
| キャラクター、漫画、挿絵、表紙を扱う | `manga-prompt-ir`、対象の Tag / Illustration / Cover スキル |
| 画像を生成する | `forge-txt2img` と `image-provider`。dry-run 後、ユーザー承認を得る |
| 由来を伏せた独立評価・読み比べ・実装前後の読後感検証 | `novel-blind-comparison`。通常の下読み・読み進み・差分確認は従来どおり |
| 下読み、採点、整合性監査をする | `novel-reader-output` または `novel-evaluation-output`。一貫性監査は設定（design）と本文（text）を分ける |
| 造語・作品固有の用語を照合する | `novel-evaluation-output`（用語照合）と `_how_to.example/world_glossary.md` |
| 読み進み感想を場面ごとに残す | `novel-reader-walk` |
| 計画、査証ログ、日記を更新する | `workspace-audit-log`、必要に応じ `workspace-diary` |
| 製品・IDE・モデルについて質問される | スキルは読まない。公式のドキュメント・発表・changelog を Web で確かめて答える。子エージェントを立てず、`_workingspace/` の計画・実験・ログを答えの材料にしない |

## 優先順位

1. 第0層
2. 対象パスに最も近いルール
3. 選択したスキル
4. このルーターと `concepts.md`
5. `workflow-specification.md`
6. `docs/` と `_how_to.example/`

下位の文書やスキルは第0層を緩和してはならない。
