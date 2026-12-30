#!/bin/bash
# Usage: ./smoke_tests.sh [BASE_URL]     (default: http://localhost:8000)
BASE_URL="${1:-${BASE_URL:-http://localhost:8000}}"
fail=0

check() {  # check <name> <path> <expected substring>
  local out
  out=$(curl -s --max-time 120 "$BASE_URL$2")
  if [[ "$out" == *"$3"* ]]; then echo "PASS  $1"; else echo "FAIL  $1  ($2)"; echo "      ${out:0:300}"; fail=1; fi
}

echo "Testing $BASE_URL"
check "root"                 "/"                                                      "Server working"
check "health"               "/health"                                                '"ok":true'
check "terms search"         "/terms?search=memory&limit=5"                           "memory"
check "term studies"         "/terms/memory/studies"                                  '"count"'
check "location studies"     "/locations/0_-52_26/studies"                            '"count"'
check "decode location"      "/locations/decode?x=0&y=-52&z=26&r=10"                  '"results"'
check "query studies"        "/query/memory%20AND%20hippocampus/studies"              '"results"'
check "query NOT"            "/query/pain%20NOT%20emotion/studies"                    '"count"'
check "query coordinate"     "/query/%5B0,-52,26%5D/studies"                          '"count"'
check "query locations"      "/query/memory/locations?limit=3"                        '"total"'
check "dissociate terms"     "/dissociate/terms/posterior_cingulate/ventromedial_prefrontal" "posterior_cingulate_not_ventromedial_prefrontal"
check "dissociate locations" "/dissociate/locations/0_-52_26/-2_50_-6"                "coords_a_not_b"
check "bad query -> 400"     "/query/notarealterm12345/studies"                       '"error"'

code=$(curl -s -o /tmp/ns_map.nii.gz -w "%{http_code}" --max-time 120 "$BASE_URL/query/memory/nii?fwhm=10")
if [[ "$code" == "200" ]] && gzip -t /tmp/ns_map.nii.gz 2>/dev/null; then echo "PASS  nii map"; else echo "FAIL  nii map (HTTP $code)"; fail=1; fi

exit $fail
