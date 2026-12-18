#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "wordpress-plugins-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/wordpress-plugins-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_wordpress_plugins.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_wordpress_plugins", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Watch WordPress plugins by search term with Slack and Google Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "wordpress-plugins-watch-v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run WordPress Plugins Scraper",
            "Filter new plugins and build digest",
            "Send Slack digest",
            "Split plugin rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"],
            "Run WordPress Plugins Scraper",
        )
        self.assertEqual(
            self.workflow["connections"]["Run WordPress Plugins Scraper"]["main"][0][0]["node"],
            "Filter new plugins and build digest",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Filter new plugins and build digest"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split plugin rows"])
        self.assertEqual(
            self.workflow["connections"]["Split plugin rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        self.assertIn("wordpressPluginsSeen", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "query": "string",
            "maxResults": "number",
            "minInstalls": "number",
            "minRating": "number",
            "keywordFilter": "string",
            "excludeKeyword": "string",
            "dedupeDays": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["query"]["value"], "seo")
        self.assertEqual(assignments["maxResults"]["value"], 25)
        self.assertEqual(assignments["minInstalls"]["value"], 0)
        self.assertEqual(assignments["minRating"]["value"], 0)
        self.assertEqual(assignments["keywordFilter"]["value"], "")
        self.assertEqual(assignments["excludeKeyword"]["value"], "")
        self.assertEqual(assignments["dedupeDays"]["value"], 30)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run WordPress Plugins Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~wordpress-plugins-scraper/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        self.assertIn("query", body)
        self.assertIn("maxResults", body)
        self.assertIn("Math.min(500", body)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input(self):
        self.assertEqual(self.runner.build_input(), {"query": "seo", "maxResults": 25})
        self.assertEqual(
            self.runner.build_input(query="  woocommerce  ", max_results=10),
            {"query": "woocommerce", "maxResults": 10},
        )
        for bad in (
            {"max_results": 0},
            {"max_results": 501},
            {"max_results": "abc"},
            {"max_results": True},
            {"query": "x" * 201},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)

    def test_runner_build_filters(self):
        self.assertEqual(
            self.runner.build_filters(min_installs=1000, min_rating=90, keyword=" SEO "),
            {"min_installs": 1000, "min_rating": 90, "keyword": "SEO", "exclude_keyword": ""},
        )
        self.assertEqual(
            self.runner.build_filters(exclude_keyword=" free "),
            {"min_installs": 0, "min_rating": 0, "keyword": "", "exclude_keyword": "free"},
        )
        for bad in (
            {"min_installs": -1},
            {"min_installs": "abc"},
            {"min_installs": True},
            {"min_rating": -1},
            {"min_rating": 101},
            {"min_rating": "abc"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_filters(**bad)

    def test_runner_parse_and_filters(self):
        raw = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        plugins = self.runner.parse_plugins(
            [dict(row) for row in raw] + [
                {"status": "no_results"},
                {**raw[0], "slug": None, "name": None},
                {**raw[0], "name": ""},
            ]
        )
        self.assertEqual(len(plugins), 5)
        self.assertEqual(
            [row["slug"] for row in plugins],
            ["wordpress-seo", "all-in-one-seo-pack", "seo-by-rank-math", "wp-seopress", "autodescription"],
        )
        first = plugins[0]
        self.assertEqual(first["plugin_key"], "wp:wordpress-seo")
        self.assertEqual(first["name"], "Yoast SEO – Advanced SEO with real-time guidance and built-in AI")
        self.assertEqual(first["version"], "29.1")
        self.assertEqual(first["rating_percent"], 96)
        self.assertEqual(first["rating"], 4.8)
        self.assertEqual(first["num_ratings"], 27829)
        self.assertEqual(first["active_installs"], 10000000)
        self.assertEqual(first["downloads"], 1035223185)
        self.assertEqual(first["last_updated"], "2026-12-14 8:50am GMT")
        self.assertEqual(first["homepage"], "https://yoa.st/1uj")
        self.assertEqual(first["author_profile"], "https://profiles.wordpress.org/yoast/")
        self.assertEqual(first["url"], "https://wordpress.org/plugins/wordpress-seo/")
        self.assertTrue(first["short_description"].startswith("Real-time SEO guidance"))
        self.assertEqual(first["source"], "wordpress-plugins-scraper")
        self.assertEqual(first["search"], "seo")

        duplicate = self.runner.parse_plugins([raw[0], raw[0]])
        self.assertEqual(len(duplicate), 1)
        wrapped = self.runner.parse_plugins({"data": [raw[1]]})
        self.assertEqual(len(wrapped), 1)
        self.assertEqual(self.runner.parse_plugins({"items": raw[:2]}), self.runner.parse_plugins(raw[:2]))

        self.assertEqual(len(self.runner.parse_plugins(raw, min_installs=4000000)), 2)
        self.assertEqual([row["slug"] for row in self.runner.parse_plugins(raw, min_rating=98)], ["autodescription"])
        self.assertEqual(len(self.runner.parse_plugins(raw, keyword="Rank Math, yoast")), 2)
        self.assertEqual(len(self.runner.parse_plugins(raw, exclude_keyword="Rank Math, yoast")), 3)
        self.assertEqual(self.runner.parse_plugins(raw, exclude_keyword="seo"), [])
        self.assertEqual(self.runner.parse_plugins([{"slug": "unrated", "name": "Unrated"}], min_rating=1), [])
        unrated = self.runner.parse_plugins([{"slug": "unrated", "name": "Unrated"}])[0]
        self.assertEqual(unrated["rating"], None)
        self.assertEqual(unrated["rating_percent"], None)

        unsafe = self.runner.parse_plugins([{**raw[0], "slug": "unsafe", "homepage": "ftp://bad", "author_profile": "javascript:alert(1)"}])[0]
        self.assertEqual(unsafe["homepage"], "")
        self.assertEqual(unsafe["author_profile"], "")
        bad_numbers = self.runner.parse_plugins([{**raw[0], "slug": "badnums", "rating": "n/a", "active_installs": "abc", "downloads": None, "num_ratings": "x"}])[0]
        self.assertEqual(bad_numbers["rating"], None)
        self.assertEqual(bad_numbers["active_installs"], 0)
        self.assertEqual(bad_numbers["downloads"], 0)
        self.assertEqual(bad_numbers["num_ratings"], 0)

        committed = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(plugins, committed)

    def test_runner_apply_seen(self):
        plugins = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        now = 1_800_000_000.0
        old_state = {
            "wp:wordpress-seo": {"seen_at": now - 40 * 24 * 60 * 60, "version": "28.0", "name": "Yoast SEO"},
            "wp:all-in-one-seo-pack": {"seen_at": now - 2 * 24 * 60 * 60, "version": "5.0.7", "name": "AIOSEO"},
            "wp:seo-by-rank-math": {"seen_at": now - 2 * 24 * 60 * 60, "version": "1.0.0", "name": "Rank Math"},
            "wp:gone": {"seen_at": now - 40 * 24 * 60 * 60, "version": "1.0", "name": "Gone"},
            "wp:old-other": {"seen_at": now - 40 * 24 * 60 * 60, "version": "2.0", "name": "Old Other"},
        }
        fresh, state = self.runner.apply_seen(plugins[:3], old_state, dedupe_days=30, only_new=True, now=now)
        self.assertEqual([row["slug"] for row in fresh], ["wordpress-seo", "seo-by-rank-math"])
        self.assertEqual([row["change_type"] for row in fresh], ["new", "updated"])
        self.assertEqual(fresh[1]["previous_version"], "1.0.0")
        self.assertEqual(state["wp:wordpress-seo"]["version"], "29.1")
        self.assertEqual(state["wp:seo-by-rank-math"]["version"], "1.0.285")
        self.assertEqual(state["wp:all-in-one-seo-pack"]["seen_at"], now)
        self.assertNotIn("wp:gone", state)
        self.assertNotIn("wp:old-other", state)
        self.assertIn("wp:wordpress-seo", state)

        fresh_again, state_again = self.runner.apply_seen(fresh, state, dedupe_days=30, only_new=True, now=now + 60)
        self.assertEqual(fresh_again, [])
        self.assertEqual(state_again["wp:wordpress-seo"]["seen_at"], now + 60)

        all_rows, untouched = self.runner.apply_seen(plugins, state, dedupe_days=30, only_new=False, now=now)
        self.assertEqual(len(all_rows), 5)
        self.assertIs(untouched, state)

    def test_runner_format_digest(self):
        plugins = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        digest = self.runner.format_digest(plugins)
        self.assertIn("WordPress plugins: 5 new plugins", digest)
        self.assertIn("1. Yoast SEO", digest)
        self.assertIn("4.8/5 (96/100, 27829 ratings) | 10,000,000 active installs | 1,035,223,185 downloads | v29.1 | 2026-12-14 8:50am GMT", digest)
        self.assertIn("https://wordpress.org/plugins/wordpress-seo/", digest)
        self.assertIn(f"Powered by {ACTOR_URL}", digest)
        single = self.runner.format_digest([plugins[0]])
        self.assertIn("WordPress plugins: 1 new plugin", single)
        self.assertEqual(self.runner.format_digest([]), "WordPress plugins: 0 new plugins")
        unrated = self.runner.format_digest([{**plugins[0], "rating": None, "rating_percent": None, "version": "", "last_updated": ""}])
        self.assertNotIn("/5 (", unrated)
        self.assertNotIn(" | v |", unrated)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--query", "woocommerce", "--max-results", "15",
                "--min-installs", "100000", "--min-rating", "90",
                "--keyword", "checkout", "--only-new",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {"query": "woocommerce", "maxResults": 15})
        self.assertEqual(
            data["filters"],
            {"min_installs": 100000, "min_rating": 90, "keyword": "checkout", "exclude_keyword": "", "onlyNew": True, "dedupeDays": 30},
        )

        bad = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run", "--max-results", "0"],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertIn("Invalid input", bad.stderr)

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint_with_state(self):
        captured = {}
        rows = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "plugins.json"
                csv_path = pathlib.Path(tmp) / "plugins.csv"
                state_path = pathlib.Path(tmp) / "seen.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                env = {k: v for k, v in os.environ.items() if k not in ("APIFY_TOKEN", "WORDPRESS_PLUGINS_ONLY_NEW")}
                base = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--query", "seo",
                    "--max-results", "10",
                    "--min-installs", "200000",
                    "--min-rating", "90",
                    "--only-new",
                    "--state-path", str(state_path),
                    "--output", str(out_path),
                    "--csv-output", str(csv_path),
                    "--probe",
                ]
                proc = subprocess.run(
                    base + ["--github-output", str(gh_path)],
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertEqual(captured["body"], {"query": "seo", "maxResults": 10})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 5)
                self.assertEqual(written[0]["plugin_key"], "wp:wordpress-seo")
                self.assertTrue(all(row["active_installs"] >= 200000 for row in written))
                self.assertEqual([row["change_type"] for row in written], ["new"] * 5)
                with csv_path.open(encoding="utf-8", newline="") as handle:
                    csv_rows = list(csv.DictReader(handle))
                self.assertEqual(len(csv_rows), 5)
                self.assertEqual(csv_rows[0]["plugin_key"], "wp:wordpress-seo")
                saved = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(saved["plugins"]), 5)
                self.assertEqual(saved["plugins"]["wp:wordpress-seo"]["version"], "29.1")
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=5", gh_text)
                self.assertIn("updated_count=0", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("csv_path=", gh_text)
                self.assertIn("WORDPRESS_PLUGINS_EOF", gh_text)

                second = subprocess.run(
                    base,
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("WordPress plugins: 0 new plugins", second.stdout)
                with csv_path.open(encoding="utf-8", newline="") as handle:
                    self.assertEqual(list(csv.DictReader(handle)), [])

                # A version change in the next response is reported as updated, not new.
                rows[0] = {**rows[0], "version": "29.2"}
                third = subprocess.run(base, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(third.returncode, 0, third.stderr)
                updated = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual([row["plugin_key"] for row in updated], ["wp:seo-by-rank-math"])
                self.assertEqual(updated[0]["change_type"], "updated")
                self.assertEqual(updated[0]["previous_version"], "1.0.285")
                self.assertEqual(updated[0]["version"], "29.2")
                self.assertIn("WordPress plugins update: 1 updated", third.stdout)
                self.assertIn("updated: version 1.0.285 -> 29.2", third.stdout)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT, text=True, capture_output=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        raw = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(raw), 5)
        self.assertEqual(raw[0]["slug"], "seo-by-rank-math")
        self.assertEqual(raw[0]["name"], "Rank Math SEO – Advanced Schema & AI SEO Tools to Dominate SEO Rankings")
        self.assertEqual(raw[0]["rating"], 96)
        self.assertEqual(raw[0]["active_installs"], 4000000)
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        required = {
            "plugin_key", "slug", "name", "version", "author", "author_profile",
            "rating_percent", "rating", "num_ratings", "active_installs", "downloads",
            "last_updated", "homepage", "url", "short_description", "source", "search",
        }
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertTrue(row["url"].startswith("https://wordpress.org/plugins/"))
            self.assertTrue(row["homepage"].startswith("https://"))
        input_data = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_data, {"query": "seo", "maxResults": 5})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/wordpress-plugins-scraper")
        self.assertEqual(snapshot["actor_id"], "wrSueTc9OTK3erIoG")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        self.assertEqual(snapshot["pricing_model"], "PAY_PER_EVENT")
        self.assertIsNone(snapshot["upcoming_pricing"])
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(prices["apify-default-dataset-item"], 0.002)
        self.assertEqual(prices["apify-actor-start"], 5e-05)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        self.assertIn("WordPress.org", readme)
        self.assertIn("100 rows", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("apify_token", action)
        self.assertIn("github.action_path", action)
        self.assertIn("csv_path", action)
        self.assertIn("min_rating", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in ("# Listing research:", "## Search terms", "## Rivals", "## Applied", "## Feature baseline", "## AI search"):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_", "listingrail"):
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
