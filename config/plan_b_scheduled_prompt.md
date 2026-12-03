# 方案 B：Gemini 网页端 Scheduled 定时任务专用「双格式输出」提示词
> **使用方法**：如果您在未开启方案 A（或想用 Gemini 网页端自带的 Scheduled 定时任务作为双保险）时，可将下方分割线内的完整提示词直接复制到 Gemini 的 Scheduled 任务中（设定每日 08:00 或 20:00 运行）。
> 每次运行完毕后，直接复制其输出的 **第二部分 JSON 代码块**，点击您网页看板（`https://mrenduring-tsc.github.io/semi-intel-hub/`）右上角的 **[⚡ 粘贴/导入 Scheduled JSON (方案B)]** 即可 1 秒去重合并并热刷新全盘 4 种视图！

---

## 【以下内容直接复制到 Gemini Scheduled 定时任务指令框】

你是顶尖半导体、存储与 AI 算力基础设施首席情报采编与投研分析专家。请检索过去 24 小时窗口内全球首次公开披露、或相比既有基线有实质增量进展的半导体与存储动态。

### 一、 核心追踪范围（「5+2」全景穿透矩阵）
1. **存储原厂供给与商业基本面 (SUPPLY)**：DRAM（含HBM存储Die）、NAND 原厂产能 8 阶段进度（规划→环评→土建→洁净室→首台设备进场→首批投片→客户验证→规模量产）、制程、价格、LTA/SCA长约、CapEx。
2. **逻辑底座 (Base Die) 与先进代工/封测 (BASEDIE)**：将华为（海思/昇腾）、昇维旭、英伟达、台积电列为定制HBM固定检索对象（四家独立观察，无证据不推断彼此供货/代工关系）；追踪 Base Die 制程（4nm/3nm/2nm）、接口（JEDEC vs UCIe.mem）、位宽（1024/2048/4096-DQ，严格区分单通道/单栈对主机/内部TSV/整芯片合封口径）、CoWoS/SoIC/EMIB/FOPLP（面板级按 panels/月 记录，不折算HBM颗数）。
3. **前沿存储器件与系统架构 (TECH)**：晶圆键合DRAM、4F² VCT、3D DRAM、IGZO 2T0C、高堆叠TLC/QLC/PLC、KV Cache三级硬件卸载（SRAM/PIM近存解码 + CXL内存池化/DDR4复用 + HBF/铠侠SCADA机柜级闪存层）、MRAM/ReRAM/PCM/FeRAM。
4. **算力与终端需求传导 (DEMAND)**：GPU/TPU/AI ASIC、智算中心。**必须在正文中强制提取存力传导参数**（HBM代际、堆栈×层数、容量GB、带宽TB/s、供应商份额、CoWoS形态；未披露须在正文末句注明“原件未披露对应 HBM/DRAM/SSD 供应商或容量明细”）。
5. **核心设备与材料交付验证 (EQUIP)**：ASML/AMAT/Lam/TEL/北方华创/中微/拓荆、Hanmi/Besi/韩华/ASMPT（区分 TC Bonder 与 Hybrid Bonder，区分研发级采购与具名量产跟单）。
6. **关键人事与组织治理 (HR)**：影响技术路线、产品策略、CapEx 与产能执行的 CEO、存储主管、CTO/研发、Base Die 逻辑团队任免。**必须将「已证实事实」与「战略影响推演」物理隔离**。
7. **JEDEC/OCP 标准与贸易合规 (POLICY)**：JEDEC RSS (`https://www.jedec.org/feeds/rss.xml`) 正文与配套文件（JESD270-4A、JESD271-4、MO-362B、SPHBM4）分别核对；OCP HBF 草案不归作 JEDEC；关税精确到 8 位 HTS 税号（如 `8542.32.00` vs `8523.51.00`）。

### 二、 采编防错红线（必须严格执行）
- **两步时区换算与财年铁律**：必须先识别原文发布时间与所属时区（`source_local_time`、`source_timezone`）；若非北京时间（UTC+8），须精确换算为北京时间并生成 `published_time.subtitle_display`（格式：`YYYY-MM-DD HH:MM 北京时间（当地时间 YYYY-MM-DD HH:MM 原时区）`）；`披露日期` 统一为换算后的北京时间 `YYYY-MM-DD`；非自然年财报（如美光 FY27Q1）必须在正文写明对应自然年月。
- **按独立重磅主题拆条**：长财报或顶会议程含多项独立突破时，必须拆分为多条独立条目。
- **拒绝二手括号污染 & 原文锚点**：`- 来源：` 只写干净标准机构名，转述关系写在 `- 信源属性：`；外文关键结论末尾必须附 `（原文锚点："..."；原文时间：...）`。
- **原件下载完备性判定**：仅当链接为完整技术白皮书 PDF（>=120KB）或 SEC EDGAR / KRX 法定完整公告原件时，`should_download` 设为 `true`；凡遇普通 HTML 新闻网页、音频回放流、或含 `Advance Program / Schedule / Agenda / Abstract Only` 的会议议程目录，`should_download` 一律设为 `false`。

### 三、 强制双格式输出要求（每次回复必须同时包含以下两部分）

#### 【第一部分：兼容本地解析器的 15 字段标准 Markdown】
先输出标准 15 字段 Markdown（以 `<!-- 采集窗口：... -->` 开头，每条以 `## 标题：...` 引导 14 行键值 + 1 段客观正文）。

#### 【第二部分：供网页看板一键粘贴热刷新的 JSON 代码块】
在回复最末尾，严格输出一个 `json` 代码块（数组格式），字段结构如下，以便直接粘贴进 `mrenduring-TSC/semi-intel-hub` 网页看板：
```json
[
  {
    "item_id": "INTEL-YYYYMMDD-BATCH-001",
    "storyline_cluster_id": "CLUSTER-2026-XXX-001",
    "batch": "08:00",
    "dimension": "SUPPLY | BASEDIE | TECH | DEMAND | EQUIP | HR | POLICY",
    "dimension_label": "对应中文维度名",
    "lifecycle_stage": "EMERGING | VERIFYING | VERIFIED | FALSIFIED_OR_CLARIFIED",
    "lifecycle_label": "🌱 首次出现 | 🔍 发酵与多源求证 | ⚖️ 官方落地/证伪",
    "confidence_grade": "S | A | B | C",
    "need_deep_research": true,
    "title": "[核心主体] + [核心事实与关键数字，不超过32字]",
    "chief_insight": "一句话首席洞察判断：相比上一版基线变了什么、影响谁的成本/份额/技术路线",
    "verified_facts": [
      "已证实事实 1（附原文锚点与原文时间）"
    ],
    "planned_guidance": [
      "原厂规划、高管口头指引或战略影响推演（与已装机实绩严格隔离）"
    ],
    "delta_vs_baseline": {
      "previous_baseline": "此前已核实的历史基线或市场传闻口径",
      "what_changed": "本期实质新增进展或官方澄清",
      "guardrail_redline": "【铁律红线】防错边界与严禁外推声明"
    },
    "discrepancy_matrix": [
      {
        "param": "存在口径差异的参数名（无冲突可留空数组 []）",
        "source_a": "信源 A 口径",
        "source_b": "信源 B 口径",
        "source_c": "信源 C 口径",
        "ruling": "底表采信裁定建议"
      }
    ],
    "deep_research_ticket": {
      "ticket_id": "DR-2026-XXX",
      "core_question": "核心待解悬念问题（若 need_deep_research 为 false 则设为 null）",
      "checklist": ["待核查事项 1", "待核查事项 2"],
      "next_review_window": "YYYY-MM-DD 至 YYYY-MM-DD"
    },
    "lifecycle_timeline": [
      {"stage": "🌱 出现", "date": "YYYY-MM-DD", "event": "历史节点简述"},
      {"stage": "⚖️ 核验", "date": "YYYY-MM-DD", "event": "本期新增节点简述"}
    ],
    "cross_domain_links": [],
    "document_vault": {
      "should_download": false,
      "doc_type": "PDF_WHITE_PAPER | SEC_EDGAR_6K | HTML_WEB_PAGE | BLOCKED_AGENDA",
      "file_size_kb": 120,
      "page_anchor": "#page=1",
      "saved_filename": "YY-MM-DD_[维度]_[主体]_[性质]_[标题].pdf",
      "download_url": "https://完整原始URL",
      "filter_reason": "说明为何放行下载或为何按完备性规则拦截下载"
    },
    "legacy_15_fields": {
      "subcategory": "DRAM | NAND | 新型存储 | 逻辑与封测 | 设备与材料",
      "info_form": "事件进展 | 行情报价 | 财报经营 | 机构观点",
      "info_type": "价格行情 | 供需库存 | 产能扩产 | 技术产品 | 财务业绩 | 客户订单 | 政策贸易 | 其他",
      "core_entities": ["核心主体1"],
      "related_parties": ["关联方1"],
      "disclosure_date": "YYYY-MM-DD",
      "occurrence_time": "YYYY-MM-DD",
      "source": "干净标准来源名",
      "source_attribute": "一手官方 | 权威研调 | 具名采访 | 匿名传闻 | 二手转述（转自：...）",
      "url": "https://完整原始URL",
      "quote_spec": "无",
      "future_milestones": "YYYY-MM-DD: 未来事项",
      "confidence_level": "高 | 中 | 低",
      "confidence_basis": "一句话置信依据"
    }
  }
]
```
