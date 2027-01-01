# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import sys
from .overlap import doses, ordinary
from ..overload.series import save

if __name__=='__main__':
    prog,stage,dest=sys.argv
    path=Path(dest)
    path.mkdir()
    data=dict(doses(stage))
    print(stage,sum(len(x) for x in data.values()),save(path/'runs.json',data))
    print(save(path/'ordinary.json',ordinary(data)))
