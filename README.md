# Civenthra

[简体中文](README.zh-CN.md) | English

[![Open-source audit](https://github.com/civenthra/civenthra/actions/workflows/open-source-audit.yml/badge.svg)](https://github.com/civenthra/civenthra/actions/workflows/open-source-audit.yml)
[![CodeQL](https://github.com/civenthra/civenthra/actions/workflows/codeql.yml/badge.svg)](https://github.com/civenthra/civenthra/actions/workflows/codeql.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Civenthra is a local-first, source-grounded offline knowledge prototype. It
keeps material that users lawfully possess or are authorized to use on their
own machine, retrieves relevant passages, and shows the evidence behind an
answer.

This repository contains source code, tests, synthetic examples, and safety
boundaries. It does **not** distribute books, translations, model weights,
indexes, voices, portraits, account data, or generated media.

**Project contact** · [fairlburnskunky@gmail.com](mailto:fairlburnskunky@gmail.com)

## v2.0.0-rc.4 · English classroom

Choose **English (preview) → Classroom → Start sample lesson**. Search for `clinic`, answer three questions, then reopen the lesson to resume. Chinese and English sample progress are separate. Media editing retains both languages.

In Tools, try `Translate #1` (into Simplified Chinese), `Export original #1` or `Export translation #1`. Replace 1 with an admitted book ID and review the preview before confirming. Catalog commands remain in Chinese.

Strict searches prefer consecutive terms before filling remaining slots with all-term matches. On 100 local TXT prefixes, top-five recovery improved from 98 to 100. P95 rose from 1.57 to 1.62 ms. This test measures known passages only. User trials and 72-hour physical isolation remain pending.

## v2.0.0-rc.3 · English workspace preview

Choose **English (preview)** to use Classroom, the media editor, Graph, Journal, Supplies, the daily checklist and Group reading. Review each local role call separately. Try `Search library Moon` in Tools. The sample lesson, some errors and other tool commands remain in Chinese.

From the source checkout, run `python -m scripts.benchmark_sample "<folder>" --limit 100` on authorized UTF-8 TXT files. The script indexes distinct 32 KiB prefixes in memory and reports aggregates only. A short sample or a top-five miss returns exit code 1. In one local run, eight terms from the middle of each prefix retrieved 98 of 100 intended samples in the top five. Two ranked lower. Search p95 was 1.53 ms. This measures known-passage retrieval only.

## v2.0.0-rc.2 · English preview

Start the web app and select **English (preview)** at the top right. Try **Explore social norms**, press Enter, then ask “Another example”. The selector remembers your choice in this browser. Chinese remains the default. Library excerpts keep their original language. Local model prompts require confirmation. RC3 extends this preview to advanced panels.

Run these commands from the installed environment, closing the server before continuing.

```powershell
python -m civenthra.webchat
python -m civenthra.benchmark
python -m civenthra.acceptance template trial-zh.csv --locale zh-CN
python -m civenthra.acceptance check trial-zh.csv --locale zh-CN
```

For a separate English trial, use `trial-en.csv` and `--locale en` in both commands. Keep results private. Use one anonymous row per person and cover all three roles (`beginner`, `teacher`, `curator`). Record `independent`, `assisted` or `failed` for each task. Blank cells count as missing. Five participants and four independent completions per task across all ten tasks are required.

On one Windows AMD64 machine (24 logical CPUs, Python 3.12.7, SQLite 3.45.3), indexing 100,000 synthetic short sections took 3.92 s and search p95 was 8.11 ms. This measures local indexing and search only. Stable release still requires Chinese user trials, a 72-hour physically disconnected clean installation with network audit, and hardware and recovery evidence.

## v2.0.0-rc.1 Chinese workbench release candidate

Run `python -m civenthra.webchat --workspace study-20` from trusted candidate sources with Python 3.11–3.13. **生活记录** adds private text journals, inventory by name and unit, and dated checklists. The web interface does not submit these records to models. Use a separate protected workspace. The plaintext database is `.private/workspace.sqlite3`.

Stop writers. To opt into life records use `python -m civenthra.drill backup study-20 copy-20 --include-life`. For legacy desktop data use `--desktop-folder PATH` instead, pointing at the folder containing workspace.sqlite3. Existing life databases cannot be merged. Verify and restore into a new directory using this candidate. Backups can include video paths, never the media. Keep previous installs and matching data for rollback. Physical isolation for 72 hours and user acceptance remain outstanding. See the [Chinese guide](README.zh-CN.md) for setup, migration, privacy, troubleshooting and removal.

## v1.9.0 Offline drill preview

From trusted v1.9 sources with Python 3.11–3.13, run `python -m civenthra.drill check` for a disposable, model-free rehearsal. Add `--hours 72 --report drill-72h.jsonl` for five-minute samples in a new report. Optional `--model local --port 8080` sends a synthetic question to a trusted local service each cycle. Process guards cannot certify physical isolation. A clean-machine 72-hour run and independent system network audit remain outstanding.

For removable media, keep the wheel beside SHA256SUMS and use an independently trusted wheel digest. Run `python -m civenthra.offline_kit verify --wheel WHEEL --sha256 HASH`, then replace `verify` with `install` and append `--target NEW_DIR`. Launch with `python -m civenthra.offline_kit run --target NEW_DIR --sha256 HASH --workspace DATA`. Roll back by selecting the previous installation, trusted hash and matching data copy. Optional `--assets FILE --assets-sha256 HASH` verifies an independently pinned manifest of adjacent model or material files (SHA-256, two spaces, filename).

Stop writers before `python -m civenthra.drill backup DATA SNAPSHOT`. Use `python -m civenthra.drill verify SNAPSHOT` and `python -m civenthra.drill restore SNAPSHOT NEW_DATA`. Use fresh destinations. Protect plaintext snapshots and trust their origin separately. By default only knowledge and classroom databases are covered. Supply matching books separately. Models, journals, videos, exports and credentials are excluded.

## v1.8.0 One-minute media preview

In WebChat open **互动课堂**, start the sample or an indexed chapter, then select **一分钟课件**. Review six ten-second cuts against their source excerpts. Edit the Chinese captions and scene prompts before confirming. Template excerpts may repeat or be shortened. Edits apply only to the current export.

Open `lessons/<id>/index.html` in your private workspace. The offline package includes SRT captions and source JSON. MP4 requires FFmpeg with libass and libx264, ffprobe and Chinese fonts. Video is silent unless a preauthorized narration track is selected. Audio is padded or trimmed to 60 seconds. H3 requires a separate authorized installation. The optional avatar and narration use `.private/avatar.mp4` and `.private/narration.wav` under the workspace. Permissions are checked again before publication. Plaintext exports cannot be recalled automatically. Stop use on expiry and do not redistribute.

## v1.7.0 Offline classroom preview

In WebChat, open **互动课堂 → 开始示例课** for a Chinese sociology lesson, or enter an admitted, indexed book ID and a one-based section number. No model or network is required. A close-reading template uses chapter excerpts to build goals, an outline, explanation, reflection, review plan and 1–3 exact-text exercises. A chapter without usable evidence is rejected.

Look up literal keywords in the chapter, check answers against quoted locations and reopen the same section to resume. Teachers can edit the goal, explanation, question and review plan. Correct exercise numbers and confirmed edits are stored in plaintext at `<workspace>/.private/classroom.sqlite3`. Use a private workspace. Reset clears only the current section version. Older versions are neither migrated nor deleted automatically.

## v1.6.0 Personal knowledge graph preview

Open WebChat and select **知识图谱** to add a relationship, or choose **记入图谱** from a citation. Check both endpoints, the relationship, source label and excerpt before saving. Reuse the same name and type to connect evidence across books. Search, inspect, edit, delete, rebuild or export all relationships as JSON. No model is required.

Up to 500 manually confirmed relationships are stored in plaintext at `<workspace>/.private/knowledge.sqlite3`. Use a private workspace outside shared or synced folders. Evidence is editable and user-supplied. It is not independently verified or automatically included in model calls. Rebuilding projects the current rows. Deleting a relationship removes it from the active graph, leaving books, chat history, exports and backups untouched. Protect exported files separately.

## v1.5.0 Collaborative reading preview

In WebChat, set a trusted local streaming model ID and port, then select **协作研读**. Try **排队为什么是一种社会规范？** with the demo, or search an indexed library. Preview one excerpt without a model. To generate results, choose one or more roles and approve each local call separately. The model must follow JSON instructions.

Research and translation read the excerpt independently. Review can also see their completed outputs. Teaching receives only the question, excerpt and any review. All use the same model. Failed calls count toward the 1–4 attempt limit. Retry within budget. A mismatched quotation or reported conflict stops the task for human review. Matching text does not establish accuracy. Approvals expire after five minutes. Local services may log inputs.

## v1.4.0 Reviewed tools preview

Open WebChat and select **对话工具**. Use the exact Chinese patterns below. Check the scope, destination and cost, then cancel or approve once within five minutes. Closing the tab does not stop a running task.

- Try `搜索书库 月球` for up to three excerpts. Replace 1 in `翻译 #1`, `导出原文 #1` or `导出译文 #1` with an indexed book ID. Translation requires permission and a trusted local model named `local` at 127.0.0.1:8080. Repeat to resume. JSONL exports under `exports/` require hard links.
- Network tools default off. Run `python -m civenthra.webchat --allow-catalog` to enable `采集目录 光学` (up to ten OpenAlex records, API quota may apply). Follow the manual rights review guide before `下载已复核书目` or `重试已复核下载`. Check queue state before retrying. Files stay in quarantine until separate admission and indexing.

## v1.3.2 Local Web chat preview

After setup, double-click `WebChat.bat` on Windows or run `python -m civenthra.webchat` in your activated environment. The browser opens a random loopback port. Stop the process with Ctrl+C. Bundled React assets require no Node.js or CDN at runtime.

Start with the offline sample, choose an indexed catalog via `--workspace` (default staging/bulk), or connect a trusted streaming llama.cpp-compatible server on 127.0.0.1. The local mode accepts a reviewed UTF-8 TXT or MD attachment up to 24 KB and 6000 characters. Servers may log requests. Attachment turns are excluded from follow-up context. Rendering supports headings, bold and code. No raw HTML.

Manually saved questions and titles use plaintext browser sessionStorage, separate from desktop history. Clear them on shared devices. Education, journals, supplies and optional cloud chat remain in the desktop app. To rebuild the frontend run `npm --prefix frontend ci --ignore-scripts` and `npm --prefix frontend run build`. Commit source, lockfile, notices and generated assets together.

## v1.3.1 Conversation workspace

Chat opens first. Use the sidebar to visit the five tools and the Chat tab to return. Select a mode beside the composer. Click a reference or open the upper-right drawer for sources and settings. Closing the drawer restores the sidebar in narrow windows. Search saved titles and double-click a session to reopen it.

Choose a mode below the input field. Offline retrieval is the default. For free-form replies choose local llama.cpp, enter the model ID and port (default 8080), then review the messages before sending. The local OpenAI-compatible endpoint uses 127.0.0.1 and /v1/chat/completions. Optional context retains at most three turns after enabling it. Switching models or clearing the toggle resets context. Generated answers are unverified and do not use tools or read files.

Optional [DeepSeek](https://api-docs.deepseek.com/) appears only with `CIVENTHRA_ENABLE_DEEPSEEK=1` at startup. Provide `DEEPSEEK_API_KEY` securely via the environment, never in chat or tracked files. Supply a supported model ID. Only the reviewed current question, system prompt and request settings are sent. Remove sensitive information first. Providers may log inputs and charge fees. Stop cannot retract requests. Unset the enable flag and restart to disable. No automatic retries or cloud fallback. Check credentials, port, model and context size before retrying manually.

Chat settings do not change translation, quote selection or lesson configuration. Tested with a loopback HTTP fixture and mocked cloud responses only.

## Offline retrieval

After setup, run `python -m civenthra.center`, ask “Why queue?” then “Another example”. Select a reference to view its excerpt. Turn off the sample to query the indexed catalog selected in Learn. Save before switching sessions or sources. Only explicitly saved titles and questions persist in plaintext. Reopen to search again.

Follow-ups use simple rules to rotate retrieved passages. A single match may repeat. Optional local quote selection requires per-turn review. Stop ignores late results but cannot retract a sent request. Full English parity remains future work.

## Product roadmap · 中文优先，逐步覆盖联合国六种正式语文

The v1.3.0 preview includes optional model chat. Remaining capabilities are planned. We will complete Simplified Chinese workflows first and maintain existing English features. After Chinese usability testing, we will validate full English parity. French, Russian, Spanish and Arabic will follow one at a time, in an order determined by user demand and validation capacity. Six-language support is a goal.

| Milestones | Planned outcomes |
|---|---|
| v1.2–v1.4 | Conversation history, follow-up questions, a source panel, model settings and reviewed tool calls |
| v1.5–v1.6 | Coordinated research and teaching roles, consent-based memory and a personal knowledge graph |
| v1.7–v1.8 | Interactive lessons and reviewed media production |
| v1.9–v2.0 | Disconnected installation, recovery drills and a validated Chinese offline workspace |

[Detailed roadmap in Chinese](ROADMAP.md) · [Agent rules](AGENT.md) · [Codex skill](.agents/skills/civenthra-roadmap/SKILL.md)

## Start collecting catalogs and books

You can start collection from this page. The collector runs on your computer
with Python 3.11 or newer; catalog collection does not require a model,
llama.cpp, or local answer-service configuration. The current interface is a
command line.

### 1. Download and install

On Windows, open PowerShell and run:

```powershell
git clone https://github.com/civenthra/civenthra.git
cd civenthra
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-deps .
```

Without Git, use **Code → Download ZIP** on this page, extract the archive, and
open PowerShell in the extracted folder containing `pyproject.toml`. Then run
the last two commands above. Explicitly calling the environment's Python avoids
needing to activate PowerShell scripts. On macOS/Linux, create the environment
with `python3 -m venv .venv` and replace `.\.venv\Scripts\python.exe` below with
`.venv/bin/python`.

### Batch collection with Internet Archive and OpenAlex

The [bulk guide](docs/BULK.md) covers paged discovery across 803 STEM topics,
deduplication, file resolution, reviewed batch downloads, verification and resume.
Try a single small metadata page first.

```powershell
.\.venv\Scripts\python.exe -m civenthra.bulk harvest --source ia --query mathematics --page-size 3
.\.venv\Scripts\python.exe -m civenthra.bulk status
```

The offline scale test processes 100,000 unique synthetic records. Actual file
availability, quotas and individual review determine how many books you can obtain.

**Offline review desk** · [Open the guide](docs/BULK.md#review-desk--离线复核工作台)
to search local records, compare alternate PDFs and inspect quality warnings.
After IA discovery, resolve files before exporting a selection.

```powershell
.\.venv\Scripts\python.exe -m civenthra.bulk resolve --limit 3
.\.venv\Scripts\python.exe -m civenthra.bulk export --state ready --alternatives --limit 100 --output staging/ready.jsonl
.\.venv\Scripts\python.exe -m civenthra.bulk review staging/ready.jsonl --output staging/ready-review.html --lang en
```

Open the HTML file locally. Keep it private. Confirm selections in the CLI.

### Search admitted books offline

After admission, use [the offline library guide](docs/BULK.md#offline-library--从入库到离线检索)
for local PDF extraction, optional OCR, chapter translation and cited keyword search.

```powershell
.\.venv\Scripts\python.exe -m civenthra.library sync --limit 10
.\.venv\Scripts\python.exe -m civenthra.library search "solar orbit"
```

### Explore topics and ask for evidence

After indexing, [inspect shared topics or retrieve original quotations](docs/BULK.md#evidence-and-topic-graph--引用问答与跨学科图谱).
A local llama.cpp model can optionally select exact quotes.

```powershell
.\.venv\Scripts\python.exe -m civenthra.library graph --limit 10
.\.venv\Scripts\python.exe -m civenthra.library ask "What is a lunar cycle?"
```

### Sociology in one minute

Play an original bilingual example offline without a model or catalog. [Build from your library](docs/BULK.md#one-minute-lessons--一分钟学科课程)

```powershell
.\.venv\Scripts\python.exe -m civenthra.lesson demo --output staging/queue
Start-Process staging/queue/index.html
```

Add `--mp4` for a silent one-minute demo video. Requires FFmpeg with libass and libx264 plus a Chinese font.

### Local assistant

In Assistant, enter a question, choose sources and click Preview. No model is needed for preview. Filter journal text and supply names separately from the question. A blank filter shows up to three recent notes and four counts, low first. The question retrieves up to three original passages from the catalog selected in Learn. Excerpts are limited to 512 characters each. Select individual rows, enter your model alias, review the text and confirm once.

Only the question, selected text and model request parameters go to the llama.cpp-compatible service at `127.0.0.1:8080`. No video, attachment path or source label is added. Review personal details inside text. Use a trusted local server because it may log inputs. Clear cannot retract a sent request. The assistant returns at most three verified quotes and cannot modify records or prescribe actions.

### Offline workspace

After installation, run `python -m civenthra.center` or double-click `EducationCenter.bat` on Windows. Learn keeps the existing library and lessons. Journal saves searchable notes and local MP4, MOV or WebM references for playback in the default application. Moving a video breaks its link. Supplies keeps count history by name and unit and highlights quantities below your threshold. Daily tracks four routine tasks by date.

These records are plaintext in `~/.civenthra/private/workspace.sqlite3`. They stay outside the library. Model access is opt-in for each question. Secure your account, check folder sync settings and back up the folder and original videos separately after closing the app. This desktop prototype cannot make life-support decisions.

### Offline education center

After setup, double-click `EducationCenter.bat` on Windows or run `python -m civenthra.center` in the activated environment. Requires Python with Tk.
Try Demo without a catalog. MP4 needs FFmpeg. Choose the admitted catalog folder containing catalog.sqlite3. Sync indexes up to ten books per click. List shows the first 50, while Search and Ask cover the index. Enter the item number for translation or drafting with a local model on port 8080. Export translations as JSONL using the same target and model. Edit draft.json in Outputs and select the reviewed file with Build. Results stay under staging/education in the working directory.

### 2. List sources and collect a small catalog sample

Run these commands from the project folder:

```powershell
# Display the seven executable metadata entries.
.\.venv\Scripts\python.exe -m civenthra.collect list

# Save three DOAB metadata records and their SHA-256 receipt.
.\.venv\Scripts\python.exe -m civenthra.collect sync-catalog doab --output ./staging/catalogs/doab-sample.jsonl --limit 3 --max-pages 1

# Download Gutenberg's complete official compressed catalog.
.\.venv\Scripts\python.exe -m civenthra.collect sync-catalog project-gutenberg --output ./staging/catalogs/pg_catalog.csv.gz --max-bytes 33554432
```

The outputs are catalogs/metadata, not book text. Each has a companion
`.receipt.json` file. If an output already exists, choose a new filename;
catalog synchronization refuses to overwrite previous evidence.

| Source entry | Current automatic output |
| --- | --- |
| Project Gutenberg | Official complete catalog snapshot |
| DOAB | Book/chapter metadata and links |
| OpenEdition Books | Metadata from the `books` set, including chapters |
| NCBI Bookshelf | `nbk_meta` metadata; full text is available only for a subset |
| Internet Archive | First snapshot via collect, paged discovery via bulk |
| English Wikisource | Official dump-file checksum manifest |
| Chinese Wikisource | Official dump-file checksum manifest |

### 3. Download reviewed book files

Select the exact edition and publicly accessible file. Create a private
`reviewed-items.local.json` using the **Reviewed manifest** example in the
[collection guide](docs/COLLECTION.md). Fill in its source/item IDs, download
URL, filename, access flags, territory and rights evidence. The download host
must be allowed by that source. Then run:

```powershell
.\.venv\Scripts\python.exe -m civenthra.collect fetch ./reviewed-items.local.json --staging-dir ./quarantine
```

Successful downloads go under `quarantine/<source_id>/<item_id>/`, with SHA-256
receipts. Check title, author, edition, completeness and file quality before
importing into your library. Catalog-only entries do not automatically resolve
all publisher files, parse Wikimedia dumps into individual books, or provide a
one-click whole-library download.

### Source coverage, STEM and capacity

- [Detailed collection guide and manifest example](docs/COLLECTION.md)
- [Seven-source live verification results](docs/COLLECTION_LIVE_CHECK.md)
- [68 historical source/service records and methods](docs/HISTORICAL_SOURCES.md):
  historical registration or probing is separate from current executable support.
- [All 803 STEM seed pairs](docs/stem_seeds.json): query topics, not 803 books.
- [Source-capacity and subject-distribution supplement](https://github.com/civenthra/civenthra/releases/tag/v0.2.0):
  dated Word, PDF, Markdown and JSON attachments. Counts use different units and
  overlap; no cross-source distinct-book total has been established.

## Current boundaries

- This is a research and education prototype, not a certified aerospace,
  medical, mental-health, rescue, or equipment-operation system.
- Traceable citations do not prove that an answer is correct. Verify important
  claims against the source and its operating context.
- `civenthra.airgap` is a process-local outbound socket restriction and check.
  It is not an operating-system firewall, isolated network, or physical air gap.
- Operators are responsible for the provenance, license, territory, and
  permitted use of every library item and model they configure.
- Operational medical, food, water, electrical, structural, and survival
  questions fail closed unless retrieved passages carry a current documented
  expert review. Historical material is never promoted to modern instructions.

## Architecture

```text
ingest -> index -> retrieve -> local model -> cited answer
```

- `civenthra/ingest.py`: clean, segment, and index local material.
- `civenthra/index.py`: BM25 retrieval with optional local vector reranking.
- `civenthra/rag.py`: ground local-model answers in retrieved evidence.
- `civenthra/cli.py`: command-line interface.
- `civenthra/serve.py`: loopback-only local web service.
- `civenthra/airgap.py`: process-local network restriction and verification.
- `civenthra/scene_backend.py`: optional local scene-generator adapter.

## Languages

English and Simplified Chinese are supported for answer prompts. `auto` selects
the response language from the question; callers may explicitly request `en` or
`zh-CN`. Source passages stay in their original language and translated text is
labelled rather than silently replacing the original.

```powershell
python -m civenthra.cli --lang en -q "What does the local evidence say?"
python -m civenthra.cli --lang zh-CN -q "本地资料有什么依据？"
```

The public web API also accepts `"language": "auto"`, `"en"`, or `"zh-CN"`.
The legacy browser chrome is still primarily Chinese; translating that interface
is tracked separately from the now bilingual answer path.

## Local setup

1. Copy `config.example.json` to `config.local.json`.
2. If a restricted optional backend is needed, copy
   `authorizations.example.json` to the private `authorizations.local.json` and
   replace every pending placeholder with verified evidence.
3. Install the dependency-free core package.
4. Add paths to lawfully obtained local material, models, and llama.cpp.
5. Build the local index and start the CLI or loopback web service.

```powershell
Copy-Item config.example.json config.local.json
Copy-Item authorizations.example.json authorizations.local.json
python -m pip install --no-deps .
python -m civenthra.ingest
python -m civenthra.cli --lang auto
```

Voice is optional and isolated from the core package. Review the dependency and
network implications before installing `.[voice]` or `.[voice-edge]`.

Local configuration, corpora, indexes, models, and outputs are excluded from
Git. Never commit secrets, cookies, platform identifiers, reference voices, or
portraits.

## Optional scene generation

`civenthra.scene_backend` can call a separately installed local scene generator.
MiniMax H3 and WanGP are not open-source components of Civenthra. Their code,
weights, and installers are not distributed here, and H3 remains disabled until
an approved, unexpired structured authorization covers the configured territory,
scope, license digest, evidence reference, and redistribution constraints.

Their territory, redistribution, and commercial terms differ from Apache-2.0.
Read `THIRD_PARTY_NOTICES.md` and the current upstream licenses before use. Core
learning content must remain usable when scene generation is unavailable.

## Voice and portraits

Voice cloning fails closed. Possession of a reference recording is not consent;
the operator must record explicit authorization and comply with the upstream
model license. The local approval is tied to the reference recording's SHA-256,
expires on a recorded date, and requires the XTTS non-commercial constraint.
The public repository contains no voice samples, portraits, avatar models, or
platform credentials.

`canon/rights-manifest.json` denies public distribution of every catalog book,
translation, audio, video, voice, and likeness unless a complete approval
record is added. `scripts/validate_rights.py` enforces that boundary.

## Synthetic demo

The reproducible golden path contains only project-authored fictional text:

```powershell
python examples/synthetic_demo.py --lang en
python examples/synthetic_demo.py --lang zh-CN
```

## Release verification

```powershell
python scripts/open_source_audit.py
python scripts/validate_rights.py
python scripts/git_history_audit.py
python -m pytest -q
python scripts/build_sbom.py --output out/civenthra.spdx.json
```

`release-manifest.txt` is an exact allowlist. A newly tracked or historically
deleted file fails the release gates until the public history is rebuilt and
reviewed. Private media can be
checked separately with:

```powershell
python scripts/media_integrity.py <private-output-dir>
```

Empty or corrupt media must never be cited as a working demonstration. See
`docs/OPEN_SOURCE_READINESS.md` for the complete release boundary.

## Community and direction

- Architecture: `docs/ARCHITECTURE.md`
- Public collection: [homepage quick start](#start-collecting-catalogs-and-books)
  and [complete guide](docs/COLLECTION.md)
- Roadmap: `ROADMAP.md`
- Changelog: `CHANGELOG.md`
- Contributing: `CONTRIBUTING.md`
- Governance and maintainers: `GOVERNANCE.md`, `MAINTAINERS.md`
- Security and support: `SECURITY.md`, `SUPPORT.md`

## License, security, and contributions

Civenthra source code is licensed under Apache-2.0; see `LICENSE`. That
license does not relicense third-party software, models, source material, or
generated output. See `THIRD_PARTY_NOTICES.md`, `SECURITY.md`, and
`CONTRIBUTING.md` before opening a contribution.

## Direction

The long-term direction is an offline knowledge, education, life-guidance, and
logging system for long-duration disconnected environments, including Mars
habitation research scenarios. This direction does not imply present mission
readiness, professional certification, or safety-critical qualification.
