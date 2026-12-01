from dotenv import load_dotenv

from langchain.chat_models import init_chat_model

load_dotenv()
llm = init_chat_model("openai:gpt-4o", temperature=0.7, max_tokens=2000)