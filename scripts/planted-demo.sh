#!/bin/bash
# Planted-failure demo for the README first screen: runs on a scratch copy or a temp file,
# never edits the tree. Expected exit code: 1.
python3 -B -c "import os,sys,tempfile,subprocess,make_fixtures as mf; d=tempfile.mkdtemp(dir=os.environ.get('TMPDIR','/tmp')); s,sc,n=mf.make_case('truncate',d,1); sys.exit(subprocess.call([sys.executable,'-B','drill.py',str(s),str(sc),'--now',str(n)]))"
