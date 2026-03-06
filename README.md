# 代码作业自动批阅系统

这是一个面向教师/助教的代码作业批阅系统原型，支持上传标准答案、批量导入学生 Python 作业、基于静态规则与第三方模型生成建议得分，并在前端实时展示批阅进度与结果。

## 功能特性

- 创建作业，上传标准答案 `example.py`
- 配置作业简介、要求、评分细则、满分
- 批量上传学生 `.py` 文件
- 使用“规则校验 + 模型评审”生成结构化批语和建议得分
- WebSocket 实时展示批阅进度
- 查看结果列表、详情抽屉、风险标签与代码快照
- 支持模型配置、连通性测试、结果重置与记录删除
- 导出 CSV 结果

## 项目结构

```text
backend/
  app/
    api/
    core/
    services/
  tests/
frontend/
  src/
docker-compose.yml
```

## 一键 Docker 部署

### 1. 准备模型配置

首次部署前，请先准备后端环境变量文件：

```bash
cp backend/.env.example backend/.env
```

如果你暂时只想体验系统，可以保持默认的 `mock` 模式；如果要接入真实模型，请修改 `backend/.env` 中的以下配置：

```env
LLM_PROVIDER=openai-compatible
LLM_API_KEY=你的密钥
LLM_BASE_URL=https://你的模型网关地址/v1
LLM_API_PATH=/chat/completions
LLM_MODEL=你的模型名称
LLM_TIMEOUT_SECONDS=30
LLM_TEMPERATURE=0.2
LLM_EXTRA_HEADERS={"X-Project":"teaching-review"}
```

### 2. 构建并启动

在项目根目录执行：

```bash
docker compose up -d --build
```

启动后：

- 前端访问地址：`http://127.0.0.1:8080`
- 后端 API 由前端容器自动反向代理，无需单独暴露给浏览器

### 3. 常用运维命令

查看运行状态：

```bash
docker compose ps
```

查看日志：

```bash
docker compose logs -f
```

停止服务：

```bash
docker compose down
```

重新构建并更新：

```bash
docker compose up -d --build
```

### 4. 数据持久化说明

Docker 部署时，后端会将数据持久化到宿主机目录：

- `backend/data/app.db`：SQLite 数据库
- `backend/data/uploads/reference`：标准答案文件
- `backend/data/uploads/submissions`：学生提交文件
- `backend/data/runtime_settings.json`：页面中保存的模型配置

因此即使容器重建，已有数据仍会保留。

## 本地开发启动

## 后端启动

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

默认地址：`http://127.0.0.1:8000`

### 模型接入

开发期默认使用 `mock` 模式，不需要外部 API。

如需接入真实第三方模型，当前已支持兼容 OpenAI `Chat Completions` 协议的网关。常见做法是把 `LLM_BASE_URL` 配成供应商的 `v1` 根路径，例如：

```env
LLM_PROVIDER=openai-compatible
LLM_API_KEY=你的密钥
LLM_BASE_URL=https://你的模型网关地址/v1
LLM_API_PATH=/chat/completions
LLM_MODEL=你的模型名称
LLM_TIMEOUT_SECONDS=30
LLM_TEMPERATURE=0.2
LLM_EXTRA_HEADERS={"X-Project":"teaching-review"}
```

说明：

- `LLM_PROVIDER=mock` 时，系统不会调用外部模型
- `LLM_PROVIDER=openai-compatible` 时，后端会在启动批阅前检查 `API Key / Base URL / Model` 是否已配置
- 前端页面会显示当前模型接入状态；若配置不完整，点击“启动批阅”会直接提示缺失项
- 如供应商需要额外请求头，可通过 `LLM_EXTRA_HEADERS` 传入 JSON 对象
- 若模型响应较慢，建议把 `LLM_TIMEOUT_SECONDS` 调整到 `60~120`

## 前端启动

```bash
cd frontend
npm install
npm run dev
```

默认地址：`http://127.0.0.1:5173`

如需修改后端地址，可在启动前设置：

```bash
VITE_API_BASE=http://127.0.0.1:8000 npm run dev
```

说明：

- 本地开发时，如未显式设置 `VITE_API_BASE`，前端默认连接 `http://127.0.0.1:8000`
- Docker 部署时，前端会自动使用同源地址访问 `/api` 和 `/ws`

## Docker 文件说明

- `backend/Dockerfile`：后端镜像构建文件
- `frontend/Dockerfile`：前端多阶段构建文件
- `frontend/nginx.conf`：静态资源服务与 `/api`、`/ws` 反向代理配置
- `docker-compose.yml`：前后端一键编排启动文件

## 当前实现边界

- 仅支持教师/助教后台
- 仅支持 Python 单文件作业
- 当前为静态审阅，不执行学生代码
- 默认 SQLite 持久化，便于本地快速启动
- 已预留第三方模型适配层，后续可替换为正式评分模型

## 开发建议

- 若后续要进入生产，优先替换为 PostgreSQL + Redis + Celery
- 若要提升评分稳定性，建议引入固定 JSON Schema、评分模板版本化与模型响应审计
- 若要提升准确性，建议增加沙箱执行、单元测试和抄袭检测
- 若要进入正式生产环境，建议在 Docker 基础上补齐 HTTPS、对象存储、日志采集和监控告警

## 示例文件

仓库内已附带演示样例，可直接用于本地联调：

- `examples/example.py`：标准答案
- `examples/2026001_张三.py`：较完整的学生作业
- `examples/2026002_李四.py`：存在明显缺陷的学生作业
