from ...config import get_settings
from .base import SignRuleExtractor


def get_extractor() -> SignRuleExtractor:
    provider = get_settings().resolved_ai_provider
    if provider == "openai":
        from .openai_extractor import OpenAISignRuleExtractor

        return OpenAISignRuleExtractor()
    from .mock_extractor import MockSignRuleExtractor

    return MockSignRuleExtractor()
