# notion-lite

[English](README.md) | [日本語](README.ja.md)

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**notion-lite** is a CLI that converts Notion read results (the JSON output of notion-cli) into lightweight tables that are cheap for AI to read.

```mermaid
flowchart LR
    A["Official Notion MCP<br/>(reads)"] --> B["notion-cli<br/>(helper)"]
    B --> C["notion-lite<br/>dedup + column selection"]
    C --> D["TSV / Markdown / JSONL"]
```

> [!IMPORTANT]
> Note on terminology: the notion-cli referred to here is not an official Notion tool. It is a helper that calls the official Notion MCP server from the command line (an internal tool bundled with the environment of the AI assistant "Muse", and not distributed publicly). notion-lite primarily targets the output of that official MCP (and REST API page objects).

The output of notion-cli repeats the same payload up to three times, and page fetches also bundle in schema descriptions. notion-lite takes that output through a pipe, removes the duplication, and returns only the columns you need as flat TSV / Markdown / JSONL. It is read-only: it makes no network requests and writes nothing.

## What it does

- Normalizes the notion-cli envelope format (the duplicated `content` / `result` / `structured_content`) and extracts a single payload
- Keeps only the columns you need with `--fields`, in the order you specify
- Restores JSON-stringified values and expanded date keys into readable form
- Flattens Notion REST API page objects by property type

### Measured results: how much lighter does it get?

Token counts when reading an inventory-management DB with 30 rows (measured with tiktoken 0.14.0, cl100k_base. Reduction rate = 1 − output tokens ÷ baseline tokens):

| Format | Tokens |
|---|---:|
| Raw notion-cli output (whole) | 39,722 |
| Payload only (structured_content alone) | 10,822 |
| notion-lite (all columns, TSV) | 3,169 (**−70.7%** vs. payload / −92.0% vs. raw) |
| notion-lite (TSV narrowed to 7 practical columns) | **1,088 (−89.9% vs. payload / −97.3% vs. raw)** |

For a page fetch (1 page, a regular page whose properties are title / url), it went from 14,051 to 49 tokens (**−99.7%** vs. raw).

> [!NOTE]
> A note on the breakdown: the difference between the raw output and the payload alone (39,722 → 10,822) comes from countering notion-cli's "wrapping", which repeats the same content. In an environment that uses the official MCP output directly, the payload-based figures ( −70.7% with all columns, −89.9% when narrowed by column) are the relevant guide. The main cause of the weight is not the Notion data itself, but duplication and bundled metadata.

## Installation

It is a single-file Python script. It depends only on the standard library, so no pip install is needed.

1. Place `notion_lite.py` in any folder
2. Run it with Python 3.10 or later

```bash
python3 notion_lite.py --help
```

## Usage

### Example 1: Pipe in DB query results and narrow the columns

```bash
notion-cli call-tool --name notion-query-data-sources --arguments-json '...' \
  | python3 notion_lite.py --fields Title,Status,Due,Owner
```

Sample output (TSV):

```text
Title	Status	Due	Owner
Weekly report	Done	2026-01-05	Storage space
Shopping memo	Not started	2026-01-10	
```

### Example 2: From a file, as a Markdown table, first 10 rows only

```bash
python3 notion_lite.py result.json --format md --limit 10
```

### Example 3: Truncate long cells, as JSONL

```bash
python3 notion_lite.py result.json --format jsonl --max-chars 100
```

Input can come from standard input (a pipe) or a file argument. When the result has 0 rows, it outputs nothing (exit code 0). For input that cannot be read as JSON (including non-JSON text without `<properties>`), it returns an error with exit code 2. Input that parses as JSON but is not in a supported format results in an empty result (exit code 0).

## Options

| Option | Description |
|---|---|
| `FILE` | Input JSON file. When omitted, reads from standard input |
| `--fields A,B,C` | Columns to keep and their order, comma-separated (missing columns become blank) |
| `--format tsv\|md\|jsonl` | Output format. Defaults to `tsv` |
| `--max-chars N` | When a cell string exceeds N characters, truncate it to the first N characters and append `…` (N must be an integer ≥ 0) |
| `--limit N` | Output only the first N rows (N must be an integer ≥ 0) |

## Supported input formats (auto-detected)

1. **notion-cli envelope** — Extracts a single payload in the priority order `structured_content` → `result` → `content[0].text`, discarding duplicates. Selection is based on key presence, so if `structured_content` is null, the result is empty as-is
2. **rows / SQL results** — `{"results": [...]}`. Parses JSON-stringified values (e.g. `"[\"Storage space\"]"`), merges expanded `date:<name>:start/end` keys into a single column, and empties `formulaResult://` references that have no actual value
3. **fetch format** — Extracts only the JSON inside `<properties>`. The page's own title / url are taken from the payload fields of the same name (attributes of ancestor paths are not picked up). The url is taken from the `url` attribute of the `<page>` tag in the body only when it is absent from the payload
4. **Notion REST API page objects** — Flattens `properties` by type (title / rich_text become strings, select becomes its name, date becomes the start date, relation becomes a list of ids, rollup / formula become their inner values, and so on)

Value lightening prioritizes "a human can read and tell what it is" (e.g. a checkbox becomes ✓ / blank; a relation shows up to 3 entries plus the remaining count in TSV / Markdown, and outputs the full id array in JSONL).

<details>
<summary>How to run the tests</summary>

```bash
PYTHONPATH=. python3 -m unittest discover -s tests
```

</details>

## Known limitations

- For REST relation / people / files, the API itself omits entries beyond 25 (`has_more`), but this tool does not annotate that
- In rows format, column names starting with `date:` are interpreted as date expansion keys
- The fetch body (page content other than properties) is out of scope. The tool is focused on lightening properties only
- No paging (it does not automatically fetch `has_more` continuations). Input is assumed to be a single output

## Files

- `notion_lite.py` — the tool itself
- `tests/test_notion_lite.py` — unit tests
- `README.md` — documentation in English (this file)
- `README.ja.md` — documentation in Japanese

## License

MIT License (see [LICENSE](LICENSE)).
