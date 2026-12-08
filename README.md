
# INSTA BOT

Instagram dashboard built with Python Flask.

## Features

- Session ID login interface
- Instagram account connection status
- Logout functionality
- Dashboard live logs
- Start and Stop dashboard monitor
- Render deployment support

## Project Structure

```text
INSTA-BOT/
├── app.py
├── requirements.txt
├── render.yaml
├── README.md
├── templates/
│   └── index.html
└── static/
    ├── style.css
    └── app.js
```

## Run Locally

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Set SECRET_KEY

Windows PowerShell:

```powershell
$env:SECRET_KEY="your-long-random-secret"
```

### 3. Start the application

```bash
python app.py
```

### 4. Open the dashboard

```text
http://127.0.0.1:5000
```

## Deploy on Render

1. Upload the project to a private GitHub repository.
2. Open Render.
3. Create a new Web Service.
4. Connect your GitHub repository.
5. Render will read `render.yaml`.
6. Deploy the application.

## Important

- Keep your Instagram Session ID private.
- Use HTTPS when accessing the deployed dashboard.
- Login sessions are stored in memory and reset when the server restarts.
- The Start/Stop controls currently operate the dashboard monitor, not Instagram group messaging.
