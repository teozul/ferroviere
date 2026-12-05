import re
from urllib.parse import urlencode
from urllib.request import urlopen

BASE_URL = "https://www.viaggiatreno.it"
DETAIL_URL = f"{BASE_URL}/infomobilitamobile/pages/cercaTreno/cercaTreno.jsp"
LOOKUP_URL = f"{BASE_URL}/infomobilita/resteasy/viaggiatreno/cercaNumeroTrenoTrenoAutocomplete"


def find_runs(number):
    with urlopen(f"{LOOKUP_URL}/{number}", timeout=5) as response:
        body = response.read().decode("utf-8")

    runs = {}
    for line in body.splitlines():
        label, _, key = line.partition("|")
        match = re.fullmatch(r"([0-9]+)-(S[0-9]{5})-([0-9]{13})", key.strip())
        if match and int(match[1]) == int(number):
            params = urlencode({"treno": match[1], "origine": match[2], "datapartenza": match[3]})
            runs[f"{DETAIL_URL}?{params}"] = label.strip()
    return runs
