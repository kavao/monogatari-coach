---
name: novel-story-reflection
description: >-
  執筆・清書・加筆の直後に、本文の内容を _meta.md や design_specification.md へ反映し、
  作品全体の進捗とプロットの整合性を同期する。
  「執筆完了」報告の前に必ず実行し、文脈の「ずれ」を未然に防ぐ。
targets: ["*"]
---

## 目的

執筆した内容が「書きっぱなし」になり、メタ情報（進捗・文字数・次回タスク）や設計書（プロット）と乖離するのを防ぐ。エージェントは本文保存の直後に本スキルを適用し、常に最新の「作品の状態」をファイルに刻む。

## 発動タイミング

経路は一つ。`publish` した直後に `_novel_text` を手編集し直してから本スキルを重ねない。

- **本文の新規執筆・追記・挿入**（スキル **`novel-text-file-output`** の従来経路）の直後。
- **writing_bridge `publish`** で `_novel_text` を更新した直後（CLIは `_meta.md` を書き換えない。句読点は `report.json` を確認済みであること）。
- **清書・文章校正**（スキル **`novel-refinement-output`**）の直後。
- セッションの終了時（引き継ぎ準備）。

修復中（`repair-*` のみで正本未更新）は本スキルを起動しない。

journal / lock / 設計書 / `_meta.md` の原子更新は手編集しない。`python tools/story_reflection_op.py` を使う。

## 同期プロトコル（手順）

書く前に `uv run python tools/novel_work_migrate.py novels/<作品> --advise edit` を見る。`_meta.md` に「執筆フェーズ・ステータス」の節が無ければ `uv run python tools/novel_meta_check.py ensure-section novels/<作品> phase-status` で足してから intended_meta を作る（手で節を書き足さない）。移行の勧めは本文の作業の側で一度だけ行い、ストーリー反映で重ねて勧めない。

### 1. 定量情報の更新（_meta.md）
- **文字数**: `python tools/novel_char_count.py` を実行し、最新の数値を `_meta.md` の「現在の章・項」節へ反映する。`### 章別文字数` 表がある作品だけ、`python tools/novel_meta_char_table.py render novels/<作品>` の出力を intended_meta の同節へ写す。表が無い作品には作らない。写すときは合計行の下の原稿用紙換算の注記行（`- 原稿用紙換算（400字詰め簡易）: XX.X枚`）も一緒に写す（標準。省かない）。
- **進捗率**: 全体の章立てに対する現在の到達度を更新する。

### 2. 定性情報の反映（_meta.md）
- **直近の重要イベント**: 今回書いたシーンで「何が確定したか」「どんな感情が動いたか」を 1〜2 文で追記・更新する。
- **次回のタスク**: プロット（`design_specification.md`）を参照し、次に書くべき内容を具体的にセットする。
- **伏線・フラグ**: 新たに発生した伏線や、今回回収したフラグをメモする。
- **出来事同期**: 手順3の判定結果を1行残す。長文の出来事リストは置かない。
- **章末ステータスの台帳**（作品に `status_display.md` があるときだけ）: その章が終わった時点の値を「台帳」節に書く・直す。値は本文の章末ブロック（`TEXT`）か設計の「状態変化・関係変化」欄（`SYNOPSIS`）から取り、食い違えば台帳を直さず要確認として報告する。チャットモードの作品は `_chat/state/*.md` の現在値を写さず、その章のセッションの `[STATE UPDATE]` を章の終わりまでたどる。たどれない値は「未確認」（`workflow-specification.md`「章末ステータスの表示（CHAPTER_STATUS）」）。

### 3. 設計書との整合（design_specification.md）

`_meta.md` の進捗更新だけで完了扱いにしない。対象章を一意に解決し、その章（または項）の**確定出来事**を本文と突き合わせる。

#### 3.1 対象の解決（推測しない）

本文側の番号はファイル名だけを使う。見出し類似度では決めない。

```text
novel_text(\d+)(?:_(\d+))?\.md
```

設計書側のアンカー:

```text
章: ^#{2,4}\s*第\s*(\d+)\s*章(?!\s*第?\s*\d+\s*項)(?!\d)
項: ^#{2,6}\s*第\s*(\d+)\s*章\s*第?\s*(\d+)\s*項
```

解決は `python tools/story_reflection_op.py resolve novels/<作品> --text novel_textNN.md` に任せる。解決不能は同期せず、完了報告しない。

| 本文 | 書き換える範囲 |
| --- | --- |
| `novel_textNN.md` | 章アンカー第N章。章が無く項だけなら全項の確定を集約する。章見出しは新設しない |
| `novel_textNN_Y.md` | 項アンカー第N章Y項。項が無く章だけなら章アンカー配下を一章一分として更新する。項見出しは新設しない |
| 章＋項が共存し `novel_textNN.md` | **章アンカーだけ**。項は保持する。項へ分配しない |
| 章＋項が共存し `novel_textNN_Y.md` | **対応する項アンカーだけ**。章アンカーは保持する |

同一 operation で章アンカーと項アンカーの両方を書き換えない。章直下が空で項だけがあるときは、章側へ短い確定要約を1項目書いてよい。新しい見出しを作らない。章アンカー同士の同一N、項アンカー同士の同一(N, M)は重複として停止する。章と項の共存は重複ではない。

#### 3.2 確定と予定

見る差分は転換点だけではない。手順、回数、時間、禁止事項、建前、境界、誰が何をした、到達した／しなかった行為を含む。

- 確定ブロックだけを現行本文へ合わせる。`novel-planning`「台詞の指定」を参照する。出来事の確定と台詞の文言指定は別々に扱う。
- 通常の発話は話者・相手、情報の授受・決定と筋に必要な意図を同期する。会話で省いた具体物・場所・期限が前後で伝わるかを確認し、設計では保持する。返事がないことから拒絶や内心を断定しない。既知の事実を人物の推測に置き換えない。意味が同じなら言い回しだけの変更は差分なし。通常と確認した古い引用は意味に直し、本文の発話を新たに転記しない。情報や決定が変わった場合は 3.3 を優先する。
- 確定台詞の印と原文は執筆注の除去から外す。設計全文を置換するため、反映前後の全章で印の原文・出現数・順番を章ごとに保つ。本文の体裁直しを設計原文に逆反映しない。予定から確定へ移すときも同じ発話に付け、複製しない。執筆済みの範囲だけ本文の話者・相手・原文・順番を照合する。未執筆分は予定に残す。不一致を本文からの転記で解消しない。3.3 に従い未完了とし、明示の原文変更は先に設計改稿として扱う。
- 本文で加わった演技は、別の演技に替えると後の出来事・決定・相手の理解・関係のどれかが変わる場合だけ、必要な因果を意味で残す。目をそらしたことで相手が嘘を見抜いたなら、そのきっかけと理解の変化を残す。二人のお辞儀が同時でも一方につられても結果と関係が変わらなければ、順番を設計に足さない。作者の指定は守る。
- 既存の未分類の引用は残す。根拠なく文言を固定したり消したりしない。旧稿と本文が異なり判別できない場合は差分を示して作者に返す。
- 予定ブロックは章完了前に削除しない。部分稿は書いた範囲だけ確定化する。
- 予定の項を確定にするとき、項にあった理由の文（なぜそうするか・しないと何が起きるか）は、本文と食い違わなければ確定の項に残す。本文が理由を語らない書き方（動作と物で出す）でも消さない。本文の動作の描写で置き換えない。丸括弧の執筆注だけは下のとおり写さない。
- 番号リストにラベルが無いときは、本文から言える項目を確定、未執筆を予定として扱う。
- 確定ブロックへ書く文には、`novel-planning` B4 の口語化の7検査（執筆注検査は設計の章項だけに適用し、確定ブロックや提示文には括弧注を足さない）を通す。開き先は対象範囲の本文にある「誰が何をした」で、決まりや心理を概念でまとめ直さない。止まらない（3.3 の相談不要を崩さない）。本文からも開けない文は同期を進め、完了報告に要確認として返す。`character.md` / `world.md` へ章の要約を足さない。次手の監査の1行は出さない。章項の丸括弧（執筆注）は確定に写さない。執筆注・ただし書きの欠如を「しなかった」と足さない。`（裏: …）` の裏の注は、確定の項の括弧に元の文言のまま残す（明かす章で回収したかを照らし合わせるため）。中身を確定の文に起こさず、言い換えない。核の拒否・中断は本文にあれば確定してよい。

#### 3.3 暗黙承認の範囲

ユーザーが本文の新規執筆・追記・清書・改稿を指示した時点で、**解決できた対象章（項）の確定出来事**、同じ章の実文字数・状態、`_meta.md` の進捗・直近イベント・出来事同期1行は相談不要。追加の「設計書も直しますか」は挟まない。

自動変更しない:

- テーマ、コンセプト、制約、到達深度、将来章、未解決の他章
- `character.md` / `world.md`（波及が必要なら相談）
- CHRONOS イベント YAML、METRON の `beats.yaml` / `contract.yaml`
- 予定ブロックの削除、章見出しの新設、部構成の組み替え

同期せず `未完了` または相談にする場合:

- ユーザーが設計書更新を明示的に禁止した
- 本文が作品の不変条件へ抵触する
- 確定として書く内容が、対象範囲の本文から一意に言えない
- ユーザーが言っていない大幅なプロット変更
- 清書・仕上げ（出来事を変えない直し）の反映で、本文から確定出来事（人物の行動・読み・心境の変化）が消えている、または食い違う。確定出来事を本文に合わせて書き換えず `未完了` にする。評価ループの中（清書・仕上げが出来事を消したとき）は、清書が出来事を変えない作業なので、作者の承認を待たずに消えた文だけを確定出来事どおりに戻す（退避してから戻し、戻した文を完了報告に書く）。そのあと反映をやり直す。戻し方が一つに決まらないとき、またはループの外では、戻す案を返して作者の承認を待つ。戻すまで「仕上げ完了」「清書済」と報告しない。goal の外は `loop.md` を未完了・次の段=消した直しの段のままにする。goal の中は `loop.md` を作らず、当日の `triage.md` の当該章の節に同じ次の段を書く。戻して反映が通ったら、その回の直し（または仕上げ）は済んだものとし、次の段へ進める。同じ段をもう一度走らせない。次の段の語彙は `novel-review-loop`「作業記録と再開」で、対応は次のとおり。消したのが評価1のあとの改善 → `評価2`（自分で行う。手渡し待ちではない）。消したのが評価2のあとの改善 → `仕上げ3小段`。消したのが仕上げ3小段 → 反映はやり直済みなので完了（goal の外は `loop.md` を完了、goal の中は当該章の節を完了）

#### 3.4 更新 / 差分なし / 未完了

- **更新**: 現行本文の確定事実が設計書の確定と食い違う。旧版は必須にしない。初稿の新規保存はこれにあたる。
- **差分なし**: 対象範囲を通読し、旧版根拠と比較して事実が変わっていないときだけ。根拠は (1) `_novel_text_backup/<元ファイル名>_vNNN.md` の直前版、(2) `publish` の採用前本文。どちらも無いときは `未完了（旧版根拠なし）` とし、`差分なし` にしない。現行設計書と現行本文だけを見て `差分なし` としない。設計書も確定ブロックも書き換えない。
- 文体・テンポ・情景密度・章メタ除去・誤打修正だけで事実が変わらなければ `差分なし` とし、確定ブロックを全置換しない。
- 末尾だけ読んで判定しない。項分割の予定判定は第N章の全項を読む。

#### 3.5 書込み手順（CLI 必須）

手の Read → 判定 → 置換は禁止する。ロック無しの更新は未完了とする。本文は同期失敗でも戻さない。3.3 の戻し（清書・仕上げで消えた確定出来事を、同期の前に本文へ戻すこと）は同期失敗の巻き戻しではない。各コマンドは読込から全書込み完了まで OS 排他（`flock` / `msvcrt.locking`）を保持する。lock ファイルの存在だけでは並列コマンドを止めない。新規 lock は staging に書いて OS ロックを取ってから正式名へ公開する。POSIX は `link`、Windows は staging の `rename`（宛先が無いときだけ）。既存正式名があれば `LOCK_HELD` とし、既存を置換しない。削除は正式名が消えるまで排他を保持し、fd が同一ファイルと operation id を所有しているときだけ行う。削除 API が失敗したら正式名は残し `LOCK_HELD` とする（`.dead` へ rename しない）。`resume` は active だけを対象にし、三系統ハッシュを再照合してから current を写す。

**置き場（固定。新しく作らない）**:
- current / journal / lock の置き場は CLI が決める（新しい作品は `_work/story_reflection/op.json`・`op.jsonl`・`op.lock`、作品直下に `_story_reflection_op.*` がある古い作品はそのまま作品直下）。手でパスを決めたり、ファイルを動かしたりしない。両方の置き場にあるときは `CONFLICT`、移行中は `MIGRATING` で止まる。止まったら作者に報告し、手で片付けない。コマンドの途中で置き場が変わった（実行中に移行が終わった）ときは `STALE_LOCATION` で止まり、ロックは残らない。同じコマンドをもう一度実行する。
- `begin` に渡す材料（`evidence.json`）と、`apply-design` / `apply-meta` に渡す意図した全文（`intended_design.md`・`intended_meta.md`）は、`novels/<作品>/_work/story_reflection/staging/<YYYYMMDD_HHMM>_<対象>/`（例 `20261024_1830_ch05/`。時分は作る直前に時計で取った実時刻）に置く。`_story_work/`・`_reader/_sr_staging/`・`_reader/_work/` など、ほかの場所を作らない。staging は操作の材料で正本ではない。`done` のあとも消さずに残してよい（消すのは作者が求めたときだけ）。

1. `inspect` で current / 最後の状態遷移 / lock を見る。孤児（`ORPHAN`）なら新規同期も自動完了もしない。ユーザーが明示したときだけ `resume`（active のみ）または `close-orphan`（active の孤児のみ）。`done` / `failed` は `resume` しない。
2. 意図した設計書とメタの全文はそれぞれ元の改行を保ち、混在がないか確認する。`evidence` で同じ章の全項を含む入力ハッシュと意図ハッシュをまとめて取得し、出力したファイルをそのまま `begin` に渡す。既存の材料は上書きせず、再開なら先に `inspect` で進行状況を確認する。
3. `begin` で新規 `prepared(transition_seq=1)` だけを追加する。既存の `done` / `failed` は検証するだけで、状態遷移として再追記しない。`journal_seq` は継続する。active 中は `JOB_CONFLICT` / `未完了（同期中の operation あり）`。lock 取得不能は `未完了（同期ロック取得不能）`。lock を盗まない。
4. **更新**なら意図した設計書全文を `--file` に渡し `apply-design`。対象範囲以外は読込文面のまま保持する。テーマ・将来章・制約は動かさない。
5. **差分なし**（旧版根拠あり）なら設計書は置換せず、`intended_design_sha256` を入力と同じにして `apply-design`（変更なしで `verified`）する。
6. 意図した `_meta.md` を `apply-meta`。設計書より先に完了証跡を書かない。`verified` のあとだけ。
7. 各遷移で設計書・`_meta.md`・対象本文を再照合する。ずれは `failed` / `未完了`。完了証跡を書かない。
8. `done` / `failed` のあと lock が残ったら、チャットの「消して」だけでは消さない。`lock-inspect` で terminal 一致を確認してから `lock-release`。`lock_released` は正式名の削除成功後だけ journal へ追記する。削除失敗では成功イベントを残さない。active / 孤児は解除不可。

```bash
uv run python tools/story_reflection_op.py inspect novels/<作品>
uv run python tools/story_reflection_op.py resolve novels/<作品> --text novel_text18.md
uv run python tools/story_reflection_op.py evidence novels/<作品> --text novel_text18.md --intended-design novels/<作品>/_work/story_reflection/staging/<日時>_<対象>/intended_design.md --intended-meta novels/<作品>/_work/story_reflection/staging/<日時>_<対象>/intended_meta.md --out novels/<作品>/_work/story_reflection/staging/<日時>_<対象>/evidence.json
uv run python tools/story_reflection_op.py begin novels/<作品> --evidence novels/<作品>/_work/story_reflection/staging/<日時>_<対象>/evidence.json
uv run python tools/story_reflection_op.py apply-design novels/<作品> --file novels/<作品>/_work/story_reflection/staging/<日時>_<対象>/intended_design.md
uv run python tools/story_reflection_op.py apply-meta novels/<作品> --file novels/<作品>/_work/story_reflection/staging/<日時>_<対象>/intended_meta.md
uv run python tools/story_reflection_op.py fail novels/<作品> --reason STALE_EVIDENCE
uv run python tools/story_reflection_op.py lock-inspect novels/<作品>
uv run python tools/story_reflection_op.py lock-release novels/<作品>
```

CLI の終了コード 0 以外は未完了。`確認済み` だけでは完了にしない。

実文字数・状態は、`_meta.md` に「章別文字数」表があるときそれを在庫の正本とし、`novel_meta_char_table.py render` で該当章と合計を更新する。状態列は引き継ぎ、反映する章だけ次の基準で決める。`初稿`は清書（`novel-refinement-output`）を一度も当てていない章、`清書済`はその章の最後の本文変更が清書である章、`清書中`は清書のあとに加筆・手直しをした章（もう一度清書するかは作者が決める。完了報告で一度知らせるだけにし、清書を次手に勧めない・自動で始めない。「深めて」のあとで「仕上げて」を待つ章は除く。そちらは `novel-review-loop` の案内どおり「仕上げて」を次手にする）。全体の会話の見直し（`novel-refinement-output`）で手を入れた章は、状態を変えない。`render` は既存の状態を引き継ぐだけで、`清書済` へは自動で変えない。設計書に「執筆スケジュール」等の表があるときは副本として同じ計測で更新してよい（空欄のままにしない）。章分割ファイルを足したときは章立て・スケジュールへ反映する。機械的なズレ検出には `python tools/novel_meta_char_table.py check novels/<作品>` と `python tools/novel_project_check.py <作品> --check-story-sync` を補助に使える。意味一致の正本にはしない。

### 4. 査証ログへの記録
- 対象作品の `config.md` に `AUDIT_LOG | OFF` があるときは追記しない。行なしまたは ON のときだけ、文字数と同期内容を `_workingspace/log/YYYYMM.md` に追記する（スキル **`workspace-audit-log`**）。`--novel novels/<作品>` を付ける。
- 作品が OFF でも journal（current / journal。置き場は上の「置き場」）は省略しない。

### 5. 挿絵・表紙・出版メタの同期（該当時）

本文以外の作業（挿絵生成・題字採用・cover 合成・proof export）の直後にも、次を `_meta.md` へ反映する。

- **§3.1**: 表紙の計画状態、題字方針、題字ロゴ状態
- **§3.2**: 章挿絵の計画／YAML／生成列（挿絵タスク時）
- **§7 出版パッケージ進捗**: book / rights / cover.yaml / lock / interior / reader-proof / preflight / 最新 build-id

出版の完了条件の正本は **`.rulesync/rules/workflow-specification.md`** の「出版完成目安」。スキル **`novel-cover-layout`** / **`title-logo-plan`** 完了時は本節を必ず更新する。

## 完了の定義（ストーリー反映）

ユーザーに「執筆完了」を伝える際には、次の要素が揃っていることを条件とする。

1. 本文が保存・確認されている（`novel-text-file-output`。`publish` 経路を含む）。
2. **`_meta.md` が最新の状態に更新されている**（本スキル手順1, 2）。
3. 対象章または項を手順3.1で解決し、確定出来事を突き合わせ済みである。結果は `更新` または旧版根拠付きの `差分なし`。解決不能・旧版根拠なし・lock / journal / ハッシュ不一致・孤児は **未完了で停止**し、完了報告しない。
4. `_meta.md` に出来事同期1行がある。チャット末尾の一行は副本である。
5. 次回タスクが明文化されている。

完了報告例（章ごとに1行。出来事本文は複製しない）:

`反映: _meta.md / design_specification 実文字数 / 第18章出来事（更新）`

`反映: _meta.md / design_specification 実文字数 / 第18章出来事（差分なし）`

`反映: 第18章出来事（未完了：章アンカー重複）`

永続正本の形式:

```text
- **出来事同期**: 2026-09-12 第18章 更新（規定時間60秒の十往復） op=sr-…
- **出来事同期**: 2026-09-12 第18章 差分なし（文体のみ） op=sr-…
- **出来事同期**: 2026-09-12 第18章 未完了（章アンカー重複） op=sr-…
```

## 関連スキル

- 本文保存: **`novel-text-file-output`**
- 清書・退避: **`novel-refinement-output`**
- 執筆接続: **`.rulesync/rules/workflow-specification.md`** の「執筆接続の起動判定」
- 査証ログ: **`workspace-audit-log`**
- 企画・設計: **`novel-planning`**
- 機械操作: `tools/story_reflection_op.py`
