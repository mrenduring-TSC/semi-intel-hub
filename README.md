# 算存一体 · 全球半导体与存储高价值情报联动监控中枢 (V3.0 Production)

- **绑定 GitHub 仓库**：`mrenduring-TSC/semi-intel-hub`
- **专属网页看板固定网址**：[https://mrenduring-tsc.github.io/semi-intel-hub/](https://mrenduring-tsc.github.io/semi-intel-hub/)
- **双批次巡检时间**：每日北京时间 **08:00 (早盘批)** 与 **17:00 (晚盘批)**
- **双擎运行架构**：**方案 A（GitHub Actions 云端定时自动巡检 + 手动熔断开关 + API Key 预留接口）** + **方案 B（网页端一键粘贴 Scheduled 任务 JSON 热刷新）**

---

## 一、 工程目录结构清单

```text
semi-intel-hub/
├── index.html                           # 生产级四视图联动网页看板（默认样式一双栏穿透主页）
├── requirements.txt                     # 云端 Python 极简依赖清单
├── .env.example                         # 本地调试 API Key 环境变量模板
├── .gitignore                           # Git 忽略规则
├── README.md                            # 部署与操作手册
├── .github/
│   └── workflows/
│       └── daily_intel_cron.yml         # 每日 08:00 & 17:00 (UTC+8) 云端自动巡检工作流
├── config/
│   ├── engine_state.json                # 方案A手动总开关 (plan_a_enabled) 与 API Key 预留配置
│   ├── system_constitution.md           # 静态采编宪法 V3.0 (5+2维度 / 四色隔离 / 15字段契约)
│   ├── plan_b_scheduled_prompt.md       # 方案B (Gemini Scheduled 定时任务) 专用双输出提示词
│   └── daily_intel_cron.yml.backup      # 工作流备份文件
├── data/
│   ├── watchlist_baselines.json         # 21个高内聚动态核查基线簇 (按日期自动唤醒 / 休眠省76% Token)
│   ├── dashboard_data.json              # 网页看板核心数据总线
│   └── latest_15fields_briefing.md      # 自动同步导出的 15 字段标准契约 Markdown 简报
└── scripts/
    └── run_daily_intel.py               # 云端巡检引擎 (含 0.1s 方案A早退锁 + 0-Token 原件完备性过滤器)
```

---

## 二、 3 分钟极简上线指南（零命令行，网页拖拽即可）

### 第 1 步：上传工程文件到 `mrenduring-TSC/semi-intel-hub`
1. 解压 `semi-intel-hub-production.zip`。
2. 打开 [https://github.com/mrenduring-TSC/semi-intel-hub](https://github.com/mrenduring-TSC/semi-intel-hub) → 点击 **Add file** → **Upload files**。
3. 将解压出来的 `index.html`、`requirements.txt`、`README.md`、`config/`、`data/`、`scripts/`、`.github/` 全部拖入上传框，点击底部绿色 **Commit changes**。
   > **💡 贴心提示（防止浏览器隐藏 `.github` 文件夹）**：
   > 如果您的操作系统默认隐藏了以 `.` 开头的 `.github` 文件夹，您可以在仓库网页点击 **Add file** → **Create new file**，在文件名输入框输入 `.github/workflows/daily_intel_cron.yml`，然后将 `config/daily_intel_cron.yml.backup` 里的内容粘贴进去并点击 **Commit changes**。

### 第 2 步：核对 GitHub 仓库的 2 个开关
1. **开启 Actions 写回权限**：`Settings` → `Actions` → `General` → 底部 `Workflow permissions` 勾选 **Read and write permissions** → `Save`。
2. **开启 GitHub Pages 网页托管**：`Settings` → `Pages` → `Branch` 选择 **main** (`/root`) → `Save`。等待约 30 秒，即可通过 [https://mrenduring-tsc.github.io/semi-intel-hub/](https://mrenduring-tsc.github.io/semi-intel-hub/) 访问您的看板。

### 第 3 步：拿到 `GEMINI_API_KEY` 后填入何处？（未填前自动运行 0-Token Dry-Run 模式）
- 打开仓库 `Settings` → `Secrets and variables` → `Actions` → 点击 **New repository secret**：
  - **Name**: `GEMINI_API_KEY`
  - **Secret**: 粘贴您的 `AIzaSy...` 密钥。
- **如何彻底手动关闭方案 A（0 Token 物理级熔断）？**
  - **方法 1（永久锁死云端配置）**：将 `config/engine_state.json` 中的 `"plan_a_enabled": true` 改为 `false`（可在网页看板点击方案 A 开关后导出 `engine_state.json`），云端脚本启动第 0.1 秒即刻早退，消耗 0 Token。
  - **方法 2（在 GitHub 网页一键暂停定时流）**：在仓库 `Actions` 页面点击左侧 `Semi-Intel-Hub Daily 08:00 & 17:00 (UTC+8) Auto-Patrol` → 点击右上角 `...` 选择 `Disable workflow`。
