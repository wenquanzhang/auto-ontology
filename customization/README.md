<!--
SPDX-License-Identifier: Apache-2.0
-->

# 自定义分支：Qwen3.8-Flash / 阿里云百炼适配

本目录记录本 fork 相对于 NVIDIA 上游的本地定制，以及**长期可持续同步上游 main** 的分支方案。
上游仓库不接受外部 PR（`CONTRIBUTING.md`），因此定制只保留在自己的 fork 中，通过定期合并上游来跟进。

> **分支状态（2026-12-28）**
>
> - **`custom/qwen-dashscope-v2`：唯一活跃分支** —— 后续所有迭代都在此进行。
> - **`custom/qwen-dashscope`（v1）：已废弃（DEPRECATED）** —— 自 2026-12-28 起不再维护、不再接受新提交，仅作历史回退参考保留（远程 tip `d61b4f28`，其最后一个提交只在文档顶部加了废弃横幅）。请勿基于 v1 继续开发，也不要再向 v1 提交或合并。
> - v1 的定制修改点已全部移植到 v2（对照见 `CHANGELOG.md` 2026-12-28 条目）；注意 v2 基于较新的上游基线重建，**不是 v1 的 git 后代**。

## 1. 分支拓扑

```
upstream  https://github.com/NVIDIA/auto-ontology.git   (只读，禁止 push)
   └── main                     上游官方主线，持续更新

origin    https://github.com/<YOUR-ACCOUNT>/auto-ontology.git  (可写)
   ├── main                     upstream/main 的纯镜像，永不放自定义提交
   ├── custom/qwen-dashscope-v2 长生命周期自定义分支 ← 唯一活跃分支，日常使用
   ├── custom/qwen-dashscope   ⚠️ 已废弃（2026-12-28）— 只读保留，仅作历史回退参考，不再提交
   └── tag upstream-base/2026-11-09
                                本次定制的基线（48dd4938, upstream/main），用于度量与回退
```

约定：

- `origin/main` 只做快进镜像，**不在上面直接提交**。这样任何时刻 `git diff upstream/main..custom/qwen-dashscope-v2` 都能精确看到"我们改了什么"。
- 所有定制提交只落在 `custom/qwen-dashscope-v2`。该分支**永不删除、永不 force-push**（除非团队一致同意变基）。`custom/qwen-dashscope`（v1）已废弃，不再接受任何提交（2026-12-28）。
- 新版分支基于 `upstream/main` 全新创建，只移植最小定制集；老分支的补丁与上游重构冲突，不再 rebase。
- 每次同步前打一个 `upstream-base/<日期>` tag，便于回答"当前基于上游哪个版本"。

## 2. 本次定制内容

| 文件 | 改动 | 与上游冲突的概率 |
|---|---|---|
| `auto_ontology/utils/llm_invoke.py` | `_build_client()` 按 `base_url` 识别 DashScope 并走 `ChatOpenAI`；百炼分支不传 `max_tokens`、传 `temperature=0` 与 `enable_thinking=false` | 高（LLM 客户端是活跃改动区） |
| `auto_ontology/utils/embedding.py` | 新增 `dimensions` 字段与 `__post_init__`；按端点切换 `text_type` / NVIDIA `input_type` 私有字段；百炼批量与并发默认值 | 中 |
| `auto_ontology/utils/rerank.py` | `_ranking_url()` / `_scores()` 增加 `/reranks`（DashScope 复数路径）判定 | 低 |
| `customization/` | 本文档、环境变量样例、同步脚本 | 无（新增目录，上游不会碰） |

设计原则：**改动全部由端点字符串驱动，不写死模型名，不改上游默认值**。回退时只需改 `.env`，无需回滚代码；
将来若上游原生支持 OpenAI 兼容端点，可以整批丢弃本分支的代码改动。

## 3. 配置（不入库）

`.env` 已被 `.gitignore` 忽略。需要的 12 个字段见 `customization/env.qwen-dashscope.example`，
**复制后填入真实 Key，切勿提交**。四个 triplet 缺任一字段都会回落到 `DEFAULT_MODELS_*`（NVIDIA），
出现"一半打百炼、一半打 NVIDIA"的隐蔽故障。

维度约束：`vdb/postgres.py` 把向量列定义为 `halfvec(2048)`。百炼 `text-embedding-v4` 默认 1024，
必须显式 `dimensions=2048`（代码已通过 `__post_init__` 自动补）。**更换 embedding 模型后必须重建向量库**：

```
POST /semantic/reset            # 删除语义节点与语义层向量，并触发全量重编
重启 ingestion-service          # DataScheduler 启动轮会用新模型重建 data_objects_layer
```

## 4. 同步上游的标准流程

推荐频率：每月一次，或上游发布重要版本时。可先用脚本只看差异：

```bash
./customization/sync-upstream.sh --check
```

正式同步：

```bash
# 1. 确认工作区干净，并记录当前基线
git status --short
git tag upstream-base/$(date +%Y-%m-%d) upstream/main

# 2. 镜像主线
git fetch upstream
git checkout main
git merge --ff-only upstream/main
git push origin main

# 3. 合并进自定义分支
git checkout custom/qwen-dashscope-v2
git merge main          # 或 ./customization/sync-upstream.sh --merge

# 4. 解决冲突（见下节）后，跑验证清单（第 5 节）

# 5. 推送
git push origin custom/qwen-dashscope-v2
```

也可以直接 `git merge upstream/main`，省略本地 `main` 镜像；保留镜像的好处是随时能比较。

## 5. 每次同步后的验证清单

1. `python -c "from auto_ontology.utils.model_config import resolve; ..."` 确认四个 triplet 仍指向百炼。
2. `get_embed_params().dimensions == 2048`，`_ranking_url()` 命中 `/reranks`。
3. 一次真实的 `with_structured_output`（任取 `semantic/models.py` 中的 schema）→ 200 且可解析。
4. 一次真实的 `embed_texts(..., "query")` → 返回 2048 维；一次 `rerank_hits()` → 分数有限。
5. 触发一次增量语义编译，确认日志无 `Unexpected error processing table`。
6. 若上游改了 `vdb` 维度、embedding 协议或 `semantic/models.py` 的 schema，需要重新评估第 2、5 项。
7. 前端：`tsc --noEmit`、`pnpm lint`、`pnpm build` 通过；新增英文 UI 文案在
   `frontend/lib/i18n/messages/zh.ts` 有中文（可扫全前端 `t('...')` 字面量比对 key）。

**若上游在这三个文件里做了重构**：优先把我们的逻辑迁移到新结构上，而不是保留旧代码；
每次合并冲突的解决方式记在 `customization/CHANGELOG.md`，便于下次判断。

## 6. 冲突热点与处理原则

上游最可能改动 `llm_invoke.py`（模型默认值、重试、结构化输出方法）。处理顺序：

1. 先读上游新版本的函数签名与分支条件，判断它是否已经原生支持 OpenAI 兼容端点；
2. 若已支持 → **删除我们的分支代码**，只保留 `.env` 配置和文档；
3. 若未支持 → 保留"按 base_url 判定"的最小改动，把上游新增的参数一并合入 `kwargs`；
4. `embedding.py` 的 `__post_init__` 与 `embed_texts()` 两处要一起看，避免上游新增字段被我们的 `request` dict 丢失；
5. `rerank.py` 只需保证 `/reranks` 仍被识别为 v1 协议。

**2026-12-28 新增热点**（上游 70e75e5b 起）：

- `frontend/enums/connection.ts`、`frontend/types/connection.ts`、`connectionsPage/ConnectionModal.tsx`、
  `ConnectionConnectStep.tsx`：上游改连接类型/字段（ODBC、schema picker）；我方改过 HIVE + i18n。
  冲突取并集：保留 `hive` 枚举/字段/类型与中文，补 `odbc`；新英文文案补 zh。
- `ingestion_service/data_scheduler.py`、`semantic/intervals.py`：上游 env 解析/`on_finished` 与我方
  168h 默认并存——合并后确认"无 env 默认 168h、env 优先"。
- `frontend/app/settings/file-management/*`、`settings/semantic-input/page.tsx`：上游爱重写 UI，
  冲突时以上游为准再重贴 i18n。
- `semantic/{attribute_descriptions,deterministic,fk_suggester}.py`：保留上游新逻辑，同时保留
  `with_output_language(...)` 注入；上游若改 `describe_columns` 等签名，检查我方的 fake/调用。

## 7. 回退

- 只回退模型：恢复 `.env` 的 12 个字段为 NVIDIA 值，并**按 NVIDIA 模型重建向量库**（`POST /semantic/reset` + 重启 ingestion）。代码无需改动。
- 回退代码：`git revert <commit>` 或 `git diff upstream/main..custom/qwen-dashscope-v2 > /tmp/patch` 后在新分支上重放。
- 数据库快照位置（本机，不入库）：`../.auto-ontology-backup/`。

## 8. 明确不入库的内容

`.env`、任何含 API Key 的文件、数据库 dump、Docker 构建状态目录、本地临时文件。
本目录的 `env.qwen-dashscope.example` 只有占位符。
