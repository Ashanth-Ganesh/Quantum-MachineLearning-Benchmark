FROM python:3.10.22-slim-bookworm@sha256:5be5aaecb962a41567bc8041f1e9e3432cb085b037fe057f9a562630b2e4b370 AS python
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 AER_NUM_THREADS=1 HOME=/tmp
WORKDIR /opt/quanbench

FROM python AS baseline-deps
COPY docker/qiskit.txt /opt/qiskit.txt
COPY docker/qiskit.lock.txt /opt/qiskit.lock.txt
RUN pip install --no-cache-dir -c /opt/qiskit.lock.txt -r /opt/qiskit.txt && pip check
COPY upstream/Quanbench/Quanbench_eval/*.py /opt/quanbench/Quanbench_eval/

FROM baseline-deps AS qiskit
COPY qbext/*.py /opt/quanbench/qbext/
USER 65534:65534
ENTRYPOINT ["python", "-m", "qbext.worker"]

FROM baseline-deps AS ml
COPY docker/ml.txt /opt/ml.txt
COPY docker/ml.lock.txt /opt/ml.lock.txt
COPY docker/cache_mnist.py /opt/cache_mnist.py
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -c /opt/ml.lock.txt -r /opt/ml.txt && pip check && python /opt/cache_mnist.py
COPY qbext/*.py /opt/quanbench/qbext/
USER 65534:65534
ENTRYPOINT ["python", "-m", "qbext.worker"]

FROM python AS frameworks
COPY docker/frameworks.txt /opt/frameworks.txt
COPY docker/frameworks.lock.txt /opt/frameworks.lock.txt
RUN pip install --no-cache-dir -c /opt/frameworks.lock.txt -r /opt/frameworks.txt && pip check
COPY qbext /opt/quanbench/qbext
USER 65534:65534
ENTRYPOINT ["python", "-m", "qbext.worker"]
