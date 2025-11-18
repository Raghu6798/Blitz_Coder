import os 
from dotenv import load_dotenv 
from langchain_google_genai import GoogleGenerativeAIEmbeddings

load_dotenv()

embed = GoogleGenerativeAIEmbeddings(
    model="models/embedding-001",
    google_api_key=os.getenv("GOOGLE_API_KEY"),
)

print(len(embed.embed_query("hey what is up?")))