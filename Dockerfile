FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HF_HOME=/app/.hf
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt
COPY . .
# База и индекс собираются при сборке образа (модель e5 скачивается один раз)
RUN python scripts/build_index.py
EXPOSE 8000
# Ключ передаётся при запуске: docker run -e ANTHROPIC_API_KEY=... -p 8000:8000 mura-ai
# Лимиты расходов: MURA_PER_IP_PER_MIN (по умолчанию 6), MURA_DAILY_LLM_LIMIT (по умолчанию 300)
# Hugging Face Spaces запускает контейнер от пользователя с uid 1000: ему нужна запись в data/ (кэш, таблица лидеров)
RUN useradd -m -u 1000 user && chown -R user /app
USER user
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000"]
