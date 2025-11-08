const videoUrlInput = document.getElementById('videoUrl');
const getSummaryBtn = document.getElementById('getSummaryBtn');
const summarySection = document.getElementById('summarySection');
const summaryContent = document.getElementById('summaryContent');
const errorMessage = document.getElementById('errorMessage');
const copyBtn = document.getElementById('copyBtn');
const videoInfoSection = document.getElementById('videoInfoSection');
const videoThumbnail = document.getElementById('videoThumbnail');
const videoTitle = document.getElementById('videoTitle');
const videoChannel = document.getElementById('videoChannel');
const loadingStatus = document.getElementById('loadingStatus');

// Enter tuşu ile gönderme
videoUrlInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        getSummary();
    }
});

// Özet butonu tıklama
getSummaryBtn.addEventListener('click', getSummary);

// Kopyalama butonu
copyBtn.addEventListener('click', () => {
    const text = summaryContent.textContent;
    navigator.clipboard.writeText(text).then(() => {
        const originalHTML = copyBtn.innerHTML;
        copyBtn.innerHTML = `
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <polyline points="20 6 9 17 4 12"></polyline>
            </svg>
        `;
        setTimeout(() => {
            copyBtn.innerHTML = originalHTML;
        }, 2000);
    });
});

async function getSummary() {
    const url = videoUrlInput.value.trim();
    
    // URL kontrolü
    if (!url) {
        showError('Lütfen bir YouTube video linki girin.');
        return;
    }

    if (!isValidYouTubeUrl(url)) {
        showError('Geçerli bir YouTube video linki girin.');
        return;
    }

    // Video ID'yi çıkar
    const videoId = extractVideoId(url);
    if (!videoId) {
        showError('Geçersiz YouTube video linki.');
        return;
    }

    // UI durumunu güncelle
    setLoading(true);
    hideError();
    hideSummary();
    
    // Video bilgilerini göster
    await showVideoInfo(videoId);

    try {
        const response = await fetch('/api/get-summary', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ url: url }),
        });

        const data = await response.json();

        if (!response.ok) {
            hideVideoInfo();
            throw new Error(data.detail || 'Bir hata oluştu');
        }

        if (data.success) {
            loadingStatus.textContent = 'Özet hazır!';
            setTimeout(() => {
                showSummary(data.summary);
            }, 500);
        } else {
            hideVideoInfo();
            throw new Error(data.message || 'Özet oluşturulamadı');
        }

    } catch (error) {
        hideVideoInfo();
        showError(error.message || 'Bir hata oluştu. Lütfen tekrar deneyin.');
        console.error('Hata:', error);
    } finally {
        setLoading(false);
    }
}

function extractVideoId(url) {
    const patterns = [
        /(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([^&\n?#]+)/,
        /youtube\.com\/watch\?.*v=([^&\n?#]+)/,
    ];
    
    for (const pattern of patterns) {
        const match = url.match(pattern);
        if (match && match[1]) {
            return match[1];
        }
    }
    return null;
}

async function showVideoInfo(videoId) {
    // Thumbnail URL'i
    const thumbnailUrl = `https://img.youtube.com/vi/${videoId}/maxresdefault.jpg`;
    videoThumbnail.src = thumbnailUrl;
    videoThumbnail.onerror = function() {
        this.src = `https://img.youtube.com/vi/${videoId}/hqdefault.jpg`;
    };
    
    // YouTube oEmbed API ile video bilgilerini al
    try {
        const oEmbedUrl = `https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=${videoId}&format=json`;
        const response = await fetch(oEmbedUrl);
        if (response.ok) {
            const data = await response.json();
            videoTitle.textContent = data.title;
            videoChannel.textContent = data.author_name || 'YouTube';
        } else {
            // Fallback: Sadece video ID göster
            videoTitle.textContent = 'Video yükleniyor...';
            videoChannel.textContent = '';
        }
    } catch (error) {
        console.error('Video bilgisi alınamadı:', error);
        videoTitle.textContent = 'Video yükleniyor...';
        videoChannel.textContent = '';
    }
    
    videoInfoSection.style.display = 'flex';
    videoInfoSection.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function hideVideoInfo() {
    videoInfoSection.style.display = 'none';
}

function isValidYouTubeUrl(url) {
    const patterns = [
        /^https?:\/\/(www\.)?(youtube\.com|youtu\.be)\/.+/,
        /^https?:\/\/youtube\.com\/watch\?v=[\w-]+/,
        /^https?:\/\/youtu\.be\/[\w-]+/,
    ];
    
    return patterns.some(pattern => pattern.test(url));
}

function setLoading(loading) {
    if (loading) {
        getSummaryBtn.disabled = true;
        getSummaryBtn.querySelector('.btn-text').style.display = 'none';
        getSummaryBtn.querySelector('.btn-loader').style.display = 'flex';
    } else {
        getSummaryBtn.disabled = false;
        getSummaryBtn.querySelector('.btn-text').style.display = 'inline';
        getSummaryBtn.querySelector('.btn-loader').style.display = 'none';
    }
}

function showError(message) {
    errorMessage.textContent = message;
    errorMessage.style.display = 'flex';
}

function hideError() {
    errorMessage.style.display = 'none';
}

function showSummary(summary) {
    // Özeti formatla (markdown benzeri formatlar için)
    const formattedSummary = formatSummary(summary);
    summaryContent.innerHTML = formattedSummary;
    summarySection.style.display = 'block';
    
    // Smooth scroll
    summarySection.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function hideSummary() {
    summarySection.style.display = 'none';
}

function formatSummary(text) {
    // Daha iyi markdown formatlaması
    let formatted = text
        // Başlıklar (## veya **)
        .replace(/^##\s+(.+)$/gm, '<h2>$1</h2>')
        .replace(/^###\s+(.+)$/gm, '<h3>$1</h3>')
        // Kalın metin
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        // Numara listeleri
        .replace(/^\d+\.\s+(.+)$/gm, '<li>$1</li>')
        // Madde işaretleri
        .replace(/^[-•]\s+(.+)$/gm, '<li>$1</li>')
        // Paragraflar (çift satır sonu)
        .replace(/\n\n+/g, '</p><p>')
        // Tek satır sonları
        .replace(/\n/g, '<br>');
    
    // Liste etiketlerini ekle
    formatted = formatted.replace(/(<li>.*?<\/li>)/gs, (match) => {
        if (!match.includes('<ul>')) {
            return '<ul>' + match + '</ul>';
        }
        return match;
    });
    
    // Paragrafları sarmala
    const lines = formatted.split('</p><p>');
    formatted = lines.map(line => {
        if (!line.startsWith('<h') && !line.startsWith('<ul') && !line.startsWith('<li') && !line.trim().startsWith('<')) {
            return '<p>' + line + '</p>';
        }
        return line;
    }).join('');
    
    // Temizlik
    formatted = formatted.replace(/<p><\/p>/g, '');
    formatted = formatted.replace(/<p>(<h[23]>)/g, '$1');
    formatted = formatted.replace(/(<\/h[23]>)<\/p>/g, '$1');
    
    return formatted || '<p>' + text + '</p>';
}

