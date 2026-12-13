# Sunny Avatar Studio

简体中文 · [English](README.en.md) · [项目主页](https://slyn1213.github.io/Sunny_Avatar_Studio/) · [下载 Windows 预览版](https://github.com/slyn1213/Sunny_Avatar_Studio/releases/download/v0.1.0-preview.4/Sunny_Avatar_Studio-v0.1.0-preview.4.zip)

用一段自己的原声录像，做一条新的中文口播。可以先听配音，再选竖屏全景或半身近景，导出 MP4 和 WAV。每次改稿会保留上一条作品。

## 用编程助手配置环境

已安装 Python 3.11 和 Python Launcher 时，可以先双击 `Start.cmd`，再打开「设置 → 安装环境」。先把解压后的项目文件夹打开在你要用的编程助手里，再点对应按钮。也可以先查看提示词，点「仅复制」自行粘贴。

- Codex、Antigravity 和 Claude Code 会尝试打开带有安装提示词的新对话。Claude Code 使用 Claude 桌面版的 Code 页面。
- DSH（DeepSeek Harness）和 WB（WorkBuddy）打开后，在空白对话框按 Ctrl+V。其他应用没有自动填入时，也可以这样做。
- 提示词只包含通用安装步骤。工作台不替你发送消息。请核对目标应用、目录和提示词后再发送。应用未安装、系统未注册打开方式或浏览器禁用剪贴板时，可展开提示词手动复制。

## 第一次安装

目前面向 Windows 11。需要 64 位 Python 3.11 和 Python Launcher、能从命令行调用的 FFmpeg 与 ffprobe，以及支持 CUDA 12.4 和 BF16 的 NVIDIA 显卡。配音开始前会检查可用显存，低于 8300 MiB 时停止。人物建档和口型合成使用 CPU。

1. 解压到普通目录，双击 `Install.cmd`。它会联网安装两个独立的 Python 环境，已有的自定义环境会保留。为安装包、模型和视频预留空间。
2. 下载下表的文件，按表中位置放好。已有模型可以直接改 `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community\settings.json` 里的 `qwen` 和 `encoder`。路径可用正斜杠。
3. 双击 `Start.cmd`，浏览器会打开 [本地工作台](http://127.0.0.1:8765/)。点右上角查看组件。使用期间请保留启动窗口，换过配置后关闭窗口再启动。

| 文件 | 默认位置 |
| --- | --- |
| [Qwen3-TTS 1.7B Base 完整仓库](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base/tree/main)，含 speech_tokenizer | `C:/ComfyUI-Models/tts/Qwen3-TTS-12Hz-1.7B-Base/` |
| [中文 wav2vec2 FP16](https://huggingface.co/Kijai/wav2vec2_safetensors/blob/main/wav2vec2-chinese-base_fp16.safetensors) | `C:/ComfyUI-Models/audio_encoders/wav2vec2-chinese-base_fp16.safetensors` |

编码器文件 SHA-256 为 `000813e441020f18cff844c969d2d5d4adc2a5ce46b2db1f23950b05d88805b4`。程序离线读取模型。请选 Base 配音模型。

## 做第一条短片

1. **选录像**　找一段 45 至 90 秒的 9:16 单人正脸口播。用已转正的 MP4 或 MOV，文件不超过 2 GB。选没有字幕、配乐和切镜的原片。直接印在画面上的旧字幕也会留在新视频里。第 10 至 25 秒用来出镜，第 26 秒后至少要有连续 10 秒清晰正脸。
2. **建人物**　点「选择视频」，也可以直接拖入录像。检查预览，填好名字和取音时间，再点「创建数字人」。从一句话开始的位置取音，后面留足七秒。程序只分析前 90 秒。第一次配音时先听这段原声，按听到的内容填写逐字稿。
3. **写口播**　先试一句「先把杯口擦干净，再看看光从哪边来。」点「生成配音」，听完再决定要不要改。一次可输入 120 个字，实际出片以配音时长为准，每段 1 至 14.72 秒。长稿请分句。
4. **选镜头**　竖屏全景保留拍摄构图，半身近景裁出画面中段。点「生成视频」，回听开头、停顿和结尾，检查口型后点「导出视频」。作品库可以重新打开已生成的短片。

## 文件与恢复

- 录像副本、参考音频、个人参数和作品在 `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community` 下，分别查看 `people` 和 `jobs`。草稿按资料库存放在当前浏览器。首次启动使用独立的空资料库。不要公开数据目录、运行日志或自己的配置。
- 合成失败时，打开最近任务的 `result.json` 和 `run.log`。配音成功后可从作品库再选镜头，重新生成。重新启动不会自动续跑被中断的训练。建档时选错原声或逐字稿，请重新建人物。
- 人物用 25 帧每秒的实拍底片，配音用 24 kHz 单声道。程序从个人口型库选取嘴形，局部融合。遮挡、侧脸和过快的语速都会影响匹配。不同句子沿用同一段身体动作。
- 只在本人电脑上使用，服务监听 127.0.0.1。只导入本人或已取得许可的录像与声音。请勿把服务映射到公网。
- 源代码按 MIT 许可提供。依赖、外部权重及用户素材适用各自的使用条件。仓库不含模型、预设人物或私人场景。

开发检查可运行 `py -3.11 -B -X utf8 -m unittest discover -s tests`。命令行启动可用 `py -3.11 -B -X utf8 app.py --no-open`。
