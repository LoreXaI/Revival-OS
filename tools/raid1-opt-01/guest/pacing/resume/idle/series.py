from trial import HERE,launch
from pathlib import Path
import sys

def matrix(order):
    rows=[("native",200000,probe,0,launch.shared,4,post)
          for post in (0,4,12,15,16,17) for probe in (0,1)]
    return rows if order=="start" else rows[::-1]

def run(name,design):
    launch.matrix=design
    pin=(HERE/"adapt.sha256").read_text().splitlines()[-1].split()[0]
    launch.run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),name,pin,("C4",))

if __name__=="__main__":
    run("adaptive",matrix)
