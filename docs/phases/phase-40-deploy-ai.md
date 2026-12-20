# فاز ۴۰ — استقرار پروژه‌ی تولید محتوا (AI) روی سرور

> محل فایل: `docs/phases/phase-40-deploy-ai.md` در ریپوی **AI**. هر سشن را با خواندن `CLAUDE.md`، `STATUS.md`، این سند و جدول پیشرفت شروع کن و با به‌روزکردن جدول و commit تمام کن. **هیچ رمز، توکن یا کلیدی در این سند، commit یا لاگ‌ها نوشته نشود.**

## ۰. هدف و پیش‌شرط

پروژه‌ی AI روی سرور فعلی (همان سرور فرابخش) و دامنه‌ی `https://ai.farabakhshtahvieh.com` راه بیفتد، با SSL، با همان `.env` و دیتابیس لوکال (با رمز امن تازه) و با اسکریپت `deploy/update.sh`. آپدیت فرابخش کار این فاز نیست. **این فاز نباید به فرابخش آسیب بزند.**

**پیش‌شرط‌ها** (هرکدام برقرار نبود، متوقف شو و گزارش بده):
- کارهای AI فاز ۳۹ تمام است: AI-1، AI-2، AI-7 و AI-8.
- `make lint && make test` سبز است.
- `git status` تمیز است و `HEAD` برابر `origin/main` است. اگر نیست commit و push کن؛ برای AI، CI/CD وجود ندارد و push به main امن است.

## ۱. قوانین سخت

1. **فرابخش خط قرمز است.** این‌ها ممنوع‌اند:
   - دست‌زدن به `/var/www/farabakhsh`، دیتابیس و role فرابخش، دیتابیس‌های ۰ و ۱ ردیس و `.env` فرابخش.
   - `systemctl stop|restart|disable` روی `farabakhsh*`.
   - ویرایش فایل nginx فرابخش.
   - `apt upgrade`، `dist-upgrade`، `autoremove`.
   - نصب pip یا `--break-system-packages` روی پایتون سیستم.
   - تغییر پیکربندی Redis یا Postgres سراسری (به‌جز یک خط `pg_hba` در حالت ضرورت، که فقط reload می‌خواهد).
2. nginx فقط با `nginx -t && systemctl reload nginx` اعمال شود، هرگز restart. اگر `-t` خطا داد، تغییر را برگردان.
3. **هر `apt-get`** با این env اجرا شود تا سرویس‌های فرابخش ناخواسته restart نشوند (`needrestart` روی Ubuntu این کار را می‌کند):
   `DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1 apt-get install -y --no-upgrade ...`
4. قبل از هر تغییر، baseline فرابخش را بگیر (D1) و بعد از پایان با آن مقایسه کن. اگر چیزی عوض شده بود (مثلاً `MainPID` یا وضعیت سرویس)، فوراً متوقف شو، برگردان و گزارش بده.
5. هیچ مقدار حساس (رمز، توکن، کلید، محتوای `.env`) در خروجی، لاگ یا گزارش چاپ نشود. دو استثنا در گزارش نهایی: دو توکن D7 که کاربر باید در `.env` فرابخش بگذارد.
6. فایل‌های موقت (اطلاعات سرور، dump، اسکریپت کمکی) **بیرون از ریپو** و در `%TEMP%\srv_ai\` باشند و در پایان حذف شوند.
7. هر مرحله‌ی سرور idempotent باشد: اول بررسی کن انجام شده یا نه. چون ممکن است چند سشن طول بکشد، جدول پیشرفت را به‌روز نگه دار.
8. نصب‌های سنگین با `run_bg` (بخش ۴) انجام شود و فقط ۲۵ خط آخر لاگ نمایش داده شود تا context پر نشود.
9. در ریپوی AI تغییرات روی `main` commit و push می‌شود. هر اصلاح فایل‌های `deploy/` باید push شود و روی سرور با `git pull` برسد.

## ۲. جدول پیشرفت

| شناسه | کار | وضعیت | یادداشت |
|---|---|---|---|
| D0 | پیش‌شرط‌ها، ابزار اتصال، اندازه‌ی DB و media، پیام یک‌جای کارهای دستی به کاربر | [x] | repo public؛ DB `33.58 MB` (PG 18.6 native)؛ media `41.61 MB` (`jobs`: 418/35.82MB، `uploads`: 19/5.76MB، `skills`: 20/0.03MB، `resume/images`: 0)؛ `ruff` OK؛ pytest: `490 passed, 1 failed` (`test_setup_ready...` فقط به‌خاطر وجود `FARABAKHSH_*` در `.env` محلی) |
| D1 | شناسایی سرور (فقط‌خواندنی) و baseline فرابخش | [x] | Ubuntu 24.04.5 LTS، 2 vCPU، RAM 3915MB (2730MB available)، disk 25G free؛ swapfile ۲GB ساخته شد؛ PG 16.15، Redis 7.0.15 (`noeviction`)، nginx 1.24.0، certbot 2.9.0؛ پورت 8001 آزاد؛ baseline در `/root/slidegen-deploy-backup/nginx-2026-12-20/`؛ `ai.farabakhshtahvieh.com` پشت CDN آروان (`185.143.233.235`, `185.143.234.235`)؛ hairpin به `farabakhshtahvieh.com` = HTTP 200 |
| D2 | پیدا و غیرفعال‌کردن nasb | [x] | پیدا شد (`/var/www/nasb`، MariaDB `nasb_db`، php8.3-fpm pool `nasb.conf`، vhost `nasb.farabakhshtahvieh.com`)؛ بکاپ در `/root/slidegen-deploy-backup/nasb/`؛ vhost به ۵۰۳ فارسی تغییر کرد (بدون حذف داده)؛ `php8.3-fpm` و `mariadb` متوقف و disable شدند (فرابخش به آن‌ها وابسته نیست)؛ cron برای nasb نداشت |
| D3 | ابزارها: uv، پایتون ۳.۱۳، پکیج‌های Chromium، (swap در صورت لزوم) | [x] | `uv 0.14.0` در `/usr/local/bin`؛ Python `3.13.18` در `/var/www/slidegen/.uv/python`؛ ۶۳ بسته‌ی Chromium با `NEEDRESTART_SUSPEND=1` نصب شدند (پس از `apt-get update`)؛ swapfile ۲GB فعال و در `/etc/fstab` |
| D4 | Postgres: role و DB جدید، انتقال دیتابیس، تطبیق تعداد ردیف‌ها | [x] | role و DB `slidegen` ساخته شدند؛ dump فشرده `8.09 MB` (خام `39.77 MB`، `Ultimax=0`، `C:/Users=0`)؛ sha256 تطبیق شد؛ restore با حذف خطوط PG18 (`SET transaction_timeout` و `\restrict`)؛ **۵۷ جدول تطبیق دقیق** |
| D5 | clone ریپو (deploy key در صورت private بودن) | [x] | ریپو public است؛ clone به `/var/www/slidegen/app` با مالک `www-data`؛ فایل‌های `deploy/backup*` حذف و unitها و `update.sh` اصلاح و push شدند (`36dc536`)؛ بدون CRLF |
| D6 | `uv sync` و نصب Chromium | [x] | `uv sync --frozen --no-dev` موفق؛ `cdn.playwright.dev` 403 می‌داد → Chromium 159.0.8154.6 (v1255) با `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright` در `/var/www/slidegen/browsers` نصب شد |
| D7 | ساخت `.env` سرور | [x] | `/var/www/slidegen/app/.env` با مالک `www-data` و mode `600` (UTF-8, LF)؛ کلیدها و توکن‌های تازه ساخته شدند و `FIELD_ENCRYPTION_KEY` حفظ شد |
| D8 | انتقال media | [x] | `media.tar.gz` (`39.24 MB`، `463` فایل با tar PAX پایتون) منتقل و sha256 تطبیق شد (`e542b06c...`)؛ استخراج در `/var/www/slidegen/app/media/` با مالک `www-data`؛ شمارش سرور: `jobs`: 424، `uploads`: 19، `skills`: 20، `resume/images`: 0 (جمع `463`) |
| D9 | migrate، seed، اصلاح پروفایل رونویسی، چک رمزگشایی، collectstatic، doctor | [x] | `migrate` و `seed_models` (`providers=6 models=10 profiles=17`) OK؛ `transcript` مرتب شد (`whisper-1` اول و کلید `whisper` status=`'ok'`)؛ رمزگشایی `total=8 bad=0`؛ کمپین‌های فعال leads: `0`؛ `collectstatic` OK؛ `doctor` خروج 0 (همه OK)؛ رندر Chromium واقعی با `www-data`: `4863 B` |
| D10 | سرویس‌های systemd با سقف منابع | [x] | `slidegen` (1 worker / 6 threads, `MemoryHigh=500M/MemoryMax=700M`)، `slidegen-celery` (`leads`, `-c 2 -B`, `320M/450M`)، `slidegen-celery-site` (`site`, `-c 1`, `450M/600M`) — مجموع `MemoryMax = 1750M` (۴۴٫۷٪ از 3915M)؛ هر سه `active` و `celery inspect ping` پاسخ `pong` داد (`leads@`, `site@`) |
| D11 | nginx و SSL | [x] | vhost `/etc/nginx/sites-available/slidegen` فعال؛ بعد از خاموش‌کردن ابر آروان (`ai.farabakhshtahvieh.com` ← `87.107.161.116`) گواهی Let's Encrypt صادر شد (`Expiry: 2027-03-20`، `redirect` فعال)؛ `certbot renew --dry-run --cert-name ai.farabakhshtahvieh.com` موفق (`Congratulations, all simulated renewals succeeded`) |
| D12 | `deploy/update.sh` و آزمایش آن | [x] | بدنه داخل `main()` و بدون backup؛ هر ۳ آزمون روی سرور PASS: رد با ایجنت فعال بدون `FORCE`، رد با تغییر محلی (untracked)، و اجرای موفق تمیز (`health 1/15: HTTP 200`) |
| D13 | تست دود و مقایسه‌ی با baseline فرابخش | [x] | از داخل و بیرون با HTTPS: `/health/` 200، `/admin/login/` 200، `/panel/` 302، `/static/panel/panel.css` 200، `/api/transcribe/` بدون توکن 401 / با توکن بی‌فایل 400، ریدایرکت HTTP→HTTPS (`301`)؛ رندر Chromium OK (`3400 B`)؛ **baseline فرابخش دقیقاً بی‌تغییر:** `MainPID`ها (`2465944`, `2466062`, `2466060`) و `ActiveEnterTimestamp`ها عیناً ثابت، FB login HTTP 200 (محلی و HTTPS)، Redis db0=9/db1=3/db2=7، گواهی‌های فرابخش و nasb بی‌تغییر؛ diff nginx فقط `nasb` و `slidegen`؛ PG connections `6/100`؛ RAM available `2158 MB` |
| D14 | پاکسازی، گزارش به کاربر، به‌روزرسانی `STATUS.md` و `deploy/SETUP.md` | [x] | `/tmp/srv_ai` روی سرور و `%TEMP%\srv_ai` روی لوکال حذف شدند؛ `/root/slidegen-deploy-backup/` باقی ماند؛ `deploy/SETUP.md`، `CLAUDE.md` (قاعده‌ی ۶۳)، `STATUS.md` و همین جدول به‌روز شدند |
| D15 | nginx فرابخش (`farabakhsh-content.conf`) و تست سرتاسری AI↔FB | [x] | snippet `/etc/nginx/snippets/farabakhsh-content.conf` (`^~ /pub/`, `^~ /_pubfile/` internal, `^~ /api/content/` با `client_max_body_size 320m`) + یک خط `include` در بلوک 443 `/etc/nginx/sites-available/farabakhsh`؛ بکاپ در `/root/slidegen-deploy-backup/nginx-farabakhsh-2026-12-20/`؛ `media/public` ساخته شد (`www-data`, `namei -l` OK)؛ `nginx -t && reload` OK؛ تست‌ها: 6a `ping` OK (`schema_version=1`)، 6b آپلود و دریافت `/pub/c4/c414cd0e...png` HTTP 200 با `immutable` و `nosniff`، 6c PUT ۳۰MB ← `400 hash_mismatch`، 6d هردو جفت توکن `EQUAL` و `/api/transcribe/` ← `400`، 6e `farabakhsh-celery-ai` active و صف `ai` آنلاین، 6f هنوز رزومه‌ای sync نشده (`404`، بعد از اولین sync دوباره بررسی شود)؛ `/_pubfile/` از بیرون `404`؛ ۴ سرویس فرابخش دقیقاً برابر baseline (`2613063`, `2613265`, `2613235`, `2613222`) |

### لاگ سشن‌ها

| تاریخ | شناسه‌های کارشده | مانده یا مسدود | commit |
|---|---|---|---|
| 2026-12-20 | D0..D10، D12..D14 انجام شدند؛ D11 nginx فعال و certbot آماده | SSL در D11 منتظر خاموش‌کردن ابر آروان برای `ai.farabakhshtahvieh.com` و اجرای certbot (و تنظیم ۲ توکن در `.env` فرابخش) | `36dc536` |
| 2026-12-20 | D11 (SSL + renew dry-run)، تست دود HTTPS بیرونی، به‌روزرسانی `CLAUDE.md` (قاعده‌ی ۶۳) | فاز ۴۰ کامل شد؛ فقط کارهای دستی کاربر (توکن‌های `.env` فرابخش و تغییر رمز root) | `57556c4` |
| 2026-12-20 | D15 (snippet nginx فرابخش + تست سرتاسری 6a..6f) | تمام؛ ارسال اولین محتوای منتشرشده از پنل AI و چک دوباره `/resume.pdf` (6f) | `—` |

## ۳. تصمیم‌ها (ثابت)

| موضوع | تصمیم |
|---|---|
| مسیرها | `/var/www/slidegen/{app,browsers,.cache,.uv,.ssh}`، همه مالک `www-data` |
| پایتون و ابزار | `uv` در `/usr/local/bin`؛ پایتون ۳.۱۳ از طریق uv در `UV_PYTHON_INSTALL_DIR=/var/www/slidegen/.uv/python`. پایتون سیستم و venv فرابخش دست نمی‌خورد. |
| پورت | gunicorn روی `127.0.0.1:8001` (اول آزاد بودنش را بررسی کن) |
| پروسه‌ها | gunicorn: `--workers 1 --threads 6`. celery leads: `-P threads -c 2 -B`. celery site: `-P threads -c 1`. |
| دیتابیس | DB و role جدید `slidegen`. اگر از قبل وجود داشت **متوقف شو** و پاک نکن؛ نام `slidegen_ai` را پیشنهاد بده. رمز: `secrets.token_urlsafe(24)`. |
| Redis | دیتابیس `2` (فرابخش ۰ و ۱ را دارد) |
| منابع | هر unit: `Nice=10`، `CPUWeight=50`، `OOMScoreAdjust=500`، `MemoryHigh/MemoryMax` متناسب با RAM (مجموع MemoryMax حداکثر ۴۵٪ RAM) |
| بک‌آپ | ندارد. `backup.sh` و unitهای backup را از ریپو حذف کن. |
| SSL | certbot با nginx، ایمیل `farabakhshmashhad@gmail.com`، `--redirect`. HSTS در `.env` صفر می‌ماند. |

## ۴. ابزار اتصال به سرور (نمونه، قبل از استفاده تستش کن)

`sshpass` روی ویندوز نیست؛ از پایتون و paramiko استفاده کن: `uv run --with paramiko python script.py`. اطلاعات سرور را در `%TEMP%\srv_ai\conn.json` (`{host, port, user, password}`) نگه دار.

```python
# %TEMP%\srv_ai\srv.py  (بیرون از ریپو؛ commit نشود)
import json, pathlib, shlex, time, hashlib
import paramiko

HERE = pathlib.Path(__file__).parent
C = json.loads((HERE / "conn.json").read_text(encoding="utf-8"))
SECRETS = [C["password"]]   # هر مقدار حساس تازه (رمز DB، توکن‌ها) را اینجا اضافه کن؛ از خروجی ماسک می‌شود
LOG = "/tmp/srv_ai"

def _mask(s):
    for x in SECRETS:
        if x:
            s = s.replace(x, "***")
    return s

def conn():
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(C["host"], C.get("port", 22), C["user"], C["password"], timeout=20, banner_timeout=30)
    c.get_transport().set_keepalive(20)
    return c

def run(cmd, sudo=False, timeout=120, check=True, tail=40, stdin_text=None):
    """(rc, خروجی ماسک‌شده‌ی آخرین tail خط). با sudo -S رمز از stdin می‌رود، نه از argv."""
    use_sudo = sudo and C["user"] != "root"
    full = ("sudo -S -p '' " if use_sudo else "") + "bash -lc " + shlex.quote(cmd)
    c = conn()
    try:
        i, o, e = c.exec_command(full, timeout=timeout)
        if use_sudo:
            i.write(C["password"] + "\n")
        if stdin_text:
            i.write(stdin_text)
        i.flush(); i.channel.shutdown_write()
        out = (o.read() + e.read()).decode("utf-8", "replace")
        rc = o.channel.recv_exit_status()
    finally:
        c.close()
    out = "\n".join(_mask(out).splitlines()[-tail:])
    if check and rc:
        raise RuntimeError(f"rc={rc}: {cmd[:80]}\n{out}")
    return rc, out

def run_bg(name, cmd, sudo=True):
    """فرمان بلند در پس‌زمینه؛ لاگ در سرور می‌ماند و فقط انتهایش خوانده می‌شود."""
    inner = f"mkdir -p {LOG}; ( {cmd} ) > {LOG}/{name}.log 2>&1; echo $? > {LOG}/{name}.rc"
    run(f"mkdir -p {LOG}; rm -f {LOG}/{name}.rc; nohup bash -c {shlex.quote(inner)} >/dev/null 2>&1 &", sudo=sudo)

def wait_bg(name, minutes=30, every=10):
    for _ in range(int(minutes * 60 / every)):
        _, rc = run(f"cat {LOG}/{name}.rc 2>/dev/null || true", check=False)
        if rc.strip():
            _, tail = run(f"tail -n 25 {LOG}/{name}.log", check=False)
            if rc.strip() != "0":
                raise RuntimeError(f"{name} failed:\n{tail}")
            return tail
        time.sleep(every)
    raise TimeoutError(name)

def put(local, remote):
    c = conn()
    try:
        s = c.open_sftp(); s.put(str(local), remote); s.close()
    finally:
        c.close()

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()
```

اگر کاربر ssh غیر root است، فایل را اول در `/tmp/srv_ai/` آپلود کن و با `sudo mv` جابه‌جا کن. رمزها هیچ‌وقت داخل argv فرمان نروند (در `ps` دیده می‌شود): با `PGPASSWORD` در env یا stdin بده.

## ۵. مراحل

### D0 — محلی
- پیش‌شرط‌های بخش ۰ را بررسی کن.
- `.env` محلی را بخوان (بدون چاپ مقادیر) و نوع Postgres محلی را مشخص کن (docker compose طبق `compose.yaml` یا native).
- اندازه‌ی DB (`pg_database_size`) و اندازه‌ی `media/jobs`، `media/uploads`، `media/skills`، `media/resume/images` را بگیر.
- **همین حالا یک پیام واحد به کاربر بده** و بقیه‌ی کار را منتظرش نمان:
  - اگر DNS ساخته نشده: رکورد A لازم است.
  - اگر ریپو private است: مرحله‌ی D5 را توضیح بده.
- سرور باید حداقل ۱.۵ برابر مجموع dump و media فضای آزاد داشته باشد (در D1 چک شود).

### D1 — شناسایی (فقط‌خواندنی) و baseline
یک خروجی خلاصه در `%TEMP%\srv_ai\baseline.txt` ذخیره کن:
- سیستم: `lsb_release -a`، `uname -m`، `nproc`، `free -m`، `swapon --show`، `df -h /var /tmp`، `ss -ltnp` (پورت ۸۰۰۱ آزاد باشد)، `ufw status`.
- نسخه‌ها: `python3 --version`، `git`، `nginx -v`، `psql --version`، `redis-server --version`، `certbot --version`، `uv --version` (ممکن است نباشد).
- Postgres: `sudo -u postgres psql -Atc "show server_version; show max_connections; select count(*) from pg_stat_activity; \l"` و `\du` (وجود role و DB با نام `slidegen`). همچنین `pg_hba.conf` اجازه‌ی اتصال password روی `127.0.0.1` را بدهد (فرابخش همین‌طور کار می‌کند).
- Redis: `redis-cli ping`، `redis-cli config get maxmemory-policy`، `redis-cli -n 0 dbsize`، `-n 1 dbsize`، `-n 2 dbsize`. اگر `NOAUTH` گرفتی رمز دارد؛ از همان الگوی فرابخش در `REDIS_URL` استفاده کن (بدون چاپ).
- فرابخش (baseline):
  `systemctl show -p MainPID,ActiveEnterTimestamp,ActiveState farabakhsh farabakhsh-celery farabakhsh-celerybeat`،
  `curl -s -o /dev/null -w "%{http_code}" -H "Host: farabakhshtahvieh.com" http://127.0.0.1:8000/accounts/login/`،
  `nginx -T` (ذخیره‌ی کامل در baseline)، `certbot certificates`.
- پشتیبان فایل‌های nginx را در `/root/slidegen-deploy-backup/nginx-<date>/` بگذار. **هرگز داخل `/etc/nginx` نگذار**، چون include می‌شود.
- جست‌وجوی nasb برای D2 (فقط خواندن).
- DNS: `ai.farabakhshtahvieh.com` را از بیرون resolve کن (مثلاً `nslookup ... 8.8.8.8`). آیا به IP همین سرور می‌رسد؟ اگر به IP دیگری (CDN) می‌رود، گزارش بده.
- دسترسی خروجی از سرور: `curl -sI https://github.com`، `https://pypi.org`، `https://astral.sh`، `https://cdn.playwright.dev`، `https://farabakhshtahvieh.com/accounts/login/` (hairpin).

اگر RAM آزاد (free + cache) کمتر از حدود ۱.۵GB و swap نیست، یک `swapfile` ۲GB بساز (`fallocate`، `chmod 600`، `mkswap`، `swapon`، ثبت در fstab) و گزارش کن.

### D2 — nasb
1. پیدا کن: `grep -rIl nasb /etc/nginx /etc/apache2 2>/dev/null`، `ls /var/www`، فرآیندهای php-fpm، apache، mysql و mariadb، crontabهای همه‌ی کاربران (`/var/spool/cron/crontabs`)، unitهای systemd و supervisor که نام nasb دارند.
2. پیدا نشد ← «پیدا نشد» ثبت کن و رد شو.
3. پیدا شد: **اول** نسخه‌ی فایل‌های پیکربندی را در `/root/slidegen-deploy-backup/nasb/` کپی کن. چیزی حذف نمی‌شود؛ `/var/www/nasb*` و دیتابیسش دست‌نخورده می‌ماند.
4. vhost را عوض کن: همه‌ی `listen`، `server_name` و `ssl_*` حفظ شود ولی محتوای آن فقط این باشد (اصل فایل در backup می‌ماند):
```nginx
location / { default_type text/plain; add_header Retry-After 86400 always; return 503 "این سرویس موقتاً غیرفعال است.\n"; }
```
5. php-fpm: اگر بعد از تغییر، `nginx -T | grep fastcgi_pass` هیچ مورد دیگری نشان نمی‌دهد و کار دیگری هم به آن وابسته نیست، `systemctl stop` و `disable` برای `php*-fpm`.
6. mysql/mariadb: فقط اگر مطمئنی تنها مصرف‌کننده‌اش nasb است (فهرست DBها، اتصال‌های فعال و تنظیمات سایت‌های دیگر را ببین) stop و disable کن. اگر مطمئن نیستی فقط مصرف RAM را گزارش بده.
7. cronهای مخصوص nasb را با علامت `#DISABLED-phase40#` کامنت کن.
8. `nginx -t && systemctl reload nginx` و تست: `curl -skI -H "Host: nasb.farabakhshtahvieh.com" https://127.0.0.1/` باید ۵۰۳ بدهد.
9. دستور برگرداندن را برای گزارش آماده کن.

### D3 — ابزارها
- بسته‌های پایه (اگر نیست): `git curl ca-certificates`، همچنین `nginx` و `certbot python3-certbot-nginx` (احتمالاً هست؛ نصب مجدد لازم نیست).
- `uv`: `curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh`. اگر دسترسی ندارد: `python3 -m venv /opt/uv-venv && /opt/uv-venv/bin/pip install uv` و symlink در `/usr/local/bin/uv`.
- پایتون ۳.۱۳: `UV_PYTHON_INSTALL_DIR=/var/www/slidegen/.uv/python uv python install 3.13`. اگر دانلود از GitHub ممکن نبود، بسته‌های deadsnakes (`python3.13 python3.13-venv`) را امتحان کن و در گزارش بنویس.
- وابستگی‌های Chromium: بعد از D6، `playwright install-deps --dry-run chromium` فهرست بسته‌ها را چاپ می‌کند. همان را با `apt-get install -y --no-upgrade ...` و env قانون ۳ نصب کن، نه خود `install-deps`.

### D4 — دیتابیس
**الف) ساخت role و DB** (رمز از stdin، نه argv؛ مقدار را به `SECRETS` اضافه کن):
```sql
CREATE ROLE slidegen LOGIN PASSWORD '<pw>';
CREATE DATABASE slidegen OWNER slidegen ENCODING 'UTF8';
```
اگر `pg_hba` لازم داشت فقط یک خط `host slidegen slidegen 127.0.0.1/32 scram-sha-256` اضافه کن و فقط `SELECT pg_reload_conf();`.
تست اتصال: `PGPASSWORD=... psql -h 127.0.0.1 -U slidegen -d slidegen -c "select 1"`.

**ب) dump لوکال.** هرگز در PowerShell با `>` خروجی نگیر؛ خروجی UTF-16 می‌شود و متن فارسی خراب می‌شود.
```python
import subprocess
subprocess.run(["docker","compose","exec","-T","db","sh","-c",
  "pg_dump -U slidegen -d slidegen --no-owner --no-privileges | gzip -c > /tmp/slidegen.sql.gz"], check=True)
subprocess.run(["docker","compose","cp","db:/tmp/slidegen.sql.gz", str(TMP/"slidegen.sql.gz")], check=True)
```
(اگر Postgres لوکال native است: `pg_dump ... -f file` و سپس gzip با پایتون.) کیفیت را بررسی کن: `gzip -t` و `zcat | grep -c "Ultimax\|C:\\\\Users"` (مسیر ویندوزی داخل داده‌ها؛ فقط تعداد را گزارش بده).

**پ) انتقال و restore.** sha256 قبل و بعد انتقال را مقایسه کن. restore با خود role جدید (تا مالک اشیا همان باشد). خطوط ناسازگار با psql یا سرور قدیمی‌تر را حذف کن:
```bash
gunzip -c /tmp/slidegen.sql.gz \
 | sed -e '/^SET transaction_timeout/d' -e '/^\\restrict /d' -e '/^\\unrestrict /d' \
 | PGPASSWORD="$PW" psql -h 127.0.0.1 -U slidegen -d slidegen -v ON_ERROR_STOP=1 -q
```
**ت) تطبیق.** این پرس‌وجو را روی لوکال و سرور اجرا کن و دو خروجی را diff کن (باید یکسان باشد):
```sql
select table_name,
 (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', table_schema, table_name), false, true, '')))[1]::text::int as n
from information_schema.tables where table_schema='public' and table_type='BASE TABLE' order by 1;
```
پس از تایید، dump را از سرور و از لوکال پاک کن.

### D5 — کد
```bash
install -d -o www-data -g www-data /var/www/slidegen /var/www/slidegen/{browsers,.cache,.uv,.ssh}
```
- اگر ریپو public است (`git ls-remote https://github.com/FarabakshTahvie/social-media` بدون احراز هویت جواب بدهد) با https clone کن.
- اگر private است:
  - روی سرور کلید بساز: `ssh-keygen -t ed25519 -N "" -f /var/www/slidegen/.ssh/deploy_key` (مالک `www-data`، mode 600).
  - اگر روی لوکال `gh` لاگین است: `gh repo deploy-key add deploy_key.pub -R FarabakshTahvie/social-media -t slidegen-server` (فقط‌خواندنی).
  - وگرنه کلید عمومی را به کاربر بده تا در GitHub ← Settings ← Deploy keys اضافه کند، و در همان پیام D0 منتظر تاییدش بمان.
  - **به `~www-data/.ssh` و پیکربندی git سراسری دست نزن** (فرابخش استفاده می‌کند). به‌جای آن داخل خود ریپو بنویس:
    `git config core.sshCommand "ssh -i /var/www/slidegen/.ssh/deploy_key -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"`
- clone را با `sudo -u www-data -H git clone <url> /var/www/slidegen/app` انجام بده (مسیر `/var/www/slidegen/app` باید در این لحظه خالی باشد).
- بررسی CRLF: `grep -lU $'\r' deploy/*` باید خالی باشد و `deploy/*.sh` اجرایی باشد (`git ls-files -s`).

### D6 — وابستگی‌ها و Chromium
```bash
cd /var/www/slidegen/app
sudo -u www-data -H env HOME=/var/www/slidegen UV_CACHE_DIR=/var/www/slidegen/.cache/uv \
  UV_PYTHON_INSTALL_DIR=/var/www/slidegen/.uv/python uv sync --frozen --no-dev
sudo -u www-data -H env HOME=/var/www/slidegen PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers \
  .venv/bin/playwright install chromium
```
هر دو با `run_bg` و `wait_bg`. اگر دانلودی مسدود بود:
- PyPI: از mirror استفاده کن (`UV_DEFAULT_INDEX=...`) و بنویس کدام.
- Chromium: `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright`.
- هر mirror استفاده‌شده در `deploy/SETUP.md` ثبت شود.

### D7 — `.env` سرور
از `.env` لوکال شروع کن، کلیدهای زیر را عوض کن و بقیه (مثل `LEADS_USER_AGENT`، `FIELD_ENCRYPTION_KEY`) را نگه دار. `CELERY_EAGER` اگر هست حذف شود.
```python
pw = secrets.token_urlsafe(24)       # همان رمز D4؛ در SECRETS اضافه شود
db = f"postgres://slidegen:{pw}@127.0.0.1:5432/slidegen"
over = {
 "DJANGO_DEBUG": "0", "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
 "DJANGO_ALLOWED_HOSTS": "ai.farabakhshtahvieh.com",
 "CSRF_TRUSTED_ORIGINS": "https://ai.farabakhshtahvieh.com",
 "DATABASE_URL": db, "LANGGRAPH_CHECKPOINT_URL": db, "LANGGRAPH_CHECKPOINTER": "postgres",
 "REDIS_URL": "redis://127.0.0.1:6379/2",
 "PUBLIC_BASE_URL": "https://ai.farabakhshtahvieh.com",
 "TRANSCRIBE_API_TOKEN": secrets.token_urlsafe(32),
 "FARABAKHSH_BASE_URL": "https://farabakhshtahvieh.com",
 "FARABAKHSH_SYNC_TOKEN": secrets.token_urlsafe(32),
 "PLAYWRIGHT_BROWSERS_PATH": "/var/www/slidegen/browsers", "SECURE_HSTS_SECONDS": "0",
}
```
- `FIELD_ENCRYPTION_KEY` باید غیرخالی و یک کلید Fernet معتبر باشد.
- فایل را به `/var/www/slidegen/app/.env` بنویس: مالک `www-data`، mode `600`، UTF-8 و LF.
- **دو توکن** `TRANSCRIBE_API_TOKEN` و `FARABAKHSH_SYNC_TOKEN` را برای گزارش نهایی نگه دار. کاربر باید آن‌ها را در `.env` فرابخش بگذارد.
- از سرور، hairpin را تست کن: `curl https://farabakhshtahvieh.com/accounts/login/` باید ۲۰۰ بدهد. اگر timeout بود، در گزارش بنویس و `FARABAKHSH_BASE_URL=http://127.0.0.1:8000` را پیشنهاد کن (در `ALLOWED_HOSTS` فرابخش هست).

### D8 — media
با پایتون tar بساز (نه با ابزار ویندوز):
```python
with tarfile.open(out, "w:gz", format=tarfile.PAX_FORMAT) as t:
    for rel in ("jobs", "uploads", "skills", "resume/images"):
        p = MEDIA / rel
        if p.exists():
            t.add(p, arcname=f"media/{rel}")
```
- اگر جمع بیش از ۳GB یا بیشتر از فضای آزاد سرور است، قبل از انتقال گزارش بده.
- انتقال با sha256، سپس `tar -xzf ... -C /var/www/slidegen/app --no-same-owner` و `chown -R www-data:www-data media`.
- تعداد فایل‌های دو طرف را مقایسه کن. بعد از موفقیت، آرشیو پاک شود.

### D9 — راه‌اندازی داده
همه با `sudo -u www-data -H` از `.venv/bin/python manage.py`:
1. `migrate --noinput`، سپس `seed_models` (idempotent، بدون `--force` و کلیدها را دست نمی‌زند).
2. **اصلاح پروفایل رونویسی** (فاز ۳۹/AI-1: webm فقط با Whisper رونویسی می‌شود؛ `seed` پروفایل موجود را عوض نمی‌کند):
```python
from django.db import transaction
from django.db.models import F
from apps.llm.models import Profile, ProfileStep, LLMModel
p = Profile.objects.get(slug="transcript"); w = LLMModel.objects.get(slug="whisper-1")
rest = [s for s in p.steps.order_by("order") if s.model_id != w.id]
first = p.steps.filter(model=w).first() or ProfileStep(profile=p, model=w, order=999)
with transaction.atomic():
    ProfileStep.objects.filter(profile=p).update(order=F("order") + 1000)
    if first.pk is None:
        first.save()
    for i, s in enumerate([first, *rest], start=1):
        ProfileStep.objects.filter(pk=s.pk).update(order=i)
```
   اگر برای provider `whisper` هیچ `ApiKey` فعالی نبود، در گزارش «کلید Whisper لازم است» بنویس.
3. **چک رمزگشایی** (تعداد را گزارش بده، مقدار را هرگز):
```python
bad = total = 0
for model, field, flt in ((ApiKey, "secret", {}), (ServiceKey, "secret", {}), (SocialAccount, "token", {"token__gt": ""})):
    for pk in model.objects.filter(**flt).values_list("pk", flat=True):
        total += 1
        try: getattr(model.objects.get(pk=pk), field)
        except Exception: bad += 1
print(total, bad)       # bad باید 0 باشد
```
4. تعداد کمپین‌های leads با `enabled=True` و `next_run_at` گذشته را بشمار و **گزارش بده** (تغییرشان نده). با راه‌افتادن worker روی سرور، آن‌ها خودکار اجرا می‌شوند و هزینه‌ی Tavily و Firecrawl و مدل دارند.
5. `collectstatic --noinput`.
6. `doctor` باید با کد خروج صفر تمام شود (WARNها در گزارش).
7. تست واقعی رندر با همین کاربر: یک HTML ساده را با `apps.workflows.render.render_html(..., mode="offline", allowed_hosts=())` به PNG تبدیل کن. اگر شکست خورد، علت (معمولاً `HOME` یا بسته‌ی ناقص) را رفع کن.

### D10 — systemd
فایل‌ها در `deploy/` ریپو commit می‌شوند، چون `update.sh` آن‌ها را نصب می‌کند. اگر فاز ۳۹ آن‌ها را ساخته، فقط اصلاحشان کن.

`deploy/slidegen.service`:
```ini
[Unit]
Description=Slidegen web (content creator)
After=network.target postgresql.service redis-server.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/slidegen/app
Environment=HOME=/var/www/slidegen PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers PYTHONUTF8=1
# --workers 1 اجباری است: threadهای اجرای ایجنت‌ها در حافظه‌ی همین پروسه‌اند.
# هرگز --max-requests نگذار (پروسه ری‌استارت می‌شود و اجراها کشته می‌شوند).
ExecStart=/var/www/slidegen/app/.venv/bin/gunicorn config.wsgi:application --workers 1 --threads 6 --timeout 330 --graceful-timeout 30 --bind 127.0.0.1:8001
Restart=always
RestartSec=3
TimeoutStopSec=40
Nice=10
CPUWeight=50
OOMScoreAdjust=500
MemoryHigh=900M
MemoryMax=1300M
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```
`deploy/slidegen-celery.service` (leads با beat): همان بخش‌های بالا با
`ExecStart=.../celery -A config worker -Q leads -n leads@%h -P threads -c 2 -B -l INFO --schedule=/var/lib/slidegen-celery/celerybeat-schedule`، `StateDirectory=slidegen-celery`، `MemoryMax=700M`.
`deploy/slidegen-celery-site.service`: `-Q site -n site@%h -P threads -c 1 -l INFO` بدون `-B`، `MemoryMax=1000M` (رندر Chromium برای رزومه).

- عددهای حافظه را از RAM واقعی D1 بازمحاسبه کن (مجموع MemoryMax ≤ ۴۵٪ RAM) و در گزارش بنویس.
- `systemctl enable --now` برای هر سه. چک: `systemctl is-active`، `journalctl -u slidegen -n 30` و `celery -A config inspect ping -d leads@<host>,site@<host>`.
- هیچ سرویس دیگری restart نشود.

### D11 — nginx و SSL
فایل جدید `/etc/nginx/sites-available/slidegen` و symlink به `sites-enabled` (فایل فرابخش را دست نزن). `listen [::]:80` فقط اگر vhost فرابخش هم IPv6 دارد:
```nginx
limit_req_zone $binary_remote_addr zone=ai_login:10m rate=10r/m;
server {
    listen 80;
    server_name ai.farabakhshtahvieh.com;
    client_max_body_size 320m;
    location /static/ { alias /var/www/slidegen/app/staticfiles/; expires 30d; add_header Cache-Control "public, no-transform"; }
    location = /admin/login/ {
        limit_req zone=ai_login burst=5 nodelay;
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host; proxy_set_header X-Forwarded-Proto $scheme; proxy_set_header X-Forwarded-For $remote_addr;
    }
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host; proxy_set_header X-Forwarded-Proto $scheme; proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 330s; proxy_send_timeout 330s;
    }
}
```
`nginx -t && systemctl reload nginx`. سپس، فقط اگر DNS به IP همین سرور می‌رسد:
```bash
certbot --nginx -d ai.farabakhshtahvieh.com --non-interactive --agree-tos --no-eff-email \
  -m farabakhshmashhad@gmail.com --redirect
certbot renew --dry-run --cert-name ai.farabakhshtahvieh.com
```
- certbot را با `--cert-name` محدود کن و گواهی فرابخش را در `certbot certificates` (قبل و بعد) مقایسه کن.
- اگر DNS هنوز آماده نیست (یا به CDN می‌رود)، همه‌ی بقیه را کامل کن، با `curl --resolve` روی IP تست کن و در گزارش دستور certbot را برای اجرای بعدی بگذار. حدود ۱۰ دقیقه در فواصل ۳۰ ثانیه DNS را دوباره چک کن.

### D12 — `deploy/update.sh`
مثل فرابخش: `sudo /var/www/slidegen/app/deploy/update.sh` (و `FORCE=1` برای وقتی که ایجنتی در حال کار است). CI/CD لازم نیست. **بدنه داخل `main()` باشد** تا bash کل اسکریپت را قبل از اجرا parse کند؛ چون `git reset --hard` خود اسکریپت را وسط اجرا عوض می‌کند. ملاک پذیرش: روی سرور واقعاً اجرا و نتیجه گزارش شود.
```bash
#!/usr/bin/env bash
set -euo pipefail
BASE=/var/www/slidegen; APP=$BASE/app; PY=$APP/.venv/bin/python; UV=/usr/local/bin/uv
www() { sudo -u www-data -H env HOME="$BASE" UV_CACHE_DIR="$BASE/.cache/uv" UV_PYTHON_INSTALL_DIR="$BASE/.uv/python" \
        PLAYWRIGHT_BROWSERS_PATH="$BASE/browsers" PYTHONUTF8=1 "$@"; }
main() {
  cd "$APP"
  echo "=== Slidegen update ==="
  if [ -n "$(www git status --porcelain)" ]; then echo "ERROR: uncommitted changes on server"; www git status --short; exit 1; fi
  if [ "${FORCE:-0}" != "1" ]; then
    busy=$(www "$PY" manage.py active_work | tail -n1)
    if [ "${busy:-0}" != "0" ]; then echo "ERROR: $busy agent run(s) active. Wait or run: FORCE=1 $0"; exit 1; fi
  fi
  PREV=$(www git rev-parse HEAD); echo "PREV: $PREV"
  www git fetch origin main
  www git reset --hard origin/main
  NEW=$(www git rev-parse HEAD); echo "NEW:  $NEW"
  www "$UV" sync --frozen --no-dev -q
  www "$APP/.venv/bin/playwright" install chromium
  www "$PY" manage.py collectstatic --noinput -v0
  www "$PY" manage.py migrate --noinput
  www "$PY" manage.py seed_models
  install -m 644 deploy/slidegen.service deploy/slidegen-celery.service deploy/slidegen-celery-site.service /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable slidegen slidegen-celery slidegen-celery-site >/dev/null 2>&1
  systemctl restart slidegen slidegen-celery slidegen-celery-site
  ok=0
  for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: ai.farabakhshtahvieh.com' http://127.0.0.1:8001/health/ || echo 000)
    echo "health $i/15: HTTP $code"; [ "$code" = 200 ] && ok=1 && break; sleep 2
  done
  if [ "$ok" != 1 ]; then
    echo "ERROR: health check failed. rollback: cd $APP && sudo -u www-data git reset --hard $PREV && systemctl restart slidegen slidegen-celery slidegen-celery-site"
    exit 1
  fi
  echo "=== Done: $PREV -> $NEW ==="
}
main "$@"
exit
```
آزمایش: یک تغییر بی‌اثر commit و push کن، اسکریپت را اجرا کن و سه حالت را بررسی کن: موفق، رد شدن با ایجنت فعال (بدون `FORCE`)، و رد شدن با تغییر محلی روی سرور.

### D13 — تست دود
- از سرور و از بیرون: `https://ai.farabakhshtahvieh.com/health/` ← ۲۰۰ (گواهی معتبر).
- `/admin/login/` ← ۲۰۰ و `/panel/` ← ۳۰۲ به ورود. `/static/panel/panel.css` ← ۲۰۰ از nginx.
- `/api/transcribe/` بدون توکن ← ۴۰۱؛ با توکن و بدون فایل ← ۴۰۰.
- هر سه سرویس `active` و `celery inspect ping` پاسخ بدهد.
- رندر Chromium (D9) تکرار شود، این بار با فرایند سرویس (مثلاً ساخت پیش‌نمایش رزومه از پنل در صورت امکان).
- **مقایسه با baseline فرابخش:** `MainPID` و `ActiveEnterTimestamp` سه سرویس فرابخش **دقیقاً** برابر بماند. کد HTTP صفحه‌ی ورود فرابخش ۲۰۰ باشد. `dbsize` دیتابیس‌های ۰ و ۱ ردیس منطقی باشد. `certbot certificates` برای دامنه‌ی فرابخش بدون تغییر باشد. `nginx -T` فقط vhostهای AI و nasb را تفاوت داشته باشد.
- مصرف منابع بعد از راه‌افتادن: `free -m` و `systemctl status` هر سه سرویس (CGroup Memory).
- حداکثر اتصال Postgres: `select count(*) from pg_stat_activity` در مقایسه با `max_connections`.

### D14 — پاکسازی و گزارش
- حذف: `%TEMP%\srv_ai\` (شامل `conn.json`، helper و dump) روی لوکال و `/tmp/srv_ai`، `/tmp/slidegen.sql.gz` روی سرور. `/root/slidegen-deploy-backup/` بماند.
- `deploy/SETUP.md` را با آنچه عملاً انجام شد به‌روز کن (mirrorها، پیش‌نیازها) و `deploy/backup.sh` و unitهای backup را حذف کن.
- `STATUS.md`، `CLAUDE.md` (قاعده‌ی ۶۳: تعداد threadها و اینکه leads با `-c 2` است) و جدول همین سند را به‌روز و commit و push کن.
- گزارش نهایی به کاربر طبق بخش ۶.

## ۶. قالب گزارش نهایی (فارسی، کوتاه، بدون رمز)

1. **خلاصه:** انجام شد یا نه، و آدرس‌ها (`https://ai.farabakhshtahvieh.com/panel/`).
2. **سرور:** سیستم‌عامل، RAM و دیسک، و نسخه‌ها (پایتون ۳.۱۳.x از uv، Postgres، Redis، nginx، Chromium).
3. **چه چیزی ساخته شد:** مسیرها، سه سرویس و تنظیم منابعشان، vhost، گواهی (تاریخ انقضا)، DB و role و Redis db 2.
4. **انتقال داده:** حجم dump، نتیجه‌ی تطبیق ردیف‌ها، تعداد فایل‌های media، نتیجه‌ی چک رمزگشایی، و تعداد مسیرهای ویندوزی داخل داده‌ها.
5. **nasb:** پیدا شد یا نه، چه چیزی خاموش شد (nginx، php-fpm، mysql، cron) و دستورهای برگرداندن.
6. **اثبات سالم‌بودن فرابخش:** مقایسه‌ی baseline و بعد.
7. **رمزها:** فقط محل ذخیره (`.env` با mode 600). دو توکن زیر را عیناً بده تا کاربر در `.env` فرابخش بگذارد:
```
CONTENT_SYNC_TOKEN=<همان FARABAKHSH_SYNC_TOKEN>
AI_API_BASE_URL=https://ai.farabakhshtahvieh.com
AI_TRANSCRIBE_TOKEN=<همان TRANSCRIBE_API_TOKEN>
USE_X_ACCEL=True
```
8. **کارهای دستی مانده برای کاربر:** تغییر رمز سرور، افزودن کلید Whisper اگر نبود، فعال‌سازی deploy key یا DNS اگر معلق ماند، کمپین‌های leads فعال که ذکر شدند، و فرمان certbot اگر اجرا نشد.
9. **دستورها:** آپدیت (`sudo /var/www/slidegen/app/deploy/update.sh`)، دیدن لاگ (`journalctl -u slidegen -f`)، وضعیت سرویس‌ها و restart.
10. **هشدارها:** سیاست eviction ردیس، RAM کم، نصب swap، mirrorهای استفاده‌شده، و `max_connections`.

## ۷. حذف کامل AI از سرور (بدون اثر روی فرابخش)

برای گزارش آماده کن: `systemctl disable --now` سه سرویس و حذف unitها و `daemon-reload`؛ حذف vhost و symlink و `reload`؛ `certbot delete --cert-name ai.farabakhshtahvieh.com`؛ `DROP DATABASE slidegen; DROP ROLE slidegen;`؛ `redis-cli -n 2 flushdb`؛ `rm -rf /var/www/slidegen`. برگرداندن nasb: بازگرداندن فایل‌ها از `/root/slidegen-deploy-backup/nasb/`، start کردن سرویس‌های متوقف‌شده و برداشتن علامت `#DISABLED-phase40#` از cron.

## ۸. دام‌ها

- خروجی `>` در PowerShell ۵ یونیکد را UTF-16 می‌کند؛ dump فقط با پایتون یا داخل کانتینر.
- `needrestart` بعد از apt ممکن است سرویس‌های فرابخش را restart کند؛ env قانون ۳ اجباری است.
- `sudo -u www-data` بدون `-H` و `HOME` درست، cache و Chromium خطا می‌دهند.
- `update.sh` بدون `main()` هنگام `git reset --hard` ممکن است وسط اجرا خراب شود.
- `--max-requests` برای gunicorn ممنوع است.
- اگر dump با PG17 ساخته و روی سرور قدیمی‌تر restore می‌شود، دو خط `SET transaction_timeout` و `\restrict` را حذف کن.
- `FIELD_ENCRYPTION_KEY` را عوض نکن و گم نکن.
- اگر DNS پشت CDN یا پروکسی است، certbot ممکن است شکست بخورد؛ گزارش بده، حدس نزن.
- Redis مشترک است؛ سیاست eviction را دست نزن، فقط گزارش بده.
- تغییر `PUBLIC_SCALE`، `PUBLIC_Q`، `PAGE_SCALE` یا `THUMB_W` یعنی پاک‌کردن کش رزومه (فاز ۳۹).

## ۹. معیار پذیرش

- همه‌ی ردیف‌های جدول `[x]`.
- گزارش بخش ۶ کامل و بدون هیچ مقدار حساس به‌جز دو توکن.
- سه سرویس فعال، SSL معتبر، `doctor` موفق و `update.sh` یک‌بار واقعاً اجرا شده.
- baseline فرابخش بی‌تغییر ثابت شده.
- هیچ فایل حساس در ریپو یا باقی‌مانده روی لوکال و سرور نیست.