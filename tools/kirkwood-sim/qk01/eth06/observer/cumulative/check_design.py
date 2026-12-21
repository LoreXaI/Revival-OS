"""Cross-check against a colocated copy of the pre-existing design module."""
import json
from random import Random

if __package__:
    from .. import worker_design as ref
    from .decision import decide
else:
    import worker_design as ref
    from decision import decide


def compare():
    rng = Random(20261222)
    result = {}
    for n in (6, 8):
        count = 0
        for z in ref.orders(n):
            # worker_design uses second minus first and +1 for BA.
            labels = ["BA" if sign == 1 else "AB" for sign in z]
            for dose in (1, 5, 10, 20):
                for sample in range(10):
                    width = (0, 1, 9, 15, 20)[sample//2]
                    gains = [rng.randint(-width,width) + (sample%2)*4*dose for _ in z]
                    stock = [197*dose]*n
                    direct = [a-b for a,b in zip(stock,gains)]
                    row = decide(labels, stock, direct, dose, 39400)
                    y = tuple(sign * diff for sign,diff in zip(z,gains))
                    p = ref.exact(y,z)
                    bound = ref.critical(y,z)
                    assert (row["exact"]["numerator"], row["exact"]["denominator"]) == p
                    assert row["exact"]["reject_zero_5pct"] == (p[0]*20 <= p[1])
                    assert row["lower95"]["ms_per_get"] == bound * 10 / (24*dose)
                    assert row["utility"]["lower95_above"] == (bound*10000 > 39400*24*dose)
                    assert row["utility"]["mean_above"] == (sum(gains)*10000 > 39400*n*dose)
                    count += 1
        result[n] = count
    return result


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True))
