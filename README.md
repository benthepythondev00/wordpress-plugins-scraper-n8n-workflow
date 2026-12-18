# WordPress Plugin Watch: n8n Workflow and GitHub Action

An importable **n8n workflow** and matching **GitHub Action** that run the [WordPress Plugins Scraper - Plugin Metadata](https://apify.com/benthepythondev/wordpress-plugins-scraper) Apify Actor on a schedule, normalize every WordPress.org plugin row, keep unseen plugins and version changes for 30 days, send a digest to Slack and append rows to Google Sheets. It is built for WordPress agencies, plugin developers, hosting and security vendors, and market researchers watching the WordPress.org plugin directory.

The workflow calls the Apify Actor with one API token. It needs no WordPress.org login, no cookie, no LLM provider key and no database. If no plugin is new or updated, the Code node returns no items and the Slack and Sheets nodes are skipped. Every row links to its public WordPress.org plugin page.

## What is in this repository

- `workflows/wordpress-plugins-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, an HTTP Request to the Actor run-sync endpoint, a Code node with normalization, local filters, 30-day plugin-key dedupe and version change detection, a Slack digest node and a Google Sheets append node.
- `action.yml` and `scripts/run_wordpress_plugins.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, apply the same filters and dedupe, and write a JSON array, a flat CSV and a plain-text digest.
- `examples/raw-run.json`: five raw rows returned by a live Actor run on 17 December 2026 with input `{"query": "seo", "maxResults": 5}`.
- `examples/real-run.json`: the five normalized plugin rows written from that live run, starting with Yoast SEO (`wordpress-seo`).
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and current pay-per-event pricing, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the mock Apify endpoint, the real-run fixtures and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never paste a token into the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/wordpress-plugins-watch.json`.
3. Open **Set watch settings** and edit the values. The defaults search WordPress.org for `seo`, request up to 25 plugins, keep every install count and rating, leave filters empty and dedupe for 30 days.
4. Select your Header Auth credential on **Run WordPress Plugins Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to confirm rows, then activate **Daily schedule**.

The schedule runs once a day at 08:00. Keep the default trigger or run it less often; a large search term changes slowly and a daily run is enough for new plugins and version updates.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `query` | `seo` | WordPress.org plugin directory search term, for example `seo`, `backup`, `woocommerce`, `security` or `booking`. The Actor sends it as the `query` input. |
| `maxResults` | `25` | Maximum plugin rows requested from the Actor, 1 to 500. The WordPress.org API returns at most 100 rows per call, so values above 100 return up to 100 rows. |
| `minInstalls` | `0` | Local filter applied after the Actor saves rows. Keeps plugins with at least this many active installs. Set `0` to keep every plugin. |
| `minRating` | `0` | Local filter on the 0 to 100 rating scale the Actor returns. For example `90` keeps plugins rated 4.5 stars or higher. Set `0` to keep every rating. |
| `keywordFilter` | empty | Comma separated words (case insensitive) matched against plugin name, author and short description. Keeps a row when any word matches. |
| `excludeKeyword` | empty | Comma separated words (case insensitive) matched against plugin name, author and short description. Drops a row when any word matches. |
| `dedupeDays` | `30` | Days a seen plugin key stays in n8n workflow static data or the CLI state file before it is pruned. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The HTTP Request sends `query` and `maxResults` to the Actor input schema. `minInstalls`, `minRating`, `keywordFilter`, `excludeKeyword` and `dedupeDays` run in the Code node after the Actor saves rows.

## Output fields

The workflow and CLI turn each Actor plugin row into one flat record for Google Sheets, JSON and CSV:

| Field | Example |
|---|---|
| `plugin_key` | `wp:wordpress-seo` |
| `slug` | `wordpress-seo` |
| `name` | `Yoast SEO` |
| `version` | `29.1` |
| `author` | `Yoast` |
| `author_profile` | `https://profiles.wordpress.org/yoast/` |
| `rating_percent` | `96` |
| `rating` | `4.8` |
| `num_ratings` | `27829` |
| `active_installs` | `10000000` |
| `downloads` | `1035223185` |
| `last_updated` | `2026-12-14 8:50am GMT` |
| `homepage` | `https://yoa.st/1uj` |
| `url` | `https://wordpress.org/plugins/wordpress-seo/` |
| `short_description` | `Real-time SEO guidance, schema, and AI built in...` |
| `source` | `wordpress-plugins-scraper` |
| `search` | `seo` |

Rows are sorted by total downloads first, then active installs, then plugin name. The `rating` field converts the Actor's 0 to 100 `rating` value to a 0 to 5 star scale (`rating_percent / 20`), and `rating_percent` keeps the original value. The Actor `no_results` marker and rows without a slug or name are dropped. Duplicate plugin keys in the same response are removed. A row without a valid rating keeps `rating` and `rating_percent` empty instead of inventing a number. Homepage and author profile values are kept only when they are `http` or `https` URLs.

The Slack digest lists new or updated plugins with star rating, 0 to 100 rating, rating count, active installs, downloads, version, last update date and the WordPress.org URL.

## Duplicate prevention and version updates

The n8n Code node stores seen plugin keys (`wp:<slug>`) with the current version and a timestamp in workflow static data for `dedupeDays` (30 by default). The first run reports every returned plugin as new. Later runs report a plugin only when its slug is unseen or its `version` changed; a version change is reported as `updated` with `previous_version` and the new `version`. Unchanged plugins are not reported, and older keys are pruned automatically. The GitHub Action and CLI store the same entries in `state_path` when `only_new` or `--only-new` is enabled, so commit, cache or upload that file between scheduled runs to keep dedupe working.

Dedupe runs after the Actor returns rows. A scheduled run still pays the Actor's per-row price for rows the workflow drops as already seen. Keep `maxResults` small and filters narrow for daily watches.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: WordPress plugin watch

on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  wordpress-plugins:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/wordpress-plugins-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          query: "seo"
          max_results: "25"
          min_installs: "100000"
          min_rating: "90"
          only_new: "true"
          output_path: "wordpress-plugins.json"
          csv_path: "wordpress-plugins.csv"
```

The Action writes the JSON array to `output_path`, the flat CSV to `csv_path` and exposes five outputs: `count`, `updated_count`, `digest`, `output_path` and `csv_path`. Use the digest in a Slack or email step. Persist `state_path` with upload-artifact or a cache key when you enable `only_new`.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_wordpress_plugins.py \
  --query "seo" \
  --max-results 25 \
  --min-installs 100000 \
  --min-rating 90 \
  --only-new \
  --state-path wordpress-plugins-seen.json \
  --output wordpress-plugins.json \
  --csv-output wordpress-plugins.csv
```

Add `--probe` to mark live QA requests with `X-IE-Probe: 1`, and `--dry-run` to print the Actor input and filters without making a request. Other flags map directly to the settings table: `--keyword`, `--exclude-keyword` and `--dedupe-days`.

## Cost and data source

The workflow, Action and runner code are MIT licensed and free. WordPress Plugins Scraper pricing checked on 17 December 2026 from the Actor API and [Store page](https://apify.com/benthepythondev/wordpress-plugins-scraper):

- Pay-per-event on the Free plan: `$0.002` per saved plugin row (`$2` per 1,000 rows) and `$0.00005` per run start event. Apify charges start events per GB of memory with a minimum of one event, so the Actor's 512 MB default costs `$0.00005`.
- Lower tiers on paid Apify plans: Bronze `$0.0018`, Silver `$0.0017` and Gold `$0.0016` per saved row, with start events from `$0.000045` down to `$0.00004`.
- The Store page showed the Actor from `$1.60` per 1,000 results on 17 December 2026, which is the discounted event price after Apify's plan tiers.
- At Free-plan prices, 5 rows cost about `$0.01` plus the start event, 25 rows about `$0.05`, and 100 rows about `$0.20`.
- An empty run returns one `{"status": "no_results"}` marker row, which the workflow and runner drop.
- The live run on 17 December 2026 with input `{"query": "seo", "maxResults": 5}` returned 5 plugin rows: Rank Math SEO, Yoast SEO, All in One SEO, SEOPress and The SEO Framework. The normalized rows are in `examples/real-run.json`.

The Actor reads the public WordPress.org plugin info API (`api.wordpress.org/plugins/info/1.2/`), needs no WordPress.org account or key, and returns at most 100 plugins per run because the API caps one response page at 100 plugins even when `maxResults` asks for more. Check the [Actor page](https://apify.com/benthepythondev/wordpress-plugins-scraper) and the [Apify pay-per-event docs](https://docs.apify.com/platform/actors/monetize/pay-per-event) before your first paid run.

## Data use and source terms

The WordPress.org [plugin directory](https://developer.wordpress.org/plugins/wordpress-org/) requires plugins to be compatible with the GNU General Public License v2 or later, and the [WordPress license page](https://wordpress.org/about/license/) states the software is released under GPLv2 or later. The plugin info API returns public plugin metadata such as name, slug, version, author, rating, active installs, downloads, last update and homepage. This package wraps the listed Apify Actor, adds no scraping code and does not copy plugin code or assets. Plugin names, descriptions and author links belong to their authors. Do not use the rows for unsolicited marketing or in ways that break applicable law or WordPress.org's plugin guidelines. The WordPress.org API is a free public service; keep runs small and avoid hammering it with many concurrent tasks.

## How it compares

Prices and facts were read from each linked page on 17 December 2026.

| Option | Price | What it is | Workflow fit |
|---|---|---|---|
| This workflow and Action | MIT code; Actor pay-per-event at `$0.002` per saved plugin row and `$0.00005` per start event on Free | Importable n8n workflow and GitHub Action around the WordPress Plugins Scraper Actor with 30-day plugin-key dedupe, version change detection, minimum installs and rating filters, keyword filters, Slack digest, Google Sheets, JSON and CSV | Import one file or use one Action; no LLM, extra scraping vendor or WordPress.org key |
| [fatihtahta/wordpress-plugins-scraper](https://apify.com/fatihtahta/wordpress-plugins-scraper) | `$3.99` per 1,000 results on the Store page; 4 total users, 0 monthly; no ratings | WordPress.org plugins by start URLs or queries, with optional reviews and developer enrichment | No n8n workflow, GitHub Action, Slack or Sheets delivery, or version change alerts |
| [apivault_labs/wordpress-plugins-scraper](https://apify.com/apivault_labs/wordpress-plugins-scraper) | From `$3.00` per 1,000 plugins scraped on Free; 4 total users, 1 monthly; no ratings | Search, browse, tag, author and slug collection modes with JSON, CSV and Excel export; ships an n8n community node | Its community node is an npm package for that Actor only; no Slack or Sheets workflow, no local rating or install filters |
| [nexgendata/wordpress-plugin-scraper](https://apify.com/nexgendata/wordpress-plugin-scraper) | From `$20.00` per 1,000 plugin records on Free; 4 total users, 1 monthly; no ratings | WordPress.org plugin and theme intelligence with raw and tracker output modes | No n8n workflow, GitHub Action, Slack digest or Sheets path; 10 times our per-row price |
| [storeintel/wordpress-plugin-directory-scraper](https://apify.com/storeintel/wordpress-plugin-directory-scraper) | From `$1.05` per 1,000 plugin review and churn leads; 2 total users, 1 monthly; no ratings | Plugin profiles, support metrics and 1 to 5 star reviews with churn classification | Its n8n template runs the StoreIntel Actor on a daily schedule into Google Sheets; no version change digest, GitHub Action or Slack path |
| [maximedupre/wordpress-plugin-scraper](https://apify.com/maximedupre/wordpress-plugin-scraper) | `$0.90` per 1,000 scraped plugins on Free; 3 total users, 0 monthly; no ratings | WordPress.org plugins by search, tag, author, directory list, slug or URL | No n8n workflow, GitHub Action, dedupe or digest; lower per-row price than ours |
| [n8n template 22981](https://n8n.io/workflows/22981) | Free template; 3 views | StoreIntel's daily workflow that scrapes WordPress plugin profiles and 1-star reviews into Google Sheets | Tied to a different paid Actor, no version change tracking, no Slack digest and no GitHub Action |

## FAQ

**Is there an n8n workflow for WordPress plugins?**
Yes. This repository ships an importable n8n workflow and a GitHub Action that call the WordPress Plugins Scraper Apify Actor, dedupe plugins for 30 days, report new plugins and version updates, send a digest to Slack and append rows to Google Sheets. It needs an Apify token only.

**How do I watch WordPress.org plugins for new releases or version changes?**
Set `query` in **Set watch settings** (or `query` in the Action) to a search term such as `seo` or `backup`. The first run seeds the snapshot and reports every returned plugin as new. Later runs report a plugin when its slug is unseen or its `version` changed, with `previous_version` and the new version in the row and digest.

**Does the workflow need a WordPress.org login or API key?**
No. The Actor reads the public WordPress.org plugin info API, which needs no account or key. The only credential is your Apify API token.

**How much does a run cost?**
On the Free plan the Actor charges `$0.002` per saved plugin row (`$2` per 1,000 rows) plus `$0.00005` per run start event. Five rows cost about `$0.01` plus the start event; 25 rows cost about `$0.05`. Paid Apify plans have lower per-row tiers down to `$0.0016`. Check the [Actor page](https://apify.com/benthepythondev/wordpress-plugins-scraper) for current pricing.

**Why do I get at most 100 plugins even when I ask for 500?**
The WordPress.org plugin info API returns at most 100 plugins in one response. The Actor passes your `maxResults` through, so values above 100 still return up to 100 rows. Use a specific search term, tag or local filter to focus the result.

**What does each plugin row include?**
Each row carries the plugin key, slug, name, version, author and author profile, 0 to 100 rating and 0 to 5 star rating, rating count, active installs, downloads, last update time, homepage, canonical WordPress.org URL, short description, source name and search term. The example file `examples/real-run.json` has five real rows.

**Can I run the watch from GitHub Actions without n8n?**
Yes. Use `benthepythondev00/wordpress-plugins-scraper-n8n-workflow@v1.0.0` with your `APIFY_TOKEN` secret. The Action writes JSON and CSV files and exposes `count`, `updated_count`, `digest`, `output_path` and `csv_path` outputs.

**Can I filter by installs, rating or keyword before Slack or Sheets?**
Yes. Set `minInstalls`, `minRating`, `keywordFilter` and `excludeKeyword` in **Set watch settings** or the matching Action and CLI flags. These filters run locally after the Actor saves rows, so they change what is reported and written, not what the Actor charges.

**What happens when no plugins are returned or nothing changed?**
The n8n Code node returns no items, so Slack and Google Sheets are skipped. The GitHub Action and CLI write an empty JSON array, a CSV header row and a digest saying `WordPress plugins: 0 new plugins` with exit code 0.

## Attribution

Plugin metadata from WordPress.org: https://wordpress.org/plugins/

Powered by WordPress Plugins Scraper on Apify: https://apify.com/benthepythondev/wordpress-plugins-scraper

WordPress Plugins Scraper API and MCP: https://mcp.apify.com/?tools=benthepythondev/wordpress-plugins-scraper

This project is not affiliated with or endorsed by WordPress.org or the WordPress Foundation.
