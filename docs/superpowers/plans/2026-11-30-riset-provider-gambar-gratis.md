# Free Image-Generation APIs for Product Posters (AIOS Marketing, Indonesia)

> Salinan repo dari laporan riset 30 Nov 2026 — isi tidak diubah.

**Date researched:** 30 Nov 2026. **Use case:** AI agent creates Instagram product posters for small-business clients; the product photo MUST be an input (image-to-image / editing) so the product stays identical; a few posters per client per day; server-callable; free tier, preferably no credit card.
**Background (given, not re-tested):** Google Gemini image models (Nano Banana family) tested 30 Nov 2026 — free-tier quota 0, 429 on real calls; paid-only ~$0.034/image. Gemini is OUT.

## Summary

**Short answer: there is no perfect free API for this job. The only genuinely free, recurring, no-card, server-callable route that accepts a reference photo is Cloudflare Workers AI with FLUX.2 klein-4B — rank it #1 and build on it first.** It gives roughly 80–95 reference-image posters a day free, which covers "a few posters per client per day" for a small client base. Its weaknesses are real: reference photos must be downscaled to under 512×512, klein-4B is a distilled (not frontier) model, and the FLUX.2 licence's commercial terms need checking before shipping client work.

**#2 Pollinations (gen API, FLUX.1 Kontext Pro)** is the only free route to a true instruction-editing model built to preserve a subject — but its free balance is small and its terms are in beta flux (sources conflict: one-time quest rewards vs a 5 Pollen/day Seed tier). Treat it as a second source / quality comparison, not the backbone.
**#3 Agnes AI (agnes-image-2.5-flash)** is currently $0 with reference-image support and generous rate limits, but it is explicitly a promotion/trial from a small Singapore lab, with no stated commercial terms — test it, do not depend on it.

**Disqualified for business use despite being free:** ModelScope/Qwen-Image-Edit (daily free credits, excellent editor, but non-commercial only). **Dead ends:** Hugging Face Inference Providers (free accounts now get zero credits), OpenRouter (no free image model left), Together AI (free FLUX promo ended), Replicate/fal.ai/Stability/Segmind/DeepAI (one-time credits or paid-only).

**Honest fidelity warning:** no generative edit guarantees a pixel-identical product. FLUX.2/Kontext/Qwen-Edit preserve a subject well when prompted strictly, but they redraw it. If a client requires the product to be literally unchanged, the only guaranteed architecture is cutout + template compositing (e.g. Photoroom/Bria background tools, or a local rembg cutout composited onto a generated background) — use generative editing for lifestyle restaging, and verify each output before posting.

## Findings

### 1. Shortlist table

| Candidate | Free type | Image-to-image / reference photo? | Free models | Free volume (est.) | Card? | Commercial blocker |
|---|---|---|---|---|---|---|
| **1. Cloudflare Workers AI** | Recurring daily | **Yes — up to 4 reference images** | FLUX.2 klein-4B (best fit), FLUX.2 dev, FLUX.1 schnell, Leonardo Phoenix/Lucid | ~80–95 klein-4B posters/day; ~2/day on FLUX.2 dev; ~57–173/day schnell (see metering caveat) | No | FLUX.2 model licence — commercial use not confirmed; check before shipping |
| **2. Pollinations gen API** | One-time quest credits; possibly 5 Pollen/day Seed tier in beta (unverified) | **Yes — FLUX.1 Kontext Pro, `?image=` / `image` param** | FLUX.1 schnell, Z-Image Turbo, FLUX.2 klein-4B, FLUX.1 Kontext Pro, FLUX 1.1 Pro | ~8 Kontext Pro images per 0.25 Pollen quest; ~166/day if 5 Pollen/day Seed tier is real | No | No commercial grant stated in API docs; model licences vary; Classic tier adds logo + public feed |
| **3. Agnes AI** | $0 promo/trial (list $0.010–0.024/image) | **Yes — up to 3 reference images included** | agnes-image-2.0/2.1/2.5-flash | Rate-limited, ~10–20 RPM at 1K; daily cap not published (one review cites 4,000/day) | No | Commercial terms not stated; promo can end / limits "may be adjusted"; proprietary model, no uptime commitment |
| ModelScope Qwen-Image-Edit | Recurring daily credits | **Yes — best editor here (up to 10 refs in 2.1 family)** | Qwen/Qwen-Image-2.1, Qwen/Qwen-Image-Edit | ~250 calls/day ceiling | No (but real-name-verified Alibaba Cloud account + usually Chinese phone) | **NON-COMMERCIAL ONLY — disqualified for client work** |
| Bria AI | One-time 100 generations | Yes — FIBO Edit, 1–4 images, product-shot endpoints | FIBO 2.0 / FIBO Edit | 100 total, 10 RPM free | No | None via API (licensed training data, commercial rights) — but runs out |
| Zhipu CogView-3-Flash | Recurring free model | **No — text-to-image only** | cogview-3-flash | Rate/concurrency-limited, no published count | No | — (unsuitable: cannot take product photo) |
| Stability AI | One-time 25 credits | Yes (edit/inpaint/remove-bg, 5 credits each) | Stable Image Core/Ultra, SD 3.5 | ~8 Core images total | No | None stated (outputs OK if non-infringing) — but runs out |
| OVHcloud SDXL | Free, rate-limited | No — text-to-image only | SDXL base 1.0 | 2 req/min no key; 400/min with key | Card for project key | Retires 10 Feb 2027; unsuitable |

### 2. Per-candidate details

#### 2.1 Cloudflare Workers AI — RANK #1 (verified live, official docs)
- **Free tier (verified live 30 Nov 2026):** "10,000 Neurons per day at no charge" on both Workers Free and Paid; limits reset daily at 00:00 UTC; overage $0.011 per 1,000 Neurons on Paid only — on Free, requests fail when exhausted. No card needed to start. Source: https://developers.cloudflare.com/workers-ai/platform/pricing/ (page updated 2026-11-18, read 2026-11-30).
- **Image-to-image: YES, and product-relevant.** FLUX.2 dev/klein accept multipart form-data with up to 4 input images (`input_image_0`–`input_image_3`), each **smaller than 512×512**, referenced by index in the prompt. Cloudflare's blog: "multi-reference editing with state-of-the-art character consistency… change the background, lighting, or pose of an image without accidentally changing the face of your model or the design of your product." Sources: https://developers.cloudflare.com/changelog/post/2025-11-25-flux-2-dev-workers-ai/ ; https://blog.cloudflare.com/flux-2-workers-ai/
- **Models & cost (live pricing page):** FLUX.1 schnell 4.80 neurons/512×512 tile + 9.60/step; FLUX.2 klein-4B 5.37/input tile + 26.05/output tile (fixed steps); FLUX.2 klein-9B 1363.64/first MP + 181.82/subsequent MP + 181.82/input MP; FLUX.2 dev 18.75/input tile/step + 37.50/output tile/step; Leonardo Phoenix/Lucid Origin far more per tile.
- **Volume arithmetic (1024×1024 = 4 tiles, published rates):** klein-4B with one 512 input ≈ 5.37 + 4×26.05 ≈ 110 neurons → **~91/day** (calculators counting the input as 4 tiles get ~126 neurons → ~80/day; quote **80–95/day**). FLUX.2 dev at 25 steps ≈ 4,219 neurons → **~2/day** — do not use dev on the free tier. Schnell at 4 steps ≈ 57.6 neurons → ~173/day by the formula.
- **Metering caveat:** independent metering (xndr.io, 12 Oct 2026) measured schnell 1024×1024/4 steps at **172.80 neurons, 3× the published formula** — real schnell yield may be ~57/day. Verify against the Workers AI dashboard; treat all per-day figures as estimates. Source: https://xndr.io/blog/cloudflare-workers-ai-free-tier-neurons
- **How to call:** `POST https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/@cf/black-forest-labs/flux-2-klein-4b`, `Authorization: Bearer <Workers AI token>`, multipart form (`prompt`, `width`, `height`, `input_image_0=@product.png`). Response is a base64 image. FLUX.2 models reject JSON bodies — multipart is mandatory.
- **Quality/consistency:** klein-4B is a distilled 4B model — fast and cheap, not frontier; third-party live tests report it handles style/palette/composition well and struggles with long legible text. The 512px input cap means the product photo is downscaled before the model sees it — expect softening of fine label text/logos. Prompt strictly ("keep the product in image 0 exactly unchanged, same label, colours and proportions; only change the background to…") and re-roll seeds.
- **Commercial:** pricing/docs say commercial use "depends on each model's license" (aifree.dev summary of official pages, checked 26 Nov 2026). FLUX.1 [dev] historically carries a non-commercial licence; FLUX.2 dev's licence was not confirmed in the sources read — **verify the FLUX.2 licence in the Cloudflare model page / BFL licence before using outputs for paying clients.**

#### 2.2 Pollinations.ai — RANK #2
- **Two tiers — do not confuse them.**
  - *Classic API* (official docs): free, no signup, no key. `GET https://image.pollinations.ai/prompt/{prompt}`. **1 image per 45 seconds per IP** (over-limit → 402 + `Retry-After`); one model; JPEG with a small Pollinations logo in the corner; area capped at 768×768; results cached by URL and prompts appear in a public feed by default; "best effort, no uptime guarantee." Image-to-image is supported via `?model=kontext&image={public image URL}`. Source: https://raw.githubusercontent.com/pollinations/pollinations/master/APIDOCS.md
  - *Gen API* (current): key required (`sk_` from https://enter.pollinations.ai, GitHub sign-in, no card). OpenAI-compatible base `https://gen.pollinations.ai/v1`, or `GET https://gen.pollinations.ai/image/{prompt}?model=flux`. No logo with a key.
- **Free money — conflicting sources, flag as uncertain:** aifree.dev (checked 26 Nov 2026) reports free "Quest Pollen" of **0.25 Pollen per one-time quest** (first API key; first image/text/audio use), $1 ≈ 1 Pollen. A Pollinations GitHub FAQ update (commit 473bade, Nov 2026) instead says registration gives a **Seed tier with 5 Pollen per day (during beta only, subject to change)**. These cannot both describe the same current offer; **check the dashboard balance before planning around either.** Source: https://aifree.dev/learn/free-image-generation-api ; https://github.com/pollinations/pollinations/commit/473badefcaaea9a09ed5978baa5d19cde18eef22
- **Prices (Nov 2026):** FLUX.1 schnell $0.002/image, Z-Image Turbo $0.004, FLUX.2 klein-4B $0.005, **FLUX.1 Kontext Pro $0.03/image**, FLUX 1.1 Pro $0.03. Kontext Pro is payable with Quest Pollen (not `paid_only`); GPT Image 2, Seedream, FLUX.2 Pro and Ideogram are paid-only. So 0.25 Pollen ≈ 125 schnell images or **~8 Kontext Pro edits**; 5 Pollen/day (if real) ≈ 166 Kontext Pro edits/day. Sources: https://aifree.dev/learn/free-image-generation-api ; https://staging.enter.myceli.ai/models
- **Image-to-image: YES — the strongest free editing model available.** Kontext Pro is an instruction-editing model ("edit a picture in plain language… replace an object, change its style, or refine a detail") and the gen API's image-edit flow takes a source image. This is the best fit of any free option for "keep this exact product, change the scene."
- **Commercial:** not stated in the API docs (aifree.dev); licences vary by model. Classic free images carry the logo (unsuitable for client Instagram posts without a key).

#### 2.3 Agnes AI — RANK #3 (promo, test — don't depend on it)
- **Free tier:** `agnes-image-2.0-flash`, `agnes-image-2.1-flash`, `agnes-image-2.5-flash` billed at **$0**; list price $0.010 (1K) to $0.024 (4K) per image. Multiple sources describe this as a **promotion / trial offer**; Agnes docs note limits "may be adjusted" and free video is "limited time." No card. Verified 28 Nov 2026. Sources: https://aifree.dev/offer/agnes-ai-free-api ; https://www.intelligentliving.co/agnes-image-25-flash-api-usage-pricing/ ; https://recatools.com/ai-directory/agnes-ai/
- **Image-to-image: YES.** Agnes Image 2.5 Flash is a generation-and-editing model; **the first 3 input reference images are included at no extra charge**. Endpoint: `POST https://apihub.agnes-ai.com/v1/images/generations`, OpenAI-compatible, Bearer key from https://platform.agnes-ai.com (per aifree.dev).
- **Limits:** free keys ~10–20 effective RPM (1–20/min by resolution; 3K/4K tiers 1–2 RPM). One review cites a 4,000 images/day allowance — **unverified, single secondary source; do not plan on it.**
- **Quality/consistency:** newest model (July 2026) from Sapiens AI (Singapore); no independent product-consistency benchmark found. Unknown quality for preserving labels/logos — test against Cloudflare/Pollinations on the same product photos.
- **Commercial:** **not stated** in the catalog entry; proprietary models, no uptime commitment. Promo pricing can end without notice — this is the least durable of the top 3.

#### 2.4 ModelScope / Alibaba Qwen-Image — best free editor, but NON-COMMERCIAL (disqualified for client work)
- **Free tier:** ModelScope API-Inference runs `Qwen/Qwen-Image-2.1` at 1 credit/call; daily grants are 200 credits for logging in + 50 more once an Alibaba Cloud account is bound = **~250 calls/day ceiling**; short-term credits expire 24h after grant. Requires a ModelScope account **bound to a real-name-verified Alibaba Cloud account** (plus verified email; signup often wants a Chinese phone number). Async: send `X-ModelScope-Async-Mode: true`, poll `/v1/tasks/{task_id}`. Endpoint: `https://api-inference.modelscope.cn/v1/images/generations`. Sources: https://blog.laozhang.ai/en/posts/qwen-image-2-1-free-api ; https://www.freellm.site/free-image-generation-apis/
- **Image-to-image: YES, excellent on paper.** The Qwen-Image-Edit line (incl. `Qwen/Qwen-Image-Edit` on ModelScope) does instruction editing; Qwen-Image-2.1 accepts **up to 10 reference images**, native 2K, transparent PNG. This is arguably the best product-consistency architecture of any free option.
- **Blocker:** ModelScope's free API is **"for non-commercial use only"** and the 2.1 weights ship under a research licence. **Do not use for paying-client posters.** Use only for internal evaluation. The paid DashScope/Model Studio route (`qwen-image-2.1-turbo` $0.014–0.016/image, `pro` $0.035–0.04/image, 120/20 RPM) has no free tier. Sources: https://blog.laozhang.ai/en/posts/qwen-image-2-1-free-api ; https://blog.laozhang.ai/en/posts/qwen-image-2-1-turbo-api

#### 2.5 Zhipu BigModel (GLM-Image / CogView) — free, but text-to-image only
- `cogview-3-flash` is officially listed as a **free model** (no card, OpenAI-compatible, `POST https://open.bigmodel.cn/api/paas/v4/images/generations`, sizes incl. 1024×1024; concurrency ~30). GLM-Image costs $0.015/image and CogView-4 $0.01/image (paid; "2 free generations included" per one report). Sources: https://www.freellm.site/free-image-generation-apis/ ; https://open.bigmodel.cn/api/paas/v4/images/generations
- **No image-input/editing endpoint was documented for CogView-3-Flash** — it is text-to-image only, so it cannot take the product photo. Some reports also say the free model is exposed only on the China-domestic bigmodel.cn platform, not the international z.ai API. **Not a primary candidate;** usable at most as a free background/texture generator to composite behind a cutout.

#### 2.6 OpenRouter — effectively no free image model left
- OpenRouter's own tutorial: "No image model carries the `:free` suffix, so every generation draws on your credit balance… The free tier covers `:free` models at 50 requests/day and 20 RPM with no credit card (1,000/day with $10+ in credits)." The one free image model found, `recraft/recraft-v4.1-flash-v2:free`, was listed as "Going away November 28, 2026" and is **text-to-image only (no image inputs)**. Paid image models start ~$0.006–0.13/image. Endpoint `POST https://openrouter.ai/api/v1/images`. **Do not plan on OpenRouter free.** Sources: https://openrouter.ai/blog/tutorials/image-generation-models/ ; https://openrouter.9syun.com/recraft/recraft-v4.1-flash-v2:free

#### 2.7 Together AI — free promo ended
- The `FLUX.1-schnell-Free` endpoint was a 3-month promotion from October 2024; current Together pricing lists no free image model. Older pages citing $5/$25 signup credits are stale, and those were one-time anyway. **Out.** Source: https://www.freellm.site/free-image-generation-apis/ (status table, checked 2026-10-20).

#### 2.8 Hugging Face Inference Providers — free tier is gone
- Free accounts now get **no monthly inference credits** (was $0.10/month until autumn 2026); calls fail with HTTP 402 until credits are purchased. PRO ($9/month) includes $2/month. Any guide calling HF "free" for image generation is stale. Sources: https://klymentiev.com/blog/huggingface-inference-api (re-checked 27 Nov 2026); https://aionx.co/ai-comparisons/huggingface-inference-api/

#### 2.9 Replicate — no free tier (unpublished trial runs only)
- No ongoing free plan; pay-as-you-go, payment method required for API use. The "Try for Free" collection gives an **unpublished number of free runs** on Imagen 4, FLUX 1.1 Pro, FLUX Kontext Pro, FLUX dev, Ideogram v3 Turbo — playground-first; billing is requested once runs are used up. Paid: FLUX Dev $0.025, FLUX schnell ~$0.003, Kontext Pro ~$0.04/image. Best paid fallback for Kontext/Nano Banana quality. Sources: https://ampm-aiops.com/en/guides/replicate-price-2026/ ; https://aifree.dev/learn/free-image-generation-api

#### 2.10 fal.ai — no free tier, one-time ~$20 credit
- No permanent free tier; new accounts get ~$20 signup credits (amount varies, credits expire). FLUX Kontext Pro $0.04/image, Seedream V4 $0.03, FLUX.1 schnell $0.003/MP, Nano Banana $0.0398. Good paid fallback; not a free solution. Sources: https://aitrendtool.com/tools/fal ; https://www.imagequarry.com/alternatives/fal/

#### 2.11 Stability AI — one-time 25 credits only
- New accounts get **25 free credits once** (1 credit = $0.01; Google signup); Stable Image Core 3 credits ($0.03), SD 3.5 Flash 2.5, Ultra 8 → **~8 Core images total, no refill**. Has edit/inpaint/remove-background endpoints (5 credits each). Outputs are commercially usable if non-infringing. Good for a quick quality test, not ongoing. Sources: https://www.revoyant.com/product/stable-diffusion (verified vs docs.stability.ai/pricing 20 Nov 2026); https://developer.puter.com/tutorials/stability-ai-api-pricing/

#### 2.12 Segmind — effectively paid
- Pricing pages read 12 Nov 2026 show **no free plan or trial**; plans start with a $10 top-up, subscriptions from $39/month. Older pages citing $1 signup credit describe a one-time amount at most. Has Pixelflow product-shot workflows, but not free ongoing. Source: https://toolgpa.com/tools/segmind

#### 2.13 DeepAI — web free tier only; API is Pro-only
- Free web basics exist ("Limited" quota, ads, generations published to a public gallery, free tier described as non-commercial in one comparison). **API access requires DeepAI Pro** ($9.99/month or $89.99/year, 500 HD images/month). Watermark claims conflict between secondary sources. **No usable free server API.** Sources: https://taptoagent.com/blog/pollinations-vs-deepai.html ; https://realtest.org/tools/deepai.org/

#### 2.14 OVHcloud AI Endpoints (SDXL) — free but retiring, text-to-image only
- SDXL base 1.0 listed **Free** (OpenRAIL++), 2 requests/min per IP without a key, 400/min with a Public Cloud project key (project requires a saved payment method). **End of life 10 February 2027, no free replacement named.** Text-to-image only. Not suitable. Sources: https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/stable-diffusion-xl/ ; https://aifree.dev/offer/ovhcloud-ai-endpoints-free-tier

#### 2.15 Product-specific free trials (one-time, worth using for evaluation)
- **Bria AI:** 100 free generations, no card, 10 RPM free, every endpoint. FIBO 2.0 / FIBO Edit does instruction editing with 1–4 images plus dedicated product-shot endpoints (lifestyle from reference, packshot, cutout, shadow). Paid $0.018–0.032/image. Licensed training data with clear commercial rights via the API — the most commercially defensible product-photo option, but the 100 runs out. Sources: https://techpilot.ai/tools/fibo-2/ ; https://claid.ai/blog/article/ai-lifestyle-photo-generators
- **Photoroom:** 1,000 sandbox calls/month, watermarked; background removal/staging works from a cutout, so the product pixels are preserved by construction. Paid from $0.02/cutout, $0.10/edit. Worth considering as a fidelity-first architecture (see §4). Source: https://pseomatic.app/blog/best-ai-product-photography-apis/ (facts read 15 Nov 2026).
- **FluxNote:** 100 free credits/month, no card, no watermark, Kontext editing via API — small recurring allowance from a third-party aggregator; quality/support unverified. **SiliconFlow:** $1 signup credit, one-time. Minor mentions only. Sources: https://fluxnote.io/tools/ai-image-generator-api ; https://www.freellm.site/free-image-generation-apis/

### 3. Truly free (ongoing) vs one-time credits

| Type | Providers |
|---|---|
| **Truly free, recurring** | Cloudflare Workers AI (10,000 neurons/day, resets 00:00 UTC); Zhipu CogView-3-Flash (free model, but text-to-image only); Agnes AI flash image models ($0, but a promotion that can end); ModelScope Qwen-Image (daily credits, but non-commercial); OVHcloud SDXL (free until 10 Feb 2027, text-to-image only); Pollinations Classic (1 image/45s, logo, no key) |
| **One-time signup credits (run out)** | Stability AI 25 credits (~8 images); fal.ai ~$20; Replicate unpublished "Try for Free" runs; Bria 100 generations; Together AI $5/$25 (stale — promo ended); Segmind ~$1 (if still offered); SiliconFlow $1; FluxNote 100 credits/month (small recurring, aggregator) |
| **No free tier at all** | Hugging Face Inference Providers (free = $0 credits); OpenRouter images (no `:free` image model); Gemini image models (quota 0 — given); DashScope Qwen-Image-2.1 turbo/pro (paid only) |

### 4. Ranking — best 2–3 for this use case

**1. Cloudflare Workers AI + FLUX.2 klein-4B (build on this first).** Why: the only option that is simultaneously (a) genuinely free every day, (b) no credit card, (c) server-callable via a documented REST endpoint, and (d) accepts the product photo as a reference image (up to 4). ~80–95 posters/day free is far above "a few per client per day" for a small client base, and overage is only ~$0.0011/image on the $5/month Paid plan if you ever exceed it. Why not #1 unconditionally: 512px input cap softens fine label detail; klein-4B is distilled, not frontier; FLUX.2 commercial licence unverified (check before shipping).
**2. Pollinations gen API + FLUX.1 Kontext Pro (quality second source).** Why: Kontext is the editing model most designed for this exact task (keep the subject, change the scene), it is payable with free Quest Pollen, and the Classic tier is a no-key fallback. Why not #1: the free balance is small and its terms are contradictory in current sources (one-time quests vs beta 5 Pollen/day) — verify the dashboard balance; also no stated commercial grant.
**3. Agnes AI agnes-image-2.5-flash (test in parallel).** Why: currently $0, takes up to 3 reference images, OpenAI-compatible, generous RPM. Why #3: it is a promotion from a small lab with no stated commercial terms and no uptime commitment; it could end or reprice without notice.
**Recommended test plan:** run the same 5–10 product photos through Cloudflare klein-4B, Pollinations Kontext Pro, and Agnes 2.5-flash with an identical strict prompt ("Keep the product in the reference image exactly unchanged — same shape, label, text, colours and proportions. Only replace the background with …; Instagram square poster, …"). Score label legibility and product-shape drift, then pick the winner per product category. Keep Bria's 100 free generations for the hardest products (it is the only free trial built specifically for product shots with clear commercial rights). If label fidelity fails everywhere, switch architecture: generate only the background/scene, cut the product out (Photoroom/Bria/rembg), and composite — the product then stays pixel-identical by construction.

### 5. Commercial-use blockers
- **ModelScope/Qwen-Image: BLOCKED — non-commercial only** (free API + research licence on 2.1 weights). Do not use for client work.
- **Cloudflare/FLUX.2: UNCONFIRMED — check the FLUX.2 licence** (and Leonardo models' licences) before shipping; aifree.dev notes commercial use "depends on each model's license." FLUX.1 [dev] historically is non-commercial; do not assume FLUX.2 dev/klein are cleared.
- **Pollinations: NO STATED GRANT** in the API docs; Classic free images carry a logo and sit in a public feed (privacy + branding problem for client photos). Verify per-model licences.
- **Agnes AI: NO STATED COMMERCIAL TERMS; promotional pricing** — no uptime commitment, limits may change.
- **DeepAI free tier: described as non-commercial** in a secondary comparison; API is paid-only anyway.
- **Stability AI: CLEAR** — outputs commercially usable if non-infringing (but only ~8 free images).
- **Bria API: CLEAR** — licensed training data, commercial rights via API (but only 100 free generations).
- **OVHcloud SDXL: OpenRAIL++ licence** — permissive with use restrictions; moot (retiring, no img2img).
- **General:** free tiers are not SLAs — Cloudflare states requests fail after the daily allowance; Pollinations Classic is "best effort, no uptime guarantee." Client photos sent to any of these APIs are processed on third-party servers; check each provider's data-retention/training-use terms before sending client assets, and never send photos the client has marked confidential to a service with a public feed (Pollinations Classic).

## Could not verify
- **Pollinations free balance:** sources conflict (0.25 Pollen per one-time quest vs 5 Pollen/day Seed tier in beta). Could not verify live without signing in (not permitted to create accounts). Check the balance at https://enter.pollinations.ai before relying on it.
- **Cloudflare schnell metering:** published neuron formula vs independently measured 3× higher metering (xndr.io). Real daily yield for schnell is uncertain (57 vs 173/day); klein-4B figures are arithmetic from published rates, not measured.
- **FLUX.2 commercial licence** on Cloudflare (dev/klein-4B): not confirmed from an official licence page in the sources read.
- **Agnes AI daily image cap:** a 4,000/day figure appears in one secondary review only; not confirmed from Agnes docs.
- **OpenRouter free image models:** the `:free` Recraft model was listed as going away 28 Nov 2026; whether any other free image model exists on 30 Nov 2026 could not be confirmed without querying the live models endpoint — OpenRouter's own tutorial says none carries `:free`.
- **Zhipu CogView-3-Flash availability on the international z.ai API** vs China-only bigmodel.cn: secondary sources disagree; untested.
- No live generation test was run on any candidate (no accounts/keys created); quality/consistency claims are from vendor docs and secondary tests, not from a hands-on trial with product photos.

## Sources
- Cloudflare Workers AI pricing (official, verified live 2026-11-30): https://developers.cloudflare.com/workers-ai/platform/pricing/
- Cloudflare FLUX.2 [dev] changelog (official): https://developers.cloudflare.com/changelog/post/2025-11-25-flux-2-dev-workers-ai/
- Cloudflare blog, FLUX.2 on Workers AI (official): https://blog.cloudflare.com/flux-2-workers-ai/
- Cloudflare neuron metering, independent measurement: https://xndr.io/blog/cloudflare-workers-ai-free-tier-neurons
- Pollinations Classic API docs (official GitHub): https://raw.githubusercontent.com/pollinations/pollinations/master/APIDOCS.md
- Pollinations Pollen FAQ update (GitHub commit): https://github.com/pollinations/pollinations/commit/473badefcaaea9a09ed5978baa5d19cde18eef22
- Pollinations models/pricing page: https://staging.enter.myceli.ai/models
- Free image API comparison, checked 2026-11-26 (secondary, cites official pages): https://aifree.dev/learn/free-image-generation-api
- Free image APIs, verified 2026-10-20 (secondary, cites official pages): https://www.freellm.site/free-image-generation-apis/
- Agnes AI free API offer (verified 28 Nov 2026): https://aifree.dev/offer/agnes-ai-free-api
- Agnes Image 2.5 Flash pricing/API: https://www.intelligentliving.co/agnes-image-25-flash-api-usage-pricing/
- Agnes AI review (researched 23 Nov 2026): https://recatools.com/ai-directory/agnes-ai/
- ModelScope Qwen-Image-2.1 free API: https://blog.laozhang.ai/en/posts/qwen-image-2-1-free-api
- Qwen-Image-2.1 Turbo/Pro paid API: https://blog.laozhang.ai/en/posts/qwen-image-2-1-turbo-api
- Hugging Face free tier gone: https://klymentiev.com/blog/huggingface-inference-api ; https://aionx.co/ai-comparisons/huggingface-inference-api/
- OpenRouter image models tutorial (official): https://openrouter.ai/blog/tutorials/image-generation-models/
- OpenRouter Recraft free model, going away 28 Nov 2026: https://openrouter.9syun.com/recraft/recraft-v4.1-flash-v2:free
- Replicate pricing / no free tier: https://ampm-aiops.com/en/guides/replicate-price-2026/
- fal.ai pricing / no free tier: https://aitrendtool.com/tools/fal ; https://www.imagequarry.com/alternatives/fal/
- Stability AI pricing (verified 20 Nov 2026): https://www.revoyant.com/product/stable-diffusion ; https://developer.puter.com/tutorials/stability-ai-api-pricing/
- Segmind pricing (pages read 12 Nov 2026): https://toolgpa.com/tools/segmind
- DeepAI vs Pollinations comparison: https://taptoagent.com/blog/pollinations-vs-deepai.html ; https://realtest.org/tools/deepai.org/
- OVHcloud SDXL catalog (official): https://www.ovhcloud.com/en/public-cloud/ai-endpoints/catalog/stable-diffusion-xl/ ; https://aifree.dev/offer/ovhcloud-ai-endpoints-free-tier
- Bria Fibo 2.0 pricing/free trial: https://techpilot.ai/tools/fibo-2/ ; https://claid.ai/blog/article/ai-lifestyle-photo-generators
- Product-photography API comparison (15 Nov 2026): https://pseomatic.app/blog/best-ai-product-photography-apis/
- FluxNote free API: https://fluxnote.io/tools/ai-image-generator-api
- Zhipu pricing / GLM-Image: https://aicheap.dev/en/p/zai/
