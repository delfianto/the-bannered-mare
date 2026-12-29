"""Reusable parameter schemas and user-facing parameter descriptions."""

from typing import Any, Literal, NotRequired, TypedDict


class NumericParameterSchema(TypedDict):
    """Schema for numeric parameters (int, float)."""

    type: Literal["int", "float"]
    default: NotRequired[int | float]
    min_value: NotRequired[int | float]
    max_value: NotRequired[int | float]


class StringParameterSchema(TypedDict):
    """Schema for string parameters."""

    type: Literal["string"]
    default: NotRequired[str]


class BooleanParameterSchema(TypedDict):
    """Schema for boolean parameters."""

    type: Literal["boolean"]
    default: NotRequired[bool]


class EnumParameterSchema(TypedDict):
    """Schema for enum parameters (string with predefined values)."""

    type: Literal["enum"]
    default: NotRequired[str]
    str_values: list[str]


class ListParameterSchema(TypedDict):
    """Schema for list parameters (e.g. list of strings or objects)."""

    type: Literal["list"]
    default: NotRequired[list[Any]]
    item_schema: ParameterSchema


class ObjectParameterSchema(TypedDict):
    """Schema for object/dict parameters."""

    type: Literal["object"]
    default: NotRequired[dict[str, Any]]
    properties: NotRequired[dict[str, ParameterSchema]]


class JsonParameterSchema(TypedDict):
    """Schema for raw JSON parameters (e.g. response_format)."""

    type: Literal["json"]
    default: NotRequired[dict[str, Any] | None]


ParameterSchema = (
    NumericParameterSchema
    | StringParameterSchema
    | BooleanParameterSchema
    | EnumParameterSchema
    | ListParameterSchema
    | ObjectParameterSchema
    | JsonParameterSchema
)

# ---------------------------------------------------------------------------
# Reusable parameter schema blocks
# ---------------------------------------------------------------------------

TEMPERATURE: NumericParameterSchema = {
    "type": "float",
    "default": 1.0,
    "min_value": 0.0,
    "max_value": 2.0,
}

# Anthropic caps temperature at 1.0 and treats temperature and top_p as mutually
# exclusive on Claude 4.x, so neither carries a default.
CLAUDE_TEMPERATURE: NumericParameterSchema = {
    "type": "float",
    "min_value": 0.0,
    "max_value": 1.0,
}

CLAUDE_TOP_P: NumericParameterSchema = {
    "type": "float",
    "min_value": 0.0,
    "max_value": 1.0,
}

TOP_P: NumericParameterSchema = {
    "type": "float",
    "default": 1.0,
    "min_value": 0.0,
    "max_value": 1.0,
}

TOP_P_95: NumericParameterSchema = {
    "type": "float",
    "default": 0.95,
    "min_value": 0.0,
    "max_value": 1.0,
}

TOP_K: NumericParameterSchema = {
    "type": "int",
    "default": 40,
    "min_value": 1,
}

MIN_P: NumericParameterSchema = {
    "type": "float",
    "default": 0.0,
    "min_value": 0.0,
    "max_value": 1.0,
}

TOP_A: NumericParameterSchema = {
    "type": "float",
    "default": 0.0,
    "min_value": 0.0,
    "max_value": 1.0,
}

FREQUENCY_PENALTY: NumericParameterSchema = {
    "type": "float",
    "default": 0.0,
    "min_value": -2.0,
    "max_value": 2.0,
}

PRESENCE_PENALTY: NumericParameterSchema = {
    "type": "float",
    "default": 0.0,
    "min_value": -2.0,
    "max_value": 2.0,
}

REPETITION_PENALTY: NumericParameterSchema = {
    "type": "float",
    "default": 1.0,
    "min_value": 0.0,
    "max_value": 2.0,
}

REPEAT_PENALTY: NumericParameterSchema = {
    "type": "float",
    "default": 1.0,
    "min_value": 0.0,
    "max_value": 2.0,
}

STOP_LIST: ListParameterSchema = {
    "type": "list",
    "item_schema": {"type": "string"},
}

STREAM: BooleanParameterSchema = {"type": "boolean", "default": True}

RESPONSE_FORMAT: JsonParameterSchema = {"type": "json", "default": None}

GEMINI_SAFETY_SETTINGS: dict[str, Any] = {
    "type": "list",
    "default": [
        {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
        {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
    ],
    "item_schema": {
        "type": "object",
        "properties": {
            "category": {
                "type": "enum",
                "str_values": [
                    "HARM_CATEGORY_HARASSMENT",
                    "HARM_CATEGORY_HATE_SPEECH",
                    "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                    "HARM_CATEGORY_DANGEROUS_CONTENT",
                    "HARM_CATEGORY_CIVIC_INTEGRITY",
                ],
            },
            "threshold": {
                "type": "enum",
                "default": "BLOCK_NONE",
                "str_values": [
                    "OFF",
                    "BLOCK_NONE",
                    "BLOCK_ONLY_HIGH",
                    "BLOCK_MEDIUM_AND_ABOVE",
                    "BLOCK_LOW_AND_ABOVE",
                ],
            },
        },
    },
}

# Community sampler knobs rejected by native OpenAI and xAI endpoints.
OPENAI_REJECTED_SAMPLERS: list[str] = ["top_k", "min_p", "top_a", "repetition_penalty"]

OPENAI_SAMPLING: dict[str, Any] = {
    "temperature": TEMPERATURE,
    "top_p": TOP_P,
    "frequency_penalty": FREQUENCY_PENALTY,
    "presence_penalty": PRESENCE_PENALTY,
    "stop": STOP_LIST,
    "stream": STREAM,
    "response_format": RESPONSE_FORMAT,
}

OPENAI_THINKING_COMMON: dict[str, Any] = {
    "stop": STOP_LIST,
    "stream": STREAM,
    "response_format": RESPONSE_FORMAT,
}

XAI_BASE: dict[str, Any] = {
    "temperature": TEMPERATURE,
    "top_p": TOP_P,
    "stream": STREAM,
}

GEMINI_BUDGET_SAMPLING: dict[str, Any] = {
    "temperature": TEMPERATURE,
    "top_p": TOP_P_95,
    "top_k": TOP_K,
    "stop_sequences": STOP_LIST,
    "frequency_penalty": FREQUENCY_PENALTY,
    "presence_penalty": PRESENCE_PENALTY,
    "safety_settings": GEMINI_SAFETY_SETTINGS,
}

GEMINI_LEVEL_SAMPLING: dict[str, Any] = {
    "stop_sequences": STOP_LIST,
    "safety_settings": GEMINI_SAFETY_SETTINGS,
}

CLAUDE_SAMPLING_BASE: dict[str, Any] = {
    "temperature": CLAUDE_TEMPERATURE,
    "top_p": CLAUDE_TOP_P,
    "top_k": TOP_K,
    "stop_sequences": STOP_LIST,
    "stream": STREAM,
    "system": {"type": "string"},
    "thinking": {
        "type": "object",
        "properties": {
            "type": {"type": "enum", "str_values": ["enabled", "disabled"]},
            "budget_tokens": {"type": "int", "min_value": 1024, "max_value": 32000},
        },
    },
    "metadata": {"type": "object"},
}

CLAUDE_ADAPTIVE_SAMPLING_BASE: dict[str, Any] = {
    "temperature": CLAUDE_TEMPERATURE,
    "top_p": CLAUDE_TOP_P,
    "top_k": {**TOP_K, "max_value": 500},
    "stop_sequences": STOP_LIST,
    "stream": STREAM,
    "system": {"type": "string"},
    "effort": {
        "type": "enum",
        "default": "medium",
        "str_values": ["low", "medium", "high", "max"],
    },
    "thinking": {
        "type": "object",
        "properties": {
            "type": {"type": "enum", "str_values": ["adaptive", "enabled", "disabled"]},
        },
    },
    "metadata": {"type": "object"},
}

CLAUDE_ADAPTIVE_NO_SAMPLING_BASE: dict[str, Any] = {
    "stop_sequences": STOP_LIST,
    "stream": STREAM,
    "system": {"type": "string"},
    "effort": {
        "type": "enum",
        "default": "medium",
        "str_values": ["low", "medium", "high", "xhigh", "max"],
    },
    "thinking": {
        "type": "object",
        "properties": {
            "type": {"type": "enum", "str_values": ["adaptive", "disabled", "between_tools"]},
        },
    },
    "metadata": {"type": "object"},
}

OPEN_COMPAT_BASE: dict[str, Any] = {
    "max_tokens": {"type": "int", "default": 4096, "min_value": 1, "max_value": 131072},
    "temperature": TEMPERATURE,
    "top_p": TOP_P,
    "top_k": TOP_K,
    "min_p": MIN_P,
    "top_a": TOP_A,
    "frequency_penalty": FREQUENCY_PENALTY,
    "presence_penalty": PRESENCE_PENALTY,
    "repetition_penalty": REPETITION_PENALTY,
    "stop": STOP_LIST,
    "seed": {"type": "int"},
    "stream": STREAM,
    "response_format": RESPONSE_FORMAT,
}

# ---------------------------------------------------------------------------
# User-facing parameter descriptions served by /api/models/parameter-docs
# ---------------------------------------------------------------------------

PARAMETER_DEFINITIONS: dict[str, dict[str, str]] = {
    "temperature": {
        "label": "Temperature (Creativity)",
        "short_info": "Controls how predictable or wild the character's responses are.",
        "detailed_info": (
            "Determines how 'safe' the AI plays it. Low values (0.5-0.7) keep characters "
            "consistent and logical. Higher values (0.85-1.0+) allow for more varied phrasing "
            "and plot twists."
        ),
    },
    "top_p": {
        "label": "Top P (Nucleus Sampling)",
        "short_info": "Filters out unlikely words. Determines vocabulary breadth.",
        "detailed_info": (
            "Acts as a sanity filter. A value of 0.9 means the AI only considers the top 90% of "
            "likely words. Leave at 1.0 for the full vocabulary."
        ),
    },
    "top_k": {
        "label": "Top K",
        "short_info": "Hard limit on vocabulary choices. Stabilizes output.",
        "detailed_info": (
            "Strictly limits the AI to choosing from the top K best words. Higher values (40-100) "
            "allow for more literary flair."
        ),
    },
    "min_p": {
        "label": "Min P (Tail Cutoff)",
        "short_info": "Drops words below a share of the top word's probability.",
        "detailed_info": (
            "Sets a floor relative to the single most likely token so prose stays coherent at "
            "higher temperatures. 0 disables it. Honored by local runtimes and OpenRouter."
        ),
    },
    "top_a": {
        "label": "Top A",
        "short_info": "Scales the probability cutoff quadratically with the top token.",
        "detailed_info": (
            "Adaptive tail filter honored by some OpenRouter and local runtimes. 0 disables it."
        ),
    },
    "frequency_penalty": {
        "label": "Frequency Penalty (Repetition)",
        "short_info": "Punishes words that have been used many times.",
        "detailed_info": (
            "Prevents characters from getting stuck repeating the same phrasing. Push too high "
            "and grammar can break down."
        ),
    },
    "presence_penalty": {
        "label": "Presence Penalty (Variety)",
        "short_info": "Punishes words that have appeared at least once.",
        "detailed_info": (
            "Encourages introducing new topics and words rather than dwelling on the current scene."
        ),
    },
    "repetition_penalty": {
        "label": "Repetition Penalty",
        "short_info": "Multiplicative anti-repeat control (open-weight models).",
        "detailed_info": (
            "1.0 = off; RP typically uses 1.05-1.15. Used by open-weight models via OpenRouter."
        ),
    },
    "repeat_penalty": {
        "label": "Repeat Penalty (Local)",
        "short_info": "llama.cpp/Ollama anti-repeat control.",
        "detailed_info": (
            "The local-runtime equivalent of repetition penalty (Ollama / LM Studio / llama.cpp). "
            "1.0 = off."
        ),
    },
    "max_completion_tokens": {
        "label": "Max Response Length (OpenAI/xAI)",
        "short_info": "Hard limit on how much the character can write.",
        "detailed_info": "Maximum tokens generated by OpenAI and xAI models.",
    },
    "max_tokens": {
        "label": "Max Response Length (Tokens)",
        "short_info": "Hard limit on how much the character can write.",
        "detailed_info": "Maximum tokens generated by Anthropic, OpenRouter, and local models.",
    },
    "max_output_tokens": {
        "label": "Max Response Length (Google)",
        "short_info": "Hard limit on how much the character can write.",
        "detailed_info": "Maximum tokens generated by Google Gemini models.",
    },
    "num_ctx": {
        "label": "Context Window (Ollama)",
        "short_info": "Maximum context length for local models.",
        "detailed_info": "Controls how much chat history Ollama keeps in memory.",
    },
    "stop": {
        "label": "Stop Sequences (OpenAI)",
        "short_info": "Keywords that force the AI to stop typing immediately.",
        "detailed_info": "Prevents the AI from continuing past natural turn boundaries.",
    },
    "stop_sequences": {
        "label": "Stop Sequences (Anthropic/Google)",
        "short_info": "Keywords that force the AI to stop typing immediately.",
        "detailed_info": "Stops generation for Anthropic and Google models.",
    },
    "reasoning_effort": {
        "label": "Reasoning Effort",
        "short_info": "How hard the model thinks before replying.",
        "detailed_info": (
            "Controls reasoning depth on OpenAI/OpenRouter reasoning models. Lower values keep "
            "chat faster and leave more room for the visible reply."
        ),
    },
    "thinking": {
        "label": "Thinking Mode (Claude)",
        "short_info": "Enable internal monologue before speaking.",
        "detailed_info": (
            "Controls Claude thinking mode (adaptive, enabled, disabled, or between_tools)."
        ),
    },
    "effort": {
        "label": "Effort Level (Claude)",
        "short_info": "Controls adaptive thinking depth on newer Claude models.",
        "detailed_info": "Lower values keep replies fast; higher values deepen reasoning.",
    },
    "thinking_level": {
        "label": "Thinking Level (Gemini 3+/Gemma 4)",
        "short_info": "Depth of reasoning in Gemini 3.x/4.x and Gemma 4 models.",
        "detailed_info": "Controls reasoning effort via minimal/low/medium/high tiers.",
    },
    "thinking_budget": {
        "label": "Thinking Budget (Gemini 2.5)",
        "short_info": "Token budget for internal reasoning.",
        "detailed_info": "-1 = dynamic, 0 = off (where supported).",
    },
    "media_resolution": {
        "label": "Media Resolution (Gemini)",
        "short_info": "Token budget for images/video in the prompt.",
        "detailed_info": "Controls how finely Gemini tokenizes visual inputs.",
    },
    "verbosity": {
        "label": "Verbosity",
        "short_info": "Controls response verbosity on models that support it.",
        "detailed_info": "Lower values keep replies concise; higher values elaborate further.",
    },
    "agent_count": {
        "label": "Agent Count (Grok Multi-Agent)",
        "short_info": "Number of parallel agents Grok orchestrates.",
        "detailed_info": "Applies only to Grok multi-agent variants.",
    },
    "system": {
        "label": "System Prompt Override",
        "short_info": "Core instructions defining the world and character.",
        "detailed_info": "Normally managed automatically by the character card and template.",
    },
    "metadata": {
        "label": "Request Metadata (Claude)",
        "short_info": "Custom metadata for request tracking.",
        "detailed_info": "Optional metadata forwarded to Anthropic.",
    },
    "safety_settings": {
        "label": "Safety Filters (Gemini)",
        "short_info": "Content filtering sensitivity.",
        "detailed_info": "Defaults to BLOCK_NONE for RP categories.",
    },
    "response_format": {
        "label": "Response Format",
        "short_info": "Force JSON or Text structure.",
        "detailed_info": "Optional structured-output constraint.",
    },
    "stream": {
        "label": "Stream Response",
        "short_info": "Typewriter effect.",
        "detailed_info": "Streams SSE tokens as they are generated.",
    },
    "seed": {
        "label": "Seed",
        "short_info": "Optional deterministic sampling seed.",
        "detailed_info": "Negative values are stripped automatically before provider dispatch.",
    },
}
