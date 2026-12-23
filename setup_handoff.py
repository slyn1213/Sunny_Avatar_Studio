"""Local application handoff. Only predefined, non-submitting actions are allowed."""
import os
from urllib.parse import quote

PROMPT = (
    "请在 Windows 安装并验证 Sunny_Avatar_Studio v0.2.0。先找 README.md、Install.cmd 和 install.py，找不到就问我解压目录。\n"
    "检查 Python 3.11、py、FFmpeg、ffprobe 和 NVIDIA 显存。按 README 复用配置，缺依赖用 Install.cmd 装到独立环境；如需 3DGS 引擎再运行 install.py --gnm3dgs。\n"
    "核对 Qwen3-TTS 1.7B Base 和中文 wav2vec2（3DGS 另核 gnm_head.npz 与 hubert-large-ll60k）。缺模型先报来源、大小和位置，等我确认再下载。不读传私人素材，不改全局环境。\n"
    "运行 py -3.11 -B -X utf8 -m unittest discover -s tests，再用 Start.cmd 打开工作台，核对设置里的组件。告诉我哪些可用、还缺什么、从哪里启动。"
)

# Never accept a URL, executable path, prompt or command from the browser.
TARGETS = {
    "codex": ("codex://threads/new?prompt=", True),
    "antigravity": ("antigravity://open?prompt=", True),
    "dsh": ("dsh://open", False),
    "wb": ("workbuddy://", False),
    "claude": ("claude://code/new?q=", True),
}

def uri_for(target):
    if not isinstance(target, str) or target not in TARGETS:
        raise ValueError("请选择列表中的应用。")
    base, draft = TARGETS[target]
    return base + (quote(PROMPT, safe="") if draft else "")

def registered(scheme):
    if os.name != "nt":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme) as key:
            winreg.QueryValueEx(key, "URL Protocol")
        return True
    except OSError:
        return False

def launch(target):
    uri = uri_for(target)
    if not registered(uri.partition(":")[0]):
        return {"result": "unavailable"}
    try:
        os.startfile(uri)
    except OSError:
        return {"result": "failed"}
    # Shell acceptance is not proof that the client opened or inserted the draft.
    return {"result": "draft_requested" if TARGETS[target][1] else "open_requested"}
