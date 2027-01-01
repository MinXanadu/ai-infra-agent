"""Read-only binary forecast scoring. Evidence truth remains a research adjudication."""
import datetime as dt
import hashlib
import json
import math
from pathlib import Path


def timestamp(value):
    result = dt.datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError('timezone required')
    return result


def first_verifiable_registration(root, predictions):
    """First ledger time with bytes proving this *exact* forecast existed.

    A later transaction snapshots the old predictions file; the current file
    witnesses the final version. No witness means no historical score.
    """
    root = Path(root)
    rel = 'data/jsonl/predictions.jsonl'
    candidates = [root/rel, *(root/'state/snapshots').glob('*/data/jsonl/predictions.jsonl')]
    witnesses = {}
    for path in candidates:
        if path.is_file():
            data = path.read_bytes()
            witnesses[hashlib.sha256(data).hexdigest()] = [json.loads(line) for line in data.splitlines() if line.strip()]
    wanted = {p['prediction_id']: p for p in predictions}
    seen = {}
    for line in (root/'state/publish-log.jsonl').read_text().splitlines():
        row = json.loads(line)
        if row.get('artifact') != rel:
            continue
        digest = row.get('hash', '').removeprefix('sha256:')
        for item in witnesses.get(digest, []):
            key = item.get('prediction_id')
            if key in wanted and item == wanted[key]:
                instant = timestamp(row['ts'])
                if key not in seen or instant < timestamp(seen[key]):
                    seen[key] = row['ts']
    return seen


def review(prediction, outcome, as_of, first_seen_at=None):
    r = {'prediction_id': prediction.get('prediction_id'), 'status':'blocked',
         'brier':None, 'baseline_brier':None, 'reason':None}
    try:
        now = timestamp(as_of)
        registered = timestamp(prediction['registered_at'])
        deadline = timestamp(prediction['deadline'])
        if not registered < deadline or registered > now:
            raise ValueError('registration must precede deadline and evaluation')
        if prediction.get('kind') != 'binary':
            raise ValueError('only binary forecasts supported')
        for k in ('probability','baseline_probability'):
            v = prediction[k]
            if type(v) not in (int,float) or not math.isfinite(v) or not 0 <= v <= 1:
                raise ValueError('invalid probability: ' + k)
        if outcome is None:
            r['status'] = 'pending' if now < deadline else 'awaiting_evidence'
            return r
        if outcome.get('prediction_id') != prediction['prediction_id']:
            raise ValueError('outcome id mismatch')
        resolved = timestamp(outcome['resolved_at'])
        if resolved < deadline or resolved > now:
            raise ValueError('premature or future adjudication')
        if outcome.get('outcome') is None:
            r['status'] = 'awaiting_evidence'
            return r
        if type(outcome['outcome']) is not bool:
            raise ValueError('binary outcome must be boolean')
        ev = outcome.get('evidence')
        if not isinstance(ev, list) or not ev or any(not isinstance(e,str) or not e.strip() for e in ev):
            raise ValueError('evidence references required')
        if first_seen_at is None:
            raise ValueError('no byte-matched publication witness for this forecast')
        first_seen = timestamp(first_seen_at)
        if first_seen < registered or first_seen >= deadline or first_seen > now:
            raise ValueError('forecast not demonstrably published before deadline')
        r.update(status='resolved', brier=(prediction['probability']-outcome['outcome'])**2,
                 baseline_brier=(prediction['baseline_probability']-outcome['outcome'])**2)
    except (KeyError, ValueError, TypeError) as exc:
        r['reason'] = str(exc)
    return r


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--as-of', default=dt.datetime.now(dt.timezone.utc).isoformat())
    args = parser.parse_args()
    try:
        indexed = []
        for name in ('predictions.jsonl', 'prediction-outcomes.jsonl'):
            rows = [json.loads(x) for x in (args.root/'data/jsonl'/name).read_text().splitlines() if x.strip()]
            ids = [r['prediction_id'] for r in rows]
            if len(ids) != len(set(ids)):
                raise ValueError('duplicate prediction_id in ' + name + '; adjudicate revisions explicitly')
            indexed.append(dict(zip(ids, rows)))
        predictions, outcomes = indexed
        if set(outcomes) - set(predictions):
            raise ValueError('orphan outcome')
        first_seen = first_verifiable_registration(args.root, predictions.values()) if outcomes else {}
        results = [review(p, outcomes.get(k), args.as_of, first_seen.get(k)) for k,p in predictions.items()]
        resolved = [r for r in results if r['status'] == 'resolved']
        report = {'as_of':args.as_of,'total':len(results),'resolved_count':len(resolved),
                  'mean_brier':sum(r['brier'] for r in resolved)/len(resolved) if resolved else None,
                  'mean_baseline_brier':sum(r['baseline_brier'] for r in resolved)/len(resolved) if resolved else None,
                  'results':results, 'scope':'arithmetic and date guards; not independent evidence verification'}
        print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
        return int(any(r['status']=='blocked' for r in results))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'status':'blocked','error':str(exc)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
