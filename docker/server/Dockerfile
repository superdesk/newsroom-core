FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive 

RUN apt-get update && apt-get install -y --no-install-recommends \
python3 python3-dev python3-pip python3-venv git gcc mongo-tools mongodb-clients curl \
# lxml
libxml2-dev libxslt-dev \
# PIL
libjpeg-dev zlib1g-dev \
# magic
libmagic-dev \
# windows
dos2unix \
# xmlsec
pkg-config libxml2-dev libxmlsec1-dev \
&& rm -rf /var/lib/apt/lists/* 

# setup venv
ENV VIRTUAL_ENV=/opt/venv
RUN python3 -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

ENV PYTHONUNBUFFERED=1
ENV C_FORCE_ROOT=False
ENV CELERYBEAT_SCHEDULE_FILENAME=/tmp/celerybeatschedule.db
ENV TZ=Europe/London

# install server
WORKDIR /opt/newsroom/
COPY pyproject.toml ./
COPY . ./
RUN python3 -m pip install -Ue .

# fix line endings when running docker on windows
RUN dos2unix scripts/start.sh

ENTRYPOINT ["bash", "/opt/newsroom/scripts/start.sh"]
CMD ["honcho", "start", "-p 5050"]
