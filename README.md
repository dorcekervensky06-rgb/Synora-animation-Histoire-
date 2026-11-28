# Istwa Videyo — SYNORA Animation

Jeneratè videyo edikatif vètikal pou Facebook. Li prepare yon istwa an Kreyòl Ayisyen, yon gid vizyèl pèsonaj, imaj sèn nan stil fim anime 3D, narasyon ak yon montaj MP4.

## Direksyon kreyatif

- Pa mete tit, soutit, caption, logo oswa lòt ekriti sou imaj videyo a.
- Chak sèn dwe montre yon aksyon fizik klè: kouri, mache, pale ak jès, pote objè, louvri pòt, reyaji oswa kominike.
- Pèsonaj prensipal yo dwe kenbe menm figi, cheve, rad, koulè ak akseswa nan tout sèn yo.
- Imaj yo dwe gen aparans fim anime 3D pou fanmi, ak ekspresyon vizaj, poz kò, anviwònman detaye ak limyè sinematik.
- Tit ak deskripsyon rete nan metadata piblikasyon an; yo pa parèt sou videyo a.

**Limit aktyèl:** workflow la toujou jenere imaj sèn epi fè yon mouvman kamera dous sou yo. Sa pa menm bagay ak animasyon reyèl kote pèsonaj la deplase. Pou jwenn kouri, mache ak jès ki anime toutbon, fòk nou konekte yon sèvis image-to-video (tankou Veo/Gemini Omni sou Google Cloud) ak kalifikasyon ak pwojè Cloud ki nesesè yo. Kòd aktyèl la pa dwe prezante yon videyo ak imaj fiks kòm yon desen anime konplè.

## Vwa Kreyòl otomatik

Pwojè a sèvi ak Gemini Text-to-Speech. Vwa default la se `Kore`; ou ka chanje li nan `GEMINI_TTS_VOICE`. Disponibilite ak kota depann de kont API a.

Pou aktive l:
1. Kreye yon API key nan Google AI Studio si w ap itilize Gemini API pou TTS.
2. Nan depo GitHub la, ale nan **Settings → Secrets and variables → Actions**.
3. Kreye yon repository secret ki rele egzakteman `GEMINI_API_KEY`.
4. Mete kle a kòm valè secret la. Pa janm mete kle a dirèkteman nan kòd la.

Si pa gen `GEMINI_API_KEY` ni anrejistreman Kreyòl, sistèm nan pwodui yon vèsyon pwovizwa san vwa epi li pa make videyo a kòm final.

## Fichye rezilta yo

- `video.mp4` — videyo vètikal 720 × 1280.
- `script.json` — script estriktire a, ansanm ak gid aparans pèsonaj yo.
- `script.txt` — tèks narasyon an.
- `post.txt` — tit, deskripsyon, hashtag ak script pou verifikasyon.
- `image_credits.txt` — kredi imaj lè Wikimedia Commons bay yon imaj.

Pa gen soutit ki boule sou imaj videyo a.

## Itilizasyon GitHub

- Ale nan **Actions → SYNORA Animation - Génération vidéo → Run workflow**.
- Chwazi branch `feature/duree-1-3-5-minutes` pou teste chanjman yo.
- Bay yon sijè si w vle, epi chwazi dire 1, 3 oswa 5 minit.
- Rezilta yo parèt nan **Artifacts** nan workflow run lan.

## Tès lokal

Bezwen Python 3.10+, FFmpeg ak ffprobe.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s . -p test_pipeline.py
python main.py
```

## Kontwòl kalite

- verifye presizyon dat, non ak evènman yo;
- verifye Kreyòl la ak pwononsyasyon an;
- verifye si pèsonaj yo rete menm jan nan tout sèn;
- verifye si chak imaj montre aksyon ki dekri a;
- pa pibliye kòm desen anime konplè toutotan pèsonaj yo pa gen mouvman reyèl;
- pa pibliye si gen imaj ranplasman.

Pwojè a pa pibliye otomatikman sou Facebook. Se moun ki dwe verifye epi pibliye.

## Comparatif des moteurs image-to-video (28 novembre 2026)

Le module `video_providers.py` calcule les estimations de coût sans contacter d'API. Il ne déclenche aucun paiement et ne nécessite aucune clé.

| Fournisseur | Tarif public de référence | Estimation 1 min | 3 min | 5 min |
|---|---:|---:|---:|---:|
| Wan 2.2 5B via fal.ai | 0,15 USD / clip de 5 s (720p) | 1,80 USD | 5,40 USD | 9,00 USD |
| LTX-2.3 Fast | 0,03 USD / seconde (720p) | 1,80 USD | 5,40 USD | 9,00 USD |
| Wan 2.2 A14B via fal.ai | 0,08 USD / seconde (720p) | 4,80 USD | 14,40 USD | 24,00 USD |
| Kling | À confirmer | Non estimé | Non estimé | Non estimé |

Ces estimations couvrent uniquement la génération brute. Elles n'incluent pas les images source, les essais supplémentaires, les taxes ou les éventuels frais de stockage/transfert. La facturation réelle dépend des paramètres du fournisseur.

Références tarifaires :
- Wan 2.2 5B : https://fal.ai/models/fal-ai/wan/v2.2-5b/image-to-video
- Wan 2.2 A14B : https://fal.ai/models/fal-ai/wan/v2.2-a14b/image-to-video
- LTX image-to-video : https://docs.ltx.io/pricing/
- Kling API : https://kling.ai/dev/pricing

**Sécurité financière :** aucun fournisseur vidéo n'est encore connecté au pipeline. Le fournisseur par défaut reste désactivé. Ne pas ajouter de clé API ni activer une génération payante avant validation explicite du budget et du fournisseur.

Pour recalculer les estimations localement :

```bash
python -c "from video_providers import compare_costs; print(compare_costs(1))"
python -m unittest discover -s . -p test_pipeline.py
```
