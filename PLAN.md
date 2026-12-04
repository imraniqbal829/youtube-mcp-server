# YouTube Niche Research MCP Server — Plan (Python + FastMCP + Docker)

## 0. Maqsad
End user (non-technical) ke laptop par **sirf Docker Desktop** install ho. Na Python, na uv, na koi dependency.
Chalane ke liye bas:

```bash
docker compose up -d --build
```

## 1. Technology

| Cheez | Choice | Kyun |
|---|---|---|
| Language | Python 3.12 (container ke andar) | Data ka hisaab aasaan |
| Framework | `fastmcp` **4.2.x** (`fastmcp>=4.2,<5`; latest 4.2.6, 2026-11-25) | `@mcp.tool()` se tool ban jata hai |
| Packaging | **Docker + Docker Compose** | Laptop par koi dependency install nahi karni |
| Base image | `python:3.12-slim` (Intel + Apple Silicon dono par chalta hai) | Chhota aur multi-arch |
| Container ke andar deps | `uv` (sirf build ke waqt) | Tez aur locked installs (`uv.lock`) |
| HTTP | `httpx` (async) | YouTube REST API ko seedha call |
| Data models | `pydantic` | Typed results |
| Testing | `pytest` + `respx` | Asli API/quota ke baghair test |

Auth: sirf **API key** (YouTube Data API v3 tak restricted), `.env` file mein. OAuth nahi.

## 2. Docker ka design

Server do tareeqon (transports) se chal sakta hai, dono aik hi container mein:

| Transport | Kaun istemal karega | Kaise |
|---|---|---|
| **HTTP** (`http://localhost:8765/mcp`) | Claude Code, MCP Inspector | `docker compose up` se hamesha chalta rehta hai |
| **stdio** | Claude Desktop | Claude Desktop chalte hue container mein `docker exec -i` karta hai |

Kyun dono? Claude Desktop ki config file local servers ke liye ek **command** chalati hai (stdio). Localhost HTTP URL seedha wahan nahi lag sakta.
Is liye Claude Desktop `docker exec` ke zariye usi chalte hue container se baat karega. Laptop par phir bhi sirf Docker chahiye.

`docker-compose.yml` (khaka):
```yaml
services:
  youtube-mcp:
    build: .
    container_name: youtube-mcp
    env_file: .env                # YOUTUBE_API_KEY yahan
    ports:
      - "127.0.0.1:${MCP_HOST_PORT:-8765}:8000"  # sirf apne laptop se, port badla ja sakta hai
    volumes:
      - yt-cache:/app/.cache      # quota cache restart ke baad bhi rahe
    restart: unless-stopped       # laptop restart par khud chal pade
    healthcheck: ...
volumes:
  yt-cache:
```

Faiday:
- `restart: unless-stopped`: Docker Desktop khulte hi server khud chal jayega, har baar command nahi chalani.
- API key sirf `.env` mein rahegi, Claude ki config file mein nahi.
- Port sirf `127.0.0.1` par khulega, ghar ke WiFi par koi aur access nahi kar sakega.
- Cache volume mein rahega, container dobara bane tab bhi quota bachega.

## 3. Tools jo Claude ko milenge

| # | Tool | Kya karega | Quota (units) |
|---|---|---|---|
| 1 | `find_trending_videos` | Keywords + mulk + language + time period par top videos | ~102 |
| 2 | `find_outlier_videos` | **Main tool.** Channel ke normal se kahin zyada chalne wali videos | ~150 |
| 3 | `get_region_trending` | PK/US waghera ki official Trending list | 1 |
| 4 | `get_video_details` | Views, likes, comments, duration, tags | 1 |
| 5 | `get_channel_stats` | Subscribers, videos, median views | ~3 |

Parameters: `keywords`, `region` (PK/US/IN/AE…), `language` (ur/en/hi), `published_within_days` (default 30), `video_type` (shorts/long/all), `max_results` (default 25, max 50).

## 4. Outlier ka formula
- **Outlier score** = video views ÷ channel ki pichli ~15 videos ka **median** views (3x+ outlier, 10x+ bohat viral)
- Views/subscriber ratio, views per day, engagement rate = (likes + comments) ÷ views

Result table: `Title | Channel | Subs | Views | Outlier score | Views/day | Engagement | Date | Link`

## 5. Quota bachat
- Disk cache (Docker volume mein): search 12 ghante, channel stats 24 ghante
- 50-50 ke batch, har result ke saath quota ka hisaab
- Saaf error messages: key missing/galat, quota khatam, API enable nahi
- Andaza: ~50–60 outlier searches rozana free

## 6. Folder structure
```
youtube-mcp-server/
├── Dockerfile
├── docker-compose.yml
├── .dockerignore
├── .env.example             # YOUTUBE_API_KEY=
├── .gitignore               # .env, .cache, .venv
├── pyproject.toml
├── uv.lock
├── src/youtube_mcp/
│   ├── __init__.py
│   ├── server.py            # FastMCP + 5 tools + transport (http/stdio)
│   ├── youtube_client.py
│   ├── outlier.py
│   ├── cache.py
│   └── models.py
├── tests/
├── README.md                # Setup guide (Roman Urdu, non-technical user ke liye)
├── REQUIREMENTS.md
└── PLAN.md
```

## 7. Kaam ke steps
1. Python project (`uv`), dependencies, `.env.example`
2. `youtube_client.py`: search, videos, channels, uploads playlist
3. `outlier.py`: score, median, Shorts/Long filter
4. `server.py`: 5 tools, HTTP + stdio transport
5. Cache + error handling
6. `Dockerfile`, `docker-compose.yml`, healthcheck
7. Tests (`pytest`), phir `docker compose up --build`, Inspector se check, asli "HR Pakistan" search
8. Claude Desktop + Claude Code se connect karke end-to-end test
9. README: Docker Desktop install se le kar pehle sawal tak, screenshots wali language mein

## 8. End user ke laptop par setup (aik dafa)
1. Docker Desktop install karein (aur "Start on login" on rakhein)
2. Project folder copy karein, `.env.example` ko `.env` bana kar API key daalein
3. Folder mein Terminal khol kar: `docker compose up -d --build`
4. Claude Desktop → Settings → Developer → Edit Config, ye paste karein:
   ```json
   {
     "mcpServers": {
       "youtube-research": {
         "command": "/usr/local/bin/docker",
         "args": ["exec", "-i", "youtube-mcp", "youtube-mcp", "--transport", "stdio"]
       }
     }
   }
   ```
5. Claude Desktop restart karein, bas.

Claude Code ke liye:
```bash
claude mcp add --transport http youtube-research http://localhost:8765/mcp
```

Misaal sawal: *"Pakistan audience ke liye pichle 30 din ki HR recruiter niche ki outlier videos dikhao."*

## Baad mein (abhi nahi)
- Keyword suggestions (YouTube autocomplete)
- Competitor channels track karna
- Apne channel ki analytics (OAuth chahiye hoga)
