import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'wordpress-plugins-watch.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.type === 'n8n-nodes-base.code');
assert.ok(node, 'workflow must contain the Code node');
assert.equal(node.name, 'Filter new plugins and build digest');
const code = node.parameters.jsCode;

const rawRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'raw-run.json'), 'utf8')
);
const realRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);

const settings = {
  query: 'seo',
  maxResults: 25,
  minInstalls: 0,
  minRating: 0,
  keywordFilter: '',
  excludeKeyword: '',
  dedupeDays: 30,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCode(input, staticData, config = settings, nowValue = Date.parse('2026-12-18T08:00:00Z')) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const realNow = Date.now;
  Date.now = () => nowValue;
  try {
    const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
    return fn($input, $getWorkflowStaticData, $);
  } finally {
    Date.now = realNow;
  }
}

// First run: every returned plugin is new, normalized and stored in workflow static data.
const state = {};
let out = runCode([rawRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.updated_count, 0);
assert.equal(out[0].json.subject, 'WordPress plugins update: 5 new');
assert.equal(out[0].json.changes.length, 5);
const first = out[0].json.changes[0];
assert.equal(first.plugin_key, 'wp:wordpress-seo');
assert.equal(first.slug, 'wordpress-seo');
assert.equal(first.rating_percent, 96);
assert.equal(first.rating, 4.8);
assert.equal(first.active_installs, 10000000);
assert.equal(first.downloads, 1035223185);
assert.equal(first.url, 'https://wordpress.org/plugins/wordpress-seo/');
assert.equal(first.change_type, 'new');
assert.equal(first.previous_version, '');
assert.equal(out[0].json.changes[1].slug, 'all-in-one-seo-pack');
assert.equal(out[0].json.changes[2].slug, 'seo-by-rank-math');
assert.equal(out[0].json.changes[3].slug, 'wp-seopress');
assert.equal(out[0].json.changes[4].slug, 'autodescription');
assert.equal(out[0].json.changes[4].rating, 4.9);
assert.ok(out[0].json.digest.includes('1. Yoast SEO'));
assert.ok(out[0].json.digest.includes('4.8/5 (96/100, 27829 ratings) | 10,000,000 active installs | 1,035,223,185 downloads | v29.1 | 2026-12-14 8:50am GMT | new'));
assert.ok(out[0].json.digest.includes('https://wordpress.org/plugins/wordpress-seo/'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/wordpress-plugins-scraper'));
assert.equal(Object.keys(state.wordpressPluginsSeen).length, 5);
assert.equal(state.wordpressPluginsSeen['wp:wordpress-seo'].version, '29.1');
assert.equal(state.wordpressPluginsSeen['wp:wordpress-seo'].seen_at, Date.parse('2026-12-18T08:00:00Z'));

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runCode([rawRows], state), []);
assert.equal(Object.keys(state.wordpressPluginsSeen).length, 5);

// A new plugin appears with tracking-free data and is sorted by downloads.
const newPlugin = {
  ...rawRows[0],
  slug: 'new-test-plugin',
  name: 'New Test Plugin',
  version: '1.0.0',
  downloads: 9000000000,
  active_installs: 10,
  rating: 80,
  num_ratings: 4,
  homepage: 'not-a-url',
  author_profile: 'javascript:alert(1)',
};
out = runCode([[...rawRows, newPlugin]], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.subject, 'WordPress plugins update: 1 new');
assert.equal(out[0].json.changes[0].plugin_key, 'wp:new-test-plugin');
assert.equal(out[0].json.changes[0].homepage, '');
assert.equal(out[0].json.changes[0].author_profile, '');
assert.equal(out[0].json.changes[0].rating, 4);
assert.ok(out[0].json.digest.includes('1. New Test Plugin'));

// A version change is reported as updated with the old version, and updates the stored snapshot.
const bumpedRows = rawRows.map((row) => (row.slug === 'wordpress-seo' ? { ...row, version: '29.2' } : row));
out = runCode([[...bumpedRows, newPlugin]], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.subject, 'WordPress plugins update: 1 updated');
assert.equal(out[0].json.changes[0].plugin_key, 'wp:wordpress-seo');
assert.equal(out[0].json.changes[0].change_type, 'updated');
assert.equal(out[0].json.changes[0].previous_version, '29.1');
assert.equal(out[0].json.changes[0].version, '29.2');
assert.ok(out[0].json.digest.includes('updated: version 29.1 -> 29.2'));
assert.equal(state.wordpressPluginsSeen['wp:wordpress-seo'].version, '29.2');

// Mixed changes report accurate counts in the subject.
const secondNew = { ...newPlugin, slug: 'another-new', name: 'Another New', downloads: 1, version: '0.1' };
const anotherBump = rawRows.map((row) => (row.slug === 'autodescription' ? { ...row, version: '5.3.0' } : row));
const mixedState = {};
runCode([rawRows], mixedState);
out = runCode([[...anotherBump, secondNew]], mixedState);
assert.equal(out[0].json.count, 2);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.subject, 'WordPress plugins update: 1 new, 1 updated');

// Entries older than dedupeDays are pruned and reported again as new.
const pruneState = {};
runCode([rawRows], pruneState, settings, Date.parse('2026-10-01T00:00:00Z'));
assert.equal(Object.keys(pruneState.wordpressPluginsSeen).length, 5);
out = runCode([rawRows], pruneState, { ...settings, dedupeDays: 30 }, Date.parse('2026-12-18T08:00:00Z'));
assert.equal(out.length, 1);
assert.equal(out[0].json.new_count, 5);
assert.equal(pruneState.wordpressPluginsSeen['wp:wordpress-seo'].seen_at, Date.parse('2026-12-18T08:00:00Z'));

// Local filters: minInstalls, minRating, keywordFilter and excludeKeyword.
assert.equal(runCode([rawRows], {}, { ...settings, minInstalls: 4000000 })[0].json.count, 2);
assert.equal(runCode([rawRows], {}, { ...settings, minInstalls: 4000000 })[0].json.changes[0].slug, 'wordpress-seo');
assert.equal(runCode([rawRows], {}, { ...settings, minRating: 98 })[0].json.count, 1);
assert.equal(runCode([rawRows], {}, { ...settings, minRating: 98 })[0].json.changes[0].slug, 'autodescription');
assert.equal(runCode([rawRows], {}, { ...settings, keywordFilter: 'Rank Math, yoast' })[0].json.count, 2);
assert.equal(runCode([rawRows], {}, { ...settings, excludeKeyword: 'rank math, yoast' })[0].json.count, 3);
assert.deepEqual(runCode([rawRows], {}, { ...settings, excludeKeyword: 'seo' }), []);
const noFilterState = {};
assert.deepEqual(runCode([rawRows], noFilterState, { ...settings, keywordFilter: 'doesnotexist' }), []);
assert.deepEqual(noFilterState.wordpressPluginsSeen || {}, {});

// Empty-result markers and malformed rows are ignored.
const markerState = {};
assert.deepEqual(runCode([[{ status: 'no_results' }]], markerState), []);
assert.deepEqual(runCode([[{ slug: '', name: 'No slug' }, { slug: 'no-name', name: '' }]], markerState), []);
assert.deepEqual(runCode([[]], markerState), []);

// Null or malformed rating stays empty instead of becoming a number.
const nullRating = { ...rawRows[0], slug: 'unrated-plugin', name: 'Unrated Plugin', rating: null, active_installs: 'abc', downloads: null };
out = runCode([[nullRating]], {});
assert.equal(out[0].json.changes[0].rating, null);
assert.equal(out[0].json.changes[0].rating_percent, null);
assert.equal(out[0].json.changes[0].active_installs, 0);
assert.equal(out[0].json.changes[0].downloads, 0);
assert.ok(out[0].json.digest.includes('0 active installs | 0 downloads'));

// Wrapped response shapes are flattened and duplicate slugs are counted once.
const wrappedState = {};
assert.equal(runCode([{ items: rawRows.slice(0, 2) }], wrappedState)[0].json.count, 2);
const dupState = {};
assert.equal(runCode([[rawRows[0], rawRows[0]]], dupState)[0].json.count, 1);

console.log('workflow code harness: all checks passed');
