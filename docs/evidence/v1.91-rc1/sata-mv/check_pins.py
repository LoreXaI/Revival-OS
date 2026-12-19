"""Report TS-419 DTB pin overlap, without writing the tree or accessing a device."""
import argparse
from pathlib import Path
import subprocess


def inspect(dtb):
    bus = '/ocp@f1000000/'
    ctl = bus + 'pin-controller@10000/'
    ge = bus + 'ethernet-controller@76000'
    sata = bus + 'sata@80000'

    def get(node, prop, kind='s'):
        return subprocess.check_output(
            ['fdtget', '-t', kind, str(dtb), node, prop], text=True).split()

    def pins(device, functions):
        if get(device, 'status') not in (['okay'], ['ok']):
            raise ValueError(f'{device} not enabled')
        refs = set(get(device, 'pinctrl-0', 'x'))
        groups = [ctl + 'pmx-' + f for f in functions]
        if refs != {get(g, 'phandle', 'x')[0] for g in groups}:
            raise ValueError(f'unexpected pin groups on {device}')
        result = set()
        for g, f in zip(groups, functions):
            if get(g, 'marvell,function') != [f]:
                raise ValueError(f'unexpected function on {g}')
            result.update(get(g, 'marvell,pins'))
        return result

    overlap = pins(ge, ['ge1']) & pins(sata, ['sata0', 'sata1'])
    print(dtb.name, 'GE1 / SATA:', ', '.join(sorted(overlap)) or 'none')
    if overlap != {'mpp20', 'mpp21', 'mpp22', 'mpp23'}:
        raise ValueError('different from the observed r4 reference')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dtbs', type=Path, nargs='+')
    for dtb in parser.parse_args().dtbs:
        inspect(dtb)
