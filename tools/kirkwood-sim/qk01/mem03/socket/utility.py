"""Count S1 socket calls on eligible READs. No transport, timing or provider selection."""
import hashlib
import json
from pathlib import Path
from statistics import median

MIB = 1 << 20
BATCH = 120 * 1024
GET = [8 * MIB] * 6 + [MIB]
EVIDENCE = Path(__file__).resolve().parents[5] / "wiki/docs/testing/evidence"


def read(path, pin):
    raw = (EVIDENCE / path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError(f"source changed: {path}")
    return json.loads(raw)


def lots(payload):
    """Single successful READ with the expected layout and all other guards satisfied."""
    if type(payload) is not int or not 0 <= payload <= 8 * MIB:
        raise ValueError("one READ payload in bytes")
    size = payload + 80
    if size <= 131072:
        return 0, 0
    # Distinct fixed prefix lengths in the two passes, even near a batch boundary.
    return tuple((size + prefix + BATCH - 1) // BATCH for prefix in (64, 16))


def profile(payloads):
    """One hypothetical sequential session, constant key and no failures."""
    batches = [lots(n) for n in payloads]
    msg = sum(a > 0 for a, _ in batches)
    ops = sum(a + b for a, b in batches)
    parents = 2 * msg
    saved = ops - parents
    # Count socket, bind, set-key and close for each parent. Each child
    # has accept4 and close. Count sendmsg and recv separately.
    return dict(eligible=msg, stock_accept4=ops, message_accept4=parents,
                stock_close=ops + parents, message_close=2 * parents,
                parent_setup_calls=3 * parents, send_and_recv_calls=2 * ops,
                stock_calls=4 * parents + 4 * ops,
                message_calls=6 * parents + 2 * ops,
                saved_pairs=saved, saved_calls=2 * saved,
                session_parents_extra_ceiling_calls=8 * max(msg - 1, 0))


def calculate():
    host = read("mem03-close/v1/host.json",
                "fda1d844e5d30294af61fde2a4f27f3cd1c126e94da5200ce69cc030fdbde3a2")
    app = read("eth06/worker-aa-v1/reduced.json",
               "108880a593ac9cf8804f8c479b36f8e193d4bfc8c6a27f6a61aaabbba68b48ca")
    plan = read("eth06/stock-h3-v1/worker-five.json",
                "2cea046093e59b0f15b6d7bd9383dc7f7468359996d06b4bdf2aa32dc274962f")
    count = profile(GET)
    for name in ("stock", "direct", "socket", "both"):
        arm = host["arms"][name]
        kind = "message" if name in ("socket", "both") else "stock"
        if (arm["host_msg"] != len(GET) or arm["host_accept"] != count[kind + "_accept4"]
                or arm["host_close"] != count[kind + "_close"]
                or arm["host_send"] != arm["host_recv"]
                or 2 * arm["host_send"] != count["send_and_recv_calls"]):
            raise ValueError("host replay mismatch")
    rows = app["samples"]
    if (len(rows) != 12 or app["benchmark_dashboard"] or app["decision"] != "suspended"
            or any(r["frame_payload_B"] != GET or r["elapsed_ns"] <= 0 for r in rows)):
        raise ValueError("incompatible reference")
    rates = [len(GET) * 1e9 / r["elapsed_ns"] for r in rows]
    return dict(source="host counts and physical APP-v2 stock transfer rates",
                historical_system_decision=app["decision"], fit_allowed=False,
                promotion=None, get=count, five_gets_one_session=profile(GET * 5),
                observed_mean_read_rate_per_get_Hz=dict(low=min(rates), median=median(rates),
                                                        high=max(rates)),
                worker_reference_ms=median(r["worker_busy_ns"] for r in rows) / 1e6,
                conditional_net_us_per_saved_pair=[
                    dict(utility_ms_per_get=u / 1000, us_per_pair=u / count["saved_pairs"])
                    for u in plan["utility_scenarios_us_per_get"]],
                examples=[dict(payload_B=n, batches=lots(n), **profile([n]))
                          for n in (4096, 65536, 130992, 130993, 131072, 245617, MIB, 8*MIB)])


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
