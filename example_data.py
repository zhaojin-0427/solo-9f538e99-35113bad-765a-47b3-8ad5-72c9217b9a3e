"""Built-in rehearsal example.

Light 1 (面光 A) is the headline case: the auto curve is moving *during* the
release crossfade, and the operator takes over again halfway through release.

Hand-computed checkpoints for 面光 A
------------------------------------
auto commands: 0ms ->100%/1000ms, 2000ms ->0%/1000ms, 5000ms ->60%/1000ms
manual: takeover 1000ms ->20%/1000ms
        release  2000ms /2000ms
        takeover 3000ms ->80%/1000ms   (mid-release re-takeover)
        release  4000ms /1000ms

t= 500 auto 50
t=1000 actual 100 at takeover start
t=1500 manual fade 100->20 => 60
t=2000 20 (hold); release starts, auto is 100 at that instant
t=2500 p=.25, auto=50  => .75*20 + .25*50 = 27.5
t=3000 p=.5,  auto=0   => 10; re-takeover starts from 10
t=3500 manual 10->80 halfway => 45
t=4000 80; second release starts
t=4500 p=.5, auto=0 => 40
t=5000 0, release completes, auto resumes; auto cmd 5000 ->60 starts
t=5500 auto 30
t=6000 60
"""

from __future__ import annotations

EXAMPLE_SCENARIO = {
    "name": "交回中自动灯光变化 + 再次接管（示例）",
    "lights": [
        {
            "id": "front-a",
            "name": "面光 A",
            "auto": [
                {"t": 0, "target": 100, "duration": 1000},
                {"t": 2000, "target": 0, "duration": 1000},
                {"t": 5000, "target": 60, "duration": 1000},
            ],
            "manual": [
                {"t": 1000, "kind": "takeover", "target": 20, "duration": 1000},
                {"t": 2000, "kind": "release", "duration": 2000},
                {"t": 3000, "kind": "takeover", "target": 80, "duration": 1000},
                {"t": 4000, "kind": "release", "duration": 1000},
            ],
        },
        {
            "id": "top-b",
            "name": "顶光 B",
            "auto": [
                {"t": 0, "target": 80, "duration": 2000},
                {"t": 4000, "target": 30, "duration": 2000},
            ],
            "manual": [
                {"t": 2500, "kind": "takeover", "target": 10, "duration": 500},
                {"t": 3500, "kind": "release", "duration": 1000},
            ],
        },
    ],
    "walkthrough": [
        {"t": 500, "light": "front-a", "expect": 50.0,
         "text": "0–1000ms：第一条自动指令，0%→100%，此刻自动亮度 50%。"},
        {"t": 1000, "light": "front-a", "expect": 100.0,
         "text": "接管时刻：从当时实际亮度 100% 起，1s 渐变到 20%。"},
        {"t": 1500, "light": "front-a", "expect": 60.0,
         "text": "手动渐变半途：100 与 20 的中点 = 60%。"},
        {"t": 2000, "light": "front-a", "expect": 20.0,
         "text": "手动保持 20%；此刻第二条自动指令启动（100%→0%），同时发起 2s 交回。"},
        {"t": 2500, "light": "front-a", "expect": 27.5,
         "text": "交回进度 25%：当时自动亮度已降到 50%，实际 = 0.75×20 + 0.25×50 = 27.5%。"},
        {"t": 3000, "light": "front-a", "expect": 10.0,
         "text": "交回进度 50%：自动亮度为 0%，实际 = 10%；此时再次接管，从 10% 渐变到 80%。"},
        {"t": 3500, "light": "front-a", "expect": 45.0,
         "text": "再次接管后的手动渐变半途：10%→80%，中点 45%。"},
        {"t": 4000, "light": "front-a", "expect": 80.0,
         "text": "到达手动目标 80%；再次发起 1s 交回（自动亮度此时为 0%）。"},
        {"t": 4500, "light": "front-a", "expect": 40.0,
         "text": "第二次交回半途：0.5×80 + 0.5×0 = 40%。"},
        {"t": 5000, "light": "front-a", "expect": 0.0,
         "text": "交回结束 = 自动亮度 0%，恢复自动；第三条自动指令此刻启动。"},
        {"t": 5500, "light": "front-a", "expect": 30.0,
         "text": "已恢复自动：0%→60% 渐变半途 = 30%。"},
        {"t": 6000, "light": "front-a", "expect": 60.0,
         "text": "自动渐变完成，停在 60%。来回拖动时间轴，同一时刻结果始终一致。"},
    ],
}

# Second preset: the reported regression.  Two short 100ms fades in one light
# disappear from its chart once the other light stretches the shared horizon
# to 62s, even though the scrubber readout still shows them.
STRETCHED_SCENARIO = {
    "name": "场次拉长后短渐变仍在（示例）",
    "lights": [
        {
            "id": "short-fade",
            "name": "短渐变灯",
            "auto": [
                {"t": 0, "target": 20, "duration": 60000},
                {"t": 1000, "target": 100, "duration": 100},
                {"t": 1200, "target": 0, "duration": 100},
                {"t": 3000, "target": 100, "duration": 100},
                {"t": 3200, "target": 0, "duration": 100},
            ],
            "manual": [],
        },
        {
            "id": "long-cmd",
            "name": "长指令灯",
            "auto": [{"t": 0, "target": 15, "duration": 60000}],
            "manual": [],
        },
    ],
    "walkthrough": [
        {"t": 1050, "light": "short-fade", "expect": 50.167,
         "text": "100ms 短渐变半途（场次已被另一盏灯拉长到 62s）：20%→100% 的中点附近。"},
        {"t": 1100, "light": "short-fade", "expect": 100.0,
         "text": "短渐变到顶 100%；曲线必须有这一折点，不能因共用时间轴而被抹平。"},
        {"t": 1250, "light": "short-fade", "expect": 50.0,
         "text": "100ms 短渐变下行半途 50%。"},
        {"t": 3100, "light": "short-fade", "expect": 100.0,
         "text": "第二段短渐变到顶；与游标读数一致（差 ≤0.5 个百分点）。"},
    ],
}

# Third preset: equal start / end brightness, interior peak.  A chart that
# only joins phase endpoints would draw a flat line and hide the hump.
HUMP_SCENARIO = {
    "name": "交回起止相同仍有峰谷（示例）",
    "lights": [
        {
            "id": "hump",
            "name": "峰谷灯",
            "auto": [
                {"t": 0, "target": 100, "duration": 2000},
                {"t": 2000, "target": 0, "duration": 2000},
            ],
            "manual": [
                {"t": 0, "kind": "takeover", "target": 50, "duration": 1},
                {"t": 1000, "kind": "release", "duration": 2000},
            ],
        },
    ],
    "walkthrough": [
        {"t": 1000, "light": "hump", "expect": 50.0,
         "text": "交回起点：实际亮度 50%，与结束时相同。"},
        {"t": 1500, "light": "hump", "expect": 56.25,
         "text": "p=25%，自动亮度 75%：0.75×50 + 0.25×75 = 56.25%。"},
        {"t": 2000, "light": "hump", "expect": 75.0,
         "text": "p=50%，自动亮度 100%：途中峰值 75%。"},
        {"t": 2500, "light": "hump", "expect": 68.75,
         "text": "p=75%，自动亮度已回落至 75%：0.25×50 + 0.75×75 = 68.75%。"},
        {"t": 3000, "light": "hump", "expect": 50.0,
         "text": "交回结束：自动亮度 50%，与起点相同；峰谷靠途中的折点画出。"},
    ],
}

PRESETS = {
    "example": EXAMPLE_SCENARIO,
    "stretched": STRETCHED_SCENARIO,
    "hump": HUMP_SCENARIO,
}

