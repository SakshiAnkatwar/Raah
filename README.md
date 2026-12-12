# Raah · Road trips across India

[Open Raah](https://raah-uu0q.onrender.com/)

Compare routes, choose stops and split the cost of a trip. Start with a place name or choose **Current location** to fill the starting point with a fresh high-accuracy device reading when available.

![Raah trip planner](docs/planner.jpg)

## Walkthrough

1. Enter Nagpur and Pune, choose Car and select **Plan my trip**.
2. Select an alternate path when available. The solid line marks the active path. Check the updated travel time and stops.
3. Open **Budget**. A ₹12,000 budget split among four travellers gives ₹3,000 each. Enter tolls manually when known.
4. Request an itinerary if AI is enabled. When the provider is unavailable, Raah labels the local route summary separately.
5. Choose **Save trip** and reopen it from **Saved trips**. Export a JSON backup to transfer trips between browsers.

![Two paths from Nagpur to Pune and the stop timetable](docs/route.jpg)

## Architecture

```mermaid
flowchart TD
  UI[HTML, CSS and JavaScript] --> Map[Leaflet and OpenStreetMap tiles]
  UI --> Storage[Browser storage and JSON backups]
  UI --> API[Python HTTP server]
  API --> Route[Geocoding and OSRM routing]
  API --> Local[Weather and nearby places]
  API --> AI[Optional AI itinerary]
```

## Run locally

Use Python 3.11 or newer and an internet connection for map and routing services.

```sh
cd GitHub/sakshi/raah
python server.py
```

Open http://localhost:3000. Set PORT to change the port. For AI features, configure OPENAI_API_KEY in the server environment and restart. Keep secrets out of client files and commits.

## Data and limitations

Location requires browser permission on HTTPS or localhost. Planning sends the route to the server and relevant map services. Shared links and backups can include starting coordinates. Review them before sharing. Saved trips stay in this browser unless exported. Clearing site data removes them.

Route alternatives, place listings and weather depend on provider coverage. Travel times and budgets are estimates. Check road conditions and opening hours before departure.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).

Designed & built by Sakshi Ankatwar
