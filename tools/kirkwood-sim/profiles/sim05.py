"""Small fixed contrasts. All events are exogenous, even for an overloaded CPU."""
from dataclasses import dataclass
from random import Random

from profiles.workloads import arrivals, shifted, SEEDS, HORIZON


@dataclass(frozen=True)
class Case:
    workload: str
    seed: int
    profile: str
    events: tuple
    horizon: int = HORIZON
    engine: str = "timed"
    phase_ns: int = 0
    mask_pct: int = 50
    mmio: int = 0
    tail: int = 0
    probe: int = 0
    cpu_first: bool = False
    rx_usec: int = 250
    storage: str = "none"
    app: str = "none"
    split: str = "train"


def phase_case(phase, seed, cost, **options):
    events = tuple(sorted((t + (phase-80000 if k=="tx" else 0), k, n)
                          for t,k,n in arrivals("spaced","light",seed)))
    return Case("phase",seed,cost,events,phase_ns=phase,storage="dual",app="smb",**options)


def traffic(kind, seed):
    rng = Random(seed)
    events = []
    # Synthetic packet demand. Capped NFS uses 4 KiB every 488281 ns.
    if kind=="light":
        for i in range(8):
            t=i*500000 + rng.randrange(5000)
            events.extend([(t,"tx",4),(t+38000,"rx",2),(t+40000,"app",128)])
    elif kind=="rx":
        for i in range(15):
            t=i*280000 + rng.randrange(5000)
            events.extend([(t,"rx",64),(t+16000,"tx",2)])
            if i%4==0:
                events.append((t+1000,"app",192))
    elif kind=="hidden":
        # An RX with timer zero reaches the register after the IRQ sampled TX.
        # The blind service interval depends on how long TX remains runnable.
        events=[(0,"tx",257),(6000,"rx",1)]
        for i in range(10):
            events.append((20000+i*23000+rng.randrange(1500),"tx",60))
    elif kind=="admin":
        events=arrivals("spaced","light",seed,"eth")
        events += [(2000,"sata",0),(300000,"smart",0),(900000,"sata",0)]
    else:
        spacing=488281 if kind=="nfs8" else 180000
        for t in range(0,4400000,spacing):
            events.append((t,"app",4096))
        for i in range(24):
            t=180000*i+rng.randrange(3000)
            events.extend([(t,"tx",22),(t+20000,"rx",14),(t,"sata",0)])
            if kind=="check":
                events.extend([(t+40000,"sata",1),(t+80000,"sata",0)])
    return tuple(sorted(events))


def cases(sample=False):
    for seed in SEEDS[:1] if sample else SEEDS:
        for phase in (80000,320000):
            for cost in ("mid","high"):
                for engine in ("atomic","timed"):
                    yield phase_case(phase,seed,cost,engine=engine)
        if sample:
            yield Case("hidden",seed,"mid",traffic("hidden",seed),rx_usec=0)
            continue
        for cost,start in (("mid",292000),("high",386000)):
            # Explore both sides of the last MAIN read with paired 2 us shifts.
            for phase in range(start,start+32000,2000):
                if phase!=320000:
                    yield phase_case(phase,seed,cost)
        for cost,phase in (("mid",306000),("high",400000)):
            for position in (0,100):
                yield phase_case(phase,seed,cost,mask_pct=position)
            for options in (dict(mmio=1500),dict(tail=3000),dict(probe=500),
                            dict(cpu_first=True),dict(mmio=1500,tail=3000,probe=500)):
                yield phase_case(phase,seed,cost,**options)
        for name,storage,app in (("light","none","smb"),("rx","none","intermittent"),
                                 ("hidden","none","none"),("admin","smart","none"),
                                 ("nfs8","single","nfs8"),("free","single","nfs-free"),
                                 ("check","check","nfs-free")):
            # NFS has its own cost assumptions, not the GnuTLS time.
            reserved=app.startswith("nfs")
            which=seed+100 if reserved else seed
            yield Case(name,which,"mid",traffic(name,which),storage=storage,app=app,
                       split="validation" if reserved else "train",
                       rx_usec=0 if name=="hidden" else 250)
        for profile in ("zero","mid","high"):
            yield Case("burst",seed+200,profile,tuple(arrivals("burst","busy",seed+200)),
                       storage="dual",app="smb",split="test")
        yield Case("no-contention",seed,"zero",traffic("light",seed),app="smb")
        yield Case("censored",seed,"mid",traffic("hidden",seed)[:4],horizon=60000,rx_usec=0)
    for offset in ((2000,60000) if sample else range(0,60001,2000)):
        for engine in ("atomic","timed"):
            yield Case("shift",17,"mid",tuple(shifted(offset)),horizon=100000,
                       engine=engine,phase_ns=offset,storage="single",app="smb")
