# Stopgap scanner image (agent/scan.py). Built once with network; scans run with --network none.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN pip install --no-cache-dir slither-analyzer==0.11.6 crytic-compile==0.4.2 \
 && useradd -u 1000 -m scanner
USER 1000:1000
ENTRYPOINT ["slither"]
