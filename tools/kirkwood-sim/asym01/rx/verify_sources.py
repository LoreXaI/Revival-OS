"""Optional local recheck against existing build inputs. Never writes a file."""
from pathlib import Path
import argparse
import hashlib
import json

from rx import HERE, need


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('eth06', type=Path, help='ETH-06 laboratory archive')
    parser.add_argument('skbuff', type=Path, help='Linux 6.12.119 net/core/skbuff.c')
    args = parser.parse_args()
    base = args.eth06 / 'a/napi96'
    pins = json.loads((HERE/'results.json').read_text())['profile']['source_pins']
    inputs = [base/'a/driver.c', base/'a/obj/.config',
              base/'a/obj/drivers/net/ethernet/marvell/mv643xx_eth.o',
              base/'dtb-a/H3-01B.dtb',args.eth06/'b/inventory/f5-r1-passive/rings.txt',
              args.skbuff]
    pins[args.skbuff.name] = '3c9d9048d66ca045bb58221ecedce096650f7fe73d2a3197dd5dc655b27ebbaa'
    for path in inputs:
        need(hashlib.sha256(path.read_bytes()).hexdigest() == pins[path.name], path.name)
    mac = inputs[0].read_text()
    for expr in ('if (napi_complete_done(napi, work_done))',
                 'netdev_alloc_skb(mp->dev, mp->skb_size)',
                 'set_rx_coal(mp, 250)', 'set_tx_coal(mp, 0)'):
        need(expr in mac, expr)
    dtb = inputs[3].read_bytes()
    need(b'rx-queue-size' not in dtb and b'tx-queue-size' not in dtb,'DT overrides')
    ring = inputs[4].read_text().split('Current hardware settings:')[1].split()
    need(ring[:2] == ['RX:', '128'] and ring[-2:] == ['TX:', '512'],'GE0')
    print('H3/96, GE0 historical and skbuff pins PASS')


if __name__ == '__main__':
    main()
