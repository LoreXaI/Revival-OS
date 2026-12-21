# SPDX-License-Identifier: GPL-3.0-or-later
"""Check published structural and accounting claims without rebuilding Linux."""
import json
from pathlib import Path
from observations import reduce_lines
from objects import require

def main():
    directory=Path(__file__).parent
    def load(name):
        return json.loads((directory/name).read_text())
    build=load('build.json')
    guest=load('guest-link.json')
    variant=build['variants']['F25+01B']
    link=build['additional_link']
    require(not build['booted'] and link['enabled_in_build'],'scope')
    require(link['unchanged_members']+2==build['input_members']==941,'input count')
    require(link['exports']==build['exports']==6301 and build['checked_modules']==49,'exports')
    for name,obj in link['observer_objects'].items():
        require(guest['objects']['objects'][name]['source_sha256']==obj['source_sha256'],'sources')
    require(variant['zImage_B']+64+build['dtb_B']==variant['wrapper_B'],'wrapper')
    require(variant['wrapper_B']+variant['prefix_free_B']==7*256*1024,'prefix')
    require(variant['wrapper_B']+variant['slot_free_B']==2*1024**2,'slot')
    require(link['image']['Image_B']+link['image']['bss_span_B']==variant['resident_B'],'occupancy')
    require(link['image']['rejected_mutations']==4 and len(variant['bad_inputs_rejected'])==8,'faults')
    require(len(variant['parameters_0600'])==7 and not guest['objects']['missing'],'symbols')
    for mode in ('H3','T0'):
        ref=build['variants'][mode+'+01B']
        for field in ('zImage_B','resident_B'):
            require(variant[field]-ref[field]==link['delta_B'][mode][field],field)
    require(load('layout.json')['bytes']['t0_sample_size']==184,'layout')
    for name in ('sizes','constant'):
        report=load(name+'.json')
        report.pop('input_sha256')
        data=report['observations']
        require(reduce_lines(data)==report,'replay')
        require(all(row['pgfree_matches_guest_vmalloc'] for row in report['capacities']),'pgfree')
        delta=report['idle_minus_initial']
        require(delta['free_plus_pcp_kib']==-delta['allocation_net_kib'],'global balance')
        if name=='constant':
            require([r['net_pages'] for r in report['capacities']]==[7,7,8,0,0,0],'trend')
        for bad in (data[:-1], data[1:], [data[1],data[0]]+data[2:],
                    data[:-2]+['F25_OK 0 0',data[-1]],data[:-1]+['F25_EXIT 1']):
            try:
                reduce_lines(bad)
            except ValueError:
                continue
            raise ValueError('accepted altered transcript')
    print('PASS build, provenance, guest 4 sizes and 1+5 cycles, 10 negative replays')

if __name__=='__main__':
    main()
