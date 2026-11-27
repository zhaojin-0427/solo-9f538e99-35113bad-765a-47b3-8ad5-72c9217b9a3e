"""Tests for the deterministic lighting engine and Flask JSON API.

The headline fixture exercises:
  * auto fades + interruption,
  * takeover from the actual brightness,
  * release crossfade while the auto value is moving,
  * re-takeover halfway through a release,
  * a second release after that takeover.
"""

from __future__ import annotations

import copy

import pytest

from engine import brightness_at, simulate, state_at
from example_data import EXAMPLE_SCENARIO


# ---------------------------------------------------------------------------
# fixtures / helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def example():
    return copy.deepcopy(EXAMPLE_SCENARIO)


def light_result(result, light_id="front-a"):
    for l in result["lights"]:
        if l["id"] == light_id:
            return l
    raise KeyError(light_id)


def B(result, t, light_id="front-a"):
    return brightness_at(light_result(result, light_id), t)


# ---------------------------------------------------------------------------
# basic rules
# ---------------------------------------------------------------------------

def test_empty_scenario_is_ok_and_starts_at_zero():
    res = simulate({"lights": [{"id": "x", "name": "X"}]})
    assert res["ok"] is True
    light = light_result(res, "x")
    assert brightness_at(light, 0) == 0.0
    assert brightness_at(light, 5000) == 0.0
    assert state_at(light, 123) == "auto"


def test_auto_fade_linear():
    res = simulate({"lights": [{
        "id": "x",
        "auto": [{"t": 0, "target": 100, "duration": 1000}],
    }]})
    assert res["ok"]
    assert B(res, 0, "x") == pytest.approx(0.0)
    assert B(res, 250, "x") == pytest.approx(25.0)
    assert B(res, 500, "x") == pytest.approx(50.0)
    assert B(res, 1000, "x") == pytest.approx(100.0)
    # holds after the fade
    assert B(res, 4000, "x") == pytest.approx(100.0)


def test_auto_starts_from_current_value_when_interrupted():
    # First fade 0->100 over 1000ms; at 500ms interrupt with fade to 0/1000ms.
    res = simulate({"lights": [{
        "id": "x",
        "auto": [
            {"t": 0, "target": 100, "duration": 1000},
            {"t": 500, "target": 0, "duration": 1000},
        ],
    }]})
    assert res["ok"]
    assert B(res, 500, "x") == pytest.approx(50.0)
    assert B(res, 1000, "x") == pytest.approx(25.0)   # 50 -> 0 halfway
    assert B(res, 1500, "x") == pytest.approx(0.0)
    assert B(res, 2000, "x") == pytest.approx(0.0)


def test_takeover_fades_from_actual_and_holds():
    res = simulate({"lights": [{
        "id": "x",
        "auto": [{"t": 0, "target": 100, "duration": 1000}],
        "manual": [{"t": 500, "kind": "takeover", "target": 20, "duration": 1000}],
    }]})
    assert res["ok"]
    # actual at takeover = 50
    assert B(res, 500, "x") == pytest.approx(50.0)
    assert state_at(light_result(res, "x"), 500) == "manual_fade"
    assert B(res, 1000, "x") == pytest.approx(35.0)   # 50 -> 20 halfway
    assert B(res, 1500, "x") == pytest.approx(20.0)
    assert state_at(light_result(res, "x"), 1600) == "manual_hold"
    assert B(res, 3000, "x") == pytest.approx(20.0)   # held


def test_auto_keeps_running_during_manual_control():
    res = simulate({"lights": [{
        "id": "x",
        "auto": [
            {"t": 0, "target": 100, "duration": 1000},
            {"t": 1000, "target": 0, "duration": 1000},
        ],
        "manual": [{"t": 500, "kind": "takeover", "target": 40, "duration": 500}],
    }]})
    light = light_result(res, "x")
    # manual reaches 40 at 1000 and holds actual at 40 ...
    assert B(res, 1000, "x") == pytest.approx(40.0)
    assert B(res, 1500, "x") == pytest.approx(40.0)
    # ... while the hidden auto value moved 100 -> 50 at t=1500
    from engine import eval_pieces
    assert eval_pieces(light["auto_pieces"], 1500) == pytest.approx(50.0)


# ---------------------------------------------------------------------------
# headline: release against moving auto + re-takeover
# ---------------------------------------------------------------------------

CHECKPOINTS = [
    (0, 0.0),
    (500, 50.0),
    (1000, 100.0),
    (1500, 60.0),
    (2000, 20.0),
    (2500, 27.5),     # .75*20 + .25*50
    (2750, 21.875),   # .625*20 + .375*25 (auto(2750)=25)
    (3000, 10.0),
    (3250, 27.5),     # 10 -> 80 at 25%
    (3500, 45.0),
    (4000, 80.0),
    (4500, 40.0),
    (5000, 0.0),
    (5500, 30.0),
    (6000, 60.0),
    (7500, 60.0),
]


def test_example_all_checkpoints(example):
    res = simulate(example)
    assert res["ok"], res["errors"]
    for t, expected in CHECKPOINTS:
        assert B(res, t) == pytest.approx(expected, abs=1e-9), (
            f"front-a at t={t}: expected {expected}, got {B(res, t)}"
        )


def test_checkpoint_2750_math(example):
    # Explicitly re-derive the tricky mid-release point.
    res = simulate(example)
    light = light_result(res)
    from engine import eval_pieces
    auto_2750 = eval_pieces(light["auto_pieces"], 2750)
    assert auto_2750 == pytest.approx(25.0)          # 100 -> 0, 75% done
    p = (2750 - 2000) / 2000
    expected = (1 - p) * 20 + p * auto_2750
    assert expected == pytest.approx(21.875)
    assert brightness_at(light, 2750) == pytest.approx(21.875)


def test_release_state_badge_and_completion(example):
    res = simulate(example)
    light = light_result(res)
    assert state_at(light, 2200) == "releasing"
    # takeover at 3000 interrupts release exactly at its 50% point
    assert state_at(light, 3000) == "manual_fade"
    assert brightness_at(light, 3000) == pytest.approx(10.0)
    assert state_at(light, 4200) == "releasing"
    # release2 completes at 5000 -> auto again
    assert state_at(light, 5000) == "auto"
    assert state_at(light, 5400) == "auto"


def test_retakeover_during_release_discards_rest_of_blend():
    # Release would end at 40 with auto=0; takeover at 3000 must supersede it.
    res = simulate({"lights": [{
        "id": "x",
        "auto": [{"t": 0, "target": 100, "duration": 4000}],
        "manual": [
            {"t": 0, "kind": "takeover", "target": 0, "duration": 1},
            {"t": 1000, "kind": "release", "duration": 3000},
            {"t": 2000, "kind": "takeover", "target": 100, "duration": 1000},
        ],
    }]})
    assert res["ok"], res["errors"]
    # at 1000 actual 0, auto 25; release p=1/3 at 2000, auto 50
    assert B(res, 2000, "x") == pytest.approx((2 / 3) * 0 + (1 / 3) * 50)
    # re-takeover starts from ~16.6667 and reaches 100 at 3000
    start = (2 / 3) * 0 + (1 / 3) * 50
    assert B(res, 2500, "x") == pytest.approx((start + 100) / 2)
    assert B(res, 3000, "x") == pytest.approx(100.0)


def test_release_blend_tracks_auto_edited_midway(example):
    # Inserting an auto command that moves the auto curve *during* a release
    # must change the actual (blended) brightness accordingly — the page
    # redraws the actual curve from the same engine result.
    res = simulate(example)
    light = light_result(res)
    base_2400 = brightness_at(light, 2400)
    p = (2400 - 2000) / 2000
    assert p == pytest.approx(0.2)
    from engine import eval_pieces
    assert eval_pieces(light["auto_pieces"], 2400) == pytest.approx(60.0)
    assert base_2400 == pytest.approx((1 - p) * 20 + p * 60.0)  # 28.0

    edited = copy.deepcopy(example)
    for l in edited["lights"]:
        if l["id"] == "front-a":
            l["auto"].append({"t": 2200, "target": 100, "duration": 200})
    res2 = simulate(edited)
    assert res2["ok"], res2["errors"]
    light2 = light_result(res2)
    auto_2400 = eval_pieces(light2["auto_pieces"], 2400)
    # default auto(2200)=80, the inserted command ramps 80 -> 100 by 2400,
    # so the blend at 2400 rises from 28 to 0.8*20 + 0.2*100 = 36.
    assert auto_2400 == pytest.approx(100.0)
    assert brightness_at(light2, 2400) == pytest.approx((1 - p) * 20 + p * 100)
    assert brightness_at(light2, 2400) != pytest.approx(base_2400)

    # Removing the command restores the original blend exactly.
    res3 = simulate(example)
    assert brightness_at(light_result(res3), 2400) == pytest.approx(base_2400)


def test_retakeover_starts_from_blend_value(example):
    # The second takeover at 3000 arrives half-way through the first release:
    # its new fade must start from the blend value (10), not from the release
    # start (20) nor from auto (0).
    res = simulate(example)
    light = light_result(res)
    assert brightness_at(light, 3000) == pytest.approx(10.0)
    assert brightness_at(light, 3001) == pytest.approx(10.0 + 70.0 / 1000, abs=1e-6)
    assert state_at(light, 3000) == "manual_fade"
    # The blend just before the takeover approaches the same 10 value, so the
    # new fade joins the mixed curve continuously.
    assert brightness_at(light, 2999) == pytest.approx(
        (1 - 999 / 2000) * 20 + (999 / 2000) * 0.1, abs=1e-6)
    assert abs(brightness_at(light, 2999) - 10.0) < 0.06


def test_release_with_equal_endpoint_brightness_has_interior_hump():
    # Start = end = 50 but the auto curve bows up in between, so the blended
    # actual curve has an interior peak.  A chart that only joins endpoints
    # would draw a flat line and hide it.
    res = simulate({"lights": [{
        "id": "x",
        "auto": [
            {"t": 0, "target": 100, "duration": 2000},
            {"t": 2000, "target": 0, "duration": 2000},
        ],
        "manual": [
            {"t": 0, "kind": "takeover", "target": 50, "duration": 1},
            {"t": 1000, "kind": "release", "duration": 2000},
        ],
    }]})
    assert res["ok"], res["errors"]
    light = light_result(res, "x")
    start = brightness_at(light, 1000)
    end = brightness_at(light, 3000)
    assert start == pytest.approx(50.0)
    assert end == pytest.approx(50.0)
    assert brightness_at(light, 2000) == pytest.approx(75.0)
    # p=.25 at 1500, auto=75: .75*50 + .25*75 = 56.25
    assert brightness_at(light, 1500) == pytest.approx(56.25)


def test_long_shared_horizon_keeps_short_auto_fade_semantics():
    # A 100ms fade must stay visible/deterministic even when another light
    # stretches the shared horizon to 62s.
    res = simulate({"lights": [
        {"id": "short", "auto": [
            {"t": 1000, "target": 100, "duration": 100},
            {"t": 1200, "target": 0, "duration": 100},
        ]},
        {"id": "long", "auto": [{"t": 0, "target": 20, "duration": 60000}]},
    ]})
    assert res["horizon"] == 62000
    assert brightness_at(light_result(res, "short"), 1050) == pytest.approx(50.0)
    assert brightness_at(light_result(res, "short"), 1100) == pytest.approx(100.0)
    assert brightness_at(light_result(res, "short"), 1250) == pytest.approx(50.0)
    # The auto pieces expose the exact breakpoints the chart draws.
    pieces = light_result(res, "short")["auto_pieces"]
    edges = {p["t0"] for p in pieces} | {p["t1"] for p in pieces}
    assert {1000, 1100, 1200, 1300}.issubset(edges)


def test_second_light_independence(example):
    res = simulate(example)
    # top-b: takeover at 2500 from auto=80 ->10/500ms
    assert B(res, 2500, "top-b") == pytest.approx(80.0)
    assert B(res, 2750, "top-b") == pytest.approx(45.0)
    assert B(res, 3000, "top-b") == pytest.approx(10.0)
    # release at 3500/1000, Br=10; t=4000 p=.5 auto=80 ->45
    assert B(res, 4000, "top-b") == pytest.approx(45.0)
    # t=4250 p=.75 auto=73.75 -> 57.8125
    assert B(res, 4250, "top-b") == pytest.approx(57.8125)
    assert B(res, 4500, "top-b") == pytest.approx(67.5)


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

def test_release_without_takeover_is_rejected():
    res = simulate({"lights": [{
        "id": "x",
        "manual": [{"t": 100, "kind": "release", "duration": 500}],
    }]})
    assert res["ok"] is False
    assert any("不在手动控制状态" in e["message"] for e in res["errors"])
    light = light_result(res, "x")
    # invalid release ignored -> stays auto at 0
    assert brightness_at(light, 600) == pytest.approx(0.0)


def test_release_during_release_is_rejected_but_takeover_allowed():
    res = simulate({"lights": [{
        "id": "x",
        "manual": [
            {"t": 0, "kind": "takeover", "target": 80, "duration": 100},
            {"t": 100, "kind": "release", "duration": 1000},
            {"t": 400, "kind": "release", "duration": 500},
            {"t": 600, "kind": "takeover", "target": 10, "duration": 400},
        ],
    }]})
    assert any("交回仍在进行中" in e["message"] for e in res["errors"])
    # the valid takeover at 600 still applies
    assert B(res, 1000, "x") == pytest.approx(10.0)


def test_release_after_completed_release_is_rejected():
    res = simulate({"lights": [{
        "id": "x",
        "manual": [
            {"t": 0, "kind": "takeover", "target": 80, "duration": 100},
            {"t": 100, "kind": "release", "duration": 100},   # ends 200
            {"t": 300, "kind": "release", "duration": 100},   # auto by then
        ],
    }]})
    assert any("不在手动控制状态" in e["message"] for e in res["errors"])


def test_duplicate_auto_and_manual_times_rejected():
    res = simulate({"lights": [{
        "id": "x",
        "auto": [
            {"t": 100, "target": 50, "duration": 100},
            {"t": 100, "target": 70, "duration": 100},
        ],
        "manual": [
            {"t": 200, "kind": "takeover", "target": 10, "duration": 100},
            {"t": 200, "kind": "release", "duration": 100},
        ],
    }]})
    msgs = " ".join(e["message"] for e in res["errors"])
    assert "同一时刻最多一条自动指令" in msgs
    assert "同一时刻最多一条手动动作" in msgs


def test_auto_and_manual_may_share_timestamp():
    res = simulate({"lights": [{
        "id": "x",
        "auto": [{"t": 500, "target": 80, "duration": 500}],
        "manual": [{"t": 500, "kind": "takeover", "target": 20, "duration": 500}],
    }]})
    assert res["ok"], res["errors"]
    # auto starts from 0 at t=500 -> actual takeover start also 0
    assert B(res, 500, "x") == pytest.approx(0.0)
    assert B(res, 1000, "x") == pytest.approx(20.0)


@pytest.mark.parametrize("t,dur,target,bad", [
    (-1, 100, 50, "time-negative"),
    (0, 0, 50, "dur-zero"),
    (0, -5, 50, "dur-negative"),
    (0, 1.5, 50, "dur-fraction"),
    (0, 100, 120, "brightness-high"),
    (0, 100, -1, "brightness-low"),
    (1.2, 100, 50, "time-fraction"),
])
def test_field_ranges(t, dur, target, bad):
    res = simulate({"lights": [{"id": "x", "auto": [
        {"t": t, "duration": dur, "target": target}]}]})
    assert res["ok"] is False, bad


def test_takeover_requires_target():
    res = simulate({"lights": [{"id": "x", "manual": [
        {"t": 0, "kind": "takeover", "duration": 100}]}]})
    assert res["ok"] is False
    assert any("接管目标亮度" in e["message"] for e in res["errors"])


# ---------------------------------------------------------------------------
# determinism
# ---------------------------------------------------------------------------

def test_repeated_and_back_and_forth_evaluation_is_stable(example):
    res = simulate(example)
    light = light_result(res)
    sequence = [0, 9999, 2500, 12, 3000, 2500, 500, 3000, 0, 6000, 2500]
    first = [brightness_at(light, t) for t in sequence]
    second = [brightness_at(light, t) for t in sequence]
    assert first == second  # exact float equality: pure computation


def test_input_order_does_not_matter(example):
    shuffled = copy.deepcopy(example)
    for l in shuffled["lights"]:
        l["auto"].reverse()
        l["manual"] = list(reversed(l["manual"]))
    r1 = simulate(example)
    r2 = simulate(shuffled)
    for t in range(0, 8001, 37):
        for lid in ("front-a", "top-b"):
            assert B(r2, t, lid) == pytest.approx(B(r1, t, lid), abs=1e-9)


def test_no_discontinuities_at_event_boundaries(example):
    res = simulate(example)
    for lid in ("front-a", "top-b"):
        light = light_result(res, lid)
        for t in range(0, res["horizon"]):
            lo = brightness_at(light, t)
            hi = brightness_at(light, t + 1)
            assert abs(hi - lo) <= 0.2 + 1e-9, (lid, t, lo, hi)


# ---------------------------------------------------------------------------
# Flask HTTP layer
# ---------------------------------------------------------------------------

@pytest.fixture
def client():
    from app import app
    app.config.update(TESTING=True)
    return app.test_client()


def test_index_page(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "剧场灯光" in html
    assert "time-slider" in html
    assert "window.__EXAMPLE__" in html


def test_health_and_example_endpoints(client):
    assert client.get("/api/health").get_json()["ok"] is True
    ex = client.get("/api/example").get_json()
    assert ex["lights"] and ex["walkthrough"]


def test_presets_endpoint_is_consistent(client):
    presets = client.get("/api/presets").get_json()
    assert set(presets) == {"example", "stretched", "hump"}
    for key, preset in presets.items():
        res = simulate(preset)
        assert res["ok"], (key, res["errors"])
        for step in preset["walkthrough"]:
            light = light_result(res, step["light"])
            assert brightness_at(light, step["t"]) == pytest.approx(
                step["expect"], abs=1e-3), (key, step["t"])

    assert simulate(presets["stretched"])["horizon"] == 62000
    hump = light_result(simulate(presets["hump"]), "hump")
    assert brightness_at(hump, 1000) == pytest.approx(50.0)
    assert brightness_at(hump, 2000) == pytest.approx(75.0)
    assert brightness_at(hump, 3000) == pytest.approx(50.0)

    html = client.get("/").get_data(as_text=True)
    assert "window.__PRESETS__" in html and "preset-select" in html


def test_simulate_endpoint(client, example):
    resp = client.post("/api/simulate", json=example)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert data["horizon"] >= 8000


def test_brightness_endpoint(client, example):
    resp = client.post("/api/brightness",
                       json={"scenario": example, "time": 2500})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["lights"]["front-a"]["brightness"] == pytest.approx(27.5)
    assert data["lights"]["front-a"]["state"] == "releasing"


def test_simulate_endpoint_bad_json(client):
    resp = client.post("/api/simulate", data="not json",
                       content_type="application/json")
    assert resp.status_code == 400
