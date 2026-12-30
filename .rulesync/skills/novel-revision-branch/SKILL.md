---
name: novel-revision-branch
description: >-
  時期が過ぎた・状況が変わった作品のストーリーと設定を改訂するために、親フォルダ（051_タイトル または
  051a_タイトル）の兄弟として改訂枝（未使用の a–z）を tools/novel_branch.py で作り、一覧と差分を出す。
  範囲（骨格 / 骨格と本文 / 全体）を dry-run で見せて止まり、承認後にだけ作る。
  機械の記録（_work/）は写さない。着地の既定は並存。再起草や別モデルで書き比べる比較用の分岐も同じ手順で扱う。
targets: ["*"]
---

## 目的

改訂版を git のブランチではなく作品フォルダの兄弟として持ち、`novel_project_check`・執筆接続・METRON が
親と枝のどちらも普通の作品として扱えるようにする。親（無印でも既存の改訂枝でも）は残す。

## 起動条件

- 「novels/051_作品名 を改訂版として分岐して」「時期が過ぎたので設定を改訂したい、元は残して」
- 「051a から比較用に分岐して」（既存枝を親にする。`branch_reason` は compare）
- 「比較用に分岐して」（`branch_reason` は compare）
- 「第N章を再起草」「出来事はそのままに演出から書き直して」も比較用（`compare`）。対象の比較枝が指定済みなら再分岐しない（「051a の第3章を再起草」は既存枝へ書く。自動で次の文字を切らない）。枝を新設するときは下記の下見・承認・作成を経る。対象の枝が確定したら `novel-project-readiness` で準備を確認し、`novel-text-file-output` の「既存作品の再起草」に進む。分岐だけの依頼では本文を書かない。
- 「051 と 051a を比較して」（差分だけ）

番号 `051` は説明用の例である。作者がフォルダを指定したときだけ分岐する。対象が取れない（「分岐して」だけ）ときは、
フォルダを解決してから範囲の確認へ進む。

## 手順（fork）

1. 親フォルダを一つに決める（パスか番号。無印でも既存の改訂枝でもよい）。
2. 理由を決める。改訂（revision）か比較（compare）。改訂なら、時期や状況のどんな変化で切るかを口語で一言もらう
   （無ければ一言確かめる）。
3. dry-run を出して止まる。既定の範囲は skeleton_text（骨格と本文）。

   ```bash
   uv run python tools/novel_branch.py fork --from novels/051_作品名 --reason revision
   uv run python tools/novel_branch.py fork --from novels/051a_作品名 --reason compare
   ```

   チャットには、枝の名前（未使用の最初の `a`–`z`。文字は空き枠で家系ではない。親子は `parent_ID`）、
   範囲の三択（skeleton 骨格 / skeleton_text 骨格と本文 / full 全体）、
   写す件数と概算サイズ、写さない層、親フォルダ名を書いているファイル、WARNING を要約して返す。
   元に `_meta.yaml` が無い WARNING は、承認後の `--apply` で雛形から足す（`novel_scaffold.py --meta-only`。METRON の ON/OFF とは別）。
   元の `config.md` に検査レイヤ行が無い WARNING は、無いなりに写る（暗黙 OFF/OFF/ON）。枝の表には足さない。行を書くのは承認後だけ。
4. 確認する層は作者が求めたときだけ `--include` で足す（`reader` 評価 / `backup` 旧版 / `images` 画像の実体 /
   `chronos` / `publication` 出版の lock と出力 / `archives` 圧縮ファイル。骨格の範囲では `source` `references` も）。
5. 承認後、同じ指定に `--apply` と `--note "<改訂の理由の口語>"` を付けて作る。元に `_meta.yaml` が無ければ枝へ雛形を足す（既存があれば写すだけ。上書きしない。`--bootstrap` は使わない。168b などの中身は見本にしない）。
6. 完了の確認: 出力の `verify: OK`、`uv run python tools/novel_project_check.py novels/051a_作品名` が通ること、
   親の `_meta.md` の記録の状態、枝の `_meta.yaml` があること。四つを確かめてから完了と報告する。
7. 査証ログに、親・枝・範囲・理由を1行追記する（スキル `workspace-audit-log`。`AUDIT_LOG | OFF` の作品は書かない）。

## 守ること

- 黙って全体を写さない。dry-run を見せずに `--apply` しない。
- `_work/`（旧 `_writing/` `_metron/` `_story_reflection_op.*` `_story_work/` `_reader/_work/`）は、範囲によらず写さない。
  写すと、未計測の本文が計測済みに見える。
- 枝の METRON / CHRONOS / AUDIT_LOG は元の値を引き継ぐ。新規作品の検査レイヤの確認はしない。行が無いときは無いなりに写し、枝の表には足さない。行を書くのは承認後だけ（既定は OFF/OFF/ON。新規 `--bootstrap` の既定 ON は当てない）。
- 元に `_meta.yaml` が無い枝では、`--apply` が雛形から足す。検査レイヤ行（METRON など）とは別。
- METRON ON の元から本文を写した枝では、写した章に計測の記録が無い。完了報告に **未計測** と書き、枝で新しい章を
  書く前に後追い計測を次手にする（`novel_project_check --check-inspection-layers` が止める）。
- 改訂枝の作成は新規企画ではない。Gate B は再実施しない（設定の厚さのやり直しを明示されたときだけ検討）。
- 枝（または元）の `_meta.md` に `selected`・見せ方軸・表現ミックスが無いときは、本文を書く前に契約を入れるかを作者へ確認する。確認せずに書かない。比較用の枝にだけ入れると、元との比較条件が変わる。その旨を添える。入れると決まったら `novel-planning` の Gate B。断ったら `_meta.md` §3.5 に見送りを残す。書式と監査の順は `novel-project-readiness`「既存作の現行化」。
- 親のストーリー反映が途中（`TRUNK_BUSY`）なら分岐しない。終わってから分岐する。
- 同じ番号の無印が複数ある番号を無印から切るときは `AMBIGUOUS_TRUNK`。同じ枝文字のフォルダが複数あるときは `AMBIGUOUS_PARENT`。無印が重複していても、枝をパスで指定して切る分は止めない。止まったらスキル `novel-code-allocate` で一方を採番し直し、`config.md` の表と「資料上の別名」を揃えてから分岐する。
- 親フォルダ名を書いているファイル（`config.md` の「資料上の別名」など）は自動で書き換えない。dry-run の一覧を作者へ返す。
- 以後の執筆・清書・評価は、明示されたフォルダだけを対象にする。「051 を書いて」は元、「051a を書いて」は枝。
  曖昧なら一言確かめる。

## 一覧と差分

```bash
uv run python tools/novel_branch.py list novels/051_作品名
uv run python tools/novel_branch.py diff 051 051a --layer text,design
```

- 差分は層ごとの変更ファイル（内容差・片方だけ）、本文の章別・合計文字数（`novel_char_count.py` と同じ数え方）、
  設計書・人物表の見出し・番号項・欄の数の増減だけをチャットへ返す。本文の全文は出さない。
- 評価は各フォルダの `_reader/` に別に保存する。片方の点数をもう片方へ写さない。

## 第1版でしないこと

- 枝から元への反映（promote）、章単位の取り込み（absorb）、元の直しを枝へ追従させること。頼まれたら
  「第1版では並存まで」と返し、必要なファイルを作者が選んで手で写す場合は、元の該当ファイルを先に退避する。
- 10本以上の枝、`051ab_`・`051_a_` の形、`novels/` の子ディレクトリ分割。

## 関連

- 横断仕様: `workflow-specification.md`「改訂枝（作品分岐）」
- 採番・検証: スキル `novel-code-allocate`（`novel_code_allocate.py verify` が branch / parent_ID を見る）
- 人間向け: `docs/workflow/novel-revision-branch.md`
