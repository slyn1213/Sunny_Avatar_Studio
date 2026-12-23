"""Windows setup for a new installation. Does not fetch models."""
import argparse, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

def invoke(*args):
    subprocess.run([str(a) for a in args],check=True)

def standard_settings(settings, dest):
    for name,key in (('face','python'),('voice','tts_python')):
        value=settings.get(key)
        if not isinstance(value,str) or not value or Path(value).resolve()!=(dest/name/'Scripts/python.exe').resolve():
            return False
    # A library override also makes this a custom installation.
    return not any(settings.get(key) for key in ('lib','face_lib','qwen_lib'))


def verify_alignment(python, model):
    """Load local weights on CPU in a fresh process with network disabled."""
    code='''
import os, socket, sys
os.environ.update(MODELSCOPE_OFFLINE='1', HF_HUB_OFFLINE='1', CUDA_VISIBLE_DEVICES='')
def offline(*args, **kwargs):
    raise RuntimeError('Alignment verification must run offline')
socket.socket.connect = socket.socket.connect_ex = socket.create_connection = offline
from funasr import AutoModel
from pypinyin import lazy_pinyin
import torch, torchaudio
torch.set_num_threads(2)
AutoModel(model=sys.argv[1], device='cpu', disable_update=True, trust_remote_code=False)
assert lazy_pinyin('中文') == ['zhong', 'wen']
'''
    # Isolated mode ignores user libraries; a temporary working directory also
    # keeps import/model-loader side effects out of the source and model folders.
    with tempfile.TemporaryDirectory(prefix='sunny-alignment-check-') as work:
        subprocess.run([str(python),'-I','-B','-X','utf8','-c',code,str(model)],
                       check=True,timeout=180,cwd=work)


def install_alignment(settings, config, dest):
    """Opt in only an untouched standard installation with complete local weights."""
    from studio import ALIGNMENT_FILES
    if 'alignment' in settings:
        print('已保留现有 alignment 设置（包括显式 null）。')
        return False
    if not standard_settings(settings,dest):
        raise SystemExit(f'已有自定义环境，对齐补装已停止。配置位置 {config}')
    qwen=settings.get('qwen')
    if not isinstance(qwen,str) or not qwen:
        print('未配置本地模型根目录，跳过对齐组件。')
        return False
    model=Path(qwen).resolve().parent.parent/'alignment/fa-zh'
    if not all((model/name).is_file() and (model/name).stat().st_size>0 for name in ALIGNMENT_FILES):
        print(f'本地对齐模型不完整，跳过对齐组件；不会下载权重：{model}')
        return False
    python=dest/'face/Scripts/python.exe'
    if not python.is_file():
        raise SystemExit('请先运行 Install.cmd 完成标准安装，再补装对齐组件。')
    original=config.read_bytes()
    # Refuse stale callers as well as changes made during dependency installation.
    if json.loads(original.decode('utf-8-sig'))!=settings:
        raise SystemExit('配置已变化，请重新运行安装。')
    pip=[python,'-m','pip','install','--disable-pip-version-check']
    constraints=Path(__file__).parent/'requirements/face.txt'
    invoke(*pip,'torchaudio==2.7.1','--index-url','https://download.pytorch.org/whl/cpu','-c',constraints)
    invoke(*pip,'funasr==1.4.16','pypinyin==0.54.0','-c',constraints)
    invoke(python,'-m','pip','check')
    verify_alignment(python,model)
    if config.read_bytes()!=original:
        raise SystemExit('安装期间配置已变化，已保留现有配置；请重新检查。')
    updated=dict(settings,alignment=dict(python=str(python),model=str(model)))
    # Replace only after all checks pass; preserve every unrelated setting.
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=config.parent,
                                     prefix='settings-alignment-',suffix='.tmp',delete=False) as output:
        pending=Path(output.name)
        json.dump(updated,output,ensure_ascii=False,indent=2)
    try:
        if config.read_bytes()!=original:
            raise SystemExit('配置已变化，已保留现有配置。')
        pending.replace(config)
    finally:
        pending.unlink(missing_ok=True)
    print('对齐组件已安装，CPU 离线模型核验通过；alignment 已写入设置。')
    return True


def install_gnm3dgs(settings, config, dest):
    """Install the isolated CUDA 12.4 GNM-Rigged 3DGS environment without fetching weights."""
    env=dest/'gnm3dgs'
    python=env/'Scripts/python.exe'
    if not python.is_file():
        invoke(sys.executable,'-m','venv',env)
    pip=[python,'-m','pip','install','--disable-pip-version-check']
    invoke(*pip,'torch==2.4.1','torchaudio==2.4.1','--index-url','https://download.pytorch.org/whl/cu124')
    invoke(*pip,'-r',Path(__file__).parent/'requirements/gnm3dgs.txt')
    invoke(python,'-m','pip','check')
    print(f'GNM-3DGS 独立环境已安装：{python}')
    print('请按 README.md 准备 gnm_head.npz 与 hubert-large-ll60k，并在 settings.json 中填写 gnm3dgs 配置项。')
    return True


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--alignment',action='store_true',help='仅为已有标准安装补装本地对齐组件')
    parser.add_argument('--gnm3dgs',action='store_true',help='安装 v0.2.0 可选 GNM-Rigged 3DGS GPU 独立环境（不下载模型权重）')
    args=parser.parse_args(argv)
    if os.name!='nt' or sys.version_info[:2]!=(3,11):
        raise SystemExit('请安装 Windows 版 Python 3.11。')
    for tool in ('ffmpeg','ffprobe'):
        if not shutil.which(tool):
            raise SystemExit(f'请先将 {tool} 加到 PATH。')
    os.environ.pop('SAS_EXPLICIT_HOME',None)
    from studio import DATA,CFG
    settings=json.loads(CFG.read_text('utf-8-sig'))
    specs={
      'face':('python','cpu',['torch==2.7.1']),
      'voice':('tts_python','cu124',['torch==2.6.0','torchaudio==2.6.0'])
    }
    dest=DATA/'runtime'
    if args.gnm3dgs:
        install_gnm3dgs(settings,CFG,dest)
        return
    if args.alignment:
        install_alignment(settings,CFG,dest)
        return
    if not standard_settings(settings,dest):
        raise SystemExit(f'已有自定义环境，安装已停止。配置位置 {CFG}')
    for name,(_,channel,packages) in specs.items():
        env=dest/name
        python=env/'Scripts/python.exe'
        if not python.is_file():
            invoke(sys.executable,'-m','venv',env)
        pip=[python,'-m','pip','install','--disable-pip-version-check']
        invoke(*pip,*packages,'--index-url','https://download.pytorch.org/whl/'+channel)
        invoke(*pip,'-r',Path(__file__).parent/'requirements'/(name+'.txt'))
        invoke(python,'-m','pip','check')
    install_alignment(settings,CFG,dest)
    print('环境已安装。请按 README 放好模型，然后双击 Start.cmd。')
    print(CFG)

if __name__=='__main__':
    main()
