"""Write the checked-in table of California ZIP Code Tabulation Areas that the
location script (make_location_tables.py) uses to place a postal code in a
county.

Run once per Census vintage, by hand, from two Census Bureau files:

    curl -O https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt
    curl -O https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2020_Gazetteer/2020_Gaz_zcta_national.zip
    unzip 2020_Gaz_zcta_national.zip
    python backend/scripts/make_ca_zcta_table.py \
        tab20_zcta520_county20_natl.txt 2020_Gaz_zcta_national.txt \
        backend/scripts/data/ca_zcta_2020.csv

Output: one row per ZCTA that overlaps a California county, with its
internal point (lat, lng) and every California county it overlaps
(5-digit FIPS, ";"-joined, sorted).
"""

import csv
import sys
from collections import defaultdict
from typing import Dict, Set, Tuple

CA_STATE_FIPS = "06"

HEADER = (
    "# California rows of the Census Bureau 2020 ZCTA-to-county relationship file "
    "(tab20_zcta520_county20_natl.txt) joined with the 2020 Gazetteer ZCTA internal "
    "points (2020_Gaz_zcta_national.txt). Written by make_ca_zcta_table.py.\n"
)


def read_counties(path: str) -> Dict[str, Set[str]]:
    out: Dict[str, Set[str]] = defaultdict(set)
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter="|")
        header = next(reader)
        i_zcta = header.index("GEOID_ZCTA5_20")
        i_county = header.index("GEOID_COUNTY_20")
        for row in reader:
            zcta, county = row[i_zcta], row[i_county]
            if zcta and county.startswith(CA_STATE_FIPS):
                out[zcta].add(county)
    return out


def read_points(path: str) -> Dict[str, Tuple[float, float]]:
    out: Dict[str, Tuple[float, float]] = {}
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter="\t")
        header = [h.strip() for h in next(reader)]
        i_geoid = header.index("GEOID")
        i_lat = header.index("INTPTLAT")
        i_lng = header.index("INTPTLONG")
        for row in reader:
            out[row[i_geoid].strip()] = (
                float(row[i_lat].strip()),
                float(row[i_lng].strip()),
            )
    return out


def main(rel_path: str, gaz_path: str, out_path: str) -> None:
    counties = read_counties(rel_path)
    points = read_points(gaz_path)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        f.write(HEADER)
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["zcta", "lat", "lng", "counties"])
        for zcta in sorted(counties):
            # A few ZCTAs in the relationship file have no Gazetteer row:
            # their point is left empty.
            point = points.get(zcta)
            lat = "" if point is None else f"{point[0]:.6f}"
            lng = "" if point is None else f"{point[1]:.6f}"
            writer.writerow([zcta, lat, lng, ";".join(sorted(counties[zcta]))])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
