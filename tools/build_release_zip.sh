#!/usr/bin/env bash
# Build download/the-lowballer.zip for uploading to the Claude app.
set -euo pipefail
cd "$(dirname "$0")/.."
rm -f download/the-lowballer.zip
mkdir -p download
tmp="$(mktemp -d)"
mkdir "$tmp/the-lowballer"
cp -r SKILL.md tactics.md scenarios scripts LICENSE "$tmp/the-lowballer/"
find "$tmp" -name '__pycache__' -prune -exec rm -rf {} +
(cd "$tmp" && zip -qr "$OLDPWD/download/the-lowballer.zip" the-lowballer)
rm -rf "$tmp"
echo "download/the-lowballer.zip"
