#!/bin/bash
loginctl enable-linger $USER
mkdir -p /home/$USER/.config/systemd/user/
cp /home/$USER/.pricewiz/bin/systemd-mod/*.service /home/$USER/.config/systemd/user/.
cp /home/$USER/.pricewiz/bin/systemd-mod/*.timer /home/$USER/.config/systemd/user/.
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
systemctl --user daemon-reload
systemctl --user enable --now calc.service
systemctl --user enable --now gui.service
systemctl --user enable --now fetch.timer
systemctl --user enable --now forecast.timer