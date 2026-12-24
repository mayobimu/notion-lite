#!/usr/bin/env python3
"""Convert verbose Notion JSON output into compact tables."""
import argparse
import json
import re
import sys
from typing import Any


def compact(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if value is None:
        return ""
    return str(value)


def _text(items: Any) -> str:
    if not isinstance(items, list):
        return ""
    parts = []
    for x in items:
        if not isinstance(x, dict):
            continue
        parts.append(x.get("plain_text") or (x.get("text") or {}).get("content") or "")
    return "".join(parts)


def _flatten_value(prop: Any) -> Any:
    if not isinstance(prop, dict):
        return prop
    typ = prop.get("type")
    val = prop.get(typ) if typ else None
    if typ in ("title", "rich_text"):
        return _text(val)
    if typ in ("select", "status"):
        return (val or {}).get("name", "") if isinstance(val, dict) else ""
    if typ == "multi_select":
        return ", ".join(x.get("name", "") for x in val or [] if isinstance(x, dict))
    if typ == "date":
        if not isinstance(val, dict): return ""
        start, end = val.get("start", ""), val.get("end")
        return f"{start}→{end}" if end else start
    if typ in ("number", "checkbox"):
        return val
    if typ == "people":
        return ", ".join(x.get("name") or x.get("id", "") for x in val or [] if isinstance(x, dict))
    if typ == "relation":
        return [x.get("id", "") for x in val or [] if isinstance(x, dict)]
    if typ == "rollup" and isinstance(val, dict):
        if val.get("type") == "array": return ", ".join(compact(_flatten_value(x)) for x in val.get("array", []))
        return val.get(val.get("type"), "")
    if typ == "formula" and isinstance(val, dict):
        return val.get(val.get("type"), "")
    if typ == "files":
        return ", ".join(x.get("name", "") for x in val or [] if isinstance(x, dict))
    if typ in ("url", "email", "phone_number", "created_time", "last_edited_time"):
        return val or ""
    if typ == "unique_id" and isinstance(val, dict):
        return f"{val['prefix']}-{val.get('number', '')}" if val.get("prefix") else val.get("number", "")
    if typ in ("created_by", "last_edited_by") and isinstance(val, dict):
        return val.get("name") or val.get("id", "")
    return prop


def flatten_page(page: dict) -> dict:
    out = {}
    for key, prop in page.get("properties", {}).items():
        out[key] = _flatten_value(prop)
    for key in ("title", "url"):
        if key in page: out[key] = page[key]
    return out


def _decode_embedded(obj: Any) -> Any:
    if isinstance(obj, dict) and isinstance(obj.get("text"), str):
        text = obj["text"]
        m = re.search(r"<properties>(.*?)</properties>", text, re.S)
        if m:
            props = json.loads(m.group(1))
            # The fetched page's own title/url live on the fetch payload itself.
            # Do NOT scrape attributes from the text: the ancestor-path section
            # contains other pages' title/url attributes and would shadow them.
            meta = {k: obj[k] for k in ("title", "url") if obj.get(k)}
            if "url" not in meta:
                pm = re.search(r'<page[^>]*\burl="([^"]*)"', text)
                if pm:
                    meta["url"] = pm.group(1)
            return {"results": [{**props, **meta}]}
    return obj


def parse_input(raw: str) -> list[dict]:
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"<properties>(.*?)</properties>", raw, re.S)
        if not m: raise
        obj = {"results": [json.loads(m.group(1))]}
    if isinstance(obj, dict) and "structured_content" in obj:
        obj = obj["structured_content"]
    elif isinstance(obj, dict) and "result" in obj:
        obj = obj["result"]
    elif isinstance(obj, dict) and obj.get("content"):
        try: obj = json.loads(obj["content"][0]["text"])
        except (KeyError, TypeError, json.JSONDecodeError): pass
    obj = _decode_embedded(obj)
    if isinstance(obj, dict) and obj.get("object") == "page": rows = [obj]
    elif isinstance(obj, dict): rows = obj.get("results", [])
    elif isinstance(obj, list): rows = obj
    else: rows = []
    result = []
    for row in rows:
        if not isinstance(row, dict): continue
        if row.get("object") == "page":
            result.append(flatten_page(row)); continue
        out, dates = {}, {}
        for key, value in row.items():
            if key.startswith("date:"):
                m = re.fullmatch(r"date:(.*):(start|end|is_datetime)", key)
                if m: dates.setdefault(m.group(1), {})[m.group(2)] = value
                continue
            if isinstance(value, str):
                # Only adopt the parse when it yields a container; a plain
                # text value like "123" / "true" / "null" must stay a string.
                try:
                    parsed = json.loads(value)
                    if isinstance(parsed, (list, dict)):
                        value = parsed
                except json.JSONDecodeError: pass
            if key == "notion_record_created_at" and isinstance(value, dict): value = value.get("user_local", "")
            if isinstance(value, str) and value.startswith("formulaResult://"): value = ""
            out[key] = value
        for name, d in dates.items(): out[name] = f"{d.get('start', '')}→{d['end']}" if d.get("end") else d.get("start", "")
        result.append(out)
    return result


def render(rows: list[dict], fields: list[str] | None = None, fmt: str = "tsv", max_chars: int | None = None) -> str:
    if not rows: return ""
    columns = fields if fields is not None else list(dict.fromkeys(k for r in rows for k in r))
    if fmt == "jsonl":
        def trunc(v):
            if max_chars is not None and isinstance(v, str) and len(v) > max_chars:
                return v[:max_chars] + "…"
            return v
        return "\n".join(json.dumps({k: trunc(r.get(k, "")) for k in columns}, ensure_ascii=False, separators=(",", ":")) for r in rows)
    def cell(v):
        if isinstance(v, bool): s = "✓" if v else ""
        elif isinstance(v, list) and len(v) > 3: s = ", ".join(map(str, v[:3])) + f" …(+{len(v)-3})"
        elif isinstance(v, list): s = ", ".join(map(str, v))
        else: s = compact(v)
        if max_chars is not None and len(s) > max_chars: s = s[:max_chars] + "…"
        return re.sub(r"[\t\r\n|]", " ", s)
    sep = "\t" if fmt == "tsv" else " | "
    lines = [sep.join(columns)]
    if fmt == "md": lines.append(sep.join("---" for _ in columns))
    lines.extend(sep.join(cell(r.get(k, "")) for k in columns) for r in rows)
    return "\n".join(lines)


def _non_negative_int(s: str) -> int:
    v = int(s)
    if v < 0:
        raise argparse.ArgumentTypeError("must be >= 0")
    return v


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("file", nargs="?"); p.add_argument("--fields"); p.add_argument("--format", choices=("tsv", "md", "jsonl"), default="tsv")
    p.add_argument("--max-chars", type=_non_negative_int); p.add_argument("--limit", type=_non_negative_int)
    args = p.parse_args(argv)
    try:
        raw = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
        rows = parse_input(raw)
        if args.limit is not None: rows = rows[:max(0, args.limit)]
        print(render(rows, args.fields.split(",") if args.fields is not None else None, args.format, args.max_chars), end="")
        return 0
    except (json.JSONDecodeError, OSError, ValueError) as e:
        print(f"notion_lite: {e}", file=sys.stderr); return 2


if __name__ == "__main__":
    sys.exit(main())
