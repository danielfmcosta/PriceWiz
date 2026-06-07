#!/bin/bash
mako &
squeekboard &
source /home/$USER/.pricewiz/bin/.venv/bin/activate
python3 /home/$USER/.pricewiz/bin/gui-mod/pricewiz_gui.py
