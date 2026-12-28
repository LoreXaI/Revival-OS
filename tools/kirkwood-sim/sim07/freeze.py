"""One physical protocol and its retrospective control. No admission or live transport."""
import json
from .model import Case, simulate


def forecast():
    predicted = {}
    for cap in [8, 1]:
        model = simulate(Case('smb'+str(cap)), detail=True)
        ts = model['sinks_us']['primary']
        at = {str(m): ts[m//cap-1] for m in (16,24,32,40,48)}
        left, right = at['32']-at['16'], at['48']-at['32']
        predicted[str(cap)] = dict(duration_us=model['duration_us'], milestones_us=at,
                                   delta_us=right-left, intervals_us=[left,right], **{k:v for k,v in model['primary'].items() if k != 'bytes_at_2s'})
    return dict(schema='sim07-freeze-v1', predictions=predicted,
                units='us and MiB/s; sink intervals include begin to first and final short request',
                physical='New session only. H3 NAPI conditional, 96/P4, GE0 RAM Direct120 49 MiB QD1 8/1/1/8; no fit.',
                historical_plan_sha256='0d1356cdd51233099a03e8ebaa657c2512d1cef468211ef2bd99c65553a6f2c3',
                historical='92 same geometry. Previously seen outcomes, dependent intervals. No independent validation.',
                rules=dict(max_relative_duration_error=.15, max_relative_interval_error=.15,
                           equal_volume_delta_error_us=100000,
                           pauses_ge500ms={'1':[0,0], '8':[4,6]}, min_rate_ratio_1_over_8=.90),
                scoring='All per window and both 16 MiB intervals. Absolute error over observed. '
                'Delta = interval [32,48] minus [16,32], 100 ms ~ one delivery at 1 MiB. '
                '15% = decision sensitivity, not confidence. Pair A1/B1, B2/A2. '
                'Only paired pause bands plus rate floor qualify a directional prediction. '
                'Quantitative also requires all time and delta bounds. One boot is one cluster. '
                'No extrapolation to ordinary services, SD1 or firmware.')


if __name__ == '__main__':
    print(json.dumps(forecast(), sort_keys=True, indent=2))
