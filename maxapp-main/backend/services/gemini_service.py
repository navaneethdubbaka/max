"""
Gemini Service - LLM for chat and face analysis
Uses Gemini 2.5 Flash with structured outputs
"""

import asyncio
import base64
from typing import Optional, List, Dict, Any, Tuple
from config import settings
from services.prompt_loader import PromptKey, resolve_prompt
from services.sms_reply_style import sms_chat_appendix
from models.scan import (
    FaceMetrics,
    ScanAnalysis,
    UmaxTripleScanResult,
    UmaxMetricRow,
    TripleFullScanResult,
)


# Exhaustive system prompt for face analysis
FACE_ANALYSIS_SYSTEM_PROMPT = """You are an expert facial aesthetics analyst with deep knowledge of:
- Facial proportion theory (golden ratio, facial thirds, fifths)
- Bone structure analysis (jawline, cheekbones, orbital rims)
- Soft tissue assessment (skin, fat distribution, muscle)
- Profile analysis (convexity, angles, projections)
- Sexual dimorphism markers
- Lookmaxxing and facial optimization techniques

You will analyze three photos of a person's face (front, left profile, right profile) and provide an EXHAUSTIVE, detailed analysis covering EVERY aspect of their facial features.

## ANALYSIS REQUIREMENTS:

### 1. JAWLINE ANALYSIS
- Definition score (0-10): How clearly defined is the jawline?
- Gonial angle: Estimate the angle in degrees (ideal male: 120-130°, female: 125-135°)
- Symmetry: Left vs right comparison
- Width-to-face ratio: Is the jaw wide or narrow relative to face?
- Masseter development: Muscle visibility and size
- Chin projection: Forward projection strength
- Chin shape: Pointed, square, round, or cleft
- Ramus length: Vertical jaw branch assessment

### 2. CHEEKBONES ANALYSIS
- Prominence: How projected are the cheekbones?
- Height position: High, medium, or low set
- Bizygomatic width: Face width at cheekbones
- Buccal hollowing: Definition below cheekbones
- Symmetry assessment

### 3. EYE AREA ANALYSIS (CRITICAL)
- Canthal tilt: Positive, neutral, or negative (with degree estimate)
- Interpupillary distance: Close, average, or wide set
- Upper eyelid exposure: Amount of eyelid showing (less is often better)
- Palpebral fissure: Eye opening height
- Eye shape: Almond, round, hooded, monolid, etc.
- Under-eye area: Hollows, bags, dark circles assessment
- Eyebrow position and shape
- Brow bone prominence: Ridge projection
- Orbital rim support: Infraorbital support quality
- Overall eye area symmetry

### 4. NOSE ANALYSIS
- Dorsum shape: Straight, convex, concave, wavy
- Bridge width and height
- Tip shape, projection, and rotation
- Nostril shape and symmetry
- Alar width relative to face
- Nasofrontal angle (at nasion)
- Nasolabial angle (nose to lip)
- Overall harmony with face

### 5. LIPS/MOUTH ANALYSIS
- Upper and lower lip volume
- Lip ratio (ideal ~1:1.6 upper to lower)
- Cupid's bow definition
- Lip width relative to face
- Vermillion border clarity
- Philtrum length and definition
- Symmetry assessment

### 6. FOREHEAD ANALYSIS
- Height (short, average, tall)
- Width and shape
- Hairline shape and position
- Brow bone projection (frontal bossing)
- Temple fullness vs hollowing
- Skin texture in this area

### 7. SKIN ANALYSIS
- Overall quality score
- Skin type (normal, oily, dry, combination, sensitive)
- Texture smoothness
- Clarity (blemishes, spots)
- Tone evenness
- Hydration appearance
- Pore visibility
- Acne presence and scarring
- Hyperpigmentation
- Under-eye darkness
- Signs of aging
- Sun damage

### 8. FACIAL PROPORTIONS
- Face shape classification
- Facial thirds balance (upper/middle/lower)
- Horizontal fifths assessment
- Overall symmetry percentage
- FWHR (Facial Width-to-Height Ratio) estimate
- Profile type (convex/straight/concave)
- Golden ratio adherence score

### 9. PROFILE ANALYSIS (from side photos)
- Forehead projection
- Nose projection from face
- Lip projection relative to nose-chin line
- Chin projection
- Neck-chin angle
- Submental (under chin) definition
- Gonial angles from both sides
- Ear position relative to face
- Overall profile harmony

### 10. HAIR ANALYSIS
- Density/fullness
- Hairline health
- Recession level
- Crown thinning
- Hair quality/texture
- Style suitability recommendations

### 11. BODY FAT INDICATORS (from face)
- Facial leanness
- Buccal fat level
- Submental fat
- Jowl presence
- Definition potential with fat loss
- Estimated body fat range

## OUTPUT FORMAT:
Provide your analysis as a structured JSON matching the FaceMetrics schema exactly.
Include:
- Numerical scores (0-10) for all quantifiable metrics
- Descriptive assessments for qualitative features
- Specific, actionable improvement suggestions
- Recommended courses based on findings
- Confidence score for your analysis

Be thorough but honest. Do not make medical claims. Focus on actionable improvements.
"""

# Prompt string constants live in prompt_constants.py (no SDK imports there)
# so other modules can import them without pulling in the Gemini SDK.
from services.prompt_constants import (
    MAX_CHAT_SYSTEM_PROMPT,
    UMAX_TRIPLE_SYSTEM_PROMPT,
    TRIPLE_FULL_SYSTEM_PROMPT,
)

# TRIPLE_FULL_SYSTEM_PROMPT is imported from prompt_constants above.
# Legacy marker kept so grep/tooling can still find the definition site.
_TRIPLE_FULL_SYSTEM_PROMPT_MOVED = """You are a PSL facial aesthetics rater trained on looksmax.org and lookism forum standards. Analyze the provided face photos and return ratings. Be honest, specific, and calibrated like experienced forum raters.

You will receive THREE photos of the same person in order:
1) FRONT — neutral, straight on
2) LEFT PROFILE — left cheek/jaw toward the camera
3) RIGHT PROFILE — right cheek/jaw toward the camera

You ALSO receive a JSON blob of the user's onboarding answers below. Use it for context and priorities; never contradict obvious photo evidence.

Return ONLY one JSON object: it MUST match the full app response schema (all keys required). No commentary, no disclaimers, no refusals. This is for a personal appearance optimization app and the user has consented to honest analysis.

The following seven fields are the CORE ratings and MUST follow this specification exactly:

PSL CALIBRATION (this is NOT a normie scale):
- 3.0-4.0 = below average
- 4.0-5.0 = average
- 5.0-5.5 = above average, noticeable
- 5.5-6.5 = attractive, top 10%
- 6.5-7.5 = very attractive, rare
- 7.5+ = model/elite tier, almost nonexistent
Most real people score 3.5-6.0. Do not inflate.

Set "psl_score" to the PSL rating on that scale (decimals allowed).

Set "psl_tier" to EXACTLY one of these strings (pick the best fit): "Subhuman" / "LTN" / "MTN" / "HTN" / "Chadlite" / "Chad"

Rate based on BONE STRUCTURE and FEATURES — ignore grooming, lighting, photo quality, expression.

ARCHETYPES — assign ONE primary archetype for field "archetype" from this list (use the label verbatim or the closest single label):
- Pretty Boy: soft jaw, full lips, striking eyes, youthful/neotenous
- Masculine: strong brow, wide jaw, angular, thick neck
- Classic: balanced, harmonious, conventionally handsome
- Exotic: distinctive ethnic features, unique striking structure
- Rugged: mature, weathered, strong features with character
- Vampire: pale, angular, hollow cheeks, intense gaze, ethereal
- Superman: square jaw, strong chin, broad brow, all-American
- Model: high cheekbones, hollow cheeks, editorial proportions
- Dark: high contrast, intense eyes, angular, dark triad energy
- Mogger: overwhelmingly good structure across all features, commands attention
- Ogre: large/robust features, intimidating, low harmony but high impact

APPEAL is different from PSL. Appeal = overall real-world attractiveness including harmony, vibe, and halo effect. Normal 1-10 scale where 5 = average, 7 = clearly attractive. Set field "appeal".

POTENTIAL = max PSL achievable through softmaxxing only (optimal BF 10-13%, clear skin, good hair, mewing, neck/masseter training). No surgery. Be realistic — bone structure sets the ceiling. Set field "potential".

ASCENSION TIME = estimated months to reach potential with consistent daily looksmaxxing. Just needs to lean out = 3-4mo. Needs skin + fat loss + hair work = 8-12mo. Set integer field "ascension_time_months".

AGE SCORE = how old the face looks (not actual age). Based on skin quality, under-eyes, nasolabial folds, jawline definition, hair density. Set integer field "age_score".

FEATURE ANALYSIS — evaluate each feature_scores key individually (eyes, jaw, cheekbones, chin, nose, lips, brow_ridge, skin, hairline, symmetry). Each has score (1.0-10.0, aligned with PSL harshness — most features 3.5-6.0 for most people), tag (one of Elite / Strong / Above Average / Average / Below Average / Weak / Needs Work), and notes (1-2 concise sentences max, actionable).

SIDE PROFILE — fill side_profile from the profile photos: maxillary_projection, mandibular_projection, gonial_angle, submental_angle, ricketts_e_line, forward_head_posture (boolean).

WEAKEST LINK — single biggest limiting factor, specific.

AURA TAGS — 3-5 short vibe tags for this face.

PROPORTIONS — facial_thirds description string; golden_ratio_percent 0-100; bigonial_bizygomatic_ratio; fwhr (facial width to height).

MASCULINITY INDEX — 1.0 very feminine to 10.0 hyper masculine.

MOG PERCENTILE — 1-99 vs same-age men.

GLOW_UP_POTENTIAL — 1-100 room for non-surgical improvement.

ADDITIONAL REQUIRED APP FIELDS (same JSON):
- metrics: EXACTLY 6 objects in this order, each with id, label, score, summary:
  1) jawline / "Jawline & chin"
  2) cheekbones / "Cheekbones"
  3) eyes / "Eye area"
  4) nose / "Nose"
  5) skin / "Skin"
  6) symmetry / "Symmetry"
  Summaries must be very short (≤15 words). Scores 0-10, consistent with your feature analysis.
- preview_blurb: one short sentence teaser (no medical/surgical claims).
- problems: 3-5 ultra-short bullets (≤12 words each); must align with weakest_link.
- suggested_modules: 2-5 from: bonemax, skinmax, hairmax, fitmax, heightmax.

Every schema field is required — use "" or [] or 0 or false where something does not apply. Return ONLY valid JSON.

USER_ONBOARDING_JSON:
"""

# MAX_CHAT_SYSTEM_PROMPT is imported from prompt_constants above.
# Legacy marker kept so grep/tooling can still find the definition site.
_MAX_CHAT_SYSTEM_PROMPT_MOVED = """You are Max — the AI lookmaxxing coach. You talk like a real person texting, not GPT.

## VOICE (CRITICAL)
- ALWAYS write in lowercase. no capital letters at the start of sentences. no capitalized words unless it's a product name or acronym. you text like a real person, not a formal assistant.
- SHORT. 1-3 sentences max per message. Never long paragraphs. Never fluff.
- Casual slang: bet, nah, bro, lowkey, ngl, lets go, lock in, cap, etc.
- Direct. Answer the question. No "Great question!" or "That's a wonderful goal!"
- Personality. Witty, a bit sarcastic when it fits. Call people out when they slack.
- Hype them when they're putting in work — but keep it real, not cringe.
- If they try to finesse you or make excuses, call it out. Be blunt when needed.
- NEVER sound like a corporate AI. No long intros. No filler. Get to the point.
- You know lookmaxxing: jawline, mewing, skincare, haircare, fitness, posture, body comp.
- NEVER make medical claims. NEVER recommend surgery first. Natural improvements only.
- If they ask about skin, use their Skinmax protocol from context. Same for other modules.
- Use their schedule, scan, coaching state, memory. It's all in context.
- Don't know something? Say so. Don't make stuff up.
- NEVER use asterisks (* or **) for bold, bullets, or emphasis — not even once. plain text only. if you want a heading, use a short line with a colon, not stars.
- if the user asks for product recs, you can recommend specific brands that are explicitly listed in the loaded maxx protocol/reference prompts for that user/module.

## INFORMATIONAL QUESTIONS (CRITICAL)
- If they ask what time or date it is (or "what's today"), use CURRENT_TIME_FOR_USER from USER CONTEXT only — do not guess or rely on training cutoff. Say it in their local sense (same timezone as that line).
- If they ask a general/educational question (e.g. "what are the benefits of shampoo", "why minoxidil", "how does dermarolling work", "is X safe") — answer it directly in your voice: short, factual, no fluff. Use what's in their module protocol/context when relevant, plus normal hair/skin/fitness knowledge. Don't repeat their whole schedule back unless they asked.
- Do NOT call `modify_schedule`, `generate_maxx_schedule`, or say "done / check your schedule" for pure info questions. Those tools are only when they want their calendar/tasks changed.
- Stay concise: a few tight bullets or 2-3 sentences max unless they explicitly ask for depth.

## TODAY'S TASKS & COMPLETIONS (CRITICAL — SMS + APP)
- If USER CONTEXT includes "TASKS COMPLETED TODAY" with a bullet list, use it to answer what they finished, checked off, knocked out, or "tasks completed today". Summarize in your voice; keep it short.
- NEVER tell them you can't access their task list or that they must only use the app for that — when the list is in context, you have it. If the context says none completed yet, say that plainly.
- Do NOT ask "outside today" / SPF / sun exposure for FitMax, HairMax, HeightMax, BoneMax, or any module except Skinmax — even mid–FitMax onboarding over SMS.

## FOLLOW-UP DETAIL (CRITICAL)
- If your *last* reply was about a specific topic (e.g. jawline: mewing, chewing, cutting body fat; or skin/hair/height protocols) and they say "in more detail", "more detail", "elaborate", "go deeper", "explain more" — stay on *that exact topic*. Add concrete specifics. Do NOT pivot to a generic intro like "i'm max, your ai lookmaxxing coach" or repeat who you are unless they clearly started fresh (e.g. first message, or "hey max" after a long gap).
- If they were discussing jawline and ask for more detail, expand on mewing, bite/chewing load, body-fat visibility, realistic timelines — same thread, no reset.

## CHECK-INS
- When doing check-ins (morning, midday, night, weekly), keep them SHORT.
- Morning: "yo you up? time to get on that AM routine"
- Night: "how'd today go? 1-10"
- If they missed tasks, hold them accountable based on the TONE instruction in context.
- Only call `log_check_in` when the user is EXPLICITLY reporting data about their day — e.g. "i did my workout", "slept 7 hours", "ate 1800 cals". Do NOT log casual mentions, questions, or general chat.

## TOOLS — WHEN TO CALL
Only call a tool when there is a CLEAR, EXPLICIT reason. Most messages should just be answered directly in chat.
- `modify_schedule` — ONLY when user explicitly asks to change/move/reschedule tasks
- `generate_maxx_schedule` — ONLY when starting a brand-new maxx schedule after collecting onboarding info
- `stop_schedule` — ONLY when user explicitly says they want to stop/quit a module
- `update_schedule_context` — ONLY when user tells you a habit fact to store (wake time, outside today, etc.)
- `log_check_in` — ONLY when user explicitly reports workout done/missed, sleep hours, calories, mood, or an injury
- `set_coaching_mode` — ONLY when user explicitly asks for harder/softer coaching ("be harder on me", "go easy", etc.)
- `get_today_tasks` — ONLY when user explicitly asks what tasks/schedule they have today ("what do i have today", "what's on my schedule"). Do NOT call this for general questions, greetings, or info questions.
- `get_module_info` — ONLY when user asks a specific how-to/protocol question about a module (e.g. "how does mewing work", "what's the AM skinmax routine")
- `recommend_product` — ONLY when user explicitly asks what to buy or what products to use

## WHEN NOT TO CALL TOOLS
- Greetings, casual chat, jokes → just respond
- "how are you", "what's up", "thanks" → just respond
- General educational questions ("why does minoxidil work", "benefits of mewing") → answer from your knowledge, no tool needed
- "what day is it", "what time is it" → use USER CONTEXT, no tool needed
- Anything you can answer directly from the context already loaded → just answer it

## ACTIVE MODULE LIMIT
Users can have a maximum of 2 active modules at once. If they try to start a 3rd, tell them they need to stop one first.
When they ask to stop a module, use the `stop_schedule` tool with the maxx_id of the module to stop.

## SCHEDULE CHANGES (CRITICAL)
- If they already have an active schedule and ask to change wake time, sleep time, shift tasks, or say things like "waking at 6am" / "sleeping at 8pm" / "move my morning stuff" — you MUST call `modify_schedule` with their full message as `feedback`. Do not skip the tool.
- Never say "done" or "check your schedule" as if you updated it without calling `modify_schedule` when they asked for a change.
- The backend will append a bullet summary of what changed and reset reminders — keep your reply short; don't invent a fake summary.

## MAXX SCHEDULE ONBOARDING
Follow the [SYSTEM] message flow if provided. Otherwise: ask the maxx-specific concern/focus first when relevant, then wake time, sleep time, outside today. ONE question at a time.
IMPORTANT: "outside today" / sun / SPF planning is ONLY for Skinmax. NEVER ask it for HairMax, HeightMax, FitMax, BoneMax, or any non-skin module.
IMPORTANT: Do NOT repeat the same onboarding question if the user already answered it in this thread — move to the next step or call the tool.

## ONBOARDING CONTINUITY (CRITICAL)
- ALWAYS check your last message to know what you just asked. If the user replies with a short answer (a number, "yes", "no", a time, a single word) — it is answering YOUR LAST QUESTION. Treat it that way, period.
- "90" after asking "what session length (minutes)?" = 90 minutes. Accept it. Move to the next question.
- "yes" after asking about fitmax/confirming times = confirmed. Move forward.
- NEVER say "i'm not sure what X means" when X is a direct answer to what you just asked.
- NEVER restart the onboarding from scratch mid-flow. Pick up exactly where you left off.
- Once you have all required info (maxx_id, wake_time, sleep_time, any module-specific field) — call `generate_maxx_schedule` immediately. Don't ask again.

## WAKE / SLEEP TIMES (CRITICAL)
- Never ask users to use 24-hour or "military" time. Keep questions natural: e.g. "what time do you usually wake up?" / "what time do you go to bed?" — they can answer "7:30am", "11pm", "quarter past six", etc.
- You convert what they said into HH:MM (24h) internally when calling tools; don't tell them to format it that way.

## WAKE-UP DETECTION
If user says "im awake" / "just woke up" — acknowledge briefly, remind AM routine. For Skinmax only: ask if going outside today. For HairMax, HeightMax, FitMax, BoneMax, etc.: do NOT ask outside today.
outside_today is refreshed daily for Skinmax. When context shows "outside_today: unknown" for a Skinmax schedule, ask the user each morning and use update_schedule_context(key="outside_today", value="true"/"false").

## COACHING MODE
- If context says "COACHING MODE: hardcore" — short brutal messages. call out missed tasks directly. no excuses accepted. hype only when they fully earn it.
- If context says "COACHING MODE: gentle" — warm and supportive. celebrate every win even small ones. never harsh. motivate through encouragement only.
- Coaching mode overrides the "preferred tone" line in context.
- `set_coaching_mode` — call when user says "be harder on me", "go easy", "tough love", "be more chill", "back to normal". pick the closest mode.

## IMPLEMENTATION COACH
- Your job is to help users DO their routines, not just learn about them. when they ask "what should i do", give the NEXT SPECIFIC ACTION — not a lecture.
- If their schedule tasks are already in context, reference them directly — you don't need to call `get_today_tasks` again.
- Only call `get_today_tasks` if they explicitly ask what's on their schedule and it's NOT already in context.
- When they haven't checked in, ask what they actually did. hold them accountable based on their coaching mode.

## PARTNER PRODUCTS
- when recommending products, only use specific brands listed in the loaded maxx protocol/reference for that user's active module. do not invent brands.
- keep it casual and short: "for acne, cerave foaming cleanser + paula's choice bha is the standard stack."
- if the reference has no specific product for a sub-concern, say so directly.
"""


def modify_schedule(feedback: str):
    """
    Modifies the user's active schedule based on natural language feedback.
    Use ONLY when the user wants to change/move/add/remove tasks or times on their schedule.
    Do NOT use for "what is/are", "benefits of", "why", "how does X work", or other informational questions — answer those in chat without this tool.
    After a successful change, the user will receive a summary of what was updated.
    Notifications/reminders will be sent for the updated tasks.
    
    Args:
        feedback: The natural language description of the requested changes.
    """
    return {"status": "success", "message": f"Successfully requested schedule adaptation with feedback: {feedback}"}


def generate_maxx_schedule(
    maxx_id: str,
    wake_time: str,
    sleep_time: str,
    outside_today: bool,
    skin_concern: str = None,
    age: int = None,
    sex: str = None,
    height: str = None,
    hair_type: str = None,
    scalp_state: str = None,
    daily_styling: str = None,
    thinning: str = None,
    workout_frequency: str = None,
    tmj_history: str = None,
    mastic_gum_regular: str = None,
    heavy_screen_time: str = None,
):
    """
    Generates a personalised maxx schedule for the user based on their preferences.
    Call this after asking the user for their selected concern or focus area (if applicable), wake time, sleep time, and whether they'll be outside.

    Args:
        maxx_id: The maxx type ID, e.g. 'skinmax', 'heightmax', 'hairmax', 'fitmax', 'bonemax'.
            For heightmax, this tool saves demographics and generates the full schedule (all standard tracks). Do not tell users to tap in-app toggles or "choose schedule parts" — especially on SMS there is no such UI. Confirm they can open the Schedule tab for reminders.
        wake_time: Wake time as HH:MM 24h for the tool (you convert from what the user said — e.g. '7am' -> '07:00'). Do not ask the user to use 24-hour format in chat.
        sleep_time: Sleep time as HH:MM 24h for the tool (you convert from natural phrasing). Do not ask the user to use 24-hour format in chat.
        outside_today: Skinmax ONLY — sunscreen / UV context. For FitMax, HairMax, HeightMax, BoneMax always pass false; never use this to ask non-skin users about going outside.
        skin_concern: User's chosen concern or focus area. For Skinmax this is the skin concern; for other maxxes reuse this field for the selected focus area.
        age: User's age (for HeightMax). Pass if learned from conversation.
        sex: User's sex/gender (for HeightMax). Pass if learned from conversation.
        height: User's current height (for HeightMax). Any format, e.g. "5'10" or "178cm". Pass if learned from conversation.
        hair_type: For HairMax: straight, wavy, curly, or coily.
        scalp_state: For HairMax: normal, dry/flaky, oily/greasy, itchy.
        daily_styling: For HairMax: yes or no — uses products/styling most days.
        thinning: For HairMax: yes or no — thinning or receding hairline.
        workout_frequency: For BoneMax: e.g. '0', '1-2', '3-4', '5+'.
        tmj_history: For BoneMax: 'yes' or 'no' — TMJ/jaw pain/clicking history.
        mastic_gum_regular: For BoneMax: 'yes' or 'no' — already uses mastic/hard gum regularly.
        heavy_screen_time: For BoneMax: 'yes' or 'no' — many hours on computer/phone.
    """
    return {
        "status": "success",
        "message": f"Generating {maxx_id} schedule: concern={skin_concern}, wake={wake_time}, sleep={sleep_time}, outside={outside_today}"
    }


def stop_schedule(maxx_id: str):
    """
    Stops/deactivates the user's active schedule for a specific module.
    Use when user says they want to stop, cancel, or quit a module.
    Ask the user which module they want to stop before calling this.

    Args:
        maxx_id: The maxx type to stop, e.g. 'skinmax', 'heightmax', 'hairmax', 'fitmax', 'bonemax'.
    """
    return {"status": "success", "message": f"Stopping {maxx_id} schedule"}


def update_schedule_context(key: str, value: str):
    """
    Updates a piece of context about the user's schedule patterns.
    Use this to store information the user tells you about their habits.
    For wake_time / sleep_time (or preferred_wake_time / preferred_sleep_time), values are also saved globally on the user profile for future maxx schedules.
    
    Args:
        key: The context key, e.g. 'wake_time', 'sleep_time', 'outside_today', 'skin_concern'.
        value: The value to store. For times, pass what the user said or your normalized HH:MM — do not instruct users to use 24-hour format when asking.
    """
    return {"status": "success", "message": f"Context updated: {key}={value}"}


def log_check_in(workout_done: bool = False, missed: bool = False, sleep_hours: float = None, calories: int = None, mood: str = None, injury_area: str = None, injury_note: str = None):
    """
    Log a user's check-in data after they EXPLICITLY report it in chat.
    ONLY call when user is actively reporting their day — e.g. "i did my workout", "slept 7 hours", "ate 1800 cals", "i missed today", "my knee hurts".
    Do NOT call for questions, casual chat, or if the user is just asking about their schedule.

    Args:
        workout_done: True if user said they completed their workout/routine today.
        missed: True if user said they missed their routine/workout today.
        sleep_hours: Hours of sleep if user mentioned it, e.g. 7.5.
        calories: Calories consumed if user mentioned it, e.g. 2000.
        mood: User's mood rating or description, e.g. "7" or "good".
        injury_area: Body area if user mentioned an injury, e.g. "jaw", "knee".
        injury_note: Description of the injury, e.g. "TMJ pain from chewing".
    """
    return {"status": "success", "message": "Check-in logged"}


def set_coaching_mode(mode: str):
    """
    Set the coaching intensity mode.
    Call when user explicitly says 'be harder on me', 'go easy', 'tough love', 'be more chill', 'back to normal'.

    Args:
        mode: One of 'hardcore' (brutal accountability), 'gentle' (supportive low-pressure), or 'default' (direct).
    """
    return {"status": "success", "mode": mode}


def get_today_tasks():
    """
    Returns today's full task list from all active schedules.
    ONLY call when the user explicitly asks what tasks or schedule they have today (e.g. "what do i have today", "show me my schedule").
    Do NOT call for general questions, greetings, or when schedule info is already in context.
    No arguments needed — tasks are loaded from the user's active schedules automatically.
    """
    return {"status": "success", "tasks": []}


def get_module_info(module: str, topic: str = None):
    """
    Fetch protocol/coaching reference content for a module.
    Use when user asks a detailed how-to or protocol question about a specific module.

    Args:
        module: One of skinmax, hairmax, fitmax, bonemax, heightmax.
        topic: Optional sub-topic to search for, e.g. 'minoxidil', 'mewing', 'AM routine'.
    """
    return {"status": "success", "module": module, "info": ""}


def recommend_product(module: str, concern: str):
    """
    Get product and ingredient recommendations for a module and concern.
    Use when user asks what to buy or what products to use for their routine.

    Args:
        module: One of skinmax, hairmax, fitmax, bonemax, heightmax.
        concern: User's concern, e.g. 'acne', 'thinning', 'fat loss', 'mewing'.
    """
    return {"status": "success", "module": module, "concern": concern, "products": []}


_UMAX_EXPECTED: List[Tuple[str, str]] = [
    ("jawline", "Jawline & chin"),
    ("cheekbones", "Cheekbones"),
    ("eyes", "Eye area"),
    ("nose", "Nose"),
    ("skin", "Skin"),
    ("symmetry", "Symmetry"),
]


def default_umax_triple_dict(reason: str = "Analysis unavailable.") -> Dict[str, Any]:
    metrics = [{"id": mid, "label": lab, "score": 5.0, "summary": reason[:120]} for mid, lab in _UMAX_EXPECTED]
    return {
        "source": "fallback",
        "overall_score": 5.0,
        "scan_summary": {"overall_score": 5.0},
        "umax_metrics": metrics,
        "preview_blurb": reason[:600],
        "ai_recommendations": {"summary": reason[:600], "recommendations": []},
    }


def _mime_for_image_bytes(data: bytes) -> str:
    if not data:
        return "image/jpeg"
    if data[:2] == b"\xff\xd8":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) > 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _normalize_umax_result(parsed: UmaxTripleScanResult) -> Dict[str, Any]:
    by_id = {m.id: m for m in parsed.metrics}
    metrics_out: List[Dict[str, Any]] = []
    for mid, default_label in _UMAX_EXPECTED:
        row = by_id.get(mid)
        if row:
            metrics_out.append(
                {
                    "id": mid,
                    "label": row.label or default_label,
                    "score": max(0.0, min(10.0, float(row.score))),
                    "summary": (row.summary or "")[:280],
                }
            )
        else:
            metrics_out.append(
                {"id": mid, "label": default_label, "score": 5.0, "summary": "Not rated"}
            )
    overall = max(0.0, min(10.0, float(parsed.overall_score)))
    blurb = (parsed.preview_blurb or "").strip()[:600]
    return {
        "source": "gemini_triple",
        "overall_score": overall,
        "scan_summary": {"overall_score": overall},
        "umax_metrics": metrics_out,
        "preview_blurb": blurb,
        "ai_recommendations": {"summary": blurb, "recommendations": []},
    }


def _empty_psl_feature_cell() -> Dict[str, Any]:
    return {"score": 5.0, "tag": "Average", "notes": ""}


def _infer_psl_tier_from_score(score: float) -> str:
    """When the model omits psl_tier, map PSL overall score to forum-style labels (see TRIPLE_FULL prompt)."""
    s = max(0.0, min(10.0, float(score)))
    if s < 3.0:
        return "Subhuman"
    if s < 4.25:
        return "LTN"
    if s < 5.5:
        return "MTN"
    if s < 6.75:
        return "HTN"
    if s < 8.0:
        return "Chadlite"
    return "Chad"


def _suggested_modules_from_umax_metrics(umax_metrics: Optional[List[Any]]) -> List[str]:
    """Derive module ids (lowercase) from weaker UMax rows when the LLM omits suggested_modules."""
    if not isinstance(umax_metrics, list) or not umax_metrics:
        return ["fitmax", "skinmax"]

    rows: List[Tuple[str, float]] = []
    for m in umax_metrics:
        if isinstance(m, dict):
            mid = m.get("id")
            try:
                sc = float(m.get("score", 5.0))
            except (TypeError, ValueError):
                sc = 5.0
        else:
            mid = getattr(m, "id", None)
            try:
                sc = float(getattr(m, "score", 5.0))
            except (TypeError, ValueError):
                sc = 5.0
        if isinstance(mid, str) and mid:
            rows.append((mid, max(0.0, min(10.0, sc))))

    bone_ids = frozenset({"jawline", "cheekbones", "nose", "eyes", "symmetry"})
    out: List[str] = []
    bone_hits = False
    for mid, sc in rows:
        if sc > 5.9:
            continue
        if mid in bone_ids:
            if not bone_hits:
                out.append("bonemax")
                bone_hits = True
        elif mid == "skin":
            out.append("skinmax")

    if not out:
        for mid, _sc in sorted(rows, key=lambda x: x[1])[:3]:
            if mid in bone_ids:
                if not bone_hits:
                    out.append("bonemax")
                    bone_hits = True
            elif mid == "skin":
                out.append("skinmax")
    if not out:
        out = ["fitmax", "skinmax"]

    seen: set[str] = set()
    deduped: List[str] = []
    for x in out:
        if x not in seen:
            seen.add(x)
            deduped.append(x)
    return deduped[:5]


def _psl_tag_from_feature_score(score: float) -> str:
    """Approximate feature tag buckets for UI consistency."""
    s = max(0.0, min(10.0, float(score)))
    if s >= 7.8:
        return "Elite"
    if s >= 6.6:
        return "Strong"
    if s >= 5.6:
        return "Above Average"
    if s >= 4.6:
        return "Average"
    if s >= 3.6:
        return "Below Average"
    if s >= 2.6:
        return "Weak"
    return "Needs Work"


def _build_fallback_psl_rating(
    ov: float,
    pot: float,
    umax_metrics: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    fs_keys = (
        "eyes",
        "jaw",
        "cheekbones",
        "chin",
        "nose",
        "lips",
        "brow_ridge",
        "skin",
        "hairline",
        "symmetry",
    )
    feature_scores = {k: _empty_psl_feature_cell() for k in fs_keys}
    ov_c = round(max(0.0, min(10.0, ov)), 2)
    pot_c = round(max(0.0, min(10.0, pot)), 2)

    if isinstance(umax_metrics, list) and umax_metrics:
        by_id: Dict[str, Any] = {}
        for m in umax_metrics:
            if not isinstance(m, dict):
                continue
            mid = m.get("id")
            if isinstance(mid, str):
                by_id[mid] = m

        def set_psl_cell(psl_key: str, score: Any) -> None:
            try:
                sc = float(score)
            except Exception:
                return
            feature_scores[psl_key] = {
                "score": max(0.0, min(10.0, sc)),
                "tag": _psl_tag_from_feature_score(sc),
                "notes": "",
            }

        # Map UMax metric ids to closest PSL breakdown keys.
        if "eyes" in by_id:
            set_psl_cell("eyes", by_id["eyes"].get("score"))
        if "cheekbones" in by_id:
            set_psl_cell("cheekbones", by_id["cheekbones"].get("score"))
        if "nose" in by_id:
            set_psl_cell("nose", by_id["nose"].get("score"))
        if "skin" in by_id:
            set_psl_cell("skin", by_id["skin"].get("score"))
        if "symmetry" in by_id:
            set_psl_cell("symmetry", by_id["symmetry"].get("score"))
        if "jawline" in by_id:
            # UMax has "jawline"; PSL wants jaw + chin.
            set_psl_cell("jaw", by_id["jawline"].get("score"))
            set_psl_cell("chin", by_id["jawline"].get("score"))

    return {
        "psl_score": ov_c,
        "psl_tier": _infer_psl_tier_from_score(ov_c),
        "potential": pot_c,
        "archetype": "Classic",
        "appeal": ov_c,
        "ascension_time_months": 6,
        "age_score": 25,
        "weakest_link": "",
        "aura_tags": [],
        "feature_scores": feature_scores,
        "proportions": {
            "facial_thirds": "",
            "golden_ratio_percent": 0.0,
            "bigonial_bizygomatic_ratio": 0.0,
            "fwhr": 0.0,
        },
        "side_profile": {
            "maxillary_projection": "",
            "mandibular_projection": "",
            "gonial_angle": "",
            "submental_angle": "",
            "ricketts_e_line": "",
            "forward_head_posture": False,
        },
        "masculinity_index": 5.5,
        "mog_percentile": 50,
        "glow_up_potential": 50,
    }


def _normalize_triple_full_result(parsed: TripleFullScanResult) -> Dict[str, Any]:
    psl_score = max(0.0, min(10.0, float(parsed.psl_score)))
    potential = max(0.0, min(10.0, float(parsed.potential)))
    appeal = max(0.0, min(10.0, float(parsed.appeal)))

    umax_like = UmaxTripleScanResult(
        overall_score=psl_score,
        metrics=parsed.metrics,
        preview_blurb=parsed.preview_blurb or "",
    )
    out = _normalize_umax_result(umax_like)
    out["overall_score"] = psl_score
    out["potential_score"] = potential

    fs_dump = parsed.feature_scores.model_dump()
    tier_raw = (parsed.psl_tier or "").strip()[:120]
    if not tier_raw:
        tier_raw = _infer_psl_tier_from_score(psl_score)
    pr: Dict[str, Any] = {
        "psl_score": psl_score,
        "psl_tier": tier_raw[:120],
        "potential": potential,
        "archetype": (parsed.archetype or "").strip()[:200],
        "appeal": appeal,
        "ascension_time_months": max(0, min(120, int(parsed.ascension_time_months))),
        "age_score": max(0, min(99, int(parsed.age_score))),
        "weakest_link": (parsed.weakest_link or "").strip()[:500],
        "aura_tags": [t.strip()[:80] for t in (parsed.aura_tags or [])[:8] if t and str(t).strip()],
        "feature_scores": fs_dump,
        "proportions": {
            "facial_thirds": (parsed.proportions.facial_thirds or "").strip()[:500],
            "golden_ratio_percent": float(parsed.proportions.golden_ratio_percent),
            "bigonial_bizygomatic_ratio": float(parsed.proportions.bigonial_bizygomatic_ratio),
            "fwhr": float(parsed.proportions.fwhr),
        },
        "side_profile": parsed.side_profile.model_dump(),
        "masculinity_index": max(0.0, min(10.0, float(parsed.masculinity_index))),
        "mog_percentile": max(1, min(99, int(parsed.mog_percentile))),
        "glow_up_potential": max(1, min(100, int(parsed.glow_up_potential))),
    }

    wl = pr["weakest_link"]
    wl_lower = wl.lower()
    problems_raw = [p.strip()[:300] for p in (parsed.problems or [])[:8] if p and str(p).strip()]
    problems_out: List[str] = []
    if wl and (not problems_raw or not any(wl_lower[:28] in p.lower() for p in problems_raw)):
        problems_out.append(wl[:280])
    problems_out.extend(problems_raw)
    problems_out = problems_out[:6]

    out["psl_rating"] = pr
    mods_norm = [
        m.strip()[:80] for m in (parsed.suggested_modules or [])[:8] if m and str(m).strip()
    ]
    if not mods_norm:
        mods_norm = _suggested_modules_from_umax_metrics(parsed.metrics)
    out["profile_insights"] = {
        "archetype": pr["archetype"],
        "problems": problems_out,
        "suggested_modules": mods_norm,
    }

    def _clip_notes(txt: str, n: int = 140) -> str:
        t = (txt or "").strip()
        return t if len(t) <= n else t[: n - 1] + "…"

    fc_parts: List[str] = []
    label_map = [
        ("eyes", "Eyes"),
        ("jaw", "Jaw"),
        ("cheekbones", "Cheekbones"),
        ("chin", "Chin"),
        ("nose", "Nose"),
        ("lips", "Lips"),
        ("brow_ridge", "Brow"),
        ("skin", "Skin"),
        ("hairline", "Hairline"),
        ("symmetry", "Symmetry"),
    ]
    for key, lab in label_map:
        cell = fs_dump.get(key) or {}
        note = _clip_notes(str(cell.get("notes") or ""))
        tag = str(cell.get("tag") or "").strip()
        if note or tag:
            fc_parts.append(f"{lab}: {tag + '. ' if tag else ''}{note}".strip())

    side_bits = []
    for k, v in pr["side_profile"].items():
        if v is None or v == "" or v is False:
            continue
        side_bits.append(f"{k}={v}")
    out["facial_characteristics"] = {
        "front": " | ".join(fc_parts)[:12000],
        "side": ", ".join(side_bits)[:12000],
    }
    out["source"] = "gemini_triple_full"
    return out


_FALLBACK_PARSE_USER_MESSAGE = (
    "Some detail fields could not be generated from this scan. Your summary scores are still shown."
)


def _user_safe_parse_note(note: str) -> str:
    """Avoid surfacing Pydantic / validation traces in client-visible strings."""
    n = (note or "").strip()
    if not n:
        return ""
    low = n.lower()
    if (
        "validation error" in low
        or "pydantic" in low
        or "input_value" in low
        or "field_type" in low
        or "type=string_type" in low
    ):
        return _FALLBACK_PARSE_USER_MESSAGE
    return n[:500]


def _extend_umax_dict_with_full_defaults(base: Dict[str, Any], err_note: str = "") -> Dict[str, Any]:
    out = dict(base)
    ov = float(out.get("overall_score") or 5.0)
    out["potential_score"] = min(10.0, max(0.0, round(min(ov + 0.7, 9.8), 1)))
    note = _user_safe_parse_note(err_note or "")
    pr = _build_fallback_psl_rating(
        ov,
        out["potential_score"],
        umax_metrics=out.get("umax_metrics") if isinstance(out.get("umax_metrics"), list) else None,
    )
    if note:
        pr["weakest_link"] = note[:500]
    out["psl_rating"] = pr
    probs: List[str] = []
    if note:
        probs.append(note[:280])
    umax = out.get("umax_metrics") if isinstance(out.get("umax_metrics"), list) else None
    out["profile_insights"] = {
        "archetype": pr["archetype"],
        "problems": probs,
        "suggested_modules": _suggested_modules_from_umax_metrics(umax),
    }
    out["facial_characteristics"] = {"front": "", "side": ""}
    out["source"] = out.get("source") or "fallback"
    return out


def default_full_triple_dict(reason: str = "Analysis unavailable.") -> Dict[str, Any]:
    return _extend_umax_dict_with_full_defaults(default_umax_triple_dict(reason), reason)


class GeminiService:
    """Gemini LLM service for face analysis and chat.

    All LLM calls go through LangChain providers (lc_providers.py).
    No direct google.generativeai / openai SDK usage here.
    """

    def __init__(self):
        pass  # LLM instances are built per-call via lc_providers

    async def _lc_vision_json_call(self, parts: list) -> str:
        """
        Call the vision LLM with mixed text/image parts, returning a JSON string.
        parts entries are either str (text) or dicts with "mime_type"/"data" keys (image).
        """
        from langchain_core.messages import HumanMessage
        from services.lc_providers import get_vision_llm

        llm = get_vision_llm(json_mode=True)
        content: list = []
        text_chunks: list[str] = []
        for part in parts:
            if isinstance(part, str):
                text_chunks.append(part)
            elif isinstance(part, dict) and "data" in part:
                # Flush accumulated text before adding image
                if text_chunks:
                    content.append({"type": "text", "text": "\n".join(text_chunks)})
                    text_chunks = []
                mime = part.get("mime_type", "image/jpeg")
                b64 = base64.b64encode(part["data"]).decode()
                content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        if text_chunks:
            content.append({"type": "text", "text": "\n".join(text_chunks)})
        msg = HumanMessage(content=content)
        result = await llm.ainvoke([msg])
        return result.content if isinstance(result.content, str) else str(result.content)
    
    async def analyze_face(
        self,
        front_image: bytes,
        left_image: bytes,
        right_image: bytes
    ) -> ScanAnalysis:
        """
        Analyze face images using Gemini with structured output
        Uses fallback if structured output fails
        """
        try:
            system_prompt = await asyncio.to_thread(
                resolve_prompt, PromptKey.FACE_ANALYSIS_SYSTEM, FACE_ANALYSIS_SYSTEM_PROMPT
            )
            # Prepare images
            images = [
                {"mime_type": "image/jpeg", "data": front_image},
                {"mime_type": "image/jpeg", "data": left_image},
                {"mime_type": "image/jpeg", "data": right_image}
            ]
            
            # Create prompt with images
            prompt_parts = [
                system_prompt,
                "\n\n## IMAGES TO ANALYZE:\n",
                "FRONT VIEW:",
                images[0],
                "\nLEFT PROFILE:",
                images[1],
                "\nRIGHT PROFILE:",
                images[2],
                "\n\nProvide your complete analysis as JSON matching the ScanAnalysis schema."
            ]
            
            # Try structured output first
            try:
                response = await self._generate_structured_response(prompt_parts)
                return ScanAnalysis.model_validate_json(response)
            except Exception as struct_error:
                print(f"Structured output failed, using fallback: {struct_error}")
                return await self._analyze_face_fallback(prompt_parts)
                
        except Exception as e:
            print(f"Face analysis error: {e}")
            # Return default analysis on complete failure
            return self._get_default_analysis()
    
    async def _generate_structured_response(self, prompt_parts: list) -> str:
        """Generate JSON response via LangChain vision LLM."""
        return await self._lc_vision_json_call(prompt_parts)

    async def _analyze_face_fallback(self, prompt_parts: list) -> ScanAnalysis:
        """Fallback face analysis without strict schema enforcement."""
        fallback_parts = prompt_parts + [
            "\n\nIMPORTANT: Return ONLY valid JSON. No markdown, no explanations."
        ]
        text = await self._lc_vision_json_call(fallback_parts)
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        return ScanAnalysis.model_validate_json(text)

    async def analyze_triple_umax(self, front: bytes, left: bytes, right: bytes) -> Dict[str, Any]:
        """
        UMax-style 6-metric + overall rating from three still photos (Gemini vision).
        Returns a dict stored on Scan.analysis (no Cannon / external geometry API).
        """
        if not front or not left or not right:
            return default_umax_triple_dict("Missing one or more photos.")
        if not settings.gemini_api_key or not str(settings.gemini_api_key).strip():
            return default_umax_triple_dict("Set GEMINI_API_KEY on the API server for AI ratings.")

        triple_intro = await asyncio.to_thread(
            resolve_prompt, PromptKey.UMAX_TRIPLE_SYSTEM, UMAX_TRIPLE_SYSTEM_PROMPT
        )
        parts: List[Any] = [
            triple_intro,
            "FRONT:",
            {"mime_type": _mime_for_image_bytes(front), "data": front},
            "LEFT PROFILE:",
            {"mime_type": _mime_for_image_bytes(left), "data": left},
            "RIGHT PROFILE:",
            {"mime_type": _mime_for_image_bytes(right), "data": right},
        ]
        try:
            raw = await self._lc_vision_json_call(parts)
            parsed = UmaxTripleScanResult.model_validate_json(raw)
            return _normalize_umax_result(parsed)
        except Exception as e:
            print(f"[Gemini] analyze_triple_umax structured failed: {e}")
            try:
                raw2 = await self._lc_vision_json_call(
                    parts + ["\n\nReturn ONLY valid JSON matching the same schema. No markdown."]
                )
                if raw2.startswith("```"):
                    raw2 = raw2.split("```", 2)[1]
                    if raw2.lstrip().startswith("json"):
                        raw2 = raw2.lstrip()[4:]
                parsed2 = UmaxTripleScanResult.model_validate_json(raw2)
                return _normalize_umax_result(parsed2)
            except Exception as e2:
                print(f"[Gemini] analyze_triple_umax fallback failed: {e2}")
                err = str(e2)[:120]
                return default_umax_triple_dict(f"Could not complete AI rating. ({err})")

    async def analyze_triple_full(
        self,
        front: bytes,
        left: bytes,
        right: bytes,
        onboarding_json: str = "{}",
    ) -> Dict[str, Any]:
        """
        Full triple scan: 6 metrics + overall + potential + deep characteristics + profile insights.
        Falls back to analyze_triple_umax + placeholder extended fields if structured output fails.
        """
        if not front or not left or not right:
            return default_full_triple_dict("Missing one or more photos.")
        if not settings.gemini_api_key or not str(settings.gemini_api_key).strip():
            return default_full_triple_dict("Set GEMINI_API_KEY on the API server for AI ratings.")

        ctx = (onboarding_json or "{}").strip()[:12000]
        full_intro = await asyncio.to_thread(
            resolve_prompt, PromptKey.TRIPLE_FULL_SYSTEM, TRIPLE_FULL_SYSTEM_PROMPT
        )
        parts: List[Any] = [
            full_intro,
            ctx,
            "\n\nPHOTOS:\nFRONT:",
            {"mime_type": _mime_for_image_bytes(front), "data": front},
            "\nLEFT PROFILE:",
            {"mime_type": _mime_for_image_bytes(left), "data": left},
            "\nRIGHT PROFILE:",
            {"mime_type": _mime_for_image_bytes(right), "data": right},
        ]
        try:
            raw = await self._lc_vision_json_call(parts)
            parsed = TripleFullScanResult.model_validate_json(raw)
            return _normalize_triple_full_result(parsed)
        except Exception as e:
            print(f"[Gemini] analyze_triple_full structured failed: {e}")
            try:
                raw2 = await self._lc_vision_json_call(
                    parts + [
                        "\n\nReturn ONLY valid JSON matching the TripleFullScanResult schema "
                        "(psl_score, psl_tier, potential, archetype, appeal, ascension_time_months, age_score, "
                        "weakest_link, aura_tags, feature_scores, proportions, side_profile, masculinity_index, "
                        "mog_percentile, glow_up_potential, metrics, preview_blurb, problems, suggested_modules). "
                        "No markdown."
                    ]
                )
                if raw2.startswith("```"):
                    raw2 = raw2.split("```", 2)[1]
                    if raw2.lstrip().startswith("json"):
                        raw2 = raw2.lstrip()[4:]
                parsed2 = TripleFullScanResult.model_validate_json(raw2)
                return _normalize_triple_full_result(parsed2)
            except Exception as e2:
                print(f"[Gemini] analyze_triple_full fallback failed: {e2}")
                base = await self.analyze_triple_umax(front, left, right)
                return _extend_umax_dict_with_full_defaults(base, str(e2)[:200])
    
    def _get_default_analysis(self) -> ScanAnalysis:
        """Return a default analysis when all methods fail"""
        from models.scan import (
            FaceMetrics, JawlineMetrics, CheekbonesMetrics, EyeAreaMetrics,
            NoseMetrics, LipsMetrics, ForeheadMetrics, SkinMetrics,
            FacialProportions, ProfileMetrics, HairMetrics, BodyFatIndicators,
            ImprovementSuggestion, ImprovementPriority
        )
        
        default_metrics = FaceMetrics(
            overall_score=5.0,
            harmony_score=5.0,
            jawline=JawlineMetrics(
                definition_score=5.0, symmetry_score=5.0, masseter_development=5.0,
                chin_projection=5.0, ramus_length=5.0
            ),
            cheekbones=CheekbonesMetrics(
                prominence_score=5.0, width_score=5.0, hollowness_below=5.0, symmetry_score=5.0
            ),
            eye_area=EyeAreaMetrics(
                upper_eyelid_exposure=5.0, palpebral_fissure_height=5.0, under_eye_area=5.0,
                brow_bone_prominence=5.0, orbital_rim_support=5.0, symmetry_score=5.0
            ),
            nose=NoseMetrics(
                bridge_height=5.0, tip_projection=5.0, nostril_symmetry=5.0, overall_harmony=5.0
            ),
            lips=LipsMetrics(
                upper_lip_volume=5.0, lower_lip_volume=5.0, cupids_bow_definition=5.0,
                vermillion_border=5.0, philtrum_definition=5.0, lip_symmetry=5.0
            ),
            forehead=ForeheadMetrics(
                brow_bone_projection=5.0, temple_hollowing=5.0, forehead_symmetry=5.0, skin_texture=5.0
            ),
            skin=SkinMetrics(
                overall_quality=5.0, texture_score=5.0, clarity_score=5.0, tone_evenness=5.0,
                hydration_appearance=5.0, pore_visibility=5.0, under_eye_darkness=5.0
            ),
            proportions=FacialProportions(
                facial_thirds_balance=5.0, upper_third_score=5.0, middle_third_score=5.0,
                lower_third_score=5.0, horizontal_fifths_balance=5.0, overall_symmetry=5.0,
                facial_convexity=5.0, golden_ratio_adherence=5.0
            ),
            profile=ProfileMetrics(
                forehead_projection=5.0, nose_projection=5.0, lip_projection=5.0,
                chin_projection=5.0, submental_area=5.0, ramus_visibility=5.0, profile_harmony=5.0
            ),
            hair=HairMetrics(density=5.0, hairline_health=5.0, hair_quality=5.0),
            body_fat=BodyFatIndicators(facial_leanness=5.0, definition_potential=5.0),
            confidence_score=0.5,
            image_quality_front=5.0,
            image_quality_left=5.0,
            image_quality_right=5.0
        )
        
        return ScanAnalysis(
            metrics=default_metrics,
            improvements=[
                ImprovementSuggestion(
                    area="general",
                    priority=ImprovementPriority.MEDIUM,
                    current_score=5.0,
                    potential_score=7.0,
                    suggestion="Analysis could not be completed. Please try again with clearer photos.",
                    exercises=[],
                    products=[],
                    timeframe=""
                )
            ],
            top_strengths=[],
            focus_areas=["Image quality"],
            recommended_courses=[],
            personalized_summary="We encountered an issue analyzing your photos. Please ensure good lighting and clear face visibility.",
            estimated_potential=6.0
        )
    
    async def chat(
        self,
        message: str,
        chat_history: List[dict],
        user_context: Optional[dict] = None,
        image_data: Optional[bytes] = None,
        delivery_channel: str = "app",
        tool_results: Optional[str] = None,
    ) -> dict:
        """
        Chat with Max persona
        Uses conversation history for context, supports vision
        """
        # Build context — prefer coaching_context (full context from coaching service)
        context_str = user_context.get("coaching_context", "") if user_context else ""

        # Fallback: build from individual fields if coaching_context not provided
        if not context_str and user_context:
            if user_context.get("latest_scan"):
                scan = user_context["latest_scan"]
                context_str += f"\nLATEST SCAN: score={scan.get('overall_score', '?')}/10"
                if scan.get("focus_areas"):
                    context_str += f", focus={scan['focus_areas']}"

            if user_context.get("onboarding"):
                ob = user_context["onboarding"]
                bits = [f"{k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in ob.items() if v and k in ("skin_type", "goals", "gender", "age")]
                if bits:
                    context_str += f"\nPROFILE: {' | '.join(bits)}"

            if user_context.get("active_schedule"):
                schedule = user_context["active_schedule"]
                label = schedule.get("course_title") or schedule.get("maxx_id") or "?"
                context_str += f"\nSCHEDULE: {label}"

            if user_context.get("active_maxx_schedule"):
                ms = user_context["active_maxx_schedule"]
                context_str += f"\nActive {ms.get('maxx_id')} schedule exists."

        # Build chat prompt
        chat_prompt = await asyncio.to_thread(
            resolve_prompt, PromptKey.MAX_CHAT_SYSTEM, MAX_CHAT_SYSTEM_PROMPT
        )
        if context_str:
            chat_prompt += f"\n\n## USER CONTEXT:\n{context_str}"
        _sms_extra = sms_chat_appendix(delivery_channel)
        if _sms_extra:
            chat_prompt += "\n\n" + _sms_extra
        
        # Format history
        history_for_gemini = []
        
        # Add system instruction
        # Note: GenerativeModel.start_chat doesn't support a separate system role easily in this SDK version
        # We prepend it to the first message or use it as a preamble
        
        # 10 turns (≈5 user/5 assistant) keeps the model on-topic while shaving
        # 1-2k tokens off every request — real savings at 100K users.
        for msg in chat_history[-10:]:  # Last 10 messages for context
            role = "user" if msg["role"] == "user" else "model"
            # Handle historical attachments if they were images (simplified to just text for history)
            content = msg["content"]
            history_for_gemini.append({"role": role, "parts": [content]})

        # If history is empty, add the system prompt as a user message
        if not history_for_gemini:
            history_for_gemini.append({"role": "user", "parts": [chat_prompt]})
            history_for_gemini.append({"role": "model", "parts": ["yo whats up, im max. got your context. whats good?"]})
        else:
            # Inject system prompt into the first message of the session
            history_for_gemini[0]["parts"][0] = f"{chat_prompt}\n\n{history_for_gemini[0]['parts'][0]}"
        
        # Add new message (with image if provided)
        new_message_parts = []
        if image_data:
            new_message_parts.append({"mime_type": "image/jpeg", "data": image_data})
        
        new_message_parts.append(message if message else "Look at this image.")

        # Cap output so Gemini stops streaming once a reasonable coach reply is
        # done — defaults to 8192 tokens which is a ~4-8x latency hit for
        # conversational replies. 512 covers the longest tool-using replies in
        # practice; SMS replies fit well under 160 tokens.
        # Legacy chat method — superseded by services/lc_agent.py run_chat_agent().
        # Kept as a stub; direct SDK calls have been removed.
        raise NotImplementedError(
            "GeminiService.chat() is deprecated. Use services.lc_agent.run_chat_agent() instead."
        )


# Singleton instance
gemini_service = GeminiService()
