<!-- 采集窗口：2026-12-02 08:00 (北京时间) | 活跃基线：11项 | 条目数：7 -->

## 标题：华为昇腾950定制HBM (HiBL 1.0 / HiZQ 2.0) 与 ISSCC 2027 22.6 4096-DQ 架构多源口径核验
- 小类：DRAM / Custom HBM
- 信息形态：多源核验与基线对齐
- 信息类型：技术路线与产品规格
- 核心主体：华为, 海思, 昇腾
- 关联方：ISSCC, SemiAnalysis, 昇维旭, 西安紫光国芯
- 披露日期：2026-12-02
- 发生时间：2026Q4
- 来源：华为官网白皮书 / ISSCC
- 信源属性：一手官方
- 链接：https://public-download.obs.cn-east-2.myhuaweicloud.com/ascend/%E6%98%87%E8%85%BE950%20NPU%E6%9E%84%E6%9E%B6%E7%99%BD%E7%9A%AE%E4%B9%A6.pdf#page=12
- 报价规格：950PR: 8×HiBL 1.0 (128/112GB, 1.6/1.4TB/s); 950DT: 4×HiZQ 2.0 (144/96GB, 4TB/s)
- 未来节点：2027-02-18: ISSCC 2027 Paper 22.6全文披露; 2027Q1: 昇腾960DT目标可用; 2027Q3: 昇腾960PR目标就绪
- 置信度：高
- 置信依据：华为官方架构白皮书原件与ISSCC 2027官方议程交叉核实（评级：A级）

【💡首席洞察】W2W混合键合与4096-DQ超宽接口已成为定制HBM突破单栈带宽瓶颈的核心路径，但在ISSCC 2027年2月全文揭晓DQ物理端点前，必须将白皮书整芯片指标与顶会单篇议程严格物理隔离，严防除数外推谬误。 【✅已证实事实】华为《昇腾950 NPU架构白皮书》p.12-14确认：Ascend 950PR搭载8个HiBL 1.0合封模块，整芯片总配置为128GB或112GB，总带宽1.6 TB/s或1.4 TB/s；Ascend 950DT搭载4个HiZQ 2.0合封模块，整芯片总配置144GB或96GB，总带宽4 TB/s。 ISSCC 2027 Advance Program Session 22 Paper 22.6 披露面向AI的64通道、4096-DQ晶圆对晶圆（W2W）键合定制HBM架构（议程阶段未指明HiBL/HiZQ商业代号归属）。 华为云国际站服务声明 §2.5.6 核查确认：截至2026-12-02，相关云服务可用区声明仍限中国境内，尚无海外节点已普遍可购的一手配置证据（原文锚点："Section 2.5.6 Service Region Limited to Mainland China"；原文时间：2026-12-01 23:00 UTC+8）。 【🔵规划与指引】华为2026-09-17公布路线图目标：昇腾950海外云节点原计划11-30节点；下一代昇腾960DT目标CY2027 Q1可用、960PR目标CY2027 Q3就绪；Atlas 960E系统上限规划为4096 NPU / 最高1 PB HBM（系统级上限，严禁折算单颗参数）。 SemiAnalysis (2026-10-21) 假设8 stacks、单栈256 data bit、单引脚6.4 Gb/s推算HiBL 1.0理论峰值带宽1.6384 TB/s（第三方理论估算，未公开Pin Map）。 【🛡️防错红线】【铁律红线】1. 严禁用白皮书整芯片总容量/总带宽除以模块数（8或4）当作单颗模块实测规格；2. 2027-02 ISSCC全文发布前严禁将4096-DQ直接赋给HiBL 1.0或HiZQ 2.0；3. 昇维旭深圳水务批复/US12666589B2专利及西安紫光国芯(874451) 2+4小批量验证均无证据与ISSCC 22.6存在供货或代工关联。

## 标题：SK海力士6-K正式否认年底开建俄亥俄DRAM厂；美光UBS披露新增至2031+长约及新厂mid/late-2028口径分歧
- 小类：DRAM / HBM
- 信息形态：法定澄清与会议增量
- 信息类型：产能扩产与长约锁量
- 核心主体：SK海力士, 美光
- 关联方：Solidigm, UBS
- 披露日期：2026-12-01
- 发生时间：2026-12-01
- 来源：SEC EDGAR / 美光投资者关系官网
- 信源属性：一手官方
- 链接：https://www.sec.gov/Archives/edgar/data/2120882/000119312526482781/d150693d6k.htm
- 报价规格：新增SCA延伸至2031+；印州封装厂2028-10洁净室/2029H2量产
- 未来节点：2026-12-18: 美光FY27Q1电话会; 2027-02-26: 海力士Solidigm美国厂续披露窗口
- 置信度：高
- 置信依据：SEC Form 6-K法定公告与美光官方投资者会议一手实录（评级：S级）

【💡首席洞察】三大原厂对2027-2028新增绿地晶圆厂（Greenfield Fab）均保持极度克制的资本开支纪律：海力士直接证伪北美新建DRAM厂传闻，美光则通过延伸至2031年后的多年期SCA长约锁定远期ROIC，且部分Custom HBM4E Base Die确认引入客户定制逻辑。 【✅已证实事实】SK海力士于2026-12-01提交SEC Form 6-K法定澄清公告，正式否认韩媒关于『推进或已决定2026年底开建美国俄亥俄州DRAM晶圆厂』的报道，明确相关事项均未决定（原文锚点："nothing has been decided with respect to the construction of a DRAM fab in Ohio"；原文时间：2026-12-01 16:30 EST）。 SK海力士同一份6-K确认美国印第安纳州先进封装厂维持既有规划：目标2028年10月完成洁净室（Cleanroom），2029年下半年（2029H2）实现HBM量产；此前11-27 6-K亦确认Solidigm美国NAND厂扩产方案未定（60万亿韩元仅为媒体猜测金额），续披露期延至3个月后。 美光于北京时间2026-12-01 23:15 UBS全球科技大会披露：在9月底已签署26份多年期供应协议（SCA）基础上继续签署新SCA，部分长约期限延伸至2031年及以后；同时确认部分客户的Custom HBM4E Base Die包含客户自有定制逻辑（需要更深度的前道/后道联合认证）。 【🔵规划与指引】美光CFO在12-01 UBS会议Q&A口头提及日本广岛与爱达荷ID2新厂时间窗口为『mid-2028』，而美光2026年9月书面10-K财报及演示讲义标注Japan/ID2首批晶圆产出（First Wafer Out）为『late-2028』（自然年2028年底）。 美光新加坡HBM先进封装厂于2026-11-19完成首台设备进场（Tool Move-in），维持2027年初首批产出目标（非HVM规模量产）。 【🛡️防错红线】【铁律红线】1. 严禁将海力士俄亥俄DRAM厂或Solidigm美国60万亿韩元NAND传闻计入已承诺产能，严禁与印第安纳封装厂混同；2. 美光9-30的>75%为CY2027公司总体出货量覆盖，非HBM专属；3. 美光新厂mid-2028(口头)与late-2028(书面)分歧留待2026-12-18 08:00 (FY27Q1财报电话会)复核，当前产能底表暂不修改。

## 标题：铠侠NVIDIA SCADA机柜PoC (144块XD8) 与 XL-FLASH Gen3 / GP2 指标物理隔离及闪迪HBF前瞻
- 小类：NAND / AI Storage
- 信息形态：技术发布与口径核验
- 信息类型：前沿技术与产品路线
- 核心主体：铠侠, NVIDIA, 闪迪
- 关联方：OCP, SK海力士
- 披露日期：2026-11-26
- 发生时间：2026-11
- 来源：铠侠官网 / 闪迪投资者关系官网
- 信源属性：一手官方
- 链接：https://www.kioxia.com/en-jp/business/news/2026/20261126-2.html
- 报价规格：SCADA PoC: 144×XD8 7.68TB (1.106PB raw); XL-FLASH Gen3: 3μs die latency; GP2: >18M IOPS
- 未来节点：2026-12-03~07: 闪迪UBS会议复核HBF; 2027-03: XL-FLASH Gen3评估芯片; 2027底: GP2 SSD送样
- 置信度：高
- 置信依据：铠侠官方两份独立新闻公报交叉比对（评级：S级）

【💡首席洞察】GPU直连高并发闪存层（GPU-Accessible Flash Tier）正分化为『基于现有PCIe Gen5 TLC的机柜级向量卸载（铠侠SCADA+XD8）』、『超低延迟SLC芯片/极速SSD（XL-FLASH Gen3/GP2）』与『HBM式3D堆叠高带宽闪存（SanDisk/海力士HBF）』三条截然不同的技术支线，严禁跨层级混套延迟与IOPS参数。 【✅已证实事实】铠侠（Kioxia）于2026-11-26正式披露与NVIDIA合作的SCADA（Scalable Capacity Accelerated Data Access）机柜概念验证（PoC）：基于单台NVIDIA GB200 NVL72机柜、18个计算节点、搭载144块现有Kioxia XD8 7.68TB E1.S（BiCS FLASH Gen5 TLC）SSD，整机柜原始闪存容量合计约1.106 PB，面向2万亿个512B向量规模的潜在负载（原文锚点："144 KIOXIA XD8 Series 7.68TB E1.S SSDs totaling 1.106 PB raw flash capacity in a single GB200 NVL72 rack"；原文时间：2026-11-26 10:00 JST）。 铠侠于2026-11-25披露下一代原型指标：XL-FLASH Gen3 芯片层（Die-level）原型实现3 μs平均读取延迟；GP2 SSD单盘原厂内测实现大于1,800万（>18M）随机读IOPS（512B）及28 GB/s顺序读取带宽。 【🔵规划与指引】铠侠路线图规划：XL-FLASH Gen3 计划于2027年3月向选定客户发放功能评估芯片（Functional Evaluation Dies）；GP2 SSD 计划于2027年底提供SSD评估样品。 闪迪（SanDisk）将于北京时间2026-12-03至12-07在UBS全球科技大会进行演讲，需定点核查其是否披露High Bandwidth Flash (HBF) 在既有tape-out与CY2027样品规划之外的实质样片进展。 【🛡️防错红线】【铁律红线】1. 严禁把GP2单盘>18M IOPS或XL-FLASH Gen3芯片层3μs延迟套到SCADA XD8机柜PoC上，亦不得归作HBF；2. 1.106 PB为原始闪存容量、2万亿向量为潜在负载，非端到端实测吞吐或物理HBM替代比例；3. 闪迪HBF必须将单颗HBF memory die、HBF-based产品样品、客户送样/验证严格区分。

## 标题：三星任命黄相准执掌存储、晋升朴镇彪主导Custom HBM并新设逻辑团队；SK海力士招聘锚定TSMC 3nm Base Die
- 小类：DRAM / HBM
- 信息形态：组织人事与研发招聘
- 信息类型：其他
- 核心主体：三星电子, SK海力士
- 关联方：台积电
- 披露日期：2026-11-26
- 发生时间：2026-11
- 来源：三星电子公告 / SK Careers / 韩联社
- 信源属性：一手官方
- 链接：https://www.skcareers.com/Recruit/Detail/R262558
- 报价规格：无
- 未来节点：持续跟踪三星新设逻辑开发团队正式汇报线与HBM4流片良率进展
- 置信度：高
- 置信依据：原厂官方人事通告与官方招聘系统R262558原件核实（评级：A级）

【💡首席洞察】HBM4/4E竞争的胜负手已从单纯的DRAM单元堆叠转向『先进逻辑代工Base Die定制能力』——三星通过换帅+设立独立Custom HBM与逻辑开发团队重构研发现场，海力士则直接按台积电3nm工艺与UCIe/CXL IP配置数字前端/后端团队。 【✅已证实事实】【已证实事实 1】三星电子于2026-11-20正式任命黄相准（Sang Joon Hwang）担任存储业务负责人（Head of Memory Business）；11-24官方高管晋升公告明确列明朴镇彪（박진표 / Park Jin-pyo）晋升并主导下一代Custom HBM研发，同时单列HBM4设计及量产良率负责人。 【已证实事实 2】韩联社（Yonhap）11-26报道三星在Memory Solutions下新设独立的逻辑开发团队（Logic Development Team），专门强化HBM逻辑底座开发（官方尚未公布该新设团队具体负责人及汇报线）。 【已证实事实 3】SK海力士于2026-11-24发布官方社招启事（编号 R262558）：HBM数字前端设计岗将『拥有TSMC 3nm工艺项目经验（TSMC 3nm process experience preferred）』列为明确优待项，后端实现岗列明负责按客户定制需求集成PCIe / UCIe / CXL等高速接口IP（原文锚点："Recruit R262558: TSMC 3nm experience preferred for HBM Base Die frontend/backend"；原文时间：2026-11-24 KST）。 【🔵规划与指引】【战略影响推演（与事实物理隔离）】三星将Custom HBM与HBM4标准品设计/良率职责拆分并增设逻辑开发团队，预示其正加速弥补在定制化Base Die与Foundry协同上的组织短板；海力士R262558招聘则印证其HBM4E/定制HBM底座高度倾向采用台积电3nm节点并集成UCIe/CXL协议栈。 【🛡️防错红线】【铁律红线】1. 三星新设逻辑开发团队的负责人及汇报线只按官方可核实口径记录，严禁无依据推定由朴镇표领导；2. SK海力士招聘启事（R262558）仅反映研发人才储备方向，严禁将其作为3nm节点最终选定、产品流片、客户认证或量产的证据。

## 标题：韩美半导体第7工厂投资期终点 (12-01~12-05) KRX披露核验与Besi混合键合研发订单隔离
- 小类：封装与测试设备
- 信息形态：定点核验与口径对齐
- 信息类型：设备订单与扩产
- 核心主体：韩美半导体, Besi
- 关联方：SK海力士, 美光
- 披露日期：2026-12-02
- 发生时间：2026-12
- 来源：KRX KIND / Besi官网
- 信源属性：一手官方
- 链接：https://kind.krx.co.kr/external/2025/06/20/000077/20250619001242/99111.htm
- 报价规格：韩美第7工厂交易所披露578.24亿韩元（媒体口径1,000亿韩元待核）
- 未来节点：2026-12-01~05: 核查KRX最新公告; 2027H1: 媒体引述第7工厂预计完工期
- 置信度：中
- 置信依据：交易所历史法定公告与媒体近期完工报道存在口径差异，正处定点核验期（评级：B级）

【💡首席洞察】后道键合设备订单是戳穿原厂HBM扩产泡沫的硬标尺：当前TC Bonder（韩美第7工厂）仍处扩产建设与交易所投资额口径核对阶段，而Hybrid Bonder（Besi 10-22披露）仍停留在未具名原厂的研发级采购，说明HBM4世代主流产线短期仍以增强型TC/MR-MUF为主、混合键合尚在研发导入期。 【✅已证实事实】韩美半导体（Hanmi Semiconductor）第7工厂原定投资期终点为2026-11-30，此前KRX交易所正式公告披露投资金额为578.24亿韩元（约合0.58千亿韩元）。 Besi于2026-10-22官方披露的订单口径为：一家未具名主流存储原厂同时采购了研发用途（R&D）的混合键合机（Hybrid Bonder）与热压键合机（TC Bonder）（原文锚点："orders from a leading memory manufacturer for both hybrid bonding and TC bonding systems for R&D applications"；原文时间：2026-10-22 CET）。 【🔵规划与指引】韩国媒体于2026-11-13报道引述韩美半导体第7工厂预计2027年上半年（2027H1）完工，并提及约1,000亿韩元总投资规模（与交易所旧披露578.24亿韩元统计范围待核，两者严禁直接相加）。 【🛡️防错红线】【铁律红线】1. 严禁把设备厂商自己的工厂完工日期当作存储原厂的新增HBM晶圆或堆栈产能；2. 交易所披露的578.24亿韩元与媒体报道的1,000亿韩元在核清口径前严禁相加；3. Besi 10-22研发级未具名订单不能用于核实11-20媒体报道的海力士具名批量跟单、台数或对应HBM SKU。

## 标题：AWS Trainium4 (带宽5×/容量2×) 与 Trainium3SR (SRAM辅助解码) 基线锁定；Google TPU 8i 存力参数隔离
- 小类：AI ASIC / 云端算力
- 信息形态：产品发布与规格核验
- 信息类型：下游需求传导
- 核心主体：AWS, Google
- 关联方：NVIDIA, RIKEN, Fujitsu
- 披露日期：2026-12-01
- 发生时间：2026-12
- 来源：AWS官网 / Google Cloud Blog
- 信源属性：一手官方
- 链接：https://www.aboutamazon.com/news/aws/aws-trainium3sr-ai-inference-chip
- 报价规格：TPU 8i: 288GB, 8601GB/s; Trainium4: 5x BW, 2x Cap (H2 2027); P7 Oregon 8-GPU: 2016GB
- 未来节点：2026-12-04~06: AWS re:Invent核查; 2026-12-27~2027-01-08: FugakuNEXT存储选型核查; 2027H2: Trainium4目标推出
- 置信度：高
- 置信依据：AWS与Google官方新闻稿及技术博客一手数据（评级：A级）

【💡首席洞察】云大厂自研AI ASIC正出现显著的『训推存力架构分叉』：旗舰训练/通用芯片（如Trainium4、TPU 8i Max）继续激进拉升HBM总带宽（2×~5×），而专用推理Decode芯片（如Trainium3SR）则引入大容量片上SRAM直接卸载KV Cache高频访存，结构性改变HBM容量与带宽配比诉求。 【✅已证实事实】AWS官方披露（2026-12-01基线）：Trainium3SR定位为采用片上SRAM辅助加速LLM推理Decode阶段的专用芯片；AWS P7实例（Capacity Blocks）中，弗吉尼亚区域72-GPU集群配置与俄勒冈区域8-GPU配置（总显存2,016GB）硬件规格不同（原文锚点："Trainium3SR leverages on-chip SRAM-assisted decode; Trainium4 targets 5x memory bandwidth and 2x capacity in H2 2027"；原文时间：2026-12-01 PST）。 Google Cloud官方博客确认：TPU 8i 单芯片搭载288GB显存、提供8,601 GB/s（约8.6 TB/s）内存带宽；TPU 8i Max总带宽在此基础上翻倍（原件未披露对应HBM具体供应商份额及CoWoS/EMIB子版本明细）。 【🔵规划与指引】AWS Trainium4 规划目标：相比前代实现5倍内存带宽（5× Bandwidth）、2倍内存容量（2× Capacity），目标于2027年下半年（H2 2027）推出；北京时间12-04至12-06将持续巡检AWS re:Invent主题演讲是否披露具体HBM4/4E堆栈层数或供应商。 市场关于Google下一代研发代号『Quillfish / Icefish』采用512GB HBM5及EMIB-T封装的传闻，目前均无Google官方原件证实。 【🛡️防错红线】【铁律红线】1. AWS P7严禁把288GB/GPU硬套入2,016GB的8-GPU实例项，且在官方未披露前严禁倒推HBM供应商或单颗绝对参数；2. Google TPU只认官方已发布的8i (288GB/8601GB/s) 与8i Max总带宽翻倍口径，严禁把512GB HBM5/EMIB-T当作Quillfish确认规格。

## 标题：WSTS秋季存储预测 (+249.5%)、TrendForce 3Q26 DRAM营收 (>1926亿美元) 与美国USTR韩国§301关税排除草案核验
- 小类：行业全局与贸易政策
- 信息形态：数据发布与政策核验
- 信息类型：市场规模与关税合规
- 核心主体：WSTS, TrendForce, 力积电, USTR
- 关联方：MOTIE, JEDEC
- 披露日期：2026-12-01
- 发生时间：2026Q3
- 来源：WSTS / TrendForce / USTR
- 信源属性：一手官方
- 链接：https://ustr.gov/sites/default/files/files/Press/Releases/2026/Korea%20FRN.pdf#page=116
- 报价规格：WSTS 2026 Memory: $803.94B (+249.5%); 3Q26 DRAM: >$192.6B (+24.5% QoQ)
- 未来节点：2027-01-05: USTR韩国301评议截止; 2027-01-25 23:00: USTR听证会
- 置信度：高
- 置信依据：WSTS官方统计公报、TrendForce一手研报与USTR官方PDF原件（评级：S级）

【💡首席洞察】全球存储产业在2026年迎来史诗级营收扩张（WSTS确认全年突破8,039亿美元，3Q26单季DRAM超1,926亿美元），但在量化建模时必须严守『销售额≠ASP/bit涨幅』、『自有DRAM增速≠含代工总增速』以及『8位HTS税号精准对位』三大财务与合规铁律。 【✅已证实事实】WSTS（世界半导体贸易统计组织）于北京时间2026-12-01 15:00正式发布秋季预测：2026年全球存储芯片（Memory）销售额预计达8,039.41亿美元（同比增长+249.5%），2027年预计达10,620.85亿美元（同比增长+32.1%）；此前8月公布的+302%仅为以Q2实绩替换后的季度中间更新（原文锚点："WSTS Autumn 2026 Forecast: Memory category expected to reach $803,941M in 2026 (+249.5%) and $1,062,085M in 2027 (+32.1%)"；原文时间：2026-12-01 07:00 UTC）。 TrendForce于2026-12-01发布3Q26全球DRAM产业调查：3Q26全球DRAM总营收突破1,926亿美元（环比增长+24.5% QoQ）；其中力积电（PSMC）自有消费级DRAM营收为2亿美元（环比暴增+74.2% QoQ），若计入DRAM代工业务后整体环比增速为+47%（两个分母口径完全不同，不可混用）。 美国USTR关于韩国§301调查的联邦公报草案（Korea FRN.pdf）拟排除原产于韩国且归类符合的两项特定8位HTS税号产品：第119页列明 8542.32.00（存储集成电路 Memory ICs），第116页列明 8523.51.00（固态非易失性存储设备 SSD）；文件中引用的OECD 236万片/月（WSPM）为8英寸等效DRAM/NAND规划及在建总口径。 【🔵规划与指引】TrendForce 11-27公开预测基准：传统DRAM合约价基准情景下将于2027H2走平、2028Q1转跌（悲观情景下2027Q4转跌）；11-30晶圆合约调查显示10月MLC/TLC/QLC晶圆持平后11月转跌（高密度SLC续涨）。 美国USTR韩国§301关税草案后续法定节点：2027-01-05公众评议截止，北京时间2027-01-25 23:00举行听证会。 【🛡️防错红线】【铁律红线】1. WSTS销售额增长包含Bit出货增长与HBM产品结构上移，严禁转作DRAM ASP/bit涨幅；2. 力积电自有DRAM (+74.2%) 与含代工 (+47%) 分母严禁共用；韩国MOTIE 11月出口金额严禁当作bit出货量；3. USTR §301排除仅限韩国原产8542.32.00与8523.51.00，不推广至整机系统或§232，且OECD 236万WSPM（8英寸等效规划/在建）严禁当作已装机或HBM产能。
