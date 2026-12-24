#!/bin/bash
# VIZ Development Environment Setup
# 开发环境依赖安装脚本

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_DIR"
export UV_PROJECT_ENVIRONMENT="$PROJECT_DIR/.venv"
VIZ_UV_VERSION="$(sed -n 's/^required-version = "==\(.*\)"$/\1/p' pyproject.toml)"

# Use the uv release pinned in pyproject.toml, as CI does; do not modify shell profiles.
if ! command -v uv >/dev/null 2>&1 || [ "$(uv --version | cut -d ' ' -f 2)" != "$VIZ_UV_VERSION" ]; then
    installer="$(mktemp)"
    trap 'rm -f "$installer"' EXIT
    curl --fail --silent --show-error --location "https://astral.sh/uv/$VIZ_UV_VERSION/install.sh" -o "$installer"
    UV_NO_MODIFY_PATH=1 sh "$installer"
    export PATH="$HOME/.local/bin:$PATH"
fi

uv sync --locked --extra dev
uv pip check --python .venv/bin/python

echo "Installing development dependencies..."

# FFmpeg - for MP4 video output
if ! command -v ffmpeg &> /dev/null; then
    echo "Installing FFmpeg..."
    if command -v apt-get &> /dev/null; then
        # Two commands: set -e ignores a failure on the left of &&
        sudo apt-get update
        sudo apt-get install -y ffmpeg
    elif command -v brew &> /dev/null; then
        brew install ffmpeg
    else
        echo "Warning: Could not install FFmpeg (no apt-get or brew found)"
    fi
else
    echo "FFmpeg already installed"
fi

# Editor type analysis is provided by the configured Pylance extension.
# Python runtime, test and build packages all come from uv.lock above.

echo "Development environment setup complete!"
