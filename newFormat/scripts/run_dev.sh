#!/bin/bash
set -e
export $(grep -v '^#' .env | xargs)
python -m src.ui.app
