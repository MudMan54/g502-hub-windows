"""Live-effect inputs: audio analysis, screen frame plumbing and the portal handshake (with a fake portal)."""


import numpy as np
import pytest

from g502hub.effects.audio import Analyzer

RATE = 44100


def tone(freq, seconds=1.0, amp=0.3):
    t = np.arange(int(RATE * seconds)) / RATE
    return amp * np.sin(2 * np.pi * freq * t)


# ---------------------------------------------------------------- audio

def test_bass_tone():
    lv = Analyzer(RATE).feed(tone(60))
    assert lv.bass > 0.9 and lv.treble < 0.05 and lv.level > 0.9
    assert lv.centroid < 0.2


def test_mid_and_treble_tones():
    mid = Analyzer(RATE).feed(tone(1000))
    assert mid.mid > 0.9 and mid.bass < 0.05 and mid.treble < 0.05
    treble = Analyzer(RATE).feed(tone(5000))
    assert treble.treble > 0.9 and treble.bass < 0.05 and treble.mid < 0.05
    assert treble.centroid > mid.centroid > 0.3


def test_int16_input_matches_float():
    a = Analyzer(RATE).feed((tone(1000) * 32767).astype(np.int16))
    b = Analyzer(RATE).feed(tone(1000))
    assert a.mid == pytest.approx(b.mid, abs=0.01)


def test_silence_and_hiss_read_zero():
    assert Analyzer(RATE).feed(np.zeros(RATE)).level == 0
    hiss = np.random.default_rng(0).normal(0, 33, RATE).astype(np.int16)  # ~-60 dBFS
    lv = Analyzer(RATE).feed(hiss)
    assert lv.level == 0 and lv.bass == 0 and lv.treble == 0


def test_quiet_music_is_auto_gained():
    lv = Analyzer(RATE).feed(0.03 * (np.sin(2 * np.pi * 80 * np.arange(RATE) / RATE)))
    assert lv.bass > 0.9


def test_not_enough_samples_gives_none():
    assert Analyzer(RATE).feed(np.zeros(500)) is None


def test_kick_train_beats():
    sig = np.random.default_rng(1).normal(0, 0.002, RATE * 4)
    starts = [k * 0.5 for k in range(8)]
    for s in starts:
        i, n = int(s * RATE), int(0.12 * RATE)
        t = np.arange(n) / RATE
        sig[i:i + n] += 0.8 * np.sin(2 * np.pi * 60 * t) * np.exp(-t * 30)
    a = Analyzer(RATE)
    beats = []
    for i in range(0, len(sig), 512):
        lv = a.feed(sig[i:i + 512])
        if lv and lv.beat:
            beats.append(i / RATE)
    # The first kick has no history to compare with; every later one is found once
    assert len(beats) == 7
    for b, s in zip(beats, starts[1:]):
        assert abs(b - s) < 0.05


def test_beat_survives_a_multi_window_feed():
    a = Analyzer(RATE)
    a.feed(np.random.default_rng(2).normal(0, 0.002, RATE))
    t = np.arange(int(0.1 * RATE)) / RATE
    kick = 0.8 * np.sin(2 * np.pi * 60 * t) * np.exp(-t * 30)
    lv = a.feed(np.concatenate([kick, np.zeros(4096)]))  # several windows in one call
    assert lv.beat
