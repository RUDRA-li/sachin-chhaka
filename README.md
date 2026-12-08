
# ◎ INSTA BOT

Instagram Group Dashboard built with Python Flask.

## Features

- Instagram Session ID login
- Shared Group Thread ID
- Group-name monitoring
- Locked group-name comparison
- Message planner
- Sequential, random and repeat message previews
- Minimum and maximum preparation delays
- Copy messages for manual sending
- Live activity logs
- Render deployment support

## Project Structure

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

## Local Installation

Install Python 3.11 or newer.

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the application:

```bash
python app.py
```

Open:

http://127.0.0.1:10000

## Render Deployment

1. Upload the project to GitHub.
2. Open Render.
3. Create a new Web Service.
4. Connect your GitHub repository.
5. Use the build command:

```bash
pip install -r requirements.txt
```

6. Use the start command:

```bash
gunicorn app:app --workers 1 --threads 4
```

7. Set the SECRET_KEY environment variable.

## Security

- Never share your Instagram Session ID.
- Use a strong SECRET_KEY.
- Do not expose session credentials in logs.
- Use only accounts and groups you are authorized to access.

## Important

The current implementation supports read-only group-name monitoring and message preparation. Messages are sent manually. It does not automatically rename groups or broadcast messages.

## License

For personal and authorized use.
