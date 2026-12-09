# Use a compact supported Python image for the local release candidate.
FROM python:3.13-slim

# Set a stable work directory inside the image.
WORKDIR /app

# Install the declared project dependencies into the container environment.
COPY pyproject.toml README.md ./
COPY src ./src
COPY scripts ./scripts
COPY sample_docs ./sample_docs
COPY data/KnowledgeHub_Synthetic_Data_Pack ./data/KnowledgeHub_Synthetic_Data_Pack

# Install the project package and its pinned MCP/ADK demo dependencies.
RUN python -m pip install --no-cache-dir --upgrade pip && python -m pip install --no-cache-dir .

# Expose Streamlit's simple browser interface.
EXPOSE 8501

# Start the Streamlit interface; the separate FastAPI service remains optional.
CMD ["streamlit", "run", "scripts/day40_streamlit_app.py", "--server.address", "0.0.0.0", "--server.port", "8501"]
