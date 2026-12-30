"""Separate negative control for an unavailable replacement during recovery."""
import sys
from pathlib import Path
from case import create

# A single simulated storage error on a data write during rebuild.
# Do not exhaust any host filesystem or alter the original guest media.
def prepare(dest, bus, profile, trace=None):
    create(dest, profile, bus, "fault")
    p = dest/"retry.py"
    source = p.read_text()
    marker = '    b.write(out/\'options.json\',options)'
    if source.count(marker) != 1:
        raise ValueError("fixture")
    if trace == "trace":
        source = source.replace(marker, """    options['trace'] = ['scsi_disk_check_condition', 'scsi_disk_dma_command_WRITE']
    opts.extend(['-D',str(out/'trace')])
    for event in options['trace']:
        opts.extend(['-trace', 'enable='+event])
""" + marker)
    p.write_text(source.replace(marker,'''    i=next(i for i,s in enumerate(opts) if s.startswith('id=md2,file='))
    member=Path(opts[i].split('file=')[1].split(',')[0])
    b.check(member.is_file() and member.name=='member2' and out in member.parents, 'private spare')
    rule=member.with_name("spare.conf")
    options['spare_rule']='[inject-error]\\nevent = "none"\\nerrno = "122"\\niotype = "write"\\nsector = "34816"\\nonce = "on"\\nimmediately = "off"\\n'
    rule.write_text(options['spare_rule'])
    opts[i]=opts[i].replace('file=',f'file=blkdebug:{rule}:')
'''+marker))


if __name__=="__main__":
    prepare(Path(sys.argv[1]),*sys.argv[2:])
