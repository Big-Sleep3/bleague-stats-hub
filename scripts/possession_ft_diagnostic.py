"""Read-only FT award/attempt inventory; never infer possession ownership."""
import re
from collections import Counter

FOUL_CODES = {20, 21, 22, 23, 24, 25, 93, 94}
FT_CODES = {7, 8}


def ft_sequences(rows):
    """Group by period/clock in feed order, retaining player and event identity."""
    groups = {}
    for index, row in enumerate(rows):
        key = (row.get('Period'), row.get('RestTime'))
        entry = {k: row.get(k) for k in ('No', 'ActionCD1', 'ActionCD2', 'ActionCD3', 'HomeAway', 'PlayerID1', 'PlayText', 'Score')}
        entry['source_index'] = index
        groups.setdefault(key, []).append(entry)
    result = []
    for (period, clock), events in groups.items():
        awards, attempts = Counter(), Counter()
        unknown = []
        unclassified = []
        for event in events:
            code = int(event['ActionCD1'])
            side = str(event['HomeAway'])
            m = re.search(r'フリースローオンファウル([0-3])', str(event['PlayText']))
            if m and code not in FOUL_CODES:
                unclassified.append({'no': event['No'], 'code': code, 'award_text': m.group(0)})
            if code in FOUL_CODES:
                if not m or side not in ('1', '2'):
                    unknown.append(event['No'])
                elif int(m.group(1)):
                    awards['2' if side == '1' else '1'] += int(m.group(1))
            elif code in FT_CODES:
                attempts[side] += 1
        if not awards and not attempts and not unknown and not unclassified:
            continue
        if awards == attempts and not unknown and not unclassified and not any(int(e['ActionCD1']) in (20, 21, 93, 94) for e in events):
            continue
        result.append({'period': period, 'clock': clock, 'awards': dict(awards),
                       'attempts': dict(attempts), 'unknown_fouls': unknown,
                       'unclassified_awards': unclassified,
                       'events': events,
                       'adjacent_rows': [dict(r, source_index=i) for i, r in enumerate(rows)
                                         if max(0, events[0]['source_index']-3) <= i <= events[-1]['source_index']+3],
                       'publishable': False})
    return result


def self_test():
    def row(code, side, player, desc='', no=0):
        return dict(ActionCD1=code, HomeAway=side, PlayerID1=player,
                    PlayText=desc, Period=2, RestTime='0:23', No=no)
    ordinary = [row(22, 2, 'f', 'フリースローオンファウル2', 1),
                row(15, 1, 's', no=2), row(7, 1, 's', no=3),
                row(8, 1, 's', no=4)]
    assert ft_sequences(ordinary) == []
    # Synthetic unknown code: do not presume its meaning or change award count.
    disputed = ordinary[:2] + [row(999, 2, None, 'フリースローオンファウル1', 5),
                               row(7, 1, 't', no=6)] + ordinary[2:]
    result = ft_sequences(disputed)[0]
    assert result['awards'] == {'1': 2} and result['attempts'] == {'1': 3}
    assert result['unclassified_awards'][0]['code'] == 999
    assert [e['source_index'] for e in result['events']] == list(range(6))
    assert result['events'][3]['PlayerID1'] == 't'
    assert len(result['adjacent_rows']) == 6 and not result['publishable']
    print('FT diagnostic self-test passed')


if __name__ == '__main__':
    import argparse
    import json
    from tts_probe import fetch_v2
    parser = argparse.ArgumentParser()
    parser.add_argument('game_id', nargs='?')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    if args.self_test:
        self_test()
        if not args.game_id:
            raise SystemExit(0)
    if not args.game_id:
        parser.error('game_id is required unless --self-test is set')
    raw = fetch_v2(args.game_id)
    if str(raw['Game']['ScheduleKey']) != args.game_id:
        raise ValueError('Wrong game')
    print(json.dumps(ft_sequences(raw['PlayByPlays']), ensure_ascii=False))
