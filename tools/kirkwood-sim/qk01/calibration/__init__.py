"""Additive QK calibration protocol. No training and no writes to the simulator."""
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

SIM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SIM))
from k6.common import canonical, decode, digest, require

VERSION = "qk-cal-v1"
DOMAIN = {"board", "hardware", "firmware", "kernel", "drivers", "configuration"}
CELL = {"subsystem", "workload", "metric", "unit", "boundary", "clock"}
SPLITS = {"development", "validation", "history", "reserve"}


def ref(value):
    return digest(canonical(value))


def fields(obj, keys):
    require(type(obj) is dict and obj.keys() == set(keys), "contract fields")


def token(value):
    require(type(value) is str and re.fullmatch(r"[a-zA-Z0-9._+/-]{1,128}", value), "identifier")
    return value


def sha(value):
    require(re.fullmatch("[a-f0-9]{64}", token(value)), "expected SHA-256")
    return value


def quantity(value):
    require(type(value) is int and 0 <= value < 2**63, "nonnegative integer in declared unit")
    return value


def domain(values):
    fields(values, DOMAIN)
    require(values["board"] == "TS-419P+", "board")
    for key in DOMAIN - {"board"}:
        sha(values[key])
    return ref(values)


def inventory(root):
    """Reuse K5/K6 validators. Index only, with no row export or outcome access for fitting."""
    from dataset.k5 import validate
    from k6.migrate import checked
    full = root / "full5"
    data = validate(full)
    checked(full)
    records = {"1.1": dict(dataset_id=data["dataset_id"], sources=data["source_counts"])}
    for directory, fixture in (("migration", "migration.json"), ("provider", "provider/manifest.json")):
        dest = root / directory
        content = (dest / "manifest.json").read_bytes()
        require(content == (SIM / "k6/examples" / fixture).read_bytes(), "K6 archive drift")
        manifest = decode(content)
        if directory == "migration":
            require(manifest["usage"] == "historical_only", "archive policy")
            files = manifest["tables"]
        else:
            require(manifest["fit_allowed"] is False, "provider policy")
            files = {"windows.jsonl": manifest["windows"]}
            require(digest((dest/"production.json").read_bytes()) == manifest["production_sha256"],
                    "producer digest")
        for filename, meta in files.items():
            raw = (dest / filename).read_bytes()
            require(digest(raw) == meta["sha256"] and raw.count(b"\n") == meta["rows"], "legacy digest")
        records[manifest["schema"]] = dict(sha256=digest(content), files=len(files),
                                           counts=manifest.get("status", manifest.get("counts")))
    return dict(schema=VERSION, origin="K5/K6", sources=records, fit_allowed=False,
                comparable=False, reason="frozen historical sources, no paired QK forecast")


def groups(batch):
    result = {}
    seen = set()
    for item in batch["cases"]:
        fields(item, CELL | {"id"})
        for value in item.values():
            token(value)
        ident = item["id"]
        require(ident not in seen, "case repeated")
        seen.add(ident)
        result[ident] = tuple(item[k] for k in sorted(CELL))
    require(result, "empty campaign")
    return result


def summarize(batch, observed, forecast):
    """Signed errors are forecast minus measurement. Never pool units or scopes."""
    classes = groups(batch)
    rows = defaultdict(list)
    for ident, key in classes.items():
        rows[key].append(ident)
    scores = []
    for key, ids in sorted(rows.items()):
        valid = [i for i in ids if observed[i] is not None]
        item = dict(cell=dict(zip(sorted(CELL), key)), total=len(ids), scored=len(valid))
        for model in ("simple", "current", "proposed"):
            errors = [forecast[i][model] - observed[i] for i in valid]
            item[model] = dict(sum_abs=sum(map(abs, errors)), sum_signed=sum(errors),
                               mae=sum(map(abs, errors))/len(valid) if valid else None,
                               max_abs=max(map(abs, errors), default=None))
        # A perturbation is a diagnostic on development only. No causal inference.
        if batch["split"] == "development":
            changes = Counter()
            support = Counter()
            for i in valid:
                baseline = abs(forecast[i]["current"] - observed[i])
                for name, estimate in forecast[i]["perturbed"].items():
                    changes[name] += baseline - abs(estimate - observed[i])
                    support[name] += 1
            item["candidates"] = [dict(coefficient=k, reduction_in_abs_error=v, n=support[k])
                                  for k,v in changes.most_common() if v > 0]
        scores.append(item)
    return scores


class Registry:
    """One TS-419P+ domain per lineage, one journal across domains."""
    def __init__(self, source):
        require(source in ("physical","synthetic"), "source_kind")
        self.source = source
        self.profiles, self.active = {}, {}
        self.batches, self.parents, self.outcomes = {}, {}, {}
        self.sources, self.spent = set(), set()
        self.forecasts, self.approved, self.seals = {}, set(), {}
        self.catalog = set()
        self.known_sessions = {}

    def apply(self, event):
        fields(event, ("schema","source_kind","op","data"))
        require(event["schema"] == VERSION and event["source_kind"] == self.source, "protocol or source")
        handlers = dict(profile=self.profile, register=self.register, observe=self.observe,
                        forecast=self.forecast, freeze=self.freeze,
                        restore=self.restore, index=self.index)
        require(event["op"] in handlers, "operation")
        return handlers[event["op"]](event["data"])

    def index(self, data):
        fields(data, ("contract","manifest","reason"))
        token(data["contract"])
        sha(data["manifest"])
        token(data["reason"])
        require(data["manifest"] not in self.sources, "previously eligible evidence")
        self.catalog.add(data["manifest"])
        return dict(archived=data["manifest"], fit_allowed=False, comparable=False)

    def profile(self, data):
        fields(data, ("domain","version","parent","coefficients","model_sha256","trained_on","step"))
        key = domain(data["domain"])
        token(data["version"])
        sha(data["model_sha256"])
        co = data["coefficients"]
        require(type(co) is dict and co, "empty profile")
        for name, val in co.items():
            token(name)
            quantity(val)
        fit = data["trained_on"]
        require(type(fit) is list and len(fit) == len(set(fit)), "fit provenance")
        require(data["parent"] == self.active.get(key), "not based on active profile")
        require(not any(p["domain"] == data["domain"] and p["version"] == data["version"]
                        for p in self.profiles.values()), "version reused")
        if data["parent"] is None:
            require(not fit and data["step"] is None, "reference profile only")
        else:
            parent = self.profiles[data["parent"]]
            require(co.keys() == parent["coefficients"].keys() and co != parent["coefficients"]
                    and data["model_sha256"] == parent["model_sha256"], "changed model or no coefficient change")
            require(fit and 0 < quantity(data["step"]) < 10000, "minimum improvement in basis points")
            for batch in fit:
                b = self.batches[batch]
                require(b["split"] == "development" and domain(b["domain"]) == key
                        and batch in self.outcomes, "ineligible development input")
        ident = ref(data)
        self.profiles[ident] = data
        self.known_sessions[ident] = {self.batches[i]["parent_session"] for i in self.outcomes}
        if data["parent"] is None:
            self.active[key] = ident
            self.approved.add(ident)
        return dict(profile=ident, active=self.active[key])

    def register(self, b):
        fields(b, ("id","domain","parent_session","split","fit_allowed","cases","plan_sha256"))
        key = domain(b["domain"])
        require(key in self.active, "create a reference first")
        require(not any(domain(self.profiles[p]["domain"]) == key and r not in self.spent
                        for p, r in self.seals.items()), "pending independent assessment")
        tag, parent = token(b["id"]), token(b["parent_session"])
        sha(b["plan_sha256"])
        require(type(b["cases"]) is list and groups(b), "case manifest")
        require(tag not in self.batches and b["split"] in SPLITS, "batch or split")
        require(b["fit_allowed"] is (b["split"] == "development"), "split policy")
        require(parent not in self.parents or self.parents[parent] == (key,b["split"]), "session crossing")
        require(all(other["plan_sha256"] != b["plan_sha256"] for other in self.batches.values()),
                "reused parent plan or alias")
        # A reserve session is admitted as a single sealed batch, never in slices.
        if b["split"] == "reserve":
            require(parent not in self.parents, "reserve session reused")
        self.parents[parent] = (key,b["split"])
        self.batches[tag] = b
        return dict(batch=tag, split=b["split"])

    def forecast(self, f):
        fields(f, ("batch","profile","predictions","plan_sha256","domain","baseline_sha256"))
        b = self.batches[f["batch"]]
        profile = self.profiles[f["profile"]]
        require(b["domain"] == f["domain"] == profile["domain"]
                and b["plan_sha256"] == f["plan_sha256"], "forecast context")
        sha(f["baseline_sha256"])
        key = (b["id"], f["profile"])
        require(key not in self.forecasts and f["profile"] not in self.seals, "forecast already frozen")
        require(b["split"] in ("history","development") or b["id"] not in self.outcomes
                or b["parent_session"] in self.known_sessions[f["profile"]], "post hoc forecast")
        require(b["id"] not in self.spent, "spent reserve")
        fields(f["predictions"], groups(b))
        for row in f["predictions"].values():
            fields(row, ("simple","current","proposed","perturbed"))
            for k in ("simple","current","proposed"):
                quantity(row[k])
            require(type(row["perturbed"]) is dict and row["perturbed"].keys() <= profile["coefficients"].keys(),
                    "unknown perturbation")
            require(not row["perturbed"] or b["split"] == "development", "no sensitivity on evaluation")
            for val in row["perturbed"].values():
                quantity(val)
        self.forecasts[key] = f
        return self.score(*key) if b["id"] in self.outcomes else dict(frozen=ref(f))

    def evidence(self, data):
        fields(data, ("batch","domain","manifest","plan_sha256","measurements","missing"))
        b = self.batches[data["batch"]]
        require(data["domain"] == b["domain"] and data["plan_sha256"] == b["plan_sha256"], "evidence context")
        pin = sha(data["manifest"])
        require(pin not in self.sources | self.catalog, "repeated or excluded source")
        fields(data["measurements"], groups(b))
        missing = []
        for i,v in data["measurements"].items():
            if v is None:
                missing.append(i)
            else:
                quantity(v)
        fields(data["missing"], missing)
        for why in data["missing"].values():
            token(why)
        return b

    def observe(self, data):
        b = self.evidence(data)
        tag = b["id"]
        require(tag not in self.outcomes and b["split"] != "reserve", "repeated or sealed evidence")
        self.outcomes[tag] = data
        self.sources.add(data["manifest"])
        return dict(batch=tag, scores={p:self.score(i,p) for i,p in self.forecasts if i == tag})

    def score(self, tag, profile):
        return summarize(self.batches[tag], self.outcomes[tag]["measurements"],
                         self.forecasts[tag,profile]["predictions"])

    @staticmethod
    def passed(rows, bp):
        for row in rows:
            if row["scored"] != row["total"]:
                return False
            p = row["proposed"]["sum_abs"]
            c = row["current"]["sum_abs"]
            if not bp:  # no regression on any historical stratum
                if p > c:
                    return False
            else:
                best = min(c, row["simple"]["sum_abs"])
                if p >= best or p * 10000 > best * (10000-bp):
                    return False
        return bool(rows)

    def freeze(self, data):
        fields(data, ("profile","reserve"))
        ident = data["profile"]
        p = self.profiles[ident]
        key = domain(p["domain"])
        require(ident not in self.seals and self.active[key] == p["parent"], "invalid promotion base")
        reserve = data["reserve"]
        b = self.batches[reserve]
        require(b["domain"] == p["domain"] and b["split"] == "reserve" and reserve not in self.spent,
                "reserve not available")
        rf = self.forecasts[reserve,ident]
        scope = set(groups(b).values())
        parents, past = set(), set()
        for tag, batch in self.batches.items():
            if batch["domain"] != p["domain"] or batch["split"] not in ("validation","history"):
                continue
            require((tag,ident) in self.forecasts and tag in self.outcomes, "partial regression suite")
            f = self.forecasts[tag,ident]
            require(f["baseline_sha256"] == rf["baseline_sha256"], "baseline drift")
            rows = self.score(tag,ident)
            if batch["split"] == "history" or batch["parent_session"] in self.known_sessions[ident]:
                require(self.passed(rows,0), "historical regression")
                past.update(groups(batch).values())
            else:
                require(set(groups(batch).values()) == scope, "validation scope")
                require(self.passed(rows,p["step"]), "validation failed")
                parents.add(batch["parent_session"])
        require(scope <= past and len(parents) >= 2, "history or independent validation missing")
        require(not any(domain(self.profiles[other]["domain"]) == key and r not in self.spent
                        for other, r in self.seals.items()), "reserve already assigned")
        self.seals[ident] = reserve
        return dict(locked=ident, reserve=reserve, scope=len(scope))

    def _accept(self, receipt):
        # The independent custodian computes this receipt. Never import reserve labels.
        fields(receipt, ("profile","reserve","manifest","review_sha256","forecast_sha256","pass"))
        ident = receipt["profile"]
        reserve = self.seals[ident]
        p = self.profiles[ident]
        key = domain(p["domain"])
        require(receipt["reserve"] == reserve and reserve not in self.spent
                and self.active[key] == p["parent"], "expired seal")
        require(sha(receipt["forecast_sha256"]) == ref(self.forecasts[reserve,ident]), "different forecast")
        sha(receipt["review_sha256"])
        pin = sha(receipt["manifest"])
        require(pin not in self.catalog | self.sources and type(receipt["pass"]) is bool, "receipt")
        self.spent.add(reserve)
        self.sources.add(pin)
        if receipt["pass"]:
            self.active[key] = ident
            self.approved.add(ident)
        return dict(active=self.active[key], consumed=reserve, passed=receipt["pass"])

    def adjudicate(self, ident, external, review):
        """Independent side only. Return no raw, signed or per-case residuals."""
        obj = self.evidence(external)
        tag = obj["id"]
        require(tag == self.seals[ident] and tag not in self.spent, "wrong or consumed reserve")
        f = self.forecasts[tag,ident]
        results = summarize(obj, external["measurements"], f["predictions"])
        return {"profile":ident, "reserve":tag, "manifest":external["manifest"],
                "review_sha256":sha(review), "forecast_sha256":ref(f),
                "pass":self.passed(results,self.profiles[ident]["step"])}

    def restore(self, data):
        fields(data, ("profile","reason"))
        p = self.profiles[data["profile"]]
        token(data["reason"])
        key = domain(p["domain"])
        require(not any(domain(self.profiles[x]["domain"]) == key and r not in self.spent
                        for x,r in self.seals.items()), "pending independent assessment")
        require(data["profile"] in self.approved, "profile never approved")
        prev = self.active[key]
        require(self.profiles[prev]["parent"] == data["profile"], "rollback must follow accepted lineage")
        self.active[key] = data["profile"]
        return dict(previous=prev, active=data["profile"])
