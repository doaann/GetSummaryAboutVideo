from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound, VideoUnavailable
import google.generativeai as genai
import os
from dotenv import load_dotenv
import re
import yt_dlp
import requests
import tempfile
import shutil

load_dotenv()

app = FastAPI(title="YouTube Video Özetleme", version="1.0.0")

# AI API key kontrolü - Gemini
gemini_api_key = os.getenv("GEMINI_API_KEY")

# AI Client ayarlama - Google Gemini
ai_client = None

if gemini_api_key:
    try:
        genai.configure(api_key=gemini_api_key)
        # Güncel model: gemini-2.5-flash (en hızlı ve güçlü)
        ai_client = genai.GenerativeModel('gemini-2.5-flash')
        print("✓ Google Gemini API aktif (gemini-2.5-flash, ücretsiz, güçlü)")
    except Exception as e:
        print(f"Gemini API hatası (gemini-2.5-flash): {e}")
        # Alternatif model dene
        try:
            ai_client = genai.GenerativeModel('gemini-2.0-flash')
            print("✓ Google Gemini API aktif (gemini-2.0-flash modeli)")
        except Exception as e2:
            print(f"Gemini API hatası (gemini-2.0-flash): {e2}")
            # Son çare: gemini-flash-latest
            try:
                ai_client = genai.GenerativeModel('gemini-flash-latest')
                print("✓ Google Gemini API aktif (gemini-flash-latest modeli)")
            except Exception as e3:
                print(f"Gemini API hatası (gemini-flash-latest): {e3}")
                ai_client = None

if not ai_client:
    print("UYARI: GEMINI_API_KEY tanımlı değil!")
    print("Lütfen .env dosyasına GEMINI_API_KEY ekleyin: https://aistudio.google.com/app/apikey")

# Static dosyalar için klasör
app.mount("/static", StaticFiles(directory="static"), name="static")


class VideoRequest(BaseModel):
    url: str


class TranscriptResponse(BaseModel):
    transcript: str
    success: bool
    message: str


class SummaryResponse(BaseModel):
    summary: str
    success: bool
    message: str


def extract_video_id(url: str) -> str:
    """YouTube URL'den video ID'sini çıkarır"""
    patterns = [
        r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
        r'(?:embed\/)([0-9A-Za-z_-]{11})',
        r'(?:watch\?v=)([0-9A-Za-z_-]{11})',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    
    raise ValueError("Geçersiz YouTube URL formatı")


def get_transcript_with_ytdlp(video_url: str) -> str:
    """yt-dlp ile transkript almayı dener (alternatif yöntem)"""
    temp_dir = None
    transcript_result = None
    
    try:
        # Video bilgilerini al ve mevcut subtitle'ları kontrol et
        ydl_opts_info = {
            'skip_download': True,
            'quiet': True,
            'writesubtitles': False,
            'writeautomaticsub': False,
        }
        
        info = None
        all_available_langs = []
        
        with yt_dlp.YoutubeDL(ydl_opts_info) as ydl:
            try:
                info = ydl.extract_info(video_url, download=False)
                subtitles = info.get('subtitles', {})
                auto_captions = info.get('automatic_captions', {})
                
                # Tüm mevcut dilleri topla
                all_available_langs = list(set(list(subtitles.keys()) + list(auto_captions.keys())))
                print(f"Mevcut subtitle dilleri: {all_available_langs}")
                
                if not all_available_langs:
                    print("Hiç subtitle bulunamadı")
                    return None
            except Exception as e:
                print(f"Video bilgisi alınamadı: {str(e)}")
                return None
        
        # Subtitle'ları indir ve parse et
        temp_dir = tempfile.mkdtemp()
        
        # Öncelik sırası: tr, en, sonra diğer tüm diller
        lang_priority = ['tr', 'en']
        # Öncelikli olmayan dilleri ekle
        for lang in all_available_langs:
            if lang not in lang_priority:
                lang_priority.append(lang)
        
        print(f"Denenecek dil sırası: {lang_priority}")
        
        # Önce manuel subtitle'ları dene
        ydl_opts_manual = {
            'writesubtitles': True,
            'writeautomaticsub': False,
            'subtitleslangs': lang_priority,
            'subtitlesformat': 'vtt',
            'skip_download': True,
            'quiet': True,
            'outtmpl': os.path.join(temp_dir, 'subtitle.%(ext)s'),
        }
        
        with yt_dlp.YoutubeDL(ydl_opts_manual) as ydl:
            try:
                ydl.download([video_url])
                # İndirilen subtitle dosyalarını oku
                for lang in lang_priority:
                    vtt_file = os.path.join(temp_dir, f'subtitle.{lang}.vtt')
                    if os.path.exists(vtt_file):
                        try:
                            with open(vtt_file, 'r', encoding='utf-8', errors='ignore') as f:
                                transcript_text = parse_vtt(f.read())
                                if transcript_text and len(transcript_text.strip()) > 50:
                                    print(f"Manuel subtitle bulundu: {lang}")
                                    return transcript_text
                        except Exception as e:
                            print(f"VTT parse hatası ({lang}): {str(e)}")
                            continue
            except Exception as e:
                print(f"Manuel subtitle indirme hatası: {str(e)}")
        
        # Manuel subtitle bulunamazsa otomatik caption'ları dene
        ydl_opts_auto = {
            'writesubtitles': False,
            'writeautomaticsub': True,
            'subtitleslangs': lang_priority,
            'subtitlesformat': 'vtt',
            'skip_download': True,
            'quiet': True,
            'outtmpl': os.path.join(temp_dir, 'subtitle.%(ext)s'),
        }
        
        with yt_dlp.YoutubeDL(ydl_opts_auto) as ydl:
            try:
                ydl.download([video_url])
                for lang in lang_priority:
                    vtt_file = os.path.join(temp_dir, f'subtitle.{lang}.vtt')
                    if os.path.exists(vtt_file):
                        try:
                            with open(vtt_file, 'r', encoding='utf-8', errors='ignore') as f:
                                transcript_text = parse_vtt(f.read())
                                if transcript_text and len(transcript_text.strip()) > 50:
                                    print(f"Otomatik subtitle bulundu: {lang}")
                                    return transcript_text
                        except Exception as e:
                            print(f"VTT parse hatası ({lang}): {str(e)}")
                            continue
            except Exception as e:
                print(f"Otomatik subtitle indirme hatası: {str(e)}")
        
        # Son çare: API'den doğrudan subtitle URL'lerini almayı dene
        if info:
            subtitles = info.get('subtitles', {})
            auto_captions = info.get('automatic_captions', {})
            
            # Tüm mevcut dilleri dene
            all_subs = {}
            for lang, sub_list in {**subtitles, **auto_captions}.items():
                if sub_list and len(sub_list) > 0:
                    all_subs[lang] = sub_list
            
            # Öncelikli dilleri önce dene
            for lang in lang_priority:
                if lang in all_subs:
                    for sub in all_subs[lang]:
                        if 'url' in sub:
                            try:
                                response = requests.get(sub['url'], timeout=15, headers={
                                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                                })
                                response.raise_for_status()
                                transcript_text = parse_vtt(response.text)
                                if transcript_text and len(transcript_text.strip()) > 50:
                                    print(f"URL'den subtitle alındı: {lang}")
                                    return transcript_text
                            except Exception as e:
                                print(f"Subtitle URL indirme hatası ({lang}): {str(e)}")
                                continue
            
            # Diğer dilleri dene
            for lang, sub_list in all_subs.items():
                if lang not in lang_priority:
                    for sub in sub_list:
                        if 'url' in sub:
                            try:
                                response = requests.get(sub['url'], timeout=15, headers={
                                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                                })
                                response.raise_for_status()
                                transcript_text = parse_vtt(response.text)
                                if transcript_text and len(transcript_text.strip()) > 50:
                                    print(f"URL'den subtitle alındı: {lang}")
                                    return transcript_text
                            except Exception as e:
                                continue
        
        print("Tüm yöntemler denendi, transkript bulunamadı")
        return None
    except Exception as e:
        print(f"yt-dlp ile transkript alınamadı: {str(e)}")
        import traceback
        traceback.print_exc()
        return None
    finally:
        # Geçici dizini temizle
        if temp_dir and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except Exception as e:
                print(f"Geçici dizin temizlenirken hata: {str(e)}")


def parse_vtt(vtt_content: str) -> str:
    """VTT formatındaki subtitle'ı metne çevirir"""
    lines = vtt_content.split('\n')
    transcript_lines = []
    
    for line in lines:
        line = line.strip()
        # VTT formatında zaman damgaları ve boş satırları atla
        if not line or '-->' in line or line.startswith('WEBVTT') or line.startswith('NOTE'):
            continue
        # Sıra numaralarını atla
        if line.isdigit():
            continue
        # HTML etiketlerini temizle
        line = re.sub(r'<[^>]+>', '', line)
        if line:
            transcript_lines.append(line)
    
    return ' '.join(transcript_lines)


def chunk_text(text: str, max_chunk_size: int = 8000, overlap: int = 200) -> list:
    """
    Metni akıllıca parçalara böler
    max_chunk_size: Her parçanın maksimum karakter sayısı (token limitine göre ayarlanır)
    overlap: Parçalar arası örtüşme (bağlam kaybını önlemek için)
    """
    if len(text) <= max_chunk_size:
        return [text]
    
    chunks = []
    words = text.split()
    current_chunk = []
    current_size = 0
    
    for word in words:
        word_size = len(word) + 1  # +1 for space
        
        if current_size + word_size > max_chunk_size and current_chunk:
            # Mevcut chunk'ı kaydet
            chunk_text = ' '.join(current_chunk)
            chunks.append(chunk_text)
            
            # Overlap için son birkaç kelimeyi tut
            overlap_words = current_chunk[-overlap//10:] if len(current_chunk) > overlap//10 else current_chunk
            current_chunk = overlap_words + [word]
            current_size = sum(len(w) + 1 for w in current_chunk)
        else:
            current_chunk.append(word)
            current_size += word_size
    
    # Son chunk'ı ekle
    if current_chunk:
        chunks.append(' '.join(current_chunk))
    
    return chunks


def summarize_chunk(chunk: str, chunk_num: int, total_chunks: int, client) -> str:
    """Tek bir chunk'ı özetler"""
    prompt = f"""Aşağıdaki video transkriptinin {chunk_num}/{total_chunks}. bölümünü analiz et ve özetle.

ÖNEMLİ KURALLAR:
- Markdown formatları (##, ###, ---, **) KULLANMA
- Başlık işaretleri (#, *, -) KULLANMA
- Sadece düz, akıcı Türkçe metin yaz
- Paragraflar arasında boş satır bırak
- Doğal ve okunabilir bir dil kullan

Bu bölümün önemli noktalarını çıkar. Ana fikirleri, önemli detayları ve kavramları belirt.
Özet kısa ama bilgilendirici olmalı.

Transkript Bölümü:
{chunk}

Özet (sadece düz metin, format kullanma):"""
    
    try:
        response = client.generate_content(prompt)
        if response and hasattr(response, 'text'):
            return response.text.strip()
        else:
            return f"[Bölüm {chunk_num} özetlenemedi: Geçersiz yanıt]"
    except Exception as e:
        print(f"Chunk {chunk_num} özetleme hatası: {str(e)}")
        return f"[Bölüm {chunk_num} özetlenemedi: {str(e)}]"


def create_final_summary(chunk_summaries: list, client) -> str:
    """Parça özetlerini birleştirip final özet oluşturur"""
    combined_summaries = "\n\n".join([f"Bölüm {i+1}:\n{summary}" for i, summary in enumerate(chunk_summaries)])
    
    prompt = f"""Aşağıdaki video transkriptinin bölüm bölüm özetlerini analiz et ve kapsamlı, akıcı bir final özet oluştur.

KRİTİK KURALLAR:
- ASLA markdown formatları kullanma (##, ###, ---, **, *, # gibi)
- ASLA başlık işaretleri veya ayırıcı çizgiler kullanma
- Sadece düz, akıcı Türkçe metin yaz
- Paragraflar arasında boş satır bırak
- Doğal, konuşma diline yakın bir üslup kullan
- Numaralandırma veya madde işaretleri kullanma, akıcı paragraflar yaz

Özet şu konuları kapsamalı:
- Ana konu ve videonun amacı
- Önemli noktalar ve kavramlar (tüm bölümlerden)
- Varsa, pratik öneriler veya çıkarımlar

Bölüm Özetleri:
{combined_summaries}

Lütfen Türkçe olarak, akıcı ve doğal bir dille, sadece düz metin formatında (hiçbir işaret veya format kullanmadan) detaylı bir özet hazırla:"""
    
    try:
        response = client.generate_content(prompt)
        if response and hasattr(response, 'text'):
            return response.text.strip()
        else:
            # Fallback: Basit birleştirme
            return "\n\n".join([f"• {summary}" for summary in chunk_summaries])
    except Exception as e:
        print(f"Final özet oluşturma hatası: {str(e)}")
        # Fallback: Basit birleştirme
        return "\n\n".join([f"• {summary}" for summary in chunk_summaries])


def get_transcript_safe(video_id: str, video_url: str) -> str:
    """Transkript almayı güvenli bir şekilde dener, birden fazla yöntem dener"""
    # Yöntem 1: youtube-transcript-api (birincil yöntem)
    try:
        # Önce mevcut transcript dillerini listele
        try:
            transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
            
            # Türkçe dene
            try:
                transcript = transcript_list.find_transcript(['tr'])
                transcript_list_data = transcript.fetch()
                full_transcript = " ".join([item['text'] for item in transcript_list_data])
                if full_transcript and len(full_transcript.strip()) > 10:
                    print("Türkçe transcript bulundu")
                    return full_transcript
            except:
                pass
            
            # İngilizce dene
            try:
                transcript = transcript_list.find_transcript(['en'])
                transcript_list_data = transcript.fetch()
                full_transcript = " ".join([item['text'] for item in transcript_list_data])
                if full_transcript and len(full_transcript.strip()) > 10:
                    print("İngilizce transcript bulundu")
                    return full_transcript
            except:
                pass
            
            # Otomatik çeviri dene (Türkçe'ye)
            try:
                transcript = transcript_list.find_transcript(['en'])
                translated = transcript.translate('tr')
                transcript_list_data = translated.fetch()
                full_transcript = " ".join([item['text'] for item in transcript_list_data])
                if full_transcript and len(full_transcript.strip()) > 10:
                    print("Otomatik çeviri ile transcript bulundu (en->tr)")
                    return full_transcript
            except:
                pass
            
            # Herhangi bir mevcut dili dene
            for transcript in transcript_list:
                try:
                    transcript_list_data = transcript.fetch()
                    full_transcript = " ".join([item['text'] for item in transcript_list_data])
                    if full_transcript and len(full_transcript.strip()) > 10:
                        print(f"Transcript bulundu: {transcript.language_code}")
                        return full_transcript
                except:
                    continue
                    
        except NoTranscriptFound:
            # Eski yöntem: direkt dil listesi ile dene
            try:
                transcript_list = YouTubeTranscriptApi.get_transcript(video_id, languages=['tr', 'en'])
                full_transcript = " ".join([item['text'] for item in transcript_list])
                if full_transcript:
                    return full_transcript
            except NoTranscriptFound:
                try:
                    transcript_list = YouTubeTranscriptApi.get_transcript(video_id, languages=['en'])
                    full_transcript = " ".join([item['text'] for item in transcript_list])
                    if full_transcript:
                        return full_transcript
                except:
                    # Tüm dilleri dene
                    try:
                        transcript_list = YouTubeTranscriptApi.get_transcript(video_id)
                        full_transcript = " ".join([item['text'] for item in transcript_list])
                        if full_transcript:
                            return full_transcript
                    except:
                        pass
        
        # Eğer hala bulunamadıysa, alternatif yönteme geç
        print("youtube-transcript-api ile transcript bulunamadı, yt-dlp deneniyor...")
        
    except (TranscriptsDisabled, VideoUnavailable) as e:
        print(f"youtube-transcript-api hatası: {str(e)}")
        # Bu hatalar için alternatif yöntemi dene
        pass
    except Exception as e:
        # XML parse hatası gibi beklenmeyen hatalar için alternatif yönteme geç
        print(f"youtube-transcript-api beklenmeyen hata: {str(e)}")
        print("Alternatif yöntem deneniyor (yt-dlp)...")
    
    # Yöntem 2: yt-dlp (alternatif yöntem)
    transcript = get_transcript_with_ytdlp(video_url)
    if transcript:
        return transcript
    
    # Her iki yöntem de başarısız
    raise HTTPException(
        status_code=400,
        detail="Bu video için transkript bulunamadı. Olası nedenler:\n"
               "1. Video sahibi transkripti devre dışı bırakmış olabilir\n"
               "2. Video için henüz otomatik caption oluşturulmamış olabilir\n"
               "3. Video çok yeni olabilir (otomatik caption'lar bazen gecikebilir)\n"
               "4. Video özel veya kısıtlı erişimli olabilir\n\n"
               "Lütfen başka bir video deneyin veya video sahibinden transkript açmasını isteyin."
    )


@app.get("/", response_class=HTMLResponse)
async def read_root():
    """Ana sayfa"""
    return FileResponse("static/index.html")


@app.post("/api/get-transcript", response_model=TranscriptResponse)
async def get_transcript(request: VideoRequest):
    """YouTube video transkriptini çıkarır"""
    try:
        video_id = extract_video_id(request.url)
        full_transcript = get_transcript_safe(video_id, request.url)
        
        return TranscriptResponse(
            transcript=full_transcript,
            success=True,
            message="Transkript başarıyla alındı"
        )
        
    except HTTPException:
        raise
    except TranscriptsDisabled:
        raise HTTPException(
            status_code=400,
            detail="Bu video için transkript devre dışı"
        )
    except VideoUnavailable:
        raise HTTPException(
            status_code=400,
            detail="Video bulunamadı veya erişilemiyor"
        )
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Transkript alınırken hata oluştu: {str(e)}"
        )


@app.post("/api/get-summary", response_model=SummaryResponse)
async def get_summary(request: VideoRequest):
    try:
        # Önce transkripti al
        video_id = extract_video_id(request.url)
        full_transcript = get_transcript_safe(video_id, request.url)
        
        if not ai_client:
            raise HTTPException(
                status_code=500,
                detail="GEMINI_API_KEY tanımlı değil. Lütfen .env dosyasına GEMINI_API_KEY ekleyin.\n"
                       "Gemini API Key: https://aistudio.google.com/app/apikey"
            )
        
        transcript_length = len(full_transcript)
        print(f"Transkript uzunluğu: {transcript_length} karakter")
        
        # Token limitlerine göre chunking stratejisi
        # Gemini: ~1M token limiti ile çok büyük metinleri işleyebilir
        max_chunk_size = 50000  # Gemini için büyük chunk
        
        # Transkripti parçalara böl
        chunks = chunk_text(full_transcript, max_chunk_size=max_chunk_size)
        print(f"Transkript {len(chunks)} parçaya bölündü")
        
        # Eğer tek parça ise, direkt özetle
        if len(chunks) == 1:
            print("Tek parça, direkt özetleniyor...")
            prompt = f"""Aşağıdaki video transkriptini analiz et ve detaylı, akıcı bir özet oluştur.

KRİTİK KURALLAR:
- ASLA markdown formatları kullanma (##, ###, ---, **, *, # gibi)
- ASLA başlık işaretleri veya ayırıcı çizgiler kullanma
- Sadece düz, akıcı Türkçe metin yaz
- Paragraflar arasında boş satır bırak
- Doğal, konuşma diline yakın bir üslup kullan
- Numaralandırma veya madde işaretleri kullanma, akıcı paragraflar yaz

Özet şu konuları kapsamalı:
- Ana konu ve videonun amacı
- Önemli noktalar ve kavramlar
- Varsa, pratik öneriler veya çıkarımlar

Transkript:
{full_transcript}

Lütfen Türkçe olarak, akıcı ve doğal bir dille, sadece düz metin formatında (hiçbir işaret veya format kullanmadan) detaylı bir özet hazırla:"""
            
            try:
                response = ai_client.generate_content(prompt)
                summary = response.text.strip()
            except Exception as e:
                print(f"Gemini API hatası: {str(e)}")
                raise HTTPException(
                    status_code=500,
                    detail=f"Gemini API hatası: {str(e)}"
                )
        else:
            # Çoklu parça: Her parçayı özetle, sonra birleştir
            print(f"{len(chunks)} parça özetleniyor...")
            chunk_summaries = []
            
            for i, chunk in enumerate(chunks, 1):
                try:
                    print(f"Parça {i}/{len(chunks)} özetleniyor...")
                    chunk_summary = summarize_chunk(chunk, i, len(chunks), ai_client)
                    if chunk_summary and len(chunk_summary.strip()) > 10:
                        chunk_summaries.append(chunk_summary)
                    else:
                        print(f"Parça {i} özeti boş veya çok kısa, atlanıyor...")
                except Exception as e:
                    print(f"Parça {i} özetleme hatası: {str(e)}")
                    # Hata olsa bile devam et
                    continue
            
            if not chunk_summaries:
                raise HTTPException(
                    status_code=500,
                    detail="Hiçbir parça özetlenemedi. Lütfen tekrar deneyin."
                )
            
            # Final özet oluştur
            print("Final özet oluşturuluyor...")
            try:
                summary = create_final_summary(chunk_summaries, ai_client)
            except Exception as e:
                print(f"Final özet hatası: {str(e)}")
                # Fallback: Parça özetlerini birleştir
                summary = "\n\n".join([f"Bölüm {i+1}:\n{summ}" for i, summ in enumerate(chunk_summaries)])
        
        return SummaryResponse(
            summary=summary,
            success=True,
            message="Özet başarıyla oluşturuldu"
        )
        
    except HTTPException:
        raise
    except TranscriptsDisabled:
        raise HTTPException(
            status_code=400,
            detail="Bu video için transkript devre dışı"
        )
    except VideoUnavailable:
        raise HTTPException(
            status_code=400,
            detail="Video bulunamadı veya erişilemiyor"
        )
    except ValueError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Özet oluşturulurken hata oluştu: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn
    # 8001'i 8080 olarak değiştirin
    uvicorn.run(app, host="0.0.0.0", port=8000)

