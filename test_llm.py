
import os
from dotenv import load_dotenv
from openai import OpenAI

# Загружаем настройки из .env
load_dotenv()

api_key = os.getenv("LLM_API_KEY")
base_url = os.getenv("LLM_API_BASE_URL")
model = os.getenv("LLM_MODEL")

if not all([api_key, base_url, model]):
    raise ValueError("Не все настройки LLM заполнены в .env")

# Подключаемся к Yandex AI Studio
client = OpenAI(
    api_key=api_key,
    base_url=base_url
)

# Отправляем тестовый запрос
response = client.chat.completions.create(
    model=model,
    messages=[
        {
            "role": "user",
            "content": "Ответь одной фразой: подключение работает!"
        }
    ]
)

print("Ответ нейросети:")
print(response.choices[0].message.content)
