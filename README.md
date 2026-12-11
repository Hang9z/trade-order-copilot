# 2.10 智能商贸提单助手（Smart Trade Order Assistant）

面向大宗物资与商贸供应链场景的生产级智能提单系统，内置高仿真模拟数据集与仿真 ERP 底座，支持 **自然语言多轮对话提单**、**MinerU + LLM + VLM 三级单据 OCR 解析提单** 与 **Excel 批量解析提单**，并提供底层商贸系统右下角悬浮窗与全屏提单工作台双模态无缝切换。

---

## 设计方案与交付文档

| 文档 | 说明 |
| :--- | :--- |
| [系统开发与架构设计方案（PROJECT_SPEC.md）](./PROJECT_SPEC.md) | 系统总体架构、数据库建模、核心风控与提单引擎规格、前后端交互及 2.10.10 验收标准 |
| [5 分钟现场评审演示剧本（ACCEPTANCE_GUIDE.md）](./docs/ACCEPTANCE_GUIDE.md) | 面向业务评审的逐句演示对话文本、演示附件路径、界面核对点与数据重置指南 |

---

## 系统效果截图

### 1. 系统登录与演示账号一键切换
![系统登录与演示账号一键切换](docs/screenshots/01-login.png)

### 2. 商贸订单中心与右下角智能提单悬浮窗
![商贸订单中心与右下角智能提单悬浮窗](docs/screenshots/02-order-center-floating.png)

### 3. 全屏工作台 — 自然语言多轮对话提单（钢材场景）
![全屏工作台自然语言提单](docs/screenshots/03-workbench-nl-steel.png)

### 4. 全屏工作台 — 单据 OCR 解析、原图 BBox 定位高亮与超额预警（水泥场景）
![全屏工作台OCR与超额预警](docs/screenshots/04-workbench-ocr-over-quota.png)

### 5. Excel 批量导入数据中心 — 异常行红标校验
![Excel批量导入异常标红](docs/screenshots/05-batch-import-errors.png)

### 6. Excel 批量导入数据中心 — 行内修复与并发批量提单成功
![Excel批量导入修复并提单成功](docs/screenshots/06-batch-import-submitted.png)

### 7. 审批人视图 — 超额特批详情抽屉与履约额度快照
![审批人详情抽屉与额度快照](docs/screenshots/07-order-drawer-approver.png)

### 8. 系统管理员中心 — 合同台账、物料别名库、风控与 AI 参数治理
![系统管理员治理中心](docs/screenshots/08-admin-console.png)

---

## 系统架构概览

```mermaid
flowchart LR
    U["前端门户 (React 18 + AntD 5 + Zustand)"] -->|"REST / SSE"| N["Nginx 反向代理"]
    N --> API["FastAPI 后端服务"]
    API --> AUTH["JWT / RBAC / 部门隔离"]
    API --> ENG["核心引擎 (NL抽取 / 物料纠错 / 额度核算 / 幂等防重)"]
    API -->|"异步任务"| CELERY["Celery Worker"]
    API --> PG[("PostgreSQL 15")]
    API --> REDIS[("Redis 7")]
    API --> MINIO[("MinIO 对象存储")]
    CELERY --> MINERU["MinerU + LLM + VLM 流水线"]
    CELERY --> PG
    CELERY --> MINIO
```

---

## 一键部署与启动

### 1. 环境准备
复制根目录配置模板为 `.env`：

```bash
cp .env.example .env
```

### 2. CPU 快速演示模式（无 GPU 推荐，2 分钟内拉起全栈）
默认启用 `MOCK_AI_MODE=true` 确定性仿真引擎，无需 GPU 或外网大模型即可完整演示全部功能，后端启动时自动执行数据库迁移、种子数据初始化与演示素材生成：

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.cpu.yml up -d --build
```

访问入口：
- 前端门户：`http://localhost:8080`
- 后端健康探针：`http://localhost:8080/health`
- 后端 Swagger 文档：`http://127.0.0.1:8000/docs`

### 3. GPU 生产模式（挂载 NVIDIA GPU 运行独立 MinerU 容器）

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml up -d --build
```

`docker-compose.gpu.yml` 会自动拉起 `mineru-api` GPU 容器并向 `backend` 与 `celery-worker` 注入 `MINERU_API_URL=http://mineru-api:8888/api/v4` 及 `MOCK_AI_MODE=false`。

---

## 切换真实大模型与 MinerU 服务指南

修改根目录 `.env`（或在系统管理员后台“风控与大模型参数配置”标签页直接在线配置）：

```env
MOCK_AI_MODE=false
MINERU_API_URL=https://mineru.net/api/v4
MINERU_API_KEY=<你的 MinerU API Key>

LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=<你的 DeepSeek 或 OpenAI 兼容 API Key>
LLM_MODEL=deepseek-chat

VLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
VLM_API_KEY=<你的多模态视觉模型 VLM Key>
VLM_MODEL=qwen-vl-max
```

---

## 预置测试账号

| 账号 | 密码 | 角色 | 归属部门 | 权限说明 |
| :--- | :--- | :--- | :--- | :--- |
| `op_east` | `Demo@2026` | `operator` | `DEPT_EAST`（华东物资经营部） | 发起华东部门对话/OCR/批量提单，访问华南数据返回 `403` |
| `op_south` | `Demo@2026` | `operator` | `DEPT_SOUTH`（华南物资经营部） | 仅可操作 `2026-CG-088` 等华南业务单据 |
| `approver_east` | `Demo@2026` | `approver` | `DEPT_EAST`（华东物资经营部） | 审批华东部门待审批与超额待特批订单 |
| `admin` | `Admin@2026` | `admin` | `DEPT_HQ`（集团信息中心） | 全局合同/物料别名/AI参数/审计日志/演示重置治理 |

---

## 自动化测试与终验命令

```bash
cd backend

# 1. 全量后端单元与集成测试（M1 底座 + M2 业务引擎 + M4 后台治理）
pytest -v tests/test_m1_foundation.py tests/test_m2_engines.py tests/test_m4_admin_and_batch.py

# 2. 对齐 2.10.10 全部 9 项标准的端到端自动化验收
E2E_BASE_URL=http://127.0.0.1:8080 pytest -v tests/e2e/test_acceptance_2_10_10.py
```
