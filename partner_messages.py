"""partner_messages.py - the ONE place for what a partner (Relinx) is told when a job fails (2026-11-16, Michele).

Three public failure codes, no more:
  input_not_suitable   the listing cannot make a standard video (photos / environments / quality). The message says what is missing.
  generation_failed    any processing error (voice, generation, rework, assembly, internal). Generic on purpose: the technical reason stays in
                       the job (message, failure_code, rework_events) and in the server log, never in the partner response.
  rejected_by_operator the operator refused the finished video instead of releasing it.
The job keeps its own detailed internal code (insufficient_photos, narration_failed, ...); this module translates it for the outside.
Language: job["language"] (optional field of the partner request, default "it"). To add a language: add a column to MESSAGES and to PORTRAIT_MESSAGES (test PM18 checks they match).
"""
CODES = ("input_not_suitable", "generation_failed", "rejected_by_operator", "pronunciation_not_confirmed")   # 4th: block 266
DEFAULT_LANGUAGE = "it"

MESSAGES = {
    "it": {
        "input_not_suitable": "Annuncio non idoneo al video standard: le foto disponibili non sono sufficienti o non hanno una qualità adeguata.",
        "generation_failed": "Non è stato possibile produrre il video. Il nostro team è stato avvisato.",
        "rejected_by_operator": "Il video non ha superato il controllo di qualità e non verrà consegnato. Il nostro team è a disposizione per chiarimenti.",
        "pronunciation_not_confirmed": "Richiesta annullata: la pronuncia del nome dell'agenzia non è stata confermata entro 7 giorni. Confermala e invia di nuovo la richiesta.",
    },
    # 2026-12-11 (USA item a, register block 245): English. A partner that sends no language keeps Italian (Relinx sends none).
    "en": {
        "input_not_suitable": "This listing cannot make a standard video: there are not enough usable photos, or their quality is not adequate.",
        "generation_failed": "The video could not be produced. Our team has been notified.",
        "rejected_by_operator": "The video did not pass our quality review and will not be delivered. Our team is available for any questions.",
        "pronunciation_not_confirmed": "Request cancelled: the pronunciation of the agency name was not confirmed within 7 days. Confirm it and send the request again.",
    },
}

# internal codes (what the job stores) that mean "the input is not suitable"
# 2026-12-22 (register 311, Michele "1a ok"): "unsupported_format" = the partner request refused for mostly vertical photos (job-level vote in POST /v1/videos).
# It was sent as generation_failed ("Il nostro team è stato avvisato"); it is an input refusal, as decided on 2026-12-02 (choice B).
INPUT_INTERNAL = {"insufficient_photos", "insufficient_photo_quality", "unfurnished", "input_not_suitable", "rejected_draft", "unsupported_format"}

# 2026-12-15 (block 268, Michele): the operator refuses a DRAFT before anything is generated. The partner gets "failed" with input_not_suitable
# and the sentence of the reason chosen (Italian; an English job gets the standard English sentence). Keys = what the operator page sends.
DRAFT_REJECT_REASONS = {
    "foto_insufficienti": "Annuncio non idoneo al video standard: le foto non sono sufficienti (servono almeno 5 foto di 4 ambienti diversi).",
    "qualita_foto": "Annuncio non idoneo al video standard: le foto non hanno una qualità adeguata.",
    "immobile_non_adatto": "Annuncio non idoneo al video standard: questo tipo di immobile non è adatto al video.",
    "duplicato": "Annuncio non idoneo: per questo immobile è già stato richiesto un video.",
    "altro": "Annuncio non idoneo al video standard. Per chiarimenti contatta il supporto.",
}
# 2026-12-22 (register 314, Michele: "sì, ma con un linguaggio più professionale"): the request refused because the photos are mostly vertical
# (internal code unsupported_format, job-level vote in POST /v1/videos) says why, in the job's language. Code: input_not_suitable (register 311).
PORTRAIT_MESSAGES = {
    "it": "Annuncio non idoneo al video standard: le foto fornite sono prevalentemente in formato verticale, non supportato. "
          "Per la realizzazione del video sono necessarie foto in formato orizzontale.",
    "en": "This listing cannot be used for a standard video: the photos provided are mostly in portrait (vertical) format, which is not supported. "
          "Landscape (horizontal) photos are required to produce the video.",
}

# a message written by the acceptance gate in Italian says exactly what is missing: it is kept
_ITALIAN_MARKERS = ("Annuncio non idoneo", "Annuncio non supportato")


def normalize_language(value) -> str:
    lang = str(value or "").strip().lower()[:2]
    return lang if lang in MESSAGES else DEFAULT_LANGUAGE


def public_failure(job: dict) -> dict:
    """{"failure_code", "failure_message"} for a failed job, one of the three codes."""
    lang = normalize_language((job or {}).get("language"))
    table = MESSAGES[lang]
    internal = (job or {}).get("failure_code")
    if internal in ("rejected_by_operator", "pronunciation_not_confirmed"):
        return {"failure_code": internal, "failure_message": table[internal]}
    if internal == "unsupported_format":
        return {"failure_code": "input_not_suitable", "failure_message": PORTRAIT_MESSAGES[lang]}
    if internal in INPUT_INTERNAL:
        detail = str((job or {}).get("failure_public_message") or "")
        keep = lang == "it" and detail.startswith(_ITALIAN_MARKERS)
        return {"failure_code": "input_not_suitable", "failure_message": detail if keep else table["input_not_suitable"]}
    return {"failure_code": "generation_failed", "failure_message": table["generation_failed"]}


# 2026-12-15 (Michele, block 267): every delivery tells the user until when the video link works (retention_policy.PARTNER_VIDEO_DAYS).
_EXPIRY = {
    "it": ("Il link del video resta valido fino al {date}: scaricalo per conservarlo.", "Il link del video è scaduto il {date}."),
    "en": ("The video link is valid until {date}: download the video to keep it.", "The video link expired on {date}."),
}


def expiry_message(language, expires_at, expired=False) -> str:
    """The sentence for the agency's user about the video link (dd/mm/yyyy in Italian, yyyy-mm-dd in English)."""
    lang = normalize_language(language)
    try:
        date = expires_at.strftime("%d/%m/%Y") if lang == "it" else expires_at.strftime("%Y-%m-%d")
    except Exception:
        date = str(expires_at or "")[:10]
    return _EXPIRY[lang][1 if expired else 0].format(date=date)
