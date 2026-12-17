<!--
SPDX-License-Identifier: Apache-2.0
-->

# 自定义改动台账

每次合并上游、或调整本地适配时追加一条。目的是下次遇到冲突时能快速判断"这段为什么存在、能不能删"。

## 2026-11-09 — 切换到阿里云百炼 Qwen3.8-Flash

- 上游基线：`c447003f`（tag `upstream-base/2026-11-09`）。
- 动机：NVIDIA `integrate.api.nvidia.com` 在国内访问出现间歇性 DNS / TLS 中断，
  导致语义编译表级静默失败；百炼同时提供 `json_schema` 严格结构化输出、
  2048 维 embedding 与 rerank，可把四个 triplet 全部国产化。
- 代码改动（3 个文件，均为"按端点分支、不改上游默认值"）：
  - `llm_invoke.py::_build_client()` — DashScope 走 `ChatOpenAI`；不传 `max_tokens`。
  - `embedding.py` — `EmbedParams.dimensions` + `__post_init__` 自动置 2048；
    `extra_body` 按端点用 `text_type` 或 NVIDIA 三件套。
  - `rerank.py` — `_ranking_url()` / `_scores()` 识别 `/reranks`。
- 配置改动：`.env` 12 个字段（不入库），样例见 `env.qwen-dashscope.example`。
- 数据改动：`POST /semantic/reset` + 重启 ingestion-service，重建两层向量库
  （`vdb.data_objects_layer` 890 行、`vdb.semantic_layer` 736 行，全部 2048 维）。
- 验证结果：72/72 表编译成功、0 表级异常、0 次 NVIDIA 端点调用；
  语义检索 Top5 余弦相似度 0.54–0.67 且语义相关；rerank 真实调用返回有限分数。
- 已知取舍：百炼 `qwen3-rerank` 仅在 `bridge_tables.py` 路径被调用，
  本轮无合适桥表，故只用真实 `rerank_hits()` 调用验证；SqlAttribute 为 0 属正常
  （无查询历史可归纳）。

## 2026-11-16 — 同步上游 main（无冲突）

- 上游基线：`c447003f` -> `62337897`（14 个提交，tag `upstream-base/2026-11-16`）。
- 流程：`git checkout main && git merge --ff-only upstream/main && git push origin main`，
  再 `git checkout custom/qwen-dashscope && git merge main`，合并提交 `fa7b085f`。
- 冲突：无。热点文件 `llm_invoke.py` / `embedding.py` / `rerank.py` 均未被上游这批提交触及；
  `customization/` 目录上游不存在同名路径。
- 上游本次主要带来：Postgres（`pg_constraint` 读取、跨 schema 外键、复合键）与 SQLite
  （隐式/大小写外键、生成列）外键解析修复；语义层增强（term families、95% 唯一性阈值、
  按数据值确认语义外键、未匹配外键列补 ColumnAttribute、自引用语义外键）；非拉丁字符
  Term 命名与 CSV 导出文件名的国际化修复；sqlglot 提取器保留无列引用源表；
  README 架构图改 Mermaid 并新增 `CODE_OF_CONDUCT.md`。
- 验证：`uv run ruff check auto_ontology/` 全部通过；
  `auto_ontology/utils/tests/test_{llm_invoke,embedding,embedding_rows,rerank,model_config}.py`
  合并前后结果一致（98 项中同样 3 项失败：`test_a_short_response_is_an_error_not_a_partial_batch`、
  `test_a_duplicated_index_is_an_error`、`test_blank_texts_are_not_sent`），
  确认是本地 `.env` 批量/并发配置下的既有问题，与本次合并无关，未修复，留给后续单独排查。

## 后续同步时的检查项

- 上游若原生支持 OpenAI 兼容端点 → 删掉 `llm_invoke.py` 的 DashScope 分支。
- 上游若改动 `halfvec` 维度 → 同步 `_DASHSCOPE_DIMENSIONS` 并重建向量库。
- 上游若改动 `semantic/models.py` 的 schema → 重跑严格结构化输出验证。

## 2026-11-28 — 同步上游 main 到 086b25ec（无文本冲突）

- 上游基线：`62337897` -> `086b25ec`（174 个提交，`upstream/main`）。
- 流程：`./customization/sync-upstream.sh --merge`；合并提交 `76b3e3e4`。未推送。
- 冲突：无文本冲突。`llm_invoke.py` 自动合并，两侧改动位于不同 hunk：我们的
  DashScope 判定在 `_build_client()`，上游新增 `invoke_with_retry()` 并调整注释。
  上游新增 4 个 Alembic 迁移（conversation 相关，`e7a3d5c19f42` 为 head），需要执行 `alembic upgrade head`。
- 修复：fork 的 `239fec53` 把 `EmbedParams` 的 NVIDIA 默认值由上游的 32/32 改成 1/2，
  导致 `utils/tests/test_embedding.py` 三个用例失败，并改变了 NVIDIA 端点行为。
  现恢复为 32/32；DashScope 仍在 `__post_init__` 中自动提升为 batch 10 / 并发 8。
  这也符合本文件"按端点分支、不改上游默认值"的原则。
- 修复：`customization/CHANGELOG.md`、`README.md` 补 SPDX 头，使 `dev_tools` 许可证检查通过。
- 验证（本地，已完成）：
  - `.env` 加载后四个 triplet 仍指向百炼；`embed` 维度 2048、batch 10、并发 8。
  - 真实调用：`embed_texts` 返回 2048 维有限值；`rerank_hits` 返回有限分数；
    `invoke_with_structured_output` 解析正确。
  - `uv sync --locked --extra kumo` 后 `auto_ontology/retrieval/kumo` 210 通过。
  - `ruff check` 通过，`ruff format --check` 通过。
- 数据库验证（Docker Postgres 17 + pgvector）：
  - 备份：`../.auto-ontology-backup/auto_ontology-pre-merge-20261128-193323.dump`（pg_dump -Fc）。
  - 在 `auto_ontology` 上执行 `alembic upgrade head`：`99d4d343dd0b` -> `e7a3d5c19f42`（4 个新迁移）。
  - 在一次性库 `auto_ontology_test` 上从零迁移到 head，并运行全量后端测试：3470 通过，152 跳过。
    测试库不再使用，可用 `DROP DATABASE auto_ontology_test` 删除。
  - 本地后端连接 `auto_ontology_test` 启动，`/api/terms` 返回 200。
- 未验证：
  - 语义增量编译（README 第 5 节第 5 项）未运行。
  - 前端 `prettier` / `lint` / `build` 未运行（本机未安装 Node/pnpm）。
  - Docker 中运行的 `auto-ontology` 等容器仍是旧镜像，未用新代码重建。

## 2026-12-05 — 接入本机 HiveServer2 数据源

- 上游基线：当前 `custom/qwen-dashscope` @ `8bb4c31d`（11-28 合并后）。
- 动机：本机有 Hadoop + Hive 4.2.0（`HIVE_HOME=/usr/local/hive-4.2.0`，HS2 `*:10000`
  认证 NONE、metastore `*:9083`、元数据存 MySQL），需要让后管 Data 目录能看到它。
- 为什么不直接用 Kyuubi 连接器：它面向 Spark/Iceberg 三级命名空间
  `catalog.schema.table`，实测本机 Hive 拒绝 `SHOW DATABASES IN x` 与三段式标识符；
  `DESCRIBE TABLE db.t` 也报 ParseException（Hive 语法是 `DESCRIBE db.t`）。
  Trino 路线本机未部署 8080，舍去。
- 代码改动（新增 1 个文件、改 1 个文件）：
  - 新增 `auto_ontology/connectors/hive.py`：继承 `KyuubiDatabase` 复用其
    Thrift / SASL PLAIN 传输、会话保活与异步轮询，只覆盖命名空间与 introspection：
    `SHOW DATABASES`、`SHOW TABLES IN \`schema\``、`DESCRIBE \`schema\`.\`table\``、
    两级 `qualify()`、dialect `hive`、从 URL query `schemas=` 读取入库范围。
    连接串 `hive://USER:PWD@HOST:10000/CONNECTION_NAME?schemas=db1;db2`
    （多库用 `;` 或 `%2C`；逗号是 `CONNECTION_STRINGS` 的连接分隔符）。
  - `registry.py` 注册 `"hive": HiveDatabase`。
- 配置改动：`.env` 的 `CONNECTION_STRINGS` 追加第三条
  `hive://hive:hive@host.docker.internal:10000/hive_local?schemas=test_db`。
  容器内需用 `host.docker.internal`（实测解析 192.168.65.254 且 10000 可连）。
  HS2 认证为 NONE，但 SASL PLAIN 要求非空用户名/密码，故用占位值 `hive:hive`。
- 备份：改前回滚点 `../.auto-ontology-backup/.env.before-hive.20261205`，
  改后快照 `.env.bak.20261205`（权限均 600）。
- 镜像：按手册 `BUILDX_CONFIG=../.buildx-state docker compose build auto-ontology`，
  再 `up -d --force-recreate --no-deps --wait auto-ontology ingestion-service`。
  重启触发 data_scheduler 启动轮与语义编译，本轮已成功结束。
- 验证：一次性容器 `get_tables()` 2 行、`get_columns()` 8 行、`ping()` 通过；
  启动轮日志 `Data ingestion finished successfully for database hive_local —
  2 table(s), 8 column(s), 10 embedding row(s)`；catalog 中 `hive_local` /
  `test_db` / 2 表 / 8 列齐全；后端 `GET /api/datasources/dbs` 返回 200 且含
  `hive_local`（前端同路径转发，页面需登录）。
- 范围取舍（已被下节变更）：初次接入默认只接 `test_db`（2 表）以避免全量编译的
  模型调用成本；本机共 12 库约 3092 张表（cdm 1006、rrs 809、dwd 737、
  dws 352、dim 186）。
- 已知取舍：`get_pks()` / `get_fks()` 返回空（Hive 无约束元数据）；
  视图定义用 `SHOW CREATE TABLE` 多行拼接；未加前端 HIVE 连接类型（env 模式下
  Settings/Connections 不可编辑，无需改前端，也就不用重建 frontend 镜像）。
- 提交状态：见下节，代码已于同日 commit。

## 2026-12-05（追加）— 放开全部 Hive 库并提交定制代码

- 需求：后管 Data 目录需展示本机 Hive 的全部数据库，且定制代码要落入 git。
- 配置改动（`.env`，仍不入库）：第三条连接串由
  `hive://hive:hive@host.docker.internal:10000/hive_local?schemas=test_db`
  改为去掉 `?schemas=`。连接器 `_translate()` 在 query 为空时把 schema 过滤置为
  `None`，父类 `KyuubiDatabase._ingested_schemas()` 随即采用子类覆盖的
  `get_schemas()`（`SHOW DATABASES`）返回的全部库——以后 Hive 新增库自动纳入，
  不必再改配置。一次性容器实测 `_schema_filter=None`、发现 12 个库：
  aml2 / ccs_bdp_analyse / cdm / cpp / default / dim / dwd / dws / odb /
  odb_dfc / rrs / test_db。
- 生效方式：只改 env 无需重建镜像，按手册
  `up -d --force-recreate --no-deps --wait auto-ontology ingestion-service`
  （`restart` 不刷新 env）。容器内复核：3 条连接、hive query 为空、`hive` scheme
  已注册；两个服务 healthy。
- 配置模板入库：`.env.example` 追加 `hive://` 示例注释（占位账号、无真实凭据），
  说明 URL path 是 Data 树显示名、`;` 分隔多库、容器内用 `host.docker.internal`。
- 备份：改前回滚点 `../.auto-ontology-backup/.env.before-all-schemas.20261205`
  （权限 600）。回滚即覆盖回 `.env` 再重建两个容器。
- 成本提醒：12 库约 3092 张表，启动轮会逐表 `DESCRIBE` 并生成 embedding；且
  `frontend.configurations.semantic_compilation_enabled=true`，ingest 结束后
  SemanticScheduler 会自动编译所有尚无 Term 的表（百炼调用 + 数仓探测查询）。
  量级远大于此前 74 表基线。若需止损：在设置里关掉该开关，之后用
  `POST /semantic/compile` 按需触发；关掉不影响 catalog 与 Data 目录展示。
- 提交：`custom/qwen-dashscope` 上提交 4 个文件（新增 `hive.py`、改
  `registry.py`、改 `.env.example`、改本台账）；`.env` 被 `.gitignore` 忽略，
  凭据不入库。

## 2026-12-17 v2 分支核查补漏
- 首次迁移到 `custom/qwen-dashscope-v2` 时，误判 `llm_invoke.py` / `rerank.py` 为"纯配置即可"，漏移植。实际二者都是代码路径：
  - llm_invoke：qwen3.8-flash 无厂商前缀必须按 base_url 走 ChatOpenAI，且百炼 json_schema 拒 max_tokens、需显式 temperature + enable_thinking=false。
  - rerank：百炼 v1 路径为 /reranks（复数），上游只认 /rerank。
- 已补移植（commit 0ccbb3fe），并按本文档第 5 节验证清单实测：四个 triplet 指向百炼、dimensions=2048、LLM 客户端为 ChatOpenAI 且结构化输出成功、embed 2048 维、rerank 正常返回分数。
- 教训：同步后**必须逐文件对照旧分支 diff**，并跑验证清单，不能凭"配置能覆盖"的推断省略代码移植。
