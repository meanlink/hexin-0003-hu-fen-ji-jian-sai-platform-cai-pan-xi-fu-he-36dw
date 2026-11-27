# 弧分 · 击剑赛台裁判席复核

经纬市击剑协会的值班团队共 9 人，组织青少年重剑赛。此前在观测表登记原判，用聊天工具转发分歧，用共享表给裁判席排班。原判变动难追溯，分歧复判会被聊天记录淹没，同一席位的计时表现也容易受到场次整体偏差干扰。弧分把赛台比分和原判输入连到席位回避检查、争议复判和计分簿封存。赛务台和复判席共同消费封存记录。

## 场边半天

1. 09:10　值班员登记 `U17-A07`，设为 01 号台，原始场边比分 12∶11。
2. 09:25　周榕 R01 和姜鹭 R02 的第 2 剑出现「右方」与「无效」两种记录。
3. 09:32　在原判并排页发起独立复核。进入待分派后，该剑原判冻结。
4. 09:34　主裁由回避检查挡回 R01，改分派韩霄 R03。
5. 10:20　值班员根据现场回放记入「右方」及复判依据。
6. 10:24　赛务主裁封存该场，复判结论与原判并存，原始场边比分留档。
7. 11:05　值班员在校准页重新拟合 36 条成对基准判读并对比各席位的毫秒偏移。

| 角色 | 页面和权限 | 演示账号 |
|---|---|---|
| viewer | 只读四页 | viewer@demo.test |
| operator | 登记对阵、判读、送审、复判、重新拟合 | operator@demo.test |
| admin | 值班员权限，另可分派和封存计分簿 | admin@demo.test |

三账号密码均为 `Demo2026!`。账号角色表示赛务操作权限，裁判席是独立登记的业务对象。

## 复判批量分派

复判交接页的「批量分派」面向主裁（admin）。请求只处理待分派（`queued`）的复核单，并在单事务内完成：

1. 取最新校准快照，用各原判席的偏移把观测毫秒修正为 `measured_ms − effect_ms`；任一原判席缺少偏移估计，该剑留给人工。
2. 同场参与原判的席位整场回避；已有未结复核单（待分派/待复判）的席位视为占席，不可再派。
3. 在可行席位上做最大权最大基数二分图匹配（O(N³) 匈牙利算法）：先让成功分派的剑数最多，再让各剑校正后最早与最晚读数之差（极差）之和最大。
4. 空席不足或无兼容席位的剑保留待分派，随响应列入 `skipped`，由人工处理。

`POST /api/reviews/batch` 接受 `Idempotency-Key` 请求头（或请求体同名字段，8–64 位字母数字、`_`、`-`）。同一幂等键的断网重试直接返回首次分派结果，不新增占席；前端把幂等键挂在批量表单上，失败后再次提交沿用该键，成功重渲染后才换发。手动单剑分派与批量分派按「对阵行 → 复核单行」的固定顺序加锁，并发时批量请求在事务内按落单时刻的空席重新规划。

## 启动

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

网页使用 <http://127.0.0.1:18342>，FastAPI OpenAPI 使用 <http://127.0.0.1:19342/docs>。数据库转发在本机 17842。 `FRONTEND_PORT`、`BACKEND_PORT` 和 `DB_PORT` 控制宿主端口，`DB_PASSWORD`、`JWT_SECRET`、`DEMO_PASSWORD` 控制连接和演示凭证，`SEED_DEMO` 控制自动 seed。将域逻辑改动通过 `docker compose up -d --build backend worker` 装入开发环境，静态改动通过 `docker compose up -d --build frontend` 验证。用 `docker compose down` 停止，卷中记录会保留。

| 层 | 选择 |
|---|---|
| 前端 | Nginx、HTML、CSS、原生 ES modules |
| API | Python 3.11、FastAPI、JWT |
| 计算 | Python Cholesky 岭回归，独立 worker |
| 存储 | PostgreSQL 16、Redis 7 |

`backend/migrations/10_piste.sql` 定义对阵、席位、原判、复判单和拟合快照。 `backend/fencing/` 按记分、原判、复判和校准拆分。 `backend/domain.py` 注册接口。 `frontend/pages/` 有四个操作界面，`frontend/piste-net.js` 和 `frontend/piste-state.js` 负责请求和对阵切换。角色 / 队列枚举分别位于 `backend/infra/roles.py`、`frontend/session.js`、`frontend/http.js`。判读、复判状态和封存状态见 `backend/fencing/enums.py`、迁移 SQL 和 `frontend/piste-enums.js`。

## 校准方法

同一场同一剑至少两席有基准观测时才入样。目标为观测毫秒减基准毫秒。场次和席位哑变量一起进入含截距的岭回归。席位惩罚为 2，场次惩罚为 4，截距不惩罚。输出正负偏移、训练集 RMSE、样本数和按排序样本 SHA-256 计算的数据指纹。至少两场、两席且六条入样才可计算。演示环境按赛事编码顺序最多取 1,200 条有基准的原判。

MIT License.
