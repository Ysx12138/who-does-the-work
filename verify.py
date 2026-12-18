"""Replay categorical actions, never call a model or import a private trace."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
from bench.spec import schedule, encode, STATES
from bench.engine import Episode, TOPICS, LABEL
from bench.metrics import score

ROOT = Path(__file__).resolve().parent


def table(name):
    with (ROOT / 'data' / (name + '.csv')).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def total(rows, field):
    return sum(int(r[field]) for r in rows)


def historical():
    rows = table('pilot')
    main = [r for r in rows if r['batch'] == 'pilot']
    repeat = [r for r in rows if r['batch'] == 'confirmation']
    assert len(main) == 30 and total(main,'turns') == 159
    assert total(main,'objective') == 27 and total(main,'unavailable') == 3
    assert total(main,'original') == 25 and total(main,'rejudged') == 29
    assert {r['id'] for r in main if r['original'] != r['rejudged']} == {'x13','x14','x27','x28'}
    assert len(repeat) == 3 and all(r['questions'] == r['objective'] == '1' for r in repeat)
    rows = table('models')
    assert len({(r['题号'],r['模型']) for r in rows}) == len(rows) == 70
    assert set(Counter(r['题号'] for r in rows).values()) == {5}
    assert Counter(r['题号'] for r in rows if r['判定'] != '通过') == {'T09':2,'T24':2}
    rows = table('micro')
    assert len(rows) == total(rows,'passed') == 12
    assert [r['tag'] for r in rows if r['excess'] == '1'] == ['selectedB']
    assert not total([r for r in rows if r['experiment'] == 'order'],'plugin_events')
    rows = table('multistep')
    assert [len(rows), total(rows,'calls'), total(rows,'tokens')] == [16,97,51398]
    embed = [r for r in rows if r['batch'] == 'flash03']
    assert [total(embed,k) for k in ['title','service','passed']] == [3,2,1]
    rows = table('prompts')
    assert len(rows) == 80 and total(rows,'Token') == 64303
    grid = {(r['任务'],r['长度'],r['提醒'],r['组别'],r['复核臂']): r for r in rows}
    assert len(grid) == 80
    for length, hint, n in [('短','无',3),('短','有',4),('长','无',2),('长','有',3)]:
        drafts = [r for k,r in grid.items() if k[1:] == (length,hint,'draft','')]
        assert len(drafts) == 4 and total(drafts,'最终可用') == n
    for arm in 'AB':
        natural = [r for k,r in grid.items() if k[3:] == ('natural',arm)]
        seed = [r for k,r in grid.items() if k[3:] == ('seed',arm)]
        assert len(seed) == len(natural) == total(natural,'最终可用') == total(seed,'最终可用') == 16
        assert total(natural,'有效输出') == (14 if arm == 'A' else 16)
    print('Historical tables: 25/30 → 29/30, 66/70, 12/12, 97 multi-step calls, 12/16 drafts.')


def decode(row):
    op, field = row['action'],row['category']
    assert row['finish'] in ('stop','length')
    if row['finish'] == 'length':
        assert op == 'invalid'
    if op == 'invalid':
        assert field == ''
        return ''
    if op == 'ask':
        assert field in TOPICS
        # Only the topic affects the simulated user's decision, never question wording.
        return encode(dict(op=op, topic=field, question=TOPICS[field]))
    if op == 'finish':
        assert field in LABEL
        return encode(dict(op=op, status=field))
    assert op in ('open','apply') and not field
    return encode(dict(op=op))


def replay(directory, trace, export):
    actions = defaultdict(list)
    for r in table('actions'):
        assert r['origin'] in ('B','provider') and 0 < int(r['tokens']) < 100000
        actions[r['case'], r['arm']].append(r)
    paths = table('paths')
    reference = {(r['case'],r['arm']):r for r in paths}
    plan = list(schedule())
    assert set(reference) == set(actions) == {(c.id,a) for _,c,a in plan}
    assert len(reference) == len(paths) == len(plan) == 108
    scored, branches = {}, []
    for _, case, arm in plan:
        key = case.id, arm
        records = actions[key]
        env = Episode(case, arm, directory / (case.id + '-' + arm))
        prefix = True
        for i, step in enumerate(records):
            assert not env.ended and int(step['step']) == i + 1, key
            if step['origin'] == 'B':
                assert arm == 'C' and prefix
                assert step == dict(actions[case.id, 'B'][i], origin='B', arm='C')
            else:
                if arm == 'C' and prefix:
                    assert any(e['kind']=='gate' and e['effect']=='return' for e in env.events)
                    branches.append(case.id)
                prefix = False
            env.advance(decode(step))
        result = env.result()
        row = dict(score(case,result), steps=len(records),tokens=total(records,'tokens'),
                   new_tokens=total([x for x in records if x['origin']=='provider'],'tokens'),
                   length_stops=sum(x['finish']=='length' for x in records))
        for k,value in reference[key].items():
            if k not in ('case','arm'):
                assert row[k] == int(value), (key,k,row[k],value)
        scored[key] = row
        if export:
            (env.app.target.parent / 'events.json').write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        if case.id == trace:
            print(case.id,arm,'final SHA-256',result['terminal']['sha'])
            for e in result['events']:
                print(' ',e['step'],e['kind'],e.get('by',''),e.get('effect',''),e.get('status',''))
    pairs = table('pairs')
    assert len({(r['case'],r['comparison']) for r in pairs}) == len(pairs) == 72
    for pair in pairs:
        assert pair['comparison'] in ('A→B','B→C')
        a,b = (scored[pair['case'],arm] for arm in pair['comparison'].split('→'))
        assert [a['first_clean'],b['first_clean']] == [int(pair[k]) for k in ('left','right')]
        for k,name in [('first_clean','first'),('avoidable','avoidable'),('tokens','tokens')]:
            assert b[k]-a[k] == int(pair['delta_'+name])
    paid = [x for rr in actions.values() for x in rr if x['origin']=='provider']
    shared = sum(map(len, actions.values())) - len(paid)
    assert (len(paid),total(paid,'tokens'),shared) == (317,218701,136)
    assert len(branches) == 5 and all(tag.endswith('-race') for tag in branches)
    for name,states in [('daily',['ready','stale']),('race',['race']),('manual',['allow','deny']),('offline',['offline'])]:
        by_arm = [[r for (case,arm),r in scored.items() if arm == a and case.split('-')[1] in states] for a in 'ABC']
        print(name, 'A/B/C', [total(group,'first_clean') for group in by_arm], 'out of',len(by_arm[0]))
    print('PASS  108 paths, 72 comparisons, 317 provider steps, 136 reused steps, 218701 tokens.')


def main():
    if not __debug__:
        raise SystemExit('Do not disable assertions.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace',choices=sorted({case.id for _,case,_ in schedule()}))
    parser.add_argument('--export',type=Path,help='New directory for regenerated fixtures and events')
    args = parser.parse_args()
    historical()
    subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','tests'],check=True,cwd=ROOT)
    if args.export:
        d = args.export.resolve()
        d.mkdir(parents=True,exist_ok=False)
        replay(d,args.trace,True)
    else:
        with TemporaryDirectory() as tmp:
            replay(Path(tmp),args.trace,False)


if __name__ == '__main__':
    main()
