# Photoshop 自动化与可编辑图层生产

## v1.0.3 更新

加强图层合成、交付清单与输出文件检查。字体拟合先筛选有效候选，保留可核对的结果并标出异常行。新增导出暂存和失败保护，未在真实 Photoshop 会话中出图。


## v1.0.2 更新

换图时可核对来源、图框、偏移和裁切。排版复核沿图层身份比较文字、字体和可见性，遇到同名图层先定位。新增只读快照和离线检查。没有在真实 Photoshop 会话中代用户改图。

Photoshop 自动化 Skill：安全本地控制、位图语义拆层、文字重建与 PSD/PSB 交付；模型权重另配。

<!-- project-support:start -->
> 如果本项目对你或你的 AI 开发有帮助，下载使用或借鉴后，欢迎点个 [Star](https://github.com/EagleRanger/photoshop-local-automation-skills) 支持，也让更多有同类需求的人找到它。
<!-- project-support:end -->

这是独立的软件自动化项目，源文件、安装包和版本在本仓库分别维护。总合集只提供[项目分类索引](https://github.com/EagleRanger/windows-app-automation-skills)，不替代本仓库。

## 包含内容

- [photoshop-local-automation](skills/photoshop-local-automation/SKILL.md)
- [photoshop-ai-layer-production](skills/photoshop-ai-layer-production/SKILL.md)
- [photoshop-raster-to-layered-psb](skills/photoshop-raster-to-layered-psb/SKILL.md)

## v1.0.1 更新

普通文档编辑使用 photoshop-local-automation。位图拆层先由 photoshop-raster-to-layered-psb 明确原图、分区与图层映射。需要模型参与时，再交给 photoshop-ai-layer-production。交接时核对原图指纹、允许推断范围、输出副本和重开记录。

## 下载与安装

从[本项目发布页](https://github.com/EagleRanger/photoshop-local-automation-skills/releases/latest) 下载 Assets 下的安装 ZIP。核对 SHA-256 并在空目录解压。进入含 `distribution.json` 的目录，运行 `python -B verify_distribution.py` 验证安装包。

在包根使用 PowerShell 7 运行 `pwsh -File .\install.ps1 -All -WhatIf`。安装器会先检查所有选中组件。确认无冲突后去掉 `-WhatIf` 安装。可用 `-Skill` 选装，用 `-Destination` 指定空目录。

升级前请先在独立目录试装。备份后将旧版移出 Skill 搜索路径，再安装新版。需要回滚时将新版移出并放回原备份。保留本机定制和数据。

## 使用条件与边界

不附 Photoshop 程序、授权、ComfyUI 或大模型权重。只在已授权的本地文档上执行；模型补全与原图证据分开，交付须重开检查。 字体扫描需要可选 fontTools，PaddleOCR 使用另行配置的 OCR 环境。

保留原 Skill 里的实测版本和失败边界；迁移包安装通过不等于接收方电脑已完成真实应用连接或业务验收。仅在当前用户授权范围内操作，保护已有文件与窗口。

## 来源、许可与贡献

见 [分项许可与来源](LICENSES.md)，以及各 Skill 保留的第三方说明。本包不含账号、密码、API 密钥、Cookie、生产图纸、私人日志和本机缓存。

EagleRanger 提出需求和验收；OpenAI Codex 协助整理、包装与校审。本次仅进行离线安装和合成分层验证。
