#!/bin/bash
cd ~/Desktop/Deaf_connect
date -Is > ~/bench/06_load_start.txt
for i in $(seq 1 30); do
  .venv/bin/python -m server.tools.bench_recognition --models k16_a6 --frames 1200 > ~/bench/06_load_$i.json 2>/dev/null
done
date -Is > ~/bench/06_load_end.txt
