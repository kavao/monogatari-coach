# Image Generation

Image Provider は、Forge WebUI / NovelAI / Grok / OpenAI / OpenRouter などの provider へプロンプトを渡し、画像ファイルとメタ情報を保存する運用です。

画像生成全体の呼称とコマンド例では `image_provider_*` を使います。`provider=forge` は引き続き Forge WebUI を指す正式な provider 名です。

## 関連ファイル

- 実行クライアント: [`/tools/image_provider_generate.py`](../../tools/image_provider_generate.py)
- 既存画像のImage2Imageリライト: [image-provider-edit.md](image-provider-edit.md)
- 漫画ページ一括生成: [`/tools/image_provider_novel_manga_batch.py`](../../tools/image_provider_novel_manga_batch.py)
- キャラタグ一括生成: [`/tools/image_provider_novel_tag_batch.py`](../../tools/image_provider_novel_tag_batch.py)
- 本編起草前の人物プレビュー（タグと任意の立ち絵）: [character-preview.md](../workflow/character-preview.md)
- 設定: [`/config/image_generation.json`](../../config/image_generation.json)
- 環境変数テンプレート: [`/.env.example`](../../.env.example)
- 詳細スキル: [`image-provider`（旧 `forge-txt2img`）](../../.rulesync/skills/forge-txt2img/SKILL.md)
- 漫画ページ IR・検証・パイプライン: [manga-prompt-ir.md](manga-prompt-ir.md)
- コマ画像をネームの枠へ組んだ PSD と PNG（フキダシの下書き・枠の比率でのコマ生成・クリップスタジオでの仕上げ）: [manga-assemble-psd.md](manga-assemble-psd.md)
- 写植と領域合成（ローカル）。吹き出しの native / NovelAI 空泡（先）/ local 退避: [manga-page-edit.md](manga-page-edit.md)
- 互換 Step1/Step2・タグ生成テンプレ: [manga-tag-generation.md](manga-tag-generation.md)
- 挿絵・表紙 IR・バッチ生成: [illustration-prompt-ir.md](illustration-prompt-ir.md)
- Step2 編集時の必読チェック（創作技法・`_how_to`）: [`_how_to.example/manga_tag_step2.md`](../../_how_to.example/manga_tag_step2.md)

---

## provider の一覧と使い分け

`config/image_generation.json` の `providers` に登録されている provider は次のとおりです。

| provider | モデル | 主な用途 |
|----------|--------|---------|
| `forge` | UI で読み込んだ Checkpoint（SDXL / Flux） | ローカルコマ生成 |
| `novelai` | 描画時は NovelAI 5（既定 `nai-diffusion-5-full` / alias `v5`・`novelai5`）。Curated は `v5-curated`。Vibe は `v4-5-full` | コマ生成（クラウド）・挿絵・表紙 |
| `grok` | `grok-imagine-image-2.0` | キャラタグ一括・単体画像・背景資料生成（background-concepts） |
| `grok_pro` | `grok-imagine-image-2.0` | 漫画ページ生成（step1-pages / step2-pages）。挿絵は明示したときだけ。1.0 は `--model standard`、quality slug は `--model quality` |
| `openai` | `gpt-image-2`（旧 `gpt-image-1.5` も明示指定可） | ページ生成の代替 |
| `openrouter` | `google/gemini-2.5-flash-image` など | OpenRouter 経由の画像生成 |

`grok` と `grok_pro` は同じ xAI API エンドポイントを使いますが、`config/image_generation.json` の `default_model` が異なります。ツール内部では同系として扱います。`grok_pro` は provider 名の互換名です。

`grok-imagine-image-pro` は 2026-05-15 退役対象で、quality slug へ寄せています。**quality slug は 2026-11-02 に退役**し、以後の同名要求は `grok-imagine-image-2.0` の `quality=low` で処理されます。このリポジトリの `grok` と `grok_pro` の既定 model は 2.0 です。

xAI の画像生成は `resolution: 1k / 2k` と `aspect_ratio` を受け付けます。代表 preset は `square` = `1:1`、`portrait` / `manga_b5_portrait` = `3:4`、`book_cover` / `cover_portrait` = `2:3`、`story_vertical` = `9:16`、`landscape` / `wide` = `16:9` です。2.0 は `21:9` / `5:2` も受けます。

---

## .env の provider 既定値

`--provider` を省略したとき、バッチツールは `.env` の下記変数を参照します。

```dotenv
MONOCRI_ENV_VERSION=2026-12-27

NOVELAI_ACCESS_TOKEN=
XAI_API_KEY=
OPENAI_API_KEY=
OPENROUTER_API_KEY=

# キャラクタータグ一括生成 (image_provider_novel_tag_batch.py)
MONOCRI_CHARACTER_TAG_PROVIDER_DEFAULT=novelai

# 漫画コマ生成 (--source step1-panels)
MONOCRI_MANGA_STEP1_PROVIDER_DEFAULT=novelai

# 漫画精密ページ生成 (--source step1-pages)  ← 既定: grok_pro（model は grok-imagine-image-2.0）
MONOCRI_MANGA_STEP1_PAGES_PROVIDER_DEFAULT=grok_pro

# 漫画ページ生成 (--source step2-pages)  ← 既定: grok_pro（同上）
MONOCRI_MANGA_STEP2_PROVIDER_DEFAULT=grok_pro

# 漫画背景概念生成 (--source background-concepts)
MONOCRI_MANGA_BACKGROUND_PROVIDER_DEFAULT=grok

# 挿絵・表紙生成 (image_provider_novel_illustration_batch.py)  ← 既定: NovelAI 5
MONOCRI_ILLUSTRATION_PROVIDER_DEFAULT=novelai
MONOCRI_ILLUSTRATION_MODEL_DEFAULT=v5
MONOCRI_ILLUSTRATION_ASPECT_RATIO_DEFAULT=book_cover
MONOCRI_ILLUSTRATION_RESOLUTION_DEFAULT=2k

# Forge のモデル族 (sdxl / flux)
MONOCRI_FORGE_MODEL_FAMILY_DEFAULT=

# 漫画バッチ (image_provider_novel_manga_batch.py) のみ。provider=grok_pro かつ
# コマンドに --aspect-ratio を付けないとき、Grok の既定（多くは config の 1:1）の代わりに使う。
# 例: manga_b5_portrait（3:4） / story_vertical（9:16） / 3:4 など
MONOCRI_MANGA_GROK_PRO_DEFAULT_ASPECT_RATIO=

# 漫画ページの色モード既定（monochrome / limited_color / full_color）
# ページYAMLの color_palette.mode が無いときのフォールバック。
MONOCRI_MANGA_COLOR_MODE_DEFAULT=monochrome
```

優先順位: CLI `--provider` > `.env` 用途別変数 > `config/image_generation.json` の `default_provider`

**漫画バッチの縦横比**: CLI `--aspect-ratio` が **最優先**。未指定かつ実際のプロバイダが `grok_pro` のときだけ `MONOCRI_MANGA_GROK_PRO_DEFAULT_ASPECT_RATIO` が `aspect_ratio_preset` に効く（それ以外のプロバイダでは無視）。

**漫画ページの色モード**: 優先順位は CLI `--color-mode` > ページYAMLの `color_palette.mode` > `.env` の `MONOCRI_MANGA_COLOR_MODE_DEFAULT` > スキーマ既定 `monochrome`。`--color-mode` はその実行だけの上書きで、YAML を自動変更しません。`novel_prompt_ir_validate.py` は `color_palette.mode` と `manga.visual_tags` / `render_instruction` の矛盾を WARNING として出しますが、センターカラーや扉絵だけカラーなどの例外を想定し、通常運用では自動修正・通常エラー化しません。

**挿絵バッチの既定値**: `image_provider_novel_illustration_batch.py` は CLI 未指定時に `MONOCRI_ILLUSTRATION_PROVIDER_DEFAULT`、`MONOCRI_ILLUSTRATION_MODEL_DEFAULT`、`MONOCRI_ILLUSTRATION_ASPECT_RATIO_DEFAULT`、`MONOCRI_ILLUSTRATION_RESOLUTION_DEFAULT` を参照します。既定は NovelAI 5（`novelai` / `v5`）、`book_cover`（2:3）です。`2k` は Grok 向けで、NovelAI では使いません。モデル名は空なら provider の `default_model`（NovelAI 5）を使います。

**不足確認**: `.env.example` の更新後は `python tools/env_check.py` を実行します。`MONOCRI_ENV_VERSION` の不一致、新しいキーの不足、選択中 provider に必要な API キー不足をまとめて表示します。

---

## API キーの取得先

API キーやトークンは `.env` に保存します。公開リポジトリ、チャット、スクリーンショットに貼らないでください。

### NovelAI

`provider=novelai` を使う場合は、`.env` の `NOVELAI_ACCESS_TOKEN` に NovelAI の Persistent API Token を入れます。

NovelAI 公式ドキュメントでは、User Settings の Account 画面にある **Get Persistent API Token** から API 用トークンを取得できます。新しいトークンを生成すると古いトークンは無効になるため、既に別ツールで使っている場合は更新漏れに注意します。

- 公式: [NovelAI Account settings](https://docs.novelai.net/en/text/usersettings/account/)
- `.env`:

```dotenv
NOVELAI_ACCESS_TOKEN=取得したPersistent API Token
```

### NovelAI V5 精密参照

「制服姿の立ち絵を1枚。standard を絵柄に使って、消費量も確認して」と依頼できます。Monogatari Coach は送信条件を提示し、承認後に生成します。

**本番対応は V5 Full の通常生成、絵柄画像1枚、強度1.0です。** Curated、他の強度、人物・衣装・人物と絵柄の複合参照、複数参照はプレビューまでです。ポーションと同時に使えません。精密参照を指定した場合は既定のポーションを読み込みません。

共通の絵柄画像は `_how_to/image_refs/novelai/precise/style/standard.png` に置きます。配置だけで自動適用されることはありません。単発はリポジトリ直下を基準に、例えば次の内容を `params.json` に保存します。

```json
{
  "provider": "novelai",
  "model": "v5-full",
  "prompt": "a sunlit herb garden, watercolor sky",
  "output_dir": "outputs/novelai",
  "count": 1,
  "precise_references": [
    {"path": "_how_to/image_refs/novelai/precise/style/standard.png", "type": "style", "strength": 1.0}
  ]
}
```

人物タグ、挿絵・表紙、漫画の場合は作品の `_meta.yaml` の既存の `novelai` に次の設定を加えます。既に `precise_reference_sets` がある場合は `standard_style` だけを追加します。画像パスの基準は作品フォルダです。

```yaml
novelai:
  precise_reference_sets:
    standard_style:
      - path: ../../_how_to/image_refs/novelai/precise/style/standard.png
        type: style
        strength: 1.0
```

次の例はプレビューと承認後の生成を分けています。人物タグの例では、作品名と人物IDを実際のものに置き換えてください。

```powershell
# 単発の設定と見積もりを無通信で確認します
uv run python tools/image_provider_generate.py --params params.json --measure-anlas --dry-run

# 人物タグから紹介立ち絵を1件に絞る場合のプレビューです
uv run python tools/image_provider_novel_tag_batch.py "novels/051_作品名" --provider novelai --only-char hero --variant-id 100_intro --novelai-precise-reference-id standard_style --measure-anlas --dry-run
```

`sendable` が `true` であること、参照画像、プロンプト、解像度、保存先、費用を確認してください。単発の例で承認した場合は、そのプレビューの `plan_sha256` を下のプレースホルダーに入れて実行します。

```powershell
# 承認した単発の1枚を生成し、残高差を表示します
uv run python tools/image_provider_generate.py --params params.json --measure-anlas --approve-sha256 "<単発のplan_sha256>"
```

人物タグ用コマンドでも同様に、承認したコマンドの `--dry-run` を `--approve-sha256 "<そのplan_sha256>"` に置き換えます。挿絵と漫画で複数ページを選ぶときは `--min-page` と `--max-page` で範囲を指定します。画像・プロンプト・保存先などの変更時は再確認が必要です。出力先にPNGと設定JSONが保存されます。

#### 複数の画像を計画する

1回の生成計画は合計10枚までとし、全ページの一括生成は対象外です。

人物は `--only-char hero friend`、衣装は `--variant-id 001_normal 002_garden` のように複数選べます。同じプロンプトから候補を増やすには、単発の JSON で `count`、人物タグ・挿絵・漫画では `--count` を指定します。候補ごとに seed が1ずつ増えます。

```powershell
# 2人の紹介立ち絵を各2枚、合計4枚で参照加算は20 Anlasです
uv run python tools/image_provider_novel_tag_batch.py "novels/051_作品名" --provider novelai --only-char hero friend --variant-id 100_intro --count 2 --novelai-precise-reference-id standard_style --dry-run
```

承認には一覧の先頭にある計画全体の `plan_sha256` を使います。[NovelAI の生成ガイドライン](https://image.novelai.net/docs/doc.json) に沿い、対話端末ではコマンド実行で1枚目を開始し、次の画像は Enter で開始、q で中断します。非対話実行や中断後は、同じ承認済みコマンドに `--item 2` のように未試行の番号を付け、その1枚だけを生成します。条件や順序を変えた場合は計画を再確認します。

- 絵柄参照の追加分は1枚5 Anlasです。832×1216、24ステップでの実測例は合計5 Anlasでした。基本料は利用条件で変わります。`--measure-anlas` は任意です。生成前の照会に失敗すると送信を止め、生成後の照会に失敗すると差額を未確認として扱います。同時に別の生成を行うと残高差に含まれます。
- 寸法とステップを省略した場合は832×1216、24ステップです。各入口の縦横比指定は優先されます。seed を省略すると同じ条件から同じ値を決めます。別の1枚を作るときは単発の `seed` または一括の `--seed` を変えてプレビューし直します。
- 同一承認での再送信を防ぐため、送信直前に保存先の `.precise/` に試行記録を作ります。通信失敗時は課金の有無を確認してから次の生成を判断してください。

### NovelAI Vibe Transfer

`tools/image_provider_generate.py` の NovelAI provider は、Vibe Transfer / ポーション用に `reference_image_paths` または `reference_image_multiple` を受け付けます。

このツールの Vibe Transfer 経路では、`model` を省略すると自動で `nai-diffusion-4-5-full` になります。V5 を明示して Vibe 用の画像を付けるとエラーになります。

キャラタグ一括や通常のコマ生成の標準は **参照なしの `nai-diffusion-5-full`** です。作品 `_meta.yaml` の `portion_default` は `none` にします。フラット画風の Vibe が要るときだけ `--novelai-portion-id cross_flat` を付けます（そのジョブは V4.5 になります）。

- `reference_image_paths`: PNG / JPEG / WEBP / `.naiv4vibe` / `.naiv4vibeBundle` のパス配列。`.naiv4vibe` / `.naiv4vibeBundle` は、ファイル内の `encodings.*.encoding` を優先して NovelAI API へ渡します。画像を含む形式なら画像も読み込みます。
- `reference_image_multiple`: 画像をbase64化した文字列配列。`data:image/...;base64,` 付きでも受け付けます。
- `reference_information_extracted_multiple`: 各参照の Information Extracted。**スカラー**のときはバンドル内 `importInfo` への乗数（省略時 `1.0`）。**配列**のときはスロットごとの絶対値。
- `reference_strength_multiple`: 各参照の Reference Strength。**スカラー**のときはバンドル内 `importInfo.strength` への乗数（省略時 `1.0`）。**配列**のときはスロットごとの絶対値。`.naiv4vibebundle` の `vibes[]` ごとに `importInfo` を読み、比率を保ったまま乗算する。
- `normalize_reference_strength_multiple`: V4系の複数参照正規化。バンドル内メタで strength が複数値のときは比率維持のため自動で `false`。PNG 単体などは既定 `true`。

#### strength / IE の指定方式まとめ

| 入力方式 | `reference_strength_multiple` の扱い | `reference_information_extracted_multiple` の扱い |
|----------|--------------------------------------|---------------------------------------------------|
| **スカラー**（例: `0.5`） | バンドル内 `importInfo.strength` への乗数。バンドル内 vibe ごとの比率を保ったまま全件に適用。 | バンドル内 `importInfo.information_extracted` への乗数。 |
| **配列**（例: `[0.45, 0.6]`） | スロットごとの絶対値として直接送信。件数は `reference_image_multiple` の件数と一致が必要。 | スロットごとの絶対値。 |
| **省略**（指定なし） | スカラー乗数 `1.0` として動作（バンドル値をそのまま使用）。 | 同左。 |
| **base64 直指定**（`reference_image_multiple` に base64 のみ） | `importInfo` がないため、PNG 等のプレーン参照と同じ既定値（strength `0.6`）× スカラー乗数で件数補完。 | 既定値（IE `1.0`）× スカラー乗数で件数補完。 |

> **注意**: base64 直指定時にスロットごとの絶対値を使いたい場合は、`reference_strength_multiple` と `reference_information_extracted_multiple` を件数と同じ長さの配列で明示します。

#### params JSON 例

ポーションファイルを渡す場合:

```json
{
  "provider": "novelai",
  "prompt": "1girl, fantasy, detailed, cinematic lighting",
  "negative_prompt": "lowres, blurry, bad hands",
  "model": "nai-diffusion-4-5-full",
  "reference_image_paths": ["_how_to/image_refs/novelai/2026-05-17_flat.naiv4vibebundle"],
  "reference_information_extracted_multiple": [1.0],
  "reference_strength_multiple": [0.6],
  "normalize_reference_strength_multiple": true,
  "output_dir": "outputs/novelai",
  "file_prefix": "novelai_vibe",
  "count": 1
}
```

PNG / JPEG / WEBP を参照画像として使う場合も同じ `reference_image_paths` に指定します。

```json
{
  "provider": "novelai",
  "prompt": "1girl, fantasy, detailed",
  "negative_prompt": "lowres, blurry, bad hands",
  "model": "nai-diffusion-4-5-full",
  "reference_image_paths": ["outputs/references/style.png"],
  "reference_information_extracted_multiple": [1.0],
  "reference_strength_multiple": [0.6],
  "output_dir": "outputs/novelai",
  "file_prefix": "novelai_vibe",
  "count": 1
}
```

#### 実行手順

まず `--dry-run` で `reference_image_multiple` が入っていることを確認します。dry-run では長いbase64/encoding文字列は伏せ字表示になります。

```powershell
python tools/image_provider_generate.py --params path\to\novelai_vibe_params.json --dry-run
```

ユーザー承認後に本番実行します。本番は Anlas/API 消費が発生する可能性があります。

```powershell
python tools/image_provider_generate.py --params path\to\novelai_vibe_params.json
```

生成後は、`output_dir` に PNG と同名 JSON が保存されます。同名 JSON の `novelai_payload_request.parameters.reference_image_multiple` に、ポーションまたは参照画像由来の値が記録されます。

#### 調整目安

- `reference_strength_multiple` / `reference_information_extracted_multiple`（漫画バッチ・`.env`）: バンドル内 `importInfo` への**乗数**。基本は `1.0`（NovelAI UI エクスポート値どおり）。全体を薄めたいときは `0.5` など。
- バンドル内 vibe ごとの比率は維持される（例: 0.22 と 0.2 → 乗数 0.5 で 0.11 と 0.1）。
- スロットごとに絶対値を直接指定したいときは params JSON で配列 `[0.45, 0.6]` を渡す（乗数モードではない）。
- 係数は `0.01`〜`1.0` の範囲に自動 clamp されます。`0` を渡しても `0.01` として送信されます（API の不定挙動を回避するための下限）。

#### 困ったとき

- 「Vibe Transfer は NovelAI V5 では未提供」と出るときは、参照画像付きジョブに V5 を明示しています。`model` を `v4-5-full` にするか、参照を外します。
- 通常のコマ生成で V4.5 に戻したいときは、params または CLI で `model` を `v4-5-full` にします。
- HTTP 500 だけが返るときは、`uc_preset` を 4（Heavy）以上にし、`v4_prompt` が付いているか `--dry-run` で確認します。

### xAI / Grok

`provider=grok` または `provider=grok_pro` を使う場合は、`.env` の `XAI_API_KEY` に xAI Console の API キーを入れます。

`grok` と `grok_pro` の既定 model は `grok-imagine-image-2.0` です。1.0 に戻すときは `--model standard`、quality slug は `--model quality`（2026-11-02 退役予定）です。quality の config 既定は無く、省略するとリクエストに `quality` を載せず、API の auto（生成は low、編集は medium）になります。固定するときは `--grok-image-quality low` または `medium` です（CLI では `auto` も受けますが、並び比較には使いません）。優先順位は model が CLI > params JSON > config 既定、quality が CLI > params JSON > 未指定です。OpenAI や NovelAI に `--grok-image-quality` を付けるとエラーになります。

`--dry-run` では `resolved_model` が出ます。本番後のメタ JSON では `response_model` で実際にサーブしたモデルを確認できます。

2K の目安料金（公式、比較用）: quality slug $0.07、2.0 low $0.06、2.0 medium $0.08。入力画像は 1 枚ごとに課金されます。

xAI 公式 Quickstart では、xAI アカウントを作成し、API Console の API Keys page でキーを発行して `XAI_API_KEY` として使う流れが示されています。利用にはクレジットやモデル利用条件が関係するため、料金・利用可能モデルは公式 Console と Pricing を確認してください。

- 公式: [xAI Quickstart](https://docs.x.ai/developers/quickstart)
- Console: [xAI API Console](https://console.x.ai/)
- `.env`:

```dotenv
XAI_API_KEY=取得したAPIキー
```

### OpenRouter

`provider=openrouter` を使う場合は、`.env` の `OPENROUTER_API_KEY` に OpenRouter の API キーを入れます。

OpenRouter 公式ドキュメントでは、API Keys 画面でキーを作成し、直接 API を呼ぶ場合は `Authorization: Bearer <API key>` として使う流れが示されています。OpenRouter のキーには任意で credit limit を設定できます。利用するモデルごとに料金・提供元・利用可否が異なるため、実行前に OpenRouter のモデルページとクレジット状況を確認してください。

- 公式: [OpenRouter Authentication](https://openrouter.ai/docs/api-reference/authentication)
- API keys: [OpenRouter Keys](https://openrouter.ai/keys)
- `.env`:

```dotenv
OPENROUTER_API_KEY=取得したAPIキー
```

設定後は、次で不足を確認します。

```bash
python tools/env_check.py
```

---

## provider別 prompt formatter

`config/image_generation.json` の `providers.*.prompt_formatter` で、同じ YAML IR を provider ごとに違う形へ整形します。

| formatter | 主な provider | 形式 |
|-----------|---------------|------|
| `tag_csv` | Forge / NovelAI | 従来のカンマ区切りタグ列 + native `negative_prompt` |
| `novelai_pipe` | NovelAI の漫画コマ生成 | `base | character A | character B` |
| `natural_sections` | Grok / OpenAI / OpenRouter の挿絵・表紙 | `Composition / Characters / Lighting / Do not include` |
| `manga_page_instruction` | Grok / OpenAI / OpenRouter のページ生成 | `Page goal / Layout / Panels / Character anchors / Do not include` |
| `background_brief` | 背景資料生成 | `Environment / Camera / Lighting / Mood` |

挿絵/表紙バッチでは `--prompt-formatter` で一時上書きできます。Grok / OpenAI 系では `negative_prompt` を API に送らず、`Do not include:` セクションへ統合します。

`novelai_pipe` の既定は `input` への連結です。params に `split_pipe_characters: true` を付けると、左側が `base_caption`、右側以降が `char_captions` になります。位置は `centers` または `character_prompts[].center`（0–1、または A1–E5）で指定します。漫画 YAML には座標フィールドを足していません。例は `tools/fixtures/novelai_v5_chars_params.example.json` です。

---

## 漫画生成の運用

### 生成モードとプロバイダの対応

| モード | オプション | 既定 provider | 説明 |
|--------|-----------|--------------|------|
| コマ生成 | `--source step1-panels`（`--mode` でも可） | `novelai` | 各コマを別画像として出力 |
| 精密ページ生成 | `--source step1-pages`（`--mode` でも可） | `grok_pro` | Step1 の詳細情報を保ったまま 1 ページ 1 枚で出力 |
| ページ生成 | `--source step2-pages`（`--mode` でも可） | `grok_pro` | Step2 のレイアウト要約から 1 ページ 1 枚で出力 |
| 背景概念生成 | `--source background-concepts`（`--mode` でも可） | `grok` | 人物なしの背景・空間設計を先出し |

`image_provider_novel_manga_batch.py` では **`--source` が正式名**です。チャットやルールでいう「生成モード」と揃えるため **`--mode` は同じ値の別名**として使えます（例: `--mode step1-panels`）。

Forge / NovelAI はコマ生成向け。step1-pages / step2-pages の正式対応先は `grok_pro` / `openai`。background-concepts は本番コマではなく背景資料生成として扱い、既定 provider は `grok`。

### 背景資料生成（background-concepts）

コマ絵・ページ絵を描く前に、場所・光源・構図・物品配置を固めるための背景資料画像を生成します。人物を主役にせず、空間設計を先に確定することで、後続のコマ生成・ページ生成の参照素材になります。

チャットへの指示:

```text
漫画ページの背景資料を生成してください。
```

Monogatari Coach は `--dry-run` で内容を提示してから、承認を受けて本番実行します。

**技術仕様:**

- 入力: `manga/pages/*.yaml` の `background_concepts[]`
- 出力分類: `backgrounds`
- 保存先: `novels/<作品>/manga/_assets/<manga_XX>/backgrounds/`
- ファイル接頭辞: `<manga_stem>_p<page>_<concept_id>`
- 既定 provider: `grok`（`.env` の `MONOCRI_MANGA_BACKGROUND_PROVIDER_DEFAULT` があれば優先）
- 後続利用: 採用した場所・光・小道具・構図を YAML の `scene` / `background_concepts[]` / `render_instruction` へ書き戻す

複数視点を作る場合は `concept_id` に `establishing` / `wide` / `close` / `reverse` / `overhead` などの視点語を含めると、メタ情報と画像ファイルを追跡しやすいです。

### Grok の縦横比とプロンプト上限

`image_provider_novel_manga_batch.py` で **`--aspect-ratio` 未指定**のとき、縦横比は次のとおりです。

**provider=grok_pro（全ソース）**

1. CLI `--aspect-ratio`
2. `.env` の `MONOCRI_MANGA_GROK_PRO_DEFAULT_ASPECT_RATIO`（例: `manga_b5_portrait` → `3:4`）
3. コード既定: `manga_b5_portrait`（`1:1` には落ちない）

**provider=novelai かつ `--source step1-pages` / `step2-pages`**

1. CLI `--aspect-ratio`
2. コード既定: `manga_b5_portrait`（NovelAI では 832×1216。config の `default_width`/`default_height` 1024² には落とさない）

コマ生成（`step1-panels`）の NovelAI は従来どおり config の正方形既定です。ページ比較で正方形にしたいときだけ `--aspect-ratio square` を明示します。

`--dry-run` 実行時に `aspect_ratio: ...` 行が出ていれば、設定が正しく渡っています。NovelAI ページでは `image_size: 832x1216` も出ます。

プロンプトが長くなりすぎた場合（step1-pages / step2-pages で日本語が多いとき）、`config/image_generation.json` の `max_prompt_bytes`（既定 7800）が効きます。これは **公式上限そのものではなく、リポジトリ内の暫定ゲート** です。経路は次のとおりです。

- **本番の Grok / Grok Pro ページは `--page-compiler page_render_plan` を付けます。** 省略すると CLI 既定の legacy 経路になります。
- **legacy と PageRenderPlan**: 超過時は `render_instruction`・`- tag:`・`- 日本語訳:`・重複の `- 人物・対象:` / `- 構図:` から先に削ります。台詞・ナレーション・モノローグ・効果音と末尾の `Text:` は残します。
- **それでも収まらないとき**: 文字を切らずに停止します。末尾カットはページ生成では使いません。

`page_render_plan` の Grok / Grok Pro では、固定見た目を `Character Anchors` へ一度だけ集約し、各コマの固定衣装タグなどを重複送信しません。YAML と snapshot / manifest の正本情報は削りません。

また、`reading_order` は正本・manifestには保持したまま、Grok向けには「非描画のレイアウト制約」として渡します。画像内に読み順の矢印・ラベル・キャプション・「右から左へ」などの文字を描かないよう指定します。

2.0 でも同じゲートを使います。

### providerをまたぐ共通回帰とNovelAI圧縮

ページIRの圧縮は、provider-neutralな共通結果を作ってから、送信先ごとのadapterで整形します。現在、圧縮modeを受け付けるのはNovelAIの`page_render_plan`だけです。

- 既定の `--prompt-compaction off` は、Grok / OpenAI / OpenRouter / Forge の既存prompt・payloadを変更しません。
- `safe` / `promote-fixed` は NovelAIのYAMLページ生成だけで使えます。対象外の組み合わせは停止します。
- NovelAIの `step1-panels` legacy は `ベース | キャラ` の既存形式を維持します。
- slotなしの `Text:` は台詞本文だけ、`Panel Text Cues:` はモノローグ・ナレーション・効果音を保持します。slotありでは `Text:` を付けません。

圧縮を試す場合は、APIへ送信しない `--dry-run` でpromptの先頭、resolved model、文字方針、圧縮前後のbytesを確認します。

---

## 生成前の確認フロー（必須）

画像生成を実行する前に、必ず次の順で確認します。

1. **`.env` を確認** — 使用プロバイダと API キーが設定されているか
2. **`config/image_generation.json` を確認** — ファイルが存在するか
3. **Forge の場合のみ** — UI の Checkpoint と `active_model_family`（sdxl / flux）が一致しているか
4. **`--dry-run` を実行してユーザーに確認を取る** — プロバイダ名・モデル・ジョブ数・保存先を示し、承認を得てから本番実行する

```bash
# dry-run 例（漫画精密ページ生成。Grok 本番前は page_render_plan を付ける）
python tools/image_provider_novel_manga_batch.py novels/<作品> \
  --manga-stem manga_01 --source step1-pages --page-compiler page_render_plan --dry-run

# dry-run 例（キャラタグ一括）
python tools/image_provider_novel_tag_batch.py novels/<作品> --dry-run

キャラタグ一括では、Monogatari Coach は本番の前に、dry-run の結果（provider、モデル、ジョブ数、保存先）と、実行した Python コマンド、および `--dry-run` を外した本番コマンドをチャットに出します。承認後に本番コマンドを実行します。

# 全ジョブの positive 先頭へタグ追加（試行用。本番前に dry-run で prompt を確認）
python tools/image_provider_novel_tag_batch.py novels/<作品> \
  --prepend-tags solo simple_background --dry-run
```

**タグの前後追加とマスク**（`prepend_tags` → 固定タグ → `danbooru_tags` → `append_tags` → `replace_tags` → `omit_tags`）:

| 層 | 指定 |
|----|------|
| 作品 | `_meta.yaml` の `character_tag_batch`（`omit_tags` / `replace_tags` 含む） |
| キャラ | `tag/characters/<id>.yaml` の `tag_batch`（任意） |
| CLI | `--prepend-tags` / `--append-tags` / `--omit-tags` / `--replace-tag OLD=NEW`（その実行のみ） |

マスクは YAML IR を変えず、生成直前のプロンプトにだけ効きます。negative には `prepend_negative_tags` / `append_negative_tags` で追加できます。作品の `character_tag_batch.omit_negative_tags` または `--omit-negative-tags` で指定した語は、追加分も含め合成後に除外します。NovelAI の UC プリセットは除外対象外です。詳細は [ツール一覧](../tools/index.md) のキャラ一括生成の節を参照してください。

**漫画コマ（step1-panels）のマスク**: `image_provider_novel_manga_batch.py` で指定できます。作品の `character_tag_batch` と `manga_tag_batch` の除外指定は合算します。`omit_negative_tags` と `--omit-negative-tags` は YAML 入力のコマ生成に適用し、コマが追加した negative からも除外します。コマ固有の `panels[].omit_negative_tags` はコマ追加前に適用します。

**挿絵・表紙のマスク**: `image_provider_novel_illustration_batch.py` では `character_tag_batch` と `illustration_tag_batch` の除外指定を合算します。`omit_negative_tags` と `--omit-negative-tags` を使うと、合成後の negative から指定語を除外できます。

dry-run の出力で `omit_negative_tags` の設定値と各ジョブの `negative omitted`（実際に除外した語）を確認し、ユーザーの承認後に `--dry-run` を外して本番実行します。照合は大小文字と半角空白／アンダースコアを同一視した完全一致です。

---

## 名前付きレシピ（`workflows`）

`_meta.yaml` に `workflows` セクションを書いておくと、8個のフラグを毎回手組みせずにレシピ名1つで呼び出せます。

```yaml
# _meta.yaml
workflows:
  manga_step1_default:
    source: step1-panels
    omit_panel_background: true
    color_mode: full_color
    novelai_portion_id: "none"   # NovelAI V5。Vibe なし
    strength: 1.0
    information_extracted: 1.0

  manga_step1_soft:
    source: step1-panels
    omit_panel_background: true
    color_mode: full_color
    novelai_portion_id: cross_flat  # V4.5。明示したときだけ
    strength: 0.5
    information_extracted: 0.5
```

```bash
# 登録されているレシピ名を確認する
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 --list-workflows

# レシピで dry-run → 承認後に本番
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --workflow manga_step1_soft --dry-run

python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --workflow manga_step1_soft
```

**優先順位**: CLI 明示フラグ > `--workflow` 設定 > `.env` / 既定値

`--workflow` を使いつつ一部だけ上書きする例:

```bash
# レシピ適用 + provider だけ CLI で強制上書き
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 \
  --manga-stem manga_01 --workflow manga_step1_default --provider forge --dry-run
```

雛形は `_how_to.example/_meta.yaml.example` の `workflows` 節を参照してください。

---

## よく使うコマンド

### キャラタグ一括生成

```bash
# dry-run（provider 確認）
python tools/image_provider_novel_tag_batch.py novels/051_神のダンジョンβテスター --dry-run

# 本番
python tools/image_provider_novel_tag_batch.py novels/051_神のダンジョンβテスター
```

### 漫画コマ生成（step1-panels / novelai）

```bash
python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step1-panels --dry-run

python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step1-panels
```

**背景を描かせない（背景資料と合成する前提）**

`--source step1-panels` のときだけ有効。舞台・場所・浴室設備・湯気などのタグをプロンプトから外し、`simple_background` 等を付与する。

```bash
python tools/image_provider_novel_manga_batch.py novels/066_作品名 \
  --manga-stem manga_01 --source step1-panels --omit-panel-background --dry-run
```

環境変数 `MONOCRI_MANGA_STEP1_OMIT_PANEL_BACKGROUND=1` でも同じ（CLI フラグが優先）。

### 漫画精密ページ生成（step1-pages / grok_pro）

既定 model は `grok-imagine-image-2.0` です。品質を固定するときは `--grok-image-quality` を付けます。`--dry-run` で `resolved_model` を確認してから本番実行します。`--dry-run` を先に行うのは、API 課金が発生する前に内容を確認するためです。Grok のページは `--page-compiler page_render_plan` を付けます。省略すると legacy になり、文字を切らず上限超過で停止します。

```bash
# 確認（dry-run）— 既定 2.0。provider・resolved_model・保存先を表示する
python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step1-pages --provider grok_pro \
  --page-compiler page_render_plan \
  --aspect-ratio manga_b5_portrait --resolution 2k --dry-run

# 確認（dry-run）— Imagine 2.0 medium。--provider grok_pro を付け、--model v2 が 2.0 実名へ解決する
python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step1-pages --provider grok_pro \
  --page-compiler page_render_plan \
  --aspect-ratio manga_b5_portrait --resolution 2k \
  --model v2 --grok-image-quality medium --dry-run

# 本番実行（承認後。--dry-run を外す。既定 2.0 の例）
python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step1-pages --provider grok_pro \
  --page-compiler page_render_plan \
  --aspect-ratio manga_b5_portrait --resolution 2k
```

実行後、`manga/_assets/manga_01/pages/` に画像とメタ JSON が保存されます。2.0 本番では JSON の `response_model` が `grok-imagine-image-2.0` になります。

### 漫画ページ生成（step2-pages / grok_pro）

```bash
python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step2-pages --page-compiler page_render_plan \
  --aspect-ratio manga_b5_portrait --resolution 2k --dry-run

python tools/image_provider_novel_manga_batch.py novels/051_神のダンジョンβテスター \
  --manga-stem manga_01 --source step2-pages --page-compiler page_render_plan \
  --aspect-ratio manga_b5_portrait --resolution 2k
```

### provider を明示して上書き

```bash
# grok_pro を明示
python tools/image_provider_novel_manga_batch.py novels/<作品> \
  --manga-stem manga_01 --source step1-pages --provider grok_pro \
  --page-compiler page_render_plan

# openai を使う
python tools/image_provider_novel_manga_batch.py novels/<作品> \
  --manga-stem manga_01 --source step1-pages --provider openai \
  --page-compiler page_render_plan

# OpenAIで縦長ページを指定（manga_b5_portrait は 1024x1536 へ解決）
python tools/image_provider_novel_manga_batch.py novels/<作品> \
  --manga-stem manga_01 --source step1-pages --provider openai \
  --page-compiler page_render_plan \
  --aspect-ratio manga_b5_portrait --dry-run

# サイズを直接指定する場合（--size が --aspect-ratio より優先）
python tools/image_provider_novel_manga_batch.py novels/<作品> \
  --manga-stem manga_01 --source step1-pages --provider openai \
  --page-compiler page_render_plan \
  --size 864x1536 --dry-run
```

NovelAI でページを出すときは既定を Grok から切り替えません。先は `--page-compiler page_render_plan` です（`--text-mode` 省略時は T1 と同じ `generate`。ページに `text, speech bubble`、話者 slot に `白い吹き出し「台詞」`）。吹き出しの割り当てを正とし、標準はモデル字を残します。字形が崩れたとき、または作品が写植 `する` のときだけ actual 写植します。空泡にするときだけ `--text-mode letter_later` を付けます。割り当てが崩れたときだけ `--bubble-frame-mode local` へ退避します。手順は [manga-page-edit.md](manga-page-edit.md) です。失敗した Grok 画像を NovelAI へ振り替えません。Grok / GPT の吹き出し指定は変えません。

OpenAIの漫画batchは、`--aspect-ratio` を指定しない限り `1024x1024` です。主なpresetは `manga_b5_portrait` / `portrait` / `book_cover` = `1024x1536`、`story_vertical` = `864x1536`、`landscape` / `wide` = `1536x864` です。dry-runの `image_size` で解決後の `size` を確認してから本番実行します。

**provider間の比率差に注意**: 同じ `manga_b5_portrait` でも、OpenAIは `1024x1536`（2:3）、Grok / OpenRouterは `3:4` です。Grok / OpenRouterと同じ3:4でOpenAIを比較するときは `--aspect-ratio 3:4`（`1024x1344`）を指定します。旧 `gpt-image-1.5` は明示指定できますが、GPT Image 2向けの任意サイズがAPI側で受理されるとは限らないため、比較時はサイズとモデルを揃えてください。

### OpenRouterでPageRenderPlanを使う

OpenRouterの新しいページcompilerを使う場合は、`--page-compiler page_render_plan`を明示します。legacyのOpenRouterページ生成は従来どおりです。新compilerは専用のImage APIを使い、Schema 1.1の参照画像を宣言順で渡します。

```bash
# 確認（dry-run）— provider・resolved_model・/images・文字方針・参照件数を表示
python tools/image_provider_novel_manga_batch.py tools/manga_prompt_ir/examples/p4_compare \
  --manga-stem manga_01 --source step1-pages --provider openrouter \
  --page-compiler page_render_plan --text-mode letter_later \
  --aspect-ratio manga_b5_portrait --dry-run
```

新compiler用の既定modelは `providers.openrouter.page_default_model`、legacy用は `providers.openrouter.default_model` です。APIキーの有効性をdry-runだけで確認することはできません。本番実行はdry-runの内容を確認してから行います。

### Forge の疎通確認

```bash
python tools/image_provider_generate.py --probe --provider forge
```

### OpenRouter

`OPENROUTER_API_KEY` には、OpenRouter の通常の API Key を設定します（Management API Key では `HTTP 401: User not found` になります）。

legacyの単体生成は `/chat/completions` を使います。漫画の `page_render_plan` は `/images` と `input_references` を使うため、利用modelがOpenRouterのImage Models APIで画像出力・参照入力に対応していることを確認してください。

```bash
python tools/image_provider_generate.py \
  --params tools/fixtures/openrouter_params.nano_banana.example.json --dry-run

python tools/image_provider_generate.py \
  --params tools/fixtures/openrouter_params.gpt_image_2.example.json --dry-run
```

設定済み alias:

| alias | OpenRouter model ID |
|-------|---------------------|
| `nano_banana` | `google/gemini-2.5-flash-image` |
| `nano_banana_2` | `google/gemini-3.1-flash-image` |
| `nano_banana_2_preview` | `google/gemini-3.1-flash-image-preview` |
| `nano_banana_pro` | `google/gemini-3-pro-image-preview` |
| `gpt_image_2` | `openai/gpt-image-2` |

PageRenderPlanでは、モデルprofileに応じて送信項目が変わります。Nano Banana 2は `resolution`、GPT Image 2は `quality` を使います。参照画像の上限はprofileで検証し、超過時は切り捨てず停止します。OpenRouterのImage Models APIは提供modelとendpointごとの対応パラメータを更新するため、利用modelを変更する場合はprofileとdry-runを確認します。

GPT Image 2を指定する場合は、次のようにqualityを明示できます。

```powershell
python tools/image_provider_novel_manga_batch.py novels/NNN_作品名 `
  --manga-stem manga_01 --source step1-pages --provider openrouter `
  --page-compiler page_render_plan --aspect-ratio manga_b5_portrait `
  --model gpt_image_2 `
  --image-quality medium --dry-run
```

漫画バッチは `--aspect-ratio` を省略するとOpenRouterでは `1:1` になります。比較・本番前確認では `manga_b5_portrait`（`3:4`）などを明示してください。dry-runでは `aspect_ratio`、`resolved_model`、`openrouter_profile`、`image_quality` または `image_resolution` を確認できます。`resolution` と `quality` を同時に送らないため、モデル比較ではそれぞれ別のdry-runを行います。

---

## 画像の保存先

| 種別 | 保存先 |
|------|--------|
| 漫画コマ（`step1-panels`） | `novels/<作品>/manga/_assets/<manga_XX>/comic/`（**`comic/` 直下が標準。ページ別サブフォルダは推奨しない**） |
| 漫画ページ（`step1-pages` / `step2-pages`） | `novels/<作品>/manga/_assets/<manga_XX>/pages/`（**`pages/` 直下のみ**。生成 JSON・写植などの派生ファイルも同じ場所） |
| 漫画・背景資料 | `novels/<作品>/manga/_assets/<manga_XX>/backgrounds/` |
| 挿絵 / 表紙 | `novels/<作品>/illustrations/_assets/<illustration_XX>/` |
| キャラクター立ち絵 | `novels/<作品>/tag/<romaji>/` |

コマ画像は同一フォルダ内で `file_prefix`（例: `manga_01_p02_k03`）により区別する。`image_provider_novel_manga_batch --subdir-by-page` は例外的な用途のみ。ページ画像（`step1-pages` / `step2-pages`）と一緒に指定するとエラーで止まる。

フォルダ一括作成は `python tools/novel_image_layout.py scaffold <作品> --panels N`。挿絵は `illustrations/pages/illustration_XX_pYY.yaml` から `illustrations/_assets/illustration_XX/` を作成する。

---

## 参考

- ワークフロー全体: [Workflow](../workflow/index.md)
- ツールリファレンス: [Tools](../tools/index.md)
