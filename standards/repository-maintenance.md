# 知识库维护规则

仅用于维护robot-test-knowledge仓库，不随技能作为日常测试规则加载。

## 维护源与目录

- skills是三项公开技能唯一维护源，.agents/skills为内容相同的发现镜像。不得直接改个人plugins/cache。离线检查须双向比较公开技能与镜像的文件集合，删除文件时也清理对应镜像。`report-generation/internal/test-item-collection` 为报告技能内部步骤，不作为独立技能入口。
- 公共底线维护standards/team-rules.md，同步三技能references/team-rules.md；自动化契约维护standards/testing-contract.md，同步pytest-generation/references/automation-contract.md；专项报告规则维护standards/report-rules.md，同步report-generation/references/report-rules.md；测试项收集规则维护standards/collection-rules.md，同步report-generation/internal/test-item-collection/references/collection-rules.md。
- Cursor清单引用现有skills，不另建技能源。项目独立知识在原项目维护，projects只保留来源与差异索引。
- 文档分使用、维护、验收示例；总方案及交接保持唯一、表达当前状态。舍弃设计及历史过程通过Git查阅。
- README只维护长期有效的项目介绍、安装使用、能力边界及文档入口；单轮PR改动、修复细节和验证收据放CHANGELOG、对应技能/维护文档及唯一交接，不随每轮任务追加到README。

## 团队审核

- 普通成员建分支提PR，说明依据、差异及验证，由@mengjunwu-elephant审核。
- 维护者本人及明确授权代提交免人工审批，但仍完成必要检查；其他成员不享有此例外。
- 新增维护者须同步CODEOWNERS、发布白名单和远程保护配置。不因main推送自动发布。

## 打包与发布

- 以plugin.json、skills和明确白名单打包，禁止项目快照、原工作簿、密钥及现场配置进入安装包。
- 版本同步根/Cursor清单、技能及维护的版本提示，更新CHANGELOG。不得用同版本覆盖正式资产或移动旧标签。日常构建默认candidate，输出dist/candidate并附提交、未提交状态、内容指纹；正式构建显式选择release。未发布源码的基础版本号不能单独用于定位实际内容。
- 发布由维护者手动触发；Windows/Linux隔离检查通过才发布正式Release。安装器保留原来源条目和备份，拒绝同名外部来源及被修改的同版本。
- Windows入口改动实际验证成功/失败路径，临时user-root隔离；命令避免replacement string的$语义，错误窗口保留说明及日志路径。

## 安装、更新与同步

- Codex/Work的Install.cmd与Update.cmd登记个人来源；来源登记不等于客户端已加载，新对话前需刷新插件。
- Cursor走其来源刷新；分支刷新不等于只跟随正式Release。客户端显示/调用未验证时如实记录。
- 正式包更新与固定完整提交的项目导出分别处理，详见[Git同步规范](git-sync.md)。不自动覆盖用户改动。

## 检查与交付

按改动运行离线完整性、安装/更新、相关结构/格式/同步回归；技能结构验证不代替行为试用。测试不写真实个人目录，不导入设备模块。更新方案总文档、唯一交接及变更记录，分别说明源码状态、正式版本和本机状态。


## 经验维护

按[踩坑入口](../docs/踩坑记录/README.md)维护已核实问题。完整证据留维护文档，任务短参考在对应skills/references/pitfalls，随技能打包并同步镜像；两者用稳定经验编号关联。截图自述、工具复现和真实项目验收分别标记，待验证假设不变成通用强制规则。过时经验标被替代，不让历史记录覆盖当前契约。

安装器在临时目录写入并校验后切换版本目录，登记失败可重试；已有未知残留或用户修改仍停止并保留，不能自动删掉。旧版更新器首次升级可能仍调用旧安装器，要使用本次修订的安装逻辑应运行新包内install.py。Windows入口测试显式传--archive，默认只在临时目录验证，不改正式入口和旧发布收据。

## 分发内容

新增或替换技能文件须同步核对 packaging/skill-files.json 的相对路径和模板 SHA-256，保留来源证明。清单不由构建自动扩充。源与镜像同时多出的文件也会阻断构建。项目导出使用目标提交的清单，无清单旧提交只允许 packaging/legacy-skill-files.json 记录的两项或三项布局及对应原模板哈希。不要通过更新旧清单放行未知文件。

三个入口及 agents/openai.yaml 必须指向相应公开名称。plugin.json、Cursor 清单、技能版本提示一致。内部收集步骤引用报告入口的团队规则，不再保留第四份底线副本。修改 standards 后同步清单列出的规则副本与镜像。客户端命中来源另行记录，登记成功不代表已载入。候选仅在显式隔离用户根试装，正式路径遇旧候选或不明内容时保留并提示核对。
