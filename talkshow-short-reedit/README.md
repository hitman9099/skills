# 访谈圆桌短视频二创制作（`talkshow-short-reedit`）

面向**多机位访谈 / 圆桌对谈 / 体育评述 / 深度播客**原片的标准化短视频二创技能。将冗长实录压缩为高密度的 **3 分钟主推短片或爆点切片**，严格对齐脚本、逐词音画同步、视觉零重复零跑题、广电级响度混音，并支持按时间点/截图进行秒级局部返修。

## 能力亮点

- **明确前置输入与合规防线**：先锁定原始多机位只读边界与禁播时间窗，杜绝误改原盘与越界片段流入。
- **Whisper CUDA 逐词精确切点**：所有原声口播精确到 `0.04s`（`25fps` 单帧边界），并做切片边界二次语音审计，彻底根除切音截字与尾音串音。
- **高速反应镜头（ASL ~2.5s）与黑白转场**：自动编目全部空镜，密集切入观众/嘉宾倾听反应 L-cut，并用黑白抽色空镜替代生硬黑场完成章节自然转场。
- **ONNX 人像前景抠像压字 + 电影遮幅**：内置 Robust Video Matting（`rvm_mobilenetv3_fp32.onnx`）发丝级抠像，实现干净纯黑体大字分列压在人物身后不挡脸，支持宽银幕上下黑边内嵌双色高亮字幕及暖色漏光转场。
- **标志性开篇与极简黑体视觉**：支持 `200X→202X` 减速定格 + **笔画质心放大全屏遮蔽丝滑转场**；爆点大字采用纯白加粗黑体冲出 + 微震（零丑陋半透黑框）；论点与章节大字仅留干净纯中文。
- **配图 100% 零重复 + 强题材核验**：强制全片配图去重，并通过逐帧抽查剔除无关题材（如体育评述中混入其他无关运动场景）与水印瑕疵。
- **自适应代码音效与 `-14 LUFS` 混音**：自动合成滴答、重低音 Boom、呼啸、鼓点与收束和弦，配合人声掩码侧链压低与 EBU R128 响度归一化。

## 所需工具与环境

| 组件 | 最低要求 | 推荐/已验证版本 | 用途说明 |
| :--- | :--- | :--- | :--- |
| **Python** | 3.11+ | 3.11.9（独立 `.venv`） | 时间轴构建、图像合成、音频混音与脚本调度 |
| **FFmpeg / FFprobe** | Full Build | 8.x / 9.1（含 `nvenc`、`libvidstab`、`loudnorm`） | 抽音、防抖、Log 曲线还原、GPU 编码与响度检测 |
| **Python 依赖** | 见左列 | `numpy`, `pillow`, `scipy`, `edge-tts`, `faster-whisper`, `ctranslate2`, `onnxruntime` | 图像处理、`distance_transform_edt`、TTS、Whisper 对齐与 ONNX 抠像 |
| **人像抠像模型** | ONNX 模型（约 14 MB） | `rvm_mobilenetv3_fp32.onnx`（Robust Video Matting） | 时序无闪烁人像前景抠像，支持大字放在嘉宾头肩后方不挡脸 |
| **GPU 加速** | NVIDIA CUDA（可选 CPU 回退） | RTX 系列 + `nvidia-cublas/cudnn-cu12` | `faster-whisper large-v3-turbo` 秒级对齐与 `h264_nvenc` 高速封装 |
| **本地模型镜像** | ModelScope（推荐） | `whisper-large-v3-turbo` 本地目录 | 避免 HuggingFace `xet` 超时，全离线稳定加载 |
| **字体资源** | 无版权加粗黑体 | `NotoSansSC-VF.ttf`（Windows/Linux） | 统一视觉语言，调用可变字重轴 `900`/`700` |
| **图像来源** | 高清实景 + 生图智能体 | `image-generator` 或合规高清图 | 人物/事件实照与抽象纪实空镜生成 |
| **无版权音乐** | CC BY 4.0 | Kevin MacLeod（incompetech）分情绪 MP3 | 悬疑、沉痛、温暖、史诗等多幕底乐（片尾或文档规范署名） |

详细环境部署、项目输入模板与 Windows CUDA DLL 处理见 [references/inputs-and-tools.md](references/inputs-and-tools.md) 和 [SKILL.md](SKILL.md)。

## 目录结构

```text
talkshow-short-reedit/
├── SKILL.md
├── README.md
├── agents/
│   └── openai.yaml
├── assets/
│   └── project_manifest.template.json
├── references/
│   ├── inputs-and-tools.md
│   ├── visual-and-typography.md
│   ├── audio-and-sync.md
│   └── qc-and-delivery.md
└── scripts/
    ├── align_audio_whisper.py
    ├── catalog_broll.py
    ├── mix_audio_master.py
    ├── person_matting.py
    ├── qc_verify_master.py
    └── stabilize_broll.py
```

## 给智能体的安装提示词

```text
请从 https://github.com/hitman9099/skills/tree/main/talkshow-short-reedit 安装 talkshow-short-reedit 技能。
如果支持 $skill-installer，就用它安装这个 GitHub 子目录。
否则，下载 talkshow-short-reedit 的完整目录，将其放入当前智能体会扫描的技能目录中，并保留 SKILL.md、agents、assets、references 和 scripts 的相对结构。
确认安装目录里的 SKILL.md 可以读取，说明实际安装路径和调用方式。若当前智能体没有技能安装功能，请直接加载该目录的 SKILL.md 和所需参考文件。
```
