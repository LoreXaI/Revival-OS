"""Insert lab code into private copies only. Never edit linked base files."""
import argparse
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).parent
PINS = {
    'tcp_input.c': 'e916c1fe7dd1f1938ba582b80edce434ff50e4c6f07c969a80738b810fa29e80',
    'tcp_output.c': '56ad53cbb1b75e39cf6ea350a907277ccb66a12ac2a96a96753a61a403e69ed1',
}


def once(code, old, new):
    if code.count(old) != 1:
        raise ValueError(old)
    return code.replace(old, new)


def transform(name, data, mode):
    if sha256(data).hexdigest() != PINS[name]:
        raise ValueError('Linux 6.12.119 required: '+name)
    code = data.decode()
    if mode == 'ref':
        return code
    ci = mode != 'c2'
    pre = f'#define TC_ALLOW_C1 {int(ci)}\n#define TC_ALLOW_C2 {int(mode != "c1")}\n'
    if name == 'tcp_input.c':
        pre += '#define TC_INPUT\n'
    pre += (HERE/'credit.inc').read_text() + '\n'
    if name == 'tcp_input.c':
        pos = code.rindex('\n/*', 0, code.index('static void tcp_init_buffer_space('))
        code = code[:pos]+'\n'+pre+code[pos:]
        if ci:
            before = '\ttp->rcvq_space.time = tp->tcp_mstamp;\n\ttp->rcvq_space.seq = tp->copied_seq;'
            code = once(code, before, before+'\n\tif (revival_tc_match(sk))\n\t\tWRITE_ONCE(*revival_tc_key(sk), 0);')
        code = once(code, '\ttrace_tcp_rcv_space_adjust(sk);', '\tTC_COUNT(0);\n\ttrace_tcp_rcv_space_adjust(sk);')
        code = once(code, '\tcopied -= inq;', '\tcopied -= inq;\n\tTC_COUNT(1);'+
                    ('\n\trevival_tc_adjust(sk);' if ci else ''))
        before = '\tif (copied <= tp->rcvq_space.space)\n\t\tgoto new_measure;'
        code = once(code, before, before+'\n\tTC_COUNT(2);')
        before = '\t\tif (rcvbuf > sk->sk_rcvbuf) {'
        code = once(code, before, before+'\n\t\t\tTC_COUNT(3);')
    else:
        pos = code.rindex('\n/*', 0, code.index('u32 __tcp_select_window('))
        code = code[:pos]+'\n'+pre+code[pos:]
        before = 'int full_space, window;'
        code = once(code, before, before+'\n\n\tTC_COUNT(5);')
        code = once(code, '\treturn window;\n\nshrink_window_allowed:',
                    '\treturn revival_tc_window(sk, window);\n\nshrink_window_allowed:')
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('mode', choices=['ref','dual','c1','c2'])
    args = parser.parse_args()
    base = args.root/'net/ipv4'
    if not base.resolve().is_relative_to(args.root.resolve()):
        raise ValueError('materialize net/ipv4 in the private tree first')
    outputs = {base/n: transform(n, (base/n).read_bytes(), args.mode) for n in PINS}
    for path, code in outputs.items():
        tmp = path.with_suffix('.credit')
        with tmp.open('x') as out:
            out.write(code)
        tmp.replace(path)


if __name__ == '__main__':
    main()
