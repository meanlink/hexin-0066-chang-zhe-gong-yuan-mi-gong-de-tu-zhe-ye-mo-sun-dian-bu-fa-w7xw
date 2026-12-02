# 场折 · 公园迷宫地图折页磨损点补发

竹园入口的问讯志愿者登记借回的折页地图。一张路图可能同一处折缝有两个磨点，也可能另一个缝有独立磨损。日常照片记录容易把多个磨点当多张退件，北门的长版和短版也偶尔混在一包。本服务按站点与版次聚类磨痕，再按原物去重、扣除本站库存并组织装袋。演示园路、版次和读数都是合成数据。

| 模块 | 任务 |
|---|---|
| 档案库存 | 每站按地图版次固定在手份数和有效折缝长度。 |
| 折痕巡采 | 每次限定单一版次、站点、折缝。工位报物理沿折线位置、横向误差和拉伸。 |
| 磨损聚类 | 使用 OPTICS 可达距离分析，保存测点归属和噪声。 |
| 补发装袋 | 同站同版合单，原物按编号去重并扣库存。主管核实版号和实发份数。 |

```sh
cp .env.example .env
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

网关 `http://127.0.0.1:18495`，API `19495`，PostgreSQL `17995`，`GET /openapi.json`。三种开发账号通过 `POST /auth/login` 获取 JWT。viewer、operator、admin 密码依次为 `viewer-hexin-demo`、`operator-hexin-demo`、`admin-hexin-demo`。viewer 查库存和记录，operator 送磨痕、建补页票，admin 校对装袋和审计。

1. 08:40 北门查短版 `MAZE-S22` 有 12 份。
2. 08:50 根据 `kiosk-crease2-1129.csv` 登记 21–23、72–74 mm 两群和 130 mm 孤点。
3. 09:12 聚类报告两群、一个噪声。第一群和第二群都含 `COPY-02`。
4. 09:20 北门长版与东门长版的磨片不能跨站合单；不同版次亦不可混。
5. 09:30 短版按三件原物保留三份，余量 9。
6. 10:15 主管核对短版标识与三页实体，登记发放。

折线方向、横偏和伸长分别以 10 mm、2 mm、2 百分点为单位转为三维特征。scikit-learn OPTICS 以 `min_samples=3`、最大可达半径 1.1 排序，在 `eps=0.58` 密度截面提取，保存有限 reachability 和独立噪声。给定固定样本次序可重算。跨站或跨版补发由库存与折页真实身份拦截。

HTTP 路由包含 `GET /desks`、`POST /desks/{id}/surveys`、`GET /fold-surveys/{id}`、`POST /desks/{id}/replacement-tickets`、`GET /replacement-tickets/{id}` 和 `POST /replacement-tickets/{id}/dispatch`。角色见 `core/access.py`、`migrations/001_core.sql` 和路由，结果状态见 `migrations/020_wear_surveys.sql` 至 `040_replacement_issues.sql`、`domain/surveys.py`、`domain/supplement.py`。五服务为 Nginx、FastAPI、Python worker、PostgreSQL、Redis。配置项见 `.env.example`，机外部署更改凭据。用 `docker compose down -v --remove-orphans` 重置演示数据。MIT License。
