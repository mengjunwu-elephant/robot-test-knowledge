# Git 版本化共享

公共仓库维护通用流程，原项目维护 docs/knowledge 与现有规则；公共库的 projects 只保存差异和来源索引。不能把原项目私有规则向所有产品推广。

每个发布版本先离线校验，再提交并标记版本。远程为 https://github.com/mengjunwu-elephant/robot-test-knowledge.git ，origin 跟踪 main；仅常规推送，不强制覆盖远程。技能发布仍固定到完整提交。
项目内导出技能采用固定提交，不跟随浮动分支：
`python scripts/sync_skills.py --repo . --revision <完整40位提交> --target <项目根>`
默认只预览。加 `--apply` 安装到目标 `.agents/skills/`；默认拒绝覆盖同名技能。输出 `knowledge.lock.json`，记录提交、路径、SHA256。升级时先核对旧 lock 和本地技能哈希，再在独立分支移走已核对的旧副本、重新导出并 review，不自动覆盖本地编辑。
同步仅含该提交中已有的公开技能包：旧提交导出 `testcase-iteration` 与 `pytest-generation`，加入报告技能后的提交同时导出 `report-generation`。技能目录缺少 `SKILL.md` 时直接失败。同名检查、实际写入和 lock 使用同一份技能清单。不写目标 AGENTS、Excel、conftest 或已有其他技能。
回滚：在项目 Git 分支中恢复上次提交的技能与 lock，校验哈希。远程拉取只获取 Git 内容，不自动安装或执行代码。
本仓库 `.agents/skills` 是 skills 的相同副本，validate_offline 验证二者一致；任何修改须同步两个位置后提交。


上述方式用于项目内固定提交导出。Codex/Work个人插件按正式Release更新；Cursor按其来源入口刷新，可能跟踪分支，不等同正式版本锁定。三种机制分别核验来源和版本。
