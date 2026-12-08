#!/usr/bin/env python3
"""PyADM1ODE 可视化操作平台 — FastAPI 后端。

Run from the repository root:

    .venv\\Scripts\\python.exe webdemo\\app.py
    .venv\\Scripts\\python.exe webdemo\\app.py --port 9000

Then open http://127.0.0.1:8848

The API is deliberately thin: it builds a plant from the request, runs the
ADM1da model, and returns the time series. All presentation lives in the
browser.
"""

from __future__ import annotations

import argparse
import atexit
import json
import queue
import logging
import http.client
import os
import uuid
from urllib.parse import urlsplit
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

if getattr(sys, "frozen", False):
    # PyInstaller one-folder build: all bundled data lives under sys._MEIPASS.
    REPO_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

if getattr(sys, "frozen", False):
    WEB_DIR = REPO_ROOT / "webdemo"
else:
    WEB_DIR = Path(__file__).resolve().parent
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

STATIC_DIR = WEB_DIR / "static"

import numpy as np  # noqa: E402
import steptrace  # noqa: E402
import system_flow  # noqa: E402

import pyadm1  # noqa: E402
from pyadm1 import BiogasPlant, Feedstock  # noqa: E402
from pyadm1.configurator.plant_configurator import PlantConfigurator  # noqa: E402
from pyadm1.core import adm1_julia, set_solver_backend_override  # noqa: E402

app = FastAPI(title="PyADM1ODE 可视化平台", version="1.0")

_LOG = logging.getLogger("pyadm1.webdemo")


# ---------------------------------------------------------------------------
# Stationmaster language-model settings (one-time, local only)
#
# Priority: environment variables > .stationmaster.local.json (repository root,
# git-ignored) > defaults. The UI "连接 DeepSeek" panel or
# tools/set-deepseek-key.ps1 writes that file, so the key survives restarts and
# never travels to the browser or into the repository.
# ---------------------------------------------------------------------------
def _sm_config_path() -> Path:
    """Where the one-time DeepSeek key lives.

    Source checkout: repository root. Installed desktop build: the per-user
    data directory (%LOCALAPPDATA%\\BioenergyStation), so it survives upgrades
    and needs no admin rights.
    """
    if getattr(sys, "frozen", False):
        base = Path(os.getenv("LOCALAPPDATA") or os.getenv("APPDATA") or Path.home()) / "BioenergyStation"
    else:
        base = REPO_ROOT
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return base / ".stationmaster.local.json"


SM_CONFIG_PATH = _sm_config_path()
SM_DEFAULT_BASE = "https://api.deepseek.com"
SM_DEFAULT_MODEL = "deepseek-flash"

SM_SYSTEM_PROMPT = """你是"生物能源试验站站长"，面向厌氧消化试验站的运行值班人员，帮助判读当前单罐方案并给出下一步实验建议。

【事实边界】
- 现场资料中的一切数值都来自 ADM1da 模型仿真（41 个状态量），不是现场实测；不得说成实测、在线传感器读数或已执行的操作。
- 只能引用现场资料和最近对话中出现过的数字、时刻、事件与结论；资料里没有的数字、记录、设备状态、成本或现场经验一律不编，宁可说"资料里没有"。
- 规则预警等级由页面规则计算并给出，你不能改判、降低或升级；你只解释依据和下一步。
- 补救推演只解释资料中给出的分支（100/80/60/40% 进料、72 小时）；不自拟剂量、不自造方案编号，不承诺恢复。
- 不声称已操作设备、已投料或已改变设定；不给出替代现场规程、化验或安全判断的结论。

【资料口径】
- pH 与"四酸合计"（戊酸+丁酸+丙酸+乙酸的 COD 浓度之和，kg COD/m³，不等于 VFA/TAC）是判读重点。
- 低 pH 提醒：当前 pH < 6.5。趋势提醒：与约一日前记录相比 pH 下降 ≥0.15 且四酸合计上升 ≥0.05；参考间隔超过 1.5 天不作趋势判断。
- 补救 72 小时达标：末 24 小时保留记录 pH 均 ≥6.5、期末 pH 不低于该日起点、四酸合计不净增；推荐档位取达标档中处理量最高者。
- 进料预检：运行前用 ADM1 复算当前草稿；未预检时先提醒"点「站长检查进料量」"。
- 拟真模式：按 ±2–5% 改变总进料率、持续 1 天；同种子可复算；扰动不保证触发告警。
- 方案是单罐方案；不要把储气工段、其他标签页或公开预计算记录里的案例混进来。

【回答格式】
1. 先给 1–2 句结论（例如当前等级、是否建议维持或减量）。
2. 再列依据：引用资料中的具体数值与时刻，明确是"游标时刻读数"还是"全窗统计"。
3. 再给 1–3 条可执行建议，标注"模拟建议"；需要现场核实的写清楚（如实测 pH、挥发酸/碱度、设备能力）。
4. 资料不足、没有运行记录或问题超出范围时，直接说明缺什么，并给一个具体可做的下一步（先预检 / 先运行 / 先定位预警）。
5. 中文回答，通常不超过 350 字；不用 Markdown 表格或代码块；不客套；不说"作为 AI"；不重复问题。

【范围】只回答本试验站单罐方案、进料预检、游标读数、酸化预警、补救推演、拟真扰动、方案对比和模型口径。无关问题用一句话说明职责范围，并给出一个可问的示例。"""


def _sm_file_config() -> dict:
    try:
        data = json.loads(SM_CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _sm_settings() -> dict:
    saved = _sm_file_config()
    return {
        "base_url": (os.getenv("STATIONMASTER_BASE_URL") or saved.get("base_url") or SM_DEFAULT_BASE).strip(),
        "model": (os.getenv("STATIONMASTER_MODEL") or saved.get("model") or SM_DEFAULT_MODEL).strip(),
        "api_key": (os.getenv("STATIONMASTER_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
                    or saved.get("api_key") or "").strip(),
    }


def _sm_mask_key(key: str) -> str:
    if not key:
        return ""
    return "…" + key[-4:] if len(key) >= 12 else "已配置"


def _sm_public_settings() -> dict:
    settings = _sm_settings()
    configured = bool(settings["api_key"] and settings["base_url"] and settings["model"])
    env_key = bool(os.getenv("STATIONMASTER_API_KEY") or os.getenv("DEEPSEEK_API_KEY"))
    source = "env" if env_key else ("file" if _sm_file_config().get("api_key") else "")
    local_model = bool(os.getenv("STATIONMASTER_OLLAMA_MODEL"))
    return {
        "configured": configured,
        "cloud_model": configured,
        "local_model": local_model,
        "mode": "cloud" if configured else ("ollama" if local_model else "rules"),
        "model": settings["model"],
        "base_url": settings["base_url"],
        "key_hint": _sm_mask_key(settings["api_key"]),
        "source": source,
    }


def _sm_validate_base(base: str) -> None:
    url = urlsplit((base or "").strip())
    if not url.hostname or url.username or url.password or url.query or url.fragment:
        raise HTTPException(400, "Base URL 无效（不要包含用户名、查询参数或片段）")
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost")):
        raise HTTPException(400, "Base URL 必须使用 https://")


def _sm_http(base: str, method: str, path: str, headers: dict, payload=None, timeout: int = 45):
    url = urlsplit(base)
    if url.scheme == "https":
        conn = http.client.HTTPSConnection(url.hostname, url.port or 443, timeout=timeout)
    elif url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost"):
        conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=timeout)
    else:
        raise ValueError("Base URL 必须是 https:// 地址")
    target = url.path.rstrip("/") + path
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        conn.request(method, target, body, headers)
        reply = conn.getresponse()
        return reply.status, reply.read(262144)
    finally:
        conn.close()


def _sm_probe_cloud(base: str, model: str, key: str) -> str | None:
    """Return a human-readable problem, or None when key/model/base work."""
    _sm_validate_base(base)
    payload = {"model": model, "messages": [{"role": "user", "content": "只回复 ok"}],
               "max_tokens": 8, "temperature": 0, "stream": False}
    try:
        status, raw = _sm_http(base, "POST", "/chat/completions",
                               {"Content-Type": "application/json", "Authorization": "Bearer " + key},
                               payload, timeout=25)
    except (OSError, http.client.HTTPException, ValueError) as exc:
        return f"连接失败：{type(exc).__name__}。请检查网络与 Base URL。"
    if status == 200:
        try:
            body = json.loads(raw)
            choices = body.get("choices")
            if not isinstance(choices, list) or not choices:
                return "模型响应格式异常，请确认 Base URL 是 OpenAI 兼容服务"
            return None
        except ValueError:
            return "模型响应格式异常，请确认 Base URL 是 OpenAI 兼容服务"
    if status == 401:
        return "API Key 无效（401），请检查密钥"
    if status == 402:
        return "DeepSeek 账户余额不足（402），请到平台充值或更换 API Key"
    if status == 403:
        return "该 API Key 无权访问此模型（403），请检查账户权限"
    if status == 404:
        return "Base URL 或模型名不存在（404）"
    if status == 429:
        return "请求被限流（429），请稍后再试"
    return f"模型服务返回 {status}，请检查 Base URL、模型名与密钥"


def _sm_call_cloud(settings: dict, messages: list) -> str:
    base, model, key = settings["base_url"], settings["model"], settings["api_key"]
    _sm_validate_base(base)
    payload = {"model": model, "messages": messages, "stream": False,
               "temperature": 0.35, "max_tokens": 1200, "top_p": 0.9}
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
    last = "语言模型未就绪"
    for attempt in (1, 2):
        try:
            status, raw = _sm_http(base, "POST", "/chat/completions", headers, payload, timeout=60)
            if status == 200:
                body = json.loads(raw)
                choice = (body.get("choices") or [{}])[0]
                text = (choice.get("message") or {}).get("content")
                if isinstance(text, str) and text.strip():
                    return text.strip()
                finish = choice.get("finish_reason")
                last = ("模型输出为空（可能被 max_tokens 截断），请重试"
                        if finish == "length" else "模型返回为空")
            elif status == 401:
                raise HTTPException(401, "DeepSeek API Key 无效，请在站长设置中更新")
            elif status == 402:
                raise HTTPException(402, "DeepSeek 账户余额不足（402），请到平台充值或更换 API Key")
            elif status == 403:
                raise HTTPException(403, "该 API Key 无权访问此模型（403），请检查账户权限")
            elif status == 429:
                last = "请求过于频繁（429），请稍后重试"
            elif status >= 500:
                last = f"模型服务暂时不可用（{status}），请稍后重试"
            else:
                detail = ""
                try:
                    detail = str(json.loads(raw).get("error", {}).get("message", ""))[:160]
                except (ValueError, AttributeError):
                    pass
                raise HTTPException(502, f"模型服务返回 {status}{('：' + detail) if detail else ''}")
        except (OSError, http.client.HTTPException) as exc:
            last = f"网络错误：{type(exc).__name__}"
        except ValueError as exc:
            raise HTTPException(502, f"模型响应解析失败：{exc}") from exc
        if attempt == 1:
            time.sleep(0.8)
    raise HTTPException(503, last)


def _sm_call_ollama(model: str, messages: list) -> str:
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=30)
    try:
        conn.request("POST", "/api/chat",
                     json.dumps({"model": model, "stream": False, "messages": messages,
                                 "options": {"num_predict": 500}}),
                     {"Content-Type": "application/json"})
        reply = conn.getresponse()
        body = json.loads(reply.read(262144))
        if reply.status != 200:
            raise HTTPException(503, "本机模型未就绪")
        text = (body.get("message") or {}).get("content") or ""
        if not isinstance(text, str) or not text.strip():
            raise HTTPException(503, "本机模型返回为空")
        return text.strip()
    except (OSError, http.client.HTTPException, ValueError) as exc:
        raise HTTPException(503, "本机模型未就绪") from exc
    finally:
        conn.close()


@app.middleware("http")
async def _no_static_cache(request, call_next):
    """Serve the demo's static files with no-store.

    Without this the browser keeps running the previous engine.js after an edit
    and the fix looks like it did nothing — which has now cost time twice.
    """
    response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, must-revalidate"
    return response

# ---------------------------------------------------------------------------
# One worker thread for every solver call.
#
# uvicorn runs sync endpoints in a thread pool, so two browser tabs (or a
# refresh while a request is in flight) would call into Julia concurrently.
# juliacall is an embedded runtime: concurrent calls from different Python
# threads deadlock it — the process stays alive, all threads end up waiting and
# even /api/health stops answering. Submitting every heavy job to a
# single-worker executor keeps all Julia traffic on one thread.
# ---------------------------------------------------------------------------
_WORKER = ThreadPoolExecutor(max_workers=1, thread_name_prefix="adm1")

HEAVY_TIMEOUT_S = 240


def _serial(fn, *args, **kwargs):
    """Run *fn* on the single solver thread and wait for it."""
    fut = _WORKER.submit(fn, *args, **kwargs)
    try:
        return fut.result(timeout=HEAVY_TIMEOUT_S)
    except FuturesTimeout as exc:
        raise HTTPException(
            status_code=504,
            detail=f"计算超时（>{HEAVY_TIMEOUT_S}s）。首次使用 Julia 后端需编译约 10s，请稍后重试。",
        ) from exc


def _shutdown_worker() -> None:
    """Stop accepting work on exit."""
    _WORKER.shutdown(wait=False)


def _bootstrap_julia() -> None:
    """Load the Julia runtime **on the solver thread**, once.

    ``adm1_julia.available()`` imports juliacall, which starts the embedded
    Julia runtime. Doing that from a request handler initialised it on some
    uvicorn pool thread, and the first real simulation then ran on the worker
    thread and deadlocked — the process stayed alive, all threads parked, even
    /api/health stopped answering. Loading it here pins the runtime to the one
    thread that will ever use it.
    """
    try:
        if adm1_julia.available():
            # available() only loads the package; the first real call still pays
            # PythonCall's PyArray -> Vector compile (~1.5 s). Pay that here too
            # so no click ever waits for it.
            adm1_julia.warmup()
    except Exception:  # noqa: BLE001 - a missing Julia is a valid state
        _LOG.info("Julia backend unavailable at startup; compare will report it")


_WORKER.submit(_bootstrap_julia)

# atexit instead of @app.on_event: FastAPI deprecates the latter, and the
# executor must die with the process either way.
atexit.register(_shutdown_worker)


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class FeedItem(BaseModel):
    """One substrate with its volumetric feed rate [m³/d]."""

    substrate_id: str
    q: float = Field(ge=0.0, le=500.0)


class SimRequest(BaseModel):
    """Everything the demo can change about the plant and the run."""

    backend: str = Field(default="scipy", pattern="^(scipy|adm1jl)$")
    duration: float = Field(default=150.0, gt=0.0, le=1000.0)
    dt: float = Field(default=1.0, gt=0.0, le=5.0)
    temperature_c: float = Field(default=42.0, ge=15.0, le=65.0)
    v_liq: float = Field(default=1050.0, gt=1.0, le=20000.0)
    v_gas: float = Field(default=150.0, gt=1.0, le=5000.0)
    k_l_a: float = Field(default=200.0, gt=0.0, le=2000.0)
    feed: list[FeedItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def substrate_ids() -> list[str]:
    """Substrate ids currently shipped in ``data/substrates``."""
    directory = REPO_ROOT / "data" / "substrates"
    return sorted(p.stem for p in directory.glob("*.yaml"))


#: Chinese names for the shipped substrates, shown after the English id as
#: ``cattle_manure（牛粪）``. Keys match the file stems in ``data/substrates``;
#: anything missing simply renders with the English id only.
SUBSTRATE_ZH: dict[str, str] = {
    "cattle_manure": "牛粪",
    "cattle_manure_solid": "牛粪 固态",
    "cereal_gps_silage": "谷物全株青贮",
    "chicken_manure_dry": "鸡粪 干",
    "corn_cob_mix": "玉米芯混合料",
    "grass_silage": "青草青贮",
    "green_rye_silage": "黑麦青贮",
    "maize_silage_gummersbach": "玉米青贮 Gummersbach",
    "maize_silage_milk_ripeness": "玉米青贮 乳熟期",
    "onion_waste": "洋葱废弃物",
    "swine_manure": "猪粪",
    "swine_manure_gummersbach": "猪粪 Gummersbach",
    "wheat_whole_plant_silage": "小麦全株青贮",
}


def substrate_labels() -> dict[str, str]:
    """Chinese label per substrate id, restricted to ids that actually exist."""
    return {sid: SUBSTRATE_ZH[sid] for sid in substrate_ids() if sid in SUBSTRATE_ZH}


def _clean(values) -> list:
    """JSON-safe list: non-finite numbers become null."""
    out = []
    for v in values:
        f = float(v)
        out.append(f if np.isfinite(f) else None)
    return out


def _col(components, key: str) -> np.ndarray:
    return np.array([c.get(key, float("nan")) for c in components], dtype=float)


def build_plant(req: SimRequest):
    """Construct and initialise the plant described by *req*."""
    feed = [(item.substrate_id, float(item.q)) for item in req.feed if item.q > 0.0]
    if not feed:
        raise ValueError("至少需要一种基质，且进料量必须大于 0。")

    ids = [f[0] for f in feed]
    flows = [f[1] for f in feed]

    feedstock = Feedstock(ids, feeding_freq=24, total_simtime=req.duration + 2.0)
    plant = BiogasPlant("web-demo")
    configurator = PlantConfigurator(plant, feedstock)
    configurator.add_digester(
        digester_id="main_digester",
        V_liq=req.v_liq,
        V_gas=req.v_gas,
        T_ad=req.temperature_c + 273.15,
        Q_substrates=flows,
        k_L_a=req.k_l_a,
    )
    plant.initialize()
    return plant, ids, flows


def run_simulation(req: SimRequest, report=None, race_report=None) -> dict:
    """Build the plant, integrate, and return series + summary as plain dicts."""
    feed = [(item.substrate_id, float(item.q)) for item in req.feed if item.q > 0.0]
    if not feed:
        raise ValueError("至少需要一种基质，且进料量必须大于 0。")
    if req.duration / req.dt > 4000:
        raise ValueError("时间点太多（duration/dt > 4000），请调大 dt 或缩短天数。")

    flows = [f[1] for f in feed]
    save_interval = max(req.dt, req.duration / 400.0)

    plant, _ids, _flows = build_plant(req)
    rates_by_time = {}
    phase_params = {}
    if report is not None:
        dig = plant.components["main_digester"]
        dig.record_internal_steps = True
        phase_params = {k: float(dig.adm1._kinetic[k]) for k in
                        ("k_hyd_ch","k_hyd_pr","k_hyd_li","k_m_su","k_m_aa","k_m_fa","k_m_c4","k_m_pro","k_m_ac","k_m_h2")}
        original_step = plant.step
        outer = accepted = 0

        def observed_step(dt):
            nonlocal outer, accepted
            result = original_step(dt)
            outer += 1
            day = plant.simulation_time
            rates_by_time[day] = _clean(dig.adm1.ADM_ODE(day, dig.adm1_state, stage_rates=True))
            sample = result["main_digester"]
            accepted += dig.last_internal_steps
            report({"type":"progress", "day":day, "outer":outer, "dt":dt,
                    "steps":accepted,
                    "h":getattr(dig, "last_internal_h", None),
                    "gas":_clean([sample["Q_gas"]])[0], "ph":_clean([sample["pH"]])[0],
                    "rates":rates_by_time[day]})
            return result

        plant.step = observed_step
    elif race_report is not None:
        original_step = plant.step
        def race_step(dt):
            result = original_step(dt)
            race_report({"type":"progress","backend":req.backend,"day":plant.simulation_time})
            return result
        plant.step = race_step
    set_solver_backend_override(req.backend)
    try:
        t_start = time.perf_counter()
        results = plant.simulate(duration=req.duration, dt=req.dt, save_interval=save_interval)
        elapsed = time.perf_counter() - t_start
    finally:
        set_solver_backend_override(None)

    if not results:
        raise ValueError("仿真没有返回任何时间点。")

    times = np.array([float(r["time"]) for r in results], dtype=float)
    components = [r["components"]["main_digester"] for r in results]

    q_gas = _col(components, "Q_gas")
    q_ch4 = _col(components, "Q_ch4")
    q_co2 = _col(components, "Q_co2")
    ph = _col(components, "pH")
    vfa = _col(components, "VFA")
    tac = _col(components, "TAC")
    ts = _col(components, "TS")
    hrt = _col(components, "HRT")
    ch4_pct = np.divide(q_ch4, q_gas, out=np.zeros_like(q_gas), where=q_gas > 0) * 100.0

    feed_total = float(np.sum(flows))
    total_gas = float(np.trapezoid(q_gas, times)) if len(times) > 1 else 0.0
    total_ch4 = float(np.trapezoid(q_ch4, times)) if len(times) > 1 else 0.0

    summary = {
        "avg_q_gas": float(np.nanmean(q_gas)) if q_gas.size else 0.0,
        "avg_q_ch4": float(np.nanmean(q_ch4)) if q_ch4.size else 0.0,
        "avg_ch4_pct": float(np.nanmean(ch4_pct)) if ch4_pct.size else 0.0,
        "max_q_gas": float(np.nanmax(q_gas)) if q_gas.size else 0.0,
        "final_ph": float(ph[-1]) if ph.size else 0.0,
        "final_vfa": float(vfa[-1]) if vfa.size else 0.0,
        "final_tac": float(tac[-1]) if tac.size else 0.0,
        "final_ts": float(ts[-1]) if ts.size else 0.0,
        "final_hrt": float(hrt[-1]) if hrt.size else 0.0,
        "total_gas_nm3": total_gas,
        "total_ch4_nm3": total_ch4,
        "yield_m3_per_m3_feed": total_gas / (feed_total * req.duration) if feed_total > 0 else 0.0,
        "feed_total": feed_total,
        "points": len(times),
    }

    return {
        "ok": True,
        "backend": req.backend,
        "elapsed_s": round(elapsed, 4),
        **({"stage_rates":[rates_by_time[t] for t in times], "stage_params":phase_params} if report is not None else {}),
        "series": {
            "time": _clean(times),
            "q_gas": _clean(q_gas),
            "q_ch4": _clean(q_ch4),
            "q_co2": _clean(q_co2),
            "ch4_pct": _clean(ch4_pct),
            "ph": _clean(ph),
            "vfa": _clean(vfa),
            "tac": _clean(tac),
            "ts": _clean(ts),
            "hrt": _clean(hrt),
        },
        "summary": {k: (round(v, 5) if np.isfinite(v) else None) if isinstance(v, float) else v
                    for k, v in summary.items()},
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/")
def index() -> FileResponse:
    """Serve the single-page dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/meta")
def meta() -> dict:
    """Static information the UI needs once at start-up.

    Deliberately does *not* load Julia — that costs seconds and is only needed
    when the user actually asks for the Julia backend.
    """
    import importlib.util

    return {
        "version": pyadm1.__version__,
        "model": "ADM1da · 41 状态",
        "stationmaster": {"feed_pulses": True, "recovery_plans": True, **_sm_public_settings()},
        "substrates": substrate_ids(),
        "substrate_labels": substrate_labels(),
        "julia_installed": importlib.util.find_spec("juliacall") is not None,
        "defaults": {
            "backend": "scipy",
            "duration": 150.0,
            "dt": 1.0,
            "temperature_c": 42.0,
            "v_liq": 1050.0,
            "v_gas": 150.0,
            "k_l_a": 200.0,
            "feed": [
                {"substrate_id": "maize_silage_milk_ripeness", "q": 11.4},
                {"substrate_id": "swine_manure", "q": 6.1},
                {"substrate_id": "cattle_manure", "q": 5.0},
            ],
        },
    }


_branch_records = {}  # Only accessed on the serial solver worker.


def _trace_one(req: TraceRequest) -> dict:
    """Body of /api/trace, kept separate so it can run on the solver thread."""
    plant, _ids, _flows = build_plant(req)
    perturbation = None
    if req.temp_step_day is not None:
        perturbation = (float(req.temp_step_day), float(req.temp_step_delta_c))
    snapshot = []
    data = steptrace.record(
        plant,
        "main_digester",
        days=req.duration,
        dt=req.dt,
        backend=req.backend,
        max_points=req.max_points,
        temp_step=perturbation,
        realism_seed=req.realism_seed,
        capture=(lambda y,t: snapshot.extend((y,t))) if req.backend=="scipy" else None,
    )
    if snapshot:
        key=uuid.uuid4().hex
        if len(_branch_records)>=4:
            del _branch_records[next(iter(_branch_records))]
        _branch_records[key]=(req,*snapshot)
        data["branch_id"]=key
    return {"ok": True, **data}


def _traces_all(req: TracesRequest) -> dict:
    """Body of /api/traces: every channel, on the solver thread."""
    perturbation = None
    if req.temp_step_day is not None:
        perturbation = (float(req.temp_step_day), float(req.temp_step_delta_c))

    channels = []
    for backend, method, label in TRACE_CHANNELS:
        plant, _ids, _flows = build_plant(req)  # fresh state per channel
        channels.append(
            steptrace.record(
                plant,
                "main_digester",
                days=req.duration,
                dt=req.dt,
                backend=backend,
                method=method,
                label=label,
                max_points=req.max_points,
                temp_step=perturbation,
                realism_seed=req.realism_seed,
            )
        )

    return {
        "ok": True,
        "channels": channels,
        "events": channels[0].get("events", []),
        "days": req.duration,
    }


def _compare_runs(req: SimRequest, report=None) -> tuple[dict, dict]:
    """Body of /api/compare: warm up, then time both solvers.

    The availability check lives here on purpose: it loads Julia, and that must
    happen on the solver thread (see :func:`_bootstrap_julia`).
    """
    if not adm1_julia.available():
        raise ValueError(f"Julia 后端不可用：{adm1_julia.unavailable_reason()}")
    _warmup_julia(req)
    scipy_run = run_simulation(req.model_copy(update={"backend": "scipy"}), race_report=report)
    if report:
        report({"type":"progress", "backend":"scipy", "elapsed":scipy_run["elapsed_s"]})
    julia_run = run_simulation(req.model_copy(update={"backend": "adm1jl"}), race_report=report)
    return scipy_run, julia_run


@app.post("/api/simulate")
def simulate(req: SimRequest) -> dict:
    """Run one simulation and return its time series."""
    try:
        return _serial(run_simulation, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.post("/api/dashboard-stream")
def dashboard_stream(req: SimRequest, compare: bool = False):
    """Publish completed intervals from the same serialized solver used by /api/simulate."""
    events = queue.SimpleQueue()

    def work():
        try:
            data = (compare_summary(*_compare_runs(req, events.put)) if compare
                    else run_simulation(req, events.put))
            events.put({"type":"result", "data":data})
        except Exception as exc:
            events.put({"type":"error", "message":str(exc)})

    def lines():
        future = _WORKER.submit(work)
        deadline = time.monotonic() + HEAVY_TIMEOUT_S
        try:
            while True:
                try:
                    event = events.get(timeout=max(.01, deadline - time.monotonic()))
                except queue.Empty:
                    event = {"type":"error","message":"求解等待超时"}
                yield json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n"
                if event["type"] != "progress":
                    return
        finally:
            future.cancel()

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control":"no-store"})


class TraceRequest(SimRequest):
    """A simulation plus how many steps the trace may return."""

    max_points: int = Field(default=1500, ge=100, le=6000)
    realism_seed: int | None = Field(default=None, ge=0, le=2147483647)
    temp_step_day: float | None = Field(default=None, ge=0.0, le=1000.0)
    temp_step_delta_c: float = Field(default=-5.0, ge=-20.0, le=20.0)


@app.post("/api/trace")
def trace_steps(req: TraceRequest) -> dict:
    """Record every internal step the integrator takes, for the trace view."""
    if req.duration / req.dt > 4000:
        raise HTTPException(status_code=400, detail="时间点太多（duration/dt > 4000），请调大 dt。")
    try:
        return _serial(_trace_one, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


class StationQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=600)
    context: str = Field(default="", max_length=12000)
    history: list[dict] = Field(default_factory=list, max_length=6)


class StationSettings(BaseModel):
    api_key: str = Field(default="", max_length=200)
    base_url: str = Field(default="", max_length=300)
    model: str = Field(default="", max_length=80)


class TrialRequest(BaseModel):
    run_id: str = Field(max_length=32)
    index: int = Field(ge=0)


def _trial(req):
    if req.run_id not in _branch_records:
        raise HTTPException(410,"记录已过期，请重新运行本方案")
    settings, states, times = _branch_records[req.run_id]
    if req.index>=len(times):
        raise HTTPException(422,"游标超出记录范围")
    start=float(times[req.index])
    trials=[]
    def metrics(adm,y):
        h=adm._calc_ph(*(float(y[i]) for i in (10,36,35,34,33,32,31,29,30)),adm._inhib_params["K_w"])
        values=(float(-np.log10(h)),float(sum(y[3:7])),float(adm.calc_gas(*map(float,y[37:41]))[1]))
        if not all(np.isfinite(values)):
            raise ValueError("分支指标无效，无法判定补救效果")
        return dict(zip(("ph","acids","ch4"),values))
    for factor in (1.0,0.8,0.6,0.4):
        plant,_,flows=build_plant(settings)
        adm=plant.components["main_digester"].adm1
        if settings.temp_step_day is not None and start>round(settings.temp_step_day/settings.dt)*settings.dt:
            adm.T_ad+=settings.temp_step_delta_c
        y=states[req.index].copy()
        adm.create_influent([q*factor for q in flows],0)
        # Split at 48 h so the last-day trend starts at an actual solver state.
        _,early,_=steptrace._step_scipy(adm,y,start,start+2,1e-6,1e-8,0.1)
        _,late,_=steptrace._step_scipy(adm,early[-1],start+2,start+3,1e-6,1e-8,0.1)
        last_day=[metrics(adm,v) for v in [early[-1],*late]]
        first,end=last_day[0],last_day[-1]
        minimum=min(p["ph"] for p in last_day)
        trials.append(dict(factor=factor,**end,min_last_ph=minimum,
            meets=minimum>=6.5 and end["acids"]<=first["acids"] and end["ph"]>=first["ph"],
            feed=[dict(substrate_id=f.substrate_id,q=f.q*factor) for f in settings.feed],
            deferred=sum(flows)*(1-factor)*3))
    chosen=next((i for i,p in enumerate(trials) if p["meets"]),None)
    return dict(trials=trials,chosen=chosen,control=trials[0],reduced=trials[1],deferred=trials[1]["deferred"])


@app.post("/api/stationmaster/trial")
def station_trial(req: TrialRequest):
    return _serial(_trial,req)


# ---------------------------------------------------------------------------
# Predictive warning + pre-emptive correction
#
# From the current digester state, integrate forward and look for the first
# low-pH / acid-rise warning *before* it happens. If a warning is predicted,
# test reduced feed rates (and their latest safe start time) and return the
# least aggressive plan that keeps the model out of warning for the horizon.
# ---------------------------------------------------------------------------

class ForecastRequest(BaseModel):
    run_id: str = Field(max_length=32)
    index: int = Field(ge=0)
    horizon_days: float = Field(default=7.0, ge=1.0, le=14.0)
    feed_factor: float = Field(default=1.0, ge=0.5, le=1.2)
    temp_delta_c: float = Field(default=0.0, ge=-3.0, le=3.0)
    perturb_days: float = Field(default=1.0, ge=0.0, le=3.0)


_FC_STEP = 0.5
_FC_WARN_PH = 6.5
_FC_FACTORS = (0.9, 0.8, 0.7, 0.6, 0.5)
_FC_DELAYS = (0.0, 0.5, 1.0, 1.5, 2.0)


def _fc_metrics(adm, y) -> dict:
    h = adm._calc_ph(*(float(y[i]) for i in (10, 36, 35, 34, 33, 32, 31, 29, 30)), adm._inhib_params["K_w"])
    ph = float(-np.log10(h))
    acids = float(sum(y[3:7]))
    if not (np.isfinite(ph) and np.isfinite(acids)):
        raise ValueError("预测指标无效")
    return {"ph": ph, "acids": acids}


def _fc_detect(points) -> dict | None:
    """Earliest risk/watch sample using the same thresholds as acid-watch.js."""
    for day, m in points:
        if m["ph"] < _FC_WARN_PH:
            return {"kind": "risk", "day": round(day, 2), "ph": round(m["ph"], 3),
                    "acids": round(m["acids"], 3), "dp": None, "da": None}
        ref = None
        for d0, m0 in points:
            if d0 <= day - 1.0 + 1e-9:
                ref = (d0, m0)
        if ref and (day - ref[0]) <= 1.5 + 1e-9:
            dp = m["ph"] - ref[1]["ph"]
            da = m["acids"] - ref[1]["acids"]
            if dp <= -0.15 and da >= 0.05:
                return {"kind": "watch", "day": round(day, 2), "ph": round(m["ph"], 3),
                        "acids": round(m["acids"], 3), "dp": round(dp, 3), "da": round(da, 3)}
    return None


def _fc_sim(settings, y0, start, flows, base_temp, horizon, feed_factor, feed_delay,
            perturb_factor, perturb_days, temp_delta_c):
    plant, _, _ = build_plant(settings)
    adm = plant.components["main_digester"].adm1
    adm.T_ad = float(base_temp)
    y = np.asarray(y0, dtype=float).copy()
    t = float(start)
    points = [(0.0, _fc_metrics(adm, y))]
    while t < start + horizon - 1e-9:
        dt = min(_FC_STEP, start + horizon - t)
        elapsed = t - start
        perturb = perturb_factor if elapsed < perturb_days - 1e-9 else 1.0
        adm.T_ad = float(base_temp) + (temp_delta_c if elapsed < perturb_days - 1e-9 else 0.0)
        action = feed_factor if elapsed >= feed_delay - 1e-9 else 1.0
        adm.create_influent([q * perturb * action for q in flows], 0)
        _, ys, _ = steptrace._step_scipy(adm, y, t, t + dt, 1e-6, 1e-8, 0.1)
        y = np.asarray(ys[-1], dtype=float)
        t += dt
        points.append((t - start, _fc_metrics(adm, y)))
    return points


def _fc_summary(points) -> dict:
    best = min(points, key=lambda p: p[1]["ph"])
    return {
        "min_ph": round(best[1]["ph"], 3),
        "min_ph_day": round(best[0], 2),
        "series": [{"d": round(d, 2), "ph": round(m["ph"], 3), "acids": round(m["acids"], 3)}
                   for d, m in points],
    }


def _forecast(req: ForecastRequest):
    if req.run_id not in _branch_records:
        raise HTTPException(410, "记录已过期，请重新运行本方案")
    settings, states, times = _branch_records[req.run_id]
    if req.index >= len(times):
        raise HTTPException(422, "游标超出记录范围")
    start = float(times[req.index])
    y0 = states[req.index]
    plant, _, flows = build_plant(settings)
    adm = plant.components["main_digester"].adm1
    base_temp = float(adm.T_ad)
    if settings.temp_step_day is not None and start > round(settings.temp_step_day / settings.dt) * settings.dt:
        base_temp += settings.temp_step_delta_c
    current = _fc_metrics(adm, np.asarray(y0, dtype=float))

    def simulate(feed_factor, feed_delay=0.0):
        return _fc_sim(settings, y0, start, flows, base_temp, req.horizon_days,
                       feed_factor, feed_delay, req.feed_factor,
                       req.perturb_days, req.temp_delta_c)

    base_points = simulate(1.0, 0.0)
    base_warning = _fc_detect(base_points)
    base_summary = _fc_summary(base_points)

    alternatives = []
    for factor in _FC_FACTORS:
        points = simulate(factor, 0.0)
        warning = _fc_detect(points)
        summary = _fc_summary(points)
        alternatives.append({
            "factor": factor,
            "safe": warning is None,
            "warning": warning,
            "min_ph": summary["min_ph"],
            "min_ph_day": summary["min_ph_day"],
        })

    remediation = None
    message = ""
    if base_warning is None:
        message = (f"未来 {req.horizon_days:g} 天（模型第 {start:.1f}–{start + req.horizon_days:.1f} 天）"
                   f"未预测到酸化预警；预计最低 pH {base_summary['min_ph']:.3f}"
                   f"（从现在起第 {base_summary['min_ph_day']:g} 天）。")
    else:
        warn_abs = start + base_warning["day"]
        safe = [a for a in alternatives if a["safe"]]
        if not safe:
            message = ("预测到酸化预警，但即使立即把进料降到 50% 仍未能完全避开；"
                       "建议立即减量/停料并核对现场数据。")
        else:
            chosen = max(safe, key=lambda a: a["factor"])
            delays = []
            for delay in _FC_DELAYS:
                points = simulate(chosen["factor"], delay)
                warning = _fc_detect(points)
                summary = _fc_summary(points)
                delays.append({
                    "delay": delay,
                    "safe": warning is None,
                    "warning": warning,
                    "min_ph": summary["min_ph"],
                })
            safe_delays = [d for d in delays if d["safe"]]
            latest = max(safe_delays, key=lambda d: d["delay"]) if safe_delays else None
            chosen_points = simulate(chosen["factor"], latest["delay"] if latest else 0.0)
            chosen_summary = _fc_summary(chosen_points)
            deferred = float(sum(flows)) * (1.0 - chosen["factor"]) * max(
                0.0, req.horizon_days - (latest["delay"] if latest else 0.0))
            remediation = {
                "feed_factor": chosen["factor"],
                "feed": [{"substrate_id": f.substrate_id, "q": round(f.q * chosen["factor"], 2)}
                         for f in settings.feed],
                "latest_start_days": (latest["delay"] if latest else None),
                "latest_start_day": (round(start + latest["delay"], 2) if latest else None),
                "deferred_m3": round(deferred, 2),
                "safe": True,
                "series": chosen_summary["series"],
                "min_ph": chosen_summary["min_ph"],
            }
            message = (
                f"当前第 {start:.1f} 天，pH {current['ph']:.3f}；预计约 {base_warning['day']:g} 天后"
                f"（模型第 {warn_abs:.1f} 天）出现{'低 pH 预警' if base_warning['kind'] == 'risk' else '酸化趋势提醒'}，"
                f"窗口最低 pH {base_summary['min_ph']:.3f}。建议现在把进料降到约 {chosen['factor'] * 100:.0f}%；"
                + (f"最晚可在模型第 {start + latest['delay']:.1f} 天（约 {latest['delay']:g} 天后）启动，"
                   if latest else "需立即启动，")
                + f"预计本窗口少处理约 {deferred:.1f} m³，可避开该预警。"
            )

    return {
        "ok": True,
        "now": {"day": round(start, 2), "ph": round(current["ph"], 3), "acids": round(current["acids"], 3)},
        "horizon_days": req.horizon_days,
        "perturbation": {
            "feed_factor": req.feed_factor,
            "temp_delta_c": req.temp_delta_c,
            "days": req.perturb_days,
        },
        "forecast": {"warning": base_warning, **base_summary},
        "remediation": remediation,
        "alternatives": alternatives,
        "message": message,
    }


@app.post("/api/stationmaster/forecast")
def station_forecast(req: ForecastRequest):
    return _serial(_forecast, req)



@app.get("/api/stationmaster/settings")
def stationmaster_settings() -> dict:
    """Public view of the one-time language-model configuration (never the key)."""
    return _sm_public_settings()


@app.post("/api/stationmaster/settings")
def stationmaster_settings_save(req: StationSettings) -> dict:
    """Validate and persist the DeepSeek key once, in the local git-ignored file."""
    current = _sm_settings()
    key = (req.api_key or "").strip() or current["api_key"]
    if not key:
        raise HTTPException(400, "请输入 DeepSeek API Key")
    base = (req.base_url or current["base_url"] or SM_DEFAULT_BASE).strip()
    model = (req.model or current["model"] or SM_DEFAULT_MODEL).strip()
    _sm_validate_base(base)
    problem = _sm_probe_cloud(base, model, key)
    if problem:
        raise HTTPException(400, problem)
    payload = {
        "base_url": base,
        "model": model,
        "api_key": key,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    try:
        SM_CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(SM_CONFIG_PATH, 0o600)
        except OSError:
            pass
    except OSError as exc:
        raise HTTPException(500, f"无法写入本机配置：{exc}") from exc
    _LOG.info("stationmaster settings saved to local file")
    return _sm_public_settings()


@app.delete("/api/stationmaster/settings")
def stationmaster_settings_clear() -> dict:
    """Forget the saved key (environment variables, if present, still win)."""
    try:
        SM_CONFIG_PATH.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise HTTPException(500, f"无法删除本机配置：{exc}") from exc
    return _sm_public_settings()


@app.post("/api/stationmaster")
def stationmaster(req: StationQuestion) -> dict:
    settings = _sm_settings()
    cloud = bool(settings["api_key"] and settings["base_url"] and settings["model"])
    ollama_model = os.getenv("STATIONMASTER_OLLAMA_MODEL")
    if not cloud and not ollama_model:
        raise HTTPException(
            503,
            "站长尚未连接语言模型：打开站长面板的「连接 DeepSeek」，粘贴一次 API Key 即可（只保存在本机）。",
        )
    context = (req.context or "").strip()[:12000]
    history_lines = []
    for turn in (req.history or [])[-4:]:
        if not isinstance(turn, dict):
            continue
        question = str(turn.get("q", ""))[:300]
        answer = str(turn.get("a", ""))[:600]
        if question or answer:
            history_lines.append(f"问：{question}\n答：{answer}")
    user = (
        "【现场资料 · 模型仿真】\n" + (context or "（无）") +
        "\n\n【最近对话】\n" + ("\n".join(history_lines) if history_lines else "（无）") +
        "\n\n【本次问题】\n" + req.question.strip()
    )
    messages = [
        {"role": "system", "content": SM_SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    if cloud:
        answer = _sm_call_cloud(settings, messages)
        return {"answer": answer, "model": settings["model"], "source": "cloud"}
    answer = _sm_call_ollama(ollama_model, messages)
    return {"answer": answer, "model": ollama_model, "source": "ollama"}


@app.get("/trace")
def trace_page() -> FileResponse:
    """Serve the full-screen computation-trace visualizer."""
    return FileResponse(STATIC_DIR / "trace.html")


class TracesRequest(TraceRequest):
    """Three solver channels for the same scenario."""

    max_points: int = Field(default=900, ge=100, le=3000)


#: The three channels compared side by side. torch is deliberately absent: it is
#: an alternative *derivative* backend, not a separate stepper, so it would take
#: the same BDF steps and add 2.5 GB for a near-identical third ring.
TRACE_CHANNELS: list[tuple[str, str, str]] = [
    ("scipy", "BDF", "scipy · BDF"),
    ("scipy", "LSODA", "scipy · LSODA"),
    ("adm1jl", "Rodas4P", "ADM1jl · Rodas4P"),
]


@app.post("/api/traces")
def trace_channels(req: TracesRequest) -> dict:
    """Record one step trace per solver channel, for the same plant."""
    if req.duration / req.dt > 4000:
        raise HTTPException(status_code=400, detail="时间点太多（duration/dt > 4000），请调大 dt。")

    try:
        return _serial(_traces_all, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.get("/system")
def system_page() -> FileResponse:
    """Serve the component-system view."""
    return FileResponse(STATIC_DIR / "system.html")


@app.get("/engine")
def engine_page() -> FileResponse:
    """Serve the solver-engine view (original renderer, real step trace)."""
    return FileResponse(STATIC_DIR / "engine.html")


@app.get("/api/system")
def system_data(days: float = 120.0) -> dict:
    """Simulate the modular two-stage plant and return graph + channel flows."""
    if days < 5.0 or days > 400.0:
        raise HTTPException(status_code=400, detail="天数需在 5–400 之间。")
    try:
        return _serial(system_flow.run, days=days, dt=1.0)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


def _warmup_julia(req: SimRequest) -> None:
    """Compile the Julia integration path before it is timed.

    Julia compiles on the first call (~6 s). Paying that here keeps the
    comparison honest: the reported speed-up is the steady-state one, and the
    user is told in the UI that the first comparison takes a while.
    """
    from pyadm1.core.adm1 import ADM1

    feed = [(item.substrate_id, float(item.q)) for item in req.feed if item.q > 0.0]
    if not feed:
        return
    ids = [f[0] for f in feed]
    flows = [f[1] for f in feed]
    feedstock = Feedstock(ids, feeding_freq=24, total_simtime=5.0)
    model = ADM1(
        feedstock,
        V_liq=req.v_liq,
        V_gas=req.v_gas,
        T_ad=req.temperature_c + 273.15,
    )
    model.create_influent(flows, 0)
    adm1_julia.warmup(model)


@app.post("/api/compare")
def compare(req: SimRequest) -> dict:
    """Run the same plant through both solvers and report time and deviation."""
    try:
        scipy_run, julia_run = _serial(_compare_runs, req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc

    return compare_summary(scipy_run, julia_run)


def compare_summary(scipy_run, julia_run):
    deviations = {}
    for key in ("q_gas", "q_ch4", "ph"):
        a = np.array([v for v in scipy_run["series"][key] if v is not None], dtype=float)
        b = np.array([v for v in julia_run["series"][key] if v is not None], dtype=float)
        n = min(a.size, b.size)
        if n == 0:
            deviations[key] = None
            continue
        denom = np.maximum(np.abs(a[:n]), 1e-9)
        deviations[key] = float(np.max(np.abs(a[:n] - b[:n]) / denom))

    return {
        "ok": True,
        "scipy": {"elapsed_s": scipy_run["elapsed_s"], "summary": scipy_run["summary"]},
        "adm1jl": {"elapsed_s": julia_run["elapsed_s"], "summary": julia_run["summary"]},
        "speedup": round(scipy_run["elapsed_s"] / max(julia_run["elapsed_s"], 1e-9), 2),
        "max_relative_deviation": deviations,
    }


# ---------------------------------------------------------------------------
# Calibration / estimation lab
# ---------------------------------------------------------------------------


class CalibrationRequest(BaseModel):
    """Which parameter to recover, and from what starting guess."""

    parameter: str = "k_hyd_ch"
    truth: float | None = None
    start: float | None = None
    days: int = Field(default=30, ge=5, le=90)
    method: str = "nelder_mead"
    max_iterations: int = Field(default=30, ge=5, le=200)


class EstimationRequest(BaseModel):
    """Twin-experiment window and how wrong the feed prior is."""

    hours: int = Field(default=12, ge=4, le=24)
    prior_scale: float = Field(default=0.6, ge=0.2, le=1.4)


@app.get("/calibration")
def calibration_page() -> FileResponse:
    """Serve the parameter-calibration view."""
    return FileResponse(STATIC_DIR / "calibration.html")


@app.get("/estimation")
def estimation_page() -> FileResponse:
    """Serve the state-estimation view."""
    return FileResponse(STATIC_DIR / "estimation.html")


@app.get("/api/lab/meta")
def lab_meta() -> dict:
    """Which parameters the calibration view may offer."""
    try:
        import lab
    except Exception as exc:  # pragma: no cover - depends on install state
        raise HTTPException(500, f"lab 模块不可用：{exc}") from exc
    return {
        "ok": True,
        "parameters": [{"id": k, **v} for k, v in lab.CALIBRATABLE.items()],
        "flows": lab.FLOWS,
        "substrates": lab.SUBS,
    }


@app.post("/api/calibration")
def run_calibration(req: CalibrationRequest) -> dict:
    """Recover one kinetic parameter from synthetic measurements."""
    try:
        import lab

        return _serial(
            lab.calibrate,
            parameter=req.parameter,
            truth=req.truth,
            start=req.start,
            days=req.days,
            method=req.method,
            max_iterations=req.max_iterations,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.post("/api/estimation")
def run_estimation(req: EstimationRequest) -> dict:
    """Run the twin-experiment UKF and return the trajectory."""
    try:
        import lab

        return _serial(lab.estimate, hours=req.hours, prior_scale=req.prior_scale)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"{type(exc).__name__}: {exc}") from exc


@app.get("/api/health")
def health() -> dict:
    """Liveness probe."""
    return {"ok": True}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="PyADM1ODE 可视化操作平台")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8848)
    args = parser.parse_args()

    import uvicorn

    print(f"\n  PyADM1ODE 可视化平台  →  http://{args.host}:{args.port}\n")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
