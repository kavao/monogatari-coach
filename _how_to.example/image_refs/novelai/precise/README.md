# NovelAI V5 精密参照の画像置き場

`_how_to.example/` はフォルダ構成を保つための雛形です。実際の画像は `_how_to/image_refs/novelai/precise/` の下に置きます。各フォルダの README.md は画像を追加した後も残せます。

| 何を合わせるか | フォルダ | ファイル名の例 | 指定する type |
|---|---|---|---|
| 標準の絵柄 | [style/](style/README.md) | `standard.png` | `style` |
| 人物の外見 | [character/](character/README.md) | `hero.png` | `character` |
| 衣装 | [outfit/](outfit/README.md) | `uniform.png` | `outfit` |

PNG・JPEG・WebP を使えます。ファイル名は一例です。画像の用途は依頼時に指定します。置くだけで自動適用されることはありません。

## 標準の絵柄を指定する例

「共通の style/standard.png を絵柄だけに使って」と依頼できます。単発の `precise_references` と作品の `_meta.yaml` では、相対パスの起点が異なります。

| 指定先 | 同じ画像を指す path |
|---|---|
| 単発の JSON（リポジトリ直下から） | `_how_to/image_refs/novelai/precise/style/standard.png` |
| `novels/<作品>/_meta.yaml`（作品フォルダから） | `../../_how_to/image_refs/novelai/precise/style/standard.png` |

作品専用の画像は `novels/<作品>/references/novelai/precise/` の下に同じ3フォルダを作って置けます。操作例と現在の対応範囲は[画像生成ガイド](../../../../docs/image-generation/index.md#novelai-v5-精密参照)を参照してください。
