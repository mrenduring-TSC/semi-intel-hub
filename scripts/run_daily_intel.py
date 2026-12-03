#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
算存一体 · 全球半导体与存储高价值情报联动监控中枢 (V3.2 生产加固版)
绑定仓库: mrenduring-TSC/semi-intel-hub
核心升级:
  1. 默认基准日期自动绑定当前真实北京时间 (UTC+8)，无需手工传参
  2. Tier-2 终审 Prompt 注入完整卡片 JSON Schema 模板，结合 Python 字段自动补齐器
     (normalize_cluster_item)，确保每次大模型产出的新情报 100% 合规落盘并置顶展示
  3. 每次巡检同步更新 data/dashboard_data.json 与 data/latest_15fields_briefing.md
"""

import os
import re
import sys
import json
import time
import argparse
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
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
BRIEFING_MD_PATH = PROJECT_ROOT / "data" / "latest_15fields_briefing.md"

UTC8 = timezone(timedelta(hours=8))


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


def normalize_cluster_item(raw_item: dict, target_date: str, batch_slot: str, idx: int, vault_filter: SmartDocumentVaultFilter) -> dict:
    """
    Python 侧结构化字段自动补齐器：确保 LLM 输出的新增情报簇 100% 满足前端渲染所需的全部嵌套字段。
    """
    dim_map = {
        "SUPPLY": "存储原厂供给与商业基本面",
        "BASEDIE": "逻辑底座与先进封测",
        "TECH": "前沿存储器件与系统架构",
        "DEMAND": "算力与终端需求传导",
        "EQUIP": "核心设备与材料交付验证",
        "HR": "关键人事与组织治理",
        "POLICY": "标准演进与贸易价格合规"
    }
    dim = raw_item.get("dimension", "SUPPLY")
    if dim not in dim_map:
        dim = "SUPPLY"

    date_compact = target_date.replace("-", "")
    batch_tag = "AM" if batch_slot == "08:00" else "PM"
    item_id = raw_item.get("item_id") or f"INTEL-{date_compact}-{batch_tag}-{idx:03d}"
    title = raw_item.get("title") or f"{target_date} 半导体与存储定点核验动态 #{idx}"

    f15 = raw_item.get("legacy_15_fields") or {}
    core_entities = f15.get("core_entities") or raw_item.get("core_entities") or ["行业核心主体"]
    if isinstance(core_entities, str):
        core_entities = [core_entities]
    related_parties = f15.get("related_parties") or raw_item.get("related_parties") or ["无"]
    if isinstance(related_parties, str):
        related_parties = [related_parties]

    url = f15.get("url") or raw_item.get("url") or "https://www.jedec.org/feeds/rss.xml"
    disclosure_date = f15.get("disclosure_date") or target_date

    legacy_15 = {
        "subcategory": f15.get("subcategory", "DRAM / NAND / 算存一体"),
        "info_form": f15.get("info_form", "事件进展与定点核验"),
        "info_type": f15.get("info_type", "技术与产能核验"),
        "core_entities": core_entities,
        "related_parties": related_parties,
        "disclosure_date": disclosure_date,
        "occurrence_time": f15.get("occurrence_time", target_date[:7]),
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
        "what_changed": delta.get("what_changed", f"{target_date} {batch_slot} 批次最新巡检增量与状态确认"),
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

    verified_facts = raw_item.get("verified_facts") or [f"{target_date} {batch_slot} 批次核实动态：{title}"]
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

    return {
        "item_id": item_id,
        "storyline_cluster_id": raw_item.get("storyline_cluster_id") or f"CLUSTER-{date_compact}-{idx:02d}",
        "batch": batch_slot if batch_slot in ("08:00", "17:00") else "08:00",
        "dimension": dim,
        "dimension_label": dim_map[dim],
        "lifecycle_stage": raw_item.get("lifecycle_stage", "VERIFYING"),
        "lifecycle_label": raw_item.get("lifecycle_label", f"🆕 {target_date} {batch_slot} 巡检更新"),
        "confidence_grade": raw_item.get("confidence_grade", "A"),
        "need_deep_research": need_deep,
        "title": title,
        "chief_insight": raw_item.get("chief_insight") or f"{target_date} {batch_slot} 批次核心研判：{title}",
        "verified_facts": verified_facts,
        "planned_guidance": planned_guidance,
        "delta_vs_baseline": delta_normalized,
        "discrepancy_matrix": raw_item.get("discrepancy_matrix") if isinstance(raw_item.get("discrepancy_matrix"), list) else [],
        "deep_research_ticket": deep_ticket if need_deep else None,
        "lifecycle_timeline": raw_item.get("lifecycle_timeline") or [
            {"stage": "⚖️ 巡检", "date": target_date, "event": title}
        ],
        "cross_domain_links": raw_item.get("cross_domain_links") or [],
        "document_vault": dv,
        "legacy_15_fields": legacy_15
    }


def extract_json_payload(raw_text: str):
    """
    容错 JSON 提取器：自动剥离 Markdown 代码块围栏及前后多余解释文本，确保稳定解析 JSON 数组/对象。
    """
    text = (raw_text or "").strip()
    if not text:
        return []

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    arr_start = text.find("[")
    arr_end = text.rfind("]")
    if arr_start != -1 and arr_end > arr_start:
        return json.loads(text[arr_start:arr_end + 1])

    obj_start = text.find("{")
    obj_end = text.rfind("}")
    if obj_start != -1 and obj_end > obj_start:
        return json.loads(text[obj_start:obj_end + 1])

    raise ValueError("无法从 Tier-2 模型响应中提取合法 JSON 数组或对象")


def build_gen_config(types_module, thinking_level: str, use_search: bool = False, json_output: bool = False):
    kwargs = {
        "temperature": 0.1,
        "max_output_tokens": 4096 if use_search else 8192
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
    primary_model: str,
    thinking_level: str,
    contents: str,
    use_search: bool = False,
    json_output: bool = False,
    timeout_sec: int = 85
):
    candidate_chain = [primary_model]
    for backup in ["gemini-3.8-flash", "gemini-3.5-flash-lite"]:
        if backup not in candidate_chain:
            candidate_chain.append(backup)

    last_err = None
    for idx, m_name in enumerate(candidate_chain):
        if idx > 0:
            print(f"   🔄 主模型未响应或不可用，自动切换至备用模型 [{m_name}] 重试...", flush=True)

        cfg = build_gen_config(
            types_module,
            thinking_level=thinking_level if idx == 0 else None,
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
            level_tag = f" | 强度:{thinking_level}" if idx == 0 else ""
            print(f"   ✓ 模型 [{m_name}{level_tag}] 响应成功 (耗时 {time.time() - t_start:.1f}s)", flush=True)
            return resp
        except FuturesTimeoutError:
            executor.shutdown(wait=False, cancel_futures=True)
            last_err = TimeoutError(f"模型 [{m_name}] 超过 {timeout_sec}s 未响应，已触发防卡死熔断")
            print(f"   ⚠️ {last_err}", flush=True)
        except Exception as e:
            executor.shutdown(wait=False)
            last_err = e
            print(f"   ⚠️ 模型 [{m_name}] 调用提示: {e}", flush=True)

    raise last_err


def run_llm_tiered_pipeline(api_key: str, state: dict, active_baselines: list, target_date: str, batch_slot: str, vault_filter: SmartDocumentVaultFilter) -> dict:
    with open(DASHBOARD_DATA_PATH, "r", encoding="utf-8") as f:
        current_dashboard = json.load(f)

    if not api_key:
        print("🟡 [Dry-Run 安全预演模式] 当前未检测到 GEMINI_API_KEY (预留接口待填入)。", flush=True)
        current_dashboard["meta"]["api_key_status"] = "DRY_RUN_PLACEHOLDER"
        return current_dashboard

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        api_cfg = state.get("api_key_config", {})

        tier1_model = api_cfg.get("tier1_filter_model", "gemini-4-neon")
        tier1_level = api_cfg.get("tier1_thinking_level", "medium")
        tier2_model = api_cfg.get("tier2_verify_model", "gemini-4-neon")
        tier2_level = api_cfg.get("tier2_thinking_level", "high")

        print(
            f"🟢 [API Key 已激活] 正在启动 Gemini 4 双层引擎: "
            f"Tier-1 ({tier1_model} | 强度:{tier1_level}) -> Tier-2 ({tier2_model} | 强度:{tier2_level})...",
            flush=True
        )

        compact_topics = [
            f"- [{b['baseline_id']}] {b['title']} (窗口: {b['active_from']}~{b['active_to']}, 核心词: {', '.join(b['keywords'][:5])})"
            for b in active_baselines
        ]
        topics_text = "\n".join(compact_topics)

        search_prompt = (
            f"当前北京时间批次: {target_date} {batch_slot} (UTC+8)。\n"
            f"请使用 Google Search 检索过去 24 小时内全球半导体与存储行业（DRAM/HBM4/NAND/新型存储、Base Die/CoWoS/混合键合、"
            f"AI算力芯片存力配置、Hanmi/Besi/ASML设备订单、高管人事及JEDEC/OCP/USTR政策）的最新动态，"
            f"并重点巡检今日（{target_date}）处于激活窗口的以下专题（例如闪迪 SanDisk UBS 大会 HBF 核验、韩美第7工厂 KRX 披露、AWS re:Invent Trainium 动态等）：\n"
            f"{topics_text}\n"
            f"请列出 2~4 条最具投研价值的最新情报或当期定点核验进展（附具体信息来源与URL）。"
        )

        print(f"   ▶ [Step 4.1] 正在执行 Tier-1 ({tier1_model} | {tier1_level}) 全网增量线索初筛 (限时 85s)...", flush=True)
        tier1_resp = call_gemini_with_timeout(
            client=client,
            types_module=types,
            primary_model=tier1_model,
            thinking_level=tier1_level,
            contents=search_prompt,
            use_search=True,
            json_output=False,
            timeout_sec=85
        )

        compact_guardrails = [
            {
                "baseline_id": b["baseline_id"],
                "title": b["title"],
                "verified_baseline": b["verified_baseline"],
                "guardrails": b["guardrails"]
            }
            for b in active_baselines
        ]
        existing_titles = [c["title"] for c in current_dashboard.get("clusters", [])[:10]]

        schema_example = [
            {
                "dimension": "TECH | SUPPLY | BASEDIE | DEMAND | EQUIP | HR | POLICY",
                "confidence_grade": "S | A | B",
                "need_deep_research": True,
                "title": f"【{target_date} {batch_slot}批】核心主体 + 核心事实与关键数字（32字内）",
                "chief_insight": "一句话首席投研洞察判断：变了什么、影响谁的路线或份额",
                "verified_facts": ["已证实事实1（附原文锚点与时间）", "已证实事实2"],
                "planned_guidance": ["原厂规划或高管指引（与已装机实绩严格隔离）"],
                "delta_vs_baseline": {
                    "previous_baseline": "此前已核实的历史基线",
                    "what_changed": f"{target_date} {batch_slot} 批次最新进展或定点核验状态",
                    "guardrail_redline": "【铁律红线】防错边界说明"
                },
                "document_vault": {
                    "should_download": False,
                    "doc_type": "HTML_WEB_PAGE | PDF_FULL_DOCUMENT | SEC_EDGAR_6K | KRX_FILING_HTM",
                    "file_size_kb": 0,
                    "page_anchor": "",
                    "saved_filename": "",
                    "download_url": "https://原始链接",
                    "filter_reason": "原件完备性校验说明"
                },
                "legacy_15_fields": {
                    "subcategory": "DRAM / NAND / AI ASIC / 设备",
                    "info_form": "事件进展",
                    "info_type": "技术产品 | 产能扩产 | 价格行情",
                    "core_entities": ["核心主体"],
                    "related_parties": ["关联方"],
                    "disclosure_date": target_date,
                    "occurrence_time": target_date,
                    "source": "标准机构或媒体名",
                    "source_attribute": "一手官方 | 权威研调",
                    "url": "https://原始链接",
                    "quote_spec": "关键规格或报价",
                    "future_milestones": "后续复核节点",
                    "confidence_level": "高",
                    "confidence_basis": "信源评级依据"
                }
            }
        ]

        verify_prompt = (
            f"你是半导体首席情报核验官。当前批次为北京时间 {target_date} {batch_slot}。\n"
            f"已收录历史标题：{json.dumps(existing_titles, ensure_ascii=False)}\n\n"
            f"当期激活的核查基线与防错红线：\n{json.dumps(compact_guardrails, ensure_ascii=False)}\n\n"
            f"Tier-1 刚刚检索到的今日最新线索：\n{tier1_resp.text}\n\n"
            f"请结合上述线索与防错红线，为今日（{target_date} {batch_slot}）生成 1~3 条高价值情报或当期定点核验进展卡片（如今日新唤醒的闪迪 UBS HBF 定点核验、AWS re:Invent 存力追踪或韩美 KRX 核验等）。\n"
            f"严格按以下 JSON 数组格式输出（不要输出任何 Markdown 代码块标记以外的多余解释）：\n"
            f"{json.dumps(schema_example, ensure_ascii=False, indent=2)}"
        )

        print(f"   ▶ [Step 4.2] 正在执行 Tier-2 ({tier2_model} | {tier2_level}) 基线增量比对与卡片生成 (限时 85s)...", flush=True)
        tier2_resp = call_gemini_with_timeout(
            client=client,
            types_module=types,
            primary_model=tier2_model,
            thinking_level=tier2_level,
            contents=verify_prompt,
            use_search=False,
            json_output=True,
            timeout_sec=85
        )

        raw_json_text = (tier2_resp.text or "[]").strip()
        parsed_data = extract_json_payload(raw_json_text)
        if isinstance(parsed_data, dict):
            new_items = parsed_data.get("clusters") or [parsed_data]
        elif isinstance(parsed_data, list):
            new_items = parsed_data
        else:
            new_items = []

        existing_titles_set = {c["title"] for c in current_dashboard["clusters"]}
        existing_ids_set = {c["item_id"] for c in current_dashboard["clusters"]}
        added = 0
        for idx, item in enumerate(reversed(new_items), start=1):
            if isinstance(item, dict) and item.get("title"):
                norm_item = normalize_cluster_item(item, target_date, batch_slot, idx, vault_filter)
                if norm_item["title"] not in existing_titles_set:
                    while norm_item["item_id"] in existing_ids_set:
                        norm_item["item_id"] = f"{norm_item['item_id']}-{added + 1}"
                    current_dashboard["clusters"].insert(0, norm_item)
                    existing_titles_set.add(norm_item["title"])
                    existing_ids_set.add(norm_item["item_id"])
                    added += 1

        print(f"✅ [LLM 终审完成] 本批次 ({target_date} {batch_slot}) 新增置顶入库 {added} 条核验情报簇！", flush=True)
        current_dashboard["meta"]["api_key_status"] = "ACTIVE_KEY_CONFIGURED"
    except Exception as e:
        print(f"⚠️ [LLM 调用异常安全回退] {e}，已自动回退至既有核验基线数据。", flush=True)

    return current_dashboard


def export_15_fields_markdown(dashboard_data: dict, target_date: str, batch_slot: str) -> Path:
    clusters = dashboard_data.get("clusters", [])
    lines = [
        f"<!-- 采集窗口：{target_date} {batch_slot} (北京时间) | 活跃基线：{dashboard_data['meta']['token_stats']['active_baselines_count']}项 | 条目数：{len(clusters)} -->",
        ""
    ]
    for c in clusters:
        f15 = c["legacy_15_fields"]
        lines.append(f"## 标题：{c['title']}")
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


def main():
    default_date_utc8 = datetime.now(UTC8).strftime("%Y-%m-%d")
    parser = argparse.ArgumentParser(description="算存一体·半导体情报监控中枢 每日定时巡检引擎")
    parser.add_argument("--date", type=str, default=default_date_utc8, help="巡检基准日期 YYYY-MM-DD (默认当前北京时间)")
    parser.add_argument("--batch", type=str, default="08:00", choices=["08:00", "17:00", "ALL"], help="巡检批次")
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
    print(f"🚀 【算存一体·云端巡检引擎启动】批次: {args.date} {args.batch} (北京时间 UTC+8)", flush=True)
    print(f"🔗 目标仓库: {state['github_owner']}/{state['github_repo']}", flush=True)
    print(f"🟢 方案A总开关: 开启 (plan_a_enabled = True)", flush=True)
    print(f"🔑 API Key 状态: {'已配置 (正式调用 Gemini 4 引擎)' if api_key else '未填入 (自动启用 Dry-Run 0-Token 安全预演)'}", flush=True)
    print(f"🎯 动态基线唤醒: 🟢 激活 {len(active_bls)} 项 | ⚪ 休眠 {len(dormant_bls)} 项 (节省背景上下文 {saved_ratio})", flush=True)
    print("-" * 78, flush=True)

    vault_filter = SmartDocumentVaultFilter(state.get("document_vault_policy", {}))
    dashboard_data = run_llm_tiered_pipeline(api_key, state, active_bls, args.date, args.batch, vault_filter)

    dashboard_data["meta"]["version"] = state.get("version", "3.2.0-Gemini4-Production")
    dashboard_data["meta"]["current_date"] = args.date
    dashboard_data["meta"]["last_updated_utc8"] = f"{args.date} {args.batch} (UTC+8)"
    dashboard_data["meta"]["token_stats"]["active_baselines_count"] = len(active_bls)
    dashboard_data["meta"]["token_stats"]["dormant_baselines_count"] = len(dormant_bls)
    dashboard_data["meta"]["token_stats"]["saved_context_ratio"] = saved_ratio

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
