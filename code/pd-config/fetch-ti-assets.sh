#!/bin/sh
# Fetch the TI register XML that decode.py reads (TI-licensed, kept out of git).
set -e
cd "$(dirname "$0")"
mkdir -p ti
B=https://dev.ti.com/gallery/view/USBPD/USBCPD_Application_Customization_Tool/ver/2.0.2/src/assets
curl -fsSL -o ti/TPS25751x_D_intel_Register_Detail_V0.8.xml \
  "$B/xml-assets/TPS25751x_D_intel_Register_Detail_V0.8.xml"
echo "ok: ti/TPS25751x_D_intel_Register_Detail_V0.8.xml"
