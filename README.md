# Sunny Avatar Studio

简体中文 · [English](README.en.md) · [项目主页](https://slyn1213.github.io/Sunny_Avatar_Studio/) · [下载 Windows v0.2.0](https://github.com/slyn1213/Sunny_Avatar_Studio/releases/download/v0.2.0/Sunny_Avatar_Studio-v0.2.0.zip)

用一段自己的原声录像，在 Windows 本地做一条新的中文口播。v0.2.0 新增 **GNM-Rigged 3DGS + 双编码器 Audio2GNM** 本地 3D 口型渲染引擎（嘴唇、牙齿、舌腔与下巴光影原生 3D 高斯重建，上半脸与眼镜 100% 实拍保真），同时保留轻量 CPU 口型库引擎作为兼容方案。先听配音，再选竖屏全景或半身近景，导出 MP4 和 WAV，每次改稿保留历史作品。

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

## 更新已有视频的口型

从作品库打开视频，点「更新口型」。程序会核对配音和人物素材。合成代码或对齐设置有变化时，程序会沿用这段配音重新生成画面。要保留旧版的导出入口，请先将旧视频另存。

配音文件丢失或损坏时，直接点「重新配音」，不用改稿。换过配音环境后，如果原音频仍然完好，可以继续导出，或点「更新口型」沿用这条原声。需要试新声音时再点「重新配音」。旧作品仍在作品库里。

### 中文逐字对齐

如果说「拍」「门」「旁」时嘴唇没有合上，先看视频尺寸旁的标记。「按声音判断」容易漏掉短促的闭唇动作。可以保留配音，用逐字模式重新生成画面。

1. 如需逐字对齐，把可信来源的 [fa-zh 模型](https://modelscope.cn/models/iic/speech_timestamp_prediction-v1-16k-offline/files) 放在 `C:/ComfyUI-Models/alignment/fa-zh/`。目录中应有 `model.pt`、`am.mvn`、`config.yaml`、`configuration.json`、`tokens.json` 和 `seg_dict`。如果改过模型库位置，请把 `alignment` 和 `tts` 放在同一级。
2. 初次安装时，标准安装程序找到完整模型后会联网安装对齐依赖。已有标准环境的用户，关闭工作台后在项目目录运行 `py -3.11 -B -X utf8 install.py --alignment`。程序不下载模型。未放入模型仍能按声音生成。
3. 重启工作台，在设置中查看口型配置。打开作品，点「更新口型」，再看视频尺寸旁是否显示「逐字对齐」。包含数字、字母的稿件会按声音判断。要用逐字模式，请先把数字等改成实际读法再配音。

如果电脑上已经有 FunASR 1.4.16、pypinyin 0.54.0 和本地 fa-zh 模型，可以在资料库的 `settings.json` 中加入以下字段。把路径换成本机的实际位置，保留原来的其他字段，重新打开工作台。

```json
{
  "alignment": {
    "python": "C:/Tools/Speech/Scripts/python.exe",
    "model": "C:/Models/fa-zh"
  }
}
```

逐字模式会按配音中的起音位置，为 b、p、m 寻找闭唇画面。有停顿时，程序会优先选用本人原声也安静的闭唇动作。若视频旁显示「闭唇素材不足」，说明本段未能用上逐字闭唇。请换一段第 26 秒后包含自然停顿的录像建档。

对齐失败时请检查路径和六份模型文件。要关闭逐字对齐，把 `alignment` 的值改为 `null` 后重启。原配音可以继续用。

## v0.2.0 GNM-Rigged 3DGS 引擎（可选 GPU 3D 渲染）

如果本机配有 NVIDIA CUDA 12.4 显卡（建议 12 GB 以上显存），可以启用 v0.2.0 新增的 **GNM-Rigged 3DGS + Audio2GNM** 引擎，直接以 3D 高斯点云重建下半脸与口腔，并通过非预乘内缩无痕合成回原生 1080p 实拍底片，任意时长中文 WAV 均可驱动。

1. 在项目目录运行 `py -3.11 -B -X utf8 install.py --gnm3dgs`，会在独立虚拟环境 `runtime/gnm3dgs` 安装 PyTorch CUDA 12.4、`gsplat` 等依赖（不改动原有 `face`/`voice` 环境，也不下载权重）。
2. 将以下两个本地模型放到指定位置：
   - **GNM v4 Head**：`C:/ComfyUI-Models/GNM/gnm-v4/v4_0/gnm_head.npz`
   - **HuBERT-Large (ll60k)**：`C:/ComfyUI-Models/tbdub-v1.1-student/hubert-large-ll60k/`
3. 在 `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community\settings.json` 中合并 `gnm3dgs` 与 `lead_silence_ms`（建议 `100`，避免句首双唇音爆破起音被截断）：

```json
{
  "lead_silence_ms": 100,
  "gnm3dgs": {
    "python": "%LOCALAPPDATA%/Sunny_Avatar_Studio_Community/runtime/gnm3dgs/Scripts/python.exe",
    "gnm_head": "C:/ComfyUI-Models/GNM/gnm-v4/v4_0/gnm_head.npz",
    "hubert": "C:/ComfyUI-Models/tbdub-v1.1-student/hubert-large-ll60k"
  }
}
```

命令行也可直接调用 `engine.gnm3dgs.pipeline render --audio <配音.wav> --out <输出.mp4> --person-dir <人物目录> [--crop-1080x1040]`。人物目录下存在 `model/gnm3dgs/` 四件套时，工作台自动切换到 GNM-3DGS 渲染；否则自动沿用轻量 CPU 口型引擎。

## 文件与恢复

- 录像副本、参考音频、个人参数和作品在 `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community` 下，分别查看 `people` 和 `jobs`。草稿按资料库存放在当前浏览器。首次启动使用独立的空资料库。不要公开数据目录、运行日志或自己的配置。
- 合成失败时，打开最近任务的 `result.json` 和 `run.log`。配音成功后可从作品库再选镜头，重新生成。重新启动不会自动续跑被中断的训练。建档时选错原声或逐字稿，请重新建人物。
- 人物用 25 帧每秒的实拍底片，配音用 24 kHz 单声道。程序从本人的录像中选取嘴形，结合声音变化判断短促的闭唇动作。不同句子会沿用同一段身体动作。
- Preview 5 在原片第 10 到 25 秒内选取一段连续画面，优先使用下巴跟踪稳定、动作较小的部分。不同长度的配音可能从不同帧开始。竖屏画面的上下部分也从同一帧开始。
- 闭唇到重新张嘴时优先沿用连续实拍动作。下巴只做局部调整，跟踪不稳时跳过。编码前逐帧核对嘴唇和下巴处理范围之外的像素。高领、手部遮挡和侧脸仍会影响跟踪。建议先试一句，留意连读、停顿和衣领边缘，再决定是否导出。
- 只在本人电脑上使用，服务监听 127.0.0.1。只导入本人或已取得许可的录像与声音。请勿把服务映射到公网。
- 源代码按 MIT 许可提供。依赖、外部权重及用户素材适用各自的使用条件。仓库不含模型、预设人物或私人场景。

开发检查可运行 `py -3.11 -B -X utf8 -m unittest discover -s tests`。命令行启动可用 `py -3.11 -B -X utf8 app.py --no-open`。
