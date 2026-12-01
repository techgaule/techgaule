FROM ctfd/ctfd:3.8.9

USER root
RUN pip install --no-cache-dir psycopg2-binary==2.9.10
COPY plugins/techgaule_identity /opt/CTFd/CTFd/plugins/techgaule_identity
USER 1001
