# Raah on Windows

## Open and run

1. Extract the ZIP. Open the folder containing `server.py` in VS Code.
2. Select **Terminal → New Terminal**.
3. Run `python --version`, then `python server.py`.
4. Open http://localhost:3000 in a normal browser window. Leave the terminal open.
5. Try Nagpur → Pune. Check the map, alternate route, and Trip brief budget.
6. Press Ctrl+C in the terminal when you want to stop the server.

The Python backend uses the standard library. Routing, maps and place details need an internet connection. Browser speech works with installed browser voices. The optional server audio fallback requires FFmpeg on PATH with the flite filter.

## What to edit

- `public/index.html` holds the trip planner, map layout, timetable and browser routing logic.
- `public/dashboard.css` controls colours, spacing and mobile layout.
- `server.py` serves Raah and processes routing and sightseeing requests. The startup block already reads the hosting provider's PORT.
- `heritage.py` holds temple, fort and Jyotirlinga entries and spelling aliases.
- `public/voice-guide.js` controls spoken route summaries and GPS turn prompts.
- `public/trip-brief.js` calculates budgets, splits contributions and exports the itinerary.

## Publish with GitHub and Render

1. Create an empty GitHub repository. A private repository is fine.
2. Check `git --version` in a new VS Code terminal.
3. If the project does not already have Git set up, run these commands, replacing the repository URL with yours:

   ```powershell
   git init
   git add .
   git status --short
   git commit -m "Build Raah trip planner"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/raah.git
   git push -u origin main
   ```

4. On Render, choose **New → Web Service**, connect GitHub, and select your repository.
5. Select branch **main** and runtime **Python**. Leave Root Directory empty when server.py is at the top level.
6. Build Command: `python -m py_compile server.py heritage.py`.
7. Start Command: `python server.py`.
8. Choose an available plan and deploy. Copy the HTTPS URL from Render.
9. Test it in an incognito window before sharing it. Do not share localhost.

Optional server voice audio is only available on hosts with FFmpeg and its flite filter.

## Update the existing Raah service

Apply updates to the repository connected to the existing service and push to its configured branch.
The current Render service keeps its existing URL. Check its Deploys page for the new commit.
The standard Python start command remains `python server.py`.

Optional AI setup. Set `OPENAI_API_KEY` under **Environment** on that Render service.
Keep the key in server environment variables. The key needs API access and available usage.
You can optionally set `OPENAI_MODEL` to change the default `gpt-4.1-mini`.
Until a key is configured, the AI panel shows an unavailable message and the standard timetable
still works. Assistant and itinerary requests send trip context and entered preferences only on submission.

Weather uses Open-Meteo with a short server cache. The trip link shares route inputs and
recalculates the trip when opened. Browser saves stay on the device. Budget figures are estimates
based on entered amounts. For a round trip, fuel uses twice the selected route distance.
