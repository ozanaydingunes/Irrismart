#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ANTAKYA — 04:17 | Bir Şehrin Hafızası
Android (Termux) üzerinde çalışan kişisel arşiv belgeseli üreticisi.

Kaynak: yalnızca Wikimedia Commons (tamamı açık lisanslı / kamu malı dosyalar).
Sosyal medya platformlarından indirme YAPILMAZ (kullanım koşulları gereği).

Kullanım:
  python antakya.py                 # tam akış: ara -> sınıflandır -> indir -> montaj -> rapor
  python antakya.py --sadece-montaj # indirilenlerle montajı yeniden yap (haric.txt dikkate alınır)
  python antakya.py --hatay-dahil   # ilçesi belirtilmemiş "Hatay" görüntülerini de (etiketli) kullan
  python antakya.py --test-klasor DIR  # (geliştirme) ağ kullanmadan yerel test
"""
import argparse, csv, datetime as dt, hashlib, html, json, os, re, shutil, subprocess, sys, time
import urllib.parse, urllib.request, urllib.error

API = "https://commons.wikimedia.org/w/api.php"
UA = "ANTAKYA0417-KisiselArsiv/1.0 (kisisel, ticari olmayan arsiv; python-urllib)"
W, H, FPS = 1920, 1080, 25

# ---------------------------------------------------------------- klasörler
def proje_kok():
    for aday in [os.path.expanduser("~/storage/downloads"), "/sdcard/Download"]:
        if os.path.isdir(aday) and os.access(aday, os.W_OK):
            return os.path.join(aday, "ANTAKYA_0417")
    return os.path.expanduser("~/ANTAKYA_0417")

KLASORLER = ["01_Arastirma", "02_Kaynak_Veritabani", "03_Orijinal_Videolar", "04_Dogrulanmis_Videolar",
             "05_Incelenecek_Videolar", "06_Haric_Tutulanlar", "07_Goruntu_Kareleri", "08_Ses_Dokumleri",
             "09_Muzik", "10_Altyazilar", "11_Montaj", "12_Final", "13_Raporlar"]

def log(*a):
    print("[%s]" % dt.datetime.now().strftime("%H:%M:%S"), *a, flush=True)

# ---------------------------------------------------------------- HTTP
def http_get(url, params=None, deneme=5):
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    bekle = 2
    for i in range(deneme):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and i < deneme - 1:
                time.sleep(bekle); bekle *= 2; continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i < deneme - 1:
                time.sleep(bekle); bekle *= 2; continue
            raise

def api(**p):
    p.setdefault("format", "json"); p.setdefault("formatversion", "2")
    veri = json.loads(http_get(API, p).decode("utf-8"))
    time.sleep(0.5)  # Commons'a nazik davran
    return veri

def indir_dosya(url, hedef):
    """Kaldığı yerden devam eden indirme."""
    gecici = hedef + ".part"
    bas = os.path.getsize(gecici) if os.path.exists(gecici) else 0
    headers = {"User-Agent": UA}
    if bas:
        headers["Range"] = "bytes=%d-" % bas
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        mod = "ab" if (bas and r.status == 206) else "wb"
        with open(gecici, mod) as f:
            while True:
                parca = r.read(1 << 20)
                if not parca:
                    break
                f.write(parca)
    os.replace(gecici, hedef)

# ---------------------------------------------------------------- erişim denetimi
def erisim_denetimi(kok):
    testler = {
        "Wikimedia Commons API": API + "?action=query&meta=siteinfo&format=json",
        "Wikimedia upload sunucusu": "https://upload.wikimedia.org/",
    }
    sonuc = {}
    for ad, url in testler.items():
        try:
            http_get(url, deneme=2); sonuc[ad] = "erisilebilir"
        except urllib.error.HTTPError as e:
            # upload kökü 404 dönebilir; sunucuya ulaşıldı demektir
            sonuc[ad] = "erisilebilir (HTTP %d)" % e.code if e.code < 500 else "hata HTTP %d" % e.code
        except Exception as e:
            sonuc[ad] = "ERISILEMEDI: %s" % e
    with open(os.path.join(kok, "13_Raporlar", "Erisim_Denetimi_Telefon.json"), "w", encoding="utf-8") as f:
        json.dump({"zaman": dt.datetime.now().isoformat(), "sonuc": sonuc}, f, ensure_ascii=False, indent=2)
    for k, v in sonuc.items():
        log("Erişim:", k, "->", v)
    return all(v.startswith("erisilebilir") for v in sonuc.values())

# ---------------------------------------------------------------- arama
SORGULAR = [
    'Antakya filetype:video',
    'Antakya deprem filetype:video',
    'Antakya earthquake filetype:video',
    'Antioch Hatay filetype:video',
    'Antakia filetype:video',
    'Hatay earthquake filetype:video',
    'Hatay deprem filetype:video',
    'Hatay 2023 filetype:video',
    'Habibi Neccar filetype:video',
    'Asi Nehri filetype:video',
    'Orontes Antakya filetype:video',
    'أنطاكيا filetype:video',
    'انطاكيا filetype:video',
    'هاتاي زلزال filetype:video',
    'Erdbeben Antakya filetype:video',
    'séisme Antakya filetype:video',
    'terremoto Antakya filetype:video',
    'Turkey earthquake February 2023 filetype:video',
    'Türkiye deprem 2023 filetype:video',
    'incategory:"2023 Turkey–Syria earthquakes" filetype:video',
    'deepcat:"2023 Turkey–Syria earthquakes" filetype:video',
    'deepcat:"Antakya" filetype:video',
    'deepcat:"Hatay Province" filetype:video',
]

def commons_ara(kok):
    adaylar = {}
    rapor = []
    for q in SORGULAR:
        bulunan = 0
        offset = 0
        while offset < 500:
            try:
                v = api(action="query", list="search", srsearch=q, srnamespace=6, srlimit=100, sroffset=offset)
            except Exception as e:
                rapor.append({"sorgu": q, "hata": str(e)}); break
            for s in v.get("query", {}).get("search", []):
                t = s["title"]
                if t not in adaylar:
                    adaylar[t] = {"sorgular": []}
                adaylar[t]["sorgular"].append(q)
                bulunan += 1
            if "continue" in v and "sroffset" in v["continue"]:
                offset = v["continue"]["sroffset"]
            else:
                break
        rapor.append({"sorgu": q, "sonuc": bulunan})
        log("Arama: %-55s -> %d" % (q[:55], bulunan))
    with open(os.path.join(kok, "01_Arastirma", "commons_arama_raporu.json"), "w", encoding="utf-8") as f:
        json.dump(rapor, f, ensure_ascii=False, indent=2)
    return adaylar

def detaylari_al(basliklar):
    out = {}
    liste = list(basliklar)
    for i in range(0, len(liste), 40):
        grup = liste[i:i + 40]
        p = dict(action="query", titles="|".join(grup), prop="imageinfo|categories|videoinfo",
                 iiprop="url|size|mime|mediatype|extmetadata|timestamp|user",
                 viprop="derivatives", cllimit="max", clshow="!hidden")
        try:
            v = api(**p)
        except Exception:
            p["prop"] = "imageinfo|categories"; p.pop("viprop", None)
            v = api(**p)
        for sayfa in v.get("query", {}).get("pages", []):
            out[sayfa["title"]] = sayfa
        log("Ayrıntı: %d/%d" % (min(i + 40, len(liste)), len(liste)))
    return out

# ---------------------------------------------------------------- sınıflandırma
def temiz(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()

def kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()

ANTAKYA = ["antakya", "antioch", "antakia", "antakija", "antakye", "أنطاكيا", "انطاكيا", "αντιόχεια"]
MAHALLELER = {
    "armutlu": "Armutlu", "sümerler": "Sümerler", "akevler": "Akevler", "elektrik mahallesi": "Elektrik Mahallesi",
    "gazi mahallesi": "Gazi Mahallesi", "emek mahallesi": "Emek Mahallesi", "cebrail": "Cebrail",
    "kışlasaray": "Kışlasaray", "zenginler": "Zenginler", "narlıca": "Narlıca", "serinyol": "Serinyol",
    "atatürk caddesi": "Atatürk Caddesi", "saray caddesi": "Saray Caddesi", "kurtuluş caddesi": "Kurtuluş Caddesi",
    "uzun çarşı": "Uzun Çarşı", "uzunçarşı": "Uzun Çarşı", "köprübaşı": "Köprübaşı", "asi nehri": "Asi Nehri",
    "orontes": "Asi Nehri", "habib-i neccar": "Habib-i Neccar Camii", "habibi neccar": "Habib-i Neccar Camii",
    "habib-i nejjar": "Habib-i Neccar Camii", "ulu cami": "Ulu Cami", "cumhuriyet meydanı": "Cumhuriyet Meydanı",
    "harbiye": "Harbiye", "rönesans": "Rönesans Rezidans", "ronesans": "Rönesans Rezidans",
    "kurtuluş": "Kurtuluş Caddesi",
}
# Antakya merkez sayılmayan yerler (Defne vb. Antakya ile karıştırılmamalı)
DIGER_YER = ["defne", "iskenderun", "samandağ", "samandag", "kırıkhan", "kirikhan", "reyhanlı", "reyhanli",
             "dörtyol", "dortyol", "arsuz", "altınözü", "hassa", "payas", "erzin", "belen", "yayladağı", "kumlu",
             "kahramanmaraş", "kahramanmaras", "maraş", "adıyaman", "adiyaman", "malatya", "gaziantep", "osmaniye",
             "diyarbakır", "diyarbakir", "elbistan", "nurdağı", "nurdagi", "islahiye", "şanlıurfa", "adana",
             "aleppo", "halep", "idlib", "jindires", "cindires", "latakia", "lazkiye", "حلب", "إدلب"]
DEPREM = ["deprem", "earthquake", "quake", "زلزال", "erdbeben", "séisme", "seisme", "terremoto", "sismo",
          "enkaz", "rubble", "rescue", "kurtarma", "afad", "akut", "trzęsienie", "földrengés", "σεισμός", "землетрясение"]

TR_AY = {"ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
         "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12, "january": 1, "february": 2, "march": 3,
         "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
         "december": 12, "feb": 2, "februar": 2, "février": 2, "febrero": 2}

def tarih_bul(metin):
    """Metinden ilk makul tarihi (date) çıkar."""
    m = kucuk(metin)
    for r in [r"(20\d\d)[-./](\d{1,2})[-./](\d{1,2})", r"(\d{1,2})[-./](\d{1,2})[-./](20\d\d)"]:
        for g in re.finditer(r, m):
            a = g.groups()
            try:
                if len(a[0]) == 4:
                    return dt.date(int(a[0]), int(a[1]), int(a[2]))
                return dt.date(int(a[2]), int(a[1]), int(a[0]))
            except ValueError:
                continue
    g = re.search(r"(\d{1,2})\s+([a-zçğıöşüé]+)\s+(20\d\d)", m)
    if g and g.group(2) in TR_AY:
        try:
            return dt.date(int(g.group(3)), TR_AY[g.group(2)], int(g.group(1)))
        except ValueError:
            pass
    g = re.search(r"([a-z]+)\s+(\d{1,2}),?\s+(20\d\d)", m)
    if g and g.group(1) in TR_AY:
        try:
            return dt.date(int(g.group(3)), TR_AY[g.group(1)], int(g.group(2)))
        except ValueError:
            pass
    return None

DEPREM_GUNU = dt.date(2023, 2, 6)
IKINCI_DEPREM = dt.date(2023, 2, 20)

def em(meta, k):
    return temiz((meta.get(k) or {}).get("value", "")) if isinstance(meta.get(k), dict) else ""

def siniflandir(baslik, sayfa):
    ii = (sayfa.get("imageinfo") or [{}])[0]
    meta = ii.get("extmetadata") or {}
    aciklama = em(meta, "ImageDescription")
    kategoriler = [c["title"].replace("Category:", "") for c in sayfa.get("categories", [])]
    kat_meta = em(meta, "Categories")
    metin = " ".join([baslik, aciklama, " ".join(kategoriler), kat_meta])
    km = kucuk(metin)
    kb = kucuk(baslik + " " + aciklama)

    kayit = {
        "baslik": baslik.replace("File:", ""),
        "url_sayfa": "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(baslik.replace(" ", "_")),
        "url_dosya": ii.get("url", ""),
        "mime": ii.get("mime", ""),
        "mediatype": ii.get("mediatype", ""),
        "boyut_bayt": ii.get("size", 0),
        "genislik": ii.get("width", 0),
        "yukseklik": ii.get("height", 0),
        "sure_sn": round(float(ii.get("duration") or 0), 1),
        "yukleyen": ii.get("user", ""),
        "yukleme_tarihi": (ii.get("timestamp") or "")[:10],
        "yazar": em(meta, "Artist") or ii.get("user", ""),
        "lisans": em(meta, "LicenseShortName") or em(meta, "License"),
        "lisans_url": em(meta, "LicenseUrl"),
        "atif_gerekli": em(meta, "AttributionRequired"),
        "kaynak_bilgisi": em(meta, "Credit")[:300],
        "aciklama": aciklama[:600],
        "kategoriler": "; ".join(kategoriler)[:600],
        "turevler": [d for d in (sayfa.get("videoinfo") or [{}])[0].get("derivatives", [])] if sayfa.get("videoinfo") else [],
    }
    if kayit["mediatype"] not in ("VIDEO", "") and not kayit["mime"].startswith("video"):
        kayit.update(grup="HARIC", sinif="D", neden="video değil (%s)" % kayit["mime"]); return kayit

    antakya = any(a in km for a in ANTAKYA)
    antakya_baslik = any(a in kb for a in ANTAKYA)
    mahalle = sorted({v for k, v in MAHALLELER.items() if k in km})
    # başka yer kontrolü yalnızca başlık+açıklamada; deprem adlandırmaları yok sayılır
    kb_yer = re.sub(r"(kahraman)?mara[şs]\S*[\s-]+(merkezli|merkez|earthquakes?|depremi?|depremleri|quake)", " ", kb)
    kb_yer = re.sub(r"turkey[\s–-]+syria|türkiye[\s–-]+suriye", " ", kb_yer)
    diger = sorted({d for d in DIGER_YER if re.search(r"(^|[^a-zçğıöşü])" + re.escape(d), kb_yer)})
    hatay = "hatay" in km or "هاتاي" in km
    deprem = any(d in km for d in DEPREM)

    # tarih
    cekim_ham = em(meta, "DateTimeOriginal")
    cekim = tarih_bul(cekim_ham) or tarih_bul(baslik) or tarih_bul(aciklama)
    tarih_kaynagi = "DateTimeOriginal" if tarih_bul(cekim_ham) else ("başlık/açıklama" if cekim else "")
    yukleme = None
    try:
        yukleme = dt.date.fromisoformat(kayit["yukleme_tarihi"])
    except ValueError:
        pass
    if cekim and yukleme and cekim > yukleme:
        cekim = None; tarih_kaynagi = "çelişkili (çekim > yükleme)"
    tahmini = False
    if not cekim and deprem and yukleme and DEPREM_GUNU <= yukleme <= dt.date(2023, 2, 10):
        cekim = yukleme; tahmini = True; tarih_kaynagi = "yükleme tarihinden tahmin (en geç)"

    kayit.update(
        cekim_tarihi=cekim.isoformat() if cekim else "",
        tarih_kaynagi=tarih_kaynagi, tarih_tahmini=tahmini,
        konum="Antakya" if antakya else ("Hatay (ilçe belirsiz)" if hatay else "belirsiz"),
        mahalle="; ".join(mahalle), diger_yer="; ".join(diger), deprem_ifadesi=deprem,
    )

    def bitir(grup, sinif, neden):
        kayit.update(grup=grup, sinif=sinif, neden=neden); return kayit

    if diger and not antakya_baslik:
        return bitir("HARIC", "D", "başka ilçe/şehir: " + ", ".join(diger))
    if not antakya and not hatay and not mahalle:
        return bitir("HARIC", "D", "Antakya/Hatay ile ilişkisi yok")
    if not cekim:
        return bitir("INCELE", "C", "çekim tarihi belirlenemedi")
    if cekim < DEPREM_GUNU:
        if antakya and not deprem:
            return bitir("ONCE", "A" if tarih_kaynagi == "DateTimeOriginal" else "B", "deprem öncesi Antakya")
        return bitir("INCELE", "C", "deprem öncesi tarih, konum/içerik belirsiz")
    if not deprem and cekim < dt.date(2023, 6, 1):
        # deprem kelimesi yok ama tarih uygun: yine de incelemeye
        pass
    konum_kesin = antakya_baslik or (antakya and not diger)
    if not konum_kesin:
        sinif_konum = "C"
    else:
        sinif_konum = "A" if not diger else "B"
    if cekim <= dt.date(2023, 2, 9):
        sinif = "A" if (sinif_konum == "A" and not tahmini and tarih_kaynagi == "DateTimeOriginal") else \
                ("B" if sinif_konum in ("A", "B") else "C")
        if sinif == "C":
            return bitir("HATAY", "C", "Hatay; Antakya merkez olduğu doğrulanamadı")
        return bitir("ILK72", sinif, "6-9 Şubat 2023" + (" (tarih tahmini)" if tahmini else ""))
    if cekim < IKINCI_DEPREM:
        if sinif_konum == "C":
            return bitir("HATAY", "C", "Hatay; Antakya merkez olduğu doğrulanamadı")
        return bitir("SONRAKI", "B", "10-19 Şubat 2023 (ilk 72 saatin dışında)")
    if sinif_konum == "C":
        return bitir("HARIC", "C", "20 Şubat sonrası ve konum belirsiz")
    return bitir("SONRA", "B", "20 Şubat 2023 veya sonrası — yalnızca tarih belirtilerek kapanışta")

# ---------------------------------------------------------------- dosya temini
def kaynak_url_sec(k):
    """1080p'yi aşmayan, makul boyutlu en iyi dosya."""
    if k["url_dosya"] and k["boyut_bayt"] and k["boyut_bayt"] <= 600 * 1024 * 1024 and k["yukseklik"] <= 1440:
        return k["url_dosya"], "orijinal"
    en_iyi = None
    for d in k.get("turevler") or []:
        h = int(d.get("height") or 0)
        if d.get("src") and 0 < h <= 1080 and (en_iyi is None or h > int(en_iyi.get("height") or 0)):
            en_iyi = d
    if en_iyi:
        return en_iyi["src"], "Commons türevi %sp" % en_iyi.get("height")
    return k["url_dosya"], "orijinal"

def sha256(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""):
            h.update(p)
    return h.hexdigest()

def ffprobe(yol):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", yol],
                             capture_output=True, text=True, timeout=120).stdout
        j = json.loads(out)
    except Exception:
        return {}
    v = next((s for s in j.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in j.get("streams", []) if s.get("codec_type") == "audio"), {})
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    rot = rot or int((v.get("tags") or {}).get("rotate", 0) or 0)
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    return {
        "sure": float(j.get("format", {}).get("duration") or 0), "genislik": w, "yukseklik": h,
        "video_codec": v.get("codec_name", ""), "ses_codec": a.get("codec_name", ""),
        "ses_kanal": int(a.get("channels") or 0), "ses_var": bool(a),
        "fps": v.get("avg_frame_rate", ""), "format": "dikey" if h > w else "yatay",
    }

def dosyalari_temin_et(kok, kayitlar):
    hedef = os.path.join(kok, "03_Orijinal_Videolar")
    secili = [k for k in kayitlar if k["grup"] in ("ILK72", "ONCE", "SONRAKI", "SONRA", "HATAY")]
    for i, k in enumerate(secili, 1):
        url, tur = kaynak_url_sec(k)
        k["edinme_turu"] = tur
        if not url:
            k["edinme"] = "URL yok"; continue
        uzanti = os.path.splitext(urllib.parse.urlparse(url).path)[1] or ".webm"
        ad = "%s%s" % (k["id"], uzanti)
        yol = os.path.join(hedef, ad)
        try:
            if not os.path.exists(yol):
                log("İndiriliyor %d/%d %s (%s) %s" % (i, len(secili), k["id"], tur, k["baslik"][:50]))
                indir_dosya(url, yol)
            k["dosya"] = os.path.relpath(yol, kok)
            k["sha256"] = sha256(yol)
            k["dosya_boyutu"] = os.path.getsize(yol)
            k["edinme_tarihi"] = dt.date.today().isoformat()
            k["edinme_url"] = url
            k["probe"] = ffprobe(yol)
            k["edinme"] = "temin edildi" if k["probe"].get("sure", 0) > 0 else "dosya bozuk"
        except Exception as e:
            k["edinme"] = "indirilemedi: %s" % e
            log("  HATA:", e)
    # aynı dosyanın tekrar yüklenmesi
    gorulen = {}
    for k in kayitlar:
        s = k.get("sha256")
        if s and s in gorulen:
            k["tekrar"] = gorulen[s]; k["grup"] = "HARIC"; k["neden"] = "aynı dosya: " + gorulen[s]
        elif s:
            gorulen[s] = k["id"]

# ---------------------------------------------------------------- ffmpeg yardımcıları
def font_bul():
    try:
        f = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
        if " drawtext " not in f:
            log("UYARI: bu FFmpeg derlemesinde drawtext yok; yazılar SRT dosyasında olacak.")
            return None
    except Exception:
        return None
    adaylar = ["/system/fonts/Roboto-Regular.ttf", "/system/fonts/NotoSans-Regular.ttf",
               "/system/fonts/SECRobotoLight-Regular.ttf", "/system/fonts/DroidSans.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSans.ttf"]
    for a in adaylar:
        if os.path.exists(a):
            return a
    for d in ["/system/fonts", "/usr/share/fonts"]:
        for r, _, fs in os.walk(d):
            for f in sorted(fs):
                if f.lower().endswith(".ttf") and "emoji" not in f.lower():
                    return os.path.join(r, f)
    return None

def ff(args, sessiz=True):
    cmd = ["ffmpeg", "-hide_banner", "-y", "-loglevel", "error"] + args
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg hatası: " + r.stderr[-1500:])

def yazi_dosyasi(gecici, ad, metin):
    yol = os.path.join(gecici, ad)
    with open(yol, "w", encoding="utf-8") as f:
        f.write(metin)
    return yol

def dt_esc(yol):
    return yol.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")

def drawtext(font, metin_dosyasi, boyut, x, y, renk="white", kutu=False, enable=None, alpha=None):
    s = "drawtext=fontfile='%s':textfile='%s':fontsize=%d:fontcolor=%s:x=%s:y=%s:line_spacing=12" % (
        dt_esc(font), dt_esc(metin_dosyasi), boyut, renk, x, y)
    if kutu:
        s += ":box=1:boxcolor=black@0.45:boxborderw=14"
    if alpha:
        s += ":alpha='%s'" % alpha
    if enable:
        s += ":enable='%s'" % enable
    return s

VCODEC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
          "-g", str(FPS * 4)]
ACODEC = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]

def kart(gecici, font, ad, metin, sure, alt_metin=None, muzik=None, muzik_bas=0.0, boyut=64):
    """Siyah zemin üzerinde sade yazı kartı."""
    cikti = os.path.join(gecici, ad + ".mp4")
    vf = []
    if font:
        tf = yazi_dosyasi(gecici, ad + "_y.txt", metin)
        fade = "if(lt(t,1),t,if(gt(t,%f),(%f-t),1))" % (sure - 1, sure)
        vf.append(drawtext(font, tf, boyut, "(w-text_w)/2", "(h-text_h)/2-30", alpha=fade))
        if alt_metin:
            tf2 = yazi_dosyasi(gecici, ad + "_a.txt", alt_metin)
            vf.append(drawtext(font, tf2, 36, "(w-text_w)/2", "(h/2)+70", renk="0xCCCCCC", alpha=fade))
    args = ["-f", "lavfi", "-i", "color=c=black:s=%dx%d:r=%d:d=%.2f" % (W, H, FPS, sure)]
    if muzik:
        args += ["-ss", "%.2f" % muzik_bas, "-i", muzik]
        af = "atrim=0:%.2f,asetpts=PTS-STARTPTS,volume=0.6,afade=t=in:d=1.5,afade=t=out:st=%.2f:d=2" % (sure, max(0, sure - 2))
        args += ["-filter_complex", "[0:v]%s[v];[1:a]%s,aformat=sample_rates=48000:channel_layouts=stereo[a]" % (
            ",".join(vf) or "null", af), "-map", "[v]", "-map", "[a]"]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        if vf:
            args += ["-vf", ",".join(vf)]
        args += ["-map", "0:v", "-map", "1:a"]
    args += ["-t", "%.2f" % sure] + VCODEC + ACODEC + [cikti]
    ff(args)
    return cikti

def klip(gecici, font, k, bas, sure, etiket, kaynak_satiri):
    cikti = os.path.join(gecici, k["id"] + ".mp4")
    girdi = k["_yol"]
    vf = ["scale=%d:%d:force_original_aspect_ratio=decrease" % (W, H),
          "pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black" % (W, H), "setsar=1", "fps=%d" % FPS]
    if font:
        e1 = yazi_dosyasi(gecici, k["id"] + "_e.txt", etiket)
        e2 = yazi_dosyasi(gecici, k["id"] + "_k.txt", kaynak_satiri)
        vf.append(drawtext(font, e1, 40, "60", "h-170", kutu=True, enable="lt(t,7)",
                           alpha="if(lt(t,0.6),t/0.6,if(gt(t,6.4),(7-t)/0.6,1))"))
        vf.append(drawtext(font, e2, 22, "w-text_w-40", "h-50", renk="white@0.75"))
    vf.append("fade=t=in:d=0.5,fade=t=out:st=%.2f:d=0.5" % max(0, sure - 0.5))
    vf.append("format=yuv420p")
    args = ["-ss", "%.2f" % bas, "-t", "%.2f" % sure, "-i", girdi]
    if k["probe"].get("ses_var"):
        af = ("aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-18:TP=-2:LRA=11,aresample=48000,"
              "afade=t=in:d=0.4,afade=t=out:st=%.2f:d=0.5" % max(0, sure - 0.5))
        args += ["-vf", ",".join(vf), "-af", af, "-map", "0:v:0", "-map", "0:a:0"]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-vf", ",".join(vf),
                 "-map", "0:v:0", "-map", "1:a:0", "-shortest"]
    args += ["-t", "%.2f" % sure] + VCODEC + ACODEC + [cikti]
    ff(args)
    return cikti

def birlestir(gecici, parcalar, cikti):
    liste = os.path.join(gecici, "liste_%s.txt" % os.path.basename(cikti))
    with open(liste, "w", encoding="utf-8") as f:
        for p in parcalar:
            f.write("file '%s'\n" % p.replace("'", "'\\''"))
    ff(["-f", "concat", "-safe", "0", "-i", liste, "-c", "copy", "-movflags", "+faststart", cikti])

# ---------------------------------------------------------------- müzik
def muzik_bul(kok):
    d = os.path.join(kok, "09_Muzik")
    for f in sorted(os.listdir(d)):
        if f.lower().endswith((".mp3", ".m4a", ".ogg", ".oga", ".wav", ".flac", ".opus")):
            return os.path.join(d, f), "kullanıcının sağladığı dosya: " + f
    # Commons'ta kamu malı / CC0 / CC BY minimal piyano kaydı ara
    try:
        for q in ['Gymnopédie piano filetype:audio', 'Satie Gnossienne piano filetype:audio',
                  'piano nocturne filetype:audio']:
            v = api(action="query", list="search", srsearch=q, srnamespace=6, srlimit=20)
            basliklar = [s["title"] for s in v.get("query", {}).get("search", [])]
            if not basliklar:
                continue
            det = detaylari_al(basliklar)
            for t in basliklar:
                ii = (det.get(t, {}).get("imageinfo") or [{}])[0]
                meta = ii.get("extmetadata") or {}
                lis = em(meta, "LicenseShortName")
                sure = float(ii.get("duration") or 0)
                if not re.search(r"public domain|cc0|cc by(?!-nc)|cc-by(?!-nc)", lis, re.I) or "nc" in lis.lower():
                    continue
                if sure < 90 or (ii.get("size") or 0) > 60 * 1024 * 1024:
                    continue
                url = ii.get("url")
                yol = os.path.join(d, "commons_" + re.sub(r"[^\w.-]", "_", t.replace("File:", "")))
                indir_dosya(url, yol)
                bilgi = "%s — %s — %s — %s" % (t.replace("File:", ""), em(meta, "Artist") or "?", lis,
                                               "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")))
                with open(os.path.join(d, "MUZIK_KAYNAK.txt"), "w", encoding="utf-8") as f:
                    f.write(bilgi + "\n")
                return yol, "Wikimedia Commons: " + bilgi
    except Exception as e:
        log("Müzik bulunamadı:", e)
    return None, "müzik bulunamadı"

# ---------------------------------------------------------------- montaj planı
BOLUMLER = [
    ("ONCE", "Bir zamanlar Antakya", None),
    ("ILK72_06", "İlk saatler", "6 Şubat 2023"),
    ("ILK72_07", "Artık aynı şehir değil", "7 Şubat 2023"),
    ("ILK72_08", "Bekleyiş", "8 Şubat 2023"),
    ("ILK72_09", "Şehrin sessizliği", "9 Şubat 2023"),
    ("SONRAKI", "Sonraki günler", "10–19 Şubat 2023"),
    ("HATAY", "Hatay", "İlçesi doğrulanamayan görüntüler"),
    ("SONRA", "Unutmadık", None),
]
AYLAR = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]

def tr_tarih(iso):
    if not iso:
        return "tarih belirsiz"
    d = dt.date.fromisoformat(iso)
    return "%d %s %d" % (d.day, AYLAR[d.month], d.year)

def bolum_anahtari(k):
    if k["grup"] == "ILK72":
        return "ILK72_" + k["cekim_tarihi"][8:10]
    return k["grup"]

def plan_yap(kayitlar, hatay_dahil, hedef_sn=14 * 60 + 30):
    kullan = [k for k in kayitlar if k.get("edinme") == "temin edildi" and not k.get("haric_kullanici")
              and k["grup"] in ("ILK72", "ONCE", "SONRAKI", "SONRA") + (("HATAY",) if hatay_dahil else ())]
    tavan = {"ONCE": 60, "SONRA": 75, "HATAY": 150, "SONRAKI": 150}
    gruplar = {}
    for k in kullan:
        gruplar.setdefault(bolum_anahtari(k), []).append(k)
    for g in gruplar.values():
        g.sort(key=lambda k: (k["cekim_tarihi"], {"A": 0, "B": 1}.get(k["sinif"], 2), -k["probe"]["sure"]))
    # klip başına süre sınırı: hedefe sığacak şekilde
    toplam = lambda lim: sum(min(k["probe"]["sure"], lim) for k in kullan)
    lim = 90.0
    kart_payi = 6 * 8 + 40
    while lim > 12 and toplam(lim) + kart_payi > hedef_sn:
        lim -= 2
    plan = []
    for anahtar, ad, alt in BOLUMLER:
        g = gruplar.get(anahtar)
        if not g:
            continue
        kalan = tavan.get(anahtar, 10 ** 6)
        parcalar = []
        for k in g:
            sure = min(k["probe"]["sure"], lim, kalan)
            if sure < 4:
                continue
            bas = 0.0
            if k["probe"]["sure"] > sure * 2.5:
                bas = round(min(k["probe"]["sure"] * 0.1, k["probe"]["sure"] - sure), 2)
            parcalar.append({"id": k["id"], "bas": bas, "sure": round(sure, 2)})
            kalan -= sure
        if parcalar:
            plan.append({"bolum": anahtar, "baslik": ad, "alt": alt, "klipler": parcalar})
    return plan

KAPANIS = ("Bir şehir yalnızca binalardan oluşmaz.\n\n"
           "Sokaklarından, seslerinden, insanlarından\nve hatıralarından oluşur.")

def montaj(kok, kayitlar, hatay_dahil, gecici):
    font = font_bul()
    if not font:
        log("UYARI: yazı tipi bulunamadı, yazısız montaj yapılacak.")
    plan = plan_yap(kayitlar, hatay_dahil)
    if not plan:
        log("Montaja girecek doğrulanmış gerçek görüntü yok. Final video ÜRETİLMEDİ.")
        return None
    idx = {k["id"]: k for k in kayitlar}
    muzik, muzik_bilgi = muzik_bul(kok)
    os.makedirs(gecici, exist_ok=True)

    sira = []          # (tur, veri)
    sira.append(("kart", {"ad": "acilis", "metin": "ANTAKYA — 04:17", "alt": "Bir Şehrin Hafızası", "sure": 6}))
    sira.append(("kart", {"ad": "acilis2", "metin": "ANTAKYA\n6 Şubat 2023", "alt": "İlk 72 Saat", "sure": 6}))
    sira.append(("kart", {"ad": "saat", "metin": "04:17", "alt": "Kahramanmaraş merkezli Mw 7.8 deprem",
                          "sure": 6}))
    for b in plan:
        sira.append(("kart", {"ad": "b_" + b["bolum"], "metin": b["baslik"], "alt": b["alt"], "sure": 5}))
        for p in b["klipler"]:
            sira.append(("klip", p))
    sira.append(("kart", {"ad": "kapanis1", "metin": KAPANIS, "alt": None, "sure": 10}))
    sira.append(("kart", {"ad": "kapanis2", "metin": "Antakya, 6 Şubat 2023.\n\nKaybettiklerimizin anısına.",
                          "alt": None, "sure": 9}))
    kullanilan = [idx[p["id"]] for t, p in sira if t == "klip"]
    emegi = "Görüntüler: Wikimedia Commons katkıcıları\n" + "\n".join(
        "%s — %s (%s)" % (k["id"], k["yazar"][:60], k["lisans"]) for k in kullanilan[:18])
    if len(kullanilan) > 18:
        emegi += "\n… tam liste: Kaynak_Arsivi.html"
    sira.append(("kart", {"ad": "jenerik", "metin": emegi, "alt": None, "sure": 12, "kucuk": True}))

    # klipler (iki versiyonda ortak)
    klip_dosya = {}
    zaman = []
    for t, p in sira:
        if t != "klip":
            continue
        k = idx[p["id"]]
        etiket = "%s\n%s%s" % (
            "Antakya" + (" · " + k["mahalle"].split(";")[0] if k["mahalle"] else "") if k["konum"] == "Antakya"
            else k["konum"],
            tr_tarih(k["cekim_tarihi"]),
            " (tahmini)" if k.get("tarih_tahmini") else "")
        kaynak = "%s · %s / Wikimedia Commons · %s" % (k["id"], k["yazar"][:50], k["lisans"])
        log("Klip hazırlanıyor:", k["id"], "%.0f sn" % p["sure"])
        try:
            klip_dosya[p["id"]] = klip(gecici, font, k, p["bas"], p["sure"], etiket, kaynak)
        except RuntimeError as e:
            log("  klip atlandı:", e)

    sonuc = {}
    for surum, muzikli in (("Ham_Arsiv", False), ("Sinematik", True)):
        if muzikli and not muzik:
            log("Sinematik sürüm: müzik dosyası yok -> atlandı (09_Muzik klasörüne mp3 koyup --sadece-montaj çalıştırın)")
            continue
        parcalar, t0, mbas, cizelge = [], 0.0, 0.0, []
        for tur, p in sira:
            if tur == "kart":
                ad = p["ad"] + ("_m" if muzikli else "")
                yol = kart(gecici, font, ad, p["metin"], p["sure"], p.get("alt"),
                           muzik if muzikli else None, mbas, boyut=34 if p.get("kucuk") else 64)
                if muzikli:
                    mbas += p["sure"]
                parcalar.append(yol)
                cizelge.append({"tur": "kart", "baslangic": round(t0, 2), "sure": p["sure"], "metin": p["metin"]})
                t0 += p["sure"]
            else:
                if p["id"] not in klip_dosya:
                    continue
                k = idx[p["id"]]
                parcalar.append(klip_dosya[p["id"]])
                cizelge.append({"tur": "klip", "id": p["id"], "baslangic": round(t0, 2), "sure": p["sure"],
                                "kaynak_baslangic": p["bas"], "baslik": k["baslik"], "tarih": k["cekim_tarihi"],
                                "konum": k["konum"], "mahalle": k["mahalle"], "sinif": k["sinif"],
                                "kaynak": k["url_sayfa"], "lisans": k["lisans"], "yazar": k["yazar"]})
                t0 += p["sure"]
        cikti = os.path.join(kok, "12_Final", "ANTAKYA_0417_%s_1080p.mp4" % surum)
        log("Birleştiriliyor:", os.path.basename(cikti))
        birlestir(gecici, parcalar, cikti)
        sonuc[surum] = {"dosya": cikti, "cizelge": cizelge}

    if not sonuc:
        return None
    ana = sonuc.get("Sinematik", sonuc.get("Ham_Arsiv"))
    mobil = os.path.join(kok, "12_Final", "ANTAKYA_0417_Mobil.mp4")
    log("Mobil sürüm hazırlanıyor (720p)")
    ff(["-i", ana["dosya"], "-vf", "scale=1280:720", "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", mobil])
    cizelge = sonuc["Ham_Arsiv"]["cizelge"]
    srt_yaz(os.path.join(kok, "12_Final", "ANTAKYA_0417_Turkce.srt"), cizelge)
    shutil.copy(os.path.join(kok, "12_Final", "ANTAKYA_0417_Turkce.srt"), os.path.join(kok, "10_Altyazilar"))
    with open(os.path.join(kok, "11_Montaj", "Montaj_Zaman_Cizelgesi.json"), "w", encoding="utf-8") as f:
        json.dump({"muzik": muzik_bilgi, "plan": plan, "surumler": {s: v["cizelge"] for s, v in sonuc.items()}},
                  f, ensure_ascii=False, indent=2)
    return {"surumler": sonuc, "mobil": mobil, "muzik": muzik_bilgi, "kullanilan": kullanilan, "plan": plan}

def srt_zaman(s):
    ms = int(round(s * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)

def srt_yaz(yol, cizelge):
    with open(yol, "w", encoding="utf-8") as f:
        n = 1
        for c in cizelge:
            if c["tur"] == "klip":
                metin = "%s — %s\n[%s · %s]" % (c["konum"], tr_tarih(c["tarih"]), c["id"], c["lisans"])
                f.write("%d\n%s --> %s\n%s\n\n" % (n, srt_zaman(c["baslangic"]),
                                                    srt_zaman(c["baslangic"] + min(7, c["sure"])), metin))
                n += 1

# ---------------------------------------------------------------- kalite kontrol
def kalite_kontrol(dosya, cizelge=None):
    p = ffprobe(dosya)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-i", dosya, "-f", "null", "-"],
                       capture_output=True, text=True)
    bd = subprocess.run(["ffmpeg", "-hide_banner", "-i", dosya, "-vf", "blackdetect=d=3:pix_th=0.05",
                         "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    siyah = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", bd)]
    if cizelge:  # yazı kartları kasıtlı olarak siyah zeminlidir; yalnızca klip içindeki siyahları raporla
        def klipte(a, b):
            return any(c["tur"] == "klip" and a < c["baslangic"] + c["sure"] - 1 and b > c["baslangic"] + 1
                       for c in cizelge)
        siyah = [x for x in siyah if klipte(*x)]
    return {"dosya": os.path.basename(dosya), "sure_sn": round(p.get("sure", 0), 1),
            "boyut_MB": round(os.path.getsize(dosya) / 1048576, 1), "cozunurluk": "%sx%s" % (p.get("genislik"), p.get("yukseklik")),
            "video_codec": p.get("video_codec"), "ses_codec": p.get("ses_codec"),
            "kod_cozme_hatasi": r.stderr.strip()[:500] or "yok",
            "3sn_uzeri_siyah_bolumler": siyah}

# ---------------------------------------------------------------- raporlar
ALANLAR = ["id", "baslik", "url_sayfa", "edinme_url", "platform", "yazar", "yukleyen", "yukleme_tarihi", "cekim_tarihi",
           "tarih_kaynagi", "tarih_tahmini", "konum", "mahalle", "diger_yer", "sure_sn", "genislik", "yukseklik",
           "format", "ses", "lisans", "lisans_url", "sinif", "grup", "neden", "edinme", "dosya", "sha256",
           "dosya_boyutu", "video_codec", "ses_kanal", "edinme_tarihi", "montajda", "aciklama", "kategoriler"]

def duz(k, montajdakiler):
    p = k.get("probe") or {}
    d = {a: k.get(a, "") for a in ALANLAR}
    d.update(platform="Wikimedia Commons", format=p.get("format", ""),
             ses=("var" if p.get("ses_var") else "yok") if p else "",
             video_codec=p.get("video_codec", ""), ses_kanal=p.get("ses_kanal", ""),
             montajda="evet" if k["id"] in montajdakiler else "hayır")
    if p.get("sure"):
        d["sure_sn"] = round(p["sure"], 1)
    return d

def raporlar(kok, kayitlar, m, kk, telefon_erisim):
    R = os.path.join(kok, "13_Raporlar")
    montajdakiler = {k["id"] for k in (m or {}).get("kullanilan", [])}
    satirlar = [duz(k, montajdakiler) for k in kayitlar]
    with open(os.path.join(R, "Kaynak_Arsivi.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ALANLAR); w.writeheader(); w.writerows(satirlar)
    with open(os.path.join(kok, "02_Kaynak_Veritabani", "kaynaklar.json"), "w", encoding="utf-8") as f:
        json.dump(kayitlar, f, ensure_ascii=False, indent=1, default=str)
    try:
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Kaynaklar"
        ws.append(ALANLAR)
        for s in satirlar:
            ws.append([str(s[a]) if s[a] is not None else "" for a in ALANLAR])
        ws.freeze_panes = "B2"
        wb.save(os.path.join(R, "Kaynak_Arsivi.xlsx"))
    except Exception as e:
        log("xlsx oluşturulamadı (openpyxl yok?):", e)
    with open(os.path.join(R, "Telif_ve_Kullanim_Kosullari.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "baslik", "yazar", "lisans", "lisans_url", "atif_gerekli", "kaynak", "montajda", "not"])
        for k in kayitlar:
            w.writerow([k["id"], k["baslik"], k["yazar"], k["lisans"], k["lisans_url"], k.get("atif_gerekli", ""),
                        k["url_sayfa"], "evet" if k["id"] in montajdakiler else "hayır",
                        "Kişisel, ticari olmayan arşiv; atıf videoda ve jenerikte gösterildi; logo/filigran kaldırılmadı."])

    # HTML (tek sayfa, telefona uygun, filtreli)
    def e(x):
        return html.escape(str(x if x is not None else ""))
    say = {}
    for k in kayitlar:
        say[k["grup"]] = say.get(k["grup"], 0) + 1
    temin = [k for k in kayitlar if k.get("edinme") == "temin edildi"]
    kullan_sure = sum(k["probe"]["sure"] for k in temin if k["grup"] in ("ILK72", "ONCE", "SONRAKI", "SONRA"))
    satir_html = []
    for k in kayitlar:
        on = ""
        if k.get("dosya"):
            on = '<video preload="none" controls src="../%s"></video>' % e(k["dosya"])
        satir_html.append(
            '<div class="k" data-g="%s" data-t="%s" data-s="%s"><b>%s</b> <span class="s s%s">%s</span> '
            '<span class="g">%s</span><br><a href="%s">%s</a><br>Çekim: %s <small>(%s)</small> · Konum: %s %s<br>'
            'Süre: %s sn · %s · %s<br>Lisans: %s · Yazar: %s<br><i>%s</i> · Edinme: %s %s</div>' % (
                e(k["grup"]), e(k["cekim_tarihi"]), e(k["sinif"]), e(k["id"]), e(k["sinif"]), e(k["sinif"]),
                e(k["grup"]), e(k["url_sayfa"]), e(k["baslik"]), e(tr_tarih(k["cekim_tarihi"])), e(k["tarih_kaynagi"]),
                e(k["konum"]), e(k["mahalle"]), e((k.get("probe") or {}).get("sure", k["sure_sn"])),
                e((k.get("probe") or {}).get("format", "")),
                "montajda" if k["id"] in montajdakiler else "", e(k["lisans"]), e(k["yazar"][:80]), e(k["neden"]),
                e(k.get("edinme", "—")), on))
    final_link = ""
    if m:
        for s, v in m["surumler"].items():
            final_link += '<p><a href="../12_Final/%s">▶ %s</a></p>' % (e(os.path.basename(v["dosya"])), e(s))
        final_link += '<p><a href="../12_Final/ANTAKYA_0417_Mobil.mp4">▶ Mobil</a></p>'
    eksik = [ad for ad in sorted(set(MAHALLELER.values())) if not any(ad in k["mahalle"] for k in temin)]
    sayfa = """<!doctype html><html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ANTAKYA — 04:17 · Kaynak Arşivi</title><style>
body{font-family:system-ui,sans-serif;margin:0;padding:12px;background:#111;color:#eee;font-size:15px}
a{color:#8cf;word-break:break-all}.k{border-bottom:1px solid #333;padding:10px 0}video{width:100%%;max-height:240px;margin-top:6px}
.s{padding:1px 6px;border-radius:4px;background:#555}.sA{background:#2a6}.sB{background:#a82}.sC{background:#a44}.sD{background:#633}
.g{color:#aaa;font-size:12px}select{font-size:15px;margin:4px 4px 8px 0}.kut{display:grid;grid-template-columns:1fr 1fr;gap:6px}
.kut div{background:#222;padding:8px;border-radius:6px}</style>
<h2>ANTAKYA — 04:17<br><small>Kaynak arşivi ve doğrulama raporu</small></h2>
<div class="kut"><div>Toplam aday<br><b>%d</b></div><div>Temin edilen gerçek dosya<br><b>%d</b></div>
<div>Kullanılabilir süre<br><b>%.1f dk</b></div><div>Montajdaki kaynak<br><b>%d</b></div></div>
<p>Gruplar: %s</p><p>Kaynak platform: yalnızca Wikimedia Commons (açık lisans). Sosyal medya platformlarından indirme yapılmadı.</p>
<p>Görüntüsü bulunamayan bölgeler: %s</p>%s
<p>Sınıflar: A = güvenilir tarih (dosya meta verisi) + Antakya başlık/açıklamada · B = eksik doğrulama (tahmini tarih vb.) · C = belirsiz (montaj dışı) · D = yanlış/ilgisiz.
A+ otomatik verilmez: birden fazla bağımsız kanıtla elle doğrulama gerekir.</p>
<select id="g" onchange="f()"><option value="">Tüm gruplar</option>%s</select>
<select id="s" onchange="f()"><option value="">Tüm sınıflar</option><option>A</option><option>B</option><option>C</option><option>D</option></select>
<select id="t" onchange="f()"><option value="">Tüm tarihler</option><option>2023-02-06</option><option>2023-02-07</option><option>2023-02-08</option><option>2023-02-09</option></select>
<div id="l">%s</div><script>function f(){var g=document.getElementById('g').value,s=document.getElementById('s').value,t=document.getElementById('t').value;
document.querySelectorAll('.k').forEach(function(d){d.style.display=((!g||d.dataset.g==g)&&(!s||d.dataset.s==s)&&(!t||d.dataset.t==t))?'':'none'})}</script></html>""" % (
        len(kayitlar), len(temin), kullan_sure / 60, len(montajdakiler),
        ", ".join("%s: %d" % (g, n) for g, n in sorted(say.items())), e(", ".join(eksik) or "—"), final_link,
        "".join("<option>%s</option>" % e(g) for g in sorted(say)), "\n".join(satir_html))
    for ad in ("Kaynak_Arsivi.html", "Goruntu_Dogrulama_Raporu.html"):
        with open(os.path.join(R, ad), "w", encoding="utf-8") as f:
            f.write(sayfa)
    with open(os.path.join(kok, "KONTROL_PANELI.html"), "w", encoding="utf-8") as f:
        f.write(sayfa.replace('src="../', 'src="').replace('href="../', 'href="'))

    manuel = [k for k in kayitlar if k["grup"] in ("INCELE", "HATAY") or str(k.get("edinme", "")).startswith(("indirilemedi", "dosya bozuk"))]
    with open(os.path.join(R, "Manuel_Temin_Listesi.html"), "w", encoding="utf-8") as f:
        f.write('<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                '<body style="font-family:sans-serif;padding:12px"><h3>Elle incelenmesi gereken kayıtlar</h3>'
                '<p>Bu kayıtlar tarih veya konum doğrulanamadığı ya da indirilemediği için montaja girmedi. '
                'Doğrulayabildiğiniz kayıtları <code>dogrula.txt</code>, çıkarmak istediklerinizi <code>haric.txt</code> '
                'dosyasına (her satıra bir ANT- numarası) yazıp <code>python ~/antakya.py --sadece-montaj</code> çalıştırın.</p><ol>'
                + "".join('<li><b>%s</b> <a href="%s">%s</a> — %s — %s</li>' % (e(k["id"]), e(k["url_sayfa"]), e(k["baslik"]),
                                                                             e(k["neden"]), e(k.get("edinme", ""))) for k in manuel)
                + "</ol></body>")

    # sonuç raporu
    satir = ["# ANTAKYA — 04:17 · Proje Sonuç Raporu", "",
             "Oluşturma: %s (telefonda, Termux)" % dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "",
             "## Gerçekleşen adımlar (ayrı ayrı)", "",
             "| Aşama | Sayı |", "|---|---|",
             "| Kaynak bağlantısı bulundu (Commons) | %d |" % len(kayitlar),
             "| Antakya/Hatay ile ilgili aday | %d |" % sum(1 for k in kayitlar if k["grup"] != "HARIC"),
             "| Video dosyası temin edildi | %d |" % len(temin),
             "| Tarih doğrulandı (A) | %d |" % sum(1 for k in temin if k["sinif"] == "A"),
             "| Montaja eklendi | %d |" % len(montajdakiler),
             "| Final video oluşturuldu | %s |" % ("evet" if m else "HAYIR"), "",
             "Video izleme (insan gözüyle) yapılmadı: grafik içerik ve görsel tarih tutarlılığını sizin izleyerek kontrol etmeniz gerekir.",
             "", "## Erişim (telefon)", "", "```", json.dumps(telefon_erisim, ensure_ascii=False, indent=1), "```", "",
             "## Kalite kontrol", ""]
    for q in kk:
        satir.append("- **%s**: %s sn, %s MB, %s, %s/%s, kod çözme hatası: %s, 3 sn üzeri siyah: %s" % (
            q["dosya"], q["sure_sn"], q["boyut_MB"], q["cozunurluk"], q["video_codec"], q["ses_codec"],
            q["kod_cozme_hatasi"], q["3sn_uzeri_siyah_bolumler"] or "yok"))
    satir += ["", "## Müzik", "", (m or {}).get("muzik", "—"), "",
              "## Sınırlamalar", "",
              "- Kaynak yalnızca Wikimedia Commons. YouTube/TikTok/Instagram/Facebook/X görüntüleri kullanım koşulları nedeniyle indirilmedi.",
              "- Tarih ve konum, dosya meta verisi + başlık/açıklama metniyle sınıflandırıldı; gölge/hava/enkaz analizi otomatik yapılmadı.",
              "- 04:17 deprem anına ait doğrulanmış güvenlik kamerası kaydı Commons'ta bulunamadıysa bu bölüm yalnızca yazı kartıdır.",
              "- Konuşma dökümü (Whisper) telefonda yapılmadı; SRT dosyası tarih/konum/kaynak etiketlerini içerir.",
              "- Süre, bulunan gerçek görüntü miktarıyla sınırlıdır; tekrar veya yapay sahneyle uzatılmadı."]
    with open(os.path.join(R, "Proje_Sonuc_Raporu.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(satir) + "\n")
    senaryo = ["# Belgesel Senaryosu — ANTAKYA — 04:17", ""]
    if m:
        for c in m["surumler"]["Ham_Arsiv"]["cizelge"]:
            if c["tur"] == "kart":
                senaryo.append("**%s** — KART: %s" % (srt_zaman(c["baslangic"])[:8], c["metin"].replace("\n", " / ")))
            else:
                senaryo.append("%s — %s · %s · %s · %s sn · [%s](%s)" % (
                    srt_zaman(c["baslangic"])[:8], c["id"], c["konum"], tr_tarih(c["tarih"]), c["sure"], c["baslik"], c["kaynak"]))
    with open(os.path.join(R, "Belgesel_Senaryosu.md"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(senaryo) + "\n")

# ---------------------------------------------------------------- ana akış
def kullanici_listeleri(kok, kayitlar):
    def oku(ad):
        y = os.path.join(kok, ad)
        if not os.path.exists(y):
            open(y, "w").close(); return set()
        return set(re.findall(r"ANT-\d{4}", open(y, encoding="utf-8").read()))
    haric, dogrula = oku("haric.txt"), oku("dogrula.txt")
    for k in kayitlar:
        if k["id"] in haric:
            k["haric_kullanici"] = True; k["neden"] = "kullanıcı tarafından çıkarıldı"
        if k["id"] in dogrula and k["grup"] in ("INCELE", "HATAY") and k.get("edinme") == "temin edildi":
            k["grup"] = "ILK72" if k["cekim_tarihi"] and k["cekim_tarihi"] <= "2023-02-09" else "SONRAKI"
            k["sinif"] = "B"; k["konum"] = "Antakya"; k["neden"] = "kullanıcı doğruladı"

def dagit(kok, kayitlar):
    """Doğrulanmış/incelenecek/hariç klasörlerine bağlantı (kopya yerine küçük not dosyası)."""
    for k in kayitlar:
        if not k.get("dosya"):
            continue
        hedef = {"ILK72": "04_Dogrulanmis_Videolar", "ONCE": "04_Dogrulanmis_Videolar",
                 "SONRAKI": "04_Dogrulanmis_Videolar", "SONRA": "04_Dogrulanmis_Videolar",
                 "INCELE": "05_Incelenecek_Videolar", "HATAY": "05_Incelenecek_Videolar"}.get(k["grup"], "06_Haric_Tutulanlar")
        with open(os.path.join(kok, hedef, k["id"] + ".txt"), "w", encoding="utf-8") as f:
            f.write("Dosya: %s\nSınıf: %s\nNeden: %s\nKaynak: %s\n" % (k["dosya"], k["sinif"], k["neden"], k["url_sayfa"]))

def kareler(kok, kayitlar):
    d = os.path.join(kok, "07_Goruntu_Kareleri")
    for k in kayitlar:
        if k.get("edinme") != "temin edildi":
            continue
        y = os.path.join(d, k["id"] + ".jpg")
        if os.path.exists(y):
            continue
        s = k["probe"]["sure"]
        try:
            ff(["-i", os.path.join(kok, k["dosya"]), "-vf",
                "select='isnan(prev_selected_t)+gte(t-prev_selected_t,%f)',scale=320:-2,tile=3x2" % max(1, s / 6),
                "-frames:v", "1", "-q:v", "4", y])
        except Exception:
            pass

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sadece-montaj", action="store_true")
    ap.add_argument("--hatay-dahil", action="store_true")
    ap.add_argument("--test-klasor")
    ap.add_argument("--kok")
    a = ap.parse_args()
    kok = a.kok or proje_kok()
    for d in KLASORLER:
        os.makedirs(os.path.join(kok, d), exist_ok=True)
    gecici = os.path.join(os.path.expanduser("~"), ".antakya_gecici")
    shutil.rmtree(gecici, ignore_errors=True); os.makedirs(gecici)
    log("Proje klasörü:", kok)
    db = os.path.join(kok, "02_Kaynak_Veritabani", "kaynaklar.json")
    telefon_erisim = {}

    if a.test_klasor:
        kayitlar = json.load(open(os.path.join(a.test_klasor, "test_kayitlar.json"), encoding="utf-8"))
        for k in kayitlar:
            k["probe"] = ffprobe(os.path.join(kok, k["dosya"]))
    elif a.sadece_montaj and os.path.exists(db):
        kayitlar = json.load(open(db, encoding="utf-8"))
    else:
        if not erisim_denetimi(kok):
            log("Wikimedia Commons'a erişilemiyor. İnternet bağlantısını kontrol edip tekrar deneyin.")
            sys.exit(2)
        telefon_erisim = json.load(open(os.path.join(kok, "13_Raporlar", "Erisim_Denetimi_Telefon.json"), encoding="utf-8"))
        eski = {}
        if os.path.exists(db):
            for k in json.load(open(db, encoding="utf-8")):
                eski["File:" + k["baslik"]] = k["id"]
        adaylar = commons_ara(kok)
        log("Toplam benzersiz aday:", len(adaylar))
        det = detaylari_al(adaylar.keys())
        kayitlar = []
        sira = max([int(v[4:]) for v in eski.values()] + [0])
        for t in sorted(adaylar):
            if t not in det or det[t].get("missing"):
                continue
            k = siniflandir(t, det[t])
            if t in eski:
                k["id"] = eski[t]
            else:
                sira += 1; k["id"] = "ANT-%04d" % sira
            k["sorgular"] = "; ".join(adaylar[t]["sorgular"])
            kayitlar.append(k)
        kayitlar.sort(key=lambda k: k["id"])
        ozet = {}
        for k in kayitlar:
            ozet[k["grup"]] = ozet.get(k["grup"], 0) + 1
        log("Sınıflandırma:", ozet)
        dosyalari_temin_et(kok, kayitlar)
        kareler(kok, kayitlar)

    for k in kayitlar:
        if k.get("dosya"):
            k["_yol"] = os.path.join(kok, k["dosya"])
    kullanici_listeleri(kok, kayitlar)
    dagit(kok, kayitlar)
    m = montaj(kok, kayitlar, a.hatay_dahil, gecici)
    kk = []
    if m:
        for v in m["surumler"].values():
            kk.append(kalite_kontrol(v["dosya"], v["cizelge"]))
        kk.append(kalite_kontrol(m["mobil"], next(iter(m["surumler"].values()))["cizelge"]))
    for k in kayitlar:
        k.pop("_yol", None)
    raporlar(kok, kayitlar, m, kk, telefon_erisim)
    shutil.rmtree(gecici, ignore_errors=True)
    log("BİTTİ.")
    if m:
        for q in kk:
            log("  %s: %.1f dk, %s MB" % (q["dosya"], q["sure_sn"] / 60, q["boyut_MB"]))
        log("Videolar:", os.path.join(kok, "12_Final"))
    else:
        log("Final video üretilmedi — ayrıntılar: 13_Raporlar/Proje_Sonuc_Raporu.md")
    log("Kontrol paneli:", os.path.join(kok, "KONTROL_PANELI.html"))

if __name__ == "__main__":
    main()
