# 2027-01-01T05:55:21
import subprocess,os
sh=lambda c:subprocess.run(c,shell=True,capture_output=True,text=True)
r=sh('python3 -m venv /tmp/v && /tmp/v/bin/pip install -q numpy scikit-learn && git clone -q --depth 1 --branch mlb-nfl-datos https://github.com/Gianlouis47/Sportlab-Universal.git /tmp/r'); print('OUT prep',r.returncode,r.stderr[-300:].replace('\n',' '))
r=sh('cd /tmp/r && MLB_CACHE=/tmp/mlb time -p /tmp/v/bin/python -m sportlab.models.mlb_ml --dia 2026-09-10')
for l in (r.stdout+r.stderr).split('\n')[-30:]: print('OUT',l[:300])
r=sh('cd /tmp/r && MLB_CACHE=/tmp/mlb /tmp/v/bin/python -m sportlab.models.mlb_ml --dia 2027-01-01; du -sh /tmp/mlb'); print('OUT hoy',r.stdout.strip(),r.stderr[-200:])
