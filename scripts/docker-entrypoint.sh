#!/bin/sh
set -e
python3 -m harness eval
python3 -m harness pipeline eval --out ./runs/cloudnova
