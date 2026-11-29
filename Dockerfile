FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN python -m unittest -v
ENV PORT=8000
EXPOSE 8000
CMD ["python", "app.py"]
