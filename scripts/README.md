# Public profile refresh

Run `python3 scripts/refresh_profile.py` from the repository root to regenerate the public-data cards. Run `python3 -m unittest discover -s scripts -p 'test_*.py'` to test the parser and SVG rendering. The daily workflow uses only public GitHub data and commits as the GitHub Actions bot.
