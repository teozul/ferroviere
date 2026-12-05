# Ferroviere

Live arrival and departure boards for Italian railway stations. Django fetches the public RFI station directory and monitors, and HTMX swaps the rendered search and board results. The station directory is cached in memory for an hour. Board data is fetched on demand.

## Local development

Use Python 3.14.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
DEBUG=1 python manage.py runserver
```

Open [the local app](http://127.0.0.1:8000/) and search for a station such as Roma Tiburtina. The Search button and board links also work with JavaScript disabled.

```sh
python manage.py check
python manage.py test
```

## Render deployment

Connect this repository as a new Blueprint from the Render dashboard and apply [render.yaml](render.yaml). The Blueprint uses the Haisoloquesto pattern with a Python web service in Frankfurt, GitHub checks before automatic deploys, Gunicorn, and WhiteNoise. Render generates `SECRET_KEY` and supplies `RENDER_EXTERNAL_HOSTNAME` and `PORT`. The app needs no database or RFI credentials.

The build runs the Django tests and collects static assets. Render checks `/health/` independently of RFI availability. After deploying, search for a station and open both board types to confirm the service can reach RFI.

[Render's Django deployment guide](https://render.com/docs/deploy-django)

## Install on iPhone

Open the deployed site in Safari. From the Share menu, choose **Add to Home Screen**, turn on **Open as Web App**, and tap **Add**. Launch Ferroviere from its Home Screen icon. Live station boards and train lookup require an internet connection.

[Apple's Safari installation guide](https://support.apple.com/en-lamr/guide/iphone/iphea86e5236/ios)
