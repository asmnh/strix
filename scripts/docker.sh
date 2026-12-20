#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

IMAGE="strix-sandbox"
TAG="${1:-dev}"

: "${STRIX_CA_BUILDER:?Set an opaque local builder alias for this private CA}"
echo "Building $IMAGE:$TAG ..."
docker build \
  --build-arg STRIX_CA_BUILDER \
  --build-arg STRIX_PREVIOUS_CA="${STRIX_PREVIOUS_CA:-}" \
  -f "$PROJECT_ROOT/containers/Dockerfile" \
  -t "$IMAGE:$TAG" \
  "$PROJECT_ROOT"

echo "Done: $IMAGE:$TAG"
