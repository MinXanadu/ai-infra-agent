"""publication_freshness: pure date/entry drift check between output weeklies, README index and case as_of.

Business dates come only from filenames (YYYY-MM-DD-weekly.md/.html) and report['cases'][i]['as_of'];
file mtimes are never business dates. Since 2026-10 the full weekly deliverable is a self-contained
*.html main medium: on the same date the .html deliverable wins over a legacy same-day .md; older
*.md weeklies alone remain fully recognized. This is drift detection only, not semantic validation.
"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_research_cycle import case
import research_tick
from research_tick import publication_freshness


def report_of(dates):
    return {'cases': [{'case_id': 'CASE-' + str(i), 'as_of': d} for i, d in enumerate(dates)]}


def seed_weekly(root, names, readme_links=None):
    out = root / 'output'
    out.mkdir(exist_ok=True)
    for name in names:
        (out / name).write_text('weekly body', encoding='utf-8')
    if readme_links is not None:
        (out / 'README.md').write_text('最近周报：[' + readme_links + '](' + readme_links + ')', encoding='utf-8')
    return out


def test_no_weekly_gives_null_latest_and_null_index_flag(tmp_path):
    seed_weekly(tmp_path, [], readme_links='no-weekly-yet.md')
    fresh = publication_freshness(tmp_path, report_of(['2026-09-10']))
    assert fresh['latest_weekly'] is None
    assert fresh['index_mentions_latest'] is None
    assert fresh['cases_newer_than_latest_weekly'] == []


def test_latest_weekly_selected_by_filename_not_mtime(tmp_path):
    out = seed_weekly(tmp_path, ['2026-09-07-weekly.md', '2026-09-14-weekly.md'],
                      readme_links='2026-09-14-weekly.md')
    (out / '2026-09-20-chain-analysis.md').write_text('non weekly must not win', encoding='utf-8')
    os.utime(out / '2026-09-14-weekly.md', (0, 0))
    os.utime(out / '2026-09-07-weekly.md', (1_900_000_000, 1_900_000_000))
    fresh = publication_freshness(tmp_path, report_of([]))
    assert fresh['latest_weekly'] == str(out / '2026-09-14-weekly.md')
    assert fresh['index_mentions_latest'] is True


def test_index_stale_when_readme_links_only_older_weekly(tmp_path):
    seed_weekly(tmp_path, ['2026-09-07-weekly.md', '2026-09-14-weekly.md'],
                readme_links='2026-09-07-weekly.md')
    fresh = publication_freshness(tmp_path, report_of([]))
    assert fresh['latest_weekly'].endswith('2026-09-14-weekly.md')
    assert fresh['index_mentions_latest'] is False


def test_index_false_when_readme_missing_but_weekly_exists(tmp_path):
    seed_weekly(tmp_path, ['2026-09-14-weekly.md'], readme_links=None)
    fresh = publication_freshness(tmp_path, report_of([]))
    assert fresh['index_mentions_latest'] is False


def test_cases_newer_than_latest_weekly_uses_as_of_only(tmp_path):
    seed_weekly(tmp_path, ['2026-09-07-weekly.md'], readme_links='2026-09-07-weekly.md')
    rep = report_of(['2026-09-10', '2026-09-07', '2026-09-06', '2026-09-14'])
    fresh = publication_freshness(tmp_path, rep)
    assert fresh['cases_newer_than_latest_weekly'] == ['CASE-0', 'CASE-3']


def test_compact_tick_carries_freshness_within_injection_limit(tmp_path, capsys, monkeypatch):
    from research_cycle import register_case
    register_case(case(tmp_path), tmp_path)  # fixture as_of=2026-09-07
    seed_weekly(tmp_path, ['2026-09-06-weekly.md'], readme_links='2026-09-06-weekly.md')
    monkeypatch.setattr(sys, 'argv', ['research_tick', '--root', str(tmp_path), '--compact'])
    research_tick.main()
    text = capsys.readouterr().out
    data = json.loads(text)
    assert len(text) <= 3400
    assert data['detail_required'] is True
    assert data['publication_freshness']['latest_weekly'].endswith('2026-09-06-weekly.md')
    assert data['publication_freshness']['index_mentions_latest'] is True
    assert data['publication_freshness']['cases_newer_than_latest_weekly'] == ['TEST-DELIVERY']


def test_compact_instruction_flags_outdated_index_and_denies_semantics(tmp_path, capsys, monkeypatch):
    from research_cycle import register_case
    register_case(case(tmp_path), tmp_path)
    seed_weekly(tmp_path, ['2026-09-06-weekly.md', '2026-09-07-weekly.md'],
                readme_links='2026-09-06-weekly.md')
    monkeypatch.setattr(sys, 'argv', ['research_tick', '--root', str(tmp_path), '--compact'])
    research_tick.main()
    text = capsys.readouterr().out
    data = json.loads(text)
    assert len(text) <= 3400
    assert data['publication_freshness']['index_mentions_latest'] is False
    assert 'README' in data['instruction']
    assert '2026-09-07-weekly.md' in data['instruction']
    assert '语义' in data['instruction']


def test_full_tick_reports_same_freshness_block(tmp_path, capsys, monkeypatch):
    from research_cycle import register_case
    register_case(case(tmp_path), tmp_path)
    seed_weekly(tmp_path, ['2026-09-06-weekly.md'], readme_links='2026-09-06-weekly.md')
    monkeypatch.setattr(sys, 'argv', ['research_tick', '--root', str(tmp_path)])
    research_tick.main()
    data = json.loads(capsys.readouterr().out)
    assert data['status'] == 'analyzed'
    assert data['publication_freshness']['cases_newer_than_latest_weekly'] == ['TEST-DELIVERY']


@pytest.mark.parametrize('names,links', [
    (['2026-09-06-weekly.md'], None),
    ([], '2026-09-06-weekly.md'),
])
def test_tolerates_partial_output_dir_without_raising(tmp_path, names, links):
    seed_weekly(tmp_path, names, readme_links=links)
    fresh = publication_freshness(tmp_path, report_of(['2026-09-07']))
    assert set(fresh) == {'latest_weekly', 'index_mentions_latest', 'cases_newer_than_latest_weekly'}


def test_html_weekly_wins_on_same_date(tmp_path):
    seed_weekly(tmp_path, ['2026-09-14-weekly.md'], readme_links='2026-09-14-weekly.md')
    (tmp_path / 'output' / '2026-09-21-weekly.html').write_text('<html>main</html>', encoding='utf-8')
    fresh = publication_freshness(tmp_path, report_of([]))
    assert fresh['latest_weekly'].endswith('2026-09-21-weekly.html')
    assert fresh['index_mentions_latest'] is False


def test_html_wins_over_same_date_md_not_over_newer_md(tmp_path):
    out = seed_weekly(tmp_path, ['2026-10-05-weekly.md', '2026-10-05-weekly.html'],
                      readme_links='2026-10-05-weekly.html')
    (out / '2026-10-12-weekly.md').write_text('legacy md later date', encoding='utf-8')
    fresh = publication_freshness(tmp_path, report_of([]))
    assert fresh['latest_weekly'].endswith('2026-10-12-weekly.md')
    assert fresh['index_mentions_latest'] is False


def test_index_mention_requires_html_link_when_html_deliverable_exists(tmp_path):
    seed_weekly(tmp_path, ['2026-10-05-weekly.md', '2026-10-05-weekly.html'],
                readme_links='2026-10-05-weekly.html')
    fresh = publication_freshness(tmp_path, report_of([]))
    assert fresh['latest_weekly'].endswith('2026-10-05-weekly.html')
    assert fresh['index_mentions_latest'] is True


def test_html_only_and_legacy_md_cases_newer_rule_unchanged(tmp_path):
    seed_weekly(tmp_path, ['2026-10-05-weekly.html'], readme_links='2026-10-05-weekly.html')
    rep = report_of(['2026-10-04', '2026-10-05', '2026-10-06'])
    fresh = publication_freshness(tmp_path, rep)
    assert fresh['latest_weekly'].endswith('2026-10-05-weekly.html')
    assert fresh['index_mentions_latest'] is True
    assert fresh['cases_newer_than_latest_weekly'] == ['CASE-2']
