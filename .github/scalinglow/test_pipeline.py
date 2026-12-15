"""Offline regression tests for the publication contract (no credentials/network)."""
from collections import Counter
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import re
import unittest

from daily import canonical, editorial_guide, editorial_prompt, validate, KINDS, bind_source_labels, apply_model_settings, make_patch, DSH_MODEL_PROFILE
from publish import append
from official_feeds import parse, parse_arxiv_list, load_editorial_watch, select

ROOT = Path(__file__).resolve().parents[2]
TODAY = date(2026, 11, 24)
SHA = 'a' * 40
URL = 'https://www.nist.gov/news/ai-oversight-proposal'


def draft(url=URL, eid='ai-oversight-proposal'):
    return {'id': eid, 'date': TODAY.isoformat(), 'topic': 'governance', 'kind': 'proposal',
            'title': {'en': 'NIST proposes oversight for AI testing', 'zh': '美国国家标准与技术研究院提出AI评估方案'},
            'summary': {'en': 'The proposed process covers testing.', 'zh': '提案覆盖评估过程。'},
            'takeaway': {'en': 'Not an enacted rule.', 'zh': '尚未生效。'},
            'source': {'url': url, 'label': {'en': 'NIST proposal', 'zh': '研究院提案'}}}


def payload(entries):
    return {'schemaVersion': 1, 'source_commit': SHA, 'entries': entries, 'dsh_live_search': True,
            'official_feed_verified': True, 'citations': {canonical(e['source']['url']): e['date'] for e in entries}}


class Pipeline(unittest.TestCase):
    def test_astra_settings_are_consistent_and_cost_bounded(self):
        request = {'model':'obsolete','reasoning':{'effort':'none','summary':'auto'},
                   'max_output_tokens':5000,'temperature':0.2,'top_p':0.9,'top_logprobs':1,
                   'prompt_cache_retention':'24h','store':True,'service_tier':'ultrafast',
                   'include':['reasoning.encrypted_content','message.output_text.logprobs']}
        apply_model_settings(request)
        self.assertEqual(request, {'model':'gpt-6.2-astra','reasoning':{'effort':'low','summary':'auto'},
                                  'max_output_tokens':2100,'store':False,'service_tier':'default',
                                  'include':['reasoning.encrypted_content']})
        patches = {p.get('id'): p for p in make_patch('http://127.0.0.1:12345')}
        default_model = patches['agent-default-model']['config']
        provider = patches['llm-pi-ai']['config']['providers']['openai']
        self.assertEqual(default_model, {'provider':'openai','model':DSH_MODEL_PROFILE})
        self.assertEqual(provider['models'][0]['id'], DSH_MODEL_PROFILE)
        self.assertNotEqual(DSH_MODEL_PROFILE, request['model'])
        self.assertEqual(provider['models'][0]['maxTokens'], request['max_output_tokens'])
        self.assertEqual(provider['retryPolicy']['maxRetries'], 0)

    def test_generator_kinds_are_renderable(self):
        script = (ROOT / 'script.js').read_text(encoding='utf-8')
        html_kinds = re.search(r'const kinds = \{([^\n]+)\};', script)[1]
        self.assertLessEqual(KINDS, set(re.findall(r'(\w+):\[', html_kinds)))

    def test_guide_is_loaded_and_bounded(self):
        guide = editorial_guide(ROOT / 'prompts/NEWS_HEADLINE_GUIDE.md')
        self.assertIn('关键人物或著名机构', guide)
        self.assertNotIn('同一条新闻的预览与详情对应关系', guide)
        self.assertIn('先拟三个角度', guide)
        self.assertIn('测试中', guide)
        prompt = editorial_prompt(TODAY, [{'title': 'already in archive'}])
        self.assertIn(guide, prompt)
        self.assertIn('match the scope', prompt.lower())
        self.assertIn('already in archive', prompt)
        self.assertNotIn('同一条新闻的预览与详情对应关系', prompt)

    def test_feed_errors_are_not_empty_days(self):
        with self.assertRaisesRegex(ValueError, 'not_a_feed'):
            parse(b'<html><title>Access error</title></html>', 'NIST', TODAY, canonical)
        self.assertEqual(parse(b'<rss><channel></channel></rss>', 'NIST', TODAY, canonical), [])

    def test_arxiv_listing_fallback_preserves_announcement_date_and_scope(self):
        sample = b'''<h3>Showing new listings for Monday, 23 November 2026</h3>
        <dl id='articles'><h3>New submissions (showing 1 of 1 entries)</h3>
        <dt><a href ="/abs/2611.12345">paper</a></dt><dd>
        <div class='list-title mathjax'><span class='descriptor'>Title:</span>AI reliability</div>
        <p class='mathjax'>The study evaluates language model reliability.</p></dd>
        <h3>Cross-lists</h3>
        <dt><a href="/abs/2611.99999">paper</a></dt><dd>
        <div class='list-title mathjax'><span class='descriptor'>Title:</span>AI reliability</div>
        <p class='mathjax'>This model has an audit.</p></dd>
        </dl>'''
        rows = parse_arxiv_list(sample, 'arXiv cs.AI', TODAY, canonical)
        self.assertEqual([(x['url'], x['date']) for x in rows],
                         [('https://arxiv.org/abs/2611.12345', '2026-11-23')])
        self.assertEqual(parse_arxiv_list(sample, 'arXiv cs.AI', date(2026, 11, 28), canonical), [])
        with self.assertRaises(ValueError):
            parse_arxiv_list(b'<html>Access error</html>', 'arXiv cs.AI', TODAY, canonical)

    def test_registry_labels_keep_names_like_arxiv_publishable(self):
        url = 'https://arxiv.org/abs/2611.12345'
        row = draft(url)
        row.pop('source')
        row['source_url'] = url
        evidence = {url: {'publisher': 'arXiv cs.AI', 'date': TODAY.isoformat()}}
        response = bind_source_labels({'entries': [row]}, evidence)
        entries = validate(response, [], {url: TODAY.isoformat()}, TODAY)
        self.assertEqual(entries[0]['source']['label'], {'en': 'arXiv cs.AI', 'zh': 'arXiv 人工智能'})
        issues = Counter()
        result = validate(response, [], {}, TODAY, issues)
        self.assertEqual(result, [])
        self.assertEqual(issues, {'uncited_source': 1})

    def test_rejection_is_diagnosable_and_partial_batch_survives(self):
        bad = draft(eid='bad-date')
        bad['date'] = '2026-11-23'
        rejected = Counter()
        good = draft('https://arxiv.org/abs/2611.12345', 'good')
        source_dates = {URL: TODAY.isoformat(), good['source']['url']: TODAY.isoformat()}
        self.assertEqual(validate({'entries': [bad, good]}, [], source_dates, TODAY, rejected), [good])
        self.assertEqual(rejected, {'source_date': 1})

    def test_append_against_current_main_skips_new_duplicates(self):
        published = draft(URL + '?utm_source=rss', 'already-there')
        new = draft('https://arxiv.org/abs/2611.12345', 'new-item')
        latest = {'schemaVersion': 1, 'entries': [draft()]}
        before = deepcopy(latest)
        updated, ids = append(latest, payload([published, new]), SHA, TODAY)
        self.assertEqual(latest, before)
        self.assertEqual(ids, ['new-item'])
        self.assertEqual(updated['entries'], latest['entries'] + [new])

    def test_verifier_rejects_artifact_with_mismatched_date_or_provenance(self):
        archive = json.loads((ROOT / 'news.json').read_text(encoding='utf-8'))
        candidate = payload([draft()])
        candidate['citations'][URL] = '2026-11-23'
        with self.assertRaisesRegex(ValueError, 'publishing validation'):
            append(archive, candidate, SHA, TODAY)
        with self.assertRaisesRegex(ValueError, 'source version mismatch'):
            append(archive, candidate, 'c' * 40, TODAY)

    def test_editorial_watch_priority_and_expiry(self):
        day = date(2026, 12, 15)
        path = Path(__file__).with_name('editorial_watch.json')
        rows = load_editorial_watch(path, day, canonical)
        jepa = next(row for row in rows if '2132123317746499813' in row['url'])
        ordinary = {'source':'OpenAI','url':'https://openai.com/index/test','date':day.isoformat(),
                    'title':'AI risk report','excerpt':'AI risk report'}
        release = next(row for row in rows if row['source']=='DeepSeek')
        self.assertEqual({row['url'] for row in select('AI risk report', [ordinary, *rows])[:2]},
                         {jepa['url'], release['url']})
        self.assertEqual(canonical(release['url']), release['url'])
        self.assertNotEqual(canonical(release['url'].replace('1214', '1017')), release['url'])
        self.assertNotIn(jepa, load_editorial_watch(path, date(2026, 12, 18), canonical))
        self.assertIsNone(canonical('https://x.com/davidsunok47'))
        self.assertFalse(parse(b'<rss><channel><item><title>AI risk report</title><description>AI risk report</description><pubDate>2026-12-13</pubDate><link>https://x.com/davidsunok47/status/2132123317746499813</link></item></channel></rss>', 'OpenAI', day, canonical))

    def test_social_claim_requires_bilingual_label_at_publish(self):
        candidate = draft('https://x.com/davidsunok47/status/2132123317746499813', 'claim-jepa-fixture')
        candidate['kind'] = 'report'
        old = {'schemaVersion': 1, 'entries': []}
        with self.assertRaisesRegex(ValueError, 'publishing validation'):
            append(old, payload([candidate]), SHA, TODAY)
        candidate['title'] = {'en': 'Claim check: JEPA', 'zh': '声明核查：JEPA'}
        updated, ids = append(old, payload([candidate]), SHA, TODAY)
        self.assertEqual(ids, [candidate['id']])
        self.assertEqual(append(updated, payload([candidate]), SHA, TODAY)[1], [])


if __name__ == '__main__':
    unittest.main()
