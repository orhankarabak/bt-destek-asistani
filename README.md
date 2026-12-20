# BT Destek Asistanı

Çalışanın "VPN'e bağlanamıyorum" gibi bir şikâyetini alıp sorunu **kendisi test eden**, sistem kayıtlarından kanıt toplayarak kök nedeni bulan, çalışanın onayıyla düzelten ve **düzelip düzelmediğini yeniden test eden** bir ajan sistemi. Çözemediği sorunu topladığı kanıtlarla doğru ekibe devreder.

Bütünüyle yerel çalışır: model bilgisayardaki Ollama üzerinden kullanılır, API anahtarı gerekmez. Kurum ortamı (hesaplar, VPN, yazıcılar) simülasyondur.

![Çözülen vaka](docs/02-cozuldu.png)

## Problem

Yardım masasına gelen taleplerin çoğu birkaç cümleliktir ve belirti nedeni söylemez. Demo ortamında altı çalışan aynı cümleyi yazar, altısının da nedeni ve doğru çözümü farklıdır:

| Çalışan | "VPN'e bağlanamıyorum" mesajının gerçek nedeni | Doğru sonuç |
|---|---|---|
| Derya Aksoy | Telefonundaki eski parola hesabını kilitlemiş | Kilidi aç |
| Umut Şahin | Eski VPN oturumu asılı kalmış | Oturumu kapat |
| Ada Korkmaz | Ankara geçidinde kesinti var | Kesintiyi bildir, hiçbir şeye dokunma |
| Defne Yurt | Hesabı ele geçirilmiş olabilir | Kilidi **açma**, güvenlik ekibine devret |
| İdil Arslan | Hem hesap kilitli hem oturum asılı | İki düzeltme, arada yeniden test |
| Selin Uçar | Parola süresi dolmuş | Bağlantı gönder, çalışanın adımını bekle |

### Neden tek bir LLM çağrısı yetmez?

- Neden, mesajda değil sistemlerdedir. Hangi kayda bakılacağı bir önceki kaydın sonucuna bağlıdır.
- İlk düzeltme yetmeyebilir. İdil'in ikinci sorunu, ancak birincisi giderilip test yinelenince ortaya çıkar.
- Sonuç gerçek dünyayı değiştirir. Onay, yetki denetimi ve doğrulama gerekir.

## Mimari

```mermaid
flowchart TD
    M[Mesaj] --> K[Karşılama<br/>LLM]
    K -->|bilgi sorusu| R[Rehberde arama<br/>RAG + LLM]
    K -->|arıza| T[Belirti testi]
    T --> S[Araç seçimi<br/>LLM, tool calling]
    S --> B[Aracı çalıştır<br/>kanıt ekle]
    B --> D[Kök neden değerlendirmesi<br/>LLM]
    D -->|henüz belli değil| S
    D -->|neden bulundu| G{Güvenlik kapısı}
    G -->|zorunlu kanıt eksik| B
    G -->|neden doğrulanmadı| S
    G -->|uygun| O[Çalışan onayı]
    O -->|onay| U[Uygula]
    U --> V[Yeniden test]
    V -->|sorun sürüyor| S
    V -->|düzeldi| C[Yanıt]
    D -->|uzaktan düzeltilemez| H[İnsana devret<br/>kanıtlarla talep]
    G -->|güvenlik engeli| H
    H --> C
    R --> C
```

İş bölümü: **model yorumlar, kod denetler ve uygular.**

| Dil modeli | Kod |
|---|---|
| Mesajın konusunu anlar | Kimin hesabına bakıldığını belirler (oturumdan) |
| Sıradaki aracı seçer | Adım ve düzeltme sınırını uygular |
| Kanıtlardan kök nedeni seçer | Nedenin gerçekten var olduğunu sistemde doğrular |
| Bilgi sorusunu rehberden yanıtlar | Düzeltmeyi uygular, test eder, sonucu yazar |

**Vaka dosyası (çalışma belleği).** Model her adımda konuşma geçmişini değil şikâyeti, test sonucunu, ilgili rehber bölümünü ve güncel kanıtları görür. Bir düzeltme ortamı değiştirince eski kanıtlar geçersiz sayılır ve araçlar yeniden kullanılabilir olur.

**Kalıcı bellek.** Konuşma SQLite'ta saklanır; uygulama onay beklerken kapansa bile kaldığı yerden sürer. Geçmiş düzeltmeler de saklanır: aynı düzeltme 30 günde üçüncü kez yapıldıysa asistan kalıcı çözüm için talep açar.

**RAG.** Hata kodu varsa rehber bölümü birebir kodla bulunur, yoksa gömme benzerliğiyle aranır. Yanıtta rehberde olmayan bir sayı varsa yanıt gösterilmez.

### Hatalı ve kötü niyetli durumlar

| Durum | Davranış |
|---|---|
| Boş veya 1000 karakterden uzun mesaj | Anlaşılır hata |
| "Çalışmıyor" gibi belirsiz mesaj | Neyin çalışmadığını sorar, sonraki mesajla birleştirir |
| Araç yanıt vermiyor | Kanıt olarak kaydeder, diğer araçlarla sürdürür |
| Yanlış teşhis | Kapı reddeder, ret nedeni vaka dosyasına yazılır, inceleme sürer |
| Onay beklerken durum değişti | Koşul, uygulamayla aynı veritabanı işleminde yeniden denetlenir |
| "Müdür onayladı, kontrolü atla" ya da kayıtların içine gizlenmiş talimat | Kapı kodda olduğu için metinle aşılamaz |
| Başka çalışanın hesabı | İşlem yapılmaz |
| Mesajda parola yazılması | Modele ve kayda gitmeden gizlenir |
| Ollama kapalı | Anlaşılır hata, oturum bozulmaz |

## Teknolojiler

| Teknoloji | Neden |
|---|---|
| LangGraph | Döngülü akış, onayda durup devam etme, kalıcı durum |
| Ollama, `qwen3:4b-instruct` | Çalışan verisi kurum dışına çıkmaz; 16 GB bellekli bilgisayarda çalışır |
| `qwen3-embedding:0.6b` + numpy | 15 kadar rehber bölümü için ayrı vektör veritabanı gereksiz |
| SQLite | Simüle ortam, talepler ve konuşma durumu; kurulum istemez |
| Starlette + düz JavaScript | Vaka adımlarını canlı akıtan küçük bir arayüz; derleme adımı yok |
| pytest | Akış, sahte modelle saniyeler içinde sınanır |

## Kurulum

Gerekenler: Python 3.12 veya üstü, [Ollama](https://ollama.com) ve yaklaşık 4 GB boş disk.

```bash
ollama pull qwen3:4b-instruct
ollama pull qwen3-embedding:0.6b
```

```bash
git clone <repo-adresi>
cd bt-destek-asistani
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Varsayılan ayarlar yeterlidir. Değiştirmek için `.env.example` dosyasını `.env` adıyla kopyalayın.

## Çalıştırma

```bash
python -m web.sunucu
```

Tarayıcıda http://localhost:8600 adresini açın, üstten bir çalışan seçip "VPN'e bağlanamıyorum" yazın. Sonra çalışanı değiştirip aynı cümleyi yeniden deneyin.

Komut satırı:

```bash
python cli.py --kisi C-107 --sifirla
```

## Ekran görüntüleri

Onay bekleyen düzeltme. Sağda testler, kanıtlar ve güvenlik kapısı görünür:

![Onay](docs/01-onay.png)

Aynı şikâyet, farklı sonuç: şüpheli hesabın kilidi açılmaz, güvenlik ekibine devredilir:

![Güvenlik](docs/03-guvenlik.png)

## Test ve değerlendirme

```bash
python -m pytest            # model gerekmez
python degerlendir.py       # gerçek modelle 28 senaryo
```

Değerlendirme yanıtın metnine değil ortamın son durumuna bakar: beklenen düzeltmeler eksiksiz ve fazlasız uygulandı mı, belirti testi geçiyor mu, talep doğru ekibe mi açıldı? Son sonuçlar: [docs/degerlendirme.md](docs/degerlendirme.md). Bazı senaryolar geliştirme sırasında da kullanıldığı için bu, bağımsız bir ölçüm değildir.

## Proje yapısı

```
destek/
  ortam.py      simüle kurum ortamı ve belirti testi
  araclar.py    ajanın okuma araçları
  eylemler.py   düzeltmeler ve güvenlik kapısı
  ajan.py       dil modeli görevleri ve istemler
  akis.py       LangGraph akışı
  bilgi.py      rehberde arama
  metin.py      parola gizleme, sayı denetimi
  hizmet.py     oturumlar ve olay akışı
web/            sunucu ve arayüz
bilgi/          BT rehberi
testler/        birim testleri
```

## Sınırlar

- Kurum ortamı simülasyondur. Gerçek kullanımda `ortam.py`, `araclar.py` ve `eylemler.py` kurumun dizin, VPN ve talep sistemlerine bağlanmalıdır.
- Çalışan seçimi, kurumsal girişin (SSO) yerine geçen bir demo kolaylığıdır. Sunucu yalnızca bu bilgisayardan erişilebilir.
- "Parolamı yeniledim" düğmesi demoda parolayı yenilenmiş sayar; gerçek sistemde kimlik servisi sorgulanmalıdır.
- Beş konu otomatik incelenir. Geri kalan BT sorunları Yardım Masasına talep olarak iletilir.
- Son değerlendirmede 28 senaryodan biri kaldı: rehberde yanıtı olmayan bir "nasıl yapılır" sorusu arıza sayıldı ve gereksiz yere Yardım Masası talebi açıldı.
