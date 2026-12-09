FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
RUN pip install --no-cache-dir --no-deps .

EXPOSE 8000
CMD ["uvicorn", "lead_triage.api:app", "--host", "0.0.0.0", "--port", "8000"]
