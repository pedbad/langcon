# src/assessments/services/config.py

from django.conf import settings


def get_openai_model() -> str:
    """Return the configured OpenAI model. Call at request time so overrides apply."""
    return settings.OPENAI_MODEL
