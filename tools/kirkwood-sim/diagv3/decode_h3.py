"""Private subprocess importing only the pinned HR and OPT reducers."""
import json
from pathlib import Path
import sys


def main():
    sys.path[:0] = [str(Path(__file__).parent), 'tools/opt-03', 'tools/hr-softirq-01']
    import idle_cpu
    import loaded
    import lcd_replay
    import physical
    from timing import check, observe

    def read(name):
        return json.loads(Path(name).read_bytes(), object_pairs_hook=idle_cpu.unique)

    captures = read('hr')
    groups = physical.replay(captures)
    turns = captures['turns']
    lcd = read('lcd')
    extra = lcd_replay.replay(lcd, Path('hr').read_bytes())
    for tag, data in extra['series'].items():
        name = 'lcd-'+tag
        turns[name] = lcd['runs'][tag]['transfer']
        groups[name] = data
    load = read('load')
    reviewed = {tag: loaded.replay(turn) for tag, turn in load.items()}
    check(json.loads(json.dumps(reviewed)) == read('review'), 'OPT03 replay')
    for tag in reviewed:
        name = 'supervise-'+tag
        turns[name] = load[tag]
        groups[name] = reviewed[tag]
    results = {}
    for name, turn in turns.items():
        for i, d in enumerate(turn['doses']):
            s = groups[name]['doses'][i]
            r = s['rx'] if 'rx' in s else s['stats']
            q = r.get('all', r)
            obs = observe(d) if d['profile'] == 'obs' else None
            if obs:
                check(obs['steady']['over2ms'] == q['tails'][2]['n'] and
                      obs['steady']['slow_ns'] == q['tails'][2]['cumulative_ns'], 'gap scope')
            results[f'{name}/{i}'] = dict(
                excluded=not turn['complete'], profile=d['profile'], mode=d['rx']['mode'],
                mib=r['mib'], control=d['control'], counts=s['counts'], sender=s['sender'],
                discard=s['mac']['rx_discard'], overlap=s.get('match'), family=s.get('scheduled'),
                elapsed_ns=r['elapsed_ns'], steady_MiB_s=r['steady_MiB_s'],
                delivered_MiB_s=r['delivered_MiB_s'], process_ms_MiB=r['process_ms_MiB'],
                frame_ms_MiB=r['frame_ms_MiB'], excess_ns=q['tails'][2]['excess_ns'],
                over2ms=q['tails'][2]['n'], p99_ns=q['p99_ns'], observed=obs)
    print(json.dumps(dict(receive=results, idle=idle_cpu.replay(read('idle'))), allow_nan=False))


if __name__ == '__main__':
    main()
