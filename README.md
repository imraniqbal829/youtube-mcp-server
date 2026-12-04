# YouTube Niche Research — Claude ke liye MCP Server

Ye server Claude ko YouTube par research karne ki salahiyat deta hai. Aap Claude se seedha pooch sakti hain:

> "Pakistan audience ke liye pichle 30 din mein HR recruiter niche ki outlier videos dikhao."

Aur Claude YouTube se data la kar batayega ke kaun si videos **viral** hui hain, aur kaun si videos ne apne channel ke normal se **kai guna zyada** views liye (outliers).

Laptop par sirf **Docker Desktop** chahiye. Python ya kuch aur install nahi karna.

---

## Aik dafa ka setup (taqreeban 10 minute)

### Step 1: Docker Desktop install karein
1. https://www.docker.com/products/docker-desktop/ se Docker Desktop download karke install karein.
2. Docker Desktop kholein. Settings → General mein **"Start Docker Desktop when you sign in"** par tick laga dein.

### Step 2: API key daalein
1. Is project folder mein `.env.example` naam ki file hai. Us ki copy banayein aur copy ka naam **`.env`** rakhein.
2. `.env` ko kisi text editor (TextEdit / Notepad) mein kholein.
3. `paste-your-key-here` ki jagah apni YouTube API key paste karein aur save karein:
   ```
   YOUTUBE_API_KEY=AIza...aap-ki-key
   ```
> Key kisi ko na bhejein aur na kahin upload karein.

### Step 3: Server chalayein
Project folder mein Terminal kholein (Mac: folder par right-click → "New Terminal at Folder") aur ye command chalayein:
```bash
docker compose up -d --build
```
Pehli dafa 1–2 minute lagenge. Check karne ke liye browser mein kholein: http://localhost:8765/health
Agar `"api_key_configured": true` likha aaye to sab theek hai.

Server ab hamesha khud chalta rahega, laptop restart karne ke baad bhi (jab tak Docker Desktop khula hai).

### Step 4: Claude Desktop se jodein
1. Claude Desktop kholein → **Settings → Developer → Edit Config**.
2. Jo file khule us mein ye paste karein. Agar file mein pehle se kuch hai to sirf `"youtube-research"` wala hissa `mcpServers` ke andar daalein:

**Mac:**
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
**Windows:** `"command"` mein sirf `"docker"` likhein.

3. File save karein aur Claude Desktop **poori tarah band karke** dobara kholein (Mac par Cmd+Q).
4. Chat box ke paas tools/connectors ke icon mein **youtube-research** nazar aana chahiye.

### (Optional) Claude Code ke liye
```bash
claude mcp add --transport http youtube-research http://localhost:8765/mcp
```

---

## Claude se kya pooch sakti hain

| Aap ka sawal | Claude kaun sa tool chalayega |
|---|---|
| "HR niche mein Pakistan ki outlier videos dikhao" | `find_outlier_videos` |
| "Pichle hafte 'job interview tips' par sab se zyada dekhi gayi Urdu videos?" | `find_trending_videos` |
| "Sirf Shorts dikhao jo 10x se zyada chale" | `find_outlier_videos` (shorts, score 10) |
| "Pakistan mein Education category mein abhi kya trending hai?" | `get_region_trending` |
| "Is video ki detail do: <link>" | `get_video_details` |
| "@kisi_channel ka average kitna hai?" | `get_channel_stats` |

**Outlier score ka matlab:** video ke views ÷ us channel ki haal ki videos ke median views.
- **3x+** = outlier (channel ke normal se 3 guna)
- **10x+** = bohat zyada viral

**Achhe results ke liye tips:**
- Keywords mein mulk ya local alfaaz shamil karein ("HR jobs Pakistan", "interview tips Urdu"). YouTube API audience ki location se filter nahi kar sakti. `region` sirf ye batata hai ke video us mulk mein dikhai deti hai.
- Chhote channels ke hits dhoondhne hon to Claude se kahein "relevance order use karo".

---

## Har search ka result CSV mein
Har search khud ba khud project folder ke **`results/`** folder mein CSV file ban kar save ho jati hai. Ye file Excel, Numbers ya Google Sheets mein khulti hai.
- File ka naam: `2026-12-04_19-18-17_outliers_signs-your-company-is-about-to-do-layoffs.csv` (tareekh, waqt, tool, keyword)
- Columns: Rank, Outlier score, Views, Views/day, Engagement, Subscribers, Title, Channel, Shorts/long, link, tags, aur search ki details (keywords, region)
- Claude jawab mein file ka naam bhi batata hai
- Waqt Germany ke hisaab se hai. Pakistan ka waqt chahiye to `.env` mein `TZ=Asia/Karachi` likh kar `docker compose up -d` chalayein
- CSV band karni ho to `.env` mein `CSV_EXPORT=false` likhein

---

## Rozana ki limit (quota)
YouTube rozana **10,000 units** free deta hai:
- Aik outlier search ≈ 130–160 units → rozana taqreeban **60 searches**
- Wahi sawal 12 ghante ke andar dobara poochein to cache se jawab aata hai (0 units)
- Limit Pacific time ke hisaab se raat 12 baje reset hoti hai: **Germany mein subah ~9 baje**, Pakistan mein dopahar ~12–1 baje
  (March/November ke 1–3 hafton mein, jab America aur Europe ki ghariyan alag din badalti hain, Germany mein ~8 baje)

---

## Masle aur hal

| Masla | Hal |
|---|---|
| Claude mein youtube-research nazar nahi aa raha | Docker Desktop khula hai? Terminal mein `docker ps` chalayein, `youtube-mcp` nazar aana chahiye. Phir Claude Desktop Cmd+Q se band karke dobara kholein. |
| "YOUTUBE_API_KEY is not set" | `.env` file sahi naam se bani hai? Key daal kar `docker compose up -d` dobara chalayein. |
| "API key is invalid" | Key dobara copy karein; shuru ya aakhir mein space na ho. |
| "quota is used up" | Aaj ki limit khatam. Kal dobara try karein. |
| "port is already allocated" | `.env` mein `MCP_HOST_PORT=8766` add karke `docker compose up -d` chalayein. |
| Code update karna ho | Folder mein `docker compose up -d --build` |
| Server band karna ho | `docker compose down` |

---

## Developers ke liye
```bash
uv sync                      # dependencies
uv run pytest                # tests (asli API call nahi hoti)
uv run youtube-mcp --transport http --port 8000   # local HTTP server
```
Code: `src/youtube_mcp/` (`server.py` tools, `research.py` logic, `youtube_client.py` API, `outlier.py` scoring, `cache.py`, `export.py` CSV).
