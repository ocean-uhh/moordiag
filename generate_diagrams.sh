#!/usr/bin/env bash
set -euo pipefail
#moordiag hardware config/dsK2_manual.mooring.yaml -o example_output
#moordiag single config/dsK3_manual.mooring.yaml -o example_output 
moordiag enrich config/dsG3_manual.mooring.yaml

moordiag array config/dsTriangles_2026.array.yaml -o example_output --enrich --no-hab