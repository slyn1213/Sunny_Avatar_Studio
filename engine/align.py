"""Optional offline Mandarin timing. Run only with an explicit local model."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import wave


def offline(*args, **kwargs):
    raise RuntimeError("Alignment must run offline")


def main():
    os.environ.update(MODELSCOPE_OFFLINE="1", HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="")
    socket.socket.connect = socket.create_connection = offline
    config = json.loads(Path(os.environ["SAS_SETTINGS"]).read_text("utf-8-sig"))["alignment"]
    if config.get("lib"):
        sys.path.insert(0, config["lib"])
    from funasr import AutoModel
    import torch
    from pypinyin import lazy_pinyin, Style

    torch.set_num_threads(2)
    model = AutoModel(model=str(Path(config["model"]).resolve(strict=True)),
                      device="cpu", disable_update=True, trust_remote_code=False)
    wav = Path("voice.wav")
    with wave.open(str(wav)) as f:
        duration = f.getnframes() * 1000 / f.getframerate()
    subprocess.run(["ffmpeg", "-v", "error", "-n", "-nostdin", "-i", str(wav),
                    "-ac", "1", "-ar", "16000", "align.wav"], check=True)
    chars = Path("align.txt").read_text("utf8")
    out = model.generate(input=("align.wav","align.txt"), data_type=("sound","text"))[0]
    if "".join(out["text"].split()) != chars:
        raise ValueError("对齐文本与原稿不一致。")
    initials = lazy_pinyin(chars, style=Style.INITIALS, strict=False)
    marks = []
    last = 0
    for ch, timing, onset in zip(chars, out["timestamp"], initials, strict=True):
        start, end = map(int,timing)
        if not last <= start < end <= duration+40:
            raise ValueError("逐字时间超出配音范围或有重叠。")
        marks.append(dict(char=ch, ms=[start,end], initial=onset))
        last = end
    record = dict(sha256=hashlib.sha256(wav.read_bytes()).hexdigest(), marks=marks)
    Path("timing.json").write_text(json.dumps(record,ensure_ascii=False), "utf8")


if __name__ == "__main__":
    main()
