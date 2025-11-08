# 🎬 YouTube Video Özetleme Uygulaması

FastAPI ile geliştirilmiş modern bir YouTube video özetleme uygulaması. YouTube video linkini gir, Google Gemini AI ile otomatik özet oluştur!

## ✨ Özellikler

- 🎥 YouTube video transkriptlerini otomatik çıkarma (çoklu yöntem desteği)
- 🤖 Google Gemini AI ile akıllı ve akıcı özetleme
- 🎨 Modern, responsive ve koyu tema arayüz
- ⚡ Hızlı ve verimli FastAPI backend
- 📋 Özet kopyalama özelliği
- 🖼️ Video thumbnail ve bilgileri gösterimi
- 🌍 Çoklu dil desteği (Türkçe öncelikli)
- 📦 Büyük videolar için akıllı chunking sistemi

## 🚀 Kurulum

### 1. Gereksinimler

- Python 3.8 veya üzeri
- Google Gemini API anahtarı ([Ücretsiz alabilirsiniz](https://aistudio.google.com/app/apikey))

### 2. Projeyi Kurma

```bash
# Repository'yi klonlayın
git clone <repository-url>
cd GetSummaryAbputVideo

# Sanal ortam oluştur (önerilir)
python -m venv .venv

# Sanal ortamı aktifleştir
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# Bağımlılıkları yükle
pip install -r requirements.txt
```

### 3. Gemini API Key Ayarlama

Proje kök dizininde `.env` dosyası oluşturun:

```env
GEMINI_API_KEY=your_gemini_api_key_here
```

**Not:** Gemini API ücretsizdir ve güçlü token limitine sahiptir (~1M token).

### 4. Uygulamayı Çalıştırma

```bash
# FastAPI sunucusunu başlat
python main.py

# veya uvicorn ile
uvicorn main:app --reload
```

Tarayıcınızda `http://localhost:8000` adresine gidin.

## 📖 Kullanım

1. Uygulamayı açın
2. YouTube video linkini input alanına yapıştırın
3. "Özetle" butonuna tıklayın
4. Video bilgileri (thumbnail, başlık) görüntülenecek
5. AI'ın oluşturduğu akıcı özeti görüntüleyin
6. İsterseniz özeti kopyalayın (sağ üstteki ikon)

## 🛠️ Teknolojiler

- **Backend**: FastAPI, Python
- **Frontend**: HTML5, CSS3, Vanilla JavaScript
- **YouTube Transcript**: youtube-transcript-api, yt-dlp
- **AI**: Google Gemini 2.5 Flash (ücretsiz, güçlü)
- **Server**: Uvicorn

## 📝 API Endpoints

- `GET /` - Ana sayfa
- `POST /api/get-transcript` - Video transkriptini al
- `POST /api/get-summary` - Video özetini oluştur

## 🏗️ Mimari

### Transcript Alma Stratejisi
1. **Birincil**: `youtube-transcript-api` - Hızlı ve güvenilir
2. **Alternatif**: `yt-dlp` - Daha fazla dil desteği ve fallback

### Özetleme Stratejisi
- **Küçük videolar**: Tek seferde özetleme
- **Büyük videolar**: Akıllı chunking → Parça özetleme → Final birleştirme
- **Token yönetimi**: Gemini'nin yüksek limiti sayesinde sorunsuz çalışma

## 🔧 Geliştirme

Proje yapısı:

```
GetSummaryAbputVideo/
├── main.py              # FastAPI uygulaması
├── requirements.txt     # Python bağımlılıkları
├── .env                # Ortam değişkenleri (kendiniz oluşturun)
├── .gitignore          # Git ignore dosyası
├── static/
│   ├── index.html      # Ana sayfa
│   ├── style.css       # Stil dosyası (Fenerbahçe teması)
│   └── script.js       # Frontend JavaScript
└── README.md           # Bu dosya
```

## ⚠️ Notlar

- Bazı videolarda transkript bulunmayabilir (video sahibi tarafından kapatılmış olabilir)
- Gemini API ücretsizdir ancak rate limit'leri olabilir
- Video linki geçerli bir YouTube URL formatında olmalıdır
- Uzun videolar otomatik olarak parçalara bölünerek işlenir

## 🎯 Özellikler ve İyileştirmeler

- ✅ Çoklu transcript alma yöntemleri
- ✅ Akıllı chunking sistemi (büyük videolar için)
- ✅ Çoklu dil desteği
- ✅ Video bilgileri gösterimi
- ✅ Modern ve responsive UI
- ✅ Hata toleransı ve fallback mekanizmaları
- ✅ Temiz ve akıcı özet formatı

## 📄 Lisans

Bu proje eğitim amaçlı geliştirilmiştir.

