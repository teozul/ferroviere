# Ferroviere

## The idea
One day I was at the Roma Tiburtina train station, it wasn't a new station because lately I've been doing a lot of work trips to Rome for WSF Odds. I arrived slightly late, glanced at main billboard to get the correct platform for my train. I walked to platform 6, went down the escalator and stood there, at the platform. I noticed the train was late, you never know with Trenitalia, but nothing was appearing in the platform screens, so I double checked the app whith my train number and the platform was missing on the app. 
My heart jumped, I run up the escalator and went straight to the main billboard: the train was there, at platform 12. I rushed to platform 12, down the escalator (a total run of 200 m with an hold bag) and the train arrived in that split second. 

Aboard the train, while I was recovering, something struck me: the train does not know the platform, the station manager decides it on the fly.

## What does it do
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
