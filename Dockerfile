FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/artifact/src \
    MPLCONFIGDIR=/artifact/.cache/matplotlib

WORKDIR /artifact

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements.txt

COPY . ./

CMD ["python", "scripts/verify_reference_results.py"]
