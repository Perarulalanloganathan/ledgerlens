FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY eval ./eval
COPY app ./app
COPY .streamlit ./.streamlit
RUN pip install --no-cache-dir ".[api,demo]"
ENV PYTHONUNBUFFERED=1
EXPOSE 8000 8501
# API by default; for the demo: docker run -p 8501:8501 IMAGE streamlit run app/streamlit_app.py --server.address 0.0.0.0
CMD ["uvicorn", "ledgerlens.api:app", "--host", "0.0.0.0", "--port", "8000"]
