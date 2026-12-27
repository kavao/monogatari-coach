---
targets: ["cursor", "claudecode", "agentsmd"]
description: "作品・画像・出版ワークフローの詳細仕様（必要な作業で参照）"
globs: ["novels/**", "_how_to/**", "_how_to.example/**"]
---

# Monogatari Coach ワークフロー詳細仕様

> このファイルは長いモード別仕様であり、常時規則ではない。作業の入口は root ルーターと該当スキルを優先し、必要なときにこの詳細仕様を参照する。

このファイルは、複数のルール・スキル・docs にまたがる概念の短い正本を置く。
長い例、コマンド、provider 別の詳細、トラブルシュートは `docs/` へ置く。

## METRON V1 導入手順

METRON の V1 自動修復を使うときは、次の順序を守る。

1. `SceneContract`、`BeatPlan`、本文アンカーと `<METRON 場面>/` の対応を確認する。
2. `config/metron_models.yaml` の対象モデルが `calibrated: true` で、`span_ratios` と `budget_ratios` を分離した承認済み閾値を持つことを確認する。未承認の設定で V1 判定へ進まない。
3. マーカー付き draft を `analyze` し、`metrics` / `spans` / `regression` を保存してから `classify` する。`GenerationTruncated` は自動修復しない。`TooShort` は分量バー（シーン `chars_floor`、Beat `chars_hint`）の未達を記録する指摘で、起草と修復の段では自動修復しない。直すのは明示の Deepen と全体の深化だけ（本書「文章の伸縮（清書・規定量調整）の詳細」）。
4. provider を接続する場合は、ユーザー承認済みのコールバックだけを `repair_scene()` へ注入する。METRON が認証情報を読み込んだり、承認なしに外部送信したりしない。
5. `BeatMissing` は単独再生成、計画下限未達の `BeatThin` は Expand / Deepen（保存は止めない）、`EndingRush` は末尾 Beat の単独再生成とする（修復の途中で床に届いたら末尾は作り直さず `ENDING_RUSH_ADVISORY` として報告する。明示指定は除く）。校正典型値だけの `BeatThin` は自動修復しない。EndingRush の末尾へ先に Expand を適用しない。`TooShort` を末尾再生成の根拠にしない。指示目標は床以上に出す。
6. 修復後は Beat マーカーを保持した連結校正を1回だけ行い、校正後の正規化本文を再計測する。元文残存率未達、校正による短縮、マーカー破損、Beat 順の入れ替え、同一本文の Deepen、新規文の同義反復は適用せず著者提示へ戻す。明示の Deepen では、場面の床に届くまで複数 Beat を Deepen する。
7. 採用稿を `FINAL.md` へ保存するときは Beat / fact マーカーを除去し、既存の `FINAL.md` を上書きしない。`FINAL.md` だけでは本文完了にしない。本文正本へ反映する場合、writing_bridge 経路は `publish`、従来経路は本文出力スキルの完了条件を満たす。

## CHRONOS P0 検査手順

CHRONOS の順序検査を使うときは、次を守る。

1. 作品フォルダに `chronos/` を置く（`python tools/chronos_cli.py init <作品>`）。既存の `chronos/` は上書きしない。
2. イベントは章単位 YAML に複数件収容する。必須は `id` と `title` のみ。日付は省略してよい。
3. `python tools/chronos_cli.py check <作品>` は循環制約を CHR001 として報告する。LLM / provider を呼ばず、原稿も読まない。
4. 検査の副作用で `world.md` や `_novel_text` を書き換えない。挿絵・タグ YAML も書き換えない。
5. 執筆完了ゲートにはしない。P1 の STN・キャッシュ・watch、P2 の知識レイヤは未実装である。METRON の `chronos_span` は参考の両端だけとし、執筆接続は `writing_bridge_cli.py` が `links` で明示する。
6. 人物状態を使う作品だけ `chronos.config.yaml` の `character_state.dimensions` を宣言する。次元名と値は作品が付ける。`init` 雛形は次元なしのままにする。
7. 状態ありの check は CHR010（非法遷移）・CHR011（所在観測）・CHR013（未確定順序）を報告する。CHR012（挿絵 variant）は `rules.CHR012` と `illustration_bind` が揃ったときだけ走る。循環や CHR013 ではその人物の状態を捏造しない。

`extract_gate` がある作品では、CLI 外で用意した候補文書を `chronos extract` で検証し、出典 span / digest を付けて `.cache/extract/` に保存できる。extract は provider を呼ばず、候補を `events/` に書かない。`approve` が通ったときだけ、場面の章番号から決めたイベント章ファイルへ保存する。承認済みイベントの更新案は `list` で識別し、`diff` の確認後に `approve --confirm-update` で再承認する。却下しても元イベントの承認状態は維持する。ロック欄は作者が `approve --lock` で指定し、承認後の順序グラフで候補が CHR001 循環に参加するときは拒否する。`include` は EventType のリストであり、profile ごとに明示する。`chapter-turn` は `night-step` から型を継承しない。ゲート未設定作品は原稿から抽出せず、従来どおり検査する。抽出・承認は執筆完了条件にしない。

## 作品単位の METRON / CHRONOS / AUDIT_LOG フラグ

作品の config.md の「## 基本情報」表に METRON / CHRONOS / AUDIT_LOG 行を置き、値は大文字の ON / OFF だけにする。METRON / CHRONOS の行なしは OFF。AUDIT_LOG の行なしは ON。未知値・重複・読込失敗は設定エラーとする。CHRONOS は休止中（再設計予定。計画 `_workingspace/plans/20261025_chronos-off-redesign.md`）。認める組み合わせは「両方 ON」「METRON だけ ON」「両方 OFF」で、CHRONOS だけ ON（METRON は OFF）は自動ワークフローでは設定エラーとする（`novel_project_check --check-inspection-layers` が検出）。新規起こしで行を書くときの既定は METRON ON・CHRONOS OFF。METRON は作成時に1回確認し、返答がない場合は **「未応答・既定 ON」** と記録する。METRON の OFF はユーザー明示に限る。CHRONOS は「休止中・既定 OFF」と記録する。既存作品の値は変えない（ON の作品は ON のまま使える）。

**OFF で下書き → ON で洗練**: OFF の作品は従来経路で書き、書き終えた章（または洗練する章）から ON にして後追い計測で洗練する。手順は次のとおり。

1. `_meta.md` の「検査レイヤの予定」に、今の値・ON にする時期・計測対象の開始章を書く。
2. ON にするときは config.md の METRON を ON にし（CHRONOS は休止中なので OFF のままでよい。ON にするなら `chronos/` を `chronos_cli.py init` で用意する）、`_work/metron/`（以前の作品は `_metron/`）を用意して `novel_project_check --check-inspection-layers` を実行する。
3. 下書き期の章を当面計測しないときは、基本情報表に `| METRON_FROM | N |`（N は1以上の章番号）を置く。第N章より前は「計測対象外（下書き期）」として未計測ゲートから外れる。洗練の対象を広げるときは N を下げるか行を消す。値が整数でない・重複するときは設定エラー。
4. 後追い計測: 既稿から章の出来事を変えずに契約・Beat を起こし（指示目標は既稿の分量を基準にする）、執筆接続の作業フォルダ（`_work/writing/`。古い作品は `_writing/`）側にマーカー付きの作業稿を作って `prepare --allow-publish` → `receive` → `inspect` → 必要なら修復 → `publish`（既存の非空本文は heading で当該章を置き換える）。`_novel_text` にマーカーを後付けしない。METRON ON の `receive` は Beat の印の無い稿を受け取らずに止め、本文が同じ印つきの稿（`<METRON 場面>/marked.*.md`・`adopted.*.md`）があればその名前を出す。後追い計測ではまずそれを使い、無ければ `locate-quote` で印を置き直す。印の無い稿が古い run に残っていれば、検査の報告に `BEAT_MARKERS_ABSENT` が出る。`publish` 後はストーリー反映を行う。
5. CHRONOS のイベントは、洗練する章から順に登録する（全章を一度に登録しない）。未登録の章は従来どおり「未確認」で、矛盾にしない。
6. ON → OFF に戻すときは、active な run・修復を `repair-finish` などで閉じてから切り替える。閉じられないときは OFF にせず報告する。

**計測の鮮度**: `novel_project_check --check-inspection-layers` は、章の契約・Beat・run の有無に加え、run の `report.json` の `target_text_sha256` が今の本文（writing_bridge と同じ正規化のハッシュ）と一致するかを見る。一致する run が無い章は「計測が古い」として未計測と同じく扱う（OFF の期間や rewrite.md の清書で書き換えた章）。

フラグは自動ワークフローの起動判定にだけ使う。明示された metron_cli.py / chronos_cli.py / 査証ログ追記は config.md を見ず、OFFでも実行する。ONの検査結果は本文保存と分け、欠落・CLI失敗・CHR001を理由に既にある本文の完了を取り消さない（適用範囲は `concepts.md` のフラグ節）。

ON の新規場面は「執筆接続の起動判定」に従い `prepare` から始める。以下の METRON / CHRONOS 手順は、既稿の欠落表示と後追い計測に使う。METRON: ON では、既稿は契約・Beat・マーカー不足を「未計測／要対応」として残し、後追いは契約・Beat を補ってから `prepare` → `receive` → `inspect` で計測する。マーカーを `_novel_text` に後付けしない。CHRONOS: ON では、無ければ chronos/ を初期化し、既存イベントを check する。`extract_gate` を設定した作品は、provider を呼ばない `chronos extract` で外部作成済み候補文書を検証・照合し、作者承認後にイベントへ反映できる。ゲート未設定作品は従来どおり原稿から抽出しない。当該章のイベント手入力も引き続き使える。対象場面に有効イベントが無いまま writing_bridge を inspect した場合は、`CHRONOS_NO_SCENE_EVENTS` を非ブロッキング警告として report に残し、`chronos_registered: success` とみなさない。ゲート設定時に順序比較できないイベント対がある場合は、`CHRONOS_ORDER_UNCONFIRMED` と辺数を report に記録するが、inspect を失敗させない。AUDIT_LOG: OFF では `_workingspace/log/` への自動追記を行わない。日記は対象外である。ハッシュ一致の active run がある場面では、同じ版の analyze / check を重ねず `writing_bridge` の inspect に任せる。

## 本編起草前の人物プレビュー（CHARACTER_PREVIEW）

計画: `_workingspace/plans/20261221_friendly-character-preview.md`。手順はスキル `character-preview`。

**config の行**: 作品の config.md の「## 基本情報」表に `| CHARACTER_PREVIEW | IMAGE / TAG / OFF |` を置く。IMAGE / TAG のときは `| CHARACTER_PREVIEW_SCOPE | MAIN / ALL |` も置く（省略時 MAIN。OFF で SCOPE 行がある場合は設定エラー）。行なし・新規未応答は OFF（「未応答・既定 OFF」）。未知値・重複・読込失敗は設定エラー。既存作品への一括追記はしない。改訂枝は設定値だけ継承し、`_work/character_preview/` は写さない。既稿がある枝では自動起動しない。

- Gate A ∧ Gate B のあと、初回の本編草稿が無いときだけ。企画だけの依頼では次の作業として案内して止まる。章の途中作業が先。Friendly の未応答 OFF と行なしは `character-preview` の offer で一度案内し、明示 OFF は通常の執筆前確認へ進む。
- MAIN は proposal.md の人物紹介と character.md の役割から候補を挙げ、作者に追加・除外を確認する。ALL は character.md に個別設定のある全員。新しい必須欄は設けない。
- TAG と IMAGE は `000_base`（solo なし、danbooru_tags に人名なし）、必要な 000番台、汎用100番台を揃える。手修正は保ち、競合は差分の採否を待つ。TAG は照合までで完了し画像生成を呼ばない。
- IMAGE は通常衣装の全身立ち絵を一人一枚。`--only-char` と `--variant-id` を一つずつ。V5 精密参照とペア指定は使わない。dry-run の `resolved_model`（本番と同じ別名解決。外部照会なし）が無いときは承認に進まない。
- 実行直前に同一接頭辞のファイルと内容ハッシュを記録する。終了コード 0 かつ今回の出力と特定できる新規・更新が1枚のときだけ成功。既存だけ・複数・中断は要確認（自動再試行しない）。個別失敗（exit 4/5）は次の承認済み人物へ進み、認証・課金・共通設定・原因不明は後続を止める。生成先を自動切替しない。
- 進行は `_work/character_preview/state.json`（NEW_ONLY）。`_meta.md` の次回タスクは案内に使う。TAG の tags_ready、IMAGE の complete、明示 skipped は終了扱い（途中作業に載せない。スキップで設定値は変えない）。記録が無ければ設定から開始し、読込エラーは未着手とみなさない。
- 作者が採用した特徴だけを character.md へ残す。画像に偶然現れた特徴は足さない。確認完了またはスキップのあと「続きを書いて」は通常の執筆前確認へ戻る。

## 章末ステータスの表示（CHAPTER_STATUS）

計画: `_workingspace/plans/20261121_chapter-status-display.md`。

**config の行**: 作品の config.md の「## 基本情報」表に `| CHAPTER_STATUS | OFF / SYNOPSIS / TEXT |` を置く。`TEXT` のときは `| CHAPTER_STATUS_STYLE | <型の ID> |` も置く（型は `notice_log`・`status_window`・`diff`・`experience_log`・`card`。`_how_to.example/status_display.md`）。行なしは `SYNOPSIS`。未知の値・重複・`TEXT` で型なし・`TEXT` 以外で型あり、は設定エラー。新規作品は `SYNOPSIS` と書く（`novel_onboard.py`）。既存作品の行は書き換えない。

| 値 | 設計・あらすじの章末 | 本文の章末 | 本文の地の文・台詞 |
|---|---|---|---|
| `OFF` | 書かない（変化は章出来事の文に溶かす） | 書かない | 数値のステータスを書かない |
| `SYNOPSIS`（既定） | 「状態変化・関係変化」欄を置く。数値を書いてよい | 書かない | 数値のステータスを書かない。変化は身体の実感・行動・人間関係で書く |
| `TEXT` | `SYNOPSIS` と同じ欄（本文のブロックの元） | 印で囲んだブロックを一つ置く | 数値のステータスを書かない |

- 「数値のステータス」は能力値・レベル・好感度などを「N/100」「Lv.N」のように数値で示すもの。作中の道具が測った結果を人物が読み上げる場面は、世界の設定にあれば地の文の描写として扱う。ブロックにも通知にも章番号や作者の目線の言葉を書かない。
- **Gate A での勧め**: ジャンル軸が異世界・迷宮・ゲームに当たる作品では、「本文の章末にも出せる」ことを型の候補2〜3個と一緒に一度だけ示す。義務にはしない。返事がなければ「未応答・既定 SYNOPSIS」と記録する。ほかのジャンルでは尋ねず、作者が求めたときだけ `TEXT` にする。

**作品の正本 `status_display.md`**: 作品フォルダ直下に置く。`TEXT` の作品と本文内の通知を使う作品では必須、`SYNOPSIS` で数値を扱う作品は任意。`uv run python tools/novel_status_display.py init novels/<作品> --style <ID>` で葉のテンプレートを写して作り（既存は上書きしない）、作品向けに書き換える。写したあとは葉の改訂で書き換えない。節は「書式」「項目の定義」「本文内の通知」「台帳」の四つ。`design_specification.md` には型の ID と参照だけを書く。

- **台帳**は各章が終わった時点の値を書き、`novel-story-reflection` が更新する。チャットモードの作品では `_chat/state/*.md` の現在値を写さず、その章に当たるセッションの `[STATE UPDATE]` を章の終わりの位置までたどって決める。たどれない項目は「未確認」と書き、推測で埋めない。

**本文の章末ブロック（`TEXT`）**:

```markdown
<!-- status:begin -->
（status_display.md の「書式」に従う中身）
<!-- status:end -->
```

- 論理上の一章につき一つ。章が完了したとき（全項・全場面がそろったとき）に、その章で項番号がいちばん大きいファイルの末尾へ置く。途中の項だけの段階では置かず、値は台帳にだけ書く。
- 章の完了後に項を足して最後のファイルが変わったら、作者に確かめてからブロックを移す。移動は記録（`work_paths.py` の組 `status_moves`）を書く → 移動先に書く → 移動元から外す → 記録を完了にする、の順で、止まったら記録の段階から再開する。再開では、書く前と段階を進める前に、移動元・移動先の両方に記録と違うブロックが無いことを確かめ、移動元から外す前と完了にする前に移動先に記録どおりのブロックがあることを確かめ直し、完了にする前には移動元にブロックが残っていないことも確かめる。どちらかが崩れていれば書き込まずに止める（作者へ報告する）。記録があり両方のハッシュが同じ重複は「移動中」でエラーにしない。
- 章の完了は `novel_status_display.py check` が推測しない。章完了の手順の最後で `check novels/<作品> --completed-chapter N` を呼び、欠落はその章でだけ判定する。章を渡さない `check` は、記録のない重複をエラー、最後のファイル以外にあるものを WARN にする。どちらの `check` も、ブロックと台帳の値を機械で確かめられる範囲だけ照らし合わせて WARN にする（台帳の項目名がブロックの行に出ているのにその行に台帳の値が無い、差分の行は「→」のあとの新しい値で見る、台帳の項目が「項目の定義」に無い）。項目名がブロックに出ていない値と、経験ログのような数値でない記述の意味の照合は、一貫性監査（text）で読む。
- 本文の編集範囲はブロックの手前まで。追記はブロックの直前に入れ、場面の差し替えはブロックの始まりで切る。ブロック自体は明示したときだけ置き換える。METRON ON の作品では `prepare --request-kind status_block` の run（章の最後の場面の組の下）でだけ書き、Beat の検査は通さない。保存前の全文が計測済みであること、ブロックの外が一字も変わらないこと、初回の保存で正本が prepare の時点のままで作業用の候補が receive で記録した候補と同じであること（古い run が新しい更新を上書きしないため）を満たさなければ保存しない。通常の場面の run は、候補に `status:begin` / `status:end` の印があれば receive と publish で拒む（本文内の通知の `status:line` は通す）。保存後のハッシュは report.json に残るので、章は計測済みのまま。METRON OFF の作品では `novel_status_display.py write`（旧版を退避してから）で書く。
- 字数・METRON の床・清書の増減率・句読点ゲートはブロックを除いて測る（`novel_char_count.py`・`novel_punctuation_metrics.py`）。保存予定全文のハッシュはブロックを含める。lint はブロックの中を検査しない。
- 中身の値は台帳の章の値と一致させる。食い違いは一貫性監査（text）の指摘にする。

**本文内の通知（作品ごとのカスタム項目）**: 本文の途中の通知（神の告知、窓が開く、文字が流れる、鑑定の結果など）は、`status_display.md` の「本文内の通知」節で作者が定義したときだけ書く。`CHAPTER_STATUS` の値によらない。共通の上限や既定の書式は置かない。

- 節で決める項目は、使うか・主体・出方・届く範囲・きっかけ・やりとり・置き方・書式・頻度の方針。決めていない項目があれば、その作品では本文内の通知を書かない。主体や仕掛けの名前は `world.md` の用語（承認待ち）に登録し、人物と話せる主体は `character.md` にも置く。
- 定義どおりの通知は「数値を書かない」の例外。独立した行は `<!-- status:line -->` を行頭に付け、字数・句読点の測定から除く。地の文・台詞に織り込む通知は印を付けず本文として数え、書式で決めた括弧で囲んだ部分は lint の `status_number_in_prose` から外す。括弧の無い織り込みは lint の候補に出るが、作者が残してよい。
- 清書は定義どおりの通知（独立した行も織り込みも）を描写に直さない。定義のない数値だけを描写に直す。一貫性監査（text）は出方・届く範囲・きっかけが定義と食い違わないかを見る。回数は機械で数えない。

**出力**: 紙書籍の組版データ（`tools/book_package/build.py`）は印のコメントを外し、ブロックを `kind: status`、独立した通知の行を `kind: status_line` として渡し、`render.py` が専用の描き方で描く（小さめの字で天から2字下げ、ブロックの前後に細い罫。罫の長さはブロックの文字の高さに合わせ、始まりの罫は最初の列と、終わりの罫は最後の列と同じページに置き、罫だけのページを作らない）。Web 投稿稿は `uv run python tools/novel_web_export.py novels/<作品>` で印を外して `_novel_text_re/` に書き出してから、投稿先ごとの変換（カクヨムのルビなど）を重ねる。

**既存作品の旧形式**: 行なしの作品の本文に、旧形式の章末ブロック（`---` のあとの太字見出しの箇条書き、`（最終ステータス）` の見出しなど）があれば、`novel_project_check` が INFO を出し、`TEXT` / `experience_log` の行を足すか設計へ移すかを勧める。本文は自動で書き換えない。印の付け直しは作者の指示があったときだけ、清書の手順で行う。

## 作品フォルダの機械の記録

計画: `_workingspace/plans/20261024_work-folder-layout.md`。

- 機械が書く記録（ストーリー反映・執筆接続・METRON・評価の中間）は、新しい作品では `_work/` の下に置く（`_work/story_reflection/`・`_work/writing/<scene_id>/`・`_work/metron/<scene_id>/`・`_work/reader/<YYYYMMDD>/`）。以前からある記録は元の置き場（作品直下の `_story_reflection_op.*`・`_writing/`・`_metron/`・`_reader/_work/`）のまま使う。新しい置き場だけの組（`structure`・`status_moves`・`additions`・`character_preview`・`chapter_arrange`）も `_work/` の下に置く。章割りの承認範囲と反映状態は `_work/chapter_arrange/<日時>/mapping.md` に記録する。
- 置き場は組（ストーリー反映の3ファイル、執筆接続の場面、METRON の場面、評価の1日分）ごとに一か所。古い置き場だけにあれば古い置き場、新しい置き場だけにあれば新しい置き場、どちらにも無ければ新しい置き場で始め、両方にあれば `CONFLICT` で止まる。判定は `tools/work_paths.py` に一か所で持ち、各ツールはそれを使う。手でパスを推測したり、ファイルを動かしたりしない。
- `<METRON 場面>` は `uv run python tools/work_paths.py resolve novels/<作品> metron <scene_id>` が返すフォルダ（新しい場面は `_work/metron/<scene_id>/`、以前からある場面は `_metron/<scene_id>/`）。契約・Beat（`contract.yaml`・`beats.yaml`）はこの中に置いたまま、作者が合意する正本として扱う。
- 保存済みの記録の中のパス（`_writing/…`・`_metron/…`）は書き換えない。読むときに参照先の組を解決し、照合では置き場によらない形にそろえて比べる。
- `CONFLICT`（同じ組が両方の置き場にある）・`MIGRATING`（移行中）で止まったら、手で片付けずに作者へ報告する。`STALE_LOCATION`（実行中に置き場が変わった）は同じコマンドを再実行する。
- **作業の前の判定**: 作品に手を入れる・評価する前に `uv run python tools/novel_work_migrate.py novels/<作品> --advise <edit|evaluate|read>` を実行し、その結果に従う。依頼の種類は、続きの執筆・清書・設定の改稿・ストーリー反映が `edit`、用語照合・一貫性監査・下読み・採点が `evaluate`、質問や確認だけが `read`。

  | 依頼の種類 | 古い構成（機械の記録の古い置き場、`_meta.md` の古い形・一部だけの形） | `_meta.md` に書く節が無い |
  |------------|------------------------------------------------------------------------|---------------------------|
  | edit | 作業の前に一度だけ移行を勧める（`novel_work_migrate.py --dry-run` と `novel_meta_check.py migrate --dry-run` の要約を見せる）。承認なら移してから作業、断られたら `--decline` を記録して読み取り互換で続ける | `novel_meta_check.py ensure-section novels/<作品> phase-status` で足して続ける |
  | evaluate | 勧めない | `ensure-section … evaluation-history` で足して評価履歴へ追記する |
  | read | 勧めない | 何も書かない |

  - 移行を断った記録（`_work/migration.json`）がある作品と、進行中の操作（執筆接続の修復・保存、ストーリー反映）がある作品では勧めない。
  - 中断した移行が残っていれば、`read` 以外は作業の前に `novel_work_migrate.py --recover` を実行する。
  - 「止めて手で書き足す」はしない。`_meta.md` の節を足すのは `ensure-section` だけ。用語集の旧形式から新しい書式への移行の提案（`_how_to.example/world_glossary.md` §2）は、この勧めと同じ回にまとめて一度だけ行う。
  - 移すときは、`novel_work_migrate.py`（機械の記録）と `novel_meta_check.py migrate`（`_meta.md`）を、どちらも `--dry-run` で見せてから実行する。

## 改訂枝（作品分岐）

計画: `_workingspace/plans/20261122_novel-compare-branch.md`。手順はスキル `novel-revision-branch`、CLI は `tools/novel_branch.py`（fork / list / diff）。

- **フォルダ名**: `^(?P<code>\d+)(?P<branch>[a-z])?_(?P<title>.+)$`。枝は数字の直後の英小文字1文字（`051a_タイトル`）。`051ab_`・`051A_` は不正（scan の `invalid_branch`）、`051_a_タイトル` は元（題が `a_タイトル`）。解析は `novel_code_allocate.parse_folder_name()` 一か所で持ち、ほかのツールはそれを使う。
- **採番**: `next_code` は数字の最大 + 1 のまま。枝は番号を消費しない。重複は同じ code かつ同じ branch のときだけ。同じ code の元が無い枝は `orphan_branches`。
- **config.md の基本情報表**（枝だけ）: `| branch | a |`・`| parent_ID | 051 または 051a |`・`| branch_reason | revision または compare |`。`novel_ID` は数字のまま。`parent_ID` は直近の親ラベル（無印は数字だけ、枝親は `051a`）。`verify` は、フォルダの枝と `branch` の一致、`parent_ID` の形式と番号の一致、自己参照・循環の禁止、`branch_reason` の値、**直近親フォルダ**の存在を見る（無印の欠落は scan の `orphan_branches` 警告。枝の verify は無印を必須にしない）。無印に `branch` / `parent_ID` 行があればエラー。既存の `| parent_ID | 051 |` はそのまま有効。
- **層と範囲**:

  | 範囲 | 写す層 |
  |------|--------|
  | `skeleton`（骨格） | 作品直下のファイル（圧縮ファイルと出版の lock を除く） |
  | `skeleton_text`（骨格と本文。既定） | 骨格 ＋ `_novel_text/` |
  | `full`（全体） | 上に加え `_source_material/`・`references/`・`tag/` `manga/` `illustrations/` `cover/`（画像の実体を除く）・そのほかのフォルダ |

  - どの範囲でも写さない: `_work/`・`_writing/`・`_metron/`・`_story_reflection_op.*`・`_story_work/`・`_reader/_work/`・`_reader/_sr_staging/`・キャッシュ・lock・隠しファイル。
  - `--include` で明示したときだけ写す: `reader`（`_reader/` の中身）・`backup`（`_novel_text_backup/`）・`images`・`chronos`・`publication`（`book.lock.yaml`・`_publication_output/`）・`archives`。骨格の範囲では `source`・`references` も。
  - `_novel_text/` と `_reader/` は写さないときも空で用意する。METRON ON なら空の `_work/metron/` だけ用意する。
- **書くもの**: 枝の config に上の3行を upsert（METRON / CHRONOS / AUDIT_LOG / CHARACTER_PREVIEW は親の値のまま。人物プレビューの進行記録は `_work/` ごと写さない。既稿がある枝では自動起動しない）。枝と親の `_meta.md` の「1. 執筆フェーズ・ステータス」節の中に `### 改訂枝`（`##` の並びは変えない。古い形の `_meta.md` では末尾の `## 改訂枝`）。親の `_meta.md` は `_novel_text_backup/_meta_vNNN.md` へ退避してから1行足す。複製から親への記録まで、ストーリー反映と同じ排他を持つ。親のストーリー反映が途中なら `TRUNK_BUSY` で作らない。親は無印でも既存の改訂枝でもよい。次の枝文字は同じ番号の空き枠（`a`–`z`）であり家系ではない（親子は `parent_ID`）。無印が複数ある番号から無印を親にするときは `AMBIGUOUS_TRUNK`。同じ枝文字のフォルダが複数あるときは `AMBIGUOUS_PARENT`。無印が重複していても、枝をパスで指定しての fork は止めない。止まったあとはスキル `novel-code-allocate` で一方を採番し直し、`config.md` の表と「資料上の別名」を揃えてから分岐する。改訂枝の作成は Gate B の再実施ではない。枝の `_meta.md` に selected・見せ方軸・表現ミックスが無ければ、本文を書く前に契約を入れるかを作者へ確認する。比較用の枝にだけ入れると元との比較条件が変わる。断ったら §3.5 に見送りを残す（手順は `novel-project-readiness`「既存作の現行化」）。枝の `### 改訂枝` には直近親を書き、親が枝ならその `parent_ID` を1ホップ添える。写す前の進捗の記述が親の時点のものであることと、枝に無い層を書く。複製は `novels/.<枝>.forking` に作ってから名前を替える。
- **差分**（`diff`）: 層 `canon`・`design`・`profile`・`text` ごとに内容差と片方だけのファイル、本文の章別・合計文字数、設計書・人物表の見出し・番号項・欄の数。`_reader/` は件数だけ。
- **第1版に無いもの**: 枝から元への反映（promote）・章単位の取り込み（absorb）・元から枝への追従。仕様の案は計画書 §6。

## 執筆接続の起動判定

通常の執筆依頼（「続きを書いて」「この場面をDeepenして」「当該場面を保存して」）は、対象作品のフラグを読んで経路を一つにする。詳細手順はスキル `novel-text-file-output` / `novel-refinement-output` / `novel-story-reflection`。複数章依頼の章境界は `concepts.md` の「完了扱い条件」と本文スキル（清書は `novel-refinement-output` の参照）に従い、経路の短い不変条件は `concepts.md` の「執筆接続（writing_bridge）」に従う。

- 両方 OFF（METRON OFF）: writing_bridge run を作らない。本文は従来の `_novel_text` 直接更新。明示 CLI は拒否しない。
- CHRONOS だけ ON（METRON は OFF）: 設定エラーとして報告し、本文作業を始めない。
- METRON ON（CHRONOS は ON でも OFF でも）: CHRONOS が OFF なら観測と C1 は skipped（`--from-run` を付けない）。対象場面を確定し、ハッシュ一致の active run が無ければ `prepare`。単一章・複数章・場面追記のどれでも同じで、active run が無いことを理由に従来経路へ落ちない。`prepare` まで進めないターンは `_novel_text` を増やさず「未計測／要対応」で止める。検査は `receive` → `inspect`。同じ版へ `metron_cli.py analyze` / `chronos_cli.py check` を重ねない。
- Deepen / 局所修復: METRON ON かつ校正済みモデル。必須修復が残る、計画下限未達の `BeatThin` など自動修復の対象が残る、または `--intent explicit_deepen` のときだけ `repair-begin` → `repair-next` → 候補作成 → `repair-submit`。必須も自動修復の対象も無い `auto` は、床に届かなくても `REPAIR_NOT_NEEDED`。`--scope beats` は指定 Beat だけを Deepen する（`BeatMissing` は範囲外でも必須）。発行不能な必須、および適格候補ゼロの `escalated` は `repair-next` のあと `author_stop` で証跡を付けられる。pending job JSON 欠落は `STALE_EVIDENCE`。pending の破棄は `repair-finish`。この間は正本を触らない。修復が active のあいだ C1 未記録は報告して続け、完了後は未記録で止める。速度運用の詳細は `_workingspace/plans/20260912_metron-ops-speed.md`。
- 正本反映: `--allow-publish` の run だけ `publish --dry-run` のあと `publish`。起草用 run へ後付けしない。ON の場面作業では追加の保存依頼を待たず、修復が terminal になったあと保存用の新 run へ進める。止めの明示があるときだけ止める。保存用は新 run で receive する。未作成または空の正本は selector なし。既存の非空本文だけ heading / scene アンカー / `append`。`inspect --from-run` は CHRONOS ON かつ起草 run に observations があり本文 hash が一致するときだけ。欠落は UNKNOWN_REF。CHRONOS OFF は `--from-run` を付けず C1 は skipped。CHRONOS ON は初回 inspect の前に observations を書き、C1 成功前に正本を書かない。引用座標の下書きは `locate-quote`。inspect と同じ版検証のあと一意一致だけを出し、重複は推測しない。ずれは `STALE_EVIDENCE`。手編集で置換しない。正本ではマーカー除去後の連続空行を段落1つ分に畳む。完了後は `novel-story-reflection`。`publish --dry-run` の句読点 fail は正本を書かない。dry-run の測定対象は `compose_published()` の保存予定全文。本番の句読点は結合後全文を `report.json` に記録し、失敗でも本文は戻さない。句読点が未達なら完了報告しない。`inspect` の required と advisory は分けて読む。保存案内は必須なしに加え、C1 が success または skipped、repair が active でないときに限る。床に届かなくても保存は止めず、`report.json` の `length_status` を `refine_pending` にして完了報告に「分量は清書待ち」と書く。報告に「自動修復: pending」と保存案内が並ぶときは、先に修復を終えてから保存する。`publish` は CHRONOS の ON/OFF によらず、`publish_state.json` を作る前に C1（CHRONOS ON のとき）と METRON の必須（`BeatMissing`・`GenerationTruncated`・Beat の対応の崩れ）を確かめ、残っていれば書かずに止まる。校正されていないモデルでは対応の崩れと打ち切りだけを確かめる。`TooShort`・`BeatThin` では止めない。
- 清書: `novel-refinement-output`。`publish` と重ねない。自動の再計測・イベント更新はしない。ON の作品で清書した章は「計測が古い」になるため、洗練の段階で後追い計測（上の手順4）に載せ直す。三つの直し（引き締め清書・指示加筆・全体の深化）の経路は本書「文章の伸縮（清書・規定量調整）の詳細」。
- 規定量調整（既にある本文を目標字数へ伸縮する。`novel-text-file-output`「規定量調整」）: 清書の直接更新の例外には含めない。両方 OFF は旧版退避のうえ直接更新。両方 ON は場面作業として `prepare --request-kind refine` の run で現行本文を `receive` → `inspect` し、当該場面に CHRONOS イベントがあれば、エージェントが `canon-precheck` の材料を照合して `--by agent` で記録し（矛盾の疑いがあるときだけ著者に相談する）、`repair-begin --intent length --finish-target N`（ユーザーの字数 N は清書後の仕上がり目標。増量は余地 +8% を足した字数を目標にする。`--target-chars` は余地なしの直接指定）。欠落 Beat は調整の中で先に埋める。Deepen は、新しい文が持ち込んだ10字の語句が場面全体で3回目以上になる候補と、他の Beat の文の言い換えを棄却する（意図した反復は `contract.yaml` の `scene.allowed_repeats`）。`repair-next` のジョブごとに候補を作り、増量（`deepen`）と欠落の埋め（`regenerate`）は機械検査で採用する（JOB ごとに承認を求めない）。引き締め（`tighten`）・収束（`condense`）は事実の追加・変更・欠落なしの著者確認を得て `--canon-authorization` を付ける。`completed` のあと、作業稿（Beat マーカー付き）を続けて清書する（`rewrite.md`。床を割らないところで止め（床はルールで厳守）、仕上がり目標との数%（5%以内）の差は合わせ直さず、増量へ戻らない）。そのうえで `repair-summary --refined <清書稿>` で、調整前 → 増量後 → 清書後の字数、清書で消えた文、反復語句の推移を含む主要な変化を1回だけ報告し、返答を `--accept` で記録する。この1回を保存の確認とし、保存用 run には清書稿を渡す。記録は run の `canon_review.json`。章末などを契約に合わせて書き直すときは `--intent contract_fix`（Beat の床で長さを判定、著者確認あり）。`canon-check` で別呼び出しの CANON 検査を記録でき、不合格の候補は著者の確認が無い限り採用しない。合格を著者確認の代わりにするのは、ユーザーが明示して `--check-replaces-author` で始めたときだけ。減量は引き締めのあと、作者が `<METRON 場面>/episodes.yaml` に登録した子エピソードだけを収束（`condense`）で畳む。出来事を削る改稿工程は `strip-check`（参照があれば不可）とユーザー承認のあと `strip-record` で記録し、本文は同じ refine run の経路で反映する。`completed` なら保存用の `--allow-publish` 新 run で採用稿を `receive` → `inspect` → `publish` する。`escalated`（`LENGTH_MAX_PASSES` / `LENGTH_ESCALATE_ADD` / `LENGTH_ESCALATE_REVISE`）は不足・超過の字数と区間を報告して止め、加筆・改稿工程を提案する。手編集で置換しない。完了は上の「正本反映」と同じ条件（`publish` 後の `report.json` と句読点記録、ストーリー反映）。

## 概念の詳細（concepts.md から移設）

`concepts.md` は常時読み込む最小の判断だけを置くため、次の節は要点を `concepts.md` に残し、移設前の全文をここに置く。食い違うときは `concepts.md` の要点を優先し、ここを追随させる。ただし METRON V1 修復不変条件と CHRONOS の不変条件は、2026-10-25 に `concepts.md` を参照だけにしたので、ここが正本である。

### METRON V1 修復不変条件の詳細

- METRON の `BeatMissing` はマーカー／coverage 異常または承認済みの `missing_span_ratio`（文字数比の極端な短さ）、`BeatThin` は別統計の `beat_thin_ratio`（段落・会話の充足率）と構造予算で判定する。両方の閾値を同じ値にしない。`BeatThin` の自動修復は計画の段落下限または会話下限の未達に限る。校正典型値だけの未達は指摘を残し、自動修復しない。
- 分量バーは構造バーと別に置く。シーンは `generation.chars_floor`（既定 4000字）、Beat は `chars_hint` を床とする。未達は `TooShort` として記録し、自動修復しない（Beat の `chars_hint` 未達は常に記録だけ）。直すのは明示の Deepen と全体の深化で、末尾再生成には使わない。場面の床の最終判定は清書のあとに行う（本書「文章の伸縮（清書・規定量調整）の詳細」）。writing_bridge の context は下限（検査）と指示目標（助言）を出す。指示目標未達だけでは `TooShort` にしない。
- Writer / Deepen 指示は床以上の指示目標を出す（既定 1.4 倍。極小床では丸めで床と同じになりうる）。水増しは禁止する。深化の対象は既にある出来事の解像度（動作の分解・感覚・心理・相手の反応・癖）と感情・身体の変化・会話とし、新しい出来事・選択・事実は足さない。すでに書いた内容の言い換えは対象にしない。
- Expand / Deepen は現在の出来事・結末・視点を変更せず、元文残存率が `expand_retention_threshold` 未満の候補、同一本文、文字数が増えていない候補、新規文が既存文または他の新規文と高類似の候補（同義反復）、場面単位で同じ語句を繰り返す候補（新しい文が持ち込んだ語句が場面全体で3回目以上になるもの。意図した反復は `contract.yaml` の `scene.allowed_repeats`）を適用しない。同一 Beat の試行は2回を上限とする。
- 必須修復または適格な追加候補があるときだけ、Beat マーカーを保持した結合校正を最大1回行い、BeatPlan 順を変えた候補は棄却する。校正後は正規化済み本文で再計測し、明示の Deepen でシーン床未達なら適格Beatだけを追加で Deepen する。必須修復も追加候補も無いときは結合校正を出さず、適格が無ければ `__scene_floor__` で止め、同一runへ新しい稿は受けない。既存の `FINAL.md` は上書きせず、採用稿から Beat / fact マーカーを除去して保存する。

### 文章の伸縮（清書・規定量調整）の詳細

- 出来事を変えない範囲は `concepts.md` のとおり。足すのは加筆工程、削るのは改稿工程で、ユーザー承認を要する。ユーザーが足す中身を指示したとき（指示加筆）はその指示を承認とみなし、指示の外は足さない。欠如の言い換え（「〜しなかった」「〜せずに」で字数を埋める文）は解像度に数えず、どの直しでも足さない。
- 本文の直しは三つに分け、頼み方の言葉で決める。「清書して」「冗長を減らして」「すっきり」は引き締め清書、「〇〇を足して」「この場面に〜を入れて」は指示加筆、「薄い」「量が足りない」「深めて」「ディテールを」は全体の深化。取れないときは一言確かめる。一度の依頼の中で減らすと増やすを往復しない（続けて頼まれたら新しい依頼として扱う）。Friendly の「清書して」は入口で評価ループへ振り分ける（`friendly-entry`）。この節の「清書して」は直しの種類としての引き締め清書を指す。
- 会話の自然化は上の三つではない。既にある発話の言い方だけを直す。情報の授受と往復は足さない。各章、引き締め清書の前に通す。「会話を自然な日本語に」はこれであり、章項の口語化（`synopsis_presentation.md` の台詞検査）ではない。基準は `_how_to.example/novelcore.md`「会話」。手順はスキル `novel-refinement-output`。直後の反映は `novel-planning`「台詞の指定」と `novel-story-reflection` に従い、通常の発話は意味を同期し、確定台詞は指定原文と照合する。書き終えたあとの「小説全体の会話を自然な流れに」は、全章の会話を通して章をまたいだ口のぶれ・言い直し・かみ合わなさを直す追加の清書（全体の会話の見直し。往復の追加と情報の変更は案にする。同スキル）。
- 判定の数値の正は `tools/metron/length.py`（許容 `LENGTH_TOLERANCE` 15%、報告 `LENGTH_REPORT_RATIO` 10%、床の緩め `FLOOR_SLACK` 10%。15% は試行の初期値）。章の目標は章全体（全場面・全項の合計。章末ステータスのブロックは数えない）と、床は場面ごとに比べる。章の目標は今回の指定（必須下限または字数・割合）→ 設計の必須字数 → 設計書の章の分量目安の順に取る。範囲なら下限、「N字以上」なら N。目安だけが読めない場合は場面の床で判定できる。必須下限が読めなければ保留とし、読んだ値を完了報告に書く。
- 分量は清書の段で判定する。起草と修復の段では、床に届かなくても必須が無ければ保存し（自動修復の対象が残れば先に修復する）、`report.json` の `length_status` に `refine_pending` を残す。清書のあと、床 × 0.9 を下回ったままの場面は完了にしない。明示の下限は厳守する。規定量調整は15%不足まで許容する。設計の分量目安だけなら15%を超えて短いときに章項を一度照合し、必要な場面が揃えば完了できる。目安だけで深化・提案・章移動はしない。10% を超える不足は完了報告に一行書く。下回った分を言い換えで埋め戻さない。清書のあと、章の合計は `tools/novel_length_judge.py <作品> --chapter N`（`--target` で明示の字数）で測る。場面ごとの床は後追い計測で見る。`--intent length` の清書後の報告は、場面の床 × 0.9 を割れば `REFINED_BELOW_FLOOR`、仕上がり目標に 15% を超えて足りなければ `REFINED_BELOW_FINISH`、10% を超えれば `LENGTH_REPORTED`。これは完了の判定で、案を出す判定とは別。Friendly の評価ループでは、起草の保存のあと床（OFF は必須下限または明示調整の許容下限）への不足が `tools/novel_sub_episode_need.py` の基準に当たる章に、子エピソードの案を採否表の確認待ちとして出す（提案だけ。採るのは承認のあとの加筆工程。手順は `novel-review-loop`「子エピソードの案」）。
- 引き締め清書: 清書の前（削ってよい量を決める）とあと（完了の判定）に、章の合計と場面ごとの両方を測る。削るのは清書前の字数の 10% まで（ユーザー指定があればその割合）で、意図した繰り返しは残す。評価ループの深化の仕上げだけは、削減上限を足した部分の字数の 10% とし、章全体の 10% を足した部分から引かない（`novel-review-loop`「深化の仕上げの引き締め」）。床 × 0.9 と章の目標 × 0.85 の大きい方で削るのをやめ、残りの冗長の候補を報告する。今回の補修・深化で書き手が足した文の取り消しだけは novel-review-loop の差分確認と例外条件を適用する。目安の不足以外に必要がある場合だけ、深化か指示加筆で足せる箇所（Beat ID と引用）を出す。承認後に追加削減する。山場を要約で流している・相手の反応が無い会話など、深める候補に当たる箇所は一文程度まで書き足してよい（量を目的にしない）。表現ミックスが ON の作品では、同じくらい冗長な候補なら帯の低い種類の文から削り、帯の高い種類の文は重複でなければ削らない。
- 指示加筆: 指示の範囲だけを書き、出来事を足すのかディテールを足すのかを最初に報告する。指示が設計と食い違う（後の章の出来事の先取り、人物の設定と合わない）ときだけ書く前に確かめる。足した部分の前後だけを清書する。本文の保存のあと、(1) `novel-story-reflection` で設計書と `_meta.md`、(2) 出来事を足したときは `episodes.yaml` に子エピソード（本文があるので `span` を入れ、`span_pending` は付けない）、(3) METRON の作品で足した出来事が Beat の intent に入らないときは `beats.yaml` の intent と `chars_hint`、(4) CHRONOS ON の作品ではイベントを既存の承認の手順で（指示を承認とみなす）、の順に同期する。全段が終わるまで指示加筆の完了と報告しない（本文の保存の完了とは分けて報告する）。字数の上限は設けない。段ごとの進みは `tools/novel_instructed_addition.py`（`start` → 段ごとに `mark` → `status`）で `_work/additions/` に残し、途中で止まったら本文は戻さず最初の未完了の段から再開する。`episodes` の段は `span` があり `span_pending` が無いことを確かめる。
- 全体の深化: OFF は `novel-review-loop`「OFF の分量記録」に従い、初稿（新規の深化依頼では依頼時の稿）から累計+15%まで。再開で更新しない。以下の目標・開始条件は METRON ON。仕上がり目標はユーザーの字数か割合 → 章の分量目安の順に取る。どちらも無ければ目標を置かず、今の字数の +15% を増量の上限とし、上限に達するか深める候補を使い切ったら止める。目標があるとき、始められるのは「今の字数 × 1.15」が許容帯の下限（仕上がり目標 × 0.85 と床 × 0.9 の大きい方）に届く稿だけで、届かない稿は始めずに指示加筆で足せる位置を報告する（欠落 Beat がある稿は、先に埋めたあとの字数で判定する）。許容帯と床が両立しない設定は受け付けない。作業目標は「仕上がり目標 × 1.08 と今の字数 × 1.15 の小さい方」。複数場面の章では、各場面の床 × 0.9 までの不足を先に配り、残りを床の比で配って場面ごとに調整する。深める箇所は、要約で流した山場・急いだ終盤・相手の反応が無い会話・動機の見えない判断と重い Beat を先にし、山場に配る。`tools/novel_deepen_candidates.py <作品> --chapter N` が候補の目印（要約の語の文・台詞の無い山場・台詞が3つ以上続く所・終盤の急ぎ）を引用つきで出すが、参考にとどめ、深める箇所の決め手にはしない（動機の見えない判断は出さない）。表現ミックスが ON の作品では、どの種類の文で足すかを帯の高い順に選び、帯の低い種類では足さない。中の種類は場面に要るなら足し、相手の反応と人物の迷いを高の種類で置き換えない（対応は `_how_to.example/expression.md`「清書・深化での使い方」）。Deepen の棄却条件に加え、その章の直前の清書で削った文と同じ形の文、Beat の `dialogue_turns` の上限を超える会話、現場音だけの新しい段落、INTERIORITY が低い作品の独白を採らない。出来事は足さない。そのあと足した部分だけを清書する（Friendly の仕上げ3小段へ進むときは、深化の段では加筆だけにし、清書は仕上げの引き締めへ任せる。範囲は `novel-review-loop`「深化の仕上げの引き締め」）。許容帯に入ったら止める（ツールでは `--intent length` が開始条件と作業目標（`DESIGN_DENSITY`・`LENGTH_TARGET_CAPPED`）を、明示の Deepen が +15% の上限（`DEEPEN_GROWTH_CAP`）を守る。表現ミックスが ON なら帯を Deepen のジョブの文脈へ渡す。棄却条件のうち機械で見るのは会話の往復の上限だけで、欠如の実況・直前の清書で削った文・現場音だけの段落は Deepen の文脈で書き手に伝え、INTERIORITY が低い作品の独白とあわせて作業者が確かめる）。
- 増量と欠落 Beat の埋めは機械検査（場面単位の語句反復の棄却を含む）で採用し、JOB ごとに承認を求めない。引き締め・収束・契約修正は著者が事実の欠落・変更の無いことを確かめて採用する（CANON 検査で代えるのは開始時の明示時だけ）。イベント照合はエージェントが行い、矛盾の疑いがあるときだけ尋ねる。著者への確認は保存前の主要な変化の報告1回にまとめる。清書は作業者が旧版と比べて確かめる。
- 反映は、METRON OFF は旧版退避のうえ直接更新。METRON ON は、引き締め清書は今の清書と同じ（自動計測せず後追い計測で戻す）、指示加筆は保存用の新 run の `receive` → `inspect` → `publish`、全体の深化は場面ごとの `refine` run の `repair-begin --intent length`（目標あり）か `--intent explicit_deepen`（目標なし）と `publish`。手順は本書「執筆接続の起動判定」の規定量調整、技法は `_how_to.example/length_ops.md`。
- 執筆の分量は出来事の数で用意する。章の目標字数があれば書く前に設計密度（`tools/design_density.py`）を見て、分量目安に対する密度だけなら設計どおり書く。物語上の必要や必須条件があり少なすぎれば承認を得て設計へ子エピソードを足してから書く。既存の作品は、Gate B の再実施か「密度を直して」の明示が無い限り、判定だけを理由に項を足さない。清書後も床・必須下限・明示調整の許容下限を割り、提案判定が「案を出す」の場合は、子エピソードを足す案（加筆工程、承認制）を出す。Friendly の評価ループでは起草の保存のあとにも出し、清書のあとの案と合わせて章ごとに2回までとする（`novel-review-loop`「子エピソードの案」）。詳細は `length_ops.md` §4.7。

### CHRONOS P0 不変条件の詳細

- 時刻は制約であり、日付は任意である。`after` / `before` だけで検査できる。
- 検査は決定的コード（P0 は CHR001、人物状態は CHR010〜013）で行い、LLM に判定を委ねない。
- `chronos check` は LLM / provider を呼ばず、`_novel_text` を読まず、`world.md` や原稿を書き換えない。`extract_gate` がある作品だけ、provider を呼ばない `extract` CLI が候補文書を検証して出典照合する。ゲート未設定作品は抽出せず、従来の検査を保つ。候補は承認まで `events/` に入れず、承認済み内容の更新は差分提案と作者承認を要する。更新候補の却下は元イベントの承認状態を変えず、ロック欄は作者が承認時に `--lock` で指定する。承認後の順序グラフで候補自身が CHR001 の循環に参加する場合は拒否する。
- 執筆完了ゲートにはしない。フラグ OFF / P0 単体では METRON の本文計測とも自動接続しない。執筆工程への接続は `writing_bridge` が行う。
- Consistency Audit（`text`）は `chronos check` の結果を読んで時系列の節に添付するだけで、ゲートにしない。イベント未登録を矛盾にせず、イベントを書かない。
- 人物状態（P0.5）は、作品が `character_state.dimensions` で `enum` / `bool` / `loc_ref` を宣言したときだけ有効になる。コアはジャンル語を持たない。
- 循環または同一人物の未確定順序では、状態を捏造しない。CHR012 は `rules.CHR012` と bind が揃った作品だけの opt-in である。
- 人物状態の検査は挿絵・タグ YAML を読み取り専用とし、本文や挿絵を書き換えない。執筆完了ゲートにはしない。
- CHRONOS は休止中（再設計予定。計画 `_workingspace/plans/20261025_chronos-off-redesign.md`）。上の不変条件は、CHRONOS が ON の既存作品に当てる。

### 作品単位の METRON / CHRONOS / AUDIT_LOG フラグの詳細

- 人間向け正本は対象作品の config.md にある「## 基本情報」表。METRON と CHRONOS と AUDIT_LOG は ON / OFF 値として読む。
- CHRONOS は休止中。認める組み合わせは「両方 ON」「METRON だけ ON」「両方 OFF」。CHRONOS だけ ON（実効値。行なしは OFF）は、自動ワークフローでは設定エラーとする。
- METRON / CHRONOS は、config.md または対象行がない場合は OFF。AUDIT_LOG は対象行がない場合、および config.md 未作成の場合は ON（従来の追記を維持する）。壊れた既存 config.md は設定エラーとする。
- 新規作品の初回作成では、config.md に METRON / CHRONOS 行を書く。METRON の既定は ON で、作成時に確認し、ユーザーが OFF を明示したときだけ OFF にする（返答がない場合は **「未応答・既定 ON」**）。CHRONOS の既定は OFF（「休止中・既定 OFF」と記録）。行なしの既存作品は従来どおり OFF。既存作品の値は変えない。
- **OFF で下書き → ON で洗練**は、明示 OFF した作品の経路として残す。OFF の期間は従来経路で書き、ON にした章から後追い計測（既稿から契約・Beat を起こし、執筆接続の作業フォルダ（`_work/writing/`。古い作品は `_writing/`）側のマーカー付き作業稿を `prepare --allow-publish` → `receive` → `inspect` → 必要なら修復 → `publish`）で洗練する。`_novel_text` にマーカーを書かない。config.md の基本情報表の `METRON_FROM | N` で、第N章より前を下書き期として未計測ゲートの対象から外せる。いつ ON にするかは `_meta.md` の「検査レイヤの予定」に書く。ON → OFF に戻すときは、active な run・修復を閉じてから切り替える。
- 未知値・重複キー・既存 config.md の読込失敗は設定エラーとし、黙って既定値にしない。
- フラグはエージェントの自動ワークフロー起動判定にだけ使う。ユーザーが明示した metron_cli.py / chronos_cli.py / 査証ログ追記はフラグで拒否しない。
- ON の検査結果は本文保存の完了と分けて報告し、METRON / CHRONOS の欠落や失敗で**既にある本文**の完了を取り消さない。これから書く新規場面には使わず、`prepare` 前に `_novel_text` を増やす根拠にしない。
- ON は当該作品の writing_bridge 場面作業（修復と正本反映）を承認済みと扱う。止めの明示があるときだけ publish しない。課金生成・イベント上書き・画像は対象外。

### 執筆接続（writing_bridge）の詳細

- METRON / CHRONOS が ON で、対象場面にハッシュ一致の active run があるときは `writing_bridge_cli.py` が検査責任を持つ。同じ版へ `metron_cli.py analyze` / `chronos_cli.py check` を重ねない。
- CHRONOS ON の対象場面に有効イベントが無いときは、writing_bridge の `report.json` に `CHRONOS_NO_SCENE_EVENTS` を非ブロッキング警告として残す。ゲート設定時に順序比較できないイベント対があれば、辺数つき `CHRONOS_ORDER_UNCONFIRMED` を非ブロッキング note として残す。イベント未登録を `chronos_registered: success` とみなさない。ゲート未設定作品からは原稿を抽出しない。
- 同一受領候補の inspect は既存の metrics / spans を再利用する。保存用 run は `inspect --from-run` で本文 hash が一致する observations を流用する。`--from-run` は `run-\d{4,}` に限り、observations 欠落は UNKNOWN_REF、不一致は STALE とする。
- 修復が active のあいだ、C1 未記録は report に残すが inspect を失敗にしない。完了後と保存前は従来どおり未記録で止める。CHRONOS ON の初回 inspect の前に observations を書く（現行は未記録で exit 1）。座標下書きは `locate-quote`。inspect と同じ版検証のあと、一意一致だけを出し、重複は推測しない。`publish` は C1 成功前に正本を書かない。
- 正本反映は `permissions.publish` がある run の `publish` だけを使う。ON の場面作業では反映依頼済みとみなし、CLI の `--allow-publish` は技術ゲートとして残す。未作成または空の正本へ `new` するときは selector を付けない。既存の非空本文だけ heading / scene アンカー / `append` を使う。手編集で `_novel_text` を置換しない。`FINAL.md` だけでは完了にしない。
- 清書（rewrite.md）の既定は従来どおり自動計測しない。フラグ OFF と明示 CLI は従来動作を保つ。ON の作品で清書した章は本文ハッシュの照合で「計測が古い」になり、洗練の段階で後追い計測の手順に載せ直して `publish` で戻す。
- `_meta.md` のストーリー反映は CLI の外で `novel-story-reflection` が行う。
- ON の新規場面（既存章への場面追記を含む）は、単一章でも複数章でも、ハッシュ一致の active run が無ければ従来経路へ落ちず、契約と Beat を置いて `prepare` する。`prepare` まで進めないターンは `_novel_text` を増やさず「未計測／要対応」で止める。初稿は指示目標以上を1回で書く。CHRONOS 先行 publish からのリテイクをしない。
- **セッション開始ゲート**: 本文作業のターンで作品フラグが ON のときは、そのターンの本文書込み前に `novel_project_check <作品> --check-inspection-layers` を実行する。`未計測章` 警告（計測後に本文が書き換わった「計測が古い」章を含む。`METRON_FROM` より前の章は対象外）が出ている作品では新規章の起草を始めず、最初の未計測章の後追い計測（契約・Beat 補完 → `prepare` → `receive` → `inspect`）と CHRONOS イベント登録を先に完了する。警告なしの exit 0 は未計測の免除にならない（METRON の保存先（`_work/metron/`・以前の作品の `_metron/`）が空の作品では本文を書かない）。
- 必須修復も自動修復の対象も無ければ、床に届かなくても `repair-begin` しない（`REPAIR_NOT_NEEDED`）。必須修復か自動修復の対象が残れば `auto` でも begin する。明示 Deepen は `--intent explicit_deepen`。`--scope beats` は指定外の助言 Deepen を出さない。発行不能な必須、および適格候補ゼロの `escalated` は `repair-next` のあと `author_stop` で証跡を付けられる。pending job JSON 欠落は `STALE_EVIDENCE`。pending の破棄は `repair-finish`。`--from-run` は CHRONOS ON かつ observations があるときだけ。`inspect` の `status` / `report.md` は required と advisory を分ける。保存案内は必須なしに加え、C1 が success または skipped、repair が active でないときに限る。詳細は `_workingspace/plans/20260912_metron-ops-speed.md`。

## 自己発展型ルールガバナンス

定義:
**正本（Policy-as-Code）**を短い概念として固定し、**指示（Instruction-driven）**で運用を拡張しつつ、**機械検証**と**追記ログ**で「完了」を拘束して、再現可能に発展する運用方式。

## 正本と副本

定義:
正本は、判断・編集・検証の基準になる一次情報である。副本は、人間の確認、既存バッチ連携、入口生成物、表示用に使う派生情報である。

必須:

- 正本を更新できる状態では、副本だけを直接直して完了扱いしない。
- 副本を直した場合は、対応する正本へ反映してから再生成・再エクスポートする。
- どちらが正本か迷う領域では、作業前に既存ルール・スキルの「正本」節を確認する。

代表例:

| 領域 | 正本 | 副本・派生 |
|------|------|------------|
| ルール・スキル | `.rulesync/rules/`, `.rulesync/skills/` | `AGENTS.md`, `CLAUDE.md` |
| 創作技法雛形 | `_how_to.example/` | `_how_to/` のユーザー調整 |
| 操作説明 | `docs/` | チャット上の要約 |
| 小説本文 | `novels/<作品>/_novel_text/novel_text*.md` | チャット上の本文提示 |
| 書評・興味判定 | `novels/<作品>/_reader/*.md` | チャット上の要約 |
| キャラクタータグ | `novels/<作品>/tag/characters/*.yaml` | `tag/<romaji>.md` |
| 漫画ページ | `novels/<作品>/manga/pages/*.yaml` | `manga/manga_XX.md` |
| 挿絵計画 | `novels/<作品>/illustrations/plans/*.md` | `_meta.md` §3.2 章別割当表 |
| 挿絵ページ | `novels/<作品>/illustrations/pages/*.yaml` | `illustrations/illustration_XX.md` |

## タイトル命名ゲート（Plan Mode）

定義:
作品のタイトル命名は「なんとなく決める」ではなく、**候補生成→比較→採用→記録**を行い、再現可能にするための必須ゲートである。Plan Mode では **Gate B** の一部として扱う（企画完了の定義は `concepts.md`「Plan Mode の完了」）。

必須:

- 新規起こし、またはタイトル変更時は、ユーザーが候補数を指定した場合はその件数、指定がない場合は **最低 5 件**を生成し、比較観点（内容想起・ジャンル伝達・固有性/検索性・読後の意味）で採否理由を付けて 1 件採用する。件数指定があるときは候補を追加しない。候補が複数なら候補間を比較し、1 件なら比較観点に沿って適合理由を示す。
- 採用タイトルは `proposal.md` と `config.md` の **作品名**に反映する。
- 不採用候補がある場合は、候補と簡単な却下理由を `config.md` の **「資料上の別名」**へ残す（作品名揺れのメモを兼ねる）。
- 既存作品で命名記録がすでにある場合は再抽選せず、記録の存在を確認して Gate B 記録に残す。

参照:

- 命名技法（雛形・基準）: `_how_to.example/naming.md`
- Plan Mode への組込み（Gate A / Gate B）: `.rulesync/skills/novel-planning/SKILL.md`

## NovelAI 向けタグ分離（パイプ区切り）

定義:
NovelAI での生成において、画風・品質タグ（ベース）とキャラクター固有タグを分離し、一貫性を高めるための形式である。

必須:

- 互換Markdown（`tag/*.md`, `manga_XX.md`）のタグ行では、`ベースタグ | キャラクタータグ` の形式を標準とする。
- `novel_prompt_ir_export_md.py` でエクスポートする際は、原則として `--novelai-pipe-tags` を付与する。
- パイプ `|` の前後はカンマ区切りとし、キャラクター固有の特徴（髪、目、衣装など）を後半に配置する。

参照:

- Markdown 互換層: `.rulesync/skills/novel-tag-md-format/SKILL.md`
- 漫画 IR: `.rulesync/skills/manga-prompt-ir/SKILL.md`
- ルール作成規約: `.rulesync/rules/rule-authoring.md`

## Tag Mode バリアント階層（000番台・100番台）

定義:
キャラクタータグの `prompt_variants` は **000番台（服装・衣装状態）** と **100番台（資料・ポーズ・紹介シート）** に分ける。漫画の `subjects[].variant_id` に使うのは **000番台のみ**（例: `001_normal`）。

必須:

- Tag Mode 完了時は、主要キャラごとに **`000_base`**（固定外見）と **000番台**（作品に必要な衣装状態）を `tag/characters/*.yaml` に書く。
- **`000_base.danbooru_tags` に性別トークン（`1boy` / `1girl` 等）を含める**。ルートの **`character_tags` フィールドは 2026-06 以降廃止**（移行: `tools/novel_prompt_ir_migrate_character_tags.py`）。
- **`000_base.danbooru_tags` には外見・体格・髪・目・肌・種族・固定小物を置く**。人物識別は **`character_id` / `name` / `name_en`（メタ情報）** で行い、**`danbooru_tags` に人名・キャラ名トークンを入れない**（`novel_prompt_ir_validate.py` が WARNING / `--strict-quality` で ERROR）。画像生成の **tag_csv**（`yaml_panel_tags`・挿絵バッチ含む）も人名を後付けせず、一致トークンを機械除外する（NovelAI pipe のキャラセグメント先頭名は別扱い）。
- **`solo` は継承用の `000_base` には載せない**。`000_base` は全バリアントへ合成されるため、`solo` を入れると `combines_with` 付き（複数人・結合資料の `103_*` / `104_*` 等）へも混入する。**`solo` が要るのはソロ資料バリアントのみ**（例: `100_intro` / `102_signature_pose` の `danbooru_tags`、または `000_base` ジョブ単体生成時の一時付与）。生成実行だけ付ける場合は `image_provider_novel_tag_batch.py` の `--prepend-tags solo` と `--variant-id` の組み合わせ可。
- **`000_base` は必須**（`novel_prompt_ir_validate.py` で欠落・空は ERROR）。
- **汎用100番台**（次節「汎用テンプレート」）は Tag Mode の標準成果物とする。
- **カスタム要素**（次節）は作品メタまたはユーザー指示に列挙したときだけ追加する。
- 100番を省略するときは当該バリアントの `description` または作品 `_meta.md` のキャラタグ方針に **省略理由**を残す。
- 100番台は **`combines_with`** で000番台の `variant_id` を指定する。互換 MD 出力は `novel_prompt_ir_export_md.py --novelai-pipe-tags` を用いる。

禁止:

- 000番台のみ作成して Tag Mode 完了扱いにしない（汎用100番を省略するときは理由を明示する）。
- 漫画 `variant_id` に `100_*` を指定しない。
- **`000_base`** および **固定合成経路**（次節「身体的正本」§3.1）へ **露出・性器・裸限定**の Danbooru タグを置かない。
- **`000_base.danbooru_tags` に `solo` を載せる**（継承先の複数人バリアントと矛盾させる）。
- **`prompt_variants[].danbooru_tags`** および **`appearance.distinctive_features` / `manga_rules.consistency_tags`** に **`character_id` / `name` / `name_en` と一致する人名トークン**を置く（`caption` / `translation` は人間向け説明として残してよい）。

参照:

- 身体的正本（3階層）: 本ファイル「Tag Mode 身体的正本（3階層継承）」
- 汎用／カスタムの正本: 本ファイル「Tag Mode 汎用テンプレートとカスタム要素」
- 入口ルール: `.rulesync/rules/overview.md` の条件別ルーティング（Tag / Manga）と本ファイルの当該節
- 型・手順: `.rulesync/skills/manga-prompt-ir/SKILL.md`
- 人間向け操作: `docs/workflow/instruction-driven.md`「G. キャラクター画像タグ」

## Tag Mode 身体的正本（3階層継承）

定義:
露出誘発タグを着衣バリアントから物理的に隔離する **SFW 固定 → 身体的正本（NSFW）→ 状況継承** の標準構造。000番台・100番台の帯分け（前節）に加え、**タグの注入経路**を次の3階層で固定する。

| 階層 | 定義名 | 必須条件 |
|------|--------|----------|
| **Level 1** | **固定外見（SFW）** | `000_base` は髪・目・肌・種族・固定小物など**服の上から不変**の特徴のみ。**露出・性器タグは原則禁止**。 |
| **Level 2** | **身体的正本（NSFW）** | **`006_nude`**（代表 ID）を裸の標準とし、`nude` および性器・秘部の詳細タグを**ここに集約**。NSFW を扱う作品でのみ必須（全年齢作品は省略可。省略理由を `description` または `_meta.md` に残す）。 |
| **Level 3** | **状況バリアント** | 裸を伴う状況は **`combines_with: 006_nude`**（または当該作品の身体的正本 ID）を必須とし、Level 2 を継承する。000番台 ID のまま付けてよい（漫画 `variant_id` 互換）。 |

### 固定合成経路の禁止事項（Level 1 と同格）

`appearance.distinctive_features` および `manga_rules.consistency_tags` は、漫画 batch の**主経路**（`character_ir_tags()`・`subjects[].variant_id` 指定時）では **`000_base` 優先のため合成されない**。一方 **副経路**（variant 未指定、`novel_prompt_ir_embed_snapshots`、`prompt_renderer` 等）では**状況に関係なく注入され得る**。いずれにせよ `000_base` と同様、次を **原則禁止**する。

- 性器・秘部の形状・状態タグ（裸／局部でないと意味が出ない Danbooru トークン）
- `nude` および局部を直接示すタグ

入れてよい例: 大きな手、敏感肌、翅なしなど**着衣時も成立する**特徴。身体的詳細のタグ列正本は **`006_nude` の `danbooru_tags`**（Level 2）。`character.md` に記述があっても、**生成タグとしては Level 2 にのみ**載せる。

必須:

- Tag Mode（NSFW 作品）では **`000_base` → 000番台（着衣）→ `006_nude`（該当時）→ 100番台** の順で `prompt_variants` を組み立てる。
- Level 3 の `combines_with` は、キャラ画像バッチと漫画バッチの両方で解決される（`tools/image_provider_novel_manga_batch.character_ir_tags` は `000_base` 優先＋`combines_with` 解決に揃える）。

禁止:

- 000番台（`001_normal` 等）の `danbooru_tags` に **裸露・性器タグを直接書く**（半脱衣装タグのみの `005_half_dressed` 等は除く）。裸露本体は **`006_nude` 経由**。
- `distinctive_features` / `consistency_tags` に **裸限定タグ**を置き、着衣コマへの漏洩経路を残す。

参照:

- 創作技法: `_how_to.example/tag.md`「身体的正本（3階層）」
- 検証: `tools/novel_prompt_ir_validate.py`（身体的正本ルールの WARNING / `--strict-quality`）

## Tag Mode 汎用テンプレートとカスタム要素

定義:

- **汎用テンプレート**: リポジトリ共通で、作品ジャンルに依存しない **固定の `variant_id` 集合**。本節の表が正本である。`_how_to/` の見出し・ファイル構成に依存しない。
- **カスタム要素**: **当該作品だけ**に必要な `prompt_variants`（特殊衣装、特殊資料ポーズ、ジャンル固有の局部・行為タグなど）。共有ルールでは **ID 名・部位・行為を固定しない**。採用は **作品 `_meta.md` のキャラタグ方針**（次節）またはユーザーの明示指示のみ。

分離の原則:

- エージェントは **汎用テンプレートを先に揃え**、カスタムは **列挙された分だけ**追加する。
- `_how_to/`（ユーザー調整の創作技法）の有無や章立てで、カスタムの要否や ID を推測しない。
- 他作品で使った `variant_id` を、別作品の共有必須としてコピーしない。

### 汎用テンプレート（正本一覧）

| 帯 | 必須 `variant_id`（代表） | 用途 |
|----|---------------------------|------|
| 固定基礎 | `000_base` | 髪・目・肌・種族・固定小物（衣装・姿勢・背景なし） |
| 000番台 | `001_normal` ほか | 衣装状態。漫画 `variant_id` に使う。**作品 `_meta.md` §4（漫画 variant 表）に載る ID はすべて YAML に存在させる** |
| 100番台 | `100_intro`, `101_turnaround`, `102_signature_pose` | 紹介・三面図・決めポーズの資料。`combines_with` 必須（平服資料は多くの作品で `001_normal`） |

000番台の追加は、**§4 の表・`character.md`・プロット**に登場する衣装に合わせる。水着・戦闘服・半脱等は作品ごとに ID を振る。**身体的正本**は多くの NSFW 作品で **`006_nude`**（前節 Level 2）。裸露タグは 000番台の着衣スロットではなく **`006_nude` に集約**する。

### カスタム要素（作品ごと）

| 項目 | 内容 |
|------|------|
| 正本 | 作品 `novels/<作品>/_meta.md` の **キャラタグ方針** 節（フィールド定義は次節） |
| 列挙 | キャラごとに `variant_id`（任意で `combines_with`・短い見出し） |
| 抽象例（IDは作品が命名） | 資料・局部を見せるポーズ（100番）、資料・接触ポーズ（100番）、ケア・治療用衣装（000番） |
| 語彙 | Danbooru 具体タグは **`character.md`** と作品 YAML。共有ルールに部位名・固定IDを書かない |

**テンプレート一式モードでも、カスタムは自動追加しない**（キャラタグ方針に列挙した分のみ）。

## Tag Mode 作品メタ（キャラタグ方針）

定義:
作品 `novels/<作品>/_meta.md` の **「画像・漫画生成設定」** 内に置く、Tag Mode の方針メモ。節番号（例: §6）は `_how_to.example/meta.md` と揃えてよいが、**ルール上の必須フィールドは本節**を正とする（`_how_to` の構造に依存しない）。

| フィールド | 値の例 | 意味 |
|------------|--------|------|
| **バリアント方針** | `標準` / `テンプレート一式` / `最小` | 省略の厳しさ（本ファイル「テンプレート一式」参照） |
| **カスタム要素** | キャラ別の `variant_id` リスト | 汎用外。空ならカスタムなし |
| **除外** | `variant_id` リスト | ユーザーが明示した除外のみ |

エージェントは Tag Mode 開始時に **当該作品の `_meta.md`** を読み、上記フィールドがあればそれに従う。

## Tag Mode テンプレート一式（裁量を抑える）

定義:
本ファイル **「Tag Mode 汎用テンプレート」** に列挙した `variant_id` を、エージェントの独自判断で省略せず YAML に書く Tag Mode の指示モード。カスタム要素は **作品メタに列挙された分のみ**追加する。

トリガー（いずれかで発動）:

- チャット: 「**テンプレート分はすべて作成**」「**標準テンプレート一式**」「**Tag Mode（テンプレート一式）**」「**tag テンプレ完備**」
- 作品 `_meta.md` の **バリアント方針** が **`テンプレート一式`**
- 本ファイル「Tag Mode」節および docs の「テンプレート一式」指示文テンプレ

必須（主要キャラごと）:

1. **汎用テンプレート**（`000_base`、`100_intro` / `101_turnaround` / `102_signature_pose`、`combines_with` 付き）。
2. **000番台**: 作品 `_meta.md` §4（漫画 variant 対応）の **`variant_id` をすべて** `tag/characters/*.yaml` に存在させる。
3. **カスタム要素**: 作品メタの **カスタム要素** に列挙した `variant_id` をすべて作る（テンプレート一式だけでは作らない）。
4. エクスポートは **`novel_prompt_ir_export_md.py --novelai-pipe-tags`**。

禁止（テンプレート一式モード時）:

- エージェントが独断で **汎用100（100〜102）** を省略すること（**除外** に列挙された ID のみ省略可）。
- 共有ルールに **ジャンル固有の固定 `variant_id`** を必須と書くこと。
- テンプレート一式と標準の省略規則が矛盾するときは、**直近のユーザー指示**と **作品 `_meta.md` のキャラタグ方針** を優先し、一言確認する。

参照:

- 汎用／カスタムの定義: 本ファイル「Tag Mode 汎用テンプレートとカスタム要素」「Tag Mode 作品メタ」
- 入口ルール: `.rulesync/rules/overview.md` の条件別ルーティング（Tag / Manga）と本ファイルの当該節

## 漫画IRと互換Markdown

定義:
漫画ページ・キャラクタータグの編集正本は YAML IR であり、`tag/<romaji>.md` と `manga/manga_XX.md` は YAML から出力する人間向け・既存バッチ向けの互換Markdownである。

必須:

- キャラクタータグの正本は `novels/<作品>/tag/characters/<character_id>.yaml` とする。
- 漫画ページの正本は `novels/<作品>/manga/pages/manga_XX_pYY.yaml` とする。
- 互換Markdownを手で直した場合は、対応する YAML IR へ戻してから再エクスポートする。
- Manga Tag Mode の初手として、`manga/manga_XX.md` だけを直接新規作成して唯一の正本にしない。
- 画像生成前の検証は YAML IR を中心に行い、必要に応じて互換Markdownを生成直前の確認先として使う。

役割:

| ファイル | 役割 |
|----------|------|
| `tools/manga_prompt_ir/schemas/*.py` | 型・必須項目の正本 |
| `tag/characters/*.yaml` | キャラクター外見・衣装・固定タグの編集正本 |
| `manga/pages/*.yaml` | ページ・コマ・人物・セリフ・構図の編集正本 |
| `tag/<romaji>.md` | キャラクタータグの可読副本・既存バッチ互換 |
| `manga/manga_XX.md` | 漫画 Step1 / Step2 の可読副本・既存バッチ互換 |

参照:

- Manga Prompt IR: `.rulesync/skills/manga-prompt-ir/SKILL.md`
- Manga Tag 品質ゲート: `.rulesync/skills/manga-tag-quality-gate/SKILL.md`
- 操作説明: `docs/image-generation/manga-prompt-ir.md`, `docs/image-generation/manga-tag-generation.md`

## 漫画互換Markdownの完了条件

定義:
`novels/<作品>/manga/manga_XX.md`（Step1 / Step2 の互換副本）を新規作成・更新したと報告してよいのは、**`tools/novel_prompt_ir_export_md.py` が書き出したファイル**であり、チャットやエージェントの **Write だけで Step1/Step2 全文を組み立てた状態**ではない。

必須:

- YAML IR 正本（`manga/pages/*.yaml`）を更新してからエクスポートする。
- `tools/novel_prompt_ir_validate.py` で検証し、`tools/novel_prompt_ir_export_md.py` でエクスポートする。
- エクスポート直後に `Read` でヘッダ・IR正本・Step1/Step2 の構造を確認してから完了報告する。
- 更新パス（`manga/manga_XX.md`）と IR 正本の YAML パスを添えて完了を伝える。

禁止:

- チャットや Write だけで `manga/manga_XX.md` を新規・全面更新して互換出力完了としない。
- YAML を更新しないまま互換 Markdown だけを直して Manga Tag Mode を完了扱いにしない。
- `novel_prompt_ir_export_md.py` の実行と `Read` による確認の前に「エクスポートした」と述べない。

参照:

- 実行手順（コマンド・フラグ詳細）: `.rulesync/skills/novel-manga-md-output/SKILL.md`
- 操作説明: `docs/image-generation/manga-prompt-ir.md`

## Manga Tag Mode ワークフロー

定義:
Manga Tag Mode は、小説本文とキャラクター正本から漫画ページ YAML IR を作り、検証し、必要に応じて互換Markdownや画像生成へ進める作業である。

必須:

1. 本文正本とキャラクター正本を確認する。
2. 作品 `_meta.md` の §4（TPO → variant 対応表）と §5（漫画タグ層）を区間ごとに合意する（書き方は `_how_to.example/meta.md` を正とする）。
3. `manga/pages/*.yaml` を作成・更新する（§5 常時タグの転記漏れには `tools/novel_manga_apply_tag_defaults.py --apply` を使う）。新規ページの版・`layout_geometry`・`text_mode` は `concepts.md` の完了扱い条件に従う。既存 1.0 のページに 1.1 の欄を足すときは、`tools/novel_manga_ir_migrate.py` で先に移行する。移行は矩形と `text_mode` を書かないので、移行のあとで足す。`panels[].summary` があるコマは **「Manga `summary_en` の翻訳経路」** に従い `summary_en` + `summary_en_source` を揃える。
4. 品質ゲートで確認し、`tools/novel_prompt_ir_validate.py`（本番前は `--strict-quality`）で検証する。
5. 互換 Markdown が必要なときだけ `tools/novel_prompt_ir_export_md.py` で再エクスポートする。
6. 画像生成は「画像生成: dry-run から本番まで」に従う。

禁止:

- 互換 Markdown だけを新規作成・修正して Manga Tag Mode 完了扱いにしない。
- 生成前検証を YAML IR ではなく、互換 Markdown だけで済ませない。
- 新規ページを schema 1.0 の例に倣って作らない。

参照:

- 詳細手順: `.rulesync/skills/manga-prompt-ir/SKILL.md`
- 品質ゲート: `.rulesync/skills/manga-tag-quality-gate/SKILL.md`
- 操作説明: `docs/image-generation/manga-prompt-ir.md`

## Manga `summary_en` の翻訳経路

定義:
漫画ページ IR の `panels[].summary`（日本語・編集用）に対応する英語1文 `panels[].summary_en` の付与方法。`location_en` / `pose_action_en` 等と同様、**エージェントが YAML 保存時に英語行を埋める**のを主経路とする。`summary_en_source` は翻訳時点の `summary` 原文を記録し、鮮度追跡の正本とする。

必須（主経路）:

1. `summary` を書いたコマでは、同ターンで **`summary_en`（英語1文）** と **`summary_en_source`（= そのときの `summary` 原文）** を YAML に書く。
2. `python tools/novel_prompt_ir_validate.py novels/<作品> --strict-quality` で検証し、**exit 0** を `summary_en` 完了の機械判定とする（欠落・CJK・鮮度不一致はエラー）。
3. `summary` のみ直したときは **`summary_en` も更新**するか、validate の鮮度エラーに従って直す。

任意（従経路）:

- `python tools/novel_manga_panel_summary_en.py novels/<作品>` — エージェントなし編集・一括再翻訳・CI 向け。`.env` の `MONOCRI_SUMMARY_EN_*` と Chat API キーが必要。**Manga Tag Mode 完了の前提にはしない**。

省略:

- NovelAI コマ生成で `summary_en` を載せないときは `MONOCRI_MANGA_STEP1_INCLUDE_PANEL_SUMMARY=0` または `--no-include-panel-summary`。`--strict-quality` で `summary_en` を必須にするかは作品運用で決める（省略時は作品 `_meta.md` に理由を残す運用可）。

禁止:

- `OPENAI_API_KEY` 未設定を理由に Manga Tag Mode 全体を止める扱いにしない（翻訳ツール未実行は主経路ではブロッカーではない）。
- エディタでの漫然たる英語入力（`summary_en_source` なし・validate 未確認）で完了扱いにしない。

参照:

- スキル: `.rulesync/skills/manga-prompt-ir/SKILL.md`（`panels[].summary_en` 節）
- 検証実装: `tools/manga_prompt_ir/summary_en.py` の `summary_en_quality_issues`
- 操作説明: `docs/image-generation/manga-prompt-ir.md`（`summary_en` 節）

## 挿絵計画（Illustration Plan Mode）

定義:
挿絵計画は、本文執筆後・YAML IR 作成前に行う **Step 1**。章ごとに 0枚／1枚／複数枚を決め、候補3点・採用・本文アンカー・衣装 variant を計画 MD に記録する。表紙（`illustration_00` 帯）は章挿絵とは**別枠**として管理する。

必須:

- 挿絵計画の正本は `novels/<作品>/illustrations/plans/` 配下の Markdown とする（表紙: `cover_plan.md`、章: `chapter_plan.md`）。
- **`_meta.md` §3.2 章別割当表**が章ごとの枚数・位置の正本。YAML より先に §3.2 を更新する。
- 計画 MD を経由せず YAML だけを作成して Illustration Tag Mode を完了扱いにしない。
- 章が 0枚のとき: YAML を作らない。計画 MD に「0枚＋理由」を書いた状態が Step 1 の完了条件。
- 表紙は §3.2 章別割当表に載せない（§3.1 と `cover_plan.md` で独立管理）。

参照:

- 創作技法雛形: `_how_to.example/illustration_plan.md`
- Illustration Plan スキル: `.rulesync/skills/illustration-plan/SKILL.md`

## 挿絵IR

定義:
挿絵IRは、小説本文から漫画ではない一枚絵・章扉・表紙などを作るための YAML IR である（**Step 2**）。型は漫画ページIRと同じ `MangaPagePrompt` を使い、`meta.intent: illustration` で用途を区別する。**計画 MD（Step 1）で採用が確定した IR だけ**作成する。

必須:

- 挿絵ページの正本は `novels/<作品>/illustrations/pages/illustration_XX_pYY.yaml` とする。
- Illustration Tag Mode 開始前に必ず `_meta.md` §3.2 と `illustrations/plans/chapter_plan.md`（または `cover_plan.md`）を読む。
- `panels[]` は漫画のコマではなく、構図を分解する構成セルとして扱う。単体挿絵は1セル、群像・複合構図は複数セルを許容する（複合構図の判断・生成方針は本ファイルの Illustration Tag Mode）。
- 既定は枠線なし・パネル境界なしの一枚絵とし、枠を使う場合は `manga.panel_layout` または `render_instruction.user_directives.page_notes` に意図を明記する。
- セリフ・効果音などの `text` は原則空にする。画像内文字が必要な場合だけ理由と配置を明記する。
- 画像保存先は `novels/<作品>/illustrations/_assets/illustration_XX/` とする。
- 検証は `tools/novel_prompt_ir_validate.py` で行い、画像生成は dry-run から本番までの手順に従う。

禁止:

- 計画 MD（Step 1）を経由せず YAML だけを新規作成して Illustration Tag Mode を完了扱いにしない。
- 章が 0枚と決まっている場合に YAML を作成しない。

役割:

| ファイル | 役割 |
|----------|------|
| `_meta.md` §3〜§3.2 | 方針・表紙・章別割当の正本 |
| `illustrations/plans/cover_plan.md` | 表紙計画の正本（Step 1） |
| `illustrations/plans/chapter_plan.md` | 章挿絵計画の正本（Step 1） |
| `illustrations/pages/*.yaml` | 挿絵・表紙の実行正本（Step 2） |
| `illustrations/_assets/<illustration_XX>/` | 挿絵・表紙画像の保存先 |
| `illustrations/illustration_XX.md` | 任意の可読副本・外部連携用 |

参照:

- Illustration Plan スキル: `.rulesync/skills/illustration-plan/SKILL.md`
- Illustration Prompt IR: `.rulesync/skills/illustration-prompt-ir/SKILL.md`
- 操作説明: `docs/image-generation/illustration-prompt-ir.md`

## Illustration Tag Mode 作品メタ（挿絵・表紙）

定義:
作品 `novels/<作品>/_meta.md` の **「III. 画像・漫画生成設定」§3〜§3.2** に置く、挿絵専用の方針メモ。漫画の §4 variant 表・§5 タグ層と同型の責務分離で管理する。

| 節 | 内容 |
|----|------|
| **§3 方針** | 挿絵密度方針・章あたり既定枚数・1枚時の既定位置・候補数・優先場面・除外条件・計画正本パス・IR 番号設計 |
| **§3.1 表紙** | 表紙の有無・比率・計画正本・採用IR・計画状態・**題字方針**・題字ロゴ状態（別枠・§3.2 に混在させない） |
| **§3.2 章別割当表** | 章ごとの 0/1/multiple・位置・優先シーン・計画／YAML／生成の進捗状態 |
| **§7 出版パッケージ進捗** | book / rights / cover.yaml / lock / interior / reader-proof / preflight（完成目安） |

必須:

- Illustration Plan Mode 開始時に必ず `_meta.md` §3〜§3.2 を読む。
- §3.2 の「枚数」列が章ごとの 0/1/multiple の正本。計画 MD と矛盾するときは、**直近のユーザー指示 → §3.2 表 → §3 方針フィールド** の順で優先する。
- 表紙は §3.1 と `cover_plan.md` で管理し、§3.2 の表には載せない。
- フィールド定義の詳細は `_how_to.example/meta.md` §3〜§3.2・§7 を参照する。

## 表紙合成と題字（Cover Composition）

定義:
表紙**絵**（`illustration_00`）と題字・クレジットは分離する。配置の正本は作品直下の **`cover.yaml`**。書誌の意味情報は **`book.yaml`**。

必須:

- 表紙絵にタイトル文字を焼かない（原則）。後載せは `cover.yaml` の layers。
- **原則（既定）**: 題字ロゴは指定がない限り**横書き（`horizontal`）タイトル主体**（ライトノベル等の現代商業スタイル）を基本とし、作品の世界観・トーン・キーアイテム・カラー情報をAI発注文（`title_logo_order.yaml`）へ引き渡してデザインさせる。
- **題字方針**は `_meta.md` §3.1 で先に決める: `組版`（`type: text`）／`logo_asset`（`cover/assets/title_logo.png` 等）／`後回し`。
- 方針が `logo_asset` のとき: `cover/title_logo_plan.md` →（任意で）`title_logo_order.yaml` → 生成 → 採用 asset → `cover.yaml` の title を `logo_asset` に差し替え → `rights.yaml` 登録。
- 方針が `組版` のとき: title レイヤーは `type: text` のままで題字完了とみなせる（題字ロゴ状態は `—`）。
- export 前に `book_cover_review.py`（または publishing review）で cover／権利を確認する。
- 印刷包み表紙（表1・背・表4）と EPUB は本節の完了条件に含めない。到達点は `interior.pdf` と `reader-proof.pdf`（layered cover）。

禁止:

- `illustration_00` だけを「題字込み表紙完成」として完了扱いにしない。
- 題字方針を決めないまま logo と組版を二重に載せない。

参照:

- 雛形: `_how_to.example/publishing/`
- 操作: `docs/workflow/cover-composition.md`
- スキル: `.rulesync/skills/title-logo-plan/SKILL.md`、`.rulesync/skills/novel-cover-layout/SKILL.md`

## 出版完成目安（Publication Gate）

定義:
紙・電子の閲覧用 proof までを、作品 `_meta.md` **§7 出版パッケージ進捗**で追う完成ゲート。`_meta.yaml` は画像バッチ用であり、出版チェックの正本にしない。

必須（一区切り）:

1. 表紙絵: §3.1 計画状態が `生成済`（または表紙 `なし`＋理由）
2. 題字: §3.1 題字方針が `組版` または `logo_asset` で、`cover.yaml` に対応レイヤーがあり cover review が通る
3. `rights.yaml` に表紙／ロゴ素材が登録されている（販売前の confirmed は別ゲート）
4. `book.lock.yaml` が現行入力と一致する
5. `_publication_output/<build-id>/` に `interior.pdf` と `reader-proof.pdf` があり preflight errors 0
6. `_meta.md` §7 が上記と同期している

参照:

- Phase 1: `docs/workflow/publishing-package.md`
- Phase 2A: `docs/workflow/paper-proof-export.md`
- 表紙合成: `docs/workflow/cover-composition.md`

## 画像保存先

定義:
生成画像は、作品フォルダ内の用途別ディレクトリに保存し、後から本文・タグ・漫画ページと対応を追える状態にする。

必須:

- キャラクター画像は `novels/<作品>/tag/<romaji>/` に保存する。
- 漫画のコマ画像（`step1-panels`）は `novels/<作品>/manga/_assets/<manga_XX>/comic/` に保存する。
- 漫画のページ画像（`step1-pages` / `step2-pages`）は `novels/<作品>/manga/_assets/<manga_XX>/pages/` に保存する。生成 JSON・`*.local_frame.json`・`*_page_render_plan.json`・写植などの派生ファイルも PNG と同じ `pages/` に置く。
- 漫画の背景資料画像は `novels/<作品>/manga/_assets/<manga_XX>/backgrounds/` に保存する。
- 番号付きネーム画像（`novel_manga_layout_apply.py --name-dir`）は `novels/<作品>/manga/_assets/<manga_XX>/names/` を推奨の出力先とする。
- コマ画像をネームの枠へ組んだ PSD（`novel_manga_assemble_psd.py`）は `novels/<作品>/manga/_assets/<manga_XX>/assembled/` に置く。同じ場所に PNG・採用画像の記録 `*_assembly.json`・台詞の一覧 `*_lettering.txt` を置き、`--overwrite` 時の前の版は `assembled/old/<実行日時>/` へ退避する。写植は画像の目安で、縦書きの打ち直しはクリップスタジオ / Photoshop で行う。
- フキダシの設計位置の下書き `*.bubbles.yaml`（`novel_manga_bubbles_draft.py`）はページ IR と同じ `manga/pages/` に置く（前の版は `manga/pages/_old/<実行日時>/`）。
- 画像の `manga/_assets/<manga_XX>/pages/` と、ページ IR 正本の `manga/pages/*.yaml` は別物である。混ぜない。
- 挿絵・表紙画像は `novels/<作品>/illustrations/_assets/<illustration_XX>/` に保存する。
- コマ画像はファイル名接頭辞でページ・コマを区別する。例: `manga_01_p02_k03`。ページ画像は `manga_01_p02_step1page`（step1）/ `manga_01_p02`（step2）。
- restyle 候補は元画像の置き場の下の `_restyle/` に置く（コマは `comic/_restyle/`、ページは `pages/_restyle/`）。
- ページ単位サブフォルダ（`p01/`, `p02/` など）は既定・推奨にしない。コマだけ任意で使える。ページ画像には使わない（バッチはエラーにする）。

参照:

- 画像レイアウト: `.rulesync/skills/novel-image-layout/SKILL.md`
- 画像生成: `.rulesync/skills/forge-txt2img/SKILL.md`
- 操作説明: `docs/image-generation/index.md`

## `_how_to/` と `docs/`

定義:
`_how_to/` は創作技法を扱う準ルール領域であり、`docs/` は人間向けの操作マニュアルである。

必須:

- ツールの操作手順、コマンド例、provider 設定は `docs/` に置く。
- 小説文法、漫画作法、タグ語彙、書評観点は `_how_to.example/` またはユーザー調整領域の `_how_to/` に置く。
- LLM が `_how_to/` を恒久的に更新するのは、ユーザーが明示した場合に限る。

参照:

- docs 記述ルール: `.rulesync/rules/docs-writing.md`
- `_how_to/` の説明: `docs/project-structure/how-to-area.md`

## 共有ツールとユーザ用 Python（`tools/` と `_how_to/tools/`）

定義:
リポジトリ直下の **`tools/`** は**共有・正規運用**の公式スクリプトの置き場である。**`_how_to/tools/`** は **`_how_to/skills/` に付随するユーザワークフロー**用の Python を置く領域であり、ユーザーが保守する。

必須:

- **`.rulesync/skills/<skill_name>/` には Python を置かない**（`SKILL.md`・`MIGRATION.md` など Markdown のみ）。公式スキルが Python を要するときは **`tools/`** に実装する。
- **`_how_to/skills/<名前>/SKILL.md`** とセットで動かす**個人・試行ワークフロー固有の変換・補助スクリプト**は **`_how_to/tools/`** に置く。`SKILL.md` からは `_how_to/tools/<script>.py` を参照してよい。
- **`_how_to/tools/` のスクリプトをリポジトリ全体の既定前提として扱わない**。CI・必須チェック・全作品共通の手順に組み込む場合は、意図を整理したうえで **`tools/`** へ昇格するか、公式スキルとして再配置する。
- **短命の試行**は引き続き **`tools_temp/`** を使う（`_how_to/tools/` は、運用上わりと長く残すユーザスクリプト向け）。

参照:

- ローカル試行: ルート `readme.md` の「ローカル試行用」、`tools_temp/README.md`
- 入口ルールの詳細: 本ファイルの「共有ツールとユーザ用 Python（`tools/` と `_how_to/tools/`）」

## 公式スキルとユーザスキルの接続

定義:
**公式スキル**（`.rulesync/skills/`）はエージェントの既定動作として参照される。**ユーザスキル**（`_how_to/skills/<名前>/SKILL.md`）はユーザー領域の手書き手順であり、公式 agent skill ではない。ただし、公式スキル側に **発動条件** が書かれている場面では、エージェントはユーザスキルを読んでよい／読むべきとする。

必須:

- ユーザスキルの入口は **`_how_to/skills/_index.md`**（発動条件つき索引）。全ファイルを毎回読む運用にはしない。
- 該当条件がある場合のみ、公式スキル（例: **novel-planning**、**novel-character-profile**）から `_how_to/skills/` を参照する。
- ユーザスキルに付随する Python は **`_how_to/tools/`** に置く（本ファイル「共有ツールとユーザ用 Python」）。
- 恒久的・全作品必須になった場合のみ、別計画で `.rulesync/skills/` への昇格を検討する。

代表例（発動条件）:

- **選定レジストリ（Pick Registry）** の `list_id` を、profile・作品メタ・ユーザー指示で選び、抽選は **`tools/novel_pick_registry.py`**（スキル **content-pick-registry**）を正とする。
- **visibility: user** の list_id（`mature_*` 等）は **`_how_to/pick_registry/`** にのみ定義する。公式ルール・docs には具体 ID を列挙しない。
- ユーザスキル完全版の索引は **`_how_to/skills/_index.md`**。発動条件に当てはまるときだけ該当 `SKILL.md` を読む（全件必読ではない）。

lint / check 側では、`character_checklist.yaml` の profile に **`suggested_pick_lists`**（任意）と **`suggested_skill`**（任意・ユーザ領域のパス文字列）を載せ、`tools/novel_character_md_check.py` が HINT として再案内できる（skill パスは checklist の文字列をそのまま表示する）。

禁止:

- チャットでユーザスキルを明示したときだけ読む、と公式スキルが縛る記述を残さない（条件付き参照を優先する）。
- `_how_to/skills/` の全ファイルを Plan Mode 開始時に必読扱いにしない。

参照:

- 索引: `_how_to/skills/_index.md`
- 操作説明: `docs/workflow/user-skills.md`
- 人物プロフィール: `.rulesync/skills/novel-character-profile/SKILL.md`
- 選定レジストリ: `.rulesync/skills/content-pick-registry/SKILL.md`

## 選定レジストリ（Pick Registry）

定義:
**list_id** ごとに「どの JSON のどの path から何を引くか」を宣言的に登録する横断機構。キャラクター profile 向け（命名・口調候補等）とストーリー／トロープ向け（フック・進行）を同じ CLI 思想で扱う。

必須:

- 正本（雛形）: **`_how_to.example/pick_registry/`**（`public` のみ。`mature.yaml` は載せない）
- ユーザ運用: **`_how_to/pick_registry/`**（`mature.yaml` 等・visibility: user）。**`_how_to/*` は原則 Git 管理外**（`howto_init.py` でローカル生成）のため、clone に `mature.yaml` が無いのは欠落ではなく **ユーザ fragment 未配置** を意味する
- user fragment テンプレ: **`_how_to.example/pick_registry/mature.yaml.example`**（コピー先: `_how_to/pick_registry/mature.yaml`）。有効化手順の正本は同ディレクトリ **`README.md`**
- 作品別（任意）: **`novels/<作品>/pick_registry/work.yaml`**（`_meta.md` 自動連携は未設計。CLI `--novel` フックのみ）
- マージ: 各 `_index.yaml` の **`merge_order`** に従い後勝ち。`list_id` は横断で一意
- 低レイヤ抽選: **`tools/json_weighted_pick.py`**（スキル **weighted-pick**）
- list_id 解決・運用: **`tools/novel_pick_registry.py`**（スキル **content-pick-registry**）
- mature 向けボディー一括抽選: **`_how_to/tools/novel_character_pick.py`**（registry の `tool: novel_character_pick` から委譲）

禁止:

- 公式 `.rulesync/skills/` に `episode_mature.json` の path や mature 固有スキル名を代表例として直書きしない
- 計画 MD を経由せず、visibility: user の list_id だけを公式 docs の手順例に載せない

参照:

- スキル: `.rulesync/skills/content-pick-registry/SKILL.md`
- trope JSON 雛形: `_how_to.example/episode/general/episode_general.json`、`_how_to.example/episode/common/episode_common.json`
- 操作: `docs/tools/index.md`

## 画像生成: dry-run から本番まで

定義:
画像生成は、課金・画風・保存先・provider 差異を伴うため、必ず計画確認を挟む。

必須:

1. `.env` と `config/image_generation.json` で provider と設定を確認する。
2. `--dry-run` で provider、実効モデル（`resolved_model`。本番と同じ別名解決。外部照会なし）、ジョブ数、保存先を確認する。実効モデルを特定できないときは承認に進まない。
3. dry-run 結果をユーザーに提示し、明示承認を得る。キャラクタータグ一括（`image_provider_novel_tag_batch.py`）では、承認を求めるチャットに dry-run のプレビュー（provider、実効モデル、ジョブ数、保存先、ジョブ接頭辞）と、その実行に使った Python コマンドを書く。本番コマンドは同じフラグから `--dry-run` だけを外したものを同じチャットに書く。本編起草前の人物プレビュー（IMAGE）は一人一コマンド（`--only-char` と `--variant-id` を一つずつ）とし、成功判定はスキル `character-preview`。
4. 承認後にのみ `--dry-run` なしで本番実行する。V5 精密参照は前項の本番コマンドと実行時のどちらも `--dry-run` を `--approve-sha256 <表示されたplan_sha256>` に置き換える。送信不可の場合は本番コマンドを提示しない。
5. 本番後、dry-run で示した保存先に画像ファイルが存在することを確認してから完了報告する。

禁止:

- dry-run の提示前に本番実行しない。
- ユーザー承認前に「続けて本番まで」進めない。
- 保存先のファイル確認前に「生成完了」と言わない。

参照:

- 画像生成スキル: `.rulesync/skills/forge-txt2img/SKILL.md`
- 操作説明: `docs/image-generation/index.md`

## キャラ／漫画タグ生成時マスク（置換／除外）

定義:
作品 `_meta.yaml` の `character_tag_batch` / `manga_tag_batch`（および CLI）で、生成直前の positive タグを **置換（replace）・除外（omit）** するレイヤ。YAML IR 正本は書き換えない。

必須:

- キャラ画像は `tools/image_provider_novel_tag_batch.py` の compose 後に適用する（適用順: replace → omit）。
- 漫画コマ（`step1-panels`）は `tools/image_provider_novel_manga_batch.py` でタグ組み立て後に適用する。`manga_tag_batch` が無ければ `character_tag_batch` の omit/replace を下敷きにする。
- negative の `omit_negative_tags` は作品・CLI を合算し、キャラ／漫画 YAML コマ／挿絵の合成後に適用する。漫画はコマ追加ネガも対象で、コマ固有の除外順は維持する。NovelAI UC は対象外。dry-run で実際の除外語をジョブごとに確認する。
- dry-run で置換・除外を確認してから本番する。

禁止:

- マスクのためだけに `tag/characters/*.yaml`・`manga/pages/*.yaml`・互換 Markdown を一括書き換えして完了扱いにしない。

参照:

- 実装: `tools/tag_prompt_mask.py`
- 操作: `docs/tools/index.md`（tag batch / manga batch）
- 設計: `_workingspace/plans/20260724_character-tag-masking.md`

## 画像生成失敗時の provider 切替

定義:
dry-run 承認は、その provider と設定で実行する承認であり、別 provider への自動切替承認ではない。

必須:

- HTTP 429 / 403 / 5xx などで失敗した場合は、provider 名、エラー、対象ジョブまたは範囲を報告する。
- 待つ、provider を変える、範囲を絞るなどの選択肢を提示し、ユーザーの明示指示を待つ。

禁止:

- 別 provider へ自動で切り替えて再実行しない。
- 失敗した provider の承認を、別 provider の本番承認として扱わない。

参照:

- 画像生成スキル: `.rulesync/skills/forge-txt2img/SKILL.md`

## 漫画ページの吹き出し描画

定義:
吹き出しの意味はページ YAML の `text`。描き方だけレンダラ能力で切り替える。全モデルを後処理そろえにはしない。

必須:

- 既定ページ provider は `grok_pro`。Grok / GPT Image / Nano Banana は native のまま。空泡にするときは Grok 側で `letter_later` を明示する。
- NovelAI ページは `--page-compiler page_render_plan` の opt-in。省略時の文字方針は `generate`。手本は `outputs/novelai_manga_tests` の T1 と、受入例 `p4_compare` の `manga_01_p01_step1page_20260923_014501_1819231479.png`（ページ `text, speech bubble`、slot `白い吹き出し「台詞」`）。`bubble_frame_mode` の既定は `provider`。
- NovelAI 専用の「白い吹き出し「台詞」」と `text, speech bubble` は NovelAI の page_render_plan にだけ付ける。Grok / GPT の送信 prompt に入れない。
- NovelAI `generate` の吹き出し位置・話者割り当てを正とする。標準はモデル字を残す。字形が崩れたとき、または作品が写植 `する` のときだけ `kind: actual` で載せ直す。`generate` PNG へ `local` 枠は重ねない。
- 空泡の `letter_later` は NovelAI でも明示したときだけ。`local` は NovelAI かつ `page_render_plan` だけで、割り当てが崩れたときの退避。`text_mode=none`。native / `letter_later` / `generate` の PNG へ枠を重ねない。
- 失敗した Grok 画像を NovelAI へ振り替えない。

禁止:

- NovelAI ページの先として `local` を選ばない。
- `auto` の既定化と provider 領域編集 API を、別承認なく入れない。

参照:

- 概念: `.rulesync/rules/concepts.md`
- 作業手順: `.rulesync/skills/forge-txt2img/SKILL.md`、`.rulesync/skills/manga-prompt-ir/SKILL.md`
- 操作: `docs/image-generation/manga-page-edit.md`

## 漫画写植の作品メタ

定義:
後載せ写植をするかは作品方針である。縦書き・文字サイズはページ YAML の `manga.lettering`。generate / letter_later / none はページの `text_mode` と CLI。三つを一つの表に混ぜない。

必須:

- 横断既定は **しない**（ページ生成の字を残す）。方針は作品 `_meta.md` の **III. 画像・漫画生成設定 §2.1 漫画写植**（`する` / `しない`）。バッチが読む値は `_meta.yaml` の `manga_lettering.enabled`。
- §4 variant 表・§5 常時タグに写植フラグを書かない。
- **Grok / GPT Image** で `しない` は、元の吹き出しへモデルが字を描く（省略時 `text_mode=generate`）。`する` は空泡（省略時 `letter_later`）のあと actual 写植。
- **NovelAI** の先は T1 の `generate` のまま。`しない` ならモデル字を残す。`する` ならモデル字を仮として写植。
- 未設定の既存作品は横断既定どおり **しない**（Grok / GPT Image も NovelAI も省略時 `generate`。生成後の写植は自動ではかけない）。
- CLI とページ YAML の明示 `text_mode` はフラグで変えない。
- スタイル（方向・フォントサイズ）は従来どおりページ YAML の `manga.lettering` が正本。既定は縦書き・基準サイズ30・矩形中央寄せ・必要時のみ縮小。個別の `writing_direction` は明示時だけ上書きする。縦書きの約物は縦組みの字形へ変換するが、`？` は通常の字形のまま（IR の本文は変えない）。

禁止:

- `_meta.md` のタグ層テーブルへ `lettering: true` を足してページ IR を置き換えない。
- フラグで NovelAI の T1 割り当てや、明示済みの `text_mode` を上書きしない。

参照:

- 記載例: `_how_to.example/meta.md` §2.1
- 機械可読: `_how_to.example/_meta.yaml.example` の `manga_lettering`
- 操作: `docs/image-generation/manga-page-edit.md`

## 完了扱い条件

定義:
「完了」は、成果物が正本または保存先に実在し、確認が済んだ状態だけを指す。

執筆:

- 正本 `novels/<作品>/_novel_text/novel_text*.md` に書き込む。
- 書き込み後、再読込または `tools/novel_char_count.py` で確認する。
- 確認後に、更新ファイルパスを添えて完了報告する。
- チャットに本文を出しただけでは完了ではない。

画像生成:

- ユーザー承認後に本番実行する。
- dry-run で示した保存先に画像ファイルが存在することを確認する。
- 確認後に、保存先を添えて完了報告する。

漫画互換Markdown（`manga/manga_XX.md`）:

- `tools/novel_prompt_ir_export_md.py` で出力する（詳細は上記「漫画互換Markdownの完了条件」）。
- エクスポート後に `Read` でヘッダ・IR正本・Step1/Step2 の構造を確認する。
- チャットや Write だけで互換 MD を書いた状態では完了ではない。

参照:

- 本文出力: `.rulesync/skills/novel-text-file-output/SKILL.md`
- 漫画互換 Markdown: `.rulesync/skills/novel-manga-md-output/SKILL.md`
- 清書出力: `.rulesync/skills/novel-refinement-output/SKILL.md`
- 画像生成: `.rulesync/skills/forge-txt2img/SKILL.md`

## 評価出力の保存先

定義:
下読み・書評・一般読者の興味判定・読み進み感想は、チャット上の本文ではなく、作品フォルダの `_reader/` に保存したファイルを正本とする。**First Reader は足切りゲートであり**、G1（冒頭）／G2（章完）／G3（全文）の3段階で運用する。**Reader Walk は採点せず、既読場面の感想を追記する。既定は未読の残り全部、要望があれば指定範囲だけ。**

必須:

- First Reader の書評は `novels/<作品>/_reader/YYYYMMDD_HHMM.md` に保存する。
- Interest Check の結果は `novels/<作品>/_reader/interest_YYYYMMDD.md` に保存する。
- Reader Walk は一つのセッションにつき `novels/<作品>/_reader/walk/<session_id>/` を作り、その中の `journal.md` を感想正本、`state.md` を到達位置とする。定量化を有効にした場合は、評価点ではない反応メタデータを同じ `journal.md` に追記し、完了前に `tools/novel_reader_walk_check.py` で検証する。`reaction_trace.*` はセッションディレクトリ内の生成物とする。`walk/` 直下の旧形式は移行時だけ `--legacy-root` で扱う。
- チャットには判定、短い理由、改善ポイントの要約だけを返す。**ただし Reader Walk は除く。** Reader Walk は進めた範囲と通しの感想要約だけを返し、判定・点数・改善ポイントは出さない。
- 書評観点は `_how_to/reader.md`、興味判定のペルソナ・第一印象は `_how_to/standard_reader.md`、読み進みの書き方は `_how_to/reader_walk.md`（無ければ `_how_to.example/reader_walk.md`）を参照する。
- 保存したファイルパスをチャットで明示してから完了扱いにする。
- ファイル名と本文の日時欄の時分は、保存する直前に時計（`date +%Y%m%d_%H%M` など）で取った実時刻にする。見込みの時刻や、作業の予定の時刻を付けない。Consistency Audit・ストーリー反映の staging フォルダ名・反映の操作番号に時分を入れるときも同じ。
- 同じ分の同名があれば上書きせず、分が変わるのを待って実時刻で保存する。接尾辞は付けない。評価と改善のループの作業フォルダ（その日の評価の作業フォルダの下の `loop_<開始の HHMM>/`。置き場は `tools/work_paths.py` の種類 `reader`）も同じ。
- **足切り判定は100点閾値を優先する**（70点以上: 読むべき / 55〜69点: 強い美点1つ以上なら読むべき / 54点以下: 読まなくていい）。閾値の定義と6項目の配点は `_how_to.example/reader.md` を参照する。
- **ゲート段階（G1/G2/G3）によってファイル名を変えない**。`_reader/YYYYMMDD_HHMM.md` を足切り・下読み兼用とし、段階はファイル内のヘッダに明記する。

禁止:

- チャットに書評本文を出しただけで、評価完了としない。
- `_workingspace/log/` を作品ごとの書評本文の保存先にしない。査証ログには作業事実だけを追記する。
- 5段階評価だけを根拠に足切り判定を行わない（100点換算で閾値を確認してから判定する）。
- 読み進みで作品評価点・改善点リスト・未読ネタバレを書かない。定量化時の反応強度・継続意欲は評価点ではなく `journal.md` の記録として扱い、チャットには出さない。チャットに感想だけ出して `walk/` へ追記しない完了をしない。

参照:

- 評価出力スキル: `.rulesync/skills/novel-reader-output/SKILL.md`
- 読み進みスキル: `.rulesync/skills/novel-reader-walk/SKILL.md`
- 操作説明: `docs/workflow/reader-output.md`、`docs/workflow/instruction-driven.md`

## 評価ファイル命名と役割（全モード一覧）

定義:
評価モードごとに異なるファイル名を使い、保存先と完了条件を `_reader/` に統一する。

| モード | 技法正本 | ファイル名 | 100点の意味 | 典型タイミング |
|--------|----------|-----------|-------------|----------------|
| First Reader（足切り） | `_how_to/reader.md` | `_reader/YYYYMMDD_HHMM.md` | 6項目100点（足切り用） | G1冒頭/G2章完/G3全文 |
| Interest Check | `_how_to/standard_reader.md` | `_reader/interest_YYYYMMDD.md` | なし（合格/不合格） | 企画・第1章・投稿前 |
| Editor Score | `_how_to/editor_score.md`（予定） | `_reader/score_YYYYMMDD_HHMM.md` | 5項目100点（深掘り用） | 足切り通過後・推敲後 |
| Consistency Audit | `_how_to/consistency_audit.md` | `_reader/consistency_<scope>_YYYYMMDD_HHMM.md`（`<scope>` は `design` / `text`。旧 `consistency_YYYYMMDD.md` は読取互換） | なし（表形式） | design: 企画 Gate B の B4.5・評価前の鮮度チェック・ユーザー明示 / text: 本文保存後の次手・ユーザー明示 |
| Synopsis（前処理） | `_how_to/novel_synopsis_for_review.md`（予定） | `_reader/synopsis_YYYYMMDD.md` | なし | 長文G3/Editor Score前 |
| Reader Walk（読み進み） | `_how_to/reader_walk.md` | `_reader/walk/<session_id>/journal.md`（状態は同じセッションディレクトリの `state.md`） | なし（感想＋任意の反応メタデータ。作品評価点なし） | 既定は未読の残り全部。要望があれば指定範囲 |
| 用語照合 | `_how_to/world_glossary.md` | `_reader/terminology_YYYYMMDD_HHMM.md` | なし（抑える／拾い上げる／保留の振り分け） | ユーザー明示。生成モデルが造語や設定の書き足しをしやすいときの起草後 |

必須:

- ファイル名はモードごとに上表を参照し、既存名に勝手に接尾辞を追加しない。
- `_reader/YYYYMMDD_HHMM.md`（First Reader）は足切り・下読み兼用とし、G1/G2/G3 段階によってファイル名を変えない。
- Reader Walk は `_reader/walk/` 配下に固定し、First Reader の日時ファイルと混ぜない。
- 「予定」技法は対応するファイルが存在するまで、そのモードは実行しない。

参照:

- 保存手順: `.rulesync/skills/novel-reader-output/SKILL.md`
- 読み進み手順: `.rulesync/skills/novel-reader-walk/SKILL.md`
- 深掘り評価・一貫性監査の手順: `.rulesync/skills/novel-evaluation-output/SKILL.md`
- 操作説明: `docs/workflow/reader-output.md`

## 足切りと深掘り評価の住み分け

定義:
First Reader（足切り）と Editor Score（深掘り）は配点・目的が異なる別モードであり、混同しない。

| 観点 | First Reader（足切り） | Editor Score（予定・深掘り） |
|------|------------------------|------------------------------|
| 目的 | 読む／読まないの選別 | どこを直すと何点上がるか |
| 技法正本 | `_how_to/reader.md` | `_how_to/editor_score.md`（予定） |
| 配点 | 冒頭20＋キャラ20＋プロット20＋文章15＋わかりやすさ10＋独創15 | 構造20＋キャラ20＋文体20＋世界観20＋完成度20 |
| 閾値 | 70 / 55–69（美点）/ 54 | 点数は参考。致命弱点の優先順位が主 |
| 入力 | 対象章〜全文（短め） | あらすじ＋全文 or 重要章（長文多段） |
| 実行条件 | 任意のタイミング | 足切り通過後を推奨 |

必須:

- 「Editor Score で足切りする」「足切り点数で深掘り改善する」という混用をしない。
- 両モードを同一セッションで行う場合、先に足切り（First Reader）を完了してから Editor Score へ進む。
- ジャンル別編集者ペルソナは、Phase 1 では `config.md` のジャンル参照のみとする（専用 persona ファイルは Phase 2 以降）。

## 長文評価の閾値と前処理

定義:
作品全体（G3）または Editor Score で長文を一括評価することが困難な場合、Synopsis（あらすじ）を先行して作成し、段階的に評価を進める。

必須:

- 作品合計 **30,000字超**、または章単体 **8,000字超** の場合は、G3 全文足切り・Editor Score の前に Synopsis 先行を推奨する（P2 実装後は必須）。
- Synopsis の書式は `_how_to/novel_synopsis_for_review.md`（予定）に従う。ファイルが未作成の間は、400字程度の客観的あらすじをチャット内で作成してから評価を進めてよい。
- 章分割評価（文字数加重平均）の手順は `.rulesync/skills/novel-reader-output/SKILL.md` の「長文 G3 の分割評価」節を参照する。

参照:

- 長文パイプライン手順: `.rulesync/skills/novel-evaluation-output/SKILL.md`「長文多段パイプライン」
- 設計根拠: `_workingspace/plans/20260608_novel-evaluation-enhancement.md` Phase 2

## 評価作業一時領域（`_work/reader/`）

定義:
30,000字超の長文評価や章分割評価で生じる中間作業ファイル（章別スコアノート・集計メモ等）を置く一時領域。`_reader/` 直下の最終成果物と混在させない。

必須:

- `_work/reader/<YYYYMMDD>/` を評価セッションの作業フォルダとする（`YYYYMMDD` は評価実施日）。同じ日の作業フォルダが古い置き場 `_reader/_work/<YYYYMMDD>/` に既にあるときだけ、そちらを使い続ける（同じ日のフォルダを二か所に分けない）。古い置き場の過去の日付フォルダは読み取りだけ互換とする。置き場の判定は `tools/work_paths.py`（種類 `reader`）。
- **最終成果物のみ** `_reader/` 直下に置く（命名は「評価ファイル命名と役割」の表に従う）。
- 作業フォルダ内の標準ファイル:
  - `ch01_eval.md`〜`chNN_eval.md`: 章ごとのスコアノート
  - `step_b.md`: 構造・プロット・テーマの中間分析（あらすじから）
  - `step_c.md`: 文体・描写の中間分析（章サンプルから）
  - `aggregate.md`: 加重平均計算メモ（計算式: `最終総合点 = Σ(章スコア × 章文字数) ÷ 合計文字数`）
- 作業フォルダのファイルは評価完了後も残してよい（削除はユーザー判断）。

禁止:

- 作業フォルダ（`_work/reader/`・古い `_reader/_work/`）内のファイルを最終成果物として参照しない。最終点数・判定は `_reader/` 直下のファイルを根拠にする。
- `_reader/` 直下に `ch01_eval.md` 等の章別ノートを直接置かない。

参照:

- 最終成果物の命名: 本ファイル「評価ファイル命名と役割（全モード一覧）」
- 長文多段パイプライン手順: `.rulesync/skills/novel-evaluation-output/SKILL.md`「長文多段パイプライン」

## プロジェクト・インテリジェンス

定義:
`_workingspace/` は、作品本文ではなく、プロジェクト横断の計画・履歴・判断理由を管理する領域である。

役割:

| 領域 | 役割 | 正本性 |
|------|------|--------|
| `_workingspace/plans/` | これから行う作業予定、改修順、チェックリスト。完了後も同フォルダに残し、先頭の `状態:` で未完了と完了側を分ける | 計画の正本（未完了と完了の記録） |
| `_workingspace/log/YYYYMM.md` | そのセッションで何をしたかの作業事実 | 過去作業の査証 |
| `_workingspace/diary/YYYYMM.md` | 次回以降も効く判断理由、好み、運用知見 | 横断ナレッジ |

必須:

- 実施済みの作業事実は査証ログへ追記する。
- 長期的に参照したい判断理由や運用知見は日記へ追記する。
- 作業計画のチェックだけで完了事実の記録を済ませない。
- 査証ログ・日記は既存行を削除、上書き、並べ替えず、追記で更新する。
- **計画ファイル（`_workingspace/plans/*.md`）には必ず成果物チェックリスト（`- [ ]` / `- [x]` 形式）を含める。** 完了済みのタスクは `- [x]` にし、進捗が一目でわかるようにする。計画ファイルを作成したあとも、完了のたびにチェックを入れて最新状態を保つ。
- **トピック計画のファイル名**は **`YYYYMMDD_<slug>.md`**（作成日8桁＋アンダースコア＋slug）。月次集約 `YYYYMM.md`・`backlog.md`・`README.md` は例外。詳細は **`_workingspace/plans/README.md`**「ファイル命名」を正とする。
- **トピック計画の見出し直後**に `状態:` を置く。先頭の語は `計画案` / `進行中` / `保留` / `実装済み` / `完了` / `閉じた` のどれか。未完了は `計画案`・`進行中`・`保留`。ファイル名や完了フォルダで印を付けない。語の定義は **`_workingspace/plans/README.md`**「状態」を正とする。

### 短命の作業中間物

- 草稿の断片・差分・検査入力や出力など作業後に不要な中間物は `_workingspace/tmp/runs/<作業ID>/` に置く。短命の試行用スクリプト・ビルダーは `tools_temp/` に置き、作業中間物は原則 `runs/` に出す。再利用する試行コードは `tools_temp/_archive/` などに保管する。
- 作業ID は `YYYYMMDD_HHMM_<作品コード>_<用途>`。日時は日本時間、用途は英小文字・数字・アンダースコア。作品横断は作品コードを `global` とし、同名がある場合は `_2`、`_3` を末尾に付ける。
- 保存が必要な成果、証跡、復元用 manifest とバックアップは、期限付きの中間物と分けて本来の保管先に置く。作品本文の清書前の版は `novel-refinement-output` の `_novel_text_backup/` と版番号規則を使う。手動の一時複製は作品直下に `copy`・`(2)`・末尾 `_`・`_old`・`.bak` を付けて散在させず、用途に応じた保管先または作業中間物の置き場を使う。
- 作品内のストーリー反映 staging と既存の一時物はそれぞれの現行手順に従う。作品の正本・バックアップや生成画像を、この中間物の置き場に移さない。
- 作者が `_workingspace/tmp/retention.json` の `auto` を `true` にした場合、査証ログの `append` を起点に、24時間ごとに期限切れの `runs/` を退避し、`runs/` から退避して14日を過ぎた項目を削除する。旧配置・作品フォルダ・保留・要確認・リンクを含む項目は自動で扱わない。設定がない・不正・`false` の場合と査証ログの `--dry-run` では動かない。失敗や時間上限は査証ログの追記を妨げず、操作記録は `_workingspace/tmp/_quarantine/.maintenance.jsonl` に残す。人間向けの有効化と停止は `docs/tools/index.md` を参照する。

### 計画書チェック更新ゲート

定義:
`_workingspace/plans/*.md` のチェックリストは「やること」だけでなく、実施済みを可視化して次の作業の迷いを減らすためのゲートである。

必須:

- `_workingspace/plans/*.md` にチェックリストがある計画を実行した場合、同一セッション内で **該当項目を `- [x]` に更新**する（完了のたびに最新状態へ保つ）。計画の区切りが変わったら先頭の `状態:` も更新する。
- チェック更新を行ったうえで、査証ログ（`_workingspace/log/YYYYMM.md`）に「計画のどの項目を完了にしたか」を含めて追記する。

参照:

- 査証ログ: `.rulesync/skills/workspace-audit-log/SKILL.md`
- 日記: `.rulesync/skills/workspace-diary/SKILL.md`
- 操作説明: `docs/tools/index.md`, `docs/project-structure/index.md`

## 生成モード用語

定義:
画像生成のモード名は、入力粒度と出力の期待値を区別するために使う。

| 用語 | バッチ source | 意味 |
|------|---------------|------|
| コマ生成 | `step1-panels` | 各コマを独立した画像として生成する |
| 精密ページ生成 | `step1-pages` | Step1 相当の具体情報を使い、ページ全体を生成する |
| ページ生成 | `step2-pages` | Step2 相当の抽象化した配置説明で、ページ全体を生成する |
| 背景資料生成 | `background-concepts` | 人物を主役にせず、場所・光・物品配置の参照画像を生成する |

必須:

- コマ生成では、ページ全体のコマ割りタグをそのまま入れない。
- ページ生成・精密ページ生成では、コマ境界、読み順、段、大小が追えるようにする。

参照:

- Manga Tag 品質ゲート: `.rulesync/skills/manga-tag-quality-gate/SKILL.md`
- 操作説明: `docs/image-generation/index.md`

## チャットモード

定義:
チャットモードは、作品契約（Phase 0）→ あらすじ（Phase 1）→ 執筆前パック（Phase 2）→ シーンカード（Phase 3）→ セグメント執筆（Phase 4）という段階をゲートで刻みながら進める対話型執筆方式である。Phase 0 完了後に3つのサブモードから進め方を選べる。

サブモード:

| モード | 意味 | Phase 1 の扱い |
|--------|------|----------------|
| **Script**（既定） | あらすじ先行・シーンカード合意後に執筆 | 先に完成 |
| **Freeform** | 作品契約のみを北極星に即興進行 | スキップ / 事後記録 |
| **NPC会話** | 特定キャラクターとして対話し、セッションログから小説化 | 任意 |

必須:

- 正本の所在は変わらない。本文は `novels/<作品>/_novel_text/novel_text*.md`、設定は同フォルダ内の各ファイルとする。
- `_chat/` フォルダ（副本）はセッションログ・シーンカード・ルールブック・state の一時置き場であり、完了扱いは正本への反映後とする。
- セグメント完了の定義は「完了扱い条件」と同一（正本への書き込み・確認・パス明示）。
- 物語の変化点、攻略・ゲーム性のある場面、合意ゲートでは、現在の Phase に応じた行動選択肢を最低2つと、システム操作・状態確認・Other などの非物語的な選択肢を最低1つ提示する。
- チャットやセッションで確定した物語の流れ・選択結果・攻略フラグは、逐語ログではなく要約として `design_specification.md` に適宜同期する。
- TRPG モードを使う場合、`_chat/rulebook.md` の生成後にユーザーの承認を得てから `_chat/state/*.md` の初期化へ進む。
- **セッション開始時**は `_chat/rulebook.md`・`_chat/state/char_state.md`・`_chat/state/world_state.md`・直近セッションログを必ず読み込んでから進める。
- **セッション終了時**は `[STATE UPDATE]` の差分を `_chat/state/*.md` に書き戻し、`sessions/chat_XX_YY.md` を保存してから終了する。

参照:

- スキル手順: `.rulesync/skills/novel-chat-mode/SKILL.md`（セッション継続プロトコル・Freeform・NPC会話を含む）
- パラメータテンプレート: `_how_to.example/trpg_rulebook.md`
- 操作説明: `docs/workflow/chat-writing-mode.md`

## TRPGパラメータ体系

定義:
チャットモードの TRPG セッションで使うパラメータは、個人能力・成長段階・関係性・物語状態の4カテゴリに分類し、尺度と更新条件を `_chat/rulebook.md` に定義してから運用する。

必須:

- パラメータは4カテゴリのどれかに分類し、カテゴリあたり2〜3個に絞る。
- セッション中のパラメータ変化は `[STATE UPDATE]` ブロックで「旧値 → 新値」の形で示す。
- セッション終了時に `_chat/state/*.md` へ現在値を書き戻す。
- `rulebook.md` の生成はジャンル別プリセットを出発点とし、ユーザー承認後に確定する。

参照:

- スキル手順: `.rulesync/skills/novel-chat-mode/SKILL.md`
- テンプレート: `_how_to.example/trpg_rulebook.md`

## rulesync

定義:
`rulesync` は、`.rulesync/` 配下の正本を LLM 別入口へ配布する生成・同期レイヤーである。

必須:

- ルールやスキルの主編集先は `.rulesync/` とする。
- `AGENTS.md` / `CLAUDE.md` などの入口ファイルは、原則として生成物・派生先として扱う。
- 入口ファイルへ内容を増やしたい場合は、先に `.rulesync/` 側の正本を更新する。
- `.rulesync/` 更新後、必要に応じて `rulesync generate` を実行し、入口ファイル差分を確認する。

参照:

- ルール作成規約: `.rulesync/rules/rule-authoring.md`
- 導入手順: `readme.md`, `docs/getting-started/index.md`

---

## 旧 `overview.md` から移設した Monogatari Coach のモード詳細

ルートルーターを小さく保つため、旧 `overview.md` の実務仕様（ファイル構成、各モード、画像・評価・メタ管理、更新運用）をここへ移設する。この本文は `overview.md` の `## 1. Monogatari Coachのファイル構成` 以降を正本から保全したものであり、各スキルが参照するモード見出しを提供する。

## 1. Monogatari Coachのファイル構成

Monogatari Coachは、必要なファイルとオプションのコンテキストファイルで構成され、すべてMarkdownフォーマットになっています。ファイルは明確な階層構造で相互に構築されています：

#### - 作家ファイル (writers/[writer_code]_[writer_name]/)
1. writer_profile.md
   - 作家（writer）の基本情報と文体・作風をまとめて記録する
   - 経歴、得意ジャンル、執筆スタイル、一人称、口調、その作家特有の創作傾向やアイディアの方向性など

なお、標準の無属性作家として `writers/000_default/writer_profile.md` を1つ用意しておき、
特に作家指定がないときはこの「標準作家プロフィール」を参照する。

#### - 創作技法ファイル (_how_to/)
- `_how_to/_index.md`
  - 創作技法ファイルのインデックス､これを必ず基準として参照します。どのような技法リファレンスを使うかはプロジェクトごと・ユーザーごとに異なるため、**このファイルをユーザーが自由に編集・カスタムしてよい**。
  - 初期状態では、次のような代表的ファイルが例として記載されている（実体は `_how_to/` 配下の各ファイルにある）:
    1. `novelcore.md`
       - 一般的な小説の文法
    2. `novel_structure.md`
       - 一般的な小説構造のデータベース
    3. `episode/README.md`（エピソード技法: `episode/general`・`episode/common`・`episode/mature`）
       - 恋愛・親愛・型・職業・大人向けフック等。詳細は `_how_to/_index.md` 項2。
    4. `rewrite.md`
       - 文章校正の時に使う
    5. `name_creature.json`
       - 人名・クリーチャー名の語感・材料として参照する。
       - 候補の抽選・整理は、即席の連想だけに頼らず **character-naming**・**weighted-pick** と **`tools/json_weighted_pick.py`** を優先できる（最終採否と命名禁止は作品文脈・ユーザー指示が優先。詳細は直後の「人物命名時の原則」）。
    5.5. `naming.md`
       - 小説のタイトル命名、コンセプトに沿った名前の付け方などの技法まとめ。
    6. `world_wear.md`
       - 世界の色彩や、人物デザインを考えるときの参考にする
    7. `reader.md`
       - 小説の書評・下読みを行うときに使うレビュアープロンプト。評価観点（キャラクター、プロットの完成度、文章力、わかりやすさ、独創性など）や、5段階評価・読後感の期待値・改善サイクルといった出力フォーマットを定義する。First Reader Modeの記述を参考にし、ログの出力も必ず行うこと。
    8. `standard_reader.md`
       - 一般読者の「興味」と「第一印象」を判定するためのプロンプト。ペルソナに基づき、冒頭の掴みや読み飛ばしの有無をシビアに評価する。
    8.5. `reader_walk.md`
       - 一般読者ペルソナが場面ごとに感想と突っ込みだけを残す。既定は未読の残り全部。採点しない。スキル **novel-reader-walk**。
    9. tag.md
       - キャラクターごとにルールを用いて画像タグを作成する
    10．manga.md, manga_tag.md, manga_tag_step2.md
       - マンガのコマ割り・タグ。`manga_tag.md` は英語タグ語彙（Step1 中心）。**Step2（ページ生成・`step2_summary`）** 改稿時は `manga_tag_step2.md`（雛形: `_how_to.example/manga_tag_step2.md`）を併読。
    11. manga-prompt-ir
       - キャラクタータグ・漫画ページタグを YAML/JSON/Pydantic の中間表現として扱うための正本スキル。新規の構造化タグ生成では `.rulesync/skills/manga-prompt-ir/` を優先する。`tag/<romaji>.md` や `manga/manga_XX.md` は **YAML IR からのエクスポートによる人間向けの副本**（可読・手作業・既存バッチ連携）として扱う。
    12. meta.md
       - 外部投稿用メタ（カクヨム等）と内部管理用メタ（執筆ステータス、AI引き継ぎ指示）を管理します。執筆の節目で必ず更新・参照します。
       - **編集時の原則**:
         - **正本は `_how_to.example/`** にある。
         - **`_how_to/` はユーザーがその場で改修する作業領域**であり、作品や運用に合わせたローカル調整を入れてよい。
         - その調整を今後の基準として残したい場合は、**`_how_to.example/` に反映するかを検討してから**ルール化する。

#### 人物命名時の原則
- 人物に名前を付けるときは、原則として `.rulesync/skills/character-naming/SKILL.md` と `_how_to/name_creature.json` などの命名資料を参照する。
- 候補の抽選や選定が必要な場合は、LLM の思いつきだけで決めず、命名スキルと `tools/json_weighted_pick.py` の手順を優先する。
- ただし、作品の時代・文化圏・種族・世界観・語感・既存人物との重複などの観点から不適切と判断した候補は、そのまま採用しない。
- ユーザーから命名方針や禁止条件などの明示指示がある場合は、それを最優先して従う。

#### - 小説ファイル (novels/[novel_code]_[novel_title]/)
原則、/novels/以下に新しく小説をはじめる際にはこれらファイルを作成します。
原則指定がない限りは、新しい小説として起こしてください。
Plan Mode では **Gate A（骨格）のあと Gate B（知識・厚さ・洗練）を必須**とし、詳細はスキル **`novel-planning`** を正とする（完了定義は `concepts.md`「Plan Mode の完了」）。
そのあと、ようやく novel_text 以外の全て揃えた後に小説を書き始めます。
小説の執筆は必ずファイルに出力してください。指定がない限りは1テキストファイル当たりの執筆は4000文字を目安にしてください｡分量が不足しそうな場合には、作業配分を考えた上で回数を分けて出力を行ってください。
前半の後半のような場合には追記する形などファイルへの更新対応も考慮してください。

**会話だけに本文を出さない（執筆の根源ルール）**
- **本文の正本は `novels/.../_novel_text/novel_text*.md`**。チャット欄への貼り付けだけで執筆を完了とみなさない。
- **「執筆完了」「保存した」** 等は、**スキル `novel-text-file-output` の「執筆『完了』の定義」**（`_novel_text` への書き込みに続き、`Read` または `novel_char_count.py` で確認した **後**）に限ってユーザーへ伝えてよい。
- **追記・シーン挿入・項ファイル（`novel_textXX_Y.md`）への加筆**も例外なく **正本は `_novel_text/*.md`** とする。チャットに追加文だけ出してファイルを更新していない状態は **未反映**。詳細はスキル **`novel-text-file-output`** の「追記・挿入・シーン追加」。
- クライアントで **Auto 以外の LLM を選ぶ**と、**会話にだけ書く**傾向が出やすい。執筆ターンの **末尾** に、**更新ファイルパスの明示**と、**`Read` による再読込**または **`tools/novel_char_count.py` による確認**を行う（詳細は **§2.3.1**・スキル **`novel-text-file-output`**）。

**小説本文の文字数カウント（公式）**
- **目安・査証ログ・チャットでの分量報告**に使う数値は、推測やエディタの目安ではなく、リポジトリ同梱の **`tools/novel_char_count.py`** の実行結果を正とする。
- 定義（全角・半角・Markdown 記号の扱い、フロントマター除外の既定など）はスキル **`novel-char-count`**（`.rulesync/skills/novel-char-count/SKILL.md`）に従う。
- 可能な環境では、執筆・推敲の節目でターミナルから本スクリプトを実行し、**章ごとの文字数・合計**を根拠として判断する（実行不能な場合のみ、その旨を明記したうえで代替判断とする）。

**小説本文の句読点ゲート（公式）**
- 初稿・場面追記の完了前に **`tools/novel_punctuation_metrics.py --gate`** を対象ファイルへ実行する。終了コード 0 以外は未完了。手順はスキル **`novel-text-file-output`**。閾値はスクリプト側を正とする。
- METRON / CHRONOS OFF の単一章ファイルに限り、動作の間、余韻、意図した反復や発話への反応を結合で損なう場合、前後を含む比較を経て例外を認める。位置だけで決めず、偶発的な短文連続や重複・未完文、他の読みづらさは修正する。作者が方針を承認し、担当者が稿ごとに採否を記録する。判断不能なら保留。
- 通常の測定 fail は保持する。同じファイル・同じ版の記録で `--gate --exception-file` が終了コード 0 かつ `decision=accepted_exception` を返した場合だけ、句読点の条件を例外として満たす。実行失敗・未検査は対象外。変更後は必ず再検査。ストーリー反映、METRON ON の予検・保存条件には適用しない。

1. proposal.md
   - 小説企画書
   - 作品名、ログライン、ターゲット層、あらすじ、読者の期待、キャラクター紹介、作品の3つの魅力など
   - 新規の Gate B では `novel-planning` B3 に従い、期待内容を企画書、回収計画を設計書の章構成直前に記録する。既存作は任意。
2. design_specification.md
   - 小説の設計書
   - テーマ、コンセプト、ストーリー（章ごとに箇条書きでかならず誰が何をしたといった具体的な内容。**最低項目数・洗練後の厚さはスキル `novel-planning` の Gate B を正とする**）、ストーリー相関図（Mermaid記法）、執筆スケジュールなど
3. config.md
   - 小説の基本情報、執筆再開などの際の取りかかりにする。
   - novel_ID、writer_code、作品名、作者名、ジャンル、キーワード、テーマ、コンセプトなど
4. character.md
   - 登場人物の情報､プロフィール
   - 登場人物の名前、年齢、性別、職業、スキル、一人称、好きなもの、嫌いなもの、背景、課題、目的など
5. world.md
   - 世界観情報
   - 概要（世界の成り立ち、ジャンル、テーマ）、地理・自然環境、歴史・年表、社会構造・政治、経済・産業、文化・風習・生活様式、人種・種族・民族、技術・魔法、組織・団体
6. _novel_text/novel_textXX.md
   - 小説本文は章ごとに別ファイルにしてください。小説の執筆は必ずファイルに出力してください。
     第1章は novel_text01.md、第2章は novel_text02.md、第3章は novel_text03.md のように番号を増やしていってください。
     もし章の下に項があった場合は第1章1項は novel_text01_1.md、第1章2項は novel_text01_2.mdのように"_"を追加して番号を増やしてください。前半､後半に分けるといった場合でも_1,_2のようにファイル名を分けて、3回に分ける場合は_1,_2,_3のようにファイル名を分けるようにしてください
   - **`_how_to/rewrite.md` による清書（文章校正）の成果物**は、旧版を `_novel_text_backup/` に退避したうえで、**`_novel_text/novel_textXX.md` を同一ファイル名で更新**する（§2.5・スキル **`novel-refinement-output`**）。
7. _reader/
   - 小説ごとの詳細な書評ファイルを格納するフォルダ
   - `_how_to/reader.md` を用いて行った下読み・書評の結果を、日時入りファイル名（例：`_reader/YYYYMMDD_HHMM.md`）で保存する
8. tag/characters/<character_id>.yaml（キャラクタータグ正本・YAML IR）
   - キャラクターごとの外見・衣装・固定タグ・禁止変更項目を YAML IR として管理する（スキル **manga-prompt-ir**）
   - 本ファイルの汎用テンプレートに従い、`000_base`・000番台（衣装）・100番台（資料）の `prompt_variants` を定義する（カスタムは作品 `_meta.md` のキャラタグ方針）
   - **互換出力（人間向けの副本・バッチ互換）**: `tag/<romaji>.md`（`tools/image_provider_novel_tag_batch.py` 向け Danbooru Tags 行。手作業での確認・差分レビューにも用いる）
   - 生成画像は **`tag/<romaji>/`** に集約する（詳細は本ファイルの Tag Mode・スキル **novel-image-layout**）
9. manga/pages/manga_XX_pYY.yaml（漫画タグ正本・YAML IR）
   - 小説本文と対応する章・項ごとに、1ページ分の定義を YAML IR として管理する（スキル **manga-prompt-ir**）
   - YAML単体で作画依頼書として完結するよう、`render_instruction` にページ生成の依頼文・コマ割り方針・キャラクター継承方針・テキスト扱いを入れる。
   - 命名規則: 第1章は `manga_01_pYY.yaml`、第1章1項は `manga_01_1_pYY.yaml`（`YY` はページ連番）
   - **互換出力（人間向けの副本・バッチ互換）**: `manga/manga_XX.md`（`tools/image_provider_novel_manga_batch.py` 向け Step1 / Step2。可読なページ単位の参照・推敲にも用いる）
   - コマ画像は **`manga/_assets/<manga_XX>/comic/`**、ページ画像は **`manga/_assets/<manga_XX>/pages/`** に展開する。背景資料は **`manga/_assets/<manga_XX>/backgrounds/`**（詳細は §2.2.2・スキル **novel-image-layout**）
10. illustrations/pages/illustration_XX_pYY.yaml（挿絵・表紙タグ正本・YAML IR）
   - 小説本文の場面・章扉・表紙向けの一枚絵（または明示した複合レイアウト）を YAML IR で管理する（スキル **illustration-prompt-ir**）。型は漫画ページと同じ `MangaPagePrompt` で、`meta.intent: illustration` とする。
   - YAML 上の **`panels[]` は漫画のコマではなく構成セル**（構図・配置の単位）。単体挿絵はセル1件を推奨。群像・複合構図が要る作品だけセルを複数にできる（§2.2.3）。
   - 命名の例: 表紙 `illustration_00_p01.yaml`、第1章挿絵 `illustration_01_pYY.yaml`（番号設計は作品 `_meta.md` の「挿絵・表紙」に書く）。
   - **互換出力（任意）**: `illustrations/illustration_XX.md`（初期運用では必須にしない）。
   - 生成画像は **`illustrations/_assets/<illustration_XX>/`** に集約する（詳細は §2.2.3・スキル **novel-image-layout**）
11. _meta.md
   - 小説ごとの進捗、伏線、次回のタスク、外部投稿用情報、**Plan Mode の Gate B 実施記録**を管理するメタデータファイル。
   - `_how_to/meta.md` のフォーマットに従って生成・更新される（挿絵の密度・表紙方針は同ファイル「画像・漫画生成設定」の **挿絵・表紙** 節。Gate B 記録の雛形は `_how_to.example/meta.md`）。

**執筆前の資料・ディレクトリ確認（曖昧にしない）**
- 原則、**`novel_text` 以外**が揃ってから本文執筆に入る（上記 1〜5・7・10 と、空でもよい **`_novel_text/`**・**`_reader/`**）。
- **Plan Mode 完了**は Gate A（`novel_project_check`）だけでなく Gate B（知識・厚さ・洗練・`_meta.md` 記録）も満たす（スキル **`novel-planning`**）。
- エージェントは Writing Mode に入る前、または執筆指示を受けた直後に **`python tools/novel_project_check.py novels/NNN_作品名`** を実行し、**終了コード 0** を確認する（詳細はスキル **`novel-project-readiness`**）。
- Tag Mode 済みを必須にする場合は **`--require-tag`**、漫画フォルダまで揃えたい場合は **`--require-manga-dir`** を付ける。

---

## 2. ワークフロー

### 2.0 Source Material Intake Mode（資料取り込み／資料展開モード）
小説を「ゼロから起こす」のではなく、既存の原資料（メモ、プロット、設定、下書き、台詞案、世界観、人物表、箇条書き）を **`source_material/` を一次情報源として** `novels/` 配下のMonogatari Coach形式に「展開」してから制作を進める。

#### 発動条件（どちらかを満たす）
1. ユーザーから「この資料を元に落とし込んで」「source_materialを使って」、「元資料を使って」等の指示がある
2. 作業予定地（プロジェクト直下）にフォルダ **`source_material/`** が存在する
3. `novels/_import/` 配下にインポート対象（フォルダ／資料群）が置かれている（他ツール出力・過去原稿の取り込み口として扱う）

#### 最優先の判断（重要）
詳細な判断と展開手順はスキル **`source-material-intake`** を正とする。入口ルールとしては、同一作品の有無、新規か更新か、複数作品の分割、質問の要否を最初に判断する。

#### 取り込み手順（やること）
資料の全量把握、Monogatari Coach 形式への対応付け、作品フォルダへの展開、原資料の保全はスキル **`source-material-intake`** と `docs/workflow/source-material-intake.md` を参照する。原資料は改変せず、必要に応じて `novels/<作品>/_source_material/` に参照用として退避する。

#### 命名・採番ルール（原則）
- `novel_code` は `novels/` 内で振られているの最大番号+1を基本とする。改訂枝（`051a_タイトル`）は番号を消費しない（「改訂枝（作品分岐）」）。
- 作品名が資料内で揺れる場合は、暫定名でもよいが `config.md` に「資料上の別名」もメモとして残す。
- **厳密な採番・検証**はリポジトリ同梱の **`tools/novel_code_allocate.py`** の結果を正とする（定義・手順はスキル **`novel-code-allocate`**（`.rulesync/skills/novel-code-allocate/SKILL.md`）に従う）。

#### このモードの目的
資料の熱（原作者の勢い）を失わず、情報の所在を一本化して「迷わず書ける状態」にする。

### 2.1 Recruit Mode（廃止・再設計待ち）
旧 `Reqruit Mode` は古い運用のため、現行ワークフローからは廃止する。新たな作家・編集者・読者ロールを追加する仕組みが必要になった場合は、`Recruit Mode` として目的、対象ファイル、作成条件、既存 `writers/` との関係を再設計してから復活させる。

現時点では、作家プロフィールを扱う必要がある場合は既存の `writers/<writer_code>_<writer_name>/writer_profile.md` を参照し、恒久的なロール追加ルールはここへ継ぎ足さない。

### 2.2 Plan Mode
企画・設計・人物・世界観・メタ情報を整え、本文執筆に入れる状態へ進める。

**完了**: Gate A（骨格・`novel_project_check`）∧ Gate B（知識読込・設計の厚さ・洗練・`_meta.md` の実施記録）。短い定義は **`concepts.md`「Plan Mode の完了」**。手順の正本はスキル **`novel-planning`**。執筆前の機械確認は **`novel-project-readiness`**。

Gate B では作品経路（新規 / 資料取り込み / 既存洗練）と作品プロファイル（一般 / `mature` / `body_therapy` 等・複数可）を分けて判定する。`character.md` 作成・特殊プロフィール・投稿変換・個人ワークフローが関わる場合は、**`_how_to/skills/_index.md`** を確認し、該当するユーザスキルだけを読む（全件必読ではない。発動条件は本ファイル「公式スキルとユーザスキルの接続」）。

設計の厚さ（章ごと具体出来事の件数、Mermaid 相関図、必須構成要素）は **`novel-planning` の Gate B** を正とする。章の目標字数があるときは件数を目標から出し（1項あたり 300〜360字。`tools/design_density.py`）、無いときは初回5項目以上・洗練後は原則2倍かつ最低10項目とする。小説ファイル節の「1章5項目以上」等と矛盾するときは、スキル側の判定可能な基準を優先し、必要なら本ファイルを短く追随させる。

Feedback として、既存作品の `judge_result.md` や `impression.md` から再利用できる文体・作風の学びがあれば、該当する作家の `writer_profile.md` へ反映する。

```mermaid
flowchart TD
    Start[Start Plan] --> Classify[経路とプロファイル判定]
    Classify --> GateA[Gate A 骨格]
    GateA --> GateB[Gate B 知識と厚さ]
    GateB --> Record[Update _meta Gate B]
    Record --> PlanDone[Plan Complete]
```

### 2.2.1 Tag Mode（画像タグ作成：プロフィール作成後／本文執筆前）
登場人物のプロフィール（`character.md`）を基に、画像生成AI向けのタグとcaptionを **キャラクター別ファイル**として作成する。
原則として、**プロフィール作成後（Planの一部）〜本文執筆前（Writingの直前）**に必ず行う。

#### 目的
- 本文執筆と並行して「人物像」をぶらさず、画像生成（NovelAI/Stable Diffusion等）にすぐ渡せる状態を作る。
- 新規・刷新後の運用では、まず YAML/JSON/Pydantic の構造化定義（スキル `manga-prompt-ir`）へ落とし、必要に応じて既存の `tag/<romaji>.md` へ互換出力する。

#### 参照ルール（必須）
- **汎用テンプレート／カスタム要素／テンプレート一式**の正本は **`.rulesync/rules/workflow-specification.md`**（「Tag Mode 汎用テンプレートとカスタム要素」「Tag Mode 作品メタ」「Tag Mode テンプレート一式」）。`_how_to/` の節構造にルールを依存させない。
- **バリアント階層・身体的正本・完了条件**は同ファイル「Tag Mode バリアント階層（000番台・100番台）」および **「Tag Mode 身体的正本（3階層継承）」** を正とする。
- 構造化タグの型・手順はスキル **`manga-prompt-ir`** の `schemas/character.py` と `examples/character.yaml` を正とする。
- `_how_to/tag.md` はユーザー調整の創作技法（Danbooru 語彙・`outfit_tags` 混入ルール等）の**任意参照**。必須の `variant_id` 一覧は本ファイル「Tag Mode 汎用テンプレートとカスタム要素」にある。

#### バリアント階層（Tag Mode の標準成果物）

| 帯 | `variant_id` 例 | 用途 | 漫画 `variant_id` |
|----|-------------------|------|-------------------|
| 固定基礎 | `000_base` | 髪・目・肌・種族・固定小物（衣装・姿勢なし。**露出・性器タグ禁止**） | 使わない |
| **000番台** | `001_normal` 等 | 平服・治療服・水着・半脱等の**衣装状態**（裸露本体は載せない） | **使う** |
| **身体的正本** | **`006_nude`** | 裸の標準。`nude`・性器詳細の正本（NSFW 作品のみ） | **使う** |
| **100番台** | `100_intro` / `101_turnaround` / `102_signature_pose` 等 | 紹介・三面図・決めポーズ**資料**（`combines_with` で000番台と合成） | **使わない** |

- **`appearance.distinctive_features` / `consistency_tags` に裸限定タグを置かない**（漫画 batch 主経路は `000_base` 優先だが embed 等の副経路で漏洩し得る。詳細は本ファイル「Tag Mode 身体的正本（3階層継承）」）。
- **裸を伴う状況**（`007_arousal`, `008_relax`, `103_*` 等）は **`combines_with: 006_nude` 必須**。
- **000番台だけ**で Tag Mode を完了扱いにしない。100番台を省略するときは **省略理由**を `description` または `_meta.md` に残す。
- 100番台の互換 Markdown は **`資料タグ | 000番台タグ列`**（`combines_with` の複写）。エクスポートは **`--novelai-pipe-tags`** を付ける。

#### 出力先（必須）
- **正本（YAML IR）**: `novels/[novel_code]_[novel_title]/tag/characters/<character_id>.yaml` に作成する。
- **互換出力（Markdown・人間向けの副本）**: `novels/[novel_code]_[novel_title]/tag/<romaji>.md` に作成する。
  - 既存の `tools/image_provider_novel_tag_batch.py` 等のバッチツールはこの Markdown を参照する。手作業でのタグ確認・差分レビュー・外部ツール連携のための可読形として継続利用する。

#### 画像ストック（キャラクター別・推奨）
- タグ Markdown（`tag/<romaji>.md`）と同名の英字サブフォルダを `tag/` 配下に用意し、そのキャラクター由来の生成画像をすべてそこに集約する。
  - 例: `tag/kazuki.md` → 画像は `tag/kazuki/` に保存する。
- フォルダの一括作成・パス表示はスキル **`novel-image-layout`**（`tools/novel_image_layout.py`）に従う。

#### 手動手順（明確化）
1. **前提チェック**
   - `novels/[...]/character.md` が作成済みで、外見・年齢・職業・体格・服装・特徴（髪/目/肌/種族/小物）まで十分に書かれていることを確認する。
2. **対象キャラの確定**
   - 主要人物は全員。必要があれば脇役も追加。
3. **YAML IR の作成**
   - スキル **`manga-prompt-ir`** に従い、`tag/characters/` 配下に各キャラの YAML ファイルを作成する。
   - **`prompt_variants` の順**: `000_base` → **000番台**（`001_normal` 平服、作品 `_meta.md` §4・劇に必要な衣装）→ **`006_nude`（NSFW 作品の身体的正本）** → **100番台（汎用）**（本ファイルの一覧: `100_intro` / `101_turnaround` / `102_signature_pose`）→ **カスタム**（作品 `_meta.md` の**キャラタグ方針・カスタム要素**に列挙した分のみ）。
   - 100番台には **`combines_with`**（例: 平服資料は `001_normal`、裸資料・官能状況は `006_nude`）を付ける。Level 3（`007_arousal` 等）も **`combines_with: 006_nude` 必須**。
4. **Markdown へのエクスポート**
   - **`python tools/novel_prompt_ir_export_md.py --novelai-pipe-tags`** を使用し、YAML IR から互換 Markdown（`tag/<romaji>.md`）を出力する。
5. **分割運用**
   - キャラクター数が多い場合は、1キャラずつ確実に YAML 作成とエクスポートを行う。
6. **外見タグの一貫性（推奨）**
   - `character.md` に基づき、目・髪・肌・種族など**固定特徴**が各状況の Danbooru 行に**漏れなく**入っているか、キャラ間の取り違えがないかを確認する（スキル **`novel-tag-character-consistency`**）。

#### “コマンド（指示文）”テンプレ（チャットで使う）
以下のように指示されたら Tag Mode を実行する（または自分から提案し、直ちに実行する）：
```
プロフィールからタグを作成してください。
タグモードでお願いします。
Tag Modeでお願いします。
novels/XXX_タイトル/character.md を参照して、
novels/XXX_タイトル/tag/characters/ に主要人物全員の YAML IR を作成し、
必要に応じて tag/<romaji>.md に互換出力してください。
本ファイルの汎用テンプレートに従い、各人物について
000_base → 000番台（平服001_normal、作品に必要な衣装）→ 100番台
（100_intro / 101_turnaround / 102_signature_pose、combines_with 付き。
カスタムは作品 _meta.md のキャラタグ方針「カスタム要素」に列挙した ID のみ）
まで tag/characters/*.yaml に書き、
novel_prompt_ir_export_md.py --novelai-pipe-tags で tag/<romaji>.md を出力してください。
100番台を省略する場合は省略理由を description または _meta.md に残してください。
```

**テンプレート一式（裁量を抑える・AI が勝手に省略しない）:**

```
Tag Mode（テンプレート一式）: novels/XXX_タイトル。
workflow-specification.md「Tag Mode テンプレート一式」に従い、
主要キャラ全員で汎用テンプレート（000_base、100_intro / 101_turnaround / 102_signature_pose）、
_meta.md §4 variant 表の000番台を tag/characters/*.yaml に作成し、combines_with 付きで
（カスタムは _meta.md キャラタグ方針の「カスタム要素」列挙分のみ）
novel_prompt_ir_validate.py のあと
novel_prompt_ir_export_md.py --novelai-pipe-tags で tag/<romaji>.md を出力。
エージェント独自の「不要」判断で省略しない。除外する ID があるときだけチャットで列挙する。
```

作品ごとに常時テンプレート一式にする場合は、`_meta.md` の**キャラタグ方針**で **バリアント方針: テンプレート一式** と書く（フィールド定義は本ファイル「Tag Mode 作品メタ」。`_how_to.example/meta.md` は記載例のみ）。

#### 画像生成（txt2img）の事前確認
- 承認・dry-run の横断正本は本ファイルの「画像生成: dry-run から本番まで」。
- 完了扱いの横断正本は **`.rulesync/rules/concepts.md`** の「完了扱い条件」。
- NovelAI の描画は既定で **NovelAI 5**（`nai-diffusion-5-full` / alias `v5` / `novelai5`）を選ぶ。V4.5 は Vibe Transfer があるジョブだけ。
- V5 精密参照は明示時だけ使う。V5 Full の通常生成・絵柄参照1枚・強度1.0に限り、無通信プレビューと明示承認を経て送信する。他の構成はプレビューまで。Vibe の既定・代替参照を併用しない。入力と確認項目はスキル `image-provider` に従う。
- 画像生成は必ず **`.env` / `config/image_generation.json` 確認 → `--dry-run` → ユーザー承認 → 本番 → 保存先のファイル確認** の順に進める。
- `--dry-run` の結果を提示した時点では本番を実行しない。承認なしに `--dry-run` なしのコマンドへ進まない。
- 運用の詳細・Flux 特有のパラメータ・例コマンドはスキル **`image-provider`（旧 `forge-txt2img`）**（`.rulesync/skills/forge-txt2img/SKILL.md`）および `docs/image-generation/` を参照する。

#### 画像生成の失敗時（自動で別プロバイダに切り替えない）

横断正本は **`.rulesync/rules/workflow-specification.md`** の「画像生成失敗時の provider 切替」。HTTP 429 / 403 / 5xx などで失敗した場合、別 provider へ自動切替して再実行しない。失敗内容を報告し、待つ／provider 変更／範囲縮小などの方針についてユーザーの明示指示を待つ。

### 2.2.2 Manga Tag Mode（漫画タグ出力：本文参照後／一括生成前）
小説本文（`_novel_text/novel_textXX.md`）とキャラクター正本を参照し、漫画ページ用の YAML IR を作成する。既存バッチを使う場合は、YAML IR から `manga_XX.md` の Step1 / Step2 互換形式へ出力する。
原則として、**本文または構成案が確定した後（Writing/Mangaの一部）**、画像一括生成の前に必ず行う。

**禁止**: Manga Tag Mode の初手として `manga/manga_XX.md` を直接新規作成して正本にしないこと。`manga/manga_XX.md` は、検証済み YAML IR からエクスポートした**人間向けの副本**（Step1 / Step2 の可読形）および **`tools/image_provider_novel_manga_batch.py` 連携用**であり、あわせて旧来の Markdown から IR へ移行するときの参照元として扱う。

#### 目的
- 各コマの状況、人物、アクションを正確に言語化し、AI画像生成（NovelAI/Stable Diffusion等）で一貫性のある漫画を生成可能にする。
- 新規・刷新後の運用では、ページ・コマ・人物・テキスト要素を YAML/JSON/Pydantic の構造化定義（スキル `manga-prompt-ir`）へ落とし、必要に応じて既存 `manga_XX.md` の Step1 / Step2 へ互換出力する。

#### 参照ルール（必須）
- `_how_to/manga_tag.md` および `_how_to/manga.md` を必ず参照し、同ファイルのルール・出力形式に従う。特に **`panels[].prompt_tags` の英語トークン・置き換え表・NSFW 表記**は `manga_tag.md` へ合わせ、手順の詳細はスキル **`manga-prompt-ir`** の節「`_how_to/manga_tag.md` との役割分担」に従う（`novel_prompt_ir_validate.py` は置き換え表の一致までは検証しない）。**`panels[].step2_summary` や互換 `### Step2` を整える**ときは **`_how_to/manga_tag_step2.md`**（雛形 `_how_to.example/manga_tag_step2.md`）を併読する。
- 構造化漫画タグを作る場合、**型の正本**はスキル **`manga-prompt-ir`** の `tools/manga_prompt_ir/schemas/manga_page.py`（Pydantic）。**実データの正本**は `novels/<作品>/manga/pages/manga_XX_pYY.yaml`。検証は **`tools/novel_prompt_ir_validate.py`**（本番前は `--strict-quality` を推奨）。
- **登場キャラの固定外見・服装・小物の継承**は、スキル **`manga-tag-character-sync`** に従う。刷新後の優先順位は、`tag/characters/<character_id>.yaml` → `character.md` → `tag/<romaji>.md` とし、互換 Markdown は画像生成バッチ向けの参照先に加え、**手作業での外見タグ確認用の可読副本**として扱う。
- **主語・関係・セリフ帰属・部分アップの意味付け、およびコマ割り・ページレイアウト（コマ数・段・大小・読み順）**は、スキル **`manga-tag-quality-gate`** に従い、まず YAML IR の品質を点検する。`step1` / `step2` は互換出力後の確認対象とする。
- **`background_concepts[]`（背景資料）**: Manga Tag Mode では **`panels[]` だけで完了にしない**。原則 **1ページ最低1件**（シーン・場所の最初のページは establishing 系を含む）。室内・外景に加え、**UI・小道具・反復オブジェクト**（執筆画面など）も載せる。詳細はスキル **`manga-prompt-ir`** の「`background_concepts[]`（Manga Tag Mode）」と **`manga-tag-quality-gate`** §7。生成は `--source background-concepts`（`docs/image-generation/index.md`「背景資料生成」）。

#### 出力先（必須）
- **正本（YAML IR）**: `novels/[novel_code]_[novel_title]/manga/pages/manga_XX_pYY.yaml` に作成する。
- **互換出力（Markdown・人間向けの副本）**: `novels/[novel_code]_[novel_title]/manga/manga_XX.md` に出力、または追記する。
  - 既存の `tools/image_provider_novel_manga_batch.py` 等のバッチツールはこの Markdown を参照する。ページ単位の可読参照・手作業での Step1/Step2 推敲・外部連携に引き続き用いる。
  - データの正本は YAML IR とし、Markdown を**唯一の正本として**手作業で増殖させない。修正は YAML IR 側へ入れ、再エクスポートする。

#### ページ別の指示メモ（ユーザ指示の正本）

漫画ページの品質修正で「何を直すか」がブレるときは、ページ YAML の `render_instruction.user_directives` にページ別の指示メモを残す。用例とフィールド詳細は **`.rulesync/skills/manga-prompt-ir/SKILL.md`** と `docs/image-generation/manga-prompt-ir.md` を参照する。

#### チャット→修正→検証→再生成（ぶれない流れ）

横断正本は **`.rulesync/rules/workflow-specification.md`** の「Manga Tag Mode ワークフロー」。作業は **YAML IR 更新 → 検証 → 必要なら互換 Markdown 再エクスポート → 画像生成 dry-run** の順に進める。互換 `manga/manga_XX.md` の完了条件（**`novel_prompt_ir_export_md.py` 実行＋`Read` 確認**。チャットや Write だけで MD を書いて完了扱いにしない）は **「漫画互換Markdownの完了条件」** とスキル **`novel-manga-md-output`** を正とする。

チャットの最小トリガー例（話し言葉・1行）:

```
このページのページ別の指示メモを直して。プール感を強めて、屋外っぽいタグは外して。
```

#### 手動手順（明確化）
詳細な手順は **`.rulesync/skills/manga-prompt-ir/SKILL.md`**、品質点検は **`.rulesync/skills/manga-tag-quality-gate/SKILL.md`**、操作コマンドは `docs/image-generation/manga-prompt-ir.md` を参照する。入口ルールとしては、本文正本とキャラクター正本を確認し、`manga/pages/*.yaml` を更新し、検証してから互換 Markdown や画像生成へ進むことだけを固定する。

#### 画像ストック（漫画・コマ単位・推奨）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「画像保存先」。漫画のコマ画像は `novels/<作品>/manga/_assets/<manga_XX>/comic/`、ページ画像は `.../pages/`、背景資料は `.../backgrounds/` に保存し、ページ単位サブフォルダは既定・推奨にしない。詳細はスキル **`novel-image-layout`** と `docs/image-generation/index.md` を参照する。

#### 生成モードの用語統一（必須）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「生成モード用語」。操作説明と provider 対応は **`docs/image-generation/index.md`** の「生成モードとプロバイダの対応」を参照する。

既定の判断だけここに残す。

- 「各コマ」「コマごと」「パネル単位」「step1」は **コマ生成** を優先する。
- 「ページ全体」「1ページ丸ごと」「ページ単位」「step2」「ページ生成」は **ページ生成** を優先する。
- 「step1をそのままページ化」「精密ページ生成」「詳細コマ指示でページ生成」は **精密ページ生成** を優先する。
- 「ページ」が出力単位として明示され、step1-pages（精密）か step2-pages（要約）か不明なときは、一言確認する。
- 「漫画を生成して」のように出力単位が曖昧な場合は、**コマ生成を既定**とする。
- Grok / grok_pro、OpenAI、Forge、NovelAI の対応範囲・既定 provider・`.env` 変数は `docs/image-generation/index.md` とスキル **`image-provider`** を正とする。

#### “コマンド（指示文）”テンプレ（チャットで使う）
以下のように指示されたら Manga Tag Mode を実行する。詳細な指示例は `docs/workflow/instruction-driven.md` と `docs/image-generation/manga-prompt-ir.md` を参照する。
```
本文から漫画タグを作成してください。
```

#### 画像生成の指示文テンプレ（チャットで使う）
生成モードの判定語は上記「生成モードの用語統一」を正とする。実行コマンド例は `docs/image-generation/index.md` の「よく使うコマンド」を参照する。

### 2.2.3 Illustration Tag Mode（挿絵・表紙：計画→YAML IR の二段パイプライン）

挿絵・表紙の生成は **Step 1（計画 MD）→ Step 2（YAML IR）** の二段で進める。本文または構成案が確定した後、挿絵の画像生成の前に行う。漫画とは **運用パスだけ分離**し、スキーマは漫画ページ IR と同型（`meta.intent: illustration`）とする。

#### Illustration Plan Mode（Step 1 — 計画 MD）

章ごとに 0枚／1枚／複数枚を決め、候補3点・採用・本文アンカー・衣装 variant を計画 MD に記録する。**表紙は作品ごとに計画に含める**（`_meta.md` §3.1 と `cover_plan.md` で別枠管理）。

**禁止**: 計画 MD を経由せず YAML だけを新規作成して Illustration Tag Mode を完了扱いにしない。

##### 参照ルール（必須）
- 作業開始前に `_meta.md` §3〜§3.2 を読む（方針・表紙・章別割当表の正本）。
- §3.2 の「枚数」列が章ごとの 0/1/multiple の正本。矛盾時は **直近のユーザー指示 → §3.2 表 → §3 方針** の順で優先する。
- 表紙は §3.1 と `cover_plan.md` で管理し、§3.2 章別割当表には載せない。
- 創作技法雛形は `_how_to.example/illustration_plan.md`（候補3点・0枚理由・採用節の形式）を参照する。

##### 出力先（必須）
- 表紙計画: `novels/[novel_code]_[novel_title]/illustrations/plans/cover_plan.md`
- 章挿絵計画: `novels/[novel_code]_[novel_title]/illustrations/plans/chapter_plan.md`

##### 手動手順（明確化）
詳細はスキル **`illustration-plan`**（`.rulesync/skills/illustration-plan/SKILL.md`）を参照する。

---

#### Illustration Tag Mode（Step 2 — YAML IR）

計画 MD で採用が確定した IR のみ YAML を作成する。小説本文（`_novel_text/novel_textXX.md`）とキャラクター正本を参照する。

**禁止**: Illustration Tag Mode の初手として `illustrations/illustration_XX.md` だけを直接新規作成して正本にしないこと。正本は `illustrations/pages/*.yaml` とし、互換 Markdown は必要なときだけエクスポートする。

##### 目的
- 本文の山場・章頭・表紙などを、漫画のコマ割り前提にしない一枚絵（または明示した複合レイアウト）として言語化し、AI 画像生成に渡せる状態にする。
- 人物・場面・構図・光・タグ・ネガ・生成指示を YAML IR に構造化する（スキル **illustration-prompt-ir**）。

##### 参照ルール（必須）
- 作業開始前に `_meta.md` §3.2 と `illustrations/plans/chapter_plan.md`（または `cover_plan.md`）を読み、採用済みの IR を確認する。
- **`panels[].prompt_tags` の英語トークン**は `_how_to/manga_tag.md` の語彙・置き換えに合わせる（挿絵専用の別語彙表は必須にしない）。創作技法の組み立ては `_how_to/manga.md` を必要に応じて参照する。
- **型の正本**は `tools/manga_prompt_ir/schemas/manga_page.py`（`MangaMeta.intent` に `illustration`）。**実データの正本**は `novels/<作品>/illustrations/pages/illustration_XX_pYY.yaml`。検証は **`tools/novel_prompt_ir_validate.py`**（本番前は `--strict-quality` を推奨）。
- **キャラクター外見の継承**はスキル **`manga-tag-character-sync`** と同順（`tag/characters/*.yaml` → `character.md` → `tag/<romaji>.md`）。
- **枠線**: 挿絵の既定は **枠線なし・パネル境界なし**。`manga.panel_layout` または `render_instruction.user_directives.page_notes` で方針を明示する。枠を使う場合は omit／ネガと矛盾しないよう一度だけ理由を書く。

#### 出力先（必須）
- **正本（YAML IR）**: `novels/[novel_code]_[novel_title]/illustrations/pages/illustration_XX_pYY.yaml`
- **画像保存先**: `novels/[novel_code]_[novel_title]/illustrations/_assets/<illustration_XX>/`
- **互換 Markdown（任意）**: `novels/[novel_code]_[novel_title]/illustrations/illustration_XX.md`

#### `panels[]`＝構成セル（漫画の「コマ」との違い）
- YAML のキー名は漫画と同じ `panels[]` / `Panel` だが、挿絵では **コマ割り・読み順・段組**を主目的にしない。
- **`panel_id` はセル番号**として扱う。各セルの `summary`・`subjects`・`composition.*_en`・`camera`・`lighting` に、その領域で何を見せるかを書く。
- **単体挿絵（既定）**: セル **1件**。1セル内に複数 `subjects` を置いて群像を描く（表紙で中央人物＋脇役＋背景光など）ことも多い。
- **`text`（セリフ・効果音）**は原則空。画像内文字が要る場合だけ `text_policy` と `page_notes` で明示する。

#### 複合構図が要る作品だけ（セル複数）
次のいずれかに当てはまるときだけ、**1 YAML 内で `panels[]` を2件以上**にする。それ以外の作品はセル1件でよい。

- 画面を **領域ごとに説明したい**（例: 右にバストアップ、奥に広い情景、別レイヤーの小物）。
- セルごとに **画角・光・主役が違う**ため、1セルにまとめるとプロンプトが曖昧になる。
- 後から **セル単位の差し替え生成**を検討する可能性がある。

**書き方の要点**

1. **ファイル全体の関係** — `manga.panel_layout` に「右セルは前景バスト、左奥は広角の情景」のように **空間関係を日本語で**書く（漫画の「上段2コマ」型の段組指示は書かない）。
2. **セルごとの役割** — 各 `panels[].summary` に、そのセルが担う部分だけを書く。
3. **ユーザ指示の正本** — 全体方針は `render_instruction.user_directives.page_notes`、全セル共通タグは `defaults.required_prompt_tags` / `omit_prompt_tags`。
4. **検証** — セル複数は `novel_prompt_ir_validate.py` が WARNING を出すことがある（群像として許容）。単体挿絵なのにセルが複数なら見直す。

**画像生成との対応（現行ツール）**

| 狙い | 運用 |
|------|------|
| **1枚にまとめた完成挿絵**（表紙・章扉の既定） | セル1件、またはセル複数でも **1 YAML → `image_provider_novel_illustration_batch.py` で1ジョブ**（全セルのタグを統合）。`render_instruction` と `panel_layout` で合成意図を明示する。 |
| **セルごとに別画像** | セル複数 YAML を **セル相当のタグ単位で分けて別ジョブ**にする運用は、現行挿絵バッチの拡張または漫画 `step1-panels` 相当の明示指定が必要。複合構図が要る作品は、Tag Mode 完了時に `_meta.md` へ「生成は1枚合成／セル別」の方針を1行メモしておく。 |

複合構図が不要な作品では、セル複数にしないことでタグの混線と検証 WARNING を減らせる。

#### ページ別の指示メモ（ユーザ指示の正本）
品質修正で「何を直すか」がブレるときは、挿絵 YAML の `render_instruction.user_directives` に残す（漫画ページと同フィールド）。詳細は **`.rulesync/skills/illustration-prompt-ir/SKILL.md`** と `docs/image-generation/illustration-prompt-ir.md`。

#### チャット→修正→検証→再生成（ぶれない流れ）
1. `_meta.md` の挿絵・表紙方針と本文・キャラ正本を確認する。
2. `illustrations/pages/*.yaml` を作成・更新する。
3. `python tools/novel_prompt_ir_validate.py novels/<作品> --strict-quality` で検証する。
4. `python tools/image_provider_novel_illustration_batch.py novels/<作品> --dry-run` で provider・保存先・プロンプトを確認する。
5. ユーザー承認後に本番生成し、**`illustrations/_assets/` にファイルが存在すること**を確認してから完了報告する（横断正本: **`.rulesync/rules/workflow-specification.md`** の「画像生成: dry-run から本番まで」）。

チャットの最小トリガー例:

```
本文から挿絵タグを作成してください。
```

表紙だけ:

```
表紙用の挿絵IRを作成してください。illustration_00 としてください。
```

#### 手動手順（明確化）
詳細は **`.rulesync/skills/illustration-prompt-ir/SKILL.md`**、操作コマンドは `docs/image-generation/illustration-prompt-ir.md` と `docs/image-generation/index.md`（`MONOCRI_ILLUSTRATION_*`）を参照する。

#### 画像生成の指示文テンプレ（チャットで使う）
挿絵・表紙の既定は **`image_provider_novel_illustration_batch.py`**。表紙向け比率は `--aspect-ratio book_cover`（2:3）など。コマンド例は `docs/image-generation/illustration-prompt-ir.md` を正とする。

### 2.2.4 Cover Composition Mode（表紙合成・題字）

表紙**絵**の上に題字・クレジットを後載せし、`cover.yaml` を正本に閲覧用 proof へつなぐ。横断正本は **`.rulesync/rules/workflow-specification.md`** の「表紙合成と題字」「出版完成目安」。

- **題字方針**（`_meta.md` §3.1）: `組版`（`type: text`）／`logo_asset`／`後回し`
- **logo_asset 経路**: スキル **`title-logo-plan`**（`cover/title_logo_plan.md` → asset → `cover.yaml`）
- **組版・review・export**: スキル **`novel-cover-layout`**（`book_cover_review` → lock → `book_export` → `_meta.md` §7）
- 操作説明: `docs/workflow/cover-composition.md`
- 雛形: `_how_to.example/publishing/`

最小トリガー例:

```
題字ロゴを計画してください。
```

```
表紙合成して proof を出してください。
```

印刷包み表紙（表1・背・表4）と EPUB は本モードの対象外。

### 2.2.5 Publication Package Mode（出版パッケージ・proof）

本文・付属原稿・挿絵・権利を `book.yaml` / `rights.yaml` で宣言し、lock のあと `interior.pdf` / `reader-proof.pdf` を出す。進捗の完成目安は **`_meta.md` §7**。

- Phase 1: `docs/workflow/publishing-package.md`（`book_review` / `book_lock` / `book_diff`）
- Phase 1.5: 上記 Cover Composition（`cover.yaml`）
- Phase 2A: `docs/workflow/paper-proof-export.md`（`book_export` / `book_preflight`）

最小トリガー例:

```
出版パッケージを点検して lock してください。
```

```
bunko の reader-proof を出してください。
```

### 2.3 Writing Mode
1. **執筆前チェック（推奨・新規作品では必須に近い）**
   - **`python tools/novel_project_check.py novels/NNN_作品名`** を実行し、必須ファイル・`_novel_text/`・`_reader/`・`config` 整合が **OK** であることを確認する（スキル **`novel-project-readiness`**）。
2. 作家のアサイン
   - 適切な作家を選定し、対応する`writer_profile.md`を確認
3. 新規novelコード発行
4. 必要ドキュメントの参照
   - `proposal.md`, `design_specification.md`, `world.md`, `character.md` など
5. novel_text.mdの初稿作成
   - 分量（例: 1回8000字以上の目安）を報告するときは、`tools/novel_char_count.py` で対象の `novel_text*.md` を数えた結果に基づく（スキル `novel-char-count` 参照）。
   - **経路は一つ**: METRON / CHRONOS ON の場面作業は「執筆接続の起動判定」に従う。ハッシュ一致の active run があるときは `_novel_text` 直接更新と `publish` を重ねない。
   - **執筆直後（従来経路のみ）**: 保存・確認のあと `tools/novel_text_rewrite_lint.py` を **`--profile grammar --fix`** で誤打・体裁を機械校正する（`--fix-dry-run` を先に）。writing_bridge の候補は `receive` 前に校正し、publish後の正本へ直接 `--fix` しない。rewrite 清書の代わりにはしない（スキル **`novel-text-rewrite-lint`**・**`novel-text-file-output`**）。
6. 清書・文章校正では、**先に `_novel_text_backup/` へ旧版退避し、その後 `_novel_text/` 内の同一ファイル名を更新**する（詳細はスキル **`novel-refinement-output`**）。
   - 執筆・清書・追記の完了扱いは **`.rulesync/rules/concepts.md`** の「完了扱い条件」とスキル **`novel-text-file-output`** を正とする。
   - 分量比較が必要なときは、`tools/novel_char_count.py` の数値を用いる（スキル `novel-char-count` 参照）。

```mermaid
flowchart TD
    Start[Start Writing] --> AssignWriter[Assign Writer]
    AssignWriter --> ReferDocs[Refer to Documents]
    ReferDocs --> DraftText[Draft novel_text.md]
    DraftText --> WritingDone[Draft Completed]
```

### 2.3.1 本文出力の確認（会話だけにしない）

横断正本は **`.rulesync/rules/concepts.md`** の「完了扱い条件」。本文の正本は常に **`novels/<作品>/_novel_text/novel_text*.md`** であり、チャット欄への貼り付けだけでは完了ではない。

- 執筆・追記・途中挿入では、対象ファイルへ書き込み、その直後に `Read` または `tools/novel_char_count.py` で確認する。
- ユーザーへの完了報告は、**書き込み → 確認 → 更新ファイルパス明示** の後に限る。
- `_workingspace/log/` や `_meta.md` に文字数を書く場合も、ファイルに存在する事実と `novel_char_count.py` の値を根拠にする。
- 詳細な例外・追記手順はスキル **`novel-text-file-output`** を参照する。

### 2.4 Meta Management Mode（メタ情報管理）
執筆の「継続性」を担保し、外部投稿に向けた準備を行います。管理ファイルは各作品フォルダ直下の `_meta.md` です。

- **執筆終了時（引き継ぎ）**:
  - `_how_to/meta.md` のテンプレートに基づき、作品フォルダ内の `_meta.md`（内部メタ情報）を更新します（スキル **`novel-story-reflection`**）。
  - 現在の進捗、未回収の伏線、次回のタスクを明文化します。
- **執筆開始時（再開）**:
  - 作品フォルダ内の `_meta.md` を読み込み、前回のコンテキストを完全に復旧させてから作業に入ります。
  - **画像・漫画生成設定**が `_meta.md` の「画像・漫画生成設定」節に記録されている場合は、その `作品基準色モード` を `--color-mode` の既定として扱います（YAML に明示済みのページは YAML を優先）。
- **完結・投稿時**:
  - `_meta.md` の「外部メタ情報」を作成・更新し、プラットフォーム投稿用のキャッチコピーや紹介文を生成します。

#### 執筆後のストーリー反映（同期）
承認済みの複数章の既稿再配分は `novel-chapter-arrange`「既稿の再構成」を使う。METRON OFF の直接反映は `novel_chapter_batch.py` の排他下で、旧版を保全し、本文と設計と進捗を一括検証・復旧する。移動前後の証跡は `_work/chapter_arrange/<作業名>/batch.json` に対象ごとに残す。ON の publish 条件は維持する。

本文の保存・清書の直後に、最新の文字数、起きたイベント、次回タスクを `_meta.md` へ反映します。`_meta.md` の更新だけで完了扱いにせず、対象章を一意に解決したうえで **`design_specification.md` の確定出来事**と実文字数・状態を突き合わせます。結果は `更新` / `差分なし` / `未完了` のいずれかです。解決不能と書込失敗は完了報告しません。テーマ・将来章・CHRONOS / METRON 成果物の自動更新は含めません。機械操作は `python tools/story_reflection_op.py`、形式ズレの補助検出は `python tools/novel_project_check.py <作品> --check-story-sync` です。詳細はスキル **`novel-story-reflection`** を参照してください。

```mermaid
flowchart TD
    Start[Session Start] --> ReadMeta[Read _meta.md]
    ReadMeta --> ExecuteTask[Perform Writing/Planning]
    ExecuteTask --> SyncMeta[Sync Story Reflection]
    SyncMeta --> UpdateMeta[Update _meta.md]
    UpdateMeta --> End[Session End]
```

### 2.5 Writing Mode Refinement（清書・文章校正）
初稿の文章を磨き上げ、文学的価値と没入感を高めるフェーズです。**手順・入出力の固定ルールはスキル `novel-refinement-output` を正とする。**

#### 応答の継続（宣言のみで終えない）
旧版退避・加筆・確認などを行うと述べた場合は、宣言だけで終えず同一ターンで可能な限りツール実行まで進める。詳細はスキル **`novel-refinement-output`**（「計画表明だけで終わらない」）・**`novel-text-file-output`**（「ツール予告と応答の継続」）を参照する。画像生成だけは例外で、スキル **`image-provider`** に従い `--dry-run` とユーザー承認で一度止める。

#### 目的
- `_how_to/rewrite.md` のルールに基づき、文章をより自然で豊かに再構成する。
- 語彙の変換、主語の最適化、文体の統一、描写の深化を行う。

#### 参照ルール（必須）
- `_how_to/rewrite.md` を必ず参照し、その指示（主語の省略、文体の修正、シーンの心得など）に従う。

#### 入出力（必須）
- **入力（リライト元）**: `novels/<作品>/_novel_text/novel_textXX.md`（項付きは同じ命名規則）。
- **出力（rewrite 適用後の清書稿）**: `novels/<作品>/_novel_text/novel_textXX.md` — **ファイル名は入力と同一**。清書稿は正本として `_novel_text/` を直接更新する。
- **更新前の旧版退避**: **先に** `_novel_text_backup/` へ当該 `novel_textXX.md` を **`<元ファイル名>_vNNN.md`** の形式で退避してから行う（スキル **`novel-refinement-output`** の「反映」節）。

#### 手動手順（明確化）
詳細な実行手順はスキル **`novel-refinement-output`** を正とする。入口ルールとしては、対象ファイルと修正方針を確認し、`_how_to/rewrite.md` を適用し、旧版退避後に `_novel_text/` を同一ファイル名で更新し、`tools/novel_char_count.py` または再読込で確認することだけを固定する。

### 2.6 First Reader Mode（下読み・足切り判定）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「評価出力の保存先」。書評本文はチャットではなく **`novels/<作品>/_reader/YYYYMMDD_HHMM.md`** に保存し、チャットには判定と要約だけを返す。評価観点は `_how_to/reader.md`、保存手順はスキル **`novel-reader-output`** を参照する。

下読みにおける「足切り（一次選考落ち）」を防止する観点で、商業的な最低基準をクリアしているかを厳格に判定する。

**採点形式**: 6項目100点満点（冒頭の牽引力20・キャラクター20・プロット期待値20・文章力15・わかりやすさ10・独創性15）。閾値は 70点以上: 読むべき / 55〜69点: 強い美点1つ以上なら読むべき / 54点以下: 読まなくていい。配点と閾値の定義は `_how_to/reader.md` を参照する。

**段階ゲート（G1/G2/G3）**: First Reader は3段階で実施できる。G1（冒頭〜3,000字） → G2（1章完）→ G3（全文）の順で足切り判定する。各段階の入力範囲と加重重点は `_how_to/reader.md` の「ゲート段階」節を参照する。段階ごとにファイル名は変えず、ファイル内ヘッダにゲート段階を明記する。

### 2.7 Interest Check Mode（一般読者・興味判定）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「評価出力の保存先」。一般読者が、作品の冒頭やタイトル、概要を見て「興味を持つか」「読み飛ばすか」を判定する。評価観点は `_how_to/standard_reader.md`、保存先は **`novels/<作品>/_reader/interest_YYYYMMDD.md`**、保存手順はスキル **`novel-reader-output`** を参照する。

チャット側には、判定・一言コメント・保存先ファイルパスだけを簡潔に返す。

```mermaid
flowchart TD
    Start[Start Evaluation] --> UseFirst[Refer _how_to/reader.md]
    UseFirst --> SlushPile[First Reader: Slush Pile Check]
    SlushPile --> UseStandard[Refer _how_to/standard_reader.md]
    UseStandard --> InterestCheck[Standard Reader: Interest Check]
    InterestCheck --> SaveReview[Write review to _reader/...]
```

### 2.8 Editor Score Mode（完稿・推敲後の深掘り採点）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「足切りと深掘り評価の住み分け」。足切り（First Reader）通過後の作品について、**どこを直すと何点上がるか**を5項目100点で採点する。

評価前に `character.md` / `world.md` / `design_specification.md` を参照する。採点結果は **`novels/<作品>/_reader/score_YYYYMMDD_HHMM.md`** に保存し、チャットには総合点・致命的弱点件数・保存先パスだけを返す。

**足切り（reader.md 6項目）と Editor Score（editor_score.md 5項目）は配点・目的が異なる別モード**。足切り未実施の作品に Editor Score を使わない。評価観点は `_how_to/editor_score.md`、保存手順はスキル **`novel-evaluation-output`** を参照する。

### 2.9 Consistency Audit Mode（設定・口調の一貫性監査）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「評価ファイル命名と役割」。**設定・口調・時系列・固有名詞の表記揺れ**を監査する。点数は付けず、足切り（First Reader）の結果を前提にしない。モードは一つで、スコープを二つ持つ。

| scope | 読むもの | 見るもの |
|-------|----------|----------|
| `design`（設定監査） | `character.md` / `world.md` / `design_specification.md`（本文・CHRONOS・METRON は読まない） | 人物どうし、人物と世界、設計書の章出来事と人物・世界の食い違い、資料間の固有名詞の揺れ |
| `text`（本文監査） | 指定範囲の `_novel_text/`（省略時は全章）と設定3点 | 本文と設定の照合（第1章から）、章をまたぐ口調・事実・伏線・時系列・表記（第2章以降） |

**判定の境界**: 二つの記述が両立しない事実をどちらも明示していれば **矛盾**、片方が書いていない・読み方で結論が変わるなら **要確認**、事実は一致し表記だけが揺れるなら **軽微**。矛盾を要確認へ下げるのは、読み替えの余地を具体的に示せるときだけとし、その余地を指摘の行に書く。件数が0件でも、確認した組み合わせの一覧を残す。

**起動**:

- `design` は、企画の Gate B の **B4.5** で必ず実行する（新規企画と、明示された Gate B 再実施。手順はスキル **`novel-planning`**）。Gate B の外では、Editor Score と `text` 監査の開始時の **設定鮮度チェック**（`tools/novel_audit_freshness.py check`）で未監査なら、評価の前に1回自動で実行して評価へ戻る（`起動: pre_review`）。First Reader / Interest Check / Reader Walk では鮮度チェックをしない。作者の依頼で設定の意味を変更した場合は `novel-planning`「Gate B の外での設定改稿」で鮮度を判定し、必要なら一度だけ `post_revision` で design を監査する。
- `text` は自動実行しない。本文保存の完了報告の次手に指示文を出し、ユーザーが依頼したときだけ実行する。
- 「一貫性を監査して」だけなら、本文が1章以上あれば `text`、なければ `design`。

**修正**: 本文が無い作品の B4.5 だけは、矛盾・軽微を Gate B の中で直し、再監査は1回までとする。それ以外（本文がある作品の B4.5、pre_review、ユーザー明示）は資料も本文も直さず、指摘をユーザーへ返す。要確認はどの場合も直さない。

**CHRONOS**: `text` の時系列の節で、`CHRONOS | ON` かつ有効イベントがあるときだけ `chronos check` の結果を添付する。イベント未登録は「未確認」であり矛盾にしない。イベント YAML は書かず、`writing_bridge` / METRON の計測を重ねない。

**記録**: 監査結果は **`novels/<作品>/_reader/consistency_<scope>_YYYYMMDD_HHMM.md`** に保存し、冒頭に scope・起動・対象・件数を書く（design は設定3点のハッシュも書く）。件数は指摘表の判定列と一致させ、`tools/novel_consistency_audit_lint.py` で確かめる。作品 `_meta.md` の評価履歴表に `Consistency Audit (design|text)` 行を追記する。完了印の語は「監査済み」とし、「検査済み」「計測済み」は使わない。「足切りステータス」には混ぜない。執筆完了・publish・未計測解消の条件にしない。

チャットには scope・矛盾件数の内訳・保存先パスと要確認の一覧を返す。評価観点は `_how_to/consistency_audit.md`、保存手順はスキル **`novel-evaluation-output`** を参照する。

### 2.10 Reader Walk Mode（読み進み感想）
横断正本は **`.rulesync/rules/workflow-specification.md`** の「評価ファイル命名と役割」。指定ペルソナ（指定が無い場合は `readers/000_default/reader_preferences.md`）の一般読者として、本文を場面単位で読み、その時点の感想と突っ込みだけを残す。**既定は対象ペルソナにとって未読の残り全部**。章やプロローグなど範囲の指定があればその領域だけ進める。採点・足切り・設定資料による訂正はしない。指定範囲の外は読まない。

感想正本は **`novels/<作品>/_reader/walk/<session_id>/journal.md`**、到達位置は同じセッションディレクトリの **`state.md`** とする。一つのセッションディレクトリには一つの `session_id` と `persona_id` だけを置き、同じペルソナの再読は新しいセッションディレクトリへ分ける。チャットには進めた範囲と通しの要約だけを返す。

新規セッションのIDはJSTの `YYYYMMDD_HHMM_<persona_id>` とし、同じ分の衝突には `_2` 以降の連番を付ける。セッションIDまたはディレクトリを明示した場合はその既存セッションだけを再開し、指定が無い場合は対象ペルソナの読了未の最新セッションを再開する。該当セッションが無ければ新規発行する。`walk/` 直下の `journal.md` は移行前専用で、検査時だけ `--legacy-root` を付ける。

定量化モードでは、`persona_id` / `session_id` を `journal.md` 冒頭のヘッダに1回だけ書く（1ファイル＝1セッション＝1ペルソナであり、場面ごとに繰り返さない）。各場面では感想本文の後ろへ、`scene` / `intensity`（0〜5）/ `valence` / `tags`（固定語彙のカンマ区切り1〜3個）/ `pull`（0〜5）を固定順で1行にまとめた反応行（`反応: scene=... / intensity=... / valence=... / tags=... / pull=...`）を追記する。これは作品評価点ではなくペルソナ反応であり、`intensity`（`reaction_intensity`）は感情の大きさ、`pull`（`continuation_pull`）は次を開く強さを示す。場面IDは本文アンカーを優先し、無い場合は入力ファイル名と場面出現順から `source_file_stem-sNNN` を決定的に付ける。重複検出は同一ファイル内の `scene_id` を対象とし、再読時はセッションIDを変えて旧エントリを保持する。

`rising` / `falling` / `flat` / `peak` は `tools/novel_reader_walk_check.py` がヘッダの `(session_id, persona_id)` に紐づく場面順から導出する。差分が `+1以上` / `-1以下` / `0` をそれぞれ rising / falling / flat とし、peak は強度4以上で利用可能な前後以上の局所最大、同点の連続は先頭とする。場面IDは本文アンカーの `chNN-MMM` またはアンカー無しの `source_file_stem-sNNN` に限定する。生成する `reaction_trace.*` は副本で、`journal.md` が正本である。定量化前の既存ジャーナルは同ツールの `--allow-missing-reaction` で警告扱いにできる。

書き方は `_how_to/reader_walk.md`（無ければ `_how_to.example/reader_walk.md`）、手順はスキル **`novel-reader-walk`**、ヘッダ・反応行の検査と trace 生成は **`tools/novel_reader_walk_check.py`** を参照する。checkerはセッションディレクトリ名とヘッダの `session_id` の一致、ファイル内の `scene_id` 重複、旧ルート形式を検査する。

---

## 3. ドキュメントの更新

Monogatari Coachの更新は、以下の場合に発生する：
1. 新しいプロジェクトパターンの発見
2. 重要な変更を実施した後
3. ユーザーがMonogatari Coachの更新を要求したとき（すべてのファイルをレビューしなければならない）
4. 文脈を明確にする必要がある場合

**更新時の正本**:
- ルール・スキル本文の更新は **`.rulesync/` を正本**として行う。詳細は **`.rulesync/rules/rule-authoring.md`** と **`.rulesync/rules/docs-writing.md`** を参照する。
- `.rulesync/` 更新後、必要に応じて `rulesync generate` を実行し、入口ファイルの差分を確認する。
- 更新事実は査証ログへ追記し、次回以降も使う判断理由は日記へ残す。

```mermaid
flowchart TD
    Start[Update Process]

    subgraph Process
        P1[Review ALL Files]
        P2[Document Current State]
        P3[Clarify Next Steps]
        P4[Update _workingspace/diary/ & log/]

        P1 --> P2 --> P3 --> P4
    end

    Start --> Process
```

注：Monogatari Coach の更新がトリガーになった場合は、必要な文脈ファイルを確認し、更新対象・派生先・次の作業を明確にする。

## プロジェクト・インテリジェンス (_workingspace)
横断正本は **`.rulesync/rules/workflow-specification.md`** の「プロジェクト・インテリジェンス」。`_workingspace/` は、計画・作業事実・横断ナレッジを分けて管理する領域である。

### 作業計画
これから行う作業予定・中長期の改修順は **`_workingspace/plans/`** に記録する。ここは未来・進行中の計画を置く領域であり、過去に実施済みの事実を保証する査証ログとは分けて扱う。完了した作業は、計画側のチェックだけで済ませず査証ログにも残す。

トピック計画のファイル名は **`YYYYMMDD_<slug>.md`**（作成日8桁＋アンダースコア）。命名の例外・例は **`_workingspace/plans/README.md`**「ファイル命名」を正とする。

### 査証ログ
作業事実は **`_workingspace/log/YYYYMM.md`** に追記する。既存行の削除・上書き・並べ替えは行わない。対象作品の config.md に `AUDIT_LOG | OFF` があるときは自動追記しない。厳密な追記方法、ファイル形式、CLI はスキル **`workspace-audit-log`** を正とする。

### 日記（横断ナレッジ）
次回以降も効く判断理由・好み・ツール運用の知見は **`_workingspace/diary/YYYYMM.md`** に追記する。査証ログは「何をしたか」、日記は「なぜそうするか・このリポジトリでは何を正とするか」を残す。厳密な追記方法、ファイル形式、CLI はスキル **`workspace-diary`** を正とする。

執筆・推敲の記録に**文字数**を書く場合は、`tools/novel_char_count.py` を実行した**集計値**（章別・合計など）を根拠として併記する（定義はスキル `novel-char-count` に従う）。

#### 査証ログで何を記録するべきか
詳細はスキル **`workspace-audit-log`** の「何を記録するか」を参照する。
