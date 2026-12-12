# Batch collection / 十万级批量采集

Use Python 3.11+ with SQLite 3.35+. Install from the [homepage](../README.md)
or run the module from the repository root. The wheel includes all 803
[label/query pairs](stem_seeds.json). Only `harvest`, `resolve` and `fetch`
contact external services. No models or extra Python libraries are needed.

用 [首页安装步骤](../README.zh-CN.md) 安装。下文的 `python` 指虚拟环境中的
Python，Windows 可替换成 `.\.venv\Scripts\python.exe`。默认私有目录
`staging/bulk` 保存 SQLite 账本、回执及文件。需要换盘时，在每条命令的子命令前
加入同一个 `--workspace D:/my-library`。开始前确定目录，回执绑定本机绝对路径。
不要提交工作目录、复核文件或密钥，也不要让其他人向工作目录写入文件。

## Evidence and topic graph / 引用问答与跨学科图谱

Run after `library sync` with the same workspace. Existing 0.5.0 chapter
indexes are compatible. Use Python 3.11+ with SQLite 3.35+, FTS5 and JSON1.
Start with the local item number printed by list. Replace example item 1 and
the sample question with a book and topic in your own library.

完成章节索引后使用相同的工作目录。可继续使用 0.5.0 的索引。把示例书号 1
和问题替换为本机书库实际内容。命令输出为 JSON，可供本地工具读取。

```sh
python -m civenthra.library list
python -m civenthra.library graph --limit 20
python -m civenthra.library graph --item 1 --limit 10
python -m civenthra.library ask "What is a lunar cycle?"
python -m civenthra.library ask "月相周期是什么" --item 1 --language zh-CN
```

**Graph** returns pairs of catalog discovery labels and the number of indexed
item IDs shared by each pair. An example book with its source and hash witnesses
each edge. With an item number, edges connect books sharing labels. For global
pairs only the first 16 distinct labels per book in lexical order are used.
For related books this limit applies to the focus book. The output limit is 100.
A book with just one label contributes no global pair. Multiple editions may
count separately. Associations describe how items were found, without asserting
factual agreement or causation.

全局图谱列出共同命中同一书目的检索主题及数量，并给出示例书目。
指定书号后返回共享主题的相关书籍。每本书按字典序最多取 16 个标签，
单书模式仅限制中心书。不同版本可能分别计数。仅有一个主题时，全局图谱
可能没有关联。关联来自采集记录，不能证明书中观点或因果关系。

**Ask** returns up to three numbered excerpts from indexed original-language
text, including OCR output. It checks the source files against their receipts.
The default is keyword retrieval without a model. Use words from the source
language. The language option changes notices, not the wording of a quotation.
Use search to include machine-translated drafts. A match can be irrelevant.
Verify relevance, context and OCR against the edition cited.

问答默认直接摘录匹配的原文，最多三段，包含出处、章节、原始文件哈希和主题。
答复前会重新校验相应源文件。请用原文语言提问，译稿可用 search 检索。
摘录来自索引中的文本，可能含 OCR 错误。核对原件和上下文后再引用。
这个命令独立于旧版问答网页，不会自动改动其书库。

```sh
python -m civenthra.library ask "lunar cycle" --model local-model --port 8080 --limit 5
```

Optional model mode sends the question and up to ten short original excerpts
to a trusted llama.cpp service on 127.0.0.1. The model may select exact
quotes only. Results with invented text or invalid source IDs are rejected.
The model alias must match your server. No remote fallback. The safety review
gate still applies. Admission does not constitute professional review.

可选本机模型仅负责从最多十条候选片段中选句。程序逐条比对引文和来源编号，
拒绝无法对应的结果。服务须由使用者在本机启动，不向外部模型回退。
普通入库不具备专业审核资格。无证据或触发安全限制时不提供操作建议。

**Reproduce the scale check** from a source checkout with
`python scripts/benchmark_library.py --books 100000`. It creates 100,000
synthetic book records with three very short sections and two topic labels
each in a temporary SQLite database. It checks exact book and section matches
and the topic edge weight. This measures index operations only. It excludes
network, full books, OCR, file verification and model inference.

规模测试使用临时数据库和合成短章节，核验十万条书目、三十万段及主题共现。
完整著作的实际容量、耗时和模型表现需要独立测量。

## Offline library / 从入库到离线检索

Use Python 3.11+ with SQLite FTS5. Run after **admit** in step 4.
This local chapter index is separate from the original canon-based answer service.
It does not change the shared canon or automatically add chapters to AI answers.
Back up the complete private workspace with all writers stopped. Its database now
contains readable text, translations and search terms. Do not publish it.

完成第 4 步入库后运行。命令沿用批量采集的工作目录，可在子命令前指定
`--workspace D:/my-library`。使用带 SQLite FTS5 的 Python 3.11 或更新版本。
本地索引和原有问答服务相互独立。书库数据会包含原文、机器译文和索引词，
请停止写入后整体备份，切勿上传。

```sh
python -m civenthra.library sync --limit 10
python -m civenthra.library list --limit 20
python -m civenthra.library search "solar orbit"
python -m civenthra.library search "太阳轨道"
```

- The first sync verifies receipts and indexes up to ten admitted books.
  Repeat for additional batches. Failed books are listed with their errors.
  Lookup uses local keyword matching and returns a section excerpt, source ID,
  URL, hash and translation label. Search reads the last indexed snapshot.
  Use `python -m civenthra.bulk verify` to check the current files.
- 运行 sync 复核文件回执并建立索引。重复运行会跳过已处理的相同文件，
  每本独立提交，单本失败不影响其余书籍。list 可用 `--after-id` 翻页。
  检索读取已建立的快照，返回片段、来源、章节、哈希和译文标识。
  当前分词针对中英文，检索时不会自动翻译查询词。
- UTF-8 TXT works directly. PDF requires local Poppler command-line tools
  `pdfinfo` and `pdftotext`. For scanned pages also install `pdftoppm`,
  Tesseract and the appropriate language packs on PATH. They are optional,
  separately distributed tools. Use updated tools and isolate untrusted files.
  Only process reviewed inputs. Default OCR runs on pages with no alphanumeric
  text. A page number alone may suppress OCR on a scanned page.
- TXT 使用 UTF-8。PDF 文字层依赖 Poppler 的 pdfinfo、pdftotext。扫描页还要
  pdftoppm、Tesseract 和相应语言包，各命令需在 PATH 中。默认按页判断，
  可用 `--ocr never` 跳过识别，或用 `--ocr always --language eng+chi_sim`
  强制中英文识别。工具缺失时按书报告错误。按中英文标题、Markdown 标题
  和长度分段，每段最多 20,000 字符，分段编号未必等同原书章号。
  单份 PDF 上限 10,000 页。质量与篇章顺序请对照原件检查。

For an existing local rapidocr-onnxruntime installation, choose
`python -m civenthra.library sync --engine rapidocr`. Poppler is still required.
RapidOCR uses its own installed models. The language argument only controls
Tesseract. Neither engine nor any OCR model is bundled.

若已有 rapidocr-onnxruntime 环境，可在该环境运行
`python -m civenthra.library sync --engine rapidocr`。仍需 Poppler。
RapidOCR 使用其本地模型，语言包参数仅适用于 Tesseract。

### Local translation and export / 本地整书翻译与导出

Replace 1 with the item number from list. Use a trusted local llama.cpp
server already running on loopback, with the matching model alias. The
collector neither downloads weights nor starts a cloud service. Only start
translation after checking the rights for the specific book, translation
and intended use. Use a distinct model label for each model revision.

以下用 1 举例，请替换为 list 返回的 item 编号。启动本机可信的 llama.cpp
服务，端口、模型别名应与实际配置一致。确认具有翻译许可后再执行。
对每个版本使用独立的模型别名，避免断点续跑时混入不同模型的译文。

```sh
python -m civenthra.library translate --item 1 --target zh-CN --model local-model --port 8080 --confirm-permission
python -m civenthra.library export --item 1 --target zh-CN --model local-model --output staging/translation.jsonl
python -m civenthra.library export --item 1 --output staging/original.jsonl
```

Translation uses the loopback chat completions endpoint. Each completed section
is saved and searchable separately. Rerun the same command after interruption.
Outputs are drafts, not verified translations. Exports require all sections
and a new output path. Each UTF-8 JSONL line includes a section and its citation.

仅连接 127.0.0.1 上指定端口。目标语言可改为 en。按段保存、原译分离，
中断后重复同一命令即可继续。机译草稿需人工校对，程序无法保证没有漏译。
完整导出要求每段都已保存，使用新的输出文件名。若指定
`sync --item 1 --rebuild`，成功后该书的旧索引及机译草稿将被替换，
请先备份。提取失败则保留原有记录。
## Review desk / 离线复核工作台

**v0.4.0** · Run these commands after discovering records and resolving IA files.
Use a new output name for each export. No server, browser extension or cloud
account is required for review. Use only local files generated by your own CLI.

完成检索和 IA 文件解析后，用以下命令生成复核页。只打开自己生成的页面。
每个页面最多 5,000 行、输入不超过 16 MiB。建议先看 100 条。
复核页内含本机路径和书目，请保存在私人目录，避免上传或分享。

```sh
python -m civenthra.bulk export --state ready --alternatives --limit 100 --output staging/ready.jsonl
python -m civenthra.bulk review staging/ready.jsonl --output staging/ready-review.html --lang zh-CN
```

Open the HTML file in a local browser. Switch languages with English / 简体中文.
Use the filters, inspect the evidence and select reviewed rows. Export a
selection to the browser download folder. Pass the saved file to **approve**
in step 3, then **fetch** in step 4. Confirm only the rows you actually reviewed.
Selections persist across filters and pages within the tab. Reloading resets them.
The page never starts a download from a publisher or approves a record.

在浏览器打开生成的 HTML 文件。筛选来源、搜索书名，核对版本、主机和授权。
选中项跨筛选和翻页保留，刷新会重置。导出所选后，在浏览器下载目录找到
`ready-selection.jsonl`，把其路径交给第 3 步的 `approve`。网页只生成清单，
正文下载仍由第 4 步的 `fetch` 执行。用上次输出的 `last_id` 配合
`--after-id` 查看下一批。

### File inspection / 下载后检查

```sh
python -m civenthra.bulk export --state downloaded --quality --unique --limit 100 --output staging/inspection-1.jsonl
python -m civenthra.bulk review staging/inspection-1.jsonl --output staging/file-review.html --lang en
```

Review flagged files and compare their contents with the original edition.
Use the resulting `downloaded-selection.jsonl` as the input to **admit**.
Text inspection samples the first two million characters for replacement
characters, control characters, repetition, title and page-number gaps.
PDF inspection samples 256 KiB from each edge for raw structural markers.
Compression can hide markers. These hints cannot establish completeness,
readability, OCR accuracy or safety. No PDF objects are executed or extracted.

检查文本过短、乱码、重复行、开头未匹配书名和可识别页码跳号等提示。
PDF 仅抽查文件两端的结构标记，压缩内容可能误报。仍需人工确认完整性、
可读性和文件安全。导出合格记录后，将 `downloaded-selection.jsonl`
交给 `admit`。如果只有少量记录有问题，可分批处理。

### Alternate locations and storage / 备选来源与磁盘容量

- `export --alternatives` adds other open PDF locations and up to 20 matching
  edition records per item. Omit `--unique` when comparing separate copies.
  Older catalogs gain alternate URLs on a new hit for the same source ID.
- `switch W123 --url https://books.example.org/other.pdf` is an example
  subcommand. Substitute a ready or failed OpenAlex ID and a previously
  discovered URL for that exact work. This archives the previous review,
  returns the record to ready and requires a fresh export and approval.
- `fetch --fallback --limit 100` prioritizes independently approved records with
  the same DOI after a file fails. No approval carries over. Each attempt counts
  toward the limit. A failed attempt still returns exit code 1 even if a backup
  succeeds. Already downloaded DOI groups are skipped in this mode.
- The progress estimate is approximate. `status` reports free MiB. File transfers
  require room for the byte limit plus `--reserve-mib` (default 256). Transient
  service failures increase delays. Quota and access rules remain in effect.

同一 OpenAlex 记录可通过 `switch` 切换到已发现的备用 PDF 地址，切换后需重新
导出、复核。不同记录之间用 `fetch --fallback` 优先尝试 DOI 相同且各自已获批的
副本。每条尝试都占本轮限额，失败记录依旧保留。该模式跳过已有下载记录的 DOI 组。
进度和剩余时间按本轮估算。磁盘空间低于单文件上限加预留空间时停止，
腾出空间后可以续跑。遇到临时错误会按服务增加等待时间。

## Reliable batches / 可靠续跑（v0.3.1）

Only harvest creates a workspace. Stop all writers before moving the complete
folder, including the SQLite files and quarantine. Use the new workspace path
and rerun verify. Re-export inspection files after a move. Historical receipt
paths stay intact. Invalid files are excluded from exports and reported with
exit code 1. Verification of zero files also exits 1. A missing workspace exits 2.

停止所有写入后整体复制工作目录，保留 SQLite 相关文件及 quarantine。
用新路径运行 verify，再重新导出复核清单。原始回执不改写。
缺失目录返回 2，零文件校验或导出时发现失效文件返回 1。失效文件不进入清单。

For the next export batch pass `--after-id N` using the previous `last_id`
with identical filters. Restart from the first page to include newly eligible
earlier IDs. Ordinary query errors are retried after other topics on the next
run. Quota, credentials and persistent network failures stop the job.
Limited retries rotate through failed items. A later hit can supply a missing
OpenAlex PDF before review. No existing approval is transferred to another URL.

分批导出时保持筛选条件不变，把上次返回的 last_id 传给 `--after-id`。
新进入复核队列的早期编号需要从头检查。普通查询失败留待下一轮，
优先跑其他主题。限流、认证异常和持续网络故障会中止任务。
小批重试轮换处理，后续检索可补充此前缺失的 PDF，已有审批不会转给新链接。

## 1. Discover / 获取书目

```sh
python -m civenthra.bulk harvest --source ia --query mathematics --page-size 3
python -m civenthra.bulk resolve --limit 3
python -m civenthra.bulk harvest --source openalex --query mathematics --page-size 3
python -m civenthra.bulk status
python -m civenthra.bulk export --state all --output staging/catalog.jsonl
```

- IA uses [Advanced Search](https://archive.org/advancedsearch.php) for English
  texts and [item metadata](https://archive.org/developers/md-read.html) to find
  a listed DjVuTXT file. `--profile ten` uses the [ten historical collections](HISTORICAL_SOURCES.md#stem-workflow--理工科专项).
  `opensource` and `all` select the open-source collection and all collections,
  respectively. Restricted and lending items are excluded. OCR may be imperfect.
- OpenAlex filters OA books, sorted by citations, and selects an open location with a
  direct HTTPS PDF, without a query string. Missing files remain visible as `no_pdf`.
  [Cursor pages after the first](https://help.openalex.org/api/paging/) require an
  [OpenAlex key](https://help.openalex.org/api/authentication/). Set the private
  environment variable `OPENALEX_API_KEY` before multi-page runs. It goes only to
  the OpenAlex metadata endpoint. Check the account budget and each site's rules.
- IA 可选历史十馆、`opensource` 或全站，按标识符排序。用 `resolve` 逐条查询
  文件列表，找出可访问的 OCR 文本。OpenAlex 获取开放专著及外部 PDF 位置，
  翻到第二页需在本机设置 `OPENALEX_API_KEY`。先检查服务额度和自动访问规则。
  `--query` 可重复指定。书名、检索结果、许可标记均需核实。

## 2. Scale and resume / 扩大规模与续跑

```sh
python -m civenthra.bulk harvest --source ia --stem --profile ten --pages-per-query 3 --max-pages 2409
python -m civenthra.bulk harvest --source openalex --stem --pages-per-query 3 --max-pages 2409
python -m civenthra.bulk resolve --limit 100000
python -m civenthra.bulk status
```

These are **large network jobs**. Choose either route or run sequentially.
Start with `--max-pages 2` and `--limit 10`. Per source, 803 × 3 × 100 gives at
most 240,900 raw hits before filtering and overlap. Each IA resolution adds
one lookup. At least two seconds separate operations. Budget over 55 hours
for 100,000 lookups alone. A download pass takes additional time and storage.
One writer per workspace. Keep the workspace private and at a fixed path.
Use `--workspace PATH` before each subcommand to change the default.

每条来源独立运行，按需要选择。默认单次最多 1 页、每页 100 条。每个主题累计最多
3 页，`--max-pages` 控制单次页数。运行同一命令从上次提交的页或文件继续，
提高 `--pages-per-query` 可扩展深度。更换查询、馆藏或每页条数会产生新进度，
已有来源标识仍去重。书目随时间变化，分页不能保证完整覆盖。只允许一个写入进程。
十万次文件解析单是间隔就超过 55 小时，下载还需另计时间和磁盘空间。

SQLite commits pages and cursors together. Source + ID identifies each record.
Topic matches are retained. `--unique` selects one candidate per normalized DOI,
falling back to title + author + year when complete, then source ID. These
groups are estimates. Other copies remain available without `--unique`.
For downloads, `unique_files` counts different SHA-256 values.

## 3. Review and queue / 复核与排队

```sh
python -m civenthra.bulk export --state ready --unique --limit 100 --output staging/selection.jsonl
```

Keep only individually checked lines in a local UTF-8 JSONL file. Remove any
unverified item. Check the exact edition and URL, automation permission, license
or public-domain status for your territory, and absence of restrictions, lending
requirements, DRM and dark status. The default evidence URL is the landing page.
Add a top-level `"evidence_url"` with the specific HTTPS evidence if needed.
Leave `record` intact. Separate batches by territory, rights basis and trusted
hosts. The example parameters below are illustrative. **Only confirm after review.**

每行保留一本已复核的书，删除未核实的行。按适用地区、依据和下载主机分批。
核对版本、来源、访问条件及授权，排除受限、借阅、隐藏和加密内容。
如详情页不足以证明授权，请在该行顶层补充 `evidence_url`。不能修改 `record`。
确认参数表示已逐项核实本批次，不要原样套用示例地区、授权依据、人员或域名。

```sh
python -m civenthra.bulk approve staging/selection.jsonl --territory US --basis public-domain --reviewer local-reader --confirm-reviewed
```

For an OpenAlex selection, provide each exact lower-case PDF and redirect
host with `--allow-host`. No wildcard. The publisher controls the file.
For example, after reviewing a separate open-license batch, use

```sh
python -m civenthra.bulk approve staging/oa-selection.jsonl --territory CN --basis open-license --reviewer local-reader --allow-host books.example.org --confirm-reviewed
```

可选依据为 `public-domain`、`open-license` 或 `explicit-permission`。
外部 PDF 须显式指定实际下载和跳转域名，重复使用 `--allow-host`。IA 仅接受
官方文件及限定的数字编号存储节点。任一行不合格则本批复核全部回滚。
导出不会覆盖已有文件，续跑请用新文件名。

## 4. Download and admit / 下载与入库

```sh
python -m civenthra.bulk fetch --limit 100
python -m civenthra.bulk verify
python -m civenthra.bulk export --state downloaded --unique --output staging/inspection.jsonl
```

Downloads are capped at 64 MiB each by default (`--max-bytes`). The transfer
requires direct HTTPS connectivity to public addresses. Each item is staged
under `quarantine/` with a SHA-256 receipt. Recovery is per completed file,
not per byte. `verify` checks files and receipts offline. Inspect identity,
completeness, OCR, safety and license obligations. Keep only accepted lines
in the inspection file before running the next two commands.

下载默认上限为每份 64 MiB，需能直连公开 HTTPS 站点。文件和回执成对写入，
中断后按文件续跑。人工检查正文、版本、完整性、OCR、文件安全和授权要求。
从检查清单中删去不合格项，再运行以下命令。入库按哈希去重选择，可追溯到原路径。

```sh
python -m civenthra.bulk admit staging/inspection.jsonl --confirm-reviewed
python -m civenthra.bulk export --state admitted --unique --output staging/library.jsonl
```

Admission records a verified local library entry in SQLite. Files stay in place.
The library export maps metadata to local paths and hashes. It does not modify
the public canon, extract PDF text, translate or build a retrieval index.
入库写入私有账本，文件仍原地保留，导出的书库清单包含路径与哈希。不会自动改动
公开书目、提取 PDF 正文、翻译或把十万本直接装进内存索引。

## 5. Recovery and evidence / 恢复与验收

```sh
python -m civenthra.bulk export --state unresolved --output staging/unresolved.jsonl
python -m civenthra.bulk export --state failed --output staging/failed.jsonl
python -m civenthra.bulk resolve --retry --limit 10
python -m civenthra.bulk fetch --retry --limit 10
python -m pytest -q tests/test_bulk.py tests/test_discovery.py tests/test_transfer.py
```

Inspect errors before retrying. Never retry to bypass access controls. Transient
requests get at most three attempts. Long waits and exhausted rate limits stop
the run. Resume after the service permits. Exit 1 means item failures, 2 means
the operation stopped. Prior commits survive. `status` reports database counts
and `verify` checks current disk integrity.

失败后先查原因。解析失败为 `unresolved`，下载失败为 `failed`，无公开 PDF 为
`no_pdf`。临时故障最多尝试三次，长时间限流会停机，待服务允许再续跑。
退出码 1 表示有单项失败，2 表示流程停止，已提交的进度保留。

The offline scale test replays 1,001 synthetic pages across two runs, retaining
100,000 unique IDs from 100,100 hits. Separate simulated tests cover transfers
and admission. No live throughput or book count is guaranteed.
离线压测分两次处理 1,001 页合成数据，100,100 条命中保留 100,000 个不同标识。
下载和入库另用模拟响应验证。实际取得的完整著作数量需独立核验。

## One-minute lessons / 一分钟学科课程

Run these commands from the repository with the virtual environment activated.
在仓库根目录激活虚拟环境。每次指定一个新输出目录，保留已有版本。

```powershell
python -m civenthra.lesson demo --output staging/queue
Start-Process staging/queue/index.html
```

This original sociology example needs no catalog, model or network. Select a local
voice if available. The default is silent. The player follows six 10-second
slots. Browser speech may restart on seek or be cut off at a boundary.
原创示例可断网使用。播放器默认静音，只使用浏览器标记为本机的中英文语音。
每段固定十秒，拖动会重读当前段，过长的朗读可能被截断。

### From an admitted book / 从已入库原著生成

Use `python -m civenthra.library list` after `sync`. Substitute the actual item,
section and locally served model name. Use only material you have permission to adapt.
Choose a trusted local llama.cpp server with enough context. Only the Chinese topic
and selected original section (up to 20,000 characters) go to the model at
`127.0.0.1:8080/v1/chat/completions`. Change the port with `--port`.
运行书库同步后查询条目编号，替换下方编号、章节序号和本机模型名。只处理有权改编的材料。
先启动可信的本机 llama.cpp 服务，确保上下文足够。仅向本机模型发送中文主题和所选原文段落。

```powershell
python -m civenthra.lesson draft --item 1 --section 1 --subject "排队与社会规范" --subject-en "Queues and social norms" --model local --confirm-permission --output staging/review01
```

Review `staging/review01/draft.json` before continuing. Check each claim,
translation, visual prompt and quotation against the book. Edit the single-line
fields `zh` (≤42 characters), `en` (≤21 words, ≤180 characters), `scene`
(≤300 characters) and `quote` (8–120 exact characters). Keep source metadata intact.
The build verifies the original file and indexed section again. Matching text alone
cannot establish that a claim is accurate.
逐段复核讲解、翻译、场景提示词和引文。保持出处字段不变。程序复查文件和章节摘要，
并核对逐字引文，观点是否忠实仍须人工判断。确认后运行下方命令。

```powershell
python -m civenthra.lesson build --draft staging/review01/draft.json --confirm-reviewed --output staging/course01
Start-Process staging/course01/index.html
```

Keep the folder private and intact. It contains `index.html`, `lesson.json` with
source excerpts, `captions.srt` and any attached media. Expand **Source** to
read the current quotation. The default output is a local playback folder.
整个目录包含原文摘句、中英字幕及选用的媒体，请留在本机。在播放器展开“查阅原著”可看当前引文。
程序不上传课程。

### Optional local media / 可选本机媒体

Append these options to **build** only after configuring
[local approvals](../authorizations.example.json). Use a new output directory.

- `--h3` runs six local jobs using the separately installed H3 backend.
  Enable `scene_backend=h3` and review the `minimax-h3` authorization first.
  Job files and intermediate clips remain in the configured H3 output directory.
- `--avatar presenter.mp4` attaches a muted prerecorded presenter.
  `--narration voice.wav` adds selectable mono or stereo PCM audio. Prepare
  synchronized 60-second assets and check browser codec support yourself.
  Approve each file under `lesson-avatar` or `lesson-narration` with scope
  `local-educational-playback`, constraints `identity-consent` and
  `no-redistribution`, and its SHA-256 as `input_sha256`.

可选接入独立安装的 H3、已授权的预录数字人和本机旁白。H3 会留下六段任务的中间文件。
按上述组件名、范围和文件摘要配置授权。请预先对齐一分钟的音画，检查实际播放效果。
数字人视频静音，录音需在播放菜单中选取。未内置模型权重、克隆声音或自动对口型功能。

### Local MP4 / 本机视频导出

```powershell
python -m civenthra.lesson demo --mp4 --output staging/video-demo
Start-Process staging/video-demo/lesson.mp4
```

Add `--mp4` to either `demo` or `build`. Install FFmpeg with libass and
libx264 on PATH and a Chinese font (Microsoft YaHei or a compatible fallback).
The private 720p H.264 file includes burned-in subtitles, a short source label
and optional presenter overlay. Only an approved WAV adds sound. Short clips
hold their last frame and short recordings end in silence. Check line breaks,
font coverage and timing before use. Keep the accompanying JSON for citations.

在 demo 或 build 命令加上 `--mp4`，需安装含 libass 和 libx264 的 FFmpeg
和中文字体。输出为 60 秒、24 帧每秒的横版视频，含双语字幕及简短出处。
无场景素材时显示文字卡片，仅已授权的 WAV 提供声音。短片尾帧会停留，
短录音末尾补静音。请检查字体、换行及音画同步，保留完整出处文件，仅在本机使用。
