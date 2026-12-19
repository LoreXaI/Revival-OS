"""Non-destructive role map for legacy v1 counters. Port numbering is host-local."""
from dataset.rules import indexed

PCI="pcie_7042"
SOC="soc_kirkwood"


def links(data):
    runs=indexed(data["runs"],"run_id")
    for w in sorted(data["windows"],key=lambda w:(w["run_id"],w["window_id"])):
        rid=w["run_id"]
        physical=runs[rid]["source_kind"]=="physical"
        groups={}
        for section in ("raw_deltas","metrics","denominators","sample_counts"):
            for name in sorted(w[section]):
                if name.startswith(("m0_","m1_")):
                    scope=name[:2]
                elif name.startswith(("md_","check_","member_")):
                    scope="array"
                elif name.startswith(("pcie_7042_port0_","pcie_7042_port1_")):
                    scope=name.split("_")[2]
                elif name.startswith(("pcie_7042_","irq_storage","sata")):
                    scope="host"
                elif name=="soft_storage":
                    scope="system"
                else:
                    continue
                groups.setdefault(scope,[]).append(section+"."+name)
        for scope,fields in sorted(groups.items()):
            port=int(scope[-1]) if scope.startswith("port") else None
            yield dict(run_id=rid,window_id=w["window_id"],controller_id=PCI if scope!="system" else None,
                       port=port,scope=scope,fields=fields,
                       missing_reason=("system-wide" if scope=="system" else
                                       "logical member, mapping unverified" if scope in ("m0","m1") else
                                       "not a per-port observation") if port is None else None,
                       attribution="inventory" if physical else "simulated")


def inventory():
    return dict(pcie_7042=dict(path="PCIe INTx",ports=4,orion=9,bound=True,
                               mapping=None,irq=None,ncq=31,sata_count=0,sata_usec=0,
                               missing_reason="reference profile, no bay or per-window IRQ inference"),
                soc_kirkwood=dict(path="SoC",ports=2,orion=21,bound=False,mapping=None,
                                  irq=None,ncq=None,sata_count=None,sata_usec=None,
                                  missing_reason="unbound in r4 and C2"))
