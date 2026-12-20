"""Report call sites, not cycles. Check H to R1 as an independent edit."""
from pathlib import Path
import difflib,re,subprocess,sys,json,hashlib
from tempfile import TemporaryDirectory

def calls(tool,obj,targets):
    out=subprocess.check_output([tool+"objdump","-dr",obj],text=True)
    found={}
    for part in re.split(r"(?m)^[0-9a-f]+ <",out):
        func=part.split(">:",1)[0]
        if func.split(".")[0] not in targets:
            continue
        found[func]=re.findall(r"R_ARM_(?:CALL|JUMP24|PC24)\s+(\S+)",part)
    return dict(sha256=hashlib.sha256(obj.read_bytes()).hexdigest(),sites=found)

def inspect(objects,cross,build,patch):
    tool=cross.read_text().strip()
    result={"skbuff":calls(tool,build/"net/core/skbuff.o",
                        {"__netdev_alloc_skb","napi_alloc_skb","__build_skb","napi_skb_cache_get"})}
    for v in ("R0","H","R1"):
        obj=objects/f"lcd-{v}-0-off-0.o"
        result[v]=calls(tool,obj,{"rxq_refill","mem01_get_skb","mv643xx_eth_poll","mv643xx_eth_open"})
    def get(v):
        return (objects/f"lcd-{v}-0-off-0.c").read_text()
    d="drivers/net/ethernet/marvell/mv643xx_eth.c"
    layer="".join(difflib.unified_diff(get("H").splitlines(True),get("R1").splitlines(True),"a/"+d,"b/"+d))
    assert layer.count("@@ -")==1
    with TemporaryDirectory() as work:
        source=Path(work)/d
        source.parent.mkdir(parents=True)
        source.write_text(get("H"))
        for opts,expected in [([],"R1"),(["-R"],"H")]:
            subprocess.run(["patch","--batch","--fuzz=0","-s","-p1"]+opts,cwd=work,input=layer,text=True,check=True)
            assert source.read_text()==get(expected)
    patch.write_text(layer)
    return result

if __name__=="__main__":
    print(json.dumps(inspect(*map(Path,sys.argv[1:])),indent=2,sort_keys=True))
