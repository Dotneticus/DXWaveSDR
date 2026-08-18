#!/usr/bin/env bash
# HorizonSDR Raspberry Pi setup (after SDRplay API is installed from sdrplay.com)
set -euo pipefail

echo "==> System packages"
sudo apt update
sudo apt install -y \
  python3-venv python3-pip python3-dev \
  libusb-1.0-0 libusb-1.0-0-dev \
  libsoapysdr-dev soapysdr-tools \
  libfftw3-dev \
  build-essential cmake git \
  nodejs npm

echo "==> SoapySDRPlay3"
if [ ! -d "$HOME/SoapySDRPlay3" ]; then
  git clone https://github.com/pothosware/SoapySDRPlay3.git "$HOME/SoapySDRPlay3"
fi
cd "$HOME/SoapySDRPlay3"
mkdir -p build && cd build
cmake ..
make -j"$(nproc)"
sudo make install
sudo ldconfig

echo "==> Probe SDRplay"
SoapySDRUtil --probe="driver=sdrplay" || {
  echo "SDRplay not detected. Install API from https://www.sdrplay.com/downloads/ then re-run."
  exit 1
}

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
echo "==> Backend venv"
cd "$ROOT/backend"
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt

echo "==> Frontend build"
cd "$ROOT/frontend"
npm install
npm run build

echo "==> Done. Start with:"
echo "  export SDR_SOURCE=soapy"
echo "  cd $ROOT/backend && source .venv/bin/activate"
echo "  uvicorn app.main:app --host 0.0.0.0 --port 8000"
