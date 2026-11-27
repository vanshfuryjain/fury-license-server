# Deploying Your Free License Server to Render.com (100% Free Forever)

Render gives you a free web service instance that runs Flask with zero credit card required.

### Steps:
1. Create a free account at [render.com](https://render.com).
2. Create a new GitHub repository (can be private) and upload the files inside `server/`:
   - `server.py`
   - `requirements.txt`
3. In Render Dashboard, click **New +** -> **Web Service**.
4. Connect your GitHub repository.
5. Set the settings:
   - **Environment:** `Python 3`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn server:app`
   - **Plan:** `Free`
6. Under **Environment Variables**, add:
   - `ADMIN_SECRET`: Your custom private secret password (e.g. `MySuperSecretKey99`)
7. Click **Deploy Web Service**!
8. Render will give you a public URL like: `https://fury-license-server.onrender.com`.

Use this URL in your script and admin CLI!
