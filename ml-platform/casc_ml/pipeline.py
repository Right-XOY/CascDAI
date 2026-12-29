import json

from .analysis import forecast, signals, trigger
from .dynamics import observations
from .simulation import simulation


def run(files, emit, params=None):
    obs = observations(files["forcing.npz"])
    t = trigger(files, obs)
    f = forecast(files, t, obs)
    modules = dict(
        signals=signals(files), trigger=t, forecast=f, simulation=simulation(files, emit, params)
    )
    limitations = [
        "历史回放，仅用于研究复盘。时区按北京时间假定，存在约一小时不确定性。",
        "气象相关不表示因果。易发性与软风险均为相对指标。",
        *f["limitations"],
        "仿真采用走廊模型，情景推演不等于预报。",
    ]
    return json.loads(json.dumps(dict(modules=modules, limitations=limitations), allow_nan=False))
