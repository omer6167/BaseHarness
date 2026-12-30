# ![BaseHarness — Nerede kaldım, sırada ne var?](docs/cover-tr.png)

BaseHarness, kod yazan ajanların için bilgisayarında ortak bir çalışma alanı oluşturur. Paneli açtığında her projede son yapılan işi, sıradaki adımı ve yol haritasındaki ilerlemeyi görürsün. Ajan değiştirsen de kuralların, notların, kaynakların ve becerilerin bir arada kalır.

[English](README.md) · [Hızlı başlangıç](#hızlı-başlangıç) · [13 saniyelik tur](#panel-turu) · [Ajan bağlama](Agents/README.md) · [Yol haritası](ROADMAP.md) · [Maskot](#maskotu-değiştir)

[![BaseHarness panelinde Bahçe günlüğü, Patika haritası ve Tarif kutusu projelerinin ilerlemesi ve sıradaki işleri](docs/overview-tr.png)](docs/overview-tr.png)

*Bahçe günlüğünde aylık görünüm hazır. Yol haritasındaki 10 işten 7’si bitti. Sırada artık yıllarda şubatı test etmek var.*

## Hızlı başlangıç

Python 3.10 veya daha yenisi gerekir. [Ayrıntılı kurulum](SETUP.md)

1. **Use this template** düğmesine bas veya depoyu özel bir klasöre indir. Klasöre istediğin adı verebilirsin.
2. Windows'ta **Setup.cmd** dosyasını çalıştır. Python denetlenir, bu kopyaya kimlik atanır ve panel açılır. Sonraki açılışlarda **Panel.cmd** yeterlidir. Linux için [SETUP.md](SETUP.md) dosyasını izle.
3. **Kayıt ekle** ile ilk kuralını yaz. Örneğin “Kod değiştiğinde ilgili testleri çalıştır.”
4. **Projeler** bölümünde Git deposu olan bir projeni bağla. Onaylamadan önce ne ekleneceğini görürsün.
5. [Ajanını bağla](Agents/README.md). Bunun için talimat dosyasına tek bir blok yapıştırman yeterli. Bu adım olmadan ajan ortak kurallarını okumaz.

Panel tarayıcının dilini kullanır. Sol alttan değiştirebilirsin.

## Panel turu

Üç kurgusal projeyi incelemek için karşılama kartında veya **Ayarlar** bölümünde **Örnek verileri göster** seçeneğini kullan. Örnekler salt okunur. **Örnekten çık** ile kendi çalışma alanına dönersin.

**Patika haritası** projesini bu sekmede sabitle. Kartlardan tabloya geçip projeleri karşılaştır, ardından çalışma günlüğünü aç. Rota testini yeniden bulmak için `/` tuşuna basıp `500` yaz.

[![Proje sabitleme, tabloya geçiş, çalışma günlüğü ve aramayı gösteren 13 saniyelik tur](docs/tour-tr.gif)](docs/tour-tr.gif)

### Çalışma günlüğü ve dar ekran

<table>
  <tr>
    <td width="75%"><a href="docs/journal-tr.png"><img src="docs/journal-tr.png" alt="Çalışma günlüğünde durum güncellemeleri ve yerel Claude ve Codex kayıtları zaman sırasıyla görünüyor."></a></td>
    <td width="25%"><a href="docs/phone-tr.png"><img src="docs/phone-tr.png" alt="390 piksel genişlikte aynı proje kartları tek sütunda."></a></td>
  </tr>
</table>

Günlükte durum güncellemelerini, devirleri ve yerel oturum kayıtlarını birlikte görürsün. Otomatik kayıt bir değişiklik algılandığını gösterir. Test sonuçlarını ayrıca kontrol et. Dar ekranda sıradaki iş en üstte kalır.

Görsellerdeki projeler kurgusal. Yeni kopya boş başlar. Arayüz saf HTML, CSS ve JavaScript ile çalışır. Sunucu yalnızca Python standart kütüphanesini kullanır.

## Maskotu değiştir

[Dashboard/mascot](Dashboard/mascot) klasörünü aç. Değiştirmek istediğin PNG’nin yerine kendi görselini aynı dosya adıyla kaydet ve sayfayı yenile. Her yerde tek bir maskot kullanmak istersen aynı görseli altı farklı adla kaydedebilirsin.

En iyi sonuç için arka planı şeffaf, kare bir PNG kullan. Varsayılan görseller 320 × 320 piksel. Her dosya 2 MB’tan küçük olsun. Panel, görselin oranını korur.

<table>
  <tr>
    <td align="center" width="33%"><img src="Dashboard/mascot/wave.png" width="104" alt="Karşılama"><br><code>wave.png</code><br>Karşılama</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/work.png" width="104" alt="Devam eden iş"><br><code>work.png</code><br>Devam eden iş</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/read.png" width="104" alt="Kütüphane"><br><code>read.png</code><br>Kütüphane</td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="Dashboard/mascot/guard.png" width="104" alt="Ayarlar"><br><code>guard.png</code><br>Ayarlar</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/done.png" width="104" alt="Tamamlanan iş"><br><code>done.png</code><br>Tamamlanan iş</td>
    <td align="center" width="33%"><img src="Dashboard/mascot/rest.png" width="104" alt="Boş liste"><br><code>rest.png</code><br>Boş liste</td>
  </tr>
</table>

## Nasıl çalışır?

```mermaid
flowchart LR
    You([Sen]) -->|kural ve not yazarsın| W[(BaseHarness<br/>bilgisayarında)]
    P[Projelerin<br/>STATUS.md · ROADMAP.md] -->|sıradaki adım ve ilerleme| W
    W -->|kurallar ve sıradaki adım| A[Herhangi bir ajan<br/>Claude Code · Codex · diğerleri]
    A -->|çalışır ve durumu günceller| P
```

Tekrarlayan mekanik iş yazılımındır. Muhakeme gerektiren iş yapay zekânındır. Ürün kararları senindir.

## Bağlanan projede ne olur?

BaseHarness projende zaten olan belgeleri okur. `AGENTS.md`, `ROADMAP.md`, `ARCHITECTURE.md` ile `STATUS.md` veya `DURUM.md` adlı durum dosyasını tanır.

Sıradaki adım, durum dosyasında **Sıradaki iş** veya **Next** gibi bir başlığın altındaki ilk açık maddedir.

~~~markdown
# Durum

## Son iş
- Takvime aylık görünüm eklendi.

## Sıradaki iş
1. Artık yıllarda şubatı test et.
~~~

Bağlama işlemi mevcut proje belgelerini korur. Projene bir `.harness` klasörü ve Claude Code ile Codex için yerel oturum ayarları ekler. Commit veya push yapmaz.

## Klasörler

| Klasör | Kullanım |
| --- | --- |
| [Instructions](Instructions/README.md) | Ajanların izlemesini istediğin kurallar |
| [Memory](Memory/README.md) | Projeler arasında geçerli tercihler ve deneyimler |
| [Resources](Resources/README.md) | Yeniden bulmak istediğin bağlantı ve kaynaklar |
| [Skills](Skills/README.md) | Kendi beceri paketlerin |
| [Projects](Projects/README.md) | Proje bağlantıları ve bu cihaza ait kayıtlar |
| [Agents](Agents/README.md) | Ajanlarını nasıl bağlayacağın |
| [Settings](Settings/README.md) | Bu kopyanın kimliği ve ayarları |
| Core | Komutlar, denetimler ve iki temel beceri |
| Dashboard | Yerel web arayüzü |

Kısa bir [kurgusal örnek](Examples/README.md) parçaların birlikte nasıl çalıştığını gösterir. Klasör açıklamaları ve kurulum belgesi şimdilik İngilizcedir.

## Durum

Erken aşamada. Panel Türkçe ve İngilizce. Komut satırı mesajları ve iki temel beceri şimdilik yalnız Türkçe, çevirileri [yol haritasında](ROADMAP.md). Windows 11 üzerinde geliştiriliyor. İlk sürümün testleri Linux'ta da geçti. macOS denenmedi.

## Gizlilik

BaseHarness kayıtlarını bilgisayarında tutar. Panel yalnız 127.0.0.1 adresini dinler. Aynı bilgisayardaki diğer programlara karşı koruma sağlamaz.

Bir ajanı bağladığında okuduğu metinler o ajanın model sağlayıcısına gidebilir. Buraya şifre, anahtar veya müşteri verisi yazma. Anahtar sözcük filtreleri bazı hataları yakalar, hepsini değil.

Kendi kayıtlarını eklediğin kopya kişiseldir. Özel tut.

## Geri bildirim

Issue açabilirsin. Özellikle anlaşılmayan adımlar, gizlilik sorunları ve ajanı gereksiz kısıtlayan kurallar hakkında yazman işe yarar.

## Lisans

Kaynak kodu herkese açık. Lisans ticari kullanımı sınırlar. [PolyForm Noncommercial 1.0.0](LICENSE.md) koşullarıyla, ticari olmayan amaçlarla kullanabilir, değiştirebilir ve paylaşabilirsin. Ticari kullanım için önce bir issue açıp sor.
