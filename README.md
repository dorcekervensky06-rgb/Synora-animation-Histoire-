# Istwa Videyo — SYNORA AI

Jeneratè videyo edikatif vètikal pou Facebook. Li prepare yon script an Kreyòl Ayisyen, kreye imaj pou sèn yo, jenere narasyon Kreyòl, mete soutit, epi pwodui MP4 ak tèks piblikasyon.

## Vwa Kreyòl otomatik

Pwojè a sèvi ak **Gemini 3.8 Flash TTS**, ki gen sipò ofisyèl pou Kreyòl Ayisyen. Modèl la detekte lang tèks la otomatikman. Vwa default la se `Kore`; ou ka chanje li nan `GEMINI_TTS_VOICE`.

Pou aktive l:
1. Kreye yon API key nan Google AI Studio.
2. Nan depo GitHub la, ale nan **Settings → Secrets and variables → Actions**.
3. Kreye yon repository secret ki rele egzakteman `GEMINI_API_KEY`.
4. Mete kle a kòm valè secret la. Pa janm mete kle a dirèkteman nan kòd la.

Gemini 3.8 Flash TTS gen yon nivo gratis nan Gemini API selon paj pri Google la. Itilizasyon gratis la ka gen limit kota, epi Google endike done free-tier yo ka sèvi pou amelyore pwodwi yo. Pa voye enfòmasyon pèsonèl oswa konfidansyèl nan sèvis la.

Si pa gen `GEMINI_API_KEY`, sistèm nan ka itilize yon anrejistreman Kreyòl ki deja egziste (`narration.mp3` nan rasin depo a oswa `narration_url` nan workflow la). Si pa gen youn ni lòt, li pwodui yon **vèsyon pwovizwa san vwa**, epi li pa make videyo a kòm final.

## Sa workflow la pwodui

Nan chak GitHub Release:
- `video.mp4` — videyo vètikal 720 × 1280.
- `script.json` — script estriktire a.
- `script.txt` — tèks narasyon an.
- `subtitles.srt` — soutit an Kreyòl.
- `post.txt` — tit, deskripsyon, hashtag ak script pou verifikasyon.

## Enstalasyon sou GitHub

1. Mete `main.py`, `topics.json`, `requirements.txt`, `README.md` ak `.gitignore` nan depo a.
2. Mete workflow la nan `.github/workflows/video.yml`.
3. Nan **Settings → Actions → General → Workflow permissions**, aktive **Read and write permissions** si ou vle bot la sove pozisyon sijè a.
4. Ajoute secret `GEMINI_API_KEY` jan seksyon anlè a esplike.
5. Nan **Actions → Jenere videyo → Run workflow**, lanse workflow la.

## Itilizasyon

- **Pou jenere yon videyo:** Actions → Jenere videyo → Run workflow.
- **Pou bay yon sijè:** ranpli chan `topic`; kite l vid pou sistèm nan chwazi.
- **Pou itilize yon anrejistreman pa w:** mete fichye a kòm `narration.mp3` nan rasin depo a oswa bay `narration_url`.
- **Pou jwenn rezilta yo:** ouvri **Releases** epi telechaje `video.mp4`, `script.json`, `script.txt`, `subtitles.srt` oswa `post.txt`.

## Tès lokal

Bezwen Python 3.10+, FFmpeg ak ffprobe.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python main.py
```

Pou TTS lokal, mete `GEMINI_API_KEY` kòm varyab anviwònman. San kle a oswa odyo anrejistre, rezilta a se yon vèsyon pwovizwa san vwa.

## Kontwòl kalite anvan Facebook

Toujou verifye:
- presizyon dat, non ak evènman yo;
- fason Kreyòl la pwononse ak ekri;
- si chak imaj koresponn ak sèn nan;
- si soutit yo fasil pou li epi byen aliyen ak narasyon an;
- si videyo a pa gen imaj ranplasman ki pa apwopriye.

Pwojè a pa pibliye otomatikman sou Facebook. Se moun ki dwe verifye epi pibliye.
