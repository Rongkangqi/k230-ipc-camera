import io

import pytest
from PIL import Image

from edge.rules import Policy, armed, validate
from gateway.camera import analyze, picture


@pytest.mark.parametrize(
    "bad",
    [
        {"zone": [0, 0, 1, 1.2]},
        {"mode": "disabled"},
        {"mask": [0.1, 0, 1, 0.1]},
        {"hd": True, "mask": [0, 0, 1, 1]},
        {"threshold": float("nan")},
        {"privacy": "false"},
        {"new": 123},
        {"start": 0, "end": 0},
        {"name": " "},
        {"linger": True},
    ],
)
def test_validation(bad):
    with pytest.raises(ValueError):
        validate(bad)


def test_schedule():
    cfg = validate({"mode": "schedule", "start": 1320, "end": 420, "offset": 480})
    assert armed(cfg, 0)
    assert not armed(cfg, 13 * 3600 + 59 * 60)
    assert armed(cfg, 14 * 3600)
    assert armed(cfg, 22 * 3600 + 59 * 60)
    assert not armed(cfg, 23 * 3600)
    assert not armed(cfg | {"privacy": True}, 14 * 3600)
    assert armed(cfg | {"start": 600, "end": 900}, 4 * 3600)
    assert not armed(validate({}), 0)


def detection(label="person", score=0.9):
    return [{"label": label, "score": score, "box": [240, 40, 100, 270]}]


def test_hold_during_recording_and_cooldown():
    p = Policy()
    cfg = validate({"linger": 5})
    result = [p.evaluate(i / 10, cfg, detection(), busy=6 < i < 57) for i in range(90)]
    assert result[6] == "person" and result[57] == "linger"
    assert len([v for v in result if v]) == 2


def test_stale_low_score_and_region():
    p = Policy()
    assert p.evaluate(0, validate({}), detection()) is None
    assert p.evaluate(2, validate({}), detection()) is None
    for i in range(5):
        assert not p.evaluate(3 + i, validate({"zone": [0, 0, 0.1, 0.1]}), detection())
        assert not p.evaluate(3 + i, validate({}), detection(score=0.3))


@pytest.mark.parametrize(
    ("label", "motion", "dark", "expected"),
    [
        ("cat", False, False, "pet"),
        ("dog", False, False, "pet"),
        ("", True, False, "motion"),
        ("", False, True, "cover"),
    ],
)
def test_signals(label, motion, dark, expected):
    policy = Policy()
    results = [
        policy.evaluate(t * 0.2, validate({}), detection(label) if label else [], motion, dark)
        for t in range(36)
    ]
    assert [r for r in results if r] == [expected]


def test_mask_before_detection():
    cfg = validate({"mask": [0, 0, 0.5, 1], "zone": [0, 0, 0.44, 1]})
    white = picture(Image.new("RGB", (640, 360), "white"))
    black = picture(Image.new("RGB", (640, 360), "black"))
    frame, roi, _, _ = analyze(white, cfg, None)
    im = Image.open(io.BytesIO(frame))
    assert im.getpixel((10, 10))[0] < 5 and im.getpixel((610, 20))[0] > 250
    assert not analyze(black, cfg, roi)[2]
