#!/bin/bash
# SP-01 합성 Django 앱을 신규 EC2에 한 번 배포한다. 운영 데이터·비밀값은 포함하지 않는다.
set -Eeuo pipefail
exec > >(tee -a /var/log/codygallery-sp01-bootstrap.log) 2>&1
trap 'echo "AWS_SP01_BOOTSTRAP_FAIL line=${LINENO}"' ERR

SOURCE_SHA=63654cf114fa9a82f633243955761936941fd6d4
SOURCE_DIR=/opt/codygallery-sp01
CONTAINER_NAME=codygallery-sp01

# AL2023 기본 curl-minimal과 curl 전체 패키지는 충돌하므로 기존 curl/tar를 사용한다.
command -v curl
command -v tar
dnf install -y docker
systemctl enable --now docker

# 메모리 1GiB 환경에서 일회성 이미지 빌드의 OOM 위험을 줄이기 위한 임시 스왑.
if ! swapon --show=NAME | grep -qx /swapfile; then
  if [ ! -e /swapfile ]; then
    dd if=/dev/zero of=/swapfile bs=1M count=512 status=none
    chmod 600 /swapfile
    mkswap /swapfile
  fi
  swapon /swapfile
fi

mkdir -p "$SOURCE_DIR"
curl --fail --location --silent --show-error --retry 3 \
  "https://github.com/kjs83036/codygallery/archive/${SOURCE_SHA}.tar.gz" \
  --output /tmp/codygallery-sp01.tar.gz
tar -xzf /tmp/codygallery-sp01.tar.gz --strip-components=1 -C "$SOURCE_DIR"
test -f "$SOURCE_DIR/spikes/sp-01/Dockerfile"
docker build --pull=false -t codygallery-sp01:aws-001 "$SOURCE_DIR/spikes/sp-01"

if docker ps -a --format '{{.Names}}' | grep -qx "$CONTAINER_NAME"; then
  echo "AWS_SP01_BOOTSTRAP_FAIL container_already_exists"
  exit 1
fi

# 외부 공개 포트 없음: SSH를 통한 로컬 포트 전달로만 측정한다.
docker run --detach --restart unless-stopped \
  --name "$CONTAINER_NAME" \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m \
  --publish 127.0.0.1:8000:8000 \
  codygallery-sp01:aws-001

for attempt in $(seq 1 20); do
  if curl --fail --silent --show-error http://127.0.0.1:8000/healthz/ >/dev/null; then
    echo "AWS_SP01_BOOTSTRAP_PASS sha=${SOURCE_SHA}"
    exit 0
  fi
  sleep 3
done
echo "AWS_SP01_BOOTSTRAP_FAIL healthz_timeout"
exit 1
