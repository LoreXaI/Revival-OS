# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic controls, not calibration or an emulation of a decoder."""
from . import EDGES, MIB, NS, measure

GIB = 1024*MIB
STEP = NS//8
CHUNK = MIB//4


def transfer(length, pause_at=None):
    """12 MiB/s nominal. Cut chunks at a chosen byte to locate a known pause."""
    rows = []
    pos = now = 0
    while pos < length:
        end = min(length, pos+MIB)
        if pause_at is not None and pos < pause_at < end:
            end = pause_at
        done = now + (end-pos)*NS//(12*MIB) + (5*NS if pos == pause_at else 0)
        rows.append((now, done, end))
        pos, now = end, done
    return measure(rows, length)


def playback(starve=False, decoder=False):
    """One delivery tick buys one tick of play for both tracks.

    The tracks start with different reserves. Late video is dropped on a
    presentation fault. No catch-up is assumed after a delivery interruption.
    """
    deliveries = []
    audio, video = 48, 16
    sound_missing = picture_missing = pending = 0
    count = 0
    for tick in range(240):
        if not (starve and 80 <= tick < 120):
            count += CHUNK
            deliveries.append((pending, (tick+1)*STEP, count))
            pending = (tick+1)*STEP
            audio += 1
            video += 1
        if not audio:
            sound_missing += 1
        if not video or (decoder and 96 <= tick < 120):
            picture_missing += 1
        audio, video = max(0, audio-1), max(0, video-1)
    return dict(audio_gap_ns=sound_missing*STEP, video_gap_ns=picture_missing*STEP,
                delivery=measure(deliveries, count, phase=[10*NS, 15*NS],
                                 reference_Bps=2*MIB))


def controls():
    return dict(origin='synthetic', fit_allowed=False,
                lengths={str(n): transfer(n) for n in (4_000_000_000, 4*GIB, 8*GIB)},
                pauses=[transfer(8*GIB, x) for x in (*EDGES, 3*GIB)],
                playback=dict(alone=playback(), delivery_gap=playback(starve=True),
                              presentation_gap=playback(decoder=True)))
