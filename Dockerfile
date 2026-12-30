FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /workspace
COPY requirements.lock /workspace/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY environment/app /workspace/app
COPY environment/fixtures /workspace/fixtures
COPY db/init /workspace/db/init
COPY instruction.md /workspace/instruction.md
RUN useradd --create-home --uid 10001 checkout && chown -R checkout:checkout /workspace
USER checkout
EXPOSE 8080
CMD ["python3", "-B", "-m", "app.main"]
