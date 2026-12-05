import re
from urllib.parse import urlencode

DETAIL_URL = (
    "https://www.viaggiatreno.it/infomobilitamobile/pages/cercaTreno/cercaTreno.jsp"
)
TRENITALIA_BRANDS = {
    "TRENITALIA", "FRECCIAROSSA", "FRECCIARGENTO", "FRECCIABIANCA",
    "INTERCITY", "INTERCITY NOTTE",
}


def valid_train_number(number):
    return bool(re.fullmatch(r"[0-9]{1,6}", number))


def supports_board_train(train):
    return (
        train["operator"].upper() in TRENITALIA_BRANDS
        and train["category"].upper() != "BUS"
        and valid_train_number(train["number"])
    )


def detail_url(number, origin, departure):
    if re.fullmatch(r"S[0-9]{5}", origin) and re.fullmatch(r"[0-9]{13}", departure):
        params = urlencode({"treno": number, "origine": origin, "datapartenza": departure})
        return f"{DETAIL_URL}?{params}"
    return DETAIL_URL
