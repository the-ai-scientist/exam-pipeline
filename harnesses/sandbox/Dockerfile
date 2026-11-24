# The sandbox image: Python with the packages of requirements.txt, and nothing else. Build it once with
#     docker build -t exam-sandbox:2 harnesses/sandbox
# and on Euler turn it into an Apptainer image with
#     apptainer build exam-sandbox.sif docker-daemon://exam-sandbox:2   (or from a registry the image was pushed to)
# Bump the tag (DEFAULT_IMAGE) and SANDBOX_VERSION in harnesses/sandbox/__init__.py whenever this file or
# requirements.txt changes. The Python version here is PYTHON_VERSION there, which the model is told; a test checks
# that both agree.
FROM python:3.12.8-slim
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && rm /tmp/requirements.txt
# matplotlib's font cache, built here once, since the container's file system is read-only and starts afresh with
# every answer; matplotlib reads it from MPLCONFIGDIR without writing to it.
ENV MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/opt/matplotlib
RUN mkdir -p /opt/matplotlib && python -c "import matplotlib.pyplot, cv2, pandas" && chmod -R a+rX /opt/matplotlib
