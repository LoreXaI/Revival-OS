"""Descriptive timing audit of the published R-ML-02 extracts. No guest."""
from collections import Counter
import json
from pathlib import Path
import sys
from statistics import median

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import evaluate
import timeline
from evaluate import check,sha

FILES = ("samples","gate","trace","mixed_samples")
MS = 1_000_000


def rows_for(boots,panels):
    reduced = iter(evaluate.reduce(boots,panels))
    for b in boots:
        for record in b["points"]:
            if record[0]=="POINT":
                row = next(reduced)
                samples = []
            if record[0]=="LAT":
                samples.extend(zip(map(int,record[2::2]),map(int,record[3::2]),strict=True))
            if record[0]=="STATES" and samples:
                t = [d for _,d in samples]
                i = t.index(max(t))
                check(i==row["worst"],"maximum index")
                stamp = samples[i][0]
                prev = stamp-sum(samples[i-1]) if i else None
                check(prev is None or prev>=0,"clock")
                before = t[max(i-8,0):i]
                after = t[i+1:i+9]
                yield dict(panel=row["panel"],job=row["job"],tag=row["tag"],order=row["order"],
                           profile=row["label"],number=i+1,start_ms=stamp/MS,maximum_ms=t[i]/MS,
                           prior_gap_ms=None if prev is None else prev/MS,
                           before8_median_ms=median(before)/MS if len(before)==8 else None,
                           after8_median_ms=median(after)/MS if len(after)==8 else None,
                           second_ms=sorted(t)[-2]/MS,first8=i<8,last8=i>=len(t)-8,
                           over5=sum(x>5*MS for x in t),ties=t.count(t[i])), samples
    check(next(reduced,None) is None,"extra phase")


def broad(data):
    allrows = list(rows_for(data["samples"],evaluate.PANELS))
    allrows.extend(rows_for(data["gate"],("gate",)))
    bursts = []
    summaries = []
    for panel,job in sorted({(r["panel"],r["job"]) for r,_ in allrows}):
        rows = [(r,t) for r,t in allrows if (r["panel"],r["job"])==(panel,job)]
        stats = [r for r,t in rows]
        peaks = [r for r in stats if r["maximum_ms"]>=10]
        summaries.append(dict(panel=panel,job=job,n=len(rows),
            first=sum(r["number"]==1 for r in stats),
            first2=sum(r["number"]<=2 for r in stats),
            last8=sum(r["last8"] for r in stats),
            at_least_10ms=len(peaks),
            start200_250=sum(200<=r["start_ms"]<250 for r in stats),
            start1000_1400=sum(1000<=r["start_ms"]<1400 for r in stats),
            starts_by_100ms=dict(sorted(Counter(int(r["start_ms"]//100) for r in stats).items())),
            all_over5_by_100ms=dict(sorted(Counter(at//(100*MS) for r,v in rows for at,dt in v
                                                   if dt>5*MS).items())),
            exposure_by_100ms=dict(sorted(Counter(at//(100*MS) for r,v in rows for at,dt in v).items()))))
        if job!="spread":
            continue
        for n in range(8):
            values = [dt for r,v in rows for _,dt in v[8*n:8*n+8]]
            bursts.append(dict(burst=n+1,nominal_ms=n*375,n=len(values),
                median_ms=median(values)/MS,maximum_ms=max(values)/MS,
                over5=sum(v>5*MS for v in values),
                maxima=sum((r["number"]-1)//8==n for r in stats)))
    return dict(rows=[r for r,_ in allrows],summary=summaries,bursts=bursts)


def instrumented(sessions):
    out = []
    for cell in timeline.analyse(sessions):
        e = cell["worst_events"]
        def first(kind):
            return next(t for t,k,v in e if k==kind)
        bio,endio,wake = map(first,(14,15,11))
        running = next(t for t,k,v in e if k==13 and t>=wake)
        final = round(cell["phase"]["maximum"]*MS)
        check(0<=bio<=endio<=wake<=running<=final,"chronology")
        # A descheduled runnable reader is neither executing nor waiting on bio.
        displaced = sum(b-a for (a,k,v),(b,j,_) in zip(e,e[1:])
                        if k==12 and not v and j==13 and b<=bio)
        stages = [bio,endio-bio,wake-endio,running-wake,final-running]
        out.append(dict(tag=cell["tag"],profile=cell["profile"],
                        number=cell["phase"]["worst"]+1,total_ms=final/MS,
                        before_submit_ms=stages[0]/MS,preempted_within_before_ms=displaced/MS,
                        submit_to_first_endio_ms=stages[1]/MS,
                        endio_to_wake_ms=stages[2]/MS,wake_to_run_ms=stages[3]/MS,
                        run_to_verified_ms=stages[4]/MS,issued=cell["issue_count"],
                        closed=cell["done_count"],actions=[w["give"] for w in cell["intersect"]],
                        states=[w["mask"] for w in cell["intersect"]]))
    return out


def mixed(boots):
    sys.path.insert(0,str(HERE.parent/"mixed"))
    import report
    check([b["name"] for b in boots[:4]]==report.panel.BOOTS,"mixed order")
    rows = []
    for b in boots[:4]:
        points = [s for s in b["records"] if s.startswith("JOB ")]
        reduced = report.mixed(b)
        check(len(points)==2*len(reduced),"mixed jobs")
        for r in reduced:
            kind = int(r["case"].split("-")[0])
            jobs = []
            for actor in range(2):
                who,n,end,*t = map(int,points.pop(0).split()[1:])
                check(who==actor and len(t)==n==64,"actor")
                i = t.index(max(t))
                # All unmeasured intervals are nonnegative, end is the last completion.
                lower = sum(t[:i+1]) if i!=63 else end
                upper = end-sum(t[i+1:])
                check(lower<=upper,"bounds")
                jobs.append(dict(number=i+1,maximum_ms=t[i]/MS,
                                 earliest_done_ms=lower/MS,latest_done_ms=upper/MS))
                if actor==0:
                    reader_upper = upper
                else:
                    final_start = end-t[-1]
            rows.append(dict(helper=r["helper"],order=r["order"],case=r["case"],profile=r["profile"],
                jobs=jobs,margin_before_final_ms=(final_start-reader_upper)/MS if kind in (6,7) else None))
    counts = []
    for k in (1,2,3,5,6,7):
        group = [r for r in rows if r["case"].startswith(str(k)+"-")]
        margins = [r["margin_before_final_ms"] for r in group if k in (6,7) and r["margin_before_final_ms"]>0]
        counts.append(dict(kind=k,n=len(group),
            readers_over_or_equal10=sum(r["jobs"][0]["maximum_ms"]>=10 for r in group),
            reader_first=sum(r["jobs"][0]["number"]==1 for r in group),
            writer_peak_in_sync_operation=sum(r["jobs"][1]["number"]%(8 if k in (3,5) else 64)==0
                                              for r in group) if k>=3 else None,
            reader_peak_definitely_before_final=len(margins) if k in (6,7) else None,
            minimum_positive_margin_ms=min(margins,default=None)))
    return dict(rows=rows,summary=counts)


def audit(d):
    files = {f:d/(f+".json") for f in FILES}
    data = {k:json.loads(p.read_bytes()) for k,p in files.items()}
    return dict(sha256={p.name:sha(p) for p in files.values()},panels=broad(data),
                trace=instrumented(data["trace"]),mixed=mixed(data["mixed_samples"]))


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),sort_keys=True,indent=2))
