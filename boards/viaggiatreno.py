import re
from urllib.parse import urlencode

DETAIL_URL = (
    "https://www.viaggiatreno.it/infomobilitamobile/pages/cercaTreno/cercaTreno.jsp"
)


def detail_url(number, origin, departure):
    if re.fullmatch(r"S[0-9]{5}", origin) and re.fullmatch(r"[0-9]{13}", departure):
        params = urlencode({"treno": number, "origine": origin, "datapartenza": departure})
        return f"{DETAIL_URL}?{params}"
    return DETAIL_URL
