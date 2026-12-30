---
name: character-preview
description: >-
  本編の初稿（プロローグを含む）を書く前に、登場人物の外見タグと任意の立ち絵を確認し、
  採用した特徴を character.md へ残す。Friendly の未応答・行なしには一度案内し、IMAGE / TAG で作成を始める。
targets: ["*"]
---

# 本編起草前の人物プレビュー

横断の値と成功判定は `workflow-specification.md`「本編起草前の人物プレビュー（CHARACTER_PREVIEW）」。操作は `docs/workflow/character-preview.md`。入口の振り分けは `friendly-entry`。

## いつ動くか

- **起動**: Gate A ∧ Gate B のあと、**プロローグを含む初回の本編草稿がまだ無い**とき。`uv run python tools/character_preview.py load novels/<作品>` で設定と進行を読む。
- **企画だけの依頼**では次の作業として案内して止まる（起草しない）。
- **OFF・行なしの案内**: Friendly で Gate A・B 後の企画報告と初稿依頼の両方で、途中章を優先し、通常の pending 判定より前に `uv run python tools/character_preview.py offer novels/<作品>` を実行する。Native・改訂枝は除く。`offer: true` のときだけ「本文に入る前に、登場人物の見た目を決められます。タグだけ作る／画像でも確認する／そのまま書く」と提示し、同コマンドの末尾に `shown` を付けて記録する。企画だけなら止まる。初稿依頼で未回答なら既定 OFF のまま続ける。明示 OFF・由来不明・提示済みには再掲しない。
- 選択・変更時は config の表を更新し、同コマンドの末尾に `TAG` / `IMAGE` / `OFF` を付け回答を記録。進行と別に offer.json を使う。TAG / IMAGE は従来手順へ。読込失敗は停止。
- **Native** と章の途中作業がある依頼では、このスキルを前に足さない。章の途中作業は `friendly-entry`「途中の章を先に見る」が先。
- **既稿**（`_novel_text/novel_text*.md` に空白と章見出し以外の本文がある）がある作品・改訂枝では自動起動しない。設定値だけ継承する。
- 確認完了・TAG のタグ作成済み・明示スキップのあとに「続きを書いて」と言われたら、再確認せず `novel-project-readiness` へ戻る。スキップで config の値は変えない。

## 設定

作者に一度だけ聞く。選択肢と記録:

| 作者に見せる | CHARACTER_PREVIEW | SCOPE |
|---|---|---|
| 主要人物を絵で確認する（おすすめ） | IMAGE | MAIN |
| 登場人物全員を絵で確認する | IMAGE | ALL |
| 主要人物のタグだけ作る | TAG | MAIN |
| そのまま本編に進む | OFF | 書かない |

未応答は **未応答・既定 OFF**。IMAGE / TAG で SCOPE 省略時は MAIN。未知値・重複・読込失敗は設定エラー（未着手にしない）。

**MAIN**: `proposal.md` の人物紹介と `character.md` の役割から候補を挙げ、追加・除外を作者に確認する。掲載順だけで確定せず、新しい必須欄も設けない。作者が対象を明示済みなら再質問しない。`list-subjects` は ALL の補助。**ALL**: `character.md` に個別設定のある全員（`###` 見出し）。

## 再開

IMAGE: 未着手 → 対象確定 → タグ作成済み → 画像生成承認待ち → 生成中 → 画像確認待ち → 確認完了。

終了扱い（途中作業に載せない）: TAG の `tags_ready`、IMAGE の `complete`、明示 `skipped`。進行は `_work/character_preview/state.json`（`work_paths` の NEW_ONLY）。`_meta.md` の次回タスクは案内に使う。記録が無ければ設定から開始する。読込エラーはエラーとして止まり、未着手とみなさない。

```bash
uv run python tools/character_preview.py load novels/<作品>
uv run python tools/novel_pending_work.py novels/<作品>
```

## 手順

1. 対象の人物名を示し、`character.md` の外見・小物・通常衣装を確認する。足りない特徴は設定案として示す。
2. TAG と IMAGE の両方で、対象者ごとに `tag/characters/<character_id>.yaml` を揃える。`manga-prompt-ir`「キャラクターIR・外見初版」と `novel-tag-character-consistency` に従う。
   - `000_base`（固定外見。**solo を入れない**。**danbooru_tags に人名を混ぜない**）
   - 必要な衣装（000番台。立ち絵は通常衣装を一つ）
   - 汎用100番台（`100_intro` / `101_turnaround` / `102_signature_pose`）。**生成対象に混ぜない**
   - 既存の手修正は保つ。競合は差分案を示して採否を待つ。上書きしない
3. TAG は人物設定との照合までで完了し、画像生成を呼ばない。state を `tags_ready` にする。
4. IMAGE は通常衣装の全身立ち絵を**一人一枚**。画風を揃え、簡素な背景。性格が伝わる表情と立ち姿。代表衣装が決まらなければ候補を出す。NovelAI V5 の精密参照（`--approve-sha256`）は使わない。ペア指定は使わない。
5. 人物ごとに `--only-char` と `--variant-id` を**一つずつ**渡して dry-run する。件数の合計が対象人数と一致することを確かめる。生成先、**実効モデル**（`resolved_model`）、件数、保存先、接頭辞、実行した Python コマンドと本番コマンドを人物別に同じチャットにまとめる。`resolved_model` が無い・特定できないときは承認に進まない。設定や対象が変われば再提示する。
6. 一覧の明示承認後、各コマンドから `--dry-run` だけを外して順に実行する。実行の直前にスナップショットを取る。終了コード 0 かつ今回の出力と特定できる新規・更新が **1枚** のときだけ成功。既存だけ・複数・中断は要確認とし、自動再試行しない。個別失敗（exit 4/5）なら次の承認済み人物へ進む。認証・課金・共通設定・原因不明は後続を止める。失敗・未実行・成功を分け、再試行は対象を絞って再承認する。生成先を勝手に切り替えない。
7. 人物名と画像を対応させて見せる。「この姿で進める」「気になる人物だけ直す」「今回は確認を飛ばす」。絵だけの修正と人物設定の変更を分ける。作者が採用した変更だけを `character.md` に反映し、影響するタグを再照合する。再生成はその人物だけ手順5へ戻る。画像に偶然現れた特徴は設定に加えない。
8. 確認完了または明示スキップを state に書く。執筆依頼があれば `novel-project-readiness` へ戻り、指定範囲で起草する。

生成時に solo が要るときは YAML ではなく `--prepend-tags solo` だけを付ける。

```bash
# 確認（一人分）
uv run python tools/image_provider_novel_tag_batch.py novels/<作品> \
  --only-char <character_id> --variant-id <通常衣装> --dry-run

uv run python tools/character_preview.py snapshot --output-dir novels/<作品>/tag/<character_id> --prefix <prefix>

# 本番は承認後、同じコマンドから --dry-run だけを外す
uv run python tools/character_preview.py classify --before before.json --after after.json --exit-code 0 --prefix <prefix>
```

## 関連

- 入口: `friendly-entry`
- 企画の確認タイミング: `novel-planning`
- タグ正本: `manga-prompt-ir`、照合: `novel-tag-character-consistency`
- 執筆前確認: `novel-project-readiness`
