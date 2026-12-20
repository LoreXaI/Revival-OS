"""Static TS419P+ mux projections. No register or firmware access."""
from itertools import product
import json

# Common lookup-table entry 11 from the archived loader and vendor kernel.
PROFILE = (0x01112222, 0x43303311, 0x33330004)
WATCH = (4, 5, 13, 14, 15, 16, 20, 21, 22, 23)


def field(words, n):
    return (words[n // 8] >> (4 * (n % 8))) & 15


def project(words, explicit):
    """Only watched fields. UART1 and GE1 own their groups after probe."""
    result = {n: field(words, n) for n in WATCH}
    for n in (13, 14, 20, 21, 22, 23):
        result[n] = 3
    if explicit:
        result[15] = result[16] = 4
    return result


def compare():
    same = []
    for a, b in product(range(16), repeat=2):
        words = (PROFILE[0], (PROFILE[1] & 0x0fffffff) | (a << 28),
                 (PROFILE[2] & 0xfffffff0) | b)
        left, right = project(words, False), project(words, True)
        if left == right:
            same.append([a, b])
        if {n for n in WATCH if left[n] != right[n]} - {15, 16}:
            raise ValueError("unrelated field")
    if same != [[4, 4]] or project(PROFILE, False) != project(PROFILE, True):
        raise ValueError("unexpected projection")
    return dict(schema="sata01-static-v1", source_kind="reconstruction",
                fit_allowed=False, profile_words=[f"{v:08x}" for v in PROFILE],
                watched=list(WATCH), vendor_table=[field(PROFILE, n) for n in WATCH],
                observed_at_handoff=None, observed_after_qts=None,
                observed_after_revival=None, mux_equivalence_inputs=same,
                bit_patterns=256, same_pin_ownership=False)


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
