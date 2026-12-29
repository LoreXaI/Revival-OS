"""Isolated test of one provisional threshold after a contention drain."""
from pathlib import Path
import sys
import launch
from control import once,verified

def inject(tmp):
    path=tmp/"drivers/md/md.c"
    md=verified(path,"910ff9f77675caf286ae2f835a5f820677e4e8dcdde2e41f2912e66629aff4c9")
    key="static unsigned int pass08;"
    md=once(md,key,key+"\nstatic bool restart08;")
    key="live08 = atomic_read(&mddev->recovery_active);"
    md=once(md,key,"""if (init)
		restart08 = false;
	if (restart08 && action == ACTION_CHECK && effective08 == 4)
		effective08 = 2;
	restart08 = false;
	"""+key)
    anchor="static bool md_sync_may_continue("
    md=once(md,anchor,Path(__file__).with_name("poll.c").read_text()+"\n"+anchor)
    key="if (pass08 == 1)"
    md=once(md,key,"""if (pass08 == 4 && mddev->gendisk)
						poll08(mddev, normal_io_events);
					if (pass08 == 3)
						restart08 = true;
					"""+key)
    path.write_text(md)

def matrix(mode):
    rows=[(policy,limit,probe,0,launch.shared,d,post)
          for d,post in ((4,0),(4,3),(2,0),(4,4))
          for policy,limit,probe in (("native",200000,0),("native",200000,1),
                                     ("carry",79872,1))]
    return rows if mode=="start" else rows[::-1]

if __name__=="__main__":
    if sys.argv[1]=="build":
        inject(Path(sys.argv[2]))
    else:
        launch.matrix=matrix
        pin=(Path(__file__).with_name("ramp.sha256")).read_text().splitlines()[-1].split()[0]
        launch.run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),"ramp",pin)
