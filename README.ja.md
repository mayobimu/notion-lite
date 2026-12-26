# notion-lite

[English](README.md) | [日本語](README.ja.md)

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**notion-lite** は、Notion の読み取り結果（notion-cli の JSON 出力）を、AI が読むのに軽い表形式へ変換する CLI です。

```mermaid
flowchart LR
    A["Notion 公式 MCP<br/>（読み取り）"] --> B["notion-cli<br/>（ヘルパー）"]
    B --> C["notion-lite<br/>重複除去・列の絞り込み"]
    C --> D["TSV / Markdown / JSONL"]
```

> [!IMPORTANT]
> 前提: ここでいう notion-cli は Notion 公式のツールではなく、Notion 公式の MCP サーバーをコマンドラインから呼び出すためのヘルパーです（AI アシスタント「Muse」の環境に同梱された内部用で、一般には配布されていません）。notion-lite の主対象は、その公式 MCP の出力（および REST API のページオブジェクト）です。

notion-cli の出力は、同じペイロードが最大3重に重複し、ページ取得ではスキーマ説明まで同梱されます。notion-lite はその出力をパイプで受け取り、重複を取り除き、必要な列だけをフラットな TSV / Markdown / JSONL で返します。読み取り専用で、ネットワークアクセスも書き込みもしません。

## 何ができるか

- notion-cli の封筒形式（`content` / `result` / `structured_content` の重複）を正規化し、ペイロードを1つだけ取り出す
- `--fields` で必要な列だけを残し、列の順序も指定できる
- JSON 文字列化された値や、展開された日付キーを、読める形に復元する
- Notion REST API のページオブジェクトを、プロパティの型ごとにフラット化する

### 実測：どれくらい軽くなるか

在庫管理用 DB・30行を読み取ったときのトークン数（tiktoken 0.14.0、cl100k_base で計測。削減率 = 1 − 出力トークン数 ÷ 比較元トークン数）:

| 形式 | トークン数 |
|---|---:|
| notion-cli 生出力（全体） | 39,722 |
| ペイロード単体（structured_content のみ） | 10,822 |
| notion-lite（全列・TSV） | 3,169（ペイロード比 **−70.7%**／生比 −92.0%） |
| notion-lite（実用7列に絞った TSV） | **1,088（ペイロード比 −89.9%／生比 −97.3%）** |

ページ取得（fetch・1ページ、プロパティが title / url の通常ページ）でも 14,051 → 49 トークン（生比 **−99.7%**）でした。

> [!NOTE]
> 内訳の注意: 生出力→ペイロード単体の差（39,722→10,822）は、notion-cli が同じ中身を繰り返す「包み方」への対策で効いた分です。公式 MCP の出力を直接使う環境では、ペイロード比の数字（全列で −70.7%、列を絞ると −89.9%）が目安になります。重さの主因は Notion のデータそのものではなく、重複と同梱メタデータです。

## インストール

単一ファイルの Python スクリプトです。依存は標準ライブラリのみで、pip でのインストールは要りません。

1. `notion_lite.py` を任意のフォルダに置く
2. Python 3.10 以上で実行する

```bash
python3 notion_lite.py --help
```

## 使い方

### 例1: DB クエリ結果をパイプで受けて、列を絞る

```bash
notion-cli call-tool --name notion-query-data-sources --arguments-json '...' \
  | python3 notion_lite.py --fields タイトル,状態,期限,担当
```

出力イメージ（TSV）:

```text
タイトル	状態	期限	担当
週次レポート	完了	2026-01-05	収納スペース
買い物メモ	未着手	2026-01-10	
```

### 例2: ファイルから Markdown 表で、先頭10行だけ

```bash
python3 notion_lite.py result.json --format md --limit 10
```

### 例3: 長いセルを切り詰めて JSONL で

```bash
python3 notion_lite.py result.json --format jsonl --max-chars 100
```

入力は標準入力（パイプ）またはファイル引数のどちらでも受け取れます。結果が0行のときは何も出力しません（終了コード 0）。JSON として読めない入力（`<properties>` を含まない非 JSON テキストを含む）には終了コード 2 でエラーを返します。JSON として読めても対応形式でない場合は、空の結果（終了コード 0）になります。

## オプション

| オプション | 説明 |
|---|---|
| `FILE` | 入力 JSON ファイル。省略時は標準入力から読む |
| `--fields A,B,C` | 残す列と順序をカンマ区切りで指定（無い列は空欄になる） |
| `--format tsv\|md\|jsonl` | 出力形式。既定は `tsv` |
| `--max-chars N` | セル文字列が N 文字を超えたら、先頭 N 文字に切り詰めて `…` を付ける（N は0以上の整数） |
| `--limit N` | 先頭 N 行だけ出力する（N は0以上の整数） |

## 対応する入力形式（自動判定）

1. **notion-cli 封筒** — `structured_content` → `result` → `content[0].text` の優先順でペイロードを1つだけ取り出し、重複を捨てる。選択はキーの存在で決まるため、`structured_content` が null の場合はそのまま空の結果になる
2. **rows / SQL 結果** — `{"results": [...]}`。JSON 文字列化された値（`"[\"収納スペース\"]"`）をパースし、`date:<名前>:start/end` の展開キーを1列に統合し、実値のない `formulaResult://` 参照は空にする
3. **fetch 形式** — `<properties>` の JSON だけを抽出する。ページ自身の title / url はペイロードの同名フィールドから取る（祖先パスの属性は拾わない）。url はペイロードに無い場合のみ、本文中の `<page>` タグの url 属性から取る
4. **Notion REST API ページオブジェクト** — `properties` を型ごとにフラット化する（title / rich_text は文字列化、select は名前、date は開始日、relation は id 一覧、rollup / formula は中身の値、など）

値の軽量化は「人が読んで判別できる」ことを優先します（例: checkbox は ✓ / 空、relation は TSV / Markdown では3件まで表示＋残り件数、JSONL では id 配列を全件出力）。

<details>
<summary>テストの実行方法</summary>

```bash
PYTHONPATH=. python3 -m unittest discover -s tests
```

</details>

## 既知の制限

- REST の relation / people / files は25件超で API 側が省略する（`has_more`）が、本ツールはその注記を付けていない
- rows 形式で `date:` で始まる列名は、日付展開キーとして解釈される
- fetch の本文（プロパティ以外のページコンテンツ本文）は対象外。プロパティだけを軽くする用途に絞っている
- ページング（`has_more` の続きの自動取得）はしない。入力は1回分の出力が前提

## ファイル構成

- `notion_lite.py` — 本体
- `tests/test_notion_lite.py` — 単体テスト
- `README.md` — 英語版ドキュメント
- `README.ja.md` — 日本語版ドキュメント（このファイル）

## ライセンス

MIT ライセンスです（[LICENSE](LICENSE) を参照）。
