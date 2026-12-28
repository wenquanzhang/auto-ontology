<!--
SPDX-License-Identifier: Apache-2.0
-->

# 自定义改动台账

每次合并上游、或调整本地适配时追加一条。目的是下次遇到冲突时能快速判断"这段为什么存在、能不能删"。

> **分支状态（2026-12-28）**：`custom/qwen-dashscope-v2` 为**唯一活跃分支**；`custom/qwen-dashscope`（v1）**已废弃**（只读保留、不再接受提交，远端 tip `d61b4f28`）。详见文末 2026-12-28 条目。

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

## 2026-12-28 — S2-01 界面中英文切换（i18n）+ S2-02 语义层中文化

- 分支/提交：`custom/qwen-dashscope-v2`（在 `04e0f9a2` 之后的新提交），push 到
  `origin`（`wenquanzhang/auto-ontology`）同名分支；本台账随该提交一起入库。
- 需求：① 界面支持中英文切换（S2-01，2026-12-26 交付）；② 语义层（Term / 列属性 /
  描述等）按中文生成、并支持后管切换“语义生成语言”（S2-02，依据
  `协作/reports/S2-02-语义层中文化-详细设计方案-v5.md`）。
- 主要修改点：
  - **语言层**：新增 `auto_ontology/semantic/output_language.py` ——
    `output_language()` 读 `frontend.configurations['semantic_output_language']` >
    env `SEMANTIC_OUTPUT_LANGUAGE` > 默认 `en`（`zh`/`zh-cn` 归一 `zh-CN`）；
    `with_output_language()` 在 zh-CN 时为 11 个语义/辅助 prompt 追加中文输出契约
    （term / term description / attribute descriptions / fk suggester / extension
    tables / sql attribute extractor & suggester / semantic_fk ×4 / bridge tables /
    sql attributes description_suggester）。中文兜底模板、`_normalize_label` 对含 CJK
    的合格标签原样保留（不再 `to_term_name`）、`_fit_description_suggestion` 句末补
    `。！？`；description_suggester 保持独立预算（≤3 句 / ≤500 字符）。
  - **unmatched FK 补挂路径**：`semantic/unmatched_fks.py` 在 zh 模式下调用新增的
    `term_extractor.suggest_column_labels`（`column_label` 任务）生成中文列名，
    避免回落到 `_column_to_attr_name` 的英文驼峰（实测修复 372 个英文属性名）。
  - **后管配置**：新增 `GET/PUT /api/configurations/semantic-output-language`
    （含同目录 `openapi.ts`）；`Settings → Management` 加 “Semantic generation
    language” 下拉（`SemanticLanguageCard` / `frontend/lib/semanticLanguage.ts`）。
  - **Hive 连接类型**：`connectors/connection_string_factory.py` 增加 `hive://`
    分支（默认端口 10000）；前端 `ConnectionType.HIVE` 枚举/字段/类型补齐。
    本机连接改为 DB 连接配置（`catalog_database.connection`），连接级
    `table_allow_regex` 承载 100 表白名单，`CONNECTION_STRINGS` 置空。
  - **检索 / 问答**：`dal/search.py` 中文切词（`_WORD_RE` 增 CJK 段、同义词边界与
    SQL 正则同步）；Chat 回答语言跟随提问（`text_to_sql/models.py`、
    `react/prompts.py`）；SQL 仍要求使用真实物理表列名。
  - **i18n（S2-01）**：自建 `frontend/lib/i18n`（en/zh 字典 + LocaleProvider、
    `User.language` + `ao-locale` cookie、Settings→Appearance→Language 页 +
    UserMenu 语言菜单），全量界面文案抽取与中文翻译。T-001/T-004 文案：
    `zh.ts` 的 `Data`→数据目录 等 6 值；`Entities`→承载表。
  - **测试与生成物**：新增 `semantic/tests/test_output_language*.py`、
    `test_term_normalize.py`、`test_language_fallbacks.py`、`test_search_cjk.py`、
    `server/sql_attributes/tests/`，增补 `test_unmatched_fks.py` /
    `test_connection_string_factory.py`；`ingestion_service/tests/test_completion_logs.py`
    增 `record_run_start` / `record_run_finish` stub（防单测写真实编译历史）；
    重新生成 `docs/openapi/auto-ontology-api.json` 与
    `mcp/auto_ontology_mcp/auto-ontology-api.json`。
- 数据变更（本机库 `auto_ontology`）：清 3 库（wideworldimporters / open_admin /
  hive_local）后，经 2 条 DB 连接重载 121 表 / 2,508 列（hive_local 100 表 2,279 列
  + open_admin 21 表 229 列），中文重编译后 121 Term / 2,506 ColumnAttribute 全部中文，
  eligible 列中文覆盖 100%；semantic_fk 0、term_family 0、sql_attribute 0、
  sql_query 0。清库前备份在
  `../协作/reports/S2-02-runbook-20261227/auto_ontology_before_s2_02_v5.dump`（2.24 GB）
  + `model_before_s2_02_v5.yaml`。
- 验证：pytest 2,869 passed / 1,067 skipped / 1 failed（`test_react_catalog.py` 缺
  `POSTGRES_USER` 的环境相关失败，与本次改动无关；修复后定向 108 + 29 passed）；
  前端 tsc / build / `pnpm openapi` 无 diff；live 验证中文描述建议（全角句末）、
  语言配置切换（en/zh 即时生效、重启保持）、中文搜索、中文 Chat（open_admin 上
  「订单信息表有多少条订单」→ 24,644 条，SQL 用物理表 `open_admin.order_info`）。
- 已知取舍 / 备注：3 个同名 Term 保留既有 ` (db.schema.table)` 消歧后缀
  （`信用申请事件`、`信贷风险评级`、`客户基础信息`）；2 个 `is_not_useful` 列
  （`dict.col2`、`dict.demo`）按产品口径不编；`en` 配置只关闭中文 prompt 契约、
  不翻译已有内容，中文输入的名称模型仍可能回中文；`semantic_compilation_history`
  含 1 条调度器自动 run（id 35，0 表）与 1 条并发 aborted（id 23）。
- 详见 `../协作/reports/S2-02-语义层中文化-实施与验收报告-v1.md`。

## 2026-12-28 — 标注 v1 分支 `custom/qwen-dashscope` 为废弃

- 决定：用户 2026-12-28 指示，将 `custom/qwen-dashscope`（v1）标注为废弃；后续迭代统一在 `custom/qwen-dashscope-v2` 进行。
- v1 侧：在 `origin/custom/qwen-dashscope` 原 tip `824c8c93` 之上追加**仅文档**提交 **`d61b4f28`**（`docs: mark custom/qwen-dashscope (v1) as deprecated`，2 files, +17/−1：`README.md` 顶部 DEPRECATED 横幅 + 拓扑图标注；`CHANGELOG.md` 顶部声明 + 2026-12-28 条目），FF 推送；**不删除分支、不改业务代码/数据**。
- v2 侧（本提交）：`README.md` 顶部「分支状态（2026-12-28）」、拓扑图 v1 标注废弃、约定中注明 v1 不再接受提交；`CHANGELOG.md` 顶部声明 + 本条目。
- v1 最终状态：`d61b4f28`（**DEPRECATED / 只读保留**，仅作历史回退参考；不再接受功能提交）。
- 背景：v1 的定制修改点此前已全部移植到 v2（见 2026-12-28 S2 条目与 `customization/README.md` 的逐文件对照）；v2 基于较新的上游基线 `48dd4938` 重建，**不是 v1 的 git 后代**（无共同提交链），对比请按文件/功能对照。

## 2026-12-28 — 合入上游 main `70e75e5b`（98 commits：ODBC / 凭据重填 / 文件管理重写 / 描述绑定 / 复合键）

- 分支：`integrate/upstream-20261228`（自 `custom/qwen-dashscope-v2` @ `c9fb604a` 创建；上游 `48dd4938..70e75e5b` 98 个提交）。
- 合并提交：`c585a39b`（331 files, +25,984/−11,244）；回退锚点 tag `pre-upstream-20261228`（`c9fb604a`）。
- 本分支尚未合回 `custom/qwen-dashscope-v2`、未部署；执行人 lead（dev-qa / ops 子代理因 ACCOUNT_QUOTA 不可用，由 lead 接管全部工作）。
- 冲突：12 个文件全部"双方并集"，无功能取舍（逐文件见 `../协作/reports/upstream-20261228-集成记录.md`）：
  - `.env.example`：保留我方 Hive 段 + 并入上游 ODBC / `EMBED_DIMENSIONS` / `INGEST_INTERVAL_HOURS` 注释。
  - `ingestion_service/data_scheduler.py` + `semantic/intervals.py`：采用上游 `_ingest_interval()` / `on_finished` 结构；**无 env 时默认回到我方 168h**（env `INGEST_INTERVAL_HOURS` 优先，`=24` 取 24，越界回退 168）。
  - 语义 3 文件（`attribute_descriptions.py` / `deterministic.py` / `fk_suggester.py`）：上游新逻辑 + 我方 `with_output_language` 注入均保留。
  - 前端 7 文件：以上游新结构为准重贴 i18n（FileManagementView / FileUploadModal / semantic-input / ConnectionModal / ConnectionConnectStep），连接类型 `hive` + `odbc` 并集。
- 自动合并复核：`output_language` 钩子在 13 个语义/chat 文件全部仍在；`safe_invoke_text` 0 引用；Qwen DashScope 分支保留（`llm_invoke.py` 上游 −134 行未触及）；Hive 连接串/注册保留（`connection_string_factory.py`、`registry.py`）；migration 单 head `d81f3c6a2b47`。
- 翻译补齐：zh 字典 1,213 → 1,243（+30）：ODBC 字段标签/占位/提示 17、feature flag 3 名 + 3 说明、SQL Dialect、allowlist/denylist 7、`View in Exploration` 2；全前端 `t('...')` 多词字面量扫描 0 缺失。
- 适配测试：`semantic/tests/test_output_language_prompts.py::test_attribute_description_prompt` 的 fake 签名补上游新增的 `reask_prompt` 参数。
- 适配 lint：`frontend/lib/i18n/provider.tsx` 改为「`initialLocale` 变化时 render 阶段调整 state」（上游升级 eslint-plugin-react-hooks 后 `set-state-in-effect` 报错）。
- OpenAPI 重新生成：87 paths / 129 operations，两份 spec 字节一致，含 `configurations/semantic-output-language`、无 `question-entity-coverage`。
- 验证：backend `dev_tools/run_tests.sh` → **6,729 passed, 158 skipped**（exit 0，`/tmp/integrate-backend-tests2.log`；首轮 1 failed 为我方测试 fake 签名缺上游新增的 `reask_prompt`，修复后定向 13 passed + 全量复跑通过）；frontend `tsc --noEmit`、`pnpm lint`（0 errors / 24 warnings）、`pnpm build` 均通过；OpenAPI 重生成无 diff。
- 未做：未部署（运行容器仍为 S2-02 镜像 12-27 版）；未做 ops 只读 Q3/Q5/Q6 备忘；未合回 `custom/qwen-dashscope-v2`（等用户决定）。

## 2026-12-28 — 集成分支 FF 合回 `custom/qwen-dashscope-v2`

- 授权：用户 2026-12-28 17:20 批准把 `integrate/upstream-20261228` 合回 `custom/qwen-dashscope-v2`（上一节的「未合回」状态自本条起更新为已合回）。
- 方式：`git merge --ff-only integrate/upstream-20261228` → `custom/qwen-dashscope-v2` 由 `c9fb604a` **fast-forward 到 `ba0ecfa6`**（0 冲突、无新 merge 提交；`ba0ecfa6` 已含合并提交 `c585a39b` 与两条文档提交）；已 `git push origin custom/qwen-dashscope-v2`。
- 合回前复核：`git merge-tree --write-tree c9fb604a ba0ecfa6` exit 0（结果树 `32ead809…` 与 `ba0ecfa6` 树相同）；临时 worktree 演练 `--ff-only` 与 `--no-ff` 均 0 冲突、结果树一致。
- 我方改造保留：212 个定制文件（`48dd4938..c9fb604a`）中 176 个与 `ba0ecfa6` 逐字节相同、36 个被上游触及；我方新增行 7,722/7,769（99.4%）原样保留，未原样的 47 行为上游重构后的适配（`data_scheduler.py` 1、`attribute_descriptions.py` 2、`fk_suggester.py` 1、`FileManagementView.tsx` 14、`FileUploadModal.tsx` 13）。功能指纹（Qwen/百炼、Hive、168h 节奏、中文语义层、i18n、语义语言配置）逐项确认仍在。
- 本提交（仅文档，`customization/CHANGELOG.md` +1 条）叠在 `ba0ecfa6` 之上，刷新 `custom/qwen-dashscope-v2` tip。
- 合回后仍未部署：未重建镜像、未对真实库 `alembic upgrade`、未补 compose 的 `AUTH_SECRET` 等新 env（见上条与 `../协作/reports/upstream-20261228-集成记录.md` §5）。

