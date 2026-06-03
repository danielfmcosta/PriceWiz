#!/bin/bash
loginctl enable-linger $USER
mkdir -p /home/$USER/.config/systemd/user/
cp /home/$USER/.pricewiz/bin/systemd-mod/*.service /home/$USER/.config/systemd/user/.
cp /home/$USER/.pricewiz/bin/systemd-mod/*.timer /home/$USER/.config/systemd/user/.
cp /home/$USER/.pricewiz/bin/systemd-mod/*.desktop /home/$USER/.config/autostart/.
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
systemctl --user daemon-reload
systemctl --user enable --now pricewiz_calc.service
systemctl --user enable --now pricewiz_fetch.timer
systemctl --user enable --now pricewiz_forecast.timer
