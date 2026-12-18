# Ferroviere

## The idea

One day I was at the Roma Tiburtina train station. It wasn't a new station to me because I'd been doing a lot of work trips to Rome for WSF Odds lately. I arrived slightly late and glanced at the main departure board to get the correct platform for my train. I walked to platform 6, went down the escalator and stood there on the platform. I noticed the train was late (you never know with Trenitalia), but nothing was appearing on the platform screens, so I double-checked the app with my train number. The platform was missing from the app.
My heart jumped. I ran up the escalator and went straight to the main departure board. The train was there, at platform 12. I rushed to platform 12, down the escalator (a total run of 200 m with a hold bag), and the train arrived in that split second.

Aboard the train, while I was recovering, something struck me. The train does not know the platform. The station manager decides it on the fly.

## The app

Live arrivals, departures, and train stops for Italian railway stations.

**[Open Ferroviere](https://ferroviere.onrender.com/)** · [MIT license](LICENSE)

[![Django tests](https://github.com/teozul/ferroviere/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/teozul/ferroviere/actions/workflows/tests.yml)

<table>
  <tr>
    <th>Station board</th>
    <th>Train lookup on mobile</th>
  </tr>
  <tr>
    <td valign="top"><a href="docs/screenshots/station-board.png"><img src="docs/screenshots/station-board.png" alt="Roma Tiburtina departure board with departure times, platforms, and delays" width="600"></a></td>
    <td valign="top"><a href="docs/screenshots/train-lookup.png"><img src="docs/screenshots/train-lookup.png" alt="Mobile train lookup showing the train’s stops and times" width="220"></a></td>
  </tr>
</table>

- **Tabellone** searches by station name and shows live arrivals, departures, platforms, and delays.
- **Ricerca treno** finds a train by number and shows its stops with scheduled and actual times when available. Choose Italo to see its scheduled route.
- **Day and night themes** work across both views. On iPhone, you can add Ferroviere to the Home Screen from Safari.

## How it works

Django reads station boards, delays, and platforms from RFI. ViaggiaTreno supplies Trenitalia train details. BusOne supplies scheduled Italo routes in the station board and Ricerca treno. The timetable originates from Italo via Italy's National Access Point (NAP). Data attribution is to [BusOne](https://busone.app) and the [Italo timetable at NAP](https://www.cciss.it/nap/mmtis/public/en/catalog/Dataset/1813935). HTMX updates the search results and opens train stops inline. The RFI station directory is cached in memory for an hour. Live data is fetched on demand.

The yellow marker identifies the latest confirmed observation when available. Otherwise, it marks the last elapsed scheduled checkpoint, adjusted for a known delay. The estimate does not give a GPS location or confirm that the train reached the station. No estimate appears outside the route's time range or when the route has too few timed stops.

Train providers are registered once in `services/trips.py` in `PROVIDERS`. Each `TripProvider` defines a URL slug, display label, uppercase RFI operator aliases, and a lookup function. The lookup takes a `LookupRequest` and returns a `TripLookup` with common `Route` objects. Each route contains ordered stop dictionaries with a name and optional arrival and departure times. The registration also supports schedule-only labels, attribution, and an unavailable message. The same registration drives the operator selector and board links.

Set `ROOT_ROUTE_PROVIDER` to a registered slug to select the initial operator in Ricerca treno. The default is `trenitalia`. Set it to `italo` to select Italo. Station boards still use RFI and choose the provider from each row's operator.

## Local development

Use Python 3.14.

To enable BusOne, set `BUSONE_CLIENT` to the application name and a contact address, for example `Ferroviere; contact@example.org`. The app sends this value as `X-BusOne-Client`. Set `BUSONE_USE` to `personal` (the default), `nonprofit`, or `commercial` for the intended use. The app sends it as `X-BusOne-Use`. Without `BUSONE_CLIENT`, BusOne is unavailable. See the [BusOne feed documentation](https://proxy.busone.app/italo/readme) for terms and attribution.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
DEBUG=1 python manage.py runserver
```

Open [the local app](http://127.0.0.1:8000/) and search for a station such as Roma Tiburtina. The Search button and board links also work with JavaScript disabled.

```sh
python -m ruff check
python -m ruff format --check
python manage.py check
python manage.py test
python manage.py collectstatic --noinput
```

The Django project lives in `src/ferroviere/`.

- `web/` handles HTTP requests, shareable URLs, templates, and static assets.
- `services/` handles station search, board selection, and trip lookup.
- `providers/` fetches and parses data from RFI, ViaggiaTreno, and BusOne.
- `tests/` at the repository root contains the test suite and fixtures.

Project metadata, dependencies, and Python style settings are defined in
`pyproject.toml`.

## Render deployment

Connect this repository as a new Blueprint from the Render dashboard and apply [render.yaml](render.yaml). The Blueprint uses the Haisoloquesto pattern with a Python web service in Frankfurt, GitHub checks before automatic deploys, Gunicorn, and WhiteNoise. Render generates `SECRET_KEY` and supplies `RENDER_EXTERNAL_HOSTNAME` and `PORT`. The app needs no database or RFI credentials.

To enable BusOne on Render, open the service's **Environment** settings. Add `BUSONE_CLIENT` with the application name and a monitored contact address. Set `BUSONE_USE` to the appropriate use category. Save the settings and deploy the service with the updated environment.

The build installs the project, runs the Django tests, and collects static assets. Render checks `/health/` independently of RFI availability. After deploying, search for a station, open both arrivals and departures, and look up a Trenitalia train and an Italo train by number to verify the providers.

[Render's Django deployment guide](https://render.com/docs/deploy-django)

## Install on iPhone

Open [Ferroviere](https://ferroviere.onrender.com/) in Safari. From the Share menu, choose **Add to Home Screen**, turn on **Open as Web App**, and tap **Add**. Launch Ferroviere from its Home Screen icon. Live station boards and train lookup require an internet connection.

[Apple's Safari installation guide](https://support.apple.com/en-lamr/guide/iphone/iphea86e5236/ios)
