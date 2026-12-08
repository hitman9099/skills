---
name: talkshow-short-reedit
description: >-
  制作或返修访谈/圆桌/播客/对谈类多机位原片精剪二创短视频（如 3 分钟主推版、爆点引流切片）。适用于根据多机位原始录像、口播脚本/PDF、音画同步关系和合规红线重建紧凑叙事时间轴，完成逐词对齐、空镜防抖、Log 还原、大字转场、防重叠零重复配图、广电级旁白混音与成片验收；也适用于按用户指定时间点或截图进行局部返修与增量重建。
---

# 访谈圆桌短视频二创制作

先完成**输入核对与只读保护**，再严格按 7 个阶段推进；若为既有成片局部返修，先定位到具体段号（`seg_id`）、源素材窗口与缓存切片，只重做受损段落并增量封装。

## 必须明确的输入（开干前核对清单）

执行前确认用户或项目清单（参照 [清单模板](assets/project_manifest.template.json)）已提供或明确：

1. **原始媒体目录（只读锁定）**：主录机位（如 `C机位/` 及主音轨流索引，默认 `0:a:1`）、多机位辅机（如 `B机位/` + 色彩曲线/LUT 参数）、独立空镜目录（如 `空镜/`）及与主机的视音同步偏移规则。
2. **目标脚本与时长**：叙事结构/模块表或 PDF 脚本（含目标总时长如 `~180s`、开篇锚点钩子、章节名、金句清单、结尾落版文案及必须保留/避开的片段）。
3. **合规红线与署名规则（硬约束）**：禁止使用的源时间窗清单（涉敏片段、粗口脏话、版权/授权边界等），以及关键金句的实名归属纠正表，写入校验断言后才允许抽音和剪辑。
4. **嘉宾标签与风格约束**：发言人角标映射（`姓名 · 身份头衔`）、统一字体（推荐 `NotoSansSC-VF.ttf`）、禁用杂框/书法体/无意义英文副标、配图题材与实景/生成边界。
5. **旁白、配乐与硬件策略**：旁白合成音色或真人配音文件、无版权分情绪 BGM（如 Kevin MacLeod CC BY 4.0）、成片分辨率/帧率/响度目标（默认 `1920×1080`、`25 fps CFR`、`-14 LUFS`）。

> 详细输入规范、Windows + RTX GPU 工具链安装及 Whisper/FFmpeg 避坑指南，见 [输入要求与工具链](references/inputs-and-tools.md)。

---

## 核心制作规则（不可妥协）

- **原盘只读保护**：严禁修改或移动原始机位、空镜、交接资料目录及历史方案脚本；一切中间产物（WAV、防抖片、标准化机位、缓存分段、QC 抽帧）隔离写入独立构建目录 `work/`。
- **纯黑体极简视觉**：全片统一加粗黑体（如 `Noto Sans SC Black 900 / Bold 700`），调用可变字体时必须显式设置字重轴；开篇暴击大字纯白无黑底半透框；论点/章节大字仅留纯净中文主标，禁止花哨英文副标与杂乱列表框。详见 [视觉、字幕与转场规范](references/visual-and-typography.md)。
- **配图 100% 零重复与题材强校验**：全片所有插图必须脚本断言零重复；开渲染前必须用看图工具逐张实审——严禁水印/乱码，更严禁出现与主题无关的物体或项目（例如足球题材绝不能混入羽毛球、乒乓球等无关画面）。
- **帧率、抖动与边界**：全程统一 `1920×1080`、`25 fps CFR`（时间轴全段对齐 `0.04s` 帧边界，`libvidstab` 二遍防抖在 Windows 下必须用工作目录 + 相对 `.trf` 路径）；每个原声切点必须经 Whisper 逐词校对并保留安全呼吸边，严防尾音截字或场外串音泄漏。

---

## 七步标准流水线

1. **只读建库与工具自检**
   校验 Python 3.11+、FFmpeg Full Build（含 `h264_nvenc`、`libvidstab`、`loudnorm`）、`faster-whisper` + 本地 ModelScope 模型缓存、`edge-tts`、中文字体可用性；建立 `work/` 工作区。
2. **合规抽音与 Whisper 逐词对齐**
   按 [align_audio_whisper.py](scripts/align_audio_whisper.py) 对候选窗口执行合规断言后再抽 WAV 跑逐词时间戳，结合多机位 `dt` 偏移算出精确到 `0.04s` 的起止时间点与说话人归属。
3. **脚本重构与 25fps 帧锁定时间轴**
   依据目标脚本编排 6 段式节奏（`00:00` 悬念钩子转场 + 3 爆点 → 递进观点与视觉大字 → 转折与深度案例 → 情感升华高潮 → 快剪金句 → 主题落版），用断言锁定视觉与音频时长总和一致、100% 零重复配图、零合规越界。
4. **配图筹备、题材实审与空镜预防抖**
   知名人物/真实赛事采用可核验实景高清图并裁去角标；抽象隐喻使用无文字水印纪实风生图并逐张目视审查题材一致性；用 [stabilize_broll.py](scripts/stabilize_broll.py) 批量完成 2-pass `libvidstab` 预防抖（含必要的非居中画面预裁切），辅机位做 Log 还原并统一归一化为 `25 fps CFR`。
5. **旁白、自适应音效与 `-14 LUFS` 混音**
   生成清晰克制的旁白音频（`edge-tts` 或录音），运行 [mix_audio_master.py](scripts/mix_audio_master.py) 叠加多情绪 BGM、代码合成帧级准确音效（倒计时滴答、重低音 Boom、穿屏呼啸、鼓点爆击、落版和弦）、基于语音掩码平滑侧链闪避与软限幅，并做 `-14 LUFS / TP -1.2 / LRA 8` 响度标准化。详细参数见 [音频同步与混音规范](references/audio-and-sync.md)。
6. **大字动效、特征转场与 GPU 并行渲染**
   使用 Pillow + NumPy 逐帧合成开头数字放大全屏遮蔽转场（基于 `distance_transform_edt` 锁定笔画实心质心）、无黑底冲出爆字 + 3 帧瞬震、干净极简观点标/章标、右下渐变描边双色关键词字幕、以及分段间 `reveal / beat_flash / dip_black / dissolve / white_flash_riser` 转场，通过管道直推 RTX `h264_nvenc`（或 `libx264`）并行输出单段 MP4 后无损 `concat` 封装（`-movflags +faststart -shortest`）。
7. **五重验收交付与增量返修**
   运行 [qc_verify_master.py](scripts/qc_verify_master.py) 执行五关验收：`ffprobe` CFR/码流校验、`ebur128` 响度实测、关键帧视觉实审（含每张配图）、剪辑边界 Whisper 二次审计（防串音/吞字）、以及原盘文件数只读核验；同步生成精确至 `0.04s` 的成片剪辑脚本 Markdown。详见 [成片验收与增量返修规范](references/qc-and-delivery.md)。

---

## 随包工具与参考文档

- **随包脚本（CLI 参数化，可直接复用）**：
  - [scripts/align_audio_whisper.py](scripts/align_audio_whisper.py)：合规前置断言 + WAV 抽取 + CUDA Whisper 逐词时间码对齐。
  - [scripts/stabilize_broll.py](scripts/stabilize_broll.py)：并行 2-pass `libvidstab` + `25fps CFR` 预防抖。
  - [scripts/mix_audio_master.py](scripts/mix_audio_master.py)：TTS/原声/SFX/多情绪 BGM/平滑侧链鸭子压低/`-14 LUFS` 混音。
  - [scripts/qc_verify_master.py](scripts/qc_verify_master.py)：`ffprobe` + `ebur128` + 关键抽帧 + Whisper 边界复核 + 只读目录计数校验。
- **模板与细则**：
  - [assets/project_manifest.template.json](assets/project_manifest.template.json)
  - [references/inputs-and-tools.md](references/inputs-and-tools.md)
  - [references/visual-and-typography.md](references/visual-and-typography.md)
  - [references/audio-and-sync.md](references/audio-and-sync.md)
  - [references/qc-and-delivery.md](references/qc-and-delivery.md)
