import os

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

if __name__ == "__main__":
    llm = ChatGoogleGenerativeAI(
        model="gemini-3.1-flash-lite",
        api_key=os.getenv("GOOGLE_API_KEY"),
    )
    print(llm.invoke("Hey man what is up").content)
