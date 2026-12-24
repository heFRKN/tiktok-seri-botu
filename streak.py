"""TikTok serilerini korumak için her gün otomatik mesaj atar.

python streak.py login   giriş yap, session.json oluştur
python streak.py cerez   ekransız sunucuda çerezle giriş yap
python streak.py sec     mesaj atılacak kişileri DM listesinden seç
python streak.py list    kimlere mesaj atılacağını göster (mesaj atmaz)
python streak.py once    şimdi bir kez çalış
python streak.py         her gün ayarlanan saatte çalış
"""
import json
import random
import sys
import time
import tomllib
from contextlib import contextmanager
from getpass import getpass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import Error as BrowserError, sync_playwright

HERE = Path(__file__).parent
SESSION = HERE / "data" / "session.json"
PEOPLE = HERE / "data" / "kisiler.txt"  # satır başına bir kullanıcı adı
URL = "https://www.tiktok.com/messages"
ROW = '[data-e2e="dm-new-conversation-item"]'
MAX_PAGES = 300  # sohbet başına; sayfa ~20 mesaj
RETRY_MINUTES = 15
MAX_TRIES = 5
ACCOUNT_INFO = "https://www.tiktok.com/passport/web/account/info/?aid=1459"
# "" = bölge çerezi olmadan; sonra bilinen TikTok veri merkezleri
REGIONS = ("", "alisg", "useast2a", "useast5", "useast8", "eu-ttp2", "no1a", "maliva")


class LoginNeeded(Exception):
    pass


def looks_like_sessionid(value):
    return len(value) == 32 and all(c in "0123456789abcdef" for c in value)


def log(text):
    print(f"[{datetime.now():%d.%m %H:%M:%S}] {text}", flush=True)


def clean_names(names):
    return {n.strip().lstrip("@").lower() for n in names if n.strip().lstrip("@")}


def parse_choice(text, count):
    """'1,3 5' -> [0, 2, 4]; geçersizse None"""
    parts = text.replace(",", " ").split()
    if not parts or not all(p.isdecimal() and 1 <= int(p) <= count for p in parts):
        return None
    return sorted({int(p) - 1 for p in parts})


def load_config():
    cfg = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8-sig"))
    cfg["tz"] = ZoneInfo(cfg["timezone"])
    cfg["at"] = datetime.strptime(cfg["time"], "%H:%M").time()
    cfg["exclude"] = clean_names(cfg["exclude"])
    cfg["people"] = clean_names(PEOPLE.read_text(encoding="utf-8-sig").splitlines()) if PEOPLE.exists() else set()
    if not cfg["messages"]:
        raise ValueError("config.toml: messages boş olamaz")
    return cfg


def count_streak(messages, today: date, tz):
    """(seri, bitti_mi) döndürür; bitti_mi False ise daha eski mesaj lazım.

    Web'de seri sayısı yazmaz. Üst üste karşılıklı yazılan günler sayılır. Seri
    geri yüklendiyse TikTok'un sohbete düştüğü sayı üstüne eklenir; geri yükleme
    gününün kendisi sayılmaz.
    """
    mine, theirs, restored = set(), set(), {}
    last_num = 0
    for m in sorted(messages, key=lambda m: m["time"]):
        day = datetime.fromtimestamp(m["time"] / 1000, tz).date()
        if "_end" in m["scene"]:
            last_num = m["num"]
        elif "_recover" in m["scene"]:
            # Sayı bazen sadece hemen önceki "seri bitti" mesajında yazar.
            restored[day] = m["num"] or last_num or m["level"]
        elif not m["notice"]:
            (mine if m["mine"] else theirs).add(day)
    if not messages:
        return 0, False
    oldest = datetime.fromtimestamp(min(m["time"] for m in messages) / 1000, tz).date()

    count, day = 0, today
    while day > oldest:  # en eski gün yarım yüklenmiş olabilir
        if day in restored:
            return count + restored[day], True
        if day in mine and day in theirs:
            count += 1
        elif day != today:
            return count, True
        day -= timedelta(days=1)
    return count, False


def open_browser(p, headless):
    """Önce kurulu Chrome/Edge, yoksa Playwright'ın Chromium'u."""
    for channel in ("chrome", "msedge", None):
        try:
            return p.chromium.launch(channel=channel, headless=headless)
        except BrowserError:
            if channel is None:
                raise


def login():
    with sync_playwright() as p:
        context = open_browser(p, headless=False).new_context()
        page = context.new_page()
        page.goto("https://www.tiktok.com/login/qrcode")
        log("Açılan pencerede TikTok'a giriş yap (telefondan QR okut). 10 dakikan var.")
        log("Çerez bildirimi QR'ı kapatırsa önce onu yanıtla. Pencere giriş bitince kendisi kapanır.")
        for _ in range(300):
            if any(c["name"] == "sessionid" and c["value"] for c in context.cookies()):
                SESSION.parent.mkdir(exist_ok=True)
                context.storage_state(path=SESSION)  # pencere hemen kapatılırsa kaybolmasın
                try:
                    page.wait_for_timeout(5000)  # kalan çerezler de gelsin
                    context.storage_state(path=SESSION)
                except BrowserError:
                    pass
                log("Giriş tamam, oturum kaydedildi.")
                return
            page.wait_for_timeout(2000)
    raise LoginNeeded("Giriş yapılmadı.")


def session_cookies(value, idc=""):
    cookies = [
        dict(name=name, value=value, domain=".tiktok.com", path="/",
             expires=-1, httpOnly=True, secure=True, sameSite="None")
        for name in ("sessionid", "sessionid_ss", "sid_tt")
    ]
    if idc:
        cookies.append(dict(name="tt-target-idc", value=idc, domain=".tiktok.com", path="/",
                            expires=time.time() + 365 * 86400, httpOnly=False, secure=True, sameSite="None"))
    return cookies


def find_region(value):
    """Oturumun açıldığı TikTok bölgesini bulur; hiçbirinde açılmazsa None.

    Hesaplar farklı veri merkezlerinde tutulur. Sunucu başka ülkedeyse (ör. Türkiye
    hesabı, Almanya sunucusu) tt-target-idc çerezi olmadan oturum geçersiz sayılır.
    """
    with sync_playwright() as p:
        for idc in REGIONS:
            ctx = p.request.new_context(storage_state={"cookies": session_cookies(value, idc), "origins": []})
            try:
                data = ctx.get(ACCOUNT_INFO, timeout=30_000).json().get("data") or {}
            except (BrowserError, ValueError):
                data = {}
            finally:
                ctx.dispose()
            if data.get("user_id"):
                return idc
    return None


def login_with_cookie():
    print("Tarayıcında tiktok.com'a gir, F12 > Application > Cookies > sessionid değerini kopyala.")
    value = getpass("sessionid (yazarken görünmez): ").strip()
    if not value or any(c.isspace() or c in ";=" for c in value):
        raise LoginNeeded("Geçersiz değer, sadece sessionid'nin değerini yapıştır.")
    if not looks_like_sessionid(value):
        log(f"Uyarı: sessionid genelde 32 karakterdir (0-9, a-f), bu {len(value)} karakter. "
            "Name sütununda tam 'sessionid' yazan satırı kopyaladığından emin ol.")
    log("Oturum kontrol ediliyor...")
    idc = find_region(value)
    if idc is None:
        raise LoginNeeded("TikTok bu sessionid'yi kabul etmedi. Doğru satırı kopyaladığından ve "
                          "tarayıcıda TikTok'tan çıkış yapmadığından emin ol.")
    SESSION.parent.mkdir(exist_ok=True)
    SESSION.write_text(json.dumps({"cookies": session_cookies(value, idc), "origins": []}), encoding="utf-8")
    log("Giriş tamam" + (f" (hesap bölgesi: {idc})" if idc else "") + ". Şimdi 'python streak.py sec' ile kişileri seç.")


def open_messages(context):
    page = context.new_page()
    page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
    for _ in range(60):
        try:
            page.wait_for_selector(ROW, timeout=1000)
            break
        except BrowserError:
            pass  # henüz yok ya da sayfa yönleniyor
        if "/login" in page.url:
            raise LoginNeeded("Oturum geçersiz ya da düşmüş, tekrar giriş yap (login veya cerez).")
    else:
        page.screenshot(path=SESSION.parent / "hata.png")
        raise RuntimeError("Sohbet listesi açılmadı (captcha olabilir). data/hata.png dosyasına bak.")
    page.wait_for_timeout(5000)  # son mesajlar senkron olsun
    page.evaluate((HERE / "page.js").read_text(encoding="utf-8"))
    return page


def recent_chats(page, since: date, tz, wanted=frozenset()):
    """since gününe kadar olan ve wanted içindeki herkesi bulana kadar listeyi kaydırır."""
    def day(chat):
        return datetime.fromtimestamp(chat["last"] / 1000, tz).date()

    chats = page.evaluate("__streak.chats()")
    if not chats:
        raise RuntimeError("Sohbetler okunamadı; TikTok sayfası değişmiş olabilir.")
    while day(chats[-1]) >= since or wanted - {c["username"].lower() for c in chats}:
        page.evaluate("__streak.scroll()")
        page.wait_for_timeout(2000)
        more = page.evaluate("__streak.chats()")
        if len(more) == len(chats):
            break
        chats = more
    return [c for c in chats if c["ok"]], day


def check_chat(page, chat, today, cfg):
    """(seri, bugün_ben_yazdım_mı); kişi elle seçildiyse seri sayılmaz, 0 döner."""
    def day(m):
        return datetime.fromtimestamp(m["time"] / 1000, cfg["tz"]).date()

    for _ in range(MAX_PAGES):
        data = page.evaluate("id => __streak.messages(id)", chat["id"])
        if cfg["people"]:
            streak, done = 0, any(day(m) < today for m in data["list"])
        else:
            streak, done = count_streak(data["list"], today, cfg["tz"])
            done = done or streak >= cfg["min_streak"]
        if done or not data["more"]:
            break
        if not page.evaluate("id => __streak.more(id)", chat["id"]):
            raise RuntimeError("eski mesajlar yüklenemedi")
        page.wait_for_timeout(300)
    return streak, any(m["mine"] and not m["notice"] and day(m) == today for m in data["list"])


@contextmanager
def messages_page(cfg):
    if not SESSION.exists():
        raise LoginNeeded("Önce giriş yap: 'python streak.py login' (ekransız sunucuda 'cerez').")
    with sync_playwright() as p:
        browser = open_browser(p, cfg["headless"])
        context = browser.new_context(storage_state=SESSION)
        yield open_messages(context)
        context.storage_state(path=SESSION)  # yenilenen çerezleri sakla
        browser.close()


def choose(cfg):
    log("Sohbetler yükleniyor...")
    with messages_page(cfg) as page:
        since = datetime.now(cfg["tz"]).date() - timedelta(days=30)
        chats, _ = recent_chats(page, since, cfg["tz"], cfg["people"])
    chats = [c for c in chats if c["username"]]
    for i, c in enumerate(chats, 1):
        mark = "x" if c["username"].lower() in cfg["people"] else " "
        print(f"[{mark}] {i:3}  {c['name']} (@{c['username']})")
    while (picked := parse_choice(input("Numaraları yaz (örnek: 1 3 5): "), len(chats))) is None:
        print("Anlamadım, sadece listedeki numaraları yaz.")
    PEOPLE.write_text("".join(chats[i]["username"] + "\n" for i in picked), encoding="utf-8")
    log("Seçildi: " + ", ".join("@" + chats[i]["username"] for i in picked))


def run(cfg, dry=False):
    """Bir tur çalışır. Hatasız biterse True döner."""
    ok = True
    with messages_page(cfg) as page:
        today = datetime.now(cfg["tz"]).date()
        yesterday = today - timedelta(days=1)
        people = cfg["people"]
        chats, day = recent_chats(page, yesterday, cfg["tz"], people)
        if people:
            chats = [c for c in chats if c["username"].lower() in people]
            for name in sorted(people - {c["username"].lower() for c in chats}):
                ok = False
                log(f"  !! @{name}: DM listesinde bulunamadı")
        else:
            # Dün konuşulmamışsa seri yoktur.
            chats = [c for c in chats if day(c) >= yesterday and c["username"].lower() not in cfg["exclude"]]
        log(f"{len(chats)} sohbet kontrol ediliyor...")

        for chat in chats:
            label = f"{chat['name']} (@{chat['username']})"
            try:
                streak, sent = check_chat(page, chat, today, cfg)
                if not people:
                    label += f" {streak}+ gün"
                    if streak < cfg["min_streak"]:
                        if dry:
                            log(f"  -  {label}: atlanıyor")
                        continue
                if sent:
                    log(f"  ok {label}: bugün zaten yazmışsın")
                    continue
                if dry:
                    log(f"  >> {label}: mesaj atılacak")
                    continue
                error = page.evaluate(
                    "([id, text]) => __streak.send(id, text)",
                    [chat["id"], random.choice(cfg["messages"])],
                )
                if error:
                    raise RuntimeError(error)
                log(f"  ok {label}: mesaj atıldı")
                page.wait_for_timeout(random.uniform(*cfg["delay"]) * 1000)
            except (BrowserError, RuntimeError) as e:
                ok = False
                log(f"  !! {label}: {str(e).splitlines()[0]}")
    return ok


def run_with_retry(cfg):
    # Tekrar güvenli: bugün yazılmış kişiler sunucudaki mesajlardan anlaşılıp atlanır.
    for attempt in range(1, MAX_TRIES + 1):
        try:
            if run(cfg):
                log("Bugünlük tamam.")
                return
        except LoginNeeded:
            raise
        except Exception as e:
            log(f"Hata: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        if attempt < MAX_TRIES:
            log(f"{RETRY_MINUTES} dakika sonra tekrar denenecek ({attempt}/{MAX_TRIES}).")
            time.sleep(RETRY_MINUTES * 60)
    log("Bugün bazı mesajlar atılamadı, TikTok'tan elle kontrol et!")


def forever(cfg):
    if not SESSION.exists():
        raise LoginNeeded("Önce giriş yap: 'python streak.py login' (ekransız sunucuda 'cerez').")
    log(f"Çalışıyor: her gün {cfg['time']} ({cfg['timezone']}), "
        + (f"seçili {len(cfg['people'])} kişi." if cfg["people"] else f"{cfg['min_streak']}+ gün seriler."))
    done = None
    while True:
        now = datetime.now(cfg["tz"])
        # Bilgisayar o saatte kapalıysa açılınca telafi eder.
        if done != now.date() and now.time() >= cfg["at"]:
            try:
                run_with_retry(cfg)
                done = now.date()
            except LoginNeeded as e:
                log(f"{e} Yeni oturum bekleniyor.")
                old = SESSION.stat().st_mtime
                while not SESSION.exists() or SESSION.stat().st_mtime == old:
                    time.sleep(20)
        time.sleep(20)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    command = sys.argv[1] if len(sys.argv) > 1 else "run"
    try:
        if command == "login":
            try:
                login()
            except BrowserError as e:
                if "closed" not in str(e):
                    raise
                raise LoginNeeded("Pencere giriş tamamlanmadan kapandı, oturum kaydedilmedi.")
        elif command == "cerez":
            login_with_cookie()
        elif command == "sec":
            choose(load_config())
        elif command == "list":
            run(load_config(), dry=True)
        elif command == "once":
            return 0 if run(load_config()) else 1
        elif command == "run":
            forever(load_config())
        else:
            print(__doc__)
            return 2
    except LoginNeeded as e:
        log(str(e))
        return 1
    except (BrowserError, RuntimeError) as e:
        log(f"Hata: {str(e).splitlines()[0]}")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
