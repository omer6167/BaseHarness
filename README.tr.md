# BaseHarness

[English](README.md)

Projelerine kaldığın yerden devam et. Çalışma kurallarını, deneyimlerini, kaynaklarını ve ajan becerilerini kendi bilgisayarında yönet.

**Tek klasör · Python 3.10+ · Windows başlatıcıları · Yerel Dashboard**

Bu açık sürüm yeni. Windows 11 üzerinde geliştiriliyor, testler Linux'ta da geçiyor. macOS denenmedi. Panel Türkçe ve İngilizce, sol alttan değiştirebilirsin.

## İlk beş dakika

1. Klasöre istediğin adı ver. Yazma iznin olan özel bir konumda tut.
2. Windows'ta **Setup.cmd** dosyasını çalıştır. Python denetlenir, bu kopyaya yeni bir kimlik atanır ve yerel panel açılır. Daha sonra **Panel.cmd** yeterlidir.
3. **Kayıt ekle** ile bir talimat oluştur. Örneğin “Kod değiştiğinde ilgili testleri çalıştır.” Sonra sonucu Talimatlar bölümünde aç.
4. **Kaynaklar** bölümüne bir bağlantı ekle. Hangi durumda işine yarayacağını ve birkaç etiketi yaz.
5. **Projeler** bölümünde Git deposu olan bir projeni bağla. Onaylamadan önce ne ekleneceğini görürsün.

İlk kurulumda kişisel kayıtlar ve proje listesi boştur. Kişisel öğrenme, etkinlik kaydı ve Dashboard'un yerel ajan taraması kapalıdır. Başlatıcılar ajan yapılandırması kurmaz ve Git işlemi yapmaz.

## Neyi nereye koyacağım?

| Klasör | Kullanım |
| --- | --- |
| [Instructions](Instructions/README.md) | Ajanların çalışırken izlemesini istediğin kurallar |
| [Memory](Memory/README.md) | Kişisel tercihler ve genellenebilir deneyimler |
| [Resources](Resources/README.md) | İhtiyaç anında bulmak istediğin kaynaklar |
| [Skills](Skills/README.md) | Kendi beceri paketlerin |
| [Projects](Projects/README.md) | Proje bağlantıları ve cihaza ait kayıtlar |
| [Agents](Agents/README.md) | Codex ve Claude için isteğe bağlı bağlantı |
| [Settings](Settings/README.md) | Bu kopyanın kimliği ve ayarları |
| Core | Komutlar, denetimler ve iki temel beceri |
| Dashboard | Yerel web arayüzü |

## Kullanım örneği

Bir projeyi kapatırken tamamlanan işi, sıradaki adımı ve neyi doğruladığını kaydet. Sonraki oturumda kısa özeti al. [Kurgusal senaryo](Examples/README.md) bu akışı gösterir.

## Gizlilik

Kendi kayıtlarını eklediğin kopya kişisel çalışma alanına dönüşür. Klasörü topluca paylaşma. Dosyalar düz metin veya yerel SQLite biçiminde saklanır. Dashboard yerel ağ dışına açılmaz, yalnızca aynı bilgisayardaki 127.0.0.1 adresinde çalışır. Aynı bilgisayardaki diğer süreçlere karşı kullanıcı doğrulaması sağlamaz. Güvendiğin cihazlarda kullan.

Hassas bilgileri modele, komut satırına veya kayıt alanına aktarma. Bir ajanı bağladığında okuduğu metinler kullandığın model hizmetine gidebilir. Anahtar sözcük filtreleri tam koruma sağlamaz.

[Kurulum ve kullanım](SETUP.md) · [Yol haritası](ROADMAP.md)

## Lisans

Kaynak kodu herkese açık, ama açık kaynak lisanslı değil. [PolyForm Noncommercial 1.0.0](LICENSE.md) koşullarıyla, ticari olmayan amaçlarla kullanabilir, değiştirebilir ve paylaşabilirsin. Ticari kullanım için önce bir issue açıp sor.
