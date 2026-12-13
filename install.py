"""Windows setup for a new installation. Does not fetch models."""
import json, os, shutil, subprocess, sys
from pathlib import Path

def invoke(*args):
    subprocess.run([str(a) for a in args],check=True)

def main():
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
    for name,(key,_,_) in specs.items():
        if Path(settings[key]).resolve()!=(dest/name/'Scripts/python.exe').resolve():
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
    print('环境已安装。请按 README 放好模型，然后双击 Start.cmd。')
    print(CFG)

if __name__=='__main__':
    main()
