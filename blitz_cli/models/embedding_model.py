import os

from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings


def get_google_embeddings(
    model: str = "models/embedding-001",
) -> GoogleGenerativeAIEmbeddings:
    try:
        load_dotenv()
    except OSError:
        pass
    return GoogleGenerativeAIEmbeddings(
        model=model,
        google_api_key=os.getenv("GOOGLE_API_KEY"),
    )


if __name__ == "__main__":
    embed = get_google_embeddings()
    print(len(embed.embed_query("hey what is up?")))
