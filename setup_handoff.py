"""Local application handoff. Only predefined, non-submitting actions are allowed."""
import os
from urllib.parse import quote

PROMPT = (
    "请在 Windows 上帮我安装并验证 Sunny_Avatar_Studio。先在当前项目中找到 README.md、Install.cmd 和 install.py，找不到就问我解压目录。\n"
    "检查 Python 3.11、py 启动器、FFmpeg、ffprobe、NVIDIA 显卡和可用显存。按 README 复用已有环境，缺少依赖时用 Install.cmd 安装到独立环境，保留现有配置。\n"
    "检查 Qwen3-TTS 1.7B Base 和中文 wav2vec2 编码器。缺模型先说明来源、大小和位置，等我确认再下载。不要读取或上传私人素材，不改全局环境，不重启已有服务。\n"
    "运行 py -3.11 -B -X utf8 -m unittest discover -s tests，再用 Start.cmd 打开工作台，核对设置里的组件。告诉我哪些已可用、还缺什么、从哪里启动。"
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
