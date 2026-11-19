# The sandbox image: Python with the packages the models may use, and nothing else. Build it once with
#     docker build -t exam-sandbox:1 harnesses/sandbox
# and on Euler turn it into an Apptainer image with
#     apptainer build exam-sandbox.sif docker-daemon://exam-sandbox:1   (or from a registry the image was pushed to)
# Bump the tag, and SANDBOX_VERSION in harnesses/sandbox/__init__.py, whenever this file changes.
FROM python:3.12.8-slim
RUN pip install --no-cache-dir numpy==2.1.3 scipy==1.14.1 sympy==1.13.3 matplotlib==3.9.2
# matplotlib's font cache, built here once, since the container's file system is read-only and starts afresh with
# every answer; matplotlib reads it from MPLCONFIGDIR without writing to it.
ENV MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR=/opt/matplotlib
RUN mkdir -p /opt/matplotlib && python -c "import matplotlib.pyplot" && chmod -R a+rX /opt/matplotlib
