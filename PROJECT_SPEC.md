# PROJECT_SPEC: 2.10 智能商贸提单助手（Smart Trade Order Assistant）

## 1. 项目定位与目标
构建面向大宗物资与商贸供应链场景的生产级智能提单系统，内置高仿真模拟数据集与仿真 ERP 底座，开箱支持端到端全流程演示与生产化平滑演进。核心能力包括：
1. **三模态智能提单**：自然语言多轮对话提单、单据图像/PDF 解析（MinerU + LLM + VLM 三级流水线）提单、Excel 批量解析提单。
2. **双模态无缝交互**：底层商贸系统内嵌右下角悬浮窗（Floating Widget）与独立全屏提单工作台（Fullscreen Workbench），共享单一全局状态，视图双向切换时对话流与草稿零丢失。
3. **风控与履约核验**：合同主数据自动关联、物料俗称纠错与标准编码映射、合同履约四项额度实时核算、硬性超额预警与特批流转、幂等防重提交、含输入原文与文件 SHA-256 的全流程审计追溯。

---

## 2. 技术栈与目录规范（Monorepo）

### 2.1 技术选型
- **Frontend**: React 18 + TypeScript 5 + Vite + Ant Design 5 + Tailwind CSS + Zustand + Axios
- **Backend**: Python 3.11 + FastAPI + SQLAlchemy 2.0 (Async) + Alembic + Pydantic v2 + RapidFuzz + OpenPyXL + Pillow + ReportLab
- **Async & Infra**: PostgreSQL 15 + Redis 7 + Celery + MinIO (S3 兼容对象存储)
- **Document & AI Layer**:
  - MinerU HTTP API 微服务（PDF/图像版面解析、HTML/Markdown 表格还原、文本块 bbox 坐标提取）
  - OpenAI 兼容协议统一客户端（支持接入任意业务 LLM 与视觉模型 VLM）
  - 内置 `MOCK_AI_MODE=true` 仿真开关（无外网或无 GPU 时保证全流程高保真稳定运行）

### 2.2 标准目录结构
```text
smart-trade-order-assistant/
├── PROJECT_SPEC.md
├── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/                # Axios 封装与类型化接口
│   │   ├── stores/             # Zustand 全局状态 (useAuthStore, useAssistantStore)
│   │   ├── components/         # FloatingWidget, Workbench, OcrBboxViewer, OrderDrawer, QuotaCards
│   │   ├── pages/              # LoginPage, OrderCenterPage, WorkbenchPage, BatchImportPage, AdminPage
│   │   └── types/              # 全局 TypeScript 接口定义
│   ├── Dockerfile
│   └── nginx.conf
├── backend/
│   ├── alembic/                # 数据库版本迁移
│   ├── app/
│   │   ├── core/               # config, security(JWT/RBAC), database, storage(MinIO), celery_app
│   │   ├── models/             # SQLAlchemy ORM 模型
│   │   ├── schemas/            # Pydantic v2 请求与响应模型
│   │   ├── adapters/           # mineru_client, llm_client, erp_gateway(含 Mock), auth_adapter
│   │   ├── services/           # nl_extractor, ocr_pipeline, material_matcher, quota_engine, order_engine, excel_engine
│   │   ├── tasks/              # Celery 异步任务 (OCR解析、Excel解析与批量提交)
│   │   └── api/v1/             # 路由层 (auth, chat, ocr, batch, orders, drafts, admin)
│   ├── scripts/
│   │   ├── seed_demo_data.py        # 幂等初始化种子数据（支持 --reset 重置）
│   │   └── generate_demo_assets.py  # 自动生成仿真发货单图片与批量导入测试 Excel
│   ├── tests/                  # pytest 单元、集成与端到端测试
│   └── Dockerfile
├── demo_assets/                # 自动生成的演示单据图与批量测试 Excel
├── deploy/
│   ├── docker-compose.yml      # 基础生产编排
│   ├── docker-compose.gpu.yml  # MinerU GPU 模式覆盖
│   └── docker-compose.cpu.yml  # 无 GPU 演示/CPU 模式覆盖
└── docs/
    └── ACCEPTANCE_GUIDE.md
```

---

## 3. 核心业务规则与合规约束（强制执行）

### 3.1 角色与部门级权限隔离
- **三类角色**：
  - `operator`（业务经办人）：发起对话/OCR/批量提单、编辑草稿、一键提交、查询本人及本部门订单。
  - `approver`（业务审批人）：查看本部门待审/待特批订单详情与超额预警，执行审核通过、退回修改、驳回。
  - `admin`（系统管理员）：维护合同台账、物料编码词典、公允价与额度阈值、AI/MinerU 参数配置、查看全量审计日志。
- **硬性隔离**：所有草稿创建、合同关联、提单提交与订单查询接口，必须从 JWT 解析 `user_id` 与 `dept_id`，强制校验目标合同/订单归属同一 `dept_id`（`admin` 除外），越权一律返回 `403 Forbidden`。

### 3.2 自动补全与固定业务属性
- 生成或更新订单草稿时，后端必须自动写入固定属性：
  - `biz_name = "国内传统贸易"`
  - `purchase_mode = "直发"`
  - `biz_tag = "传统贸易"`
- 自动从当前登录态绑定 `creator_id`、`operator_name`、`dept_id`、`dept_name`、`created_at`，禁止前端伪造覆盖。
- 关联到有效合同后，自动补全 `counterparty`（签约单位）、`project_name`（工程项目）、`delivery_address`（送货地址）、`contact_name`、`contact_phone`。

### 3.3 MinerU + LLM + VLM 三级单据解析流水线
1. **上传留痕**：接收单据图片或 PDF，计算 `file_sha256`，存入 MinIO，创建 `parse_tasks` 记录并投递 Celery 任务。
2. **第一级（MinerU）**：调用 MinerU API 提取 Markdown、HTML 表格与各文本块归一化坐标（`page_idx`, `bbox: [x1, y1, x2, y2]`）。
3. **第二级（LLM 语义抽取 + 两级物料标准化）**：
   - 将解析文本 + 本部门合同列表摘要输入 LLM，按严格 JSON Schema 提取合同号、项目、物资行（品名、规格、数量、单位、单价、总金额）。
   - 物料匹配：先用 `rapidfuzz` 匹配 `materials.std_name` 与 `materials.aliases`；得分 < 0.85 时取 Top-10 候选交由 LLM 语义归一化，输出 `std_code`、`std_name`、`raw_material_text`、`is_corrected=true`。
4. **第三级（规则验算 + VLM 异常复核）**：
   - 算术验算：检查 `abs(quantity * tax_price - line_amount) <= 0.01`。
   - 单位与公允价校验：校验单位合法性（防 kg/吨混淆），校验单价相对 `fair_price` 的偏离度。
   - 若算术不平、关键字段缺失或置信度不足，自动将原图发送 VLM 二次复核，并在结果中标记 `vlm_fallback_used=true` 与异常告警列表。
5. **离线降级（`MOCK_AI_MODE=true`）**：若开启 Mock 或外部服务不可达，走内置确定性规则引擎与仿真坐标返回，完整支持两个标准演示场景及通用文本/单据解析。

### 3.4 履约额度核算、异常高亮与超额特批
- **四项核心统计指标**：
  - `used_order_count`（累计已下订单数）
  - `used_amount`（累计已下金额）
  - `remaining_order_count = max_order_count - used_order_count`（剩余可下订单数）
  - `remaining_amount = total_amount - used_amount`（剩余可下金额）
- **异常检测（预览区高亮 + 对话追问）**：
  - 缺失必填字段（合同号、物料标准编码、数量、含税单价、交期）→ 草稿状态置为 `pending_confirm`（待确认），返回 `missing_fields[]` 与 `field_warnings[]`。
  - 交期早于当天、单价缺失或偏离公允价超过阈值 → 返回对应字段告警，前端高亮标黄/标红。
- **超额硬性预警**：
  - 当本次订单总金额 > `remaining_amount`（或剩余可下单数 <= 0）时，标记 `is_over_quota=true` 并计算 `over_quota_amount`。
  - 前端预览区顶部弹出红色超额预警横幅。
  - 若经办人未填写 `over_quota_reason`（超额说明），禁止提交（返回 400）；填写说明（如“项目追加采购”）后允许提交，订单自动流转为 **`pending_special_approval`（待特批）**，审计表写入 `over_quota_flag=true`。

### 3.5 防重幂等与正式单据号生成
- 提交接口要求请求头携带 `Idempotency-Key`（或请求体带 `idempotency_key`），`orders.idempotency_key` 设数据库唯一约束。
- 提交动作必须在单个数据库事务内执行：
  1. `SELECT ... FOR UPDATE` 锁定草稿及对应合同行；
  2. 校验草稿未提交、部门权限、必填项完整与超额说明；
  3. 原子递增当日流水号生成单据号：销售单 `XSDD-WZGS-YYYYMMDD-NNN`，采购单 `CGDD-WZGS-YYYYMMDD-NNN`；
  4. 更新合同 `used_amount`、`used_order_count`；
  5. 推进订单状态为 `pending_approval`（普通）或 `pending_special_approval`（超额），推进草稿状态为 `submitted`；
  6. 同步写入 `outbox_events`（ERP 同步事件）与 `audit_logs`（含原始文本/文件哈希与单据号）。
- 前端点击提交后立即锁定按钮，成功后禁用提交并展示正式单号。

---

## 4. 预置模拟数据集与演示资产规范

### 4.1 预置账号（密码统一 bcrypt 加密）
- `op_east` / `Demo@2026` | 角色: `operator` | 部门: `DEPT_EAST`（华东物资经营部）
- `op_south` / `Demo@2026` | 角色: `operator` | 部门: `DEPT_SOUTH`（华南物资经营部）
- `approver_east` / `Demo@2026` | 角色: `approver` | 部门: `DEPT_EAST`（华东物资经营部）
- `admin` / `Admin@2026` | 角色: `admin` | 部门: `DEPT_HQ`（集团信息中心）

### 4.2 预置合同台账
1. `2026-WZ-089` | `sales` | 部门 `DEPT_EAST` | 中建八局第一建设有限公司 | 科技城项目 | 地址：科技城一号工地 | 总额 5,000,000 | 已用 1,800,000（剩余 3,200,000）| 单数 6/20
2. `2026-CG-042` | `purchase` | 部门 `DEPT_EAST` | 安徽海螺水泥销售公司 | 科技城项目 | 地址：科技城混凝土搅拌站 | 总额 1,000,000 | 已用 850,000（剩余 150,000）| 单数 7/10
3. `2026-WZ-105` | `sales` | 部门 `DEPT_EAST` | 中铁四局集团有限公司 | 滨江枢纽配套工程 | 地址：滨江东路施工区 | 总额 3,000,000 | 已用 1,200,000（剩余 1,800,000）| 单数 4/15
4. `2026-CG-088` | `purchase` | 部门 `DEPT_SOUTH` | 宝武集团华南贸易公司 | 湾区产业园一期 | 地址：南沙自贸区 B 区 | 总额 4,000,000 | 已用 500,000（剩余 3,500,000）| 单数 2/12

### 4.3 预置标准物料库
1. `STL-RB-400E-20` | `HRB400E 热轧带肋钢筋` | 沙钢 Φ20mm | 吨 | 公允价 3800 | aliases: `["HRB400E 螺纹钢", "20螺纹钢", "抗震螺纹钢20", "HRB400E螺纹钢"]`
2. `CEM-PO-425-BULK` | `P.O 42.5 普通硅酸盐水泥` | 海螺 散装 | 吨 | 公允价 440 | aliases: `["42.5水泥", "425水泥", "42.5 水泥", "海螺散灰", "42.5标号水泥"]`
3. `STL-PL-Q235B-12` | `Q235B 碳素结构钢板` | 宝钢 12mm | 吨 | 公允价 4150 | aliases: `["12厚普板", "Q235钢板", "12mm铁板"]`
4. `AGG-GRV-5-25` | `5-25mm 连续级配碎石` | 机制石灰岩 | 吨 | 公允价 115 | aliases: `["一二石子", "5-25碎石", "粗骨料"]`

### 4.4 自动生成演示样本（`demo_assets/`）
- `demo_delivery_note_cement.png`：使用 Pillow 生成的仿真纸质发货签收单图片（带微噪点、红章印记、表格边框），内容清晰载明：合同编号 `2026-CG-042`、采购单位科技城项目、物资 `42.5 水泥`、数量 `500 吨`、含税单价 `440 元`、总金额 `220,000 元`（22 万元）。
- `demo_batch_orders.xlsx`：包含 5 行混合数据（2 行正常有效、1 行合同号不存在、1 行单价缺失、1 行触发合同超额预警）。

---

## 5. 全局开发质量红线
1. 所有后端 API 严格使用 Pydantic v2 类型注解，统一返回结构与清晰中文错误提示。
2. 所有敏感配置（数据库密码、JWT Secret、LLM API Key、MinerU URL）通过环境变量读取，禁止硬编码。
3. 每个阶段交付必须附带可执行的自动化测试验证命令，禁止跳过测试宣称完成。
4. 界面语言为专业、清爽的简体中文商贸 ERP 风格（禁止占位符文字或英文未翻译按钮）。