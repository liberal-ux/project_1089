from .ollama import OllamaProvider
from .groq import GroqProvider
from .cerebras import CerebrasProvider
from .gemini import GeminiProvider
from .openrouter import OpenRouterProvider

def all_providers():
    return [OllamaProvider(), GroqProvider(), CerebrasProvider(), GeminiProvider(), OpenRouterProvider()]
