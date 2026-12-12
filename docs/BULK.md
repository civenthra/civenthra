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
