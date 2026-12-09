"""
Gemini AI pipeline for the Smart Office Management System.

Modules:
    schemas.py     Pydantic models that describe the JSON Gemini must return.
    prompts.py     Versioned system instructions and prompt templates.
    context.py     Builds clean, minimal context dictionaries from the database.
    validators.py  Checks Gemini's output and builds the template fallback.
    client.py      Thin wrapper around the google-genai SDK (timeout + retry).
    services.py    One function per AI feature, with logging and caching.
    views_ai.py    The three JSON endpoints used by the frontend.
"""
