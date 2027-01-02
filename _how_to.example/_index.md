# - 創作技法ファイル (how_to/)

葉は **既定では読まない**（この冒頭注記で足りる。行ごとや該当 README に発動条件を足してもよい）。例外として `genre/` の葉は、Plan Mode のジャンル軸が該当すれば必読である（「一からストーリーを出して」のような案出しでも、案を出す前に読む）。Plan Mode は索引からプロファイルに合う葉だけを選び、作品 `_meta.md` の selected に固定する。新しい葉を足すときは、このファイルに入口を1行置き、該当サブカタログに README または `_index.md` があればそこにも置く。作業用 `_how_to/_index.md` がある環境では、そちらへ追随するまで新葉は選定対象外。既存作品の selected は自動では増やさない。手順は `.rulesync/rules/rule-authoring.md`「2.2 創作技法葉の追加」。

0. **（画像参照・横断）** [`image_refs/novelai/README.md`](image_refs/novelai/README.md)
   - NovelAI Vibe / ポーション（`.naiv4vibebundle`）。普段使いは `_how_to/image_refs/novelai/` に置く。作品固有は `novels/<作品>/references/novelai/`。
0. **（創作技法パック）** [`howto_packs/README.md`](howto_packs/README.md)
   - **既定では適用しない。** Gate B で `pack_id` を書いた作品だけ展開する。既存 selected は増やさない。
0. **（ユーザスキル・雛形）** [`skills/_index.md`](skills/_index.md)
   - リポジトリに同梱する**雛形**の一覧。初回はここを **`_how_to/skills/<名前>/` にコピー**してから編集する（正本と副本の扱いは **`.rulesync/rules/concepts.md`**「正本と副本」）。
   - 既にコピー済みの**作業用**一覧は **`_how_to/skills/_index.md`** を正とする（雛形にないスキルが列挙されることもある）。
1. novelcore.md
   - 一般的な小説の文法。短句でも答えが届けば残す。会話が少ない場面の本文化は `episode/general/episode_sparse_dialogue.md`（既定では読まない）
1.5. ethos.md
   - 倫理的な決断、規範の差、忠義と恩義、共同体と個人の衝突を設計するときに選ぶ。既定では読まない。
1.6. [`tropes/`](tropes/README.md)（物語の型とあるある。人物・設定）
   - 葉は既定では読まない。各行の条件に当たるときだけ選ぶ。
   - [`tropes/yankee_aesthetics.md`](tropes/yankee_aesthetics.md) … 「ヤンキー美学」の適用を明示された場合、または不良文化の筋・意地・仲間・地元・過剰装飾が人物・集団の主要な軸となる場合に選ぶ（「友情」「義理」「派手」だけでは選ばない）。
   - [`tropes/zero_sum_mindset.md`](tropes/zero_sum_mindset.md) … ゼロサム思考・ハルピュイア型。盗賊・山賊・略奪者・ただ乗りする人物や集団が主要な軸となる場合、または奪う側と作る側の価値観の衝突を物語の推進力にする場合に選ぶ（「悪役」「強欲」だけでは選ばない）。
   - [`tropes/foreign_element.md`](tropes/foreign_element.md) … 異物導入。作品独自の要素（能力・技術・存在・知識・ルール改変）を既存の世界に持ち込み、その性質・制約・副作用の掘り下げ自体が物語の進行になる場合に選ぶ（魔法や異能が当たり前にある世界を背景にするだけでは選ばない）。
   - [`tropes/narou_magic.md`](tropes/narou_magic.md) … なろう系の魔法の定型（魔力の数値化・測定・属性の格付け・無詠唱・無自覚の無双など）を持つ魔法体系を設計する場合、またはその定型を使う・崩す場合に選ぶ（既定では読まない。魔法がある世界を背景にするだけ、なろう系の定型を使わない独自の体系だけ、迷宮の成長・ステータス表示だけでは選ばない。主人公の魔法一つが世界を変える帰結を追うときは `tropes/foreign_element.md` を併用する）。
1.7. [`literacy/`](literacy/README.md)（身分を読む知識。服・席・手紙などから立場を読む。文字の読み書き＝識字率のことではない）
   - 身分を読む知識（識字。文字の読み書きではない）。身分・財力・所属・関係を、服や席や手紙などの可視装置から読むときに選ぶ。ジャンル軸では選ばない。既定では読まない。各葉の発動条件に当たるときだけ読む。
   - [`literacy/dress.md`](literacy/dress.md) … 服飾・ドレス・衣装の格を、身分・財力・教養・政治の可視化として設計する場合、または夜会・茶会で装いを読んで立場や関係が動く場合に選ぶ（既定では読まない。令嬢もの・貴族ものというジャンル指定だけでは選ばない。画像用の配色・衣装は `world_wear.md`）。
   - [`literacy/etiquette.md`](literacy/etiquette.md) … 礼儀作法（挨拶・呼称・席次・紹介・エスコート・茶会や舞踏会の作法など）を、身分・親密さ・敵意・政治的立場の表明として設計する場合、または作法の違反や過剰な礼儀で立場や関係が動く場合に選ぶ（既定では読まない。令嬢もの・貴族ものというジャンル指定だけでは選ばない。装いの格は `literacy/dress.md`）。
3. novel_structure.md
   - 一般的な小説構造のデータベース
3.5. episode/（エピソード技法・雛形）
   - [episode/README.md](episode/README.md) … general（型・職業・対話・設計診断）と common（恋愛・描写・抜粋）の入口。
   - general: [episode/general/episode_.md](episode/general/episode_.md)
   - [動機の掘り下げ](episode/general/episode_motive_deepening.md) は動機の掘り下げ専用。ほかの工程では既定で読まない。
   - general（キャラクター・関係性）: [episode/general/episode_character.md](episode/general/episode_character.md) … 人物の描き分け（外見・性格・話し方）、バディー、乙女ゲーム心理、気安い関係を設計するとき。既定では読まない。
   - general（物語構造・ジャンル型）: [episode/general/episode_structure.md](episode/general/episode_structure.md) … 敵対する力・価値観の対立・軽重の混在などの構成原則、伝奇・村ホラー・なろう型の骨格を組むとき。既定では読まない。
   - general（世界観・職業・階層）: [episode/general/episode_world.md](episode/general/episode_world.md) … 奴隷の区分、貴族の使用人・商人・職人・ギルド・冒険者／狩人など、職業と階層の人物像を決めるとき。既定では読まない。
   - general（社会心理参照）: [episode/general/episode_social.md](episode/general/episode_social.md) … 人物の振る舞いに場の力（同調・内と外・借り・自分の選択の正当化・理由の取り違え・肩書き・居合わせた人の多さ・面子）を効かせたいとき。正しいことが言えない・止められない場面、身内びいき、全員が動かない場面など。属性の傾向（旧版の男女差）と追試の注意も含む。既定では読まない。恩義の通しの設計は `episode/general/episode_obligation.md`。
   - general（序盤／中盤／終盤／多人数テンポ）: [episode/general/episode_tempo_ensemble.md](episode/general/episode_tempo_ensemble.md)
   - general（展開エンジン／運用カード／勢い展開）: [episode/general/episode_engine_map.md](episode/general/episode_engine_map.md)
   - general（リアリティ）: [episode/general/episode_reality.md](episode/general/episode_reality.md)
   - general（足を引っ張る人物）: [episode/general/episode_hindrance.md](episode/general/episode_hindrance.md)
   - general（地の文モノローグ）: [episode/general/episode_monolog.md](episode/general/episode_monolog.md)
   - general（会話の少ない場面の本文化）: [episode/general/episode_sparse_dialogue.md](episode/general/episode_sparse_dialogue.md) … 口調が短い、沈黙指定、EXPRESSION が低い、会話を足さずに場面の下限へ届かせたいとき。既定では読まない。沈黙を話題で埋めるのは `episode/general/episode_dialogue.md`。内心モノローグが快楽の作品は `episode/general/episode_monolog.md`。
   - general（地の文の現場音）: [episode/general/episode_sound.md](episode/general/episode_sound.md) … 剣戟・打撃・足音・道具・布革・水火・環境などの音を地の文に置きたいとき。既定では読まない。独立行が既定。漫画の描き文字（効果音）とは別。語彙は本葉。文法の独立行は `novelcore.md`。
   - general（子エピソードによる増量。加筆工程で出来事を足して増やすときだけ読む。削減上限到達後の追加削減分も含む）: [episode/general/episode_sub_episode.md](episode/general/episode_sub_episode.md)
   - general（友人・偽味方・敵対者・敵の顔の庇護者・危機脱出・恩義・責任移行・部活／サークル・揺らぎ）: [episode/general/episode_friendship.md](episode/general/episode_friendship.md), [episode/general/episode_false_ally.md](episode/general/episode_false_ally.md), [episode/general/episode_antagonist.md](episode/general/episode_antagonist.md), [episode/general/episode_enend.md](episode/general/episode_enend.md), [episode/general/episode_crisis_escape.md](episode/general/episode_crisis_escape.md), [episode/general/episode_obligation.md](episode/general/episode_obligation.md), [episode/general/episode_responsibility_shift.md](episode/general/episode_responsibility_shift.md), [episode/general/episode_club_romcom.md](episode/general/episode_club_romcom.md), [episode/general/episode_circle_romcom.md](episode/general/episode_circle_romcom.md), [episode/general/episode_fluctuation.md](episode/general/episode_fluctuation.md)
   - general（物語の山と転）: [episode/general/episode_flow_peak_payoff.md](episode/general/episode_flow_peak_payoff.md)（流れ・山・オチの構造論。山・オチ・後味を設計するとき、読後に平坦さや約束の回収漏れを診断するとき）, [episode/general/episode_flow_break.md](episode/general/episode_flow_break.md)（流れ破壊と転の設計。転・中盤の反転・どん底を設計するとき、展開が予測どおりで単調なとき）。既定では読まない。ただし「平板なのでアレンジして」「プロットを変えて」などのプロットのアレンジの作業では、selected に無くても読む工程正本とする。
   - general（黄金律）: [episode/general/episode_golden_structure.md](episode/general/episode_golden_structure.md) … 三幕構成・ヒーローズ・ジャーニー・Save the Cat。作者が型を意識して選んだときだけ使う。既定の構造方針にしない（指定が無ければ型の位置は確率で揺らす）。
   - general（親密さのスロープ）: [episode/general/episode_intimacy_slope.md](episode/general/episode_intimacy_slope.md) … 二人の恋愛的な親密さが段階的に高まっていく過程（呼び方・距離・接触・自己開示・特別扱いなどの境界がどう解禁されていくか）を設計する場合、または恋愛関係の進み方が単調・唐突で直したい場合に選ぶ（既定では読まない。恋愛が背景にあるだけ、友情や家族の関係の深まりだけでは選ばない。友情の深まりは `episode/general/episode_friendship.md`、ラブコメのジャンルの約束と装置は `genre/romcom.md`、具体的な場面の候補は `episode/common/` の親愛系）。
   - general（婚約からの離脱）: [episode/general/episode_engagement_departure.md](episode/general/episode_engagement_departure.md) … 家や周囲が決めた婚約から主人公が離れる、または婚約の中身を組み直して自分で選ぶ立場へ移る物語（婚約破棄・婚約解消・許嫁や政略結婚からの離脱・契約婚の組み直し・選び直し・非婚・別の家や土地への移籍）の流れを設計する場合に選ぶ（既定では読まない。婚約が背景の設定にあるだけでは選ばない。悪役令嬢の破滅回避・断罪・ざまぁのジャンルの約束は `genre/akuyaku_reijo.md`）。
   - common: [episode/common/epsode_common.md](episode/common/epsode_common.md)
4. （旧 epsode_common.md は episode/common/ へ移動）
5. rewrite.md, word_change.md
   - 文章校正の時に使う
   - 短句に欠けた既知の条件を同じ発話で補うのは清書。新しい往復は加筆（`novelcore.md` 会話）
   - 清書稿は `_novel_text_backup/` に旧版を退避したうえで `_novel_text/` を直接更新する
   - 旧版は `_novel_text_backup/` に **`<元ファイル名>_vNNN.md`** 形式で退避する
   - 清書稿の保存先・バックアップ・`_novel_text` への反映はスキル **novel-refinement-output**（`.rulesync/skills/novel-refinement-output/SKILL.md`）と **`.rulesync/rules/overview.md` §2.5** を参照
5.1. length_ops.md
   - 文章の伸縮操作規定。清書・規定量調整（目標字数への伸縮）・加筆／改稿工程へのエスカレーションのときだけ読む。出来事（CANON）を変えない操作と、加筆・改稿工程に属する操作の境界、検査と停止条件。削減上限到達後は冗長を残さず、追加削減と子エピソード案へ振る（承認後）。報告では場面の下限（`chars_floor`）と言い、章の目標字数と混ぜない。会話の少ない場面で同一物の再計測で下限を埋めない（`episode/general/episode_sparse_dialogue.md`）
5.2. slop_patterns.md
   - 低品質文（スロップ）の反面教師の文例集。意味破綻・過剰圧縮・頻度型の定型・構成・記号の5系列。**本文の起草・清書と、あらすじ・案・章題・ログラインを出す前に必ず読む**（`rewrite.md` と同じ工程正本で、selected に無くても読む）。定型句の機械候補は `novel_text_rewrite_lint.py --profile slop`
6. name_creature.json
   - 人名、クリーチャー名を考えるときの参考にする
   - 人物命名時は、原則としてスキル **character-naming**（`.rulesync/skills/character-naming/SKILL.md`）と **weighted-pick** を併用し、`tools/json_weighted_pick.py` で候補抽出する
6.5. naming.md
   - 小説のタイトル命名、コンセプトに沿った名前の付け方などの技法まとめ。題の開示は明記既定（情報枠はV。I〜IVは型枠として候補。なろう・Web・商品棚を同じ向き。文学寄りは作者明示時）
6.6. naming_kanji_emblem.md
   - 漢字エンブレム命名（当て字・義訓・既存名の読みを保った漢字改修）の生成法・系統・検品の基準と命名例。**既定では読まない。** 漢字の当て字・義訓・漢字エンブレム風の表記、または既存名の読みを保った漢字改修を求められたときだけ読む（「和風の名前」「漢字の人物名」だけでは読まない）。スキル **kanji-emblem-naming** の工程正本なので、そのときは selected に無くても読む。
6.7. synopsis_presentation.md
   - Gate B で期待と回収先を記録するときは「読者の期待と回収計画」の記入例を参照する。
   - 物語案・`proposal.md` のログライン・あらすじ・キャラクター紹介・チャットモードのあらすじと選択肢、および `design_specification.md` の章構成を書くときは、出す前に必ず読む。Gate B4 の口語化と、設計の章出来事の因果検査（Gate B4・単独起動・プロットのアレンジの反映のあと）でも使う。章項の「しない」を括弧に分けるときと本文の起草では、通読せず「核と執筆注」と A11 を読む。清書では通読しない。本文・清書で型名遮断を体勢伏せと誤読しそうなときは「型名と体位・体勢」だけ読む（起草では「核と執筆注」と A11 に足す）。上記以外では読まない。型名・ジャンル葉の名前・ID・カタログ短縮（葉のあだ名）を案に出さず、人物・出来事・選択で見せる基準。型名は出さない。体位・体勢は伏せない（「型名と体位・体勢」）。章項は「誰が何をした」口語1文で、なぜ動いたかが同じ項か直前の項で指せる（因果検査・反パターン A8）。決まりを概念や比喩でまとめない（反パターン A9）。作中台詞の手順符丁はどこまでするかを文で言い切る（反パターン A10。名前呼び・相づち・設計が一言と指定した発話は開かない。本文の一言セリフは `novelcore.md`「会話」）。しない側は括弧の執筆注とし、本文に起こさず内容は守る（反パターン A11）。一般語の作者略号（苗字・呼び捨て等）は誰が誰を何と呼んだかへ開く。反パターン、合格例、出す前の検査。
6.8. showing_axes.md
   - 見せ方軸（人物の見せ方）。人物と筋は変えずに、内心をどこまで語るか、強さを誰に評価させるか、作品の構えなどで作風の時代・ジャンル臭を決める軸と時代プリセット。**既定では読まない。** 企画（Gate B）で作者が作風・時代感・見せ方を指定したとき、selected のジャンル葉に既定プリセットがあるとき、既存作品で作者が見せ方の指定を求めたとき（限定更新）だけ読み、作品 `_meta.md` の「見せ方軸」節を埋める。採ったら selected に入れる。指定が無ければ読まずに「指定なし」と記録する。執筆・清書は `_meta.md` の節を正とする。手順はスキル **novel-planning**。
6.9. expression.md
   - 表現ミックス（文章のウェイト）。通常小説の本文で何を厚く書くかの相対重み。**既定では読まない。** `_meta.md` の「表現ミックス」節の **状態が ON** のとき（新規の既定は ON。OFF は作者が明示したときだけ。節が無ければ OFF）、または作者がミックスの指定を求めたときだけ読む。検証は `tools/novel_expression_mix.py … validate`。完了ゲートにしない。手順はスキル **novel-planning**。
   - `expression/classification_guide.md` — 種類分けの基準（本文を一文ずつカタログの種類へ振る決まり）。**既定では読まない。** 公式の重みを、作者が直した前後の差から決める作業のときだけ読む。起草・清書では読まない。
7. world_wear.md
   - 世界の色彩や、人物デザインを考えるときの参考にする
7.1. world_glossary.md
   - `world.md` の用語集（`## 用語` / `## 用語（承認待ち）`）の書式、作品固有の新しい名前・仕組みを書くときの宣言、用語照合の判定と報告の雛形。既定では読まない。`world.md` を作る・用語を足すとき、起草・清書で新しい名前や仕組みを書きたくなったとき、用語照合を行うときだけ読む。工程正本なので selected に無くても読む。
7.2. [`status_display.md`](status_display.md)
   - 章末ステータスの型（通知ログ・ステータス窓・差分・経験ログ・鑑定書）のテンプレートと、本文内の通知（天の声・神の告知・システム表示・鑑定）の演出の例。既定では読まない。作品の config.md が `CHAPTER_STATUS | TEXT` のとき、本文内の通知を使うとき、Gate A / Gate B で型や演出を選ぶときにだけ読む。規則の正本は `workflow-specification.md`「章末ステータスの表示（CHAPTER_STATUS）」。
7.5. [`genre/`](genre/README.md)（ジャンル別・横断創作リファレンス）
   - **発動条件**: Plan Mode のジャンル軸（依頼文・`config.md` のジャンル・キーワード）が次のいずれかに該当するとき、その葉を必読とする。該当しないときは読まない。
   - [`genre/inshu_mura.md`](genre/inshu_mura.md) … 因習村・閉鎖的村落。地理、共同体、禁忌、儀礼、排除、秘密、物語構造、配慮。
   - [`genre/isekai_craft.md`](genre/isekai_craft.md) … 異世界クラフト。技術ツリー、スキル制約、社会波及、発明と障害。
   - [`genre/isekai_modern_knowledge.md`](genre/isekai_modern_knowledge.md) … 異世界現代知識無双。知識範囲、解説演出、受容の階梯、実装の壁、考証。
   - [`genre/dungeon.md`](genre/dungeon.md) … ダンジョンもの。迷宮法則、生態系、探索ループ、経済、成長、パーティ、感情設計。
   - [`genre/akuyaku_reijo.md`](genre/akuyaku_reijo.md) … 悪役令嬢。原作知識、破滅回避、人物ロール、断罪、ざまぁ、話法。
   - [`genre/yaminabe_hybrid.md`](genre/yaminabe_hybrid.md) … 闇鍋・多題材混交。出汁（推進軸・計測・不可逆性）、鍋の運用、摩擦設計、品質検定。
   - [`genre/human_drama.md`](genre/human_drama.md) … 現代日常・家族・ヒューマンドラマ（非事件型）。家族再生、共同生活、介護、喪失、居場所、仕事と人生、差分の設計、結末の型。
   - [`genre/romcom.md`](genre/romcom.md) … ラブコメ・恋愛主軸。実関係と認知関係のずれ、装置、関係類型、進行段階、両片思い、恋愛群像。
   - [`genre/taisho_roman.md`](genre/taisho_roman.md) … 大正ロマン（物語様式）。新旧の同居、家制度、境界人、参照系統、年代レイヤー、時代が踏みに来る結末。
   - [`genre/sekaikei.md`](genre/sekaikei.md) … セカイ系。ぼくときみの関係と世界危機の直結、中景の希薄化・機能不全、拡大写像、連動の強度、距離・通信・記憶、終幕の型、偽セカイ系の失敗例。
   - [`genre/pirate.md`](genre/pirate.md) … 海賊もの。私掠、正統性、船内社会、稼業、末路。空賊・宇宙海賊などの派生を含む（海賊が敵役・脇役として出るだけでは必読にしない）。
8. reader.md
   - 小説の書評・下読みを行うときに使うレビュアープロンプト
   - 評価観点（キャラクター、プロットの完成度、文章力、わかりやすさ、独創性など）と、5段階評価・読後感の期待値・改善サイクルといった出力フォーマットを定義する
   - First Reader Modeの記述を参考にする。ログの出力も必ず行う。
9. standard_reader.md
   - 一般読者の「興味」と「第一印象」を判定するためのプロンプト。ペルソナに基づき、冒頭の掴みや読み飛ばしの有無をシビアに評価する。
9.5. reader_walk.md
   - 一般読者ペルソナが場面ごとに感想と突っ込みを残す。既定は未読の残り全部。作品評価は採点せず、必要時だけペルソナ反応メタデータを記録する。スキル **novel-reader-walk**。
10. tag.md
   - キャラクターごとの画像タグを作成する。新規運用ではスキル **manga-prompt-ir** を優先し、`tag/characters/<character_id>.yaml` を人間編集用の正本、`tag/<romaji>.md` を既存バッチ互換出力として扱う
   - `tag/<romaji>.md` の見出し・**Danbooru Tags** 行の置き方は、Forge 一括生成（`tools/image_provider_novel_tag_batch.py`）と整合させるため、同ファイル内「Markdown ファイル形式（機械抽出と整合）」およびスキル **novel-tag-md-format** を参照
   - 目・髪・肌・種族など**固定特徴が状況ブロック間で抜けなく一貫しているか**は、スキル **novel-tag-character-consistency**（`.rulesync/skills/novel-tag-character-consistency/SKILL.md`）で確認
10.5. character_checklist.yaml, character.md.example
   - `character.md` の必須ラベル・任意ラベル・条件付き子項目を宣言するチェックリスト雛形。運用時は `_how_to/character_checklist.yaml` にコピーして調整する
   - `tools/novel_character_md_check.py` とスキル **novel-character-profile** で参照する
10.6. character_profile_prose.md
   - 人物プロフィールの圧縮句をほぐす（欄の層分け）。性格などの短句を、気質（性格に残す）・この話での決め方（目標・倫理観）・一度の出来事（設計の章項へ戻す）・知らないことの処理（倫理観・口調）に分ける。いつ・誰に・何をする／しない・なぜは句の意味を資料で確かめる観点で、性格欄の記載条件ではない。資料から取れない句は推測で埋めず要確認。**既定では読まない。** `character.md` を作る・直すとき（B4 の掘り下げを含む）、「性格欄をほぐして」と頼まれたとき、本文・あらすじ・章項を書く前に性格欄の意味の取れない短句に当たったときだけ読む。全件必読にしない。手順はスキル **novel-character-profile**。
11. （執筆前チェック）スキル **novel-project-readiness** … `tools/novel_project_check.py` で必須資料・`_novel_text` / `_reader` 等を確認（`.rulesync/rules/overview.md` と併用）
11.5. （エピソード抽選）スキル **content-pick-registry**
   - 命名・口調・フック・進行の入口を `list_id` で宣言。
   - **MD 正本 → sync → JSON → registry** の流れで拡充。
   - 一般向け手順雛形: [`skills/episode-general-pick/SKILL.md`](skills/episode-general-pick/SKILL.md)
   - 抽選 CLI: `tools/novel_pick_registry.py`
12．manga.md, manga_tag.md, manga_tag_step2.md
   - **manga.md**: 本文から漫画ページIRを起こす手順・YAML構造・**バリアントとタグ注入の優先**（実装と同一の表）・検証の参照先。コマ割りの設計の中心。
   - **manga_tag.md**: コマ・シーン向けの**英語タグ例・語彙**（体勢等）。IRの正本や variant の機械仕様の説明は manga.md に譲る。**Step1／`prompt_tags` 中心**。
   - **manga_tag_step2.md**: **Step2（ページ生成・抽象レイアウト・`step2_summary`）** を編集するときに必ず参照する短いチェックリストと役割分担。雛形は `_how_to.example/manga_tag_step2.md`。
   - 新規運用ではスキル **manga-prompt-ir** を優先し、`manga/pages/manga_XX_pYY.yaml` を正本、`manga/manga_XX.md` を既存バッチ互換出力として扱う
   - 中間データは作り直し可能だが、日本語の意味、人物関係、セリフ帰属、コマの段・大小・読み順は失わない
13. meta.md
   - 小説のメタ情報を管理する。外部投稿用（キャッチコピー、紹介文、タグ）と内部管理用（執筆ステータス、AIへの引き継ぎ指示、伏線管理）の両方を扱う。
   - 執筆の開始時・終了時に参照・更新することで、長期的な執筆の継続性を担保する。
14.（カクヨム向けルビ）雛形 `skills/kakuyomu-convert/`
   - ユーザ作業用に `_how_to/skills/kakuyomu-convert/` へコピーして使う。最短手順は `USER_HINTS.md`（**コピー**／**カクヨムプラグイン**の2点）。`kakuyomu.csv.example` は同梱。実装は `_how_to/tools/kakuyomu_ruby_apply.py`
15. physical_assessment.md
   - フィジカルアセスメント・身体観察執筆参照資料（視診・触診・聴診・問診、ケアと観察の二重性、バイタル・スケール目安、描写チェックリスト）。医療・看護・病棟・看病場面を詳細に描く作品で選定する。既定では読まない。
