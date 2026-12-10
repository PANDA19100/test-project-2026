PINKIFY QUIZ WEBSITE - LOCAL STARTER

1. Extract the ZIP.
2. Open Command Prompt inside the Pinkify_Quiz folder.
3. Run:
   python -m pip install -r requirements.txt
   python app.py
4. Open:
   http://127.0.0.1:5000
5. First admin setup:
   http://127.0.0.1:5000/admin/setup

Admin password must be at least 12 characters.
Admin dashboard: http://127.0.0.1:5000/admin

FEATURES
- Mobile-style centered quiz layout inspired by your screenshots/video.
- Sky-blue cloud theme, notebook-style panels, cute emoji decorations.
- Name entry, quiz questions, two selectable options, progress indicator.
- Result screen and recent scoreboard.
- Admin settings for site name, text, colours, question count and result text.
- Add, disable/enable and delete quiz questions; choose the correct answer for scoring.
- Upload option images (PNG/JPG/WEBP/GIF, max 5 MB).

IMPORTANT
- This is a local development starter, not ready for public hosting.
- The sample questions are placeholders. In Admin, set the correct option for
  every question so the score reflects how many answers were correct.
- Before public deployment, add CSRF protection, rate limiting, stable secret
  key management, secure hosting/HTTPS, backups and privacy review.
- Do not add private personal information about other people.
- Keep the Command Prompt window open while using the local website.
- Stop the server with CTRL+C.
