---
name: photoshop-local-automation
description: Safely control a user-opened Photoshop on Windows through local automation, including document identity checks, reversible layer edits, save-as or authorized saves, and reopen verification. Use for live Photoshop editing, connection tests, layer creation, drawing, text-item edits, or Photoshop automation troubleshooting. Do not use for file-only raster processing that does not require a live Photoshop document.
---

## 选择处理入口

- 已打开文档的普通编辑、另存和重开由 photoshop-local-automation 处理，不加载生成模型。
- 从位图开始的拆层需求由 photoshop-raster-to-layered-psb 先核原图、区域、图层及验收约束。
- 明确允许生成式补全或已有 AI 分层素材时，使用 photoshop-ai-layer-production 的环境检查、层映射和组装流程。缺少 ComfyUI、模型或硬件时报告具体缺口，保留普通编辑路线。

交接只传原图 SHA-256、尺寸、图层映射、允许推断区域、输出副本和重开验收证据。每次只保留一个写入者。例如 3000 × 2000 像素的海报，先列背景、标题、标志三层，只有获准遮挡区域可生成，最终逐层开关并重开检查文字可编辑性。


# Photoshop 本地自动化控制

Use the current user instruction and the live Photoshop document as task-time authority. Treat connection, read, write, save, reopen, and visual acceptance as separate outcomes.

## Entry contract

- Prefer the verified user-open-first route: the user opens Photoshop and the target file, dismisses blocking dialogs, and leaves the target document active.
- Attach only to a visible, responsive Photoshop instance. Do not treat a background automation process or an MCP session read as proof of writable control.
- Before the first mutation, read the active document full path, dimensions, document count, saved state, Photoshop version, and expected target identity.
- Stop before mutation if the active file is not the exact authorized target or if a modal dialog, unknown unsaved document, or ambiguous instance is present.
- Keep one Photoshop instance, one active document, and all save operations serialized.

## Editing

- Use local COM and DoJavaScript when available. Put requested changes in clearly named, independent layers or groups.
- Preserve original layers and pixels. Do not merge, flatten, close, restart, or overwrite unless the current instruction authorizes that exact action.
- Use the smallest reversible test before a new control route touches a user document. Once a route is verified, reuse it rather than retesting connection architecture in the production file.
- If an operation times out, reconcile the active document, layer names, saved state, and output files once before retrying. Never replay a write blindly.

## 换图与文字验收

- 从当前确认稿读取画布、图框、可改区域及需保留的原生文字层。换图先核选定来源、实际像素与版本指纹。同尺寸不同稿也要区分。完整容纳用较小缩放比，铺满用较大缩放比和可调蒙版。若要求原图完整且贴满，先核长宽比。检查蒙版前的实际放置矩形和最终可见四边，保护工程标注、主体和对比尺度。
- 同一文档以图层 ID 和分组路径对应文字。旧快照缺 ID 时只接受唯一分组路径，重名有歧义时先定位。核对字体、样式、字形比例、显式换行及父组可见性。换框后在同版渲染上读受影响段落，留意数字和单位、行尾、标题层级及表格边缘。保留用户指定的分行。复用同一预览查看局部及整板，按授权保存、重开、纯导出。
- 已有图层数据直接复用。需要采集时，在上述附着和身份核验后，用 DoJavaScriptFile 只读运行 [read_layout_snapshot.jsx](scripts/read_layout_snapshot.jsx)，返回 JSON。在 Skill 目录用 PowerShell 7 加载[核对函数](scripts/LayoutChecks.ps1)（`. ./scripts/LayoutChecks.ps1`），用 `Compare-LayoutText $reference $current` 比较两个已解析快照，`Get-LayoutReviewHints $current` 定位正文数字单位间的硬回车。提示交由读图判断，不修改文字。混排字体、遮挡和自然换行仍看实际渲染。
- 换图时可调用 `Test-LayoutImageFit -Mode exact -SourcePixels 1600,1200 -Frame 0,0,800,600 -Placement 0,0,800,600`。模式为同框 `exact`、完整 `contain` 或等比铺满 `cover`。矩形依次为左、上、右、下，使用同一像素坐标系，适用于轴对齐且未旋转的放置。传入 `-SourcePath` 和已确认的 `-ExpectedSha256` 核对来源。缺少指纹时 `source=unverified`，`issues` 仅反映已核项目。

## Saving and acceptance

- Saving is a separate authorization boundary. Prefer a new PSD or PSB path; refuse accidental overwrite unless replacement was explicitly requested.
- For large documents, save as PSB and then close and reopen the saved file. Verify dimensions, layer names and types, group visibility, saved state, and output existence.
- A completed live edit requires direct evidence of the intended layer or pixel result. A completed save additionally requires file readback or reopen evidence.
- Leave Photoshop open unless the user explicitly asks to close it. Never terminate the process while unknown unsaved work may exist.

## Local compatibility

When using Photoshop 2021 on Windows, read [the verified Windows route](references/windows-route.md) before writing COM or ExtendScript control code. It contains the known JSON, PSB-save, hidden-group, and interrupted-run boundaries.
