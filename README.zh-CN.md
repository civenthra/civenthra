# 文明穹顶（Civenthra）

简体中文 | [English](README.md)

[![开源审计](https://github.com/civenthra/civenthra/actions/workflows/open-source-audit.yml/badge.svg)](https://github.com/civenthra/civenthra/actions/workflows/open-source-audit.yml)
[![CodeQL](https://github.com/civenthra/civenthra/actions/workflows/codeql.yml/badge.svg)](https://github.com/civenthra/civenthra/actions/workflows/codeql.yml)
[![许可证](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

文明穹顶是一个本地优先、可追溯引用的离线知识原型。它把用户依法持有或
获准使用的资料留在本机，通过检索增强生成回答问题，并显示支撑回答的
来源片段。

本仓库公开程序、测试、合成示例和安全边界，不包含书籍正文、译文、模型
权重、索引、声音、肖像、账号数据或生成媒体。

**项目联系邮箱** · [fairlburnskunky@gmail.com](mailto:fairlburnskunky@gmail.com)

## v2.0.0-rc.4 英文示例课堂

选择 **English (preview) → Classroom → Start sample lesson**，输入 `clinic` 查找原文。完成三道题后重新打开可继续学习。中英文示例进度分别保存，媒体编辑保留双语。

工具新增 `Translate #1`（译为简体中文）、`Export original #1` 和 `Export translation #1`。将 1 换成已入库编号，核对预览再确认。采集指令仍用中文。

多词严格搜索优先返回连续短语。同组 100 份 TXT 片段回查，前五命中从 98 份提升至 100 份，P95 从 1.57 增至 1.62 毫秒。真人试用和 72 小时物理断网仍待验收。

## v2.0.0-rc.3 英文工作台预览

英文预览扩展到课堂、媒体编辑、知识图谱、生活日志、物资、每日清单和协作研读。研读每次调用仍需单独确认。工具支持英文只读搜索 `Search library Moon`。示例课程、部分报错和其他工具命令保留中文。

在候选版源码根目录执行 `python -m scripts.benchmark_sample "<folder>" --limit 100`，仅指定允许使用的 TXT 目录。按文件前 32 KiB 去重，在内存中建索引，仅输出汇总。样本不足或未全部进入前五时退出码为 1。单机复测 100 份真实文本片段，98 份原文进入前五，2 份排名靠后，检索 P95 为 1.53 毫秒。该测试用片段中部八个词回查，仅衡量已知片段检索，不能推算整书数量及采集速度。

## v2.0.0-rc.2 英文预览与正式版验收

网页默认中文。右上角选择 **English (preview)**，点击 **Explore social norms** 后按回车，再输入 Another example 追问。浏览器会记住语言偏好。切换语言保留引文原文，本机模型发送前仍需确认。

安装后依次执行下列命令。关闭网页服务后再运行基准测试，填表后运行最后一条。

```powershell
python -m civenthra.webchat
python -m civenthra.benchmark
python -m civenthra.acceptance template trial-zh.csv --locale zh-CN
python -m civenthra.acceptance check trial-zh.csv --locale zh-CN
```

匿名试用表每人一行，五人须覆盖 `beginner`、`teacher`、`curator` 三种角色。十项任务逐项填写 `independent`（独立）、`assisted`（协助）或 `failed`（失败），空白为缺测。每项至少四人独立完成。英文试用请将两条命令的文件名改为 `trial-en.csv`，语言改为 `en`，单独统计。请勿上传填好的表格。

Windows AMD64、24 个逻辑处理器、Python 3.12.7、SQLite 3.45.3 单机实测如下。每档各执行 80 次中英文查询，全部命中预期。合成短章节仅用于本地索引和检索，不能推算整书采集或翻译速度。

| 合成记录 | 建库秒数 | 检索 P95 毫秒 | 数据库字节 |
|---:|---:|---:|---:|
| 1,000 | 0.0284 | 0.1527 | 888832 |
| 10,000 | 0.3006 | 0.8778 | 7991296 |
| 100,000 | 3.9183 | 8.1126 | 82403328 |

正式版仍需中文真人试用、干净机器物理断网安装与连续 72 小时系统外联审计、硬件需求和恢复记录。下节安装步骤也适用于 RC4，请使用同版本工具及安装包。

## v2.0.0-rc.1 中文工作台候选版

本版在一个网页里提供书库查证、协作研读、互动课堂、知识图谱和生活记录。**尚未通过整机物理断网 72 小时及真实用户验收**。请用独立工作区试用，保留旧程序和数据。日常清单仅用于记录，不承担医疗、救援或生命保障决策。

### 安装与首次使用

准备 Python 3.11–3.13、现代浏览器和可写的本地磁盘。基础演示无需模型、显卡或密钥。实际内存、磁盘与显存需求随书库、模型和媒体变化，尚无经过规模测试的硬件下限。使用可信的候选版源码，在根目录执行下列 PowerShell 命令。也可按下文离线介质流程使用候选版工具与 `civenthra_local-2.0.0rc4-py3-none-any.whl`。

```powershell
python -m civenthra.drill check
python -m civenthra.webchat --workspace .\study-20
```

先在「互动课堂」打开示例。进入「生活记录」，用「日志」写观察，在「物资」按名称和单位盘点，在「每日清单」切换日期并勾选事项。低于自定下限仅作提醒。相同名称、不同单位分别统计。网页日志仅录入文字，已有视频仅指示是否有关联。

### 隐私、迁移和回退

生活数据以明文存放于 `<workspace>/.private/workspace.sqlite3`，不会自动交给模型、书库或知识图谱。同一工作区的使用者可以看到其中记录。请使用个人账户、受保护的非同步目录。备份可能含旧视频路径，不含视频原件。先退出相关程序，再在下列两种备份方式中选一种，输出目录必须尚不存在。

```powershell
# 方式 A：备份网页工作区，明确包括生活数据
python -m civenthra.drill backup .\study-20 .\copy-20 --include-life
# 方式 B：从旧桌面目录取生活数据，同时备份旧网页工作区的图谱和课堂
python -m civenthra.drill backup .\study-190 .\copy-legacy --desktop-folder "$HOME\.civenthra\private"
```

以下以方式 A 为例。使用方式 B 时将 `copy-20` 换成 `copy-legacy`。旧网页目录已有生活数据时拒绝合并，请分别保留。

```powershell
python -m civenthra.drill verify .\copy-20
python -m civenthra.drill restore .\copy-20 .\restored-20
python -m civenthra.webchat --workspace .\restored-20
```

核对日志、物资单位与指定日期的勾选项。书库、模型、日志视频原件和课件另行保管。回退时关闭候选版，用 v1.9 程序打开原来的数据副本。含生活记录的新版快照需使用新版恢复工具。

### 排错与卸载

- 浏览器未弹出时加 `--no-browser`，打开终端打印的本机地址。启动后终端应保持运行。
- 记录为空时检查工作区、清单日期与日志搜索词。备份失败时检查空间、写入权限、目录链接与目标是否已存在。摘要不符时停用该副本，改用已验证的备份。
- 退出时按 Ctrl+C。卸载前在新目录试恢复，确认成功后仅移除专用程序目录和专用虚拟环境。若工作区位于程序目录内，先迁出并核验。不要连同原始书库、私有目录或独立备份一起删除。

## v1.9.0 断网演练工具预览

在可信的 v1.9 源码根目录使用已安装的 Python 3.11–3.13。短测无需模型和网络。首次测试先运行 `python -m civenthra.drill check`。每次使用临时合成数据，验证进程内 DNS/TCP 拦截、示例检索、课堂答题、六段图文课、知识图谱和恢复摘要，不读取个人书库。

### 从移动介质安装和回滚

将发行版 wheel 和同目录的 `SHA256SUMS` 带到离线机。另从可信渠道核对 wheel 的 SHA-256，不要只相信介质本身。在 PowerShell 运行以下命令，按实际位置调整路径。

```powershell
$wheel = 'D:\kit\civenthra_local-1.9.0-py3-none-any.whl'
$hash = Read-Host '输入已独立核对的 wheel SHA-256'
python -m civenthra.offline_kit verify --wheel $wheel --sha256 $hash
python -m civenthra.offline_kit install --wheel $wheel --sha256 $hash --target .\app-190
python -m civenthra.offline_kit run --target .\app-190 --sha256 $hash --workspace .\study-190
```

每次安装使用新目录，保留旧目录。回滚时关闭工作台，使用旧目标、旧摘要及对应的独立数据副本运行 `run`，不要将新版数据库直接交给旧版。可追加 `--assets 清单路径 --assets-sha256 可信清单摘要` 核验模型和资料。每行写 SHA-256、两个空格及同目录文件名。只核验，不复制或启动模型。

### 备份、验证与恢复

先停止写入，使用未占用的新目录。默认仅备份工作区中已有的知识图谱与课堂数据库，至少需要一个。备份为明文，校验摘要不证明来源可信。书库、模型、日志、视频、导出文件和凭证不在其中。恢复后要重新提供匹配的书库才能继续原章节。

```powershell
python -m civenthra.drill backup .\study-190 .\snapshot-01
python -m civenthra.drill verify .\snapshot-01
python -m civenthra.drill restore .\snapshot-01 .\restored-01
```

### 长时演练

在干净的物理断网机器上安装后，运行 `python -m civenthra.drill check --hours 72 --report drill-72h.jsonl`，每五分钟抽测一次，报告必须使用新文件。仅在信任已启动的本机服务时追加 `--model local --port 8080`，每轮发送一句合成问题。不使用云端。另行保留系统网络审计记录，检查休眠、重启和采样空缺。程序的完成标记只代表合成任务完成，不能证明整机无外联。72 小时物理断网验收尚未完成。

## v1.8.0 一分钟课件预览

安装后双击 `WebChat.bat`，选择「互动课堂」→「开始示例课」或打开已入库并建索引的章节，再点击「一分钟课件」。逐段核对原文、修改讲稿和场景描述，点击「核对导出」→「确认导出」。共六段，每段十秒。书库章节按模板摘取片段，讲稿可能截短或重复，请人工修订。编辑只用于本次导出。

- 默认不需要模型，打开工作区 `lessons/<编号>/index.html` 离线播放，另有字幕 `captions.srt` 和含出处的 `lesson.json`。本机文件为明文，仅在有授权的私有工作区使用。
- 可选 MP4 需要 FFmpeg（libass、libx264）、ffprobe 和中文字体。未选旁白时视频静音，短音轨补静音，超长音轨截至 60 秒。
- 本机 H3 需另行配置并授权。预录数字人和旁白分别使用工作区 `.private/avatar.mp4`、`.private/narration.wav`，沿用课程授权清单及文件哈希校验。导出前复查授权，失败后可取消可选项再试。导出的文件无法自动撤回，授权届满请停止使用并处理副本。禁止再分发。

## v1.7.0 离线互动课堂预览

安装后双击 `WebChat.bat`，在侧栏打开「互动课堂」→「开始示例课」，用《一分钟社会学》学习排队与社会规范。无需模型或网络。

- 也可填写已获准入库并建立索引的书号和章节号（从 1 开始）。课堂按原文片段套用精读模板，提供目标、大纲、讲解、思考问题和复习计划。每节生成 1–3 道原文填空，找不到可核对的依据时不生成课程。
- 在「追问关键词」输入原文中的词，如“规范”，点击「查原文」定位本章上下文。答题按原文精确匹配，提交后显示原句及位置。重新打开同一章会选中第一道未完成题。
- 「编辑课程」可修订目标、讲解、思考问题和复习计划，不改动原书或答案。答对的题号和确认保存的修订以明文保存在 `<workspace>/.private/classroom.sqlite3`。仅在个人工作区使用。「清除进度与修订」仅清除当前章节版本的数据。章节内容变化后需重新打开，旧版记录不会自动迁移或删除。

## v1.6.0 个人知识图谱预览

安装后双击 `WebChat.bat`，不用配置模型也能使用。

1. 在「离线示例」提问「排队为什么是一种社会规范？」，点击回复下的出处，再选「记入图谱」。也可从侧栏「知识图谱」手动新增关系。
2. 选择起点和终点类型，填写名称、关系和依据。例如「排队观察笔记（书籍）→ 举例说明 → 先到先服务（概念）」。核对出处与摘录后点击「确认保存」。再从另一本书关联同名同类型的概念，即可沿该节点查看两份依据。
3. 在「知识图谱」搜索、查看依据、编辑、删除或导出 JSON。支持人物、时间、事件、书籍、课程、物资和概念。重建会根据当前关系重新计算图谱，不能恢复已删除内容。

每个工作区最多 500 条关系，明文存放于 `<workspace>/.private/knowledge.sqlite3`。请使用个人工作区，避免放入共享或自动同步目录。只有手动确认的记录才会保存。出处与摘录是可以修订的个人笔记，系统不独立验证其真实性，也不会自动把它们发送给模型。删除只作用于当前记忆库及其图谱，原书、聊天、导出文件和备份仍保留。JSON 导出包含全部记录，请妥善保管。

## v1.5.0 协作研读预览

1. 安装后双击 `WebChat.bat`，在模型设置中填入可信本机服务的模型 ID 和端口。服务需支持流式对话和按提示返回 JSON。没有模型时仍可预览原文，或使用「离线示例」「我的书库」阅读。
2. 选择「协作研读」，用示例提问「排队为什么是一种社会规范？」。也可从已建索引的书库检索。选择一至四个角色，设置本次调用上限（1–4 次）。
3. 核对选中的一段原文、问题、模型和角色，逐次确认。研究员和翻译员分别研读原文，审校员可看到两者已完成的结果，教师只接收原文、问题及已有审校结果。角色共用同一本机模型，不会自动下载或修改书库。
4. 失败也消耗一次额度。有余额时可单独重试失败角色。引文未匹配原文或模型报告冲突时停止，请对照原文人工复核。文字匹配无法证明结论正确。确认凭据五分钟有效，本机模型服务可能记录输入。

## v1.4.0 对话工具预览

安装后双击 `WebChat.bat`，在输入框下方选择「对话工具」。使用下列固定中文句式，先核对范围、目的地和费用，再取消或确认一次。确认五分钟有效，关闭网页不会中止已执行的任务。

- `搜索书库 月球` 最多显示三段原文。将下方的 1 换成已入库并建好索引的书号。
- `翻译 #1` 仅向可信本机服务 `127.0.0.1:8080` 的 `local` 模型发送未译章节。须有翻译许可。中断后重新预览同一句可续译。
- `导出原文 #1` 或 `导出译文 #1` 将完整章节保存至书库的 `exports/`。需要支持硬链接的文件系统，例如 NTFS。
- 联网默认关闭。如需联网，在激活环境后运行 `python -m civenthra.webchat --allow-catalog`。用 `采集目录 光学` 向 OpenAlex 请求最多十条元数据，可能消耗 API 额度。按下方采集指南人工复核授权后，输入 `下载已复核书目` 或 `重试已复核下载`，每次最多十条。下载到隔离区后仍需核验、入库、建索引。中断后先检查队列，再重新预览。

## v1.3.2 本机 Web 对话工作台

安装后在 Windows 双击 `WebChat.bat`，或在已激活的 Python 环境运行 `python -m civenthra.webchat`。浏览器自动打开本机随机端口。结束时在启动窗口按 Ctrl+C。已内置 React 页面，无需 Node.js 或外部 CDN。

- 默认使用离线示例。点击建议问题、回车发送、追问“给我另一个例子”，点击章节标签核对出处。我的书库使用 staging/bulk，可通过 `--workspace` 指向其他已建索引目录。
- 本机模型模式只连接 127.0.0.1 上支持流式回复的 llama.cpp 兼容服务。填写模型 ID 与端口。支持标题、粗体、行内代码与代码块，不执行 HTML。允许拖入一个 UTF-8 TXT 或 MD 文件（最多 24 KB、6000 字符），复核后发送。含附件的轮次不进入上文。服务可能记录输入，停止接收无法撤回已提交的请求。
- 仅手动暂存标题与问题，使用浏览器 sessionStorage 明文存储，与桌面历史分开。共享设备请主动删除记录并关闭页面。教育制作、日志、物资、云端对话等仍使用 `EducationCenter.bat`。
- 开发者重新构建时运行 `npm --prefix frontend ci --ignore-scripts` 和 `npm --prefix frontend run build`。同步提交源码、锁文件、许可和静态资源。

## v1.3.1 对话工作台

启动即进入对话。左侧可打开书库、日志、物资、清单和助手；在其他页面点击“返回对话”即可回到当前会话。底部切换模式，右上角“原文与设置”可查看模型参数。点击引文展开右侧原文，窄窗口下收起原文即可恢复左栏。保存问题后可按标题搜索，双击打开。勾选“显示归档”后可用归档按钮恢复会话。

在输入框下方选择模式。默认仍是“离线查书”。生成式对话与书库检索分开，生成内容未经核实，不执行工具，不自动读取文件。

1. 本机对话。先启动可信的 llama.cpp 或兼容服务，选择“本机”，填写实际模型 ID 与端口（默认 8080）。程序只访问本机回环地址的 /v1/chat/completions 。可勾选携带上文，从勾选后开始保留最近三轮，取消、切换模型或新建会话即清空。每轮确认前可核对完整消息。
2. 可选云端。仅在启动前设置环境变量 `CIVENTHRA_ENABLE_DEEPSEEK=1` 时显示 DeepSeek。通过安全的本机环境配置 `DEEPSEEK_API_KEY`，勿把密钥填入对话、模型名或仓库。按[服务商说明](https://api-docs.deepseek.com/)填写可用模型 ID。云端接收模型参数、系统提示与单次确认的问题，不附带历史、书库、日志或附件。请先自行移除敏感信息。服务可能计费或记录输入，停止接收不能撤回请求。移除启用变量并重启即可关闭。
3. 故障处理。检查端口、模型名或密钥，缩短问题或取消上文后手动重试。不会自动重试或切换到云端。模型选择仅影响自由对话。翻译、选文和课程仍沿用原配置。

验证范围为本机模拟 HTTP 服务与云端模拟响应，未验证具体模型质量、真实云端账号或账单。

## 离线查书

安装后运行 `python -m civenthra.center`，Windows 也可以双击 `EducationCenter.bat`。输入“排队为什么是一种社会规范？”，再问“给我另一个例子”。点击“查看原文”在右侧定位章节摘录。回车发送，Shift+Enter 换行。

默认使用原创示例。要查书，先在教育页选择已建索引的书库，再取消原创示例。切换来源、打开其他会话或新建前，请先手动保存问题。标题和问题以本机明文保存，重新打开时不恢复原文或授权。归档可恢复。停止接收会忽略迟到的结果，已经开始的请求可能继续运行。

当前使用关键词检索和有限的追问规则，追问会轮换已有命中，只有一条时可能重复。可单次复核并发送当前问题和本轮摘录到本机模型选文。用户试用和输入法兼容性验证仍在进行。

## 产品规划与六语目标

v1.3.0 开放模型对话试用。下表为分阶段目标，未验收的能力仍在规划中。

| 里程碑 | 拟交付内容 |
|---|---|
| v1.2–v1.4 | 中文对话工作台、会话与成果并排、多模型设置、经确认的工具调用 |
| v1.5–v1.6 | 多角色协作、可控长期记忆与个人知识图谱 |
| v1.7–v1.8 | 互动课堂、可复核的课程与媒体生产流程 |
| v1.9–v2.0 | 断网安装、恢复演练与中文离线工作台验收 |

优先完善简体中文，保持已有英文功能可用。中文十项主流程及用户试用通过后，独立验收完整英文体验，再逐种扩展法语、俄语、西班牙语和阿拉伯语，四者上线顺序待定。目标覆盖联合国六种正式语文。每种语言分别核查界面、检索、回答、翻译、字幕和语音。阿拉伯语还要验证从右到左排版与双向混排。

[完整规划与验收条件](ROADMAP.md) · [项目执行规则](AGENT.md) · [规划技能](.agents/skills/civenthra-roadmap/SKILL.md)

## 开始采集书目与图书

从本页即可开始采集。需要 Python 3.11 或更新版本；只采集目录时，无需配置
模型、llama.cpp 或离线问答服务。当前通过命令行操作。

### 1. 下载并安装

Windows 打开 PowerShell，依次运行：

```powershell
git clone https://github.com/civenthra/civenthra.git
cd civenthra
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-deps .
```

如果没有 Git，点击本页 **Code → Download ZIP**，解压后在包含 `pyproject.toml`
的文件夹打开 PowerShell，再运行上面最后两条命令。直接调用虚拟环境中的 Python，
无需执行环境激活脚本。macOS/Linux 使用 `python3 -m venv .venv` 创建环境，
并将后续命令中的 `.\.venv\Scripts\python.exe` 替换为 `.venv/bin/python`。

### 批量采集 Internet Archive 与 OpenAlex

[十万级批量采集指南](docs/BULK.md)提供 803 组 STEM 主题自动翻页、跨批次去重、
正文地址解析、复核后批量下载、校验和断点续跑。先用 3 条元数据试跑。

```powershell
.\.venv\Scripts\python.exe -m civenthra.bulk harvest --source ia --query mathematics --page-size 3
.\.venv\Scripts\python.exe -m civenthra.bulk status
```

十万条规模通过合成书目离线测试。实际能取得的正文数量取决于来源开放情况、配额和逐项复核。

**离线复核工作台**支持搜索、备选来源比对、质量提示和批量勾选。
接着上面的 IA 示例，先解析文件，再生成复核页。

```powershell
.\.venv\Scripts\python.exe -m civenthra.bulk resolve --limit 3
.\.venv\Scripts\python.exe -m civenthra.bulk export --state ready --alternatives --limit 100 --output staging/ready.jsonl
.\.venv\Scripts\python.exe -m civenthra.bulk review staging/ready.jsonl --output staging/ready-review.html
```

双击打开本机的 `staging/ready-review.html`。清单含私人数据，请勿分享。
勾选导出后按[批量指南](docs/BULK.md)完成复核确认。若无可用文件，请换主题再试。

### 入库后离线检索

完成复核入库后，按[离线书库指南](docs/BULK.md#offline-library--从入库到离线检索)
完成自动分章、PDF 提取、可选 OCR 和本地整书翻译。原文和机器译文可独立导出。

```powershell
.\.venv\Scripts\python.exe -m civenthra.library sync --limit 10
.\.venv\Scripts\python.exe -m civenthra.library search "太阳轨道"
```

### 跨学科图谱与离线引用问答

建好索引后，可以查看主题关联并提取带出处的原文。可选用本机模型选句。
[查看证据、运行条件及规模测试](docs/BULK.md#evidence-and-topic-graph--引用问答与跨学科图谱)

```powershell
.\.venv\Scripts\python.exe -m civenthra.library graph --limit 10
.\.venv\Scripts\python.exe -m civenthra.library ask "月相周期是什么"
```

### 一分钟社会学

无需模型或书库即可播放原创双语示例。[从原著制作课程](docs/BULK.md#one-minute-lessons--一分钟学科课程)

```powershell
.\.venv\Scripts\python.exe -m civenthra.lesson demo --output staging/queue
Start-Process staging/queue/index.html
```

可选视频导出需安装 FFmpeg（libass、libx264）及中文字体。加上 `--mp4` 可同时生成一分钟本机视频，示例默认无声。

### 本机助手

打开“助手”，输入问题并勾选来源。点击“本机预览”无需模型。日志和物资可另填筛选词，留空时显示最近 3 条文字日志和最多 4 项物资（不足优先）。书库使用教育页所选目录，按问题检索最多 3 条原文。每条最多 512 个字符。点击列表选择摘录，填写本机模型名，复核后确认发送一次。

仅向 `127.0.0.1:8080` 的 llama.cpp 兼容服务发送问题、所选文本和模型请求参数。不会附加视频、附件路径或出处标签。请检查正文中的个人信息，仅使用可信的本地服务，服务自身可能记录输入。清空不能撤回已发送内容。助手只返回最多 3 条经逐字核对的摘录，不生成处置建议，不改写记录。

### 离线工作台

安装后双击 Windows 版 `EducationCenter.bat` 或运行 `python -m civenthra.center`。教育页保留书库和课程。日志页可写笔记、检索、关联本机 MP4、MOV 或 WebM，并交给默认程序播放。视频只保存路径，移动原件会使链接失效。物资页按名称和单位记录每次盘点，低于自定下限时提示。日常页按日期保存四项生活与学习清单。

日志、物资与清单以明文保存在用户主目录 `.civenthra/private/workspace.sqlite3`，默认不进入模型，也不写入书库。请使用受保护的本机账户，检查系统同步设置，退出后单独备份目录与视频原件。此桌面原型不提供生命保障决策。

### 离线教育中心

安装后在 Windows 双击 `EducationCenter.bat`，或在已激活的环境运行 `python -m civenthra.center`。需要带 Tk 的 Python。
点击“播放示例”即可体验，勾选 MP4 另需 FFmpeg。选择含 catalog.sqlite3 的已入库目录，每次索引最多 10 本，书目显示前 50 本，检索和原文问答覆盖整个索引。输入书号可翻译或起草课程，本机模型端口为 8080。译文按相同模型和目标语言导出为 JSONL。请在输出目录编辑 draft.json，审阅后选择该文件制作课程。输出保存在当前工作目录的 staging/education 下。

### 2. 查看来源并采集一小批书目

在项目文件夹内运行：

```powershell
# 列出当前可执行的 7 个元数据入口。
.\.venv\Scripts\python.exe -m civenthra.collect list

# 获取 3 条 DOAB 元数据，并保存 SHA-256 回执。
.\.venv\Scripts\python.exe -m civenthra.collect sync-catalog doab --output ./staging/catalogs/doab-sample.jsonl --limit 3 --max-pages 1

# 下载 Gutenberg 的完整官方压缩目录。
.\.venv\Scripts\python.exe -m civenthra.collect sync-catalog project-gutenberg --output ./staging/catalogs/pg_catalog.csv.gz --max-bytes 33554432
```

这些输出是目录或元数据，尚不是书籍正文；每份输出附有 `.receipt.json` 回执。
如果目标文件已存在，请换用新文件名，目录同步不会覆盖历史输出。

| 采集入口 | 当前可自动获取的内容 |
| --- | --- |
| Project Gutenberg | 完整官方目录快照 |
| DOAB | 图书／章节元数据及链接 |
| OpenEdition Books | `books` 集合元数据，含章节 |
| NCBI Bookshelf | `nbk_meta` 元数据；只有部分条目提供全文 |
| Internet Archive | collect 获取首页快照，bulk 支持批量翻页和逐项文件解析 |
| 英文 Wikisource | 官方转储文件的校验和清单 |
| 中文 Wikisource | 官方转储文件的校验和清单 |

### 3. 下载已复核的图书文件

先确认具体版本及可公开访问的文件，按照[完整采集指南](docs/COLLECTION.md)中
“逐项复核清单”的示例，在本地创建 `reviewed-items.local.json`。填写来源及条目
标识、下载地址、文件名、访问标志、适用地域和权利依据；下载主机必须在对应来源
白名单内。完成后运行：

```powershell
.\.venv\Scripts\python.exe -m civenthra.collect fetch ./reviewed-items.local.json --staging-dir ./quarantine
```

下载成功后，文件进入 `quarantine/<source_id>/<item_id>/`，并附 SHA-256 回执。
核对书名、作者、版本、完整性及文件质量后，再导入自己的书库。目录入口目前不会
自动解析全部出版社正文链接、将维基转储拆成逐本图书，或一键下载整个书库。

### 来源范围、STEM 与容量

- [完整操作指南及复核清单示例](docs/COLLECTION.md)
- [7 个入口的真实联网验收记录](docs/COLLECTION_LIVE_CHECK.md)
- [68 条历史来源服务记录与方法](docs/HISTORICAL_SOURCES.md)：
  逐项区分历史注册、探测和当前公共版可执行支持。
- [全部 803 条 STEM 种子](docs/stem_seeds.json)：这是检索主题，不是 803 本书。
- [来源容量与学科分布附件](https://github.com/civenthra/civenthra/releases/tag/v0.2.0)：
  提供注明日期的 Word、PDF、Markdown 和 JSON；不同平台统计口径不同且存在重叠，
  尚未建立跨源去重图书总量。

## 当前边界

- 这是研究和教育原型，不是航天、医疗、心理、救援或设备操作认证系统。
- 引用可追溯不等于答案正确；重要结论仍需人工核验原文和适用条件。
- `civenthra.airgap` 是进程内出站连接限制与自检，不是操作系统防火墙、
  隔离网络或物理断网。
- 使用者应自行确认书库和模型的来源、许可、适用地域与用途。
- 医疗、食品、饮水、电气、结构和生存操作问题默认拒答；只有检索片段带有
  仍在有效期内的专业审核记录时才进入模型。历史资料不会被冒充为现代指令。

## 架构

```text
ingest -> index -> retrieve -> local model -> cited answer
```

- `civenthra/ingest.py`：清洗、切块并建立本地索引。
- `civenthra/index.py`：BM25 检索及可选的本地向量重排。
- `civenthra/rag.py`：让本地模型基于检索证据回答。
- `civenthra/cli.py`：命令行界面。
- `civenthra/serve.py`：仅绑定回环地址的本地网页服务。
- `civenthra/airgap.py`：进程内网络限制与验证。
- `civenthra/scene_backend.py`：可选本地场景生成适配器。

## 语言支持

回答提示现支持英文和简体中文。`auto` 根据问题自动选择语言，也可以显式
指定 `en` 或 `zh-CN`。来源片段保留原文，译文必须标明，不能静默替换原文。

```powershell
python -m civenthra.cli --lang en -q "What does the local evidence say?"
python -m civenthra.cli --lang zh-CN -q "本地资料有什么依据？"
```

网页 API 同样接受 `"language": "auto"`、`"en"` 或 `"zh-CN"`。现有浏览器
界面文字仍以中文为主；界面翻译与已经完成的双语回答链路分开验收。

## 本地配置

```powershell
Copy-Item config.example.json config.local.json
Copy-Item authorizations.example.json authorizations.local.json
python -m pip install --no-deps .
python -m civenthra.ingest
python -m civenthra.cli --lang auto
```

语音是与核心包隔离的可选能力。安装 `.[voice]` 或 `.[voice-edge]` 前应单独
审查依赖和联网影响。

本地配置、语料、索引、模型和输出均不进入 Git。不得提交密钥、Cookie、
平台账号标识、参考声音或肖像。

## H3、语音与数字人边界

MiniMax H3 和 WanGP 是另行安装、受独立许可约束的可选场景生成后端，
不是本项目的开源组成部分。本仓库不分发其代码、权重或安装器；H3 默认
关闭，只有本地授权记录同时包含适用地域、用途范围、许可证摘要、证据索引、
复核人和有效期，且状态为已批准时才运行。示例文件默认为待审批，不能直接启用。

声音克隆默认拒绝运行。持有参考音频不等于获得授权，必须另行记录声音
主体的明确许可，并满足上游模型条款。本地授权会绑定参考音频的 SHA-256，
记录到期日，并强制 XTTS 的非商业约束；更换音频后旧授权立即失效。公开仓库
不包含参考音频、肖像、数字人模型或平台凭据。

`canon/rights-manifest.json` 对每本目录书、译文、音频、视频、音色和肖像采用
默认不公开策略；只有补齐授权证据才可加入公开资产。该边界由
`scripts/validate_rights.py` 强制检查。

## 无版权合成演示

可复现黄金路径只使用本项目原创的虚构文本：

```powershell
python examples/synthetic_demo.py --lang en
python examples/synthetic_demo.py --lang zh-CN
```

## 发布验证

```powershell
python scripts/open_source_audit.py
python scripts/validate_rights.py
python scripts/git_history_audit.py
python -m pytest -q
python scripts/build_sbom.py --output out/civenthra.spdx.json
```

`release-manifest.txt` 是公开文件精确白名单。新增跟踪文件或已从当前树删除但
仍留在历史中的文件都会触发发布门禁。零字节或损坏媒体不能作为演示证据。完整说明见
`docs/OPEN_SOURCE_READINESS.md`。

## 社区与方向

- 架构：`docs/ARCHITECTURE.md`
- 公开采集：[首页快速上手](#开始采集书目与图书)及[完整操作指南](docs/COLLECTION.md)
- 路线图：`ROADMAP.md`
- 变更记录：`CHANGELOG.md`
- 参与贡献：`CONTRIBUTING.zh-CN.md`
- 治理与维护者：`GOVERNANCE.md`、`MAINTAINERS.md`
- 安全与支持：`SECURITY.zh-CN.md`、`SUPPORT.md`

## 许可证、安全与贡献

本项目源代码采用 Apache-2.0，见 `LICENSE`。该许可证不会自动覆盖第三方
软件、模型、资料或生成物。贡献前请阅读 `THIRD_PARTY_NOTICES.md`、
`SECURITY.md` 和 `CONTRIBUTING.md`。

## 项目方向

长期方向是面向长期离线环境的知识、教育、生活指导和日志系统，并探索
火星长期驻留情景。方向声明不代表当前版本已经达到任务就绪、专业认证
或安全关键系统标准。
