'use strict';

(function () {
  const cfg = Object.assign(
    {
      githubOwner: '',
      githubRepo: 'Sunny_Avatar_Studio',
      releaseTag: 'v0.2.0',
      releaseAssetName: 'Sunny_Avatar_Studio-v0.2.0.zip',
      defaultBranch: 'main',
      defaultLang: 'auto',
      defaultTheme: 'light',
      demoVideoUrl: ''
    },
    window.SUNNY_RELEASE_CONFIG || {}
  );

  const REAL_SETUP_PROMPT =
    '请在 Windows 安装并验证 Sunny_Avatar_Studio v0.2.0。先找 README.md、Install.cmd 和 install.py，找不到就问我解压目录。\n' +
    '检查 Python 3.11、py、FFmpeg、ffprobe 和 NVIDIA 显存。按 README 复用配置，缺依赖用 Install.cmd 装到独立环境；如需 3DGS 引擎再运行 install.py --gnm3dgs。\n' +
    '核对 Qwen3-TTS 1.7B Base 和中文 wav2vec2（3DGS 另核 gnm_head.npz 与 hubert-large-ll60k）。缺模型先报来源、大小和位置，等我确认再下载。不读传私人素材，不改全局环境。\n' +
    '运行 py -3.11 -B -X utf8 -m unittest discover -s tests，再用 Start.cmd 打开工作台，核对设置里的组件。告诉我哪些可用、还缺什么、从哪里启动。';

  const I18N = {
    zh: {
      pageTitle: 'Sunny Avatar Studio | 本地中文口播数字人工作台',
      pageDesc:
        '用一段 45 至 90 秒的本人竖屏原声录像，在 Windows 本地制作中文口播数字人。先试听 Qwen3-TTS 克隆配音，再在 CPU 端从个人口型库局部融合嘴形，导出 MP4 和 WAV。',
      a11y: {
        skip: '跳到正文',
        themeToggle: '切换浅色或深色外观',
        playDemo: '播放示意',
        scrubDemo: '进度',
        listenWave: '试听波形'
      },
      common: {
        copy: '复制',
        copied: '已复制到剪贴板',
        copyFail: '浏览器阻止了剪贴板访问，请手动选中复制',
        repoPending: '仓库地址将在发布后自动生效，先查看下方安装说明'
      },
      nav: {
        preview: '界面',
        how: '工作原理',
        workflow: '使用步骤',
        setup: '安装与模型',
        limits: '限制与边界',
        faq: '常见问题',
        download: '下载'
      },
      hero: {
        metaLocal: '本机 127.0.0.1 离线运行',
        title: '用一段自己的原声录像，在本地做一条新的中文口播',
        subtitle:
          'Sunny Avatar Studio v0.2.0 将配音与口型渲染解耦：本地 Qwen3-TTS 克隆原声，新增 GNM-Rigged 3DGS + 双编码器 Audio2GNM 3D 下半脸高斯渲染管线（同时保留轻量 CPU 口型库引擎），眼镜、眼神与上半脸 100% 实拍保真。先听配音，再选构图导出 MP4 和 WAV。',
        ctaDownload: `下载 ${cfg.releaseTag} (.zip)`,
        ctaGithub: '在 GitHub 查看源码',
        ctaSetup: '安装与模型说明'
      },
      cmd: {
        tabWin: '双击安装启动',
        tabCli: '命令行启动',
        tabTest: '运行测试'
      },
      preview: {
        tabDesk: '创作台',
        tabWelcome: '首次导入页',
        tabHandoff: '设置 · 编程助手安装',
        note: '页面内交互示意，真实配音与合成只在你本机执行',
        loopback: '仅监听 127.0.0.1',
        appStudio: '创作台',
        appLibrary: '作品库',
        appSettings: '设置 · 5 / 5',
        maskZero: '遮罩外像素差 = 0',
        framingPortrait: '竖屏全景',
        framingCloseup: '半身近景',
        inspectMask: '显示融合区域',
        hideMask: '隐藏融合区域',
        scriptLabel: '口播稿',
        preset0: 'README 例句',
        preset1: '短句口播',
        preset2: '带停顿句',
        voiceLabel: '配音',
        btnVoice: '模拟配音步骤',
        btnRender: '模拟合成步骤',
        counterTail: '单段最长 14.72 秒',
        statusIdle: '可切换「竖屏全景 / 半身近景」或点「显示融合区域」，查看构图和嘴唇贴片示意。下巴调整范围随实拍画面变化。',
        statusVoiceDone: '配音模拟完成（24 kHz 单声道 WAV）。在实际工作台里可先听配音、导出 WAV，再决定是否合成视频。',
        statusRenderDone: '合成模拟完成。点击播放可观察嘴唇开合随波形变化，打开「显示融合区域」可核对超椭圆边界。',
        voiceSteps: ['检查显卡空闲显存 (≥ 8300 MiB)…', '载入声音模型 (Qwen3-TTS 1.7B Base)…', '合成配音 (24 kHz 单声道 PCM)…'],
        renderStepsPortrait: ['对齐语音与画面 (wav2vec2 layer 6)…', '匹配口型并合成视频 (CPU 维特比选片)…', '还原竖屏构图 (y=220 回贴 25 fps 底片)…'],
        renderStepsCloseup: ['对齐语音与画面 (wav2vec2 layer 6)…', '匹配口型并合成视频 (CPU 维特比选片)…'],
        wTitle: '创建你的数字人',
        wDesc: '首次启动打开空资料库，支持直接拖入带原声的 9:16 竖屏录像。仓库不附带预设人物或私人素材。',
        hTitle: '安装环境',
        hDesc: '双击 Start.cmd 后打开「设置 → 安装环境」，点对应编程助手会自动复制通用安装提示词并尝试打开新对话。工作台不替你发送消息，也不写入私人路径。',
        hInspect: '查看内置提示词',
        hCollapse: '收起内置提示词',
        hCopy: '复制提示词',
        chk1: 'FFmpeg / ffprobe',
        chk2: '人像引擎 (CPU venv)',
        chk3: '声音引擎 (CUDA 12.4 venv)',
        chk4: '中文 wav2vec2 编码器',
        found: '已找到'
      },
      how: {
        title: '这个程序怎么工作',
        subtitle:
          '程序先根据配音推算嘴唇的开合，再从你的录像里挑出接近的嘴形。眼神、头部动作和背景来自原镜头。',
        p1Title: '嘴形和下巴分开处理',
        p1Desc:
          '程序把 192×116 像素的嘴形贴片调到与周围肤色接近，再柔化边缘。它会跟踪下巴，减轻原声留下的抖动。跟踪不稳时，这一帧保留原来的下巴。',
        p2Title: '短促闭唇和说话停顿',
        p2Desc:
          '读到“杯”“拍”这类字时，程序结合声音变化和个人口型预测，优先选用录像里的闭唇画面。连续 5 帧以上低于 −40 dBFS 时，嘴形会逐渐放松。',
        p3Title: '先听配音，一拍双构图',
        p3Desc:
          '配音和渲染解耦。Qwen3-TTS 先生成 24 kHz 单声道 WAV，试听通过再选「半身近景 720×694」或「竖屏全景 720×1280」。同一人物、文案和模型权重命中 SHA-256 缓存时直接复用，不重算。',
        p4Title: '本地回环与独立资料库',
        p4Desc:
          'HTTP 服务固定监听 127.0.0.1，校验本机 Host 与同源请求头，并开启严格 CSP。数据单独存放在社区资料库目录，离线读取本地权重，不连接外部云服务。',
        splitTitle: '单条原片的三段切分（25 fps，只分析前 90 秒）',
        segVal: '验证集（0–244 帧）',
        segPlate: '出镜底片（368 帧，不参与训练）',
        segTrain: '个人口型训练 + 嘴形贴片库（需连续 10 秒以上清晰正脸）'
      },
      arch: {
        s0Tab: '底片整理与面部跟踪',
        s1Tab: '个人口型训练与校准',
        s2Tab: '离线配音生成',
        s3Tab: '选片、闭口与回贴',
        stages: [
          {
            title: '01 · 底片整理与面部跟踪',
            desc: '导入的 9:16 视频会先统一转码为 720×1280、25 fps 的参考底片并附带 24 kHz 单声道音频（最多取前 90 秒），同时截取用户指定的 7 秒原声作为音色样本。MediaPipe FaceMesh 逐帧提取 468 个人脸关键点，过滤掉多人入镜、大幅侧脸与切镜帧，再检查第 10 至 25 秒出镜段全帧有效，且第 26 秒后存在连续 10 秒以上清晰正脸。',
            kv: [
              ['主要源码', 'engine/capture.py, engine/worker.py'],
              ['运行设备', 'CPU + FFmpeg'],
              ['规范规格', '720×1280 · 25 fps · 最多 90 s'],
              ['切镜过滤', '相邻低分灰度差 > 22 前后屏蔽 4 帧']
            ]
          },
          {
            title: '02 · 个人口型训练与分位校准',
            desc: '冻结的 12 层中文 wav2vec2 在 CPU 上按「10 秒核心加左右各 1 秒真实音频 halo」分块提取第 6 层 768 维特征，线性插值到 25 fps 精确帧时刻。随后用 PCA-80 和 (-3, -1, 0, 1, 3) 五个时间滞后训练个人 ShapeNet，预测 57 个眼距归一化唇颌点并单独输出开口度与合唇概率。第 0 至 10 秒用于验证挑轮次，第 10 至 25 秒出镜底片全程不参与训练。最后在后段口型库上建立预测开度到真实开度的分位查找表，修正回归均值导致的开口偏小。',
            kv: [
              ['主要源码', 'engine/audio.py, engine/shape.py, engine/calibration.py'],
              ['运行设备', 'CPU (PyTorch 2.7.1 cpu)'],
              ['语音特征', 'wav2vec2 layer 6 (768-d) → PCA-80 × 5 lags'],
              ['口型贴片库', '192×116 BGR memmap (鼻底/眼外角坐标系)']
            ]
          },
          {
            title: '03 · 本地 Qwen3-TTS 克隆配音',
            desc: '首次配音会先让你听提取出的 7 秒参考原声并填写逐字稿。配音任务启动前先核对 CUDA 可用状态和空闲显存（至少 8300 MiB），离线加载本地 Qwen3-TTS-12Hz-1.7B-Base（BF16 + SDPA），固定随机种子合成 24 kHz 单声道 PCM 16-bit WAV 并做峰值归一化。如果人物参数、文案和权重文件的 SHA-256 指纹未变，系统直接命中历史缓存。',
            kv: [
              ['主要源码', 'engine/worker.py (synth), studio.py'],
              ['运行设备', 'NVIDIA GPU (CUDA 12.4, BF16)'],
              ['显存检查', '可用显存 ≥ 8300 MiB'],
              ['输出与限制', '24 kHz 单声道 WAV · 1 至 14.72 s · ≤ 120 字']
            ]
          },
          {
            title: '04 · 维特比单元选片、停顿闭口与超椭圆回贴',
            desc: '新配音经同一中文 wav2vec2 和个人 ShapeNet 得到逐帧目标开度与闭唇概率后，sequence.py 在你的个人口型贴片库上跑全局维特比动态规划，综合语音相似度、校准开度、头姿与 PCA-18 视觉连续性挑选片段，同时抑制牙齿跳闪。接着 pauses.py 找到连续 5 帧以上低于 −40 dBFS 的静音停顿，把停顿段平滑过渡到放松闭口。最后用颊缘环形区域拟合线性光照补偿，把嘴形贴回底片，并按跟踪结果局部调整下巴。编码前逐帧检查嘴唇和下巴两个处理区域之外的像素差，最大值必须为 0。选「竖屏全景」时再从第 250 帧起按 y=220 回贴原底片，校验音画时长差不超过 41 ms。',
            kv: [
              ['主要源码', 'engine/sequence.py, engine/articulation.py, engine/pauses.py, engine/jaw.py'],
              ['运行设备', 'CPU + FFmpeg (CRF 13 / 14)'],
              ['完整性断言', 'max_diff_outside_before_encode == 0'],
              ['输出构图', '720×694 半身近景 / 720×1280 竖屏全景']
            ]
          }
        ]
      },
      workflow: {
        title: '从原片到导出，四步完成一条短片',
        subtitle: '以下输入条件对应程序里的硬校验，提前按规格拍好原片能省去反复重来。',
        w1Title: '选录像',
        w1Desc:
          '准备一段 45 至 90 秒的 9:16 单人正脸口播，已转正的 MP4 或 MOV，文件不超过 2 GB。避开硬字幕、背景音乐和切镜，因为印在画面里的旧字幕会留在成片中。',
        w1Rule: '9:16 · 45–90 s · ≤ 2 GB',
        w2Title: '建人物',
        w2Desc:
          '点击「选择视频」或直接拖入窗口，填好名字和取音起点（从一句话开头往后留足 7 秒）。程序在 CPU 上完成建档。首次配音前先听一遍提取的原声，按原话填写逐字稿。',
        w2Rule: '7 s 参考原声 · CPU 建档',
        w3Title: '写口播并听配音',
        w3Desc:
          '可先试一句「先把杯口擦干净，再看看光从哪边来。」单次最多 120 字，实际长度以配音为准（1 至 14.72 秒），长稿按停顿分句。点「生成配音」，满意后再合成视频。',
        w3Rule: '≤ 120 字 · 1–14.72 s',
        w4Title: '选镜头并导出',
        w4Desc:
          '竖屏全景保留完整 9:16 拍摄构图，半身近景裁出中段（720×694）。生成后重点回听开头、停顿和结尾的口型，确认后导出 MP4 和 WAV。作品库会保留历史记录。',
        w4Rule: 'MP4 + WAV · 作品库保留'
      },
      qs: {
        title: '环境要求、模型与安装',
        subtitle: '目前面向 Windows 11。项目用两个独立虚拟环境分别承载人像引擎和声音引擎，不修改系统全局 Python。',
        reqTitle: '本机条件',
        req1: 'Windows 11（64 位），安装 64 位 Python 3.11 和 Python Launcher（<code>py</code> 命令）。',
        req2: '命令行可直接调用 <code>ffmpeg</code> 与 <code>ffprobe</code>。',
        req3: '支持 CUDA 12.4 和 BF16 的 NVIDIA 显卡。配音开始前程序会检测可用显存，低于 8300 MiB 时停止。',
        req4: '人物建档和口型合成全部运行在 CPU，不占用显存。',
        venvTitle: '两个隔离虚拟环境',
        venvNote: '如果 <code>settings.json</code> 里已经配置了自定义 Python 路径，<code>Install.cmd</code> 会停止安装并保留原配置。',
        modelsTitle: '需要自行准备的两个模型',
        modelsSub:
          '仓库不附带模型权重，程序离线读取。若本机已有文件，可直接修改 <code>%LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\settings.json</code> 中的 <code>qwen</code> 和 <code>encoder</code> 路径（支持正斜杠）。',
        colModel: '文件',
        colPath: '默认位置',
        colVerify: '校验与说明',
        qwenLink: 'Qwen3-TTS 1.7B Base 完整仓库 ↗',
        qwenDesc: '需包含 speech_tokenizer，请选择 Base 版本。',
        encLink: '中文 wav2vec2 FP16 ↗',
        encDesc: '12 层中文语音编码器，CPU 提取第 6 层特征。',
        copySha: '复制 SHA-256',
        tabAssistant: '用编程助手配置环境',
        tabManual: '手动三步安装',
        tabDev: '开发与自检命令',
        installPanels: {
          assistant: {
            steps: [
              '确认本机已安装 Python 3.11 和 Python Launcher，解压程序包到普通目录。',
              '先在你要用的编程助手里打开解压后的项目文件夹（支持 Codex、Antigravity、Claude Code、DSH 和 WB）。',
              '双击 <code>Start.cmd</code> 打开工作台，点右上角「设置 → 安装环境」，点击对应应用按钮。',
              'Codex、Antigravity 和 Claude Code 会尝试打开带安装提示词的新对话。DSH 和 WB 打开后在输入框按 <code>Ctrl+V</code>，核对目录和提示词内容后再发送。'
            ],
            code: REAL_SETUP_PROMPT,
            copyLabel: '复制安装提示词'
          },
          manual: {
            steps: [
              '解压到普通目录，双击 <code>Install.cmd</code>，联网创建 <code>runtime/face</code>（CPU）与 <code>runtime/voice</code>（CUDA 12.4）两个独立虚拟环境。',
              '下载上方表格中的 Qwen3-TTS 1.7B Base 完整仓库和中文 wav2vec2 FP16 文件，放到默认目录，或在 <code>settings.json</code> 里改成你本机的现有路径。',
              '双击 <code>Start.cmd</code>，浏览器会自动打开 <code>http://127.0.0.1:8765/</code>。点右上角查看 5 项组件状态。使用期间保留启动窗口，修改配置后关闭窗口重启。'
            ],
            code:
              '// %LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\settings.json\n' +
              '{\n' +
              '  "qwen": "C:/ComfyUI-Models/tts/Qwen3-TTS-12Hz-1.7B-Base",\n' +
              '  "encoder": "C:/ComfyUI-Models/audio_encoders/wav2vec2-chinese-base_fp16.safetensors"\n' +
              '}',
            copyLabel: '复制配置示例'
          },
          dev: {
            steps: [
              '在项目根目录运行本地单元测试，验证首访空资料库、旧目录隔离、字节范围响应与跨源拦截，以及编程助手交接白名单。',
              '需要无浏览器弹窗启动本地服务，或指定独立临时资料目录时，可直接传参运行 <code>app.py</code>。'
            ],
            code:
              'py -3.11 -B -X utf8 -m unittest discover -s tests\n' +
              'py -3.11 -B -X utf8 app.py --no-open\n' +
              'py -3.11 -B -X utf8 app.py --port 8765 --data-dir .\\tmp_data',
            copyLabel: '复制命令'
          }
        }
      },
      limits: {
        title: '已知限制与使用边界',
        l1: '每段最多 120 字，时长 1 至 14.72 秒。不同句子复用第 10 至 25 秒的身体动作。高领或手挡住下巴时，建议换一段无遮挡的录像。',
        l2: '遮挡嘴部、侧脸和过快语速都会影响口型匹配。建档时选错原声或逐字稿，需要重新建人物。',
        l3: '服务只监听 127.0.0.1，请勿映射到公网。只导入本人或已取得许可的录像与声音。',
        l4: '素材副本、参数和作品存放在 <code>%LOCALAPPDATA%\\Sunny_Avatar_Studio_Community</code>，不要公开该目录、运行日志或 <code>settings.json</code>。',
        l5: '源代码按 MIT 许可发布，不含模型权重、预设人物或私人场景。第三方依赖与模型权重遵循各自许可。',
        viewLicense: '查看 LICENSE ↗',
        reportIssue: '提交 Issue ↗'
      },
      repo: {
        treeTitle: '仓库结构',
        treePill: '无前端构建依赖',
        treeHtml:
          'Sunny_Avatar_Studio/\n' +
          '├── Install.cmd / install.py   <span class="c-muted"># 创建 face (CPU) 与 voice (CUDA) 独立环境</span>\n' +
          '├── Start.cmd   / app.py       <span class="c-muted"># 127.0.0.1 本地服务与同源/CSP 校验</span>\n' +
          '├── studio.py                  <span class="c-muted"># 任务调度、SHA-256 缓存、全景底片还原</span>\n' +
          '├── setup_handoff.py           <span class="c-muted"># 5 款编程助手安装提示词交接</span>\n' +
          '├── engine/\n' +
          '│   ├── capture.py / audio.py  <span class="c-muted"># 25 fps FaceMesh 与中文 wav2vec2 特征</span>\n' +
          '│   ├── shape.py / calibration <span class="c-muted"># 个人 ShapeNet 与分位校准</span>\n' +
          '│   ├── atlas.py / sequence.py <span class="c-muted"># 192×116 口型库与维特比局部融合</span>\n' +
          '│   ├── pauses.py / worker.py  <span class="c-muted"># 静音闭口与离线任务进程</span>\n' +
          '├── web/                       <span class="c-muted"># 原生 HTML / CSS / JS 工作台界面</span>\n' +
          '├── tests/test_local.py        <span class="c-muted"># 本地路由、隔离与交接单元测试</span>\n' +
          '└── docs/                      <span class="c-muted"># 本发布页（GitHub Pages 静态文件）</span>'
      },
      faq: {
        title: '常见问题',
        items: [
          {
            q: '为什么单段口播限制在 120 字和 14.72 秒以内？',
            a: '程序取源视频第 10 至 25 秒里的连续 368 帧（25 fps 下恰好 14.72 秒）作为实拍出镜底片，不循环底片也不拉速。长稿按自然停顿分成短句分别生成，再在剪辑软件里拼接。'
          },
          {
            q: '没有独立显卡或者显存不够，能跑哪些步骤？',
            a: '人物建档（包含 FaceMesh 跟踪、wav2vec2 特征提取、ShapeNet 训练和口型贴片库建立）以及口型融合渲染都在 CPU 上运行。只有 Qwen3-TTS 本地配音需要支持 CUDA 12.4 和 BF16、且空闲显存不低于 8300 MiB 的 NVIDIA 显卡。'
          },
          {
            q: '本机 ComfyUI 目录里已经有 Qwen3-TTS 或 wav2vec2，需要重新下载吗？',
            a: '不需要。默认路径本来就对齐了 C:/ComfyUI-Models/。如果放在其他盘符，直接打开 %LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\settings.json 修改 qwen 和 encoder 字段（用正斜杠），保存后重启 Start.cmd 即可。'
          },
          {
            q: '为什么上传视频建档时报错退出？',
            a: '常见原因有四类。视频不是已转正的 9:16 竖屏（含旋转 metadata 会被拒），或时长不足 45 秒。也可能是第 10 至 25 秒出镜区间内出现了切镜或嘴部越界，或者第 26 秒之后找不到连续 10 秒以上的清晰正脸。'
          },
          {
            q: '合成失败或想换另一个景别时，怎么排错和恢复？',
            a: '打开 %LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\jobs 下最近任务目录里的 result.json 和 run.log 定位具体报错。如果配音已经成功，可以直接在作品库打开该记录，切换竖屏全景或半身近景重新生成画面，不需要重新跑配音。中断的建档任务不会自动续跑。'
          },
          {
            q: '为什么默认不提供 macOS 或 Linux 安装脚本？',
            a: '当前预览版针对 Windows 11 的 Python Launcher（py -3.11）、CUDA 12.4 轮子和桌面 URI 交接做过实测验证，未在其他系统上打包发布。代码本身是纯 Python 工程，按 MIT 开源。'
          }
        ]
      },
      footer: {
        releases: 'Releases',
        switchLabel: 'English'
      }
    },

    en: {
      pageTitle: 'Sunny Avatar Studio | Local Mandarin talking-head workbench',
      pageDesc:
        'Create local Mandarin talking-head clips on Windows 11 from one 45 to 90 second vertical clip of yourself. Offline Qwen3-TTS voice cloning and local lip and chin adjustments on CPU.',
      a11y: {
        skip: 'Skip to content',
        themeToggle: 'Toggle light or dark appearance',
        playDemo: 'Play preview',
        scrubDemo: 'Preview progress',
        listenWave: 'Play waveform preview'
      },
      common: {
        copy: 'Copy',
        copied: 'Copied to clipboard',
        copyFail: 'Clipboard access was blocked. Select and copy manually.',
        repoPending: 'Repository links activate once configured in site.config.js.'
      },
      nav: {
        preview: 'Interface',
        how: 'How it works',
        workflow: 'Workflow',
        setup: 'Setup & models',
        limits: 'Limits',
        faq: 'FAQ',
        download: 'Download'
      },
      hero: {
        metaLocal: 'Offline on 127.0.0.1',
        title: 'Turn one vertical clip of yourself into new Mandarin talking-head takes',
        subtitle:
          'Sunny Avatar Studio separates voice cloning from mouth rendering. Your GPU runs local Qwen3-TTS to clone your voice, while the CPU selects real mouth sequences from your own later footage and adjusts the lips and chin on the original shot. Audition the audio first, pick full portrait or half-body close-up, and export MP4 and WAV.',
        ctaDownload: `Download ${cfg.releaseTag} (.zip)`,
        ctaGithub: 'View on GitHub',
        ctaSetup: 'Setup & models'
      },
      cmd: {
        tabWin: 'Windows scripts',
        tabCli: 'CLI launch',
        tabTest: 'Run tests'
      },
      preview: {
        tabDesk: 'Workbench',
        tabWelcome: 'First launch',
        tabHandoff: 'Settings · Assistant setup',
        note: 'Interactive UI preview in the browser. Real synthesis and rendering run only on your machine.',
        loopback: 'Loopback 127.0.0.1 only',
        appStudio: 'Workbench',
        appLibrary: 'Library',
        appSettings: 'Settings · 5 / 5',
        maskZero: 'Outside mask diff = 0 px',
        framingPortrait: 'Full portrait',
        framingCloseup: 'Half-body close-up',
        inspectMask: 'Show blend region',
        hideMask: 'Hide blend region',
        scriptLabel: 'Script',
        preset0: 'README line',
        preset1: 'Short take',
        preset2: 'With pause',
        voiceLabel: 'Voice',
        btnVoice: 'Simulate voice steps',
        btnRender: 'Simulate render steps',
        counterTail: 'max 14.72 s per take',
        statusIdle:
          'Switch between Full portrait and Half-body close-up, or toggle Show blend region to inspect the crop and lip patch. Chin adjustment varies by frame and is omitted from this illustration.',
        statusVoiceDone:
          'Simulated voice ready (24 kHz mono WAV). In the local app you can listen and export WAV before rendering video.',
        statusRenderDone:
          'Simulated render complete. Press Play to watch lip movement follow the waveform, or show the blend region to inspect the mask.',
        voiceSteps: [
          'Checking free VRAM (>= 8300 MiB)...',
          'Loading Qwen3-TTS 1.7B Base offline...',
          'Synthesizing 24 kHz mono PCM voice...'
        ],
        renderStepsPortrait: [
          'Extracting Chinese wav2vec2 layer 6 features...',
          'Running CPU Viterbi mouth selection & blending...',
          'Restoring 9:16 plate at y=220 (25 fps)...'
        ],
        renderStepsCloseup: [
          'Extracting Chinese wav2vec2 layer 6 features...',
          'Running CPU Viterbi mouth selection & blending...'
        ],
        wTitle: 'Create your avatar',
        wDesc:
          'First launch opens an empty community library. Drop in a 9:16 vertical clip with original speech. The repository contains no preset faces or private footage.',
        hTitle: 'Install environment',
        hDesc:
          'Run Start.cmd, open Settings -> Install environment, and pick your coding assistant. The workbench copies a generic setup prompt and tries to open a new thread without auto-sending or leaking local paths.',
        hInspect: 'Inspect setup prompt',
        hCollapse: 'Hide setup prompt',
        hCopy: 'Copy prompt',
        chk1: 'FFmpeg / ffprobe',
        chk2: 'Face engine (CPU venv)',
        chk3: 'Voice engine (CUDA 12.4 venv)',
        chk4: 'Chinese wav2vec2 encoder',
        found: 'Ready'
      },
      how: {
        title: 'How it works',
        subtitle:
          'The app predicts lip motion from your speech and finds matching mouth shapes in your recording. Your gaze, head motion and background come from the original shot.',
        p1Title: 'Separate lip and chin adjustments',
        p1Desc:
          'The renderer matches each 192×116 mouth patch to nearby skin tones and softens its edges. It tracks the chin to reduce motion left over from the original speech. When tracking fails, it skips the chin adjustment.',
        p2Title: 'Brief closures and pauses',
        p2Desc:
          'To find brief lip closures, the engine checks speech transitions against your personal lip predictions. After at least five consecutive frames below −40 dBFS it eases the mouth toward a resting shape.',
        p3Title: 'Voice audition and dual framing',
        p3Desc:
          'Audio generation and video rendering stay separate. Qwen3-TTS produces 24 kHz mono WAV first; once approved, you can render either 720x694 half-body close-up or 720x1280 full portrait. SHA-256 content signatures reuse unchanged audio and renders automatically.',
        p4Title: 'Loopback server and isolated storage',
        p4Desc:
          'The local server binds only to 127.0.0.1, validates Host, Origin, Sec-Fetch-Site, and X-Studio headers, and applies a strict CSP. Weights load with offline flags set, and public runs use an isolated community folder under LOCALAPPDATA.',
        splitTitle: 'Three-way split of one source video (25 fps, first 90 s analyzed)',
        segVal: 'Validation (frames 0-244)',
        segPlate: 'Display plate (368 frames, never fitted)',
        segTrain: 'Personal lip model + mouth patch atlas (>= 10 s continuous frontal face)'
      },
      arch: {
        s0Tab: 'Plate normalization & tracking',
        s1Tab: 'Personal lip fit & calibration',
        s2Tab: 'Offline voice cloning',
        s3Tab: 'Unit selection & compositing',
        stages: [
          {
            title: '01. Plate normalization and face tracking',
            desc: 'The uploaded 9:16 video is normalized to 720x1280 at 25 fps with 24 kHz mono audio (first 90 seconds max), and a 7-second voice sample is extracted at your chosen offset. MediaPipe FaceMesh tracks 468 landmarks on CPU, filters out multi-face frames, steep head turns, out-of-bounds lips, and hard cuts, and checks that 10 to 25 s is clean for display while 26 s onward contains at least 10 continuous seconds of frontal speech.',
            kv: [
              ['Source files', 'engine/capture.py, engine/worker.py'],
              ['Compute', 'CPU + FFmpeg'],
              ['Normalized plate', '720x1280 · 25 fps · up to 90 s'],
              ['Cut guard', 'Low-res luma delta > 22 masks +/-4 frames']
            ]
          },
          {
            title: '02. Speaker-specific ShapeNet and calibration',
            desc: 'A frozen 12-layer Chinese wav2vec2 encoder runs on CPU in 10-second chunks with 1-second real-audio halos on both sides, extracting layer-6 768-d features linearly interpolated to exact 25 fps timestamps. A compact ShapeNet MLP learns 57 eye-normalized lip and jaw landmarks plus dedicated aperture and lip-contact heads over PCA-80 features with (-3, -1, 0, 1, 3) lags. Frames 0 to 244 pick the best epoch and threshold; the 10 to 25 s display plate is excluded from fitting. Finally, quantile calibration maps predicted aperture to observed donor aperture.',
            kv: [
              ['Source files', 'engine/audio.py, engine/shape.py, engine/calibration.py'],
              ['Compute', 'CPU (PyTorch 2.7.1 cpu)'],
              ['Audio features', 'wav2vec2 layer 6 (768-d) -> PCA-80 x 5 lags'],
              ['Mouth atlas', '192x116 BGR memmap in nose/eye frame']
            ]
          },
          {
            title: '03. Offline Qwen3-TTS voice synthesis',
            desc: 'Before the first synthesis for a new profile, you listen to the extracted 7-second reference clip and enter its exact transcript. The voice worker checks CUDA availability and requires at least 8300 MiB of free VRAM, loads local Qwen3-TTS-12Hz-1.7B-Base in BF16 with SDPA and offline mode forced, and writes peak-normalized 24 kHz mono PCM 16-bit WAV with a fixed seed. Unchanged person, script, and model fingerprints hit the SHA-256 cache immediately.',
            kv: [
              ['Source files', 'engine/worker.py (synth), studio.py'],
              ['Compute', 'NVIDIA GPU (CUDA 12.4, BF16)'],
              ['VRAM gate', '>= 8300 MiB free before load'],
              ['Output limits', '24 kHz mono WAV · 1 to 14.72 s · <= 120 chars']
            ]
          },
          {
            title: '04. Viterbi unit selection, pause closure, and blending',
            desc: 'Target speech features pass through the personal ShapeNet, then sequence.py solves a global Viterbi path over the donor mouth atlas using phonetic cosine similarity, calibrated aperture and width, head pose, tooth-visibility penalties, and PCA-18 visual continuity. pauses.py then eases silent spans under -40 dBFS (>= 5 frames) toward resting closure without modifying spoken frames. Each selected patch gets a cheek-rim linear illumination match and blends through a superellipse mask. The renderer checks for zero change outside the combined lip and chin regions before encoding. Full-portrait mode composites the 720x694 crop back onto frame 250+ at y=220 and checks A/V duration alignment within 41 ms.',
            kv: [
              ['Source files', 'engine/sequence.py, engine/articulation.py, engine/pauses.py, engine/jaw.py'],
              ['Compute', 'CPU + FFmpeg (CRF 13 / 14)'],
              ['Pixel invariant', 'max_diff_outside_before_encode == 0'],
              ['Framing modes', '720x694 close-up / 720x1280 full portrait']
            ]
          }
        ]
      },
      workflow: {
        title: 'Four steps from source video to export',
        subtitle: 'Each requirement matches a hard validation rule in the app. Recording clean footage up front avoids rework.',
        w1Title: 'Pick footage',
        w1Desc:
          'Use a 45 to 90 second upright 9:16 single-speaker frontal clip in MP4 or MOV under 2 GB. Avoid baked-in subtitles, background music, and scene cuts, as hardcoded text stays visible in output frames.',
        w1Rule: '9:16 · 45–90 s · <= 2 GB',
        w2Title: 'Create profile',
        w2Desc:
          'Select or drop the video into the workbench, name the speaker, and pick a voice sample start point with 7 clean seconds after it. Training runs on CPU. On first synthesis, listen to the sample and type the exact transcript.',
        w2Rule: '7 s ref audio · CPU fit',
        w3Title: 'Write & audition',
        w3Desc:
          'Enter or import a UTF-8 script up to 120 characters per take (1 to 14.72 s of audio; split longer scripts by sentence). Generate and listen to the cloned WAV before rendering video.',
        w3Rule: '<= 120 chars · 1–14.72 s',
        w4Title: 'Choose framing & export',
        w4Desc:
          'Pick Full portrait (720x1280) or Half-body close-up (720x694), render, check the opening, pauses, and ending, then export MP4 and WAV. Earlier takes remain accessible in the Library.',
        w4Rule: 'MP4 + WAV · Library history'
      },
      qs: {
        title: 'Requirements, models, and setup',
        subtitle: 'Targets Windows 11. Install.cmd creates two separate virtual environments so the face and voice stacks do not conflict or touch global Python.',
        reqTitle: 'System requirements',
        req1: 'Windows 11 (64-bit) with 64-bit Python 3.11 and the Python Launcher (<code>py</code>).',
        req2: '<code>ffmpeg</code> and <code>ffprobe</code> available on <code>PATH</code>.',
        req3: 'NVIDIA GPU with CUDA 12.4 and BF16 support for voice synthesis. The worker stops if free VRAM is below 8300 MiB.',
        req4: 'Avatar creation, wav2vec2 feature extraction, and lip rendering all run on CPU.',
        venvTitle: 'Two isolated virtual environments',
        venvNote: 'If <code>settings.json</code> already points to custom Python paths, <code>Install.cmd</code> stops instead of overwriting them.',
        modelsTitle: 'Two local models to download separately',
        modelsSub:
          'No weights are bundled in the repository and all model loads run offline. If you already store these weights elsewhere, edit <code>qwen</code> and <code>encoder</code> in <code>%LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\settings.json</code> (forward slashes work).',
        colModel: 'Model',
        colPath: 'Default path',
        colVerify: 'Notes / checksum',
        qwenLink: 'Qwen3-TTS 1.7B Base (full repo) ↗',
        qwenDesc: 'Full repo including speech_tokenizer. Use the Base checkpoint.',
        encLink: 'Chinese wav2vec2 FP16 ↗',
        encDesc: '12-layer Chinese speech encoder, CPU layer-6 features.',
        copySha: 'Copy SHA-256',
        tabAssistant: 'Guided setup with a coding assistant',
        tabManual: 'Manual 3-step install',
        tabDev: 'CLI & tests',
        installPanels: {
          assistant: {
            steps: [
              'Make sure Python 3.11 and the Python Launcher are installed, then unpack the release folder to a normal directory.',
              'Open the unpacked project folder in your coding assistant (Codex, Antigravity, Claude Code, DSH, or WB).',
              'Double-click <code>Start.cmd</code>, open Settings -> Install environment, and click your assistant.',
              'Codex, Antigravity, and Claude Code try to open a new thread prefilled with the setup prompt. In DSH or WB, press <code>Ctrl+V</code> in a blank thread. Review the folder and prompt before sending.'
            ],
            code: REAL_SETUP_PROMPT,
            copyLabel: 'Copy setup prompt'
          },
          manual: {
            steps: [
              'Unpack to a normal folder and run <code>Install.cmd</code>. It creates <code>runtime/face</code> (CPU) and <code>runtime/voice</code> (CUDA 12.4) under your community data directory.',
              'Download Qwen3-TTS 1.7B Base and wav2vec2-chinese-base_fp16.safetensors to the paths in the table above, or update <code>settings.json</code> to point to your existing copies.',
              'Double-click <code>Start.cmd</code> to open <code>http://127.0.0.1:8765/</code>. Check the five components in Settings. Keep the launcher window open while using the app, and restart it after editing settings.'
            ],
            code:
              '// %LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\settings.json\n' +
              '{\n' +
              '  "qwen": "C:/ComfyUI-Models/tts/Qwen3-TTS-12Hz-1.7B-Base",\n' +
              '  "encoder": "C:/ComfyUI-Models/audio_encoders/wav2vec2-chinese-base_fp16.safetensors"\n' +
              '}',
            copyLabel: 'Copy config snippet'
          },
          dev: {
            steps: [
              'Run the local unit test suite from the repository root. It verifies clean initial state, legacy-library isolation, byte-range serving, cross-origin rejection, and assistant URI allowlisting.',
              'Start the server headless or with an explicit data directory using flags on <code>app.py</code>.'
            ],
            code:
              'py -3.11 -B -X utf8 -m unittest discover -s tests\n' +
              'py -3.11 -B -X utf8 app.py --no-open\n' +
              'py -3.11 -B -X utf8 app.py --port 8765 --data-dir .\\tmp_data',
            copyLabel: 'Copy commands'
          }
        }
      },
      limits: {
        title: 'Known limits and usage boundaries',
        l1: 'Each clip runs for 1 to 14.72 seconds and accepts up to 120 characters. All lines reuse the body motion recorded between 10 and 25 seconds. Choose a take with the chin clear of high collars and hands.',
        l2: 'Occluded lips, side profiles, scene cuts, and very rapid speech reduce matching quality. If the wrong voice sample or transcript is saved during setup, recreate the profile.',
        l3: 'The server binds only to 127.0.0.1. Do not expose it to a public network. Only import footage and voice recordings that belong to you or have explicit permission.',
        l4: 'Footage copies, trained parameters, and outputs are stored in <code>%LOCALAPPDATA%\\Sunny_Avatar_Studio_Community</code>. Do not share that directory, run logs, or <code>settings.json</code>.',
        l5: 'Source code is released under the MIT License without bundled weights, preset speakers, or private scenes. Dependencies, external weights, and user media remain under their own terms.',
        viewLicense: 'View LICENSE ↗',
        reportIssue: 'Open an Issue ↗'
      },
      repo: {
        treeTitle: 'Repository layout',
        treePill: 'No frontend build step',
        treeHtml:
          'Sunny_Avatar_Studio/\n' +
          '├── Install.cmd / install.py   <span class="c-muted"># Isolated face (CPU) and voice (CUDA) venvs</span>\n' +
          '├── Start.cmd   / app.py       <span class="c-muted"># 127.0.0.1 loopback server with Origin/CSP checks</span>\n' +
          '├── studio.py                  <span class="c-muted"># Jobs, SHA-256 caching, full-portrait restoration</span>\n' +
          '├── setup_handoff.py           <span class="c-muted"># Safe URI handoff for 5 coding assistants</span>\n' +
          '├── engine/\n' +
          '│   ├── capture.py / audio.py  <span class="c-muted"># 25 fps FaceMesh and Chinese wav2vec2 features</span>\n' +
          '│   ├── shape.py / calibration <span class="c-muted"># Personal ShapeNet and quantile calibration</span>\n' +
          '│   ├── atlas.py / sequence.py <span class="c-muted"># 192x116 mouth atlas and Viterbi local blending</span>\n' +
          '│   ├── pauses.py / worker.py  <span class="c-muted"># Pause resting closure and offline worker</span>\n' +
          '├── web/                       <span class="c-muted"># Vanilla HTML / CSS / JS workbench UI</span>\n' +
          '├── tests/test_local.py        <span class="c-muted"># Loopback, isolation, and handoff unit tests</span>\n' +
          '└── docs/                      <span class="c-muted"># This bilingual GitHub Pages release site</span>'
      },
      faq: {
        title: 'Frequently asked questions',
        items: [
          {
            q: 'Why is each take capped at 120 characters and 14.72 seconds?',
            a: 'The renderer uses a continuous 368-frame display plate from seconds 10 to 25 of your source clip (368 / 25 fps = 14.72 s) without looping or time-stretching. Split longer scripts at natural pauses and assemble them in your video editor.'
          },
          {
            q: 'Which parts need a GPU and which parts run on CPU?',
            a: 'Profile creation (FaceMesh, wav2vec2 features, ShapeNet training, and mouth atlas extraction) and lip synthesis all run on CPU. Only Qwen3-TTS voice cloning requires a CUDA 12.4 + BF16 NVIDIA GPU with at least 8300 MiB of free VRAM.'
          },
          {
            q: 'I already have Qwen3-TTS or wav2vec2 in a ComfyUI folder. Do I need to copy them?',
            a: 'No. The default paths already match C:/ComfyUI-Models/. If yours live somewhere else, edit qwen and encoder in %LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\settings.json using forward slashes, then restart Start.cmd.'
          },
          {
            q: 'Why did profile creation reject my video?',
            a: 'The validator requires an upright 9:16 video with no rotation metadata, at least 45 seconds long, a clean frontal single face throughout seconds 10 to 25 with lips inside the middle band, and at least 10 continuous seconds of frontal face after second 26.'
          },
          {
            q: 'How do I debug a failed job or switch framing after voice generation?',
            a: 'Check result.json and run.log inside the latest folder under %LOCALAPPDATA%\\Sunny_Avatar_Studio_Community\\jobs. When voice synthesis succeeds, you can reopen that take from the Library and render the other framing mode without regenerating audio. Interrupted training runs do not auto-resume.'
          },
          {
            q: 'Does it support macOS or Linux?',
            a: 'This preview targets Windows 11 with the py -3.11 launcher, CUDA 12.4 wheels, and Windows desktop URI handoff. The core Python codebase is MIT licensed if you want to adapt it for another platform.'
          }
        ]
      },
      footer: {
        releases: 'Releases',
        switchLabel: '简体中文'
      }
    }
  };

  const PRESETS = [
    { text: '先把杯口擦干净，再看看光从哪边来。', sec: 4.24 },
    { text: '今天不讲空泛的概念，直接拆开看这套本地口播流程是怎么跑通的。', sec: 6.48 },
    { text: '先停一下，听听这段原声的节奏。再接着往下说，注意句间闭口。', sec: 7.12 }
  ];

  const $ = (id) => document.getElementById(id);
  let lang = 'zh';
  let activeCmd = 'win';
  let activeStage = 0;
  let activeInstall = 'assistant';
  let framing = 'portrait';
  let showMask = false;
  let playing = false;
  let busySim = false;
  let simDuration = PRESETS[0].sec;
  let simTime = 0;
  let lastTick = 0;
  let rafId = 0;
  let waveBars = [];
  let toastTimer = 0;

  function detectLang() {
    const q = new URLSearchParams(location.search).get('lang');
    if (q === 'en' || q === 'zh') return q;
    try {
      const saved = localStorage.getItem('sas.release.lang');
      if (saved === 'en' || saved === 'zh') return saved;
    } catch {}
    if (cfg.defaultLang === 'en' || cfg.defaultLang === 'zh') return cfg.defaultLang;
    return /^zh/i.test(navigator.language || '') ? 'zh' : 'en';
  }

  function detectTheme() {
    try {
      const saved = localStorage.getItem('sas.release.theme');
      if (saved === 'light' || saved === 'dark') return saved;
    } catch {}
    return cfg.defaultTheme === 'dark' ? 'dark' : 'light';
  }

  function getNested(obj, path) {
    return path.split('.').reduce((acc, k) => (acc && k in acc ? acc[k] : undefined), obj);
  }

  function showToast(msg) {
    const el = $('toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.hidden = true;
    }, 2400);
  }

  async function copyText(str) {
    try {
      await navigator.clipboard.writeText(str);
      showToast(I18N[lang].common.copied);
      return true;
    } catch {
      const ta = document.createElement('textarea');
      ta.value = str;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try {
        const ok = document.execCommand('copy');
        showToast(ok ? I18N[lang].common.copied : I18N[lang].common.copyFail);
        return ok;
      } catch {
        showToast(I18N[lang].common.copyFail);
        return false;
      } finally {
        ta.remove();
      }
    }
  }

  function buildCommands() {
    const repoUrl = cfg.githubOwner
      ? `https://github.com/${cfg.githubOwner}/${cfg.githubRepo}.git`
      : `https://github.com/slyn1213/${cfg.githubRepo}.git`;
    return {
      win: 'Install.cmd  &&  Start.cmd',
      cli: `git clone ${repoUrl} && cd ${cfg.githubRepo} && Install.cmd && Start.cmd`,
      test: 'py -3.11 -B -X utf8 -m unittest discover -s tests'
    };
  }

  function wireGitHubLinks() {
    const owner = (cfg.githubOwner || '').trim();
    const repo = (cfg.githubRepo || 'Sunny_Avatar_Studio').trim();
    const tag = (cfg.releaseTag || 'v0.1.0-preview.5').trim();
    const asset = (cfg.releaseAssetName || `${repo}-${tag}.zip`).trim();
    const branch = (cfg.defaultBranch || 'main').trim();

    $('releaseBadgeNav').textContent = tag;
    $('heroTag').textContent = tag;
    $('footerVersion').textContent = tag;

    const repoLinks = ['navGithubBtn', 'heroGithubBtn', 'footRepo'];
    const dlLinks = ['navDownloadBtn', 'heroDownloadBtn'];

    if (owner) {
      const base = `https://github.com/${owner}/${repo}`;
      const dlUrl = `${base}/releases/download/${encodeURIComponent(tag)}/${encodeURIComponent(asset)}`;
      const relUrl = `${base}/releases`;
      const licUrl = `${base}/blob/${encodeURIComponent(branch)}/LICENSE`;
      const issUrl = `${base}/issues`;

      repoLinks.forEach((id) => {
        const el = $(id);
        if (el) el.href = base;
      });
      dlLinks.forEach((id) => {
        const el = $(id);
        if (el) {
          el.href = dlUrl;
          el.setAttribute('rel', 'noopener');
        }
      });
      if ($('footReleases')) $('footReleases').href = relUrl;
      if ($('footLicense')) $('footLicense').href = licUrl;
      if ($('licenseLink')) $('licenseLink').href = licUrl;
      if ($('issuesLink')) $('issuesLink').href = issUrl;

      fetchStars(owner, repo);
    } else {
      const fallbackClick = (e) => {
        const href = e.currentTarget.getAttribute('href');
        if (href === '#setup') {
          showToast(I18N[lang].common.repoPending);
        }
      };
      [...repoLinks, 'licenseLink', 'issuesLink', 'footReleases', 'footLicense'].forEach((id) => {
        const el = $(id);
        if (el) {
          el.removeAttribute('target');
          el.href = '#setup';
          el.addEventListener('click', fallbackClick);
        }
      });
    }

    if (cfg.demoVideoUrl) {
      const v = $('demoRealVideo');
      if (v) {
        v.src = cfg.demoVideoUrl;
        v.hidden = false;
        $('demoPortraitSvg').hidden = true;
      }
    }
  }

  async function fetchStars(owner, repo) {
    const projectPath = `/${repo}`;
    if (location.origin !== `https://${owner.toLowerCase()}.github.io` ||
        ![projectPath, `${projectPath}/`, `${projectPath}/index.html`].includes(location.pathname)) return;

    const cacheKey = `sas.stars.${owner}/${repo}`;
    const renderCount = (n) => {
      if (typeof n !== 'number' || !Number.isFinite(n)) return;
      const text = n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
      ['navStarCount', 'heroStarCount'].forEach((id) => {
        const el = $(id);
        if (el) {
          el.textContent = text;
          el.hidden = false;
        }
      });
    };
    try {
      const cached = JSON.parse(sessionStorage.getItem(cacheKey) || 'null');
      if (cached && Date.now() - cached.t < 600000) {
        renderCount(cached.n);
        return;
      }
      const res = await fetch(`https://api.github.com/repos/${owner}/${repo}`, {
        headers: { Accept: 'application/vnd.github+json' }
      });
      if (!res.ok) return;
      const data = await res.json();
      if (typeof data.stargazers_count === 'number') {
        sessionStorage.setItem(cacheKey, JSON.stringify({ n: data.stargazers_count, t: Date.now() }));
        renderCount(data.stargazers_count);
      }
    } catch {}
  }

  function renderCmdBar() {
    const cmds = buildCommands();
    $('cmdOutput').textContent = cmds[activeCmd] || cmds.win;
    document.querySelectorAll('.cmd-tabs button').forEach((btn) => {
      btn.setAttribute('aria-selected', String(btn.dataset.cmd === activeCmd));
    });
  }

  function renderArchStage() {
    const stage = I18N[lang].arch.stages[activeStage];
    const panel = $('archPanel');
    if (!stage || !panel) return;
    panel.innerHTML = '';

    const grid = document.createElement('div');
    grid.className = 'arch-panel-grid';

    const left = document.createElement('div');
    const h3 = document.createElement('h3');
    h3.textContent = stage.title;
    const p = document.createElement('p');
    p.textContent = stage.desc;
    left.append(h3, p);

    const right = document.createElement('div');
    right.className = 'arch-kv';
    for (const [k, v] of stage.kv) {
      const row = document.createElement('div');
      row.className = 'arch-kv-row';
      const sk = document.createElement('span');
      sk.textContent = k;
      const sv = document.createElement('code');
      sv.textContent = v;
      row.append(sk, sv);
      right.append(row);
    }

    grid.append(left, right);
    panel.append(grid);

    document.querySelectorAll('.pipe-tab').forEach((tab) => {
      const on = Number(tab.dataset.stage) === activeStage;
      tab.classList.toggle('on', on);
      tab.setAttribute('aria-selected', String(on));
    });
  }

  function renderInstallTab() {
    const data = I18N[lang].qs.installPanels[activeInstall];
    const body = $('installBody');
    if (!data || !body) return;
    body.innerHTML = '';

    const ol = document.createElement('ol');
    ol.className = 'install-steps';
    for (const stepHtml of data.steps) {
      const li = document.createElement('li');
      li.innerHTML = stepHtml;
      ol.append(li);
    }

    const box = document.createElement('div');
    box.className = 'code-snippet';
    const pre = document.createElement('pre');
    const code = document.createElement('code');
    code.textContent = data.code;
    pre.append(code);

    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'copy-mini';
    copyBtn.textContent = data.copyLabel || I18N[lang].common.copy;
    copyBtn.addEventListener('click', () => copyText(data.code));

    box.append(pre, copyBtn);
    body.append(ol, box);

    document.querySelectorAll('.inst-tab').forEach((tab) => {
      const on = tab.dataset.install === activeInstall;
      tab.classList.toggle('on', on);
      tab.setAttribute('aria-selected', String(on));
    });
  }

  function renderFaq() {
    const list = $('faqList');
    if (!list) return;
    list.innerHTML = '';
    I18N[lang].faq.items.forEach((item, idx) => {
      const d = document.createElement('details');
      d.className = 'faq-item';
      if (idx === 0) d.open = true;
      const s = document.createElement('summary');
      s.textContent = item.q;
      const p = document.createElement('p');
      p.textContent = item.a;
      d.append(s, p);
      list.append(d);
    });
  }

  // Deterministic pseudo-waveform seeded by script content so punctuation creates real quiet gaps
  function buildWaveFromText(text) {
    const chars = Array.from((text || '').trim());
    const count = 90;
    const bars = [];
    for (let i = 0; i < count; i++) {
      const pos = (i / count) * Math.max(1, chars.length);
      const ch = chars[Math.min(chars.length - 1, Math.floor(pos))] || '';
      const isPause = /[，。、,.!?？！；;\s]/.test(ch);
      if (isPause) {
        bars.push(5 + ((i * 7) % 5));
      } else {
        const code = ch.charCodeAt(0) || 42;
        const env = Math.sin((i / count) * Math.PI);
        const mod = Math.abs(Math.sin(i * 0.43 + (code % 17))) * 0.65 + 0.35;
        bars.push(Math.round(12 + (58 * env + 18) * mod));
      }
    }
    return bars;
  }

  function drawWave() {
    const canvas = $('demoWave');
    if (!canvas) return;
    const g = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    g.clearRect(0, 0, w, h);

    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    const playedColor = dark ? '#4da3ff' : '#0071e3';
    const readyColor = dark ? '#4a5f82' : '#729fea';
    const progress = simDuration > 0 ? simTime / simDuration : 0;
    const n = waveBars.length || 90;
    const step = w / n;

    for (let i = 0; i < n; i++) {
      const bh = Math.max(4, Math.min(h - 8, waveBars[i] || 6));
      g.fillStyle = i < n * progress ? playedColor : readyColor;
      g.fillRect(Math.round(i * step + 1), Math.round((h - bh) / 2), Math.max(3, Math.floor(step * 0.56)), bh);
    }
  }

  function updateMouthForProgress(progress) {
    const inner = $('demoLipInner');
    const teeth = $('demoTeeth');
    const upper = $('demoLipUpper');
    const lower = $('demoLipLower');
    if (!inner || !upper || !lower) return;

    const idx = Math.min(waveBars.length - 1, Math.max(0, Math.floor(progress * waveBars.length)));
    const amp = playing ? (waveBars[idx] || 6) / 84 : 0.08;
    const isQuiet = amp < 0.16;
    const ry = isQuiet ? 1.8 : 2.5 + amp * 7.8;
    const rx = isQuiet ? 15.5 : 15 + amp * 3.8;

    inner.setAttribute('ry', ry.toFixed(2));
    inner.setAttribute('rx', rx.toFixed(2));
    if (teeth) {
      teeth.setAttribute('opacity', isQuiet ? '0' : Math.min(0.85, (amp - 0.15) * 1.1).toFixed(2));
    }
    const lowDrop = (ry * 1.25).toFixed(2);
    const upLift = (259 - ry * 0.25).toFixed(2);
    upper.setAttribute('d', `M160 ${upLift}c7-4.5 14-4.5 20-2.6 6-1.9 13-1.9 20 2.6`);
    lower.setAttribute('d', `M162 260.5c6 ${lowDrop} 30 ${lowDrop} 36 0`);
  }

  function formatStamp(sec) {
    const s = Math.floor(Math.max(0, sec));
    return '00:' + String(s).padStart(2, '0');
  }

  function syncPlayerUi() {
    const ratio = simDuration > 0 ? Math.min(1, Math.max(0, simTime / simDuration)) : 0;
    $('demoTime').textContent = formatStamp(simTime);
    $('demoLength').textContent = `${formatStamp(simDuration)}.${simDuration.toFixed(2).slice(-2)}`;
    $('demoSeconds').textContent = `${simDuration.toFixed(2)} s`;
    const scrub = $('demoScrub');
    scrub.value = String(Math.round(ratio * 1000));
    scrub.style.setProperty('--at', `${(ratio * 100).toFixed(1)}%`);

    const iconSvg = playing
      ? '<svg viewBox="0 0 24 24" fill="currentColor" stroke="none" aria-hidden="true"><path d="M7 5h3.5v14H7ZM13.5 5H17v14h-3.5Z"/></svg>'
      : '<svg viewBox="0 0 24 24" fill="currentColor" stroke="none" aria-hidden="true"><path d="M7 4v16l13-8Z"/></svg>';
    $('demoPlayBtn').innerHTML = iconSvg;
    $('demoListenBtn').innerHTML = iconSvg;

    drawWave();
    updateMouthForProgress(ratio);
  }

  function tickPlayback(now) {
    if (!playing) return;
    if (!lastTick) lastTick = now;
    const dt = (now - lastTick) / 1000;
    lastTick = now;
    simTime += dt;
    if (simTime >= simDuration) {
      simTime = 0;
      playing = false;
      syncPlayerUi();
      return;
    }
    syncPlayerUi();
    rafId = requestAnimationFrame(tickPlayback);
  }

  function togglePlay() {
    if (busySim) return;
    const realVideo = $('demoRealVideo');
    if (realVideo && !realVideo.hidden) {
      if (realVideo.paused) realVideo.play().catch(() => {});
      else realVideo.pause();
    }
    playing = !playing;
    if (playing) {
      if (simTime >= simDuration - 0.05) simTime = 0;
      lastTick = 0;
      rafId = requestAnimationFrame(tickPlayback);
    } else {
      cancelAnimationFrame(rafId);
    }
    syncPlayerUi();
  }

  function updateScriptMetrics(customDuration) {
    const val = $('demoScript').value;
    const len = val.length;
    const est = typeof customDuration === 'number'
      ? customDuration
      : Math.min(14.72, Math.max(1.2, len * 0.235));
    simDuration = Number(est.toFixed(2));
    simTime = 0;
    waveBars = buildWaveFromText(val || ' ');
    $('demoCounter').textContent = `${len} / 120 · ${I18N[lang].preview.counterTail}`;
    syncPlayerUi();
  }

  async function runSimulation(mode) {
    if (busySim) return;
    busySim = true;
    playing = false;
    cancelAnimationFrame(rafId);
    $('demoSpeakBtn').disabled = true;
    $('demoRenderBtn').disabled = true;

    const p = I18N[lang].preview;
    const steps =
      mode === 'voice'
        ? p.voiceSteps
        : framing === 'portrait'
        ? p.renderStepsPortrait
        : p.renderStepsCloseup;

    for (const step of steps) {
      $('demoStatus').textContent = step;
      await new Promise((r) => setTimeout(r, 650));
    }

    busySim = false;
    $('demoSpeakBtn').disabled = false;
    $('demoRenderBtn').disabled = false;
    $('demoStatus').textContent = mode === 'voice' ? p.statusVoiceDone : p.statusRenderDone;
    simTime = 0;
    playing = true;
    lastTick = 0;
    rafId = requestAnimationFrame(tickPlayback);
    syncPlayerUi();
  }

  function applyFraming(next) {
    framing = next;
    const scr = $('demoScreen');
    scr.classList.toggle('framing-portrait', next === 'portrait');
    scr.classList.toggle('framing-closeup', next === 'original');
    $('demoFormat').textContent = next === 'portrait' ? '720 × 1280' : '720 × 694';
    document.querySelectorAll('.framing-btn').forEach((btn) => {
      const on = btn.dataset.framing === next;
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-pressed', String(on));
    });
  }

  function applyMaskToggle(next) {
    showMask = next;
    $('demoScreen').classList.toggle('show-mask', showMask);
    $('demoMaskBadge').hidden = !showMask;
    const btn = $('toggleMaskBtn');
    btn.setAttribute('aria-pressed', String(showMask));
    const span = btn.querySelector('span');
    if (span) span.textContent = showMask ? I18N[lang].preview.hideMask : I18N[lang].preview.inspectMask;
  }

  function switchPreviewScreen(name) {
    const map = { desk: 'paneDesk', welcome: 'paneWelcome', handoff: 'paneHandoff' };
    Object.entries(map).forEach(([k, id]) => {
      const pane = $(id);
      if (pane) pane.hidden = k !== name;
    });
    document.querySelectorAll('.screen-tab').forEach((tab) => {
      const on = tab.dataset.screen === name;
      tab.classList.toggle('on', on);
      tab.setAttribute('aria-selected', String(on));
    });
  }

  function applyTheme(next) {
    document.documentElement.setAttribute('data-theme', next);
    const metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) metaTheme.setAttribute('content', next === 'dark' ? '#0e1014' : '#ffffff');
    try {
      localStorage.setItem('sas.release.theme', next);
    } catch {}
    drawWave();
  }

  function applyLanguage(next, updateUrl) {
    lang = next === 'en' ? 'en' : 'zh';
    const dict = I18N[lang];
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
    document.title = dict.pageTitle;
    const metaDesc = document.querySelector('meta[name="description"]');
    if (metaDesc) metaDesc.setAttribute('content', dict.pageDesc);

    document.querySelectorAll('[data-i18n]').forEach((el) => {
      const val = getNested(dict, el.dataset.i18n);
      if (typeof val !== 'string') return;
      if (val.includes('<code>')) el.innerHTML = val;
      else el.textContent = val;
    });

    document.querySelectorAll('.lang-switch button').forEach((btn) => {
      btn.setAttribute('aria-pressed', String(btn.dataset.lang === lang));
    });
    if ($('footerLangBtn')) $('footerLangBtn').textContent = dict.footer.switchLabel;

    // Keep toggle label, prompt drawer, repo tree, and aria-labels synced
    applyMaskToggle(showMask);
    const promptExpanded = $('previewPromptBtn').getAttribute('aria-expanded') === 'true';
    $('previewPromptBtn').textContent = promptExpanded ? dict.preview.hCollapse : dict.preview.hInspect;
    $('setupPromptBox').textContent =
      lang === 'en'
        ? '# Exact setup prompt bundled in setup_handoff.py (Chinese original):\n\n' + REAL_SETUP_PROMPT
        : REAL_SETUP_PROMPT;
    if ($('repoTreeCode') && dict.repo.treeHtml) {
      $('repoTreeCode').innerHTML = dict.repo.treeHtml;
    }
    $('themeToggle').setAttribute('aria-label', dict.a11y.themeToggle);
    $('demoPlayBtn').setAttribute('aria-label', dict.a11y.playDemo);
    $('demoScrub').setAttribute('aria-label', dict.a11y.scrubDemo);
    $('demoListenBtn').setAttribute('aria-label', dict.a11y.listenWave);

    updateScriptMetrics(simDuration);
    renderCmdBar();
    renderArchStage();
    renderInstallTab();
    renderFaq();

    try {
      localStorage.setItem('sas.release.lang', lang);
    } catch {}
    if (updateUrl && history.replaceState) {
      const url = new URL(location.href);
      url.searchParams.set('lang', lang);
      history.replaceState(null, '', url.toString());
    }
  }

  function init() {
    $('setupPromptBox').textContent = REAL_SETUP_PROMPT;
    wireGitHubLinks();

    // Language switchers
    document.querySelectorAll('.lang-switch button').forEach((btn) => {
      btn.addEventListener('click', () => applyLanguage(btn.dataset.lang, true));
    });
    $('footerLangBtn').addEventListener('click', () => applyLanguage(lang === 'zh' ? 'en' : 'zh', true));

    // Theme toggle
    $('themeToggle').addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme');
      applyTheme(cur === 'dark' ? 'light' : 'dark');
    });

    // Command strip
    document.querySelectorAll('.cmd-tabs button').forEach((btn) => {
      btn.addEventListener('click', () => {
        activeCmd = btn.dataset.cmd;
        renderCmdBar();
      });
    });
    $('cmdCopyBtn').addEventListener('click', () => copyText($('cmdOutput').textContent));

    // Screen preview tabs
    document.querySelectorAll('.screen-tab').forEach((tab) => {
      tab.addEventListener('click', () => switchPreviewScreen(tab.dataset.screen));
    });

    // Framing & Mask
    document.querySelectorAll('.framing-btn').forEach((btn) => {
      btn.addEventListener('click', () => applyFraming(btn.dataset.framing));
    });
    $('toggleMaskBtn').addEventListener('click', () => applyMaskToggle(!showMask));

    // Presets & editor
    document.querySelectorAll('.preset-chips .chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        const idx = Number(chip.dataset.preset) || 0;
        const p = PRESETS[idx] || PRESETS[0];
        $('demoScript').value = p.text;
        document.querySelectorAll('.preset-chips .chip').forEach((c) => {
          c.classList.toggle('on', Number(c.dataset.preset) === idx);
        });
        playing = false;
        cancelAnimationFrame(rafId);
        updateScriptMetrics(p.sec);
      });
    });

    $('demoScript').addEventListener('input', () => {
      document.querySelectorAll('.preset-chips .chip').forEach((c) => c.classList.remove('on'));
      playing = false;
      cancelAnimationFrame(rafId);
      updateScriptMetrics();
    });

    $('demoPlayBtn').addEventListener('click', togglePlay);
    $('demoListenBtn').addEventListener('click', togglePlay);
    $('demoScrub').addEventListener('input', (e) => {
      simTime = (Number(e.target.value) / 1000) * simDuration;
      syncPlayerUi();
    });
    $('demoWave').addEventListener('click', (e) => {
      const rect = e.target.getBoundingClientRect();
      if (!rect.width) return;
      simTime = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width)) * simDuration;
      syncPlayerUi();
    });
    $('demoSpeakBtn').addEventListener('click', () => runSimulation('voice'));
    $('demoRenderBtn').addEventListener('click', () => runSimulation('render'));

    // Settings handoff prompt drawer
    $('previewPromptBtn').addEventListener('click', () => {
      const box = $('setupPromptBox');
      const next = box.hidden;
      box.hidden = !next;
      $('previewPromptBtn').setAttribute('aria-expanded', String(next));
      $('previewPromptBtn').textContent = next ? I18N[lang].preview.hCollapse : I18N[lang].preview.hInspect;
    });
    $('copySetupPromptBtn').addEventListener('click', () => copyText(REAL_SETUP_PROMPT));

    // Architecture pipeline tabs
    document.querySelectorAll('.pipe-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        activeStage = Number(tab.dataset.stage) || 0;
        renderArchStage();
      });
    });

    // Install tabs
    document.querySelectorAll('.inst-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        activeInstall = tab.dataset.install;
        renderInstallTab();
      });
    });

    // Copy buttons with data-copy
    document.querySelectorAll('[data-copy]').forEach((btn) => {
      btn.addEventListener('click', () => copyText(btn.dataset.copy));
    });

    // Apply initial theme & language
    applyTheme(detectTheme());
    applyFraming('portrait');
    applyMaskToggle(false);
    applyLanguage(detectLang(), false);
    updateScriptMetrics(PRESETS[0].sec);
  }

  init();
})();
