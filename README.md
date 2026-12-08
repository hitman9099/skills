# Skills

用于在不同电脑、不同智能体之间复用的技能。

## 三维技术微课制作

`technical-course-video` 可以根据讲稿、参考图和旁白制作工程原理微课，也可以按时间点或截图返修已有成片。它指导智能体拆分镜、制作关键动作样片、按旁白安排动画和标注、对齐中文字幕、加入章节标题，并输出经过帧数、时长和音轨检查的 MP4。

随包合片脚本使用 **Python 3.9+ 和 FFmpeg**。新制三维镜头和批量检查源场景中的辅助物用 **Blender**。静态参考图可选 **ComfyUI**，新配音可选 **IndexTTS2**，字幕时间定位可选 **Whisper**。已有视频和录音可以直接用于后期处理。具体依赖及示例见 [技能说明](technical-course-video/README.md) 和 [SKILL.md](technical-course-video/SKILL.md)。

## 给智能体的安装提示词

把下面整段复制给你要使用的智能体：

```text
请从 https://github.com/hitman9099/skills/tree/main/technical-course-video 安装 technical-course-video 技能。
如果支持 Codex 的 $skill-installer，就用它安装这个 GitHub 子目录。
否则，下载 technical-course-video 的完整目录，将它放到当前智能体会扫描的技能目录中，并保留 SKILL.md、agents、assets、references 和 scripts 的相对结构。
确认安装目录里的 SKILL.md 可以读取，说明实际安装路径和调用方式。若这个智能体没有技能安装功能，请直接加载该目录的 SKILL.md 和任务所需的参考文件。
```

安装或更新后，在 Codex 新对话输入 `$technical-course-video`，并提供讲稿、参考素材或需要修订的成片。

---

## 访谈圆桌短视频二创制作

`talkshow-short-reedit` 用于把多机位访谈、圆桌对谈、体育评述或深度播客原片精剪为高密度的 3 分钟主推短片或爆点切片，也支持按截图或时间点局部返修既有成片。它指导智能体明确原始输入与只读红线、编目反应空镜实现 `2.4–3.0s` 紧凑切镜节奏（ASL）、执行合规过滤与逐词对齐、制作黑白抽色篇章桥段、ONNX 人像抠像分列压字、暖色漏光与电影遮幅字幕，并完成 `-14 LUFS` 混音及五重验收。

随包工具脚本使用 **Python 3.11+ 和 FFmpeg Full Build**（支持 `h264_nvenc`、`libvidstab`、`loudnorm`），人像前景抠像使用 **onnxruntime + Robust Video Matting**（`rvm_mobilenetv3_fp32.onnx`），原声逐词定位使用 **faster-whisper**（推荐 ModelScope 离线 `whisper-large-v3-turbo`），过渡旁白可选 **edge-tts**，插图采用 **实拍高清图 + `image-generator`**，字体采用可变粗黑体 `NotoSansSC-VF.ttf`。具体输入清单、规范及脚本见 [技能说明](talkshow-short-reedit/README.md) 和 [SKILL.md](talkshow-short-reedit/SKILL.md)。

### 给智能体的安装提示词（`talkshow-short-reedit`）

```text
请从 https://github.com/hitman9099/skills/tree/main/talkshow-short-reedit 安装 talkshow-short-reedit 技能。
如果支持 Codex 的 $skill-installer，就用它安装这个 GitHub 子目录。
否则，下载 talkshow-short-reedit 的完整目录，将其放到当前智能体会扫描的技能目录中，并保留 SKILL.md、agents、assets、references 和 scripts 的相对结构。
确认安装目录里的 SKILL.md 可以读取，说明实际安装路径和调用方式。若当前智能体没有技能安装功能，请直接加载该目录的 SKILL.md 和所需参考文件。
```

安装或更新后，在新对话输入 `$talkshow-short-reedit`，并提供多机位原片目录、目标脚本与合规要求即可开始制作。
