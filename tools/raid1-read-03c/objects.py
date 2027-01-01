"""Reapply and build the two autonomous alternatives with 03B's Kbuild flags."""
from pathlib import Path
import sys
import gzip
import json
import io
import contextlib
from variant import HERE, change, sub

def build(source, dest, out):
    series=HERE.parent/'raid1-read-03b/series.py'
    s=series.read_text()
    s=sub(s,"'native','bounded','near','compact','trial','diag'","'compact','guarded','allocator'")
    s=sub(s,"render(raw,name=='diag',name!='native',name=='near')",
          "change(raw,name) if name!='compact' else compact.render(raw)")
    s=sub(s,"if name=='diag' and (obj/'mm/readahead.o').read_bytes()!=target.read_bytes():",
          "if name=='compact' and hashlib.sha256(target.read_bytes()).hexdigest()!='ff8a1f668f35acec11095b1df5894f36cfbbd00782fb969eb074fa0d07fdc9ad':")
    ctx={'__name__':'fixture','change':change}
    exec(compile(s,'READ-03B/series.py','exec'),ctx)
    log=io.StringIO()
    with contextlib.redirect_stdout(log):
        ctx['main'](source,dest)
    out.mkdir(exist_ok=True)
    (out/'objects.json').write_text(log.getvalue())
    for name in ['guarded','allocator']:
        p=dest/(name+'.patch')
        with gzip.GzipFile(filename='',fileobj=(out/(p.name+'.gz')).open('wb'),mode='wb',mtime=0) as f:
            f.write(p.read_bytes())

if __name__=='__main__':
    build(*[Path(t).resolve() for t in sys.argv[1:]])
