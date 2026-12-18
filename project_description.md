1. Project overview
Build a wall-mounted, digital picture frame that displays real-world animal tracking data on an interactive map.

The primary purpose is to create a present for someone who loves animals. It should feel like a decorative piece of technology rather than a conventional data dashboard.

The display will show several individual marine animals, allowing the user to browse between them, see their latest recorded location and explore their historical movements.

Core principles:
- Display real tracking data, not simulated animal movements.
- Support multiple individual animals and species.
- Prioritise a beautiful, minimalist presentation.
- Require very little maintenance or interaction.
- Be inexpensive to operate, ideally entirely free apart from the hardware.
- Clearly distinguish recent tracking data from historical or stale data.

2. Hardware
10.1 inch Galaxy tablet. Although this project should work on all size touchscreen displays

3. Technology stack
- Angular + TypeScript
- PrimeNG + PrimeIcons
- MapLibre GL JS
- Python
- Github Actions
- Github/cloudflare Pages

Frontend: Angular
Use:
- Angular with standalone components.
- TypeScript.
- Angular Signals for UI state.
- Angular HttpClient for retrieving JSON data.
- Custom CSS for the overall visual design.
- PrimeNG selectively for components such as dialogs, settings controls and animal selection.
- PrimeIcons where appropriate.
Don't force PrimeNG into every part of the application. The overall appearance should be custom-designed rather than looking like an enterprise dashboard.
Mapping: MapLibre GL JS
Use MapLibre for:
- Displaying the world map.
- Showing animal locations.
- Rendering historical movement trails.
- Animating or highlighting the latest recorded position.
- Changing the map view when selecting another animal.
I'd favour a muted, dark navy ocean map style, although this can be adjusted during development.

MapLibre is independent of the data provider, so changing tracking sources later shouldn't require rewriting the map.
Backend: Python
The backend is a data processing pipeline, not a continuously running API.

Use Python to:
- Retrieve tracking data.
- Authenticate with data providers.
- Normalise different tracking formats.
- Maintain animal position histories.
- Generate JSON files for the frontend.
Keep the backend independent of Angular.

No database or always-on server is necessary initially.

4. Animal tracking data
Primary source: Movebank
Movebank is the primary candidate for obtaining animal tracking data.

It provides access to animal tracking studies, including GPS and other tracking technologies.

Important caveat: not all studies are publicly downloadable, and not all animals have recent or live tracking feeds. Access depends on study permissions and researcher settings.

The first technical milestone should therefore be investigating actual available studies before committing to particular animals.
Target animal selection
Aim for approximately 5–10 individual animals across at least three species.

Potential species include:
- Great white sharks.
- Whale sharks.
- Sea turtles.
- Dolphins.
- Whales.
- Other marine species with suitable tracking data.
These are desired species, not confirmed available datasets.

Prioritise:
1. Publicly accessible data.
2. Data that can be retrieved automatically.
3. Recent tracking updates where available.
4. Enough historical positions to create interesting trails.
5. Suitable image availability and permission to use images.
If Movebank doesn't provide enough suitable marine animals, investigate other legitimate data providers.

Avoid scraping undocumented APIs or relying on websites that don't permit automated data access.
Important distinction: live versus historical
The application must never imply that an animal is currently at a location when the data is old.

Each animal should have a tracking status:
Status	Meaning
Recent	Position received relatively recently
Stale	No recent position update
Historical	Tracking has stopped or data is archival
The status thresholds should be configurable because different tracking devices transmit at different frequencies.

5. Backend architecture
The recommended approach is a scheduled Python collector which publishes static JSON files.

Data flow
GitHub Actions -> Scheduled every 6–12 hours -> Python data collector -> Fetch Movebank and other tracking sources -> Normalisation and history processing -> Validate, deduplicate and update positions -> Publish JSON files -> Cloudflare/github Pages hosting -> Angular application on tablet -> Fetches and displays updated data

Why static JSON?
The frontend still makes HTTP requests, but instead of requesting data from a running API, it downloads files that the backend has already generated.

For example:
/data/
├── animals.json
└── positions/
    ├── shark-001.json
    ├── turtle-001.json
    └── whale-001.json


Example animal record:
{
  "id": "shark-001",
  "name": "Freddy",
  "species": "Great White Shark",
  "image_url": "...",
  "last_updated": "2026-12-18T12:00:00Z",
  "latitude": 32.123,
  "longitude": -65.456,
  "position_file": "positions/shark-001.json"
}


Example position history:
[
  {
    "timestamp": "2026-12-16T12:00:00Z",
    "latitude": 31.9,
    "longitude": -65.2
  },
  {
    "timestamp": "2026-12-17T12:00:00Z",
    "latitude": 32.0,
    "longitude": -65.3
  },
  {
    "timestamp": "2026-12-18T12:00:00Z",
    "latitude": 32.123,
    "longitude": -65.456
  }
]


These are illustrative records.
Backend considerations
- Keep a record of the last successfully processed position.
- Deduplicate tracking records.
- Preserve historical data when new data arrives.
- Handle unavailable tracking sources gracefully.
- Do not discard previously collected data if a source temporarily fails.
- Record the actual tracking timestamp, not just the time the collector ran.
- Store API credentials in GitHub Secrets, never in frontend code.
- Configure HTTP caching appropriately so the tablet receives fresh data.
For the initial version, JSON files should be sufficient instead of a database.

6. Deployment and hosting
Target: £0 ongoing hosting cost

Service	| Responsibility
GitHub | Source control
GitHub Actions	| Scheduled Python collector and CI
GitHub/cloudflare Pages    |	Angular frontend and JSON hosting
Movebank    |	Animal tracking data

The scheduled workflow should:
1. Run the Python collector.
2. Retrieve and process available animal data.
3. Generate updated JSON.
4. Build the Angular application if required.
5. Publish the updated static files.
There is no need for:
- Cloud SQL.
- A continuously running Cloud Run service.
- A Raspberry Pi.
- A local server on the tablet.
- An always-on home computer.
One implementation detail to resolve: arrange for the backend workflow to publish the generated JSON and frontend as one consistent deployment, rather than allowing the frontend and data to become out of sync.

7. User interaction and application behaviour
The application should be designed primarily as an at-a-glance display, with optional touchscreen interaction.

The user should be able to walk past it and immediately see an animal's location, without needing to interact.
Default view
When the application loads:
- Automatically select a featured animal.
- Display its latest recorded location.
- Show its historical movement trail.
- Show its name, species and last update.
- Automatically refresh tracking data periodically.
Touchscreen interaction
The user should be able to:
1. Swipe or scroll through available animals.
2. Tap an animal to select it.
3. View its current/latest recorded position.
4. Explore its historical movement trail.
5. Return to the default display easily.
Selecting a different animal should update the map and information panel.
Animal information
Each animal should ideally display:
Field	Example
Name	Freddy
Species	Great White Shark
Latest position	Latitude / longitude
Last recorded	18 December 2026, 12:00
Tracking status	Recent
Distance travelled	Optional
Tracking source	Movebank
Animal image	Photograph, if available
Distance travelled should be calculated from the available recorded positions, with appropriate care around irregular tracking intervals.
Automatic behaviour
The application should:
- Refresh its JSON data every 15–30 minutes.
- Avoid unnecessary map reloads.
- Retain the selected animal when refreshing.
- Handle internet connectivity failures.
- Display the last successfully loaded data if offline.
- Show when data was last refreshed.
- Optionally cycle through animals automatically after a period of inactivity.
I'd make automatic cycling optional rather than the default. It could be a nice feature for a picture-frame-style display.

8. Visual design
The final product should look like a minimalist marine wildlife information display.

Overall appearance
- Dark navy / deep blue background.
- Muted ocean map colours.
- Minimalist typography.
- White or light grey text.
- Subtle accent colour for tracking status.
- No unnecessary borders, tables or dashboard clutter.

Conceptual layout
![alt text](image.png)

Map design
The map should be the main visual element, taking up approximately 70–80% of the screen.

Include:
- Animal's latest recorded position, clearly highlighted.
- Historical route/trail.
- Subtle fading trail for older positions.
- Optional labels for notable locations.
- Smooth map transitions when selecting animals.
Avoid excessive map controls and conventional navigation menus.
Information panel
Use the remaining space for:
- Animal photograph.
- Name and species.
- Tracking status.
- Last recorded timestamp.
- Optional distance travelled.
The animal's photograph should be prominent enough to give the display personality.

9. Suggested project structure
I'd start with a monorepo:

animal-tracker/
│
├── backend/
│   ├── src/
│   │   └── animal_tracker/
│   │       ├── collectors/
│   │       ├── models/
│   │       ├── services/
│   │       └── main.py
│   ├── tests/
│   └── pyproject.toml
│
├── frontend/
│   ├── src/
│   │   └── app/
│   │       ├── components/
│   │       ├── services/
│   │       ├── models/
│   │       └── ...
│   └── package.json
│
├── data/
│   ├── animals.json
│   └── positions/
│
├── .github/
│   └── workflows/
│       ├── collect-data.yml
│       └── deploy.yml
│
└── README.md