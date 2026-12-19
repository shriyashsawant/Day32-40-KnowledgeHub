FROM python:3.13-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY backend ./backend
COPY frontend ./frontend
COPY .streamlit ./.streamlit
COPY run.sh ./
COPY data/KnowledgeHub_Synthetic_Data_Pack ./data/KnowledgeHub_Synthetic_Data_Pack

RUN python -m venv .venv \
    && .venv/bin/python -m pip install --no-cache-dir --upgrade pip \
    && .venv/bin/python -m pip install --no-cache-dir .

EXPOSE 8001 8501

CMD ["./run.sh"]
