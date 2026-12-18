# Listing research: WordPress Plugin Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-17
Store: github

## Search terms

- `wordpress plugins`: our Actor `benthepythondev/wordpress-plugins-scraper` rank before: #17 of 100 (Apify Store API search 2026-12-17)
- `wordpress plugin metadata`: our Actor rank before: #7 of 100 (Apify Store API search 2026-12-17)
- `wordpress plugin scraper`: our Actor rank before: #56 of 100 (Apify Store API search 2026-12-17)
- `wordpress plugin directory`: our Actor rank before: #91 of 100 (Apify Store API search 2026-12-17)
- `plugin metadata`: our Actor rank before: #84 of 100 (Apify Store API search 2026-12-17)
- `wordpress plugin n8n`: rank before: not found of 0 (n8n template search `https://api.n8n.io/api/templates/search?search=wordpress%20plugins` returned 2 templates on 2026-12-17, one of them a StoreIntel Actor template; GitHub repository search returned no importable n8n workflow for this Actor)

## Rivals

- [Wordpress Plugins Scraper | Reviews & Contact | $4 / 1k](https://apify.com/fatihtahta/wordpress-plugins-scraper): "Scrape WordPress.org plugins into clean, structured data. Get plugin details, ratings, tags, installs, versions, support/review links, plus optional full reviews and developer/contact profile enrichment."; `$3.99` per 1,000 results on the Store page; 4 total users, 0 monthly users, no ratings; leads with start URLs, queries, optional reviews and developer enrichment, with no n8n workflow or GitHub Action.
- [WordPress Plugins Scraper - $3/1K - Versions, Ratings & Authors](https://apify.com/apivault_labs/wordpress-plugins-scraper): "Collect WordPress.org plugin directory records by search, tag, author or slug with bounded continuation. Bulk export: JSON, CSV, Excel and API."; from `$3.00` per 1,000 plugins scraped on Free; 4 total users, 1 monthly user, no ratings; leads with five collection modes and an n8n community node npm package, with no Slack or Sheets workflow, no local filter and no version change digest.
- [WordPress Plugin Scraper - Plugin & Theme Intelligence](https://apify.com/nexgendata/wordpress-plugin-scraper): "Extract WordPress.org plugin & theme data: installs, ratings, downloads, support stats & version history. Market intelligence for WordPress developers, agencies & SEO consultants."; from `$20.00` per 1,000 plugin records on Free; 4 total users, 1 monthly user, no ratings; leads with plugin and theme intelligence and tracker output, with no n8n workflow or GitHub Action.
- [WordPress Plugin Directory Scraper: Installs, Ratings, No Login](https://apify.com/one_dollar_store/wordpress-plugin-directory-scraper): "WordPress.org plugins: active installs, rating, ratings count, version, tested up to, required WordPress and PHP, last updated, tags, links."; from `$1.00` per 1,000 results; 3 total users, 2 monthly users, no ratings; leads with the extra compatibility fields, with no n8n workflow or GitHub Action.
- [WordPress & WooCommerce Plugin Scraper: Stats & Churn Leads](https://apify.com/storeintel/wordpress-plugin-directory-scraper): "Extract WordPress.org and WooCommerce plugin active installs, historical downloads, unresolved support ticket ratios, abandonware risk flags, commercial URLs, and 1-5 star user reviews with churn classification."; from `$1.05` per 1,000 plugin review and churn leads; 2 total users, 1 monthly user, no ratings; leads with support metrics and churn review classification, with one n8n template (22981) tied to that Actor that logs leads to Google Sheets.
- [WordPress Plugin Scraper](https://apify.com/maximedupre/wordpress-plugin-scraper): "Scrape public WordPress.org plugin data by search, tag, author, directory list, slug, or plugin URL. Export installs, ratings, compatibility, author links, support stats, media, changelog, and review facts."; `$0.90` per 1,000 scraped plugins on Free; 3 total users, 0 monthly users, no ratings; leads with six target modes and a lower per-row price, with no n8n workflow or GitHub Action.
- [n8n template 22981](https://n8n.io/workflows/22981): "Find high-churn WordPress plugins with Apify and log leads in Google Sheets"; free template with 3 views; leads with StoreIntel Actor calls and Google Sheets logging, with no version change tracking, no Slack digest and no GitHub Action.

## Applied

- Title: `WordPress Plugin Watch with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/wordpress-plugins-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/wordpress-plugins-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the WordPress Plugins Scraper Apify Actor, normalize WordPress.org plugin rows, report unseen plugins and version changes, and send a digest to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (plugin_key, slug, name, version, author, author_profile, rating_percent, rating, num_ratings, active_installs, downloads, last_updated, homepage, url, short_description, source, search), both delivery paths (n8n and GitHub Action), static-data or state-file dedupe with version change detection, local install, rating and keyword filters, 100-row API cap disclosure and dated Apify cost facts. FAQ answers buyer questions about cost, WordPress.org login, install and rating filters, the 100-row cap, empty runs and version updates.
- Why: No importable n8n workflow or GitHub Action exists for `benthepythondev/wordpress-plugins-scraper`. n8n template search for `wordpress plugins` returned 2 templates on 2026-12-17, and only template 22981 calls an Apify WordPress plugin Actor (StoreIntel, a different paid Actor). The closest Apify WordPress plugin Actors return data only; none ships a schedule-ready new-plugin and version-change workflow with Slack and Sheets delivery. Our workflow calls the existing `benthepythondev/wordpress-plugins-scraper` Actor at `$0.00005` start plus `$0.002` per saved row on Free (Store from `$1.60` per 1,000 results) and adds deterministic new and version-change alerts.

## Feature baseline

- Scheduled execution: baseline (7 of 7 rivals: the six Apify Actors support schedules; the StoreIntel n8n template runs daily); ours: yes, tested by `test_workflow_shape` and the Action cron example in README
- Search query or URL targeting: baseline (6 of 6 Apify Actors support a query, tag, author, slug or URL target); ours: yes for `query` and `maxResults` Actor inputs, tested by `test_http_node_maps_inputs_to_actor`, `test_runner_build_input` and `test_cli_dry_run`
- Result cap: baseline (6 of 6 Apify Actors expose a result cap); ours: yes for `maxResults` 1 to 500, tested by `test_runner_build_input` and the workflow Code node harness
- Structured plugin metadata (name, slug, version, author, rating, installs, downloads, URL): baseline (6 of 6 Apify Actors); ours: yes, tested by `test_committed_real_run_and_snapshot` and `test_runner_parse_and_filters`
- Version change detection across runs: differentiator (0 of 7 rivals lists version change detection in an importable workflow; xqfech/wordpress-plugin-scraper, not in the top 6 by users, advertises change events on its Actor page); ours: yes for unseen slugs and changed versions, tested by `test_code_node_harness` and `test_runner_apply_seen`
- Importable n8n workflow JSON for this Actor: differentiator (0 of 7 rivals; template 22981 is tied to StoreIntel's Actor); ours: yes, tested by `test_workflow_shape` and `test_code_node_harness`
- GitHub Action with state file and release in the same package: differentiator (0 of 7 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint_with_state` and published as tag `v1.0.0`
- Local install, rating and keyword filters: differentiator (0 of 7 rivals ship post-fetch install, rating and keyword filters); ours: yes for `minInstalls`, `minRating`, `keywordFilter` and `excludeKeyword`, tested by `test_code_node_harness` and `test_runner_build_filters`
- Slack digest: differentiator (0 of 7 rivals); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_format_digest`
- Google Sheets append: baseline (1 of 7 rivals: n8n template 22981 writes Google Sheets); ours: yes, configured in the workflow JSON and covered by `test_docs_and_metadata`
- No external database required: baseline (6 of 7 rivals: the six Apify Actors return datasets; ours keeps state in n8n static data or a JSON state file); ours: yes, tested by `test_code_node_harness` and `test_runner_apply_seen`
- No LLM provider key required: baseline (7 of 7 rivals); ours: yes, no LLM key or provider appears in the bundle, checked by `test_docs_and_metadata`
- 100-row WordPress.org API cap disclosed: differentiator (0 of 7 rivals mention the cap); ours: yes, README, FAQ and sticky note state it, tested by `test_docs_and_metadata`
- Rating conversion from the Actor 0 to 100 scale to 0 to 5 stars: differentiator (0 of 7 rivals document it); ours: yes, tested by `test_runner_parse_and_filters` and the Code node harness

## AI search (GEO/AEO)

- "Is there an n8n workflow for the WordPress Plugins Scraper Apify Actor?": answered by the README intro, README FAQ entry "Is there an n8n workflow for WordPress plugins?" and `workflows/wordpress-plugins-watch.json`.
- "How do I get alerts for new WordPress plugins or plugin version updates?": answered by README "Duplicate prevention and version updates" and the workflow sticky notes.
- "Can I run the WordPress Plugins Scraper from GitHub Actions?": answered by README "GitHub Action" and `action.yml`.
- "How much does a WordPress plugin metadata run cost on Apify?": answered by README "Cost and data source" with dated Free plan prices.
- "Why does the WordPress plugins Actor return at most 100 plugins?": answered by README FAQ "Why do I get at most 100 plugins even when I ask for 500?".
- "Can I filter WordPress plugins by active installs, rating or keyword?": answered by README "Watch settings" for `minInstalls`, `minRating`, `keywordFilter` and `excludeKeyword`.
- "Does the WordPress Plugins Scraper need a WordPress.org login or API key?": answered by README FAQ "Does the workflow need a WordPress.org login or API key?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
