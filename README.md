# 《途方もない午後》共享工程知识库

ChatGPT 从 [当前状态](context/CURRENT_STATE.md)、[当前任务](tasks/CURRENT_TASK.md) 和 [协作规范](AGENTS.md) 开始。Codex 用相同的记录对照本地工程。仓库摘要、脚本和合成测试图供公开访问。正式角色图像、工程文件、原始模型输出和完整审核包由用户在本地传递。

- [概览](context/PROJECT_OVERVIEW.md) · [制作阶段](context/MASTER_PLAN.md) · [历史决策](context/DECISIONS.md)
- [验收标准](context/ACCEPTANCE.md) · [遗留问题](context/KNOWN_ISSUES.md) · [图层关系](context/LAYER_RELATIONS.md)
- [素材索引](assets/ASSET_REGISTRY.json) · [坐标](assets/LAYER_COORDINATES.json) · [依赖](assets/ASSET_DEPENDENCIES.json)
- [目录树](context/PROJECT_TREE.txt) · [阶段记录](context/CHANGELOG.md) · [审核索引](reviews/REVIEW_INDEX.json)
- [本地快照统计](context/LOCAL_SNAPSHOT.json) · [最近数据提交](context/SYNC_STATE.json)

## 本地维护

安装 Pillow 后，在知识库根目录复制 `config.example.json` 为被忽略的 `config.local.json`。配置 `project_root`。可设置 `engine_root` 来覆盖制作工程清单中的本机引擎路径。Python 工具使用根目录相对路径。

```powershell
python -B scripts/sync_context.py
python -B scripts/verify_assets.py --output ../P00_Delivery/verify_assets.json
python -B scripts/export_review.py gpt --task T08 --include-list ../Wallpaper_Project/02_Workspace/T08/Delivery_Required.json
python -B scripts/export_review.py baseline --output ../P00_Delivery/P00_Baseline_Assets.zip
python -B scripts/sync_context.py --audit-staged
python -B scripts/sync_context.py --publish
```

一般先 `git pull --ff-only`，在干净工作树读取两位 Agent 的交接内容。普通同步只刷新生成的索引、差异和树。人工策划、验收结论、任务与历史由 Agent 编辑后分开提交。修改人工素材状态时编辑 `assets/ANNOTATIONS.json`，索引会保留判据。只存在于本地、缺少验收证据的文件归为待复核。冻结内容变动会中止同步。

`--publish` 只更新生成文件，要求干净工作树并仅接受快进。提交后以普通 push 发布，远端已发生并行变更时由 Git 拒绝推送。人工审阅已暂存内容通过后，也可以用常规 Git 提交。公开仓库只提交索引、去敏说明、脚本和测试夹具。日常 ZIP 和基准 ZIP 保留原文件字节，包外附带摘要和逐成员校验清单。完整包可能需要用户分次传递，按实际读取能力决定。

日常导出可以追加 `--include-list`，参数文件包含必须入包的原始工程相对路径 JSON 数组。用于收录上轮真实候选、当前实际蒙版与原尺寸帧，清单未收录或实际文件缺失时中止。

读取测试从 [纯文本](tests/README.txt) 和 [RGBA 测试图](tests/rgba_probe.png) 开始，按 [参考数据](tests/rgba_probe.json) 对照。ChatGPT 端的 PNG 解码由 ChatGPT 实测。
