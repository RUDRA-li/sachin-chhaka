
# INSTA BOT

Instagram Group Dashboard built with Python, Flask and Instagrapi.

## Features

- Dark-themed dashboard
- Instagram integration foundation using Instagrapi
- Group configuration interface
- Message preview and planner
- Live dashboard logs
- Start / Stop monitor controls
- Render deployment support

## Project Structure

```text
INSTA-BOT/
│
├── app.py
├── requirements.txt
├── render.yaml
├── README.md
│
├── templates/
│   └── index.html
│
└── static/
    ├── style.css
    └── app.js
```

## Installation

Clone the repository:

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd INSTA-BOT
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run locally:

```bash
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

## Render Deployment

1. Upload the project to GitHub.
2. Open Render.
3. Select New Web Service.
4. Connect your GitHub repository.
5. Render will use render.yaml.
6. Deploy the application.

## Requirements

- Python 3.11
- Flask
- Gunicorn
- Instagrapi

## Security

- Never publish Instagram session tokens.
- Store credentials in environment variables.
- Do not commit credentials to GitHub.
- Use Instagram integrations in accordance with platform rules.

## Project Status

Dashboard frontend and Flask server are implemented.

Instagram authentication, group monitoring and backend message functionality require separate implementation.
