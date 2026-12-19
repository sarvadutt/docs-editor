FROM python:3.11-slim
# Run the editor on the configured HTTP port.
WORKDIR /app
COPY . .
ENV PORT=8000
EXPOSE 8000
CMD ["python", "app.py"]
