import json
import re
import threading
from urllib.request import Request, urlopen

import pytest

from veritas_mas.demo_cases import CASES
from veritas_mas.ingest import bundle
from veritas_mas.orchestrator import EventBus, analyze
from veritas_mas.reporter import export
from veritas_mas.server import Workspace


@pytest.mark.parametrize('key', list(CASES))
def test_english_commentary_preserves_source_evidence(key):
    bus = EventBus('en')
    report = analyze(bundle(CASES[key]), bus=bus).to_dict()
    assert report['audit_metrics']['report_language'] == 'en'
    assert 'not legal advice' in report['disclaimer']
    assert not re.search(r'[\u3400-\u9fff]', report['overall_assessment']['executive_summary'])
    for claim in report['timeline_claims']:
        original = next(row for row in CASES[key]['target_segments'] if row['ref'] in claim['source_refs'])
        assert claim['claim_text'] == original['text']
        assert not re.search(r'[\u3400-\u9fff]', claim['note'])
        for quote in claim['verbatim_quotes']:
            doc = next(d for d in CASES[key]['documents'] if d['doc_id'] == quote['doc_id'])
            assert quote['quote'] == doc['content']
    for event in bus.events:
        if event['event_type'] == 'tool_result' and event['payload']['tool'] == 'read_document':
            doc = next(d for d in CASES[key]['documents'] if d['doc_id'] == event['payload']['args']['doc_id'])
            assert event['payload']['result']['content'] == doc['content']
    for fmt in ('md', 'html', 'json'):
        out = export(report, fmt, bus.events)
        assert 'not legal advice' in out
        assert '不构成法律意见' not in out
    assert '<html lang="en">' in export(report, 'html')
    assert 'Evidence review report' in export(report, 'md')


def test_english_workspace_assets_and_http_run():
    with Workspace(0) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{srv.server_port}'
        try:
            assert b'id="language"' in urlopen(base + '/?lang=en').read()
            assert b'translateStaticUI' in urlopen(base + '/i18n.js').read()
            health = json.load(urlopen(base + '/api/health'))
            assert 'not legal advice' in health['disclaimer_en']
            req = Request(base + '/api/runs', data=json.dumps(dict(case_bundle=CASES['F02'], ui_language='en')).encode(),
                          headers={'Content-Type': 'application/json'})
            rid = json.load(urlopen(req))['run_id']
            urlopen(base + f'/api/runs/{rid}/events').read()
            report = json.load(urlopen(base + f'/api/runs/{rid}/result'))['report']
            assert report['audit_metrics']['report_language'] == 'en'
            assert 'not legal advice' in report['disclaimer']
        finally:
            srv.shutdown()
            thread.join(2)


def test_unsupported_ui_language_is_rejected():
    with pytest.raises(ValueError):
        EventBus('unsupported')
