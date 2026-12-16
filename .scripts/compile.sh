#!/bin/bash
set -euo pipefail

python3 -B ./.scripts/shared_enums.py normalize \
    --flatdata-schema .schema/flatdata \
    --excel-schema .schema/excel

# For each the .schema files, compile them into .go files
for schema in .schema/flatdata/*.fbs; do
    ./.scripts/flatc -o go -g --go-namespace flatdata --go-module-name github.com/arisu-archive/plana-flatbuffers/go "$schema"
    ./.scripts/flatc -o python --python --gen-object-api "$schema"
done

tmp_excel_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_excel_dir"' EXIT
python3 -B ./.scripts/shared_enums.py stage-flat-view \
    --flatdata-schema .schema/flatdata \
    --excel-schema .schema/excel \
    --output "$tmp_excel_dir"

# Compile Excel schemas into Go and Python object APIs.
for schema in .schema/excel/*.fbs; do
    base="$(basename "$schema")"
    ./.scripts/flatc -o go -g --go-namespace excel --go-module-name github.com/arisu-archive/plana-flatbuffers/go "$tmp_excel_dir/$base"
    ./.scripts/flatc -o python --python --gen-object-api "$schema"
done

python3 -B ./.scripts/shared_enums.py emit-aliases \
    --flatdata-schema .schema/flatdata \
    --excel-schema .schema/excel \
    --go-flatdata-dir go/flatdata \
    --go-excel-dir go/excel \
    --go-module github.com/arisu-archive/plana-flatbuffers/go \
    --python-flatdata-dir python/FlatData \
    --python-excel-dir python/MX/Data/Excel
