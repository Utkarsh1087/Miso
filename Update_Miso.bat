@echo off
echo Updating Miso on current branch...
git status -sb
git pull --ff-only
echo Done! Run tests with: python -m pytest tests/unit/ -v
pause
