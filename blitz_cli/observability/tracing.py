import os

import requests
from dotenv import load_dotenv
from langfuse import Langfuse
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_fixed

try:
    from langfuse.langchain import CallbackHandler  # type: ignore[assignment]
except ImportError:
    CallbackHandler = None  # type: ignore[assignment]


@retry(
    stop=stop_after_attempt(3),
    wait=wait_fixed(2),
    retry=retry_if_exception_type((requests.exceptions.RequestException,)),
    reraise=True,
)
def init_langfuse() -> Langfuse:
    try:
        load_dotenv()
    except OSError:
        pass
    return Langfuse(
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        host="https://us.cloud.langfuse.com",
    )


if __name__ == "__main__":
    print(init_langfuse())
