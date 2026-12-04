# ANTAKYA — 04:17 · Telefonda Kurulum (Samsung Galaxy S25 Ultra)

Belgesel tamamen telefonunuzda, Termux içinde üretilir. Bilgisayar gerekmez.

## 1. Termux'u kurun (bir kez)
- **F-Droid** üzerinden Termux'u kurun: https://f-droid.org/packages/com.termux/
- Play Store'daki Termux sürümü eski ve desteklenmiyor, onu kullanmayın.

## 2. Tek komut
Termux'u açın. Aşağıdaki satırı yapıştırıp Enter'a basın:

```
curl -fsSLo kur.sh https://raw.githubusercontent.com/ozanaydingunes/Irrismart/ccr-79ebfe25-q42i0a/antakya_0417/kur.sh && bash kur.sh
```

- Depolama izni penceresi açılırsa **İzin ver** deyin.
- Kurulum sırasında soru sorulursa **Enter**'a basın.
- İşlem sürerken Wi-Fi açık kalsın ve telefon şarjda olsun.
- Termux'u kapatmayın; arka plana almanız sorun değil.
- Süre, bulunan video sayısına bağlı olarak 20–60 dakika sürebilir.

## 3. Sonuç
Dosyalar **İndirilenler / ANTAKYA_0417** klasörüne yazılır:

- `12_Final/ANTAKYA_0417_Ham_Arsiv_1080p.mp4`: müziksiz, yalnızca gerçek görüntü ve gerçek sesler.
- `12_Final/ANTAKYA_0417_Sinematik_1080p.mp4`: yalnızca yazı kartlarında açık lisanslı müzik var.
- `12_Final/ANTAKYA_0417_Mobil.mp4`: 720p, küçük boyutlu sürüm.
- `KONTROL_PANELI.html`: kaynaklar, ön izlemeler ve filtreler (Dosyalarım uygulamasıyla açın).
- `13_Raporlar/`: kaynak arşivi (csv/xlsx/html), telif listesi, sonuç raporu ve senaryo.

## 4. İzledikten sonra düzeltme (isteğe bağlı)
- **Görüntü çıkarmak için:** `ANTAKYA_0417/haric.txt` dosyasına kayıt numarasını yazın (ör. `ANT-0012`). Grafik, yanlış veya tekrar eden görüntüler için kullanın.
- **Elle doğruladığınız görüntüyü eklemek için:** `dogrula.txt` dosyasına kayıt numarasını yazın. Bu dosya "İncelenecek" listesindeki kayıtlar içindir.
- **Kendi müziğinizi kullanmak için:** `09_Muzik/` klasörüne bir mp3 koyun.

Sonra yalnızca montajı yenileyin:
```
python ~/antakya.py --sadece-montaj
```
İlçesi belirtilmemiş "Hatay" görüntülerini de etiketli olarak eklemek için: `python ~/antakya.py --sadece-montaj --hatay-dahil`

## Ne yapar, ne yapmaz
- **Kaynak:** Yalnızca Wikimedia Commons kullanılır. Oradaki dosyaların hepsi açık lisanslı veya kamu malıdır. Yazar ve lisans bilgisi videoda ve jenerikte gösterilir.
- **İndirilmeyenler:** YouTube, TikTok, Instagram, Facebook ve X'ten indirme yapılmaz, çünkü bu platformların kullanım koşulları izin vermiyor.
- **Etiketler:** Tarih ve konum etiketleri dosya meta verisinden ve başlık ile açıklama metninden çıkarılır. Defne, İskenderun ve diğer ilçeler Antakya olarak etiketlenmez.
- **Yapılmayanlar:** Yapay görüntü veya ses eklenmez. Süre tekrar eden görüntülerle uzatılmaz.
- **Süre:** Belgeselin uzunluğu, Commons'ta bulunan gerçek görüntü miktarı kadardır.
