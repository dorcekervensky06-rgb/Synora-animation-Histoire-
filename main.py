"""Istwa Videyo: jenere videyo edikatif an Kreyòl Ayisyen.

Pipeline: sijè -> senaryo aksyon -> imaj sinematik -> videyo ak vwa Kreyòl. Pa gen tèks ni soutit sou ekran.
Enpòtan: sèvis TTS gratis komen yo pa ofri yon vwa natif natal Kreyòl Ayisyen.
Pou evite yon vwa franse ki ta pase pou Kreyòl, sistèm nan pa fè fallback otomatik.
San odyo Kreyòl, li pwodui yon VÈSYON PWOVIZWA san vwa ak script/SRT pou anrejistreman.
"""
import base64
import json
import os
import pathlib
import random
import re
import subprocess
import textwrap
import time
import urllib.parse
import wave

import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).parent
OUT = ROOT / "output"
WORK = ROOT / "work"
STATE = ROOT / "state.json"
W, H = 720, 1280
FPS = 25
DURATION_MINUTES = int(os.environ.get("DURATION_MINUTES", "1"))
if DURATION_MINUTES not in (1, 3, 5):
    raise ValueError("DURATION_MINUTES dwe 1, 3 oswa 5.")
TARGET_SECONDS = DURATION_MINUTES * 60
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
]
FONT = next((p for p in FONT_CANDIDATES if pathlib.Path(p).exists()), None)
IMAGE_TIMEOUT = int(os.environ.get("IMAGE_TIMEOUT", "90"))
NARRATION_AUDIO_URL = os.environ.get("NARRATION_AUDIO_URL", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GEMINI_TTS_MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
GEMINI_IMAGE_MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
GEMINI_TTS_VOICE = os.environ.get("GEMINI_TTS_VOICE", "Kore")
SCRIPT_JSON = os.environ.get("SCRIPT_JSON", "").strip()
USE_GEMINI_API = os.environ.get("USE_GEMINI_API", "false").strip().lower() in {"1", "true", "yes", "on"}


def gemini_api_enabled():
    """Gemini rete etenn jiskaske itilizatè a aktive l klèman."""
    return USE_GEMINI_API and bool(GEMINI_API_KEY)


def log(*args):
    print(*args, flush=True)


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        detail = (result.stderr or result.stdout or "Pa gen detay").strip()
        raise RuntimeError(f"Kòmand echwe ({command[0]}): {detail[-2500:]}")
    return result.stdout.strip()


# ---------- 1. SIJÈ ----------
def load_topics():
    topics = json.loads((ROOT / "topics.json").read_text(encoding="utf-8"))
    flat = [(category, topic) for category, values in topics.items() for topic in values]
    if not flat:
        raise ValueError("topics.json pa gen okenn sijè.")
    return flat


def pick_topic():
    forced = os.environ.get("TOPIC", "").strip()
    if forced:
        return "Sijè espesyal", forced, None
    flat = load_topics()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"index": 0}
    idx = int(state.get("index", 0)) % len(flat)
    category, topic = flat[idx]
    # Pa sove nouvo pozisyon an jiskaske videyo a fin pwodwi.
    return category, topic, idx


def save_topic_progress(idx):
    if idx is None:
        return
    state = {"index": idx + 1}
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------- 2. SCRIPT ----------
def llm(system, user, retries=4):
    last_error = None
    for attempt in range(retries):
        try:
            response = requests.post(
                "https://text.pollinations.ai/openai",
                json={
                    "model": "openai",
                    "temperature": 0.55,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
                timeout=(20, 120),
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Modèl la voye yon repons vid.")
            return content
        except Exception as exc:
            last_error = exc
            log("LLM echwe; nouvo tantativ:", exc)
            if attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Sèvis script la pa reponn apre {retries} tantativ: {last_error}")


SYSTEM = (
    "Ou se yon senaris ak direktè fim anime 3D pou timoun ak fanmi. Ekri sèlman an Kreyòl Ayisyen "
    "natirèl, klè, byen òtografye. Rete fidèl ak reyalite istorik ak jewografik. Pa envante dat, non, "
    "sitasyon oswa chif. Chak sèn dwe gen aksyon fizik ki ka wè: kouri, mache, pale ak jès, sote, "
    "travay, pote objè, louvri pòt, reyaji oswa kominike. Pa ekri sèn kote pèsonaj yo jis kanpe ap poze. "
    "Kenbe menm aparans pèsonaj yo nan tout sèn. Reponn sèlman ak JSON valid, san markdown."
)

def extract_json(raw):
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)

    start = raw.find("{")
    if start < 0:
        raise ValueError("Repons AI a pa gen JSON.")

    decoder = json.JSONDecoder()

    try:
        data, _ = decoder.raw_decode(raw[start:])
        return data
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"JSON AI a pa valab: {exc}"
        ) from exc

def validate_script(data):
    if not isinstance(data, dict):
        raise ValueError("Fòma script la pa yon objè JSON.")
    title = str(data.get("title", "")).strip()
    caption = str(data.get("caption", "")).strip()
    character_bible = str(data.get("character_bible", "")).strip()
    scenes = data.get("scenes")
    hashtags = data.get("hashtags", [])
    if not title or len(title) > 90:
        raise ValueError("Tit la vid oswa li twò long.")
    if not caption:
        raise ValueError("Deskripsyon Facebook la manke.")
    if not isinstance(scenes, list) or not 4 <= len(scenes) <= 12:
        raise ValueError("Script la dwe genyen ant 4 ak 12 sèn.")
    cleaned = []
    for number, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            raise ValueError(f"Sèn {number} pa gen bon fòma.")
        narration = str(scene.get("text", "")).strip()
        image_prompt = str(scene.get("image_prompt", "")).strip()
        if not narration or not image_prompt:
            raise ValueError(f"Sèn {number} manke tèks oswa deskripsyon imaj.")
        cleaned.append({"text": narration, "image_prompt": image_prompt})
    if not isinstance(hashtags, list):
        hashtags = []
    return {
        "title": title,
        "character_bible": character_bible,
        "scenes": cleaned,
        "caption": caption,
        "hashtags": [str(tag).strip() for tag in hashtags if str(tag).strip()][:12],
    }


def validate_narration_length(scenes, duration_minutes):
    """Verify that the script contains enough words for its selected duration."""
    if duration_minutes not in (1, 3, 5):
        raise ValueError("Dire a dwe 1, 3 oswa 5 minit.")
    word_count = sum(len(scene["text"].split()) for scene in scenes)
    expected_words = duration_minutes * 120
    minimum_words = int(expected_words * 0.80)
    maximum_words = int(expected_words * 1.25)
    if not minimum_words <= word_count <= maximum_words:
        raise ValueError(
            f"Script la gen {word_count} mo; pou {duration_minutes} minit "
            f"nou bezwen ant {minimum_words} ak {maximum_words} mo."
        )
    return word_count


def build_script(category, topic):
    minimum_words = int(DURATION_MINUTES * 96)
    maximum_words = int(DURATION_MINUTES * 150)
    target_words = DURATION_MINUTES * 120

    if SCRIPT_JSON:
        data = validate_script(json.loads(SCRIPT_JSON))
        validate_narration_length(data["scenes"], DURATION_MINUTES)
        return data

    prompt = f"""Kategori: {category}
Sijè: {topic}

Ekri yon epizòd fim anime 3D vètikal ki dire {DURATION_MINUTES} minit an Kreyòl Ayisyen, ak ritm, emosyon ak yon istwa fasil pou swiv.
Kantite mo narasyon an OBLIGATWA: ant {minimum_words} ak {maximum_words} mo; vize {target_words} mo.
Pou 1 minit, itilize anviwon 6 sèn. Pou 3 oswa 5 minit, distribye sèn yo regilyèman.
Pa konte tit, deskripsyon oswa hashtag nan kantite mo narasyon an.
Reponn ak JSON valid sèlman:
{{
  "title": "tit pou fichye/piblikasyon sèlman; pa janm mete l sou videyo a",
  "character_bible": "ENGLISH fixed character designs: character names, face, hair, skin tone, body shape, exact clothes, colors and accessories; identical in every scene",
  "scenes": [
    {{
      "text": "Narasyon an Kreyòl Ayisyen ak dyalòg natirèl ki mache ak aksyon an",
      "image_prompt": "ENGLISH polished stylized 3D animated family adventure film frame; show named characters performing one specific physical action at this exact instant; clear body pose, expressive face, interaction with props and environment, cinematic camera angle and lighting, vertical 9:16, no text, no title, no subtitles, no letters, no logo"
    }}
  ],
  "caption": "deskripsyon Facebook an Kreyòl, ak yon kesyon",
  "hashtags": ["#Istwa", "#Ayiti"]
}}
Premye sèn nan dwe antre dirèkteman nan aksyon. Chak sèn dwe montre yon aksyon diferan: pèsonaj yo kouri, mache, pale ak jès, sote, travay, pote bagay, louvri pòt oswa reyaji. Pa itilize pòtrè estatik, pèsonaj k ap poze, peyizaj vid, afich, dyagram oswa senbòl.
Kenbe menm pèsonaj prensipal yo ak menm figi, cheve, rad, koulè ak akseswa nan tout sèn yo. Chak sèn dwe konekte ak sa ki te pase anvan an.
Istwa a dwe rete egzak sou reyalite istorik ak jewografik. Pa envante dat, non oswa chif; pa prezante lejand kòm reyalite.
Pa mete tit, soutit, caption, logo oswa okenn ekriti sou imaj videyo yo. Dènye sèn nan dwe fini ak yon kesyon."""

    last_error = None
    for attempt in range(3):
        try:
            raw = llm(SYSTEM, prompt)
            data = validate_script(extract_json(raw))
            word_count = validate_narration_length(data["scenes"], DURATION_MINUTES)
            log(f"Longè script valide: {word_count} mo pou {DURATION_MINUTES} minit.")
            return data
        except (ValueError, KeyError, TypeError) as exc:
            last_error = exc
            log(f"Script la pa respekte kondisyon yo, tantativ {attempt + 1}/3:", exc)
            if attempt < 2:
                prompt = f"""Korije script pou sijè: {topic} (kategori: {category}).
Dire a rete EGZAKTEMAN {DURATION_MINUTES} minit. Dènye tantativ la pa t bon: {exc}
Ekri yon nouvo script KONPLÈ an Kreyòl Ayisyen, pa sèlman rezime ansyen an.
Narasyon nan tout chan "text" yo dwe genyen ANT {minimum_words} AK {maximum_words} MO TOTAL; vize {target_words} mo.
Konte mo narasyon yo sèlman. Pa mete tit, caption oswa hashtag nan kalkil la.
Sèvi ak 6-12 sèn, distribye mo yo regilyèman. Pou 1 minit, anviwon 16-25 mo pa sèn.
Retounen yon sèl JSON valid, san markdown, ak estrikti:
{{"title":"Tit kout","scenes":[{{"text":"Narasyon an Kreyòl Ayisyen","image_prompt":"English prompt showing a concrete visible action in progress, historically accurate Haitian people and setting, cinematic documentary photography, vertical 9:16, no text, no title, no subtitles"}}],"caption":"Deskripsyon Facebook an Kreyòl ak yon kesyon","hashtags":["#Istwa","#Ayiti"]}}
Pa depase {maximum_words} mo. Pa voye 263 mo oswa yon script twò long. Pa chanje dire a."""
    raise RuntimeError(
        f"IA a pa rive pwodwi yon script ki respekte dire {DURATION_MINUTES} minit "
        f"apre 3 tantativ. Dènye pwoblèm: {last_error}"
    ) from last_error


# ---------- 3. IMAJ ----------
def placeholder_image(path, label):
    image = Image.new("RGB", (W, H), (18, 28, 48))
    draw = ImageDraw.Draw(image)
    for y in range(H):
        shade = int(18 + 35 * y / H)
        draw.line((0, y, W, y), fill=(shade, shade + 8, shade + 18))
    # A neutral visual placeholder; it is explicitly flagged as a draft later.
    draw.ellipse((W // 2 - 110, H // 2 - 110, W // 2 + 110, H // 2 + 110),
                 outline=(205, 175, 115), width=5)
    draw.line((W // 2 - 70, H // 2, W // 2 + 70, H // 2),
              fill=(205, 175, 115), width=5)
    draw.line((W // 2, H // 2 - 70, W // 2, H // 2 + 70),
              fill=(205, 175, 115), width=5)
    image.save(path, "JPEG", quality=88)


def make_image(prompt, path, seed):
    """Jenere imaj ak Gemini; Pollinations rete kòm sekou ki pa final."""
    full_prompt = (
        "Create a polished frame from a stylized 3D animated family adventure film, with expressive "
        "character design, readable silhouettes, detailed 3D environments, cinematic lighting and "
        "natural rich colors. " + prompt + ". Show the exact physical action in progress, not a posed portrait. "
        "Preserve the character face, hair, clothing, colors and accessories described in the prompt. "
        "Vertical 9:16. Absolutely no text, title, subtitles, captions, logos or watermark."
    )
    if gemini_api_enabled():
        try:
            from google import genai
            from google.genai import types
            from io import BytesIO
            client = genai.Client(api_key=GEMINI_API_KEY)
            for attempt in range(3):
                try:
                    response = client.models.generate_content(
                        model=GEMINI_IMAGE_MODEL,
                        contents=full_prompt,
                        config=types.GenerateContentConfig(
                            response_modalities=["IMAGE"],
                            image_config=types.ImageConfig(aspect_ratio="9:16"),
                        ),
                    )
                    for candidate in (response.candidates or []):
                        content = getattr(candidate, "content", None)
                        for part in (getattr(content, "parts", None) or []):
                            inline_data = getattr(part, "inline_data", None)
                            if inline_data and getattr(inline_data, "data", None):
                                image_data = inline_data.data
                                if isinstance(image_data, str):
                                    image_data = base64.b64decode(image_data)
                                with Image.open(BytesIO(image_data)) as generated:
                                    generated.convert("RGB").save(path, "JPEG", quality=92)
                                log(f"Imaj sèn jenere ak Gemini ({GEMINI_IMAGE_MODEL}).")
                                return True
                    raise RuntimeError("Gemini pa retounen okenn done imaj.")
                except Exception as exc:
                    log(f"Gemini Image echwe, tantativ {attempt + 1}/3:", exc)
                    # A 429 RESOURCE_EXHAUSTED with quota=0 is not transient.
                    # Stop retrying this model and proceed to the fallback.
                    error_text = str(exc).lower()
                    quota_exhausted = (
                        "resource_exhausted" in error_text
                        or "quota" in error_text
                        or "429" in error_text
                    )
                    if quota_exhausted:
                        log("Quota imaj Gemini fini; n ap eseye sèvis sekou a.")
                        break
                    if attempt < 2:
                        time.sleep(3 * (attempt + 1))
        except ImportError as exc:
            log("google-genai pa disponib pou imaj:", exc)

    # Fallback san kle API: Wikimedia Commons, ak lisans ki pèmèt reutilizasyon.
    # Chèche ak kèk mo kle sèlman; pa voye tout deskripsyon long la.
    stopwords = {"with", "from", "that", "this", "their", "about", "historical", "cinematic",
                 "realistic", "educational", "image", "illustration", "portrait", "vertical",
                 "accurate", "scene", "the", "and", "for"}
    terms = [word for word in re.findall(r"[A-Za-zÀ-ÿ]{3,}", prompt)
             if word.lower() not in stopwords][:9]
    search_term = " ".join(terms) or prompt[:70]
    try:
        api = "https://commons.wikimedia.org/w/api.php"
        headers = {"User-Agent": "SYNORAAnimation/1.0 (educational video project)"}
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": search_term, "gsrnamespace": 6, "gsrlimit": 10,
            "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 1000,
        }
        result = requests.get(api, params=params, headers=headers, timeout=(15, 30))
        result.raise_for_status()
        pages = result.json().get("query", {}).get("pages", {})
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata", {})
            license_name = meta.get("LicenseShortName", {}).get("value", "")
            license_lower = re.sub(r"<[^>]+>", "", license_name).strip().lower()
            if not any(term in license_lower for term in ("public domain", "cc0", "cc by", "cc-by")):
                continue
            image_url = info.get("thumburl") or info.get("url")
            if not image_url:
                continue
            download = requests.get(image_url, headers=headers, timeout=(15, IMAGE_TIMEOUT))
            download.raise_for_status()
            from io import BytesIO
            with Image.open(BytesIO(download.content)) as img:
                img.convert("RGB").save(path, "JPEG", quality=92)
            title = page.get("title", "Fichye Wikimedia Commons")
            artist = re.sub(r"<[^>]+>", "", meta.get("Artist", {}).get("value", "Otè pa presize"))
            license_url = meta.get("LicenseUrl", {}).get("value", "")
            source_page = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
            credit = f"{title} | {artist} | {license_name} | {license_url} | {source_page}"
            credits_file = OUT / "image_credits.txt"
            with credits_file.open("a", encoding="utf-8") as credits:
                credits.write(credit + "\\n")
            log("Imaj Commons telechaje; lisans:", license_name, "|", title)
            return False
        log("Wikimedia Commons pa jwenn imaj ki gen lisans apwopriye pou:", search_term)
    except Exception as exc:
        log("Wikimedia Commons fallback echwe:", exc)

    placeholder_image(path, prompt)
    log("Atansyon: nou mete yon imaj ranplasman pou sèn sa a.")
    return False


# ---------- 4. ODYO KREYÒL ----------
def save_gemini_audio(audio_data, mime_type, path):
    """Sove WAV Gemini; si repons lan se PCM brit, ajoute yon antèt WAV."""
    if isinstance(audio_data, str):
        audio_data = base64.b64decode(audio_data)
    if not audio_data or len(audio_data) < 1000:
        raise ValueError("Gemini TTS pa retounen ase done odyo.")
    if audio_data[:4] == b"RIFF":
        path.write_bytes(audio_data)
    else:
        # Gemini TTS PCM defaults: 16-bit, mono, 24 kHz.
        with wave.open(str(path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(24000)
            wav_file.writeframes(audio_data)
    return float(run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path)
    ]))


def generate_gemini_narration(data, path):
    """Jenere chak sèn apa, mezire dire reyèl li, epi kole odyo yo."""
    if not gemini_api_enabled():
        return None, None
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("google-genai pa enstale. Verifye requirements.txt.") from exc

    client = genai.Client(api_key=GEMINI_API_KEY)
    scene_durations = []
    scene_files = []
    for index, scene in enumerate(data["scenes"]):
        # Free-tier Gemini TTS allows only 3 requests per minute.
        # Space calls so a 6-scene narration does not exceed the rolling limit.
        if index:
            time.sleep(21)
        response = client.models.generate_content(
            model=GEMINI_TTS_MODEL,
            contents=[{
                "role": "user",
                "parts": [{
                    "text": scene["text"],
                    "speech_metadata": {
                        "style": (
                            "Read naturally in Haitian Creole (Kreyòl Ayisyen), "
                            "with clear Haitian pronunciation, warm educational "
                            "narrator delivery. Preserve the exact words; do not "
                            "translate or switch to French."
                        )
                    },
                }],
            }],
            config={
                "response_modalities": ["AUDIO"],
                "speech_config": {
                    "voice_config": {"voice": GEMINI_TTS_VOICE}
                },
            },
        )
        audio_part = None
        for candidate in (response.candidates or []):
            content = getattr(candidate, "content", None)
            for part in (getattr(content, "parts", None) or []):
                inline_data = getattr(part, "inline_data", None)
                if inline_data and getattr(inline_data, "data", None):
                    audio_part = inline_data
                    break
            if audio_part:
                break
        if not audio_part:
            raise RuntimeError(
                f"Gemini TTS pa retounen odyo pou sèn {index + 1}. "
                "Nou kanpe pou pa pwodwi yon videyo ki pa konplè."
            )
        scene_path = WORK / f"narration_scene_{index:02}.wav"
        seconds = save_gemini_audio(
            audio_part.data, getattr(audio_part, "mime_type", ""), scene_path
        )
        if seconds <= 0.5:
            raise ValueError(f"Odyo sèn {index + 1} twò kout.")
        scene_files.append(scene_path)
        scene_durations.append(seconds)
        log(f"Vwa sèn {index + 1}/{len(data['scenes'])}: {seconds:.2f} s.")

    concat_list = WORK / "narration_concat.txt"
    concat_list.write_text(
        "".join(f"file '{item.resolve()}'\n" for item in scene_files),
        encoding="utf-8",
    )
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c:a", "pcm_s16le", "-f", "wav", str(path),
    ])
    return sum(scene_durations), scene_durations


def download_narration(path):
    """Pran yon anrejistreman Kreyòl ki deja koresponn ak script la."""
    local_audio = pathlib.Path(os.environ.get("NARRATION_AUDIO_PATH", ROOT / "narration.mp3"))
    if NARRATION_AUDIO_URL:
        response = requests.get(NARRATION_AUDIO_URL, timeout=(20, 120))
        response.raise_for_status()
        if len(response.content) < 1000:
            raise ValueError("Fichye vwa a twò piti oswa li pa valab.")
        path.write_bytes(response.content)
    elif local_audio.is_file():
        path.write_bytes(local_audio.read_bytes())
    else:
        return None
    seconds = float(run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path)
    ]))
    if seconds <= 1:
        raise ValueError("Anrejistreman Kreyòl la pa gen yon dire valab.")
    return seconds


# ---------- 5. SOUTIT AK MONTAJ ----------
def allocate_durations(scenes, total_seconds):
    weights = [max(1, len(scene["text"])) for scene in scenes]
    total = sum(weights)
    durations = [total_seconds * weight / total for weight in weights]
    # Minimum 2.5 s per scene, then normalize to preserve total duration.
    floor = 2.5
    if total_seconds >= floor * len(scenes):
        short = [i for i, value in enumerate(durations) if value < floor]
        for i in short:
            deficit = floor - durations[i]
            durations[i] = floor
            donors = [j for j in range(len(durations)) if j not in short and durations[j] > floor]
            available = sum(durations[j] - floor for j in donors)
            if available:
                for j in donors:
                    durations[j] -= deficit * (durations[j] - floor) / available
    scale = total_seconds / sum(durations)
    return [value * scale for value in durations]


def validate_scene_durations(scenes, durations):
    """Asire chak sèn gen dire odyo reyèl ki koresponn ak li."""
    if not isinstance(durations, (list, tuple)) or len(durations) != len(scenes):
        raise ValueError("Kantite dire odyo yo pa koresponn ak kantite sèn yo.")
    cleaned = [float(value) for value in durations]
    if any(value <= 0 for value in cleaned):
        raise ValueError("Chak sèn dwe gen yon dire odyo pozitif.")
    return cleaned


def write_srt(scenes, durations, path):
    def stamp(seconds):
        millis = int(round(seconds * 1000))
        hours, millis = divmod(millis, 3_600_000)
        minutes, millis = divmod(millis, 60_000)
        seconds_part, millis = divmod(millis, 1000)
        return f"{hours:02}:{minutes:02}:{seconds_part:02},{millis:03}"
    current = 0.0
    rows = []
    for index, (scene, length) in enumerate(zip(scenes, durations), 1):
        rows.extend([
            str(index),
            f"{stamp(current)} --> {stamp(current + length)}",
            scene["text"],
            "",
        ])
        current += length
    path.write_text("\n".join(rows), encoding="utf-8")


def make_scene_clip(image_path, text, seconds, output_path, index):
    # Imaj la rete pwòp: pa gen tit, soutit oswa lòt tèks sou videyo a.
    video_filter = (
        f"scale=1080:1920:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,zoompan=z='min(zoom+0.0006,1.12)':"
        f"d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"s=720x1280:fps={FPS}"
    )
    run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
        "-t", f"{seconds:.3f}", "-vf", video_filter,
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", "-r", str(FPS), str(output_path),
    ])


def render_video(data, images, voice_path, voice_duration, scene_durations=None):
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    total_seconds = voice_duration if voice_duration else TARGET_SECONDS
    durations = validate_scene_durations(data["scenes"], scene_durations) if scene_durations else allocate_durations(data["scenes"], total_seconds)
    clips = []
    for index, (scene, image_path, seconds) in enumerate(zip(data["scenes"], images, durations)):
        clip_path = WORK / f"clip_{index:02}.mp4"
        make_scene_clip(image_path, scene["text"], seconds, clip_path, index)
        clips.append(clip_path)
        log(f"Sèn {index + 1}/{len(data['scenes'])} monte.")

    concat_file = WORK / "concat.txt"
    concat_file.write_text("".join(f"file '{clip.resolve()}'\n" for clip in clips), encoding="utf-8")
    silent_video = WORK / "silent.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-r", str(FPS), str(silent_video),
    ])

    final_video = OUT / "video.mp4"
    if voice_path:
        run([
            "ffmpeg", "-y", "-i", str(silent_video), "-i", str(voice_path),
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "160k", "-af", "apad",
            "-shortest", "-movflags", "+faststart", str(final_video),
        ])
    else:
        run([
            "ffmpeg", "-y", "-i", str(silent_video), "-c:v", "copy",
            "-movflags", "+faststart", str(final_video),
        ])
    return final_video, durations


def validate_rendered_video(video_path, require_audio=True):
    """Verifye dire, rezolisyon ak prezans odyo nan MP4 final la."""
    metadata = json.loads(run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(video_path)
    ]))
    streams = metadata.get("streams", [])
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    if not video_streams:
        raise RuntimeError("MP4 la pa gen okenn tras videyo.")
    video = video_streams[0]
    if int(video.get("width", 0)) != 720 or int(video.get("height", 0)) != 1280:
        raise RuntimeError("Rezolisyon videyo a pa 720x1280.")
    if require_audio and not audio_streams:
        raise RuntimeError("MP4 final la pa gen tras odyo.")
    video_duration = float(video.get("duration") or metadata.get("format", {}).get("duration", 0))
    if video_duration <= 0:
        raise RuntimeError("Dire videyo a pa valab.")
    if audio_streams:
        audio_duration = float(audio_streams[0].get("duration") or metadata.get("format", {}).get("duration", 0))
        if audio_duration <= 0 or abs(video_duration - audio_duration) > 0.75:
            raise RuntimeError(
                f"Odyo ak videyo pa senkronize: videyo {video_duration:.2f}s, "
                f"odyo {audio_duration:.2f}s."
            )
    return {"video_duration": video_duration, "has_audio": bool(audio_streams)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)

    category, topic, topic_index = pick_topic()
    log("Sijè:", category, "-", topic)

    data = build_script(category, topic)
    try:
        narration_words = validate_narration_length(data["scenes"], DURATION_MINUTES)
    except ValueError as exc:
        raise RuntimeError(
            f"{exc} Nou kanpe pou evite yon videyo ki twò kout oswa twò long."
        ) from exc
    (OUT / "script.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (OUT / "script.txt").write_text(
        "\n\n".join(f"SÈN {i + 1}\n{scene['text']}" for i, scene in enumerate(data["scenes"])) + "\n",
        encoding="utf-8",
    )
    log("Tit:", data["title"], "|", len(data["scenes"]), "sèn")

    seed = random.randint(1, 10**6)
    images = []
    image_results = []
    for index, scene in enumerate(data["scenes"]):
        image_path = WORK / f"image_{index:02}.jpg"
        character_bible = data.get("character_bible", "").strip()
        consistent_prompt = (character_bible + ". ") if character_bible else ""
        consistent_prompt += scene["image_prompt"]
        image_results.append(make_image(consistent_prompt, image_path, seed + index))
        images.append(image_path)

    voice_path = WORK / "narration"
    scene_durations = None
    if gemini_api_enabled():
        voice_duration, scene_durations = generate_gemini_narration(data, voice_path)
    else:
        voice_duration = download_narration(voice_path)
    if voice_duration:
        log(f"Narasyon Kreyòl verifye: {voice_duration:.1f} segonn.")
        if scene_durations:
            log("Soutit ak dire chak sèn ap suiv dire odyo Gemini reyèl la.")
        else:
            log("Nòt: odyo ekstèn nan pa separe pa sèn; dire sèn yo ap estime selon tèks la.")
    else:
        log("Gemini API pa aktive epi pa gen anrejistreman Kreyòl. N ap pwodui yon VÈSYON PWOVIZWA san vwa.")

    video_path, durations = render_video(
        data, images, voice_path if voice_duration else None,
        voice_duration, scene_durations
    )
    # Pa pwodwi soutit: narasyon ak aksyon vizyèl yo rakonte istwa a.

    media_check = validate_rendered_video(video_path, require_audio=bool(voice_duration))
    video_seconds = media_check["video_duration"]
    hashtags = " ".join(data["hashtags"])
    images_ok = all(image_results)
    # Still images with a camera zoom are not character animation; never label them final.
    is_final = False
    if not voice_duration and not images_ok:
        status = "VÈSYON PWOVIZWA — SAN VWA, SAN IMAJ KONPLÈ"
    elif not voice_duration:
        status = "VÈSYON PWOVIZWA SAN VWA — ANREJISTRE NARASYON KREYÒL LA"
    elif images_ok:
        status = "VÈSYON PWOVIZWA — IMAJ YO PA ANIME; MOUVMAN PÈSONAJ YO MANKE"
    else:
        status = "VÈSYON PWOVIZWA — GEN IMAJ RANPLASMAN; VERIFYE YO ANVAN PIBLIKASYON"
    post = (
        f"{status}\n\n{data['title']}\n\n{data['caption']}\n\n{hashtags}\n\n"
        f"--- SCRIPT POU VERIFIKASYON ---\n"
        + "\n\n".join(f"Sèn {i + 1}: {scene['text']}" for i, scene in enumerate(data["scenes"]))
        + "\n"
    )
    (OUT / "post.txt").write_text(post, encoding="utf-8")
    release_title = data["title"] if is_final else f"VÈSYON PWOVIZWA - {data['title']}"
    (OUT / "title.txt").write_text(release_title[:90], encoding="utf-8")
    save_topic_progress(topic_index)

    log(f"Videyo pare: {video_path} ({video_seconds:.1f} segonn).")
    log("Kontwòl MP4 pase: 720x1280, tras odyo/dire verifye.")
    log("Estati:", status)
    if not images_ok:
        log("Avètisman: omwen yon imaj pa t ka jenere; videyo a pa make kòm final.")
    if not voice_duration:
        log("Avètisman: pa gen vwa Kreyòl; videyo a pa make kòm final.")


if __name__ == "__main__":
    main()
