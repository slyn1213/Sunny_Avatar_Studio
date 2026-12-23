# Sunny Avatar Studio

[简体中文](README.md) · English · [Project page](https://slyn1213.github.io/Sunny_Avatar_Studio/?lang=en) · [Download Windows v0.2.0](https://github.com/slyn1213/Sunny_Avatar_Studio/releases/download/v0.2.0/Sunny_Avatar_Studio-v0.2.0.zip)

Create a new Mandarin talking-head clip locally on Windows 11 from a single vertical recording of yourself. **v0.2.0** introduces the local **GNM-Rigged 3DGS + Dual-Encoder Audio2GNM** 3D lower-face and oral-cavity rendering engine (100% real upper-face, eyes, and glasses preserved on 1080p plates) alongside the lightweight CPU mouth-atlas fallback. Audition cloned voice first, pick framing, and export MP4 and WAV.

## Guided setup with a coding assistant

When 64-bit Python 3.11 and the Python Launcher (`py`) are installed, double-click `Start.cmd` and open Settings -> Install environment. Open the unpacked project folder in your coding assistant first, then click the matching button. You can also inspect the prompt and click Copy only to paste it yourself.

- Codex, Antigravity, and Claude Code try to open a new thread prefilled with the setup prompt. Claude Code opens the Code view in the Claude desktop app.
- For DSH (DeepSeek Harness) and WB (WorkBuddy), press `Ctrl+V` in a blank thread after the app opens. Use the same fallback if another client opens without prefilling the box.
- The prompt contains generic setup steps only. The workbench never sends messages on your behalf. Review the target app, working directory, and prompt text before sending. If an app is not installed, its URI scheme is unregistered, or clipboard access is blocked, expand the prompt and copy it manually.

## First-time installation

Targets Windows 11. Requires 64-bit Python 3.11 with the Python Launcher (`py`), `ffmpeg` and `ffprobe` on `PATH`, and an NVIDIA GPU supporting CUDA 12.4 and BF16. Before voice synthesis starts, the worker checks free VRAM and stops below 8300 MiB. Profile creation and lip synthesis run on CPU.

1. Unpack the project to a normal folder and double-click `Install.cmd`. It downloads and creates two separate Python virtual environments (`runtime/face` on CPU, `runtime/voice` on CUDA 12.4) while leaving any existing custom environment untouched. Leave enough disk space for packages, weights, and rendered clips.
2. Download the two models listed below and place them at the default paths. If you already keep these weights elsewhere, edit `qwen` and `encoder` in `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community\settings.json` (forward slashes are supported).
3. Double-click `Start.cmd`. Your browser opens the local workbench at `http://127.0.0.1:8765/`. Check the five components in the top-right Settings menu. Keep the launcher window open while using the app, and close and reopen it after changing configuration.

| File | Default path |
| --- | --- |
| [Qwen3-TTS 1.7B Base full repo](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base/tree/main), including `speech_tokenizer` | `C:/ComfyUI-Models/tts/Qwen3-TTS-12Hz-1.7B-Base/` |
| [Chinese wav2vec2 FP16](https://huggingface.co/Kijai/wav2vec2_safetensors/blob/main/wav2vec2-chinese-base_fp16.safetensors) | `C:/ComfyUI-Models/audio_encoders/wav2vec2-chinese-base_fp16.safetensors` |

The encoder SHA-256 checksum is `000813e441020f18cff844c969d2d5d4adc2a5ce46b2db1f23950b05d88805b4`. Both models load offline. Use the Base voice model.

## Create your first clip

1. **Pick footage.** Prepare a 45 to 90 second upright 9:16 single-speaker frontal clip in MP4 or MOV under 2 GB. Avoid hardcoded subtitles, background music, and cuts, because text burned into the frame remains in the rendered video. Seconds 10 to 25 serve as the display plate, and at least 10 continuous seconds of clean frontal face are required after second 26.
2. **Create a profile.** Click Select video or drag the clip into the window. Check the preview, fill in a name and voice sample start time (at the start of a sentence with 7 clean seconds following it), then click Create avatar. Only the first 90 seconds are analyzed. Before the first voice synthesis, listen to the extracted sample and type its exact transcript.
3. **Write and audition a line.** Try a short sentence first and click Generate voice to listen before rendering video. Each take allows up to 120 characters, and output duration follows the synthesized audio (1 to 14.72 seconds). Split longer scripts by sentence.
4. **Pick framing and export.** Full portrait (`720x1280`) keeps the full vertical shot, while Half-body close-up (`720x694`) crops the middle section. Click Generate video, check the opening, pauses, and ending, then export MP4 and WAV. Earlier clips can be reopened from the Library.

## Update lip movement on an existing clip

Open a saved clip and select **更新口型** (Update lip movement). The studio verifies the voice and profile assets. If rendering code or alignment settings have changed, it renders new frames with the same audio. Export the previous version first if you want to keep a separate copy.

If a recording is missing or damaged, click 重新配音 to regenerate the same script. After a voice setup change, an intact previous take can still be exported or used to update the lip movement of its saved video. Choose 重新配音 to try a new voice take. Previous works remain in the library.

### Mandarin timing

If lips stay open on short b, p or m sounds, check the label next to the video dimensions. Audio cues (按声音判断) can miss brief closures. You can keep the voice take and update the video with syllable timing.

1. Place the optional [fa-zh model](https://modelscope.cn/models/iic/speech_timestamp_prediction-v1-16k-offline/files) from a trusted source in `C:/ComfyUI-Models/alignment/fa-zh/`. Include `model.pt`, `am.mvn`, `config.yaml`, `configuration.json`, `tokens.json` and `seg_dict`. For a custom model root, keep `alignment` alongside `tts`.
2. A standard installation installs the timing dependencies online when all six local files are present. For an existing standard installation, close the studio and run `py -3.11 -B -X utf8 install.py --alignment` in the project folder. The installer never downloads weights. Without the model, audio cues are still available.
3. Restart the studio, check Settings and open a saved take. Click 更新口型 and look for 逐字对齐 beside the video dimensions. Scripts with digits or Latin letters use audio cues. To align them, spell out their spoken forms in Chinese before making the voice take.

If you already have FunASR 1.4.16, pypinyin 0.54.0 and local fa-zh weights, merge the following field into your library's `settings.json`. Keep the other fields, substitute your own paths and restart the studio.

```json
{
  "alignment": {
    "python": "C:/Tools/Speech/Scripts/python.exe",
    "model": "C:/Models/fa-zh"
  }
}
```

This option looks for lip closures near the aligned Mandarin initials b, p and m. During pauses, it prefers closed lips from quiet sections of the source recording. If the video shows 闭唇素材不足, there were too few closed-mouth poses to apply the timing cues. Try a recording with natural pauses after the first 26 seconds.

If alignment fails, check the paths and all six files. To disable it, set `alignment` to `null` and restart. You can reuse the voice take.

## v0.2.0 GNM-Rigged 3DGS Engine (Optional GPU 3D Renderer)

On an NVIDIA CUDA 12.4 GPU (12 GB+ VRAM recommended), v0.2.0 adds a local **GNM-Rigged 3DGS + Audio2GNM** engine that reconstructs the lower face, lips, teeth, tongue, and chin shading in 3D Gaussian space and composites seamlessly onto the native 1080p camera plate for arbitrary-length Mandarin WAV audio.

1. Run `py -3.11 -B -X utf8 install.py --gnm3dgs` to create an isolated `runtime/gnm3dgs` CUDA 12.4 environment (leaves `face`/`voice` untouched and downloads no weights).
2. Place `gnm_head.npz` and `hubert-large-ll60k` locally, then add `gnm3dgs` and `lead_silence_ms: 100` (recommended so sentence-initial plosives open cleanly) to `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community\settings.json`.
3. You can also invoke `python -m engine.gnm3dgs.pipeline render --audio <wav> --out <mp4> --person-dir <profile> [--crop-1080x1040]` directly from the CLI.

## Files, recovery, and limits

- Source copies, reference audio, trained parameters, and outputs live under `%LOCALAPPDATA%\Sunny_Avatar_Studio_Community` in `people` and `jobs`. Drafts are stored per library in the current browser. First launch opens an empty community library. Do not publish your data directory, logs, or `settings.json`.
- When synthesis fails, inspect `result.json` and `run.log` inside the latest job directory. Once audio succeeds, you can switch framing from the Library and render again without regenerating voice. Interrupted profile creation does not auto-resume. If the wrong reference audio or transcript was saved, create a new profile.
- Profiles use a 25 fps real-camera plate and 24 kHz mono audio. The renderer checks speech transitions against personal lip predictions and selects mouth shapes from your footage. Different lines reuse the same body motion.
- Preview 5 picks one continuous shot between seconds 10 and 25, favoring reliable tracking and quiet chin movement. Different durations can select different starting frames. The top and bottom of the portrait follow that same shot.
- The renderer favors continuous recorded motion when the lips close and reopen. It adjusts the chin locally and skips that adjustment when tracking is unreliable. It checks for zero pixel changes outside the combined lip and chin regions before encoding. High collars, hands and side views can still affect tracking. Try one line first and check fast syllables, pauses and collar edges before exporting.
- Run locally on your own machine only. The server binds to `127.0.0.1`; do not expose it to a public network. Only import footage and voices that belong to you or have explicit consent.
- Source code is provided under the MIT License. Dependencies, external model weights, and user media remain subject to their own terms. This repository contains no models, preset faces, or private scenes.

Run local unit tests with `py -3.11 -B -X utf8 -m unittest discover -s tests`. Start headless from the terminal with `py -3.11 -B -X utf8 app.py --no-open`.
