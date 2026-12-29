from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import launch

def matrix(order):
    rows=[("native",200000,probe,0,launch.shared,4,post)
          for post in (0,4,10,11,12,13,14) for probe in (0,1)]
    return rows if order=="start" else rows[::-1]

if __name__=="__main__":
    launch.matrix=matrix
    pin=(HERE/"idle.sha256").read_text().splitlines()[-1].split()[0]
    launch.run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),"credit",pin,("C4",))
