#!/bin/zsh
cd -- "${0:A:h}" || exit 1
if [[ -x .venv/bin/python ]]; then
    PY=.venv/bin/python
elif [[ -x /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 ]]; then
    PY=/Library/Frameworks/Python.framework/Versions/3.13/bin/python3
else
    PY=python3
fi
exec "$PY" gui.py
