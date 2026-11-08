from app.schemas.user import ReadingLanguage

SEGMENT_LIMIT = 70

_FALLBACK: ReadingLanguage = "en"

_CODE_SMS: dict[str, str] = {
    "uk": "Verba: ваш код підтвердження {code}",
    "en": "Verba: your verification code is {code}",
    "fr": "Verba : votre code de vérification est {code}",
    "es": "Verba: tu código de verificación es {code}",
    "de": "Verba: Ihr Bestätigungscode lautet {code}",
    "pl": "Verba: Twój kod weryfikacyjny to {code}",
    "ru": "Verba: ваш код подтверждения {code}",
    "it": "Verba: il tuo codice di verifica è {code}",
    "nl": "Verba: je verificatiecode is {code}",
    "tr": "Verba: doğrulama kodunuz {code}",
    "ro": "Verba: codul tău de verificare este {code}",
    "ar": "Verba: رمز التحقق الخاص بك هو {code}",
}


def build_code_sms(code: str, language: str | None) -> str:
    """English for anything we do not ship. A language we cannot write is not a
    reason to withhold the code — that would lock the person out entirely."""
    template = _CODE_SMS.get(language or "", _CODE_SMS[_FALLBACK])
    return template.format(code=code)
