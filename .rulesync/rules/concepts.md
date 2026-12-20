---
targets: ["*"]
description: "Monogatari Coach の常時適用する最小概念正本"
globs: [".rulesync/**", "tools/**", "docs/**", "_workingspace/**", "rulesync.jsonc", "sync_rules.py", "readme.md"]
---

# 概念正本

## Monogatari Coach のクレド

作者の意図と骨格を守り、演出は書き手に委ねる。測って読み、問題箇所だけ直す。制約には緩和条件を持たせる。

## Python 実行

- `uv run python` で実行する（Windows の素の `python` はストア用スタブになりうる）。初回は `uv sync` → `uv run python howto_init.py`。

## 正本と副本

- ルール・スキルの正本は `.rulesync/rules/` と `.rulesync/skills/`、`AGENTS.md` / `CLAUDE.md` は生成物である。
- 創作技法の雛形は `_how_to.example/`、`_how_to/` はユーザー調整領域である。
- 操作説明は `docs/`、チャットは要約である。
- 小説本文は `novels/<作品>/_novel_text/novel_text*.md`、キャラクタータグは `tag/characters/*.yaml`、漫画ページは `manga/pages/*.yaml`、挿絵ページは `illustrations/pages/*.yaml` を正本とする。
- 正本を更新できる場合、副本だけを直して完了扱いにしない。生成物を変えたいときは先に正本を変え、再生成する。
- 漫画の吹き出しはページ生成時に描き、標準は写植なし。写植のスタイル正本はページ YAML の `manga.lettering`。既定・後載せ・provider は `workflow-specification.md`「漫画ページの吹き出し描画」「漫画写植の作品メタ」。

## 作品フォルダの機械の記録

- 機械の記録（ストーリー反映・執筆接続・METRON・評価の中間）の置き場は `tools/work_paths.py` が組ごとに決める（新しい組は `_work/` の下、以前からある組は元の場所）。手でパスを推測・移動しない。`<METRON 場面>` は `work_paths.py resolve novels/<作品> metron <scene_id>` の出力。`CONFLICT`・`MIGRATING`・`STALE_LOCATION` は手で片付けず報告する。作品の作業の前は `novel_work_migrate.py --advise <edit|evaluate|read>` に従う（古い構成への移行の勧めは編集で一度だけ、`_meta.md` の節は `novel_meta_check.py ensure-section` で足す）。詳細は `workflow-specification.md`「作品フォルダの機械の記録」。

## 完了扱い条件

- ファイル成果物は、正しい正本パスへの書込み後に再読込または対応する検証で確認してから完了と報告する。
- 画像生成は、ユーザー承認後の本番実行と指定保存先での実ファイル確認を満たしてから完了とする。キャラクタータグ一括は、承認前のチャットに dry-run のプレビューと Python コマンドを書く。詳細手順は `workflow-specification.md` を正とする。
- 文字数を報告・記録するときは `tools/novel_char_count.py` の集計値を使う。
- 章別実文字数の一覧を置くときは `_meta.md` I.1「章別文字数」を正本とする。数値は `novel_char_count.py`。設計書の想定尺は目標であり在庫ではない。表には合計行の下へ原稿用紙換算の注記行（`- 原稿用紙換算（400字詰め簡易）: XX.X枚`）を標準で置き、`novel_meta_char_table.py render` の出力をそのまま写す。注記の無い既存作品は一括変更せず、その作品の表を次に更新するときに足す。
- 小説本文の初稿・場面追記は、対象ファイルに対する `tools/novel_punctuation_metrics.py --gate` が成功してから完了とする。METRON OFF の演出上の限定例外は `workflow-specification.md`「小説本文の句読点ゲート」に従い、判定 fail と例外適用を併記する。`writing_bridge` の `publish --dry-run` が句読点 fail なら正本を書かない。本番 `publish` 後は `report.json` の句読点記録を正とし、失敗でも本文は戻さない。未達なら完了報告しない。
- 小説本文の執筆・清書完了は、対象章を一意に解決したうえで `design_specification.md` の確定出来事を突き合わせ、`_meta.md` に `更新` / `差分なし` / `未完了` の証跡を残してから報告する。解決不能と書込失敗は完了としない。手順はスキル `novel-story-reflection`。
- METRON / CHRONOS ON の本文を保存したときは、完了報告に **`計測済み` / `未計測`** を必ず明記する。執筆接続の run 証跡（`_work/writing/` など）が無い本文は未計測とし、未計測の章から後続章へ進まない。初稿・場面追記では未計測の保存と完了は両立しない。
- ユーザーが第X章だけを指定したときは1章で停止する。第X〜Y章の明示範囲または複数章の列挙は各章を1章ずつ直列に完了させ、指定終端で停止する。失敗・stale・escalated・ユーザー停止では後続章へ進まない。
- ファイルを変えた作業事実は `_workingspace/log/YYYYMM.md` へ追記し、次回以降も使う判断理由は `_workingspace/diary/YYYYMM.md` へ追記する。作品の config.md が `AUDIT_LOG | OFF` なら、明示時を除き査証ログを追記しない。
- 新規の漫画ページ `manga/pages/*.yaml` は `schema_version: "1.1"` で作り、`layout_geometry`（コマ数と一致する矩形）と `render_instruction.text_mode`（`generate` / `letter_later` / `none`）を省略しない。欠けていれば作成完了としない。既存 1.0 は読み取り互換。1.1 への移行は `workflow-specification.md` の Manga Tag Mode の手順。
- 読み進み（Reader Walk）は採点せず、既読範囲の感想を `_reader/walk/<session_id>/journal.md` へ追記し、同じセッションの `state.md` を更新してから完了とする。未読を先読みしない。定量化と旧形式は `workflow-specification.md` の評価の保存先の項。

## Consistency Audit

- モードは一つ、スコープは `design`（設定3点どうし）と `text`（本文と設定・章横断）の二つ。点数は付けず、足切りを前提にしない。
- `design` は企画 Gate B の B4.5 で必ず実行する。Gate B の外では、Editor Score と `text` 監査の開始時に `tools/novel_audit_freshness.py check` が未監査を返したときだけ、評価の前に自動で1回実行して評価へ戻る。`text` は自動実行しない。
- 本文が無い作品の B4.5 を除き、監査の指摘で資料や本文を直さない。要確認は常に直さずユーザーへ返す。
- 保存は `_reader/consistency_<scope>_YYYYMMDD_HHMM.md`。`tools/novel_consistency_audit_lint.py` が終了コード 0（冒頭の件数と指摘表が一致）を返し、`_meta.md` 評価履歴へ `Consistency Audit (design|text)` 行を追記してから完了とする。完了印は「監査済み」とし、「検査済み」「計測済み」を使わない。執筆完了・publish の条件にしない。詳細は `workflow-specification.md`「Consistency Audit Mode」とスキル `novel-evaluation-output`。

## 設計層と提示層

- 利用者が読んで否定する出力（チャットで出す物語案・あらすじ・候補案・選択肢、`proposal.md` のログライン・あらすじ・キャラクター紹介の欄、本文）を**提示層**、型名・ジャンル葉の名前・ID・決定表・理論名・構造の説明を**設計層**とする。設計層は `_meta.md`・`design_specification.md`・評価や監査のファイルに置く。
- `design_specification.md` の章構成は設計層の置き場だが、各番号の本文は提示層と同じ「誰が何をした」文で書く。しない側と `（裏: …）` の括弧は本文に起こさず守る。なぜ動いたかを同じ項か直前の項で指せるようにする。型名・深度は見出しに置く。
- 提示層に設計層の語彙を書かない。型名・IDに加え、葉のあだ名・手順の短縮（カタログ短縮）も含む。`character.md` / `world.md` の欄名は設計層、欄の右の説明文は提示層と同じ口語にする。性格には気質だけを書き、章の出来事は設計の章項へ戻し、本文で欄の句を写さない。設計の決定は、提示層では具体的な人物・出来事・選択として書く。型名を伏せただけの抽象（「立場の逆転を軸にした成長の物語」）、作品の意図を外から説明する文（「本作は〜を描く」）、設計上の位置の実況（「ここで第一の転換点」）、選択の保留（「〜か、あるいは〜」）、決まりの概念まとめ（「枠に戻る」）は翻訳とみなさない。
- 設計層は利用者が求めたときだけ、提示層とは別の枠で見せる。作業報告（Gate B 完了報告など）は提示層ではないが、設計の情報は案・あらすじと別の節に分ける。利用者の否定は話の言葉のまま受け、内部で設計の決定に対応づける。
- Gate B の外で提示層の文を後から足した・直したとき（設定改稿・層分け・プロットのアレンジの反映・ストーリー反映）は、その作業で書いた文だけに B4 の口語化の検査を通してから完了とする。全欄は再走査せず、利用者が文言を指定した文は書き換えない。止まり方は作業ごとのスキル手順に従う。
- 評価系は対象外。書き方は `_how_to.example/synopsis_presentation.md`、手順は `novel-planning` / `novel-chat-mode`。

## 読者の期待

新規の Gate B で作者に確認する。期待内容は `proposal.md` の提示層、回収計画は `design_specification.md` の章構成直前、進捗と実際の未回収は `_meta.md` に置く。既存作は任意。手順は `novel-planning` B3。

## 見せ方軸

- 見せ方軸は、人物と筋を変えずに、内心をどこまで語るか、価値を誰に判定させるか、作品の構えなどで作風を決める作品の約束である。作品の正本は `_meta.md` の「見せ方軸」節で、採用時点の実効方針を口語で持つ（葉の改訂では書き換えない）。新規企画では必ず記録する（「指定なし」でよい）。軸の ID・プリセット名は設計層の語で、提示層・`config.md` の執筆方針には書かない。
- 優先は「設定と筋 ＞ 見せ方軸 ＞ 表現ミックス ＞ `writer_profile.md` ＞ `novelcore.md` の文体節」。筋・設定に触れる軸は設計と食い違えば当てはめず記録する。体裁規則は変えない。清書では既にある事実の表現だけを寄せ、反応・台詞・情報を足す変更は加筆・改稿の候補として返す。軸・区分・書き方は `_how_to.example/showing_axes.md`、手順はスキル `novel-planning`。

## 表現ミックス

- 文種の相対重み。正本は `_meta.md` の「表現ミックス」節。新規作品は ON（OFF は明示時だけ）、節なしは OFF。INTERIORITY 低なら内面を増やさない。新規 beats へ写し、完了ゲートにしない。

## 文章の伸縮（清書・規定量調整）

- 清書と規定量調整は、物語で起きたこと（出来事・所持品・情報の授受・関係・心境の変化・過去・因果）を追加・変更・削除しない。足すのは加筆工程、削るのは改稿工程で、どちらもユーザー承認を要する（足す中身をユーザーが指示したときは、その指示を承認とみなす）。goal の子エピソードは下の例外。
- 本文の直しは引き締め清書・指示加筆・全体の深化の三つ。会話の自然化は清書の前（授受は変えない）。分量は清書の段で判定し、起草と修復では床未満でも必須が無ければ保存して「清書待ち」と記録する。下回った分を言い換えで埋め戻さない。欠如の言い換えは Deepen に数えない。
- 三つの直しの範囲、判定の数値（正は `tools/metron/length.py`）、表現ミックスの使い方、反映の経路、設計密度は `workflow-specification.md`「文章の伸縮（清書・規定量調整）の詳細」を正とする。技法は `_how_to.example/length_ops.md`。

## 低品質文（スロップ）の回避

- 日本語の文章（本文・あらすじ・物語案・章題・見出し・ログライン・キャッチコピー・作業報告）を書くときは常に、字義どおり読むと崩れる文（意味破綻）、省きすぎて意味が定まらない言い切り（過剰圧縮）、AI が多用する定型句の重なりを書かない。系列・文例・直し方は `_how_to.example/slop_patterns.md`。`rewrite.md` と同じ工程正本で、selected に無くても起草・清書・提示層を出す前に読む。
- 比喩・五感・物を主語にした描写を足した文ほど崩れやすい。出す前に一文ずつ比喩を外して読み、主語と動詞、感覚と器官、時間幅、修飾先を確かめる。直しで出来事を足さない。
- 定型句と記号の候補は `novel_text_rewrite_lint.py --profile slop`（`full` にも含む）。info であり、完了の条件にはしない。

## 作品固有の用語

- 作品固有の名前・概念の正本は `world.md` の `## 用語`。本文・あらすじ・設計書は正式名称か許容表記で書き、避ける表記を使わない。書式・判定は `_how_to.example/world_glossary.md`（工程正本。`world.md` を作る・用語を足す・新しい名前や仕組みを書きたくなる・用語照合のときに読む）。物を名指す欄名（設計層の例外）と契約した技法資料の名前も同じく揃え、一字・別名に崩さない（同葉の規則1）。
- 独自の語は否定しないが、説明なしに語りださない。本文・あらすじ・ログラインで初めて出すときは、その文か同じ場面の近くで読者が意味を取れるようにする（用語集の定義の範囲の言い換え。事実は足さない。定義文をそのまま写さず、視点人物がその場で見聞き・推測できる形で示す。視点人物が知りえない意味は地の文で言い切らず、聞き取った音・推測・謎として出す）。登録は読者に見えないので、登録だけでは足りない。ログラインの独自の語は一つまで。一字の漢語（口・白・端・打 など）と動詞から作った名詞（届き など）を、一般の意味とずれる作中の物事の名詞に縮めて使わない。独自の語として判定し、普通の語に置き換える。置き換えは元の意味をそのまま開き、原因・条件・程度・対象を別の語に替えない（例は `world_glossary.md` 規則6）。清書と、「わかりやすく」「読みやすく」と頼まれた手直しでは、この2点（初出の説明・一字の語）を必ず読み直す。
- 用語集の定義に手順・条件がある語（技術・制度・現象）は、本文・設計でもその手順・条件どおりに描き、台詞で条件と食い違うことを言わせない。描き方を変えたいときは、本文より先に定義を直す案を出す。
- 新しい名前、または名前のない新しい仕組み・規則・由来が必要になったら、本文に出す前に `## 用語（承認待ち）` へ登録案を書く。登録案の無い造語と設定に無い説明は書かない。正式な表へ移すのは作者の承認後。清書では新しい名前や設定を足さない。
- 既存の作品は一斉に新しい書式へ移さない。用語集が無い作品は新しい名前が要った時点で新しい書式の承認待ちの表を作り、旧形式の作品は語を足すときに移行を一度だけ提案する。造語の多い作品を造語を作りやすいモデルで書いた場合は、続きの執筆・清書の前に用語照合を一言勧める（`_how_to.example/world_glossary.md` §2「既存の作品への適用」）。
- 発明は一律に消さない。用語照合は「抑える／拾い上げる／保留」に振り分け、拾い上げは登録案として作者へ返す。自動で登録も削除もしない。機械の照合（`tools/novel_glossary.py`）の0件を未定義概念なしと報告しない。手順はスキル `novel-evaluation-output`、完了印は「用語照合済み」。

## METRON V1 修復不変条件

- Deepen は出来事・結末・視点を変えず、新しい出来事・選択・事実を足さない。`TooShort` は記録する指摘で自動修復せず、末尾再生成の根拠にしない。判定・候補の棄却・試行回数・結合校正・`FINAL.md` は `workflow-specification.md`「METRON V1 修復不変条件の詳細」を正とする。

## CHRONOS（休止中）

- 再設計予定で、新しい作品は既定 OFF。ON の作品での不変条件（決定的コードで検査、原稿を書き換えない、状態を捏造しない、執筆完了ゲートにしない）は `workflow-specification.md`「CHRONOS P0 不変条件の詳細」を正とする。

## 作品単位の METRON / CHRONOS / AUDIT_LOG フラグ

- 正本は config.md の「## 基本情報」表。CHRONOS は休止中で、ON は METRON も ON のときだけ（CHRONOS だけ ON は設定エラー）。行なしは METRON / CHRONOS が OFF、AUDIT_LOG が ON。未知値・重複・読込失敗は設定エラー。
- 新規作品は METRON 既定 ON（OFF は明示時だけ。返答なしは「未応答・既定 ON」）、CHRONOS 既定 OFF。既存作品の値は変えない。行なしの既存作品は従来どおり OFF。OFF で下書き → ON で洗練は、明示 OFF した作品の経路として残す。
- フラグは自動ワークフローの起動判定にだけ使い、明示された CLI は拒否しない。ON の検査結果は本文保存の完了と分け、既にある本文の完了を取り消さない。ON は当該作品の writing_bridge 場面作業を承認済みと扱う（課金生成・イベント上書き・画像は対象外）。詳細は `workflow-specification.md`「作品単位の METRON / CHRONOS / AUDIT_LOG フラグの詳細」。

## 章末ステータス（CHAPTER_STATUS）

- config.md の `CHAPTER_STATUS` は `OFF` / `SYNOPSIS`（行なし・新規の既定）/ `TEXT`。章末にゲーム的なステータスを出す場所を決める。`SYNOPSIS` は設計・あらすじの章末だけ、`TEXT` は本文の章末にも印（`<!-- status:begin -->`〜`end`）で囲んだブロックを一章に一つ置く。
- 本文の地の文・台詞に数値のステータスを書かない。例外は `TEXT` の章末ブロックと、作品の `status_display.md` で定義した本文内の通知だけ（`CHAPTER_STATUS` の値によらない）。清書は定義どおりの通知を消さない。
- 章末ブロックと独立した通知の行は字数・句読点の測定に数えない。保存・追記・清書でブロックを消さず、ブロックは明示したときだけ置き換える（METRON ON は `status_block` の run）。詳細は `workflow-specification.md`「章末ステータスの表示（CHAPTER_STATUS）」。

## 執筆接続（writing_bridge）

- ON で対象場面にハッシュ一致の active run があるときは writing_bridge が検査責任を持ち、同じ版へ `metron_cli.py analyze` / `chronos_cli.py check` を重ねない。
- 正本反映は `permissions.publish` がある run の `publish` だけ。手編集で `_novel_text` を置換しない。`FINAL.md` だけでは完了にしない。
- ON の新規場面は、ハッシュ一致の active run が無ければ `prepare` から始める。進めないターンは `_novel_text` を増やさず「未計測／要対応」で止める。
- セッション開始ゲート: ON の作品で本文を書く前に `novel_project_check <作品> --check-inspection-layers` を実行し、未計測章があれば新規章を起草せず後追い計測を先に済ませる。
- 清書は自動計測しない。ON で清書した章は計測が古い（未計測）が清書は完了。次章の前に後追い計測で戻す。詳細は `workflow-specification.md`「執筆接続（writing_bridge）の詳細」。

## Plan Mode の完了

- **企画完了 = Gate A ∧ Gate B**。`novel_project_check` の OK（骨格）だけでは完了としない。
- 既存作品の企画開始・再開は、洗練または Gate B 再実施を明示されない限り Gate A までで止め、「Gate A 完了・Gate B 未完了」と報告する。これは企画完了ではない。
- Gate A は必須ファイル・scaffold・character lint・project check。Gate B は作品タイプに応じた知識読込・設計の厚さ・洗練・設定監査（B4.5）・`_meta.md` への実施記録。B4.5 は本文が無い作品では矛盾0件を Gate B 完了の条件とし、本文がある作品では資料を直さず指摘をユーザーへ返す。
- Gate B の創作技法契約は、索引で選んだ **葉ファイルの selected** だけを `_meta.md` に残す。索引は選定補助であり再読対象ではない。新しい how_to は、明示の Gate B 再実施があるまで既存作品の selected に入らない（例外: 作者が見せ方の指定を求めたときは、Gate B を再実施せず `showing_axes.md` の1行と `_meta.md` の「見せ方軸」節だけを足す限定更新をしてよい）。標準カタログへ葉を足すときは索引（または該当 README / 冒頭注記）と発動条件を書き、既存 selected は触らない。作業用索引があるときはそれが選定入口であり、標準だけの新葉は作業用へ追随するまで選定対象外（標準索引は発見用に併読する）。`pack_id` は任意の短縮であり、既存契約へ自動では付けない。
- 評価の既定は契約外。`reader.md` 等の工程正本は selected に無くても読む。ユーザーが契約に照らすと明示したときだけ selected（パック展開後）を再読する。
- **`working_path` に書いたパスは必ず自己完結ファイル**である。調整メモは `working_path` に書かない。実効パスは契約に working があればそれ、無ければ standard。合成しない。
- **ジャンルは作品プロファイルと別の分類軸である。** ジャンル軸が `genre/` の葉に該当する作品では、その葉を必須候補として selected にする（見送るなら理由付きで not_applicable）。`genre/*` をグループごと not_applicable にできるのは、ジャンル軸が「なし」のときだけ。
- **`not_applicable` はカタログ全未選択ではない。** プロファイル・ジャンル上の必須候補の見送りと、経路・プロファイル・ジャンルから外れるグループだけを理由付きで書く。
- `required_missing` は `_meta.md` の status ではない。selected の実在チェックから導く検査結果である。
- 手順の正本はスキル **`novel-planning`**。横断の厚さ・命名は `workflow-specification.md` の関連仕様を参照する。
- 旧形式の現行化は番号・枝・書式を混ぜない。手順は `novel-project-readiness`。

## goal モード

- goal でも承認ゲートと第0層は緩和しない。事前承認は goal 文に明記した項目だけ。例外は起草後の子エピソードだけ。条件は `novel-goal-mode`。

## 入口

- 既定は Friendly。Native は名前どおり。明示は推定より優先。手順は `friendly-entry`。

## 評価した版と今の本文

- 評価後に本文が変わったら、その評価は変更前の稿。手順は `novel-review-loop`。

## ルールとドキュメント

- ルール・スキルは `.rulesync/` を主編集先とし、`rule-authoring.md` に従う。
- 操作説明は `docs/` に置き、`docs-writing.md` に従う。
- `tools/` は正規ツール、`tools_temp/` は短命の試行コード、中間物は `_workingspace/tmp/runs/` に置く。
- `_how_to/` の恒久的なルール化・雛形更新は、ユーザーの明示依頼と `_how_to.example/` 側の検討を要する。

## 詳細仕様の参照先

| 作業 | 正本 |
| --- | --- |
| 作品・画像・出版 | 該当スキルと [詳細仕様](workflow-specification.md) |
| Reader / Editor Score / Consistency Audit / Reader Walk | `novel-reader-output` / `novel-evaluation-output` / `novel-reader-walk` |
| METRON / CHRONOS / AUDIT_LOG | `workflow-specification.md` と `docs/architecture/` |
| 執筆接続 | `writing_bridge` と `docs/architecture/writing-bridge.md` |
| Rulesync | `docs/rulesync.md` と `rule-authoring.md` |
