from app.services.translation.base import TranslationRequest, TranslationResult

PROVIDER_NAME = "mock"
MODEL_NAME = "mock-1"


class MockProvider:
    async def translate(self, req: TranslationRequest) -> TranslationResult:
        text = f"[{req.target_lang}] {req.text}"
        return TranslationResult(
            text=text,
            provider=PROVIDER_NAME,
            model=MODEL_NAME,
            input_tokens=_estimate_tokens(req.text),
            output_tokens=_estimate_tokens(text),
        )


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)
