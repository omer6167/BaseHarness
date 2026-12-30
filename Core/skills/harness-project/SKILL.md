---
name: harness-project
description: Harness projesinde kaldığımız yeri bulma, durum karşılaştırma, oturum devri ve proje bağlama.
---

Proje kurallarını ve kullanıcı verisini koru. Ürün kararını kullanıcı verir. Yöntemi sen seç. Geçmiş kayıtları kendi gözlemlerinden ayır.

## Nereden başlamalı?

- **Bağımsız inceleme** istendiyse önceki sonuçları açma. Takip edilen soru için `harness security --question G1 --env "Örnek ortam"` kullan. Konuyu ve ortamı göreve uyarla. Kendi görüşünü oluşturmadan özet, karar, kanıt geçmişi veya eski rapor okuma. Sonucu zaten gördüysen belirt.
- **Normal devamda** proje kökünde ilk bilgi kaynağın `harness resume --brief` olsun. Güncel özet zaten geldiyse tekrar isteme. Başlarken tüm `.harness` içeriğini, Git geçmişini ve belgeleri topluca okuma. Güncel işin kaynağı projenin durum belgesidir (STATUS.md veya DURUM.md).
- **Ne zaman derinleşmeli?** Özet soruyu yanıtlıyorsa orada dur. Eksik veya çelişkili bilgi, sürüm ya da ortam farkı, değişmiş kod, yeni bir risk veya doğrulama talebi varsa ilgili noktayı kendin araştır. Tahmin yürütmeden önce gereken kanıtı, kodu, belgeyi veya Git farkını seç. Örneğin değişmiş bir dosyaya eski test sonucunu doğrudan uygulama. Gerekirse kapsamı genişlet ve bunun nedenini kısaca belirt. Testlerde kullanıcının izin sınırlarını koru.
- **Yerel komut çalışmıyorsa** kısıtı belirt. İzinli yerel erişim varsa `.harness/project.json` içindeki ilgili belge yolunu kullan. Erişim sorununu aşmak için veritabanını, projeyi veya özel kayıtları buluta kopyalama.

## İhtiyaca göre başvur

- Güvenlik durumu için `harness decision`. İkinci görüş varsayılan olarak isteğe bağlı. Kullanıcı açıkça karar vermedikçe seçim veya tercih kaydetme. Teknik doğrulama yayın izni vermez.
- Git uyarısında `harness sync --status` ile son kontrolü gör. Zaman aşımında yalnız yetkili eşitleme görevinde `harness sync --apply` ile yeniden dene. Kullanıcının değişikliklerini koru.
- Kalıcı değişiklikte DURUM’u yenile. `harness budget` yalnız uyarır. Gerekirse `harness verify-plan dosya.ts` ile doğrulama önerisi al. Denenmeyeni belirt.
- Tek madde için `harness resume --id G5`, ayrıntılı kanıt için `harness evidence --id G5`. Sürümü ve ortamı karşılaştır.
- Belirli bir bölüm için `harness resume --doc plan --heading "Pilot"`. Tam devir gerekirse `harness resume --json`.
- Yerel özet için `harness checkpoint --done "İş" --next "Sıradaki" --verified "Kanıt ve sınırı"`. Paylaşılabilir devir istenirse aynı alanlarla `harness handoff` kullan. İkisini tekrarlama. Sırları ve kişisel verileri dışarıda tut.
- İstenirse mevcut projeyi `harness import .` ile bağla, yeni projeyi `harness init .` ile hazırla. Git ve yayın ayrı kararlardır.
