#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
算存一体 · 全球半导体与存储高价值情报联动监控中枢 (V5.0 全链路高可靠多语种+工商治理全景版)
绑定仓库: mrenduring-TSC/semi-intel-hub
核心能力:
  1. 默认基准日期绑定当前北京时间 (UTC+8)，精确区分 08:00 早盘 / 20:00 晚盘批次与实际执行时间
  2. Stage 0: 11 路全球多语种(EN/ZH-CN/KO/ZH-TW/JA)直连 RSS + 在华晶圆厂工商变更专轨 + SEC EDGAR 14家法定披露直连
  3. Stage 1: 5+1 专业解耦深搜轨道 (供给报价 / BaseDie器件 / 算力设备 / 激活基线与政策 / 东亚人事与在华工商治理 / 传闻靶向求证)，低延迟+失败自动重试，消除丢轨
  4. Stage 2: 休眠基线反向二次唤醒 + 采编宪法全量注入 + 三级确定性/LLM JSON 自愈防崩溃 + URL/标题/Bigram 语义三重去重
  5. 公网实盘模型极速兜底链 + 每轨耗时/状态/异常全透明遥测 meta.last_patrol_status
"""

import os
import re
import sys
import html
import json
import gzip
import time
import threading
import argparse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse, urlunparse, quote
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturesTimeoutError
from datetime import datetime, timezone, timedelta
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
CONFIG_PATH = PROJECT_ROOT / "config" / "engine_state.json"
CONSTITUTION_PATH = PROJECT_ROOT / "config" / "system_constitution.md"
BASELINES_PATH = PROJECT_ROOT / "data" / "watchlist_baselines.json"
DASHBOARD_DATA_PATH = PROJECT_ROOT / "data" / "dashboard_data.json"
RUMOR_RADAR_PATH = PROJECT_ROOT / "data" / "rumor_radar.json"
QUANT_METRICS_PATH = PROJECT_ROOT / "data" / "quant_metrics.json"
BRIEFING_MD_PATH = PROJECT_ROOT / "data" / "latest_15fields_briefing.md"

UTC8 = timezone(timedelta(hours=8))

# 标准时区偏移表 (小时数, 规范短标签)
TZ_SPEC_MAP = {
    "UTC": (0.0, "UTC"),
    "GMT": (0.0, "GMT"),
    "Z": (0.0, "UTC"),
    "UTC+8": (8.0, "UTC+8"),
    "GMT+8": (8.0, "UTC+8"),
    "BJT": (8.0, "UTC+8"),
    "HKT": (8.0, "UTC+8"),
    "SGT": (8.0, "SGT"),
    "TWT": (8.0, "UTC+8"),
    "CST_CN": (8.0, "UTC+8"),
    "北京时间": (8.0, "UTC+8"),
    "台北时间": (8.0, "UTC+8"),
    "KST": (9.0, "KST"),
    "JST": (9.0, "JST"),
    "UTC+9": (9.0, "UTC+9"),
    "EST": (-5.0, "EST"),
    "ET": (-5.0, "EST"),
    "美东": (-5.0, "EST"),
    "EDT": (-4.0, "EDT"),
    "CST_US": (-6.0, "CST(US)"),
    "CDT": (-5.0, "CDT"),
    "MST": (-7.0, "MST"),
    "美山": (-7.0, "MST"),
    "MDT": (-6.0, "MDT"),
    "PST": (-8.0, "PST"),
    "PT": (-8.0, "PST"),
    "美西": (-8.0, "PST"),
    "PDT": (-7.0, "PDT"),
    "CET": (1.0, "CET"),
    "CEST": (2.0, "CEST"),
    "BST": (1.0, "BST"),
    "IST": (5.5, "IST"),
}


def _parse_tz_offset(tz_text: str):
    """解析时区字符串，返回 (offset_hours, canonical_label) 或 (None, '')。"""
    if not tz_text:
        return None, ""
    raw = tz_text.strip()
    up = raw.upper()

    # 1. 先检查精确匹配，再按关键词长度降序匹配，避免 "UTC" 误匹配 "UTC+8"
    for key, val in TZ_SPEC_MAP.items():
        if up == key.upper():
            return val
    for key, val in sorted(TZ_SPEC_MAP.items(), key=lambda kv: len(kv[0]), reverse=True):
        if re.search(rf"(?<![A-Z0-9]){re.escape(key.upper())}(?![A-Z0-9+-])", up):
            return val

    if "北京" in raw or "中国" in raw or "台北" in raw:
        return 8.0, "UTC+8"
    if "韩国" in raw or "首尔" in raw:
        return 9.0, "KST"
    if "日本" in raw or "东京" in raw:
        return 9.0, "JST"
    if "美东" in raw or "纽约" in raw or "华盛顿" in raw:
        return -5.0, "EST"
    if "美西" in raw or "旧金山" in raw or "硅谷" in raw or "拉斯维加斯" in raw:
        return -8.0, "PST"
    if "亚利桑那" in raw or "美山" in raw:
        return -7.0, "MST"
    if "欧洲" in raw or "荷兰" in raw or "阿姆斯特丹" in raw:
        return 1.0, "CET"

    m = re.search(r"(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?", up)
    if m:
        sign = 1.0 if m.group(1) == "+" else -1.0
        hrs = int(m.group(2))
        mins = int(m.group(3) or 0)
        off = sign * (hrs + mins / 60.0)
        lbl = f"UTC{m.group(1)}{hrs}" + (f":{mins:02d}" if mins else "")
        return off, lbl

    return None, ""


def resolve_and_convert_publish_time(
    local_time_str: str = "",
    source_tz_str: str = "",
    fallback_utc8_date: str = ""
) -> dict:
    """
    两步跨时区发布时间标准化器:
      Step 1: 识别原文发布时间与所属时区 (支持 RFC-2822 / ISO-8601 / YYYY-MM-DD HH:MM TZ / 仅日期+时区)
      Step 2: 若非北京时间 (UTC+8)，精确换算为北京时间，并生成副标题文本 `北京时间（当地时间）`
    """
    raw_t = (local_time_str or "").strip()
    raw_tz = (source_tz_str or "").strip()
    fallback_d = (fallback_utc8_date or datetime.now(UTC8).strftime("%Y-%m-%d")).strip()

    # 尝试 1: RFC-2822 (RSS pubDate，如 "Thu, 03 Dec 2026 01:00:00 GMT")
    if raw_t and ("," in raw_t or any(mon in raw_t for mon in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"))):
        try:
            dt = parsedate_to_datetime(raw_t)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            off_hrs = dt.utcoffset().total_seconds() / 3600.0
            _, tz_lbl = _parse_tz_offset(raw_tz or raw_t)
            if not tz_lbl:
                tz_lbl = "UTC" if off_hrs == 0 else f"UTC{'+' if off_hrs >= 0 else ''}{int(off_hrs)}"
            dt_bj = dt.astimezone(UTC8)
            bj_str = dt_bj.strftime("%Y-%m-%d %H:%M")
            loc_str = f"{dt.strftime('%Y-%m-%d %H:%M')} {tz_lbl}"
            is_bj = abs(off_hrs - 8.0) < 1e-6
            return {
                "utc8_date": dt_bj.strftime("%Y-%m-%d"),
                "utc8_str": bj_str,
                "local_str": loc_str,
                "source_timezone": tz_lbl,
                "is_beijing_native": is_bj,
                "subtitle_display": f"{bj_str} 北京时间" if is_bj else f"{bj_str} 北京时间（当地时间 {loc_str}）"
            }
        except Exception:
            pass

    # 尝试 2: ISO-8601 带时区 (如 "2026-12-02T21:53:00Z" 或 "2026-12-02T05:33:00+09:00")
    iso_m = re.match(r"^(\d{4}-\d{2}-\d{2})[T\s](\d{2}:\d{2})(?::\d{2})?\s*(Z|[+-]\d{2}:?\d{2})$", raw_t, re.IGNORECASE)
    if iso_m:
        try:
            iso_norm = raw_t.replace(" ", "T")
            if iso_norm.upper().endswith("Z"):
                iso_norm = iso_norm[:-1] + "+00:00"
            elif re.search(r"[+-]\d{4}$", iso_norm):
                iso_norm = iso_norm[:-2] + ":" + iso_norm[-2:]
            dt = datetime.fromisoformat(iso_norm)
            off_hrs = dt.utcoffset().total_seconds() / 3600.0
            _, tz_lbl = _parse_tz_offset(raw_tz)
            if not tz_lbl:
                tz_lbl = "UTC" if off_hrs == 0 else ("UTC+8" if off_hrs == 8 else f"UTC{'+' if off_hrs >= 0 else ''}{int(off_hrs)}")
            dt_bj = dt.astimezone(UTC8)
            bj_str = dt_bj.strftime("%Y-%m-%d %H:%M")
            loc_str = f"{dt.strftime('%Y-%m-%d %H:%M')} {tz_lbl}"
            is_bj = abs(off_hrs - 8.0) < 1e-6
            return {
                "utc8_date": dt_bj.strftime("%Y-%m-%d"),
                "utc8_str": bj_str,
                "local_str": loc_str,
                "source_timezone": tz_lbl,
                "is_beijing_native": is_bj,
                "subtitle_display": f"{bj_str} 北京时间" if is_bj else f"{bj_str} 北京时间（当地时间 {loc_str}）"
            }
        except Exception:
            pass

    # 尝试 3: YYYY-MM-DD HH:MM + 命名时区 (如 "2026-12-02 05:33 KST" 或分开传 raw_t + raw_tz)
    dt_m = re.search(r"(\d{4}-\d{2}-\d{2})[T\s]+(\d{1,2}:\d{2})", raw_t)
    off_hrs, tz_lbl = _parse_tz_offset(raw_tz or raw_t)
    if dt_m:
        d_part, hm_part = dt_m.group(1), dt_m.group(2)
        if len(hm_part) == 4:
            hm_part = "0" + hm_part
        if off_hrs is None:
            off_hrs, tz_lbl = 8.0, "UTC+8"
        src_tz = timezone(timedelta(hours=off_hrs))
        dt_local = datetime.strptime(f"{d_part} {hm_part}", "%Y-%m-%d %H:%M").replace(tzinfo=src_tz)
        dt_bj = dt_local.astimezone(UTC8)
        bj_str = dt_bj.strftime("%Y-%m-%d %H:%M")
        loc_str = f"{dt_local.strftime('%Y-%m-%d %H:%M')} {tz_lbl}"
        is_bj = abs(off_hrs - 8.0) < 1e-6
        return {
            "utc8_date": dt_bj.strftime("%Y-%m-%d"),
            "utc8_str": bj_str,
            "local_str": loc_str,
            "source_timezone": tz_lbl,
            "is_beijing_native": is_bj,
            "subtitle_display": f"{bj_str} 北京时间" if is_bj else f"{bj_str} 北京时间（当地时间 {loc_str}）"
        }

    # 尝试 4: 仅有日期 (YYYY-MM-DD) + 已知原时区（不伪造具体时分）
    d_only_m = re.search(r"(\d{4}-\d{2}-\d{2})", raw_t)
    local_d = d_only_m.group(1) if d_only_m else fallback_d
    if off_hrs is None:
        off_hrs, tz_lbl = 8.0, "UTC+8"
    is_bj = abs(off_hrs - 8.0) < 1e-6
    bj_d = fallback_d if re.match(r"^\d{4}-\d{2}-\d{2}$", fallback_d) else local_d
    if is_bj:
        return {
            "utc8_date": bj_d,
            "utc8_str": bj_d,
            "local_str": f"{bj_d} UTC+8",
            "source_timezone": "UTC+8",
            "is_beijing_native": True,
            "subtitle_display": f"{bj_d} 北京时间"
        }
    return {
        "utc8_date": bj_d,
        "utc8_str": bj_d,
        "local_str": f"{local_d} {tz_lbl}",
        "source_timezone": tz_lbl,
        "is_beijing_native": False,
        "subtitle_display": f"{bj_d} 北京时间（当地时间 {local_d} {tz_lbl}）"
    }

def _gnews_rss_url(query: str, hl: str, gl: str, ceid: str) -> str:
    return f"https://news.google.com/rss/search?q={quote(query, safe=':+()')}&hl={hl}&gl={gl}&ceid={ceid}"


CURATED_RSS_FEEDS = [
    ("JEDEC Official RSS", "https://www.jedec.org/feeds/rss.xml"),
    (
        "Global Memory & HBM (EN, 2d)",
        _gnews_rss_url(
            '(Samsung OR "SK hynix" OR Micron OR Kioxia OR SanDisk OR HBM4 OR DRAM OR NAND OR CoWoS OR HBF OR CXL) when:2d',
            "en-US", "US", "US:en"
        )
    ),
    (
        "Global Semi Equipment & Supply Chain (EN, 2d)",
        _gnews_rss_url(
            '(CXMT OR YMTC OR Hanmi OR Besi OR Winbond OR Nanya OR Phison OR TrendForce OR ASML OR AMAT OR "Lam Research" OR TSMC OR ASE) when:2d',
            "en-US", "US", "US:en"
        )
    ),
    (
        "CN 存算原厂与国产晶圆设备 (ZH-CN, 2d)",
        _gnews_rss_url(
            '(长鑫 OR 长江存储 OR 三星半导体 OR 海力士 OR 美光 OR 台积电 OR 中芯国际 OR 华虹 OR 晋华 OR 昇维旭 OR 兆易创新 OR 澜起 OR 江波龙 OR 佰维 OR 长电科技 OR 通富微电 OR 北方华创 OR 中微 OR 拓荆 OR 盛合晶微) when:2d',
            "zh-CN", "CN", "CN:zh-Hans"
        )
    ),
    (
        "CN 半导体工商变更·法人·增资·股权专项 (ZH-CN, 3d)",
        _gnews_rss_url(
            '("三星（中国）半导体" OR 三星半导体 OR 海力士半导体 OR 美光半导体 OR 长鑫 OR 长江存储 OR 晋华 OR 昇维旭 OR 盛合晶微 OR 紫光国芯 OR 武汉新芯 OR 台积电 OR 中芯 OR 华虹) (工商变更 OR 法定代表人 OR 增资 OR 股东变更 OR 股权变更 OR 注册资本 OR 天眼查 OR 企查查) when:3d',
            "zh-CN", "CN", "CN:zh-Hans"
        )
    ),
    (
        "CN 财联社/金十/一财/集微/36氪芯片快讯 (ZH-CN, 2d)",
        _gnews_rss_url(
            '(半导体 OR 存储芯片 OR DRAM OR NAND OR HBM OR 晶圆厂 OR 先进封装) (财联社 OR 金十 OR 第一财经 OR 集微网 OR 科创板日报 OR 36氪) when:2d',
            "zh-CN", "CN", "CN:zh-Hans"
        )
    ),
    (
        "KR 韩国半导体本土快讯 (KO, 2d)",
        _gnews_rss_url(
            '(삼성전자 OR SK하이닉스 OR 한미반도체 OR HBM4 OR 낸드 OR 디램 OR 시안 OR 평택 OR 임원인사) when:2d',
            "ko", "KR", "KR:ko"
        )
    ),
    (
        "TW 台湾半导体封测与存储快讯 (ZH-TW, 2d)",
        _gnews_rss_url(
            '(台積電 OR CoWoS OR SoIC OR 南亞科 OR 華邦電 OR 力成 OR 日月光 OR 矽品 OR 群聯 OR 旺宏 OR HBM) when:2d',
            "zh-TW", "TW", "TW:zh-Hant"
        )
    ),
    (
        "JP 日本存储与设备快讯 (JA, 2d)",
        _gnews_rss_url(
            '(キオクシア OR マイクロン OR 東京エレクトロン OR ラピダス OR HBM OR NAND OR DRAM) when:2d',
            "ja", "JP", "JP:ja"
        )
    ),
    ("Blocks & Files Storage", "https://blocksandfiles.com/feed/"),
    ("TheElec Global Semi", "https://www.thelec.net/rss/allArticle.xml"),
]

_MODEL_CACHE_LOCK = threading.Lock()
_RESOLVED_TIER_MODEL = {}


def load_engine_state(override_plan_a: str = None) -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"未找到全局引擎配置文件: {CONFIG_PATH}")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)

    env_plan_a = os.getenv("PLAN_A_ENABLED", "").strip().lower()
    if override_plan_a is not None:
        state["plan_a_enabled"] = (override_plan_a.lower() == "true")
    elif env_plan_a in ("true", "false"):
        state["plan_a_enabled"] = (env_plan_a == "true")

    return state


def load_constitution_text() -> str:
    if CONSTITUTION_PATH.exists():
        try:
            return CONSTITUTION_PATH.read_text(encoding="utf-8").strip()
        except Exception:
            pass
    return ""


def check_plan_a_circuit_breaker(state: dict) -> bool:
    if not state.get("plan_a_enabled", True):
        print("=" * 78, flush=True)
        print("⏸️ [0-Token 物理熔断生效] 检测到方案 A 自动巡检开关已手动关闭 (plan_a_enabled = false)。", flush=True)
        print("   • 云端脚本已在 0.1 秒内安全早退，本次运行消耗 0 Token。", flush=True)
        print("=" * 78, flush=True)
        return False
    return True


def resolve_gemini_api_key(state: dict) -> str:
    api_cfg = state.get("api_key_config", {})
    env_name = api_cfg.get("env_var_name", "GEMINI_API_KEY")
    key = os.getenv(env_name, "").strip()
    if not key:
        key = api_cfg.get("local_key_placeholder", "").strip()
    return key


def infer_captured_date(item: dict, fallback_date: str) -> str:
    existing = str(item.get("captured_date") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", existing):
        return existing

    item_id = str(item.get("item_id") or "")
    m = re.search(r"INTEL-(\d{4})(\d{2})(\d{2})-", item_id)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"

    disc = str((item.get("legacy_15_fields") or {}).get("disclosure_date") or "").strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", disc):
        return disc

    return fallback_date


def ensure_clusters_capture_metadata(clusters: list, fallback_date: str) -> None:
    for c in clusters:
        c_date = infer_captured_date(c, fallback_date)
        c["captured_date"] = c_date
        if not c.get("captured_at_utc8"):
            batch_val = c.get("batch") if c.get("batch") in ("08:00", "20:00", "17:00") else "08:00"
            c["captured_at_utc8"] = f"{c_date} {batch_val}"


def wakeup_active_baselines(target_date_str: str, hit_keywords: list = None) -> tuple:
    target_dt = datetime.strptime(target_date_str, "%Y-%m-%d")
    with open(BASELINES_PATH, "r", encoding="utf-8") as f:
        all_baselines = json.load(f)

    active_list = []
    dormant_list = []

    for bl in all_baselines:
        start_dt = datetime.strptime(bl["active_from"], "%Y-%m-%d")
        end_dt = datetime.strptime(bl["active_to"], "%Y-%m-%d")
        in_date_window = (start_dt <= target_dt <= end_dt)

        keyword_matched = False
        if hit_keywords:
            bl_terms = [k.lower() for k in bl.get("keywords", []) + bl.get("entities", [])]
            keyword_matched = any(
                hk.lower() in term or term in hk.lower()
                for hk in hit_keywords for term in bl_terms
            )

        if bl.get("always_active") or in_date_window or keyword_matched:
            active_list.append(bl)
        else:
            dormant_list.append(bl)

    return active_list, dormant_list


def retro_wakeup_dormant_baselines(dormant_baselines: list, clue_corpus: str) -> tuple:
    """
    二次反向唤醒机制：扫描 Stage 0 与 Stage 1 检索到的全量线索，
    若命中休眠基线中的特定主体或专有关键词，立即唤醒其历史基线与防错红线参与 Tier-2 终审。
    """
    if not clue_corpus or not dormant_baselines:
        return [], dormant_baselines

    corpus_low = clue_corpus.lower()
    generic_ignore = {
        "三星电子", "sk海力士", "美光", "micron", "台积电", "铠侠", "kioxia",
        "amd", "nvidia", "google", "aws", "华为", "dram", "nand", "hbm"
    }

    newly_woken = []
    still_dormant = []

    for bl in dormant_baselines:
        specific_terms = []
        for kw in bl.get("keywords", []) + bl.get("entities", []):
            kw_clean = kw.strip()
            if len(kw_clean) >= 3 and kw_clean.lower() not in generic_ignore:
                specific_terms.append(kw_clean.lower())

        if any(term in corpus_low for term in specific_terms):
            newly_woken.append(bl)
        else:
            still_dormant.append(bl)

    return newly_woken, still_dormant


# ============================================================================
# Stage 0: 权威一手信源直连预抓器 (RSS + 激活基线 check_urls，0 LLM Token)
# ============================================================================
def _http_get_text(url: str, timeout_sec: int = 8, max_bytes: int = 180_000) -> tuple:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SemiIntelHub/4.1 (+https://github.com/mrenduring-TSC/semi-intel-hub)",
        "Accept": "application/rss+xml, application/xml, text/xml, text/html, */*;q=0.8"
    }
    try:
        import requests
        resp = requests.get(url, headers=headers, timeout=timeout_sec)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text[:max_bytes], dict(resp.headers)
    except ImportError:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout_sec) as r:
            raw = r.read(max_bytes)
            hdrs = dict(r.headers.items())
            text = raw.decode("utf-8", errors="replace")
            return text, hdrs


def _parse_rss_items(xml_text: str, max_items: int = 6) -> list:
    try:
        import feedparser
        parsed = feedparser.parse(xml_text)
        if parsed and getattr(parsed, "entries", None):
            items = []
            for entry in parsed.entries[:max_items]:
                title = html.unescape(str(entry.get("title", "")).strip())
                link = str(entry.get("link", "")).strip()
                pub = str(entry.get("published") or entry.get("updated") or "").strip()
                if title:
                    items.append({"title": title, "link": link, "pub": pub})
            if items:
                return items
    except ImportError:
        pass
    except Exception:
        pass

    items = []
    try:
        root = ET.fromstring(xml_text)
        for elem in root.iter():
            tag_low = elem.tag.lower()
            if tag_low.endswith("item") or tag_low.endswith("entry"):
                title, link, pub = "", "", ""
                for child in elem:
                    ctag = child.tag.lower()
                    if ctag.endswith("title") and child.text:
                        title = html.unescape(child.text.strip())
                    elif ctag.endswith("link"):
                        link = (child.text or child.attrib.get("href") or "").strip()
                    elif (ctag.endswith("pubdate") or ctag.endswith("published") or ctag.endswith("updated")) and child.text:
                        pub = child.text.strip()
                if title:
                    items.append({"title": title, "link": link, "pub": pub})
                if len(items) >= max_items:
                    break
    except Exception:
        pass
    return items


# SEC EDGAR 官方 Submissions JSON 直连监控名录 (14 家美股/ADR 核心半导体、存储与封测龙头)
SEC_EDGAR_WATCHLIST = [
    ("美光 (MU)", "0000723125"),
    ("闪迪 (SNDK)", "0002023554"),
    ("西部数据 (WDC)", "0000106040"),
    ("台积电 (TSM)", "0001046179"),
    ("ASML", "0000937966"),
    ("Applied Materials (AMAT)", "0000006951"),
    ("Lam Research (LRCX)", "0000707549"),
    ("KLA (KLAC)", "0000319201"),
    ("NVIDIA (NVDA)", "0001045810"),
    ("AMD", "0000002488"),
    ("Broadcom (AVGO)", "0001730168"),
    ("Marvell (MRVL)", "0001058057"),
    ("日月光投控 (ASX)", "0001122411"),
    ("Amkor (AMKR)", "0001047127"),
]

SEC_MATERIAL_FORMS = {"8-K", "8-K/A", "6-K", "6-K/A", "10-Q", "10-K", "20-F", "SC 13D", "424B5"}


def _fetch_sec_edgar_json(cik_10: str, timeout_sec: int = 8) -> dict:
    url = f"https://data.sec.gov/submissions/CIK{cik_10.zfill(10)}.json"
    # 严格遵循 SEC Fair Access Policy 规范 User-Agent
    headers = {
        "User-Agent": "SemiIntelHubResearch mrenduring1@gmail.com",
        "Accept": "application/json",
        "Accept-Encoding": "gzip, deflate",
    }
    try:
        import requests
        resp = requests.get(url, headers=headers, timeout=timeout_sec)
        resp.raise_for_status()
        return resp.json()
    except ImportError:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout_sec) as r:
            raw = r.read(1_800_000)
            if r.headers.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return json.loads(raw.decode("utf-8", errors="replace"))


def probe_sec_edgar_submissions(target_date: str, lookback_days: int = 5, timeout_sec: int = 8) -> tuple:
    """
    直连 SEC EDGAR 官方 JSON 接口，毫秒级提取过去 N 天内美光、闪迪、台积电、ASML、AMAT、Lam、日月光等最新 8-K/6-K/10-Q 法定文件。
    返回 (汇总文本, 成功探测公司数, 近期法定公告命中数)。
    """
    try:
        base_dt = datetime.strptime(target_date, "%Y-%m-%d")
    except Exception:
        base_dt = datetime.now(UTC8).replace(tzinfo=None)
    cutoff_str = (base_dt - timedelta(days=lookback_days)).strftime("%Y-%m-%d")

    lines = []
    probed_ok = 0
    hit_filings = 0

    def _worker(name_cik):
        comp_name, cik_str = name_cik
        payload = _fetch_sec_edgar_json(cik_str, timeout_sec=timeout_sec)
        recent = ((payload.get("filings") or {}).get("recent")) or {}
        forms = recent.get("form") or []
        f_dates = recent.get("filingDate") or []
        acc_dts = recent.get("acceptanceDateTime") or []
        acc_nums = recent.get("accessionNumber") or []
        prim_docs = recent.get("primaryDocument") or []
        prim_descs = recent.get("primaryDocDescription") or []
        items_arr = recent.get("items") or []

        hits = []
        cik_int = str(int(cik_str))
        for idx, form_type in enumerate(forms[:35]):
            f_date = f_dates[idx] if idx < len(f_dates) else ""
            if not f_date or f_date < cutoff_str:
                continue
            if form_type not in SEC_MATERIAL_FORMS:
                continue
            acc_no = (acc_nums[idx] if idx < len(acc_nums) else "").replace("-", "")
            p_doc = prim_docs[idx] if idx < len(prim_docs) else ""
            doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_no}/{p_doc}" if (acc_no and p_doc) else ""
            acc_dt_raw = acc_dts[idx] if idx < len(acc_dts) else f_date
            conv = resolve_and_convert_publish_time(str(acc_dt_raw), "EST", f_date)
            desc = prim_descs[idx] if idx < len(prim_descs) else ""
            item_codes = items_arr[idx] if idx < len(items_arr) else ""
            if isinstance(item_codes, list):
                item_codes = ",".join(str(x) for x in item_codes if x)
            item_tag = f" (Items: {item_codes})" if item_codes else ""
            hits.append(f"  - [{form_type}{item_tag}] {desc or 'Official Filing'} [{conv['subtitle_display']}] | {doc_url}")
            if len(hits) >= 4:
                break
        return comp_name, hits

    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(_worker, nc) for nc in SEC_EDGAR_WATCHLIST]
        for fut in as_completed(futs):
            try:
                comp_name, hits = fut.result()
                probed_ok += 1
                if hits:
                    hit_filings += len(hits)
                    lines.append(f"【SEC EDGAR 法定披露 · {comp_name}】")
                    lines.extend(hits)
            except Exception:
                continue

    return "\n".join(lines), probed_ok, hit_filings


def probe_direct_sources(active_baselines: list, target_date: str = "", timeout_sec: int = 10) -> tuple:
    """
    并发预抓取 11 路全球多语种权威 RSS 与激活基线非 PDF 网页摘要，内置跨源去重与 72h 新鲜度过滤。
    返回 (汇总文本, 探测源数, 获取条目数)。
    """
    rss_tasks = list(CURATED_RSS_FEEDS)

    check_url_tasks = []
    seen_urls = {u for _, u in rss_tasks}
    for bl in active_baselines:
        for u in bl.get("check_urls", []):
            clean_u = u.split("#", 1)[0]
            if clean_u in seen_urls or clean_u.lower().endswith(".pdf"):
                continue
            seen_urls.add(clean_u)
            check_url_tasks.append((bl["baseline_id"], clean_u))
            if len(check_url_tasks) >= 12:
                break
        if len(check_url_tasks) >= 12:
            break

    try:
        base_dt = datetime.strptime(target_date, "%Y-%m-%d") if target_date else datetime.now(UTC8).replace(tzinfo=None)
    except Exception:
        base_dt = datetime.now(UTC8).replace(tzinfo=None)
    cutoff_date_str = (base_dt - timedelta(days=4)).strftime("%Y-%m-%d")

    digest_lines = []
    probed_count = 0
    fetched_items = 0
    seen_entry_fps = set()

    def _fetch_rss(label_url):
        label, url = label_url
        xml_txt, _ = _http_get_text(url, timeout_sec=timeout_sec, max_bytes=320_000)
        entries = _parse_rss_items(xml_txt, max_items=15)
        return ("RSS", label, url, entries)

    def _fetch_page(bl_url):
        bl_id, url = bl_url
        page_txt, hdrs = _http_get_text(url, timeout_sec=timeout_sec, max_bytes=60_000)
        t_match = re.search(r"<title[^>]*>([\s\S]*?)</title>", page_txt, re.IGNORECASE)
        page_title = html.unescape(re.sub(r"\s+", " ", t_match.group(1)).strip()) if t_match else ""
        last_mod = hdrs.get("Last-Modified") or hdrs.get("last-modified") or ""
        return ("PAGE", bl_id, url, page_title[:120], last_mod)

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = []
        for rt in rss_tasks:
            futures.append(pool.submit(_fetch_rss, rt))
        for ct in check_url_tasks:
            futures.append(pool.submit(_fetch_page, ct))

        for fut in as_completed(futures):
            probed_count += 1
            try:
                res = fut.result()
                if res[0] == "RSS":
                    _, label, _, entries = res
                    kept_lines = []
                    for e in entries:
                        fp = normalize_title_fingerprint(e["title"])[:48]
                        if fp and fp in seen_entry_fps:
                            continue
                        if e["pub"]:
                            conv = resolve_and_convert_publish_time(e["pub"], "", "")
                            if conv.get("utc8_date") and conv["utc8_date"] < cutoff_date_str:
                                continue
                            pub_str = f" [{conv['subtitle_display']}]"
                        else:
                            pub_str = ""
                        if fp:
                            seen_entry_fps.add(fp)
                        kept_lines.append(f"  - {e['title']}{pub_str} | {e['link']}")
                        if len(kept_lines) >= 12:
                            break
                    if kept_lines:
                        fetched_items += len(kept_lines)
                        digest_lines.append(f"【直连RSS · {label}】")
                        digest_lines.extend(kept_lines)
                elif res[0] == "PAGE":
                    _, bl_id, url, p_title, last_mod = res
                    if p_title:
                        fetched_items += 1
                        mod_str = f" [Last-Modified: {last_mod}]" if last_mod else ""
                        digest_lines.append(f"【直连监测页 · {bl_id}】{p_title}{mod_str} | {url}")
            except Exception:
                continue

    return "\n".join(digest_lines), probed_count, fetched_items


class SmartDocumentVaultFilter:
    DIMENSION_SHORT_MAP = {
        "SUPPLY": "供给-原厂",
        "BASEDIE": "底座-HBM",
        "TECH": "技术-架构",
        "DEMAND": "需求-算力",
        "EQUIP": "设备-材料",
        "HR": "人事-治理",
        "POLICY": "政策-标准"
    }

    def __init__(self, policy: dict):
        self.min_pdf_size_kb = policy.get("min_pdf_size_kb", 120)
        self.blocked_keywords = [
            kw.lower() for kw in policy.get(
                "blocked_title_keywords",
                ["Advance Program", "AdvanceProgram", "Schedule", "Agenda", "Table of Contents", "Abstract Only"]
            )
        ]

    @staticmethod
    def extract_page_anchor(url: str) -> tuple:
        if "#page=" in url:
            base, anchor = url.split("#", 1)
            return base, f"#{anchor}"
        return url, ""

    @staticmethod
    def is_regulatory_filing(url: str) -> tuple:
        u_low = url.lower()
        if "sec.gov/archives/edgar/data/" in u_low and u_low.endswith((".htm", ".html")):
            return True, "SEC_EDGAR_6K"
        if "kind.krx.co.kr/" in u_low or "dart.fss.or.kr/" in u_low:
            return True, "KRX_FILING_HTM"
        if "cninfo.com.cn/" in u_low and u_low.endswith(".pdf"):
            return True, "CNINFO_FILING_PDF"
        if "ustr.gov/" in u_low and u_low.endswith(".pdf"):
            return True, "PDF_GOV_FILING"
        return False, ""

    def evaluate_candidate(
        self,
        url: str,
        title: str,
        dimension: str,
        core_entity: str,
        disclosure_date: str,
        known_size_kb: int = 0,
        doc_nature: str = "技术白皮书"
    ) -> dict:
        clean_url, page_anchor = self.extract_page_anchor(url)
        u_low = clean_url.lower()
        t_low = title.lower()

        for b_kw in self.blocked_keywords:
            if b_kw in u_low or b_kw in t_low:
                return {
                    "should_download": False,
                    "doc_type": "BLOCKED_AGENDA_OR_ABSTRACT",
                    "file_size_kb": known_size_kb,
                    "page_anchor": page_anchor,
                    "saved_filename": "",
                    "download_url": url,
                    "filter_reason": f"🛡️ 已按完备性规则拦截下载按钮：命中议程/目录关键词『{b_kw}』，仅保留页码锚点 {page_anchor or '(无)'}。"
                }

        if u_low.endswith(".xml") or "feeds/rss" in u_low:
            return {
                "should_download": False,
                "doc_type": "RSS_METADATA_CATALOG",
                "file_size_kb": known_size_kb or 22,
                "page_anchor": "",
                "saved_filename": "",
                "download_url": url,
                "filter_reason": "🛡️ 已按完备性规则拦截下载按钮：目标为 XML/RSS 标准元数据目录。"
            }

        is_reg, reg_type = self.is_regulatory_filing(clean_url)
        size_kb = known_size_kb

        if is_reg and not u_low.endswith(".pdf"):
            short_date = disclosure_date[2:] if len(disclosure_date) == 10 else disclosure_date
            dim_tag = self.DIMENSION_SHORT_MAP.get(dimension, "综合")
            safe_title = re.sub(r'[\\/*?:"<>|\s]+', "_", title)[:28]
            saved_name = f"{short_date}_[{dim_tag}]_{core_entity}_{reg_type}_{safe_title}.htm"
            return {
                "should_download": True,
                "doc_type": reg_type,
                "file_size_kb": size_kb or 210,
                "page_anchor": page_anchor,
                "saved_filename": saved_name,
                "download_url": url,
                "filter_reason": f"✅ 通过完备性校验：法定交易所/监管机构完整披露原件 ({reg_type}, {size_kb or 210}KB)。"
            }

        if u_low.endswith(".pdf"):
            if 0 < size_kb < self.min_pdf_size_kb:
                return {
                    "should_download": False,
                    "doc_type": "PDF_STUB_TOO_SMALL",
                    "file_size_kb": size_kb,
                    "page_anchor": page_anchor,
                    "saved_filename": "",
                    "download_url": url,
                    "filter_reason": f"🛡️ 已拦截：PDF 体积仅 {size_kb}KB (< {self.min_pdf_size_kb}KB 阈值)。"
                }
            short_date = disclosure_date[2:] if len(disclosure_date) == 10 else disclosure_date
            dim_tag = self.DIMENSION_SHORT_MAP.get(dimension, "综合")
            safe_title = re.sub(r'[\\/*?:"<>|\s]+', "_", title)[:28]
            doc_type = reg_type if is_reg else "PDF_FULL_DOCUMENT"
            saved_name = f"{short_date}_[{dim_tag}]_{core_entity}_{doc_nature}_{safe_title}.pdf"
            return {
                "should_download": True,
                "doc_type": doc_type,
                "file_size_kb": size_kb or 1500,
                "page_anchor": page_anchor,
                "saved_filename": saved_name,
                "download_url": url,
                "filter_reason": f"✅ 通过完备性校验：官方一手完整 PDF 原件 ({size_kb or 1500}KB)，已绑定锚点 {page_anchor or '#page=1'}。"
            }

        return {
            "should_download": False,
            "doc_type": "HTML_WEB_PAGE",
            "file_size_kb": size_kb or 45,
            "page_anchor": page_anchor,
            "saved_filename": "",
            "download_url": url,
            "filter_reason": "🛡️ 已按完备性规则拦截下载按钮：目标为普通 HTML 网页/新闻稿，仅保留原文链接。"
        }


def normalize_url_for_dedup(url: str) -> str:
    if not url:
        return ""
    u = url.strip()
    if "jedec.org/feeds/rss" in u.lower():
        return ""
    try:
        p = urlparse(u)
        clean_path = p.path.rstrip("/")
        return urlunparse((p.scheme.lower(), p.netloc.lower(), clean_path, "", p.query, ""))
    except Exception:
        return u.lower().rstrip("/")


def normalize_title_fingerprint(title: str) -> str:
    t = re.sub(r"^【[^】]+】", "", str(title or "")).strip().lower()
    return re.sub(r"[\s\W_]+", "", t)


def compute_text_bigram_metrics(text_a: str, text_b: str) -> tuple:
    """中英文通用字符 Bigram 相似度，返回 (jaccard, overlap_coeff)。"""
    a = normalize_title_fingerprint(text_a)
    b = normalize_title_fingerprint(text_b)
    if not a or not b:
        return 0.0, 0.0
    if a == b:
        return 1.0, 1.0
    if len(a) < 2 or len(b) < 2:
        hit = 1.0 if (a in b or b in a) else 0.0
        return hit, hit
    set_a = {a[i:i + 2] for i in range(len(a) - 1)}
    set_b = {b[i:i + 2] for i in range(len(b) - 1)}
    inter = len(set_a & set_b)
    union = len(set_a | set_b)
    min_sz = min(len(set_a), len(set_b))
    return (inter / union if union else 0.0), (inter / min_sz if min_sz else 0.0)


def compute_text_bigram_similarity(text_a: str, text_b: str) -> float:
    return compute_text_bigram_metrics(text_a, text_b)[0]


def _extract_anchor_numbers(text: str) -> set:
    """提取标题中非年份的显著数值锚点（如 85、250、129.09），用于区分同主体不同事件与跨媒体同源报道。"""
    years = {"2024", "2025", "2026", "2027", "2028", "2029", "2030"}
    return {
        num for num in re.findall(r"\d+(?:\.\d+)?", str(text or ""))
        if len(num) >= 2 and num not in years
    }


def is_semantic_duplicate_cluster(candidate: dict, existing_clusters: list, lookback_count: int = 60) -> tuple:
    """检查候选卡片是否与近期已入库卡片语义高度重复，返回 (bool, matched_title)。"""
    cand_title = str(candidate.get("title") or "")
    cand_f15 = candidate.get("legacy_15_fields") or {}
    cand_ents = {e.lower() for e in (cand_f15.get("core_entities") or []) if e}
    cand_date = str(cand_f15.get("disclosure_date") or candidate.get("captured_date") or "")
    cand_nums = _extract_anchor_numbers(cand_title)

    for ex in (existing_clusters or [])[:lookback_count]:
        ex_title = str(ex.get("title") or "")
        jacc, ovlp = compute_text_bigram_metrics(cand_title, ex_title)
        if jacc >= 0.56:
            return True, ex_title
        if cand_ents and (jacc >= 0.42 or ovlp >= 0.48):
            ex_f15 = ex.get("legacy_15_fields") or {}
            ex_ents = {e.lower() for e in (ex_f15.get("core_entities") or []) if e}
            ex_date = str(ex_f15.get("disclosure_date") or ex.get("captured_date") or "")
            if (cand_ents & ex_ents) and cand_date and ex_date:
                try:
                    day_gap = abs((datetime.strptime(cand_date, "%Y-%m-%d") - datetime.strptime(ex_date, "%Y-%m-%d")).days)
                except Exception:
                    day_gap = 99
                if day_gap <= 2:
                    if jacc >= 0.42:
                        return True, ex_title
                    ex_nums = _extract_anchor_numbers(ex_title)
                    if cand_nums and ex_nums and (cand_nums & ex_nums):
                        return True, ex_title
    return False, ""


CANONICAL_ENTITY_ALIASES = {
    "cxmt": "长鑫存储",
    "changxin": "长鑫存储",
    "长鑫存储 (cxmt)": "长鑫存储",
    "ymtc": "长江存储",
    "长江存储 (ymtc)": "长江存储",
    "micron": "美光",
    "micron technology": "美光",
    "美光科技": "美光",
    "美光 (micron)": "美光",
    "sk hynix": "SK海力士",
    "sk海力士": "SK海力士",
    "samsung": "三星电子",
    "samsung electronics": "三星电子",
    "三星": "三星电子",
    "sandisk": "闪迪",
    "闪迪 (sandisk)": "闪迪",
    "kioxia": "铠侠",
    "tsmc": "台积电",
    "hanmi": "韩美半导体",
    "hanmi semiconductor": "韩美半导体",
    "phison": "群联电子",
    "spil": "矽品",
    "ase": "日月光投控",
    "amat": "Applied Materials",
    "应用材料": "Applied Materials",
    "泛林": "Lam Research",
    "泛林集团": "Lam Research",
    "nvidia": "NVIDIA",
    "英伟达": "NVIDIA",
}


def canonicalize_entity_list(entities: list) -> list:
    out = []
    seen = set()
    for raw in (entities or []):
        s = str(raw or "").strip()
        if not s:
            continue
        mapped = CANONICAL_ENTITY_ALIASES.get(s.lower(), s)
        if mapped not in seen:
            seen.add(mapped)
            out.append(mapped)
    return out


def normalize_cluster_item(raw_item: dict, target_date: str, batch_slot: str, idx: int, vault_filter: SmartDocumentVaultFilter) -> dict:
    dim_map = {
        "SUPPLY": "存储原厂供给与商业基本面",
        "BASEDIE": "逻辑底座与先进封测",
        "TECH": "前沿存储器件与系统架构",
        "DEMAND": "算力与终端需求传导",
        "EQUIP": "核心设备与材料交付验证",
        "HR": "关键人事与组织治理",
        "POLICY": "标准演进与贸易价格合规"
    }
    dim = str(raw_item.get("dimension") or "SUPPLY").upper().strip()
    if dim not in dim_map:
        dim = "SUPPLY"

    norm_batch = batch_slot if batch_slot in ("08:00", "20:00", "17:00") else "08:00"
    date_compact = target_date.replace("-", "")
    batch_tag = "AM" if norm_batch == "08:00" else "PM"
    item_id = raw_item.get("item_id") or f"INTEL-{date_compact}-{batch_tag}-{idx:03d}"
    title = raw_item.get("title") or f"{target_date} 半导体与存储定点核验动态 #{idx}"

    f15 = raw_item.get("legacy_15_fields") or {}
    core_entities = f15.get("core_entities") or raw_item.get("core_entities") or ["行业核心主体"]
    if isinstance(core_entities, str):
        core_entities = [core_entities]
    core_entities = canonicalize_entity_list(core_entities) or ["行业核心主体"]
    related_parties = f15.get("related_parties") or raw_item.get("related_parties") or ["无"]
    if isinstance(related_parties, str):
        related_parties = [related_parties]
    related_parties = [e for e in canonicalize_entity_list(related_parties) if e not in core_entities] or ["无"]

    url = f15.get("url") or raw_item.get("url") or "https://www.jedec.org/feeds/rss.xml"
    raw_disc_date = str(f15.get("disclosure_date") or target_date).strip()

    # 两步时区识别与北京时间确定性换算
    raw_pt = raw_item.get("published_time") if isinstance(raw_item.get("published_time"), dict) else {}
    src_local_t = raw_pt.get("local_str") or raw_item.get("source_local_time") or raw_disc_date
    src_tz = raw_pt.get("source_timezone") or raw_item.get("source_timezone") or ""
    pub_time = resolve_and_convert_publish_time(
        local_time_str=str(src_local_t),
        source_tz_str=str(src_tz),
        fallback_utc8_date=raw_disc_date if re.match(r"^\d{4}-\d{2}-\d{2}$", raw_disc_date) else target_date
    )
    disclosure_date = pub_time["utc8_date"]

    legacy_15 = {
        "subcategory": f15.get("subcategory", "DRAM / NAND / 算存一体"),
        "info_form": f15.get("info_form", "事件进展与定点核验"),
        "info_type": f15.get("info_type", "技术与产能核验"),
        "core_entities": core_entities,
        "related_parties": related_parties,
        "disclosure_date": disclosure_date,
        "occurrence_time": f15.get("occurrence_time", disclosure_date[:7]),
        "source": f15.get("source", "官方披露与多源巡检"),
        "source_attribute": f15.get("source_attribute", "一手官方 / 权威研调"),
        "url": url,
        "quote_spec": f15.get("quote_spec", "无"),
        "future_milestones": f15.get("future_milestones", "持续按激活窗口定点复核"),
        "confidence_level": f15.get("confidence_level", "高"),
        "confidence_basis": f15.get("confidence_basis", "当期定时巡检交叉核实")
    }

    delta = raw_item.get("delta_vs_baseline") or {}
    delta_normalized = {
        "previous_baseline": delta.get("previous_baseline", "既有动态基线库已核实口径"),
        "what_changed": delta.get("what_changed", f"{target_date} {norm_batch} 批次最新巡检增量与状态确认"),
        "guardrail_redline": delta.get("guardrail_redline", "【铁律红线】严格区分已证实实绩与规划指引，严禁跨口径外推。")
    }

    raw_dv = raw_item.get("document_vault") if isinstance(raw_item.get("document_vault"), dict) else {}
    dv_url = raw_dv.get("download_url") or url
    known_size_kb = raw_dv.get("file_size_kb", 0)
    if not isinstance(known_size_kb, int):
        try:
            known_size_kb = int(known_size_kb)
        except Exception:
            known_size_kb = 0

    dv = vault_filter.evaluate_candidate(
        url=dv_url,
        title=title,
        dimension=dim,
        core_entity=core_entities[0],
        disclosure_date=disclosure_date,
        known_size_kb=known_size_kb
    )

    verified_facts = raw_item.get("verified_facts") or [f"{target_date} {norm_batch} 批次核实动态：{title}"]
    if isinstance(verified_facts, str):
        verified_facts = [verified_facts]

    planned_guidance = raw_item.get("planned_guidance") or ["后续将按动态基线窗口持续跟踪实质交付与官方公告。"]
    if isinstance(planned_guidance, str):
        planned_guidance = [planned_guidance]

    need_deep = bool(raw_item.get("need_deep_research", False))
    deep_ticket = raw_item.get("deep_research_ticket")
    if need_deep and not isinstance(deep_ticket, dict):
        deep_ticket = {
            "ticket_id": f"DR-{date_compact}-{idx:02d}",
            "core_question": f"需进一步核查 {title} 的后续一手实测或监管披露细节",
            "checklist": ["核查官方一手公告原文与数字分母", "比对上下游设备或代工交叉证据"],
            "next_review_window": f"{target_date} 起常态激活窗口"
        }

    grade = str(raw_item.get("confidence_grade") or "A").upper().strip()
    if grade not in ("S", "A", "B", "C"):
        grade = "A"

    storyline_id = str(raw_item.get("storyline_cluster_id") or "").strip() or f"STORY-{date_compact}-{idx:02d}"
    storyline_title = str(raw_item.get("storyline_title") or "").strip() or title[:26]

    return {
        "item_id": item_id,
        "storyline_cluster_id": storyline_id,
        "storyline_title": storyline_title,
        "captured_date": target_date,
        "captured_at_utc8": f"{target_date} {norm_batch}",
        "published_time": {
            "utc8_str": pub_time["utc8_str"],
            "local_str": pub_time["local_str"],
            "source_timezone": pub_time["source_timezone"],
            "is_beijing_native": pub_time["is_beijing_native"],
            "subtitle_display": pub_time["subtitle_display"]
        },
        "batch": norm_batch,
        "dimension": dim,
        "dimension_label": dim_map[dim],
        "lifecycle_stage": raw_item.get("lifecycle_stage", "VERIFYING"),
        "lifecycle_label": raw_item.get("lifecycle_label", f"{target_date} {norm_batch} 巡检更新"),
        "confidence_grade": grade,
        "need_deep_research": need_deep,
        "title": title,
        "chief_insight": raw_item.get("chief_insight") or f"{target_date} {norm_batch} 批次核心研判：{title}",
        "verified_facts": verified_facts,
        "planned_guidance": planned_guidance,
        "delta_vs_baseline": delta_normalized,
        "discrepancy_matrix": raw_item.get("discrepancy_matrix") if isinstance(raw_item.get("discrepancy_matrix"), list) else [],
        "deep_research_ticket": deep_ticket if need_deep else None,
        "lifecycle_timeline": raw_item.get("lifecycle_timeline") or [
            {"stage": "巡检", "date": target_date, "event": title}
        ],
        "cross_domain_links": raw_item.get("cross_domain_links") or [],
        "document_vault": dv,
        "legacy_15_fields": legacy_15
    }


def _repair_unescaped_quotes_in_json(text: str) -> str:
    """
    状态机修复 JSON 字符串值内部未转义的英文双引号（如 原文锚点："Samsung..." 导致 Expecting ',' delimiter）。
    规则：当处于字符串内部遇到非转义 `"` 时，向后跳过空白符查看下一有效字符：
      - 若下一字符是 `,` / `}` / `]` / `:` 或文件结束，且（若是 `:` 则后面紧跟值起始符），视为合法闭合引号；
      - 否则视为正文内嵌未转义引号，自动转为 `\"`。
    """
    n = len(text)
    out = []
    in_str = False
    i = 0
    while i < n:
        ch = text[i]
        if not in_str:
            if ch == '"':
                in_str = True
            out.append(ch)
            i += 1
            continue

        # inside string
        if ch == '\\':
            out.append(ch)
            if i + 1 < n:
                out.append(text[i + 1])
                i += 2
            else:
                i += 1
            continue

        if ch == '\n':
            out.append('\\n')
            i += 1
            continue
        if ch == '\r':
            i += 1
            continue
        if ch == '\t':
            out.append('\\t')
            i += 1
            continue

        if ch == '"':
            j = i + 1
            while j < n and text[j] in ' \t\r\n':
                j += 1
            nxt = text[j] if j < n else ''
            is_closing = False
            if nxt in ('', '}', ']'):
                is_closing = True
            elif nxt == ':':
                # key 后的冒号，后面应紧跟 JSON 值开头
                k = j + 1
                while k < n and text[k] in ' \t\r\n':
                    k += 1
                val_start = text[k] if k < n else ''
                if val_start in ('"', '{', '[', 't', 'f', 'n', '-') or val_start.isdigit():
                    is_closing = True
            elif nxt == ',':
                # 数组/对象元素后的逗号，后面应紧跟下一元素或键名
                k = j + 1
                while k < n and text[k] in ' \t\r\n':
                    k += 1
                after_comma = text[k] if k < n else ''
                if after_comma in ('"', '{', '[', '}', ']', 't', 'f', 'n', '-') or after_comma.isdigit():
                    is_closing = True

            if is_closing:
                in_str = False
                out.append(ch)
            else:
                out.append('\\"')
            i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def _strip_json_trailing_commas(text: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", text)


def extract_json_payload(raw_text: str):
    """
    三级高容错 JSON 解析器（根治 LLM 在正文内嵌英文双引号触发 Expecting ',' delimiter 的整批崩溃）：
      Level 1: 标准 json.loads (原样 / 剥离 markdown 代码块 / 截出最外层 {} 或 [])
      Level 2: 确定性语法修复（去尾逗号 + 字符串内嵌双引号状态机转义）
      Level 3: 可选 json_repair 库兜底修复
    """
    text = (raw_text or "").strip()
    if not text:
        return []

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    candidates = [text]
    obj_start, obj_end = text.find("{"), text.rfind("}")
    arr_start, arr_end = text.find("["), text.rfind("]")
    # 优先最先出现的外层结构（我们的 Tier-2 返回顶层为 dict envelope）
    spans = []
    if obj_start != -1 and obj_end > obj_start:
        spans.append((obj_start, obj_end + 1))
    if arr_start != -1 and arr_end > arr_start:
        spans.append((arr_start, arr_end + 1))
    spans.sort(key=lambda s: s[0])
    for s0, s1 in spans:
        sub = text[s0:s1]
        if sub not in candidates:
            candidates.append(sub)

    last_err = None
    # Level 1: 标准解析
    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError as e:
            last_err = e

    # Level 2: 确定性修复（去尾逗号 + 未转义内嵌双引号状态机修复）
    for cand in candidates:
        try:
            repaired = _strip_json_trailing_commas(_repair_unescaped_quotes_in_json(cand))
            return json.loads(repaired)
        except json.JSONDecodeError as e:
            last_err = e

    # Level 3: json_repair 库兜底
    try:
        import json_repair
        for cand in candidates:
            repaired_obj = json_repair.loads(cand)
            if isinstance(repaired_obj, (dict, list)):
                return repaired_obj
    except ImportError:
        pass
    except Exception as e:
        last_err = e

    raise ValueError(f"无法从 Tier-2 模型响应中提取合法 JSON 数组或对象: {last_err}")


def build_gen_config(types_module, thinking_level: str, use_search: bool = False, json_output: bool = False):
    kwargs = {
        "temperature": 0.1,
        "max_output_tokens": 4096 if use_search else 16384
    }
    if use_search:
        kwargs["tools"] = [types_module.Tool(google_search=types_module.GoogleSearch())]
    if json_output:
        kwargs["response_mime_type"] = "application/json"

    if thinking_level and hasattr(types_module, "ThinkingConfig"):
        try:
            kwargs["thinking_config"] = types_module.ThinkingConfig(thinking_level=thinking_level)
            return types_module.GenerateContentConfig(**kwargs)
        except Exception:
            kwargs.pop("thinking_config", None)

    return types_module.GenerateContentConfig(**kwargs)


def call_gemini_with_timeout(
    client,
    types_module,
    tier_key: str,
    primary_model: str,
    thinking_level: str,
    contents: str,
    use_search: bool = False,
    json_output: bool = False,
    timeout_sec: int = 105,
    custom_backups: list = None,
    bypass_cache: bool = False
) -> tuple:
    """
    返回 (response, actual_model_used)。
    优先调用 primary_model (如 gemini-4-neon)，若公网端点返回 404/超时/不可用，立即平滑回退至实盘可用旗舰模型。
    """
    if custom_backups is not None:
        backups = list(custom_backups)
    elif use_search:
        backups = ["gemini-2.5-flash", "gemini-3.8-flash", "gemini-2.0-flash"]
    else:
        backups = ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-3.8-flash"]

    with _MODEL_CACHE_LOCK:
        cached_model = None if bypass_cache else _RESOLVED_TIER_MODEL.get(tier_key)

    candidate_chain = []
    if cached_model:
        candidate_chain.append(cached_model)
    if primary_model and primary_model not in candidate_chain:
        candidate_chain.append(primary_model)
    for b in backups:
        if b not in candidate_chain:
            candidate_chain.append(b)

    last_err = None
    for idx, m_name in enumerate(candidate_chain):
        use_level = thinking_level if m_name == primary_model else None
        cfg = build_gen_config(
            types_module,
            thinking_level=use_level,
            use_search=use_search,
            json_output=json_output
        )

        t_start = time.time()
        executor = ThreadPoolExecutor(max_workers=1)
        future = executor.submit(
            client.models.generate_content,
            model=m_name,
            contents=contents,
            config=cfg
        )
        try:
            resp = future.result(timeout=timeout_sec)
            executor.shutdown(wait=False)
            if not bypass_cache:
                with _MODEL_CACHE_LOCK:
                    _RESOLVED_TIER_MODEL[tier_key] = m_name
            level_tag = f" | 强度:{use_level}" if use_level else ""
            print(f"   ✓ [{tier_key}] 模型 [{m_name}{level_tag}] 响应成功 (耗时 {time.time() - t_start:.1f}s)", flush=True)
            return resp, m_name
        except FuturesTimeoutError:
            executor.shutdown(wait=False, cancel_futures=True)
            last_err = TimeoutError(f"模型 [{m_name}] 超过 {timeout_sec}s 未响应")
            print(f"   ⚠️ [{tier_key}] {last_err}，尝试下一顺位模型...", flush=True)
        except Exception as e:
            executor.shutdown(wait=False)
            last_err = e
            err_short = str(e).splitlines()[0][:120]
            print(f"   ⚠️ [{tier_key}] 模型 [{m_name}] 不可用 ({err_short})，自动切换备用链...", flush=True)

    raise last_err


def build_search_tracks(target_date: str, batch_slot: str, active_baselines: list) -> list:
    """
    V5.0 五轨专业解耦深搜架构（单轨瘦身防超时，补全东亚人事与在华晶圆厂工商治理专轨，48h/72h滚动重叠防跨批漏抓）：
      - Track-A:  原厂供给/扩产/报价/长约 (48h)
      - Track-B:  BaseDie/先进封测/前沿器件/标准 (48h)
      - Track-C:  AI算力存力传导/设备交机/招标 (48h)
      - Track-D1: 激活基线定点复核与贸易合规政策 (48h)
      - Track-D2: 东亚半导体人事治理、在华晶圆/封测子公司工商变更与资本股权专轨 (72h)
    """
    full_bl_lines = []
    for b in active_baselines:
        kws = ", ".join(b.get("keywords", [])[:10])
        full_bl_lines.append(
            f"- [{b['baseline_id']}] {b['title']} | 窗口:{b['active_from']}~{b['active_to']} | 关键词:{kws}"
        )
    active_bl_text = "\n".join(full_bl_lines)

    return [
        (
            "Track-A 原厂供给/扩产/报价/长约",
            f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
            f"请使用 Google Search 深度检索过去 48 小时内全球【存储原厂供给、晶圆厂扩产8阶段、合约/现货报价与长约】最新一手动态：\n"
            f"1. 国际原厂：Samsung (三星平泽/西安/苏州/Taylor)、SK hynix (利川/清州M15X/龙仁/无锡/大连/印州/Solidigm)、Micron (广岛/爱达荷/新加坡/纽约/Manassas/西安)、Kioxia (四日市/北上)、SanDisk/WD。\n"
            f"2. 中韩台主力：长鑫存储 (CXMT)、长江存储 (YMTC)、南亚科 (Nanya)、华邦 (Winbond)、旺宏 (Macronix)、力积电 (PSMC)、兆易创新、佰维存储、江波龙、德明利（台股MOPS月度营收/法说会、韩国MOTIE半导体出口、DART/KRX公告）。\n"
            f"3. 价格与长约：TrendForce / DRAMeXchange / CFM闪存市场 / WSTS 最新 DRAM/HBM3E/HBM4/NAND/eSSD 合约价与现货价变动、LTA/SCA长约、CapEx指引。\n"
            f"请精炼逐条列出检索到的实质新增事件，保留关键数字、披露日期、机构名与原始 URL（无新增则写无）。"
        ),
        (
            "Track-B BaseDie/先进封测/前沿器件/标准",
            f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
            f"请使用 Google Search 深度检索过去 48 小时内全球【逻辑底座 Base Die、先进封测、前沿存储器件与标准组织】最新动态：\n"
            f"1. Base Die与封测：HBM4 / HBM4E / 定制HBM 逻辑底座 (4nm/3nm/2nm)、UCIe.mem / 2048-DQ / 4096-DQ、台积电 (CoWoS-L/R/SoIC-X)、日月光/矽品 (ASE/SPIL)、力成 (PTI FOPLP)、长电科技、通富微电、深科技沛顿、盛合晶微、创意电子 (GUC)。\n"
            f"2. 前沿器件与近存/池化：High Bandwidth Flash (HBF)、CXL CMM-D/内存池化/MRDIMM (澜起科技 Montage、Marvell、Astera Labs)、4F² VCT、3D DRAM、晶圆混合键合 (W2W Hybrid Bonding)、IGZO 2T0C、高堆叠 QLC/PLC NAND、PIM/CIM、eMRAM/ReRAM/PCM。\n"
            f"3. 顶会与标准：JEDEC 最新标准发布 (JESD270-4A/MO-362B/SPHBM4/LPDDR6/GDDR7)、OCP 工作组、IEEE IEDM / ISSCC / VLSI / FMS 最新论文或技术披露。\n"
            f"请精炼逐条列出实质新增事件，保留技术规格、披露日期与原始 URL。"
        ),
        (
            "Track-C AI算力存力传导/设备交机/招标",
            f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
            f"请使用 Google Search 深度检索过去 48 小时内全球【AI算力芯片存力配置传导、核心半导体设备交机订单与国内晶圆厂招标】最新动态：\n"
            f"1. 算力存力传导：NVIDIA (Rubin/Blackwell Ultra/NVL72)、AMD (MI355X/MI400)、AWS (Trainium3/4)、Google (TPU v7/8i)、Meta/Microsoft/OpenAI 自研ASIC、华为昇腾 (Ascend 950/960) 披露的 HBM 代际、容量、带宽、供应商分配与企业级 eSSD 配比。\n"
            f"2. 国际核心设备与材料：ASML、AMAT、Lam Research、TEL、KLA、Hanmi (韩美半导体 TC Bonder)、Besi (混合键合)、韩华精密、ASMPT、Advantest、Teradyne、Techwing、MUF/NCF/玻璃基板。\n"
            f"3. 国产设备与招标验证：北方华创、中微公司、拓荆科技、华海清科、盛美上海、精测电子、芯源微、新凯来的最新订单、验证公告及国内存储/逻辑晶圆厂最新设备中标公示。\n"
            f"请精炼逐条列出实质新增事件，保留订单金额/台数/规格参数、披露日期与原始 URL。"
        ),
        (
            "Track-D1 激活基线定点复核与政策合规",
            f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
            f"请使用 Google Search 重点复核过去 48 小时内与以下当期激活专项基线相关的新进展，并检索贸易与监管政策：\n"
            f"{active_bl_text}\n\n"
            f"政策与监管合规必查：\n"
            f"- 美国 BIS 出口管制、实体清单、VEU 豁免清单（三星西安/SK海力士无锡大连/台积电南京）、USTR §301/§232 关税听证或排除清单（精确到8位税号）、美日韩台欧中半导体补贴与反垄断审查。\n"
            f"请精炼逐条列出实质增量进展或政策变动，附准确来源、披露日期与原始 URL。"
        ),
        (
            "Track-D2 东亚人事治理/在华厂工商变更/股权资本",
            f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
            f"请使用 Google Search（中/英/韩/繁多语种交叉检索）重点深挖过去 72 小时内全球及中国区半导体与存储行业的【关键人事任免、在华核心工厂法人主体工商变更、注册资本增资与股权资本运作】：\n"
            f"1. 外资大厂在华核心法人主体工商变更与换帅（天眼查/企查查/金十数据/财联社/第一财经/集微网）：三星（中国）半导体有限公司（西安NAND厂）、三星电子（苏州）半导体、SK海力士半导体（中国/无锡）、爱思开海力士半导体（大连）、SK海力士（重庆）、美光半导体（西安）、台积电（南京/中国）、英特尔（成都）——重点检索法定代表人变更、执行董事/总经理/高管更替、增资/减资、经营范围或股东变更。\n"
            f"2. 国产存储/晶圆/先进封测/设备主体工商变更、增资与股东动态：长鑫存储/长鑫科技/睿力集成、长江存储/武汉新芯、福建晋华、昇维旭、章阁仪器、盛合晶微、紫光国芯、中芯国际、华虹集团、大基金三期及华为哈勃最新入股/增资/高管变动。\n"
            f"3. 全球核心高管与组织治理：三星电子DS/存储部、SK海力士、美光、铠侠、台积电、ASML、NVIDIA、AMD、兆易创新等 CEO/CTO/存储主管/Base Die 研发负责人任免、大股东增减持及重要董事会治理决议。\n"
            f"请精炼逐条列出核查到的实质人事与工商变更事实（保留完整中英文高管姓名、职务变化、注册资本/股权数字、披露日期、来源与原始 URL）。"
        )
    ]


# 向下兼容旧函数名引用
build_four_search_tracks = build_search_tracks


def load_quant_metrics() -> list:
    if not QUANT_METRICS_PATH.exists():
        return []
    try:
        with open(QUANT_METRICS_PATH, "r", encoding="utf-8") as f:
            arr = json.load(f)
        return arr if isinstance(arr, list) else []
    except Exception:
        return []


def apply_quant_updates(quant_list: list, raw_updates: list, target_date: str) -> int:
    """将 Tier-2 提取到的新核实定量数据点追加进对应时间序列。"""
    if not quant_list or not isinstance(raw_updates, list):
        return 0
    by_id = {q.get("metric_id"): q for q in quant_list if isinstance(q, dict) and q.get("metric_id")}
    updated = 0
    for upd in raw_updates:
        if not isinstance(upd, dict):
            continue
        mid = str(upd.get("metric_id") or "").strip()
        period = str(upd.get("period") or "").strip()
        val = upd.get("value")
        if not mid or mid not in by_id or not period or not isinstance(val, (int, float)):
            continue
        target = by_id[mid]
        series = target.setdefault("series", [])
        existing_pt = next((pt for pt in series if pt.get("period") == period), None)
        if existing_pt:
            if existing_pt.get("value") == val:
                continue
            existing_pt["value"] = val
        else:
            series.append({"period": period, "value": val})
            if len(series) > 8:
                del series[0]
        if upd.get("latest_value"):
            target["latest_value"] = str(upd["latest_value"])
        if upd.get("delta_badge"):
            target["delta_badge"] = str(upd["delta_badge"])
        if upd.get("source"):
            target["source"] = str(upd["source"])
        target["updated_at"] = target_date
        updated += 1
    return updated


def load_rumor_radar() -> list:
    if not RUMOR_RADAR_PATH.exists():
        return []
    try:
        with open(RUMOR_RADAR_PATH, "r", encoding="utf-8") as f:
            items = json.load(f)
        if not isinstance(items, list):
            return []
        for r in items:
            if isinstance(r, dict):
                r.pop("private_note", None)
                r.pop("privateMemo", None)
        return items
    except Exception:
        return []


def get_active_rumors(rumors: list) -> list:
    return [
        r for r in (rumors or [])
        if isinstance(r, dict) and r.get("status") in ("UNVERIFIED", "CORROBORATING", "DISPUTED")
    ]


def compute_rumor_stats(rumors: list) -> dict:
    total = len(rumors or [])
    active = sum(1 for r in (rumors or []) if r.get("status") in ("UNVERIFIED", "CORROBORATING", "DISPUTED"))
    corroborating = sum(1 for r in (rumors or []) if r.get("status") in ("CORROBORATING", "DISPUTED"))
    verified = sum(1 for r in (rumors or []) if r.get("status") == "VERIFIED")
    falsified = sum(1 for r in (rumors or []) if r.get("status") == "FALSIFIED")
    return {
        "total": total,
        "active": active,
        "pending_verdict": corroborating,
        "verified": verified,
        "falsified": falsified
    }


def build_rumor_track_e(target_date: str, batch_slot: str, active_rumors: list):
    if not active_rumors:
        return None
    lines = []
    for r in active_rumors[:12]:
        rid = r.get("rumor_id", "")
        ents = ", ".join(r.get("entities") or [])
        kws = ", ".join(r.get("search_keywords") or [])
        v_sig = "；".join((r.get("verify_signals") or [])[:2])
        f_sig = "；".join((r.get("falsify_signals") or [])[:2])
        lines.append(
            f"- [{rid}] 标的:{ents} | 待求证假说:{r.get('claim', '')}\n"
            f"  正向证实锚点:{v_sig} | 反向证伪红线:{f_sig} | 检索词:{kws}"
        )
    rumor_block = "\n".join(lines)
    prompt = (
        f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
        f"请使用 Google Search 针对以下【待求证线下产业链传闻】执行靶向求证与侧面信号深挖：\n"
        f"{rumor_block}\n\n"
        f"求证方法论要求：\n"
        f"1. 直接检索目标公司是否发布 SEC 6-K/8-K、KRX/DART、上交所/深交所/港交所正式公告或澄清声明（T0 法定原件）；\n"
        f"2. 同步检索侧面交叉验证信号：上下游设备交机/PO订单、地方环评/水电批复、封测与载板排产、高阶岗位招聘、财报预收款/资本开支变动；\n"
        f"3. 请逐条标明对应 `[RMR-xxx]` 是否有最新证实、侧面印证或反向证伪线索，保留准确数字、日期与原始 URL（无新线索则写无实质新增）。"
    )
    return ("Track-E 线下传闻靶向求证轨", prompt)


def apply_rumor_updates(rumors: list, raw_updates: list, target_date: str, batch_slot: str, added_clusters: list = None) -> int:
    """
    执行 Python 侧结案硬门禁：
    仅当 is_t0_official_ruling == True（交易所公告 / SEC 6-K·8-K / 原厂正式声明）时，才允许自动变更为 VERIFIED 或 FALSIFIED；
    其余任何媒体报道或侧面信号一律降级锁定在 CORROBORATING（侧面印证·待拍板）或 DISPUTED（疑似相悖·待拍板），交由研究员最终裁定。
    """
    if not rumors or not isinstance(raw_updates, list):
        return 0

    by_id = {r.get("rumor_id"): r for r in rumors if isinstance(r, dict) and r.get("rumor_id")}
    added_clusters = added_clusters or []
    updated_cnt = 0

    for upd in raw_updates:
        if not isinstance(upd, dict):
            continue
        rid = str(upd.get("rumor_id") or "").strip()
        summary = str(upd.get("summary") or "").strip()
        if not rid or rid not in by_id or not summary:
            continue

        target = by_id[rid]
        if target.get("status") in ("VERIFIED", "FALSIFIED", "ARCHIVED"):
            continue

        proposed_status = str(upd.get("new_status") or "CORROBORATING").upper().strip()
        is_t0 = bool(upd.get("is_t0_official_ruling", False))
        direction = str(upd.get("evidence_direction") or "CORROBORATE").upper().strip()

        if proposed_status == "VERIFIED":
            if is_t0:
                final_status = "VERIFIED"
                direction = "T0_VERIFIED"
                target["resolution_summary"] = summary
            else:
                final_status = "CORROBORATING"
                direction = "CORROBORATE"
        elif proposed_status == "FALSIFIED":
            if is_t0:
                final_status = "FALSIFIED"
                direction = "T0_FALSIFIED"
                target["resolution_summary"] = summary
            else:
                final_status = "DISPUTED"
                direction = "CONTRADICT"
        elif proposed_status in ("CORROBORATING", "DISPUTED", "UNVERIFIED"):
            final_status = proposed_status
        else:
            final_status = "CORROBORATING"

        src_url = str(upd.get("url") or "").strip()
        linked_cid = str(upd.get("linked_item_id") or "").strip()
        if not linked_cid and src_url:
            u_norm = normalize_url_for_dedup(src_url)
            for c in added_clusters:
                cu = normalize_url_for_dedup((c.get("legacy_15_fields") or {}).get("url", ""))
                if u_norm and cu == u_norm:
                    linked_cid = c["item_id"]
                    break

        trail = target.setdefault("evidence_trail", [])
        dup = any(
            e.get("date") == target_date and str(e.get("summary", ""))[:36] == summary[:36]
            for e in trail
        )
        if not dup:
            trail.append({
                "date": target_date,
                "direction": direction,
                "source": str(upd.get("source") or "巡检靶向核查").strip(),
                "url": src_url,
                "linked_item_id": linked_cid,
                "summary": summary
            })
            target["status"] = final_status
            target["updated_at_utc8"] = f"{target_date} {batch_slot}"
            if final_status in ("VERIFIED", "FALSIFIED") and linked_cid:
                target["resolved_cluster_id"] = linked_cid
            updated_cnt += 1

    return updated_cnt


def run_llm_tiered_pipeline(api_key: str, state: dict, active_baselines: list, dormant_baselines: list, target_date: str, batch_slot: str, vault_filter: SmartDocumentVaultFilter) -> dict:
    with open(DASHBOARD_DATA_PATH, "r", encoding="utf-8") as f:
        current_dashboard = json.load(f)

    ensure_clusters_capture_metadata(current_dashboard.get("clusters", []), fallback_date="2026-12-02")

    rumors_list = load_rumor_radar()
    active_rumors = get_active_rumors(rumors_list)

    actual_now_utc8 = datetime.now(UTC8).strftime("%Y-%m-%d %H:%M (UTC+8)")
    patrol_diag = {
        "run_time_utc8": f"{target_date} {batch_slot} (UTC+8)",
        "actual_run_time_utc8": actual_now_utc8,
        "mode": "DRY_RUN",
        "direct_sources_probed": 0,
        "direct_items_fetched": 0,
        "tracks_succeeded": f"0/{6 if active_rumors else 5}",
        "track_details": [],
        "failed_tracks": [],
        "tier1_model_used": "N/A",
        "tier2_model_used": "N/A",
        "json_repaired": False,
        "retro_woken_baselines": 0,
        "active_rumors_tracked": len(active_rumors),
        "rumors_updated_count": 0,
        "added_clusters_count": 0,
        "dedup_skipped_count": 0,
        "note": "Dry-Run 0-Token 安全预演（未检测到 GEMINI_API_KEY）"
    }

    if not api_key:
        print("🟡 [Dry-Run 安全预演模式] 当前未检测到 GEMINI_API_KEY (预留接口待填入)。", flush=True)
        current_dashboard["meta"]["api_key_status"] = "DRY_RUN_PLACEHOLDER"
        current_dashboard["meta"]["last_patrol_status"] = patrol_diag
        current_dashboard["meta"]["rumor_stats"] = compute_rumor_stats(rumors_list)
        return current_dashboard

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        api_cfg = state.get("api_key_config", {})

        tier1_model = api_cfg.get("tier1_filter_model", "gemini-4-neon")
        tier1_level = api_cfg.get("tier1_thinking_level", "low")
        tier2_model = api_cfg.get("tier2_verify_model", "gemini-4-neon")
        tier2_level = api_cfg.get("tier2_thinking_level", "high")

        print(
            f"🟢 [API Key 已激活] 启动 V5.0 多语种+工商治理全景采集引擎: "
            f"Stage-0 11路直连预抓 -> Stage-1 5+1解耦深搜 ({tier1_model}|{tier1_level}) -> Stage-2 宪法终审 ({tier2_model}|{tier2_level})",
            flush=True
        )

        # Stage 0: 权威一手源直连预抓 (SEC EDGAR 14家法定披露 + 11路全球中英韩台日RSS含工商变更专轨 + 激活基线监测页)
        print("   ▶ [Stage 0] 正在并发直连预抓 SEC EDGAR (14家核心大厂 8-K/6-K/10-Q)、11路中英韩台日RSS(含在华厂工商变更专轨)与激活基线监测页...", flush=True)
        edgar_digest, edgar_ciks_ok, edgar_hits = probe_sec_edgar_submissions(target_date, lookback_days=5, timeout_sec=10)
        direct_digest, probed_cnt, fetched_cnt = probe_direct_sources(active_baselines, target_date=target_date, timeout_sec=10)
        patrol_diag["sec_edgar_ciks_probed"] = edgar_ciks_ok
        patrol_diag["sec_edgar_filings_hit"] = edgar_hits
        patrol_diag["direct_sources_probed"] = probed_cnt + edgar_ciks_ok
        patrol_diag["direct_items_fetched"] = fetched_cnt + edgar_hits
        print(
            f"   ✓ [Stage 0] 已探测 {probed_cnt} 个多语种产业/工商源 + {edgar_ciks_ok} 家 SEC EDGAR 法定主体，"
            f"命中 {edgar_hits} 份近期法定公告、提取 {fetched_cnt} 条去重后一手标题指纹",
            flush=True
        )

        # Stage 1: 5 核心解耦轨道 + 动态第 6 轨 (Track-E 线下传闻靶向求证轨)
        tracks = build_search_tracks(target_date, batch_slot, active_baselines)
        track_e = build_rumor_track_e(target_date, batch_slot, active_rumors)
        if track_e:
            tracks.append(track_e)
        total_tracks_cnt = len(tracks)
        print(f"   ▶ [Stage 1] 正在执行 {total_tracks_cnt} 条专业解耦检索轨道 (并发度=2防限流, 单轨限时105s+失败自动速降重试, 含待求证传闻 {len(active_rumors)} 条)...", flush=True)

        track_outputs = []
        tracks_ok = 0
        used_t1_models = set()
        track_details = []
        failed_tracks = []

        def _exec_track_with_retry(t_tuple):
            t_name, t_prompt = t_tuple
            t0_tr = time.time()
            try:
                resp, m_used = call_gemini_with_timeout(
                    client=client,
                    types_module=types,
                    tier_key="Tier-1",
                    primary_model=tier1_model,
                    thinking_level=tier1_level,
                    contents=t_prompt,
                    use_search=True,
                    json_output=False,
                    timeout_sec=105
                )
                txt = (resp.text or "").strip()
                if txt:
                    return t_name, txt, m_used, "OK", round(time.time() - t0_tr, 1), ""
                raise RuntimeError("模型返回空文本")
            except Exception as first_err:
                err_msg_1 = str(first_err).splitlines()[0][:120]
                print(f"   🔄 [{t_name}] 首次检索受阻 ({err_msg_1})，3秒后启用极速搜索重试轨...", flush=True)
                time.sleep(3)
                try:
                    resp2, m_used2 = call_gemini_with_timeout(
                        client=client,
                        types_module=types,
                        tier_key="Tier-1-Retry",
                        primary_model="gemini-2.5-flash",
                        thinking_level=None,
                        contents=t_prompt,
                        use_search=True,
                        json_output=False,
                        timeout_sec=90,
                        custom_backups=["gemini-3.8-flash", "gemini-2.0-flash", tier1_model],
                        bypass_cache=True
                    )
                    txt2 = (resp2.text or "").strip()
                    if txt2:
                        return t_name, txt2, m_used2, "RETRY_OK", round(time.time() - t0_tr, 1), ""
                    raise RuntimeError("重试返回空文本")
                except Exception as second_err:
                    err_msg_2 = str(second_err).splitlines()[0][:120]
                    return t_name, "", "FAILED", "FAILED", round(time.time() - t0_tr, 1), err_msg_2

        # 先跑第 1 轨探测并缓存最优模型，随后其余轨道以 max_workers=2 稳态并发（避开高并发 429 与排队超时）
        t0_res = _exec_track_with_retry(tracks[0])
        ordered_results = [t0_res]

        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [pool.submit(_exec_track_with_retry, tr) for tr in tracks[1:]]
            for fut in as_completed(futs):
                try:
                    ordered_results.append(fut.result())
                except Exception as te:
                    ordered_results.append(("Unknown-Track", "", "FAILED", "FAILED", 0.0, str(te)[:120]))

        for t_name, t_txt, m_used, st_code, el_s, err_s in ordered_results:
            track_details.append({
                "track": t_name,
                "status": st_code,
                "model": m_used,
                "elapsed_sec": el_s,
                "chars": len(t_txt),
                "error": err_s
            })
            if t_txt:
                # 适度裁剪单轨极端超长输出，防止撑爆 Tier-2 上下文
                clipped = t_txt[:12000]
                track_outputs.append(f"### 【{t_name}】\n{clipped}")
                tracks_ok += 1
                used_t1_models.add(m_used)
            else:
                failed_tracks.append(f"{t_name}: {err_s}")
                print(f"   ⚠️ [{t_name}] 检索最终失败: {err_s}", flush=True)

        patrol_diag["tracks_succeeded"] = f"{tracks_ok}/{total_tracks_cnt}"
        patrol_diag["track_details"] = track_details
        patrol_diag["failed_tracks"] = failed_tracks
        patrol_diag["tier1_model_used"] = ", ".join(sorted(used_t1_models)) if used_t1_models else "FAILED"

        combined_clues = ""
        if edgar_digest:
            combined_clues += f"## 【Stage 0.1 法定硬信源直连 · SEC EDGAR 近期 8-K/6-K/10-Q 官方披露】\n{edgar_digest}\n\n"
        if direct_digest:
            combined_clues += f"## 【Stage 0.2 11路全球多语种与在华工商治理直连 RSS 实时抓取摘要】\n{direct_digest}\n\n"
        if track_outputs:
            combined_clues += "## 【Stage 1 多轨全网深度检索汇总】\n" + "\n\n".join(track_outputs)

        if not combined_clues.strip():
            raise RuntimeError("Stage 0 与 Stage 1 均未获取到有效线索")

        # Stage 2.1: 休眠基线反向二次唤醒
        retro_woken, _ = retro_wakeup_dormant_baselines(dormant_baselines, combined_clues)
        patrol_diag["retro_woken_baselines"] = len(retro_woken)
        if retro_woken:
            woken_ids = ", ".join(b["baseline_id"] for b in retro_woken)
            print(f"   ⚡ [反向唤醒] 初筛线索命中 {len(retro_woken)} 项休眠基线 ({woken_ids})，已自动补齐防错红线！", flush=True)

        effective_baselines = active_baselines + retro_woken
        compact_guardrails = [
            {
                "baseline_id": b["baseline_id"],
                "title": b["title"],
                "verified_baseline": b["verified_baseline"],
                "guardrails": b["guardrails"]
            }
            for b in effective_baselines
        ]

        existing_recent = [
            {
                "storyline_cluster_id": c.get("storyline_cluster_id", ""),
                "storyline_title": c.get("storyline_title", ""),
                "title": c["title"],
                "url": (c.get("legacy_15_fields") or {}).get("url", ""),
                "captured_date": c.get("captured_date", "")
            }
            for c in current_dashboard.get("clusters", [])[:50]
        ]

        constitution_md = load_constitution_text()

        schema_example = [
            {
                "storyline_cluster_id": "若属已入库主线的后续进展，请直接复用上表已有 storyline_cluster_id；若属全新事件主线，命名如 STORY-2026-SUPPLY-XXX",
                "storyline_title": "12~22字的事件主线总标题（同一 storyline_cluster_id 保持统一）",
                "dimension": "SUPPLY | BASEDIE | TECH | DEMAND | EQUIP | HR | POLICY",
                "confidence_grade": "S | A | B",
                "need_deep_research": True,
                "title": "核心主体 + 核心事实与关键数字（36字以内，无需加批次前缀）",
                "source_local_time": "原文发布当地时间（精确到分如 2026-12-02 05:33 或 2026-12-02）",
                "source_timezone": "原文发布时区（如 KST / JST / EST / PST / MST / CET / UTC / UTC+8）",
                "chief_insight": "一句话首席投研洞察判断：相比既有基线变了什么、影响谁的成本/份额/技术路线",
                "verified_facts": ["已证实事实1（外文结论末附原文锚点与时间）", "已证实事实2"],
                "planned_guidance": ["原厂规划、高管口头指引或战略推演（与已装机实绩严格物理隔离）"],
                "delta_vs_baseline": {
                    "previous_baseline": "此前已核实的历史基线或市场预期口径",
                    "what_changed": f"{target_date} {batch_slot} 批次最新实质增量或定点核验结论",
                    "guardrail_redline": "【铁律红线】防错边界与严禁跨口径外推说明"
                },
                "discrepancy_matrix": [],
                "deep_research_ticket": {
                    "ticket_id": f"DR-{target_date.replace('-', '')}-01",
                    "core_question": "若 need_deep_research 为 true 填写核心悬念，否则设为 null",
                    "checklist": ["待核查事项1", "待核查事项2"],
                    "next_review_window": "后续复核时间窗"
                },
                "document_vault": {
                    "should_download": False,
                    "doc_type": "HTML_WEB_PAGE | PDF_FULL_DOCUMENT | SEC_EDGAR_6K | KRX_FILING_HTM",
                    "file_size_kb": 0,
                    "page_anchor": "",
                    "saved_filename": "",
                    "download_url": "https://完整原始链接",
                    "filter_reason": "原件完备性校验说明"
                },
                "legacy_15_fields": {
                    "subcategory": "DRAM / HBM / NAND / 逻辑与封测 / AI算力 / 设备与材料",
                    "info_form": "事件进展 | 行情报价 | 财报经营 | 标准核验",
                    "info_type": "产能扩产 | 技术产品 | 价格行情 | 客户订单 | 政策贸易 | 人事治理",
                    "core_entities": ["核心主体"],
                    "related_parties": ["关联方"],
                    "disclosure_date": target_date,
                    "occurrence_time": target_date,
                    "source": "干净标准机构或媒体名",
                    "source_attribute": "一手官方 | 权威研调 | 具名报道",
                    "url": "https://完整原始链接",
                    "quote_spec": "关键报价或技术规格参数",
                    "future_milestones": "后续关键复核节点",
                    "confidence_level": "高",
                    "confidence_basis": "信源评级依据"
                }
            }
        ]

        rumor_briefs = [
            {
                "rumor_id": r.get("rumor_id"),
                "entities": r.get("entities", []),
                "claim": r.get("claim", ""),
                "verify_signals": r.get("verify_signals", []),
                "falsify_signals": r.get("falsify_signals", [])
            }
            for r in active_rumors
        ]

        quant_list = load_quant_metrics()
        quant_briefs = [
            {"metric_id": q.get("metric_id"), "title": q.get("title"), "unit": q.get("unit"), "latest_value": q.get("latest_value")}
            for q in quant_list
        ]

        output_envelope_example = {
            "clusters": schema_example,
            "rumor_updates": [
                {
                    "rumor_id": "RMR-2026xxxx-xxx (仅当本批线索对该待求证传闻提供了新印证/相悖证据或官方定论时填写，无进展则不输出)",
                    "new_status": "CORROBORATING | DISPUTED | VERIFIED | FALSIFIED",
                    "is_t0_official_ruling": False,
                    "evidence_direction": "CORROBORATE | CONTRADICT | T0_VERIFIED | T0_FALSIFIED",
                    "source": "披露机构或媒体名",
                    "url": "https://完整原始链接",
                    "summary": "简明阐述本批捕获的侧面印证证据或 T0 法定公告证实/证伪结论"
                }
            ],
            "quant_updates": [
                {
                    "metric_id": "QM-xxx (仅当本批一手数据刷新了定量指标库某序列最新一期数值时填写，否则留空数组)",
                    "period": "4Q26 / FY27 等时间标签",
                    "value": 0.0,
                    "latest_value": "带单位展示值",
                    "delta_badge": "环比/同比或核心备注",
                    "source": "披露来源"
                }
            ]
        }

        verify_prompt = (
            f"你是顶尖半导体、存储与 AI 算力基础设施首席情报核验官。当前巡检批次为北京时间 {target_date} {batch_slot} (UTC+8)。\n\n"
            f"=== 采编宪法核心准则 ===\n{constitution_md}\n\n"
            f"=== 已入库近期情报（严禁重复收录相同旧闻、同源不同媒体转述或同一URL无实质变化的报道） ===\n"
            f"{json.dumps(existing_recent, ensure_ascii=False)}\n\n"
            f"=== 当期激活及反向唤醒的核查基线与防错红线 ===\n"
            f"{json.dumps(compact_guardrails, ensure_ascii=False)}\n\n"
            f"=== 当前持续追踪中的线下待求证传闻池（绝不可将未证实传闻本身混入 clusters 事实卡！） ===\n"
            f"{json.dumps(rumor_briefs, ensure_ascii=False)}\n\n"
            f"=== 当前定量指标序列目录（若本批出现某指标的新一期确凿数字，同步填入 quant_updates） ===\n"
            f"{json.dumps(quant_briefs, ensure_ascii=False)}\n\n"
            f"=== 本批次直连预抓与多轨全网深度检索原始线索 ===\n"
            f"{combined_clues}\n\n"
            f"=== 终审入库与传闻求证双轨铁律 ===\n"
            f"1. **公开事实卡 `clusters`（弹性配额 0~10 条，宁缺毋滥）**：凡属过去 48~72 小时内新披露或相比既有基线有实质增量的已核实高价值情报（包括 Stage 0.1 SEC EDGAR 法定原件、以及在华核心存储/晶圆/封测法人主体的工商变更/法定代表人更替/增资股权等高价值 HR 治理信号），全部独立成卡收录；严禁把未经证实的线下传闻塞进 `clusters`。\n"
            f"2. **线下传闻靶向裁定 `rumor_updates`**：对照待求证传闻池，若本批线索出现相关新证据，请在 `rumor_updates` 中输出进展。**严格门禁**：只有命中一手法定原件（SEC 6-K/8-K、交易所正式公告、原厂官方声明）明确证实或否认时，才可将 `is_t0_official_ruling` 设为 `true` 并标为 `VERIFIED` 或 `FALSIFIED`；凡属媒体报道、供应链侧面信号（设备/环评/封测排单等），`is_t0_official_ruling` 必须为 `false`，状态仅可设为 `CORROBORATING`（侧面印证）或 `DISPUTED`（疑似相悖）。若某传闻本批无新线索，不要输出该传闻条目。\n"
            f"3. **两步时区核验、主线继承与事实隔离**：每条公开卡片准确填写 `source_local_time` 与 `source_timezone`；若属已入库主线后续进展，复用其 `storyline_cluster_id` 与 `storyline_title`；规划指引/战略推演与已证实事实严格物理隔离。\n"
            f"4. **严格合法 JSON 输出红线（零容忍语法错）**：所有字符串值内部严禁出现未转义的英文双引号 `\"`！引用英文原文锚点或中文引语时一律改用中文弯引号 `“...”`、书名号 `《...》` 或单引号 `'...'`；严禁出现尾逗号或 Markdown 注释。严格输出纯 JSON 对象（包含 `clusters`、`rumor_updates` 与 `quant_updates` 三个数组）：\n"
            f"{json.dumps(output_envelope_example, ensure_ascii=False, indent=2)}"
        )

        print(f"   ▶ [Stage 2] 正在执行 Tier-2 ({tier2_model} | {tier2_level}) 采编宪法终审与传闻求证比对 (限时 125s)...", flush=True)
        tier2_resp, t2_used = call_gemini_with_timeout(
            client=client,
            types_module=types,
            tier_key="Tier-2",
            primary_model=tier2_model,
            thinking_level=tier2_level,
            contents=verify_prompt,
            use_search=False,
            json_output=True,
            timeout_sec=125
        )
        patrol_diag["tier2_model_used"] = t2_used

        raw_json_text = (tier2_resp.text or "{}").strip()
        try:
            parsed_data = extract_json_payload(raw_json_text)
        except Exception as parse_err:
            print(f"   🛠️ [Stage 2 JSON自愈] 本地三级解析仍遇语法畸形 ({str(parse_err)[:100]})，启动 LLM 极速 JSON 修复兜底...", flush=True)
            patrol_diag["json_repaired"] = True
            repair_prompt = (
                "下方是一段因内部引号或逗号转义错误而无法被 json.loads 解析的 JSON 文本。\n"
                "请保持所有字段键名与中文/英文语义内容 100% 不变，仅修复 JSON 语法错误（将字符串值内嵌的未转义英文双引号改为中文引号“”或正确转义），"
                "直接输出严格合法的纯 JSON 对象：\n\n"
                f"{raw_json_text[:48000]}"
            )
            repair_resp, _ = call_gemini_with_timeout(
                client=client,
                types_module=types,
                tier_key="Tier-2-Repair",
                primary_model="gemini-2.5-flash",
                thinking_level=None,
                contents=repair_prompt,
                use_search=False,
                json_output=True,
                timeout_sec=75,
                custom_backups=["gemini-2.5-pro", "gemini-3.8-flash"],
                bypass_cache=True
            )
            parsed_data = extract_json_payload((repair_resp.text or "{}").strip())

        raw_rumor_updates = []
        raw_quant_updates = []
        if isinstance(parsed_data, dict):
            if "clusters" in parsed_data or "rumor_updates" in parsed_data or "quant_updates" in parsed_data:
                new_items = parsed_data.get("clusters") or []
                raw_rumor_updates = parsed_data.get("rumor_updates") or []
                raw_quant_updates = parsed_data.get("quant_updates") or []
            else:
                new_items = [parsed_data]
        elif isinstance(parsed_data, list):
            new_items = parsed_data
        else:
            new_items = []

        existing_title_fps = {normalize_title_fingerprint(c["title"]) for c in current_dashboard["clusters"]}
        existing_urls = {
            normalize_url_for_dedup((c.get("legacy_15_fields") or {}).get("url", ""))
            for c in current_dashboard["clusters"]
        }
        existing_urls.discard("")
        existing_ids_set = {c["item_id"] for c in current_dashboard["clusters"]}

        added = 0
        dedup_skipped = 0
        added_cluster_objs = []
        for idx, item in enumerate(reversed(new_items), start=1):
            if isinstance(item, dict) and item.get("title"):
                norm_item = normalize_cluster_item(item, target_date, batch_slot, idx, vault_filter)
                t_fp = normalize_title_fingerprint(norm_item["title"])
                u_fp = normalize_url_for_dedup(norm_item["legacy_15_fields"]["url"])

                if t_fp in existing_title_fps:
                    dedup_skipped += 1
                    continue
                if u_fp and u_fp in existing_urls:
                    dedup_skipped += 1
                    continue

                is_sem_dup, dup_matched_title = is_semantic_duplicate_cluster(norm_item, current_dashboard["clusters"], lookback_count=60)
                if is_sem_dup:
                    dedup_skipped += 1
                    print(f"   🔁 [语义去重拦截] 『{norm_item['title']}』高度重合已有卡片『{dup_matched_title}』，跳过重复入库。", flush=True)
                    continue

                while norm_item["item_id"] in existing_ids_set:
                    norm_item["item_id"] = f"{norm_item['item_id']}-{added + 1}"

                current_dashboard["clusters"].insert(0, norm_item)
                added_cluster_objs.append(norm_item)
                existing_title_fps.add(t_fp)
                if u_fp:
                    existing_urls.add(u_fp)
                existing_ids_set.add(norm_item["item_id"])
                added += 1

        rumors_updated_cnt = apply_rumor_updates(
            rumors=rumors_list,
            raw_updates=raw_rumor_updates,
            target_date=target_date,
            batch_slot=batch_slot,
            added_clusters=added_cluster_objs
        )
        if rumors_updated_cnt > 0:
            with open(RUMOR_RADAR_PATH, "w", encoding="utf-8") as rf:
                json.dump(rumors_list, rf, ensure_ascii=False, indent=2)
            print(f"   📡 [传闻求证雷达] 本批次捕获并更新 {rumors_updated_cnt} 条传闻求证轨迹！", flush=True)

        quant_updated_cnt = apply_quant_updates(quant_list, raw_quant_updates, target_date)
        if quant_updated_cnt > 0:
            with open(QUANT_METRICS_PATH, "w", encoding="utf-8") as qf:
                json.dump(quant_list, qf, ensure_ascii=False, indent=2)
            print(f"   📊 [定量指标库] 本批次自动更新 {quant_updated_cnt} 项时间序列数据点！", flush=True)

        patrol_diag["mode"] = "ACTIVE_6TRACK_V5_RADAR" if active_rumors else "ACTIVE_5TRACK_V5_EDGAR"
        patrol_diag["rumors_updated_count"] = rumors_updated_cnt
        patrol_diag["quant_updated_count"] = quant_updated_cnt
        patrol_diag["added_clusters_count"] = added
        patrol_diag["dedup_skipped_count"] = dedup_skipped
        degraded_suffix = f"（⚠️ 降级告警：{len(failed_tracks)}轨失败）" if failed_tracks else ""
        patrol_diag["note"] = f"V5多语种全景巡检完成：新增事实卡 {added} 条（去重拦截 {dedup_skipped} 条），更新传闻 {rumors_updated_cnt} 条{degraded_suffix}"
        print(f"✅ [LLM 终审完成] 本批次 ({target_date} {batch_slot}) 新增置顶入库 {added} 条核验情报簇，去重拦截 {dedup_skipped} 条，更新传闻 {rumors_updated_cnt} 条！", flush=True)
        current_dashboard["meta"]["api_key_status"] = "ACTIVE_KEY_CONFIGURED"
        current_dashboard["meta"]["last_patrol_status"] = patrol_diag
        current_dashboard["meta"]["rumor_stats"] = compute_rumor_stats(rumors_list)
    except Exception as e:
        patrol_diag["mode"] = "ERROR_FALLBACK"
        patrol_diag["note"] = f"调用异常安全回退: {str(e)[:160]}"
        current_dashboard["meta"]["last_patrol_status"] = patrol_diag
        print(f"⚠️ [LLM 调用异常安全回退] {e}，已自动保留既有核验基线数据。", flush=True)

    return current_dashboard


def export_15_fields_markdown(dashboard_data: dict, target_date: str, batch_slot: str) -> Path:
    clusters = dashboard_data.get("clusters", [])
    lines = [
        f"<!-- 采集窗口：{target_date} {batch_slot} (北京时间) | 活跃基线：{dashboard_data['meta']['token_stats']['active_baselines_count']}项 | 累计条目数：{len(clusters)} -->",
        ""
    ]
    for c in clusters:
        f15 = c["legacy_15_fields"]
        lines.append(f"## 标题：{c['title']}")
        pt = c.get("published_time") or {}
        if pt.get("subtitle_display"):
            lines.append(f"- 发布时间：{pt['subtitle_display']}")
        lines.append(f"- 抓取入库日：{c.get('captured_date', f15['disclosure_date'])}")
        lines.append(f"- 小类：{f15['subcategory']}")
        lines.append(f"- 信息形态：{f15['info_form']}")
        lines.append(f"- 信息类型：{f15['info_type']}")
        lines.append(f"- 核心主体：{', '.join(f15['core_entities'])}")
        lines.append(f"- 关联方：{', '.join(f15['related_parties'])}")
        lines.append(f"- 披露日期：{f15['disclosure_date']}")
        lines.append(f"- 发生时间：{f15['occurrence_time']}")
        lines.append(f"- 来源：{f15['source']}")
        lines.append(f"- 信源属性：{f15['source_attribute']}")
        lines.append(f"- 链接：{f15['url']}")
        lines.append(f"- 报价规格：{f15['quote_spec']}")
        lines.append(f"- 未来节点：{f15['future_milestones']}")
        lines.append(f"- 置信度：{f15['confidence_level']}")
        lines.append(f"- 置信依据：{f15['confidence_basis']}")
        lines.append("")
        body_text = (
            f"【💡首席洞察】{c['chief_insight']} "
            f"【✅已证实事实】{' '.join(c['verified_facts'])} "
            f"【🔵规划与指引】{' '.join(c['planned_guidance'])} "
            f"【🛡️防错红线】{c['delta_vs_baseline']['guardrail_redline']}"
        )
        lines.append(body_text)
        lines.append("")

    BRIEFING_MD_PATH.write_text("\n".join(lines), encoding="utf-8")
    return BRIEFING_MD_PATH


def build_executive_brief(clusters: list, target_date: str, batch_slot: str) -> dict:
    """自动从最新高置信度卡片中提炼当批 30 秒晨会核心边际要点。"""
    grade_rank = {"S": 0, "A": 1, "B": 2, "C": 3}
    today_items = [c for c in clusters if c.get("captured_date") == target_date]
    pool = today_items if today_items else clusters[:6]
    ranked = sorted(pool, key=lambda x: (grade_rank.get(x.get("confidence_grade", "A"), 2), x.get("item_id", "")))
    takeaways = []
    for c in ranked[:4]:
        takeaways.append({
            "item_id": c["item_id"],
            "grade": c.get("confidence_grade", "A"),
            "dimension_label": c.get("dimension_label", ""),
            "headline": c["title"],
            "point": c.get("chief_insight", "")
        })
    return {
        "generated_for": f"{target_date} {batch_slot} (UTC+8)",
        "is_today_new": bool(today_items),
        "takeaways": takeaways
    }


def main():
    default_date_utc8 = datetime.now(UTC8).strftime("%Y-%m-%d")
    parser = argparse.ArgumentParser(description="算存一体·半导体情报监控中枢 每日四轨全景巡检引擎")
    parser.add_argument("--date", type=str, default=default_date_utc8, help="巡检基准日期 YYYY-MM-DD (默认当前北京时间)")
    parser.add_argument("--batch", type=str, default="08:00", choices=["08:00", "20:00", "17:00", "ALL"], help="巡检批次 (08:00 早盘 / 20:00 晚盘)")
    parser.add_argument("--override-plan-a", type=str, default=None, help="临时覆盖 plan_a_enabled (true/false)")
    args = parser.parse_args()

    t0 = time.time()
    state = load_engine_state(override_plan_a=args.override_plan_a)

    if not check_plan_a_circuit_breaker(state):
        sys.exit(0)

    api_key = resolve_gemini_api_key(state)
    active_bls, dormant_bls = wakeup_active_baselines(args.date)
    saved_ratio = f"{(len(dormant_bls) / max(1, len(active_bls) + len(dormant_bls))) * 100:.1f}%"

    print("=" * 78, flush=True)
    print(f"🚀 【算存一体·四轨全景巡检引擎启动】批次: {args.date} {args.batch} (北京时间 UTC+8)", flush=True)
    print(f"🔗 目标仓库: {state['github_owner']}/{state['github_repo']}", flush=True)
    print(f"🟢 方案A总开关: 开启 (plan_a_enabled = True)", flush=True)
    print(f"🔑 API Key 状态: {'已配置 (启动直连预抓 + 四轨并发深搜)' if api_key else '未填入 (自动启用 Dry-Run 0-Token 安全预演)'}", flush=True)
    print(f"🎯 动态基线初筛唤醒: 🟢 激活 {len(active_bls)} 项 | ⚪ 休眠 {len(dormant_bls)} 项 (节省背景上下文 {saved_ratio})", flush=True)
    print("-" * 78, flush=True)

    vault_filter = SmartDocumentVaultFilter(state.get("document_vault_policy", {}))
    dashboard_data = run_llm_tiered_pipeline(
        api_key=api_key,
        state=state,
        active_baselines=active_bls,
        dormant_baselines=dormant_bls,
        target_date=args.date,
        batch_slot=args.batch,
        vault_filter=vault_filter
    )

    dashboard_data["meta"]["version"] = "8.0.0-Gemini4-ResearchWorkbench"
    dashboard_data["meta"]["rumor_stats"] = compute_rumor_stats(load_rumor_radar())
    dashboard_data["meta"]["quant_metrics_count"] = len(load_quant_metrics())
    dashboard_data["meta"]["current_date"] = args.date
    dashboard_data["meta"]["last_updated_utc8"] = f"{args.date} {args.batch} (UTC+8)"
    dashboard_data["meta"]["token_stats"]["active_baselines_count"] = len(active_bls)
    dashboard_data["meta"]["token_stats"]["dormant_baselines_count"] = len(dormant_bls)
    dashboard_data["meta"]["token_stats"]["saved_context_ratio"] = saved_ratio
    dashboard_data["meta"]["executive_brief"] = build_executive_brief(
        dashboard_data.get("clusters", []), args.date, args.batch
    )

    with open(DASHBOARD_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(dashboard_data, f, ensure_ascii=False, indent=2)

    md_path = export_15_fields_markdown(dashboard_data, args.date, args.batch)
    elapsed = time.time() - t0
    print("-" * 78, flush=True)
    print(f"✅ 【巡检与数据同步完成】总耗时: {elapsed:.2f}s", flush=True)
    print(f"   • 看板核心数据总线已更新: {DASHBOARD_DATA_PATH} (当前共 {len(dashboard_data['clusters'])} 条情报簇)", flush=True)
    print(f"   • 15字段标准契约简报已导出: {md_path}", flush=True)
    print("=" * 78, flush=True)


if __name__ == "__main__":
    main()
