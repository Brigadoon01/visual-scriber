#!/bin/bash
set -e

# Define directories
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="$PROJECT_ROOT/backend/bin"

# Create bin directory if it doesn't exist
if [ ! -d "$BIN_DIR" ]; then
    echo "Creating directory: $BIN_DIR"
    mkdir -p "$BIN_DIR"
fi

# URLs for macOS arm64 builds (ffmpeg 6.1.1)
FFMPEG_URL="https://evermeet.cx/ffmpeg/ffmpeg-6.1.1.zip"
FFPROBE_URL="https://evermeet.cx/ffmpeg/ffprobe-6.1.1.zip"

echo "Downloading ffmpeg..."
curl -L -o ffmpeg.zip "$FFMPEG_URL"

echo "Downloading ffprobe..."
curl -L -o ffprobe.zip "$FFPROBE_URL"

echo "Extracting ffmpeg..."
unzip -o ffmpeg.zip
mv ffmpeg "$BIN_DIR/"

echo "Extracting ffprobe..."
unzip -o ffprobe.zip
mv ffprobe "$BIN_DIR/"

echo "Setting permissions..."
chmod +x "$BIN_DIR/ffmpeg"
chmod +x "$BIN_DIR/ffprobe"

echo "Cleaning up..."
rm ffmpeg.zip ffprobe.zip

echo "Done! ffmpeg and ffprobe installed to $BIN_DIR"
ls -l "$BIN_DIR"
