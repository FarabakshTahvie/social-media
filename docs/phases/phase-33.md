# فاز ۳۳ — مقاله‌نویس (ایجنت پایدار) و اندپوینت HTTP رونویسی

**هدف:**
1. یک ایجنت **مقاله‌نویس** با گفتگوی پایدار، اسکیل‌های خودش، پژوهشگر و ایجنت تصویر مخصوص خودش. Orchestrator بیدارش می‌کند و اتچمنت‌های کاربر را با کد به او می‌دهد. مقاله Markdown است و در پنل زیر اسلایدها پیش‌نمایش دارد. عکس و ویدیو (ویدیوهای ارسالیِ کاربر) در مقاله می‌آید.
2. یک اندپوینت `POST /api/transcribe/` با توکن `.env`، برای فرستادن صوت از پروژه‌ی دیگر روی همین سرور و گرفتن ترنسکریپت.

**پیش‌نیاز:** فازهای ۰ تا ۳۲ سبز (`375 passed, 1 pre-existing failed`).
**وضعیت سند:** مرجع، اجرا نشده. یک migration دارد (فقط `choices`ِ `Upload.kind`). وابستگی تازه ندارد.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{models,uploads,assets,workspace,skill_runtime,prompts,image_agent,tools_inputs,tools_media,orchestrate,orchestrator_chat,agent_loop,guards,views}.py`
   - `apps/llm/seed.py`
   - `apps/panel/{views,tree,labels,setup,chat,api_runs}.py`
   - `apps/panel/templates/panel/{_tree,_preview,_upload_chip,_composer}.html`
   - `apps/panel/static/panel/{panel.css,panel.js}`
   - `config/{settings,urls}.py`، `.env.example`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - تست‌ها فقط وقتی شکست خوردند.
2. **فایل تازه فقط این‌ها:** `apps/workflows/articles.py`، `apps/workflows/writer.py`، `tests/test_article.py`، `tests/test_transcribe_api.py` و یک migration که خودکار ساخته می‌شود.
3. **دستورهای مجاز:** `uv run python manage.py makemigrations workflows`، `migrate`، `seed_models`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`. `uv add` و تماس شبکه‌ای ممنوع است. دقیقاً **یک** migration. اگر چیز دیگری ساخته شد از مسیر خارج شده‌ای.
4. **دست نزن به:** `router.py`، آداپترها، `runner.py`، گراف، `solo.py`، `builders.py`، `flow.py`، `agent_loop.py`، `render*.py`، `vision_multi.py`، قالب‌های دیگر.
5. **ممنوع:**
   - ابزار یا ایجنت تازه‌ای جز آنچه اینجا آمده.
   - انتزاع مشترک «برای همه‌ی ایجنت‌ها».
   - ذخیره‌ی پیکسل یا بایت ویدیو در thread، state یا رویداد.
   - تصویر یا ویدیوی remote در مقاله.
   - `async`.
   - ساخت فایل فاز یا README جدا جز به‌روزرسانی‌های بخش ۱۲.
6. **تست:** فقط دو فایل بخش ۱۱. تست قدیمی که با این فاز تداخل دارد **بازنویسی شود، حذف نشود**.
7. **ابهام:** حدس نزن. با اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
8. **پایان:** `make lint && make test && uv run python manage.py doctor`، اسناد (بخش ۱۲)، commit با پیام `phase-33: article writer, video attachments, transcribe http api`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| رشته‌ها (`AgentThread`) | `writer`، `writer-search` (پژوهشگر مقاله‌نویس)، `writer-image` (ایجنت تصویر مقاله‌نویس). هرکدام گفتگوی پایدار جدا. |
| بیدارکردن | ابزار `ask_writer` در Orchestrator. **گیت تایید سناریو ندارد** (مقاله به طرح اسلاید وابسته نیست). پروژه می‌تواند فقط مقاله باشد. |
| اتچمنت‌ها | Orchestrator کدها را در `attachments` می‌دهد (`img_`، `vid_`، uuid سند و صوت). مقاله‌نویس **همه‌ی** اتچمنت‌های پروژه را می‌شناسد و می‌خواند. فهرستشان در تسک می‌آید. ابزارها: `read_document`، `transcribe_audio`، `look`، `view_image`، `list_assets`. |
| اسلایدها | `slides=[scene ids]`: رندر PNG و متن صحنه به مقاله‌نویس می‌رسد. مقاله با `../renders/main/<scene>.png` به آن‌ها ارجاع می‌دهد. محدودیتی در منبع تصویر نیست: `assets/` (ثبت‌شده) و `renders/` (هر دک). |
| فایل | `article/<name>.md` (پیش‌فرض `article/main.md`). نوشتن و ویرایش با `fs_write`/`fs_edit` به‌علاوه‌ی lint. اسکوپ نوشتن: `article/` و `notes/`. |
| گزارش | متن کوتاه مقاله‌نویس + **کد مقاله** (تا ۳۰ هزار نویسه) را کد اضافه می‌کند. ابزار `read_article` ادامه‌ی بریده‌شده را می‌دهد. |
| دستور Orchestrator | هیچ. فقط اصلاح کاربر را عیناً منتقل می‌کند (در پرامپت و اسکیل‌ها). |
| ویدیو | `Upload.Kind.VIDEO` (mp4/webm/mov، تا ۳۰۰MB، stream). به‌صورت `Asset` با شناسه‌ی `vid_<sha8>` در `assets/` ثبت می‌شود. هیچ مدلی آن را نمی‌بیند. فقط در مقاله `<video controls>` می‌شود. |
| رندر مقاله | marked + DOMPurify مثل بقیه، با کلاس `.article` (تایپوگرافی فارسی، figure، ویدیو، جدول). آدرس نسبی رسانه در مرورگر به `/panel/media/<run>/…` تبدیل می‌شود و رسانه‌ی remote حذف می‌شود. |
| پیش‌نمای پنل | گروه «مقاله» در درخت چپ، بین «اسلایدها» و «یافته‌ها»: کارت عنوان، چکیده، کاور، تعداد کلمه. کلیک ← مودال با مقاله‌ی رندرشده. |
| سرو ویدیو | `media` پشتیبانی `Range` می‌گیرد تا ویدیو جلو و عقب شود. |
| اسکیل | نقش‌های تازه: `writer`، `writer_search`، `writer_image` (جدا در ماتریس). |
| رونویسی HTTP | ویوی sync ساده در `apps/workflows/views.py` که `transcribe_audio` را صدا می‌زند. بدون Run و بدون LangGraph. توکن Bearer از `TRANSCRIBE_API_TOKEN`؛ خالی = اندپوینت وجود ندارد (۴۰۴). |

## نقشه‌ی کار از ۰ تا ۱۰۰

0. `make test` (مبنا: ۳۷۵ سبز و ۱ شکست قدیمی).
1. تنظیمات و `.env` (بخش ۱).
2. ویدیو: مدل، migration، `uploads`، `assets`، پنل (بخش ۲).
3. نقش‌ها، پروفایل، scope، برچسب‌ها (بخش ۳).
4. پرامپت‌ها (بخش ۴).
5. تغییر کوچک در `image_agent`، `tools_inputs`، `tools_media` (بخش ۵).
6. `articles.py` و `writer.py` (بخش‌های ۶ و ۷).
7. `orchestrate.py` و `orchestrator_chat.py` (بخش ۸).
8. پنل: درخت، پیش‌نمایش، CSS، JS، Range، ZIP (بخش ۹).
9. اندپوینت رونویسی (بخش ۱۰).
10. تست‌ها (بخش ۱۱) و بازنویسی تست‌های شکسته.
11. اسناد (بخش ۱۲)، `make lint && make test && doctor`، commit.

دستورها به ترتیب:

```bash
make test
# ... بخش‌های ۱ تا ۹ ...
uv run python manage.py makemigrations workflows   # فقط AlterField روی upload.kind
uv run python manage.py migrate
uv run python manage.py seed_models                # پروفایل writer
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"   # مقدار TRANSCRIBE_API_TOKEN برای .env
make lint && make test && uv run python manage.py doctor
```

---

## بخش ۱ — تنظیمات و `.env`

**`config/settings.py`** بعد از `CACHE_WARN_MIN_TOKENS`:

```python
TRANSCRIBE_API_TOKEN = env(
    "TRANSCRIBE_API_TOKEN", default=""
)  # empty = POST /api/transcribe/ does not exist
```

**`.env.example`** (یک خط تازه؛ مقدار واقعی را خودت در `.env` بگذار):

```
# python -c "import secrets; print(secrets.token_urlsafe(32))"
TRANSCRIBE_API_TOKEN=
```

## بخش ۲ — ویدیو به‌عنوان اتچمنت

### `apps/workflows/models.py`

در `Upload.Kind` یک خط اضافه شود: `VIDEO = "video"`. در `Asset.brief()` خط `aspect` این شود (ویدیو ابعاد ندارد):

```python
"aspect": round(self.width / self.height, 3) if self.height else 0,
```

### `apps/workflows/uploads.py`

ثابت‌ها و تابع تازه، بالای `store_upload`:

```python
VIDEO_EXT = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}
MAX_VIDEO = 300 * 1024 * 1024


def _video_head_ok(ext: str, head: bytes) -> bool:
    if ext == ".webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    return head[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"wide", b"skip")


def _store_video(f, name: str, ext: str) -> Upload:
    """Videos are streamed to disk (never read whole into memory) and only sniffed, not decoded."""
    uid = uuid.uuid4()
    rel = f"uploads/{timezone.now():%Y%m}/{uid}{ext}"
    target = Path(settings.MEDIA_ROOT) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    digest, size, first = hashlib.sha256(), 0, True
    try:
        with open(target, "wb") as out:
            for chunk in f.chunks():
                if first and not _video_head_ok(ext, chunk[:16]):
                    raise UploadError("فایل ویدیو معتبر نیست")
                first = False
                size += len(chunk)
                if size > MAX_VIDEO:
                    raise UploadError("ویدیو بزرگ‌تر از ۳۰۰ مگابایت است")
                digest.update(chunk)
                out.write(chunk)
        if not size:
            raise UploadError("فایل ویدیو خالی است")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return Upload.objects.create(
        id=uid,
        kind=Upload.Kind.VIDEO,
        original_name=name,
        path=rel,
        size_bytes=size,
        sha256=digest.hexdigest(),
        mime=VIDEO_EXT[ext],
    )
```

در `store_upload` بلافاصله **قبل از** `raw = f.read()`:

```python
    if ext in VIDEO_EXT:
        return _store_video(f, name, ext)
```

متن خطای پسوند ناشناخته به «(تصویر، SVG، صوت، ویدیو یا سند txt/md/pdf/docx)» تغییر کند.

### `apps/workflows/assets.py`

`import os, shutil` اضافه شود. تابع تازه و یک شرط اول `register_upload`:

```python
def _register_video(run_id, root: Path, upload, caption: str) -> Asset:
    asset_id = f"vid_{upload.sha256[:8]}"
    existing = Asset.objects.filter(run_id=run_id, asset_id=asset_id).first()
    if existing:
        return existing
    rel = f"assets/{asset_id}{upload.abspath().suffix.lower()}"
    target = Path(root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        try:
            os.link(upload.abspath(), target)  # same disk: no second copy of a big file
        except OSError:
            shutil.copyfile(upload.abspath(), target)
    return Asset.objects.create(
        run_id=run_id,
        asset_id=asset_id,
        path=rel,
        sha256=upload.sha256,
        mime=upload.mime,
        width=0,
        height=0,
        size_bytes=upload.size_bytes,
        source_url=f"https://upload.local/{upload.id}",
        caption=caption or upload.original_name,
        meta={},
        found_by="user",
    )
```

اول بدنه‌ی `register_upload` (قبل از `data = upload.abspath().read_bytes()`):

```python
    if upload.kind == "video":
        return _register_video(run_id, root, upload, caption)
```

### `apps/panel/views.py`

۱) `run_new`، حلقه‌ی `for u in ups:` این شود:

```python
    for u in ups:
        item = {"upload": str(u.pk), "name": u.original_name}
        if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO, Upload.Kind.VIDEO):
            role = {"logo": "logo", "video": "video"}.get(u.kind, "photo")
            data["refs"].append({**item, "role": role})
        else:
            data["files"].append({**item, "kind": u.kind})
```

۲) `run_chat`: شرط `if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO):` ← `if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO, Upload.Kind.VIDEO):`

۳) `run_download`: ویدیو بزرگ نباید در RAM بماند. `io.BytesIO()` را با `tempfile.SpooledTemporaryFile(max_size=50 * 1024 * 1024)` عوض کن (`import tempfile`؛ اگر `io` دیگر جایی استفاده نمی‌شود `make lint` برش می‌دارد).

### قالب‌ها و آزمایشگاه

- **`_upload_chip.html`:** بین شاخه‌ی `document` و `else`:
  ```html
  {% elif u.kind == "video" %}
    <span class="raised flex size-10 flex-none items-center justify-center rounded-[6px] border border-base-300">{% icon "film" "size-5 text-2" %}</span>
  ```
- **`_composer.html`:** در `accept` پیوست `,.mp4,.webm,.mov` اضافه شود. عنوان دکمه می‌شود «پیوست (سند، صوت، تصویر، SVG، ویدیو)».
- **`apps/panel/chat.py`** (`capability_problem`) بعد از بلوک سند:
  ```python
      if any(u.kind == "video" for u in uploads):
          return "ویدیو در آزمایشگاه پشتیبانی نمی‌شود"
  ```

### `orchestrator_chat._format_user_message`

داخل `for aid in attachments:` شاخه‌ی `if a := by_id.get(aid):` این شود:

```python
if a := by_id.get(aid):
    if a.mime.startswith("video/"):
        lines.append(
            f'ATTACHED: {a.asset_id} (video, "{a.caption or a.path}"; nobody can watch it, '
            "only the article writer can embed it)"
        )
        continue
    role = "logo" if a.mime == "image/svg+xml" else "image"
    lines.append(f'ATTACHED: {a.asset_id} ({role}, "{a.caption or a.path}", {a.width}x{a.height})')
```

## بخش ۳ — نقش‌ها، پروفایل، scope، برچسب‌ها

**`skill_runtime.py`** — سه نقش در `ROLES`:

```python
    "writer": Role("مقاله‌نویس", True),
    "writer_search": Role("پژوهشگر مقاله‌نویس", True),
    "writer_image": Role("ایجنت تصویر مقاله‌نویس", True),
```

**`workspace.py`** — `"article/"` به read اسکوپ `orchestrator` اضافه شود و scope تازه:

```python
    "writer": {
        "read": ["slide-kit/", "assets/", "slides/", "renders/", "notes/", "research/", "article/"],
        "write": ["article/", "notes/"],
    },
```

**`apps/llm/seed.py`** — در `PROFILES` بعد از `orchestrator`:

```python
    "writer": ("Article writer", "ordered", ["claude-sonnet-5-5", "gemini-3-6-flash"]),
```

**`apps/panel/setup.py`** — در `REQUIRED`: `"writer": "مقاله‌نویس (نوشتن و ویرایش مقاله)",`

**`apps/panel/labels.py`:**

```python
# PROFILE_LABELS
    "writer": ("مقاله‌نویس", "نوشتن و ویرایش مقاله‌ی Markdown؛ مدل قوی با ابزار و vision"),
# PROFILE_ORDER: "writer" را بعد از "orchestrator" بگذار
# AGENT_LABELS
    "writer": "مقاله‌نویس",
    "writer-search": "پژوهشگر مقاله‌نویس",
    "writer-image": "ایجنت تصویر مقاله‌نویس",
# TOOL_FA
    "ask_writer": "درخواست از مقاله‌نویس",
    "ask_researcher": "درخواست از پژوهشگر",
    "read_article": "خواندن مقاله",
```

و `HINT_KEYS` یک عضو آخر می‌گیرد: `"request"`.

## بخش ۴ — پرامپت‌ها (`apps/workflows/prompts.py`)

سه ثابت تازه. `ARTICLE_RULES` **باید بالای تابع `orchestrator_prompt`** تعریف شود.

```python
WRITER = """You are the Article writer of a content team. You write articles as Markdown files and you keep ONE conversation for the whole project: you remember what you wrote, what you researched and which pictures you chose.

WHO TALKS TO YOU
The Orchestrator wakes you with a task: REQUEST (what the user wants, in the user's words), ATTACHMENTS (the user's files it names, plus the other attachments of the project), SLIDES (rendered slide pictures it sends you) and the state of the article files. It gives you no instructions on how to write: structure, style and research are yours (your skills tell you how). When the user wants a change, the REQUEST contains it: change exactly that and keep the rest.

YOUR TOOLS
- fs_list, fs_read, fs_write, fs_edit: the article is a file under article/ (default article/main.md; other files only if the REQUEST asks for several articles). Write the article with fs_write (overwrite=true replaces it) and change a part with fs_edit, never a whole rewrite for a small change. Read the article back with fs_read before you edit it in a later task. A very long article: write it in two or three parts, fs_write the first, then add each next part with fs_edit (old_str = the last paragraph, new_str = that paragraph plus the new part).
- read_document (documents, the pasted long message, transcripts), transcribe_audio (audio first, then read_document), look and view_image (pictures: ask one question about up to 8 at once, or see one), list_assets (every picture and video of the project with its file path).
- ask_researcher: your own researcher. Use it only when the user's inputs do not hold the facts the article needs, or the REQUEST asks for sources. It returns notes with source URLs. Never invent facts, numbers, quotes, names or links: what you cannot support you leave out.
- ask_image_agent: your own image agent. It finds photos and returns asset_ids with a note about each. Ask once for all the pictures the article needs (cover and figures).

THE USER'S ATTACHMENTS
You can read and use EVERY attachment of the project, by its code. Documents and the pasted message are the source of truth: read them fully before writing. Pictures (img_...): look at them before you place them. Videos (vid_...): nobody can watch them; you only embed them where they fit, with a caption the user's text supports.

THE ARTICLE FILE
- Language: the user's (Persian by default). Plain Markdown; no scripts, styles or iframes.
- One '# title', then a short lead paragraph, then '##' sections ('###' only when a section really needs it). Short paragraphs, lists and tables where they help, '>' for quotes. No filler and no hype words.
- Pictures are ALWAYS local files, never URLs: ../assets/<file> for the project's images (the exact path list_assets shows) and ../renders/<deck>/<scene>.png for slide pictures sent to you. Every picture is a figure with alt text and a caption:

<figure>
  <img src="../assets/img_ab12cd34.jpg" alt="what is in the picture">
  <figcaption>caption</figcaption>
</figure>

- A video the user sent, the same shape:

<figure>
  <video controls preload="metadata" src="../assets/vid_ab12cd34.mp4"></video>
  <figcaption>caption</figcaption>
</figure>

- A blank line before and after every <figure> block. The cover picture comes first, right after the lead. Use a picture once.
- Sources you used appear as normal links in the text or in a list at the end. A tool answer that contains LINT is a list of problems in the file: fix all of them at once.

WHEN YOU ARE DONE
Reply to the Orchestrator in at most 8 short lines: the article file(s) you wrote or changed, what each part covers, the asset ids you used, anything you could not find or do, and any assumption. Do not paste the article: the system appends its code to your report."""

IMAGE_AGENT_ARTICLE = """

YOU ARE WORKING FOR THE ARTICLE WRITER (not for slides). Requests describe pictures for an article: a cover and figures inside the text. Landscape pictures with one clear subject work best; there is no canvas and no need for calm space for text. For each need report: the chosen asset_id (+ alternates), what is in the picture (for its alt text), a one-line caption idea, and the aspect. Never invent asset ids."""

ARTICLE_RULES = """

ARTICLES (you also lead the article writer)
- The article writer is a separate agent with its own conversation, researcher and image agent. It writes Markdown articles with the user's photos and videos. ask_writer wakes it. It is NOT gated by the slide plan approval: when the user wants an article, call ask_writer straight away and do not make a slide plan they did not ask for. If they want both, do both.
- Hand over what the user gave. `request` = what they asked, in their words (topic, language, length, tone). `attachments` = the codes of their files the article should use (asset ids img_ / vid_, upload ids of documents and audio). The writer can read every attachment of the project, so name the ones that matter. Do not decide the research, the structure or the style, and give no suggestions or instructions: it has its own skills for that.
- Videos (vid_) cannot be watched by anyone: only the writer embeds them. Never hand a video to a slide builder.
- `slides` sends slide pictures to the writer (for example a cover or a figure the builders made on purpose for the article). Build them with the builders as usual, then hand over their scene ids. The writer uses their pictures in the article.
- The report you get back ends with the article's Markdown (cut when long: read_article reads the rest). Read it only when you need to: the user asks about it, or you must hand its pictures to builders. Do not rewrite it or criticize it.
- When the user wants a change in the article, pass it to the writer with ask_writer in their own words (what to change and where). Never edit the article yourself and never turn their change into your own plan.
- Tell the user in one or two sentences that the article is ready and that they find it in the file panel, in the article group."""
```

تابع `orchestrator_prompt` را با این جایگزین کن:

```python
def orchestrator_prompt(one_builder: bool) -> str:
    """The Orchestrator's system prompt: the team text (adapted when ONE builder does the deck) + the article rules."""
    if not one_builder:
        return ORCHESTRATOR + ARTICLE_RULES
    return (
        ORCHESTRATOR.replace(TEAM_LINE, ONE_BUILDER_LINE).replace(STEP5_LINE, ONE_BUILDER_STEP5)
        + ONE_BUILDER_RULES
        + ARTICLE_RULES
    )
```

## بخش ۵ — تغییر کوچک در سه فایل موجود

### `apps/workflows/image_agent.py`

`skill_runtime` به importها اضافه شود (`from apps.workflows import image_finder, prompts, runner, skill_runtime`). تابع `run_image_agent` کامل این شود. پیش‌فرض‌ها همان رفتار تیم اسلاید است:

```python
def run_image_agent(
    run_id,
    request: str,
    *,
    generate=None,
    agent: str = AGENT,
    thread: str = THREAD,
    system: str = prompts.IMAGE_AGENT,
    role: str = "",
) -> str:
    """One request to an image agent; its thread continues from its previous requests.

    The slide team's agent is the default (agent and thread "image"). The article writer has its own
    ("writer-image", role "writer_image" for its skills)."""
    bundle = skill_runtime.for_run(run_id, role) if role else skill_runtime.Bundle()
    ctx = Ctx(
        run_id,
        agent,
        Workspace(
            runner.workspace_root(run_id), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"generate": generate, "skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=system + bundle.system,
        task=request,
        tools=[*TOOLS, *bundle.tools],
        thread=thread,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate),
        finalize=FINALIZE,
        images=IMAGES_BUILDER,
    )
    return res.text.strip() or "(the image agent gave no report)"
```

در `compare_images` شرط SVG این شود (ویدیو هم روی شیت نمی‌رود):

```python
    if any(by[i].mime == "image/svg+xml" or by[i].mime.startswith("video/") for i in a.asset_ids):
        return ToolOutput("ERROR: SVG logos and videos cannot be compared on a sheet; use list_assets")
```

### `apps/workflows/tools_inputs.py`

`run_research` کامل این شود (مقاله‌نویس رشته‌ی پایدار و اسکیل خودش را می‌دهد؛ تماس قبلی `run_research(run_id, goal)` همان می‌ماند):

```python
def run_research(
    run_id, goal: str, *, agent: str = "research", thread: str = "", role: str = "research"
) -> str:
    bundle = skill_runtime.for_run(run_id, role)
    ctx = Ctx(
        run_id,
        agent,
        Workspace(
            runner.workspace_root(run_id), SCOPES["research"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile="search_agent",
        system=prompts.RESEARCH + bundle.system,
        task=f"Goal: {goal}",
        tools=[*WEB_TOOLS, *FS_TOOLS[:2], *bundle.tools],
        thread=thread,
        max_steps=12,
    )
    return res.text
```

### `apps/workflows/tools_media.py`

- در اول `resolve_image`:
  ```python
      if target.startswith("vid_"):
          raise WorkspaceError("videos cannot be viewed; they are only embedded in articles")
  ```
- `asset_line` کامل این شود (مقاله‌نویس باید مسیر دقیق فایل را بداند؛ `path` آخر خط می‌آید):
  ```python
  def asset_line(a: Asset) -> str:
      m = a.meta or {}
      who = "user" if a.found_by == "user" else (a.found_by or "found")
      if a.mime.startswith("video/"):
          return (
              f"{a.asset_id} [{who}] VIDEO {a.mime} {a.size_bytes // 1024} KB "
              f"name={(a.caption or '')[:60]!r} path={a.path}"
          )
      line = (
          f"{a.asset_id} [{who}] {a.width}x{a.height} aspect={round(a.width / (a.height or 1), 2)} "
          f"lum={m.get('luminance')} top={m.get('lum_top')} bottom={m.get('lum_bottom')} "
          f"caption={(a.caption or '')[:60]!r}"
      )
      line += f" note={a.alt!r}" if a.alt else ""
      return f"{line} path={a.path}"
  ```

## بخش ۶ — `apps/workflows/articles.py` (فایل تازه)

توابع خالص: lint، متادیتای پنل، بلوک گزارش.

```python
"""Articles: Markdown files under article/. Pure helpers (no model calls): lint, panel metadata, report block."""

import posixpath
import re
from pathlib import Path

DIR = "article"
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MD_IMG = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
TAG = re.compile(r"<(img|video|source)\b([^>]*)>", re.I)
ATTR = re.compile(r"\b(src|poster)\s*=\s*[\"']([^\"']+)[\"']", re.I)
FORBIDDEN = re.compile(r"<\s*(script|iframe|object|embed|style|link)\b|\son[a-z]+\s*=", re.I)


def refs(text: str) -> list[str]:
    """Every media reference: ![alt](path), <img src>, <video src poster>, <source src>."""
    out = [m.group(1) for m in MD_IMG.finditer(text)]
    for tag in TAG.finditer(text):
        out += [value for _, value in ATTR.findall(tag.group(2))]
    return out


def local(ref: str) -> str | None:
    """'../assets/x.jpg' written inside article/ -> 'assets/x.jpg'; None when it leaves the workspace."""
    path = posixpath.normpath(posixpath.join(DIR, ref))
    return None if path.startswith(("..", "/")) else path


def lint_article(text: str, known_assets: set[str], root: Path) -> list[str]:
    issues: list[str] = []
    if not re.search(r"(?m)^#\s+\S", text):
        issues.append("the article has no '# title' line")
    if FORBIDDEN.search(text):
        issues.append("scripts, styles, iframes, embeds and on* handlers are not allowed")
    for ref in dict.fromkeys(refs(text)):
        if ref.startswith("data:"):
            continue
        if re.match(r"(?i)^(https?:)?//", ref):
            issues.append(
                f"{ref[:80]!r}: media must be local files (ask the image agent), never URLs"
            )
            continue
        rel = local(ref)
        if rel is None or not rel.startswith(("assets/", "renders/")):
            issues.append(f"{ref!r}: use ../assets/<file> or ../renders/<deck>/<scene>.png")
        elif rel.startswith("assets/") and rel not in known_assets:
            issues.append(f"{ref!r}: no such asset. Known: {sorted(known_assets)[:8]}")
        elif rel.startswith("renders/") and not (root / rel).is_file():
            issues.append(f"{ref!r}: that render does not exist")
    return issues


def _excerpt(text: str, limit: int = 170) -> str:
    for block in re.split(r"\n\s*\n", text):
        b = block.strip()
        if not b or b[0] in "#<!|>-*`" or re.match(r"\d+\.\s", b):
            continue
        b = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", b)
        b = " ".join(re.sub(r"[*_`]", "", b).split())
        return b if len(b) <= limit else b[: limit - 1].rstrip() + "…"
    return ""


def _cover(root: Path, text: str) -> str:
    for ref in refs(text):
        rel = local(ref)
        if rel and rel.startswith(("assets/", "renders/")) and Path(rel).suffix.lower() in IMG_EXT:
            if (root / rel).is_file():
                return rel
    return ""


def meta(root: Path, rel: str) -> dict:
    """What the panel shows for one article: title, excerpt, cover picture (workspace path) and word count."""
    text = (root / rel).read_text(encoding="utf-8")
    title = next((m.group(1).strip() for m in re.finditer(r"(?m)^#\s+(.+)$", text)), Path(rel).stem)
    return {
        "path": rel,
        "title": title,
        "excerpt": _excerpt(text),
        "cover": _cover(root, text),
        "words": len(text.split()),
    }


def report_block(root: Path, limit: int = 30_000) -> str:
    """The article code appended to the writer's report, so the Orchestrator can read it."""
    adir = root / DIR
    files = sorted(adir.glob("*.md")) if adir.exists() else []
    if not files:
        return "\n\nNO ARTICLE FILE EXISTS YET."
    parts, left = [], limit
    for p in files:
        text = p.read_text(encoding="utf-8")
        rel = p.relative_to(root).as_posix()
        shown = text[: max(left, 0)]
        left -= len(shown)
        cut = ""
        if len(shown) < len(text):
            cut = f"\n...(cut here; read the rest with read_article path={rel} start={shown.count(chr(10)) + 1})"
        parts.append(f"<<<ARTICLE {rel} ({len(text.split())} words)>>>\n{shown}{cut}\n<<<END>>>")
    return "\n\n" + "\n\n".join(parts)
```

## بخش ۷ — `apps/workflows/writer.py` (فایل تازه)

```python
"""The article writer: ONE persistent agent for the project's articles (Markdown under article/).

It has its own researcher (thread writer-search) and image agent (thread writer-image). The Orchestrator wakes it
with ask_writer and names the user's attachments by code; the writer can read EVERY attachment of the project.
"""

from pathlib import Path

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows import articles, image_agent, prompts, runner, skill_runtime, tools_inputs
from apps.workflows.agent_loop import IMAGES_ORCHESTRATOR, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.guards import guarded
from apps.workflows.models import Asset, Upload
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LIST_ASSETS_TOOL, LOOK_TOOL, VIEW_TOOL
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "writer"
AGENT = THREAD = "writer"
SEARCH = "writer-search"
IMAGES = "writer-image"
MAX_STEPS = 40
MAX_TOKENS = 16000
MAX_RESEARCH = 6  # researcher calls per ask_writer request
NO_REPORT = "(the writer gave no report; the article is below)"
FINALIZE = (
    "Stop calling tools. Reply to the Orchestrator now, at most 8 short lines: the article file(s) you wrote "
    "or changed, what each part covers, the asset ids you used, what you could not find or do, and any "
    "assumption. Do not paste the article: the system appends its code."
)


def attachment_index(run_id) -> list[dict]:
    """Every attachment of the project by code: user pictures and videos (asset ids), documents and audio (upload ids)."""
    rows = []
    for a in Asset.objects.filter(run_id=run_id, found_by="user").order_by("id"):
        if a.mime.startswith("video/"):
            kind, info = "video", f"{a.mime}, {a.size_bytes // 1024} KB, file ../{a.path}"
        elif a.mime == "image/svg+xml":
            kind, info = "logo", f"file ../{a.path}"
        else:
            kind, info = "image", f"{a.width}x{a.height}, file ../{a.path}"
        rows.append({"id": a.asset_id, "kind": kind, "name": a.caption or a.path, "info": info})
    kinds = run_inputs(run_id)
    ups = {str(u.pk): u for u in Upload.objects.filter(pk__in=[k for k in kinds if k != "message"])}
    for uid, kind in kinds.items():
        name = (
            "the user's long message"
            if uid == "message"
            else (ups[uid].original_name if uid in ups else uid)
        )
        use = (
            "audio: transcribe_audio first, then read_document"
            if kind == "audio"
            else "read_document"
        )
        rows.append({"id": uid, "kind": kind, "name": name, "info": use})
    return rows


def build_task(run_id, request: str, named, slides) -> str:
    root = runner.workspace_root(run_id)
    rows = attachment_index(run_id)
    by_id = {r["id"]: r for r in rows}

    def line(r: dict) -> str:
        return f'- {r["id"]} [{r["kind"]}] "{r["name"]}" ({r["info"]})'

    named = list(dict.fromkeys(named))
    chosen = [by_id[i] for i in named if i in by_id]
    lines = [
        "REQUEST FROM THE ORCHESTRATOR (the user's words):",
        request.strip(),
        "",
        "ATTACHMENTS THE ORCHESTRATOR NAMED:",
    ]
    lines += [line(r) for r in chosen] or ["(none named)"]
    if missing := [i for i in named if i not in by_id]:
        lines.append(
            f"(not attachments of this project: {', '.join(missing)}; list_assets shows every picture)"
        )
    if rest := [r for r in rows if r not in chosen]:
        lines += [
            "ALL THE OTHER ATTACHMENTS OF THE PROJECT (use them if they help):",
            *[line(r) for r in rest],
        ]
    if slides:
        lines += ["", "SLIDES SENT TO YOU:"]
        for s in slides:
            pic = f"picture ../{s['png']}" if s["png"] else "not rendered yet"
            lines.append(f"- {s['scene']}: {pic}; title {s['title']!r}; text {s['text'][:300]!r}")
    adir = root / articles.DIR
    mine = (
        [articles.meta(root, p.relative_to(root).as_posix()) for p in sorted(adir.glob("*.md"))]
        if adir.exists()
        else []
    )
    lines += [
        "",
        "ARTICLE FILES NOW: "
        + (", ".join(f"{m['path']} ({m['words']} words)" for m in mine) or "none yet"),
    ]
    return "\n".join(lines)


def with_article_lint(spec: ToolSpec) -> ToolSpec:
    """fs_write / fs_edit on article/*.md: Markdown only, and the lint answers in the same tool result."""

    def fn(ctx, a):
        rel = Path(a.path.strip().lstrip("/")).as_posix()
        in_article = rel.startswith(articles.DIR + "/")
        if in_article and not rel.endswith(".md"):
            return ToolOutput("ERROR: files under article/ must be Markdown (.md)")
        out = spec.fn(ctx, a)
        if in_article and not out.text.startswith("ERROR"):
            known = set(Asset.objects.filter(run_id=ctx.run_id).values_list("path", flat=True))
            text = (ctx.workspace.root / rel).read_text(encoding="utf-8")
            if issues := articles.lint_article(text, known, ctx.workspace.root):
                out.text += "\nLINT (fix now):\n- " + "\n- ".join(issues)
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


class ResearchArgs(BaseModel):
    goal: str = Field(
        description="What to find out on the web, specific. The researcher returns notes with source URLs "
        "and remembers your earlier questions."
    )


class ImagesArgs(BaseModel):
    request: str = Field(
        description="Which pictures the article needs (cover and figures): subjects, mood, orientation. "
        "One request may ask for several."
    )


def ask_researcher(ctx: Ctx, a: ResearchArgs) -> ToolOutput:
    used = ctx.extra.get("research_calls") or 0
    if used >= MAX_RESEARCH:
        return ToolOutput(
            f"ERROR: research limit ({MAX_RESEARCH}) reached for this task; write with what you have"
        )
    ctx.extra["research_calls"] = used + 1
    notes = tools_inputs.run_research(
        ctx.run_id, a.goal, agent=SEARCH, thread=SEARCH, role="writer_search"
    )
    return ToolOutput(notes[:8000])


def ask_image_agent(ctx: Ctx, a: ImagesArgs) -> ToolOutput:
    report = image_agent.run_image_agent(
        ctx.run_id,
        a.request,
        generate=ctx.extra.get("generate"),
        agent=IMAGES,
        thread=IMAGES,
        system=prompts.IMAGE_AGENT + prompts.IMAGE_AGENT_ARTICLE,
        role="writer_image",
    )
    return ToolOutput(report[:4000])


def tools() -> list[ToolSpec]:
    return [
        *[with_article_lint(t) if t.name in ("fs_write", "fs_edit") else t for t in FS_TOOLS],
        ToolSpec(
            "ask_researcher",
            "Ask your own web researcher a specific question. Use only when the inputs lack the facts.",
            ResearchArgs,
            ask_researcher,
        ),
        ToolSpec(
            "ask_image_agent",
            "Ask your own image agent for photos (cover and figures); it returns asset_ids with notes.",
            ImagesArgs,
            ask_image_agent,
        ),
        *[t for t in INPUT_TOOLS if t.name != "web_research"],
        LOOK_TOOL,
        VIEW_TOOL,
        LIST_ASSETS_TOOL,
    ]


def run_writer(run_id, request: str, *, attachments=(), slides=(), generate=None) -> str:
    """One task for the writer; its thread continues from the earlier tasks. Returns its report + the article code."""
    bundle = skill_runtime.for_run(run_id, "writer")
    root = runner.workspace_root(run_id)
    ctx = Ctx(
        run_id,
        AGENT,
        Workspace(root, SCOPES["writer"], settings.WORKSPACE_MAX_TEXT_BYTES),
        {"generate": generate, "skills": bundle.allowed, "inputs": run_inputs(run_id)},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=prompts.WRITER + bundle.system,
        task=build_task(run_id, request, attachments, slides),
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=FINALIZE,
        images=IMAGES_ORCHESTRATOR,
    )
    return (res.text.strip() or NO_REPORT) + articles.report_block(root)
```

## بخش ۸ — Orchestrator: `ask_writer` و `read_article`

**`apps/workflows/orchestrate.py`** — importها: `from pathlib import Path`، و `articles`، `writer` به بلوک `from apps.workflows import (...)`. مدل‌ها و تابع‌ها کنار بقیه‌ی ابزارها:

```python
class AskWriterArgs(BaseModel):
    request: str = Field(
        description="What the user wants written or changed, in THEIR words (topic, language, length, tone, or the "
        "change they ask for and where). Do not add your own suggestions or instructions."
    )
    attachments: list[str] = Field(
        default_factory=list,
        description="Codes of the user's attachments the article should use: asset ids (img_..., vid_...) and upload "
        "ids of documents and audio. The writer can read every attachment of the project; name the ones that matter.",
    )
    slides: list[SceneId] = Field(
        default_factory=list,
        description="Slides whose rendered pictures (and text) go to the writer, e.g. pictures the builders made "
        "for the article",
    )


class ReadArticleArgs(BaseModel):
    path: str = Field("article/main.md", description="An article file under article/")
    start: int = Field(1, ge=1, description="First line to read (400 lines per call)")


def ask_writer(ctx: Ctx, a: AskWriterArgs) -> ToolOutput:
    slides = []
    if a.slides:
        scenes = oc._scenes(Run.objects.get(pk=ctx.run_id))
        for sid in oc._checked(ctx, a.slides):
            png = oc._paths(sid)[1]
            slides.append(
                {
                    "scene": sid,
                    "png": png if (ctx.workspace.root / png).exists() else "",
                    "title": scenes[sid].get("title") or "",
                    "text": scenes[sid].get("text") or "",
                }
            )
    report = writer.run_writer(
        ctx.run_id,
        a.request,
        attachments=a.attachments,
        slides=slides,
        generate=ctx.extra.get("generate"),
    )
    return ToolOutput(report)


def read_article(ctx: Ctx, a: ReadArticleArgs) -> ToolOutput:
    rel = Path(a.path.strip().lstrip("/")).as_posix()
    if not rel.startswith(articles.DIR + "/"):
        return ToolOutput("ERROR: articles live under article/")
    return ToolOutput(ctx.workspace.read(rel, start=a.start))
```

داخل `tools()` قبل از `LIST_ASSETS_TOOL`:

```python
(
    ToolSpec(
        "ask_writer",
        "Wake the article writer (its own conversation, researcher and image agent) to write or change an "
        "article. Not gated by the slide plan. Its report ends with the article's Markdown.",
        AskWriterArgs,
        ask_writer,
    ),
)
(
    ToolSpec(
        "read_article",
        "Read an article file (400 lines per call) when the report was cut or you need to read it again.",
        ReadArticleArgs,
        read_article,
    ),
)
```

## بخش ۹ — پنل: پیش‌نمایش مقاله، رندر، Range

### `apps/panel/tree.py`

۱) import: `from apps.workflows import articles, runner, uploads`.

۲) `_asset_item` کامل:

```python
def _asset_item(run: Run, a: Asset) -> dict:
    video = a.mime.startswith("video/")
    return {
        "ref": f"asset:{a.asset_id}",
        "label": (a.caption or a.asset_id)[:40],
        "icon": "film" if video else "image",
        "thumb": "" if video else media_url(run, a.path),
        "status": "",
    }
```

۳) در `build_tree` بعد از ساخت `slides` و قبل از `notes`:

```python
    article_items = []
    adir = root / articles.DIR
    for p in sorted(adir.glob("*.md")) if adir.exists() else []:
        m = articles.meta(root, p.relative_to(root).as_posix())
        cover = root / m["cover"] if m["cover"] else None
        article_items.append(
            {
                "ref": f"file:{m['path']}",
                "label": m["title"],
                "excerpt": m["excerpt"],
                "words": m["words"],
                "thumb": f"{media_url(run, m['cover'])}?v={cover.stat().st_mtime_ns}" if cover else "",
                "icon": "file-text",
                "status": "",
            }
        )
```

و در `groups` بعد از گروه `slides`:

```python
(
    {
        "key": "article",
        "label": "مقاله",
        "icon": "newspaper",
        "grid": False,
        "open": True,
        "items": article_items,
    },
)
```

در `has_media` عبارت `("audio", "document", "image", "logo")` ← `("audio", "document", "image", "logo", "video")`.

۴) `preview_ctx`، شاخه‌ی `kind == "asset"`: بعد از ساخت `url`:

```python
if a.mime.startswith("video/"):
    return {
        "title": a.caption or a.asset_id,
        "video": url,
        "download": url,
        "meta": [("نوع", a.mime)],
    }
```

۵) `preview_ctx`، شاخه‌ی `file`، زیر `out["markdown"] = ext == ".md"`:

```python
            if out["markdown"] and rel.startswith(articles.DIR + "/"):
                out["article"], out["base"] = True, media_url(run, articles.DIR + "/")
```

(`tree_version` بدون تغییر کافی است: هر نوشتن مقاله یک `FileRevision` می‌سازد.)

### `_tree.html`

در گروه‌ها، `{% if g.grid %} ... {% else %} <ul>` را این‌طور کن (فقط یک `elif` تازه):

```html
    {% elif g.key == "article" %}
    <div class="tree-articles">
      {% for it in g.items %}
      <button type="button" class="tree-article" data-preview="{{ it.ref }}" title="{{ it.label }}">
        {% if it.thumb %}<img src="{{ it.thumb }}" alt="" loading="lazy">{% endif %}
        <span class="tree-article-title">{{ it.label }}</span>
        {% if it.excerpt %}<span class="tree-article-excerpt">{{ it.excerpt }}</span>{% endif %}
        <span class="num text-3 text-xs">{{ it.words }} کلمه</span>
      </button>
      {% endfor %}
    </div>
    {% else %}
```

### `_preview.html`

۱) بعد از شاخه‌ی `{% elif image %}...` یک شاخه‌ی ویدیو:

```html
      {% elif video %}
      <video controls preload="metadata" src="{{ video }}" class="mx-auto max-h-[70vh] rounded border border-base-300"></video>
```

۲) خط `{% if markdown %}<div class="markdown-body text-sm" data-md>{{ text }}</div>` این شود:

```html
          {% if article %}<article class="article" dir="auto" data-md data-article data-base="{{ base }}">{{ text }}</article>
          {% elif markdown %}<div class="markdown-body text-sm" data-md>{{ text }}</div>
```

### `panel.css` (به انتها؛ فقط توکن‌های موجود)

```css
/* ------------------------------------------------------------------- article */
.tree-articles { display: flex; flex-direction: column; gap: 8px; padding: 4px; }
.tree-article { display: flex; flex-direction: column; gap: 6px; width: 100%; padding: 8px; border: 1px solid var(--color-base-300); border-radius: 10px; text-align: start; transition: background-color .15s, border-color .15s; }
.tree-article:hover { background: var(--raised); border-color: var(--text-3); }
.tree-article img { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; border-radius: 6px; border: 1px solid var(--color-base-300); }
.tree-article-title { font-size: .875rem; font-weight: 600; line-height: 1.6; color: var(--color-base-content); }
.tree-article-excerpt { display: -webkit-box; -webkit-line-clamp: 3; line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; font-size: .75rem; line-height: 1.7; color: var(--text-2); }

.article { max-width: 46rem; margin-inline: auto; padding: 8px 4px 32px; font-size: 1.0625rem; line-height: 2; color: var(--color-base-content); overflow-wrap: anywhere; }
.article > :first-child { margin-top: 0; }
.article h1 { margin-block: 0 .5em; font-size: 2rem; line-height: 1.45; font-weight: 600; }
.article h2 { margin-block: 2em .5em; padding-bottom: .3em; border-bottom: 1px solid var(--color-base-300); font-size: 1.5rem; line-height: 1.5; font-weight: 600; }
.article h3 { margin-block: 1.6em .4em; font-size: 1.2rem; line-height: 1.6; font-weight: 600; }
.article p { margin-block: 0 1.1em; }
.article h1 + p { font-size: 1.15rem; color: var(--text-2); }
.article a { color: var(--color-accent); text-decoration: underline; text-underline-offset: 3px; }
.article :where(ul, ol) { margin-block: 0 1.1em; padding-inline-start: 1.6em; list-style: revert; }
.article li { margin-block: .25em; }
.article blockquote { margin: 1.4em 0; padding: .2em 1em; border-inline-start: 3px solid var(--color-accent); color: var(--text-2); }
.article figure { margin: 1.8em 0; }
.article :where(img, video) { display: block; max-width: 100%; height: auto; margin-inline: auto; border-radius: 12px; border: 1px solid var(--color-base-300); background: var(--raised); }
.article figcaption { margin-top: .6em; text-align: center; font-size: .875rem; line-height: 1.7; color: var(--text-3); }
.article table { display: block; width: 100%; margin: 1.4em 0; overflow-x: auto; border-collapse: collapse; font-size: .9375rem; line-height: 1.8; }
.article :where(th, td) { padding: .5em .8em; border: 1px solid var(--color-base-300); text-align: start; }
.article th { background: var(--raised); font-weight: 600; }
.article hr { margin: 2.4em 0; border: 0; border-top: 1px solid var(--color-base-300); }
.article :not(pre) > code { padding: .1em .35em; border-radius: 4px; background: color-mix(in oklab, currentColor 8%, transparent); font-size: .9em; direction: ltr; unicode-bidi: isolate; }
.article pre { margin: 1.4em 0; padding: .75rem 1rem; overflow: auto; border-radius: 8px; background: color-mix(in oklab, currentColor 6%, transparent); direction: ltr; text-align: left; font-size: .875rem; line-height: 1.7; }
.article pre code.hljs { padding: 0; background: transparent; }
```

### `panel.js`

۱) بالای `renderMarkdown` دو چیز اضافه شود و خود `renderMarkdown` جایگزین شود:

```js
  var ARTICLE_OPTS = { ADD_TAGS: ["video", "source"], ADD_ATTR: ["controls", "preload", "poster", "playsinline"] };

  // article media are relative paths written inside article/: resolve them against the media URL; remote media is dropped
  function localizeMedia(el) {
    var base = el.dataset.base || "/";
    el.querySelectorAll("img[src], video[src], source[src], video[poster]").forEach(function (n) {
      ["src", "poster"].forEach(function (a) {
        var v = n.getAttribute(a);
        if (!v) return;
        if (/^(https?:)?\/\//i.test(v)) {
          n.remove();
          return;
        }
        if (!/^(data:|\/)/i.test(v)) n.setAttribute(a, new URL(v, location.origin + base).pathname);
      });
    });
  }

  function renderMarkdown(root) {
    root.querySelectorAll("[data-md]:not([data-done])").forEach(function (el) {
      el.dataset.done = "1";
      if (!window.marked || !window.DOMPurify) return;
      var article = el.hasAttribute("data-article");
      el.innerHTML = DOMPurify.sanitize(marked.parse(el.textContent), article ? ARTICLE_OPTS : undefined);
      if (article) localizeMedia(el);
    });
    root.querySelectorAll("pre code:not([data-hl])").forEach(function (c) {
      c.dataset.hl = "1";
      if (window.hljs) hljs.highlightElement(c);
    });
  }
```

### `apps/panel/api_runs.py` — Range برای ویدیو

importها: `import re` و `from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse`. آخر ویوی `media` به‌جای `return FileResponse(...)` این شود: `return _serve(request, real)`. تابع‌ها بالای `media`:

```python
def _slice(f, length: int, chunk: int = 64 * 1024):
    try:
        while length > 0:
            data = f.read(min(chunk, length))
            if not data:
                break
            length -= len(data)
            yield data
    finally:
        f.close()


def _serve(request, real):
    """The file, with HTTP Range support (videos must seek)."""
    ctype = mimetypes.guess_type(real.name)[0] or "application/octet-stream"
    size = real.stat().st_size
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", "").strip())
    if not m or not (m[1] or m[2]):
        resp = FileResponse(open(real, "rb"), content_type=ctype)
        resp["Accept-Ranges"] = "bytes"
        return resp
    if m[1]:
        start, end = int(m[1]), min(int(m[2] or size - 1), size - 1)
    else:  # "bytes=-N": the last N bytes
        start, end = max(0, size - int(m[2])), size - 1
    if start > end:
        resp = HttpResponse(status=416)
        resp["Content-Range"] = f"bytes */{size}"
        return resp
    f = open(real, "rb")
    f.seek(start)
    resp = StreamingHttpResponse(_slice(f, end - start + 1), status=206, content_type=ctype)
    resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    resp["Content-Length"] = str(end - start + 1)
    resp["Accept-Ranges"] = "bytes"
    return resp
```

## بخش ۱۰ — اندپوینت رونویسی

**`apps/workflows/views.py`** (جایگزین کامل خط placeholder):

```python
"""HTTP entry points of the workflows app that are not panel pages."""

import hmac
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError
from apps.workflows.guards import failure_text, safe_error
from apps.workflows.transcript import FORMATS, MAX_INLINE_BYTES, transcribe_audio

LANG = re.compile(r"^[a-z]{2,3}$")


def _authorized(request) -> bool:
    sent = request.headers.get("Authorization", "")
    if not sent.startswith("Bearer "):
        return False
    return hmac.compare_digest(sent[7:].strip().encode(), settings.TRANSCRIBE_API_TOKEN.encode())


@csrf_exempt
@require_POST
def transcribe_api(request):
    """POST /api/transcribe/  (multipart: file, optional language) -> {language, text, segments}.

    For other projects on this server. Authorization: Bearer <TRANSCRIBE_API_TOKEN>. Runs the same
    transcribe_audio as the panel (profile `transcript`: Gemini and/or Whisper), synchronously.
    """
    if not settings.TRANSCRIBE_API_TOKEN:
        raise Http404
    if not _authorized(request):
        return JsonResponse({"error": "unauthorized"}, status=401)
    f = request.FILES.get("file")
    if f is None:
        return JsonResponse({"error": "multipart field 'file' is required"}, status=400)
    ext = Path(f.name).suffix.lower()
    if ext not in FORMATS:
        return JsonResponse(
            {"error": f"unsupported audio type; use one of {sorted(FORMATS)}"}, status=400
        )
    if f.size > MAX_INLINE_BYTES:
        return JsonResponse({"error": "audio is larger than 18 MB"}, status=413)
    language = (request.POST.get("language") or "fa").strip().lower()
    if not LANG.match(language):
        return JsonResponse(
            {"error": "language must be a 2-3 letter code like fa or en"}, status=400
        )

    tmp_dir = Path(settings.MEDIA_ROOT) / "transcribe-tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"{uuid.uuid4().hex}{ext}"
    try:
        with open(tmp, "wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
        doc = transcribe_audio(tmp, language_hint=language)
    except (AllAttemptsFailed, LLMError, StructuredOutputError) as exc:
        failure_text(exc, "transcribe api")  # scrubbed traceback in the server console
        return JsonResponse(
            {"error": "transcription failed", "detail": safe_error(exc)}, status=502
        )
    finally:
        tmp.unlink(missing_ok=True)
    return JsonResponse(
        {
            "language": doc.language,
            "text": doc.text,
            "segments": [s.model_dump() for s in doc.segments],
        },
        json_dumps_params={"ensure_ascii": False},
    )
```

**`config/urls.py`:** `from apps.workflows.views import transcribe_api` و در `urlpatterns`: `path("api/transcribe/", transcribe_api, name="transcribe-api"),`

نحوه‌ی استفاده از پروژه‌ی دیگر روی همین سرور (در پایان فاز در `docs/README.md` هم بیاید). `timeout` را بلند بگذار، چون تماس هم‌زمان است:

```bash
curl -X POST http://127.0.0.1:8000/api/transcribe/ \
  -H "Authorization: Bearer $TRANSCRIBE_API_TOKEN" -F file=@a.mp3 -F language=fa
```

```python
import httpx

r = httpx.post(
    "http://127.0.0.1:8000/api/transcribe/",
    headers={"Authorization": f"Bearer {token}"},
    files={"file": open("a.mp3", "rb")},
    data={"language": "fa"},
    timeout=600,
)
r.raise_for_status()
print(r.json()["text"])
```

## بخش ۱۱ — تست‌ها (فقط این دو فایل)

### `tests/test_transcribe_api.py`

```python
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.llm.errors import LLMError
from apps.workflows import views as wv
from apps.workflows.transcript import Segment, TranscriptDoc

pytestmark = pytest.mark.django_db
URL = "/api/transcribe/"
TOKEN = "t0ken-for-tests"


@pytest.fixture
def seen(settings, tmp_path, monkeypatch):
    settings.TRANSCRIBE_API_TOKEN = TOKEN
    settings.MEDIA_ROOT = tmp_path
    got = {}

    def fake(path, *, run_id=None, language_hint="fa"):
        got.update(path=path, lang=language_hint, existed=path.exists())
        return TranscriptDoc(
            language=language_hint, segments=[Segment(start=0, end=1, text="سلام")]
        )

    monkeypatch.setattr(wv, "transcribe_audio", fake)
    return got


def post(client, token=TOKEN, name="a.mp3", **data):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.post(URL, {"file": SimpleUploadedFile(name, b"ID3fake"), **data}, **headers)


def test_token_is_required_and_no_token_means_no_endpoint(seen, client, settings):
    assert post(client, token=None).status_code == 401
    assert post(client, token="wrong").status_code == 401
    settings.TRANSCRIBE_API_TOKEN = ""
    assert post(client).status_code == 404
    assert seen == {}  # the model was never reached


def test_transcribes_and_always_removes_the_temp_file(seen, client):
    r = post(client, language="en")
    assert r.status_code == 200
    assert r.json()["text"] == "سلام" and r.json()["language"] == "en"
    assert r.json()["segments"][0]["text"] == "سلام"
    assert seen["existed"] and seen["lang"] == "en" and not seen["path"].exists()


def test_bad_input_and_provider_failure(seen, client, monkeypatch):
    assert post(client, name="a.txt").status_code == 400
    assert post(client, language="persian!").status_code == 400
    assert client.post(URL, {}, HTTP_AUTHORIZATION=f"Bearer {TOKEN}").status_code == 400
    paths = []

    def boom(path, **kw):
        paths.append(path)
        raise LLMError("auth", "bad key")

    monkeypatch.setattr(wv, "transcribe_audio", boom)
    r = post(client)
    assert r.status_code == 502 and r.json()["error"] == "transcription failed"
    assert not paths[0].exists()
```

### `tests/test_article.py`

```python
import itertools
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows import articles, orchestrate, runner, threads, uploads, writer
from apps.workflows.agent_loop import Ctx
from apps.workflows.assets import register_upload
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import asset_line
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db
_ids = itertools.count(1)
GOOD = (
    '# چای\n\nمقدمه‌ی مقاله.\n\n<figure>\n  <img src="../assets/img_ab12cd34.jpg" alt="x">\n'
    "  <figcaption>c</figcaption>\n</figure>\n"
)


def call(name, **args):
    cid = f"c{next(_ids)}"
    msg = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": cid,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ],
    }
    return ChatResult(
        tool_calls=[ToolCall(cid, name, args)], assistant_message=msg, usage=Usage(1, 1)
    )


def say(text):
    return ChatResult(
        text=text, assistant_message={"role": "assistant", "content": text}, usage=Usage(1, 1)
    )


@pytest.fixture
def world(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", status=Run.Status.DONE, input={}, output={})
    root = runner.workspace_root(run.id)
    (root / "assets").mkdir(parents=True)
    Image.new("RGB", (300, 200), (200, 0, 0)).save(root / "assets" / "img_ab12cd34.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_ab12cd34",
        path="assets/img_ab12cd34.jpg",
        sha256="a" * 64,
        mime="image/jpeg",
        width=300,
        height=200,
        size_bytes=10,
        source_url="https://upload.local/x",
        found_by="user",
    )
    return run, root


def test_lint_and_meta(world):
    _, root = world
    known = {"assets/img_ab12cd34.jpg"}
    assert articles.lint_article(GOOD, known, root) == []
    bad = '# t\n\n![x](https://a.test/x.png)\n<img src="../assets/nope.jpg">\n<img src="../../etc/passwd">\n<script>1</script>\n'
    issues = " | ".join(articles.lint_article(bad, known, root))
    assert "never URLs" in issues and "no such asset" in issues
    assert "use ../assets" in issues and "scripts" in issues
    (root / "article").mkdir()
    (root / "article" / "main.md").write_text(GOOD, encoding="utf-8")
    m = articles.meta(root, "article/main.md")
    assert (m["title"], m["excerpt"], m["cover"]) == (
        "چای",
        "مقدمه‌ی مقاله.",
        "assets/img_ab12cd34.jpg",
    )


def test_ask_writer_wakes_the_persistent_writer_and_returns_the_article_code(world):
    run, root = world
    script = [
        call("fs_write", path="article/main.md", content="# t\n\n![x](../assets/nope.jpg)\n"),
        call("fs_write", path="article/main.md", content=GOOD, overwrite=True),
        say("Wrote article/main.md: lead and one figure (img_ab12cd34)."),
    ]
    seen = []

    def generate(profile, messages, **kw):
        seen.append((profile, kw.get("agent"), [dict(m) for m in messages]))
        return script.pop(0)

    ctx = Ctx(
        run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {"generate": generate}
    )
    out = orchestrate.ask_writer(
        ctx,
        orchestrate.AskWriterArgs(
            request="یک مقاله درباره‌ی چای بنویس", attachments=["img_ab12cd34"]
        ),
    )
    assert [(p, a) for p, a, _ in seen] == [("writer", "writer")] * 3
    task = seen[0][2][-1]["content"]
    assert "img_ab12cd34" in task and "[image]" in task and "ARTICLE FILES NOW: none yet" in task
    assert "no such asset" in json.dumps(
        seen[1][2], ensure_ascii=False
    )  # the lint answered the first write
    assert out.text.startswith("Wrote article/main.md")
    assert "<<<ARTICLE article/main.md" in out.text and "# چای" in out.text
    assert threads.exists(run.id, "writer")
    assert (root / "article" / "main.md").read_text(encoding="utf-8") == GOOD


def test_video_upload_is_registered_and_the_writer_sees_it(world):
    run, root = world
    up = uploads.store_upload(
        SimpleUploadedFile("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
    )
    assert up.kind == "video" and up.mime == "video/mp4"
    a = register_upload(run.id, root, up)
    assert a.asset_id.startswith("vid_") and (root / a.path).is_file() and a.brief()["aspect"] == 0
    assert "VIDEO" in asset_line(a) and a.path in asset_line(a)
    assert any(
        r["id"] == a.asset_id and r["kind"] == "video" for r in writer.attachment_index(run.id)
    )
    with pytest.raises(uploads.UploadError):
        uploads.store_upload(SimpleUploadedFile("x.mp4", b"this is not a video at all"))
```

### تست‌های قدیمی که احتمالاً باید بازنویسی شوند (نه حذف)

`make test` را اجرا کن و فقط شکست‌های ناشی از این فاز را درست کن:

- **تعداد یا فهرست ثابت نقش‌های اسکیل** در `test_playbook_skills.py` (حالا ۳ نقش بیشتر).
- **شمارش `REQUIRED` یا فهرست پروفایل‌ها** در `test_settings_pages.py`.
- **مقایسه‌ی دقیق `orchestrator_prompt(False) == ORCHESTRATOR`** در `test_one_builder.py` (حالا `ARTICLE_RULES` هم دارد).
- **مقایسه‌ی دقیق خط `asset_line`** (حالا `path=` آخرش دارد) در `test_image_agent.py` و `test_cost_cached.py`.
- **تست `run_download`** اگر `BytesIO` را فرض می‌کند.

## بخش ۱۲ — اسناد

**`CLAUDE.md`:**
- قاعده‌ی ۱۱: در فهرست چشم‌ها `read_article` (خواندن Markdown مقاله، نه کد اسلاید) و در دست‌ها `ask_writer` اضافه شود.
- قواعد تازه:
  - **۳۹. مقاله‌نویس:** `apps/workflows/writer.py`. ایجنت پایدار با رشته‌های `writer`، `writer-search`، `writer-image` و پروفایل `writer`. فقط با `ask_writer` از Orchestrator بیدار می‌شود (بدون گیت تایید سناریو). همه‌ی اتچمنت‌های پروژه را با کد می‌شناسد. خروجی فقط Markdown زیر `article/`. نوشتن فقط با `fs_write`/`fs_edit` و `with_article_lint`. رسانه‌ی مقاله فقط محلی است (`assets/` ثبت‌شده یا `renders/`)، هرگز URL. گزارشش همیشه با کد مقاله (`articles.report_block`) به Orchestrator می‌رسد. Orchestrator برای مقاله دستور یا پیشنهاد نمی‌دهد و فقط اصلاح کاربر را عیناً منتقل می‌کند.
  - **۴۰. ویدیو:** فقط از `store_upload` (stream، سقف ۳۰۰MB). به‌صورت `Asset` با `vid_<sha8>` ثبت می‌شود. هیچ مدل یا ابزار دیدنی آن را نمی‌بیند (`resolve_image` رد می‌کند) و فقط در مقاله `<video controls>` می‌شود. هرگز به سازنده‌ی اسلاید داده نمی‌شود.
  - **۴۱. رونویسی HTTP:** `POST /api/transcribe/` فقط با `Authorization: Bearer <TRANSCRIBE_API_TOKEN>` (مقایسه با `hmac.compare_digest`). توکن خالی = اندپوینت وجود ندارد. از همان `transcribe_audio` می‌گذرد. فایل موقت همیشه پاک می‌شود. خطای provider با `safe_error` برمی‌گردد.
- بخش «ساختار»: `writer.py`، `articles.py` و `views.py` (اندپوینت رونویسی).
- دام: `store_upload` برای ویدیو `f.chunks()` را می‌خواند، نه `f.read()`.

**`STATUS.md`:** ردیف ۳۳ با وضعیت ⚠. «فاز جاری» و «سشن بعدی» به‌روز. موارد «روی ماشین خودت» از بخش «معیار پذیرش» پایین.

**`docs/README.md`:** ردیف ۳۳ «مقاله‌نویس و اندپوینت رونویسی» با خروجی «ایجنت پایدار مقاله‌نویس با پژوهشگر و ایجنت تصویر خودش، ویدیو به‌عنوان اتچمنت، پیش‌نمای مقاله در درخت فایل، `POST /api/transcribe/` با توکن» و لینک `phases/phase-33-article-writer.md`. زیر جدول یک بند کوتاه با نمونه‌ی `curl` رونویسی.

**`docs/architecture-agents.md`:** بخش «۱۱.۱۲ مقاله‌نویس (فاز ۳۳)»: Orchestrator با `ask_writer` اتچمنت‌ها و اسلایدها را به مقاله‌نویس می‌دهد. مقاله‌نویس رشته‌ی پایدار خودش، پژوهشگر و ایجنت تصویر خودش را دارد و در `article/*.md` می‌نویسد. گزارشش با کد مقاله برمی‌گردد. پنل مقاله را زیر اسلایدها نشان می‌دهد و در مرورگر با marked و DOMPurify رندر می‌کند.

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز. دقیقاً یک migration (`AlterField` روی `upload.kind`).
- [ ] **روی ماشین خودت، پروفایل:** بعد از `migrate` و `seed_models`، پروفایل «مقاله‌نویس» در `/panel/models/` هست و کلید آماده دارد. نقش‌های `writer*` در ماتریس اسکیل‌ها هستند.
- [ ] **روی ماشین خودت، نوشتن:** پروژه‌ی تازه، موضوع «یک مقاله درباره‌ی … بنویس» به‌همراه یک PDF، یک عکس و یک mp4. Orchestrator بدون `set_plan` و بدون کارت تایید `ask_writer` بزند. در روند کار lane «مقاله‌نویس» با `read_document`، `look`، `ask_researcher` و `ask_image_agent` دیده شود و lane جدا برای «پژوهشگر مقاله‌نویس» و «ایجنت تصویر مقاله‌نویس».
- [ ] **روی ماشین خودت، پیش‌نمایش:** در درخت چپ، زیر «اسلایدها»، گروه «مقاله» با عنوان، چکیده و کاور باشد. کلیک: مقاله‌ی تمیز با figure، عکس و ویدیوی قابل پخش و جلو/عقب‌شدنی. در تم روشن و تیره، عرض ۳۶۰px، و مقاله‌ی انگلیسی (`dir=auto`) درست است.
- [ ] **روی ماشین خودت، گزارش و اصلاح:** در پاسخ Orchestrator کد مقاله بیاید. بنویس «پاراگراف سوم کوتاه‌تر شود»: Orchestrator همان جمله را با `ask_writer` بدهد (بدون دستور فنی)، مقاله‌نویس با `fs_edit` ویرایش کند و فایل را خود Orchestrator ننویسد.
- [ ] **روی ماشین خودت، اسلاید در مقاله:** دک بساز و بنویس «عکس اسلاید ۲ را در مقاله بگذار». `slides=["s2"]` برود و مقاله `../renders/main/s2.png` را figure کند.
- [ ] **روی ماشین خودت، رونویسی:** با `curl` بالا: بدون توکن ۴۰۱؛ با توکن درست متن و سگمنت‌ها؛ فایل `.txt` ۴۰۰؛ پوشه‌ی `media/transcribe-tmp/` بعدش خالی است. از یک پروژه‌ی دیگر روی همان سرور هم امتحان شود.
- [ ] `CLAUDE.md`، `STATUS.md`، `docs/README.md` و `architecture-agents.md` به‌روزند.

## دام‌ها

- **مقاله‌ی خیلی بلند:** هر `fs_write` زیر `MAX_TOKENS=16000` می‌ماند. پرامپت می‌گوید در چند بخش بنویسد. مقاله‌ی فارسیِ چندهزارکلمه‌ای احتمالاً دو بخش می‌شود.
- **گزارش بزرگ:** کد مقاله تا ۳۰ هزار نویسه در کانتکست Orchestrator می‌نشیند و تا آخر پروژه می‌ماند. مقاله‌ی بزرگ‌تر بریده و با `read_article` خوانده می‌شود.
- **`.mov` با HEVC** در Chrome پخش نمی‌شود. فایل پذیرفته می‌شود ولی مرورگر نشانش نمی‌دهد. `.mp4` (H.264) و `.webm` امن‌اند.
- **ویدیو دو نسخه نیست:** `os.link` روی همان دیسک hardlink می‌سازد و فقط روی دیسک متفاوت کپی می‌شود.
- **پژوهشگر پایدار** تاریخچه‌ی نتایج صفحه‌ها را تا آخر پروژه نگه می‌دارد. اگر کانتکستش بزرگ شد، پروژه‌ی تازه بساز.
- **اندپوینت رونویسی هم‌زمان است** و تا پایان رونویسی (چند دقیقه) باز می‌ماند. `timeout` کلاینت را بلند بگذار. سقف همان ۱۸MB `MAX_INLINE_BYTES` است.
- **`TRANSCRIBE_API_TOKEN` را فقط در `.env`** نگه دار. اندپوینت `csrf_exempt` است و تنها محافظش همین توکن است؛ سرور را روی شبکه‌ی عمومی بدون پروکسی باز نکن.

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا `<video controls>` و `<figure>` بعد از DOMPurify سالم می‌مانند؟ (`ARTICLE_OPTS` برای همین هست.) اگر نماند، فقط همان گزینه‌ها را اصلاح کن.
2. آیا Gemini و Claude از طریق gateway schema ابزار `ask_writer` (آرایه‌ی `SceneId` با `pattern`) را می‌پذیرند؟ اگر `bad_request` داد، فقط `pattern` را از آن آرایه بردار (همان ابهام فاز ۲۶).
3. آیا نویسنده بعد از `LINT` واقعاً همان فایل را اصلاح می‌کند؟ اگر نه، متن بخش «THE ARTICLE FILE» در `WRITER` را قوی‌تر کن، نه کد را.
4. آیا ۴۰ قدم برای مقاله‌ی بلند با پژوهش و عکس کافی است؟ اگر نه، فقط `MAX_STEPS` در `writer.py` را بالا ببر.