from dotenv import load_dotenv
import os

from langchain.chat_models import init_chat_model

load_dotenv()
os.environ["OPENAI_API_KEY"] = os.getenv("OPENAI_API_KEY")
llm = init_chat_model("openai:gpt-4o", temperature=0.7, max_tokens=2000)