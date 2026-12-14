"""Read-only FT award/attempt inventory; never infer possession ownership."""
import re
from collections import Counter

FOUL_CODES = {20, 21, 22, 23, 24, 25, 93, 94}
FT_CODES = {7, 8}


def ft_sequences(rows):
    """Group by period/clock in feed order, retaining player and event identity."""
    groups = {}
    for index, row in enumerate(rows):
        code = int(row['ActionCD1'])
        if code not in FOUL_CODES | FT_CODES | {15, 16, 86, 87}:
            continue
        key = (row.get('Period'), row.get('RestTime'))
        entry = {k: row.get(k) for k in ('No', 'ActionCD1', 'HomeAway', 'PlayerID1', 'PlayText', 'Score')}
        entry['source_index'] = index
        groups.setdefault(key, []).append(entry)
    result = []
    for (period, clock), events in groups.items():
        awards, attempts = Counter(), Counter()
        unknown = []
        for event in events:
            code = int(event['ActionCD1'])
            side = str(event['HomeAway'])
            if code in FOUL_CODES:
                m = re.search(r'フリースローオンファウル([0-3])', str(event['PlayText']))
                if not m or side not in ('1', '2'):
                    unknown.append(event['No'])
                elif int(m.group(1)):
                    awards['2' if side == '1' else '1'] += int(m.group(1))
            elif code in FT_CODES:
                attempts[side] += 1
        if not awards and not attempts and not unknown:
            continue
        if awards == attempts and not unknown and not any(int(e['ActionCD1']) in (20, 21, 93, 94) for e in events):
            continue
        result.append({'period': period, 'clock': clock, 'awards': dict(awards),
                       'attempts': dict(attempts), 'unknown_fouls': unknown,
                       'events': events, 'publishable': False})
    return result


if __name__ == '__main__':
    import argparse
    import json
    from tts_probe import fetch_v2
    parser = argparse.ArgumentParser()
    parser.add_argument('game_id')
    args = parser.parse_args()
    raw = fetch_v2(args.game_id)
    if str(raw['Game']['ScheduleKey']) != args.game_id:
        raise ValueError('Wrong game')
    print(json.dumps(ft_sequences(raw['PlayByPlays']), ensure_ascii=False))
