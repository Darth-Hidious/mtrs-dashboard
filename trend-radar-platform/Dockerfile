FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY config ./config
COPY plugins ./plugins
COPY web ./web
RUN pip install --no-cache-dir .
ENV TREND_RADAR_DATA_DIR=/data
EXPOSE 8080
CMD ["trend-radar", "serve", "--host", "0.0.0.0", "--port", "8080"]
