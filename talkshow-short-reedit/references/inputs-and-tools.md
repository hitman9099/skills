# 输入要求与工具链配置规范

## 一、调用本技能必须明确的输入清单

用户发起「制作新片」或「局部返修」时，首先确认或通过清单采集以下信息（缺项需明确说明或先读取项目交接文档）：

| 类别 | 必需字段 | 说明与示例 |
| :--- | :--- | :--- |
| **原始多机位目录** | 主机位目录 + 主音轨索引 | 如 `C机位/`，音轨 `-map 0:a:1`（无线麦/混音直录轨） |
| **辅机位与同步参数** | 辅机位目录 + `dt` 偏移 + Log 还原滤镜 | 如 `B机位/`（`C_t = B_t - dt`，含 Sony S-Log3 调色曲线/LUT） |
| **空镜与参考材料** | 独立空镜目录 + 既有资料 | 如 `空镜/`（独立无声或现场拍摄特写镜头） |
| **只读保护清单** | 禁止修改的目录和旧脚本列表 | 如 `A机位`, `B机位`, `C机位`, `空镜`, `交接参考资料` 及历史中间稿/旧脚本 |
| **目标脚本与体量** | 叙事文档（PDF/MD）+ 目标时长 | 如 `3分钟主推视频脚本.pdf`，明确 `175s–190s` 及 6 大模块 |
| **合规红线与署名** | 禁止时段清单 + 实名归属纠正 | 例如某源文件上限 `<= 597.64s`、跳过 `726–730s` 脏话、金句归属 `曹限东` |
| **嘉宾标签与视觉风格** | 说话人角标字典 + 字体要求 | 如 `{"嘉宾": "姓名 · 身份"}`；统一加粗黑体；禁止半透黑底/杂英文 |
| **配乐与旁白设定** | TTS 音色/真人配音 + 分情绪无版权 BGM | 如 `edge-tts zh-CN-YunjianNeural`（`rate="+10%"`）、Kevin MacLeod CC BY 4.0 |
| **返修专用输入** | 原成片路径 + 问题时间点/截图 + 修订意图 | 定位到段号（`seg_id`）及缓存切片，如「`01:26` 画面出现无关运动，需替换」 |

---

## 二、标准工具链与推荐环境

### 1. 基础运行环境（推荐与系统盘隔离安装）
- **Python 3.11+** 配合项目独立虚拟环境 `.venv`：
  - 核心库：`numpy`、`pillow`、`scipy`（用于 `distance_transform_edt` 和滤波器合成）、`onnxruntime`（人像抠像）。
  - 语音对齐：`faster-whisper`、`ctranslate2`。
  - 旁白合成：`edge-tts`。
  - 人像前景抠像模型：下载官方 `rvm_mobilenetv3_fp32.onnx`（约 14 MB）至本地目录（如 `D:\APPS\models\rvm_mobilenetv3_fp32.onnx`），配合 `scripts/person_matting.py` 在多进程 NVENC 渲染时默认走低显存 `CPUExecutionProvider` 避免显存抢占。
- **FFmpeg Full Build（8.x / 9.x+）**：必须包含以下滤镜/编码器：
  - `vidstabdetect` / `vidstabtransform`（二遍平滑防抖）
  - `h264_nvenc`（RTX GPU 硬件编码，无 N 卡时可改用 `libx264`）
  - `loudnorm` + `ebur128`（广播级响度标准）
  - `curves` + `eq`（S-Log3 色彩还原）
- **验证命令（PowerShell）**：
  ```powershell
  ffmpeg -filters | Select-String 'vidstab|loudnorm|ebur128'
  ffmpeg -encoders | Select-String 'h264_nvenc'
  ```

### 2. Windows + RTX GPU 常见坑与硬规避
1. **CUDA 动态库注入（`faster-whisper` 报错找不到 `cublas64_12.dll`）**：
   通过 pip 安装 `nvidia-cublas-cu12` / `nvidia-cuda-nvrtc-cu12` / `nvidia-cudnn-cu12` 后，Python 脚本导入 `faster_whisper` **之前**必须执行：
   ```python
   for b in (pathlib.Path(sys.prefix) / "Lib" / "site-packages" / "nvidia").glob("*/bin"):
       if b.is_dir():
           os.add_dll_directory(str(b))
           os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")
   ```
2. **国内网络下 HuggingFace Xet 超时卡死**：
   通过 `modelscope` 下载 `whisper-large-v3-turbo` 至本地目录（如 `D:\APPS\whisper-large-v3-turbo`），推理脚本直接传入本地目录路径离线加载，不访问外网 Hub。
3. **`libvidstab` Windows 冒号路径 Bug**：
   Pass 1 的 `result=...trf` 和 Pass 2 的 `input=...trf` **绝不能带盘符冒号**（`d:\...` 会被 FFmpeg 滤镜解析器误切参数）；必须在 `subprocess.run(..., cwd=str(stab_dir))` 中使用纯相对文件名（如 `t_clip.trf`）。
4. **Windows PowerShell 5.1 语法隔离**：
   命令行统一用 `;` 与 `$LASTEXITCODE` 判断成功，禁止使用 `&&` 或 `||`。
5. **`NotoSansSC-VF.ttf` 可变字体默认过细**：
   Pillow 加载 `NotoSansSC-VF.ttf` 默认是 Thin (`100`)，**每次调用必须设置字重轴**：
   ```python
   font = ImageFont.truetype(font_path, size)
   font.set_variation_by_axes([900])  # 主标 900 Black / 字幕 700 Bold
   ```
   禁止使用会缺字出豆腐块的旧字库（如特定裁剪版黑体）。

### 3. 空镜全景编目与图像采集分工
- **空镜批量编目**：正式建时间轴前，先用 `scripts/catalog_broll.py` 扫描 `空镜/` 生成全片 5×5 带文件名与时长的缩略表（`broll_00.jpg...`），快速标记观众反应特写、嘉宾倾听交互、全景俯拍与监视器镜头，支撑 `ASL <= 3.0s` 的高频切镜节奏。
- **真实人物/知名历史赛事（必须实拍录像或高清图）**：若有现场或版权赛事录像片段优先采用动态视频；仅在静图补位时采用权威高清实拍原图并裁除角标。严禁 AI 伪造著名运动员正脸与历史赛场新闻照。
- **抽象隐喻/氛围过渡（使用 `image-generator`）**：通过精确正反向提示词生成 16:9 纪实风格图像，明确禁止文字、LOGO、水印以及与核心话题无关的其他领域物品/运动器械，生成后一律先用 `read_file` 人工视觉实审再入库。
