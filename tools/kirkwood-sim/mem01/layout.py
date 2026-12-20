"""Measure constants with the lab ARM compiler without running ARM code."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

def load(base):
    sys.path.insert(0,str(base))
    spec=importlib.util.spec_from_file_location('reference',base/'verify_arm.py')
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper.compiler_command

if __name__=="__main__":
    base,build=map(Path,sys.argv[1:])
    obj=base/'layout.o'
    cmd=load(base)(build,Path(__file__).with_name('sizes.c').resolve(),obj,enabled=False)
    cmd.insert(-4,'-DCONFIG_PAGE_POOL=1')
    subprocess.run(cmd,cwd=build,check=True)
    symbols=subprocess.check_output([cmd[0].removesuffix("gcc")+"nm","-S",obj],text=True)
    values={parts[-1][6:]:int(parts[1],16)-1 for line in symbols.splitlines()
            if (parts:=line.split())[-1].startswith('mem01_')}
    assert len(values)==13, values
    print(json.dumps(values,sort_keys=True))
