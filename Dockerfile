FROM python:3.12-slim
WORKDIR /workspace
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.32.1 pydantic==2.10.3 pg8000==1.31.2 pytest==8.3.4
COPY environment/app /workspace/app
COPY environment/fixtures /workspace/fixtures
COPY environment/tools /workspace/tools
COPY environment/db /workspace/db
COPY instruction.md /workspace/instruction.md
RUN useradd --create-home --uid 10001 checkout && chown -R checkout:checkout /workspace
USER checkout
EXPOSE 8000
CMD ["python3", "-c", "from app.store import Store; from app.checkout_api import create_app; import uvicorn; uvicorn.run(create_app(Store()), host='0.0.0.0', port=8000)"]
