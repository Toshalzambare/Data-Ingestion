"""
LLM Services Module

Unified interface for multiple LLM providers:
- OpenAI (GPT-4, GPT-4o-mini, etc.)
- Anthropic (Claude)
- Google (Gemini)
- Ollama (Local models)

Uses centralized configuration from config.py
"""

import json
import requests
from typing import Optional, Generator
from abc import ABC, abstractmethod

from config import settings

# Lazy imports for optional dependencies
_openai_client = None
_anthropic_client = None
_google_model = None


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    def generate(self, prompt: str, is_json: bool = False) -> str:
        """Generate a response from the LLM."""
        pass

    @abstractmethod
    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        """Generate a streaming response from the LLM."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the provider is available/configured."""
        pass


class OpenAIProvider(LLMProvider):
    """OpenAI API provider (GPT-4, GPT-4o-mini, etc.)"""

    def __init__(self):
        self.api_key = settings.openai_api_key
        self.model = settings.openai_model
        self._client = None

    @property
    def client(self):
        global _openai_client
        if _openai_client is None and self.api_key:
            try:
                from openai import OpenAI
                _openai_client = OpenAI(api_key=self.api_key)
            except ImportError:
                print("WARNING: openai package not installed")
                return None
        return _openai_client

    def is_available(self) -> bool:
        return bool(self.api_key and self.client)

    def generate(self, prompt: str, is_json: bool = False) -> str:
        if not self.is_available():
            return "Error: OpenAI API key not configured."

        try:
            print(f"--- Sending prompt to OpenAI model: {self.model} ---")

            kwargs = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
            }

            if is_json:
                kwargs["response_format"] = {"type": "json_object"}

            response = self.client.chat.completions.create(**kwargs)
            return response.choices[0].message.content.strip()

        except Exception as e:
            print(f"!!!!!! OpenAI Error: {e} !!!!!!")
            return f"Error: Could not get response from OpenAI. Details: {e}"

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        if not self.is_available():
            yield "Error: OpenAI API key not configured."
            return

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                stream=True
            )

            for chunk in response:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            yield f"Error: {e}"


class AnthropicProvider(LLMProvider):
    """Anthropic API provider (Claude)"""

    def __init__(self):
        self.api_key = settings.anthropic_api_key
        self.model = settings.anthropic_model
        self._client = None

    @property
    def client(self):
        global _anthropic_client
        if _anthropic_client is None and self.api_key:
            try:
                import anthropic
                _anthropic_client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                print("WARNING: anthropic package not installed")
                return None
        return _anthropic_client

    def is_available(self) -> bool:
        return bool(self.api_key and self.client)

    def generate(self, prompt: str, is_json: bool = False) -> str:
        if not self.is_available():
            return "Error: Anthropic API key not configured."

        try:
            print(f"--- Sending prompt to Anthropic model: {self.model} ---")

            # Add JSON instruction if needed
            if is_json:
                prompt = f"{prompt}\n\nRespond with valid JSON only."

            message = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}]
            )

            return message.content[0].text.strip()

        except Exception as e:
            print(f"!!!!!! Anthropic Error: {e} !!!!!!")
            return f"Error: Could not get response from Anthropic. Details: {e}"

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        if not self.is_available():
            yield "Error: Anthropic API key not configured."
            return

        try:
            with self.client.messages.stream(
                model=self.model,
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt}]
            ) as stream:
                for text in stream.text_stream:
                    yield text

        except Exception as e:
            yield f"Error: {e}"


class GoogleProvider(LLMProvider):
    """Google AI provider (Gemini)"""

    def __init__(self):
        self.api_key = settings.google_api_key
        self.model_name = settings.google_model
        self._model = None

    @property
    def model(self):
        global _google_model
        if _google_model is None and self.api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                _google_model = genai.GenerativeModel(self.model_name)
            except ImportError:
                print("WARNING: google-generativeai package not installed")
                return None
        return _google_model

    def is_available(self) -> bool:
        return bool(self.api_key and self.model)

    def generate(self, prompt: str, is_json: bool = False) -> str:
        if not self.is_available():
            return "Error: Google API key not configured."

        try:
            print(f"--- Sending prompt to Google model: {self.model_name} ---")

            if is_json:
                prompt = f"{prompt}\n\nRespond with valid JSON only."

            response = self.model.generate_content(prompt)
            return response.text.strip()

        except Exception as e:
            print(f"!!!!!! Google AI Error: {e} !!!!!!")
            return f"Error: Could not get response from Google AI. Details: {e}"

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        if not self.is_available():
            yield "Error: Google API key not configured."
            return

        try:
            response = self.model.generate_content(prompt, stream=True)
            for chunk in response:
                if chunk.text:
                    yield chunk.text

        except Exception as e:
            yield f"Error: {e}"


class OllamaProvider(LLMProvider):
    """Ollama local model provider"""

    def __init__(self):
        self.api_url = settings.ollama_api_url
        self.model = settings.ollama_model

    def is_available(self) -> bool:
        try:
            response = requests.get(
                f"http://{settings.ollama_host}:{settings.ollama_port}/api/tags",
                timeout=2
            )
            return response.status_code == 200
        except:
            return False

    def generate(self, prompt: str, is_json: bool = False) -> str:
        print(f"--- Sending prompt to Ollama model: {self.model} ---")

        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False
            }

            if is_json:
                payload["format"] = "json"

            response = requests.post(self.api_url, json=payload, timeout=120)
            response.raise_for_status()

            response_json = response.json()
            return response_json.get("response", "").strip()

        except requests.exceptions.ConnectionError:
            print("!!!!!! ERROR: Could not connect to Ollama server !!!!!!")
            return "Error: Could not connect to local Ollama server."
        except Exception as e:
            print(f"!!!!!! Ollama Error: {e} !!!!!!")
            return f"Error: Could not get response from Ollama. Details: {e}"

    def generate_stream(self, prompt: str) -> Generator[str, None, None]:
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": True
            }

            response = requests.post(self.api_url, json=payload, stream=True, timeout=120)
            response.raise_for_status()

            for line in response.iter_lines():
                if line:
                    data = json.loads(line)
                    if "response" in data:
                        yield data["response"]

        except Exception as e:
            yield f"Error: {e}"


# Provider registry
_providers = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "google": GoogleProvider,
    "ollama": OllamaProvider,
}

_current_provider: Optional[LLMProvider] = None


def get_provider() -> LLMProvider:
    """Get the configured LLM provider instance."""
    global _current_provider

    if _current_provider is None:
        provider_name = settings.llm_provider.lower()

        if provider_name not in _providers:
            print(f"WARNING: Unknown provider '{provider_name}', falling back to OpenAI")
            provider_name = "openai"

        _current_provider = _providers[provider_name]()

        if not _current_provider.is_available():
            print(f"WARNING: Provider '{provider_name}' is not available, trying fallbacks...")

            # Try fallback providers in order
            fallback_order = ["openai", "anthropic", "google", "ollama"]
            for fallback in fallback_order:
                if fallback != provider_name:
                    _current_provider = _providers[fallback]()
                    if _current_provider.is_available():
                        print(f"Using fallback provider: {fallback}")
                        break

    return _current_provider


def get_llm_response(prompt: str, is_json: bool = False) -> str:
    """
    Unified LLM interface - gets a response from the configured provider.

    This is the main function to use throughout the application.
    It automatically uses the provider configured in settings.llm_provider.

    Args:
        prompt: The prompt to send to the LLM
        is_json: If True, request JSON-formatted response

    Returns:
        The LLM's response as a string
    """
    provider = get_provider()
    return provider.generate(prompt, is_json=is_json)


def get_llm_response_stream(prompt: str) -> Generator[str, None, None]:
    """
    Unified streaming LLM interface.

    Args:
        prompt: The prompt to send to the LLM

    Yields:
        Chunks of the LLM's response
    """
    provider = get_provider()
    yield from provider.generate_stream(prompt)


# Backwards compatibility aliases
def get_ollama_response(prompt: str, is_json: bool = False) -> str:
    """
    Legacy function for backwards compatibility.
    Now routes to the unified get_llm_response function.
    """
    return get_llm_response(prompt, is_json=is_json)


def get_ai_response(prompt: str, is_json: bool = False) -> str:
    """
    Legacy function for backwards compatibility.
    Now routes to the unified get_llm_response function.
    """
    return get_llm_response(prompt, is_json=is_json)


# Database model integration (for runtime model switching)
def get_model_from_db() -> Optional[str]:
    """Get the current model setting from database (if configured)."""
    try:
        from database import get_db
        from models import SystemSettings

        db = next(get_db())
        setting = db.query(SystemSettings).filter(SystemSettings.key == "llm_model").first()
        if setting:
            return setting.value
        return None
    except Exception as e:
        print(f"Error reading model from database: {e}")
        return None
    finally:
        if 'db' in locals():
            db.close()


def reset_provider():
    """Reset the provider instance (useful for testing or config changes)."""
    global _current_provider
    _current_provider = None


# Print configuration on module load (helpful for debugging)
if settings.debug:
    print(f"""
    LLM Services Configuration:
    - Provider: {settings.llm_provider}
    - Model: {settings.get_llm_model()}
    - API Key configured: {'Yes' if settings.get_llm_api_key() else 'No'}
    """)
