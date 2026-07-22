# 胜算｜每日二串一

根据 `prd.md` 实现的 Next.js + FastAPI MVP，包含今日推荐、比赛分析、历史战绩、红黑日历、统计中心、SQLite、定时任务与 DeepSeek AI 分析。

## 启动

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r backend\requirements.txt
.\.venv\Scripts\python -m uvicorn main:app --app-dir backend --reload
```

另开终端：

```powershell
npm install
npm run dev
```

访问 `http://localhost:3000`，API 文档位于 `http://127.0.0.1:8000/docs`。

## Docker 部署

确认根目录 `.env` 中已配置有效的 `DEEPSEEK_API_KEY`，然后执行：

```powershell
docker compose up -d --build
```

访问 `http://服务器IP:3000`。查看状态和日志：

```powershell
docker compose ps
docker compose logs -f
```

停止服务：

```powershell
docker compose down
```

SQLite 数据保存在命名卷 `football-data` 中，执行普通 `docker compose down` 不会删除数据。依赖安装使用国内镜像：前端为 npmmirror，后端为清华 PyPI。

## 自动任务

- 每天 08:00、09:00、10:00、12:00、15:00、17:00、18:00 更新赛事、赔率及推荐。
- 每 30 分钟同步竞彩网官方赛果，写入全场比分并自动判定二串一命中或未中。
- 每次结算后自动重算命中率、累计收益、ROI、最长及当前连红连黑；红黑日历直接读取结算状态。
- 网络或任务异常自动重试 3 次（3 秒、6 秒退避），每次尝试写入 `task_logs`。
- 任务日志接口：`GET /api/tasks/logs`；手动结算接口：`POST /api/admin/settle`。

## 数据说明

赛事与胜平负赔率直接读取竞彩网当前官方 Web API。系统不使用模拟数据：官方接口失败、当日在售赛事少于两场或没有总赔率达到 2.00 的组合时，首页明确显示“今日休息”。AI 密钥仅保存在被 Git 忽略的 `.env` 中。
