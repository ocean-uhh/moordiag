#!/usr/bin/env bash
set -euo pipefail

# Hardware diagrams
moordiag hardware config/dsG1_manual.mooring.yaml -o example_output
#moordiag hardware config/dsG2_manual.mooring.yaml -o example_output
#moordiag hardware config/dsG3_manual.mooring.yaml -o example_output
#moordiag hardware config/dsK1_manual.mooring.yaml -o example_output
#moordiag hardware config/dsK2_manual.mooring.yaml -o example_output
#moordiag hardware config/dsK3_manual.mooring.yaml -o example_output


# Single mooring diagrams
moordiag single config/dsG1_manual.mooring.yaml -o example_output
#moordiag single config/dsG2_manual.mooring.yaml -o example_output
#moordiag single config/dsG3_manual.mooring.yaml -o example_output
#moordiag single config/dsK1_manual.mooring.yaml -o example_output
#moordiag single config/dsK2_manual.mooring.yaml -o example_output
#moordiag single config/dsK3_manual.mooring.yaml -o example_output

# Array diagram (re-enriches all moorings)
moordiag enrich config/dsG1_manual.mooring.yaml -o example_output
moordiag array config/dsTriangles_2026.array.yaml -o example_output --enrich --no-hab
