#!/usr/bin/env python3
"""Run the WordPress Plugins Scraper Apify Actor and save normalized plugin rows plus a digest.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~wordpress-plugins-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/wordpress-plugins-scraper"
SOURCE = "wordpress-plugins-scraper"
MAX_RESULTS_LIMIT = 500
MIN_RATING = 0
MAX_RATING = 100
CSV_FIELDS = (
    "plugin_key",
    "slug",
    "name",
    "version",
    "author",
    "author_profile",
    "rating_percent",
    "rating",
    "num_ratings",
    "active_installs",
    "downloads",
    "last_updated",
    "homepage",
    "url",
    "short_description",
    "source",
    "search",
)

URL_RE = re.compile(r"^https?://", re.I)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def clean(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _int_or_none(value: object, *, minimum: int | None = None, maximum: int | None = None) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = float(text)
        except ValueError:
            return None
    else:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
    if number != int(number):
        return None
    result = int(number)
    if minimum is not None and result < minimum:
        return None
    if maximum is not None and result > maximum:
        return None
    return result


def star_rating(percent: int | None) -> float | int | None:
    if percent is None:
        return None
    value = round(percent / 20.0, 2)
    return int(value) if value.is_integer() else value


def normalize_row(row: dict) -> dict | None:
    if not isinstance(row, dict) or row.get("status") == "no_results":
        return None
    slug = clean(row.get("slug") or row.get("package_id")).lower()
    name = clean(row.get("name"))
    if not slug or not name:
        return None
    rating_percent = _int_or_none(row.get("rating"), minimum=MIN_RATING, maximum=MAX_RATING)
    homepage = clean(row.get("homepage"))
    if homepage and not URL_RE.match(homepage):
        homepage = ""
    author_profile = clean(row.get("author_profile"))
    if author_profile and not URL_RE.match(author_profile):
        author_profile = ""
    return {
        "plugin_key": f"wp:{slug}",
        "slug": slug,
        "name": name,
        "version": clean(row.get("version")),
        "author": clean(row.get("author")),
        "author_profile": author_profile,
        "rating_percent": rating_percent,
        "rating": star_rating(rating_percent),
        "num_ratings": _int_or_none(row.get("num_ratings"), minimum=0) or 0,
        "active_installs": _int_or_none(row.get("active_installs"), minimum=0) or 0,
        "downloads": _int_or_none(row.get("downloads"), minimum=0) or 0,
        "last_updated": clean(row.get("last_updated")),
        "homepage": homepage,
        "url": f"https://wordpress.org/plugins/{slug}/",
        "short_description": clean(row.get("short_description")),
        "source": SOURCE,
        "search": clean(row.get("search")),
    }


def _terms(value: object) -> list[str]:
    return [part.strip().lower() for part in str(value or "").split(",") if part.strip()]


def _matches(item: dict, min_installs: int, min_rating: int, keyword: str, exclude_keyword: str = "") -> bool:
    installs = item.get("active_installs") or 0
    if installs < min_installs:
        return False
    if min_rating > 0:
        rating = item.get("rating_percent")
        if rating is None or rating < min_rating:
            return False
    haystack = f"{item.get('name','')} {item.get('author','')} {item.get('short_description','')}".lower()
    includes = _terms(keyword)
    if includes and not any(token in haystack for token in includes):
        return False
    excludes = _terms(exclude_keyword)
    if excludes and any(token in haystack for token in excludes):
        return False
    return True


def _sort_plugins(plugins: list[dict]) -> None:
    plugins.sort(key=lambda item: item["slug"])
    plugins.sort(key=lambda item: item["name"].lower())
    plugins.sort(key=lambda item: (-(item.get("downloads") or 0), -(item.get("active_installs") or 0)))


def parse_plugins(
    response: object,
    *,
    min_installs: int = 0,
    min_rating: int = 0,
    keyword: str = "",
    exclude_keyword: str = "",
) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    plugins: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        item = normalize_row(row)
        if not item or item["plugin_key"] in seen:
            continue
        if not _matches(item, min_installs, min_rating, keyword.strip(), exclude_keyword.strip()):
            continue
        seen.add(item["plugin_key"])
        plugins.append(item)
    _sort_plugins(plugins)
    return plugins


def build_input(*, query: str = "seo", max_results: int = 25) -> dict:
    query_text = clean(query) or "seo"
    if len(query_text) > 200:
        raise ValueError("query must be 200 characters or fewer")
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 500")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 500") from exc
    if not 1 <= limit <= MAX_RESULTS_LIMIT:
        raise ValueError("max_results must be between 1 and 500")
    return {"query": query_text, "maxResults": limit}


def build_filters(*, min_installs: int = 0, min_rating: int = 0, keyword: str = "", exclude_keyword: str = "") -> dict:
    if isinstance(min_installs, bool):
        raise ValueError("min_installs must be an integer of 0 or more")
    try:
        low = int(min_installs)
    except (TypeError, ValueError) as exc:
        raise ValueError("min_installs must be an integer of 0 or more") from exc
    if low < 0:
        raise ValueError("min_installs must be 0 or more")
    if isinstance(min_rating, bool):
        raise ValueError("min_rating must be an integer from 0 to 100")
    try:
        rating = int(min_rating)
    except (TypeError, ValueError) as exc:
        raise ValueError("min_rating must be an integer from 0 to 100") from exc
    if not 0 <= rating <= 100:
        raise ValueError("min_rating must be between 0 and 100 (0 disables the filter)")
    return {
        "min_installs": low,
        "min_rating": rating,
        "keyword": clean(keyword),
        "exclude_keyword": clean(exclude_keyword),
    }


def apply_seen(
    plugins: list[dict],
    state: dict,
    *,
    dedupe_days: int = 30,
    only_new: bool = True,
    now: float | None = None,
) -> tuple[list[dict], dict]:
    if not only_new:
        return plugins, state
    stamp = time.time() if now is None else now
    cutoff = stamp - dedupe_days * 24 * 60 * 60
    pruned = {
        key: value
        for key, value in (state or {}).items()
        if isinstance(value, dict) and isinstance(value.get("seen_at"), (int, float)) and value["seen_at"] >= cutoff
    }
    fresh: list[dict] = []
    for item in plugins:
        key = item["plugin_key"]
        previous = pruned.get(key)
        if previous is not None:
            old_version = clean(previous.get("version"))
            new_version = clean(item.get("version"))
            if old_version == new_version:
                previous["seen_at"] = stamp
                continue
            previous.update({
                "version": new_version,
                "name": clean(item.get("name")),
                "changed_at": stamp,
                "seen_at": stamp,
            })
            fresh.append({**item, "change_type": "updated", "previous_version": old_version})
            continue
        pruned[key] = {
            "seen_at": stamp,
            "version": clean(item.get("version")),
            "name": clean(item.get("name")),
        }
        fresh.append({**item, "change_type": "new", "previous_version": ""})
    return fresh, pruned


def format_digest(plugins: list[dict]) -> str:
    if not plugins:
        return "WordPress plugins: 0 new plugins"
    new_count = sum(1 for item in plugins if item.get("change_type") in (None, "new"))
    updated_count = sum(1 for item in plugins if item.get("change_type") == "updated")
    parts = []
    if new_count:
        parts.append(f"{new_count} new")
    if updated_count:
        parts.append(f"{updated_count} updated")
    heading = f"WordPress plugins update: {', '.join(parts)}" if updated_count else f"WordPress plugins: {new_count} new {'plugin' if new_count == 1 else 'plugins'}"
    lines: list[str] = []
    for index, item in enumerate(plugins, start=1):
        meta: list[str] = []
        rating = item.get("rating")
        if rating is not None:
            meta.append(f"{rating}/5 ({item.get('rating_percent')}/100, {item.get('num_ratings', 0)} ratings)")
        meta.append(f"{item.get('active_installs', 0):,} active installs")
        meta.append(f"{item.get('downloads', 0):,} downloads")
        if item.get("version"):
            meta.append(f"v{item['version']}")
        if item.get("last_updated"):
            meta.append(str(item["last_updated"]))
        if item.get("change_type") == "updated":
            meta.append(f"updated: version {item.get('previous_version') or '(none)'} -> {item.get('version') or '(none)'}")
        elif item.get("change_type"):
            meta.append(str(item["change_type"]))
        block = f"{index}. {item.get('name', 'Unnamed plugin')}"
        block += "\n   " + " | ".join(meta)
        if item.get("url"):
            block += "\n   " + str(item["url"])
        lines.append(block)
    return f"{heading}\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def request_plugins(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "wordpress-plugins-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<WORDPRESS_PLUGINS_EOF\n{value}\nWORDPRESS_PLUGINS_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def _load_state(path: pathlib.Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    entries = data.get("plugins") if isinstance(data, dict) else None
    if isinstance(entries, dict):
        return entries
    return data if isinstance(data, dict) else {}


def _save_state(path: pathlib.Path, entries: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"plugins": entries}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the WordPress Plugins Scraper Actor and save normalized plugin rows.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("WORDPRESS_PLUGINS_APIFY_TOKEN"))
    parser.add_argument("--query", default=os.environ.get("WORDPRESS_PLUGINS_QUERY", "seo"))
    parser.add_argument("--max-results", type=int, default=env_int("WORDPRESS_PLUGINS_MAX_RESULTS", 25))
    parser.add_argument("--min-installs", type=int, default=env_int("WORDPRESS_PLUGINS_MIN_INSTALLS", 0))
    parser.add_argument("--min-rating", type=int, default=env_int("WORDPRESS_PLUGINS_MIN_RATING", 0))
    parser.add_argument("--keyword", default=os.environ.get("WORDPRESS_PLUGINS_KEYWORD", ""))
    parser.add_argument("--exclude-keyword", default=os.environ.get("WORDPRESS_PLUGINS_EXCLUDE_KEYWORD", ""))
    parser.add_argument(
        "--only-new",
        action="store_true",
        default=env_bool("WORDPRESS_PLUGINS_ONLY_NEW", False),
        help="Drop plugins already recorded in --state-path within --dedupe-days and report version changes",
    )
    parser.add_argument("--state-path", default=os.environ.get("WORDPRESS_PLUGINS_STATE_PATH", "wordpress-plugins-seen.json"))
    parser.add_argument("--dedupe-days", type=int, default=env_int("WORDPRESS_PLUGINS_DEDUPE_DAYS", 30))
    parser.add_argument("--output", default=os.environ.get("WORDPRESS_PLUGINS_OUTPUT_PATH", "wordpress-plugins.json"))
    parser.add_argument("--csv-output", default=os.environ.get("WORDPRESS_PLUGINS_CSV_PATH", "wordpress-plugins.csv"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("WORDPRESS_PLUGINS_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--timeout", type=int, default=env_int("WORDPRESS_PLUGINS_TIMEOUT", 300))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(query=args.query, max_results=args.max_results)
        filters = build_filters(
            min_installs=args.min_installs,
            min_rating=args.min_rating,
            keyword=args.keyword,
            exclude_keyword=args.exclude_keyword,
        )
        if args.dedupe_days < 1:
            raise ValueError("dedupe_days must be at least 1")
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(
            json.dumps(
                {
                    "endpoint": args.endpoint,
                    "input": payload,
                    "filters": {
                        **filters,
                        "onlyNew": bool(args.only_new),
                        "dedupeDays": args.dedupe_days,
                    },
                },
                indent=2,
            )
        )
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_plugins(args.endpoint, payload, args.token, probe=args.probe, timeout=args.timeout)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    plugins = parse_plugins(
        response,
        min_installs=filters["min_installs"],
        min_rating=filters["min_rating"],
        keyword=filters["keyword"],
        exclude_keyword=filters["exclude_keyword"],
    )
    state_path = pathlib.Path(args.state_path)
    new_state = None
    if args.only_new:
        state = _load_state(state_path)
        plugins, new_state = apply_seen(plugins, state, dedupe_days=args.dedupe_days, only_new=True)

    digest = format_digest(plugins)
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(plugins, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    csv_path = pathlib.Path(args.csv_output)
    if csv_path.parent and not csv_path.parent.exists():
        csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for row in plugins:
            writer.writerow(row)

    if new_state is not None:
        _save_state(state_path, new_state)

    print(digest)
    print(f"\nSaved {len(plugins)} plugin rows to {output_path} and {csv_path}")
    if args.github_output:
        updated = sum(1 for item in plugins if item.get("change_type") == "updated")
        write_github_output(
            args.github_output,
            {
                "count": str(len(plugins)),
                "updated_count": str(updated),
                "digest": digest,
                "output_path": str(output_path),
                "csv_path": str(csv_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
