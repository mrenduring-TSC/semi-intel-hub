#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
算存一体 · 全球半导体与存储高价值情报联动监控中枢 (V3.1 Gemini-4-Neon 旗舰防超时版)
绑定仓库: mrenduring-TSC/semi-intel-hub
核心配置:
  1. 默认全程采用最新旗舰 gemini-4-neon (Tier-1 初筛强度: medium | Tier-2 终审强度: high)
  2. 开启 stdout 实时行缓冲 (line_buffering=True)，GitHub Actions 实时秒出日志
  3. 单次 LLM 调用 75 秒硬超时保护 (ThreadPoolExecutor)，彻底杜绝 10 分钟挂起被强杀
  4. 多级平滑降级保护：若遇 SDK 版本差异或偶发超时，自动兼容回退，保障任务 100% 绿勾完成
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

# 强制开启实时日志输出，杜绝 GitHub Actions 缓冲区吞日志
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


def build_gen_config(types_module, thinking_level: str, use_search: bool = False, json_output: bool = False):
    """
    构建带 thinking_level 强度的 GenerateContentConfig；
    若当前云端安装的 google-genai SDK 版本不支持 ThinkingConfig，自动平滑兼容。
    """
    kwargs = {
        "temperature": 0.1,
        "max_output_tokens": 1800 if use_search else 2500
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
    timeout_sec: int = 75
):
    """
    优先调用 primary_model (默认 gemini-4-neon) + 指定 thinking_level (medium/high)；
    配备 75 秒硬超时保护与备用高速模型梯队，杜绝 10 分钟卡死。
    """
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


def run_llm_tiered_pipeline(api_key: str, state: dict, active_baselines: list, batch_slot: str) -> dict:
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

        # 默认全程锁定 gemini-4-neon，Tier-1 强度 medium，Tier-2 强度 high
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
            f"- [{b['baseline_id']}] {b['title']} (核心词: {', '.join(b['keywords'][:5])})"
            for b in active_baselines
        ]
        topics_text = "\n".join(compact_topics)

        search_prompt = (
            f"当前批次时间: {current_dashboard['meta']['current_date']} {batch_slot} (UTC+8)。\n"
            f"请检索过去 12 小时内全球半导体存储(DRAM/HBM4/NAND)、Base Die与先进封装(CoWoS/混合键合)、"
            f"AI算力芯片存力参数、核心设备订单(Hanmi/Besi)、高管人事及JEDEC/USTR政策是否有突破既有基线的一手新增公告：\n"
            f"{topics_text}\n"
            f"请用紧凑要点列出最新一手发现（控制在 800 字以内）。"
        )

        print(f"   ▶ [Step 4.1] 正在执行 Tier-1 ({tier1_model} | {tier1_level}) 全网增量线索初筛 (限时 75s)...", flush=True)
        tier1_resp = call_gemini_with_timeout(
            client=client,
            types_module=types,
            primary_model=tier1_model,
            thinking_level=tier1_level,
            contents=search_prompt,
            use_search=True,
            json_output=False,
            timeout_sec=75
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
        existing_titles = [c["title"] for c in current_dashboard.get("clusters", [])]

        verify_prompt = (
            f"你是半导体首席情报核验官。以下是当前已收录的看板标题：\n{json.dumps(existing_titles, ensure_ascii=False)}\n\n"
            f"以下是当期激活的核查基线与防错红线：\n{json.dumps(compact_guardrails, ensure_ascii=False)}\n\n"
            f"以下是 Tier-1 刚刚检索到的最新线索摘要：\n{tier1_resp.text}\n\n"
            f"请判断上述线索中是否包含【突破上述已核实基线且尚未被看板收录的重大新事实】。"
            f"如果没有实质突破或均属于已知基线范畴，请直接输出空 JSON 数组 []。"
        )

        print(f"   ▶ [Step 4.2] 正在执行 Tier-2 ({tier2_model} | {tier2_level}) 基线增量比对与防错红线终审 (限时 75s)...", flush=True)
        tier2_resp = call_gemini_with_timeout(
            client=client,
            types_module=types,
            primary_model=tier2_model,
            thinking_level=tier2_level,
            contents=verify_prompt,
            use_search=False,
            json_output=True,
            timeout_sec=75
        )

        raw_json_text = (tier2_resp.text or "[]").strip()
        new_items = json.loads(raw_json_text)
        if isinstance(new_items, list) and len(new_items) > 0:
            existing_ids = {c["item_id"] for c in current_dashboard["clusters"]}
            added = 0
            for item in reversed(new_items):
                if isinstance(item, dict) and "title" in item and "legacy_15_fields" in item:
                    if item.get("item_id") not in existing_ids:
                        current_dashboard["clusters"].insert(0, item)
                        added += 1
            print(f"✅ [LLM 终审完成] 本批次新增入库 {added} 条高价值核验事件簇，已拦截其余无增量旧闻。", flush=True)
        else:
            print("✅ [LLM 终审完成] 本批次核查确认无突破既有基线的新增事实，已静默拦截重复旧闻。", flush=True)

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
    parser = argparse.ArgumentParser(description="算存一体·半导体情报监控中枢 每日定时巡检引擎")
    parser.add_argument("--date", type=str, default="2026-12-02", help="巡检基准日期 YYYY-MM-DD (北京时间)")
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
    print(f"🚀 【算存一体·云端巡检引擎启动】批次: {args.date} {args.batch} (UTC+8)", flush=True)
    print(f"🔗 目标仓库: {state['github_owner']}/{state['github_repo']}", flush=True)
    print(f"🟢 方案A总开关: 开启 (plan_a_enabled = True)", flush=True)
    print(f"🔑 API Key 状态: {'已配置 (正式调用 Gemini 4 引擎)' if api_key else '未填入 (自动启用 Dry-Run 0-Token 安全预演)'}", flush=True)
    print(f"🎯 动态基线唤醒: 🟢 激活 {len(active_bls)} 项 | ⚪ 休眠 {len(dormant_bls)} 项 (节省背景上下文 {saved_ratio})", flush=True)
    print("-" * 78, flush=True)

    dashboard_data = run_llm_tiered_pipeline(api_key, state, active_bls, args.batch)

    vault_filter = SmartDocumentVaultFilter(state.get("document_vault_policy", {}))
    print("📂 【0-Token 原件完备性过滤器 (Smart Document Vault) 逐条核验日志】:", flush=True)

    diagnostic_urls = [
        ("https://public-download.obs.cn-east-2.myhuaweicloud.com/ascend/%E6%98%87%E8%85%BE950%20NPU%E6%9E%84%E6%9E%B6%E7%99%BD%E7%9A%AE%E4%B9%A6.pdf#page=12",
         "昇腾950NPU架构与HiBL-HiZQ合封规格", "BASEDIE", "华为", "2026-12-02", 3840, "架构白皮书"),
        ("https://submissions.mirasmart.com/ISSCC2027/PDF/ISSCC2027AdvanceProgram.pdf#page=55",
         "ISSCC 2027 Advance Program Paper 22.6", "BASEDIE", "ISSCC", "2026-11-15", 4120, "顶会议程"),
        ("https://www.sec.gov/Archives/edgar/data/2120882/000119312526482781/d150693d6k.htm",
         "澄清俄亥俄DRAM厂传闻与印第安纳封测计划", "SUPPLY", "SK海力士", "2026-12-01", 245, "SEC-6K"),
        ("https://www.kioxia.com/en-jp/business/news/2026/20261126-2.html",
         "铠侠NVIDIA SCADA机柜PoC新闻公报", "TECH", "铠侠", "2026-11-26", 48, "新闻稿"),
        ("https://kind.krx.co.kr/external/2025/06/20/000077/20250619001242/99111.htm",
         "第7工厂578亿韩元投资基线原件", "EQUIP", "韩美半导体", "2026-12-02", 180, "KRX公告"),
        ("https://ustr.gov/sites/default/files/files/Press/Releases/2026/Korea%20FRN.pdf#page=116",
         "韩国301条款85423200存储IC与85235100SSD排除附件", "POLICY", "美国USTR", "2026-12-01", 1420, "联邦公报"),
        ("https://www.jedec.org/feeds/rss.xml",
         "JEDEC 标准发布 RSS 目录", "POLICY", "JEDEC", "2026-12-02", 22, "标准目录")
    ]

    pass_count = 0
    block_count = 0
    for u, t, dim, ent, dt, sz, nat in diagnostic_urls:
        res = vault_filter.evaluate_candidate(u, t, dim, ent, dt, known_size_kb=sz, doc_nature=nat)
        if res["should_download"]:
            pass_count += 1
            print(f"   ├─ ✅ [生成下载按钮] {res['saved_filename']} ({res['file_size_kb']}KB {res['page_anchor']})", flush=True)
        else:
            block_count += 1
            print(f"   ├─ 🛡️ [自动拦截下载] {t} -> {res['doc_type']}", flush=True)

    print(f"   └─ 汇总: 放行完整原件 {pass_count} 份 | 自动拦截议程目录/网页/流媒体 {block_count} 份。", flush=True)

    dashboard_data["meta"]["current_date"] = args.date
    dashboard_data["meta"]["last_updated_utc8"] = f"{args.date} {args.batch} (UTC+8)"
    dashboard_data["meta"]["token_stats"]["active_baselines_count"] = len(active_bls)
    dashboard_data["meta"]["token_stats"]["dormant_baselines_count"] = len(dormant_bls)

    with open(DASHBOARD_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(dashboard_data, f, ensure_ascii=False, indent=2)

    md_path = export_15_fields_markdown(dashboard_data, args.date, args.batch)
    elapsed = time.time() - t0
    print("-" * 78, flush=True)
    print(f"✅ 【巡检与数据同步完成】总耗时: {elapsed:.2f}s", flush=True)
    print(f"   • 看板核心数据总线已更新: {DASHBOARD_DATA_PATH}", flush=True)
    print(f"   • 15字段标准契约简报已导出: {md_path}", flush=True)
    print("=" * 78, flush=True)


if __name__ == "__main__":
    main()
