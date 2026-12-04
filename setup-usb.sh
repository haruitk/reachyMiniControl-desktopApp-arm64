#!/usr/bin/env bash
set -euo pipefail
trap 'result=$?; if (( result != 0 )); then printf "\nUSB setup failed; review the error above.\n"; read -r -p "Press Enter to close."; fi' EXIT
printf 'One-time Reachy Mini Lite USB setup.\n'
printf 'This installs device access rules and adds your account to dialout.\n'
printf 'Ubuntu will ask for your administrator password.\n\n'
sdk_user="$(id -un)"
sudo -v
sudo install -d -m 0755 /etc/udev/rules.d
if sudo test -f /etc/udev/rules.d/99-reachy-mini.rules; then
    sudo cp -n /etc/udev/rules.d/99-reachy-mini.rules /etc/udev/rules.d/99-reachy-mini.rules.before-sdk-setup
fi
sudo tee /etc/udev/rules.d/99-reachy-mini.rules >/dev/null <<'RULES'
SUBSYSTEM=="usb", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="55d3", MODE="0660", GROUP="dialout", TAG+="uaccess"
SUBSYSTEM=="usb", ATTRS{idVendor}=="38fb", ATTRS{idProduct}=="1001", MODE="0660", GROUP="dialout", TAG+="uaccess"
SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="55d3", MODE="0660", GROUP="dialout", TAG+="uaccess"
RULES
sudo chmod 0644 /etc/udev/rules.d/99-reachy-mini.rules
sudo usermod -aG dialout "$sdk_user"
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb
sudo udevadm trigger --subsystem-match=tty
printf '\nUSB setup complete. Log out of Ubuntu and log back in.\n'
printf 'Then unplug/replug the robot USB cable and launch Reachy Mini Lite - Motors.\n'
read -r -p 'Press Enter to close.'
