# 🔥 TikTok Seri Botu

Her gün saat 00:01'de, TikTok DM'lerinden **seçtiğin kişilere** otomatik mesaj atar.
Kimseyi seçmezsen serisi 20 gün ve üstü olan herkese atar.
Windows'ta veya 7/24 açık bir Linux sunucuda çalışır.

> **Durum:** Yeni proje. Kişi seçme ve seri sayma denendi, gerçek mesaj gönderme henüz denenmedi.
>
> **Uyarı:** Resmi bir TikTok uygulaması değildir. TikTok otomatik mesajı sevmez, hesabın
> kısıtlanabilir. Riski sana ait. Ayrıca seri karşılıklıdır: arkadaşın da o gün yazmazsa seri biter.

## Windows

1. [Python 3.11+](https://www.python.org/downloads/) kur ("Add python.exe to PATH" kutusunu işaretle).
2. Bu sayfada **Code > Download ZIP** ile indir, klasöre çıkar.
3. `baslat.bat` dosyasına çift tıkla. İlk seferde kurulumu yapar ve giriş penceresi açar; QR ile gir.
   Sonra DM listen çıkar, mesaj atılacakların numaralarını yaz.

Pencere açık kaldığı sürece her gün çalışır. Bilgisayar açılınca kendiliğinden başlasın istersen
`Win+R` > `shell:startup` klasörüne `baslat.bat` dosyasının **kısayolunu** koy.

Bot açıldığında o günün saati geçmişse beklemez, o günün mesajlarını hemen atar.

## Linux sunucu (Docker)

```bash
git clone https://github.com/heFRKN/tiktok-seri-botu
cd tiktok-seri-botu
docker compose build
docker compose run --rm streak python streak.py cerez   # 1. giriş
docker compose run --rm streak python streak.py sec     # 2. kişileri seç
docker compose run --rm streak python streak.py list    # 3. kontrol et (mesaj atmaz)
docker compose up -d                                    # 4. başlat
docker compose logs -f
```

**Giriş çerezi:** Kendi bilgisayarında Chrome ile tiktok.com'a gir, `F12` > **Application** >
**Cookies** > `https://www.tiktok.com` > `sessionid` satırındaki değeri kopyalayıp sunucuda
sorulunca yapıştır. TikTok'tan çıkış yaparsan bu değer geçersiz olur.

- **Application** sekmesi görünmüyorsa üstteki `>>` işaretine tıkla. DevTools Türkçeyse adı **Uygulama**.
- Filter kutusuna `sessionid` yaz, **Name** sütununda tam `sessionid` yazan satırı al
  (`sessionid_ss`, `sid_guard`, `msToken` değil). Değer 32 karakterdir (0-9, a-f).
- Bu değeri kimseye gönderme, sohbetlere yapıştırma; bilen hesabına girer.
- Sunucu başka ülkedeyse TikTok oturumu tanımayabilir. Bot `cerez` sırasında hesabının bölgesini
  kendisi bulur (`tt-target-idc` çerezi) ve oturumu kontrol eder; kabul edilmezse hata yazar.
- Ekransız sunucuda QR ile girmeye çalışma: TikTok yabancı sunucudan girişte SMS/e-posta doğrulaması
  ister ve sık sık "maksimum deneme sayısına ulaşıldı" der. Çerezle giriş bu doğrulamaya takılmaz.

Kişileri sonradan değiştirmek için 2. adımı tekrar çalıştır, sonra `docker compose restart`.

Farklı ülkedeki bir sunucuda TikTok doğrulama isteyebilir. Bot captcha çözmez, hatayı yazar.
Böyle olursa evdeki bilgisayarda çalıştır.

## Elle kurulum ve komutlar

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt            # Windows: .venv\Scripts\pip
.venv/bin/python -m playwright install chromium
```

| Komut | Ne yapar |
|---|---|
| `python streak.py login` | Giriş yapar |
| `python streak.py cerez` | Ekransız sunucuda çerezle giriş yapar |
| `python streak.py sec` | DM listesinden kişileri seçtirir |
| `python streak.py list` | Kime atılacağını gösterir, **mesaj atmaz** |
| `python streak.py once` | Hemen bir kez çalışır |
| `python streak.py` | Her gün ayarlı saatte çalışır |

İlk önce `list` ile kontrol etmen iyi olur.

## Ayarlar

Hepsi `config.toml` içinde: saat, saat dilimi, en az seri günü, mesajlar ve hariç tutulacak
kişiler. Seçtiğin kişiler `data/kisiler.txt` içinde. Değiştirince botu yeniden başlat.

## Nasıl çalışıyor

TikTok web'de seri sayısı görünmez. Kişi seçmediysen bot sohbet geçmişinden üst üste karşılıklı yazılan günleri
sayar; seri geri yüklendiyse TikTok'un sohbete yazdığı sayıyı kullanır. Sohbetleri açmadığı için
okunmamış mesajların görüldü olmaz. Bugün zaten yazdığın kişiye tekrar yazmaz.

Sayı birinde yanlış çıkarsa kişileri `sec` komutuyla kendin seç.
TikTok sitesini değiştirirse bot bozulabilir, güncelleme gerekir.

## Güvenlik

`data/session.json` TikTok hesabına giriş anahtarındır. **Kimseyle paylaşma, GitHub'a yükleme**
(`.gitignore` bunu engeller). Çalınırsa TikTok > Ayarlar > Güvenlik'ten cihazların oturumunu kapat.
