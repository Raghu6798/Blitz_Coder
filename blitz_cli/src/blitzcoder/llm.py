"""LLM initialization, retry logic, API key setup, and error-log analysis."""

from __future__ import annotations

import os
import sys
from typing import List, Optional

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from rich.panel import Panel
from rich.prompt import Prompt
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from blitzcoder.common import extract_text_content, safe_load_dotenv
from blitzcoder.ui import console, show_error, show_info, show_success

try:
    from google.api_core import exceptions as google_exceptions
except ImportError:

    class google_exceptions:  # type: ignore[no-redef]
        InternalServerError = type("InternalServerError", (Exception,), {})
        ServiceUnavailable = type("ServiceUnavailable", (Exception,), {})
        DeadlineExceeded = type("DeadlineExceeded", (Exception,), {})
        ResourceExhausted = type("ResourceExhausted", (Exception,), {})
        Aborted = type("Aborted", (Exception,), {})


safe_load_dotenv()

RETRYABLE_EXCEPTIONS = (
    google_exceptions.InternalServerError,
    google_exceptions.ServiceUnavailable,
    google_exceptions.DeadlineExceeded,
    google_exceptions.ResourceExhausted,
    google_exceptions.Aborted,
)

DEFAULT_MODEL = "gemini-3.1-flash-lite"
gemini_2_flash: Optional["RetryingChatGoogleGenerativeAI"] = None

error_logs_prompt = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Hey take a look at the error logs: {error_logs} and tell me how can I resolve them",
        ),
        ("user", "{error_logs}"),
    ]
)


class RetryingChatGoogleGenerativeAI(ChatGoogleGenerativeAI):
    """ChatGoogleGenerativeAI subclass with exponential-backoff retries on transient errors."""

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        reraise=True,
    )
    def invoke(self, *args, **kwargs):
        return super().invoke(*args, **kwargs)

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        reraise=True,
    )
    async def ainvoke(self, *args, **kwargs):
        return await super().ainvoke(*args, **kwargs)

    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(RETRYABLE_EXCEPTIONS),
        reraise=True,
    )
    def stream(self, *args, **kwargs):
        yield from super().stream(*args, **kwargs)


def initialize_gemini_2_flash(
    api_key: Optional[str] = None, model: str = DEFAULT_MODEL
) -> RetryingChatGoogleGenerativeAI:
    """Initialize and cache the Gemini model with the provided or environment API key."""
    global gemini_2_flash
    api_key_to_use = api_key or os.getenv("GOOGLE_API_KEY")
    if not api_key_to_use:
        raise ValueError("GOOGLE_API_KEY is required to initialize the Gemini model")

    gemini_2_flash = RetryingChatGoogleGenerativeAI(
        model=model, api_key=api_key_to_use, max_tokens=100000
    )
    return gemini_2_flash


def get_gemini_2_flash(model: str = DEFAULT_MODEL) -> RetryingChatGoogleGenerativeAI:
    """Return the cached Gemini model instance, initializing it on first use."""
    global gemini_2_flash
    if gemini_2_flash is None:
        initialize_gemini_2_flash(model=model)
    assert gemini_2_flash is not None
    return gemini_2_flash


def get_gemini_model(model: str = DEFAULT_MODEL) -> RetryingChatGoogleGenerativeAI:
    """Create a Gemini model instance using the current GOOGLE_API_KEY."""
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("GOOGLE_API_KEY environment variable is not set")
    return RetryingChatGoogleGenerativeAI(
        model=model, api_key=api_key, max_tokens=100000
    )


def validate_google_api_key(api_key: str) -> bool:
    """Validate a Google Gemini API key with a lightweight probe."""
    try:
        model = RetryingChatGoogleGenerativeAI(model=DEFAULT_MODEL, api_key=api_key)
        model.invoke(["Hello"])
        return True
    except Exception as e:
        show_error(f"API key validation failed: {e}")
        return False


def setup_api_keys() -> None:
    """Ensure GOOGLE_API_KEY is set in the environment."""
    if not os.getenv("GOOGLE_API_KEY"):
        console.print(
            Panel.fit(
                "[bold]🔑 Google Gemini API Key Required[/bold]\n\n"
                "BlitzCoder uses Google's Gemini model. Please provide your API key.",
                border_style="cyan",
            )
        )
        google_api_key = Prompt.ask(
            "🔑 [bold green]Paste your Gemini API key[/bold green]", password=True
        )
        if not validate_google_api_key(google_api_key):
            show_error("Invalid Gemini API key. Please restart and try again.")
            sys.exit(1)
        os.environ["GOOGLE_API_KEY"] = google_api_key
        show_success("Gemini API key validated and set for this session.")
    else:
        show_success("Gemini API key found in environment variables.")

    try:
        initialize_gemini_2_flash()
    except Exception as e:
        show_error(f"Failed to initialize Gemini model: {e}")
        sys.exit(1)



def send_error_logs_to_agent(error_logs: List[str]) -> None:
    """Send captured error logs to Gemini for diagnostics and resolution hints."""
    if not error_logs:
        show_info("No error logs to send to the agent.")
        return
    logs_text = "".join(error_logs)
    prompt = error_logs_prompt.format(error_logs=logs_text)
    show_info("\n--- Sending error logs to Gemini ---")
    response = get_gemini_2_flash().invoke(prompt)
    show_info("\n--- Gemini Response ---")
    show_info(extract_text_content(response.content))
