"""Read-only replay of redacted observations and frozen forecasts."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import sys

from dataset import decode
from diagv3.observations import render
from .reducer import reduce_lot, unpack
from .sizing import forecast, cb128


def main():
    parser = ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    modes.add_parser('verify')
    for name in ('control','reduce'):
        modes.add_parser(name).add_argument('file',type=Path)
    sizes = modes.add_parser('size')
    sizes.add_argument('aa_ticks',type=int)
    sizes.add_argument('--repeats',type=int,default=6)
    sizes.add_argument('--cb128',nargs=2,type=int,metavar=('TESTED','COPIED'))
    arg = parser.parse_args()
    if arg.mode=='verify':
        path = Path(__file__).with_name('forecast.json')
        if render(forecast()) != path.read_bytes():
            raise ValueError('frozen forecast drift')
        print('forecast OK',sha256(path.read_bytes()).hexdigest())
        return
    if arg.mode=='size':
        result = forecast(arg.aa_ticks,arg.repeats)
        if arg.cb128:
            result['cb128_observed_count'] = cb128(*arg.cb128,arg.aa_ticks)
    else:
        raw = arg.file.read_bytes()
        result = unpack(raw) if arg.mode=='control' else reduce_lot(decode(raw))
        result['input_sha256'] = sha256(raw).hexdigest()
    sys.stdout.buffer.write(render(result))


if __name__ == '__main__':
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,IndexError,ArithmeticError) as e:
        raise SystemExit('excluded: '+str(e))
